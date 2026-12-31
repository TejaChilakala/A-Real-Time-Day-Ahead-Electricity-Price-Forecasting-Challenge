"""Live forecast for the D-3 / D-2 cut-offs (LEAR 56/112/364 + pooled SQRA), Energy Arena payloads.

Run on the cut-off day R (Berlin) after the IFS 00 UTC run is complete (median 07:35 UTC,
max 8.58 h after run start in 425 runs), e.g. 09:00 Berlin; target day D = R + lead.

Steps (each timed and logged to results/live/<cutoff>/<D>/run_log.json):
 1. fetch   SDAC prices (ENTSO-E key), IFS oper + IFS-ENS run R (Google, fallback AWS)
 2. features rebuild the feature cache (pipeline.features.build + pipeline.features.exaa), check target row complete
            D-2 (decision 03.12./04.12.2026): EXAA price of D-1 (auction 10:15 on R) is an input. If it is
            missing for the target day, only the NN runs, without EXAA (no SQRA/ensemble), and a flag is logged.
 3. history LEAR forecasts for the 60 SQRA calibration days ending at R; missing days are
            computed with the backtest code (results/cutoff_backtest + results/live history)
 4. LEAR    target day, windows 56/112/364 in parallel (training ends at R = D-lead)
 5. SQRA    pooled, 60 published days ending at R, Arena quantiles, sorted
 6. NN      quantile MLP and point MLP (pipeline.nn.live, tuned configs, 5 seeds each); a failure
            is logged and does not stop the SQRA path
 7. ensemble quantile-wise mean of SQRA and NN quantiles, sorted
 8. payload per model (sqra, nn, ensemble), challenge 2 point / challenge 8 quantiles:
            sqra: SQRA median / SQRA quantiles; nn: point MLP (conditional mean, Arena scores RMSE) /
            quantile MLP; ensemble: mean of SQRA median and point MLP (D-1_12 from 16.12.2026:
            B6, see B6_CUTOFFS) / ensemble quantiles;
            saved as payload_<model>_<kind>.json; with --submit each model goes to its own Arena
            account (decision 04.12.2026: ensemble -> ENERGY_ARENA_API_KEY_ENSEMBLE, sqra ->
            ENERGY_ARENA_API_KEY_SQRA, nn -> ENERGY_ARENA_API_KEY_NN; keys from the environment or .env).
            A model/kind already submitted for this target (marker submitted_<model>_<kind>.json) is
            skipped, so a retry run never submits twice. Exit code 1 if any requested submission failed.
--check-done (retry task, decision Teja 05.12.2026): exit 0 if every requested model/kind already has its marker
            for the target of this run date (the main run succeeded), else exit 1; nothing is fetched or written.

Usage:
    python -m pipeline.operational.live_cutoff --cutoff D-3                 # today, no submission
    python -m pipeline.operational.live_cutoff --cutoff D-3 --backfill-only # prepare history only
    python -m pipeline.operational.live_cutoff --cutoff D-3 --run-date 2026-11-27 --skip-fetch  # replay
    python -m pipeline.operational.live_cutoff --cutoff D-3 --submit        # real submission, all 3 accounts
    python -m pipeline.operational.live_cutoff --cutoff D-3 --submit --models sqra   # only some accounts
    python -m pipeline.operational.live_cutoff --cutoff D-3 --lear-days 2026-12-05,2026-12-06  # precompute LEAR

If the IFS run cannot be fetched the script stops (no-weather fallback model not built yet).

D-1 fallbacks (decisions Teja 09.12.2026, docs/notion/umsetzung_d1.md section 7; times in schedule.py):
 R0  the cut-off's own new information is missing (weather run of R incl. the 00 UTC fallback, day-ahead load at
     11, EXAA at 12, or any other input that cannot be filled): the main run submits nothing and leaves it to the
     retry; the last chance (retry, or a run after the retry time) submits the payloads of the latest predecessor
     cut-off that has them for the same delivery day (schedule.PREDECESSOR: D-2 -> 07 -> 08 -> 09 -> 10 -> 11 -> 12).
     --fallback-only does only this (phase 1: the D-1_10 track; on the VM also when the global lock stays busy).
     A model/kind that could not be computed (e.g. an NN error) gets the predecessor payload at the last chance too.
 R2  MaxBex at 11/12 and the day-ahead load at 12 missing for the delivery day: filled with the values of the
     previous delivery day (R), flagged.
     Week-ahead load at 11/12 missing (27.12.2026: nothing published on the holiday 25.12.): filled with the latest
     published value of the same weekday, on public holidays of the last Sunday, flagged. 08-10 stay with R0: there it
     is the only load information and the substitute moves the forecast too much (docs section 7.10).
 weather  cut-off run missing: next older run of the same model, 06 -> 03 -> 00 UTC (00 UTC fetched only then).
 night model  prefit training rows changed: refit only if 1.5 x the expected fit time ends before the retry (main
     run) or 5 min before the deadline (last chance); otherwise the night model is used and flagged.
"""

from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ProcessPoolExecutor  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pipeline.features import build as fb  # noqa: E402
from pipeline.features import exaa as fx  # noqa: E402
from pipeline.features import icon_d1  # noqa: E402  (registers D-1_07/08/09)
from pipeline.lear import cutoff_backtest as cb  # noqa: E402
from pipeline.operational import prefit as pf  # noqa: E402
from pipeline.operational import schedule as sch  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
LIVE = REPO / "results" / "live"
BERLIN = ZoneInfo("Europe/Berlin")
CUTOFF_TIME = (12, 0)


def cutoff_time(cutoff: str) -> tuple[int, int]:
    """Submission deadline (Berlin) on the run day: 12:00 for D-3/D-2, the cut-off clock for D-1 (07 ... 12)."""
    if cutoff in sch.DEADLINE:
        return sch.DEADLINE[cutoff]
    return (icon_d1.D1[cutoff].clock, 0) if icon_d1.is_d1(cutoff) else CUTOFF_TIME


class NeedFallback(Exception):
    """An input of the cut-off is missing and cannot be filled: rule R0 (predecessor payloads at the last chance)."""
# No submission buffer (decision 04.12.2026): submit until the cut-off itself. The 10-min availability rule
# (02.12.) concerns when input data were published, not when the forecast is uploaded.
MODELS = ("sqra", "nn", "ensemble")
ACCOUNT_KEYS = {"ensemble": "ENERGY_ARENA_API_KEY_ENSEMBLE", "sqra": "ENERGY_ARENA_API_KEY_SQRA",
                "nn": "ENERGY_ARENA_API_KEY_NN"}


def env_value(name: str) -> str:
    """Environment variable, else the value in the repository's .env (never logged)."""
    v = os.environ.get(name, "").strip()
    if v:
        return v
    f = REPO / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            k, sep, val = line.partition("=")
            if sep and k.strip() == name:
                return val.strip().strip('"').strip("'")
    return ""
QCOLS = ["q0.025", "q0.250", "q0.500", "q0.750", "q0.975"]


# Ensemble point forecast B6 (Teja 16.12.2026, docs/notion/umsetzung_d1.md 5.10-5.12): mean of the quantile-NN median,
# the mean of the 3 LEAR windows and the EXAA price of the same MTU; on days with a stale EXAA auction (age >= 2) without
# EXAA. Other cut-offs keep the mean of the SQRA median and the point NN.
B6_CUTOFFS = {"D-1_12"}


def ensemble_point_b6(qn_median: pd.Series, lear_mean: pd.Series, target: pd.Timestamp) -> tuple[pd.Series, dict]:
    """B6 for the target day (index delivery_date x mtu, 1-based MTU as in the forecasts). Raises ValueError if the
    EXAA price of an MTU is missing (the caller then keeps the old ensemble rule and flags it)."""
    lear_mean = lear_mean.reindex(qn_median.index)
    if lear_mean.isna().any():
        raise ValueError("B6: LEAR mean missing for some MTUs")
    age = int(fx.auction_age(pd.DatetimeIndex([target]))[0])
    if age >= 2:
        return (qn_median + lear_mean) / 2, {"exaa_age": age, "members": "quantile-NN median + LEAR mean"}
    m = fx.exaa_canonical()
    mtu0 = qn_median.index.get_level_values(1).to_numpy().astype(int) - 1
    if target not in m.index or mtu0.max() >= m.shape[1]:
        raise ValueError(f"B6: EXAA price of {target.date()} not available per MTU")
    exaa = pd.Series(m.loc[target].to_numpy()[mtu0], index=qn_median.index)
    if exaa.isna().any():
        raise ValueError(f"B6: EXAA price of {target.date()} incomplete")
    return (qn_median + lear_mean + exaa) / 3, {"exaa_age": age, "members": "quantile-NN median + LEAR mean + EXAA"}


def ensemble(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """Quantile-wise mean of two forecasts in SQRA format, rows sorted (monotone quantiles)."""
    e = (a[QCOLS] + b.reindex(a.index)[QCOLS]) / 2
    e[QCOLS] = np.sort(e[QCOLS].to_numpy(), axis=1)
    return e.assign(y_true=a["y_true"])


class Log:
    def __init__(self):
        self.t0 = time.perf_counter()
        self.steps: list[dict] = []
        self.flags: list[str] = []

    def step(self, name: str, **info):
        rec = {"step": name, "t_s": round(time.perf_counter() - self.t0, 1), **info}
        self.steps.append(rec)
        print(f"[{rec['t_s']:7.1f}s] {name} {info if info else ''}", flush=True)


def _py(script: str, *args: str) -> int:
    return subprocess.call([sys.executable, str(REPO / "scripts" / "data" / script), *args], cwd=REPO)


def fetch_weather(script: str, start: str, end: str, log: Log, serial: tuple[str, ...]) -> int:
    """Run a weather download; on a non-zero exit code retry once single-threaded and flag it.
    Reason (06.12.2026): the IFS-ENS download crashed natively (0xC0000409, eccodes in 12 threads) in 2 of 3 runs
    on the VM; the serial run worked (728 s for 1 800 fields). Returns the exit code of the last attempt."""
    rc = _py(script, "--start", start, "--end", end)
    if rc == 0:
        return 0
    log.flags.append(f"{script} exit code {rc} (0x{rc & 0xFFFFFFFF:08X}); retried single-threaded")
    rc = _py(script, "--start", start, "--end", end, *serial)
    log.step("weather retry", script=script, returncode=rc)
    if rc:
        log.flags.append(f"{script} single-threaded retry failed, exit code {rc}")
    return rc


def exaa_source(day: pd.Timestamp) -> str | None:
    """Where the stored EXAA prices of a delivery day come from: "entsoe", "exaa.at" (backup) or None (no prices)."""
    p = pd.read_csv(fx.EXAA_CSV)
    p = p[p.timestamp_berlin.str[:10] == str(day.date())]
    if p.empty:
        return None
    return str(p["source"].iloc[0]) if "source" in p.columns else "entsoe"


def fetch_exaa(run: pd.Timestamp, log: Log) -> None:
    """EXAA prices up to delivery day R+1 (auction 10:15 on R); logs the fetch time and the completeness of R+1,
    so the ENTSO-E publication time of EXAA (not measured so far) is documented by the live runs."""
    rc = _py("fetch_entsoe_prices.py", "--only", "exaa", "--start",
             (run - pd.Timedelta(days=10)).strftime("%Y-%m-%d"), "--end", (run + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))
    fx.exaa_canonical.cache_clear()
    m = fx.exaa_canonical()
    nxt = run + pd.Timedelta(days=1)
    ok = bool(nxt in m.index and np.isfinite(m.loc[nxt].to_numpy(float)).all())
    log.step("fetch EXAA", returncode=rc, fetched_at=datetime.now(BERLIN).isoformat(timespec="seconds"),
             delivery_day=str(nxt.date()), complete=ok, source=(src := exaa_source(nxt)))
    if rc:
        log.flags.append("EXAA fetch failed")
    if ok and src == "exaa.at":
        log.flags.append(f"EXAA of {nxt.date()} missing at ENTSO-E, taken from exaa.at")


def fetch(run: pd.Timestamp, log: Log, cutoff: str = "D-3") -> None:
    """Catch up prices and IFS runs from the last stored run up to R."""
    r = run.strftime("%Y-%m-%d")
    rc = _py("fetch_entsoe_prices.py", "--only", "sdac", "--start",
             (run - pd.Timedelta(days=10)).strftime("%Y-%m-%d"), "--end", r)
    log.step("fetch prices", returncode=rc)
    if rc:
        log.flags.append("price fetch failed")
    if fx.exaa_lags(cutoff):
        fetch_exaa(run, log)
    runs = sorted(p.name[:8] for p in (fb.DATA / "ifs_oper" / "0p25").glob("20*/*") if (p / "manifest.json").exists())
    start = min((pd.Timestamp(runs[-1]) + pd.Timedelta(days=1)) if runs else run, run).strftime("%Y-%m-%d")
    rc1 = fetch_weather("fetch_ifs_google.py", start, r, log, serial=("--workers", "1"))
    rc2 = fetch_weather("fetch_ifs_ens_google.py", start, r, log,
                        serial=("--runs-parallel", "1", "--fields-parallel", "1"))
    log.step("fetch IFS", start=start, end=r, rc_oper=rc1, rc_ens=rc2)
    # Gas day index (variable 18): final history, then the running preliminary values (gas day R-1 ends 06:00).
    rc3 = _py("fetch_the_gas.py")
    rc4 = _py("fetch_the_gas.py", "--log-preliminary")
    log.step("fetch gas", rc_final=rc3, rc_preliminary=rc4)
    if rc3 or rc4:
        log.flags.append("gas fetch failed (features fall back to the latest earlier gas day, max. 3 days)")


def fetch_d1(run: pd.Timestamp, log: Log, cutoff: str, prefit: bool = False) -> None:
    """D-1: SDAC prices, gas, ICON-D2 03/06 UTC runs of R and R-1 from DWD Open Data (R-1: training row of R and
    the previous-day weather of dwind), and the week-ahead load for D-1_08/09 (E2)."""
    r = run.strftime("%Y-%m-%d")
    rc = _py("fetch_entsoe_prices.py", "--only", "sdac", "--start",
             (run - pd.Timedelta(days=10)).strftime("%Y-%m-%d"), "--end", r)
    log.step("fetch prices", returncode=rc)
    if rc:
        log.flags.append("price fetch failed")
    rc = _py("fetch_icon_d2_dwd.py", "--day", r, "--hours", "03,06", "--catch-up")
    log.step("fetch ICON-D2 (DWD)", returncode=rc, fetched_at=datetime.now(BERLIN).isoformat(timespec="seconds"))
    if not prefit:  # weather fallback (Teja 09.12.2026): the 00 UTC run of R only if no newer run of R is usable
        icon_d1.run_status.cache_clear()

        def usable(h):
            return icon_d1.run_file(run, h).exists() and \
                icon_d1.run_status().get(("det", f"{run:%Y%m%d}_{h}"), "ok") == "ok"
        hours = icon_d1.live_hours(cutoff, run)
        newer = [h for h in hours if h != "00"]
        if "00" in hours and not any(usable(h) for h in newer):
            rc0 = _py("fetch_icon_d2_dwd.py", "--day", r, "--hours", "00")
            log.step("fetch ICON-D2 00 UTC (fallback)", returncode=rc0,
                     missing_runs=[f"{run:%Y%m%d}_{h}" for h in newer],
                     fetched_at=datetime.now(BERLIN).isoformat(timespec="seconds"))
        icon_d1.run_status.cache_clear()
    c1 = icon_d1.D1[cutoff]
    if c1.day_load:  # D-1_10/11/12 (08.12.2026): day-ahead load forecast of R+1 (and the days since the last fetch)
        rcs = {a: _py("fetch_entsoe_load.py", "--only", f"day_{a}") for a in icon_d1.LOAD_AREAS}
        icon_d1.day_load_canonical.cache_clear()
        log.step("fetch day-ahead load", returncodes=rcs, fetched_at=datetime.now(BERLIN).isoformat(timespec="seconds"))
        if any(rcs.values()):
            log.flags.append("day-ahead load fetch failed")
    if c1.maxbex:  # JAO Core MaxBex / net positions up to delivery day R+1 (merged into the CSV)
        fetch_maxbex(run, log)
    if c1.exaa_d:  # EXAA of R+1 (auction 10:15 on R)
        fetch_exaa(run, log)
    if cutoff in icon_d1.WEEK_LOAD:
        rc = _py("fetch_entsoe_load.py", "--only", "week_DE_LU")
        log.step("fetch week load", returncode=rc)
        if rc:
            log.flags.append("week load fetch failed")
    rc3 = _py("fetch_the_gas.py")
    rc4 = _py("fetch_the_gas.py", "--log-preliminary")
    log.step("fetch gas", rc_final=rc3, rc_preliminary=rc4)
    if rc3 or rc4:
        log.flags.append("gas fetch failed (features fall back to the latest earlier gas day, max. 3 days)")


def fetch_maxbex(run: pd.Timestamp, log: Log) -> None:
    """JAO Core MaxBex / max. net positions up to delivery day R+1, merged into the CSV; logs the fetch time and
    whether R+1 is complete (publication time of MaxBex at D-1, lastModifiedOn 09:50-09:52 so far)."""
    rc = _py("fetch_jao_maxbex.py", "--start", (run - pd.Timedelta(days=10)).strftime("%Y-%m-%d"),
             "--end", (run + pd.Timedelta(days=1)).strftime("%Y-%m-%d"), "--merge")
    icon_d1.maxbex_canonical.cache_clear()
    nxt = run + pd.Timedelta(days=1)
    try:
        ok = bool(all(nxt in m.index and np.isfinite(m.loc[nxt].to_numpy(float)).all()
                      for m in icon_d1.maxbex_canonical().values()))
    except Exception:  # noqa: BLE001
        ok = False
    log.step("fetch MaxBex", returncode=rc, fetched_at=datetime.now(BERLIN).isoformat(timespec="seconds"),
             delivery_day=str(nxt.date()), complete=ok)
    if rc:
        log.flags.append("MaxBex fetch failed")


def fill_previous_day(frame_live: pd.DataFrame, frame: pd.DataFrame, target: pd.Timestamp, log: Log) -> pd.DataFrame:
    """dwind needs the weather of delivery day target-1 in the live table. If the cut-off run of the previous day
    is missing there (e.g. DWD fetch outage, DWD keeps runs ~24 h), take that day's row from the training table
    (its 06/03 UTC run of target-2, public long before today's cut-off). Flagged; live runs only (08.12.2026)."""
    prev = target - pd.Timedelta(days=1)
    days_live = pd.DatetimeIndex(frame_live.index.get_level_values(0))
    days_train = pd.DatetimeIndex(frame.index.get_level_values(0))
    if (days_live == prev).any() or not (days_train == prev).any():
        return frame_live
    rows = frame[days_train == prev].copy()
    rows["cutoff"] = frame_live["cutoff"].iloc[0]
    log.flags.append(f"previous-day weather for dwind ({prev.date()}) from the training run "
                     f"{rows['weather_run'].iloc[0]} (cut-off run missing)")
    return pd.concat([frame_live, rows[frame_live.columns]]).sort_index()


# Rule R2 (decision Teja 09.12.2026): inputs that are not the cut-off's own new information are filled with the
# values of the previous delivery day if they are missing for the target. 11 Uhr: MaxBex (its new information is the
# day-ahead load, phase 2 order 09 -> 10 MaxBex -> 11 load -> 12 EXAA); 12 Uhr: MaxBex and the day-ahead load.
FILL_PREVIOUS_DAY = {"D-1_11": ("maxbex",), "D-1_12": ("maxbex", "day_load")}
FILL_COLUMNS = {"maxbex": ("maxbex_imp", "maxbex_exp", "netpos_min", "netpos_max"), "day_load": ("load_de", "load_nb")}


def previous_day_values(group: str, day: pd.Timestamp, mtus: np.ndarray) -> dict[str, np.ndarray]:
    """Values of `day` (per MTU 1..96) from the raw canonical matrices: MaxBex aggregates or the day-ahead load."""
    days = pd.DatetimeIndex([day] * len(mtus))
    mtu0 = np.asarray(mtus, int) - 1
    if group == "maxbex":
        return {k: icon_d1._lookup(m, days, mtu0) for k, m in icon_d1.maxbex_canonical().items()}
    dl = icon_d1.day_load_canonical()
    return {"load_de": icon_d1._lookup(dl["DE_LU"], days, mtu0),
            "load_nb": sum(icon_d1._lookup(dl[a], days, mtu0) for a in ("FR", "NL", "AT"))}


def fill_from_previous_day(cutoff: str, frames: list[pd.DataFrame], target: pd.Timestamp, log: Log) -> None:
    """Rule R2 in place on the training and the live table: NaN values of the target row in the groups of
    FILL_PREVIOUS_DAY[cutoff] are replaced by the previous delivery day's values (flagged per group)."""
    prev = target - pd.Timedelta(days=1)
    for group in FILL_PREVIOUS_DAY.get(cutoff, ()):
        cols = [c for c in FILL_COLUMNS[group] if all(c in f.columns for f in frames)]
        filled = 0
        for f in frames:
            sel = pd.DatetimeIndex(f.index.get_level_values(0)) == target
            if not sel.any() or not f.loc[sel, cols].isna().to_numpy().any():
                continue
            vals = previous_day_values(group, prev, f.index.get_level_values("mtu")[sel].to_numpy())
            for c in cols:
                cur = f.loc[sel, c].to_numpy(float)
                new = np.where(np.isnan(cur), vals[c], cur)
                filled += int(np.isnan(cur).sum() - np.isnan(new).sum())
                f.loc[sel, c] = new
        if filled:
            log.flags.append(f"R2: {group} of {target.date()} missing, filled with {prev.date()} ({filled} values)")


WEEK_LOAD_COLUMNS = ["load_week_min", "load_week_max"]
WEEK_LOAD_FILL = ("D-1_11", "D-1_12")
WEEK_LOAD_MAX_WEEKS = 4  # older reference days are not used (rule R0 then applies as before)


def week_load_reference(week: pd.DataFrame, target: pd.Timestamp) -> pd.Timestamp | None:
    """Delivery day whose week-ahead load replaces a missing one (27.12.2026): the latest day before `target` with
    complete values, at most WEEK_LOAD_MAX_WEEKS back, that is the same weekday and no nationwide holiday; for a
    holiday target the latest Sunday (a holiday has the load profile of a Sunday)."""
    import holidays
    de = holidays.Germany(years=[target.year - 1, target.year])
    weekday = 6 if target.date() in de else target.dayofweek
    for back in range(1, 7 * WEEK_LOAD_MAX_WEEKS + 1):
        day = target - pd.Timedelta(days=back)
        if day.dayofweek != weekday or (weekday != 6 and day.date() in de) or day not in week.index:
            continue
        if np.isfinite(week.loc[day, WEEK_LOAD_COLUMNS].to_numpy(float)).all():
            return day
    return None


def fill_week_load(cutoff: str, frames: list[pd.DataFrame], target: pd.Timestamp, log: Log) -> None:
    """Rule R2 for the week-ahead load, in place on the training and the live table: only NaN values of the target
    row are replaced, so a published value is never touched and past days without a value stay out of the training."""
    if cutoff not in WEEK_LOAD_FILL:
        return
    rows = [(f, pd.DatetimeIndex(f.index.get_level_values(0)) == target) for f in frames]
    rows = [(f, sel) for f, sel in rows if sel.any() and f.loc[sel, WEEK_LOAD_COLUMNS].isna().to_numpy().any()]
    if not rows:
        return
    week = fb.week_load()
    ref = week_load_reference(week, target)
    if ref is None:
        return
    for f, sel in rows:
        for c in WEEK_LOAD_COLUMNS:
            f.loc[sel, c] = f.loc[sel, c].fillna(float(week.at[ref, c]))
    log.flags.append(f"R2: week load of {target.date()} missing, filled with {ref.date()} "
                     f"(min {week.at[ref, 'load_week_min'] / 1000:.1f}, max {week.at[ref, 'load_week_max'] / 1000:.1f} GW)")


WEEK_LOAD_DROP = ("D-1_09", "D-1_10", "D-1_11", "D-1_12")  # not 08: without the week-ahead load it is D-1_07 (E2)


def week_load_published(target: pd.Timestamp) -> bool:
    week = fb.week_load()
    return target in week.index and bool(np.isfinite(week.loc[target, WEEK_LOAD_COLUMNS].to_numpy(float)).all())


def without_week_load(cutoff: str, target: pd.Timestamp, night: bool) -> bool:
    """Rule R1 (Teja 28.12.2026): no week-ahead load published for the target -> the models of this cut-off are
    fitted and applied without its two columns. ENTSO-E publishes it once a week, so the night training already knows
    and fits this variant instead of the regular one. Later runs follow the stored night models, whatever was
    published since (a switch would need a LEAR refit before the cut-off); without night models the data decide."""
    if cutoff not in WEEK_LOAD_DROP:
        return False
    if not night:
        for name in ("nn_point", "nn_quantile"):
            b = pf.load(pf.model_dir(cutoff, target) / f"{name}.pkl")
            if b is not None:
                return not set(WEEK_LOAD_COLUMNS) & set(b["cols"])
    return not week_load_published(target)


def missing_inputs(frame_live: pd.DataFrame, target: pd.Timestamp) -> list[str]:
    """Columns of the target row (live table) that are not finite, grouped by data source for the log."""
    rows = frame_live[pd.DatetimeIndex(frame_live.index.get_level_values(0)) == target]
    if rows.empty:
        return ["weather (no row)"]
    num = rows.select_dtypes("number")
    bad = [c for c in num.columns if c != "price" and not np.isfinite(num[c].to_numpy(float)).all()]
    groups = {"week load": ("load_week",), "day-ahead load": ("load_de", "load_nb"),
              "MaxBex": ("maxbex", "netpos"), "EXAA": ("exaa",), "price lags": ("price_lag",), "gas": ("gas",),
              "weather": ("ws_", "rad_", "t2m")}
    out = sorted({g for c in bad for g, pre in groups.items() if c.startswith(pre)})
    if not out and not bad:  # the row itself is complete: LEAR's dwind needs the previous delivery day as well
        prev = target - pd.Timedelta(days=1)
        if not (pd.DatetimeIndex(frame_live.index.get_level_values(0)) == prev).any():
            return [f"previous-day weather for dwind (no row for {prev.date()})"]
        return ["unknown (target row dropped in daily_matrix)"]
    return out or bad


def check_inputs_d1(run: pd.Timestamp, cutoff: str, frame_live: pd.DataFrame, target: pd.Timestamp,
                    log: Log) -> None:
    """The live table must hold the target with weather of run day R: the cut-off's run, or (fallback) the next
    older run (06 -> 03 -> 00 UTC), which is flagged. No run of R at all: rule R0."""
    want = f"{run:%Y%m%d}_{icon_d1.live_hour(cutoff, run)}"
    rows = frame_live[pd.DatetimeIndex(frame_live.index.get_level_values(0)) == target]
    if rows.empty:
        raise NeedFallback(f"ICON-D2 run of {run.date()} missing or incomplete (wanted {want}, also no older run "
                           "of the same day)")
    used = str(rows["weather_run"].iloc[0])
    if used != want:
        log.flags.append(f"ICON-D2 run {want} missing: fallback to the older run {used}")
    log.step("inputs ok", weather_run=used)


def check_inputs(run: pd.Timestamp, log: Log) -> None:
    oper = fb.ifs_run_dir(run) / "manifest.json"
    ens = fb.ens_run_file(run)
    missing = [str(p) for p in (oper, ens) if not p.exists()]
    if missing:
        raise SystemExit(f"IFS run {run.date()} incomplete: {missing}. No-weather fallback not built yet; stop.")
    log.step("inputs ok", ifs_run=str(run.date()))


# Backtest run whose LEAR forecasts feed the live SQRA calibration. It must use the same LEAR design as the
# live model (04.12.2026: v2 = 991 columns + gas, LEAR_GAS = True); v1 in the main folder has no gas.
# D-2 v3 (04.12.2026): v2 + EXAA + dwind (cb.LEAR_DWIND); D-2 v2 (without dwind) is kept for reference.
# D-1 (07.12.2026): backtest 01.09.-06.12. in results/cutoff_backtest/<cutoff> (scripts/analysis/run_d1_backtests.sh).
LEAR_BACKTEST_TAG = {"D-3": "v2", "D-2": "v3", **{c: "" for c in icon_d1.D1}}


def lear_backtest_dir(cutoff: str) -> Path:
    d = cb.OUT / cutoff / LEAR_BACKTEST_TAG.get(cutoff, "v2")
    meta = json.loads((d / "meta.json").read_text())
    if bool(meta.get("gas", False)) != cb.LEAR_GAS:
        raise RuntimeError(f"LEAR backtest {d} gas={meta.get('gas')} differs from live LEAR_GAS={cb.LEAR_GAS}; stop.")
    if bool(meta.get("dwind", False)) != (cutoff in cb.LEAR_DWIND):
        raise RuntimeError(f"LEAR backtest {d} dwind={meta.get('dwind')} differs from live LEAR_DWIND; stop.")
    if bool(meta.get("week_load", False)) != (cutoff in icon_d1.WEEK_LOAD):
        raise RuntimeError(f"LEAR backtest {d} week_load={meta.get('week_load')} differs from live; stop.")
    return d


def lear_history(cutoff: str) -> dict[int, pd.DataFrame]:
    """Backtest + live LEAR forecasts per window (live overrides backtest)."""
    out = {}
    bt = lear_backtest_dir(cutoff)
    for w in cb.MEMBERS:
        parts = []
        for f in (bt / f"lear_d{w}.csv", LIVE / cutoff / f"lear_d{w}.csv"):
            if f.exists():
                parts.append(pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]))
        h = pd.concat(parts) if parts else pd.DataFrame(columns=["y_pred", "y_true"])
        out[w] = h[~h.index.duplicated(keep="last")].sort_index()
    return out


def _lear_job(args):
    """One (window, day) LEAR fit; sklearn ConvergenceWarnings (collinear regressors, early stop of the LARS path
    at tiny alpha) are counted instead of printed, so the VM log stays readable (decision 04.12.2026)."""
    import warnings
    from sklearn.exceptions import ConvergenceWarning
    X, Y, days, w, lead, *rest = args  # rest: X_live (D-1 run mix)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ConvergenceWarning)
        fc, *_ = cb._run_chunk((X, Y, days, w, lead, *rest))
    n = sum(issubclass(c.category, ConvergenceWarning) for c in caught)
    for c in caught:  # anything else is shown as usual
        if not issubclass(c.category, ConvergenceWarning):
            warnings.showwarning(c.message, c.category, c.filename, c.lineno)
    return w, fc, n


LEAR_WARNINGS = {"n": 0}


def run_lear_days(X, Y, days: list, lead: int, jobs: int, X_live=None) -> dict[int, pd.DataFrame]:
    """LEAR for the given days and all windows; jobs spread over (window, day) pairs.
    X_live (D-1): forecast-day rows from the cut-off's own weather run, as in the backtest."""
    tasks = [(X, Y, [d], w, lead, *([X_live] if X_live is not None else [])) for w in cb.MEMBERS for d in days]
    res: dict[int, list] = {w: [] for w in cb.MEMBERS}
    with ProcessPoolExecutor(max(1, min(jobs, len(tasks)))) as ex:
        for w, fc, n in ex.map(_lear_job, tasks):
            res[w].append(fc)
            LEAR_WARNINGS["n"] += n
    return {w: pd.concat(v).sort_index() for w, v in res.items() if v}


def append_live(cutoff: str, new: dict[int, pd.DataFrame]) -> None:
    (LIVE / cutoff).mkdir(parents=True, exist_ok=True)
    for w, fc in new.items():
        f = LIVE / cutoff / f"lear_d{w}.csv"
        old = pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]) if f.exists() else None
        allf = fc if old is None else pd.concat([old, fc])
        allf[~allf.index.duplicated(keep="last")].sort_index().to_csv(f)


def fetch_training(run: pd.Timestamp, log: Log, cutoff: str = "D-3") -> None:
    """Night fetch for --prefit: prices and gas only (the IFS run of R is not out before ~09:10 Berlin)."""
    r = run.strftime("%Y-%m-%d")
    rc = _py("fetch_entsoe_prices.py", "--only", "sdac", "--start",
             (run - pd.Timedelta(days=10)).strftime("%Y-%m-%d"), "--end", r)
    if fx.exaa_lags(cutoff):  # training rows need EXAA up to delivery day R (auction R-1)
        rc = rc or _py("fetch_entsoe_prices.py", "--only", "exaa", "--start",
                       (run - pd.Timedelta(days=10)).strftime("%Y-%m-%d"), "--end", r)
    rc3 = _py("fetch_the_gas.py")
    rc4 = _py("fetch_the_gas.py", "--log-preliminary")
    log.step("fetch (prefit)", prices=rc, gas_final=rc3, gas_preliminary=rc4)
    if rc or rc3:
        log.flags.append("prefit fetch failed")


def nn_frame(cutoff: str, frame: pd.DataFrame, kind: str, target: pd.Timestamp | None = None,
             frame_live: pd.DataFrame | None = None):
    """Training frame, columns, config, config source and the frame holding the target row (D-1: live table)."""
    from pipeline.nn import live as nn_live
    from pipeline.nn.features import apply_config, compact_frame
    cfg, source = nn_live.tuned_config(cutoff, kind)
    cfg = nn_live.without_exaa(cfg, frame)  # EXAA fallback: level='exaa' -> 'd'
    # the table this run built, not the cache on disk: a parallel run that fetched new data in between made the
    # cache "stale" and stopped the D-1_07 night training on 09.12.2026 (identical content, same fingerprint)
    compact = compact_frame(cutoff, frame=frame)
    compact_live = compact_frame(cutoff, frame=frame_live) if frame_live is not None else compact
    cfg = nn_live.without_dwind(cfg, compact_live, target)  # dwind fallback (only with a target, not in the prefit)
    cfg = nn_live.without_spread(cfg, compact_live, target)  # EXAA spread fallback (D-1_12, 16.12.2026)
    f, cols = apply_config(compact, cfg)
    f_live = apply_config(compact_live, cfg)[0] if frame_live is not None else f
    return f, cols, cfg, source, f_live


def prefit_models(cutoff: str, frame: pd.DataFrame, X, Y, target: pd.Timestamp, lead: int, jobs: int,
                  log: Log, only_missing: bool = False) -> None:
    """Night run: fit LEAR (3 windows) and both NN models for `target` and store them (pipeline.operational.prefit).
    only_missing (preparation run, D-1_10 at 09:05, Teja 09.12.2026): keep every stored model whose training rows
    (and NN columns/configuration) are unchanged; fit only the missing or outdated ones."""
    from pipeline.nn.backtest import SEEDS
    d = pf.model_dir(cutoff, target)
    tz_target = target.tz_localize(cb.TZ)
    t0 = time.perf_counter()
    windows = list(cb.MEMBERS)
    if only_missing:
        def fresh(w):
            b = pf.load(d / f"lear_d{w}.pkl")
            return b is not None and b["fingerprint"] == pf.fingerprint(*pf.lear_train_rows(X, Y, tz_target, w, lead))
        windows = [w for w in windows if not fresh(w)]
    with ProcessPoolExecutor(max(1, min(jobs, max(1, len(windows))))) as ex:
        for b in ex.map(pf._fit_lear_job, [(X, Y, tz_target, w, lead) for w in windows]):
            pf.save(d / f"lear_d{b['window']}.pkl", b)
    log.step("prefit LEAR", windows=windows, kept=[w for w in cb.MEMBERS if w not in windows],
             seconds=round(time.perf_counter() - t0, 1))
    for kind in ("point", "quantile"):
        t0 = time.perf_counter()
        f, cols, cfg, source, _ = nn_frame(cutoff, frame, kind)
        if only_missing:
            b = pf.load(d / f"nn_{kind}.pkl")
            X_nn, y_nn, _ = pf.nn_train_rows(f, cols, target, lead)
            if b is not None and b["cols"] == cols and b["cfg"] == cfg.as_dict() \
                    and b["fingerprint"] == pf.fingerprint(X_nn.assign(_y=y_nn)):
                log.step(f"prefit NN {kind}", kept=True)
                continue
        b = pf.fit_nn(f, cols, cfg, target, lead, SEEDS)
        b["config_from"] = source
        pf.save(d / f"nn_{kind}.pkl", b)
        log.step(f"prefit NN {kind}", seconds=round(time.perf_counter() - t0, 1), best_epochs=b["best_epochs"],
                 n_train_rows=b["n_train_rows"])


def refit_allowed(kind: str, budget_end: datetime | None) -> bool:
    """Night-model rule (Teja 09.12.2026): refit only if 1.5 x the expected fit time ends before budget_end
    (None = no time limit, e.g. a replay of a past day)."""
    return budget_end is None or sch.can_refit(kind, datetime.now(BERLIN), budget_end)


def lear_target(cutoff: str, X, Y, tz_target, lead: int, jobs: int, log: Log, X_live=None,
                budget_end: datetime | None = None) -> dict:
    """LEAR forecasts of the target day: prefitted bundle if its training rows are unchanged; if they changed, fit
    now when there is time (refit_allowed), else use the night model (flagged). X_live (D-1): the target row comes
    from the cut-off's own weather run."""
    target = tz_target.tz_localize(None)
    X_te = (X if X_live is None else X_live).loc[[tz_target]]
    fc, todo = {}, []
    refit = refit_allowed("lear", budget_end)
    for w in cb.MEMBERS:
        b = pf.load(pf.model_dir(cutoff, target) / f"lear_d{w}.pkl")
        if b is not None and b["fingerprint"] == pf.fingerprint(*pf.lear_train_rows(X, Y, tz_target, w, lead)):
            fc[w] = pf.predict_lear(b, X_te)
        elif b is not None and not refit and list(b["X_tr"].columns) == list(X_te.columns):
            fc[w] = pf.predict_lear(b, X_te)
            log.flags.append(f"LEAR {w}: prefit training rows changed; night model used (no time to refit before "
                             f"{budget_end:%H:%M})")
        else:
            todo.append(w)
            log.flags.append(f"LEAR {w}: {'no prefit model' if b is None else 'prefit training rows changed'}; fit now")
    if todo:
        tasks = [(X, Y, [tz_target], w, lead, *([X_live] if X_live is not None else [])) for w in todo]
        with ProcessPoolExecutor(max(1, min(jobs, len(tasks)))) as ex:
            for w, f_, n in ex.map(_lear_job, tasks):
                fc[w] = f_
                LEAR_WARNINGS["n"] += n
    log.step("LEAR source", prefit=[w for w in cb.MEMBERS if w not in todo], fitted_now=todo)
    return fc


def nn_target(cutoff: str, frame: pd.DataFrame, target: pd.Timestamp, lead: int, kind: str, log: Log,
              frame_live: pd.DataFrame | None = None, budget_end: datetime | None = None):
    """NN forecast of the target day: prefitted seeds if their training rows are unchanged; if only the training rows
    changed (same columns and configuration), fit now when there is time, else use the night model (flagged)."""
    from pipeline.nn import live as nn_live
    b = pf.load(pf.model_dir(cutoff, target) / f"nn_{kind}.pkl")
    if b is not None:
        f, cols, cfg, source, f_live = nn_frame(cutoff, frame, kind, target, frame_live)
        X, y, _ = pf.nn_train_rows(f, cols, target, lead)
        same_model = b["cols"] == cols and b["cfg"] == cfg.as_dict()
        same_rows = same_model and b["fingerprint"] == pf.fingerprint(X.assign(_y=y))
        stale_ok = same_model and not same_rows and not refit_allowed(f"nn {kind}", budget_end)
        if same_rows or stale_ok:
            if (pd.DatetimeIndex(f_live.index.get_level_values(0)) == target).sum() == 0:
                raise ValueError(f"NN: target {target.date()} has incomplete compact features")
            mean, seeds = pf.predict_nn(b, f_live, target)
            col = "y_pred" if kind == "point" else "q0.500"
            if stale_ok:
                log.flags.append(f"NN {kind}: prefit training rows changed; night model used (no time to refit "
                                 f"before {budget_end:%H:%M})")
            return mean, {"source": "prefit" if same_rows else "prefit (stale)", "config_from": source,
                          "best_epochs": b["best_epochs"], "n_train_rows": b["n_train_rows"],
                          "seed_sd_mean": round(float(seeds.groupby(level=["delivery_date", "mtu"])[col].std().mean()), 2)}
        if not cfg.dwind and nn_live.tuned_config(cutoff, kind)[0].dwind:
            log.flags.append(f"NN {kind}: dwind of the target day missing, model without dwind")
        log.flags.append(f"NN {kind}: prefit model does not match (config or training rows); fit now")
    else:
        log.flags.append(f"NN {kind}: no prefit model; fit now")
    q, info = nn_live.forecast(cutoff, frame, target, lead, kind=kind, frame_live=frame_live)
    return q, {"source": "fitted now", **info}


def submissions_missing(out: Path, models: str) -> list[str]:
    """Model/kind pairs of this target without a submission marker (submitted_<model>_<kind>.json)."""
    return [f"{m} {k}" for m in models.split(",") for k in ("point", "quantile")
            if not (out / f"submitted_{m}_{k}.json").exists()]


LAST_CHANCE_MIN = 25  # without a schedule entry: a run this close to the cut-off has no retry after it


def last_chance(final_attempt: bool, now: datetime, run, cutoff: str = "D-2") -> bool:
    """True if this run must submit a fallback itself: the retry task, or a run at/after the retry time of the
    schedule (schedule.py, 09.12.2026); cut-offs without a schedule entry: within LAST_CHANCE_MIN of the deadline."""
    if cutoff in sch.DAY:
        return sch.is_last_chance(cutoff, run, now, final_attempt)
    deadline = datetime(run.year, run.month, run.day, *cutoff_time(cutoff), tzinfo=BERLIN)
    return final_attempt or (deadline - now).total_seconds() <= LAST_CHANCE_MIN * 60


def payload_path(out: Path, model: str, kind: str) -> Path:
    """Where a run writes its payload. payload_<model>_<kind>.json always holds what was submitted: once the
    submission marker exists, a later run (retry) writes its own, unsubmitted version next to it as
    payload_<model>_<kind>.unsent.json instead of overwriting the submitted one (found 07.12.2026)."""
    if (out / f"submitted_{model}_{kind}.json").exists():
        return out / f"payload_{model}_{kind}.unsent.json"
    return out / f"payload_{model}_{kind}.json"


SKIP = "skip: already submitted by another run"


def submit_one(cutoff: str, m: str, k: str, p: dict, out: Path, base: str, key: str, log: Log,
               extra: dict | None = None) -> str | None:
    """Submit one payload to the account of model m; write the marker. Returns None (submitted), SKIP (another run
    submitted it meanwhile) or an error text."""
    from pipeline.operational import energy_arena as ea
    # atomic reservation: a lock-free R0 run (-FallbackOnly) and a still running main run of the same cut-off must
    # never both submit the same model/kind (review 09.12.2026)
    lock = out / f"submitting_{m}_{k}.lock"
    if lock.exists() and not (out / f"submitted_{m}_{k}.json").exists() and time.time() - lock.stat().st_mtime > 600:
        lock.unlink(missing_ok=True)  # reservation of a run that died before its submission finished
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, f"{os.getpid()} {datetime.now(BERLIN).isoformat()}".encode())
        os.close(fd)
    except FileExistsError:
        return SKIP if (out / f"submitted_{m}_{k}.json").exists() else "submission in progress by another run"
    if (out / f"submitted_{m}_{k}.json").exists():
        return SKIP
    rec = ea.submission_record_path(LIVE, f"{cutoff}_{m}", str(p["challenge_id"]), datetime.now(BERLIN))
    try:
        resp = ea.submit_with_record(api_base=base, api_key=key, payload=p, record_path=rec)
    except Exception as exc:  # noqa: BLE001  (one account failing must not stop the others)
        lock.unlink(missing_ok=True)
        return f"{type(exc).__name__}: {str(exc)[:200]}"
    ea.atomic_write_json(out / f"submitted_{m}_{k}.json",
                         {"submitted_at": datetime.now(BERLIN).isoformat(), "challenge_id": p["challenge_id"],
                          "response": resp, "payload_hash": ea.payload_hash(p), "payload": p, **(extra or {})})
    log.step(f"submitted {m} {k}", response=str(resp)[:200], **({"fallback_from": extra["fallback_from"]}
                                                                if extra and "fallback_from" in extra else {}))
    return None


def predecessor_payload(cutoff: str, target: pd.Timestamp, m: str, k: str) -> tuple[str, Path] | None:
    """Rule R0: the payload of model/kind of the nearest predecessor cut-off that has one for the same delivery day."""
    for c in sch.chain(cutoff):
        f = LIVE / c / str(target.date()) / f"payload_{m}_{k}.json"
        if f.exists():
            return c, f
    return None


def fallback_submit(a, run: pd.Timestamp, target: pd.Timestamp, out: Path, log: Log, reason: str) -> list[str]:
    """Rule R0: for every requested model/kind without a submission marker, copy the predecessor payload into this
    cut-off's folder (payload_<m>_<k>.json, fallback_<m>_<k>.json says where it came from) and submit it with
    --submit. Returns the failures."""
    from pipeline.operational import energy_arena as ea
    deadline = datetime(run.year, run.month, run.day, *cutoff_time(a.cutoff), tzinfo=BERLIN)
    base = env_value("ENERGY_ARENA_API_BASE_URL") or "https://api.energy-arena.org"
    failed, used = [], {}
    for m in [x.strip() for x in a.models.split(",") if x.strip()]:
        for k in ("point", "quantile"):
            if (out / f"submitted_{m}_{k}.json").exists():
                continue
            src = predecessor_payload(a.cutoff, target, m, k)
            if src is None:
                failed.append(f"{m} {k}: R0 found no predecessor payload ({', '.join(sch.chain(a.cutoff))})")
                continue
            c, f = src
            p = json.loads(f.read_text(encoding="utf-8"))
            if str(p.get("target_start", ""))[:10] != str(target.date()):
                failed.append(f"{m} {k}: R0 payload of {c} is for {str(p.get('target_start'))[:10]}")
                continue
            info = {"fallback_from": c, "fallback_reason": reason, "source_file": str(f.relative_to(REPO))}
            if not a.submit:  # test run: show what would be submitted, never replace the cut-off's own payload
                ea.atomic_write_json(out / f"payload_{m}_{k}.r0.json", p)
                used[f"{m} {k}"] = c
                continue
            key = env_value(ACCOUNT_KEYS[m])
            if datetime.now(BERLIN) >= deadline:
                failed.append(f"{m} {k}: after cut-off")
                continue
            if not key:
                failed.append(f"{m} {k}: no API key {ACCOUNT_KEYS[m]}")
                continue
            if (err := submit_one(a.cutoff, m, k, p, out, base, key, log, info)):
                if err == SKIP:
                    log.step(f"skip {m} {k}: already submitted for this target")
                else:
                    failed.append(f"{m} {k}: {err}")
                continue
            # submitted: payload_<m>_<k>.json now holds the R0 copy (what was submitted, read by the next cut-off's
            # R0); the cut-off's own unsent forecast, if any, is kept as .unsent.json
            own = out / f"payload_{m}_{k}.json"
            if own.exists():
                own.replace(out / f"payload_{m}_{k}.unsent.json")
            ea.atomic_write_json(own, p)
            ea.atomic_write_json(out / f"fallback_{m}_{k}.json", info)
            used[f"{m} {k}"] = c
    srcs = sorted(set(used.values()))
    if used:
        log.flags.append(f"R0: {reason}; {'submitted' if a.submit else 'would submit'} the payloads of "
                         f"{', '.join(srcs)} ({', '.join(sorted(used))})")
    log.step("R0 fallback", reason=reason, used=used, failed=failed)
    return failed


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", required=True, choices=sorted(fb.CUTOFFS))
    ap.add_argument("--run-date", help="cut-off day R (Berlin), default today")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--backfill-only", action="store_true")
    ap.add_argument("--lear-days", help="comma-separated delivery days: only compute and store their LEAR forecasts "
                    "(e.g. future SQRA calibration days on a faster machine), then stop")
    ap.add_argument("--prefit", action="store_true",
                    help="night run: fetch prices/gas, backfill SQRA history, fit and store LEAR + NN for the "
                         "target of this run date, then stop (the cut-off run only predicts)")
    ap.add_argument("--submit", action="store_true", help="really submit to the Energy Arena")
    ap.add_argument("--final-attempt", action="store_true",
                    help="last scheduled run before the cut-off (retry task): submit the EXAA fallback if EXAA is "
                         "still missing; without it a run with missing EXAA waits for the retry (decision 07.12.2026)")
    ap.add_argument("--models", default="ensemble,sqra,nn",
                    help="models to submit, each to its own account (ACCOUNT_KEYS)")
    ap.add_argument("--prepare", action="store_true",
                    help="preparation run (D-1_10 at 09:05): fetch, tables, SQRA history; fit only missing or outdated "
                         "models (as --prefit, but stored models that still match are kept)")
    ap.add_argument("--finalize", action="store_true",
                    help="final run after a --prepare (D-1_10 at 09:53): fetch only MaxBex, then forecast and submit")
    ap.add_argument("--fallback-only", action="store_true",
                    help="rule R0 only: submit the latest predecessor payloads for every model/kind not yet submitted "
                         "(no fetch, no models; phase 1 D-1_10 track and the VM lock-timeout bypass)")
    ap.add_argument("--check-done", action="store_true",
                    help="exit 0 if all requested submissions for this target exist (retry skips), else 1")
    a = ap.parse_args(argv)
    if a.prepare:
        a.prefit = True

    lead = fb.CUTOFFS[a.cutoff].lead_days
    now = datetime.now(BERLIN)
    run = pd.Timestamp(a.run_date) if a.run_date else pd.Timestamp(now.date())
    target = run + pd.Timedelta(days=lead)
    out = LIVE / a.cutoff / str(target.date())
    if a.check_done:
        missing = submissions_missing(out, a.models)
        print(f"{a.cutoff} target {target.date()}: " + (f"missing {missing}" if missing else "all submitted"))
        raise SystemExit(1 if missing else 0)
    if a.cutoff in sch.FALLBACK_ONLY and not (a.prefit or a.lear_days or a.backfill_only):
        a.fallback_only = True  # phase 1 (09.12.2026): no live model of its own yet, only rule R0
    out.mkdir(parents=True, exist_ok=True)
    log = Log()
    log.step("start", cutoff=a.cutoff, run_date=str(run.date()), target=str(target.date()), jobs=a.jobs)

    if a.fallback_only:
        if not sch.chain(a.cutoff):
            print(f"{a.cutoff} has no predecessor chain: rule R0 impossible")
            raise SystemExit(1)
        failed = fallback_submit(a, run, target, out, log, "fallback-only run" if a.cutoff not in sch.FALLBACK_ONLY
                                 else f"{a.cutoff} has no live model yet (phase 1)")
        if failed:
            log.flags += [f"submission failed: {x}" for x in failed]
        # the main run's run_log.json is kept; a fallback-only run of a cut-off with its own model logs separately
        write_run_log(out, log, "run_log.json" if a.cutoff in sch.FALLBACK_ONLY or not (out / "run_log.json").exists()
                      else "run_log_r0.json")
        print("FLAGS:", log.flags or "none")
        raise SystemExit(1 if failed else 0)
    # night-model rule (09.12.2026): end of the time for refits; a replay of an earlier day has no time limit
    replay = a.run_date is not None and run.date() != now.date()
    budget_end = None if (replay or a.cutoff not in sch.DAY) else sch.fit_budget_end(a.cutoff, run, now, a.final_attempt)
    chained = bool(sch.chain(a.cutoff)) and not (a.prefit or a.lear_days or a.backfill_only)
    try:
        failed = forecast(a, run, target, out, lead, log, budget_end)
    except NeedFallback as exc:
        log.step("input missing", reason=str(exc))
        if not chained:
            write_run_log(out, log)
            raise SystemExit(f"{exc}; no fallback; stop.") from None
        if a.submit and not last_chance(a.final_attempt, datetime.now(BERLIN), run, a.cutoff):
            # as the EXAA rule of 07.12.2026: the main run submits nothing, the retry submits with or without the input
            log.flags.append(f"{exc}: nothing submitted, waiting for the retry")
            log.step("R0 wait", final_attempt=False)
            write_run_log(out, log)
            print("FLAGS:", log.flags)
            return
        failed = fallback_submit(a, run, target, out, log, str(exc))
    except Exception as exc:  # noqa: BLE001
        if not (chained and a.submit and last_chance(a.final_attempt, datetime.now(BERLIN), run, a.cutoff)):
            raise
        log.flags.append(f"run error: {type(exc).__name__}: {str(exc)[:300]}")
        log.step("run error", error=str(exc)[:300])
        failed = fallback_submit(a, run, target, out, log, f"run error {type(exc).__name__}")
    else:
        if failed is None:  # --prefit / --lear-days / --backfill-only wrote their own log
            return
        if chained and a.submit and last_chance(a.final_attempt, datetime.now(BERLIN), run, a.cutoff) and \
                submissions_missing(out, a.models):
            missing = submissions_missing(out, a.models)
            failed = [x for x in failed if any(x.startswith(mk + ":") for mk in missing)]
            r0 = fallback_submit(a, run, target, out, log, f"not submitted by this run: {', '.join(missing)}")
            failed = [x for x in failed if any(x.startswith(mk + ":") for mk in submissions_missing(out, a.models))]
            failed += [x for x in r0 if x not in failed]
    if failed:
        log.flags += [f"submission failed: {x}" for x in failed if f"submission failed: {x}" not in log.flags]
    write_run_log(out, log)
    print("FLAGS:", log.flags or "none")
    if failed:
        raise SystemExit(1)


def write_run_log(out: Path, log: Log, name: str = "run_log.json") -> None:
    (out / name).write_text(json.dumps({"steps": log.steps, "flags": log.flags}, indent=1, default=str))


def forecast(a, run: pd.Timestamp, target: pd.Timestamp, out: Path, lead: int, log: Log,
             budget_end: datetime | None) -> list[str] | None:
    """The forecast part of a run (fetch, features, LEAR/SQRA, NN, payloads, submission). Returns the failed
    submissions (None for --prefit/--lear-days/--backfill-only); raises NeedFallback (D-1) if an input is missing."""
    d1 = icon_d1.is_d1(a.cutoff)
    r1 = False  # rule R1: this run works without the week-ahead load
    wl = a.cutoff in icon_d1.WEEK_LOAD  # LEAR week-load columns (D-1_08/09), as in the backtest
    if a.finalize and not a.skip_fetch:  # 09:53: everything else was fetched by the preparation run at 09:05
        fetch_maxbex(run, log)
    elif not a.skip_fetch:
        if d1:
            fetch_d1(run, log, a.cutoff, a.prefit and not a.prepare)
        else:
            (fetch_training if a.prefit else fetch)(run, log, a.cutoff)
    frame_live = None
    if d1:  # run mix (E1): training table from 06 UTC runs, target row from the cut-off's own run
        frame = icon_d1.build(a.cutoff, "train", log=lambda *_: None)
        icon_d1.write_cache(a.cutoff, frame, live=False)
        frame_live = icon_d1.build(a.cutoff, "live", log=lambda *_: None)
        frame_live = fill_previous_day(frame_live, frame, target, log)
        r1 = not (a.lear_days or a.backfill_only) and without_week_load(a.cutoff, target, a.prefit and not a.prepare)
        if r1:
            frame, frame_live = (f.drop(columns=WEEK_LOAD_COLUMNS) for f in (frame, frame_live))
            wl = False
            log.step("R1 week load", model="without week load")
            if not a.prefit:
                log.flags.append(f"R1: week load of {target.date()} missing at the training, models without week load")
        if not (a.prefit or a.lear_days or a.backfill_only):
            fill_from_previous_day(a.cutoff, [frame, frame_live], target, log)  # rule R2
            if not r1:
                fill_week_load(a.cutoff, [frame, frame_live], target, log)
            icon_d1.write_cache(a.cutoff, frame, live=False)
        icon_d1.write_cache(a.cutoff, frame_live, live=True)
        if not (a.prefit or a.lear_days or a.backfill_only):
            check_inputs_d1(run, a.cutoff, frame_live, target, log)
    else:
        if not a.prefit:
            check_inputs(run, log)
        frame = fx.build(a.cutoff, log=lambda *_: None)
        fx.write_cache(a.cutoff, frame)
    log.step("features", n_days=int(frame.index.get_level_values(0).nunique()))
    # EXAA fallback (D-2, decision 04.12.2026): EXAA of D-1 missing for the target -> NN only, without EXAA.
    exaa_cols = [c for c in frame.columns if c.startswith("exaa_lag")]
    exaa_fallback = False
    if exaa_cols and not (a.prefit or a.lear_days or a.backfill_only):
        src = frame_live if d1 else frame
        tgt = src.loc[pd.DatetimeIndex(src.index.get_level_values(0)) == target, exaa_cols]
        if d1 and (tgt.empty or not np.isfinite(tgt.to_numpy(float)).all()):
            log.step("EXAA check", target_complete=False)
            raise NeedFallback(f"EXAA of {target.date()} missing")  # D-1_12 (09.12.2026): R0 instead of NN only
        if tgt.empty or not np.isfinite(tgt.to_numpy(float)).all():
            exaa_fallback = True
            frame = frame.drop(columns=exaa_cols)
            log.flags.append(f"EXAA of {(target - pd.Timedelta(days=1)).date()} missing: fallback NN without EXAA, "
                             "no SQRA/ensemble")
        log.step("EXAA check", target_complete=not exaa_fallback)

    if a.lear_days:
        days = [pd.Timestamp(x) for x in a.lear_days.split(",")]
        X, Y = cb.daily_matrix(a.cutoff, wl, keep_days=days)
        X_live = cb.daily_matrix(a.cutoff, wl, keep_days=days, live=True)[0] if d1 else None
        ok = [d.tz_localize(cb.TZ) for d in days if d.tz_localize(cb.TZ) in X.index
              and (X_live is None or d.tz_localize(cb.TZ) in X_live.index)]
        if len(ok) < len(days):
            log.flags.append(f"lear-days without complete features: {len(days) - len(ok)}")
        append_live(a.cutoff, run_lear_days(X, Y, ok, lead, a.jobs, X_live))
        log.step("lear-days done", days=[str(d.date()) for d in ok], sklearn_convergence_warnings=LEAR_WARNINGS["n"])
        print("FLAGS:", log.flags or "none")
        return

    if a.prefit:
        X, Y = cb.daily_matrix(a.cutoff, wl)
        X_live = cb.daily_matrix(a.cutoff, wl, live=True)[0] if d1 else None
        calib = pd.date_range(run - pd.Timedelta(days=cb.SQRA_DAYS - 1), run, freq="D")
        if (cb.OUT / a.cutoff / LEAR_BACKTEST_TAG.get(a.cutoff, "v2") / "meta.json").exists():
            hist = lear_history(a.cutoff)
            missing = [d for d in calib if any(d not in h.index.get_level_values(0) for h in hist.values())]
            missing = [d.tz_localize(cb.TZ) for d in missing if d.tz_localize(cb.TZ) in X.index
                       and (X_live is None or d.tz_localize(cb.TZ) in X_live.index)]
            if r1:  # no backfill (~15 min per day in the night chain): SQRA calibrates on the stored days
                missing = []
            log.step("history", calib_days=len(calib), missing=len(missing))
            if missing:
                append_live(a.cutoff, run_lear_days(X, Y, missing, lead, a.jobs, X_live))
                log.step("backfill done", days=len(missing), sklearn_convergence_warnings=LEAR_WARNINGS["n"])
        else:
            log.flags.append("no LEAR backtest for the SQRA calibration: history backfill skipped")
        prefit_models(a.cutoff, frame, X, Y, target, lead, a.jobs, log, only_missing=a.prepare)
        (out / ("prepare_log.json" if a.prepare else "prefit_log.json")).write_text(json.dumps({"steps": log.steps, "flags": log.flags}, indent=1,
                                                        default=str))
        print("FLAGS:", log.flags or "none")
        return

    selected = [x.strip() for x in a.models.split(",") if x.strip()]
    tz_target = target.tz_localize(cb.TZ)
    if exaa_fallback and a.submit and not last_chance(a.final_attempt, datetime.now(BERLIN), run, a.cutoff):
        # decision Teja 07.12.2026: do not submit the NN without EXAA from the main run; the retry (schedule.py) submits
        # all models with EXAA, or the NN fallback if EXAA is still missing (07.12.: EXAA complete only at 11:16)
        log.flags.append("EXAA missing at the main run: nothing submitted, waiting for the retry")
        log.step("EXAA wait", final_attempt=False)
        (out / "run_log.json").write_text(json.dumps({"steps": log.steps, "flags": log.flags}, indent=1, default=str))
        print("FLAGS:", log.flags)
        return
    if exaa_fallback:
        selected = [m for m in selected if m == "nn"]
        log.step("EXAA fallback", models=selected)
    else:
        X, Y = cb.daily_matrix(a.cutoff, wl, keep_days=[target])
        X_live = cb.daily_matrix(a.cutoff, wl, keep_days=[target], live=True)[0] if d1 else None
        X_te = X if X_live is None else X_live
        if tz_target not in X_te.index or not np.isfinite(X_te.loc[tz_target].to_numpy(float)).all():
            if d1:
                raise NeedFallback(f"target {target.date()} has incomplete inputs: "
                                   f"{', '.join(missing_inputs(frame_live, target))}")
            if tz_target not in X_te.index:
                raise SystemExit(f"Target {target.date()} has incomplete features (price lags or weather); stop.")
            raise SystemExit("Target feature row contains NaN; stop.")

    # LEAR/SQRA is only needed for the sqra and ensemble accounts; NN-only runs skip it (minutes vs. ~1 h).
    need_lear = bool({"sqra", "ensemble"} & set(selected))
    bt_meta = cb.OUT / a.cutoff / LEAR_BACKTEST_TAG.get(a.cutoff, "v2") / "meta.json"
    if need_lear and not bt_meta.exists():  # e.g. a new cut-off whose LEAR backtest (SQRA calibration) is not done
        log.flags.append(f"no LEAR backtest {bt_meta.parent} for the SQRA calibration: NN only")
        selected = [m for m in selected if m == "nn"]
        need_lear = False
    q = None
    lear_mean = None  # mean of the 3 LEAR windows for the target (ensemble point B6)
    if not need_lear:
        log.step("LEAR/SQRA skipped", models=selected)
    else:
        # SQRA calibration days: 60 days ending at R; they need LEAR forecasts and known prices.
        calib = pd.date_range(run - pd.Timedelta(days=cb.SQRA_DAYS - 1), run, freq="D")
        hist = lear_history(a.cutoff)
        missing = [d for d in calib if any(d not in h.index.get_level_values(0) for h in hist.values())]
        missing = [d.tz_localize(cb.TZ) for d in missing if d.tz_localize(cb.TZ) in X.index
                   and (X_live is None or d.tz_localize(cb.TZ) in X_live.index)]
        if r1:  # as in the night run: no backfill, SQRA calibrates on the stored days
            missing = []
        log.step("history", calib_days=len(calib), missing=len(missing))
        # time rule (09.12.2026, review): the SQRA history backfill and a LEAR fit without night model are only run
        # if they end before the fit budget (retry time / deadline - 5 min); else SQRA/ensemble are skipped here
        # (main run: the retry tries again; last chance: rule R0 for these accounts)
        n_fit = len(missing) * len(cb.MEMBERS) + sum(
            pf.load(pf.model_dir(a.cutoff, target) / f"lear_d{w}.pkl") is None for w in cb.MEMBERS)
        need_s = sch.FIT_SAFETY * sch.FIT_SECONDS["lear"] / len(cb.MEMBERS) * n_fit
        lear_ok = not (n_fit and budget_end is not None and not a.backfill_only
                       and datetime.now(BERLIN).timestamp() + need_s > budget_end.timestamp())
        if not lear_ok:
            log.flags.append(f"LEAR: {n_fit} fits ({len(missing)} history days, no night model for "
                             f"{n_fit - len(missing) * len(cb.MEMBERS)} windows) would end after {budget_end:%H:%M}: "
                             "SQRA/ensemble skipped")
            selected = [m for m in selected if m == "nn"]
        if lear_ok:
            if missing:
                append_live(a.cutoff, run_lear_days(X, Y, missing, lead, a.jobs, X_live))
                log.step("backfill done", days=len(missing), sklearn_convergence_warnings=LEAR_WARNINGS["n"])
            if a.backfill_only:
                (out / "run_log.json").write_text(json.dumps({"steps": log.steps, "flags": log.flags}, indent=1))
                return

            fc = lear_target(a.cutoff, X, Y, tz_target, lead, a.jobs, log, X_live, budget_end)
            append_live(a.cutoff, fc)
            log.step("LEAR target", windows=sorted(fc), sklearn_convergence_warnings=LEAR_WARNINGS["n"])

            # Members with y_true refreshed from current prices; target y_true is NaN.
            hist = lear_history(a.cutoff)
            ytrue = Y.stack()
            ytrue.index = pd.MultiIndex.from_arrays([ytrue.index.get_level_values(0).tz_localize(None),
                                                     ytrue.index.get_level_values(1) + 1], names=["delivery_date", "mtu"])
            members = []
            for w in cb.MEMBERS:
                h = hist[w]
                h = h[h.index.get_level_values(0) >= run - pd.Timedelta(days=cb.SQRA_DAYS + lead + 5)].copy()
                h["y_true"] = ytrue.reindex(h.index)
                members.append(h)
            q = cb.run_sqra(members, pd.DatetimeIndex([tz_target]), lead)
            q = q.loc[[target]]
            q.to_csv(out / "sqra_forecast.csv")
            for w, m in zip(cb.MEMBERS, members):
                m.loc[[target]].to_csv(out / f"lear_d{w}.csv")
            lear_mean = pd.concat([m.loc[[target], "y_pred"] for m in members], axis=1).mean(axis=1)
            log.step("SQRA", q_mean=round(float(q["q0.500"].mean()), 2),
                     width95=round(float((q["q0.975"] - q["q0.025"]).mean()), 2))

    forecasts = {"sqra": q} if q is not None else {}
    points = dict(forecasts)  # point payload reads column q0.500
    try:
        pn, info = nn_target(a.cutoff, frame, target, lead, "point", log, frame_live, budget_end)
        pn = pn.loc[[target]]
        pn.to_csv(out / "nn_point_forecast.csv")
        points["nn"] = pn.rename(columns={"y_pred": "q0.500"})
        log.step("NN point", mean=round(float(pn["y_pred"].mean()), 2), **info)
    except Exception as exc:  # noqa: BLE001
        log.flags.append(f"NN point: {type(exc).__name__}: {exc}")
        log.step("NN point failed", error=str(exc)[:300])
    try:
        qn, info = nn_target(a.cutoff, frame, target, lead, "quantile", log, frame_live, budget_end)
        qn = qn.loc[[target]]
        qn.to_csv(out / "nn_forecast.csv")
        forecasts["nn"] = qn
        if q is not None:
            forecasts["ensemble"] = ensemble(q, qn)
            forecasts["ensemble"].to_csv(out / "ensemble_forecast.csv")
        b6 = None
        if a.cutoff in B6_CUTOFFS and q is not None and lear_mean is not None:
            try:
                b6, b6_info = ensemble_point_b6(qn["q0.500"], lear_mean, target)
                points["ensemble"] = b6.rename("q0.500").to_frame()
                log.step("ensemble point B6", mean=round(float(b6.mean()), 2), **b6_info)
            except ValueError as exc:
                log.flags.append(f"{exc}: ensemble point = mean of SQRA median and point NN")
        if b6 is None and "nn" in points and q is not None:
            points["ensemble"] = q[["q0.500"]].assign(q0_nn=points["nn"]["q0.500"].reindex(q.index))
            points["ensemble"]["q0.500"] = points["ensemble"][["q0.500", "q0_nn"]].mean(axis=1)
        log.step("NN", q_mean=round(float(qn["q0.500"].mean()), 2),
                 width95=round(float((qn["q0.975"] - qn["q0.025"]).mean()), 2), **info)
    except Exception as exc:  # noqa: BLE001
        log.flags.append(f"NN: {type(exc).__name__}: {exc}")
        log.step("NN failed", error=str(exc)[:300])

    deadline = datetime(run.year, run.month, run.day, *cutoff_time(a.cutoff), tzinfo=BERLIN)
    late = datetime.now(BERLIN) >= deadline
    if late:
        log.flags.append("after cut-off")
    payloads: dict[str, dict] = {}
    try:
        from pipeline.operational import energy_arena as ea
        targets = ea.resolve_targets(
            api_base=os.getenv("ENERGY_ARENA_API_BASE_URL", "https://api.energy-arena.org"),
            point_challenge_id=os.getenv("ENERGY_ARENA_POINT_CHALLENGE_ID", "2"),
            quantile_challenge_id=os.getenv("ENERGY_ARENA_QUANTILE_CHALLENGE_ID", "8"),
            api_key=os.getenv("ENERGY_ARENA_API_KEY", "").strip(),
            requested_target_date=target.date())
        for m in [x for x in MODELS if x in selected]:
            pm = {}
            if m in points:  # point and quantile payloads are independent (point has priority)
                pm["point"] = ea._build_point_payload_from_column(
                    points[m], targets.point, value_column="q0.500", forecast_label=f"{m} point forecast")
            if m in forecasts:
                pm["quantile"] = ea.build_quantile_payload(forecasts[m], targets.quantile)
            missing = {"point", "quantile"} - set(pm)
            if missing:
                log.flags.append(f"model {m}: no {'/'.join(sorted(missing))} payload")
            for k, p in pm.items():
                if not (out / f"submitted_{m}_{k}.json").exists():  # own payload replaces a test-run R0 copy
                    (out / f"fallback_{m}_{k}.json").unlink(missing_ok=True)
                ea.atomic_write_json(payload_path(out, m, k), p)
            payloads[m] = pm
        log.step("payloads", deadline_point=str(targets.point.deadline),
                 deadline_quantile=str(targets.quantile.deadline), quantiles=list(targets.quantile.quantiles))
    except Exception as exc:  # noqa: BLE001
        log.flags.append(f"payload: {type(exc).__name__}: {exc}")
        log.step("payloads failed", error=str(exc)[:300])

    failed = []
    # the ensemble averages SQRA and this run's NN; if the NN was submitted by an earlier run (e.g. EXAA fallback),
    # the submitted NN and the NN inside the ensemble differ: flag it for the evaluation
    nn_done = [k for k in ("point", "quantile") if (out / f"submitted_nn_{k}.json").exists()]
    ens_new = [k for k in ("point", "quantile") if not (out / f"submitted_ensemble_{k}.json").exists()]
    if a.submit and "ensemble" in selected and set(nn_done) & set(ens_new):
        log.flags.append("ensemble uses this run's NN; the submitted NN is from an earlier run "
                         f"({', '.join(sorted(set(nn_done) & set(ens_new)))})")
    if a.submit:
        from pipeline.operational import energy_arena as ea
        base = env_value("ENERGY_ARENA_API_BASE_URL") or "https://api.energy-arena.org"
        for m in selected:
            key = env_value(ACCOUNT_KEYS[m])
            for k in ("point", "quantile"):
                marker = out / f"submitted_{m}_{k}.json"
                if marker.exists():
                    log.step(f"skip {m} {k}: already submitted for this target")
                    continue
                if datetime.now(BERLIN) >= deadline:
                    failed.append(f"{m} {k}: after cut-off")
                    continue
                p = payloads.get(m, {}).get(k)
                if p is None or not key:
                    failed.append(f"{m} {k}: {'no payload' if p is None else 'no API key ' + ACCOUNT_KEYS[m]}")
                    continue
                err = submit_one(a.cutoff, m, k, p, out, base, key, log)
                if err == SKIP:
                    log.step(f"skip {m} {k}: already submitted for this target")
                elif err:
                    failed.append(f"{m} {k}: {err}")
    else:
        log.step("no submission (use --submit)")
    return failed


if __name__ == "__main__":
    main()
