param(
    [int]$Port = 0,
    [switch]$Pair,
    [switch]$Usb
)

$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root "laptop\.venv\Scripts\python.exe"
$main = Join-Path $root "laptop\main.py"

if (-not (Test-Path $py)) {
    Write-Error "Python venv not found at $py"
    exit 1
}

$argsList = @($main)
if ($Port -gt 0) { $argsList += @("--port", $Port) }
if ($Pair) { $argsList += "--pair" }
if ($Usb) { $argsList += "--usb" }

& $py @argsList
