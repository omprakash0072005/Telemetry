"""Local Wi-Fi LAN IP enumeration and UDP broadcast discovery responder."""

from __future__ import annotations

import json
import platform
import socket
import threading

import psutil


DISCOVERY_REQUEST = b"LCC_DISCOVER_V1"


def _adapter_priority(if_name: str) -> tuple[int, str]:
    lower = if_name.lower()
    if any(v in lower for v in ("vmware", "vmnet", "virtual", "vethernet", "hyper-v", "wsl")):
        return (2, lower)
    if "wi-fi" in lower or "wifi" in lower or "wlan" in lower:
        return (0, lower)
    return (1, lower)


def get_local_lan_ips() -> list[dict[str, str]]:
    """Return active non-loopback, non-APIPA IPv4 interfaces prioritized by physical LAN."""
    stats = psutil.net_if_stats()
    addrs = psutil.net_if_addrs()
    results: list[dict[str, str]] = []
    for if_name, addr_list in addrs.items():
        if "loopback" in if_name.lower():
            continue
        st = stats.get(if_name)
        if not st or not st.isup:
            continue
        for addr in addr_list:
            if addr.family == socket.AF_INET and not addr.address.startswith("169.254."):
                results.append({"interface": if_name, "ip": addr.address})
    results.sort(key=lambda item: _adapter_priority(item["interface"]))
    return results


class LanDiscoveryResponder:
    """Listens on UDP port for local LAN discovery probes and replies with endpoint info."""

    def __init__(
        self,
        udp_port: int,
        api_port: int,
        laptop_model: str = "Windows Laptop",
    ) -> None:
        self._udp_port = udp_port
        self._api_port = api_port
        self._laptop_model = laptop_model
        self._stop_event = threading.Event()
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", self._udp_port))
        sock.settimeout(0.5)
        self._sock = sock
        self._thread = threading.Thread(target=self._serve_loop, daemon=True, name="lcc-udp-discovery")
        self._thread.start()

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop_event.is_set():
            try:
                data, addr = self._sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break

            if data.strip() != DISCOVERY_REQUEST:
                continue

            payload = json.dumps(
                {
                    "service": "laptop_command_center",
                    "version": "1.0",
                    "hostname": platform.node(),
                    "model": self._laptop_model,
                    "port": self._api_port,
                    "ips": [item["ip"] for item in get_local_lan_ips()],
                }
            ).encode("utf-8")
            try:
                self._sock.sendto(payload, addr)
            except OSError:
                continue

    def stop(self) -> None:
        self._stop_event.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
