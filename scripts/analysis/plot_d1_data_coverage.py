"""D-1 training data coverage per source and delivery day, from 01.10.2025 (descriptive, 07.12.2026).

Reads what is actually in data/training/ (no assumptions): a delivery day counts for a source if the file holds it.
Weather runs map to delivery day = run day + 1 (D-1 cut-offs use the run of the day before delivery).
Also draws the planned wind source of the 120 m variant (decision pending, 07.12.2026):
    LSDF 09 UTC 10 m, converted   10.-25.10.2025 (no 06 UTC in the LSDF before 25.10.2025)
    LSDF 06 UTC 10 m, converted   26.10.2025 - 02.04.2026 and empty Open-Meteo runs
    Open-Meteo 120 m 06 UTC        from 03.04.2026
Outputs: reports/d1_backtest/data_coverage.png, reports/d1_backtest/data_coverage.json
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
TR = REPO / "data" / "training"
OUT = REPO / "reports" / "d1_backtest"
START, END = pd.Timestamp("2025-10-01"), pd.Timestamp("2026-12-08")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, AQUA, VIOLET = "#257de0", "#f47230", "#00b894", "#6a4ce2"


def _berlin_days(path: Path, col: str = "timestamp_berlin", min_rows: int = 1, **flt) -> set:
    d = pd.read_csv(path)
    for k, v in flt.items():
        d = d[d[k] == v]
    day = pd.to_datetime(d[col].str[:10])
    n = day.value_counts()
    return set(n[n >= min_rows].index)


def _run_days(folder: Path, hour: str) -> set:
    return {pd.Timestamp(f.name[:8]) + pd.Timedelta(days=1) for f in folder.rglob(f"*_{hour}.parquet")}


def coverage() -> dict:
    cov = {}
    cov["SDAC price, 15 min"] = _berlin_days(TR / "entsoe" / "day_ahead_prices_DE_LU_sdac.csv", min_rows=92,
                                             resolution_min=15)
    g = pd.read_csv(TR / "gas_the" / "the_gas_day_index.csv")
    cov["THE gas index"] = set(pd.to_datetime(g["gas_day"]) + pd.Timedelta(days=2))  # gas day = delivery - 2 (ii)
    cov["ENTSO-E week load (08, 09)"] = set(pd.to_datetime(pd.read_csv(TR / "entsoe" / "load_week_DE_LU.csv")["delivery_day"]))
    for h in ("03", "06", "09"):
        cov[f"LSDF ICON-D2 10 m, {h} UTC"] = _run_days(TR / "lsdf_icon_d2" / "det", h)
    cov["LSDF ICON-D2-EPS"] = _run_days(TR / "lsdf_icon_d2" / "eps", "03") | _run_days(TR / "lsdf_icon_d2" / "eps", "06") \
        | _run_days(TR / "lsdf_icon_d2" / "eps", "00")
    w = pd.read_parquet(TR / "open_meteo" / "icon_d2_wind120" / "wind120_runs.parquet")
    w["rd"] = w["run_utc"].dt.tz_localize(None).dt.normalize()
    w["day"] = w["timestamp_utc"].dt.tz_convert("Europe/Berlin").dt.tz_localize(None).dt.normalize()
    w = w[w["day"] == w["rd"] + pd.Timedelta(days=1)]
    for h in (3, 6):
        x = w[w["run_utc"].dt.hour == h].groupby("day")["wind_speed_120m"].agg(["count", "size"])
        cov[f"Open-Meteo 120 m, {h:02d} UTC"] = set(x[(x["count"] == x["size"]) & (x["size"] >= 29 * 23)].index)
    return {k: {d for d in v if START <= d <= END} for k, v in cov.items()}


def planned_wind(cov: dict) -> pd.Series:
    days = pd.date_range("2025-10-10", END)
    om, l6, l9 = cov["Open-Meteo 120 m, 06 UTC"], cov["LSDF ICON-D2 10 m, 06 UTC"], cov["LSDF ICON-D2 10 m, 09 UTC"]
    src = []
    for d in days:
        src.append("OM 120 m" if d in om else "LSDF 06 conv." if d in l6 else "LSDF 09 conv." if d in l9 else "missing")
    return pd.Series(src, index=days)


def _segments(days: set):
    s = sorted(days)
    if not s:
        return []
    out, a, b = [], s[0], s[0]
    for d in s[1:]:
        if d - b == pd.Timedelta(days=1):
            b = d
        else:
            out.append((a, b))
            a = b = d
    out.append((a, b))
    return out


def main() -> None:
    cov = coverage()
    plan = planned_wind(cov)
    rows = list(cov)
    fig, ax = plt.subplots(figsize=(11, 5.6))
    for i, k in enumerate(rows):
        for a, b in _segments(cov[k]):
            ax.barh(i, (b - a).days + 1, left=a, height=0.55, color=BLUE, edgecolor="white", lw=0.3)
    i = len(rows)
    pc = {"LSDF 09 conv.": VIOLET, "LSDF 06 conv.": ORANGE, "OM 120 m": AQUA}
    for k, c in pc.items():
        for a, b in _segments(set(plan.index[plan == k])):
            ax.barh(i, (b - a).days + 1, left=a, height=0.55, color=c, edgecolor="white", lw=0.3)
    rows.append("Planned wind (120 m variant)")
    for (a, b), lab in (((pd.Timestamp("2026-06-05"), pd.Timestamp("2026-08-31")), "Tuning"),
                        ((pd.Timestamp("2026-09-01"), pd.Timestamp("2026-11-30")), "Test autumn"),
                        ((pd.Timestamp("2026-12-01"), pd.Timestamp("2026-12-06")), "")):
        ax.barh(-1, (b - a).days + 1, left=a, height=0.55, color=GRID, edgecolor="white", lw=1)
        ax.text(a + (b - a) / 2, -1, lab, ha="center", va="center", color=INK, fontsize=8)
    ax.text(pd.Timestamp("2026-12-01"), -1.55, "Dec  ", ha="right", va="center", color=INK2, fontsize=8)
    ax.set_yticks([-1, *range(len(rows))])
    ax.set_yticklabels(["Evaluation periods", *rows])
    ax.set_ylim(len(rows) - 0.4, -1.9)
    ax.set_xlim(START, END + pd.Timedelta(days=2))
    ax.grid(axis="y", visible=False)
    for k, c in pc.items():
        ax.barh(-5, 1, left=START, color=c, label=k)
    ax.barh(-5, 1, left=START, color=BLUE, label="available")
    ax.legend(ncol=4, loc="lower left", bbox_to_anchor=(0, -0.16), frameon=False)
    ax.set_title("D-1 training data by delivery day (weather: run day + 1)", loc="left", color=INK)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "data_coverage.png", dpi=200)
    plt.close(fig)
    res = {"source": "scripts/analysis/plot_d1_data_coverage.py", "range": [str(START.date()), str(END.date())]}
    for k, v in cov.items():
        seg = _segments(v)
        res[k] = {"n_days": len(v), "first": str(min(v).date()) if v else None, "last": str(max(v).date()) if v else None,
                  "gaps": [f"{(b + pd.Timedelta(days=1)).date()}..{(a2 - pd.Timedelta(days=1)).date()}"
                           for (a, b), (a2, b2) in zip(seg, seg[1:])]}
    res["planned_wind"] = {k: {"n_days": int((plan == k).sum()),
                               "segments": [f"{a.date()}..{b.date()}" for a, b in _segments(set(plan.index[plan == k]))]}
                           for k in ("LSDF 09 conv.", "LSDF 06 conv.", "OM 120 m", "missing")}
    (OUT / "data_coverage.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK})
    main()
