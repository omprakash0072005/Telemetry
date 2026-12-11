# Telemetry Architecture

## Overview

Telemetry consists of two independent applications communicating locally over Wi-Fi (LAN) or USB (ADB reverse tunnel) with zero internet dependency:

1. **Windows Monitoring & Control Backend (`laptop/`)** — Python 3.13 + FastAPI + Uvicorn + WebSockets.
2. **Native Android Console (`android/Telemetry/`)** — Java + AndroidX + OkHttp 3.12 + custom Canvas charts, targeting Android 6.0.1 (`minSdk 23`).

---

## Windows Backend Modules

- `laptop/config/settings.py` — Poll interval clamps (`500–5000 ms`), WMI/PDH cache intervals (`>= 1.5 s`), and server/security paths (custom ports loaded from gitignored `local_config.json` or `TELEMETRY_*` environment variables).
- `laptop/monitoring/`
  - `hp_wmi_provider.py` — COM-safe reader for `root\HP\InstrumentedBIOS` (`HPBIOS_BIOSNumericSensor`), providing real `CPU Fan` RPM, `GPU Fan` RPM, `CPU Temperature`, `Discrete Graphics Temperature`, and chassis/battery temperatures.
  - `lhm_provider.py` — Optional `LibreHardwareMonitorLib.dll` bridge via `pythonnet` (`CLR 4.0`). Validates real vs. Windows-11-blocked MSR reads so unavailable CPU package power returns `None` (`N/A`) rather than a false `0.0 W`.
  - `cpu_monitor.py` — `psutil` per-thread/total CPU %, Windows PDH dynamic effective clock (`\Processor Information(_Total)\% Processor Performance` × `Processor Frequency`), and HP WMI/LHM temperature.
  - `gpu_monitor.py` — NVIDIA NVML (`nvidia-ml-py`) telemetry for `Quadro M2200` (utilization, temperature, SM/memory clocks, VRAM used/total) + LHM hot-spot temperature.
  - `memory_monitor.py` & `cooling_monitor.py` — RAM capacity/usage and hardware fan RPMs.
  - `fps_monitor.py` — PresentMon stdout CSV parser when PresentMon is installed and elevated with an active 3D app; otherwise reports `available=False` (`N/A`).
  - `network_monitor.py` — Per-interface DL/UL rates, byte totals, IPv4 addresses, and async ICMP gateway ping latency (distinct from rendering frame time).
  - `system_monitor.py` — Laptop identity, OS version, disk partitions, battery %, charging status, uptime, and active Windows power scheme.
  - `process_monitor.py` — Normalized per-process CPU %, RAM, Windows PDH per-PID GPU engine usage, search/sort, and protection tags.
- `laptop/security/`
  - `auth.py` — Local-network-only IP guard, 6-digit single-use pairing PIN (5-attempt lockout, 300s TTL), and SHA-256 hashed bearer tokens stored in `laptop/config/auth_state.json`.
  - `process_guard.py` — Protects kernel PIDs (`<= 4`), critical Windows subsystems (`csrss.exe`, `lsass.exe`, `services.exe`, `svchost.exe`, `explorer.exe`, `MemCompression`, etc.), system service accounts, and the backend itself.
- `laptop/commands/`
  - `task_actions.py` — Confirmed `end_task` enforcing `assess_process_protection`.
  - `power_actions.py` — Confirmed, allowlisted `restart` and `shutdown` via `shutdown /r` and `shutdown /s` (no arbitrary shell execution).
- `laptop/backend/`
  - `app.py` — Authenticated FastAPI REST & `/ws/telemetry` WebSocket endpoints.
  - `telemetry_hub.py` — Single-sampler fanout loop supporting `pause`, `resume`, `refresh`, and `set_interval`.
  - `discovery.py` — Configurable UDP LAN discovery responder (default `5051`, payload `LCC_DISCOVER_V1`) prioritizing physical Wi-Fi/Ethernet adapters.
  - `usb_adb.py` — Detects `adb.exe` and sets up `adb reverse tcp:<PORT> tcp:<PORT>`.
