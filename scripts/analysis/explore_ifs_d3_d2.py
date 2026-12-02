"""Exploratory analysis: IFS 00 UTC weather forecasts (cut-offs D-3, D-2) vs. DE-LU day-ahead prices.

Purpose: document the feature selection for the D-3/D-2 models (which weather variables carry
price information, which are redundant). Exploratory only, not part of the forecasting pipeline.
All numbers are in-sample descriptive statistics unless marked out-of-sample.

Inputs (data/training/):
    ifs_oper/0p25/YYYY/YYYYMMDD00/{u100,v100,ssrd,t2m,fg10,fg310,sd}.nc   IFS 00 UTC, steps 45-96 h
    ifs_enfo_regions/region_weights.csv                                     region weights on the 0.25 deg grid
    entsoe/day_ahead_prices_DE_LU_sdac.csv                                  SDAC prices (15 min since 01.10.2025)

Outputs (reports/ifs_d3_d2/):
    fig*.png      figures for the documentation
    stats.json    every number quoted in the documentation

Run from the repository root:
    python scripts/analysis/explore_ifs_d3_d2.py
"""

from __future__ import annotations

import glob
import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xarray as xr

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "data" / "training"
OUT = REPO / "reports" / "ifs_d3_d2"

LAND = [f"c5_0{i}" for i in range(5)]
OFFSHORE = ["N1", "N2", "N3", "O"]
BLUE, ORANGE, AQUA, GREY, TEXT, TEXT2 = "#257de0", "#f47230", "#00b894", "#9c9c9c", "#191919", "#666666"
CUT_IN, RATED = 3.0, 12.0  # simple power-curve proxy (m/s), only for exploration

plt.rcParams.update({
    "figure.dpi": 150, "font.size": 9, "axes.edgecolor": GREY, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlecolor": TEXT, "axes.titlelocation": "left",
})


# ----------------------------------------------------------------------------- data
def region_weight_arrays(lat: np.ndarray, lon: np.ndarray) -> dict[str, np.ndarray]:
    """Region name -> (lat, lon) weight array that sums to 1."""
    w = pd.read_csv(DATA / "ifs_enfo_regions" / "region_weights.csv")
    out = {}
    for name, g in w.groupby("region"):
        a = np.zeros((len(lat), len(lon)))
        i = np.abs(g.latitude.to_numpy()[:, None] - lat).argmin(1)
        j = np.abs(g.longitude.to_numpy()[:, None] - lon).argmin(1)
        np.add.at(a, (i, j), g.weight.to_numpy())
        out[name] = a
    return out


def _steps(ds: xr.Dataset) -> np.ndarray:
    s = ds["step"].values
    if np.issubdtype(s.dtype, np.timedelta64):
        return (s / np.timedelta64(1, "h")).astype(int)
    return s.astype(int)


def load_ifs_regional() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Regional means per run and step, plus a daily snow table on German grid cells."""
    runs = sorted(glob.glob(str(DATA / "ifs_oper" / "0p25" / "20*" / "*")))
    ref = xr.open_dataset(Path(runs[0]) / "u100.nc")
    lat, lon = ref.latitude.values, ref.longitude.values
    W = region_weight_arrays(lat, lon)
    germany = W["c1_00"] > 0
    rows, snow = [], []
    for r in runs:
        p = Path(r)
        run = pd.Timestamp(p.name[:8], tz="UTC")
        get = lambda v: xr.open_dataset(p / f"{v}.nc")[v].values  # noqa: E731
        steps = _steps(xr.open_dataset(p / "u100.nc"))
        ws = np.hypot(get("u100"), get("v100"))
        acc = get("ssrd")
        t2m = get("t2m")
        fg1, fg3 = get("fg10"), get("fg310")
        gust = np.where(np.isnan(fg1), fg3, fg1)
        mean = lambda a, reg: np.nansum(a * W[reg], axis=(1, 2))  # noqa: E731
        d = {"run": run, "step": steps}
        for reg in ["c1_00"] + LAND + OFFSHORE:
            d[f"ws_{reg}"] = mean(ws, reg)
        for reg in ["c1_00"] + LAND:
            d[f"acc_{reg}"] = mean(acc, reg)
        d["t2m"] = mean(t2m, "pop_c1_00") - 273.15
        d["gust_c1"] = mean(gust, "c1_00")
        rows.append(pd.DataFrame(d))
        if (p / "sd.nc").exists():  # sd is not offered before 21.11.2025
            sd = get("sd")
            m = (steps >= 72) & (steps <= 93)  # valid on run day + 3 (D-3 target day, UTC)
            x = np.nanmean(sd[m], axis=0)
            snow.append({
                "day": (run + pd.Timedelta(days=3)).tz_localize(None),
                "de_mean_mm": 1000 * np.nansum(x * W["c1_00"]),
                "de_share_gt1mm": float((x[germany] > 0.001).mean()),
                "de_share_gt10mm": float((x[germany] > 0.010).mean()),
                "box_max_mm": 1000 * float(np.nanmax(x)),
                **{f"{reg}_mm": 1000 * np.nansum(x * W[reg]) for reg in LAND},
            })
    df = pd.concat(rows, ignore_index=True).sort_values(["run", "step"])
    df["valid"] = df.run + pd.to_timedelta(df.step, unit="h")
    return df, pd.DataFrame(snow).set_index("day")


def load_prices_hourly() -> pd.Series:
    p = pd.read_csv(DATA / "entsoe" / "day_ahead_prices_DE_LU_sdac.csv", parse_dates=["timestamp_utc"])
    p = p[p.resolution_min == 15]
    return p.groupby(p.timestamp_utc.dt.floor("h")).price_eur_mwh.mean().rename("price")


def add_derived(df: pd.DataFrame) -> pd.DataFrame:
    """Radiation as mean W/m2 over the preceding 3 h; wind power proxy."""
    for c in [c for c in df if c.startswith("acc_")]:
        df[c.replace("acc_", "rad_")] = df.groupby("run")[c].diff() / 10800.0
    pc = lambda v: np.clip((v - CUT_IN) / (RATED - CUT_IN), 0, 1) ** 3  # noqa: E731
    df["ws_land"] = df[[f"ws_{r}" for r in LAND]].mean(axis=1)
    df["ws_off"] = df[[f"ws_{r}" for r in OFFSHORE]].mean(axis=1)
    df["wp_land"] = pc(df[[f"ws_{r}" for r in LAND]]).mean(axis=1)
    df["wp_off"] = pc(df[[f"ws_{r}" for r in OFFSHORE]]).mean(axis=1)
    return df


def hourly_for_lead(df: pd.DataFrame, lead: int, cols: list[str]) -> pd.DataFrame:
    """Interpolate each run linearly to hourly values; keep hours of the target day (Berlin) run + lead days."""
    out = []
    for run, g in df.groupby("run"):
        g = g.set_index("valid")
        idx = pd.date_range(g.index.min(), g.index.max(), freq="h")
        h = g[[c for c in cols if not c.startswith("rad_")]]
        h = h.reindex(h.index.union(idx)).interpolate("time").reindex(idx)
        for c in [c for c in cols if c.startswith("rad_")]:
            r = g[c].copy()
            r.index = r.index - pd.Timedelta("90min")  # 3-h mean stamped at its midpoint
            h[c] = r.reindex(r.index.union(idx)).interpolate("time").reindex(idx).clip(lower=0)
        h["run"] = run
        out.append(h)
    h = pd.concat(out).rename_axis("valid").reset_index()
    local = h.valid.dt.tz_convert("Europe/Berlin")
    h["day"] = local.dt.normalize().dt.tz_localize(None)
    h["hour"] = local.dt.hour
    h = h[(h.day - h.run.dt.tz_localize(None).dt.normalize()).dt.days == lead]
    return h


def ols_r2(data: pd.DataFrame, cols: list[str]) -> tuple[float, np.ndarray]:
    """OLS of price on cols, squared wind terms and hour-of-day dummies. Returns R2 and coefficients."""
    X = _design(data, cols)
    b, *_ = np.linalg.lstsq(X, data.price.to_numpy(), rcond=None)
    res = data.price.to_numpy() - X @ b
    return 1 - res.var() / data.price.var(), b


def _design(d: pd.DataFrame, cols: list[str]) -> np.ndarray:
    hours = pd.get_dummies(d.hour).reindex(columns=range(24), fill_value=0).to_numpy()[:, 1:].astype(float)
    sq = [d[c].to_numpy() ** 2 for c in cols if c.startswith("ws_")]
    return np.column_stack([np.ones(len(d))] + [d[c].to_numpy() for c in cols] + sq + [hours])


def oos_mae(train: pd.DataFrame, test: pd.DataFrame, cols: list[str]) -> float:
    b, *_ = np.linalg.lstsq(_design(train, cols), train.price.to_numpy(), rcond=None)
    return float(np.abs(test.price.to_numpy() - _design(test, cols) @ b).mean())


# ----------------------------------------------------------------------------- figures
def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, bbox_inches="tight")
    plt.rcParams["svg.fonttype"] = "none"  # text as text: small files, editable
    fig.savefig(OUT / name.replace(".png", ".svg"), bbox_inches="tight")
    plt.close(fig)


def fig_lead_windows():
    """Which IFS steps cover the target day for D-3 and D-2 (winter time, CET = UTC+1)."""
    fig, ax = plt.subplots(figsize=(7, 1.9))
    for y, (name, start) in enumerate([("D-2 (run 00 UTC on D-2)", 47), ("D-3 (run 00 UTC on D-3)", 71)]):
        ax.barh(y, 24, left=start, color=BLUE, height=0.5)
        ax.text(start + 12, y, f"target day: steps {start}-{start + 24} h", ha="center", va="center", color="white", fontsize=8)
        ax.text(start - 1, y, name, ha="right", va="center", color=TEXT, fontsize=8)
    ax.axvline(91.5, color=ORANGE, lw=1.2, ls="--")
    ax.text(92, 1.45, "from 93 h: gusts as 3-h max", color=ORANGE, fontsize=7.5, va="center")
    for s in range(45, 97, 3):
        ax.plot([s, s], [-0.45, -0.35], color=GREY, lw=0.8)
    ax.text(45, -0.65, "available IFS steps (3-hourly, 45-96 h)", fontsize=7.5, color=TEXT2)
    ax.set_xlim(20, 100); ax.set_ylim(-0.8, 1.7); ax.set_yticks([]); ax.grid(False)
    ax.set_xlabel("forecast step (hours after 00 UTC run)")
    ax.set_title("Forecast horizon of the target day per cut-off (winter time, CET)")
    save(fig, "fig1_lead_windows.png")


def fig_wind(h3):
    h3 = h3.copy()
    h3["wp"] = 0.75 * h3.wp_land + 0.25 * h3.wp_off
    q = pd.qcut(h3.wp, 10, labels=False, duplicates="drop")
    g = h3.groupby(q).price.agg(["mean", lambda s: s.quantile(0.25), lambda s: s.quantile(0.75)])
    g.columns = ["mean", "q25", "q75"]
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.bar(g.index + 1, g["mean"], color=BLUE, width=0.7)
    ax.vlines(g.index + 1, g.q25, g.q75, color=TEXT2, lw=1)
    ax.set_xticks(range(1, len(g) + 1))
    ax.set_xlabel("decile of forecast wind power proxy (1 = calmest hours)")
    ax.set_ylabel("price (EUR/MWh)")
    ax.set_title("Price by forecast wind (D-3): mean and interquartile range")
    save(fig, "fig2_price_by_wind.png")
    return g


def fig_profile(h3):
    m = h3.valid.dt.month
    h3 = h3.assign(season=np.select([m.isin([11, 12, 1, 2]), m.isin([5, 6, 7, 8])], ["winter (Nov-Feb)", "summer (May-Aug)"], "transition"))
    pv = h3.pivot_table(index="hour", columns="season", values="price", aggfunc="mean")
    fig, ax = plt.subplots(figsize=(6, 3))
    for col, c in zip(["summer (May-Aug)", "transition", "winter (Nov-Feb)"], [ORANGE, AQUA, BLUE]):
        ax.plot(pv.index, pv[col], color=c, lw=2)
        ax.text(23.3, pv[col].iloc[-1], col, color=TEXT, fontsize=7.5, va="center")
    ax.set_xlim(0, 28); ax.set_xticks(range(0, 24, 3))
    ax.set_xlabel("hour (Berlin)"); ax.set_ylabel("mean price (EUR/MWh)")
    ax.set_title("Mean daily price profile by season")
    save(fig, "fig3_price_profile.png")
    return pv


def fig_temperature(d3):
    bins = [-15, 0, 5, 10, 15, 20, 35]
    g = d3.groupby(pd.cut(d3.t2m, bins), observed=True).price.agg(["count", "mean", "std"])
    fig, ax = plt.subplots(figsize=(6, 3))
    x = np.arange(len(g))
    ax.bar(x, g["mean"], color=BLUE, width=0.7)
    for i, (n, mu) in enumerate(zip(g["count"], g["mean"])):
        ax.text(i, mu + 2, f"n={n}", ha="center", fontsize=7.5, color=TEXT2)
    ax.set_xticks(x, [f"{int(i.left)} to {int(i.right)}" for i in g.index])
    ax.set_xlabel("daily mean temperature forecast, population-weighted (deg C)")
    ax.set_ylabel("daily mean price (EUR/MWh)")
    ax.set_title("Daily price by forecast temperature (D-3)")
    save(fig, "fig4_price_by_temperature.png")
    return g


def fig_revision(rev):
    fig, ax = plt.subplots(figsize=(6, 2.6))
    s = pd.Series(rev).sort_values()
    ax.barh(range(len(s)), s.values, color=BLUE, height=0.6)
    ax.set_yticks(range(len(s)), s.index)
    for i, v in enumerate(s.values):
        ax.text(v + 0.005, i, f"{v:.2f}", va="center", fontsize=7.5, color=TEXT2)
    ax.set_xlabel("mean |forecast D-3 - forecast D-2| / std of D-2 forecast")
    ax.set_title("How much does the forecast change from D-3 to D-2?")
    save(fig, "fig5_revision_d3_d2.png")


def fig_gust_ratio(ratio):
    fig, ax = plt.subplots(figsize=(6, 2.8))
    ax.plot(ratio.index, ratio.values, color=BLUE, lw=2, marker="o", ms=4)
    ax.axvline(91.5, color=ORANGE, ls="--", lw=1.2)
    ax.text(92, ratio.max(), "fg10 (1-h max) | fg310 (3-h max)", color=ORANGE, fontsize=7.5, va="top")
    ax.set_xlabel("forecast step (h); step mod 24 = hour UTC")
    ax.set_ylabel("gust / wind 100 m")
    ax.set_title("Gust-to-wind ratio: diurnal cycle and definition break")
    save(fig, "fig6_gust_ratio.png")


def fig_snow(snow):
    fig, axes = plt.subplots(2, 1, figsize=(7, 4), sharex=True)
    axes[0].fill_between(snow.index, 100 * snow.de_share_gt1mm, color=BLUE, step="mid", lw=0)
    axes[0].set_ylabel("% of DE cells\n> 1 mm SWE")
    axes[0].set_title("Snow (IFS, D-3 target day, German grid cells only)")
    for reg, c, lab in [("c5_03", ORANGE, "c5_03 (south-east)"), ("c5_04", AQUA, "c5_04 (south-west)"), ("c5_00", BLUE, "c5_00 (north)")]:
        axes[1].plot(snow.index, snow[f"{reg}_mm"], color=c, lw=1.5, label=lab)
    axes[1].set_ylabel("mean SWE (mm)")
    axes[1].legend(frameon=False, fontsize=7.5)
    save(fig, "fig7_snow.png")


# ----------------------------------------------------------------------------- main
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    df, snow = load_ifs_regional()
    df = add_derived(df)
    price = load_prices_hourly()
    cols = ["ws_land", "ws_off", "wp_land", "wp_off", "rad_c1_00", "t2m", "gust_c1"]
    stats: dict = {"n_runs": int(df.run.nunique()), "runs": [str(df.run.min().date()), str(df.run.max().date())]}

    hourly = {}
    for lead in (3, 2):
        h = hourly_for_lead(df, lead, cols).join(price, on="valid").dropna(subset=["price"])
        hourly[lead] = h
        d = h.groupby("day").agg(price=("price", "mean"), pmax=("price", "max"), pmin=("price", "min"),
                                 **{c: (c, "mean") for c in cols}).dropna()
        d["spread"] = d.pmax - d.pmin
        sp = d.corr(method="spearman")
        stats[f"D-{lead}"] = {
            "n_days": len(d),
            "spearman_daily_mean_price": sp.loc[cols, "price"].round(3).to_dict(),
            "spearman_daily_spread": sp.loc[cols, "spread"].round(3).to_dict(),
            "spearman_hourly_price": h[cols + ["price"]].corr(method="spearman")["price"].loc[cols].round(3).to_dict(),
        }
        if lead == 3:
            d3 = d

    h3 = hourly[3]
    g = fig_wind(h3)
    stats["price_by_wind_decile_mean"] = g["mean"].round(1).tolist()
    pv = fig_profile(h3)
    stats["profile_summer"] = {"13h": round(pv.loc[13, "summer (May-Aug)"], 1), "20h": round(pv.loc[20, "summer (May-Aug)"], 1)}
    stats["share_negative_hours_by_month"] = h3.groupby(h3.valid.dt.month).price.apply(lambda s: round(float((s < 0).mean()), 3)).to_dict()
    t = fig_temperature(d3)
    stats["daily_price_by_temperature"] = {str(k): {"n": int(r["count"]), "mean": round(r["mean"], 1)} for k, r in t.iterrows()}

    # Revision D-3 -> D-2 for the same valid hour
    a = hourly[3].set_index("valid")[cols]
    b = hourly[2].set_index("valid")[cols]
    j = a.join(b, lsuffix="_3", rsuffix="_2", how="inner")
    rev = {c: float((j[c + "_3"] - j[c + "_2"]).abs().mean() / j[c + "_2"].std()) for c in cols if c != "gust_c1"}
    dr = pd.concat([hourly[3].groupby("day").rad_c1_00.mean(), hourly[2].groupby("day").rad_c1_00.mean()], axis=1).dropna()
    rev["rad_c1_00 (daily mean)"] = float((dr.iloc[:, 0] - dr.iloc[:, 1]).abs().mean() / dr.iloc[:, 1].std())
    stats["revision_d3_d2"] = {k: round(v, 3) for k, v in rev.items()}
    fig_revision({k: v for k, v in rev.items() if k != "rad_c1_00"})

    # Gusts: ratio by step, redundancy test on 3-hourly steps (no interpolation)
    x = df.join(price, on="valid").dropna(subset=["price", "rad_c1_00"]).copy()
    x["hour"] = x.valid.dt.tz_convert("Europe/Berlin").dt.hour
    ratio = (x.gust_c1 / x.ws_c1_00).groupby(x.step).mean()
    fig_gust_ratio(ratio)
    wind = [f"ws_{r}" for r in LAND + OFFSHORE]
    rad = [f"rad_{r}" for r in LAND]
    base_nr, base_r = wind + ["t2m"], wind + ["t2m"] + rad
    x = x.sort_values("valid")
    cut = x.valid.quantile(0.7)
    tr, te = x[x.valid <= cut], x[x.valid > cut]
    stats["gust"] = {
        "pearson_gust_vs_ws100_c1": round(float(x.gust_c1.corr(x.ws_c1_00)), 3),
        "ratio_by_step": ratio.round(3).to_dict(),
        "r2_without_radiation": [round(ols_r2(x, base_nr)[0], 4), round(ols_r2(x, base_nr + ["gust_c1"])[0], 4)],
        "r2_with_radiation": [round(ols_r2(x, base_r)[0], 4), round(ols_r2(x, base_r + ["gust_c1"])[0], 4)],
        "oos_mae_with_radiation": [round(oos_mae(tr, te, base_r), 2), round(oos_mae(tr, te, base_r + ["gust_c1"]), 2)],
        "oos_split": f"train <= {cut}, test after (last 30 % of hours)",
    }

    # Snow
    fig_snow(snow)
    stats["snow"] = {
        "n_days": len(snow), "first_day": str(snow.index.min().date()),
        "days_share_gt1mm_ge10pct": int((snow.de_share_gt1mm >= 0.10).sum()),
        "days_share_gt10mm_ge10pct": int((snow.de_share_gt10mm >= 0.10).sum()),
        "de_mean_mm_max": round(float(snow.de_mean_mm.max()), 1),
        "box_max_mm": round(float(snow.box_max_mm.max()), 1),
        "regional_max_mm": {r: round(float(snow[f"{r}_mm"].max()), 1) for r in LAND},
    }
    fig_lead_windows()
    (OUT / "stats.json").write_text(json.dumps(stats, indent=1, default=str))
    print(json.dumps(stats, indent=1, default=str))


if __name__ == "__main__":
    main()
