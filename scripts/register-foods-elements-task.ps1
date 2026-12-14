# Register or remove a Windows Task Scheduler job that re-runs Foods.xls element backfill.
# Safe/idempotent: the Python script only fills blanks/placeholders.
param(
    [switch]$Unregister,
    [string]$TaskName = "Healthing-Foods-Elements-Backfill",
    [string]$DailyAt = "03:30"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    $PythonCmd = Get-Command py -ErrorAction SilentlyContinue
}
if (-not $PythonCmd) {
    throw "python/py not found on PATH"
}
$Python = $PythonCmd.Source

$LogDir = Join-Path $RepoRoot "logs"
$LogFile = Join-Path $LogDir "foods-elements-backfill.log"
$Script = Join-Path $RepoRoot "scripts\backfill_foods_elements.py"

if ($Unregister) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Unregistered task: $TaskName"
    exit 0
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$trigger = New-ScheduledTaskTrigger -Daily -At $DailyAt
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew

# Wrap with cmd so stdout/stderr append to a local log without secrets.
$wrapper = New-ScheduledTaskAction `
    -Execute "cmd.exe" `
    -Argument "/c `"cd /d `"$RepoRoot`" && `"$Python`" `"$Script`" >> `"$LogFile`" 2>&1`"" `
    -WorkingDirectory $RepoRoot

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $wrapper `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Fill blank Foods.xls element/nutrient columns and sync MySQL blanks." `
    -Force | Out-Null

Write-Host "Registered task: $TaskName (daily $DailyAt)"
Write-Host "Log: $LogFile"
Write-Host "Manual run: python scripts/backfill_foods_elements.py"
