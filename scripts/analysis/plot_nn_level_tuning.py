"""Figure and table: NN level-tuning variants on the tuning days 05.06.-31.08.2026 (n = 88; no test days).

Reads reports/nn_tuning/<cutoff>_level.json and the runs it lists (all computed on the same machine).
Panel 1: daily mean of realised price and of the point-MLP variants; panel 2: RMSE per day per month
(point); panel 3: pinball per day per month (quantile).
Output: reports/nn_tuning/level_<cutoff>.png/.svg, level_<cutoff>_monthly.csv
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from pipeline.nn.backtest import QCOLS  # noqa: E402
from pipeline.nn.model import QUANTILES  # noqa: E402

INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600"]
LABEL = {"start": "Start (aktuell)", "level-week": "V1: 7-Tage-Niveau",
         "level-week_target-ratio": "V2: Verhältnis zum 7-Tage-Niveau", "trend-True": "V3: Trend-Lags"}


def _read(f: Path) -> pd.DataFrame:
    return pd.read_csv(f, parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]).sort_index()


def _runs(res: dict) -> dict:
    out = {"start": res["steps"][0]["tag"]}
    for s in res["steps"][1:]:
        for r in s["results"]:
            out[r["tag"].rsplit("/", 1)[-1]] = r["tag"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", default="D-3")
    a = ap.parse_args()
    res = json.loads((REPO / "reports" / "nn_tuning" / f"{a.cutoff}_level.json").read_text())
    base = REPO / "results" / "nn_backtest" / a.cutoff
    point = {k: _read(base / t / "mlp_point.csv") for k, t in _runs(res["point"]).items()}
    quant = {k: _read(base / t / "mlp.csv") for k, t in _runs(res["quantile"]).items()}
    y = point["start"]["y_true"]

    rows = []
    for k, p in point.items():
        se = ((p["y_true"] - p["y_pred"]) ** 2).groupby(level=0).mean() ** 0.5
        for m, v in se.groupby(se.index.month):
            rows.append({"model": "point", "variant": k, "month": m, "n_days": len(v), "score": v.mean()})
        rows.append({"model": "point", "variant": k, "month": "all", "n_days": len(se), "score": se.mean()})
    for k, q in quant.items():
        yy = q["y_true"].to_numpy()
        pin = np.mean([np.maximum(t * (yy - q[c]), (t - 1) * (yy - q[c])) for c, t in zip(QCOLS, QUANTILES)], axis=0)
        pd_ = pd.Series(pin, index=q.index).groupby(level=0).mean()
        for m, v in pd_.groupby(pd_.index.month):
            rows.append({"model": "quantile", "variant": k, "month": m, "n_days": len(v), "score": v.mean()})
        rows.append({"model": "quantile", "variant": k, "month": "all", "n_days": len(pd_), "score": pd_.mean()})
    tab = pd.DataFrame(rows).round(3)
    tab.to_csv(REPO / "reports" / "nn_tuning" / f"level_{a.cutoff}_monthly.csv", index=False)
    print(tab.pivot_table(index=["model", "variant"], columns="month", values="score").round(3).to_string())

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.labelcolor": INK2})
    fig = plt.figure(figsize=(15, 11))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.4, 1])
    ax = fig.add_subplot(gs[0, :])
    dm = y.groupby(level=0).mean()
    ax.plot(dm.index, dm, color=INK, lw=2.4, label="Tatsächlicher Preis")
    for (k, p), c in zip(point.items(), COLORS):
        ax.plot(dm.index, p["y_pred"].groupby(level=0).mean(), color=c, lw=1.5, label=LABEL.get(k, k))
    ax.set_title(f"Punkt-NN {a.cutoff}, Tagesmittel auf den Tuningtagen 05.06.–31.08.2026 (n = {len(dm)})",
                 loc="left", color=INK)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))
    ax.legend(frameon=False, ncol=5, loc="upper left")
    ax.set_ylabel("€/MWh")
    names = {6: "Jun", 7: "Jul", 8: "Aug", "all": "gesamt"}
    for j, (model, title) in enumerate([("point", "Punkt-NN: RMSE pro Tag"), ("quantile", "Quantil-NN: Pinball pro Tag")]):
        axb = fig.add_subplot(gs[1, j])
        t = tab[tab.model == model]
        months = [6, 7, 8, "all"]
        variants = list(point if model == "point" else quant)
        w = 0.8 / len(variants)
        for i, (k, c) in enumerate(zip(variants, COLORS)):
            vals = [t[(t.variant == k) & (t.month.astype(str) == str(m))].score.iloc[0] for m in months]
            axb.bar(np.arange(len(months)) + (i - (len(variants) - 1) / 2) * w, vals, w * 0.92, color=c,
                    label=LABEL.get(k, k))
        axb.set_xticks(range(len(months)), [names[m] for m in months])
        axb.set_title(title, loc="left", color=INK)
        if j == 0:
            axb.set_ylabel("€/MWh")
    for axx in fig.axes:
        axx.grid(axis="y", color=GRID, lw=0.8)
        axx.set_axisbelow(True)
        for s in ("top", "right"):
            axx.spines[s].set_visible(False)
    # bar colours = line colours of panel 1 (legend there)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(REPO / "reports" / "nn_tuning" / f"level_{a.cutoff}.{ext}", dpi=150)


if __name__ == "__main__":
    main()
