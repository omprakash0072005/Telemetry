$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root "laptop\.venv\Scripts\python.exe"
$gui = Join-Path $root "laptop\gui_app.py"
$ico = Join-Path $root "laptop\assets\app_icon.ico"
$lhmDir = Join-Path $root "laptop\vendor\lhm"
$distDir = Join-Path $root "dist"
$buildDir = Join-Path $root "build\pyinstaller"

if (-not (Test-Path $py)) {
    Write-Error "Python venv not found at $py"
    exit 1
}

# Copy only required LHM runtime DLLs (skip localization folders, OxyPlot, Aga.Controls, PDBs)
$lhmStage = Join-Path $buildDir "lhm_min"
if (Test-Path $lhmStage) { Remove-Item $lhmStage -Recurse -Force }
New-Item -ItemType Directory -Path $lhmStage -Force | Out-Null

Get-ChildItem $lhmDir -File -Filter "*.dll" | Where-Object {
    $_.Name -notmatch "^(OxyPlot|Aga\.Controls|LibreHardwareMonitor\.dll|Microsoft\.Win32\.TaskScheduler)"
} | Copy-Item -Destination $lhmStage -Force

$argsList = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--windowed",
    "--name", "Telemetry",
    "--icon", $ico,
    "--distpath", $distDir,
    "--workpath", (Join-Path $buildDir "work"),
    "--specpath", $buildDir,
    "--paths", $root,
    "--add-data", "$lhmStage;vendor\lhm",
    "--add-data", "$ico;assets",
    "--hidden-import", "uvicorn.logging",
    "--hidden-import", "uvicorn.loops.auto",
    "--hidden-import", "uvicorn.protocols.http.h11_impl",
    "--hidden-import", "uvicorn.protocols.websockets.websockets_impl",
    "--hidden-import", "uvicorn.lifespan.on",
    "--hidden-import", "win32timezone",
    "--hidden-import", "pythoncom",
    "--hidden-import", "pywintypes",
    "--hidden-import", "clr_loader",
    "--hidden-import", "pythonnet",
    "--exclude-module", "pytest",
    "--exclude-module", "httpx",
    "--exclude-module", "watchfiles",
    $gui
)

& $py @argsList
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Get-Item (Join-Path $distDir "Telemetry.exe") | Select-Object FullName, @{Name="SizeMB";Expression={[math]::Round($_.Length/1MB,2)}}
