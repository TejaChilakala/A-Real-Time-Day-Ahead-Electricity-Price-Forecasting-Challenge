<#
Register the daily Task Scheduler entries for the live D-3 run (current user, no admin rights needed).

The VM clock is not in Berlin time; the Berlin times are converted to local time when registering.
Re-run this script after a daylight-saving change in only one of the two zones (March, Oct/Nov).
  main run 10:30 Berlin, retry 11:15 Berlin (the retry skips everything already submitted)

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
$arg = "-NoProfile -ExecutionPolicy Bypass -File `"$Script`" -Cutoff $Cutoff" + $(if ($Submit) { " -Submit" } else { "" })
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arg -WorkingDirectory $Repo
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 80) -MultipleInstances IgnoreNew
foreach ($t in @(@{Name = "DayAhead $Cutoff main"; H = 10; M = 30}, @{Name = "DayAhead $Cutoff retry"; H = 11; M = 15})) {
    $at = Local-At $t.H $t.M
    $trigger = New-ScheduledTaskTrigger -Daily -At $at
    Register-ScheduledTask -TaskName $t.Name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    Write-Host "$($t.Name): daily at $($at.ToString('HH:mm')) local = $($t.H):$('{0:D2}' -f $t.M) Berlin, submit=$Submit"
}
