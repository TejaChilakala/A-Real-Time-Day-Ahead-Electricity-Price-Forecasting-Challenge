"""Quantile MLP with a fixed architecture (no hyper-parameter search, CLAUDE.md).

- 2 hidden layers (128, 64), ReLU, 5 outputs = Arena quantiles 0.025/0.25/0.5/0.75/0.975
- loss: pinball loss averaged over quantiles and rows
- Adam, lr 1e-3, weight decay 1e-4, batch 512
- early stopping: the last VAL_DAYS days of the training window are held out, patience 10,
  max 200 epochs; then the network is refitted on the full window for the best epoch count
  (the most recent weeks are the most informative under the 2026 price-level shift)
- scaling estimated on the training window only: min-max for radiation (zero at night), robust
  (median/MAD) for the other continuous inputs,
  asinh on top for price inputs and the target (as LEAR); quantiles are equivariant under this
  monotone transform, so the inverse transform needs no bias correction
- quantiles sorted row-wise after inversion

Interface: QuantileMLP(seed).fit(X_df, y, days) / .predict_quantiles(X_df) -> ndarray (n, 5)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import torch
from torch import nn

from pipeline.nn.features import is_price, is_scaled

QUANTILES = (0.025, 0.25, 0.5, 0.75, 0.975)
HIDDEN = (128, 64)
LR, WEIGHT_DECAY, BATCH = 1e-3, 1e-4, 512
MAX_EPOCHS, PATIENCE, VAL_DAYS = 200, 10, 28
Z_075 = 0.6744897501960817
MINMAX_PREFIX = ("rad_", "ens_rel_sd_rad")


def _robust(x: np.ndarray) -> tuple[float, float]:
    c = float(np.nanmedian(x))
    s = float(np.nanmedian(np.abs(x - c))) / Z_075
    return c, (s if np.isfinite(s) and s > 1e-12 else 1.0)


class Scaler:
    def fit(self, X: pd.DataFrame, y: np.ndarray):
        self.cols = list(X.columns)
        # Radiation is zero at night (median and MAD ~ 0): min-max on the training window, as LEAR
        # does for ssrd; all other continuous inputs robust (median/MAD).
        self.params = {}
        for c in self.cols:
            if not is_scaled(c):
                continue
            v = X[c].to_numpy(float)
            if c.startswith(MINMAX_PREFIX):
                lo, hi = float(np.nanmin(v)), float(np.nanmax(v))
                self.params[c] = (lo, hi - lo if hi > lo else 1.0)
            else:
                self.params[c] = _robust(v)
        self.y = _robust(y)
        return self

    def transform_X(self, X: pd.DataFrame) -> np.ndarray:
        out = np.empty((len(X), len(self.cols)), dtype=np.float32)
        for j, c in enumerate(self.cols):
            v = X[c].to_numpy(float)
            if c in self.params:
                m, s = self.params[c]
                v = (v - m) / s
                if is_price(c):
                    v = np.arcsinh(v)
            out[:, j] = v
        return out

    def transform_y(self, y: np.ndarray) -> np.ndarray:
        return np.arcsinh((y - self.y[0]) / self.y[1]).astype(np.float32)

    def inverse_y(self, z: np.ndarray) -> np.ndarray:
        return self.y[0] + self.y[1] * np.sinh(z)


def _net(n_in: int) -> nn.Module:
    layers, prev = [], n_in
    for h in HIDDEN:
        layers += [nn.Linear(prev, h), nn.ReLU()]
        prev = h
    layers.append(nn.Linear(prev, len(QUANTILES)))
    return nn.Sequential(*layers)


def pinball(pred: torch.Tensor, y: torch.Tensor, taus: torch.Tensor) -> torch.Tensor:
    d = y[:, None] - pred
    return torch.maximum(taus * d, (taus - 1) * d).mean()


class QuantileMLP:
    def __init__(self, seed: int = 0):
        self.seed = seed
        self.taus = torch.tensor(QUANTILES, dtype=torch.float32)

    def _train(self, Xt, yt, Xv=None, yv=None, epochs=MAX_EPOCHS):
        torch.manual_seed(self.seed)
        rng = np.random.default_rng(self.seed)
        net = _net(Xt.shape[1])
        opt = torch.optim.Adam(net.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
        Xt_, yt_ = torch.from_numpy(Xt), torch.from_numpy(yt)
        best, best_ep, wait, hist = np.inf, epochs, 0, []
        for ep in range(1, epochs + 1):
            net.train()
            perm = rng.permutation(len(Xt))
            for i in range(0, len(perm), BATCH):
                b = perm[i:i + BATCH]
                opt.zero_grad()
                loss = pinball(net(Xt_[b]), yt_[b], self.taus)
                loss.backward()
                opt.step()
            if Xv is not None:
                net.eval()
                with torch.no_grad():
                    v = float(pinball(net(torch.from_numpy(Xv)), torch.from_numpy(yv), self.taus))
                hist.append(v)
                if v < best - 1e-6:
                    best, best_ep, wait = v, ep, 0
                else:
                    wait += 1
                    if wait >= PATIENCE:
                        break
        return net, best_ep, best, hist

    def fit(self, X: pd.DataFrame, y: np.ndarray, days: np.ndarray):
        """X rows ordered arbitrarily; `days` = delivery date per row (for the time-ordered hold-out)."""
        days = pd.DatetimeIndex(days)
        cut = days.max() - pd.Timedelta(days=VAL_DAYS - 1)
        tr, va = days < cut, days >= cut
        sc = Scaler().fit(X.loc[tr], y[tr])
        _, self.best_epoch, self.val_loss, self.history = self._train(
            sc.transform_X(X.loc[tr]), sc.transform_y(y[tr]), sc.transform_X(X.loc[va]), sc.transform_y(y[va]))
        # Refit on the full window for the selected number of epochs.
        self.scaler = Scaler().fit(X, y)
        self.net, *_ = self._train(self.scaler.transform_X(X), self.scaler.transform_y(y), epochs=self.best_epoch)
        return self

    def predict_quantiles(self, X: pd.DataFrame) -> np.ndarray:
        self.net.eval()
        with torch.no_grad():
            z = self.net(torch.from_numpy(self.scaler.transform_X(X))).numpy()
        return np.sort(self.scaler.inverse_y(z), axis=1)
