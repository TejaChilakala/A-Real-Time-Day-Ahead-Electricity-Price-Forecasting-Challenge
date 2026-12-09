"""Overview of all D-1 cut-offs (07..12) and all models on common days (08.12.2026, descriptive).

Two day sets, each identical for every cut-off and model in it:
    autumn    01.09.-30.11.2026 (n = 91): NN point, NN quantile, LEAR (mean of the windows), benchmarks
    november  the SQRA days common to all cut-offs with SQRA (31.10.-30.11., 60 calibration days): additionally
              SQRA median, SQRA quantiles and the ensembles (mean NN + SQRA, as submitted live)
LEAR D-1_11 has only the 56- and 112-day windows (364 missing): reported as lear_mean2 for every cut-off, so 11 is
comparable; lear_mean3 where all three windows exist. Benchmarks: naive d-1 (SDAC of D-1) and EXAA naive (EXAA of
D, public only at the 12:00 cut-off). NN configs = E3 (chosen on the same autumn days): in-sample character.
Output: reports/d1_backtest/overview.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from eval_d1_late import _cut, models  # noqa: E402
from nn_d2_variants import _read  # noqa: E402

from pipeline.nn.backtest import period_summary  # noqa: E402

CB = REPO / "results" / "cutoff_backtest"
OUT = REPO / "reports" / "d1_backtest" / "overview.json"
CUTOFFS = ["D-1_07", "D-1_08", "D-1_09", "D-1_10", "D-1_11", "D-1_12"]
START, END = pd.Timestamp("2026-09-01"), pd.Timestamp("2026-11-30")


def all_models(c: str) -> dict:
    m = models(c)
    ls = [CB / c / f"lear_d{w}.csv" for w in (56, 112)]
    if all(p.exists() for p in ls):
        a, b = (_read(p) for p in ls)
        days = set(a.index.get_level_values(0)) & set(b.index.get_level_values(0))
        a, b = _cut(a, days), _cut(b, days)
        m["lear_mean2"] = ("point", a.assign(y_pred=(a["y_pred"] + b["y_pred"].reindex(a.index)) / 2))
    return m


def benchmarks() -> dict:
    from pipeline.features import icon_d1
    f = icon_d1.load_cache("D-1_12", check_inputs=False, live=True)
    return {"naive_d1": ("point", pd.DataFrame({"y_pred": f["price_lag1"], "y_true": f["price"]})),
            "exaa_naive": ("point", pd.DataFrame({"y_pred": f["exaa_lag0"], "y_true": f["price"]}))}


def table(m: dict, names: list, days) -> dict:
    out = {}
    for c, mc in m.items():
        row = {}
        for n in names:
            if n in mc:
                d = _cut(mc[n][1], days)
                if len(set(d.index.get_level_values(0))) == len(days):
                    s = period_summary(d)
                    row[n] = {k: s[k] for k in ("RMSE_daily_mean", "pinball_mean", "coverage_50", "coverage_95",
                                                "width_95", "bias_true_minus_pred") if k in s}
        out[c] = row
    return out


def main() -> None:
    m = {c: all_models(c) for c in CUTOFFS}
    m["benchmark"] = benchmarks()
    autumn = [d for d in pd.date_range(START, END) if all(
        d in set(m[c]["nn_point"][1].index.get_level_values(0)) for c in CUTOFFS)]
    sq = [set(m[c]["sqra"][1].index.get_level_values(0)) for c in CUTOFFS if "sqra" in m[c]]
    nov = sorted(d for d in set.intersection(*sq) if START <= d <= END and d in autumn)
    names = ["nn_point", "lear_mean3", "lear_mean2", "sqra_median", "ensemble_point", "naive_d1", "exaa_naive",
             "nn_quantile", "sqra", "ensemble_quantile"]
    res = {"source": "scripts/analysis/eval_d1_overview.py",
           "note": "descriptive; NN configs E3 chosen on the autumn days (in-sample character); live test counts",
           "autumn": {"days": [str(autumn[0].date()), str(autumn[-1].date())], "n_days": len(autumn),
                      "table": table(m, names, autumn)},
           "november": {"days": [str(nov[0].date()), str(nov[-1].date())], "n_days": len(nov),
                        "table": table(m, names, nov)}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1))
    for per in ("autumn", "november"):
        print(f"\n== {per} {res[per]['days']} n = {res[per]['n_days']}")
        for c, row in res[per]["table"].items():
            cells = []
            for n, s in row.items():
                v = s.get("RMSE_daily_mean", s.get("pinball_mean"))
                extra = f" cov {s['coverage_50']:.2f}/{s['coverage_95']:.2f} w95 {s['width_95']:.0f}" \
                    if "coverage_95" in s else ""
                cells.append(f"{n} {v:.2f}{extra}")
            print(c, " | ".join(cells))


if __name__ == "__main__":
    main()
