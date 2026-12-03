"""Feature diagnostics for LEAR D-3 (03.12.2026).

1. LASSO selection share per feature group: share of the per-(day, MTU) models with at least one
   nonzero coefficient in the group (results/cutoff_backtest/D-3[/<tag>]/lear_d<w>_selection.csv.gz).
2. Redundancy of the 96 quarter-hour columns of a weather series: the IFS steps for the D-3 target
   day are 3-hourly, the 15-min values are interpolated. Measured as (a) number of principal
   components for 99 % / 99.9 % of the variance of the 96-column daily vectors, (b) share of the
   variance that lies within the hour (lost when averaging to hourly values).

Usage: python scripts/analysis/lear_feature_redundancy.py [--tag v2]
Output: reports/lear_d3/selection_share[_<tag>].csv, reports/lear_d3/weather_redundancy.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from pipeline.features import build as fb  # noqa: E402

GROUPS = [("wind land", "^wind_speed_c5"), ("wind offshore", "^wind_speed_[NO]"), ("price d-7", "^price_d7"),
          ("price d-3", "^price_d3"), ("calendar", "^(weekday|is_holiday)"), ("radiation", "^ssrd"),
          ("heating degree days", "^hdd"), ("IFS-ENS spread", "^ens_"), ("temperature", "^t2m")]


def group(f: str) -> str:
    return next((g for g, p in GROUPS if re.match(p, f)), "other")


def selection_share(tag: str) -> pd.DataFrame:
    base = REPO / "results" / "cutoff_backtest" / "D-3" / tag
    rows = {}
    for w in (56, 112, 364):
        s = pd.read_csv(base / f"lear_d{w}_selection.csv.gz")
        s["g"] = s.feature.map(group)
        n = s.groupby(["forecast_day", "mtu"]).ngroups
        rows[w] = s.groupby("g").apply(lambda x: x.groupby(["forecast_day", "mtu"]).ngroups / n)
    return pd.DataFrame(rows).round(3)


def redundancy() -> dict:
    f = fb.load_cache("D-3")
    out = {}
    for c in ["ws_c5_00", "ws_c5_02", "ws_N1", "ws_O", "rad_c5_00", "rad_c5_02"]:
        W = f[c].unstack("mtu").dropna().to_numpy(float)
        Wc = W - W.mean(0)
        s = np.linalg.svd(Wc, compute_uv=False)
        e = np.cumsum(s ** 2) / np.sum(s ** 2)
        H = W.reshape(len(W), 24, 4).mean(2).repeat(4, 1)
        out[c] = {"n_days": len(W), "pc_99": int(np.searchsorted(e, 0.99) + 1),
                  "pc_999": int(np.searchsorted(e, 0.999) + 1),
                  "within_hour_variance_share": round(float(((W - H) ** 2).sum() / (Wc ** 2).sum()), 5)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    out = REPO / "reports" / "lear_d3"
    out.mkdir(parents=True, exist_ok=True)
    sel = selection_share(a.tag)
    sel.to_csv(out / f"selection_share{'_' + a.tag if a.tag else ''}.csv")
    red = redundancy()
    (out / "weather_redundancy.json").write_text(json.dumps(red, indent=1))
    print(sel.to_string())
    print(json.dumps(red, indent=1))


if __name__ == "__main__":
    main()
