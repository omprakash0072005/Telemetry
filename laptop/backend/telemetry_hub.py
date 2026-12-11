"""Shared WebSocket telemetry hub supporting pause/resume, interval updates, and single-sampler fanout."""

from __future__ import annotations

import asyncio
import copy
import time
from typing import Any

from fastapi import WebSocket

from laptop.monitoring.aggregator import TelemetryAggregator


class TelemetryHub:
    """Broadcasts live telemetry snapshots to connected WebSocket clients cleanly."""

    def __init__(self, aggregator: TelemetryAggregator) -> None:
        self._aggregator = aggregator
        self._clients: dict[WebSocket, dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._interval_ms: int = aggregator.config.default_interval_ms
        self._paused: bool = False
        self._wake_event: asyncio.Event | None = None
        self._loop_task: asyncio.Task[None] | None = None
        self._latest_snapshot: dict[str, Any] | None = None
        self._last_broadcast_ts: float = 0.0

    @property
    def interval_ms(self) -> int:
        return self._interval_ms

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        if self._wake_event is None:
            self._wake_event = asyncio.Event()
        if self._loop_task is None or self._loop_task.done():
            self._loop_task = asyncio.create_task(self._broadcast_loop(), name="lcc-telemetry-hub")

    async def stop(self) -> None:
        if self._loop_task is not None:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
            self._loop_task = None
        async with self._lock:
            for ws in list(self._clients.keys()):
                try:
                    await ws.close(code=1001)
                except Exception:
                    pass
            self._clients.clear()

    async def register(
        self,
        ws: WebSocket,
        device_id: str = "unknown",
        device_name: str = "Android Device",
        client_ip: str | None = None,
    ) -> None:
        async with self._lock:
            self._clients[ws] = {
                "device_id": device_id,
                "device_name": device_name,
                "client_ip": client_ip or "unknown",
                "transport": "USB" if client_ip in ("127.0.0.1", "::1") else "Wi-Fi",
                "connected_at": time.time(),
            }
        if self._wake_event is not None:
            self._wake_event.set()

    async def unregister(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.pop(ws, None)

    def get_connected_sessions_snapshot(self) -> dict[str, list[dict[str, Any]]]:
        """Thread-safe snapshot of active WebSocket sessions grouped by device_id."""
        grouped: dict[str, list[dict[str, Any]]] = {}
        for info in list(self._clients.values()):
            dev_id = str(info.get("device_id", "unknown"))
            grouped.setdefault(dev_id, []).append(copy.deepcopy(info))
        return grouped

    async def disconnect_device(
        self, device_id: str, code: int = 1000, reason: str = "Disconnected by laptop"
    ) -> int:
        async with self._lock:
            targets = [ws for ws, info in self._clients.items() if info.get("device_id") == device_id]
        closed = 0
        for ws in targets:
            try:
                await ws.close(code=code, reason=reason)
                closed += 1
            except Exception:
                pass
            async with self._lock:
                self._clients.pop(ws, None)
        return closed

    def disconnect_device_threadsafe(
        self, device_id: str, code: int = 1000, reason: str = "Disconnected by laptop"
    ) -> None:
        if self._loop is not None and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(
                self.disconnect_device(device_id, code=code, reason=reason),
                self._loop,
            )

    def set_interval_ms(self, interval_ms: int) -> int:
        self._interval_ms = self._aggregator.config.clamp_interval_ms(interval_ms)
        if self._wake_event is not None:
            self._wake_event.set()
        return self._interval_ms

    def set_paused(self, paused: bool) -> bool:
        self._paused = bool(paused)
        if self._wake_event is not None:
            self._wake_event.set()
        return self._paused

    async def collect_fresh_dict(self) -> dict[str, Any]:
        snap = await asyncio.to_thread(self._aggregator.collect_snapshot)
        data = snap.to_dict()
        self._latest_snapshot = data
        self._last_broadcast_ts = time.monotonic()
        return data

    async def broadcast_state_event(self) -> None:
        msg = {
            "type": "state",
            "timestamp": time.time(),
            "interval_ms": self._interval_ms,
            "paused": self._paused,
        }
        await self._send_to_all(msg)

    async def broadcast_power_event(self, action: str, delay_seconds: int) -> None:
        await self._send_to_all(
            {
                "type": "power_event",
                "action": action,
                "delay_seconds": delay_seconds,
                "timestamp": time.time(),
            }
        )

    async def trigger_refresh(self) -> dict[str, Any]:
        data = await self.collect_fresh_dict()
        await self._send_to_all(
            {
                "type": "telemetry",
                "interval_ms": self._interval_ms,
                "paused": self._paused,
                "data": data,
            }
        )
        return data

    async def _send_to_all(self, payload: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._clients.keys())
        if not targets:
            return
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._clients.pop(ws, None)

    async def _broadcast_loop(self) -> None:
        assert self._wake_event is not None
        while True:
            self._wake_event.clear()
            if self._clients and not self._paused:
                interval_s = self._interval_ms / 1000.0
                elapsed = time.monotonic() - self._last_broadcast_ts
                if elapsed >= interval_s * 0.85:
                    data = await self.collect_fresh_dict()
                    await self._send_to_all(
                        {
                            "type": "telemetry",
                            "interval_ms": self._interval_ms,
                            "paused": self._paused,
                            "data": data,
                        }
                    )
                    timeout_s = interval_s
                else:
                    timeout_s = max(0.05, interval_s - elapsed)
            else:
                timeout_s = 1.0

            try:
                await asyncio.wait_for(self._wake_event.wait(), timeout=timeout_s)
            except asyncio.TimeoutError:
                continue
