<#
Register the week-ahead load logger (scripts/data/log_week_load.py) on the VM: every 30 min at :07 and :37
local time, all day (current user, no admin rights). Minutes are the same in Berlin and Pacific time.
The logger only appends to data/training/entsoe/week_load_log/; the next live run commits and pushes it
(run_cutoff.ps1 pulls with --autostash, so a poll writing during the git step cannot block the run).

Usage:  powershell -ExecutionPolicy Bypass -File scripts\live\register_logger.ps1
Remove: Unregister-ScheduledTask -TaskName "DayAhead week-load logger" -Confirm:$false
#>
$Repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$Py = Join-Path $Repo ".venv\Scripts\python.exe"
$action = New-ScheduledTaskAction -Execute $Py -Argument "scripts\data\log_week_load.py" -WorkingDirectory $Repo
$trigger = New-ScheduledTaskTrigger -Daily -At "00:07"
$trigger.Repetition = (New-ScheduledTaskTrigger -Once -At "00:07" -RepetitionInterval (New-TimeSpan -Minutes 30) `
    -RepetitionDuration (New-TimeSpan -Hours 23 -Minutes 59)).Repetition
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "DayAhead week-load logger" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "DayAhead week-load logger: every 30 min at :07/:37 local time"
