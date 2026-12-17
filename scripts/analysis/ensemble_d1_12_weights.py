"""D-1_12 ensemble weights (list and rule fixed 17.12.2026 before any result; literature: Nowotarski et al. 2014
Energy Econ. 46 (CLS combination); Marcjasz, Uniejewski & Weron 2020 Energies 13(7) 1667 (shrinking towards a dominant
naive forecast); Ziel, Steinert & Husmann 2015 Energy Econ. 51 (EXAA as predictor for EPEX DE); Marcjasz, Serafin &
Weron 2018 Energies 11(9) 2364 (performance-based weights)).

Members (existing backtests, no new training): Q = quantile-NN median V4 (results/nn_backtest/D-1_12/night/Q0),
L = mean of the 3 LEAR windows (results/cutoff_backtest/D-1_12 + /dec), E = EXAA price of the MTU, P = point NN P6
(results/nn_backtest/D-1_12/point/night/P6). Regimes: fresh (EXAA auction age 1) and stale (age >= 2).
All weights for day D are estimated only on days <= D-1 with known SDAC (at the D-1 12:00 cut-off SDAC of D-1 is
published), within the same regime; history starts 01.09.2026 (first NN backtest day).

Reference B6: fresh (Q + L + E)/3, stale (Q + L)/2  (live since 17.12.2026).
Variants:
    W1  shrink to EXAA: fresh E + w (M - E), M = (Q + L)/2, w in {0, 0.1, ..., 1} minimising the MSE of the last 28 fresh
        days; stale as B6
    W2  as W1 with 56 fresh days
    W3  CLS: weights on (Q, L, E) >= 0, sum 1 (grid 0.1), MSE-optimal on the last 28 fresh days; stale CLS on (Q, L)
        over all past stale days
    W4  inverse-MSE weights on (Q, L, E) over the last 28 fresh days; stale inverse-MSE on (Q, L), all past stale days
    W5  fixed: fresh 0.5 E + 0.5 M; stale as B6
    W6  W3 with the point NN as 4th member (Q, L, P, E; stale Q, L, P)
Until a regime has 14 past days, a variant uses B6 for that day.
Evaluation days: 01.10.-30.11.2026 (n = 61; "autumn", seen) and 01.-14.12.2026 (n = 14, December); RMSE per day.
Rule: eligible if autumn gain >= +2 % and December gain >= -2 % vs B6; larger autumn gain wins; GW two-sided, Holm over
the 6 comparisons. In-sample in character (members chosen on these days); the live test decides; no live change
without Teja's OK.

Output: reports/nn_tuning/D-1_12_ensemble_weights.json
Usage: python scripts/analysis/ensemble_d1_12_weights.py
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))

import nn_d1_12_exaa_age as base  # noqa: E402
import nn_d1_12_night as n1  # noqa: E402
from pipeline.features import exaa as fx  # noqa: E402

SETS = {"autumn": ("2026-10-01", "2026-11-30"), "december": ("2026-12-01", "2026-12-14")}
MIN_DAYS = 14


def members() -> tuple[pd.DataFrame, pd.Series]:
    p = base._read(base._file("point", n1.run_dir("point", "P6")))
    idx = p.index
    q = base._read(base._file("quantile", n1.run_dir("quantile", "Q0")))["q0.500"].reindex(idx)
    days = idx.get_level_values(0)
    m = fx.exaa_canonical()
    pos = {d: i for i, d in enumerate(m.index)}
    r = np.array([pos.get(d, -1) for d in days])
    mtu0 = idx.get_level_values(1).to_numpy().astype(int) - 1
    e = pd.Series(np.where(r >= 0, m.to_numpy()[np.maximum(r, 0), mtu0], np.nan), index=idx)
    f = pd.DataFrame({"Q": q, "L": n1._lear().reindex(idx), "E": e, "P": p["y_pred"]}).dropna()
    return f, p["y_true"].reindex(f.index)


def _grid(k: int, step: float = 0.1):
    n = int(round(1 / step))
    for c in itertools.product(range(n + 1), repeat=k - 1):
        if sum(c) <= n:
            yield np.array([*c, n - sum(c)]) / n


def main() -> dict:
    f, y = members()
    days = pd.DatetimeIndex(sorted(set(f.index.get_level_values(0))))
    stale = pd.Series(fx.auction_age(days) >= 2, index=days)
    by_day = {d: (f.xs(d, level=0), y.xs(d, level=0)) for d in days}
    out_fc = {k: [] for k in ("B6", "W1", "W2", "W3", "W4", "W5", "W6")}

    def past(d, n=None):
        same = [x for x in days if x < d and stale[x] == stale[d]]
        return same[-n:] if n else same

    def stack(ds, cols):
        X = np.vstack([by_day[x][0][cols].to_numpy() for x in ds])
        Y = np.concatenate([by_day[x][1].to_numpy() for x in ds])
        return X, Y

    weights_log = {}
    for d in days:
        F, _ = by_day[d]
        M = (F.Q + F.L) / 2
        b6 = M if stale[d] else (F.Q + F.L + F.E) / 3
        fc = {"B6": b6, "W5": b6 if stale[d] else 0.5 * F.E + 0.5 * M}
        for v, n in (("W1", 28), ("W2", 56)):
            ds = past(d, n)
            if stale[d] or len(ds) < MIN_DAYS:
                fc[v] = b6
            else:
                X, Y = stack(ds, ["Q", "L", "E"])
                m_, e_ = (X[:, 0] + X[:, 1]) / 2, X[:, 2]
                w = min(np.linspace(0, 1, 11), key=lambda w: np.mean((Y - e_ - w * (m_ - e_)) ** 2))
                fc[v] = F.E + w * (M - F.E)
                weights_log.setdefault(v, {})[str(d.date())] = round(float(w), 2)
        for v, cols in (("W3", ["Q", "L", "E"]), ("W4", ["Q", "L", "E"]), ("W6", ["Q", "L", "P", "E"])):
            c = [x for x in cols if x != "E"] if stale[d] else cols
            ds = past(d) if stale[d] else past(d, 28)
            if len(ds) < MIN_DAYS:
                fc[v] = b6
                continue
            X, Y = stack(ds, c)
            if v == "W4":
                w = 1 / np.mean((X - Y[:, None]) ** 2, axis=0)
                w = w / w.sum()
            else:
                w = min(_grid(len(c)), key=lambda w: np.mean((Y - X @ w) ** 2))
            fc[v] = F[c].to_numpy() @ w
            weights_log.setdefault(v, {})[str(d.date())] = dict(zip(c, np.round(w, 2).tolist()))
        for k, v in fc.items():
            out_fc[k].append(pd.Series(np.asarray(v), index=F.index).rename(d))
    daily = pd.DataFrame({k: pd.Series({s.name: float(np.sqrt(np.mean((by_day[s.name][1].to_numpy() - s.to_numpy()) ** 2)))
                                         for s in v}) for k, v in out_fc.items()})
    res = {"rules": __doc__.split("Output")[0].strip(), "sets": SETS}
    gains = {}
    for s, (lo, hi) in SETS.items():
        dd = daily.loc[lo:hi]
        b = dd["B6"].mean()
        rows, p = {}, {}
        for k in daily:
            rows[k] = {"n_days": len(dd), "rmse_mean": round(float(dd[k].mean()), 3), "gain": round(1 - dd[k].mean() / b, 4)}
            if k != "B6":
                p[k] = base._gw(dd[k], dd["B6"], "point")
                rows[k]["gw_two_sided_p"] = round(p[k], 4)
        for k, ph in base._holm(p).items():
            rows[k]["gw_holm_p"] = ph
        st = stale.reindex(dd.index).to_numpy()
        rows["stale_vs_fresh"] = {"n_stale": int(st.sum()), "stale": dd[st].mean().round(2).to_dict(),
                                  "fresh": dd[~st].mean().round(2).to_dict()}
        gains[s] = {k: rows[k]["gain"] for k in daily if k != "B6"}
        res[s] = rows
    elig = {k: gains["autumn"][k] for k in gains["autumn"] if gains["autumn"][k] >= 0.02 and gains["december"][k] >= -0.02}
    res["eligible"], res["choice"] = elig, (max(elig, key=elig.get) if elig else "B6")
    res["weights_last"] = {k: dict(list(v.items())[-3:]) for k, v in weights_log.items()}
    res["daily"] = daily.round(2).reset_index().astype({"index": str}).to_dict(orient="list")
    out = REPO / "reports" / "nn_tuning" / "D-1_12_ensemble_weights.json"
    out.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({s: {k: res[s][k]["rmse_mean"] for k in daily} for s in SETS}))
    print("eligible", elig, "choice", res["choice"])
    print(json.dumps(res["weights_last"]))
    return res


if __name__ == "__main__":
    main()
