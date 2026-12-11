"""CPU monitoring collector using psutil, Windows PDH dynamic clocks, HP WMI, and LHM."""

from __future__ import annotations

import threading
import winreg

import psutil

from .hp_wmi_provider import HpWmiProvider
from .lhm_provider import LhmProvider
from .models import CpuMetrics


def _read_cpu_brand() -> str:
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        ) as key:
            val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            return str(val).strip()
    except OSError:
        return "Unknown CPU"


class CpuMonitor:
    """Collects CPU load, per-thread utilization, dynamic clock, temperature, and power."""

    def __init__(self, hp_wmi: HpWmiProvider, lhm: LhmProvider) -> None:
        self._hp_wmi = hp_wmi
        self._lhm = lhm
        self._cpu_name = _read_cpu_brand()
        self._physical_cores = psutil.cpu_count(logical=False) or 0
        self._logical_threads = psutil.cpu_count(logical=True) or 0

        freq = psutil.cpu_freq()
        self._base_clock_mhz = round(freq.max or freq.current, 1) if freq else None

        # Prime psutil cpu_percent non-blocking baseline.
        psutil.cpu_percent(interval=None, percpu=True)

        self._pdh_lock = threading.Lock()
        self._pdh_query = None
        self._pdh_perf_counter = None
        self._pdh_freq_counter = None
        self._init_pdh()

    def _init_pdh(self) -> None:
        try:
            import win32pdh

            hq = win32pdh.OpenQuery()
            perf = win32pdh.AddCounter(hq, r"\Processor Information(_Total)\% Processor Performance")
            freq = win32pdh.AddCounter(hq, r"\Processor Information(_Total)\Processor Frequency")
            win32pdh.CollectQueryData(hq)
            self._pdh_query = hq
            self._pdh_perf_counter = perf
            self._pdh_freq_counter = freq
        except Exception:
            self._pdh_query = None

    def _read_dynamic_clock_mhz(self) -> tuple[float | None, str]:
        with self._pdh_lock:
            if self._pdh_query is not None:
                try:
                    import win32pdh

                    win32pdh.CollectQueryData(self._pdh_query)
                    _, perf_pct = win32pdh.GetFormattedCounterValue(
                        self._pdh_perf_counter, win32pdh.PDH_FMT_DOUBLE
                    )
                    _, base_mhz = win32pdh.GetFormattedCounterValue(
                        self._pdh_freq_counter, win32pdh.PDH_FMT_DOUBLE
                    )
                    if base_mhz > 0 and perf_pct > 0:
                        return round(base_mhz * (perf_pct / 100.0), 1), "windows_pdh"
                except Exception:
                    pass

        freq = psutil.cpu_freq()
        if freq and freq.current > 0:
            return round(freq.current, 1), "psutil"
        return None, "N/A"

    def collect(self) -> CpuMetrics:
        per_thread = [round(v, 1) for v in psutil.cpu_percent(interval=None, percpu=True)]
        total_pct = round(sum(per_thread) / len(per_thread), 1) if per_thread else round(
            psutil.cpu_percent(interval=None), 1
        )

        clock_mhz, clock_src = self._read_dynamic_clock_mhz()

        lhm_snap = self._lhm.read()
        if lhm_snap.cpu_core_clocks_mhz:
            clock_mhz = round(sum(lhm_snap.cpu_core_clocks_mhz) / len(lhm_snap.cpu_core_clocks_mhz), 1)
            clock_src = "librehardwaremonitor"

        temp_c: float | None = None
        temp_src = "N/A"
        if lhm_snap.cpu_package_temp_c is not None:
            temp_c = round(lhm_snap.cpu_package_temp_c, 1)
            temp_src = "librehardwaremonitor"
        else:
            hp_snap = self._hp_wmi.read()
            if hp_snap.cpu_temp_c is not None:
                temp_c = round(hp_snap.cpu_temp_c, 1)
                temp_src = "hp_wmi"

        power_w = lhm_snap.cpu_package_power_w
        power_src = "librehardwaremonitor" if power_w is not None else "N/A"

        return CpuMetrics(
            name=self._cpu_name,
            utilization_percent=total_pct,
            temperature_c=temp_c,
            clock_mhz=clock_mhz,
            base_clock_mhz=self._base_clock_mhz,
            core_count=self._physical_cores,
            thread_count=self._logical_threads,
            per_thread_utilization=per_thread,
            power_watts=power_w,
            sources={
                "utilization": "psutil",
                "clock": clock_src,
                "temperature": temp_src,
                "power": power_src,
            },
        )

    def close(self) -> None:
        with self._pdh_lock:
            if self._pdh_query is not None:
                try:
                    import win32pdh

                    win32pdh.CloseQuery(self._pdh_query)
                except Exception:
                    pass
                self._pdh_query = None
