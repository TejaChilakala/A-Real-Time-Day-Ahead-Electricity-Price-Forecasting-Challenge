"""Traffic-light status of one VM run, shared by scripts/live/notify.py (mail, push) and webapp/build_data.py (monitor).

Semantics (Teja 10.12.2026):
    ok   green   everything ran normally (routine notes are kept as `infos`, they do not colour the run)
    warn yellow  a warning, but the run did its job (fallback rule, missing night model, failed health check, ...)
    bad  red     failed: non-zero exit code, aborted, no log, or fewer payloads than expected at the last attempt
    skip grey    a retry that found everything already submitted (nothing to do)
Decisions behind the rules (Teja 10.12.2026):
    * a refit because the training rows changed is routine (green); a missing night model is yellow,
    * R0 of a cut-off that has no model of its own by plan (schedule.FALLBACK_ONLY) is green, any other R0 yellow,
    * fewer payloads than expected at the last attempt (retry or R0 run) is red; at the main run yellow
      (the retry can still fill the gap).

Standard library only: webapp/build_data.py loads this file directly, without the pipeline package.
"""

from __future__ import annotations

# flags that are routine: shown as information, the run stays green
INFO_MARKS = ("prefit training rows changed; fit now", "prefit model does not match")
# a planned R0 (cut-off without a live model of its own): the reason live_cutoff.py writes in the R0 flag
PLANNED_R0_MARK = "has no live model yet"


def flag_level(flag: str, planned_r0: bool = False) -> str:
    """'info' or 'warn' for one flag of run_log.json. Red never comes from a flag alone: a failure shows in the
    exit code or in the number of submitted payloads."""
    if any(m in flag for m in INFO_MARKS):
        return "info"
    if flag.startswith("R0:") and (planned_r0 or PLANNED_R0_MARK in flag):
        return "info"
    return "warn"


def classify(*, training: bool, exit_code: int | None, has_log: bool = True, aborted: bool = False,
             flags: list[str] | None = None, submitted: int = 0, skipped: int = 0, expected: int = 6,
             waiting: bool = False, final: bool = False, no_submit: bool = False, planned_r0: bool = False,
             notes: list[str] | None = None) -> dict:
    """Status of one run.

    training   prefit or preparation run (no submission expected)
    exit_code  of live_cutoff (None: not finished; with aborted=True: stopped without an exit code)
    flags      flags of the run's JSON log
    submitted  payloads submitted by this run; skipped: payloads already submitted by an earlier run
    expected   payloads the cut-off should have (6, or 2 when only the NN can run)
    waiting    main run that leaves the submission to the retry on purpose (e.g. EXAA missing at D-2)
    final      last attempt of the day (retry or R0 run): fewer payloads than expected is red
    no_submit  run without --submit (test run)
    notes      warnings from outside the JSON log (health check failed, git pull/push failed, lock note)
    Returns {"level": ok|warn|bad|skip|run, "reasons": [...] (yellow/red causes), "infos": [...]}."""
    flags, notes = list(flags or []), list(notes or [])
    reasons: list[str] = []
    infos = [f for f in flags if flag_level(f, planned_r0) == "info"]
    warns = [f for f in flags if flag_level(f, planned_r0) == "warn"]
    if aborted:
        return {"level": "bad", "reasons": ["Lauf abgebrochen (kein Exit-Code)"] + warns + notes, "infos": infos}
    if exit_code is None:
        return {"level": "run", "reasons": [], "infos": infos}
    if exit_code != 0:
        return {"level": "bad", "reasons": warns + notes + [f"Exit-Code {exit_code}"], "infos": infos}  # cause first
    if not has_log:
        return {"level": "bad", "reasons": ["kein Log des Laufs gefunden"] + notes, "infos": infos}
    if not training:
        done = submitted + skipped
        if no_submit:
            reasons.append("Probelauf ohne Einreichung")
        elif waiting:
            reasons.append("nichts eingereicht, wartet auf die Wiederholung")
        elif submitted == 0 and skipped >= expected:
            return {"level": "skip", "reasons": warns + notes, "infos": infos}
        elif done < expected:
            msg = f"nur {done}/{expected} Payloads eingereicht"
            if final or done == 0:
                return {"level": "bad", "reasons": [msg + (" (letzter Versuch)" if final else "")] + warns + notes,
                        "infos": infos}
            reasons.append(msg + ", Wiederholung folgt")
    reasons += warns + notes
    return {"level": "warn" if reasons else "ok", "reasons": reasons, "infos": infos}
