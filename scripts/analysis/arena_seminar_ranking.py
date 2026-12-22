"""Live ranking of our Energy Arena accounts against the seminar accounts (12:00 track, DE_LU).

Reads the public Arena leaderboard time series (no API key needed) for the point challenge (2, RMSE per day) and the
quantile challenge (8, pinball per day, 50/95 % coverage), and the realised SDAC and EXAA prices from
data/training/entsoe/ (or from a git ref with --ref, e.g. origin/main where the VM pushes the latest prices).
Only delivery days on which every listed account has a full forecast enter the common-day mean.

Accounts: ours BigG (LEAR/SQRA), dryButter (NN), EnergyMaxxer (ensemble); seminar EnergyFox, Jacks, Spotmarket_Club,
utqkf, uiyyx; references Eiser_et_al_2026, NaiveBenchmark; EXAA-naive is computed locally.

Output: reports/arena_live/ranking.json, reports/arena_live/point_daily.csv, reports/arena_live/quantile_daily.csv
Usage (repository root):
    python scripts/analysis/arena_seminar_ranking.py [--start 2026-12-10] [--end 2027-01-10] [--offset 0] [--ref origin/main]
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import requests

REPO = Path(__file__).resolve().parents[2]
API = "https://api.energy-arena.org/api/v1/leaderboard/timeseries"
IDS = {"utqkf": 212, "Spotmarket_Club": 156, "EnergyFox": 205, "Eiser_et_al_2026": 107, "BigG": 207,
       "EnergyMaxxer": 206, "uiyyx": 172, "Jacks": 158, "dryButter": 176, "NaiveBenchmark": 1}
QUANTILES = np.array([0.025, 0.25, 0.5, 0.75, 0.975])
PRICES = {"sdac": "data/training/entsoe/day_ahead_prices_DE_LU_sdac.csv",
          "exaa": "data/training/entsoe/day_ahead_prices_DE_LU_exaa.csv"}


def prices(kind: str, ref: str | None) -> pd.Series:
    path = PRICES[kind]
    text = subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=REPO, text=True) if ref else (REPO / path).read_text()
    p = pd.read_csv(io.StringIO(text))
    p["ts"] = pd.to_datetime(p["timestamp_utc"], utc=True)
    return p[p["resolution_min"] == 15].drop_duplicates("ts", keep="last").set_index("ts")["price_eur_mwh"]


def fetch(challenge: int, start: str, end: str, offset: int) -> list[dict]:
    lo = pd.Timestamp(start, tz="Europe/Berlin").tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    hi = (pd.Timestamp(end, tz="Europe/Berlin") + pd.Timedelta(days=1)).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    r = requests.get(API, timeout=120, params={
        "challenge_id": challenge, "area": "DE_LU", "participant_ids": ",".join(map(str, IDS.values())),
        "information_cutoff_offset_minutes_before_deadline": offset, "window_start": lo, "window_end": hi})
    r.raise_for_status()
    return r.json()["participants"]


def _rows(parts: list[dict], quantile: bool) -> pd.DataFrame:
    rows = [(p["participant_name"], pt["ts"], pt["values"] if quantile else pt["value"])
            for p in parts for pt in (p["quantile_points"] if quantile else p["points"])]
    a = pd.DataFrame(rows, columns=["name", "ts", "v"])
    a["ts"] = pd.to_datetime(a["ts"], utc=True)
    return a


def _day(ts: pd.Series | pd.DatetimeIndex):
    return pd.DatetimeIndex(ts).tz_convert("Europe/Berlin").strftime("%Y-%m-%d")


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--start", default="2026-12-10")
    ap.add_argument("--end", default="2027-01-10")
    ap.add_argument("--offset", type=int, default=0, help="minutes before the 12:00 deadline (0 = 12:00 track)")
    ap.add_argument("--ref", default=None, help="git ref to read the price files from, e.g. origin/main")
    a = ap.parse_args(argv)
    y, ex = prices("sdac", a.ref), prices("exaa", a.ref)

    w = _rows(fetch(2, a.start, a.end, a.offset), False).pivot_table(index="ts", columns="name", values="v")
    w["EXAA-naive"] = ex.reindex(w.index)
    w["y"] = y.reindex(w.index)
    w = w[w["y"].notna()]
    day = _day(w.index)
    cols = [c for c in w.columns if c != "y"]
    point = pd.DataFrame({c: [np.sqrt(((g["y"] - g[c]) ** 2).mean()) if g[c].notna().all() else np.nan
                              for _, g in w.groupby(day)] for c in cols}, index=sorted(set(day)))
    common = point.dropna(axis=1)

    q = _rows(fetch(8, a.start, a.end, a.offset), True).dropna(subset=["v"])
    q["y"] = y.reindex(q["ts"]).to_numpy()
    q = q[q["y"].notna()].copy()
    q["day"] = _day(q["ts"])
    v = np.array(q["v"].tolist(), float)
    yy = q["y"].to_numpy()[:, None]
    q["pinball"] = np.mean(np.maximum(QUANTILES * (yy - v), (QUANTILES - 1) * (yy - v)), axis=1)
    q["cov50"] = (yy[:, 0] >= v[:, 1]) & (yy[:, 0] <= v[:, 3])
    q["cov95"] = (yy[:, 0] >= v[:, 0]) & (yy[:, 0] <= v[:, 4])
    qd = q.groupby(["name", "day"])["pinball"].mean().unstack(0)
    qs = q.groupby("name").agg(pinball=("pinball", "mean"), cov50=("cov50", "mean"), cov95=("cov95", "mean"),
                               n_days=("day", "nunique"))

    out = REPO / "reports" / "arena_live"
    out.mkdir(parents=True, exist_ok=True)
    point.round(3).to_csv(out / "point_daily.csv")
    qd.round(3).to_csv(out / "quantile_daily.csv")
    res = {"track_offset_min": a.offset, "days": [point.index.min(), point.index.max()], "price_ref": a.ref or "working tree",
           "point_rmse_common_days": {"n_days": len(common), "mean": common.mean().sort_values().round(2).to_dict()},
           "point_rmse_available_days": {c: {"mean": round(float(point[c].mean()), 2), "n_days": int(point[c].notna().sum())}
                                         for c in point.columns},
           "quantile": qs.sort_values("pinball").round(3).to_dict(orient="index")}
    (out / "ranking.json").write_text(json.dumps(res, indent=1))
    print(f"RMSE per day, common days (n = {len(common)}):")
    print(common.mean().sort_values().round(2).to_string())
    print("\nquantile (pinball per day, coverage):")
    print(qs.sort_values("pinball").round(3).to_string())
    return res


if __name__ == "__main__":
    main()
