"""System information collector (hardware model, OS, storage, battery, uptime, power mode)."""

from __future__ import annotations

import platform
import re
import subprocess
import threading
import time

import psutil

from .models import StorageVolumeInfo, SystemInfo


def _read_active_power_scheme() -> str:
    try:
        out = subprocess.check_output(
            ["powercfg", "/getactivescheme"],
            text=True,
            timeout=2,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        match = re.search(r"\(([^)]+)\)\s*$", out.strip())
        if match:
            return match.group(1).strip()
        return out.strip() or "N/A"
    except Exception:
        return "N/A"


def _read_static_wmi_identity() -> tuple[str, str, str, str]:
    com_init = False
    try:
        import pythoncom
        import wmi

        pythoncom.CoInitialize()
        com_init = True
        c = wmi.WMI()
        cs = c.Win32_ComputerSystem()
        os_list = c.Win32_OperatingSystem()
        manufacturer = str(cs[0].Manufacturer).strip() if cs else "Unknown"
        model = str(cs[0].Model).strip() if cs else platform.node()
        os_caption = str(os_list[0].Caption).strip() if os_list else platform.system()
        os_version = str(os_list[0].Version).strip() if os_list else platform.version()
        return manufacturer, model, os_caption, os_version
    except Exception:
        return "Unknown", platform.node(), platform.system(), platform.version()
    finally:
        if com_init:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:
                pass


class SystemMonitor:
    """Collects static & slow-changing system inventory and battery/uptime status."""

    def __init__(self, cache_seconds: float = 10.0) -> None:
        self._cache_seconds = max(2.0, cache_seconds)
        self._lock = threading.Lock()
        self._manufacturer, self._model, self._os_caption, self._os_version = _read_static_wmi_identity()
        self._ram_total_gb = round(psutil.virtual_memory().total / (1024**3), 2)
        self._last_slow_refresh = 0.0
        self._cached_storage: list[StorageVolumeInfo] = []
        self._cached_power_mode = "N/A"

    def _refresh_slow_fields(self) -> None:
        volumes: list[StorageVolumeInfo] = []
        gb = 1024**3
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts.lower() or not part.fstype:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
                volumes.append(
                    StorageVolumeInfo(
                        device=part.device,
                        mountpoint=part.mountpoint,
                        filesystem=part.fstype,
                        total_gb=round(usage.total / gb, 2),
                        used_gb=round(usage.used / gb, 2),
                        free_gb=round(usage.free / gb, 2),
                        utilization_percent=round(float(usage.percent), 1),
                    )
                )
            except OSError:
                continue
        self._cached_storage = volumes
        self._cached_power_mode = _read_active_power_scheme()
        self._last_slow_refresh = time.monotonic()

    def collect(self, cpu_model: str, gpu_model: str | None) -> SystemInfo:
        with self._lock:
            if (time.monotonic() - self._last_slow_refresh) >= self._cache_seconds or self._last_slow_refresh == 0.0:
                self._refresh_slow_fields()
            storage = list(self._cached_storage)
            power_mode = self._cached_power_mode

        bat = psutil.sensors_battery()
        bat_pct: float | None = None
        bat_plugged: bool | None = None
        bat_status = "N/A"
        if bat is not None:
            bat_pct = round(float(bat.percent), 1)
            bat_plugged = bool(bat.power_plugged)
            if bat_plugged:
                bat_status = "Full / AC" if bat_pct >= 99.0 else "Charging"
            else:
                bat_status = "Discharging"

        uptime_s = max(0, int(time.time() - psutil.boot_time()))
        return SystemInfo(
            laptop_model=self._model,
            manufacturer=self._manufacturer,
            os_caption=self._os_caption,
            os_version=self._os_version,
            cpu_model=cpu_model,
            gpu_model=gpu_model or "N/A",
            ram_total_gb=self._ram_total_gb,
            storage=storage,
            battery_percent=bat_pct,
            battery_plugged=bat_plugged,
            battery_charging_status=bat_status,
            uptime_seconds=uptime_s,
            power_mode=power_mode,
        )
