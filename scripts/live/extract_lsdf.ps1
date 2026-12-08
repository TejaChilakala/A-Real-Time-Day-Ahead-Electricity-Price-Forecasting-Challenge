<#
Extract ICON-D2 / ICON-D2-EPS regional means from the KIT LSDF into data/training/lsdf_icon_d2 and push them
to the branch claude/d-1 (D-1 training data, decided 06.12.2026).

Runs in a separate git worktree of claude/d-1 (C:\Users\ukgmb\Documents\dayahead-d1), so the live working
copy on main is never touched. Works month by month, newest first; after each month the new files are
committed and pushed, so an interruption loses at most one month and a restart skips finished runs.
The process runs at BelowNormal priority (default one worker, -Jobs 2 at most), so the live tasks (D-3/D-2) win.

One-time setup (PowerShell):
  cd C:\Users\ukgmb\Documents\dayahead
  git fetch origin claude/d-1
  git worktree add -B claude/d-1 ..\dayahead-d1 origin/claude/d-1

Usage (from the worktree):
  powershell -ExecutionPolicy Bypass -File scripts\live\extract_lsdf.ps1                       # 19.06.2026 .. yesterday
  powershell -ExecutionPolicy Bypass -File scripts\live\extract_lsdf.ps1 -Start 2025-10-01      # longer history
  powershell -ExecutionPolicy Bypass -File scripts\live\extract_lsdf.ps1 -NoGit                 # extract only
  powershell -ExecutionPolicy Bypass -File scripts\live\extract_lsdf.ps1 -EpsHours 06 -Jobs 2  # EPS 06 UTC later
Log: data\training\lsdf_icon_d2\logs\extract_<Berlin time>.log (committed)
#>
param(
    [string]$Start = "2026-06-19",
    [string]$End = "",
    [string]$Kinds = "det,eps",
    [string]$DetHours = "03,06,09",
    [string]$EpsHours = "00,03",      # enough for D-1 07/08/09 (EPS 00/03 UTC); add 06 later for 10-12 Uhr
    [string]$Branch = "claude/d-1",
    [int]$Jobs = 1,                   # VM is shared: at most 2
    [switch]$NoGit
)
$ErrorActionPreference = "Continue"
$Repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Repo
$Py = Join-Path $Repo ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "C:\Users\ukgmb\Documents\dayahead\.venv\Scripts\python.exe" }
$env:PYTHONIOENCODING = "utf-8"
(Get-Process -Id $PID).PriorityClass = "BelowNormal"   # inherited by python and its worker

$Berlin = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId((Get-Date), "W. Europe Standard Time")
$LogDir = Join-Path $Repo "data\training\lsdf_icon_d2\logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir ("extract_" + $Berlin.ToString("yyyy-MM-dd_HHmm") + ".log")

if (-not $End) { $End = $Berlin.AddDays(-1).ToString("yyyy-MM-dd") }
$s = [datetime]::ParseExact($Start, "yyyy-MM-dd", $null)
$e = [datetime]::ParseExact($End, "yyyy-MM-dd", $null)

function Push-Data([string]$Message) {
    if ($NoGit) { return }
    git add -- data/training/lsdf_icon_d2 2>$null
    git diff --cached --quiet
    if ($LASTEXITCODE -eq 0) { return }
    git commit -q -m $Message
    for ($i = 1; $i -le 3; $i++) {
        git pull --rebase -q origin $Branch 2>&1 | Out-Null
        git push -q origin "HEAD:$Branch" 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) { "pushed: $Message" | Tee-Object -FilePath $Log -Append; return }
        Start-Sleep -Seconds (15 * $i)
    }
    "WARNING: push failed ($Message); files stay committed locally" | Tee-Object -FilePath $Log -Append
}

"LSDF extraction $Start .. $End ($Kinds, det $DetHours, eps $EpsHours, jobs $Jobs), python $Py, log $Log" | Tee-Object -FilePath $Log -Append
if (-not $NoGit) { git pull --rebase -q origin $Branch 2>&1 | Tee-Object -FilePath $Log -Append }

# month chunks, newest first
$chunkEnd = $e
while ($chunkEnd -ge $s) {
    $chunkStart = New-Object DateTime $chunkEnd.Year, $chunkEnd.Month, 1
    if ($chunkStart -lt $s) { $chunkStart = $s }
    $a, $b = $chunkStart.ToString("yyyy-MM-dd"), $chunkEnd.ToString("yyyy-MM-dd")
    "--- $a .. $b ---" | Tee-Object -FilePath $Log -Append
    & $Py scripts\data\extract_lsdf_icon_d2.py --start $a --end $b --kinds $Kinds --det-hours $DetHours --eps-hours $EpsHours --jobs $Jobs 2>&1 |
        Tee-Object -FilePath $Log -Append
    Push-Data "LSDF ICON-D2 regional means $a..$b (VM)"
    $chunkEnd = $chunkStart.AddDays(-1)
}
# second pass over the whole range: retries runs that failed or were missing because the share dropped
# (finished runs are skipped in seconds)
"--- retry pass $Start .. $End ---" | Tee-Object -FilePath $Log -Append
& $Py scripts\data\extract_lsdf_icon_d2.py --start $Start --end $End --kinds $Kinds --det-hours $DetHours --eps-hours $EpsHours --jobs $Jobs 2>&1 |
    Tee-Object -FilePath $Log -Append
Push-Data "LSDF ICON-D2 regional means retry pass $Start..$End (VM)"
"done" | Tee-Object -FilePath $Log -Append
Push-Data "LSDF extraction log $Start..$End (VM)"
