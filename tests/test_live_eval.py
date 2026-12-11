"""Live evaluation (scripts/analysis/live_eval.py): stdlib GW equals evaluation_core.GW_loss, losses, A/B logic."""

import importlib.util
import math
import random
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("live_eval", REPO / "scripts" / "analysis" / "live_eval.py")
LE = importlib.util.module_from_spec(spec)
spec.loader.exec_module(LE)


@pytest.mark.parametrize("seed", range(6))
def test_gw_matches_evaluation_core(seed):
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    from evaluation.evaluation_core import GW_loss
    rng = random.Random(seed)
    n = rng.choice([5, 12, 40])
    a = [rng.gauss(10, 3) for _ in range(n)]
    b = [x + rng.gauss(0.5 * (seed % 3 - 1), 2) for x in a]
    ref = GW_loss(np.array(a)[:, None], np.array(b)[:, None])
    assert LE.gw_p(a, b) == pytest.approx(ref, abs=1e-9)
    assert LE.gw_p(b, a) == pytest.approx(GW_loss(np.array(b)[:, None], np.array(a)[:, None]), abs=1e-9)


def test_gw_identical_and_short():
    assert LE.gw_p([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert LE.gw_p([1, 2, 3], [0, 1, 2]) is None  # fewer than 3 differentials after the lag


def test_holm():
    assert LE.holm({"a": 0.01, "b": 0.04, "c": 0.5}) == {"a": 0.03, "b": 0.08, "c": 0.5}
    assert LE.holm({"a": None, "b": 0.02}) == {"a": None, "b": 0.02}


def test_day_loss():
    y = [10.0, 20.0]
    assert LE.day_loss("point", [12.0, 16.0], y)["loss"] == pytest.approx(math.sqrt((4 + 16) / 2))
    q = [[0, 5, 10, 15, 20], [0, 5, 10, 15, 100]]
    d = LE.day_loss("quantile", q, y)
    assert d["cov95"] == 1.0 and d["cov50"] == 0.5 and d["w95"] == 60 and d["w50"] == 10
    assert LE.day_loss("point", [1.0], y) is None  # MTU count differs


def test_benchmark_monday_and_holiday(monkeypatch):
    def fake(path, days):
        return {d: [float(int(d[-2:]))] * 2 for d in days}
    monkeypatch.setattr(LE, "read_prices", fake)
    b = LE.benchmarks({"2026-12-14", "2026-12-15", "2026-12-25"})  # Monday, Tuesday, holiday
    assert b["2026-12-14"]["naive_d1"] == b["2026-12-14"]["naive_d7"] == [7.0, 7.0]
    assert b["2026-12-15"]["naive_d1"] == [14.0, 14.0]
    assert b["2026-12-25"]["naive_d1"] == [18.0, 18.0]


def _fc(v, sent=True, frm=None):
    p = {"values": v, "sent": sent}
    if frm:
        p["from"] = frm
    return p


def test_hypothesis_a_r0_and_phase2():
    y = [100.0] * 4
    fc = {}
    for t, e09, e10 in (("2026-12-10", 5, 50), ("2026-12-11", 10, 10), ("2026-12-12", 10, 4)):
        fc[t] = {"D-1_09": {"nn_point": _fc([100 + e09] * 4)},
                 "D-1_10": {"nn_point": _fc([100 + e10] * 4, frm="D-1_09" if e10 == e09 else None)},
                 "D-1_11": {"nn_point": _fc([100 + e10] * 4, sent=False)}}
    r = LE.evaluate(fc, {t: y for t in fc}, {})
    s = r["hyp_a"]["nn_point"]["as_submitted"]["D-1_09->D-1_10"]
    assert s["n"] == 2  # 10.12. is before phase 2
    assert s["loss_a"] == 10 and s["loss_b"] == 7 and s["share_better"] == 0.5
    assert r["hyp_a"]["nn_point"]["without_r0"]["D-1_09->D-1_10"]["n"] == 1  # 11.12. R0 copy excluded
    assert r["hyp_a"]["nn_point"]["as_submitted"]["D-1_10->D-1_11"]["n"] == 0  # unsent payloads do not count


def test_hypothesis_b_sign():
    y = [0.0] * 4
    fc = {t: {"D-1_11": {"sqra_point": _fc([20.0] * 4), "nn_point": _fc([20.0] * 4)},
              "D-1_12": {"sqra_point": _fc([5.0] * 4), "nn_point": _fc([15.0] * 4)}}
          for t in ("2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14", "2026-12-15")}
    b = LE.evaluate(fc, {t: y for t in fc}, {})["hyp_b"]["point"]
    assert b["n"] == 5 and b["mean_d"] == 10 and b["share_d_pos"] == 1.0  # LEAR gains 15, NN 5
