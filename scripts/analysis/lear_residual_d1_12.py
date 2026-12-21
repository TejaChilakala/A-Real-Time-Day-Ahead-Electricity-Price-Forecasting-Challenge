"""D-1_12 residual LEAR (list and rule fixed 21.12.2026 before any full result; Ziel, Steinert & Husmann 2015,
Energy Econ. 51: EXAA as predictor for EPEX DE; Marcjasz, Uniejewski & Weron 2020, Energies 13, 1667).

LR1 = LEAR with target SDAC - EXAA price of the same MTU, EXAA added back (`cutoff_backtest --residual-exaa`), same
features, windows 56/112/364, mean of the 3 windows; run results/cutoff_backtest/D-1_12/residual (01.09.-14.12.2026).
Compared with LR0 = current LEAR mean (results/cutoff_backtest/D-1_12 + /dec).
Blends (members as in scripts/analysis/ensemble_d1_12_weights.py; stale = EXAA age >= 2):
    B6   fresh (Q + L + E)/3, stale (Q + L)/2           (live reference)
    B6r  as B6 with LR1 instead of L
    B8   fresh (Q + LR1)/2, stale (Q + LR1)/2           (LR1 already anchored at EXAA)
    B9   fresh (Q + L + LR1 + E)/4, stale (Q + L + LR1)/3
Days: autumn 01.09.-30.11.2026 (n = 91, seen), December 01.-14.12. (n = 14).
Rules: LEAR: LR1 vs LR0. Blends vs B6. Eligible if autumn gain >= +2 % and December gain >= -2 %; larger autumn gain
wins; GW two-sided, Holm over the 3 blend comparisons. In-sample character; no live change without Teja's OK.

Output: reports/nn_tuning/D-1_12_lear_residual.json
Usage: python -m pipeline.lear.cutoff_backtest --cutoff D-1_12 --days 2026-09-01:2026-12-14 --jobs 4 --week-load \
           --residual-exaa --out-tag residual
       python scripts/analysis/lear_residual_d1_12.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))

import ensemble_d1_12_weights as ew  # noqa: E402
import nn_d1_12_exaa_age as base  # noqa: E402
from pipeline.features import exaa as fx  # noqa: E402

SETS = {"autumn": ("2026-09-01", "2026-11-30"), "december": ("2026-12-01", "2026-12-14")}
RES = REPO / "results" / "cutoff_backtest" / "D-1_12" / "residual"


def _compare(daily, ref, cands, stale):
    out, gains = {}, {}
    for s, (lo, hi) in SETS.items():
        dd = daily.loc[lo:hi, [ref] + cands].dropna()
        b = dd[ref].mean()
        rows, p = {}, {}
        for k in [ref] + cands:
            rows[k] = {"n_days": len(dd), "rmse_mean": round(float(dd[k].mean()), 3), "gain": round(1 - dd[k].mean() / b, 4)}
            if k != ref:
                p[k] = base._gw(dd[k], dd[ref], "point")
                rows[k]["gw_two_sided_p"] = round(p[k], 4)
        for k, ph in base._holm(p).items():
            rows[k]["gw_holm_p"] = ph
        st = stale.reindex(dd.index).to_numpy()
        rows["stale_vs_fresh"] = {"n_stale": int(st.sum()), "stale": dd[st].mean().round(2).to_dict(),
                                  "fresh": dd[~st].mean().round(2).to_dict()}
        gains[s] = {k: rows[k]["gain"] for k in cands}
        out[s] = rows
    elig = {k: gains["autumn"][k] for k in cands if gains["autumn"][k] >= 0.02 and gains["december"][k] >= -0.02}
    out["eligible"], out["choice"] = elig, (max(elig, key=elig.get) if elig else ref)
    print(ref, "->", out["choice"], json.dumps({s: {k: out[s][k]["rmse_mean"] for k in [ref] + cands} for s in SETS}))
    return out


def main() -> dict:
    f, y = ew.members()
    r = [base._read(RES / f"lear_d{w}.csv")["y_pred"] for w in (56, 112, 364)]
    f["R"] = pd.concat(r, axis=1).dropna().mean(axis=1).reindex(f.index)
    f = f.dropna()
    y = y.reindex(f.index)
    days = pd.DatetimeIndex(sorted(set(f.index.get_level_values(0))))
    stale = pd.Series(fx.auction_age(days) >= 2, index=days)
    st = pd.Series(fx.auction_age(f.index.get_level_values(0)) >= 2, index=f.index)
    Q, L, E, R = f.Q, f.L, f.E, f.R
    fc = {"LR0": L, "LR1": R, "EXAA": E,
          "B6": ((Q + L + E) / 3).where(~st, (Q + L) / 2),
          "B6r": ((Q + R + E) / 3).where(~st, (Q + R) / 2),
          "B8": (Q + R) / 2,
          "B9": ((Q + L + R + E) / 4).where(~st, (Q + L + R) / 3)}
    daily = pd.DataFrame({k: ((y - v) ** 2).groupby(level=0).mean() ** 0.5 for k, v in fc.items()})
    res = {"rules": __doc__.split("Output")[0].strip(), "sets": SETS,
           "lear": _compare(daily, "LR0", ["LR1"], stale), "blends": _compare(daily, "B6", ["B6r", "B8", "B9"], stale),
           "daily": daily.round(2).reset_index().astype({"delivery_date": str}).to_dict(orient="list")}
    (REPO / "reports" / "nn_tuning" / "D-1_12_lear_residual.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    main()
