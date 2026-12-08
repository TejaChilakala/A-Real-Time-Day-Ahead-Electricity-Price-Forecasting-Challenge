#!/usr/bin/env bash
# D-1 wind variants (reports/d1_backtest/wind120_preregistration.md, 07.12.2026): NN point + quantile for
# D-1_0X{a,w,p} on 01.09.-06.12.2026, then LEAR for D-1_08a and D-1_08p (same days).
# Usage: bash scripts/analysis/run_d1_wind_variants.sh [nn|lear|all]
#   env: VARIANTS="a w p" (NN variants), CUTOFFS="D-1_07 D-1_08 D-1_09" (NN), JOBS=4 (NN and LEAR parallel jobs)
#   split 07.12.: cloud VARIANTS=a (then LEAR), Mac: VARIANTS="w p" ... nn
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONWARNINGS="ignore::UserWarning"
what=${1:-all}
DAYS=2026-09-01:2026-12-06
Q='{"target":"level","holdout":"last","weight_decay":0.001,"conformal":true,"trend":true,"gas":"level","dwind":true}'
P='{"target":"level","weight_decay":0.001,"loss":"mse","bias_shift":true,"dropout":0.1,"dwind":true,"gas":"level"}'
if [[ $what == nn || $what == all ]]; then
  for v in ${VARIANTS:-a w p}; do
    for b in ${CUTOFFS:-D-1_07 D-1_08 D-1_09}; do
      python -m pipeline.nn.backtest --cutoff "$b$v" --days $DAYS --jobs "${JOBS:-4}" --seeds 5 --config "$P" --out-tag point/final
      python -m pipeline.nn.backtest --cutoff "$b$v" --days $DAYS --jobs "${JOBS:-4}" --seeds 5 --config "$Q" --out-tag final
    done
  done
  echo NN_DONE
fi
if [[ $what == lear || $what == all ]]; then
  for c in D-1_08a D-1_08p; do
    python -m pipeline.lear.cutoff_backtest --cutoff "$c" --jobs "${JOBS:-4}" --days $DAYS
  done
  echo LEAR_DONE
fi
