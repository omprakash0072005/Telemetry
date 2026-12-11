param(
    [int]$Port = 0,
    [switch]$Remove
)

$taskName = "TelemetryBackend"

if ($Remove) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task '$taskName' (if present)." -ForegroundColor Yellow
    exit 0
}

$root = Split-Path -Parent $PSScriptRoot
$pyw = Join-Path $root "laptop\.venv\Scripts\pythonw.exe"
if (-not (Test-Path $pyw)) {
    $pyw = Join-Path $root "laptop\.venv\Scripts\python.exe"
}
$main = Join-Path $root "laptop\main.py"
$argStr = if ($Port -gt 0) { "`"$main`" --port $Port" } else { "`"$main`"" }

$action = New-ScheduledTaskAction -Execute $pyw -Argument $argStr -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Description "Telemetry Windows Monitoring Backend" -Force | Out-Null
Write-Host "Registered Windows logon startup task '$taskName'." -ForegroundColor Green
Write-Host "To remove later: .\scripts\install_startup_task.ps1 -Remove" -ForegroundColor Cyan
