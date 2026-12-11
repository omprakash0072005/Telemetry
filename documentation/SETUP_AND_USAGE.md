# Telemetry — Setup & Usage Guide

## 1. Windows Laptop Setup (Windows 11)

### Easiest Way: Standalone Desktop App (`Telemetry.exe`)
Build with `.\scripts\build_exe.ps1` and double-click `dist\Telemetry.exe` (no PowerShell required). It displays your Wi-Fi IP, USB status, 6-digit pairing PIN, connected/paired phone management (**Disconnect** / **Remove**), and a one-click **"Run automatically in background when Windows starts"** option.

### Port & Local Configuration (Optional)
By default, the repo ships with generic placeholder ports (`5050` TCP, `5051` UDP discovery). To use custom ports locally without committing them to Git:
1. Copy `laptop\config\local_config.example.json` to `laptop\config\local_config.json` (or `%LOCALAPPDATA%\Telemetry\config\local_config.json` for `Telemetry.exe`) and set your preferred `server_port` and `discovery_udp_port` (or set `TELEMETRY_PORT` / `TELEMETRY_DISCOVERY_PORT`).
2. Optionally add `telemetry.port=<PORT>` and `telemetry.discoveryPort=<DISCOVERY_PORT>` to `android\Telemetry\local.properties` before building the APK. Both config files are `.gitignore`d.

### Prerequisites
- Python 3.13+ virtual environment at `laptop\.venv` (configured from `laptop\requirements.txt`)
- NVIDIA driver installed (`nvidia-smi` / NVML)
- `LibreHardwareMonitor` .NET 4.7.2 bundle in `laptop\vendor\lhm\`

### Starting the Backend
Run from PowerShell:
```powershell
.\scripts\start_backend.ps1 -Pair
```
Or directly:
```powershell
& .\laptop\.venv\Scripts\python.exe .\laptop\main.py --pair
```
The console prints:
- Your active Wi-Fi IPv4 URL (e.g., `http://<LAPTOP_IP>:<PORT>`)
- A **6-digit Pairing PIN** (valid for 300 seconds)

### Windows Firewall (Wi-Fi Mode)
If the phone cannot reach the laptop over Wi-Fi, allow inbound TCP `<PORT>` and UDP `<DISCOVERY_PORT>` on Private networks in Windows Defender Firewall (run in Administrator PowerShell):
```powershell
New-NetFirewallRule -DisplayName "Telemetry TCP" -Direction Inbound -Protocol TCP -LocalPort <PORT> -Profile Private -Action Allow
New-NetFirewallRule -DisplayName "Telemetry UDP Discovery" -Direction Inbound -Protocol UDP -LocalPort <DISCOVERY_PORT> -Profile Private -Action Allow
```

### Optional: Run at Windows Logon
```powershell
.\scripts\install_startup_task.ps1
```
To remove the startup task:
```powershell
.\scripts\install_startup_task.ps1 -Remove
```

---

## 2. Android Phone Setup (Android 6.0.1 / API 23+)

### Installing the APK via USB
1. On the phone: **Settings -> About phone -> tap Build number 7 times** to enable Developer Options.
2. **Settings -> Developer options -> enable USB debugging**.
3. Connect the phone with a USB **data** cable and accept **"Allow USB debugging?"** on the phone screen.
4. Install the release (or debug) APK from PowerShell (using `adb` from your Android SDK `platform-tools` folder):
```powershell
adb install -r ".\android\Telemetry\app\build\outputs\apk\release\app-release.apk"
```

---

## 3. Connecting Over Wi-Fi or USB

### Option A: Wi-Fi (Local LAN, No Internet Required)
1. Ensure laptop and phone are on the same Wi-Fi network.
2. Start the backend with `-Pair` (`.\scripts\start_backend.ps1 -Pair`).
3. Open **Telemetry** on the phone -> **Settings** tab.
4. Select **Wi-Fi LAN** and tap **AUTO-DISCOVER** (or enter your laptop's IP, e.g., `<LAPTOP_IP>`, and configured port).
5. Enter the 6-digit PIN and tap **PAIR**.

### Option B: USB (ADB Reverse Tunnel, No Wi-Fi Needed)
1. Connect the phone via USB data cable with USB Debugging enabled.
2. Run:
```powershell
.\scripts\usb_adb_connect.ps1 -Port <PORT>
```
(Or start the backend with `.\scripts\start_backend.ps1 -Usb -Pair`.)
3. On the phone's **Settings** tab, select **USB (ADB 127.0.0.1)**.
4. If not paired yet, enter the 6-digit PIN and tap **PAIR**; otherwise tap **CONNECT**.

---

## 4. Sensor Availability Notes (Windows 11)
- **CPU Utilization, Per-Thread Loads, Dynamic Clock**: Always available (`psutil` + Windows PDH).
- **CPU/GPU Fan RPM & Temperatures**: Provided by HP BIOS WMI (`root\HP\InstrumentedBIOS`) on supported HP workstations without requiring elevation.
- **CPU Package Power**: Windows 11 blocks `WinRing0` MSR access; displayed honestly as `N/A` rather than a fake reading.
- **NVIDIA GPU**: Utilization, temperature, hotspot, SM/memory clocks, and VRAM are live via NVML/LHM; GPU power draw shows `N/A` when unsupported by mobile GPU hardware.
- **Gaming FPS / Frame Time**: Requires `PresentMon-*-x64.exe` placed in `laptop\vendor\presentmon\`, `enable_presentmon=True`, Administrator privileges, and an active 3D application; otherwise displays `N/A`.
