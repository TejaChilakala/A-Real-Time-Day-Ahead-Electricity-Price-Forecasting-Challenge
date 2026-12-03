"""Validation diagnostics for the D-3 LEAR/SQRA backtest (validation days 04.-31.08.2026 only).

Part 1, interval coverage of SQRA:
- pooled Kupiec test over all quarter-hours (as in evaluation/; assumes independent hits,
  which is violated within a day, so its p-value is too small),
- day-level test: daily coverage share vs nominal, one-sample t-test over n = 28 days
  (days are the unit of analysis; serial correlation across days is ignored),
- coverage by validation week and by hour of day.
Part 2, LASSO feature selection on a sample of validation days
(results/cutoff_backtest/D-3/selection_sample, every 7th day): share of the 96 MTU models
that select at least one feature of a group, per member window; and by hour for 364 days.

Outputs: reports/lear_d3/stats.json, fig_selection_groups.(png|svg), fig_selection_hour.(png|svg)
Test days (from 01.09.2026) are never read into any statistic here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
RES = REPO / "results" / "cutoff_backtest" / "D-3"
OUT = REPO / "reports" / "lear_d3"
VAL = (pd.Timestamp("2026-08-04"), pd.Timestamp("2026-08-31"))
INTERVALS = {"50": ("q0.250", "q0.750", 0.50), "95": ("q0.025", "q0.975", 0.95)}
GROUPS = [  # (label, regex on feature name)
    ("Price d-3", r"^price_d3_"), ("Price d-7", r"^price_d7_"),
    ("Wind land", r"^wind_speed_c5_"), ("Wind offshore", r"^wind_speed_(N1|N2|N3|O)_"),
    ("Radiation", r"^ssrd_"), ("Temperature", r"^t2m_"), ("Heating degrees", r"^hdd_"),
    ("ENS spread", r"^ens_"), ("Weekday/holiday", r"^(weekday_|is_holiday)"),
]


def kupiec(hits: np.ndarray, nominal: float) -> float:
    n, x = len(hits), int(hits.sum())
    p = x / n
    if x in (0, n):
        return 0.0
    lr = -2 * ((n - x) * np.log((1 - nominal) / (1 - p)) + x * np.log(nominal / p))
    return float(1 - stats.chi2.cdf(lr, df=1))


def validation(df: pd.DataFrame) -> pd.DataFrame:
    d = pd.to_datetime(df.index.get_level_values("delivery_date"))
    return df.loc[(d >= VAL[0]) & (d <= VAL[1])]


def coverage_part() -> dict:
    q = validation(pd.read_csv(RES / "sqra.csv", parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"]))
    out = {"n_days": int(q.index.get_level_values(0).nunique()), "n_obs": len(q)}
    for name, (lo, hi, nom) in INTERVALS.items():
        hit = ((q.y_true >= q[lo]) & (q.y_true <= q[hi])).astype(float)
        daily = hit.groupby(level=0).mean()
        t = stats.ttest_1samp(daily, nom)
        week = hit.groupby(pd.to_datetime(hit.index.get_level_values(0)).isocalendar().week.values).mean()
        hour = hit.groupby((hit.index.get_level_values("mtu") - 1) // 4).mean()
        out[name] = {
            "nominal": nom, "coverage": round(float(hit.mean()), 3),
            "kupiec_p_pooled_iid": kupiec(hit.to_numpy(), nom),
            "daily_mean": round(float(daily.mean()), 3), "daily_sd": round(float(daily.std()), 3),
            "daily_t": round(float(t.statistic), 2), "daily_p": round(float(t.pvalue), 4),
            "days_below_nominal": int((daily < nom).sum()),
            "by_iso_week": {int(k): round(float(v), 3) for k, v in week.items()},
            "by_hour_min_max": [round(float(hour.min()), 3), round(float(hour.max()), 3)],
            "worst_hours": {int(k): round(float(v), 3) for k, v in hour.nsmallest(4).items()},
        }
    e = q.y_true - q["q0.500"]
    out["median_bias_eur"] = round(float(e.mean()), 2)
    out["share_above_q975"] = round(float((q.y_true > q["q0.975"]).mean()), 3)
    out["share_below_q025"] = round(float((q.y_true < q["q0.025"]).mean()), 3)
    return out


def group_of(feature: str) -> str:
    for label, rx in GROUPS:
        if re.match(rx, feature):
            return label
    return "other"


def selection_part() -> dict:
    folder = RES / "selection_sample"
    out, shares = {}, {}
    for w in (56, 112, 364):
        sel = pd.read_csv(folder / f"lear_d{w}_selection.csv.gz")
        sel["group"] = sel.feature.map(group_of)
        n_models = sel.groupby(["forecast_day", "mtu"]).ngroups
        n_days = sel.forecast_day.nunique()
        per_model = sel.groupby(["forecast_day", "mtu", "group"]).size().unstack(fill_value=0)
        share = (per_model > 0).sum() / (n_days * 96)
        shares[w] = share
        out[f"d{w}"] = {"n_days": int(n_days), "models_with_selection": int(n_models),
                        "median_n_selected": float(sel.groupby(["forecast_day", "mtu"]).size().median()),
                        "share_models_selecting_group": {k: round(float(v), 3) for k, v in share.sort_values(ascending=False).items()},
                        "share_of_coefficients": {k: round(float(v), 3) for k, v in sel.group.value_counts(normalize=True).items()}}
    labels = [g for g, _ in GROUPS]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    x = np.arange(len(labels))
    for i, w in enumerate((56, 112, 364)):
        ax.bar(x + (i - 1) * 0.27, [shares[w].get(g, 0) for g in labels], 0.27, label=f"window {w} d")
    ax.set_xticks(x, labels, rotation=30, ha="right")
    ax.set_ylabel("share of MTU models selecting the group")
    ax.set_ylim(0, 1)
    ax.legend(frameon=False)
    ax.set_title("D-3 LEAR: feature groups selected by LASSO (4 validation days x 96 MTUs)")
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"fig_selection_groups.{ext}", dpi=150)
    plt.close(fig)
    sel = pd.read_csv(folder / "lear_d364_selection.csv.gz")
    sel["group"] = sel.feature.map(group_of)
    sel["hour"] = (sel.mtu - 1) // 4
    h = (sel.groupby(["forecast_day", "mtu", "group"]).size() > 0).groupby(["mtu", "group"]).sum().unstack(fill_value=0)
    h = h.groupby((h.index - 1) // 4).mean() / sel.forecast_day.nunique()
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for g in labels:
        if g in h:
            ax.plot(h.index, h[g], label=g)
    ax.set_xlabel("hour of delivery day (local)")
    ax.set_ylabel("share of MTU models selecting the group")
    ax.set_ylim(0, 1.02)
    ax.legend(frameon=False, fontsize=7, ncol=3)
    ax.set_title("D-3 LEAR, window 364 d: selection by hour")
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"fig_selection_hour.{ext}", dpi=150)
    plt.close(fig)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"coverage": coverage_part()}
    if (RES / "selection_sample" / "lear_d364_selection.csv.gz").exists():
        res["selection"] = selection_part()
    (OUT / "stats.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
