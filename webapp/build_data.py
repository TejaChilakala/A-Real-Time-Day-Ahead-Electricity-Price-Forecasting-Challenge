"""Build webapp/data.js for the monitor web app from the VM outputs in results/live.

Reads the PowerShell transcripts in results/live/vm_logs (one per run: <cutoff>_<date>_<HHMM>[_prefit].log)
and the forecast CSVs in results/live/<cutoff>/<target>/. Writes one JS file `window.DATA = {...}`.
Local Windows paths are shortened so no user directory ends up in the page.

Usage:
    python webapp/build_data.py [--days 7]
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[1]
LIVE = REPO / "results" / "live"
OUT = Path(__file__).resolve().parent / "data.js"
NAME = re.compile(r"^(D-\d(?:_\d{2}L?)?)_(\d{4}-\d{2}-\d{2})_(\d{4})(_prefit|_prep)?(?:_r0)?\.log$")  # _prep: -Prepare, _r0: -FallbackOnly
# flags that mean "handled by a fallback rule"; same list as scripts/live/notify.py FALLBACK_MARKS
FALLBACK_MARKS = ("R0:", "R2:", "night model used", "fallback to the older run", "waiting for the retry",
                  "previous-day weather for dwind", "fallback NN without EXAA", "SQRA/ensemble skipped")
STEP = re.compile(r"^\[\s*([\d.]+)s\]\s+(.+?)(?:\s+(\{.*\}))?\s*$")
PATH = re.compile(r"[A-Z]:(\\{1,2})Users\1[^\\]+\1[Dd]ocuments\1dayahead\1")
USER = re.compile(r"Users(\\{1,2})[^\\\s]+")
STEP_START = re.compile(r"^\[\s*[\d.]+s\]")
WRAP = 120  # PowerShell transcript line width


def read_lines(f: Path) -> list[str]:
    raw = f.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    out: list[str] = []
    cont = ""
    for line in raw:
        if cont and out:
            out[-1] += ("" if cont == "x" else " ") + line
        else:
            out.append(line)
        # wrapped at the transcript width; a wrap at a blank leaves 119 characters (blank trimmed) inside a step dict
        cont = "x" if len(line) == WRAP else ""
        if len(line) == WRAP - 1 and STEP_START.match(out[-1]) and not out[-1].endswith("}"):
            cont = " "
    body = []
    for line in out:  # drop the transcript header and footer
        if line.startswith("*****"):
            continue
        if line.startswith(("Start time:", "End time:", "Username:", "RunAs User:", "Configuration Name:", "Machine:",
                            "Host Application:", "Process ID:", "PS", "BuildVersion:", "CLRVersion:", "WSMan",
                            "SerializationVersion:", "Windows PowerShell transcript")):
            continue
        body.append(USER.sub(r"Users\1…", PATH.sub("", line)))
    return [x for x in body if x.strip()]


def json_steps(cutoff: str, day: str, prefit: str | None, steps: list[dict]) -> list[dict]:
    """Prefer the run's JSON log (complete), if it belongs to this run: same run date and same final step time.

    The transcript can miss steps (console buffering); the JSON log is overwritten by a later run for the same
    target, hence the match on the final step time."""
    if not steps:
        return steps
    target = date.fromisoformat(day) + timedelta(days=int(cutoff[2]))
    f = LIVE / cutoff / str(target) / ({"_prefit": "prefit_log.json", "_prep": "prepare_log.json"}.get(prefit or "")
                                      or "run_log.json")
    if not f.exists():
        return steps
    js = json.loads(f.read_text(encoding="utf-8")).get("steps", [])
    if js and js[0].get("run_date") == day and abs(js[-1].get("t_s", -1) - steps[-1]["t_s"]) < 0.5:
        for s in js:
            s.pop("response", None)
        return js
    return steps


def fmt_step(s: dict) -> str:
    info = {k: v for k, v in s.items() if k not in ("step", "t_s", "response")}
    return f"[{s['t_s']:>8.1f}s] {s['step']}" + (f" {info}" if info else "")


def merge_log(lines: list[str], steps: list[dict]) -> list[str]:
    """Transcript lines with the step lines replaced by the complete step list (JSON log), in time order.

    Non-step lines (test summary, fit times, FLAGS, exit code) keep their place after the step they followed."""
    keyed, last = [], -1.0
    for i, line in enumerate(lines):
        m = STEP.match(line)
        if m:
            last = float(m.group(1))
        else:
            keyed.append((last, 1, i, line))
    keyed += [(s["t_s"], 0, i, fmt_step(s)) for i, s in enumerate(steps)]
    return [x[3] for x in sorted(keyed)]


def parse_run(f: Path) -> dict | None:
    m = NAME.match(f.name)
    if not m:
        return None
    cutoff, day, hhmm, prefit = m.groups()
    lines = read_lines(f)
    steps, exit_code, tests = [], None, None
    for line in lines:
        s = STEP.match(line)
        if s:
            try:
                info = ast.literal_eval(s.group(3)) if s.group(3) else {}
            except (ValueError, SyntaxError):
                info = {}
            info.pop("response", None)
            steps.append({"step": s.group(2), "t_s": float(s.group(1)), **info})
        if "exit code" in line:
            try:
                exit_code = int(line.rsplit(" ", 1)[1])
            except ValueError:
                pass
        t = re.search(r"(\d+) passed(?:, (\d+) failed)?", line)
        if t:
            tests = {"passed": int(t.group(1)), "failed": int(t.group(2) or 0)}
    n_transcript = len(steps)
    steps = json_steps(cutoff, day, prefit, steps)
    if len(steps) > n_transcript:  # transcript missed steps (console buffering): show the complete list
        lines = merge_log(lines, steps)
    start = next((s for s in steps if s["step"] == "start"), {})
    target = start.get("target")
    if not target:  # derive from run date and lead
        target = str(date.fromisoformat(day) + timedelta(days=int(cutoff[2])))
    subs = [s["step"][10:] for s in steps if s["step"].startswith("submitted ")]
    skipped = [s["step"] for s in steps if s["step"].startswith("skip ") and "already submitted" in s["step"]]
    if not skipped:
        skipped = [x for x in lines if "already submitted" in x]
    no_submit = any("submit=False" in x for x in lines[:3])
    raw = next((x[7:] for x in lines if x.startswith("FLAGS: ")), "none")
    try:
        flags = [] if raw == "none" else [str(x) for x in ast.literal_eval(raw)]
    except (ValueError, SyntaxError):
        flags = [raw]
    # D-2 main run without EXAA leaves it to the retry: it carries the same "fallback" flag but submits nothing,
    # so it is "waiting", not a fallback (found 08.12.2026)
    waiting = any(s["step"] == "EXAA wait" for s in steps) or any("waiting for the retry" in x for x in flags)
    fallback = None if waiting else (next((x for x in flags if x.startswith("R0:")), None)
                                     or next((x for x in flags if any(m in x for m in FALLBACK_MARKS)), None))
    partial = not prefit and 0 < len(subs) and len(subs) + len(skipped) < 6
    warn = []
    if partial:
        warn.append(f"nur {len(subs)}/6 eingereicht" + (f": {fallback}" if fallback else ""))
    if waiting:
        why_wait = next((x for x in flags if "waiting for the retry" in x), "")
        why_wait = why_wait.split(": nothing submitted")[0] if "nothing submitted" in why_wait else ""
        warn.append(("EXAA fehlte im Hauptlauf" if ("EXAA" in why_wait or not why_wait) else why_wait)
                    + ": nichts eingereicht, Wiederholung abgewartet")
    warn += [x for x in flags if (x != fallback or not partial) and not (waiting and ("fallback" in x or "waiting" in x))]
    warn += [s["step"] for s in steps if s["step"] == "history" and s.get("missing")]
    warn += [f"{s['step']}: {s.get('sklearn_convergence_warnings')} Konvergenzwarnungen"
             for s in steps if s.get("sklearn_convergence_warnings")]
    errors = [x for x in lines if re.search(r"Traceback|Error|incomplete|stop\.$|failed", x)
              and "passed" not in x]
    if waiting and exit_code == 0:
        status = "warn"
    elif not prefit and exit_code == 0 and not subs and (skipped or no_submit):
        status = "skip"  # retry after a successful run, or a test run without --submit
    elif exit_code not in (None, 0) or (not prefit and exit_code == 0 and not subs):
        status = "bad"
    elif exit_code is None:
        status = "run"
    elif warn or (tests and tests["failed"]):
        status = "warn"
    else:
        status = "ok"
    get = {s["step"]: s for s in steps}
    fc = None
    if "SQRA" in get or "NN" in get:
        fc = {"sqra": get.get("SQRA", {}).get("q_mean"), "sqra_w95": get.get("SQRA", {}).get("width95"),
              "nn_point": get.get("NN point", {}).get("mean"), "nn_q": get.get("NN", {}).get("q_mean"),
              "nn_w95": get.get("NN", {}).get("width95")}
    return {"id": f.stem, "cutoff": cutoff, "kind": "train" if prefit else ("test" if no_submit else "forecast"), "day": day,
            "time": f"{hhmm[:2]}:{hhmm[2:]}", "target": target, "status": status, "exit_code": exit_code,
            "tests": tests, "duration_s": steps[-1]["t_s"] if steps else None, "steps": steps,
            "submitted": subs, "skipped": len(skipped), "flags": flags, "fallback": fallback, "partial": partial, "waiting": waiting, "warnings": warn, "errors": errors[-5:], "forecast": fc, "log": lines}


MODELS = ("ensemble", "sqra", "nn")
CUTOFFS = ("D-3", "D-2", "D-1_07", "D-1_08", "D-1_09", "D-1_10", "D-1_11", "D-1_12")


def schedule_rows() -> list[list[str]]:
    """['HH:MM', cut-off, kind] of every VM task, from pipeline/operational/schedule.py (loaded from its file, so this
    script keeps to the standard library and does not import the pipeline package)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("schedule", REPO / "pipeline" / "operational" / "schedule.py")
    sch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sch)
    rows = []
    for name, h, m, args in sch.tasks():
        cut = name.split()[1]
        kind = "Training" if "-Prefit" in args else ("Wiederholung" if "-Retry" in args else "Abgabe")
        rows.append([f"{h:02d}:{m:02d}", cut, kind + (" (R0)" if "-FallbackOnly" in args else "")])
    return sorted(rows)
SDAC = REPO / "data" / "training" / "entsoe" / "day_ahead_prices_DE_LU_sdac.csv"


def read_payloads(folder: Path) -> dict | None:
    """The six payloads of one cut-off and target exactly as built for the Arena (physical MTU order).

    point: challenge 2, one value per MTU; quantile: challenge 8, rows of the Arena quantiles (ascending).
    `sent` is True when a submitted_<model>_<kind>.json receipt exists."""
    out = {}
    for m in MODELS:
        for kind in ("point", "quantile"):
            f = folder / f"payload_{m}_{kind}.json"
            if f.exists():
                p = json.loads(f.read_text(encoding="utf-8"))
                out[f"{m}_{kind}"] = {"values": p["values"], "sent": (folder / f"submitted_{m}_{kind}.json").exists()}
    return out or None


def read_actuals(targets: set[str]) -> dict:
    """Realised SDAC prices (DE-LU, 15 min) for the given delivery days, from data/training (VM fetch)."""
    if not SDAC.exists():
        return {}
    acts: dict[str, list[float]] = {}
    with SDAC.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d = r["timestamp_berlin"][:10]
            if d in targets and r["resolution_min"] == "15":
                acts.setdefault(d, []).append(round(float(r["price_eur_mwh"]), 2))
    return acts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=7, help="runs of the last N run days")
    a = ap.parse_args()
    runs = [r for f in sorted((LIVE / "vm_logs").glob("*.log")) if (r := parse_run(f))]
    if runs:
        last = max(date.fromisoformat(r["day"]) for r in runs)
        runs = [r for r in runs if date.fromisoformat(r["day"]) > last - timedelta(days=a.days)]
    forecasts: dict[str, dict] = {}  # target -> cut-off -> payloads
    for cut in CUTOFFS:
        for folder in sorted((LIVE / cut).glob("20*")):
            if (pl := read_payloads(folder)):
                forecasts.setdefault(folder.name, {})[cut] = pl
    actuals = read_actuals(set(forecasts))
    data = {"generated": datetime.now(ZoneInfo("Europe/Berlin")).isoformat(timespec="minutes"), "runs": runs, "forecasts": forecasts,
            "schedule": schedule_rows(), "cutoffs": list(CUTOFFS),
            "actuals": actuals, "quantiles": [0.025, 0.25, 0.5, 0.75, 0.975]}
    OUT.write_text("window.DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO)}: {len(runs)} runs, {len(forecasts)} target days, {len(actuals)} with actuals, "
          f"{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
