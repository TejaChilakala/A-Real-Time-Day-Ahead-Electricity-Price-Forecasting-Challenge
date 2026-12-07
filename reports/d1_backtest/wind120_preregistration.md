# D-1 wind variants: list and decision rule (fixed before any result, 07.12.2026)

Decided with Teja on 07.12.2026. Code: `pipeline/features/wind120.py`, `pipeline/features/icon_d1.py`.
Run: `scripts/analysis/run_d1_wind_variants.sh`. Evaluation: `scripts/analysis/eval_d1_wind_variants.py`.

## Variants (each for D-1_07, D-1_08, D-1_09)

| Tag | Wind input | Training runs |
|---|---|---|
| `a` (reference) | 10 m wind as the live models now (LSDF/DWD) | 06 -> 03 -> 09 UTC (training from 05.10.2025) |
| `w` | 120 m: Open-Meteo run; else 10 m x fixed ratio (region x month x UTC hour, decision B); else another run | as `a` |
| `p` | as `w`, capacity factor of the generic power curve (cut-in 3, rated 12, cut-out 25 m/s) instead of the speed | as `a` |

All else is fixed: NN configurations E3 (`reports/nn_tuning/D-1_0x.json`, `_point.json`, `final_config`), 5 seeds,
window 364 days; LEAR as the live D-1 LEAR (1 090 / 1 092 columns, dwind, gas, 3 windows). No other tuning.
`a` differs from the live models only by the training runs 05.-25.10.2025 (09 UTC), so the comparison isolates the wind.

## Periods and metrics

- Autumn 01.09.-30.11.2026 (n = 91 per cut-off; already seen, in-sample character) and December 01.-06.12.2026 (n = 6).
- Point NN: mean RMSE per day. Quantile NN: mean pinball per day, plus coverage 50/95 % and 95 % width.
- LEAR (runtime): only D-1_08, variants `a` and `p`, point forecast = mean of the 3 windows, RMSE per day.

## Decision rule (per model: point NN, quantile NN, LEAR)

Gain = 1 - loss(variant) / loss(`a`), losses averaged over the cut-offs (LEAR: D-1_08 only).
A variant is adopted if

1. autumn gain >= +2 %, and
2. December gain >= -2 %, and
3. quantile NN only: autumn 95 % coverage >= 0.90.

If `w` and `p` both pass, the one with the larger autumn gain. Otherwise the model keeps the 10 m wind.
Reported as well: per cut-off gains, two-sided GW p and paired t-test p on daily losses (Holm over the 2
comparisons per model and cut-off), share of days better; descriptive.

## Live consequence (only if adopted)

Live needs the Open-Meteo run before the cut-off; its availability is not measured yet (VM logger from 08.12.).
Fallback live: DWD 10 m of the cut-off run x the same ratio (flag). A LEAR adoption on D-1_08 is carried over to
D-1_07/09 after re-running their LEAR backtests (SQRA calibration).
