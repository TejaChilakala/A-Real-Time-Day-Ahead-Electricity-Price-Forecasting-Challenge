"""Check that the Energy Arena evaluates exactly the payloads we submitted (all 6 tracks, both challenges).

For each delivery day, account (EnergyMaxxer = ensemble, BigG = sqra, dryButter = nn), challenge (2 point, 8 quantile)
and track (offset 0/60/.../300 min before the 12:00 deadline on D-1) the Arena shows the last valid submission before
(12:00 - offset). This script finds that submission in results/live/<cutoff>/<day>/submitted_<acc>_<point|quantile>.json
(payload embedded, else payload_<acc>_<challenge>.json next to it) and compares it value by value with the public
Arena time series. Days appear in the Arena only after their deadline.

Output: reports/arena_live/verify_submissions.csv (max_abs_diff 0.0 = identical)
Usage (repository root, after pulling main so results/live is current):
    python scripts/live/verify_arena_submissions.py [--start 2026-12-07] [--end 2027-01-10]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

REPO = Path(__file__).resolve().parents[2]
BER = ZoneInfo("Europe/Berlin")
API = "https://api.energy-arena.org/api/v1/leaderboard/timeseries"
ACC = {"ensemble": ("EnergyMaxxer", 206), "sqra": ("BigG", 207), "nn": ("dryButter", 176)}
CH = {"point": 2, "quantile": 8}
OFFSETS = (0, 60, 120, 180, 240, 300)


def arena(start: str, end: str) -> dict:
    lo = pd.Timestamp(start, tz=BER).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    hi = (pd.Timestamp(end, tz=BER) + pd.Timedelta(days=1)).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {}
    for ch, cid in CH.items():
        for off in OFFSETS:
            r = requests.get(API, timeout=120, params={
                "challenge_id": cid, "area": "DE_LU", "participant_ids": ",".join(str(i) for _, i in ACC.values()),
                "information_cutoff_offset_minutes_before_deadline": off, "window_start": lo, "window_end": hi})
            r.raise_for_status()
            for p in r.json()["participants"]:
                for pt in (p["quantile_points"] if ch == "quantile" else p["points"]):
                    ts = pd.Timestamp(pt["ts"]).tz_convert(BER)
                    v = pt["values"] if ch == "quantile" else [pt["value"]]
                    out.setdefault((ch, off, p["participant_name"], str(ts.date())), []).append((ts, v))
    return out


def local() -> pd.DataFrame:
    rows = []
    for f in glob.glob(str(REPO / "results" / "live" / "*" / "*" / "submitted_*_*.json")):
        cut, day, fn = Path(f).parts[-3:]
        acc, ch = fn[len("submitted_"):-5].rsplit("_", 1)
        if acc not in ACC or ch not in CH:
            continue
        d = json.load(open(f))
        p = d.get("payload")
        if p is None:
            pf = os.path.join(os.path.dirname(f), f"payload_{acc}_{ch}.json")
            if not os.path.exists(pf):
                continue
            p = json.load(open(pf))
            p = p.get("payload", p)
        rows.append({"cut": cut, "day": day, "acc": acc, "ch": ch,
                     "t": datetime.fromisoformat(d["submitted_at"]).astimezone(BER),
                     "vals": np.array(p["values"], float)})
    return pd.DataFrame(rows)


def main(argv=None) -> pd.DataFrame:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--start", default="2026-12-07")
    ap.add_argument("--end", default="2027-01-10")
    a = ap.parse_args(argv)
    S, A = local(), arena(a.start, a.end)
    name2acc = {v[0]: k for k, v in ACC.items()}
    rows = []
    for (ch, off, name, day), pts in sorted(A.items()):
        acc = name2acc[name]
        deadline = datetime.fromisoformat(day).replace(tzinfo=BER) - timedelta(days=1) + timedelta(hours=12)
        cand = S[(S.day == day) & (S.acc == acc) & (S.ch == ch) & (S.t < deadline - timedelta(minutes=off))]
        av = np.array([v for _, v in sorted(pts)], float)
        if cand.empty:
            rows.append((day, ch, off, name, "NO LOCAL", None, len(av), None))
            continue
        c = cand.sort_values("t").iloc[-1]
        diff = float(np.abs(c.vals.reshape(av.shape) - av).max()) if c.vals.size == av.size else None
        rows.append((day, ch, off, name, c.cut, c.t.strftime("%d.%m %H:%M"), len(av), diff))
    out = pd.DataFrame(rows, columns=["day", "challenge", "offset_min", "account", "submitted_by_cutoff",
                                      "submitted_at", "n_values", "max_abs_diff"])
    path = REPO / "reports" / "arena_live" / "verify_submissions.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    ok = (out["max_abs_diff"] == 0).sum()
    print(f"{ok} of {len(out)} track values identical to the local payload; written {path.relative_to(REPO)}")
    print(out[out["max_abs_diff"] != 0].to_string() if ok < len(out) else "all identical")
    return out


if __name__ == "__main__":
    main()
