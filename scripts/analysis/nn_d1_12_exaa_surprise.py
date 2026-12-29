"""D-1_12: forecast change since the EXAA auction (list and rule fixed 29.12.2026 before any result of these variants).

Seen before the registration: the level error of EXAA alone on 137 old days and its correlation with the wind change
(-0.39; -0.07 on fresh days). All days are seen, so this is in-sample in character; the live test decides.

Both arms are refitted on the same machine. Days: summer 05.06.-31.08., autumn 01.09.-30.11., December 01.-27.12.2026.
Quantile NN (base Q0 = V4): Q0S = Q0 + the three surprise inputs.
Point NN (base P6):         P6S = P6 + surprise inputs;  P6C = P6 with the corrected EXAA price on old days.
Ensemble point (base B6 = (Q0 median + LEAR + EXAA)/3, old days (Q0 median + LEAR)/2; autumn and December only, no LEAR
backtest in summer; LEAR from 15.12. = live VM forecasts):
    S1  B6 with the Q0S median
    S2  B6, on old days (Q0 median + LEAR + corrected EXAA)/3
    S3  S2 with the Q0S median
Rules: NN eligible if summer or autumn gain >= +2 % and the other one and December >= -2 % (quantile also 95 % coverage in
autumn >= 0.90); ensemble eligible if autumn >= +2 % and December >= -2 %; the larger autumn gain wins. RMSE per day
(point), pinball per day (quantile), GW two-sided, Holm over the comparisons per group. No live change without Teja's OK.

Usage: python scripts/analysis/nn_d1_12_exaa_surprise.py run | evaluate --live-lear <folder with lear_d*.csv>
  -> results/nn_backtest/D-1_12/[point/]surprise/<variant>/, reports/nn_tuning/D-1_12_exaa_surprise.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO), str(REPO / "scripts" / "analysis")]

from pipeline.features import exaa as fx  # noqa: E402
from pipeline.features import exaa_surprise as es  # noqa: E402
from pipeline.features import build as fb  # noqa: E402
from pipeline.features import icon_d1  # noqa: E402

C = "D-1_12"
OUT = REPO / "results" / "nn_backtest" / C
PERIODS = {"summer": ("2026-06-05", "2026-08-31"), "autumn": ("2026-09-01", "2026-11-30"), "december": ("2026-12-01", "2026-12-27")}
VARIANTS = {"quantile": ["Q0", "Q0S"], "point": ["P6", "P6S", "P6C"]}
FILE = {"quantile": "mlp.csv", "point": "mlp_point.csv"}


def out_dir(kind: str, v: str) -> Path:
    return OUT / ("point" if kind == "point" else "") / "surprise" / v


def prices() -> tuple[pd.Series, pd.Series]:
    s, e = fb.sdac_canonical().mean(axis=1, skipna=False), fx.exaa_canonical().mean(axis=1, skipna=False)
    s.index, e.index = pd.DatetimeIndex(s.index), pd.DatetimeIndex(e.index)
    return s, e


def tables():
    frame, live = icon_d1.load_cache(C), icon_d1.load_cache(C, live=True)
    sur = es.surprise(frame)
    return frame, live, sur, es.level_correction(sur, *prices())


def corrected(f: pd.DataFrame, corr: pd.Series) -> pd.DataFrame:
    d = pd.DatetimeIndex(f.index.get_level_values(0))
    return f.assign(exaa_lag0=f["exaa_lag0"].to_numpy() + corr.reindex(d).fillna(0.0).to_numpy())


def run(jobs: int) -> None:
    from pipeline.nn.backtest import forecast_day
    from pipeline.nn.features import apply_config, compact_frame
    from pipeline.nn.live import tuned_config
    frame, live, sur, corr = tables()
    for kind, vs in VARIANTS.items():
        cfg = tuned_config(C, kind)[0]
        for v in vs:
            if (out_dir(kind, v) / FILE[kind]).exists():
                continue
            t0, res = time.perf_counter(), []
            for f in (frame, live):
                f = corrected(f, corr) if v.endswith("C") else f
                g, cols = apply_config(compact_frame(C, frame=f), cfg)
                if v.endswith("S"):
                    d = pd.DatetimeIndex(g.index.get_level_values(0))
                    g = g.assign(**{c: sur[c].reindex(d).to_numpy() for c in es.COLUMNS})
                    g, cols = g[g[es.COLUMNS].notna().all(axis=1)], cols + es.COLUMNS
                res.append(g)
            g, g_live = res
            days = pd.DatetimeIndex(g_live.index.get_level_values(0).unique())
            days = [d for d in days if pd.Timestamp("2026-06-05") <= d <= pd.Timestamp("2026-12-27") and d in g.index]
            with ProcessPoolExecutor(jobs) as ex:
                r = list(ex.map(forecast_day, [(g, cols, d, 1, tuple(range(5)), cfg, g_live) for d in days]))
            out_dir(kind, v).mkdir(parents=True, exist_ok=True)
            (out_dir(kind, v) / "meta.json").write_text(json.dumps({"config": cfg.as_dict(), "features": cols}, indent=1))
            pd.concat([x[0] for x in r]).sort_index().round(4).to_csv(out_dir(kind, v) / FILE[kind])
            print("DONE", kind, v, len(days), f"{time.perf_counter() - t0:.0f} s", flush=True)


def read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def ci95(d: pd.Series) -> list[float]:
    """Mean daily loss reduction with its 95 % t interval over days (no autocorrelation correction)."""
    h = t.ppf(0.975, len(d) - 1) * d.std() / len(d) ** 0.5
    return [round(float(v), 2) for v in (d.mean(), d.mean() - h, d.mean() + h)]


def evaluate(live_lear: Path) -> None:
    from nn_d2_variants import _gw
    from week_load_ablation import daily_loss
    q = {v: read(out_dir("quantile", v) / FILE["quantile"]) for v in VARIANTS["quantile"]}
    p = {v: read(out_dir("point", v) / FILE["point"]) for v in VARIANTS["point"]}
    _, _, sur, corr = tables()
    y = q["Q0"]["y_true"].dropna()
    day = pd.DatetimeIndex(y.index.get_level_values(0))
    old = pd.Series(sur.age.reindex(day).to_numpy() >= 2, index=y.index)
    m = fx.exaa_canonical().stack()
    m.index = pd.MultiIndex.from_arrays([pd.DatetimeIndex(m.index.get_level_values(0)), m.index.get_level_values(1).astype(int) + 1])
    exaa = m.reindex(y.index)
    ecorr = exaa + corr.reindex(day).fillna(0).to_numpy()
    base = REPO / "results" / "cutoff_backtest" / C
    lear = []
    for w in (56, 112, 364):
        s = pd.concat([read(d / f"lear_d{w}.csv").y_pred for d in (base, base / "dec", live_lear)])
        lear.append(s[~s.index.duplicated(keep="first")].reindex(y.index))
    lear = pd.concat(lear, axis=1).mean(axis=1, skipna=False)

    def b6(med, ex_old=None):
        o = (med + lear) / 2 if ex_old is None else (med + lear + ex_old) / 3
        return ((med + lear + exaa) / 3).where(~old, o)
    med = {v: q[v]["q0.500"].reindex(y.index) for v in q}
    ens = {"B6": b6(med["Q0"]), "S1": b6(med["Q0S"]), "S2": b6(med["Q0"], ecorr), "S3": b6(med["Q0S"], ecorr)}
    groups = {"quantile": {k: daily_loss(v.reindex(y.index), y, "quantile") for k, v in q.items()},
              "point": {k: daily_loss(v.reindex(y.index), y, "point") for k, v in p.items()},
              "ensemble": {k: daily_loss(v.to_frame("y_pred"), y, "point") for k, v in ens.items()},
              "exaa": {k: daily_loss(v.to_frame("y_pred"), y, "point") for k, v in (("EXAA", exaa), ("EXAA corrected", ecorr))}}
    oldd = old.groupby(level=0).first()
    res = {}
    for g, losses in groups.items():
        L = pd.DataFrame(losses).dropna()
        ref = L.columns[0]
        res[g] = {}
        for per, (a, b) in PERIODS.items():
            X = L.loc[a:b]
            if X.empty:
                continue
            o = oldd.reindex(X.index)
            o = o.astype(bool)
            r = {"n": len(X), "n_old": int(o.sum()),
                 "loss": X.mean().round(2).to_dict(), "loss_old": X[o].mean().round(2).to_dict(),
                 "loss_fresh": X[~o].mean().round(2).to_dict(),
                 "gain_pct": {c: round(100 * (1 - X[c].mean() / X[ref].mean()), 2) for c in X.columns[1:]},
                 "gw_p": {c: round(float(_gw(X[ref], X[c], "quantile" if g == "quantile" else "point")), 4) for c in X.columns[1:]}}
            r["diff_ci95"] = {c: ci95(X[ref] - X[c]) for c in X.columns[1:]}  # descriptive, added after the results
            r["diff_ci95_old"] = {c: ci95((X[ref] - X[c])[o]) for c in X.columns[1:]}
            if g == "quantile":
                i = y.index[(day >= a) & (day <= b)]
                r["cov95"] = {k: round(float(((y[i] >= v["q0.025"].reindex(i)) & (y[i] <= v["q0.975"].reindex(i))).mean()), 3) for k, v in q.items()}
            res[g][per] = r
    d = pd.DataFrame(groups["ensemble"]).loc["2026-12-01":][oldd.reindex(pd.date_range("2026-12-01", "2026-12-27")).fillna(False)]
    res["december_old_days"] = {str(i.date()): r.round(1).to_dict() for i, r in d.iterrows()}
    (REPO / "reports" / "nn_tuning" / "D-1_12_exaa_surprise.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=None).replace('}, "', '},\n "'))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "evaluate"])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--live-lear", type=Path, default=REPO / "results" / "live" / C)
    a = ap.parse_args()
    run(a.jobs) if a.cmd == "run" else evaluate(a.live_lear)
