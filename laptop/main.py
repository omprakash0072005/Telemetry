"""Entry point for the Laptop Command Center Windows monitoring & control server."""

from __future__ import annotations

import argparse
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys

import uvicorn

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from laptop.backend.app import create_app
from laptop.backend.discovery import get_local_lan_ips
from laptop.backend.usb_adb import inspect_usb_adb
from laptop.config.settings import DEFAULT_SERVER_PORT, MonitoringConfig, ServerConfig
from laptop.security.auth import AuthManager


def _ensure_std_streams() -> None:
    """Prevent crashes when launched silently under pythonw.exe (stdout/stderr are None)."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _configure_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "command_center.log"
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not root.handlers:
        if sys.stdout is not None and not getattr(sys.stdout, "closed", False):
            console = logging.StreamHandler(sys.stdout)
            console.setFormatter(fmt)
            root.addHandler(console)
        file_handler = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)


def main(argv: list[str] | None = None) -> None:
    _ensure_std_streams()

    parser = argparse.ArgumentParser(description="Telemetry Windows Server")
    parser.add_argument("--port", type=int, default=DEFAULT_SERVER_PORT, help="HTTP/WebSocket server port")
    parser.add_argument("--pair", action="store_true", help="Generate and print a new 6-digit pairing PIN")
    parser.add_argument("--usb", action="store_true", help="Setup ADB reverse tunnel immediately at startup")
    parser.add_argument("--no-usb-watch", action="store_true", help="Disable automatic USB ADB tunnel watcher")
    parser.add_argument("--no-discovery", action="store_true", help="Disable UDP LAN discovery responder")
    args = parser.parse_args(argv)

    s_cfg = ServerConfig(
        port=args.port,
        enable_udp_discovery=not args.no_discovery,
        auto_usb_reverse=not args.no_usb_watch,
    )
    m_cfg = MonitoringConfig()
    _configure_logging(s_cfg.log_dir)

    auth = AuthManager(state_path=s_cfg.auth_state_path, pin_ttl_seconds=s_cfg.pairing_pin_ttl_seconds)
    paired_devices = auth.list_devices()

    print("=== Telemetry Backend ===")
    lan_ips = get_local_lan_ips()
    if lan_ips:
        for item in lan_ips:
            print(f"Wi-Fi / LAN ({item['interface']}): http://{item['ip']}:{s_cfg.port}")
    else:
        print(f"Localhost only: http://127.0.0.1:{s_cfg.port}")

    if args.usb:
        usb_info = inspect_usb_adb(port=s_cfg.port, setup_reverse=True)
        print(f"USB ADB: {usb_info.message}")

    if args.pair or not paired_devices:
        pin, _ = auth.start_pairing()
        print(f"\n>>> PAIRING PIN (valid {s_cfg.pairing_pin_ttl_seconds}s): {pin} <<<\n")
    else:
        print(f"Paired devices: {len(paired_devices)} (run with --pair to generate a new pairing PIN)")

    app = create_app(monitoring_config=m_cfg, server_config=s_cfg, auth_manager=auth)
    uvicorn.run(app, host=s_cfg.host, port=s_cfg.port, log_level="info", log_config=None, access_log=False)


if __name__ == "__main__":
    main()
