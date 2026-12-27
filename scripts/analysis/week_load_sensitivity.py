"""How far does the substitute for a missing week-ahead load (rule R2) move the D-1 forecasts?

Uses the night models of one target day (live_cutoff --prefit) and predicts the last N delivery days twice, with the
published week-ahead load and with the substitute (the whole publication Monday-Sunday treated as missing). Only the
difference is evaluated: most of the days are training days of these models, so no accuracy is reported.

Usage: python -m scripts.analysis.week_load_sensitivity --cutoff D-1_12 --target 2026-12-27 [--days 60]
Writes reports/d1_backtest/week_load_sensitivity_<cutoff>.json (days are the unit, EUR/MWh).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline.features import build as fb
from pipeline.features import icon_d1
from pipeline.lear import cutoff_backtest as cb
from pipeline.operational import live_cutoff as lc
from pipeline.operational import prefit as pf

OUT = Path(__file__).resolve().parents[2] / "reports" / "d1_backtest"


def lear_days(b: dict, X: pd.DataFrame) -> pd.DataFrame:
    """prefit.predict_lear for many days at once (rows of X -> days x 96); the training matrix is scaled only once."""
    X_te, out = X[b["X_tr"].columns], []
    for mtu in range(pf.MTUS):
        tr, te, y, _, yp = pf.scale_fold_point(X_tr=b["X_tr"], X_va=X_te, y_tr=b["Y_tr"][mtu], y_va=None, use_vst=True)
        coef, icpt = b["coef"][mtu], b["intercept"][mtu]
        out.append(np.asarray(pf.inverse_vst_bias_corrected(te.values @ coef + icpt, y - (tr.values @ coef + icpt),
                                                            yp["y_center"], yp["y_scale"]), float))
    return pd.DataFrame(np.clip(np.column_stack(out), *b["clip"]), index=X.index)


def predict(cutoff: str, model_day: pd.Timestamp, frame: pd.DataFrame, tables: list, days: list) -> list[dict]:
    """Forecasts per day for each live table in `tables` (published value, substitute)."""
    d = pf.model_dir(cutoff, model_day)
    Xs = [cb.daily_matrix(cutoff, True, keep_days=days, frame=t)[0] for t in tables]
    Xs = [X[X.index.isin([x.tz_localize(cb.TZ) for x in days])] for X in Xs]
    lear = []
    for w in cb.MEMBERS:
        b = pf.load(d / f"lear_d{w}.pkl")
        lear.append(lear_days(b, pd.concat(Xs, keys=range(len(Xs)))))
        if w == min(cb.MEMBERS):  # the batched copy equals the live function
            one = pf.predict_lear(b, Xs[-1].iloc[[-1]])["y_pred"].to_numpy()
            assert np.allclose(one, lear[0].iloc[-1].to_numpy(), atol=1e-6), "lear_days differs from predict_lear"
    out = []
    for i, table in enumerate(tables):
        nn = {}
        for kind, col in (("point", "y_pred"), ("quantile", "q0.500")):
            *_, f_live = lc.nn_frame(cutoff, frame, kind, None, table)
            nn[kind] = (pf.load(d / f"nn_{kind}.pkl"), f_live, col)
        res = {}
        for tz in Xs[i].index:
            day = tz.tz_localize(None)
            res[day] = {"LEAR mean": np.mean([x.loc[(i, tz)].to_numpy() for x in lear], axis=0),
                        **{f"NN {k}": pf.predict_nn(b, f, day)[0][col].to_numpy() for k, (b, f, col) in nn.items()}}
        out.append(res)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", required=True)
    ap.add_argument("--target", required=True, help="target day of the night models")
    ap.add_argument("--days", type=int, default=60)
    a = ap.parse_args()
    model_day, week = pd.Timestamp(a.target), fb.week_load().dropna()
    frame, live = icon_d1.build(a.cutoff, "train", log=lambda *_: None), icon_d1.build(a.cutoff, "live", log=lambda *_: None)
    days = [x for x in pd.date_range(model_day - pd.Timedelta(days=a.days - 1), model_day) if x in week.index]
    sub, ref = live.copy(), {}
    dates = pd.DatetimeIndex(sub.index.get_level_values(0))
    for day in days:
        r = lc.week_load_reference(week[week.index < day - pd.Timedelta(days=day.dayofweek)], day)
        if r is None:
            continue
        ref[day] = r
        for c in lc.WEEK_LOAD_COLUMNS:
            sub.loc[dates == day, c] = week.at[r, c]
    days = list(ref)
    base, alt = predict(a.cutoff, model_day, frame, [live, sub], days)
    days = [x for x in days if x in base and x in alt]
    gw = pd.Series({x: (week.loc[ref[x], "load_week_max"] - week.loc[x, "load_week_max"]) / 1000 for x in days})
    res = {"cutoff": a.cutoff, "models": a.target, "n_days": len(days), "mean_abs_error_max_gw": round(float(gw.abs().mean()), 2)}
    for m in base[days[0]]:
        diff = {x: alt[x][m] - base[x][m] for x in days}
        level = pd.Series({x: v.mean() for x, v in diff.items()})
        mad = pd.Series({x: np.abs(v).mean() for x, v in diff.items()})
        big = gw.abs() > 4
        res[m] = {"mean_abs_shift": round(float(mad.mean()), 2), "p90_day": round(float(mad.quantile(.9)), 2),
                  "max_day": round(float(mad.max()), 2), "worst_day": str(mad.idxmax().date()),
                  "eur_per_gw": round(float(np.polyfit(gw, level, 1)[0]), 2),
                  "n_error_over_4gw": int(big.sum()), "mean_abs_shift_over_4gw": round(float(mad[big].mean()), 2) if big.any() else None}
    OUT.joinpath(f"week_load_sensitivity_{a.cutoff}.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
