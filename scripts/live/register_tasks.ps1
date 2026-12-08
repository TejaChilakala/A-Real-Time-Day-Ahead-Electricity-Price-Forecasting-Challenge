<#
Register the daily Task Scheduler entries for the live run of one cut-off (current user, no admin rights needed).

The VM clock is not in Berlin time; the Berlin times are converted to local time when registering.
Re-run this script after a daylight-saving change in only one of the two zones (March, Oct/Nov).
  night training 02:00 Berlin (-Prefit: fit LEAR + NN, store the models)
  main run 11:30 Berlin (predict with the stored models), retry 11:45 Berlin (-Retry: only if the main run did not submit everything, decision 05.12.2026)
  (decision 04.12.2026: train at night, predict at the cut-off)
D-2 (04.12.2026): training 02:30, main 11:00, retry 11:15 Berlin, so that D-2 and D-3 never run at the same time
(each uses 2 of the 4 shared cores; the lock file is per cut-off).
D-1 (08.12.2026, Teja: as D-3/D-2, train at night, main run one hour before the cut-off, retry 15 min later):
training 03:00 / 03:30 / 04:00 Berlin (07 / 08 / 09 Uhr), after D-3 and D-2; main 06:00 / 07:00 / 08:20, retry
06:15 / 07:15 / 08:35. Exception 09 Uhr: in winter it uses the ICON-D2 06 UTC run, complete at DWD at 08:05 Berlin
(n = 1, 07.12.); a main run at 08:00 would fall back to the 03 UTC run every day (= the 08 Uhr information) and,
having submitted, skip the retry. 03 UTC is complete at 05:06 (n = 1), well before 06:00.

Usage:  powershell -ExecutionPolicy Bypass -File scripts\live\register_tasks.ps1 [-Cutoff D-2] [-Submit]
#>
param([switch]$Submit, [string]$Cutoff = "D-3")
$Repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$Script = Join-Path $Repo "scripts\live\run_cutoff.ps1"
$Berlin = [TimeZoneInfo]::FindSystemTimeZoneById("W. Europe Standard Time")
function Local-At([int]$h, [int]$m) {
    $today = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), "W. Europe Standard Time").Date
    $b = [DateTime]::SpecifyKind($today.AddHours($h).AddMinutes($m), "Unspecified")
    return [TimeZoneInfo]::ConvertTime($b, $Berlin, [TimeZoneInfo]::Local)
}
$base = "-NoProfile -ExecutionPolicy Bypass -File `"$Script`" -Cutoff $Cutoff"
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 80) -MultipleInstances IgnoreNew
# Berlin times per cut-off: train, main, retry (hour, minute)
$Times = @{
    "D-3" = @(@(2, 0), @(11, 30), @(11, 45));
    "D-2" = @(@(2, 30), @(11, 0), @(11, 15));
    "D-1_07" = @(@(3, 0), @(6, 0), @(6, 15));
    "D-1_08" = @(@(3, 30), @(7, 0), @(7, 15));
    "D-1_09" = @(@(4, 0), @(8, 20), @(8, 35))
}
if (-not $Times.ContainsKey($Cutoff)) { Write-Host "no schedule defined for $Cutoff"; exit 1 }
$T = $Times[$Cutoff]
$tasks = @(
    @{Name = "DayAhead $Cutoff train"; H = $T[0][0]; M = $T[0][1]; Arg = "$base -Prefit"},
    @{Name = "DayAhead $Cutoff main";  H = $T[1][0]; M = $T[1][1]; Arg = $base + $(if ($Submit) { " -Submit" } else { "" })},
    @{Name = "DayAhead $Cutoff retry"; H = $T[2][0]; M = $T[2][1]; Arg = $base + " -Retry" + $(if ($Submit) { " -Submit" } else { "" })}
)
foreach ($t in $tasks) {
    $at = Local-At $t.H $t.M
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $t.Arg -WorkingDirectory $Repo
    $trigger = New-ScheduledTaskTrigger -Daily -At $at
    Register-ScheduledTask -TaskName $t.Name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Host "$($t.Name): daily at $($at.ToString('HH:mm')) local = $($t.H):$('{0:D2}' -f $t.M) Berlin, args: $($t.Arg)"
}
