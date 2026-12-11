"""LibreHardwareMonitorLib (.NET via pythonnet) optional sensor provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import sys
import threading
import time


@dataclass
class LhmSnapshot:
    available: bool = False
    cpu_package_temp_c: float | None = None
    cpu_core_clocks_mhz: list[float] = field(default_factory=list)
    cpu_package_power_w: float | None = None
    gpu_hotspot_temp_c: float | None = None
    gpu_memory_clock_mhz: float | None = None
    error: str | None = None


class LhmProvider:
    """Wraps LibreHardwareMonitorLib.dll cleanly, validating real vs blocked MSR readings."""

    def __init__(self, lhm_dir: Path, enabled: bool = True) -> None:
        self._lhm_dir = Path(lhm_dir)
        self._enabled = enabled
        self._lock = threading.Lock()
        self._computer = None
        self._hardware_type = None
        self._sensor_type = None
        self._init_error: str | None = None
        self._initialized = False

    def _ensure_init(self) -> bool:
        if self._initialized:
            return self._computer is not None
        self._initialized = True

        if not self._enabled:
            self._init_error = "LibreHardwareMonitor disabled"
            return False

        dll_path = self._lhm_dir / "LibreHardwareMonitorLib.dll"
        if not dll_path.exists():
            self._init_error = f"Missing {dll_path}"
            return False

        try:
            import clr

            dir_str = str(self._lhm_dir)
            if dir_str not in sys.path:
                sys.path.append(dir_str)
            clr.AddReference("LibreHardwareMonitorLib")
            from LibreHardwareMonitor import Hardware

            comp = Hardware.Computer()
            comp.IsCpuEnabled = True
            comp.IsGpuEnabled = True
            comp.IsMotherboardEnabled = True
            comp.Open()
            self._computer = comp
            self._hardware_type = Hardware.HardwareType
            self._sensor_type = Hardware.SensorType
            return True
        except Exception as exc:
            self._init_error = str(exc)
            self._computer = None
            return False

    def read(self) -> LhmSnapshot:
        with self._lock:
            if not self._ensure_init() or self._computer is None:
                return LhmSnapshot(available=False, error=self._init_error)

            try:
                snap = LhmSnapshot(available=True)
                raw_pkg_power: float | None = None

                for hw in self._computer.Hardware:
                    hw.Update()
                    if hw.HardwareType == self._hardware_type.Cpu:
                        for sensor in hw.Sensors:
                            val = sensor.Value
                            if val is None:
                                continue
                            fval = float(val)
                            if sensor.SensorType == self._sensor_type.Temperature:
                                if sensor.Name == "CPU Package":
                                    snap.cpu_package_temp_c = fval
                            elif sensor.SensorType == self._sensor_type.Clock:
                                if "CPU Core #" in sensor.Name and fval > 0:
                                    snap.cpu_core_clocks_mhz.append(fval)
                            elif sensor.SensorType == self._sensor_type.Power:
                                if sensor.Name == "CPU Package":
                                    raw_pkg_power = fval
                    elif hw.HardwareType == self._hardware_type.GpuNvidia:
                        for sensor in hw.Sensors:
                            val = sensor.Value
                            if val is None:
                                continue
                            fval = float(val)
                            if sensor.SensorType == self._sensor_type.Temperature and "Hot Spot" in sensor.Name:
                                snap.gpu_hotspot_temp_c = round(fval, 1)
                            elif sensor.SensorType == self._sensor_type.Clock and sensor.Name == "GPU Memory":
                                snap.gpu_memory_clock_mhz = round(fval, 1)

                # On Windows 11 with WinRing0 blocked, LHM reports None for CPU temps/clocks
                # and constant 0.0 for CPU Package Power. Do not report fake 0.0 W.
                if raw_pkg_power is not None and (
                    raw_pkg_power > 0.0
                    or snap.cpu_package_temp_c is not None
                    or len(snap.cpu_core_clocks_mhz) > 0
                ):
                    snap.cpu_package_power_w = round(raw_pkg_power, 2)

                return snap
            except Exception as exc:
                return LhmSnapshot(available=False, error=str(exc))

    def close(self) -> None:
        with self._lock:
            if self._computer is not None:
                try:
                    self._computer.Close()
                except Exception:
                    pass
                self._computer = None
