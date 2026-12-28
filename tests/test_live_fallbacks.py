"""D-1 fallbacks and live schedule (decisions Teja 09.12.2026, docs/notion/umsetzung_d1.md section 7)."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from pipeline.features import icon_d1
from pipeline.operational import live_cutoff as lc
from pipeline.operational import schedule as sch

B = ZoneInfo("Europe/Berlin")
RUN = pd.Timestamp("2026-12-09")
TARGET = pd.Timestamp("2026-12-10")


# ----------------------------------------------------------------------------- schedule
def test_chain_and_times():
    assert sch.chain("D-1_12") == ["D-1_11", "D-1_10", "D-1_09", "D-1_08", "D-1_07", "D-2"]
    assert sch.chain("D-1_07") == ["D-2"] and sch.chain("D-2") == [] and sch.chain("D-3") == []
    # from 11:00 (Teja 11.12.): main runs D-3, D-2, D-1_12, then the retries in reverse order, 10 min apart
    order = sorted((v[0], c, "main") for c, v in sch.DAY.items() if v[0] >= (11, 0))
    order += sorted((v[1], c, "retry") for c, v in sch.DAY.items() if v[1] >= (11, 0))
    assert [(c, k) for _, c, k in sorted(order)] == [("D-3", "main"), ("D-2", "main"), ("D-1_12", "main"),
                                                     ("D-1_12", "retry"), ("D-2", "retry"), ("D-3", "retry")]
    for c, (main, retry) in sch.DAY.items():
        assert main < retry < sch.DEADLINE[c], c


def test_last_chance_and_fit_budget():
    at = lambda h, m: datetime(2026, 12, 9, h, m, tzinfo=B)  # noqa: E731
    assert not sch.is_last_chance("D-1_09", RUN, at(8, 15), False)
    assert sch.is_last_chance("D-1_09", RUN, at(8, 15), True)
    assert sch.is_last_chance("D-1_09", RUN, at(8, 31), False)
    assert sch.fit_budget_end("D-1_09", RUN, at(8, 15), False) == at(8, 30)   # main run: until the retry
    assert sch.fit_budget_end("D-1_09", RUN, at(8, 30), True) == at(8, 55)    # last chance: deadline - 5 min
    # LEAR (900 s x 1.5) never fits between main run and retry; the NN (80 s x 1.5) does
    assert not sch.can_refit("lear", at(8, 15), at(8, 30))
    assert sch.can_refit("nn point", at(8, 15), at(8, 30))
    assert lc.refit_allowed("lear", None)


def test_task_list():
    t = {name: (h, m, args) for name, h, m, args in sch.tasks()}
    # phase 2 (switched on 09.12.2026): D-1_10 has its own model, preparation 09:05, final run 09:53, R0 at 09:58
    assert sch.PHASE2 and not sch.FALLBACK_ONLY
    assert t["DayAhead D-1 train"][2] == "-Cutoff D-1_07,D-1_08,D-1_09,D-1_10,D-1_11,D-1_12 -Prefit"
    assert t["DayAhead D-1_10 prepare"] == (9, 5, "-Cutoff D-1_10 -Prepare")
    assert t["DayAhead D-1_10 main"] == (9, 53, "-Cutoff D-1_10 -Finalize")
    assert t["DayAhead D-1_10 retry"] == (9, 58, "-Cutoff D-1_10 -Retry -FallbackOnly")
    assert t["DayAhead D-1_12 retry"] == (11, 30, "-Cutoff D-1_12 -Retry")
    assert not any(n in t for n in sch.OBSOLETE_TASKS)


def test_weather_fallback_hours():
    assert icon_d1.live_hours("D-1_07", RUN) == ("03", "00")
    assert icon_d1.live_hours("D-1_09", RUN) == ("06", "03", "00")
    assert icon_d1.live_hours("D-1_10", pd.Timestamp("2026-07-09")) == ("03", "00")   # summer time
    assert icon_d1.live_hours("D-1_12", pd.Timestamp("2026-07-09")) == ("06", "03", "00")
    assert "00" not in icon_d1.TRAIN_HOURS  # 00 UTC is a live fallback only, never in the training table


# ----------------------------------------------------------------------------- R2
def _frame(day, vals):
    idx = pd.MultiIndex.from_product([[day], range(1, 97)], names=["delivery_date", "mtu"])
    return pd.DataFrame({c: np.full(96, v, float) for c, v in vals.items()}, index=idx)


def test_r2_fills_maxbex_and_load_from_previous_day(monkeypatch):
    prev = {"maxbex_imp": 1.0, "maxbex_exp": 2.0, "netpos_min": -3.0, "netpos_max": 4.0, "load_de": 50.0,
            "load_nb": 60.0}

    def fake(group, day, mtus):
        assert day == RUN
        return {c: np.full(len(mtus), prev[c]) for c in lc.FILL_COLUMNS[group]}
    monkeypatch.setattr(lc, "previous_day_values", fake)
    cols = {c: np.nan for c in prev} | {"price_lag1": 7.0}
    f, f_live = _frame(TARGET, cols), _frame(TARGET, cols)
    f_live.loc[(TARGET, 5), "load_de"] = 99.0  # an existing value is kept
    log = lc.Log()
    lc.fill_from_previous_day("D-1_12", [f, f_live], TARGET, log)
    assert (f["maxbex_imp"] == 1.0).all() and (f_live["load_nb"] == 60.0).all()
    assert f_live.loc[(TARGET, 5), "load_de"] == 99.0 and f_live.loc[(TARGET, 6), "load_de"] == 50.0
    assert sum(x.startswith("R2:") for x in log.flags) == 2
    # 11 Uhr: only MaxBex is filled, a missing day-ahead load (its new information) stays missing -> R0
    g = _frame(TARGET, cols)
    lc.fill_from_previous_day("D-1_11", [g], TARGET, lc.Log())
    assert g["maxbex_exp"].notna().all() and g["load_de"].isna().all()
    assert lc.missing_inputs(g, TARGET) == ["day-ahead load"]


def _week(first, last, drop=()):
    days = pd.date_range(first, last)
    w = pd.DataFrame({"load_week_min": np.arange(len(days)) + 40000.0, "load_week_max": np.arange(len(days)) + 60000.0},
                     index=days)
    return w.drop(pd.DatetimeIndex(list(drop)))


@pytest.mark.parametrize("target,last,ref", [
    ("2026-12-28", "2026-12-27", "2026-12-21"),  # Monday: the Monday before
    ("2027-01-01", "2026-12-27", "2026-12-27"),  # holiday: the last Sunday
    ("2027-01-04", "2026-12-27", "2026-12-21"),  # the week before is not published either: two weeks back
    ("2027-01-08", "2026-12-27", "2026-12-18"),  # Friday: 01.01. missing, 25.12. is a holiday
    ("2027-01-28", "2026-12-27", None),          # nothing within 4 weeks (24.12. is 5 weeks back)
])
def test_week_load_reference(target, last, ref):
    got = lc.week_load_reference(_week("2026-12-01", last), pd.Timestamp(target))
    assert got == (None if ref is None else pd.Timestamp(ref))


@pytest.mark.parametrize("cutoff", ["D-1_11", "D-1_12"])
def test_r2_fills_the_week_load(monkeypatch, cutoff):
    target, before = pd.Timestamp("2026-12-28"), pd.Timestamp("2026-12-27")
    week = _week("2026-12-01", "2026-12-27")
    monkeypatch.setattr(lc.fb, "week_load", lambda: week)
    nan = {"load_week_min": np.nan, "load_week_max": np.nan}
    f = pd.concat([_frame(before, nan), _frame(target, nan)])
    f_live, log = f.copy(), lc.Log()
    lc.fill_week_load(cutoff, [f, f_live], target, log)
    for x in (f, f_live):
        assert (x.loc[target, "load_week_max"] == week.at[pd.Timestamp("2026-12-21"), "load_week_max"]).all()
        assert x.loc[before, "load_week_min"].isna().all()  # only the target row, never a training day
    assert "week load" not in lc.missing_inputs(f_live, target)
    assert len(log.flags) == 1 and log.flags[0].startswith("R2: week load of 2026-12-28 missing, filled with 2026-12-21")


def test_week_load_untouched_when_published_or_not_used(monkeypatch):
    monkeypatch.setattr(lc.fb, "week_load", lambda: _week("2026-12-01", "2026-12-27"))
    f, log = _frame(TARGET, {"load_week_min": 1.0, "load_week_max": 2.0}), lc.Log()
    lc.fill_week_load("D-1_12", [f], TARGET, log)
    assert (f["load_week_min"] == 1.0).all() and not log.flags
    g = _frame(TARGET, {"load_week_min": np.nan, "load_week_max": np.nan})
    for cutoff in ("D-1_07", "D-1_08", "D-1_09", "D-1_10"):  # 08-10: no substitute, rule R0
        lc.fill_week_load(cutoff, [g], TARGET, log)
        assert g["load_week_min"].isna().all() and not log.flags
    assert "week load" in lc.missing_inputs(g, TARGET)


# ----------------------------------------------------------------------------- R0
def _payload(day, cid, v):
    return {"challenge_id": cid, "target_start": f"{day}T00:00:00+01:00", "values": [v] * 96}


def _write_payloads(live, cutoff, day, v):
    d = live / cutoff / day
    d.mkdir(parents=True)
    for m in lc.MODELS:
        (d / f"payload_{m}_point.json").write_text(json.dumps(_payload(day, "2", v)))
        (d / f"payload_{m}_quantile.json").write_text(json.dumps(_payload(day, "8", [v] * 5)))


def test_fallback_only_resubmits_the_nearest_predecessor(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "LIVE", tmp_path)
    monkeypatch.setattr(lc, "REPO", tmp_path)
    _write_payloads(tmp_path, "D-1_08", "2026-12-10", 8.0)
    _write_payloads(tmp_path, "D-2", "2026-12-10", 2.0)
    with pytest.raises(SystemExit) as e:  # R0 only (the 09:58 retry of D-1_10); 09 has nothing -> 08 is used
        lc.main(["--cutoff", "D-1_10", "--run-date", "2026-12-09", "--fallback-only"])
    assert e.value.code == 0
    out = tmp_path / "D-1_10" / "2026-12-10"
    # test run (no --submit): the R0 copy is shown as .r0.json, never as the cut-off's payload
    assert json.loads((out / "payload_nn_point.r0.json").read_text())["values"][0] == 8.0
    assert not (out / "payload_nn_point.json").exists() and not (out / "fallback_nn_point.json").exists()
    log = json.loads((out / "run_log.json").read_text())
    assert any(f.startswith("R0:") and "would submit" in f and "D-1_08" in f for f in log["flags"])


def test_missing_input_waits_at_main_run_and_falls_back_at_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "LIVE", tmp_path)
    monkeypatch.setattr(lc, "REPO", tmp_path)
    _write_payloads(tmp_path, "D-1_10", "2026-12-10", 10.0)

    def no_load(*_a, **_k):
        raise lc.NeedFallback("target 2026-12-10 has incomplete inputs: day-ahead load")
    monkeypatch.setattr(lc, "forecast", no_load)
    sent = []

    def fake_submit(cutoff, m, k, p, out, base, key, log, extra=None):
        sent.append((m, k, extra["fallback_from"]))
        (out / f"submitted_{m}_{k}.json").write_text("{}")
    monkeypatch.setattr(lc, "submit_one", fake_submit)
    monkeypatch.setattr(lc, "env_value", lambda name: "key")
    # main run before the retry time: nothing submitted, exit 0
    monkeypatch.setattr(lc, "last_chance", lambda *a: False)
    lc.main(["--cutoff", "D-1_11", "--submit"])
    assert sent == []
    # retry: the D-1_10 payloads go to all three accounts
    monkeypatch.setattr(lc, "last_chance", lambda *a: True)
    class Clock(datetime):  # 10:45 on the run day, before the 11:00 deadline
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 9, 10, 45, tzinfo=B)
    monkeypatch.setattr(lc, "datetime", Clock)
    lc.main(["--cutoff", "D-1_11", "--submit", "--final-attempt", "--run-date", "2026-12-09"])
    assert len(sent) == 6 and {s[2] for s in sent} == {"D-1_10"}


def test_d2_and_d3_have_no_r0(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "LIVE", tmp_path)

    def stop(*_a, **_k):
        raise lc.NeedFallback("anything")
    monkeypatch.setattr(lc, "forecast", stop)
    with pytest.raises(SystemExit) as e:
        lc.main(["--cutoff", "D-2", "--run-date", "2026-12-09"])
    assert "no fallback" in str(e.value.code)


def test_r0_submission_keeps_the_own_unsent_payload(tmp_path, monkeypatch):
    """Review 09.12.: an R0 copy replaces payload_*.json only after a successful submission; the own forecast that
    could not be submitted stays as .unsent.json, so the next cut-off's R0 finds what was really submitted."""
    monkeypatch.setattr(lc, "LIVE", tmp_path)
    monkeypatch.setattr(lc, "REPO", tmp_path)
    _write_payloads(tmp_path, "D-1_08", "2026-12-10", 8.0)
    _write_payloads(tmp_path, "D-1_09", "2026-12-10", 9.0)  # own payloads, not submitted (e.g. upload error)

    def fake_submit(cutoff, m, k, p, out, base, key, log, extra=None):
        if m == "sqra":
            return "HTTPError: 500"
        (out / f"submitted_{m}_{k}.json").write_text("{}")
    monkeypatch.setattr(lc, "submit_one", fake_submit)
    monkeypatch.setattr(lc, "env_value", lambda name: "key")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 9, 8, 40, tzinfo=B)
    monkeypatch.setattr(lc, "datetime", Clock)
    a = type("A", (), {"cutoff": "D-1_09", "models": "ensemble,sqra,nn", "submit": True})()
    out = tmp_path / "D-1_09" / "2026-12-10"
    failed = lc.fallback_submit(a, RUN, TARGET, out, lc.Log(), "test")
    assert failed == ["sqra point: HTTPError: 500", "sqra quantile: HTTPError: 500"]
    assert json.loads((out / "payload_nn_point.json").read_text())["values"][0] == 8.0      # submitted R0 copy
    assert json.loads((out / "payload_nn_point.unsent.json").read_text())["values"][0] == 9.0  # own forecast kept
    assert json.loads((out / "payload_sqra_point.json").read_text())["values"][0] == 9.0    # not submitted: untouched
    assert not (out / "fallback_sqra_point.json").exists()


def test_submission_reservation(tmp_path, monkeypatch):
    """Only one run may submit a model/kind: a second run finds the reservation (and later the marker)."""
    from pipeline.operational import energy_arena as ea
    calls = []
    monkeypatch.setattr(ea, "submit_with_record", lambda **kw: calls.append(1) or {"id": 1})
    monkeypatch.setattr(ea, "submission_record_path", lambda *a: tmp_path / "rec.json")
    monkeypatch.setattr(lc, "LIVE", tmp_path)
    p = _payload("2026-12-10", "2", 1.0)
    assert lc.submit_one("D-1_09", "nn", "point", p, tmp_path, "b", "k", lc.Log()) is None
    assert lc.submit_one("D-1_09", "nn", "point", p, tmp_path, "b", "k", lc.Log()) == lc.SKIP
    (tmp_path / "submitting_sqra_point.lock").write_text("other run")
    err = lc.submit_one("D-1_09", "sqra", "point", p, tmp_path, "b", "k", lc.Log())
    assert err == "submission in progress by another run" and len(calls) == 1


def test_missing_inputs_names_the_previous_day_for_dwind():
    f = _frame(TARGET, {"price_lag1": 1.0, "ws_c5_00": 5.0})
    assert lc.missing_inputs(f, TARGET) == ["previous-day weather for dwind (no row for 2026-12-09)"]


def test_schedule_fields(capsys):
    sch.main(["--cutoff", "D-1_12", "--field", "late_retry"])
    sch.main(["--cutoff", "D-2", "--field", "chain"])
    sch.main(["--field", "prefit_latest"])
    assert capsys.readouterr().out.split("\n")[:3] == ["11:54", "", "05:50"]


# ----------------------------------------------------------------------------- R1 (28.12.2026)
@pytest.mark.parametrize("last,stored,night,expected", [
    ("2026-12-27", None, True, True),      # not published: the night run fits the variant without week load
    ("2026-12-28", None, True, False),     # published: regular model
    ("2026-12-27", None, False, True),     # no night models: the data decide
    ("2026-12-28", "without", False, True),   # published after the night run: stay with the night models
    ("2026-12-27", "with", False, False),     # regular night models: rules R2 (11, 12) and R0 as before
    ("2026-12-28", "without", True, False),   # a new night run always looks at the data
])
def test_r1_decision(monkeypatch, tmp_path, last, stored, night, expected):
    target = pd.Timestamp("2026-12-28")
    monkeypatch.setattr(lc.fb, "week_load", lambda: _week("2026-12-01", last))
    monkeypatch.setattr(lc.pf, "MODELS", tmp_path)
    if stored:
        cols = ["level"] + (lc.WEEK_LOAD_COLUMNS if stored == "with" else [])
        lc.pf.save(lc.pf.model_dir("D-1_09", target) / "nn_point.pkl", {"cols": cols})
    assert lc.without_week_load("D-1_09", target, night) is expected
    assert not lc.without_week_load("D-1_07", target, night) and not lc.without_week_load("D-1_08", target, night)


def test_r1_flag_is_shown_as_a_fallback():
    from pipeline.operational.run_status import flag_level
    assert flag_level("R1: week load of 2026-12-29 missing at the training, models without week load") == "warn"
