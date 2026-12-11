"""Configuration settings for Telemetry Windows backend."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import sys


IS_FROZEN = bool(getattr(sys, "frozen", False))
LAPTOP_DIR = Path(__file__).resolve().parent.parent
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", LAPTOP_DIR)) if IS_FROZEN else LAPTOP_DIR


def _resolve_frozen_data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    new_dir = base / "Telemetry"
    old_auth = base / "LaptopCommandCenter" / "config" / "auth_state.json"
    new_auth = new_dir / "config" / "auth_state.json"
    if old_auth.exists() and not new_auth.exists():
        try:
            new_auth.parent.mkdir(parents=True, exist_ok=True)
            new_auth.write_bytes(old_auth.read_bytes())
        except OSError:
            pass
    return new_dir


DATA_DIR = _resolve_frozen_data_dir() if IS_FROZEN else LAPTOP_DIR
VENDOR_DIR = BUNDLE_DIR / "vendor"
LHM_DIR = VENDOR_DIR / "lhm"
PRESENTMON_DIR = VENDOR_DIR / "presentmon"


def _load_local_overrides() -> dict[str, object]:
    candidates = [
        DATA_DIR / "config" / "local_config.json",
        Path(sys.executable).parent / "local_config.json" if IS_FROZEN else LAPTOP_DIR / "config" / "local_config.json",
    ]
    for path in candidates:
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
    return {}


_OVERRIDES = _load_local_overrides()


def _cfg_int(env_name: str, key: str, default: int) -> int:
    raw = os.environ.get(env_name)
    if raw is not None:
        try:
            return int(raw)
        except ValueError:
            pass
    val = _OVERRIDES.get(key)
    if isinstance(val, int):
        return val
    return default


def _cfg_bool(env_name: str, key: str, default: bool) -> bool:
    raw = os.environ.get(env_name)
    if raw is not None:
        return raw.strip().lower() in ("1", "true", "yes", "on")
    val = _OVERRIDES.get(key)
    if isinstance(val, bool):
        return val
    return default


DEFAULT_SERVER_PORT = _cfg_int("TELEMETRY_PORT", "server_port", 5050)
DEFAULT_DISCOVERY_PORT = _cfg_int("TELEMETRY_DISCOVERY_PORT", "discovery_udp_port", 5051)


@dataclass
class MonitoringConfig:
    """Controls sensor polling intervals, targets, and optional collectors."""

    default_interval_ms: int = 1000
    min_interval_ms: int = 500
    max_interval_ms: int = 5000

    # HP WMI (~160-230 ms per query) and disk/system metadata should not be queried at 500 ms.
    wmi_min_interval_s: float = 1.5
    system_info_cache_s: float = 10.0
    gpu_pdh_min_interval_s: float = 1.5

    # Ping target: None means auto-detect default gateway, falling back to configured host.
    ping_target: str | None = None
    ping_interval_s: float = 2.0
    ping_timeout_ms: int = 1000

    enable_lhm: bool = True
    enable_hp_wmi: bool = True
    enable_nvml: bool = True
    enable_presentmon: bool = False

    lhm_dir: Path = field(default_factory=lambda: LHM_DIR)
    presentmon_dir: Path = field(default_factory=lambda: PRESENTMON_DIR)

    def clamp_interval_ms(self, interval_ms: int) -> int:
        return max(self.min_interval_ms, min(self.max_interval_ms, int(interval_ms)))


@dataclass
class ServerConfig:
    """Network, security, discovery, and logging settings for the backend server."""

    host: str = "0.0.0.0"
    port: int = field(default_factory=lambda: DEFAULT_SERVER_PORT)
    discovery_udp_port: int = field(default_factory=lambda: DEFAULT_DISCOVERY_PORT)
    enable_udp_discovery: bool = field(default_factory=lambda: _cfg_bool("TELEMETRY_DISCOVERY", "enable_udp_discovery", True))
    auto_usb_reverse: bool = field(default_factory=lambda: _cfg_bool("TELEMETRY_USB_WATCH", "auto_usb_reverse", True))
    usb_poll_interval_s: float = 6.0
    local_only: bool = field(default_factory=lambda: _cfg_bool("TELEMETRY_LOCAL_ONLY", "local_only", True))
    pairing_pin_ttl_seconds: int = field(default_factory=lambda: _cfg_int("TELEMETRY_PIN_TTL", "pairing_pin_ttl_seconds", 300))
    auth_state_path: Path = field(default_factory=lambda: DATA_DIR / "config" / "auth_state.json")
    log_dir: Path = field(default_factory=lambda: DATA_DIR / "logs")
