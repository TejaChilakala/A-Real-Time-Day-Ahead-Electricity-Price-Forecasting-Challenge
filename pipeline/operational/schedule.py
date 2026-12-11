"""Live schedule and fallback chain of all cut-offs: the single source for live_cutoff.py and the VM scripts.

Decisions Teja 09.12.2026 (docs/notion/umsetzung_d1.md, section 7):

Times (Berlin). Night: D-3 02:00, D-2 02:30, then one D-1 chain from 03:00 (07 -> 08 -> 09 -> 11 -> 12, in this
order, one after the other; D-1_10 joins in phase 2). Day: main run and retry per cut-off; from 11:00 (Teja 11.12.)
all main runs first in the order D-3 11:00, D-2 11:10, D-1_12 11:20, then the retries in reverse order D-1_12 11:30,
D-2 11:40, D-3 11:50. Reason: the D-1_12 main run at 11:00 never had EXAA (09.-11.12., n = 3; EXAA was complete by
11:11-11:12 at the latest when D-2 fetched it); D-1_12 is the most time-critical retry (full run ~7 min, R0 after
11:54), D-3 needs no EXAA and is fastest (~3-4 min).
Phase 1: D-1_10 has no live model yet (its new design, 09 + MaxBex, needs a backtest, phase 2); its track resubmits
the D-1_09 forecast (rule R0), at 09:53 with a retry at 09:58.

Fallback chain (rule R0): a D-1 cut-off whose own new information is missing submits the payloads of the latest
predecessor cut-off that has them for the same delivery day. Each cut-off holds all information of its predecessor:
D-2 -> D-1_07 -> D-1_08 -> D-1_09 -> D-1_10 -> D-1_11 -> D-1_12.

Usage (the VM scripts read the times from here):
    python -m pipeline.operational.schedule --tasks        # one line per Task Scheduler entry
    python -m pipeline.operational.schedule --cutoff D-1_12 --field retry   # HH:MM
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")

# cut-off -> (main, retry), Berlin (hour, minute); deadline = the cut-off itself (12:00 for D-3/D-2)
DAY = {
    "D-1_07": ((6, 0), (6, 15)),
    "D-1_08": ((7, 5), (7, 20)),
    "D-1_09": ((8, 15), (8, 30)),
    "D-1_10": ((9, 53), (9, 58)),
    "D-1_11": ((10, 30), (10, 45)),
    "D-1_12": ((11, 20), (11, 30)),
    "D-2": ((11, 10), (11, 40)),
    "D-3": ((11, 0), (11, 50)),
}
DEADLINE = {"D-1_07": (7, 0), "D-1_08": (8, 0), "D-1_09": (9, 0), "D-1_10": (10, 0), "D-1_11": (11, 0),
            "D-1_12": (12, 0), "D-2": (12, 0), "D-3": (12, 0)}
# Phase 2 (Teja 09.12.2026): D-1_10 = 09 + MaxBex with its own model, split into a preparation run at 09:05 (fetch,
# tables, SQRA history, fit only a missing/outdated night model) and the final run at 09:53 (MaxBex only, forecast,
# submit); the retry at 09:58 is R0 only. Switched on once its LEAR backtest (SQRA calibration) exists.
PHASE2 = True
# night training (prefit); the D-1 cut-offs run as one chain task, one after the other
NIGHT = {"D-3": (2, 0), "D-2": (2, 30)}
D1_CHAIN = ("D-1_07", "D-1_08", "D-1_09", *(("D-1_10",) if PHASE2 else ()), "D-1_11", "D-1_12")
D1_CHAIN_START = (3, 0)
PREPARE = {"D-1_10": (9, 5)} if PHASE2 else {}
FINALIZE = {"D-1_10"} if PHASE2 else set()      # main run fetches only MaxBex (everything else at 09:05)
RETRY_R0 = {"D-1_10"}                            # the retry (09:58) only resubmits the predecessor (no time left)
# phase 1 (09.12.2026): cut-offs without a live model of their own; their track only resubmits the predecessor
FALLBACK_ONLY = set() if PHASE2 else {"D-1_10"}
# night training must not run into the day: a prefit that has not got the lock by then is skipped (review 09.12.)
PREFIT_LATEST = (5, 50)
# a retry of a chained cut-off that gets the lock later than this before the deadline runs R0 only (full run ~4-6 min:
# D-2 retry 08.12. 247 s to the first submission with night models, plus git and the health check ~40 s)
LATE_RETRY_MIN = 6

PREDECESSOR = {"D-1_07": "D-2", "D-1_08": "D-1_07", "D-1_09": "D-1_08", "D-1_10": "D-1_09",
               "D-1_11": "D-1_10", "D-1_12": "D-1_11"}

# expected fit times at the cut-off (2 jobs on the VM): LEAR 3 windows 853-878 s per D-1 cut-off (prefit logs
# 08.12.2026, n = 3), NN point 70.6-70.9 s, NN quantile 12.7-13.4 s (same logs)
FIT_SECONDS = {"lear": 900.0, "nn point": 80.0, "nn quantile": 20.0}
FIT_SAFETY = 1.5  # refit only if now + 1.5 x expected fit time is before the end of the fit budget
FINAL_MARGIN_MIN = 5  # a final attempt keeps 5 min before the deadline for the payloads and the upload


def chain(cutoff: str) -> list[str]:
    """Predecessors of a cut-off, nearest first (empty for D-3/D-2)."""
    out, c = [], cutoff
    while c in PREDECESSOR:
        c = PREDECESSOR[c]
        out.append(c)
    return out


def at(run_day, hm: tuple[int, int]) -> datetime:
    return datetime(run_day.year, run_day.month, run_day.day, *hm, tzinfo=BERLIN)


def deadline(cutoff: str, run_day) -> datetime:
    return at(run_day, DEADLINE[cutoff])


def retry_time(cutoff: str, run_day) -> datetime | None:
    return at(run_day, DAY[cutoff][1]) if cutoff in DAY else None


def is_last_chance(cutoff: str, run_day, now: datetime, final_attempt: bool) -> bool:
    """True for the retry task and for any run started at or after the retry time (no later run follows)."""
    r = retry_time(cutoff, run_day)
    return final_attempt or r is None or now >= r


def fit_budget_end(cutoff: str, run_day, now: datetime, final_attempt: bool) -> datetime:
    """Latest end of a model fit at the cut-off: the retry time for a main run (the retry can still refit), the
    deadline minus FINAL_MARGIN_MIN for the last chance."""
    if is_last_chance(cutoff, run_day, now, final_attempt):
        return deadline(cutoff, run_day) - timedelta(minutes=FINAL_MARGIN_MIN)
    return retry_time(cutoff, run_day)


def can_refit(kind: str, now: datetime, budget_end: datetime) -> bool:
    """Rule 5 (Teja 09.12.2026): refit only if there is enough time, else use the night model."""
    return now + timedelta(seconds=FIT_SAFETY * FIT_SECONDS[kind]) <= budget_end


def tasks() -> list[tuple[str, int, int, str]]:
    """(task name, hour, minute, arguments of run_cutoff.ps1) of every Task Scheduler entry (Berlin times)."""
    out = [(f"DayAhead {c} train", h, m, f"-Cutoff {c} -Prefit") for c, (h, m) in NIGHT.items()]
    out.append(("DayAhead D-1 train", *D1_CHAIN_START, f"-Cutoff {','.join(D1_CHAIN)} -Prefit"))
    out += [(f"DayAhead {c} prepare", h, m, f"-Cutoff {c} -Prepare") for c, (h, m) in PREPARE.items()]
    for c, (main, retry) in sorted(DAY.items(), key=lambda kv: kv[1][0]):
        main_extra = " -FallbackOnly" if c in FALLBACK_ONLY else (" -Finalize" if c in FINALIZE else "")
        retry_extra = " -FallbackOnly" if (c in FALLBACK_ONLY or c in RETRY_R0) else ""
        out.append((f"DayAhead {c} main", *main, f"-Cutoff {c}{main_extra}"))
        out.append((f"DayAhead {c} retry", *retry, f"-Cutoff {c} -Retry{retry_extra}"))
    return out


# task names registered before 09.12.2026 that the new plan replaces (removed by register_tasks.ps1 with the
# default -Cutoff all)
OBSOLETE_TASKS = ("DayAhead D-1_07 train", "DayAhead D-1_08 train", "DayAhead D-1_09 train",
                  *(() if PHASE2 else ("DayAhead D-1_10 prepare",)))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tasks", action="store_true", help="print 'name|hour|minute|args' per task")
    ap.add_argument("--obsolete", action="store_true", help="print the obsolete task names, one per line")
    ap.add_argument("--cutoff")
    ap.add_argument("--field", choices=("main", "retry", "deadline", "prefit_latest", "late_retry", "chain"))
    a = ap.parse_args(argv)
    if a.tasks:
        for name, h, m, args in tasks():
            print(f"{name}|{h}|{m}|{args}")
    elif a.obsolete:
        print("\n".join(OBSOLETE_TASKS))
    elif a.field == "prefit_latest":
        print(f"{PREFIT_LATEST[0]:02d}:{PREFIT_LATEST[1]:02d}")
    elif a.cutoff and a.field == "chain":
        print(",".join(chain(a.cutoff)))
    elif a.cutoff and a.field == "late_retry":  # latest lock time for a full retry (chained cut-offs only)
        if chain(a.cutoff):
            d = at(datetime(2000, 1, 1), DEADLINE[a.cutoff]) - timedelta(minutes=LATE_RETRY_MIN)
            print(f"{d.hour:02d}:{d.minute:02d}")
    elif a.cutoff and a.field:
        hm = DEADLINE[a.cutoff] if a.field == "deadline" else DAY[a.cutoff][0 if a.field == "main" else 1]
        print(f"{hm[0]:02d}:{hm[1]:02d}")
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
