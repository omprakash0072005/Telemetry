"""Network monitoring collector: per-interface throughput, totals, and ping latency."""

from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import threading
import time

import psutil

from .models import NetworkInterfaceInfo, NetworkMetrics


def _detect_default_gateway() -> str | None:
    """Best-effort detection of IPv4 default gateway via Windows route print."""
    try:
        out = subprocess.check_output(
            ["route", "print", "0.0.0.0"],
            text=True,
            timeout=2,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] == "0.0.0.0" and parts[1] == "0.0.0.0":
                cand = parts[2]
                ipaddress.IPv4Address(cand)
                return cand
    except Exception:
        pass
    return None


def _ping_once_ms(target: str, timeout_ms: int = 1000) -> float | None:
    try:
        proc = subprocess.run(
            ["ping", "-n", "1", "-w", str(timeout_ms), target],
            capture_output=True,
            text=True,
            timeout=max(2.0, (timeout_ms / 1000.0) + 1.0),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if proc.returncode != 0:
            return None
        match = re.search(r"time[=<]\s*(\d+(?:\.\d+)?)\s*ms", proc.stdout, re.IGNORECASE)
        if match:
            return round(float(match.group(1)), 1)
    except Exception:
        pass
    return None


class NetworkMonitor:
    """Calculates real-time network speeds, cumulative totals, and ping latency."""

    def __init__(
        self,
        ping_target: str | None = None,
        ping_interval_s: float = 2.0,
        ping_timeout_ms: int = 1000,
    ) -> None:
        self._configured_ping_target = ping_target
        self._ping_interval_s = max(1.0, ping_interval_s)
        self._ping_timeout_ms = ping_timeout_ms

        self._prev_counters = psutil.net_io_counters(pernic=True)
        self._prev_ts = time.monotonic()
        self._lock = threading.Lock()

        self._cached_ping_target: str | None = ping_target
        self._cached_ping_ms: float | None = None
        self._last_ping_ts = 0.0
        self._ping_in_flight = False

    def _maybe_refresh_ping_async(self) -> tuple[str | None, float | None]:
        now = time.monotonic()
        if (now - self._last_ping_ts) < self._ping_interval_s or self._ping_in_flight:
            return self._cached_ping_target, self._cached_ping_ms

        self._ping_in_flight = True

        def _worker() -> None:
            try:
                target = self._configured_ping_target or _detect_default_gateway()
                latency = _ping_once_ms(target, self._ping_timeout_ms) if target else None
                self._cached_ping_target = target
                self._cached_ping_ms = latency
                self._last_ping_ts = time.monotonic()
            finally:
                self._ping_in_flight = False

        threading.Thread(target=_worker, daemon=True, name="lcc-ping").start()
        return self._cached_ping_target, self._cached_ping_ms

    def collect(self) -> NetworkMetrics:
        with self._lock:
            now = time.monotonic()
            dt = max(0.05, now - self._prev_ts)
            curr_counters = psutil.net_io_counters(pernic=True)
            stats = psutil.net_if_stats()
            addrs = psutil.net_if_addrs()

            interfaces: list[NetworkInterfaceInfo] = []
            total_dl_bps = 0.0
            total_ul_bps = 0.0
            total_dl_bytes = 0
            total_ul_bytes = 0
            primary_name: str | None = None
            best_score = -1.0

            for name, c in curr_counters.items():
                if "loopback" in name.lower():
                    continue
                prev = self._prev_counters.get(name)
                dl_bps = max(0.0, (c.bytes_recv - prev.bytes_recv) / dt) if prev else 0.0
                ul_bps = max(0.0, (c.bytes_sent - prev.bytes_sent) / dt) if prev else 0.0

                st = stats.get(name)
                is_up = bool(st.isup) if st else False
                speed_mbps = int(st.speed) if (st and st.speed > 0) else None

                ipv4s = [
                    a.address
                    for a in addrs.get(name, [])
                    if a.family == socket.AF_INET and not a.address.startswith("169.254.")
                ]

                info = NetworkInterfaceInfo(
                    name=name,
                    is_up=is_up,
                    speed_mbps=speed_mbps,
                    ipv4_addresses=ipv4s,
                    download_bps=round(dl_bps, 1),
                    upload_bps=round(ul_bps, 1),
                    total_downloaded_bytes=int(c.bytes_recv),
                    total_uploaded_bytes=int(c.bytes_sent),
                )
                interfaces.append(info)

                if is_up:
                    total_dl_bps += dl_bps
                    total_ul_bps += ul_bps
                    total_dl_bytes += int(c.bytes_recv)
                    total_ul_bytes += int(c.bytes_sent)

                    score = (1000.0 if ipv4s else 0.0) + dl_bps + ul_bps + (c.bytes_recv / 1e9)
                    if score > best_score:
                        best_score = score
                        primary_name = name

            self._prev_counters = curr_counters
            self._prev_ts = now

        ping_target, ping_ms = self._maybe_refresh_ping_async()

        interfaces.sort(key=lambda i: (not i.is_up, -(i.download_bps + i.upload_bps), i.name))
        return NetworkMetrics(
            primary_interface=primary_name,
            ping_target=ping_target,
            ping_latency_ms=ping_ms,
            download_bps=round(total_dl_bps, 1),
            upload_bps=round(total_ul_bps, 1),
            total_downloaded_bytes=total_dl_bytes,
            total_uploaded_bytes=total_ul_bytes,
            interfaces=interfaces,
        )
