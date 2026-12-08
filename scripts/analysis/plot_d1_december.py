"""D-1 figures: autumn and December forecasts, and the low-wind price spike of 03.12.2026 (descriptive, 07.12.2026).

Cut-off D-1_08 (09 Uhr is nearly identical, see reports/d1_backtest/december.json). Models as submitted live:
point ensemble (mean of point NN and SQRA median), SQRA median, point NN, LEAR (mean of 3 windows).
Weather from the live feature table (ICON-D2 run of the cut-off, 10 m wind, c5 land clusters and offshore parks).
Outputs (reports/d1_backtest/):
    autumn_daily.png    daily mean price and daily mean forecast, 01.09.-06.12., plus daily RMSE
    december_mtu.png    15-min prices 01.-06.12. with forecasts and the SQRA 95 % band, wind and radiation below
    wind_vs_price.png   daily mean price vs land wind over the training history (weekday/weekend), December marked
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "reports" / "d1_backtest"
CB, NB, FEAT = REPO / "results" / "cutoff_backtest", REPO / "results" / "nn_backtest", REPO / "data" / "features"
C = "D-1_08"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
COL = {"ensemble": "#257de0", "sqra": "#f47230", "nn": "#00b894", "lear": "#6a4ce2"}
LBL = {"ensemble": "Ensemble (NN + SQRA)", "sqra": "SQRA median", "nn": "Point NN", "lear": "LEAR (mean of 3)"}
STY = {"ensemble": "-", "sqra": "--", "nn": "-.", "lear": ":"}

plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
                     "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def forecasts() -> pd.DataFrame:
    nn = pd.concat([_read(NB / C / "point" / "final" / "mlp_point.csv"), _read(NB / C / "point" / "dec" / "mlp_point.csv")])
    nn = nn[~nn.index.duplicated(keep="last")]
    lear = sum(_read(CB / C / f"lear_d{w}.csv")["y_pred"] for w in (56, 112, 364)) / 3
    sq = _read(CB / C / "sqra.csv")
    df = pd.DataFrame({"y": nn["y_true"], "nn": nn["y_pred"]}).join(lear.rename("lear"), how="outer")
    df = df.join(sq[["q0.025", "q0.500", "q0.975"]].rename(columns={"q0.500": "sqra"}))
    df["y"] = df["y"].fillna(_read(CB / C / "lear_d56.csv")["y_true"])
    df["ensemble"] = (df["nn"] + df["sqra"]) / 2
    return df.sort_index()


def autumn(df: pd.DataFrame) -> None:
    d = df.loc["2026-09-01":"2026-12-06"]
    daily = d.groupby(level=0).mean()
    rmse = {k: ((d["y"] - d[k]) ** 2).groupby(level=0).mean() ** 0.5 for k in COL}
    fig, (a, b) = plt.subplots(2, 1, figsize=(10, 6), sharex=True, height_ratios=[2, 1])
    a.plot(daily.index, daily["y"], color=INK, lw=2, label="Actual")
    for k in ("nn", "lear", "sqra", "ensemble"):
        a.plot(daily.index, daily[k], color=COL[k], lw=1.4, ls=STY[k], label=LBL[k])
    a.axvline(pd.Timestamp("2026-10-31"), color=INK2, lw=0.8)
    a.text(pd.Timestamp("2026-11-01"), a.get_ylim()[1] * 0.96, "SQRA from 31.10.", color=INK2, va="top")
    a.set_ylabel("Daily mean price (EUR/MWh)")
    a.set_title(f"{C}: daily mean price and forecast, 01.09.-06.12.2026", loc="left", color=INK)
    a.legend(ncol=3, loc="upper left")
    for k in ("nn", "lear", "ensemble"):
        b.plot(rmse[k].index, rmse[k], color=COL[k], lw=1.2, ls=STY[k])
    b.set_ylabel("RMSE per day")
    fig.tight_layout()
    fig.savefig(OUT / "autumn_daily.png", dpi=200)
    plt.close(fig)


def december(df: pd.DataFrame) -> None:
    d = df.loc["2026-12-01":"2026-12-06"].copy()
    f = pd.read_parquet(FEAT / f"features_{C}_live.parquet").loc["2026-12-01":"2026-12-06"]
    t = pd.date_range("2026-12-01", periods=len(d), freq="15min")  # 6 days x 96, no DST change in December
    wl = f[[f"ws_c5_0{i}" for i in range(5)]].mean(axis=1).to_numpy()
    wo = f[["ws_N1", "ws_N2", "ws_N3", "ws_O"]].mean(axis=1).to_numpy()
    rad = f[[f"rad_c5_0{i}" for i in range(5)]].mean(axis=1).to_numpy()
    fig, (a, b, c) = plt.subplots(3, 1, figsize=(10, 7.5), sharex=True, height_ratios=[3, 1.2, 1])
    a.fill_between(t, d["q0.025"], d["q0.975"], color=COL["sqra"], alpha=0.12, lw=0, label="SQRA 95 % interval")
    a.plot(t, d["y"], color=INK, lw=1.8, label="Actual")
    for k in ("nn", "lear", "sqra", "ensemble"):
        a.plot(t, d[k], color=COL[k], lw=1.2, ls=STY[k], label=LBL[k])
    a.set_ylabel("EUR/MWh")
    a.set_title(f"{C}: 15-min prices and forecasts, 01.-06.12.2026", loc="left", color=INK)
    a.legend(ncol=3, loc="upper right")
    b.plot(t, wl, color=COL["ensemble"], lw=1.4, label="Wind 10 m land (c5)")
    b.plot(t, wo, color=COL["nn"], lw=1.4, ls="--", label="Wind 10 m offshore")
    b.set_ylabel("m/s")
    b.legend(ncol=2, loc="upper right")
    c.plot(t, rad, color=COL["sqra"], lw=1.2, label="Global radiation (c5)")
    c.set_ylabel("W/m²")
    c.legend(loc="upper right")
    for ax in (a, b, c):
        for day in pd.date_range("2026-12-02", "2026-12-06"):
            ax.axvline(day, color=GRID, lw=1, zorder=0)
    c.set_xticks(pd.date_range("2026-12-01 12:00", periods=6, freq="D"))
    c.set_xticklabels(["Tue 01.12.", "Wed 02.12.", "Thu 03.12.", "Fri 04.12.", "Sat 05.12.", "Sun 06.12."])
    c.tick_params(axis="x", length=0)
    fig.tight_layout()
    fig.savefig(OUT / "december_mtu.png", dpi=200)
    plt.close(fig)


def wind_vs_price() -> None:
    f = pd.read_parquet(FEAT / f"features_{C}_live.parquet")
    f["wl"] = f[[f"ws_c5_0{i}" for i in range(5)]].mean(axis=1)
    d = f.groupby(level=0).agg(price=("price", "mean"), wl=("wl", "mean"), dow=("dow", "first"),
                               hol=("holiday", "first")).dropna()
    d = d.loc["2026-09-01":"2026-12-06"]
    wd = (d["dow"] < 5) & (d["hol"] == 0)
    dec = d.index >= pd.Timestamp("2026-12-01")
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.scatter(d.loc[wd & ~dec, "wl"], d.loc[wd & ~dec, "price"], s=22, color=COL["ensemble"], alpha=0.7,
               edgecolor="white", lw=0.5, label="Weekday 01.09.-30.11.")
    ax.scatter(d.loc[~wd & ~dec, "wl"], d.loc[~wd & ~dec, "price"], s=22, marker="s", color=COL["sqra"], alpha=0.7,
               edgecolor="white", lw=0.5, label="Weekend/holiday 01.09.-30.11.")
    ax.scatter(d.loc[dec, "wl"], d.loc[dec, "price"], s=60, marker="D", color=INK, edgecolor="white", lw=0.8,
               label="December 01.-06.12.")
    for day, r in d[dec].iterrows():
        ax.annotate(day.strftime("%d.%m."), (r["wl"], r["price"]), xytext=(6, 2), textcoords="offset points",
                    color=INK, fontsize=8)
    ax.set_xlabel("Daily mean wind speed 10 m, land clusters c5 (m/s, ICON-D2 forecast)")
    ax.set_ylabel("Daily mean price (EUR/MWh)")
    ax.set_title("Daily price vs forecast land wind, 01.09.-06.12.2026", loc="left", color=INK)
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(OUT / "wind_vs_price.png", dpi=200)
    plt.close(fig)


def main() -> None:
    df = forecasts()
    autumn(df)
    december(df)
    wind_vs_price()
    print("wrote", *(OUT / n for n in ("autumn_daily.png", "december_mtu.png", "wind_vs_price.png")), file=sys.stdout)


if __name__ == "__main__":
    main()
