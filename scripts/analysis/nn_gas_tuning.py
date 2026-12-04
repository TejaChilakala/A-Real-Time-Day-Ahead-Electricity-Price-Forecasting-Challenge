"""NN gas variants (variable 18) on the tuning days and, exploratorily, on the test days (decided 04.12.2026).

Rules fixed before running (Teja's go 04.12.2026, night run in the cloud, all runs on this machine):
- start = current configurations: point MLP final_config (reports/nn_tuning/D-3_point.json), quantile MLP
  live_config (with trend lags, reports/nn_tuning/D-3.json);
- variants on top of the start: G1 gas="level" (gas), G2 gas="level+chg" (gas, gas_chg7);
- day sets: tuning 05.06.-31.08.2026 (n = 88) and test 01.09.-30.11.2026 (n = 91, already seen, exploratory);
- criterion: point RMSE per day, quantile pinball per day (mean over days); gain = 1 - variant / start;
- a variant is eligible for LIVE if (tuning gain >= 2 % and test gain >= -2 %) or (test gain >= 2 % and
  tuning gain >= -2 %); among eligible variants the one with the larger mean of both gains is adopted;
- the reported backtest test results stay those of the 03.12. configurations; no further variants or rounds.
Paired tests on daily losses: GW (evaluation.evaluation_core.GW_loss, two-sided) and paired t-test.

Output: reports/nn_tuning/D-3_gas.json, gas_monthly.csv
Runs: results/nn_backtest/D-3/[point/]gas_{tune,test}/<variant>/

Round 2 (--round 2, decided 04.12.2026 after round 1, same rules, start = configurations after round 1, Mac):
  point: P2 gas="rel" (gas / 28-day mean, avoids extrapolation of absolute gas prices);
  quantile (start = trend + gas): QB bias_shift=True; QB_nogas bias_shift=True with gas="".
  Output reports/nn_tuning/D-3_gas2.json, gas2_monthly.csv; runs under gas2_{tune,test}/.
    python scripts/analysis/nn_gas_tuning.py 4 --round 2
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from evaluation.evaluation_core import GW_loss  # noqa: E402
from pipeline.nn.backtest import QCOLS, period_summary, point_summary  # noqa: E402
from pipeline.nn.model import QUANTILES  # noqa: E402

SETS = {"tune": "2026-06-05:2026-08-31", "test": "2026-09-01:2026-11-30"}
VARIANTS = {"start": {}, "G1_gas": {"gas": "level"}, "G2_gas-chg7": {"gas": "level+chg"}}
ROUND2 = {"point": {"start": {}, "P2_gas-rel": {"gas": "rel"}},
          "quantile": {"start": {}, "QB_bias": {"bias_shift": True}, "QB_bias-nogas": {"bias_shift": True, "gas": ""}}}
MIN_GAIN, MAX_LOSS = 0.02, -0.02


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def _start(kind: str) -> dict:
    js = json.loads((REPO / "reports" / "nn_tuning" / f"D-3{'_point' if kind == 'point' else ''}.json").read_text())
    return dict(js.get("live_config", js["final_config"]))


def _daily(kind: str, d: pd.DataFrame) -> pd.Series:
    if kind == "point":
        return ((d["y_true"] - d["y_pred"]) ** 2).groupby(level=0).mean() ** 0.5  # RMSE per day
    y = d["y_true"].to_numpy()
    pin = np.mean([np.maximum(t * (y - d[c]), (t - 1) * (y - d[c])) for c, t in zip(QCOLS, QUANTILES)], axis=0)
    return pd.Series(pin, index=d.index).groupby(level=0).mean()


def main(jobs: int = 4, rnd: int = 1) -> None:
    out, monthly = {"rules": __doc__.split("Output:")[0].strip(), "sets": SETS, "round": rnd}, []
    pre = "gas" if rnd == 1 else "gas2"
    for kind in ("point", "quantile"):
        start = _start(kind)
        VARIANTS = globals()["VARIANTS"] if rnd == 1 else ROUND2[kind]
        res = {"start_config": start}
        for s, days in SETS.items():
            loss, summ = {}, {}
            for name, v in VARIANTS.items():
                tag = ("point/" if kind == "point" else "") + f"{pre}_{s}/{name}"
                f = REPO / "results" / "nn_backtest" / "D-3" / tag / ("mlp_point.csv" if kind == "point" else "mlp.csv")
                if not f.exists():
                    subprocess.check_call([sys.executable, "-m", "pipeline.nn.backtest", "--cutoff", "D-3", "--days",
                                           days, "--jobs", str(jobs), "--config", json.dumps({**start, **v}),
                                           "--out-tag", tag], cwd=REPO)
                d = _read(f)
                summ[name] = point_summary(d) if kind == "point" else period_summary(d)
                loss[name] = _daily(kind, d)
                for m, x in loss[name].groupby(loss[name].index.month).mean().items():
                    monthly.append({"model": kind, "set": s, "variant": name, "month": m, "score": round(float(x), 3)})
            base = loss["start"]
            for name in VARIANTS:
                l1 = loss[name].reindex(base.index)
                r = {"score": round(float(l1.mean()), 4), "n_days": int(l1.notna().sum()),
                     "gain": round(1 - float(l1.mean()) / float(base.mean()), 4), "summary": summ[name]}
                if name != "start":
                    a, b = base.to_numpy()[:, None] ** (2 if kind == "point" else 1), l1.to_numpy()[:, None] ** (2 if kind == "point" else 1)
                    r["gw_two_sided_p"] = round(float(min(1.0, 2 * min(GW_loss(a, b), GW_loss(b, a)))), 4)
                    r["t_test_p"] = round(float(stats.ttest_rel(base, l1).pvalue), 4)
                res.setdefault(name, {})[s] = r
        elig = {}
        for name in VARIANTS:
            if name == "start":
                continue
            gt, gs = res[name]["tune"]["gain"], res[name]["test"]["gain"]
            ok = (gt >= MIN_GAIN and gs >= MAX_LOSS) or (gs >= MIN_GAIN and gt >= MAX_LOSS)
            res[name]["eligible_for_live"] = bool(ok)
            if ok:
                elig[name] = (gt + gs) / 2
        res["adopted"] = max(elig, key=elig.get) if elig else None
        res["live_config"] = {**start, **VARIANTS[res["adopted"]]} if elig else start
        out[kind] = res
        print(kind, json.dumps({k: {s: (v[s]["score"], v[s]["gain"]) for s in SETS} for k, v in res.items()
                                if k in VARIANTS}), "adopted:", res["adopted"], flush=True)
    (REPO / "reports" / "nn_tuning" / f"D-3_{pre}.json").write_text(json.dumps(out, indent=1, default=str))
    pd.DataFrame(monthly).to_csv(REPO / "reports" / "nn_tuning" / f"{pre}_monthly.csv", index=False)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else 4,
         2 if "--round" in sys.argv and sys.argv[sys.argv.index("--round") + 1] == "2" else 1)
