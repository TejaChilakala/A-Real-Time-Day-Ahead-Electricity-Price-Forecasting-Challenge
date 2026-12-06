"""Weather download retry (06.12.2026): a crashed IFS download is retried once single-threaded and flagged."""

from pipeline.operational import live_cutoff as lc


def _fake_py(codes, calls):
    def py(script, *args):
        calls.append((script, args))
        return codes.pop(0)
    return py


def test_success_needs_no_retry(monkeypatch):
    calls = []
    monkeypatch.setattr(lc, "_py", _fake_py([0], calls))
    log = lc.Log()
    assert lc.fetch_weather("fetch_ifs_ens_google.py", "2026-12-06", "2026-12-06", log, ("--fields-parallel", "1")) == 0
    assert len(calls) == 1 and log.flags == []


def test_crash_is_retried_serially_and_flagged(monkeypatch):
    calls = []
    monkeypatch.setattr(lc, "_py", _fake_py([3221226505, 0], calls))
    log = lc.Log()
    rc = lc.fetch_weather("fetch_ifs_ens_google.py", "2026-12-06", "2026-12-06", log,
                          ("--runs-parallel", "1", "--fields-parallel", "1"))
    assert rc == 0
    assert calls[1] == ("fetch_ifs_ens_google.py", ("--start", "2026-12-06", "--end", "2026-12-06",
                                                    "--runs-parallel", "1", "--fields-parallel", "1"))
    assert len(log.flags) == 1 and "0xC0000409" in log.flags[0]


def test_failed_retry_returns_code_and_flags_twice(monkeypatch):
    calls = []
    monkeypatch.setattr(lc, "_py", _fake_py([-1073740791, 1], calls))
    log = lc.Log()
    assert lc.fetch_weather("fetch_ifs_google.py", "2026-12-06", "2026-12-06", log, ("--workers", "1")) == 1
    assert len(log.flags) == 2 and "0xC0000409" in log.flags[0]
