"""D-1_12 ensemble on stale-EXAA days (age >= 2: Sunday, Monday, after Austrian holidays); list and rule fixed
17.12.2026 after scripts/analysis/ensemble_d1_12_weights.py (no weighting scheme beat B6) and before any result here.

Idea (Ziel, Steinert & Husmann 2015; spread SDAC - EXAA): on stale days the EXAA price of D comes from an older auction;
the spread observed on D-1 (SDAC(D-1) - EXAA(D-1), both known at the D-1 12:00 cut-off, EXAA(D-1) from the same old
auction) measures how far the old auction has drifted from the market. Earlier analysis: daily spread autocorrelation
0.28, Monday spread vs Sunday spread r = 0.48 (seen data).
Reference R0 = B6 on stale days = (Q + L)/2.
    S1  EXAA corrected by the daily mean spread of D-1: E + s(D-1)
    S2  (Q + L + S1)/3
    S3  0.5 (Q + L)/2 + 0.5 S1   (identical to S2 up to weights; S3 weights the corrected EXAA higher)
Days: stale days in 01.09.-30.11.2026 (n = 27, seen) and 01.-14.12.2026 (n = 5). Fresh days unchanged (B6).
Rule: eligible if autumn gain >= +2 % and December gain >= -2 % vs R0 (RMSE per day over stale days); larger autumn
gain wins; GW two-sided with Holm (3 comparisons). Small n, in-sample character; no live change without Teja's OK.

Output: reports/nn_tuning/D-1_12_ensemble_stale.json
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
from pipeline.features import build as fb  # noqa: E402
from pipeline.features import exaa as fx  # noqa: E402

SETS = {"autumn": ("2026-09-01", "2026-11-30"), "december": ("2026-12-01", "2026-12-14")}


def main() -> dict:
    f, y = ew.members()
    days = pd.DatetimeIndex(sorted(set(f.index.get_level_values(0))))
    stale_days = days[fx.auction_age(days) >= 2]
    sd, ex = fb.sdac_canonical(), fx.exaa_canonical()
    rows = {}
    for d in stale_days:
        p = d - pd.Timedelta(days=1)
        if p not in sd.index or p not in ex.index:
            continue
        s = float(np.nanmean(sd.loc[p].to_numpy() - ex.loc[p].to_numpy()))
        F, Y = f.xs(d, level=0), y.xs(d, level=0).to_numpy()
        M = ((F.Q + F.L) / 2).to_numpy()
        s1 = F.E.to_numpy() + s
        fc = {"R0": M, "S1": s1, "S2": (F.Q.to_numpy() + F.L.to_numpy() + s1) / 3, "S3": 0.5 * M + 0.5 * s1}
        rows[d] = {k: float(np.sqrt(np.mean((Y - v) ** 2))) for k, v in fc.items()} | {"spread_d1": s}
    daily = pd.DataFrame(rows).T
    res = {"rules": __doc__.split("Output")[0].strip(), "sets": SETS}
    gains = {}
    for s, (lo, hi) in SETS.items():
        dd = daily.loc[lo:hi]
        b = dd["R0"].mean()
        r, p = {}, {}
        for k in ("R0", "S1", "S2", "S3"):
            r[k] = {"n_days": len(dd), "rmse_mean": round(float(dd[k].mean()), 3), "gain": round(1 - dd[k].mean() / b, 4)}
            if k != "R0":
                p[k] = base._gw(dd[k], dd["R0"], "point")
                r[k]["gw_two_sided_p"] = round(p[k], 4)
        for k, ph in base._holm(p).items():
            r[k]["gw_holm_p"] = ph
        gains[s] = {k: r[k]["gain"] for k in ("S1", "S2", "S3")}
        res[s] = r
    elig = {k: gains["autumn"][k] for k in gains["autumn"] if gains["autumn"][k] >= 0.02 and gains["december"][k] >= -0.02}
    res["eligible"], res["choice"] = elig, (max(elig, key=elig.get) if elig else "R0")
    res["daily"] = daily.round(2).reset_index().astype({"index": str}).to_dict(orient="list")
    (REPO / "reports" / "nn_tuning" / "D-1_12_ensemble_stale.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({s: {k: res[s][k]["rmse_mean"] for k in ("R0", "S1", "S2", "S3")} for s in SETS}))
    print("eligible", elig, "choice", res["choice"])
    print(daily.loc["2026-12-01":].round(1).to_string())
    return res


if __name__ == "__main__":
    main()
