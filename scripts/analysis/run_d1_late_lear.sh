#!/usr/bin/env bash
# LEAR/SQRA for D-1_10/11/12 (08.12.2026), one window per call so that every finished window is kept (and pushed)
# even if the machine restarts; skips windows already on disk; SQRA from the 3 saved windows once all exist.
# Usage: bash scripts/analysis/run_d1_late_lear.sh [cutoffs...]   env: DAYS (default 2026-09-01:2026-12-02), JOBS
set -uo pipefail
cd "$(dirname "$0")/../.."
days=${DAYS:-2026-09-01:2026-12-02}
for c in ${*:-D-1_10 D-1_11 D-1_12}; do
  for w in 56 112 364; do
    [[ -f results/cutoff_backtest/$c/lear_d$w.csv ]] && continue
    python -m pipeline.lear.cutoff_backtest --cutoff "$c" --jobs "${JOBS:-4}" --days "$days" --members "$w" || exit 1
    if [[ -n "${COMMIT:-}" ]]; then
      git add "results/cutoff_backtest/$c" && git commit -q -m "LEAR $c window $w (01.09.-02.12.2026)" && \
        git push -q origin HEAD 2>&1 | tail -1
    fi
  done
  # SQRA from the 3 saved (already clipped) windows, as cutoff_backtest.main does after a full run
  [[ -f results/cutoff_backtest/$c/sqra.csv ]] || python - "$c" <<'PY'
import sys, json, pandas as pd
from pipeline.lear import cutoff_backtest as cb
from pipeline.features import build as fb
c = sys.argv[1]; out = cb.OUT / c
m = [pd.read_csv(out / f"lear_d{w}.csv", parse_dates=["delivery_date"]).set_index(["delivery_date", "mtu"])
     for w in cb.MEMBERS]
days = pd.DatetimeIndex(sorted(m[0].index.get_level_values(0).unique())).tz_localize(cb.TZ)
q = cb.run_sqra(m, days, fb.CUTOFFS[c].lead_days)
q.to_csv(out / "sqra.csv")
meta = json.loads((out / "meta.json").read_text()); meta["sqra_days"] = int(q.index.get_level_values(0).nunique())
(out / "meta.json").write_text(json.dumps(meta, indent=1, default=str)); print(c, "SQRA days", meta["sqra_days"])
PY
  if [[ -n "${COMMIT:-}" ]]; then
    git add "results/cutoff_backtest/$c" && git commit -q -m "LEAR/SQRA $c complete" && git push -q origin HEAD 2>&1 | tail -1
  fi
done
