"""Variable 18: THE gas day index (Gastagesindex, market area THE, EUR/MWh) from Trading Hub Europe.

Public website API (no key): https://api.tradinghub.eu/api/website/evoq/
    GetAusgleichsenergieFinalTabelle?DatumStart=..&DatumEnde=..   final values, one row per gas day
    GetAusgleichsenergieVorlaeufigTabelle                          running preliminary values of the current
                                                                   gas day (hourly rows; only the current day)
A gas day G runs from G 06:00 to G+1 06:00 (Berlin). Observed 03./04.12.2026: the first preliminary value of
gas day G appears shortly after 00:00 on G and is updated hourly until the gas day ends; the final table
contained gas day G-1 at 00:57 on G+1 (publication time of the final value not measured).

Usage (repository root):
    python scripts/data/fetch_the_gas.py                    # history 2025-10-01 .. yesterday -> CSV + manifest
    python scripts/data/fetch_the_gas.py --log-preliminary  # append the current preliminary rows to the log
Output: data/training/gas_the/the_gas_day_index.csv, manifest_the_gas.json, preliminary_log.csv
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "training" / "gas_the"
BASE = "https://api.tradinghub.eu/api/website/evoq/"
HEADERS = {"User-Agent": "kit-seminar-dayahead (python-requests)"}


def _get(endpoint: str, **params) -> list:
    r = requests.get(BASE + endpoint, params=params, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r.json()


def fetch_final(start: str, end: str) -> pd.DataFrame:
    rows = _get("GetAusgleichsenergieFinalTabelle", DatumStart=start, DatumEnde=end)
    d = pd.DataFrame(rows)
    d["gas_day"] = pd.to_datetime(d["gastag"]).dt.tz_localize(None).dt.normalize()
    d = d.drop_duplicates("gas_day").sort_values("gas_day")
    return d[["gas_day", "gastagesindex", "gastagesindexPlus", "gastagesindexMinus"]].rename(
        columns={"gastagesindex": "index_eur_mwh", "gastagesindexPlus": "index_plus", "gastagesindexMinus": "index_minus"})


def fetch_preliminary() -> pd.DataFrame:
    d = pd.DataFrame(_get("GetAusgleichsenergieVorlaeufigTabelle"))
    d = d[d["gastagesindex"].notna()]
    out = pd.DataFrame({"row_time_berlin": d["gastag"], "index_eur_mwh": d["gastagesindex"]})
    out.insert(0, "retrieved_utc", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return out


def save_history(start: str, end: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    d = fetch_final(start, end)
    path = OUT / "the_gas_day_index.csv"
    d.to_csv(path, index=False, date_format="%Y-%m-%d")
    full = pd.date_range(start, end)
    missing = [str(x.date()) for x in full.difference(pd.DatetimeIndex(d["gas_day"]))]
    man = {"source": "Trading Hub Europe, Gastagesindex final (" + BASE + "GetAusgleichsenergieFinalTabelle)",
           "start": start, "end": end, "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "rows": len(d), "days_missing": missing, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
           "note": "gas day G = G 06:00 .. G+1 06:00 Berlin; index in EUR/MWh"}
    (OUT / "manifest_the_gas.json").write_text(json.dumps(man, indent=1))
    print(f"wrote {path}: {len(d)} gas days {start}..{end}, missing {len(missing)}")
    return path


def log_preliminary() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "preliminary_log.csv"
    d = fetch_preliminary()
    d.to_csv(p, mode="a", header=not p.exists(), index=False)
    print(f"appended {len(d)} preliminary rows to {p}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--start", default="2025-10-01")
    ap.add_argument("--end", default=str((pd.Timestamp.now(tz="Europe/Berlin") - pd.Timedelta(days=1)).date()))
    ap.add_argument("--log-preliminary", action="store_true")
    a = ap.parse_args()
    log_preliminary() if a.log_preliminary else save_history(a.start, a.end)
