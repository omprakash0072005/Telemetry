"""GPU monitoring collector using NVIDIA NVML with LHM/HP WMI supplements."""

from __future__ import annotations

from .hp_wmi_provider import HpWmiProvider
from .lhm_provider import LhmProvider
from .models import GpuMetrics


class GpuMonitor:
    """Collects NVIDIA GPU utilization, temperature, clocks, VRAM, and power."""

    def __init__(
        self,
        hp_wmi: HpWmiProvider,
        lhm: LhmProvider,
        enabled: bool = True,
        device_index: int = 0,
    ) -> None:
        self._hp_wmi = hp_wmi
        self._lhm = lhm
        self._enabled = enabled
        self._device_index = device_index
        self._nvml = None
        self._handle = None
        self._gpu_name: str | None = None
        self._driver_version: str | None = None
        self._init_nvml()

    def _init_nvml(self) -> None:
        if not self._enabled:
            return
        try:
            import pynvml

            pynvml.nvmlInit()
            if pynvml.nvmlDeviceGetCount() <= self._device_index:
                pynvml.nvmlShutdown()
                return
            self._handle = pynvml.nvmlDeviceGetHandleByIndex(self._device_index)
            name = pynvml.nvmlDeviceGetName(self._handle)
            self._gpu_name = name.decode("utf-8") if isinstance(name, bytes) else str(name)
            drv = pynvml.nvmlSystemGetDriverVersion()
            self._driver_version = drv.decode("utf-8") if isinstance(drv, bytes) else str(drv)
            self._nvml = pynvml
        except Exception:
            self._nvml = None
            self._handle = None

    def collect(self) -> GpuMetrics:
        if self._nvml is None or self._handle is None:
            return GpuMetrics(available=False)

        pynvml = self._nvml
        handle = self._handle
        sources: dict[str, str] = {"utilization": "nvml", "vram": "nvml", "clock": "nvml"}

        try:
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            gpu_util = round(float(util.gpu), 1)
        except Exception:
            gpu_util = None
            sources["utilization"] = "N/A"

        try:
            temp_c = round(
                float(pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)), 1
            )
            sources["temperature"] = "nvml"
        except Exception:
            hp_snap = self._hp_wmi.read()
            temp_c = hp_snap.gpu_temp_c
            sources["temperature"] = "hp_wmi" if temp_c is not None else "N/A"

        try:
            clock_mhz = round(float(pynvml.nvmlDeviceGetClockInfo(handle, pynvml.NVML_CLOCK_SM)), 1)
        except Exception:
            clock_mhz = None
            sources["clock"] = "N/A"

        try:
            mem_clk_mhz = round(
                float(pynvml.nvmlDeviceGetClockInfo(handle, pynvml.NVML_CLOCK_MEM)), 1
            )
        except Exception:
            mem_clk_mhz = None

        try:
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            vram_used_mb = round(mem.used / (1024**2), 1)
            vram_total_mb = round(mem.total / (1024**2), 1)
            vram_pct = round((mem.used / mem.total) * 100.0, 1) if mem.total > 0 else None
        except Exception:
            vram_used_mb = None
            vram_total_mb = None
            vram_pct = None
            sources["vram"] = "N/A"

        try:
            power_w = round(float(pynvml.nvmlDeviceGetPowerUsage(handle)) / 1000.0, 2)
            sources["power"] = "nvml"
        except Exception:
            power_w = None
            sources["power"] = "N/A"

        lhm_snap = self._lhm.read()
        if mem_clk_mhz is None and lhm_snap.gpu_memory_clock_mhz is not None:
            mem_clk_mhz = lhm_snap.gpu_memory_clock_mhz

        return GpuMetrics(
            name=self._gpu_name,
            utilization_percent=gpu_util,
            temperature_c=temp_c,
            hotspot_temperature_c=lhm_snap.gpu_hotspot_temp_c,
            clock_mhz=clock_mhz,
            memory_clock_mhz=mem_clk_mhz,
            vram_used_mb=vram_used_mb,
            vram_total_mb=vram_total_mb,
            vram_utilization_percent=vram_pct,
            power_watts=power_w,
            driver_version=self._driver_version,
            available=True,
            sources=sources,
        )

    def close(self) -> None:
        if self._nvml is not None:
            try:
                self._nvml.nvmlShutdown()
            except Exception:
                pass
            self._nvml = None
            self._handle = None
