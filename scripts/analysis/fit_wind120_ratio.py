"""Fit the fixed 120 m / 10 m wind ratio (wind120.RATIO_FILE) and check it (07.12.2026).

Fit (decision B): 06 UTC runs, delivery days 03.04.-30.11.2026 (wind120.RATIO_DAYS), sum ratio per region,
month and UTC hour. Check: converted 10 m vs Open-Meteo 120 m on the delivery days from 01.09.2026, hourly values:
correlation, bias, RMSE in m/s and of the capacity factor, per region. Since B fits on these days too the check is
in-sample; the out-of-sample check of the April-August ratio (variant A) is kept as "variant_A_check".
Output: data/training/open_meteo/icon_d2_wind120/ratio_120m_10m.csv, reports/d1_backtest/wind120_ratio.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from pipeline.features import build as fb  # noqa: E402
from pipeline.features import icon_d1, wind120  # noqa: E402

OUT = REPO / "reports" / "d1_backtest" / "wind120_ratio.json"


def lsdf_hourly(hour: str = "06") -> dict:
    out = {}
    for p in sorted((icon_d1.LSDF / "det").glob(f"20*/*_{hour}.parquet")):
        day = pd.Timestamp(p.name[:8])
        d = pd.read_parquet(p)
        d = d[d.step_min % 60 == 0].set_index("valid_time_utc").sort_index()
        d.index = pd.DatetimeIndex(d.index).tz_convert("UTC")
        out[(day, hour)] = pd.DataFrame({r: d[f"ws10__{r}"] for r in wind120.REGIONS})
    return out


def main() -> None:
    ls = lsdf_hourly()
    r = wind120.fit_ratio(ls, write=True)
    om = wind120.om_runs()
    a, b = [], []
    for (day, h), ws10 in ls.items():
        d = day + pd.Timedelta(days=1)
        if not (pd.Timestamp("2026-09-01") <= d <= wind120.RATIO_DAYS[1]) or (day, h) not in om:
            continue
        o = om[(day, h)]
        t = o.index.intersection(ws10.index)
        t = t[pd.DatetimeIndex(t).tz_convert(fb.TZ).normalize().tz_localize(None) == d]
        a.append(o.loc[t])
        b.append(wind120.convert(ws10.loc[t]))
    a, b = pd.concat(a), pd.concat(b)
    check = {}
    for c in wind120.REGIONS:
        e = b[c] - a[c]
        ce = wind120.capacity_factor(b[c]) - wind120.capacity_factor(a[c])
        check[c] = {"corr": round(float(np.corrcoef(a[c], b[c])[0, 1]), 3), "bias_ms": round(float(e.mean()), 2),
                    "rmse_ms": round(float(np.sqrt((e ** 2).mean())), 2),
                    "mean_120m_ms": round(float(a[c].mean()), 2),
                    "rmse_capacity_factor": round(float(np.sqrt((ce ** 2).mean())), 3),
                    "mean_capacity_factor": round(float(wind120.capacity_factor(a[c]).mean()), 3)}
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    res = {"source": "scripts/analysis/fit_wind120_ratio.py",
           "fit_days": [str(x.date()) for x in wind120.RATIO_DAYS],
           "check_days": [str(a.index.min().date()), str(a.index.max().date())],
           "check_hours": len(a), "ratio_range": {c: [float(r[c].min()), float(r[c].max())] for c in r.columns},
           "in_sample_check": check,
           "variant_A_check": prev.get("variant_A_check", prev.get("out_of_sample"))}
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
