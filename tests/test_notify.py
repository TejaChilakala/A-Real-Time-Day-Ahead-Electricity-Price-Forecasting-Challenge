"""Push message of scripts/live/notify.py (ntfy): content, priority and the no-push case for retries."""

import importlib.util
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("notify", ROOT / "scripts" / "live" / "notify.py")
notify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notify)

NOW = datetime(2026, 12, 6, 11, 33, tzinfo=notify.BERLIN)


def args(**kw):
    base = dict(cutoff="D-3", exit_code=0, log="", code="abc", pushed="True", prefit=False, tests_failed=False, target="")
    base.update(kw)
    return SimpleNamespace(**base)


def write_log(tmp_path, cutoff, target, name, steps, flags=()):
    d = tmp_path / cutoff / target
    d.mkdir(parents=True)
    (d / name).write_text(json.dumps({"steps": steps, "flags": list(flags)}), encoding="utf-8")


def forecast_steps(submitted=6, skipped=0):
    steps = [{"step": "start", "t_s": 0.0}, {"step": "SQRA", "t_s": 168.4, "q_mean": 220.27, "width95": 264.68},
             {"step": "NN point", "t_s": 170.8, "mean": 236.39}]
    kinds = [f"{m} {k}" for m in ("ensemble", "sqra", "nn") for k in ("point", "quantile")]
    steps += [{"step": f"submitted {x}", "t_s": 171.8} for x in kinds[:submitted]]
    steps += [{"step": f"skip {x}: already submitted for this target", "t_s": 172.0} for x in kinds[:skipped]]
    return steps


def test_submission_ok(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    write_log(tmp_path, "D-3", "2026-12-09", "run_log.json", forecast_steps())
    subject, _, info = notify.summary(args(), NOW)
    msg = notify.push_message(info, "topic-x", "https://example.org/app")
    assert subject.startswith("[DayAhead D-3] OK")
    assert msg["title"] == "D-3 Abgabe fertig · Zieltag 09.12."
    assert msg["message"].startswith("6/6 eingereicht · SQRA 220,3 · NN 236,4")
    assert msg["priority"] == 3 and msg["topic"] == "topic-x" and msg["click"] == "https://example.org/app"


def test_failed_run_is_high_priority(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    log = tmp_path / "transcript.log"
    log.write_text("IFS run 2026-12-06 incomplete; stop.\nlive_cutoff exit code 1\n", encoding="utf-8")
    write_log(tmp_path, "D-2", "2026-12-08", "run_log.json", [{"step": "start", "t_s": 0.0}, {"step": "fetch IFS", "t_s": 125.0}])
    _, _, info = notify.summary(args(cutoff="D-2", exit_code=1, log=str(log)), NOW)
    msg = notify.push_message(info, "t")
    assert msg["priority"] == 4 and "PROBLEM" in msg["title"]
    assert msg["message"].startswith("0/6 eingereicht · IFS run 2026-12-06 incomplete")


def test_retry_that_only_skips_sends_no_push(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    write_log(tmp_path, "D-3", "2026-12-09", "run_log.json", forecast_steps(submitted=0, skipped=6))
    _, _, info = notify.summary(args(), NOW)
    assert info["ok"] and notify.push_message(info, "t") is None


def test_training_ok_is_low_priority(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    write_log(tmp_path, "D-3", "2026-12-09", "prefit_log.json",
              [{"step": "start", "t_s": 0.0}, {"step": "prefit NN quantile", "t_s": 967.4, "seconds": 8.7}])
    _, _, info = notify.summary(args(prefit=True), NOW.replace(hour=2, minute=16))
    msg = notify.push_message(info, "t")
    assert msg["priority"] == 2 and msg["title"] == "D-3 Training fertig · Zieltag 09.12."
    assert msg["message"].endswith("Lauf 02:16 · 967 s")


def test_missing_log_is_a_problem(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    _, _, info = notify.summary(args(), NOW)
    msg = notify.push_message(info, "t")
    assert not info["ok"] and msg["priority"] == 4 and "kein Log gefunden" in msg["message"]


def test_explicit_target(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    write_log(tmp_path, "D-2", "2026-12-08", "run_log.json", forecast_steps())
    _, _, info = notify.summary(args(cutoff="D-2", target="2026-12-08"), NOW.replace(day=9))
    assert info["ok"] and notify.push_message(info, "t")["title"] == "D-2 Abgabe fertig · Zieltag 08.12."


def test_fallback_run_is_pushed_as_rueckfall(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    flags = ["R0: EXAA of 2026-12-10 missing; submitted the payloads of D-1_11 (ensemble point, nn point)"]
    write_log(tmp_path, "D-1_12", "2026-12-10", "run_log.json", forecast_steps(), flags)
    subject, body, info = notify.summary(args(cutoff="D-1_12", waited=120), NOW.replace(day=9))
    msg = notify.push_message(info, "t")
    assert subject.startswith("[DayAhead D-1_12] RÜCKFALL") and "Rückfall: R0: EXAA" in body
    assert "Wartezeit auf die globale Sperre: 120 s" in body
    assert msg["title"] == "D-1_12 Abgabe mit Rückfall · Zieltag 10.12." and msg["priority"] == 4
    assert msg["message"].startswith("6/6 eingereicht · R0: EXAA") and msg["message"].endswith("Sperre 2 min")


def test_lock_note_is_a_problem(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    _, body, info = notify.summary(args(cutoff="D-1_11", exit_code=3, note="Sperre belegt bis 10:44; Lauf übersprungen"),
                                   NOW.replace(day=9))
    assert "HINWEIS: Sperre belegt" in body and not info["ok"]
    assert "PROBLEM" in notify.push_message(info, "t")["title"]


def test_preparation_run(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "LIVE", tmp_path)
    write_log(tmp_path, "D-1_10", "2026-12-10", "prepare_log.json",
              [{"step": "start", "t_s": 0.0}, {"step": "prefit LEAR", "t_s": 300.0, "windows": [], "kept": [56, 112, 364]}])
    subject, _, info = notify.summary(args(cutoff="D-1_10", prepare=True), NOW.replace(day=9, hour=9, minute=10))
    assert subject.startswith("[DayAhead D-1_10] OK: Vorbereitung") and notify.push_message(info, "t")["priority"] == 2
