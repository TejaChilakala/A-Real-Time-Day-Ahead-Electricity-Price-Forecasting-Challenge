<#
Register the daily Task Scheduler entries for the live D-3 run (current user, no admin rights needed).

The VM clock is not in Berlin time; the Berlin times are converted to local time when registering.
Re-run this script after a daylight-saving change in only one of the two zones (March, Oct/Nov).
  night training 02:00 Berlin (-Prefit: fit LEAR + NN, store the models)
  main run 11:30 Berlin (predict with the stored models), retry 11:45 Berlin (skips what is already submitted)
  (decision 04.12.2026: train at night, predict at the cut-off)

Usage:  powershell -ExecutionPolicy Bypass -File scripts\live\register_tasks.ps1 [-Submit]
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
$tasks = @(
    @{Name = "DayAhead $Cutoff train"; H = 2;  M = 0;  Arg = "$base -Prefit"},
    @{Name = "DayAhead $Cutoff main";  H = 11; M = 30; Arg = $base + $(if ($Submit) { " -Submit" } else { "" })},
    @{Name = "DayAhead $Cutoff retry"; H = 11; M = 45; Arg = $base + $(if ($Submit) { " -Submit" } else { "" })}
)
foreach ($t in $tasks) {
    $at = Local-At $t.H $t.M
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $t.Arg -WorkingDirectory $Repo
    $trigger = New-ScheduledTaskTrigger -Daily -At $at
    Register-ScheduledTask -TaskName $t.Name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Host "$($t.Name): daily at $($at.ToString('HH:mm')) local = $($t.H):$('{0:D2}' -f $t.M) Berlin, args: $($t.Arg)"
}
