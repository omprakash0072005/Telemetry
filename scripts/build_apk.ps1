param(
    [ValidateSet("debug", "release", "all")]
    [string]$Variant = "all"
)

if (-not $env:ANDROID_HOME -and (Test-Path "$env:LOCALAPPDATA\Android\Sdk")) {
    $env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
}
if ($env:ANDROID_HOME -and -not $env:ANDROID_SDK_ROOT) {
    $env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
}

$androidDir = Join-Path (Split-Path -Parent $PSScriptRoot) "android\Telemetry"
Push-Location $androidDir
try {
    if ($Variant -eq "debug") {
        & ".\gradlew.bat" assembleDebug --no-daemon
    } elseif ($Variant -eq "release") {
        & ".\gradlew.bat" assembleRelease --no-daemon
    } else {
        & ".\gradlew.bat" assembleDebug assembleRelease --no-daemon
    }
} finally {
    Pop-Location
}
