#!/usr/bin/env bash
# D-1 backtests (decisions 06.12.2026): NN quantile + point for D-1_07/08/09 on the test period 01.09.-30.11.2026,
# configs = D-2 live without EXAA (E3), then LEAR/SQRA (3 windows, DEFAULT_DAYS for the SQRA lead-in).
# Usage: bash scripts/analysis/run_d1_backtests.sh [nn|lear|all] [cutoffs...]
set -euo pipefail
cd "$(dirname "$0")/../.."
what=${1:-all}; shift || true
cutoffs=${*:-D-1_07 D-1_08 D-1_09}
Q='{"target":"level","holdout":"last","weight_decay":0.001,"conformal":true,"trend":true,"gas":"level","dwind":true}'
P='{"target":"level","weight_decay":0.001,"loss":"mse","bias_shift":true,"dropout":0.1,"dwind":true,"gas":"level"}'
if [[ $what == nn || $what == all ]]; then
  for c in $cutoffs; do
    python -m pipeline.nn.backtest --cutoff "$c" --days 2026-09-01:2026-11-30 --jobs 4 --seeds 5 --config "$P" --out-tag point/final
    python -m pipeline.nn.backtest --cutoff "$c" --days 2026-09-01:2026-11-30 --jobs 4 --seeds 5 --config "$Q" --out-tag final
  done
fi
if [[ $what == lear || $what == all ]]; then
  for c in $cutoffs; do
    python -m pipeline.lear.cutoff_backtest --cutoff "$c" --jobs 4
  done
fi
