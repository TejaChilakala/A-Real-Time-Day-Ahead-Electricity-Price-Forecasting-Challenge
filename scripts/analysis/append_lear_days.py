"""Append the LEAR forecasts of a follow-up run (sub folder, e.g. dec) to a cut-off's LEAR backtest (07.12.2026).

The D-1_08 and D-1_09 LEAR backtests ended 02.12.2026 because the week-ahead load was missing until then; the days
03.-06.12. were computed later into results/cutoff_backtest/<cutoff>/<tag>. Each day is fitted on its own rolling
window, so appending is the same as one continuous run. Days already in the target are kept (no overwrite).
With --sqra the pooled SQRA is recomputed over the merged members (as cutoff_backtest does at the end of a run).

Usage:
    python scripts/analysis/append_lear_days.py --cutoff D-1_08 --tag dec --sqra
    python scripts/analysis/append_lear_days.py --cutoff D-1_09 --tag dec --into winter   # then assemble_d1_09.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from pipeline.lear import cutoff_backtest as cb  # noqa: E402


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", required=True)
    ap.add_argument("--tag", required=True, help="sub folder with the new days")
    ap.add_argument("--into", default="", help="sub folder of the target (default: cut-off folder itself)")
    ap.add_argument("--sqra", action="store_true", help="recompute sqra.csv over the merged members")
    a = ap.parse_args(argv)
    base = cb.OUT / a.cutoff
    src, dst = base / a.tag, base / a.into if a.into else base
    ms, md = json.loads((src / "meta.json").read_text()), json.loads((dst / "meta.json").read_text())
    for k in ("week_load", "gas", "dwind"):
        assert ms.get(k) == md.get(k), f"{k} differs: {ms.get(k)} vs {md.get(k)}"
    members, info = [], {}
    for w in cb.MEMBERS:
        old, new = _read(dst / f"lear_d{w}.csv"), _read(src / f"lear_d{w}.csv")
        have = set(old.index.get_level_values(0))
        add = new[~new.index.get_level_values(0).isin(have)]
        fc = pd.concat([old, add]).sort_index()
        fc.to_csv(dst / f"lear_d{w}.csv")
        members.append(fc)
        info[w] = {"n_days": int(fc.index.get_level_values(0).nunique()),
                   "added": sorted(str(d.date()) for d in set(add.index.get_level_values(0)))}
    days = pd.DatetimeIndex(sorted(set(members[0].index.get_level_values(0)))).tz_localize(cb.TZ)
    md["days"] = [str(days.min().date()), str(days.max().date())]
    md.setdefault("appended", []).append({"tag": a.tag, "script": "scripts/analysis/append_lear_days.py",
                                          "feature_commit": ms.get("feature_commit"), "members": info})
    if a.sqra:
        q = cb.run_sqra(members, days, 1)
        q.to_csv(dst / "sqra.csv")
        md["sqra_days"] = int(q.index.get_level_values(0).nunique())
    (dst / "meta.json").write_text(json.dumps(md, indent=1))
    print(json.dumps({"target": str(dst.relative_to(REPO)), "members": info, "sqra_days": md.get("sqra_days")}, indent=1))


if __name__ == "__main__":
    main()
