"""Fit the live models ahead of the cut-off ("train at night, predict at the cut-off", decision 04.12.2026).

All training rows of a cut-off are known long before it: LEAR and the NN train on delivery days up to D-lead,
whose prices were published the day before. Only the feature row of the target day (newest weather run, gas,
...) arrives on the cut-off morning. So the expensive part (LEAR: 96 LassoLarsCV per window, ~15 min on 2 cores;
NN: 5 seeds x 2 models, ~1 min) runs at night and the cut-off run only predicts.

Exactness: the fitted objects are the same ones the cut-off run would estimate, so the forecasts are identical
(tests/test_prefit.py). Every bundle stores a fingerprint of its training rows; if the rows differ at the cut-off
(e.g. a corrected price), the bundle is not used and the cut-off run trains itself (logged as a flag).

Storage: data/models/<cutoff>/<target day>/ (not in git; machine-local like data/features).
"""

from __future__ import annotations

import hashlib
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LassoCV, LassoLarsCV

from pipeline.lear import cutoff_backtest as cb
from pipeline.lear.lear_model import inverse_vst_bias_corrected, scale_fold_point

REPO = Path(__file__).resolve().parents[2]
MODELS = REPO / "data" / "models"
MTUS = 96


def model_dir(cutoff: str, target: pd.Timestamp) -> Path:
    return MODELS / cutoff / str(pd.Timestamp(target).date())


def fingerprint(*frames: pd.DataFrame) -> str:
    h = hashlib.sha256()
    for f in frames:
        h.update(pd.util.hash_pandas_object(f, index=True).to_numpy().tobytes())
        h.update(",".join(map(str, f.columns)).encode())
    return h.hexdigest()[:20]


# ----------------------------------------------------------------------------- LEAR
def lear_train_rows(X: pd.DataFrame, Y: pd.DataFrame, day: pd.Timestamp, window: int, lead: int):
    """Exactly the rows cutoff_backtest._run_chunk / rolling_point_forecast train on for `day` (tz-aware)."""
    keep = ~X.index.isin(cb.unknown_days(day, lead))
    Xk, Yk = X.loc[keep], Y.loc[keep]
    train_days = window + lead - 1
    m = (Xk.index >= day - pd.DateOffset(days=train_days)) & (Xk.index <= day - pd.DateOffset(days=1))
    return Xk.loc[m], Yk.loc[m]


def fit_lear(X: pd.DataFrame, Y: pd.DataFrame, day: pd.Timestamp, window: int, lead: int) -> dict:
    """96 slot models of one window, fitted as in rolling_point_forecast (use_vst=True)."""
    X_tr, Y_tr = lear_train_rows(X, Y, day, window, lead)
    if len(X_tr) == 0:
        raise ValueError(f"LEAR prefit: no training rows for {day.date()} (window {window})")
    use_lars = day >= pd.Timestamp(cb.LARS_START.get(window, "2200-01-01"), tz=cb.TZ)
    coefs, intercepts, alphas = [], [], []
    for mtu in range(MTUS):
        y_tr = Y_tr[mtu]
        X_tr_s, _, y_tr_s, _, _ = scale_fold_point(X_tr=X_tr, X_va=X_tr.iloc[:1], y_tr=y_tr, y_va=None, use_vst=True)
        model = LassoLarsCV(cv=5, max_iter=1000, n_jobs=1) if use_lars else \
            LassoCV(cv=5, tol=1e-3, max_iter=10_000, n_jobs=1)
        model.fit(X_tr_s.values, y_tr_s)
        coefs.append(np.asarray(model.coef_, float))
        intercepts.append(float(model.intercept_))
        alphas.append(float(model.alpha_))
    lo, hi = cb.train_range(Y, day, window, lead)
    return {"window": window, "day": str(day.date()), "lead": lead, "X_tr": X_tr, "Y_tr": Y_tr,
            "coef": np.vstack(coefs), "intercept": np.array(intercepts), "alpha": np.array(alphas),
            "clip": (lo, hi), "fingerprint": fingerprint(X_tr, Y_tr)}


def predict_lear(b: dict, X_te: pd.DataFrame) -> pd.DataFrame:
    """Forecast of the target row with a fitted bundle; same scaling, inverse VST and clip as the backtest."""
    X_tr, Y_tr = b["X_tr"], b["Y_tr"]
    X_te = X_te[X_tr.columns]
    preds = []
    for mtu in range(MTUS):
        X_tr_s, X_te_s, y_tr_s, _, yp = scale_fold_point(X_tr=X_tr, X_va=X_te, y_tr=Y_tr[mtu], y_va=None,
                                                         use_vst=True)
        coef, icpt = b["coef"][mtu], b["intercept"][mtu]
        y_pred_s = X_te_s.values @ coef + icpt
        resid = y_tr_s - (X_tr_s.values @ coef + icpt)
        preds.append(float(inverse_vst_bias_corrected(y_pred_s, resid, yp["y_center"], yp["y_scale"])[0]))
    day = pd.Timestamp(b["day"])
    fc = pd.DataFrame({"delivery_date": day, "mtu": range(1, MTUS + 1), "y_pred": preds, "y_true": np.nan})
    fc = fc.set_index(["delivery_date", "mtu"])
    fc, n = cb.clip_forecast(fc, *b["clip"])
    if n:
        print(f"  clipped {n} LEAR forecasts (window {b['window']}, {day.date()})", flush=True)
    return fc


def _fit_lear_job(args):
    import warnings
    from sklearn.exceptions import ConvergenceWarning
    X, Y, day, w, lead = args
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        return fit_lear(X, Y, day, w, lead)


# ----------------------------------------------------------------------------- NN
def nn_train_rows(f: pd.DataFrame, cols: list, target: pd.Timestamp, lead: int):
    from pipeline.nn.backtest import training_mask
    days = pd.DatetimeIndex(f.index.get_level_values("delivery_date"))
    tr = training_mask(days, target, lead) & f["price"].notna().to_numpy()
    return f.loc[tr, cols], f.loc[tr, "price"].to_numpy(), days[tr]


def fit_nn(f: pd.DataFrame, cols: list, cfg, target: pd.Timestamp, lead: int, seeds) -> dict:
    import torch
    torch.set_num_threads(1)
    from pipeline.nn.model import QuantileMLP
    X, y, days = nn_train_rows(f, cols, target, lead)
    models = [QuantileMLP(s, cfg).fit(X, y, days) for s in seeds]
    return {"cols": cols, "cfg": cfg.as_dict(), "models": models, "n_train_rows": len(X),
            "best_epochs": [m.best_epoch for m in models],
            "fingerprint": fingerprint(X.assign(_y=y))}


def predict_nn(b: dict, f: pd.DataFrame, target: pd.Timestamp) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Seed mean (sorted) in the format of pipeline.nn.backtest.forecast_day, plus the per-seed frame."""
    from pipeline.nn.backtest import QCOLS
    days = pd.DatetimeIndex(f.index.get_level_values("delivery_date"))
    te = days == target
    qcols = ["y_pred"] if b["cfg"].get("loss") == "mse" else QCOLS
    per_seed = [pd.DataFrame(m.predict_quantiles(f.loc[te, b["cols"]]), index=f.index[te], columns=qcols)
                .assign(seed=m.seed) for m in b["models"]]
    seeds_df = pd.concat(per_seed)
    mean = seeds_df.groupby(level=["delivery_date", "mtu"])[qcols].mean()
    mean[qcols] = np.sort(mean[qcols].to_numpy(), axis=1)
    mean["y_true"] = f.loc[te, "price"]
    return mean, seeds_df


# ----------------------------------------------------------------------------- storage
def save(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as fh:
        pickle.dump(obj, fh, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(path)


def load(path: Path):
    if not path.exists():
        return None
    with open(path, "rb") as fh:
        return pickle.load(fh)
