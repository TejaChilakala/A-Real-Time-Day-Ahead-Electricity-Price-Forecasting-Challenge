"""Pure-Python checks of the LSDF ICON-D2 extraction helpers (no LSDF access, no eccodes needed)."""

import importlib.util
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("x", REPO / "scripts" / "data" / "extract_lsdf_icon_d2.py")
X = importlib.util.module_from_spec(spec)
sys.modules["x"] = X
spec.loader.exec_module(X)


def _msg(payload: bytes) -> bytes:
    total = 16 + len(payload)
    return b"GRIB" + b"\x00\x00\x00\x02" + total.to_bytes(8, "big") + payload


def test_split_grib_concatenated_messages():
    a, b = _msg(b"x" * 10), _msg(b"y" * 3)
    assert X.split_grib(a + b) == [a, b]


def test_leads_cover_next_berlin_day_plus_one():
    # Delivery day D starts at 22:00 UTC (summer) or 23:00 UTC (winter) on the run day D-1 and lasts
    # 24 h; one lead before the start is needed to de-accumulate the radiation.
    for hour in ("00", "03", "06", "09"):
        h, leads = int(hour), X.leads_for(hour)
        assert leads == list(range(min(leads), max(leads) + 1))
        assert min(leads) <= 22 - h - 1          # summer start minus one
        assert max(leads) >= 23 - h + 23         # last winter hour
        assert max(leads) <= 48


def test_member_regex():
    name = "icon-d2-eps/06/u_10m/icon-d2-eps_germany_icosahedral_single-level_2026072006_017_2d_u_10m.grib2.bz2"
    m = X.MEMBER_RE.search(name)
    assert m.groups() == ("2026072006", "017", "u_10m")


def test_region_weights_sum_to_one():
    w = pd.read_csv(X.WEIGHTS)
    s = w.groupby("region").weight.sum()
    assert len(s) == 41 and (abs(s - 1) < 1e-6).all()
    assert w.cell.between(0, X.N_CELLS - 1).all()


def test_new_and_legacy_member_names():
    names = [
        "icon-d2-eps/15/aswdifd_s/icon-d2-eps_native_2026120615_surface_e01_0060m_aswdifd_s.grib2",
        "icon-d2-eps/15/aswdifd_s/icon-d2-eps_native_2026120615_surface_e02_0060m_aswdifd_s.grib2",
        "icon-d2-eps/15/aswdifd_s/icon-d2-eps_native_2026120615_surface_e01_0030m_aswdifd_s.grib2",
    ]
    m, fmt = X.list_members(names, "2026120615")
    assert fmt == "new" and set(m) == {0, 1}
    assert [(mem, mi) for _, mem, mi in m[1]] == [(1, 60), (2, 60)] and m[0][0][1:] == (1, 30)
    det = ["icon-d2/06/aswdir_s/icon-d2_native_2026120606_surface_det_0900m_aswdir_s.grib2",
           "icon-d2/06/aswdir_s/icon-d2_native_2026120606_surface_det_0915m_aswdir_s.grib2"]
    m, fmt = X.list_members(det, "2026120606")       # probe 06.12.: '_det_' token was not matched
    assert fmt == "new" and [(mem, mi) for _, mem, mi in m[15]] == [(None, 900), (None, 915)]
    legacy = ["a/icon-d2_germany_regular-lat-lon_single-level_2026111006_017_2d_t_2m.grib2.bz2",
              "a/icon-d2_germany_icosahedral_single-level_2026111006_017_2d_t_2m.grib2.bz2"]
    m, fmt = X.list_members(legacy, "2026111006")
    assert fmt == "legacy-ico" and len(m[17]) == 1 and "icosahedral" in m[17][0][0]
    m, fmt = X.list_members(legacy[:1], "2026111006")
    assert fmt == "legacy-regular"


def test_step_minutes():
    assert X._step_minutes("900m", 1) == 900
    assert X._step_minutes("15", 1) == 900
    assert X._step_minutes("900", 0) == 900


def test_dwd_fetch_steps_and_url():
    sys.path.insert(0, str(REPO / "scripts" / "data"))
    import fetch_icon_d2_dwd as F

    leads = X.leads_for("03")
    assert F.wanted_steps("u_10m", "03") == [ld * 60 for ld in leads]
    rad = F.wanted_steps("aswdir_s", "03")
    assert rad[0] == leads[0] * 60 and rad[-1] == leads[-1] * 60 and len(rad) == 4 * (len(leads) - 1) + 1
    assert F.run_url("aswdir_s", pd.Timestamp("2026-12-07"), "06").endswith(
        "/ASWDIR_S/r/2026-12-07T06%3A00/s/")
