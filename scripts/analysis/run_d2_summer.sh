#!/usr/bin/env bash
# D-2 summer runs (05.06.-31.08.2026, n = 88) of the live models, for the error anatomy
# (scripts/analysis/d2_error_anatomy.py). Diagnostic only: no model choice is made on these runs.
#   1. point NN with dwind (live point config)      -> results/nn_backtest/D-2/point/summer/P4
#   2. quantile NN with dwind (live quantile config) -> results/nn_backtest/D-2/summer/Q3
#   3. LEAR D-2 (EXAA + gas + dwind, windows 56/112/364) -> results/cutoff_backtest/D-2/summer
# Configs are the frozen round-2 configs (scripts/analysis/nn_d2_round2.py BASE_CFG + dwind).
# Runtime estimate: NN a few minutes each; LEAR 364 ~6 CPU-min per day -> ~9 CPU-h, ~1-1.5 h with 8 jobs.
#
# Usage (repository root, on the Mac):
#   git pull && python -m pipeline.features.exaa --cutoff D-2 && bash scripts/analysis/run_d2_summer.sh 8
# Afterwards: python scripts/analysis/d2_error_anatomy.py, then commit results/ and reports/d2_error_anatomy and push.
set -euo pipefail
JOBS="${1:-8}"
DAYS="2026-06-05:2026-08-31"

python -m pipeline.nn.backtest --cutoff D-2 --days "$DAYS" --jobs "$JOBS" --seeds 5 --out-tag point/summer/P4 \
  --config '{"target": "level", "weight_decay": 0.001, "loss": "mse", "bias_shift": true, "dropout": 0.1, "dwind": true}'

python -m pipeline.nn.backtest --cutoff D-2 --days "$DAYS" --jobs "$JOBS" --seeds 5 --out-tag summer/Q3 \
  --config '{"target": "level", "holdout": "last", "half_life": null, "weight_decay": 0.001, "conformal": true, "trend": true, "gas": "level", "level": "exaa", "dwind": true}'

python -m pipeline.lear.cutoff_backtest --cutoff D-2 --days "$DAYS" --jobs "$JOBS" --members 56,112,364 --out-tag summer

python scripts/analysis/d2_error_anatomy.py
