"""Typed data models for hardware, network, system, and process telemetry."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CpuMetrics:
    name: str
    utilization_percent: float | None = None
    temperature_c: float | None = None
    clock_mhz: float | None = None
    base_clock_mhz: float | None = None
    core_count: int = 0
    thread_count: int = 0
    per_thread_utilization: list[float] = field(default_factory=list)
    power_watts: float | None = None
    sources: dict[str, str] = field(default_factory=dict)


@dataclass
class GpuMetrics:
    name: str | None = None
    utilization_percent: float | None = None
    temperature_c: float | None = None
    hotspot_temperature_c: float | None = None
    clock_mhz: float | None = None
    memory_clock_mhz: float | None = None
    vram_used_mb: float | None = None
    vram_total_mb: float | None = None
    vram_utilization_percent: float | None = None
    power_watts: float | None = None
    driver_version: str | None = None
    available: bool = False
    sources: dict[str, str] = field(default_factory=dict)


@dataclass
class MemoryMetrics:
    total_gb: float = 0.0
    used_gb: float = 0.0
    available_gb: float = 0.0
    utilization_percent: float = 0.0


@dataclass
class CoolingMetrics:
    cpu_fan_rpm: int | None = None
    gpu_fan_rpm: int | None = None
    temperatures_c: dict[str, float] = field(default_factory=dict)
    available: bool = False
    source: str = "N/A"


@dataclass
class GamingMetrics:
    active_process: str | None = None
    current_fps: float | None = None
    avg_fps: float | None = None
    frame_time_ms: float | None = None
    one_percent_low_fps: float | None = None
    available: bool = False
    status_reason: str = "PresentMon inactive"


@dataclass
class NetworkInterfaceInfo:
    name: str
    is_up: bool
    speed_mbps: int | None
    ipv4_addresses: list[str]
    download_bps: float
    upload_bps: float
    total_downloaded_bytes: int
    total_uploaded_bytes: int


@dataclass
class NetworkMetrics:
    primary_interface: str | None = None
    ping_target: str | None = None
    ping_latency_ms: float | None = None
    download_bps: float = 0.0
    upload_bps: float = 0.0
    total_downloaded_bytes: int = 0
    total_uploaded_bytes: int = 0
    interfaces: list[NetworkInterfaceInfo] = field(default_factory=list)


@dataclass
class StorageVolumeInfo:
    device: str
    mountpoint: str
    filesystem: str
    total_gb: float
    used_gb: float
    free_gb: float
    utilization_percent: float


@dataclass
class SystemInfo:
    laptop_model: str
    manufacturer: str
    os_caption: str
    os_version: str
    cpu_model: str
    gpu_model: str
    ram_total_gb: float
    storage: list[StorageVolumeInfo] = field(default_factory=list)
    battery_percent: float | None = None
    battery_plugged: bool | None = None
    battery_charging_status: str = "N/A"
    uptime_seconds: int = 0
    power_mode: str = "N/A"


@dataclass
class ProcessEntry:
    pid: int
    app_name: str
    process_name: str
    cpu_percent: float
    memory_mb: float
    memory_percent: float
    gpu_percent: float | None
    status: str
    is_protected: bool
    protection_reason: str | None = None
    username: str | None = None
    exe_path: str | None = None
    num_threads: int | None = None


@dataclass
class ActivityState:
    state: str = "active"  # "active", "standby", "locked"
    is_locked: bool = False
    idle_seconds: float = 0.0
    locked_seconds: float = 0.0
    inactive_seconds: float = 0.0


@dataclass
class TelemetrySnapshot:
    timestamp: float
    cpu: CpuMetrics
    gpu: GpuMetrics
    memory: MemoryMetrics
    cooling: CoolingMetrics
    gaming: GamingMetrics
    network: NetworkMetrics
    system: SystemInfo
    activity: ActivityState = field(default_factory=ActivityState)
    capabilities: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
