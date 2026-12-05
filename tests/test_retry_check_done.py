"""Retry task (decision 05.12.2026): live_cutoff --check-done exits 0 only if every submission marker exists."""

import pytest

from pipeline.operational import live_cutoff as lc


def test_check_done(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "LIVE", tmp_path)
    out = tmp_path / "D-2" / "2026-12-07"
    out.mkdir(parents=True)
    args = ["--cutoff", "D-2", "--run-date", "2026-12-05", "--check-done"]
    with pytest.raises(SystemExit) as e:
        lc.main(args)
    assert e.value.code == 1
    for m in ("ensemble", "sqra", "nn"):
        for k in ("point", "quantile"):
            if (m, k) != ("nn", "quantile"):
                (out / f"submitted_{m}_{k}.json").write_text("{}")
    assert lc.submissions_missing(out, "ensemble,sqra,nn") == ["nn quantile"]
    with pytest.raises(SystemExit) as e:
        lc.main(args)
    assert e.value.code == 1
    (out / "submitted_nn_quantile.json").write_text("{}")
    with pytest.raises(SystemExit) as e:
        lc.main(args)
    assert e.value.code == 0
    assert sorted(p.name for p in out.iterdir())[0].startswith("submitted_")  # nothing else written
