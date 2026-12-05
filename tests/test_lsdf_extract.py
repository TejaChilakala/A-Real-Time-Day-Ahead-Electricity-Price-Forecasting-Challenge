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
    assert len(s) == 35 and (abs(s - 1) < 1e-6).all()
    assert w.cell.between(0, X.N_CELLS - 1).all()
