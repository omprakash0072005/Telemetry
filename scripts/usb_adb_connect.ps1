param(
    [Parameter(Mandatory = $true)]
    [int]$Port
)

$adb = $null
if (Get-Command adb -ErrorAction SilentlyContinue) {
    $adb = (Get-Command adb).Source
} elseif ($env:ANDROID_HOME -and (Test-Path "$env:ANDROID_HOME\platform-tools\adb.exe")) {
    $adb = "$env:ANDROID_HOME\platform-tools\adb.exe"
} elseif ($env:ANDROID_SDK_ROOT -and (Test-Path "$env:ANDROID_SDK_ROOT\platform-tools\adb.exe")) {
    $adb = "$env:ANDROID_SDK_ROOT\platform-tools\adb.exe"
} elseif (Test-Path "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe") {
    $adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
}

if (-not $adb) {
    Write-Error "adb.exe not found. Set ANDROID_HOME or add platform-tools to PATH."
    exit 1
}

Write-Host "Using ADB: $adb" -ForegroundColor Cyan
$devicesOutput = & $adb devices -l
Write-Host $devicesOutput

$ready = $devicesOutput | Select-String -Pattern "\s+device\s+"
if (-not $ready) {
    Write-Warning "No authorized Android device detected over USB."
    Write-Host "Troubleshooting:"
    Write-Host "  1. Use a USB data cable (not charge-only)."
    Write-Host "  2. Enable Settings -> Developer options -> USB debugging."
    Write-Host "  3. Accept the 'Allow USB debugging?' prompt on the phone screen."
    exit 2
}

Write-Host "Configuring ADB reverse tunnel tcp:$Port -> tcp:$Port ..." -ForegroundColor Green
& $adb reverse "tcp:$Port" "tcp:$Port"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to configure adb reverse."
    exit $LASTEXITCODE
}

Write-Host "Active reverse tunnels:" -ForegroundColor Green
& $adb reverse --list
Write-Host "Phone can now connect to: http://127.0.0.1:$Port" -ForegroundColor Cyan
