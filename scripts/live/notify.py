"""Mail and phone push summary of one VM run (night training or cut-off forecast), called at the end of run_cutoff.ps1.

Reads results/live/<cutoff>/<target>/prefit_log.json or run_log.json and sends
  * a short plain-text mail (SMTP), and
  * a push notification through ntfy (https://ntfy.sh, app for Android/iOS), if NTFY_TOPIC is set.
Settings come from the environment or the repository's .env (never logged, never in git):
    SMTP_HOST, SMTP_PORT (587, STARTTLS), SMTP_USER, SMTP_PASSWORD, MAIL_TO, optional MAIL_FROM (default SMTP_USER)
    NOTIFY_MAIL      optional, "0" switches the mail off (push only)
    NTFY_TOPIC       topic name; acts as a password on the public server, so make it long and random
    NTFY_SERVER      optional, default https://ntfy.sh
    NTFY_TOKEN       optional access token (protected topics or a self-hosted server)
    NTFY_CLICK       optional URL opened when the notification is tapped (the monitor web app)
    NTFY_LEVEL       optional: "all" (default) or "problems" (push only problems)
If a setting is missing or sending fails, the script prints a note and exits 0: notifications must never break a run.

Push priorities (ntfy 1-5): problem 4 (sound), submission ok 3, training ok 2 (silent on Android).
A retry run that finds every payload already submitted sends no push (mail as before).
Fallbacks (09.12.2026): mail and push name the rule used (R0 predecessor payloads, R2 previous-day values, older
weather run, night model instead of a refit) and the time the run waited for the global lock; a submission that
used a fallback is pushed as "mit Rückfall" (priority 4). --note adds a message of run_cutoff.ps1 (lock busy).

Usage (from run_cutoff.ps1):
    python scripts/live/notify.py --cutoff D-3 --exit-code 0 --log <transcript> --code <sha> --pushed True [--prefit]
    python scripts/live/notify.py --cutoff D-3 --test        # test mail and test push
    python scripts/live/notify.py --cutoff D-3 --test-push   # test push only
    python scripts/live/notify.py --cutoff D-3 --dry-run     # print mail and push instead of sending
    python scripts/live/notify.py --cutoff D-3 --target 2026-12-09 --push-only   # push of an earlier run (real data)
"""

from __future__ import annotations

import argparse
import json
import os
import smtplib
import ssl
import urllib.request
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


def _eur(v) -> str:
    return "-" if v is None else f"{float(v):.1f}".replace(".", ",")


# shared with webapp/build_data.py (FALLBACK_MARKS there): flags that mean "handled by a fallback rule"
FALLBACK_MARKS = ("R0:", "R2:", "night model used", "fallback to the older run", "waiting for the retry",
                  "previous-day weather for dwind", "fallback NN without EXAA", "SQRA/ensemble skipped")


def fallback_flags(flags: list[str]) -> list[str]:
    return [x for x in flags if any(m in x for m in FALLBACK_MARKS)]


def summary(a, now: datetime | None = None) -> tuple[str, str, dict]:
    """Mail subject and body plus a compact dict for the push message."""
    now = now or datetime.now(BERLIN)
    target = (datetime.strptime(a.target, "%Y-%m-%d").date() if getattr(a, "target", "")
              else (now + timedelta(days=LEAD.get(a.cutoff, 1))).date())
    out = LIVE / a.cutoff / str(target)
    prep = getattr(a, "prepare", False)
    if prep:
        a.prefit = True  # preparation run (D-1_10 09:05) = a training with its own log
    f = out / ("prepare_log.json" if prep else "prefit_log.json" if a.prefit else "run_log.json")
    log = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    kind = "Vorbereitung" if prep else "Training" if a.prefit else "Prognose"
    info = {"cutoff": a.cutoff, "kind": kind, "target": target, "time": now.strftime("%H:%M"),
            "exit_code": a.exit_code, "submitted": 0, "skipped": 0, "problems": []}
    lines = [f"{kind} {a.cutoff}, Zieltag {target}, Lauf {now:%d.%m.%Y %H:%M} Berlin",
             f"Exit-Code {a.exit_code}, Code {a.code}, Push nach main: {a.pushed}"]
    if getattr(a, "waited", 0):
        lines.append(f"Wartezeit auf die globale Sperre: {a.waited} s")
        info["waited"] = int(a.waited)
    if getattr(a, "note", ""):
        lines.append("HINWEIS: " + a.note)
        info["problems"].append(a.note)
    if a.tests_failed:
        lines.append("WARNUNG: Gesundheitscheck (pytest) fehlgeschlagen")
        info["problems"].append("Gesundheitscheck fehlgeschlagen")
    flags = log.get("flags", []) if log else ["kein Log gefunden: " + (str(f.relative_to(REPO)) if f.is_relative_to(REPO) else str(f))]
    ok = a.exit_code == 0 and log is not None
    if log and not a.prefit:
        st = _steps(log)
        subs = [s for s in log["steps"] if s["step"].startswith("submitted ")]
        skips = [s for s in log["steps"] if s["step"].startswith("skip ") and "already submitted" in s["step"]]
        fails = [x for x in flags if x.startswith("submission failed")]
        info.update(submitted=len(subs), skipped=len(skips), sqra=st.get("SQRA", {}).get("q_mean"),
                    nn_point=st.get("NN point", {}).get("mean"))
        lines.append("")
        lines.append(f"Eingereicht: {len(subs)} ({', '.join(s['step'][10:] for s in subs) or 'keine'})")
        for x in fails:
            lines.append("  FEHLGESCHLAGEN: " + x[len('submission failed: '):])
            info["problems"].append(x)
        if "no submission (use --submit)" in st:
            lines.append("  (Lauf ohne --submit)")
            info["no_submit"] = True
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
    info["seconds"] = total
    if total is not None:
        lines.append(f"Laufzeit Python: {total} s")
    fb = fallback_flags(flags)
    info["fallback"] = fb
    if fb:
        lines.append("")
        lines.append("Rückfall: " + "; ".join(fb))
    lines.append("")
    lines.append("Flags: " + ("; ".join(flags) if flags else "keine"))
    bad_flags = [x for x in flags if x != "after cut-off" or a.prefit]
    info["problems"] += [x for x in bad_flags if x not in info["problems"]]
    ok = ok and not bad_flags
    tail: list[str] = []
    if not ok and a.log and Path(a.log).exists():
        tail = Path(a.log).read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
        lines += ["", "Letzte Log-Zeilen:"] + ["  " + t for t in tail]
    if not ok and not info["problems"]:
        last = next((t.strip() for t in reversed(tail) if t.strip() and not t.startswith("*")
                     and "transcript" not in t and not t.startswith(("End time", "live_cutoff exit"))), "")
        info["problems"].append(last or f"Exit-Code {a.exit_code}")
    info["ok"] = ok
    state = "OK" if ok else ("RÜCKFALL" if fb and a.exit_code == 0 and all(p in fb for p in info["problems"])
                             else "PROBLEM")
    subject = f"[DayAhead {a.cutoff}] {state}: {kind} Zieltag {target}"
    return subject, "\n".join(lines), info


def push_message(info: dict, topic: str, click: str = "") -> dict | None:
    """ntfy JSON message for one run, or None if nothing should be pushed (retry that only skipped)."""
    target = info["target"].strftime("%d.%m.")
    if info["kind"] in ("Training", "Vorbereitung"):
        label = info["kind"]
    else:
        label = "Abgabe"
        if info["ok"] and info["submitted"] == 0 and info["skipped"] > 0:
            return None  # retry after a successful run: nothing new
    fb_only = (not info["ok"] and info.get("fallback") and info.get("exit_code") == 0
               and all(p in info["fallback"] for p in info["problems"]))
    if fb_only:  # everything that went wrong was handled by a fallback rule
        title = f"{info['cutoff']} {label} mit Rückfall · Zieltag {target}"
        body = "; ".join(info["fallback"])[:300]
        if label == "Abgabe":
            body = f"{info['submitted']}/6 eingereicht · " + body
        priority, tags = 4, ["warning"]
    elif info["ok"]:
        title = f"{info['cutoff']} {label} fertig · Zieltag {target}"
        if label == "Abgabe":
            body = f"{info['submitted']}/6 eingereicht · SQRA {_eur(info.get('sqra'))} · NN {_eur(info.get('nn_point'))} €/MWh"
            if info.get("no_submit"):
                body = "Probelauf ohne Einreichung · " + body
        else:
            body = "Modelle für die Abgabe vortrainiert"
        priority, tags = (3, ["white_check_mark"]) if label == "Abgabe" else (2, ["white_check_mark"])
    else:
        title = f"{info['cutoff']} {label} PROBLEM · Zieltag {target}"
        body = "; ".join(str(p) for p in info["problems"])[:300] or f"Exit-Code {info['exit_code']}"
        if label == "Abgabe":
            body = f"{info['submitted']}/6 eingereicht · " + body
        priority, tags = 4, ["rotating_light"]
    if info.get("seconds") is not None:
        body += f"\nLauf {info['time']} · {round(info['seconds'])} s"
    if info.get("waited"):
        body += f" · Sperre {round(info['waited'] / 60)} min"
    msg = {"topic": topic, "title": title, "message": body, "priority": priority, "tags": tags}
    if click:
        msg["click"] = click
    return msg


def send_mail(subject: str, body: str) -> None:
    if env_value("NOTIFY_MAIL") == "0":
        print("notify: mail switched off (NOTIFY_MAIL=0)")
        return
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


def send_push(msg: dict | None) -> None:
    if msg is None:
        print("notify: no push (retry found everything already submitted)")
        return
    server = (env_value("NTFY_SERVER") or "https://ntfy.sh").rstrip("/")
    headers = {"Content-Type": "application/json"}
    if (token := env_value("NTFY_TOKEN")):
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(server, data=json.dumps(msg).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()
    print(f"notify: push sent ({msg['title']})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cutoff", default="D-3")
    ap.add_argument("--exit-code", type=int, default=0)
    ap.add_argument("--log", default="")
    ap.add_argument("--code", default="?")
    ap.add_argument("--pushed", default="?", help="True/False, or none (run without git push)")
    ap.add_argument("--prefit", action="store_true")
    ap.add_argument("--prepare", action="store_true", help="preparation run (phase 2, D-1_10 09:05): prepare_log.json")
    ap.add_argument("--tests-failed", action="store_true")
    ap.add_argument("--test", action="store_true", help="send a test mail and a test push")
    ap.add_argument("--test-push", action="store_true", help="send a test push only")
    ap.add_argument("--dry-run", action="store_true", help="print mail and push instead of sending them")
    ap.add_argument("--target", default="", help="target day YYYY-MM-DD (default: today + lead); to resend an earlier run")
    ap.add_argument("--push-only", action="store_true", help="send no mail")
    ap.add_argument("--waited", type=int, default=0, help="seconds the run waited for the global lock")
    ap.add_argument("--note", default="", help="message of run_cutoff.ps1 (e.g. lock busy, run skipped)")
    a = ap.parse_args()
    topic, click = env_value("NTFY_TOPIC"), env_value("NTFY_CLICK")
    try:
        if a.test or a.test_push:
            subject, body = "[DayAhead] Testmail", "SMTP-Versand von der VM funktioniert."
            msg = {"topic": topic, "title": "DayAhead Test", "message": "Push von der VM funktioniert.",
                   "priority": 3, "tags": ["white_check_mark"], **({"click": click} if click else {})}
            info = {"ok": True}
        else:
            subject, body, info = summary(a)
            msg = push_message(info, topic, click)
        want_push = bool(topic) and (env_value("NTFY_LEVEL") != "problems" or not info.get("ok", True))
        if a.dry_run:
            print(subject + "\n\n" + body + "\n\nPush: " + (json.dumps(msg, ensure_ascii=False, default=str)
                                                         if want_push or not topic else "keiner (NTFY_LEVEL)"))
            return
        if not (a.test_push or a.push_only):
            try:
                send_mail(subject, body)
            except Exception as exc:  # noqa: BLE001  (notifications must never break a run)
                print(f"notify: no mail ({type(exc).__name__}: {exc})")
        if not topic:
            print("notify: NTFY_TOPIC not set; no push")
        elif want_push:
            send_push(msg)
        else:
            print("notify: no push (NTFY_LEVEL=problems and run ok)")
    except Exception as exc:  # noqa: BLE001  (notifications must never break a run)
        print(f"notify: no notification ({type(exc).__name__}: {exc})")


if __name__ == "__main__":
    main()
