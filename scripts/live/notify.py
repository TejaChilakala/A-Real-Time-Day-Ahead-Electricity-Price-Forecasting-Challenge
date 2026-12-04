"""E-mail summary of one VM run (night training or cut-off forecast), called at the end of run_cutoff.ps1.

Reads results/live/<cutoff>/<target>/prefit_log.json or run_log.json and sends a short plain-text mail.
SMTP settings come from the environment or the repository's .env (never logged, never in git):
    SMTP_HOST, SMTP_PORT (587, STARTTLS), SMTP_USER, SMTP_PASSWORD, MAIL_TO, optional MAIL_FROM (default SMTP_USER)
If a setting is missing or sending fails, the script prints a note and exits 0: mail must never break a run.

Usage (from run_cutoff.ps1):
    python scripts/live/notify.py --cutoff D-3 --exit-code 0 --log <transcript> --code <sha> --pushed True [--prefit]
    python scripts/live/notify.py --cutoff D-3 --test        # send a test mail
"""

from __future__ import annotations

import argparse
import json
import os
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[2]
LIVE = REPO / "results" / "live"
LEAD = {"D-3": 3, "D-2": 2}
BERLIN = ZoneInfo("Europe/Berlin")


def env_value(name: str) -> str:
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


def _steps(log: dict) -> dict:
    return {s["step"]: s for s in log.get("steps", [])}


def _fmt(step: dict | None, *keys: str) -> str:
    if not step:
        return "-"
    return ", ".join(f"{k}={step[k]}" for k in keys if k in step)


def summary(a) -> tuple[str, str]:
    now = datetime.now(BERLIN)
    target = (now + timedelta(days=LEAD.get(a.cutoff, 1))).date()
    out = LIVE / a.cutoff / str(target)
    f = out / ("prefit_log.json" if a.prefit else "run_log.json")
    log = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    kind = "Training" if a.prefit else "Prognose"
    lines = [f"{kind} {a.cutoff}, Zieltag {target}, Lauf {now:%d.%m.%Y %H:%M} Berlin",
             f"Exit-Code {a.exit_code}, Code {a.code}, Push nach main: {a.pushed}"]
    if a.tests_failed:
        lines.append("WARNUNG: Gesundheitscheck (pytest) fehlgeschlagen")
    flags = log.get("flags", []) if log else ["kein Log gefunden: " + str(f.relative_to(REPO))]
    ok = a.exit_code == 0 and log is not None
    if log and not a.prefit:
        st = _steps(log)
        subs = [s for s in log["steps"] if s["step"].startswith("submitted ")]
        fails = [x for x in flags if x.startswith("submission failed")]
        lines.append("")
        lines.append(f"Eingereicht: {len(subs)} ({', '.join(s['step'][10:] for s in subs) or 'keine'})")
        for x in fails:
            lines.append("  FEHLGESCHLAGEN: " + x[len('submission failed: '):])
        if "no submission (use --submit)" in st:
            lines.append("  (Lauf ohne --submit)")
        lines.append("")
        lines.append("Prognosen (Tagesmittel EUR/MWh):")
        lines.append("  SQRA:     " + _fmt(st.get("SQRA"), "q_mean", "width95"))
        lines.append("  NN Punkt: " + _fmt(st.get("NN point"), "mean", "source"))
        lines.append("  NN Quant: " + _fmt(st.get("NN"), "q_mean", "width95", "source"))
        lines.append("  LEAR:     " + _fmt(st.get("LEAR source"), "prefit", "fitted_now"))
        ok = ok and not fails
    elif log:
        st = _steps(log)
        lines.append("")
        lines.append("LEAR:        " + _fmt(st.get("prefit LEAR"), "windows", "seconds"))
        lines.append("NN Punkt:    " + _fmt(st.get("prefit NN point"), "seconds", "best_epochs"))
        lines.append("NN Quantil:  " + _fmt(st.get("prefit NN quantile"), "seconds", "best_epochs"))
        lines.append("Historie:    " + _fmt(st.get("history"), "calib_days", "missing"))
    total = log["steps"][-1].get("t_s") if log and log.get("steps") else None
    if total is not None:
        lines.append(f"Laufzeit Python: {total} s")
    lines.append("")
    lines.append("Flags: " + ("; ".join(flags) if flags else "keine"))
    ok = ok and not [x for x in flags if x != "after cut-off" or a.prefit]
    if not ok and a.log and Path(a.log).exists():
        tail = Path(a.log).read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
        lines += ["", "Letzte Log-Zeilen:"] + ["  " + t for t in tail]
    subject = f"[DayAhead {a.cutoff}] {'OK' if ok else 'PROBLEM'}: {kind} Zieltag {target}"
    return subject, "\n".join(lines)


def send(subject: str, body: str) -> None:
    host, user, pw, to = (env_value(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "MAIL_TO"))
    if not (host and user and pw and to):
        print("notify: SMTP settings incomplete in .env; no mail sent")
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, env_value("MAIL_FROM") or user, to
    msg.set_content(body)
    with smtplib.SMTP(host, int(env_value("SMTP_PORT") or 587), timeout=30) as s:
        s.starttls(context=ssl.create_default_context())
        s.login(user, pw)
        s.send_message(msg)
    print(f"notify: mail sent ({subject})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", default="D-3")
    ap.add_argument("--exit-code", type=int, default=0)
    ap.add_argument("--log", default="")
    ap.add_argument("--code", default="?")
    ap.add_argument("--pushed", default="?")
    ap.add_argument("--prefit", action="store_true")
    ap.add_argument("--tests-failed", action="store_true")
    ap.add_argument("--test", action="store_true", help="send a test mail")
    ap.add_argument("--dry-run", action="store_true", help="print the mail instead of sending it")
    a = ap.parse_args()
    try:
        subject, body = ("[DayAhead] Testmail", "SMTP-Versand von der VM funktioniert.") if a.test else summary(a)
        if a.dry_run:
            print(subject + "\n\n" + body)
        else:
            send(subject, body)
    except Exception as exc:  # noqa: BLE001  (mail must never break a run)
        print(f"notify: no mail ({type(exc).__name__}: {exc})")


if __name__ == "__main__":
    main()
