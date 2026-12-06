"""Quantile MLP with a configurable, pre-listed set of options (tuning on 05.06.-31.08.2026 only).

Baseline (Config()): 2 hidden layers (128, 64), ReLU, 5 outputs = Arena quantiles; pinball loss
averaged over quantiles and rows; Adam lr 1e-3, weight decay 1e-4, batch 512; early stopping on
the last 28 days of the window (patience 10, max 200 epochs), then refit on the full window for
the best epoch count.

Scaling (training window only): min-max for radiation (zero at night), robust (median/MAD) for
other continuous inputs, asinh on top for price inputs and the target. Quantiles are equivariant
under these monotone transforms, so no bias correction is needed.

Tuning options (Config fields):
- target="level": target and price inputs relative to the level L = daily mean price of the last
  published day (column `level`), i.e. model y - L; L itself stays an input.
- target="ratio": target and price inputs as ratio to the level (y / L), L floored at RATIO_FLOOR.
- level="week": L = mean daily price of the 7 last published days instead of the last day only.
- trend=True: add the daily mean prices of D-lead-1 .. D-lead-3 and the price of the same MTU on D-14.
- holdout="random": 28 randomly drawn days of the window as early-stopping hold-out;
  holdout="none": fixed `epochs`, no hold-out.
- half_life: sample weights 0.5 ** (age_days / half_life) in the loss (None = equal weights).
- hidden, dropout, weight_decay: architecture.
- loss="mse": point model for the conditional mean (Arena point challenge scored by RMSE): one
  output, squared-error loss, target only robust-scaled (no asinh, because the back-transformed
  mean of asinh values is not the mean price); predict_quantiles then returns shape (n, 1).
- bias_shift=True: shift the forecast by the mean residual (y - prediction) of the hold-out-phase model on
  the hold-out days; point model: of the prediction, quantile model (04.12.2026): of the median, applied
  to all 5 quantiles (CQR is then computed on the shifted hold-out quantiles).
- conformal=True: split-conformal widening of the 50 % and 95 % intervals (CQR, Romano et al. 2019)
  using the hold-out-phase model on the hold-out days; median unchanged.

Day-level architectures (experiment 06.12.2026, D-2 point first; Config.arch, default "mlp" = the slot MLP above):
- arch="day": day MLP. One example = one delivery day (96 x the same input columns). Layer 1 is a slot encoder
  (Linear n_in -> DAY_ENC + ReLU) with weights shared across the 96 slots, the 96 encodings are concatenated
  (96 * DAY_ENC) and passed through one dense hidden layer (DAY_HIDDEN, ReLU, dropout) to 96 x n_out outputs.
- arch="bilstm": bidirectional LSTM over the 96 slots of the delivery day (MTU 1 -> 96, hidden LSTM_HIDDEN per
  direction, 1 layer), then dropout and a linear head shared across slots (2 * LSTM_HIDDEN -> n_out).
  Bidirectional is leakage-free: all inputs of all 96 slots are known at the cut-off, the target is never an input.
Both use exactly the slot model's input columns, scaling, loss, hold-out/early stopping, refit, bias shift and CQR;
only the network and the batching (DAY_BATCH days per mini-batch) differ. Rows must form complete days of 96 MTU.

Interface: make_model(seed, config) -> QuantileMLP | DayModel; .fit(X_df, y, days) / .predict_quantiles(X_df)
-> ndarray (n, 5), point model (n, 1)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd
import torch
from torch import nn

from pipeline.nn.features import is_price, is_scaled

QUANTILES = (0.025, 0.25, 0.5, 0.75, 0.975)
BATCH, LR, PATIENCE, MAX_EPOCHS = 512, 1e-3, 10, 200
Z_075 = 0.6744897501960817
MINMAX_PREFIX = ("rad_", "ens_rel_sd_rad")
RATIO_FLOOR = 10.0  # EUR/MWh; the 7-day level was never below 46 in the data (03.12.2026)
N_MTU = 96
DAY_BATCH, DAY_ENC, DAY_HIDDEN, LSTM_HIDDEN = 16, 16, 128, 64  # fixed before any run (06.12.2026), no tuning


@dataclass(frozen=True)
class Config:
    hidden: tuple = (128, 64)
    dropout: float = 0.0
    weight_decay: float = 1e-4
    target: str = "abs"          # "abs" | "level" (y - L) | "ratio" (y / L)
    level: str = "d"             # "d" (last published day) | "week" (7 last published days) | "exaa" (EXAA D-1, D-2)
    trend: bool = False          # extra inputs: daily means D-lead-1..-3, same MTU on D-14
    gas: str = ""                # "" | "level" (gas) | "level+chg" (gas, gas_chg7) | "rel" (gas_rel28); variable 18
    holdout: str = "last"        # "last" | "random" | "none"
    holdout_days: int = 28
    epochs: int = 30             # used when holdout == "none"
    half_life: float | None = None
    conformal: bool = False
    loss: str = "pinball"        # "pinball" (5 quantiles) | "mse" (conditional mean)
    dwind: bool = False          # extra inputs dwind_land/off: daily wind change vs the previous day (D-2 round 2)
    bias_shift: bool = False     # add the mean hold-out residual (point: prediction, quantile: median)
    # round 4 (D-2, 05.12.2026; all off by default, scripts/analysis/nn_d2_round4.py)
    cq_blocks: str = ""          # "" (one CQR correction) | "hour4": CQR per hour block night/morning/midday/evening
    cq_asym: bool = False        # CQR lower and upper bound calibrated separately (each at level 1 - alpha/2)
    evening: bool = False        # extra inputs eve_*: wind land/offshore 17-21 h and change vs previous day
    peak: bool = False           # extra inputs *_daymax: daily maximum of the latest price lag and of EXAA D-1
    amp_scale: bool = False      # point: rescale the intraday profile around the daily mean (factor from hold-out)
    level_shrink: bool = False   # point: shrink the daily mean towards the level anchor (factor from hold-out)
    peak_weight: float = 0.0     # training weight 1 + peak_weight for slots at or above their day's 90th percentile
    arch: str = "mlp"            # "mlp" (slot MLP) | "day" (day MLP) | "bilstm" (BiLSTM over the 96 slots)

    def as_dict(self) -> dict:
        d = asdict(self)
        if d["arch"] == "mlp":  # keep dicts of existing configs unchanged (prefit bundles compare cfg.as_dict())
            del d["arch"]
        return d


def _robust(x: np.ndarray) -> tuple[float, float]:
    c = float(np.nanmedian(x))
    s = float(np.nanmedian(np.abs(x - c))) / Z_075
    return c, (s if np.isfinite(s) and s > 1e-12 else 1.0)


class Scaler:
    def __init__(self, relative, asinh_y: bool = True):
        # relative: False/"abs" (absolute), True/"level" (minus level), "ratio" (divided by level)
        self.mode = {False: "abs", True: "level"}.get(relative, relative)
        self.relative, self.asinh_y = self.mode != "abs", asinh_y

    def _L(self, X: pd.DataFrame) -> np.ndarray:
        L = X["level"].to_numpy(float)
        return np.maximum(L, RATIO_FLOOR) if self.mode == "ratio" else L

    def _prep(self, X: pd.DataFrame) -> pd.DataFrame:
        if not self.relative:
            return X
        X = X.copy()
        L = self._L(X)
        for c in X.columns:
            if is_price(c):
                X[c] = X[c] / L if self.mode == "ratio" else X[c] - L
        return X

    def fit(self, X: pd.DataFrame, y: np.ndarray):
        Xp = self._prep(X)
        self.cols = list(X.columns)
        self.params = {}
        for c in self.cols:
            if not is_scaled(c):
                continue
            v = Xp[c].to_numpy(float)
            if c.startswith(MINMAX_PREFIX):
                lo, hi = float(np.nanmin(v)), float(np.nanmax(v))
                self.params[c] = (lo, hi - lo if hi > lo else 1.0)
            else:
                self.params[c] = _robust(v)
        self.y = _robust(self._yrel(y, X))
        return self

    def _yrel(self, y, X):
        if not self.relative:
            return y
        return y / self._L(X) if self.mode == "ratio" else y - self._L(X)

    def transform_X(self, X: pd.DataFrame) -> np.ndarray:
        Xp = self._prep(X)
        out = np.empty((len(X), len(self.cols)), dtype=np.float32)
        for j, c in enumerate(self.cols):
            v = Xp[c].to_numpy(float)
            if c in self.params:
                m, s = self.params[c]
                v = (v - m) / s
                if is_price(c) or c == "level":
                    v = np.arcsinh(v)
            out[:, j] = v
        return out

    def transform_y(self, y: np.ndarray, X: pd.DataFrame) -> np.ndarray:
        z = (self._yrel(y, X) - self.y[0]) / self.y[1]
        return (np.arcsinh(z) if self.asinh_y else z).astype(np.float32)

    def inverse_y(self, z: np.ndarray, X: pd.DataFrame) -> np.ndarray:
        v = self.y[0] + self.y[1] * (np.sinh(z) if self.asinh_y else z)
        if not self.relative:
            return v
        L = self._L(X)[:, None]
        return v * L if self.mode == "ratio" else v + L


def _net(n_in: int, cfg: Config) -> nn.Module:
    layers, prev = [], n_in
    for h in cfg.hidden:
        layers += [nn.Linear(prev, h), nn.ReLU()]
        if cfg.dropout:
            layers.append(nn.Dropout(cfg.dropout))
        prev = h
    layers.append(nn.Linear(prev, 1 if cfg.loss == "mse" else len(QUANTILES)))
    return nn.Sequential(*layers)


def pinball(pred, y, taus, w=None):
    d = y[:, None] - pred
    loss = torch.maximum(taus * d, (taus - 1) * d).mean(dim=1)
    return (loss * w).sum() / w.sum() if w is not None else loss.mean()


def mse(pred, y, w=None):
    loss = (pred[:, 0] - y) ** 2
    return (loss * w).sum() / w.sum() if w is not None else loss.mean()


HOUR_BLOCKS = np.array([0] * 6 + [1] * 5 + [2] * 5 + [3] * 6 + [0] * 2)  # night 22-6, morning 6-11, midday 11-16, evening 16-22


def _blocks(X: pd.DataFrame, mode: str) -> np.ndarray:
    if not mode:
        return np.zeros(len(X), dtype=int)
    mtu = np.asarray(X.index.get_level_values(1), dtype=int)
    return HOUR_BLOCKS[np.clip((mtu - 1) // 4, 0, 23)]


def _day_codes(X: pd.DataFrame) -> np.ndarray:
    return pd.factorize(X.index.get_level_values(0))[0]


def _cq(s: np.ndarray, alpha: float) -> float:
    n = len(s)
    return float(np.quantile(s, min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)))


class QuantileMLP:
    def __init__(self, seed: int = 0, config: Config = Config()):
        self.seed, self.cfg = seed, config
        self.taus = torch.tensor(QUANTILES, dtype=torch.float32)

    def _loss(self, pred, y, w=None):
        return mse(pred, y, w) if self.cfg.loss == "mse" else pinball(pred, y, self.taus, w)

    def _weights(self, days: pd.DatetimeIndex, y: np.ndarray | None = None) -> np.ndarray | None:
        w = None
        if self.cfg.half_life is not None:
            age = (days.max() - days).days.to_numpy(float)
            w = 0.5 ** (age / self.cfg.half_life)
        if self.cfg.peak_weight and y is not None:
            p90 = pd.Series(y).groupby(np.asarray(days)).transform(lambda v: v.quantile(0.9)).to_numpy()
            pw = 1.0 + self.cfg.peak_weight * (y >= p90)
            w = pw if w is None else w * pw
        return None if w is None else np.asarray(w, dtype=np.float32)

    def _post(self, p: np.ndarray, X: pd.DataFrame) -> np.ndarray:
        """Point post-calibration (round 4): amplitude around the daily mean, then daily mean towards the anchor."""
        amp, lev = getattr(self, "amp", 1.0), getattr(self, "lev", 1.0)  # models pickled before round 4
        if self.cfg.loss != "mse" or (amp == 1.0 and lev == 1.0):
            return p
        g = _day_codes(X)
        v = p[:, 0]
        m = pd.Series(v).groupby(g).transform("mean").to_numpy()
        L = X["level"].to_numpy(float)
        v = m + amp * (v - m) + (lev - 1.0) * (m - L)
        return v[:, None]

    def _train(self, Xt, yt, wt, Xv=None, yv=None, epochs=MAX_EPOCHS):
        torch.manual_seed(self.seed)
        rng = np.random.default_rng(self.seed)
        net = _net(Xt.shape[1], self.cfg)
        opt = torch.optim.Adam(net.parameters(), lr=LR, weight_decay=self.cfg.weight_decay)
        Xt_, yt_ = torch.from_numpy(Xt), torch.from_numpy(yt)
        wt_ = torch.from_numpy(wt) if wt is not None else None
        best, best_ep, wait, best_state = np.inf, epochs, 0, None
        for ep in range(1, epochs + 1):
            net.train()
            perm = rng.permutation(len(Xt))
            for i in range(0, len(perm), BATCH):
                b = perm[i:i + BATCH]
                opt.zero_grad()
                loss = self._loss(net(Xt_[b]), yt_[b], wt_[b] if wt_ is not None else None)
                loss.backward()
                opt.step()
            if Xv is not None:
                net.eval()
                with torch.no_grad():
                    v = float(self._loss(net(torch.from_numpy(Xv)), torch.from_numpy(yv)))
                if v < best - 1e-6:
                    best, best_ep, wait = v, ep, 0
                    best_state = {k: t.clone() for k, t in net.state_dict().items()}
                else:
                    wait += 1
                    if wait >= PATIENCE:
                        break
        if best_state is not None:
            net.load_state_dict(best_state)
        return net, best_ep, best

    def _predict(self, net, scaler, X):
        net.eval()
        with torch.no_grad():
            z = net(torch.from_numpy(scaler.transform_X(X))).numpy()
        return np.sort(scaler.inverse_y(z, X), axis=1)

    def fit(self, X: pd.DataFrame, y: np.ndarray, days):
        days = pd.DatetimeIndex(days)
        cfg = self.cfg
        rel = {"abs": "abs", "level": "level", "ratio": "ratio"}[cfg.target]
        asinh_y = cfg.loss != "mse"
        self.best_epoch, self.val_loss, self.cq, self.shift = cfg.epochs, float("nan"), None, 0.0
        self.amp, self.lev = 1.0, 1.0
        if cfg.holdout != "none":
            uniq = days.unique().sort_values()
            if cfg.holdout == "last":
                hold = uniq[-cfg.holdout_days:]
            else:
                hold = pd.DatetimeIndex(np.random.default_rng(1000 + self.seed).choice(uniq, cfg.holdout_days, replace=False))
            va = days.isin(hold)
            tr = ~va
            sc = Scaler(rel, asinh_y).fit(X.loc[tr], y[tr])
            net, self.best_epoch, self.val_loss = self._train(
                sc.transform_X(X.loc[tr]), sc.transform_y(y[tr], X.loc[tr]), self._weights(days[tr], y[tr]),
                sc.transform_X(X.loc[va]), sc.transform_y(y[va], X.loc[va]))
            Xv, yv = X.loc[va], y[va]
            if cfg.loss == "mse" and (cfg.amp_scale or cfg.level_shrink):
                p = self._predict(net, sc, Xv)[:, 0]
                g = _day_codes(Xv)
                m = pd.Series(p).groupby(g).transform("mean").to_numpy()
                if cfg.amp_scale:
                    my = pd.Series(yv).groupby(g).transform("mean").to_numpy()
                    d = p - m
                    self.amp = float(np.clip(np.sum((yv - my) * d) / max(np.sum(d * d), 1e-9), 0.5, 2.0))
                if cfg.level_shrink:
                    L = Xv["level"].to_numpy(float)
                    dm = pd.DataFrame({"g": g, "y": yv, "m": m, "L": L}).groupby("g").mean()
                    x = (dm["m"] - dm["L"]).to_numpy()
                    self.lev = float(np.clip(np.sum((dm["y"] - dm["L"]).to_numpy() * x) / max(np.sum(x * x), 1e-9),
                                             0.0, 1.5))
            if cfg.bias_shift:
                pv = self._post(self._predict(net, sc, Xv), Xv)
                self.shift = float(np.mean(yv - pv[:, 0 if cfg.loss == "mse" else 2]))
            if cfg.conformal and cfg.loss != "mse":
                q = self._predict(net, sc, Xv) + self.shift
                b = _blocks(Xv, cfg.cq_blocks)
                self.cq = {}
                for lo, hi, alpha in ((1, 3, 0.5), (0, 4, 0.05)):
                    c = np.zeros((2, 4))
                    for k in np.unique(b):
                        sel = b == k
                        if cfg.cq_asym:
                            c[0, k] = _cq(q[sel, lo] - yv[sel], alpha / 2)
                            c[1, k] = _cq(yv[sel] - q[sel, hi], alpha / 2)
                        else:
                            c[:, k] = _cq(np.maximum(q[sel, lo] - yv[sel], yv[sel] - q[sel, hi]), alpha)
                    if not cfg.cq_blocks:
                        c[:, :] = c[:, :1]
                    self.cq[(lo, hi)] = c
        self.scaler = Scaler(rel, asinh_y).fit(X, y)
        self.net, *_ = self._train(self.scaler.transform_X(X), self.scaler.transform_y(y, X),
                                   self._weights(days, y), epochs=self.best_epoch)
        return self

    def predict_quantiles(self, X: pd.DataFrame) -> np.ndarray:
        q = self._post(self._predict(self.net, self.scaler, X), X) + self.shift
        if self.cq:
            b = _blocks(X, getattr(self.cfg, "cq_blocks", ""))
            for (lo, hi), c in self.cq.items():
                c = np.broadcast_to(np.asarray(c, dtype=float).reshape(-1, 4) if np.ndim(c) else np.full((2, 4), c),
                                    (2, 4))
                q[:, lo] -= c[0, b]
                q[:, hi] += c[1, b]
            q = np.sort(q, axis=1)
        return q


class _DayMLPNet(nn.Module):
    def __init__(self, n_in: int, n_out: int, cfg: Config):
        super().__init__()
        self.n_out = n_out
        self.enc = nn.Sequential(nn.Linear(n_in, DAY_ENC), nn.ReLU())
        self.head = nn.Sequential(nn.Linear(N_MTU * DAY_ENC, DAY_HIDDEN), nn.ReLU(), nn.Dropout(cfg.dropout),
                                  nn.Linear(DAY_HIDDEN, N_MTU * n_out))

    def forward(self, x):  # x (B, 96, n_in) -> (B, 96, n_out)
        z = self.enc(x).flatten(1)
        return self.head(z).view(-1, N_MTU, self.n_out)


class _BiLSTMNet(nn.Module):
    def __init__(self, n_in: int, n_out: int, cfg: Config):
        super().__init__()
        self.lstm = nn.LSTM(n_in, LSTM_HIDDEN, batch_first=True, bidirectional=True)
        self.drop = nn.Dropout(cfg.dropout)
        self.head = nn.Linear(2 * LSTM_HIDDEN, n_out)

    def forward(self, x):  # x (B, 96, n_in) -> (B, 96, n_out)
        h, _ = self.lstm(x)
        return self.head(self.drop(h))


class DayModel(QuantileMLP):
    """Day-level network (Config.arch "day" or "bilstm") on the slot model's rows; see the module docstring."""

    def _order(self, X: pd.DataFrame) -> np.ndarray:
        """Row order (delivery day, MTU); every day must have exactly 96 rows."""
        idx = pd.DataFrame({"d": X.index.get_level_values(0), "m": np.asarray(X.index.get_level_values(1), int)})
        n = idx.groupby("d").size()
        if (n != N_MTU).any():
            raise ValueError(f"day model needs {N_MTU} rows per day; incomplete: {list(n[n != N_MTU].index[:5])}")
        return np.lexsort((idx["m"].to_numpy(), pd.factorize(idx["d"], sort=True)[0]))

    def fit(self, X: pd.DataFrame, y: np.ndarray, days):
        o = self._order(X)  # sorted rows: the inherited fit keeps this order, so _train can reshape to days
        return super().fit(X.iloc[o], np.asarray(y)[o], pd.DatetimeIndex(days)[o])

    def _make_net(self, n_in: int) -> nn.Module:
        n_out = 1 if self.cfg.loss == "mse" else len(QUANTILES)
        return (_BiLSTMNet if self.cfg.arch == "bilstm" else _DayMLPNet)(n_in, n_out, self.cfg)

    @staticmethod
    def _days(a: np.ndarray | None):
        return None if a is None else torch.from_numpy(np.ascontiguousarray(a)).view(-1, N_MTU, *a.shape[1:])

    def _train(self, Xt, yt, wt, Xv=None, yv=None, epochs=MAX_EPOCHS):
        torch.manual_seed(self.seed)
        rng = np.random.default_rng(self.seed)
        net = self._make_net(Xt.shape[1])
        opt = torch.optim.Adam(net.parameters(), lr=LR, weight_decay=self.cfg.weight_decay)
        Xt_, yt_, wt_ = self._days(Xt), self._days(yt), self._days(wt)
        Xv_, yv_ = self._days(Xv), self._days(yv)
        best, best_ep, wait, best_state = np.inf, epochs, 0, None
        for ep in range(1, epochs + 1):
            net.train()
            perm = rng.permutation(len(Xt_))
            for i in range(0, len(perm), DAY_BATCH):
                b = perm[i:i + DAY_BATCH]
                opt.zero_grad()
                out = net(Xt_[b])
                loss = self._loss(out.reshape(-1, out.shape[-1]), yt_[b].reshape(-1),
                                  wt_[b].reshape(-1) if wt_ is not None else None)
                loss.backward()
                opt.step()
            if Xv_ is not None:
                net.eval()
                with torch.no_grad():
                    out = net(Xv_)
                    v = float(self._loss(out.reshape(-1, out.shape[-1]), yv_.reshape(-1)))
                if v < best - 1e-6:
                    best, best_ep, wait = v, ep, 0
                    best_state = {k: t.clone() for k, t in net.state_dict().items()}
                else:
                    wait += 1
                    if wait >= PATIENCE:
                        break
        if best_state is not None:
            net.load_state_dict(best_state)
        return net, best_ep, best

    def _predict(self, net, scaler, X):
        o = self._order(X)
        Xs = scaler.transform_X(X.iloc[o])
        net.eval()
        with torch.no_grad():
            z = net(self._days(Xs)).reshape(len(X), -1).numpy()
        out = np.empty_like(z)
        out[o] = z  # back to the caller's row order
        return np.sort(scaler.inverse_y(out, X), axis=1)


def make_model(seed: int = 0, config: Config = Config()) -> QuantileMLP:
    """Slot MLP (arch "mlp") or day-level network (arch "day" / "bilstm")."""
    return (DayModel if config.arch in ("day", "bilstm") else QuantileMLP)(seed, config)
