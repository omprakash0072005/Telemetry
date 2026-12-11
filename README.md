# Telemetry

A custom-built **Windows hardware monitoring & remote task management system** paired with a **native Java Android application (API 23+)** designed to turn an Android phone (Android 6.0.1+) into a dedicated external hardware telemetry console over local Wi-Fi or USB (ADB).

## Key Features

- **Real-Time Telemetry Dashboard (WebSocket)**:
  - **CPU**: Total & per-thread utilization, dynamic Turbo clock speed (Windows PDH), temperature (HP BIOS WMI), and honest `N/A` when MSR power is blocked on Windows 11.
  - **GPU**: NVIDIA GPU utilization, temperature, hotspot, core/memory clocks, VRAM usage/capacity (NVML + LHM).
  - **Memory & Cooling**: Physical RAM usage and real CPU/GPU fan RPMs + chassis temperatures (`HPBIOS_BIOSNumericSensor`).
  - **Gaming**: PresentMon FPS, average FPS, frame time (ms), and 1% low FPS when enabled and active (otherwise `N/A`).
- **Remote Task Manager**:
  - Live process list with search, CPU/Memory/Name sorting, per-PID GPU utilization (Windows PDH), and single-process inspection.
  - Critical Windows process protection (`csrss.exe`, `lsass.exe`, `svchost.exe`, `explorer.exe`, `MemCompression`, system accounts, etc.) and two-step confirmation dialogs before `End Task`.
- **Network & System Monitoring**:
  - Live DL/UL throughput chart, cumulative totals, per-interface details, and ICMP ping latency (clearly separated from game frame time).
  - Laptop model, OS, storage volumes, battery/charging status, uptime, power plan, and confirmed remote `Restart` / `Shut Down` controls.
- **Dual Local Transport (No Internet Required)**:
  - **Wi-Fi**: Local LAN HTTP + WebSocket with UDP broadcast auto-discovery (`LCC_DISCOVER_V1`).
  - **USB**: Direct `adb reverse tcp:<PORT> tcp:<PORT>` tunnel to `127.0.0.1`.
- **Security**:
  - Local-network-only IP guard, 6-digit single-use pairing PIN (5-attempt lockout), SHA-256 hashed bearer tokens, allowlisted commands only.

## Project Structure

```text
Telemetry/
├── laptop/                 # Python 3.13 + FastAPI + Uvicorn backend + GUI
│   ├── backend/            # REST API, WebSocket hub, UDP discovery, ADB USB helper
│   ├── commands/           # Confirmed End Task & Sleep/Restart/Shutdown actions
│   ├── config/             # Settings template (`local_config.example.json`) & hashed device auth state
│   ├── monitoring/         # CPU, GPU, RAM, HP WMI cooling, PresentMon FPS, Net, System, Processes
│   ├── security/           # Local IP guard, pairing auth, critical process guard
│   ├── tests/              # Automated Python unit, API, command, and soak tests
│   ├── gui_app.py          # Desktop GUI + System Tray launcher (built to dist/Telemetry.exe)
│   └── main.py             # CLI backend entry point
├── android/Telemetry/      # Native Java Android app (minSdk 23, no WebView)
├── documentation/          # Architecture, API Reference, Setup & Usage guides
└── scripts/                # Backend launcher, startup task, ADB USB script, APK & EXE builders
```

## Quick Start

1. **Configure Local Ports (Optional)**: Copy `laptop\config\local_config.example.json` to `laptop\config\local_config.json` (gitignored) to customize ports locally.
2. **Launch Desktop App**: Build `dist\Telemetry.exe` with `.\scripts\build_exe.ps1` (or run `.\scripts\start_backend.ps1 -Pair`).
3. **Build Android APKs**:
   ```powershell
   .\scripts\build_apk.ps1
   ```
4. **See [SETUP_AND_USAGE.md](documentation/SETUP_AND_USAGE.md)** for Wi-Fi firewall rules, USB ADB tunneling, APK installation, and sensor notes.
