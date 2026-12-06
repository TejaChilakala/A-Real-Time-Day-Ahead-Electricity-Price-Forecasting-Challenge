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

REPO = Path(__file__).resolve().parents[1]
LIVE = REPO / "results" / "live"
OUT = Path(__file__).resolve().parent / "data.js"
NAME = re.compile(r"^(D-\d)_(\d{4}-\d{2}-\d{2})_(\d{4})(_prefit)?\.log$")
STEP = re.compile(r"^\[\s*([\d.]+)s\]\s+(.+?)\s+(\{.*\})\s*$")
PATH = re.compile(r"[A-Z]:(\\{1,2})Users\1[^\\]+\1[Dd]ocuments\1dayahead\1")
USER = re.compile(r"Users(\\{1,2})[^\\\s]+")
WRAP = 120  # PowerShell transcript line width


def read_lines(f: Path) -> list[str]:
    raw = f.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    out: list[str] = []
    cont = False
    for line in raw:
        if cont and out:
            out[-1] += line
        else:
            out.append(line)
        cont = len(line) == WRAP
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


def json_steps(cutoff: str, day: str, prefit: bool, steps: list[dict]) -> list[dict]:
    """Prefer the run's JSON log (complete), if it belongs to this run: same run date and same final step time.

    The transcript can miss steps (console buffering); the JSON log is overwritten by a later run for the same
    target, hence the match on the final step time."""
    if not steps:
        return steps
    target = date.fromisoformat(day) + timedelta(days=int(cutoff[2]))
    f = LIVE / cutoff / str(target) / ("prefit_log.json" if prefit else "run_log.json")
    if not f.exists():
        return steps
    js = json.loads(f.read_text(encoding="utf-8")).get("steps", [])
    if js and js[0].get("run_date") == day and abs(js[-1].get("t_s", -1) - steps[-1]["t_s"]) < 0.5:
        for s in js:
            s.pop("response", None)
        return js
    return steps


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
                info = ast.literal_eval(s.group(3))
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
    steps = json_steps(cutoff, day, bool(prefit), steps)
    start = next((s for s in steps if s["step"] == "start"), {})
    target = start.get("target")
    if not target:  # derive from run date and lead
        target = str(date.fromisoformat(day) + timedelta(days=int(cutoff[2])))
    subs = [s["step"][10:] for s in steps if s["step"].startswith("submitted ")]
    skipped = [x for x in lines if "already submitted" in x]
    no_submit = any("submit=False" in x for x in lines[:3])
    flags = next((x[7:] for x in lines if x.startswith("FLAGS: ")), "none")
    flags = [] if flags == "none" else [flags]
    warn = [s["step"] for s in steps if s["step"] == "history" and s.get("missing")]
    warn += [f"{s['step']}: {s.get('sklearn_convergence_warnings')} Konvergenzwarnungen"
             for s in steps if s.get("sklearn_convergence_warnings")]
    errors = [x for x in lines if re.search(r"Traceback|Error|incomplete|stop\.$|failed", x)
              and "passed" not in x]
    if not prefit and exit_code == 0 and not subs and (skipped or no_submit):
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
            "submitted": subs, "skipped": len(skipped), "flags": flags, "warnings": warn, "errors": errors[-5:], "forecast": fc, "log": lines}


def read_forecast(folder: Path) -> dict | None:
    def rows(name):
        f = folder / name
        return list(csv.DictReader(f.open(encoding="utf-8"))) if f.exists() else []
    sq, ens, nnp = rows("sqra_forecast.csv"), rows("ensemble_forecast.csv"), rows("nn_point_forecast.csv")
    if not (sq or ens or nnp):
        return None
    qs = ["q0.025", "q0.250", "q0.500", "q0.750", "q0.975"]
    r1 = lambda v: round(float(v), 1) if v not in ("", None) else None
    return {"sqra": [[r1(r[q]) for q in qs] for r in sq], "ens": [[r1(r[q]) for q in qs] for r in ens],
            "nn_point": [r1(r["y_pred"]) for r in nnp],
            "y_true": [r1(r.get("y_true")) for r in (sq or ens)]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=7, help="runs of the last N run days")
    a = ap.parse_args()
    runs = [r for f in sorted((LIVE / "vm_logs").glob("*.log")) if (r := parse_run(f))]
    if runs:
        last = max(date.fromisoformat(r["day"]) for r in runs)
        runs = [r for r in runs if date.fromisoformat(r["day"]) > last - timedelta(days=a.days)]
    forecasts = {}
    for cut in ("D-3", "D-2", "D-1"):
        for folder in sorted((LIVE / cut).glob("20*")):
            if (fc := read_forecast(folder)):
                forecasts[f"{cut} {folder.name}"] = fc
    data = {"generated": datetime.now().isoformat(timespec="minutes"), "runs": runs, "forecasts": forecasts}
    OUT.write_text("window.DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
                   encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO)}: {len(runs)} runs, {len(forecasts)} forecasts, "
          f"{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
