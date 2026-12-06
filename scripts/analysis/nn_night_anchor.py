"""Does the night error of the point NN come from the level anchor? Descriptive diagnosis (06.12.2026).

Observation (ad hoc, 06.12.): in the night (22-6 h) the D-3 point NN errs 1.6-2x as much as SQRA and predicts too high,
although night prices vary least. Two candidate mechanisms, separated per day d and slot t:

    e(d,t) = y - p = level error L_d + shape error s(d,t),   L_d = mean_t e(d,t),  s = e - L_d

  (H1) anchor: the NN target is relative to the daily mean price of the last published day (target="level"), so a
       wrong anchor shifts all 96 slots alike -> night error ~ level error L_d, and L_d follows the anchor gap
       g_d = anchor_d - mean_t y(d,t)  (anchor too high -> forecast too high -> L_d < 0, slope of L on g < 0).
  (H2) damping: the NN compresses the daily profile towards its daily mean (amplitude ratio 0.77 in autumn), so night
       slots, which lie below the daily mean, are predicted too high -> negative night shape error s, growing with the
       depth of the actual night trough  n_d = mean_night y - mean_t y  (slope of s_night on n_d > 0).

Night = MTU of hours 22-24 and 0-6 (canonical MTU 1-24 and 89-96). Unit of analysis: days.
Models: point NN D-3 (live config), point NN D-2 (live config, gas G1), SQRA median D-3 (v2) as linear reference.
Periods: autumn 01.09.-30.11.2026 (n = 91, in-sample for D-2 tuning) and 07.11.-06.12.2026 (n = 30; 01.-06.12. from
results/nn_backtest/*/point/last7 and the D-3 SQRA rebuilt from the live LEAR history exactly as live_cutoff does).
Statistics: OLS with HC3 standard errors, R²; shares of the night MSE: level part mean(L²), shape part mean(s_night²),
cross term 2·mean(L·s_night).

Output: reports/nn_night_anchor/summary.json, night_anchor.png/.svg
Usage (repository root): python scripts/analysis/nn_night_anchor.py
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
from plot_d2_variants import plt  # noqa: E402

OUT = REPO / "reports" / "nn_night_anchor"
NB = REPO / "results" / "nn_backtest"
NIGHT = set(range(1, 25)) | set(range(89, 97))
PERIODS = {"Herbst 01.09.-30.11.": ("2026-09-01", "2026-11-30"), "07.11.-06.12.": ("2026-11-07", "2026-12-06")}
LEAD = {"NN D-3": 3, "SQRA D-3": 3, "NN D-2": 2}


def sqra_d3() -> pd.DataFrame:
    """Stored D-3 SQRA backtest (v2, to 30.11.) plus 01.-06.12. rebuilt from the live LEAR history (as live_cutoff)."""
    from pipeline.lear import cutoff_backtest as cb
    from pipeline.operational import live_cutoff as lc
    s = pd.read_csv(REPO / "results/cutoff_backtest/D-3/v2/sqra.csv", parse_dates=["delivery_date"])
    yt = truth().set_index(["delivery_date", "mtu"])["y_true"]
    members = []
    for w, h in lc.lear_history("D-3").items():
        h = h[h.index.get_level_values(0) >= "2026-09-01"].copy()
        h["y_true"] = yt.reindex(h.index)
        members.append(h)
    q = cb.run_sqra(members, pd.date_range("2026-12-01", "2026-12-06").tz_localize("Europe/Berlin"), 3).reset_index()
    q["y_true"] = yt.reindex(pd.MultiIndex.from_frame(q[["delivery_date", "mtu"]])).to_numpy()
    return pd.concat([s, q])[["delivery_date", "mtu", "q0.500", "y_true"]].rename(columns={"q0.500": "y_pred"})


def point(cutoff: str, stored: str) -> pd.DataFrame:
    d = pd.concat([pd.read_csv(NB / cutoff / stored / "mlp_point.csv"),
                   pd.read_csv(NB / cutoff / "point/last7/mlp_point.csv")]).drop_duplicates(["delivery_date", "mtu"])
    d["delivery_date"] = pd.to_datetime(d.delivery_date)
    return d


def truth() -> pd.DataFrame:
    t = pd.concat([pd.read_csv(REPO / "results/cutoff_backtest/D-3/v2/lear_d364.csv"),
                   pd.read_csv(NB / "D-3/point/last7/mlp_point.csv")]).drop_duplicates(["delivery_date", "mtu"])
    t["delivery_date"] = pd.to_datetime(t.delivery_date)
    return t[["delivery_date", "mtu", "y_true"]]


def per_day(d: pd.DataFrame, lead: int, dmean: pd.Series) -> pd.DataFrame:
    d = d.dropna(subset=["y_true", "y_pred"]).copy()
    d["e"] = d.y_true - d.y_pred
    g = d.groupby("delivery_date")
    L = g.e.mean()
    d["s"] = d.e - d.delivery_date.map(L)
    n = d[d.mtu.isin(NIGHT)].groupby("delivery_date")
    out = pd.DataFrame({"L": L, "e_night": n.e.mean(), "s_night": n.s.mean(), "mse_night": n.e.apply(lambda e: (e ** 2).mean()),
                        "s2_night": n.s.apply(lambda s: (s ** 2).mean()), "ls_night": n.s.mean() * L,
                        "y_mean": g.y_true.mean(), "p_mean": g.y_pred.mean(),
                        "trough": n.y_true.mean() - g.y_true.mean(), "trough_pred": n.y_pred.mean() - g.y_pred.mean()})
    out["anchor"] = dmean.reindex(out.index - pd.Timedelta(days=lead)).to_numpy()
    out["gap"] = out.anchor - out.y_mean
    return out


def ols(y: pd.Series, x: pd.Series) -> dict:
    m = pd.concat([y, x], axis=1).dropna()
    yv, xv = m.iloc[:, 0].to_numpy(), m.iloc[:, 1].to_numpy()
    X = np.column_stack([np.ones(len(xv)), xv])
    b = np.linalg.lstsq(X, yv, rcond=None)[0]
    r = yv - X @ b
    h = np.einsum("ij,jk,ik->i", X, np.linalg.inv(X.T @ X), X)
    cov = np.linalg.inv(X.T @ X) @ (X.T * (r / (1 - h)) ** 2) @ X @ np.linalg.inv(X.T @ X)  # HC3
    se = np.sqrt(np.diag(cov))
    from scipy import stats
    p = 2 * stats.t.sf(abs(b[1] / se[1]), len(yv) - 2)
    r2 = 1 - (r ** 2).sum() / ((yv - yv.mean()) ** 2).sum()
    return {"slope": round(float(b[1]), 3), "se_hc3": round(float(se[1]), 3), "p": float(f"{p:.3g}"),
            "r2": round(float(r2), 3), "n": int(len(yv))}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    t = truth()
    dmean = t.groupby("delivery_date").y_true.mean()
    models = {"NN D-3": point("D-3", "point/final"), "SQRA D-3": sqra_d3(), "NN D-2": point("D-2", "point/gas/G1")}
    res, days = {}, {}
    for pname, (a, b) in PERIODS.items():
        res[pname] = {}
        for m, d in models.items():
            d = d[(d.delivery_date >= a) & (d.delivery_date <= b)]
            x = per_day(d, LEAD[m], dmean)
            days[(pname, m)] = x
            mse = x.mse_night.mean()
            res[pname][m] = {
                "n_days": len(x), "rmse_night": round(float(np.sqrt(mse)), 2),
                "mean_night_error": round(float(x.e_night.mean()), 2),
                "of_which_level": round(float(x.L.mean()), 2), "of_which_shape": round(float(x.s_night.mean()), 2),
                "rms_level_error": round(float(np.sqrt((x.L ** 2).mean())), 2),
                "rms_night_shape_error": round(float(np.sqrt(x.s2_night.mean())), 2),
                "night_mse_share_level": round(float((x.L ** 2).mean() / mse), 3),
                "night_mse_share_shape": round(float(x.s2_night.mean() / mse), 3),
                "night_mse_share_cross": round(float(2 * x.ls_night.mean() / mse), 3),
                "corr_night_error_level_error": round(float(x.e_night.corr(x.L)), 3),
                "H1_level_error_on_anchor_gap": ols(x.L, x.gap),
                "H1_night_error_on_anchor_gap": ols(x.e_night, x.gap),
                "H2_night_shape_error_on_actual_trough": ols(x.s_night, x.trough),
                "trough_actual_mean": round(float(x.trough.mean()), 2),
                "trough_pred_mean": round(float(x.trough_pred.mean()), 2),
            }
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))

    pname = "Herbst 01.09.-30.11."
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.2))
    cols = {"NN D-3": "#00b894", "SQRA D-3": "#9b59b6", "NN D-2": "#257de0"}
    for m, c in cols.items():
        x = days[(pname, m)]
        ax[0].scatter(x.gap, x.L, s=10, color=c, alpha=0.6, label=m)
        ax[1].scatter(x.trough, x.s_night, s=10, color=c, alpha=0.6, label=m)
    ax[0].set(xlabel="Ankerabstand g = Anker − Ist-Tagesmittel, €/MWh", ylabel="Niveaufehler L (Ist − Prognose), €/MWh")
    ax[0].set_title("(a) H1: folgt der Niveaufehler dem Anker?", loc="left", fontsize=9)
    ax[1].set(xlabel="Ist-Nachttal = Nacht-Mittel − Tagesmittel, €/MWh", ylabel="Nacht-Formfehler s, €/MWh")
    ax[1].set_title("(b) H2: Formfehler nachts vs. Tiefe des Nachttals", loc="left", fontsize=9)
    parts = pd.DataFrame({m: [res[pname][m]["of_which_level"], res[pname][m]["of_which_shape"]] for m in cols},
                         index=["Niveau L", "Form s"])
    parts.T.plot.bar(ax=ax[2], color=["#888888", "#e17055"], rot=0)
    ax[2].axhline(0, color="k", lw=0.6)
    ax[2].set(ylabel="mittlerer Nachtfehler, €/MWh (negativ = zu hoch)")
    ax[2].set_title("(c) Nachtfehler zerlegt (Herbst, n = 91)", loc="left", fontsize=9)
    for a_ in ax[:2]:
        a_.axhline(0, color="k", lw=0.5)
        a_.axvline(0, color="k", lw=0.5)
        a_.legend(fontsize=7)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"night_anchor.{ext}", dpi=170, bbox_inches="tight")


if __name__ == "__main__":
    main()
