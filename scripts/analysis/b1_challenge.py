"""Could the block anchor B1 pay off in the live challenge (10.12.2026-10.01.2027)? Exploratory, post hoc (07.12.2026).

Background: B1 (scripts/analysis/nn_block_anchor.py) failed the pre-registered rule for all four NNs, but gained in
November for all four (+2.9 to +5.2 %), the only month where that happened. The challenge runs in winter, so the
question is whether the November gain is a regime effect that should carry over, or noise.

Analyses (none of them is a pre-registered test; all backtest days are seen):
  1. New days 01.-06.12.2026 (never used for any decision): B1 vs base, all four models (n = 6, spike 03./04.12.).
  2. Regime: daily gain of B1 (loss_base - loss_B1, point RMSE per day, quantile pinball per day) over all days
     05.06.-06.12. regressed (OLS, HC3) on ex-ante variables known at the cut-off:
       trough  anchor day's night mean minus its daily mean (night 22-6 h), €/MWh
       level   anchor day's daily mean, €/MWh
       t2m     forecast temperature of the delivery day (population weighted daily mean), °C
     plus the gain by tercile of the anchor trough.
  3. Challenge proxy: D-3 point ensemble (mean of point NN and SQRA median, as submitted) with base vs B1,
     November and 01.-06.12. (SQRA December rebuilt from the live LEAR history as live_cutoff does).

Output: reports/b1_challenge/summary.json, gain_regime.png/.svg
Usage (repository root): python scripts/analysis/b1_challenge.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts" / "analysis"))
from nn_block_anchor import SOURCES, run_dir  # noqa: E402
from nn_d2_variants import _daily, _file, _gw, _read  # noqa: E402
from nn_night_anchor import NIGHT, ols, sqra_d3  # noqa: E402
from pipeline.nn.backtest import period_summary  # noqa: E402
from pipeline.nn.features import compact_frame  # noqa: E402
from plot_d2_variants import plt  # noqa: E402

OUT = REPO / "reports" / "b1_challenge"
LEAD = {"D-3": 3, "D-2": 2}
PERIODS = ("summer", "autumn", "dec")


def load(cutoff: str, kind: str, v: str) -> pd.DataFrame:
    return pd.concat([_read(_file(kind, run_dir(cutoff, kind, v, p))) for p in PERIODS]).sort_index()


def regime(cutoff: str) -> pd.DataFrame:
    c = compact_frame(cutoff)
    days = c.index.get_level_values(0)
    night = c.index.get_level_values(1).isin(NIGHT)
    y = c["price"]
    dm = y.groupby(days).mean()
    nm = y[night].groupby(days[night]).mean()
    r = pd.DataFrame({"day_mean": dm, "trough_day": nm - dm})
    lag = pd.Timedelta(days=LEAD[cutoff])
    out = pd.DataFrame(index=r.index)
    out["trough"] = r.trough_day.reindex(r.index - lag).to_numpy()
    out["level"] = r.day_mean.reindex(r.index - lag).to_numpy()
    out["t2m"] = c["t2m"].groupby(days).mean()
    return out


def compare(kind: str, a: pd.DataFrame, b: pd.DataFrame) -> dict:
    la, lb = _daily(kind, a), _daily(kind, b)
    common = la.index.intersection(lb.index)
    la, lb = la[common], lb[common]
    row = {"n_days": len(common), "base": round(float(la.mean()), 3), "B1": round(float(lb.mean()), 3),
           "gain": round(float(1 - lb.mean() / la.mean()), 4), "days_B1_better": int((lb < la).sum()),
           "gw_two_sided_p": round(_gw(lb, la, kind), 4) if len(common) > 2 else None,
           "per_day_base": {str(d.date()): round(float(x), 2) for d, x in la.items()} if len(common) <= 10 else None,
           "per_day_B1": {str(d.date()): round(float(x), 2) for d, x in lb.items()} if len(common) <= 10 else None}
    if kind == "quantile":
        for n, d in (("base", a), ("B1", b)):
            ps = period_summary(d.loc[common])
            row.update({f"{k}_{n}": ps[k] for k in ("coverage_50", "coverage_95", "width_95")})
    return row


def sel(d: pd.DataFrame, lo: str, hi: str) -> pd.DataFrame:
    t = d.index.get_level_values(0)
    return d[(t >= lo) & (t <= hi)]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"note": __doc__.split("Output")[0].strip()}
    gains = {}
    for cutoff, kind in SOURCES:
        name = f"{cutoff} {kind}"
        base, b1 = load(cutoff, kind, "base"), load(cutoff, kind, "B1")
        r = {"dec_01_06": compare(kind, sel(base, "2026-12-01", "2026-12-06"), sel(b1, "2026-12-01", "2026-12-06")),
             "nov": compare(kind, sel(base, "2026-11-01", "2026-11-30"), sel(b1, "2026-11-01", "2026-11-30")),
             "nov_dec": compare(kind, sel(base, "2026-11-01", "2026-12-06"), sel(b1, "2026-11-01", "2026-12-06"))}
        g = (_daily(kind, base) - _daily(kind, b1)).dropna()
        x = regime(cutoff).reindex(g.index)
        gains[name] = pd.concat([g.rename("gain"), x], axis=1)
        r["regression_gain_on"] = {v: ols(g, x[v]) for v in ("trough", "level", "t2m")}
        q = pd.qcut(x["trough"], 3, labels=["deep", "mid", "shallow"])
        r["gain_by_anchor_trough_tercile"] = {
            str(k): {"n": int((q == k).sum()), "mean_abs_gain": round(float(g[q == k].mean()), 3),
                     "trough_range": [round(float(x.trough[q == k].min()), 1), round(float(x.trough[q == k].max()), 1)],
                     "share_B1_better": round(float((g[q == k] > 0).mean()), 2)} for k in q.cat.categories}
        r["anchor_trough_mean"] = {p: round(float(x.trough[sel(g.to_frame(), lo, hi).index].mean()), 1)
                                   for p, (lo, hi) in {"summer": ("2026-06-05", "2026-08-31"),
                                                       "sep_oct": ("2026-09-01", "2026-10-31"),
                                                       "nov": ("2026-11-01", "2026-11-30"),
                                                       "dec_01_06": ("2026-12-01", "2026-12-06")}.items()}
        res[name] = r
        print(name, json.dumps({k: r[k]["gain"] for k in ("dec_01_06", "nov", "nov_dec")}),
              {v: (r["regression_gain_on"][v]["slope"], r["regression_gain_on"][v]["p"]) for v in r["regression_gain_on"]})

    # 3. D-3 point ensemble (NN point + SQRA median)
    s = sqra_d3().set_index(["delivery_date", "mtu"]).sort_index()
    ens = {}
    for v in ("base", "B1"):
        p = load("D-3", "point", v)
        e = p.join(s["y_pred"].rename("sqra"), how="inner")
        e["y_pred"] = (e["y_pred"] + e["sqra"]) / 2
        ens[v] = e
    res["D-3 point ensemble"] = {
        "nov": compare("point", sel(ens["base"], "2026-11-01", "2026-11-30"), sel(ens["B1"], "2026-11-01", "2026-11-30")),
        "dec_01_06": compare("point", sel(ens["base"], "2026-12-01", "2026-12-06"), sel(ens["B1"], "2026-12-01", "2026-12-06")),
        "nov_dec": compare("point", sel(ens["base"], "2026-11-01", "2026-12-06"), sel(ens["B1"], "2026-11-01", "2026-12-06"))}
    print("D-3 ensemble", {k: res["D-3 point ensemble"][k]["gain"] for k in ("nov", "dec_01_06", "nov_dec")})
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))

    fig, ax = plt.subplots(1, 4, figsize=(16, 3.8), sharex=True)
    for a, (name, d) in zip(ax, gains.items()):
        m = d.index >= "2026-11-01"
        a.scatter(d.trough[~m], d.gain[~m], s=9, color="#999999", alpha=0.6, label="05.06.-31.10.")
        a.scatter(d.trough[m], d.gain[m], s=12, color="#257de0", label="01.11.-06.12.")
        a.axhline(0, color="k", lw=0.5)
        reg = res[name]["regression_gain_on"]["trough"]
        a.set_title(f"{name}: Steigung {reg['slope']} (p = {reg['p']})", loc="left", fontsize=9)
        a.set_xlabel("Nachttal des Ankertags, €/MWh")
    ax[0].set_ylabel("Gewinn B1 je Tag (Verlust Basis − B1)")
    ax[0].legend(fontsize=7)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"gain_regime.{ext}", dpi=170, bbox_inches="tight")


if __name__ == "__main__":
    main()
