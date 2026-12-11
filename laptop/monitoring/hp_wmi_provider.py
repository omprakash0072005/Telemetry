"""HP InstrumentedBIOS WMI sensor provider with interval caching and COM thread safety."""

from __future__ import annotations

from dataclasses import dataclass, field
import threading
import time


@dataclass
class HpWmiSnapshot:
    available: bool = False
    cpu_fan_rpm: int | None = None
    gpu_fan_rpm: int | None = None
    cpu_temp_c: float | None = None
    gpu_temp_c: float | None = None
    temperatures_c: dict[str, float] = field(default_factory=dict)
    error: str | None = None
    timestamp: float = 0.0


class HpWmiProvider:
    """Reads fan RPM and thermal sensors from root\\HP\\InstrumentedBIOS."""

    def __init__(self, min_interval_s: float = 1.5, enabled: bool = True) -> None:
        self._min_interval_s = max(0.5, min_interval_s)
        self._enabled = enabled
        self._lock = threading.Lock()
        self._last_snapshot = HpWmiSnapshot()
        self._last_query_ts = 0.0

    def read(self, force: bool = False) -> HpWmiSnapshot:
        if not self._enabled:
            return HpWmiSnapshot(available=False, error="HP WMI disabled")

        now = time.monotonic()
        with self._lock:
            if not force and (now - self._last_query_ts) < self._min_interval_s and self._last_query_ts > 0:
                return self._last_snapshot

            snap = self._query_once()
            self._last_snapshot = snap
            self._last_query_ts = time.monotonic()
            return snap

    def _query_once(self) -> HpWmiSnapshot:
        com_initialized = False
        try:
            import pythoncom
            import wmi

            pythoncom.CoInitialize()
            com_initialized = True

            conn = wmi.WMI(namespace=r"root\HP\InstrumentedBIOS")
            sensors = conn.HPBIOS_BIOSNumericSensor()

            snap = HpWmiSnapshot(available=True, timestamp=time.time())
            for sensor in sensors:
                name = str(getattr(sensor, "Name", "") or "").strip()
                reading = getattr(sensor, "CurrentReading", None)
                base_units = getattr(sensor, "BaseUnits", None)
                if reading is None or not name:
                    continue

                if base_units == 19:  # RPM
                    rpm = int(reading)
                    lowered = name.lower()
                    if "cpu" in lowered and "fan" in lowered:
                        snap.cpu_fan_rpm = rpm
                    elif "gpu" in lowered and "fan" in lowered:
                        snap.gpu_fan_rpm = rpm
                elif base_units == 2:  # Degrees C
                    temp_c = float(reading)
                    snap.temperatures_c[name] = temp_c
                    lowered = name.lower()
                    if lowered == "cpu temperature":
                        snap.cpu_temp_c = temp_c
                    elif "graphics" in lowered or "gpu" in lowered:
                        snap.gpu_temp_c = temp_c

            if (
                snap.cpu_fan_rpm is None
                and snap.gpu_fan_rpm is None
                and not snap.temperatures_c
            ):
                snap.available = False
                snap.error = "No HPBIOS_BIOSNumericSensor readings found"
            return snap
        except Exception as exc:
            return HpWmiSnapshot(available=False, error=str(exc), timestamp=time.time())
        finally:
            if com_initialized:
                try:
                    import pythoncom

                    pythoncom.CoUninitialize()
                except Exception:
                    pass
