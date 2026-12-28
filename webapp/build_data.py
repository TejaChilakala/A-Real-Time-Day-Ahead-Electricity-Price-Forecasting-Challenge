"""Build webapp/data.js for the monitor web app from the VM outputs in results/live.

Also writes webapp/version.json (build time only), which the open app polls to reload when a newer build is live, and
webapp/widget.json (a few KB: runs of the last two run days and one forecast), which the iPhone widget loads.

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
VERSION = OUT.with_name("version.json")  # build time only; the open app polls it to reload on a newer build
WIDGET = OUT.with_name("widget.json")  # small extract for the iPhone widget (webapp/widget/widget.js)
NAME = re.compile(r"^(D-\d(?:_\d{2}L?)?)_(\d{4}-\d{2}-\d{2})_(\d{4})(_prefit|_prep)?(_r0)?\.log$")  # _prep: -Prepare, _r0: -FallbackOnly
# flags that mean "handled by a fallback rule"; same list as scripts/live/notify.py FALLBACK_MARKS
FALLBACK_MARKS = ("R0:", "R1:", "R2:", "night model used", "fallback to the older run", "waiting for the retry",
                  "previous-day weather for dwind", "fallback NN without EXAA", "SQRA/ensemble skipped")
STEP = re.compile(r"^\[\s*([\d.]+)s\]\s+(.+?)(?:\s+(\{.*\}))?\s*$")
PATH = re.compile(r"[A-Z]:(\\{1,2}|/)Users\1[^\\/]+\1[Dd]ocuments\1dayahead\1")
USER = re.compile(r"Users(\\{1,2}|/)[^\\/\s]+")
STEP_START = re.compile(r"^\[\s*[\d.]+s\]")
WRAP = 120  # PowerShell transcript line width (default; the console width of a task can differ, see wrap_width)
STAMP = re.compile(r"^(Start|End) time: (\d{14})$")


def wrap_width(raw: list[str]) -> int:
    """Line width at which this transcript wraps: the longest length (>= 100) that occurs at least twice for lines
    followed by a continuation (no step line, no blank). 120 for most runs, 165 for some D-1 runs (08.12.2026)."""
    count: dict[int, int] = {}
    for line, nxt in zip(raw, raw[1:]):
        if len(line) >= 100 and nxt.strip() and not STEP_START.match(nxt):
            count[len(line)] = count.get(len(line), 0) + 1
    widths = [w for w, n in count.items() if n >= 2]
    return max(widths) if widths else WRAP


def header(f: Path) -> dict:
    """Transcript header and footer: duration (start to end, s), footer present, switches of run_cutoff.ps1."""
    raw = f.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    t = {m.group(1): datetime.strptime(m.group(2), "%Y%m%d%H%M%S") for x in raw if (m := STAMP.match(x.strip()))}
    host = next((x for x in raw if x.startswith("Host Application:")), "")
    return {"duration": (t["End"] - t["Start"]).total_seconds() if len(t) == 2 else None,
            "ended": any("transcript end" in x for x in raw),
            "retry": " -Retry" in host, "prepare": " -Prepare" in host}


def read_lines(f: Path) -> list[str]:
    raw = f.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    width = wrap_width(raw)
    out: list[str] = []
    cont = ""
    for line in raw:
        if cont and out:
            out[-1] += ("" if cont == "x" else " ") + line
        else:
            out.append(line)
        # wrapped at the transcript width; a wrap at a blank leaves 119 characters (blank trimmed) inside a step dict
        cont = "x" if len(line) == width else ""
        if len(line) == width - 1 and STEP_START.match(out[-1]) and not out[-1].endswith("}"):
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


def json_log(cutoff: str, day: str, prefit: str | None, r0: str | None, steps: list[dict],
             duration: float | None) -> dict | None:
    """The run's JSON log (complete steps and flags), if it belongs to this run, else None.

    The transcript can miss steps (console buffering) or hold none at all (the Python output of some scheduled tasks
    does not reach the transcript, D-1 08./09.12.2026); the JSON log is overwritten by a later run for the same
    target. Match: same run date and, with transcript steps, the same final step time; without any, a final step
    time that fits into the transcript's duration (start to end, at most 10 min for git and health check).
    A -FallbackOnly run (_r0) writes run_log_r0.json if the cut-off already has a main-run log."""
    target = date.fromisoformat(day) + timedelta(days=int(cutoff[2]))
    names = ({"_prefit": ["prefit_log.json"], "_prep": ["prepare_log.json"]}.get(prefit or "")
             or (["run_log_r0.json", "run_log.json"] if r0 else ["run_log.json"]))
    for name in names:
        f = LIVE / cutoff / str(target) / name
        if not f.exists():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        js = d.get("steps", [])
        if not js or js[0].get("run_date") != day:
            continue
        last = js[-1].get("t_s", -1)
        if steps:
            ok = abs(last - steps[-1]["t_s"]) < 0.5
        else:
            ok = duration is not None and 0 <= duration - last <= 600
        if ok:
            for s in js:
                s.pop("response", None)
            return {"steps": js, "flags": [str(x) for x in d.get("flags", [])]}
    return None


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
    cutoff, day, hhmm, prefit, r0 = m.groups()
    hd = header(f)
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
        # pytest summary, e.g. "1 failed, 46 passed in 39.71s" (pytest puts "failed" first)
        if re.search(r"\d+ passed", line) and re.search(r" in [\d.]+s", line):
            cnt = lambda w: int(m.group(1)) if (m := re.search(rf"(\d+) {w}", line)) else 0
            tests = {"passed": cnt("passed"), "failed": cnt("failed")}
    n_transcript = len(steps)
    js = json_log(cutoff, day, prefit, r0, steps, hd["duration"])
    if js:
        steps = js["steps"]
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
    if js:  # complete; the transcript line can be cut where the console wraps
        flags = js["flags"]
    else:
        try:
            flags = [] if raw == "none" else [str(x) for x in ast.literal_eval(raw)]
        except (ValueError, SyntaxError):
            flags = [raw]
    # payloads this run is meant to submit: 2 (NN point + quantile) when the cut-off has no LEAR backtest, else 6
    expected = 2 if any(x.endswith(": NN only") for x in flags) else 6
    # D-2 main run without EXAA leaves it to the retry: it carries the same "fallback" flag but submits nothing,
    # so it is "waiting", not a fallback (found 08.12.2026)
    waiting = any(s["step"] == "EXAA wait" for s in steps) or any("waiting for the retry" in x for x in flags)
    fallback = None if waiting else (next((x for x in flags if x.startswith("R0:")), None)
                                     or next((x for x in flags if any(m in x for m in FALLBACK_MARKS)), None))
    partial = not prefit and 0 < len(subs) and len(subs) + len(skipped) < expected
    role = ("prep" if prefit == "_prep" else "prefit" if prefit else "r0" if r0 else "retry" if hd["retry"] else "main")
    errors = [x for x in lines if re.search(r"Traceback|Error|incomplete|stop\.$|failed", x.replace("'failed': []", ""))
              and "passed" not in x and "git pull failed" not in x and "tests failed" not in x]
    aborted = exit_code is None and hd["ended"]  # transcript closed without an exit code: run stopped
    if aborted:
        errors.append("Lauf abgebrochen (Transcript ohne Exit-Code beendet)")
    # warnings from outside the JSON log: health check, git (same as scripts/live/notify.py)
    notes = [x for x in lines if "git pull failed" in x or x.startswith("WARNING: tests failed")]
    if tests and tests["failed"]:
        notes.append(f"Gesundheitscheck: {tests['failed']} Tests fehlgeschlagen")
    # green / yellow / red from the classifier shared with notify.py (Teja 10.12.2026)
    st = RUN_STATUS.classify(training=bool(prefit), exit_code=exit_code, aborted=aborted, flags=flags,
                             submitted=len(subs), skipped=len(skipped), expected=expected, waiting=waiting,
                             final=role in ("retry", "r0"), no_submit=no_submit,
                             planned_r0=cutoff in SCHEDULE.FALLBACK_ONLY, notes=notes)
    status = st["level"]
    if no_submit and status == "warn" and st["reasons"] == ["Probelauf ohne Einreichung"]:
        status = "skip"  # a test run without errors: grey, labelled "Probelauf"
    warn = []
    if partial:
        warn.append(f"nur {len(subs)}/{expected} eingereicht" + (f": {fallback}" if fallback else ""))
    if waiting:
        why_wait = next((x for x in flags if "waiting for the retry" in x), "")
        why_wait = why_wait.split(": nothing submitted")[0] if "nothing submitted" in why_wait else ""
        warn.append(("EXAA fehlte im Hauptlauf" if ("EXAA" in why_wait or not why_wait) else why_wait)
                    + ": nichts eingereicht, Wiederholung abgewartet")
    warn += [x for x in st["reasons"] if not x.startswith(("nur ", "nichts eingereicht", "Exit-Code", "Lauf abgebrochen"))
             and x not in warn and not (partial and x == fallback) and not (waiting and ("fallback" in x or "waiting" in x))]
    # routine notes: shown in the detail sheet, they do not colour the run
    infos = list(st["infos"])
    infos += [f"history: {s['missing']} Tag(e) fehlen (nachgefüllt)" for s in steps if s["step"] == "history" and s.get("missing")]
    infos += [f"{s['step']}: {s.get('sklearn_convergence_warnings')} Konvergenzwarnungen"
              for s in steps if s.get("sklearn_convergence_warnings")]
    if status == "bad" and not errors:
        errors = [x for x in st["reasons"] if x not in warn] or [f"Exit-Code {exit_code}"]
    get = {s["step"]: s for s in steps}
    fc = None
    if "SQRA" in get or "NN" in get:
        fc = {"sqra": get.get("SQRA", {}).get("q_mean"), "sqra_w95": get.get("SQRA", {}).get("width95"),
              "nn_point": get.get("NN point", {}).get("mean"), "nn_q": get.get("NN", {}).get("q_mean"),
              "nn_w95": get.get("NN", {}).get("width95")}
    return {"id": f.stem, "cutoff": cutoff, "kind": "train" if prefit else ("test" if no_submit else "forecast"), "role": role,
            "expected": expected, "aborted": aborted, "day": day,
            "time": f"{hhmm[:2]}:{hhmm[2:]}", "target": target, "status": status, "exit_code": exit_code,
            "tests": tests, "duration_s": steps[-1]["t_s"] if steps else None, "steps": steps,
            "submitted": subs, "skipped": len(skipped), "flags": flags, "fallback": fallback, "partial": partial, "waiting": waiting, "warnings": warn, "infos": infos, "errors": errors[-5:], "forecast": fc, "log": lines}


def load_module(name: str, rel: str):
    """A standard-library module of the pipeline, loaded from its file (no import of the pipeline package)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RUN_STATUS = load_module("run_status", "pipeline/operational/run_status.py")
SCHEDULE = load_module("schedule", "pipeline/operational/schedule.py")
MODELS = ("ensemble", "sqra", "nn")
CUTOFFS = ("D-3", "D-2", "D-1_07", "D-1_08", "D-1_09", "D-1_10", "D-1_11", "D-1_12")


def schedule_rows() -> list[list[str]]:
    """['HH:MM', cut-off, kind] of every VM task, from pipeline/operational/schedule.py (loaded from its file, so this
    script keeps to the standard library and does not import the pipeline package)."""
    sch = SCHEDULE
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
    `sent` is True when a submitted_<model>_<kind>.json receipt exists; `from` names the predecessor cut-off whose
    payload a rule-R0 run resubmitted (fallback_<model>_<kind>.json)."""
    out = {}
    for m in MODELS:
        for kind in ("point", "quantile"):
            f = folder / f"payload_{m}_{kind}.json"
            if f.exists():
                p = json.loads(f.read_text(encoding="utf-8"))
                out[f"{m}_{kind}"] = {"values": p["values"], "sent": (folder / f"submitted_{m}_{kind}.json").exists()}
                fb = folder / f"fallback_{m}_{kind}.json"  # rule R0: payload copied from a predecessor cut-off
                if fb.exists():
                    out[f"{m}_{kind}"]["from"] = json.loads(fb.read_text(encoding="utf-8")).get("fallback_from")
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


def widget_data(data: dict) -> dict:
    """Small extract for the iPhone widget: status fields of the runs of the last two run days and the newest
    submitted point forecasts (latest delivery day of a D-1 cut-off, latest cut-off for it; D-2/D-3 only without any D-1)."""
    days = sorted({r["day"] for r in data["runs"]})[-2:]
    keep = ("cutoff", "kind", "role", "day", "time", "target", "status", "submitted", "expected", "fallback", "waiting")
    runs = [{k: r[k] for k in keep} for r in data["runs"] if r["day"] in days and r["kind"] != "test"]
    sent = [(c.startswith("D-1"), t, CUTOFFS.index(c), c) for t, cuts in data["forecasts"].items() for c, pl in cuts.items()
            if any(k.endswith("_point") and p["sent"] for k, p in pl.items())]
    forecast = None
    if sent:
        _, target, _, cut = max(sent)
        pl = data["forecasts"][target][cut]
        forecast = {"target": target, "cutoff": cut,
                    "point": {m: [round(v, 1) for v in pl[f"{m}_point"]["values"]] for m in MODELS
                              if pl.get(f"{m}_point", {}).get("sent")}}
    return {"generated": data["generated"], "cutoffs": data["cutoffs"], "schedule": data["schedule"],
            "deadlines": data["deadlines"], "runs": runs, "forecast": forecast}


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
            "deadlines": {c: f"{h:02d}:{m:02d}" for c, (h, m) in SCHEDULE.DEADLINE.items()},
            "actuals": actuals, "quantiles": [0.025, 0.25, 0.5, 0.75, 0.975]}
    OUT.write_text("window.DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                   encoding="utf-8")
    VERSION.write_text(json.dumps({"generated": data["generated"]}) + "\n", encoding="utf-8")
    WIDGET.write_text(json.dumps(widget_data(data), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO)}: {len(runs)} runs, {len(forecasts)} target days, {len(actuals)} with actuals, "
          f"{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
