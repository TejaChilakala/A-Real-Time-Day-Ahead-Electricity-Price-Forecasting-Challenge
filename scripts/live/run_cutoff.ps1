<#
Live run of one cut-off on the Windows VM (Task Scheduler entry point, decided 04.12.2026).

  1. commit VM outputs left over from an earlier run, then git pull --rebase from main
  2. health check: leakage/feature/NN tests; if they fail, the code folders (pipeline, scripts) of the
     last version that ran live (local tag live-ok) are used for this run and the failure is logged
  3. forecast: pipeline.operational.live_cutoff (LEAR/SQRA, NN, ensemble; point + quantiles);
     with -Submit each model goes to its own Arena account (keys in .env / user environment)
  4. tag live-ok on success; commit results/live and data/training only, push to main (3 attempts)
-Retry (retry task, decision Teja 05.12.2026): runs only if the main run failed. It waits while the main run of
  this cut-off is still active (lock file), then asks live_cutoff --check-done; if every submission marker for
  the target exists it exits at once (no git, no log, no mail), otherwise it does a full run (which submits only
  the missing model/kind pairs, never after the cut-off). The retry passes --final-attempt: only then is the D-2
  NN fallback without EXAA submitted; a main run with missing EXAA submits nothing and leaves it to the retry.

Usage (from the repository root):
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-3            # probe, no submission
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-3 -Submit    # live
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-3 -Prefit    # night: fit models
  powershell -ExecutionPolicy Bypass -File scripts\live\run_cutoff.ps1 -Cutoff D-3 -Submit -Retry  # retry task
Log: results\live\vm_logs\<cutoff>_<Berlin time>.log (committed with the outputs)
#>
param(
    [string]$Cutoff = "D-3",
    [int]$Jobs = 2,  # the VM is shared: at most 2 of its 4 cores (each process runs single-threaded BLAS/torch)
    [switch]$Submit,
    [switch]$Prefit,  # night run: fit and store the models only (no forecast, no submission)
    [switch]$Retry,   # retry task: run only if the main run did not submit everything
    [switch]$NoGit
)
$ErrorActionPreference = "Continue"
$Repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Repo
$Py = Join-Path $Repo ".venv\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"
$Berlin = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), "W. Europe Standard Time")
$Stamp = $Berlin.ToString("yyyy-MM-dd_HHmm")

# 0. one run at a time: the retry task must not start while the main run is still busy (git, submission markers)
$Lock = Join-Path $env:TEMP "dayahead_$Cutoff.lock"
# cut-off hour (Berlin): 12 for D-3/D-2, 7/8/9 for D-1_07/08/09
$CutHour = if ($Cutoff -match '^D-1_(\d{2})$') { [int]$Matches[1] } else { 12 }
if ($Retry) {
    # wait for a still active main run (at most until the cut-off), then skip if it submitted everything
    while ((Test-Path $Lock) -and ([TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), "W. Europe Standard Time").Hour -lt $CutHour)) {
        $other = Get-Content $Lock -ErrorAction SilentlyContinue
        if (-not ($other -and (Get-Process -Id ([int]$other) -ErrorAction SilentlyContinue))) { break }
        Start-Sleep -Seconds 20
    }
    & $Py -m pipeline.operational.live_cutoff --cutoff $Cutoff --check-done
    if ($LASTEXITCODE -eq 0) {
        Write-Host "retry: main run of $Cutoff already submitted everything; nothing to do"
        exit 0
    }
    Write-Host "retry: main run of $Cutoff incomplete; starting a full run"
}
if (Test-Path $Lock) {
    $other = Get-Content $Lock -ErrorAction SilentlyContinue
    if ($other -and (Get-Process -Id ([int]$other) -ErrorAction SilentlyContinue)) {
        Write-Host "another $Cutoff run (PID $other) is still active; exiting"
        exit 0
    }
}
Set-Content -Path $Lock -Value $PID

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
New-Item -ItemType Directory -Force -Path "results\live\vm_logs" | Out-Null
$Log = "results\live\vm_logs\${Cutoff}_$Stamp$(if ($Prefit) { '_prefit' }).log"
Start-Transcript -Path $Log -Append | Out-Null
Write-Host "Berlin time $($Berlin.ToString('yyyy-MM-dd HH:mm')), cutoff $Cutoff, submit=$Submit, prefit=$Prefit, jobs=$Jobs"
$GitNotes | Where-Object { $_ -and $_.Trim() } | ForEach-Object { Write-Host $_.Trim() }
$Head = (git rev-parse --short HEAD)
Write-Host "code version $Head"

# 2. health check
& $Py -m pytest -q -p no:warnings tests/test_cutoff_backtest_leakage.py tests/test_gas_features.py tests/test_nn_mlp.py tests/test_features_ifs.py tests/test_features_icon_d1.py
$Healthy = ($LASTEXITCODE -eq 0)
$Fallback = $false
if (-not $Healthy) {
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
if ($Retry -and -not $Prefit) { $PyArgs += "--final-attempt" }  # D-2: EXAA fallback only in the retry (07.12.2026)
& $Py @PyArgs
$RunCode = $LASTEXITCODE
Write-Host "live_cutoff exit code $RunCode"

if ($Fallback) { git checkout HEAD -- pipeline scripts }   # back to the pulled code
if ($RunCode -eq 0 -and $Healthy) { git tag -f live-ok HEAD | Out-Null }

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

# 5. e-mail summary and ntfy push (settings in .env; a failure here never affects the run)
$NotifyArgs = @("scripts\live\notify.py", "--cutoff", $Cutoff, "--exit-code", $RunCode, "--log", $Log,
                "--code", $Head, "--pushed", "$Pushed")
if ($Prefit) { $NotifyArgs += "--prefit" }
if (-not $Healthy) { $NotifyArgs += "--tests-failed" }
& $Py @NotifyArgs
Remove-Item $Lock -ErrorAction SilentlyContinue
exit $RunCode
