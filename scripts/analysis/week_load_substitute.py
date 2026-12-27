"""How well does the live substitute (rule R2, live_cutoff.week_load_reference) match the published week-ahead load?

For every delivery day with a published value the value is treated as missing, together with all later days of the
same publication (Monday to Sunday), and compared with the substitute and two simpler rules. Mean absolute error in GW.

Usage: python -m scripts.analysis.week_load_substitute   -> reports/d1_backtest/week_load_substitute.json
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from pipeline.features import build as fb
from pipeline.operational.live_cutoff import WEEK_LOAD_COLUMNS, week_load_reference

OUT = Path(__file__).resolve().parents[2] / "reports" / "d1_backtest" / "week_load_substitute.json"


def main() -> None:
    import holidays
    week = fb.week_load().dropna()
    de = holidays.Germany(years=[2025, 2026, 2027])
    rows = []
    for day in week.index:
        monday = day - pd.Timedelta(days=day.dayofweek)
        known = week[week.index < monday]  # the publication of this week is missing as a whole
        ref = week_load_reference(known, day)
        last = known.index.max() if len(known) else None
        same = day - pd.Timedelta(days=7)
        if ref is None or same not in known.index:
            continue
        for c in WEEK_LOAD_COLUMNS:
            y = week.at[day, c]
            rows.append({"day": day, "col": c, "rule": abs(known.at[ref, c] - y), "last_day": abs(known.at[last, c] - y),
                         "same_weekday": abs(known.at[same, c] - y), "level": y,
                         "group": "holiday" if day.date() in de else
                         "24.12.-06.01." if (day.month, day.day) >= (12, 24) or (day.month, day.day) <= (1, 6) else "other"})
    d = pd.DataFrame(rows)
    g = [("all", d), *d.groupby("group")]
    res = {name: {"n_days": int(x.day.nunique()), **{c: {k: round(float(v) / 1000, 2) for k, v in
           x[x.col == c][["rule", "same_weekday", "last_day", "level"]].mean().items()} for c in WEEK_LOAD_COLUMNS}} for name, x in g}
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
