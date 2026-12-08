"""Assemble the LEAR/SQRA backtest of D-1_09 from D-1_08 and the D-1_09 winter run (07.12.2026).

Until 24.10.2026 (summer time) the 09 Uhr cut-off uses the ICON-D2 03 UTC run, like 08 Uhr; both have the
week-ahead load, so their inputs and LEAR forecasts are identical (null test, same as the NN). Only the winter days
(from 25.10.2026, 06 UTC run) were computed for D-1_09 (results/cutoff_backtest/D-1_09/winter, Mac). This script
takes each LEAR window from D-1_08 up to 24.10. and from the winter run afterwards, recomputes the pooled SQRA over
the assembled members (calibration crosses the switch day, as live would) and writes results/cutoff_backtest/D-1_09
(the folder live_cutoff reads for the SQRA history).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from pipeline.lear import cutoff_backtest as cb  # noqa: E402

SWITCH = pd.Timestamp("2026-10-25")


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def main() -> None:
    src8, win, out = cb.OUT / "D-1_08", cb.OUT / "D-1_09" / "winter", cb.OUT / "D-1_09"
    m8, mw = json.loads((src8 / "meta.json").read_text()), json.loads((win / "meta.json").read_text())
    assert m8["week_load"] and mw["week_load"] and m8["gas"] == mw["gas"] and m8["dwind"] == mw["dwind"]
    members, info = [], {}
    for w in cb.MEMBERS:
        a, b = _read(src8 / f"lear_d{w}.csv"), _read(win / f"lear_d{w}.csv")
        d8 = a.index.get_level_values(0)
        dw = b.index.get_level_values(0)
        fc = pd.concat([a[d8 < SWITCH], b[dw >= SWITCH]]).sort_index()
        fc.to_csv(out / f"lear_d{w}.csv")
        members.append(fc)
        info[w] = {"days_from_D-1_08": int(a[d8 < SWITCH].index.get_level_values(0).nunique()),
                   "days_from_winter": int(b[dw >= SWITCH].index.get_level_values(0).nunique())}
    days = pd.DatetimeIndex(sorted(set(members[0].index.get_level_values(0)))).tz_localize(cb.TZ)
    q = cb.run_sqra(members, days, 1)
    q.to_csv(out / "sqra.csv")
    meta = {"cutoff": "D-1_09", "assembled": "scripts/analysis/assemble_d1_09.py",
            "switch_day": str(SWITCH.date()), "days": [str(days.min().date()), str(days.max().date())],
            "week_load": True, "gas": m8["gas"], "dwind": m8["dwind"], "members": info,
            "sqra_days": int(q.index.get_level_values(0).nunique()),
            "sources": {"D-1_08": m8.get("feature_commit"), "D-1_09/winter": mw.get("feature_commit")}}
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
