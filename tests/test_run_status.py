"""Green/yellow/red of one VM run (pipeline/operational/run_status.py, Teja 10.12.2026)."""

from pipeline.operational.run_status import classify, flag_level


def sub(**kw):
    base = dict(training=False, exit_code=0, flags=[], submitted=6, skipped=0)
    base.update(kw)
    return classify(**base)["level"]


def test_clean_submission_is_green():
    assert sub() == "ok"


def test_refit_flags():
    assert flag_level("LEAR 56: prefit training rows changed; fit now") == "info"
    assert flag_level("NN point: prefit model does not match (config or training rows); fit now") == "info"
    assert flag_level("NN point: no prefit model; fit now") == "warn"
    assert flag_level("LEAR 56: prefit training rows changed; night model used (no time to refit)") == "warn"


def test_r0_planned_green_otherwise_yellow():
    planned = "R0: D-1_10 has no live model yet (phase 1); submitted the payloads of D-1_09 (...)"
    assert sub(flags=[planned]) == "ok"
    assert sub(flags=["R0: EXAA missing; submitted the payloads of D-1_11 (...)"]) == "warn"
    assert sub(flags=["R0: EXAA missing; submitted the payloads of D-1_11 (...)"], planned_r0=True) == "ok"


def test_payload_count():
    assert sub(submitted=2) == "warn"                    # main run: the retry can fill the gap
    assert sub(submitted=2, final=True) == "bad"         # last attempt
    assert sub(submitted=0) == "bad"                     # exit 0 but nothing submitted
    assert sub(submitted=2, expected=2) == "ok"          # NN only (no LEAR backtest) is the plan
    assert sub(submitted=4, skipped=2, final=True) == "ok"
    assert sub(submitted=0, skipped=6) == "skip"
    assert sub(submitted=0, skipped=2, final=True) == "bad"


def test_waiting_main_run_is_yellow():
    assert sub(submitted=0, waiting=True, flags=["EXAA missing at the main run: nothing submitted, waiting for the retry"]) == "warn"


def test_failures():
    assert sub(exit_code=1) == "bad"
    assert sub(exit_code=None, aborted=True) == "bad"
    assert sub(exit_code=None) == "run"
    assert sub(has_log=False) == "bad"
    assert classify(training=True, exit_code=1)["level"] == "bad"


def test_notes_are_yellow():
    assert sub(notes=["Gesundheitscheck fehlgeschlagen"]) == "warn"
    assert classify(training=True, exit_code=0, flags=["prefit fetch failed"])["level"] == "warn"
    assert classify(training=True, exit_code=0)["level"] == "ok"
    assert sub(no_submit=True, submitted=0) == "warn"
