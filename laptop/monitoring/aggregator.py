"""Telemetry aggregator coordinating all Phase 2 Windows hardware & system collectors."""

from __future__ import annotations

import ctypes
import time

from laptop.config.settings import MonitoringConfig
from .activity_monitor import ActivityMonitor
from .cooling_monitor import CoolingMonitor
from .cpu_monitor import CpuMonitor
from .fps_monitor import FpsMonitor
from .gpu_monitor import GpuMonitor
from .hp_wmi_provider import HpWmiProvider
from .lhm_provider import LhmProvider
from .memory_monitor import MemoryMonitor
from .models import ProcessEntry, TelemetrySnapshot
from .network_monitor import NetworkMonitor
from .process_monitor import ProcessMonitor
from .system_monitor import SystemMonitor


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


class TelemetryAggregator:
    """Single lifecycle manager and snapshot collector for all monitoring subsystems."""

    def __init__(self, config: MonitoringConfig | None = None) -> None:
        self.config = config or MonitoringConfig()
        self.hp_wmi = HpWmiProvider(
            min_interval_s=self.config.wmi_min_interval_s,
            enabled=self.config.enable_hp_wmi,
        )
        self.lhm = LhmProvider(
            lhm_dir=self.config.lhm_dir,
            enabled=self.config.enable_lhm,
        )
        self.cpu = CpuMonitor(hp_wmi=self.hp_wmi, lhm=self.lhm)
        self.gpu = GpuMonitor(
            hp_wmi=self.hp_wmi,
            lhm=self.lhm,
            enabled=self.config.enable_nvml,
        )
        self.memory = MemoryMonitor()
        self.cooling = CoolingMonitor(hp_wmi=self.hp_wmi)
        self.gaming = FpsMonitor(
            presentmon_dir=self.config.presentmon_dir,
            enabled=self.config.enable_presentmon,
        )
        self.network = NetworkMonitor(
            ping_target=self.config.ping_target,
            ping_interval_s=self.config.ping_interval_s,
            ping_timeout_ms=self.config.ping_timeout_ms,
        )
        self.system = SystemMonitor(cache_seconds=self.config.system_info_cache_s)
        self.processes = ProcessMonitor(gpu_pdh_min_interval_s=self.config.gpu_pdh_min_interval_s)
        self.activity = ActivityMonitor()

    def collect_snapshot(self) -> TelemetrySnapshot:
        cpu_m = self.cpu.collect()
        gpu_m = self.gpu.collect()
        mem_m = self.memory.collect()
        cool_m = self.cooling.collect()
        game_m = self.gaming.collect()
        net_m = self.network.collect()
        sys_m = self.system.collect(cpu_model=cpu_m.name, gpu_model=gpu_m.name)
        act_m = self.activity.collect()

        capabilities = {
            "is_admin": _is_admin(),
            "cpu_temp_available": cpu_m.temperature_c is not None,
            "cpu_power_available": cpu_m.power_watts is not None,
            "gpu_available": gpu_m.available,
            "gpu_power_available": gpu_m.power_watts is not None,
            "cooling_fans_available": cool_m.available,
            "fps_available": game_m.available,
        }

        return TelemetrySnapshot(
            timestamp=time.time(),
            cpu=cpu_m,
            gpu=gpu_m,
            memory=mem_m,
            cooling=cool_m,
            gaming=game_m,
            network=net_m,
            system=sys_m,
            activity=act_m,
            capabilities=capabilities,
        )

    def list_processes(
        self,
        search: str = "",
        sort_by: str = "cpu",
        limit: int | None = None,
        include_gpu: bool = True,
    ) -> list[ProcessEntry]:
        return self.processes.list_processes(
            search=search,
            sort_by=sort_by,
            limit=limit,
            include_gpu=include_gpu,
        )

    def get_process_detail(self, pid: int) -> ProcessEntry | None:
        return self.processes.get_process_detail(pid)

    def close(self) -> None:
        self.gaming.close()
        self.cpu.close()
        self.gpu.close()
        self.lhm.close()
