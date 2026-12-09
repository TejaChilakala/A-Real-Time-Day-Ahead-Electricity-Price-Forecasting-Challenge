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
cut-off. A run waits for the lock: the night training up to 4 h, a main run until 1 min before its retry, a retry
until 3 min before the cut-off. A main run that never gets the lock exits (the retry follows); a retry that never
gets it switches to -FallbackOnly. Times come from pipeline/operational/schedule.py.
-Retry (retry task, decision Teja 05.12.2026): after getting the lock it asks live_cutoff --check-done; if every
  submission marker for the target exists it exits at once (no git, no log, no mail), otherwise it does a full run
  with --final-attempt (missing inputs: the predecessor payloads, rule R0, are submitted).
-FallbackOnly: rule R0 only (live_cutoff --fallback-only): no lock, no git, no health check, a few seconds; its
  outputs are committed by the next regular run. Used by the D-1_10 track in phase 1 and by a retry without lock.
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

# chain (night training): one run per cut-off, one after the other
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
    exit ([int](($codes | Measure-Object -Maximum).Maximum))
}

$Berlin = Berlin-Now
$Stamp = $Berlin.ToString("yyyy-MM-dd_HHmm")
function Sched([string]$Field) {
    # Berlin time today of the cut-off's main run / retry / deadline (pipeline/operational/schedule.py)
    $t = (& $Py -m pipeline.operational.schedule --cutoff $Cutoff --field $Field 2>$null | Select-Object -Last 1)
    if (-not $t) { return $null }
    $hm = $t.Trim().Split(":")
    return (Berlin-Now).Date.AddHours([int]$hm[0]).AddMinutes([int]$hm[1])
}

function Send-Notify([int]$Code, [string]$LogFile, [string]$Head, $Pushed, [string]$Note = "") {
    $n = @("scripts\live\notify.py", "--cutoff", $Cutoff, "--exit-code", $Code, "--log", $LogFile,
           "--code", $Head, "--pushed", "$Pushed", "--waited", $script:Waited)
    if ($Prefit) { $n += "--prefit" }
    if ($script:Healthy -eq $false) { $n += "--tests-failed" }
    if ($Note) { $n += @("--note", $Note) }
    & $Py @n
}

# 0. global lock: one run at a time on the VM (09.12.2026); -FallbackOnly runs without it (upload only)
$Lock = Join-Path $env:TEMP "dayahead_global.lock"
$script:HaveLock = $false
$script:Waited = 0
$script:Healthy = $null
function Try-Lock {
    try {
        $fs = [System.IO.File]::Open($Lock, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write,
                                     [System.IO.FileShare]::None)
        $b = [System.Text.Encoding]::ASCII.GetBytes("$PID $Cutoff")
        $fs.Write($b, 0, $b.Length)
        $fs.Close()
        $script:HaveLock = $true
        return $true
    } catch {
        # stale lock: owner is no running PowerShell process (crash, task killed), an empty file older than 1 min
        # (crash while writing it), or older than 120 min (longer than any run; protects against PID reuse)
        $txt = Get-Content $Lock -ErrorAction SilentlyContinue | Select-Object -First 1
        $owner = 0
        if ($txt) { [int]::TryParse(($txt -split " ")[0], [ref]$owner) | Out-Null }
        $item = Get-Item $Lock -ErrorAction SilentlyContinue
        $age = if ($item) { ((Get-Date) - $item.LastWriteTime).TotalMinutes } else { 0 }
        $proc = if ($owner -gt 0) { Get-Process -Id $owner -ErrorAction SilentlyContinue } else { $null }
        $alive = $proc -and ($proc.ProcessName -match "powershell|pwsh")
        if (($owner -gt 0 -and -not $alive) -or ($owner -eq 0 -and $age -gt 1) -or $age -gt 120) {
            Write-Host "removing stale lock ($txt, $([math]::Round($age)) min old)"
            Remove-Item $Lock -Force -ErrorAction SilentlyContinue
        }
        return $false
    }
}
function Release-Lock { if ($script:HaveLock) { Remove-Item $Lock -Force -ErrorAction SilentlyContinue; $script:HaveLock = $false } }

if (-not $FallbackOnly) {
    if ($Prefit) { $Limit = (Berlin-Now).AddMinutes(240) }
    elseif ($Retry) { $Limit = (Sched "deadline").AddMinutes(-3) }
    else { $Limit = (Sched "retry").AddMinutes(-1) }
    if (-not $Limit) { $Limit = (Berlin-Now).AddMinutes(60) }  # cut-off without a schedule entry (manual run)
    $TimedOut = $false
    while (-not (Try-Lock)) {
        if ((Berlin-Now) -ge $Limit) { $TimedOut = $true; break }
        Start-Sleep -Seconds 10
        $script:Waited += 10
    }
    if ($TimedOut) {
        $owner = Get-Content $Lock -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($Retry -and -not $Prefit) {
            Write-Host "lock busy ($owner) until $($Limit.ToString('HH:mm')); retry switches to -FallbackOnly (R0)"
            $FallbackOnly = $true
            $LockNote = "Sperre belegt ($owner), Wiederholung als Rückfall R0"
        } else {
            $msg = "lock busy ($owner) until $($Limit.ToString('HH:mm')); $(if ($Prefit) { 'training' } else { 'main run' }) skipped"
            Write-Host $msg
            Send-Notify 3 "" "-" $null "Sperre belegt ($owner) bis $($Limit.ToString('HH:mm')); Lauf übersprungen"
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
    Write-Host "retry: main run of $Cutoff incomplete; starting a $(if ($FallbackOnly) { 'fallback-only' } else { 'full' }) run"
}

New-Item -ItemType Directory -Force -Path "results\live\vm_logs" | Out-Null
$Log = "results\live\vm_logs\${Cutoff}_$Stamp$(if ($Prefit) { '_prefit' })$(if ($FallbackOnly) { '_r0' }).log"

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
$GitNotes = @()
if (-not $NoGit) {
    Commit-Outputs "VM: outputs of an earlier run"
    $GitNotes += (git pull --rebase --autostash -q origin main 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0) {
        $GitNotes += "WARNING: git pull failed; running with the current code"
        git rebase --abort 2>$null
    }
}
Start-Transcript -Path $Log -Append | Out-Null
Write-Host "Berlin time $((Berlin-Now).ToString('yyyy-MM-dd HH:mm')), cutoff $Cutoff, submit=$Submit, prefit=$Prefit, jobs=$Jobs, waited for the lock $($script:Waited) s"
$GitNotes | Where-Object { $_ -and $_.Trim() } | ForEach-Object { Write-Host $_.Trim() }
$Head = (git rev-parse --short HEAD)
Write-Host "code version $Head"

# 2. health check
& $Py -m pytest -q -p no:warnings tests/test_cutoff_backtest_leakage.py tests/test_gas_features.py tests/test_nn_mlp.py tests/test_features_ifs.py tests/test_features_icon_d1.py tests/test_live_fallbacks.py
$script:Healthy = ($LASTEXITCODE -eq 0)
$Fallback = $false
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

# 3. forecast (and submission)
$PyArgs = @("-m", "pipeline.operational.live_cutoff", "--cutoff", $Cutoff, "--jobs", $Jobs)
if ($Prefit) { $PyArgs += "--prefit" } elseif ($Submit) { $PyArgs += "--submit" }
if ($Retry -and -not $Prefit) { $PyArgs += "--final-attempt" }  # last chance: fallbacks R0 / EXAA (07./09.12.2026)
& $Py @PyArgs
$RunCode = $LASTEXITCODE
Write-Host "live_cutoff exit code $RunCode"

if ($Fallback) { git checkout HEAD -- pipeline scripts }   # back to the pulled code
if ($RunCode -eq 0 -and $script:Healthy) { git tag -f live-ok HEAD | Out-Null }

# 4. publish outputs
Stop-Transcript | Out-Null
if (-not $NoGit) {
    Commit-Outputs "VM live $Cutoff $Stamp$(if ($Prefit) { ' prefit' }) (code $Head, exit $RunCode)"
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
Send-Notify $RunCode $Log $Head $Pushed
exit $RunCode
