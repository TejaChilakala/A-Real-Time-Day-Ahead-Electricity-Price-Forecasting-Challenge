<#
Register the daily Task Scheduler entries for the live runs (current user, no admin rights needed).

All times come from pipeline/operational/schedule.py (Berlin time; decisions Teja 09.12.2026), so the VM tasks, the
retry logic in live_cutoff.py and the monitor app use the same plan:
  night   D-3 02:00, D-2 02:30, D-1 chain 03:00 (07 -> 08 -> 09 -> 11 -> 12, one after the other, -Prefit)
  day     D-1_07 06:00/06:15, D-1_08 07:05/07:20, D-1_09 08:15/08:30, D-1_10 09:53/09:58 (phase 1: -FallbackOnly,
          resubmits the D-1_09 forecast), D-1_11 10:30/10:45, then the main runs D-3 11:00, D-2 11:10, D-1_12 11:20
          and the retries D-1_12 11:30, D-2 11:40, D-3 11:50
The VM clock is not in Berlin time; the Berlin times are converted to local time when registering. Re-run this
script after a daylight-saving change in only one of the two zones (March, Oct/Nov) and after every schedule change.
One run at a time: the global lock in run_cutoff.ps1 queues overlapping runs.

Usage:  powershell -ExecutionPolicy Bypass -File scripts\live\register_tasks.ps1 [-Submit] [-Cutoff all|D-1_12|...]
Phase 2 (schedule.PHASE2 = True) adds "DayAhead D-1_10 prepare" (09:05, -Prepare) and makes the 09:53 run -Finalize.
  -Submit   main runs and retries submit to the Energy Arena (night training and preparation never submit)
  -Cutoff   only the tasks of one cut-off (default all; "all" also removes the tasks the plan of 09.12. replaced)
#>
param([switch]$Submit, [string]$Cutoff = "all")
$Repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Repo
$Py = Join-Path $Repo ".venv\Scripts\python.exe"
$Script = Join-Path $Repo "scripts\live\run_cutoff.ps1"
$Berlin = [TimeZoneInfo]::FindSystemTimeZoneById("W. Europe Standard Time")
function Local-At([int]$h, [int]$m) {
    $today = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), "W. Europe Standard Time").Date
    $b = [DateTime]::SpecifyKind($today.AddHours($h).AddMinutes($m), "Unspecified")
    return [TimeZoneInfo]::ConvertTime($b, $Berlin, [TimeZoneInfo]::Local)
}
$lines = & $Py -m pipeline.operational.schedule --tasks
if ($LASTEXITCODE -ne 0 -or -not $lines) { Write-Host "could not read the schedule (pipeline.operational.schedule)"; exit 1 }
$n = 0
foreach ($line in $lines) {
    $name, $h, $m, $runArgs = $line.Split("|")
    $cuts = ([regex]::Match($runArgs, "-Cutoff (\S+)").Groups[1].Value).Split(",")
    if ($Cutoff -ne "all" -and -not ($cuts -contains $Cutoff)) { continue }
    $arg = "-NoProfile -ExecutionPolicy Bypass -File `"$Script`" $runArgs"
    if ($Submit -and $runArgs -notmatch "-Prefit|-Prepare") { $arg += " -Submit" }
    # task time limits cover the lock wait plus the run: night chain (up to 6 trainings of ~17 min) 480 min, single
    # night trainings 300 min (they stop waiting at 05:50 anyway), all other runs 80 min (review 09.12.2026)
    $limit = if ($runArgs -match "-Prefit") { if ($cuts.Count -gt 1) { 480 } else { 300 } } else { 80 }
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes $limit) -MultipleInstances IgnoreNew
    $at = Local-At ([int]$h) ([int]$m)
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arg -WorkingDirectory $Repo
    $trigger = New-ScheduledTaskTrigger -Daily -At $at
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Host "$($name): daily at $($at.ToString('HH:mm')) local = $([int]$h):$('{0:D2}' -f [int]$m) Berlin, args: $arg"
    $n++
}
if ($Cutoff -eq "all") {
    foreach ($old in (& $Py -m pipeline.operational.schedule --obsolete)) {
        if (Get-ScheduledTask -TaskName $old -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $old -Confirm:$false
            Write-Host "removed obsolete task $old"
        }
    }
}
Write-Host "$n tasks registered"
