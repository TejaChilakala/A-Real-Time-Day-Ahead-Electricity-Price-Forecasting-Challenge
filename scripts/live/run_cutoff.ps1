<#
Live run of one cut-off on the Windows VM (Task Scheduler entry point, decided 04.12.2026).

  1. commit VM outputs left over from an earlier run, then git pull --rebase from main
  2. health check: leakage/feature/NN/fallback tests; if they fail, the code folders (pipeline, scripts) of the
     last version that ran live (local tag live-ok) are used for this run and the failure is logged
  3. forecast: pipeline.operational.live_cutoff (LEAR/SQRA, NN, ensemble; point + quantiles);
     with -Submit each model goes to its own Arena account (keys in .env / user environment)
  4. tag live-ok on success; commit results/live and data/training only, push to main (3 attempts)
  5. mail and ntfy push (scripts/live/notify.py), after every run

Global lock (decision Teja 09.12.2026): one run at a time on the VM (at most 2 of its 4 cores), whatever the
cut-off. A run waits for the lock: a night training until 05:50 (schedule.PREFIT_LATEST; later it is skipped), a
main run until 1 min before its retry, a retry until 3 min before the cut-off. A main run that never gets the lock
exits (the retry follows). A retry of a D-1 cut-off that gets no lock, or gets it later than 6 min before the
cut-off, switches to -FallbackOnly (rule R0); a D-2/D-3 retry (no predecessor) then runs in full without the lock.
Times come from pipeline/operational/schedule.py. The lock file holds PID, start time of the process and cut-off;
it is removed as stale only if that process is gone (or the file is empty and older than 1 min).
-Retry (retry task, decision Teja 05.12.2026): after getting the lock it asks live_cutoff --check-done; if every
  submission marker for the target exists it exits at once (no git, no log, no mail), otherwise it does a full run
  with --final-attempt (missing inputs: the predecessor payloads, rule R0, are submitted).
-FallbackOnly: rule R0 only (live_cutoff --fallback-only): no lock, no git, no health check, a few seconds; its
  outputs are committed by the next regular run.
-Prepare / -Finalize (phase 2, D-1_10): 09:05 preparation (full fetch, tables, SQRA history, fit only a missing or
  outdated night model); 09:53 final run without git pull and health check (code of the preparation), fetches only
  MaxBex, forecasts and submits.
-Cutoff with a comma-separated list (night chain "D-1_07,D-1_08,..."): the cut-offs run one after the other, each
  as its own run of this script (own lock, log, commit and mail).

Usage (from the repository root):
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-3            # probe, no submission
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-3 -Submit    # live
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-3 -Prefit    # night: fit models
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-3 -Submit -Retry  # retry task
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-1_07,D-1_08 -Prefit  # chain
Log: results\live\vm_logs\<cutoff>_<Berlin time>.log (committed with the outputs)
#>
param(
    [string]$Cutoff = "D-3",
    [int]$Jobs = 2,  # the VM is shared: at most 2 of its 4 cores (each process runs single-threaded BLAS/torch)
    [switch]$Submit,
    [switch]$Prefit,  # night run: fit and store the models only (no forecast, no submission)
    [switch]$Prepare, # preparation run before a -Finalize main run (phase 2, D-1_10 at 09:05)
    [switch]$Finalize,  # final run after -Prepare: no git pull, no health check, fetch only MaxBex
    [switch]$Retry,   # retry task: run only if the main run did not submit everything
    [switch]$FallbackOnly,  # rule R0 only: resubmit the predecessor payloads (no lock, no git)
    [switch]$NoGit
)
$ErrorActionPreference = "Continue"
$Repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Repo
$Py = Join-Path $Repo ".venv\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"
function Berlin-Now { [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), "W. Europe Standard Time") }

# chain (night training): one run per cut-off, one after the other; exit code = first non-zero code of a child
if ($Cutoff.Contains(",")) {
    $codes = @()
    foreach ($c in ($Cutoff.Split(",") | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
        $a = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $PSCommandPath, "-Cutoff", $c, "-Jobs", $Jobs)
        if ($Prefit) { $a += "-Prefit" }
        if ($Submit) { $a += "-Submit" }
        if ($NoGit) { $a += "-NoGit" }
        & powershell.exe @a
        $codes += $LASTEXITCODE
        Write-Host "chain: $c exit code $LASTEXITCODE"
    }
    $bad = @($codes | Where-Object { $_ -ne 0 })
    if ($bad.Count -gt 0) { exit ([int]$bad[0]) } else { exit 0 }
}

$Training = $Prefit -or $Prepare
$Berlin = Berlin-Now
$Stamp = $Berlin.ToString("yyyy-MM-dd_HHmm")
function Sched([string]$Field) {
    # Berlin time today of a schedule field (pipeline/operational/schedule.py); $null if the field is empty
    $t = (& $Py -m pipeline.operational.schedule --cutoff $Cutoff --field $Field 2>$null | Select-Object -Last 1)
    if (-not $t -or $t.Trim() -notmatch "^\d{2}:\d{2}$") { return $null }
    $hm = $t.Trim().Split(":")
    return (Berlin-Now).Date.AddHours([int]$hm[0]).AddMinutes([int]$hm[1])
}
$HasChain = [bool]((& $Py -m pipeline.operational.schedule --cutoff $Cutoff --field chain 2>$null | Select-Object -Last 1))

function Send-Notify([int]$Code, [string]$LogFile, [string]$Head, $Pushed, [string]$Note = "") {
    # never pass an empty argument: Windows PowerShell 5.1 drops it and argparse then fails (review 09.12.2026)
    $p = if ($null -eq $Pushed) { "none" } else { "$Pushed" }
    $n = @("scripts\live\notify.py", "--cutoff", $Cutoff, "--exit-code", $Code, "--code", $(if ($Head) { $Head } else { "-" }),
           "--pushed", $p, "--waited", $script:Waited)
    if ($LogFile) { $n += @("--log", $LogFile) }
    if ($Prefit) { $n += "--prefit" }
    if ($Prepare) { $n += "--prepare" }
    if ($Retry) { $n += "--retry" }        # last attempt: fewer payloads than expected is red (Teja 10.12.2026)
    if ($FallbackOnly) { $n += "--r0" }   # rule R0: its own run_log_r0.json
    if ($script:Healthy -eq $false) { $n += "--tests-failed" }
    if ($Note) { $n += @("--note", $Note) }
    & $Py @n
}

# 0. global lock: one run at a time on the VM (09.12.2026); -FallbackOnly runs without it (upload only)
$Lock = Join-Path $env:TEMP "dayahead_global.lock"
$script:HaveLock = $false
$script:Waited = 0
$script:Healthy = $null
$script:MyId = "$PID $((Get-Process -Id $PID).StartTime.Ticks) $Cutoff"
function Try-Lock {
    try {
        $fs = [System.IO.File]::Open($Lock, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write,
                                     [System.IO.FileShare]::None)
        $b = [System.Text.Encoding]::ASCII.GetBytes($script:MyId)
        $fs.Write($b, 0, $b.Length)
        $fs.Close()
        $script:HaveLock = $true
        return $true
    } catch {
        # stale lock: its owner (PID with the same process start time) is gone, or the file is empty and older than
        # 1 min (crash while writing it). A live owner is never removed, however long it runs.
        $txt = Get-Content $Lock -ErrorAction SilentlyContinue | Select-Object -First 1
        $parts = if ($txt) { $txt -split " " } else { @() }
        $owner = 0; $ticks = 0
        if ($parts.Count -ge 1) { [int]::TryParse($parts[0], [ref]$owner) | Out-Null }
        if ($parts.Count -ge 2) { [long]::TryParse($parts[1], [ref]$ticks) | Out-Null }
        $item = Get-Item $Lock -ErrorAction SilentlyContinue
        $age = if ($item) { ((Get-Date) - $item.LastWriteTime).TotalMinutes } else { 0 }
        $proc = if ($owner -gt 0) { Get-Process -Id $owner -ErrorAction SilentlyContinue } else { $null }
        # StartTime of a process in another logon session or with other rights (e.g. an elevated console vs. a task)
        # can be unreadable: then it counts as alive. Removing a live owner's lock let D-1_07 (06:00 task) run in
        # parallel with the D-1_08 training on 09.12.2026 (stale feature cache, interrupted git rebase).
        $st = $null
        if ($proc) { try { $st = $proc.StartTime.Ticks } catch { $st = $null } }
        $alive = $proc -and ($proc.ProcessName -match "powershell|pwsh") -and (($ticks -eq 0) -or ($null -eq $st) -or ($st -eq $ticks))
        if (($owner -gt 0 -and -not $alive) -or ($owner -eq 0 -and $age -gt 1)) {
            # remove exactly the file just judged stale: hold a handle that only allows deletion (no other process can
            # open or replace it meanwhile), re-read it, delete only if unchanged (review 09.12.2026)
            $fs = $null
            try {
                $fs = New-Object System.IO.FileStream($Lock, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read,
                                                      [System.IO.FileShare]::Delete)
                $buf = New-Object byte[] 512
                $n = $fs.Read($buf, 0, 512)
                $now = [System.Text.Encoding]::ASCII.GetString($buf, 0, $n).Trim()
                if ($now -eq "$txt".Trim()) {
                    Write-Host "removing stale lock ($txt, $([math]::Round($age)) min old)"
                    [System.IO.File]::Delete($Lock)
                }
            } catch { } finally { if ($fs) { $fs.Dispose() } }
        }
        return $false
    }
}
function Release-Lock {
    if ($script:HaveLock) {
        $t = Get-Content $Lock -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($t -and $t.Trim() -eq $script:MyId) { Remove-Item $Lock -Force -ErrorAction SilentlyContinue }
        $script:HaveLock = $false
    }
}

$LockNote = ""
if (-not $FallbackOnly) {
    if ($Training) {
        $Limit = if ($Prepare) { Sched "main" } else { Sched "prefit_latest" }
        if ($Prepare -and $Limit) { $Limit = $Limit.AddMinutes(-1) }
    }
    elseif ($Retry) { $Limit = Sched "deadline"; if ($Limit) { $Limit = $Limit.AddMinutes(-3) } }
    else { $Limit = Sched "retry"; if ($Limit) { $Limit = $Limit.AddMinutes(-1) } }
    if (-not $Limit) { $Limit = (Berlin-Now).AddMinutes(60) }  # cut-off without a schedule entry (manual run)
    $TimedOut = $false
    while ($true) {
        if ((Berlin-Now) -ge $Limit) { $TimedOut = $true; break }   # checked first: a late night run never starts
        if (Try-Lock) { break }
        Start-Sleep -Seconds 10
        $script:Waited += 10
    }
    if ($TimedOut) {
        $owner = Get-Content $Lock -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($Retry -and -not $Training -and $HasChain) {
            Write-Host "lock busy ($owner) until $($Limit.ToString('HH:mm')); retry switches to -FallbackOnly (R0)"
            $FallbackOnly = $true
            $LockNote = "Sperre belegt ($owner), Wiederholung als Rueckfall R0"
        } elseif ($Retry -and -not $Training) {
            Write-Host "lock busy ($owner); $Cutoff has no predecessor for R0: full retry without the lock"
            $LockNote = "Sperre belegt ($owner), Wiederholung ohne Sperre"
        } else {
            $what = if ($Training) { "training" } else { "main run" }
            Write-Host "lock busy ($owner) or too late (limit $($Limit.ToString('HH:mm'))); $what skipped"
            Send-Notify 3 "" "-" $null "Sperre belegt ($owner) oder zu spaet (Grenze $($Limit.ToString('HH:mm'))); Lauf uebersprungen"
            exit 3
        }
    }
}
if ($Retry) {
    & $Py -m pipeline.operational.live_cutoff --cutoff $Cutoff --check-done
    if ($LASTEXITCODE -eq 0) {
        Write-Host "retry: main run of $Cutoff already submitted everything; nothing to do"
        Release-Lock
        exit 0
    }
    # a full run takes 4-6 min: a chained retry that got the lock too late runs R0 only (review 09.12.2026)
    $late = Sched "late_retry"
    if (-not $FallbackOnly -and $late -and (Berlin-Now) -ge $late) {
        Write-Host "lock obtained at $((Berlin-Now).ToString('HH:mm')), later than $($late.ToString('HH:mm')); retry runs as -FallbackOnly (R0)"
        Release-Lock
        $FallbackOnly = $true
        $LockNote = "Sperre erst $((Berlin-Now).ToString('HH:mm')) erhalten, Wiederholung als Rueckfall R0"
    }
    Write-Host "retry: main run of $Cutoff incomplete; starting a $(if ($FallbackOnly) { 'fallback-only' } else { 'full' }) run"
}

New-Item -ItemType Directory -Force -Path "results\live\vm_logs" | Out-Null
$Suffix = "$(if ($Prefit) { '_prefit' })$(if ($Prepare) { '_prep' })$(if ($FallbackOnly) { '_r0' })"
$Log = "results\live\vm_logs\${Cutoff}_$Stamp$Suffix.log"

if ($FallbackOnly) {
    # rule R0 only: no git, no health check (outputs are committed by the next regular run)
    Start-Transcript -Path $Log -Append | Out-Null
    $Head = (git rev-parse --short HEAD)
    Write-Host "Berlin time $((Berlin-Now).ToString('yyyy-MM-dd HH:mm')), cutoff $Cutoff, fallback-only, submit=$Submit, code $Head, waited $($script:Waited) s"
    $PyArgs = @("-m", "pipeline.operational.live_cutoff", "--cutoff", $Cutoff, "--fallback-only")
    if ($Submit) { $PyArgs += "--submit" }
    & $Py @PyArgs
    $RunCode = $LASTEXITCODE
    Write-Host "live_cutoff exit code $RunCode"
    Stop-Transcript | Out-Null
    Send-Notify $RunCode $Log $Head $null $LockNote
    exit $RunCode
}

function Commit-Outputs([string]$Message) {
    git add -- results/live data/training 2>$null
    git diff --cached --quiet
    if ($LASTEXITCODE -ne 0) { git commit -q -m $Message }
}

# 1. update code (before the transcript starts: the open log file would otherwise be a dirty, tracked file
#    and block git pull --rebase; fixed 04.12.2026). Git messages are buffered and written to the log below.
#    -Finalize keeps the code of its preparation run (no pull, no health check: the 5 minutes to the cut-off).
$GitNotes = @()
if (-not $NoGit -and -not $Finalize) {
    Commit-Outputs "VM: outputs of an earlier run"
    $GitNotes += (git pull --rebase --autostash -q origin main 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0) {
        $GitNotes += "WARNING: git pull failed; running with the current code"
        git rebase --abort 2>$null
    }
}
Start-Transcript -Path $Log -Append | Out-Null
Write-Host "Berlin time $((Berlin-Now).ToString('yyyy-MM-dd HH:mm')), cutoff $Cutoff, submit=$Submit, prefit=$Prefit, prepare=$Prepare, finalize=$Finalize, jobs=$Jobs, waited for the lock $($script:Waited) s"
if ($LockNote) { Write-Host $LockNote }
$GitNotes | Where-Object { $_ -and $_.Trim() } | ForEach-Object { Write-Host $_.Trim() }
$Head = (git rev-parse --short HEAD)
Write-Host "code version $Head"

# 2. health check (not in the -Finalize run, see above)
$Fallback = $false
if (-not $Finalize) {
    & $Py -m pytest -q -p no:warnings tests/test_cutoff_backtest_leakage.py tests/test_gas_features.py tests/test_nn_mlp.py tests/test_features_ifs.py tests/test_features_icon_d1.py tests/test_live_fallbacks.py
    $script:Healthy = ($LASTEXITCODE -eq 0)
    if (-not $script:Healthy) {
        git rev-parse -q --verify live-ok 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "WARNING: tests failed on $Head; using pipeline/ and scripts/ of tag live-ok"
            git checkout live-ok -- pipeline scripts
            $Fallback = $true
        } else {
            Write-Host "WARNING: tests failed and no live-ok tag exists; running $Head anyway"
        }
    }
}

# 3. forecast (and submission)
$PyArgs = @("-m", "pipeline.operational.live_cutoff", "--cutoff", $Cutoff, "--jobs", $Jobs)
if ($Prefit) { $PyArgs += "--prefit" } elseif ($Prepare) { $PyArgs += "--prepare" } elseif ($Submit) { $PyArgs += "--submit" }
if ($Finalize) { $PyArgs += "--finalize" }
if ($Retry -and -not $Training) { $PyArgs += "--final-attempt" }  # last chance: fallbacks R0 / EXAA (07./09.12.2026)
& $Py @PyArgs
$RunCode = $LASTEXITCODE
Write-Host "live_cutoff exit code $RunCode"

if ($Fallback) { git checkout HEAD -- pipeline scripts }   # back to the pulled code
# the tag is shared by all worktrees of the repository: a -NoGit probe in a worktree must never move it (09.12.2026)
if ($RunCode -eq 0 -and $script:Healthy -and -not $NoGit) { git tag -f live-ok HEAD | Out-Null }

# 4. publish outputs
Stop-Transcript | Out-Null
if (-not $NoGit) {
    Commit-Outputs "VM live $Cutoff $Stamp$(if ($Prefit) { ' prefit' })$(if ($Prepare) { ' prepare' }) (code $Head, exit $RunCode)"
    $Pushed = $false
    for ($i = 1; $i -le 3; $i++) {
        git pull --rebase --autostash -q origin main
        git push -q origin HEAD:main
        if ($LASTEXITCODE -eq 0) { $Pushed = $true; break }
        Start-Sleep -Seconds (15 * $i)
    }
} else { $Pushed = $null }
Release-Lock

# 5. e-mail summary and ntfy push (settings in .env; a failure here never affects the run)
Send-Notify $RunCode $Log $Head $Pushed $LockNote
exit $RunCode
