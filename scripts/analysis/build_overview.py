"""Project overview: collect the key numbers from the repo and draw the overview figures (11.12.2026).

Nothing here is computed anew from forecasts: every result number is read from an existing JSON under reports/
(source path stored next to it), data coverage is counted from the files under data/training/, and the live status
from the submission markers under results/live/. The output feeds the overview page and the thesis figures.

Output (reports/overview/):
    overview.json                      all numbers used by the figures and the overview page, each with its source
    pipeline.svg                       data -> features -> models -> live -> Energy Arena (hand-drawn SVG)
    information_matrix.{png,svg}       which information each cut-off has (decisions in docs/notion/)
    cutoff_ladder_point.{png,svg}      point RMSE per day by cut-off, autumn 01.09.-30.11.2026 (n = 91)
    cutoff_ladder_quantile.{png,svg}   quantile pinball per day by cut-off, same days
    hypothesis_a_steps.{png,svg}       gain per neighbouring step 09 -> 10 -> 11 -> 12, Holm-corrected GW
    data_coverage.{png,svg}            available days per source
    live_status.{png,svg}              submitted payloads per cut-off and delivery day since 10.12.2026
    index.html                         self-contained overview page (template scripts/analysis/overview_template.html)

All backtest numbers have in-sample character (test days seen, configurations chosen on them); the live test
10.12.2026-10.01.2027 is the only independent test.

Usage (repository root):
    python scripts/analysis/build_overview.py
"""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
REP = REPO / "reports"
OUT = REP / "overview"
TRAIN = REPO / "data" / "training"
LIVE = REPO / "results" / "live"
# a planned R0 (cut-off without a live model of its own yet) is green, as in pipeline/operational/run_status.py
PLANNED_R0_MARK = "has no live model yet"
WEEKDAY = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

# categorical slots of the dataviz reference palette (validated: first three slots pass all pairs)
C_NN, C_LEAR, C_ENS = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

CUTOFFS = ["D-3", "D-2", "D-1_07", "D-1_08", "D-1_09", "D-1_10", "D-1_11", "D-1_12"]
LABEL = {"D-3": "D-3\n12:00", "D-2": "D-2\n12:00", "D-1_07": "D-1\n07:00", "D-1_08": "D-1\n08:00",
         "D-1_09": "D-1\n09:00", "D-1_10": "D-1\n10:00", "D-1_11": "D-1\n11:00", "D-1_12": "D-1\n12:00"}


def load(rel: str) -> dict:
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


def r2(x):
    return None if x is None else round(float(x), 2)


# ----------------------------------------------------------------------------------------------- results
def results() -> dict:
    t3 = load("reports/test_d3_v2/summary.json")
    g3 = load("reports/nn_tuning/D-3_gas.json")
    s1 = load("reports/d1_backtest/summary.json")
    ov = load("reports/d1_backtest/overview.json")["autumn"]["table"]
    lc = load("reports/d1_backtest/late_cutoffs.json")

    point, quant = {}, {}
    # D-3: point NN = final_config (= live), quantile NN live_config (trend + gas, G1); SQRA v2 (+ gas)
    point["D-3"] = {"nn": r2(t3["point"]["point_mlp"]["RMSE_daily_mean"]),
                    "lear": r2(t3["point"]["sqra_median"]["RMSE_daily_mean"]), "lear_kind": "SQRA-Median"}
    gq = g3["quantile"]["G1_gas"]["test"]["summary"]
    quant["D-3"] = {"nn": r2(gq["pinball_mean"]), "cov50": gq["coverage_50"], "cov95": gq["coverage_95"],
                    "lear": r2(t3["quantile"]["sqra"]["pinball_mean"]), "lear_kind": "SQRA"}
    # D-2: live NN reference (no LEAR test over the autumn, LEAR D-2 only for the SQRA calibration)
    point["D-2"] = {"nn": r2(s1["point"]["D-2_reference"]["RMSE_daily_mean"]), "lear": None}
    q2 = s1["quantile"]["D-2_reference"]
    quant["D-2"] = {"nn": r2(q2["pinball_mean"]), "cov50": q2["coverage_50"], "cov95": q2["coverage_95"],
                    "lear": None}
    # D-1: 07/08 from overview.json; 09-12 in the order of 09.12. (10 = 09 + MaxBex) from late_cutoffs.json
    for c in ["D-1_07", "D-1_08"]:
        point[c] = {"nn": r2(ov[c]["nn_point"]["RMSE_daily_mean"]), "lear": r2(ov[c]["lear_mean3"]["RMSE_daily_mean"]),
                    "lear_kind": "LEAR Ø3"}
        q = ov[c]["nn_quantile"]
        quant[c] = {"nn": r2(q["pinball_mean"]), "cov50": q["coverage_50"], "cov95": q["coverage_95"], "lear": None}
    for c in ["D-1_09", "D-1_10", "D-1_11", "D-1_12"]:
        point[c] = {"nn": r2(lc["nn_point"]["summary"][c]["RMSE_daily_mean"]),
                    "lear": r2(lc["lear_mean3"]["summary"][c]["RMSE_daily_mean"]), "lear_kind": "LEAR Ø3"}
        q = lc["nn_quantile"]["summary"][c]
        quant[c] = {"nn": r2(q["pinball_mean"]), "cov50": q.get("coverage_50"), "cov95": q.get("coverage_95"),
                    "lear": None}

    steps = {}
    for m, name, n in [("nn_point", "Punkt-NN", 91), ("lear_mean3", "LEAR Ø3", 91), ("nn_quantile", "Quantil-NN", 91),
                       ("sqra", "SQRA Quantil", 31), ("ensemble_point", "Ensemble Punkt", 31),
                       ("ensemble_quantile", "Ensemble Quantil", 31)]:
        steps[name] = {"n": lc[m]["n_days"], "steps": {
            lc["steps"][k]: {"gain_pct": v["gain_pct"], "gw_p": v["gw_p"], "holm_p": v["gw_p_holm"]}
            for k, v in lc[m]["steps"].items()}}

    return {
        "period": "01.09.-30.11.2026", "n_days": 91,
        "point_rmse_per_day": point, "quantile_pinball_per_day": quant,
        "benchmarks": {"naive_d1": r2(s1["point"]["naive_d1"]["RMSE_daily_mean"]),
                       "naive_d7": r2(t3["point"]["naive_d7"]["RMSE_daily_mean"]),
                       "exaa_naive": r2(ov["benchmark"]["exaa_naive"]["RMSE_daily_mean"])},
        "d3_test": {"point": t3["point"], "quantile": t3["quantile"],
                    "gw_nn_vs_sqra_point": t3["point_tests_gw_raw"]["point_mlp vs sqra_median (two-sided)"],
                    "gw_nn_vs_sqra_quantile": t3["quantile_mlp_vs_sqra_gw_two_sided"]},
        "hypothesis_a_steps": steps,
        "sources": ["reports/test_d3_v2/summary.json", "reports/nn_tuning/D-3_gas.json",
                    "reports/d1_backtest/summary.json", "reports/d1_backtest/overview.json",
                    "reports/d1_backtest/late_cutoffs.json"],
        "notes": ["D-3 point NN = final_config (live), D-3 quantile NN = live_config trend+gas (G1, explorative on "
                  "the seen test days); D-3 SQRA = LEAR v2 + gas.",
                  "D-2 NN = live configuration (reference in eval_d1.py); no LEAR/SQRA test over the autumn.",
                  "D-1_10 = 09 + MaxBex (order of 09.12.); the old D-1_10 (09 + day-ahead load) is D-1_10L.",
                  "In-sample character: test days seen, D-1 configuration (E3) chosen on the same autumn days."],
    }


# ----------------------------------------------------------------------------------------------- data coverage
def _days_csv(path: Path, col: str, n: int = 10) -> set[str]:
    with path.open(encoding="utf-8") as f:
        return {row[col][:n] for row in csv.DictReader(f)}


def _segments(days: set[str]) -> list[list[str]]:
    ds = sorted(date.fromisoformat(d) for d in days)
    segs = []
    for d in ds:
        if segs and d - segs[-1][1] == timedelta(days=1):
            segs[-1][1] = d
        else:
            segs.append([d, d])
    return [[a.isoformat(), b.isoformat()] for a, b in segs]


def coverage() -> dict:
    lsdf = {h: set() for h in ("03", "06", "09")}
    for p in (TRAIN / "lsdf_icon_d2" / "det").glob("*/*.parquet"):
        d, h = p.stem.split("_")[:2]
        if h in lsdf:
            lsdf[h].add(f"{d[:4]}-{d[4:6]}-{d[6:8]}")
    ifs = {f"{p.name[:4]}-{p.name[4:6]}-{p.name[6:8]}" for p in (TRAIN / "ifs_oper" / "0p25").glob("*/*") if p.is_dir()}
    ens = {f"{p.stem[:4]}-{p.stem[4:6]}-{p.stem[6:8]}" for p in (TRAIN / "ifs_enfo_regions").glob("*/*.nc")}
    e = TRAIN / "entsoe"
    sources = {  # label: (days, unit of a day, used by)
        "SDAC-Preis (ENTSO-E)": (_days_csv(e / "day_ahead_prices_DE_LU_sdac.csv", "timestamp_berlin"), "Liefertag", "alle"),
        "EXAA-Preis (ENTSO-E)": (_days_csv(e / "day_ahead_prices_DE_LU_exaa.csv", "timestamp_berlin"), "Liefertag", "D-2, D-1_12"),
        "Last Folgetag DE-LU (ENTSO-E)": (_days_csv(e / "load_day_DE_LU.csv", "delivery_day"), "Liefertag", "D-1_11, D-1_12"),
        "Wochenlast DE-LU (ENTSO-E)": (_days_csv(e / "load_week_DE_LU.csv", "delivery_day"), "Liefertag", "D-1_08 bis 12"),
        "MaxBex Core (JAO)": (_days_csv(TRAIN / "jao" / "maxbex_core.csv", "timestamp_utc"), "Tag (UTC)", "D-1_10 bis 12"),
        "Gastagesindex (THE)": (_days_csv(TRAIN / "gas_the" / "the_gas_day_index.csv", "gas_day"), "Gastag", "alle"),
        "IFS HRES 00 UTC (ECMWF)": (ifs, "Lauf", "D-3, D-2"),
        "IFS-ENS 00 UTC (ECMWF)": (ens, "Lauf", "D-3, D-2"),
        "ICON-D2 03 UTC (LSDF/DWD)": (lsdf["03"], "Lauf", "D-1 live 07/08"),
        "ICON-D2 06 UTC (LSDF/DWD)": (lsdf["06"], "Lauf", "D-1 Training, live 09-12"),
        "ICON-D2 09 UTC (LSDF)": (lsdf["09"], "Lauf", "nicht genutzt"),
    }
    out = {}
    for k, (days, unit, used) in sources.items():
        days = {d for d in days if d >= "2025-09-01"}
        segs = _segments(days)
        out[k] = {"n_days": len(days), "first": min(days), "last": max(days), "unit": unit, "used_by": used,
                  "segments": segs, "missing": [  # first and last missing day between two segments
                      [(date.fromisoformat(segs[i][1]) + timedelta(days=1)).isoformat(),
                       (date.fromisoformat(segs[i + 1][0]) - timedelta(days=1)).isoformat()]
                      for i in range(len(segs) - 1)]}
    return {"sources": out, "counted_from": "data/training/ (files on this branch)",
            "note": "SDAC before 01.10.2025 hourly; the 15-minute training window starts 01.10.2025."}


# ----------------------------------------------------------------------------------------------- live status
def live_status() -> dict:
    rows = {}
    for c in CUTOFFS:
        for d in sorted((LIVE / c).glob("2026-*")):
            if not d.is_dir() or d.name < "2026-12-10":
                continue
            marks = sorted(p.stem.replace("submitted_", "") for p in d.glob("submitted_*.json"))
            log = d / "run_log.json"
            flags = json.loads(log.read_text(encoding="utf-8")).get("flags", []) if log.exists() else []
            rows.setdefault(d.name, {})[c] = {
                "submitted": len(marks), "payloads": marks,
                "r0": any(f.startswith("R0") for f in flags),
                "r0_planned": any(f.startswith("R0") and PLANNED_R0_MARK in f for f in flags), "n_flags": len(flags),
                "flags": [f[:160] for f in flags]}
    return {"delivery_days": rows, "expected_per_cutoff": 6,
            "note": "submitted_<model>_<kind>.json markers = payload really submitted; R0 = predecessor payloads; "
                    "run_log.json of the last run of that folder only.",
            "counted_from": "results/live/<cutoff>/<delivery day>/"}


# ----------------------------------------------------------------------------------------------- information
INFO = {  # decisions: CLAUDE.md cut-off table, docs/notion/input_variablen_je_cutoff.md, umsetzung_d1.md (phase 2)
    "rows": ["Preis-Lags", "Kalender, Feiertage", "Gas (THE)", "Wetter", "Wochenlast", "MaxBex (JAO)",
             "Last Folgetag", "EXAA"],
    "cells": {
        "D-3": ["d-3, d-7", "ja", "ja", "IFS 00 UTC\nvon D-3", "", "", "", ""],
        "D-2": ["d-2, d-3, d-7", "ja", "ja", "IFS 00 UTC\nvon D-2", "", "", "", "Lag D-1"],
        "D-1_07": ["d-1, d-2, d-7", "ja", "ja", "ICON-D2\n03 UTC", "", "", "", ""],
        "D-1_08": ["d-1, d-2, d-7", "ja", "ja", "ICON-D2\n03 UTC", "ja", "", "", ""],
        "D-1_09": ["d-1, d-2, d-7", "ja", "ja", "ICON-D2\n06 UTC", "ja", "", "", ""],
        "D-1_10": ["d-1, d-2, d-7", "ja", "ja", "ICON-D2\n06 UTC", "ja", "ja", "", ""],
        "D-1_11": ["d-1, d-2, d-7", "ja", "ja", "ICON-D2\n06 UTC", "ja", "ja", "ja", ""],
        "D-1_12": ["d-1, d-2, d-7", "ja", "ja", "ICON-D2\n06 UTC", "ja", "ja", "ja", "Liefertag D"],
    },
    "new": {"D-2": [0, 3, 7], "D-1_07": [0, 3], "D-1_08": [4], "D-1_09": [3], "D-1_10": [5], "D-1_11": [6],
            "D-1_12": [7]},
    "notes": ["D-1_07 -> 08: Wochenlast liegt zu beiden Cut-offs vor (Merkmals-Ablation, E2).",
              "D-1 trainiert auf der 06-UTC-Historie, live 03 UTC bei 07/08 (E1); im Sommer 09/10 mit 03 UTC.",
              "LEAR bekommt dieselbe Information, andere Darstellung (Fairness-Regel); D-3 ohne Wochenlast."],
    "source": "CLAUDE.md, docs/notion/input_variablen_je_cutoff.md, docs/notion/umsetzung_d1.md (Stand 09.12.)",
}


# ----------------------------------------------------------------------------------------------- figures
def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def _save(fig, name):
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_ladder(res: dict, kind: str):
    key = "point_rmse_per_day" if kind == "point" else "quantile_pinball_per_day"
    data = res[key]
    x = range(len(CUTOFFS))
    nn = [data[c]["nn"] for c in CUTOFFS]
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    _style(ax)
    ax.plot(x, nn, color=C_NN, lw=2, marker="o", ms=6, label="NN (Punkt-MLP)" if kind == "point" else "Quantil-NN")
    for i, v in enumerate(nn):
        ax.annotate(f"{v:.2f}".replace(".", ","), (i, v), textcoords="offset points", xytext=(0, 8), ha="center",
                    fontsize=8.5, color=INK)
    lx = [i for i, c in enumerate(CUTOFFS) if data[c].get("lear") is not None]
    if lx:
        ax.plot(lx, [data[CUTOFFS[i]]["lear"] for i in lx], color=C_LEAR, lw=0, marker="s", ms=6,
                label="LEAR Ø3 (D-1) / SQRA (D-3)" if kind == "point" else "SQRA")
    if kind == "point":
        b = res["benchmarks"]
        ax.axhline(b["naive_d1"], color=INK2, lw=1, ls=(0, (4, 3)))
        ax.text(len(CUTOFFS) - 0.6, b["naive_d1"] + 1, f"naiv d-1: {b['naive_d1']:.2f}".replace(".", ","),
                ha="right", fontsize=8.5, color=INK2)
        ax.axhline(b["exaa_naive"], color=INK2, lw=1, ls=(0, (1, 2)))
        ax.text(5.6, b["exaa_naive"] - 4, f"EXAA-naiv (ab 12:00): {b['exaa_naive']:.2f}".replace(".", ","),
                ha="center", fontsize=8.5, color=INK2)
        ax.set_ylabel("RMSE pro Tag (€/MWh)", color=INK2, fontsize=9)
        ax.set_ylim(0, 62)
    else:
        ax.set_ylabel("Pinball pro Tag (€/MWh)", color=INK2, fontsize=9)
        ax.set_ylim(0, 14)
    ax.set_xticks(list(x), [LABEL[c] for c in CUTOFFS])
    ax.legend(frameon=False, fontsize=8.5, loc="lower left")
    _save(fig, f"cutoff_ladder_{kind}")


def fig_steps(res: dict):
    st = res["hypothesis_a_steps"]
    models = list(st)
    labels = ["MaxBex\n(09 → 10)", "Last Folgetag\n(10 → 11)", "EXAA\n(11 → 12)"]
    keys = ["MaxBex", "day-ahead load", "EXAA"]
    fig, axes = plt.subplots(1, 3, figsize=(9.4, 3.6), sharey=True)
    for ax, k, lab in zip(axes, keys, labels):
        _style(ax)
        ax.yaxis.grid(False)
        ax.xaxis.grid(True, color=GRID, lw=0.8)
        vals = [st[m]["steps"][k]["gain_pct"] for m in models]
        holm = [st[m]["steps"][k]["holm_p"] for m in models]
        cols = [C_NN if "NN" in m else C_LEAR if ("LEAR" in m or "SQRA" in m) else C_ENS for m in models]
        y = range(len(models))
        ax.barh(list(y), vals, color=cols, height=0.62)
        for i, (v, p) in enumerate(zip(vals, holm)):
            star = " *" if p < 0.05 else ""
            ax.text(v + (1 if v >= 0 else -1), i, f"{v:+.1f} %{star}".replace(".", ","), va="center",
                    ha="left" if v >= 0 else "right", fontsize=8, color=INK)
        ax.axvline(0, color=AXIS, lw=1)
        ax.set_title(lab, fontsize=9.5, color=INK)
        ax.set_xlim(-12, 60)
        ax.invert_yaxis()
    axes[0].set_yticks(range(len(models)), [f"{m} (n = {st[m]['n']})" for m in models])
    fig.supxlabel("Gewinn gegenüber dem Vorgänger-Cut-off (%); * Holm-korrigierter GW-Test p < 0,05",
                  fontsize=8.5, color=INK2, y=-0.04)
    _save(fig, "hypothesis_a_steps")


def fig_matrix():
    rows, cells = INFO["rows"], INFO["cells"]
    fig, ax = plt.subplots(figsize=(9.6, 3.6))
    ax.set_xlim(-0.5, len(CUTOFFS) - 0.5)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.axis("off")
    for j, c in enumerate(CUTOFFS):
        ax.text(j, -0.85, LABEL[c].replace("\n", " "), ha="center", va="bottom", fontsize=8.5, color=INK,
                fontweight="bold")
        for i in range(len(rows)):
            v = cells[c][i]
            new = i in INFO["new"].get(c, [])
            fc = C_NN if new else ("#cce3fd" if v else "#f4f4f4")
            ax.add_patch(plt.Rectangle((j - 0.47, i - 0.42), 0.94, 0.84, fc=fc, ec="white", lw=1.5))
            ax.text(j, i, v, ha="center", va="center", fontsize=7.4, color="white" if new else INK)
    for i, r in enumerate(rows):
        ax.text(-0.6, i, r, ha="right", va="center", fontsize=8.5, color=INK)
    ax.text(len(CUTOFFS) - 0.5, len(rows) - 0.1, "dunkel = neu gegenüber dem Vorgänger-Cut-off", ha="right",
            va="top", fontsize=8, color=INK2)
    _save(fig, "information_matrix")


def fig_coverage(cov: dict):
    src = cov["sources"]
    names = list(src)
    t0 = date(2025, 9, 15)
    fig, ax = plt.subplots(figsize=(9.6, 4.2))
    _style(ax)
    ax.yaxis.grid(False)
    for i, n in enumerate(names):
        for a, b in src[n]["segments"]:
            da, db = (date.fromisoformat(a) - t0).days, (date.fromisoformat(b) - t0).days + 1
            ax.barh(i, db - da, left=da, color=C_NN if src[n]["used_by"] != "nicht genutzt" else AXIS, height=0.55)
        ax.text((date(2027, 1, 2) - t0).days, i, f"{src[n]['n_days']} Tage", va="center", fontsize=8, color=INK2)
    ticks = [date(2025, 10, 1), date(2026, 1, 1), date(2026, 4, 1), date(2026, 7, 1), date(2026, 10, 1), date(2026, 12, 1)]
    ax.set_xticks([(t - t0).days for t in ticks], [t.strftime("%d.%m.%y") for t in ticks])
    for t, lab in [(date(2026, 9, 1), "Test 01.09."), (date(2026, 12, 10), "Live 10.12.")]:
        ax.axvline((t - t0).days, color=C_LEAR, lw=1, ls=(0, (3, 2)))
        ax.text((t - t0).days - 4, -0.9, lab, ha="right", fontsize=8, color=C_LEAR)
    ax.set_yticks(range(len(names)), names, fontsize=8.5)
    ax.set_ylim(len(names) - 0.4, -1.3)
    ax.set_xlim(0, (date(2027, 1, 20) - t0).days)
    _save(fig, "data_coverage")


def fig_live(live: dict):
    days = sorted(live["delivery_days"])
    fig, ax = plt.subplots(figsize=(8.6, 0.55 * len(days) + 1.4))
    ax.set_xlim(-0.5, len(CUTOFFS) - 0.5)
    ax.set_ylim(len(days) - 0.5, -0.9)
    ax.axis("off")
    for j, c in enumerate(CUTOFFS):
        ax.text(j, -0.75, LABEL[c].replace("\n", " "), ha="center", fontsize=8.5, color=INK, fontweight="bold")
    for i, d in enumerate(days):
        ax.text(-0.6, i, f"{WEEKDAY[date.fromisoformat(d).weekday()]} {date.fromisoformat(d):%d.%m.}", ha="right", va="center", fontsize=8.5, color=INK)
        for j, c in enumerate(CUTOFFS):
            r = live["delivery_days"][d].get(c)
            if r is None:
                fc, txt, tc = "#f4f4f4", "–", INK2
            else:
                full = r["submitted"] >= live["expected_per_cutoff"]
                fc = C_ENS if full and (not r["r0"] or r["r0_planned"]) else ("#f2a600" if r["submitted"] else "#ec4647")
                txt = f"{r['submitted']}/6" + ((" R0 geplant" if r["r0_planned"] else " R0") if r["r0"] else "")
                tc = "#0b0b0b" if fc == "#f2a600" else "white"
            ax.add_patch(plt.Rectangle((j - 0.46, i - 0.4), 0.92, 0.8, fc=fc, ec="white", lw=1.5))
            ax.text(j, i, txt, ha="center", va="center", fontsize=8, color=tc)
    _save(fig, "live_status")


PIPELINE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 470" role="img" font-family="Inter, system-ui, sans-serif" aria-label="Pipeline: Datenquellen werden je Cut-off zu Merkmalen, daraus rechnen LEAR/SQRA und NN, das Ensemble mittelt beide, die KIT-VM reicht drei Accounts bei der Energy Arena ein.">
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="currentColor"/></marker></defs>
<g fill="none" stroke="currentColor" stroke-width="1.3">
<rect x="10" y="20" width="200" height="430" rx="10" opacity=".35"/>
<rect x="260" y="150" width="170" height="170" rx="10"/>
<rect x="480" y="60" width="200" height="120" rx="10" stroke="#f47230" stroke-width="2"/>
<rect x="480" y="290" width="200" height="120" rx="10" stroke="#257de0" stroke-width="2"/>
<rect x="730" y="175" width="120" height="120" rx="10" stroke="#00b894" stroke-width="2"/>
<rect x="890" y="60" width="100" height="350" rx="10"/>
<path d="M210 235H258" marker-end="url(#a)"/>
<path d="M430 200C455 200 455 120 478 120" marker-end="url(#a)"/>
<path d="M430 270C455 270 455 350 478 350" marker-end="url(#a)"/>
<path d="M680 120C705 120 705 215 728 215" marker-end="url(#a)"/>
<path d="M680 350C705 350 705 255 728 255" marker-end="url(#a)"/>
<path d="M680 95H888" marker-end="url(#a)" stroke-dasharray="5 4"/>
<path d="M680 385H888" marker-end="url(#a)" stroke-dasharray="5 4"/>
<path d="M850 235H888" marker-end="url(#a)"/>
</g>
<g fill="currentColor" font-size="13">
<text x="110" y="45" text-anchor="middle" font-weight="700" font-size="14">Datenquellen</text>
<text x="25" y="78">SDAC-Preise (ENTSO-E)</text><text x="25" y="100">EXAA-Preise</text>
<text x="25" y="122">Last DE-LU/FR/NL/AT</text><text x="25" y="144">Wochenlast</text>
<text x="25" y="166">MaxBex (JAO Core)</text><text x="25" y="188">Gasindex (THE)</text>
<text x="25" y="210">IFS + IFS-ENS (ECMWF)</text><text x="25" y="232">ICON-D2 (LSDF, DWD)</text>
<text x="25" y="254">Kalender, Feiertage</text>
<text x="25" y="300" font-size="11.5" opacity=".75">scripts/data/fetch_*.py</text>
<text x="25" y="318" font-size="11.5" opacity=".75">→ data/training/</text>
<text x="25" y="350" font-size="11.5" opacity=".75">Regionen: K-Means c1/c5/c25</text>
<text x="25" y="368" font-size="11.5" opacity=".75">+ Offshore N1, N2, N3, O</text>
<text x="25" y="400" font-size="11.5" opacity=".75">Verfügbarkeit: ≥ 10 min</text>
<text x="25" y="418" font-size="11.5" opacity=".75">vor dem Cut-off, gleich</text>
<text x="25" y="436" font-size="11.5" opacity=".75">in Training und live</text>
<text x="345" y="178" text-anchor="middle" font-weight="700" font-size="14">Merkmale je Cut-off</text>
<text x="275" y="205">Tag × 96 Viertelstunden</text><text x="275" y="227">Wind, Strahlung, Temp.</text>
<text x="275" y="249">Preis-Lags, Kalender</text><text x="275" y="271">+ neue Information</text>
<text x="275" y="300" font-size="11.5" opacity=".75">pipeline/features/</text>
<text x="580" y="88" text-anchor="middle" font-weight="700" font-size="14">LEAR + SQRA</text>
<text x="495" y="112">LASSO je Viertelstunde</text><text x="495" y="134">Fenster 56/112/364 Tage</text>
<text x="495" y="156">SQRA: 60 Tage, gepoolt</text>
<text x="580" y="318" text-anchor="middle" font-weight="700" font-size="14">NN (MLP)</text>
<text x="495" y="342">ein Netz für 96 Slots</text><text x="495" y="364">Punkt (MSE) + 5 Quantile</text>
<text x="495" y="386">5 Seeds, tägl. Neufit</text>
<text x="790" y="215" text-anchor="middle" font-weight="700" font-size="14">Ensemble</text>
<text x="790" y="240" text-anchor="middle">Mittel</text><text x="790" y="260" text-anchor="middle">NN + SQRA</text>
<text x="940" y="88" text-anchor="middle" font-weight="700" font-size="14">Arena</text>
<text x="940" y="235" text-anchor="middle">3 Accounts</text><text x="940" y="255" text-anchor="middle">Punkt (2)</text>
<text x="940" y="275" text-anchor="middle">Quantile (8)</text>
<text x="784" y="88" text-anchor="middle" font-size="11.5">SQRA-Account</text>
<text x="784" y="378" text-anchor="middle" font-size="11.5">NN-Account</text>
<text x="500" y="455" font-size="11.5" opacity=".75">KIT-VM: Nachttraining ab 02:00, je Cut-off Hauptlauf + Wiederholung, Rückfälle R0/R1/R2</text>
</g></svg>
"""


def schedule() -> dict:
    """VM times (Berlin) from pipeline/operational/schedule.py, the single source of the live schedule."""
    import sys
    sys.path.insert(0, str(REPO))
    from pipeline.operational import schedule as sch

    hm = lambda t: f"{t[0]:02d}:{t[1]:02d}"  # noqa: E731
    return {"day": {c: {"main": hm(m), "retry": hm(r), "deadline": hm(sch.DEADLINE[c]),
                        "prepare": hm(sch.PREPARE[c]) if c in sch.PREPARE else None} for c, (m, r) in sch.DAY.items()},
            "night": {c: hm(t) for c, t in sch.NIGHT.items()}, "d1_chain_start": hm(sch.D1_CHAIN_START),
            "d1_chain": list(sch.D1_CHAIN), "prefit_latest": hm(sch.PREFIT_LATEST),
            "source": "pipeline/operational/schedule.py"}


def page(data: dict) -> None:
    """Self-contained overview page: template + data + pipeline SVG (published as a private artifact)."""
    tpl = (REPO / "scripts" / "analysis" / "overview_template.html").read_text(encoding="utf-8")
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    (OUT / "index.html").write_text(tpl.replace("__DATA__", js).replace("__PIPELINE__", PIPELINE_SVG),
                                    encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    res, cov, live = results(), coverage(), live_status()
    data = {"built": date.today().isoformat(), "script": "scripts/analysis/build_overview.py",
            "cutoffs": CUTOFFS, "results": res, "information": INFO, "coverage": cov, "live": live,
            "schedule": schedule()}
    (OUT / "overview.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "pipeline.svg").write_text(PIPELINE_SVG, encoding="utf-8")
    page(data)
    fig_ladder(res, "point")
    fig_ladder(res, "quantile")
    fig_steps(res)
    fig_matrix()
    fig_coverage(cov)
    fig_live(live)
    print(f"wrote {OUT.relative_to(REPO)}: overview.json, index.html, pipeline.svg and 6 figures (png + svg)")


if __name__ == "__main__":
    main()
