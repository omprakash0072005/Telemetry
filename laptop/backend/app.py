"""FastAPI REST & WebSocket server for Laptop Command Center."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict
import logging
from typing import Any, Callable, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from laptop.commands.power_actions import execute_power_action
from laptop.commands.task_actions import (
    CommandBlockedError,
    CommandValidationError,
    ProcessNotFoundError,
    end_task,
)
from laptop.config.settings import MonitoringConfig, ServerConfig
from laptop.monitoring.aggregator import TelemetryAggregator
from laptop.security.auth import AuthManager, PairedDevice, PairingError, is_local_network_ip
from .discovery import LanDiscoveryResponder, get_local_lan_ips
from .telemetry_hub import TelemetryHub
from .usb_adb import UsbAdbWatcher, inspect_usb_adb


logger = logging.getLogger("lcc.backend")


class PairRequest(BaseModel):
    pin: str = Field(..., min_length=4, max_length=12)
    device_name: str = Field(default="LeEco Le 2 X526", max_length=64)


class MonitoringControlRequest(BaseModel):
    action: Literal["pause", "resume", "refresh", "set_interval"]
    interval_ms: int | None = Field(default=None, ge=500, le=5000)


class UsbConnectRequest(BaseModel):
    setup_reverse: bool = True


class EndTaskRequest(BaseModel):
    pid: int = Field(..., ge=1)
    confirmed: bool = False
    force: bool = False


class PowerCommandRequest(BaseModel):
    action: Literal["sleep", "restart", "shutdown"]
    confirmed: bool = False
    delay_seconds: int = Field(default=5, ge=0, le=60)


def _extract_bearer_token(authorization: str | None, x_auth_token: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    if x_auth_token:
        return x_auth_token.strip()
    return None


def create_app(
    monitoring_config: MonitoringConfig | None = None,
    server_config: ServerConfig | None = None,
    auth_manager: AuthManager | None = None,
    aggregator: TelemetryAggregator | None = None,
    power_runner: Callable[[list[str]], int] | None = None,
) -> FastAPI:
    m_cfg = monitoring_config or MonitoringConfig()
    s_cfg = server_config or ServerConfig()
    auth = auth_manager or AuthManager(
        state_path=s_cfg.auth_state_path,
        pin_ttl_seconds=s_cfg.pairing_pin_ttl_seconds,
    )
    owns_aggregator = aggregator is None
    agg = aggregator or TelemetryAggregator(m_cfg)
    hub = TelemetryHub(agg)

    discovery: LanDiscoveryResponder | None = None
    if s_cfg.enable_udp_discovery:
        discovery = LanDiscoveryResponder(
            udp_port=s_cfg.discovery_udp_port,
            api_port=s_cfg.port,
            laptop_model=agg.system.collect(agg.cpu._cpu_name, agg.gpu._gpu_name).laptop_model,
        )

    usb_watcher: UsbAdbWatcher | None = None
    if s_cfg.auto_usb_reverse:
        usb_watcher = UsbAdbWatcher(port=s_cfg.port, poll_interval_s=s_cfg.usb_poll_interval_s)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        hub.start()
        if discovery is not None:
            try:
                discovery.start()
                logger.info("UDP LAN discovery listening on port %s", s_cfg.discovery_udp_port)
            except OSError as exc:
                logger.warning("UDP discovery disabled (%s)", exc)
        if usb_watcher is not None:
            usb_watcher.start()
        try:
            yield
        finally:
            if usb_watcher is not None:
                usb_watcher.stop()
            if discovery is not None:
                discovery.stop()
            await hub.stop()
            if owns_aggregator:
                agg.close()

    app = FastAPI(
        title="Telemetry API",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.auth = auth
    app.state.aggregator = agg
    app.state.hub = hub
    app.state.server_config = s_cfg

    @app.middleware("http")
    async def enforce_local_network(request: Request, call_next):
        if s_cfg.local_only:
            client_host = request.client.host if request.client else None
            if not is_local_network_ip(client_host):
                logger.warning("Rejected non-local HTTP request from %s", client_host)
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={"detail": "Access restricted to local network and USB loopback."},
                )
        return await call_next(request)

    def require_device(
        authorization: str | None = Header(default=None),
        x_auth_token: str | None = Header(default=None),
    ) -> PairedDevice:
        token = _extract_bearer_token(authorization, x_auth_token)
        dev = auth.verify_token(token)
        if dev is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing authentication token.",
            )
        return dev

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "LaptopCommandCenter",
            "version": "0.3.0",
            "requires_auth": True,
            "pairing_active": auth.has_active_pin(),
            "paired_device_count": len(auth.list_devices()),
        }

    @app.post("/api/auth/pair")
    async def pair_device(payload: PairRequest) -> dict[str, Any]:
        try:
            dev, token = auth.pair_with_pin(payload.pin, payload.device_name)
        except PairingError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
        logger.info("Paired new device %s (%s)", dev.device_name, dev.device_id)
        return {
            "device": dev.public_info(),
            "token": token,
            "ws_path": "/ws/telemetry",
            "default_interval_ms": hub.interval_ms,
        }

    @app.get("/api/auth/devices")
    async def list_devices(_dev: PairedDevice = Depends(require_device)) -> dict[str, Any]:
        return {"devices": auth.list_devices()}

    @app.delete("/api/auth/devices/{device_id}")
    async def revoke_device(
        device_id: str,
        _dev: PairedDevice = Depends(require_device),
    ) -> dict[str, Any]:
        if not auth.revoke_device(device_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
        await hub.disconnect_device(device_id, code=4401, reason="Device unpaired")
        return {"revoked": True, "device_id": device_id}

    @app.get("/api/telemetry")
    async def get_telemetry(_dev: PairedDevice = Depends(require_device)) -> dict[str, Any]:
        data = await hub.collect_fresh_dict()
        return {
            "interval_ms": hub.interval_ms,
            "paused": hub.paused,
            "data": data,
        }

    @app.get("/api/processes")
    async def get_processes(
        search: str = Query(default="", max_length=80),
        sort_by: Literal["cpu", "memory", "name"] = Query(default="cpu"),
        limit: int = Query(default=100, ge=1, le=500),
        include_gpu: bool = Query(default=True),
        _dev: PairedDevice = Depends(require_device),
    ) -> dict[str, Any]:
        entries = await asyncio.to_thread(
            agg.list_processes,
            search=search,
            sort_by=sort_by,
            limit=limit,
            include_gpu=include_gpu,
        )
        return {"count": len(entries), "processes": [asdict(p) for p in entries]}

    @app.get("/api/processes/{pid}")
    async def get_process_detail(
        pid: int,
        _dev: PairedDevice = Depends(require_device),
    ) -> dict[str, Any]:
        entry = await asyncio.to_thread(agg.get_process_detail, pid)
        if entry is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Process not found.")
        return {"process": asdict(entry)}

    @app.post("/api/monitoring/control")
    async def control_monitoring(
        payload: MonitoringControlRequest,
        _dev: PairedDevice = Depends(require_device),
    ) -> dict[str, Any]:
        if payload.action == "pause":
            hub.set_paused(True)
            await hub.broadcast_state_event()
            return {"status": "paused", "paused": hub.paused, "interval_ms": hub.interval_ms}
        if payload.action == "resume":
            hub.set_paused(False)
            await hub.broadcast_state_event()
            return {"status": "running", "paused": hub.paused, "interval_ms": hub.interval_ms}
        if payload.action == "set_interval":
            if payload.interval_ms is None:
                raise HTTPException(status_code=400, detail="interval_ms is required for set_interval.")
            updated = hub.set_interval_ms(payload.interval_ms)
            await hub.broadcast_state_event()
            return {"status": "updated", "paused": hub.paused, "interval_ms": updated}
        data = await hub.trigger_refresh()
        return {"status": "refreshed", "paused": hub.paused, "interval_ms": hub.interval_ms, "data": data}

    @app.get("/api/connection/info")
    async def connection_info(_dev: PairedDevice = Depends(require_device)) -> dict[str, Any]:
        usb_status = await asyncio.to_thread(inspect_usb_adb, port=s_cfg.port, setup_reverse=False)
        return {
            "port": s_cfg.port,
            "discovery_udp_port": s_cfg.discovery_udp_port if s_cfg.enable_udp_discovery else None,
            "lan_interfaces": get_local_lan_ips(),
            "ws_clients": hub.client_count,
            "interval_ms": hub.interval_ms,
            "paused": hub.paused,
            "usb_adb": usb_status.to_dict(),
        }

    @app.post("/api/connection/usb/setup")
    async def setup_usb_tunnel(
        payload: UsbConnectRequest,
        _dev: PairedDevice = Depends(require_device),
    ) -> dict[str, Any]:
        usb_status = await asyncio.to_thread(
            inspect_usb_adb,
            port=s_cfg.port,
            setup_reverse=payload.setup_reverse,
        )
        return {"usb_adb": usb_status.to_dict()}

    @app.post("/api/commands/end-task")
    async def command_end_task(
        payload: EndTaskRequest,
        dev: PairedDevice = Depends(require_device),
    ) -> dict[str, Any]:
        try:
            result = await asyncio.to_thread(
                end_task,
                pid=payload.pid,
                confirmed=payload.confirmed,
                force=payload.force,
                actor_device=f"{dev.device_name} ({dev.device_id})",
            )
            return asdict(result)
        except CommandValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except ProcessNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except CommandBlockedError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    @app.post("/api/commands/power")
    async def command_power(
        payload: PowerCommandRequest,
        dev: PairedDevice = Depends(require_device),
    ) -> dict[str, Any]:
        try:
            result = await asyncio.to_thread(
                execute_power_action,
                action=payload.action,
                confirmed=payload.confirmed,
                delay_seconds=payload.delay_seconds,
                actor_device=f"{dev.device_name} ({dev.device_id})",
                runner=power_runner,
            )
            await hub.broadcast_power_event(result.action, result.delay_seconds)
            return asdict(result)
        except CommandValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    @app.websocket("/ws/telemetry")
    async def ws_telemetry(websocket: WebSocket) -> None:
        client_host = websocket.client.host if websocket.client else None
        if s_cfg.local_only and not is_local_network_ip(client_host):
            await websocket.close(code=1008, reason="Local network only")
            return

        token = websocket.query_params.get("token") or _extract_bearer_token(
            websocket.headers.get("authorization"),
            websocket.headers.get("x-auth-token"),
        )
        dev = auth.verify_token(token)
        if dev is None:
            await websocket.close(code=4401, reason="Unauthorized")
            return

        await websocket.accept()
        logger.info("WebSocket connected: %s (%s)", dev.device_name, client_host)

        try:
            initial = await hub.collect_fresh_dict()
            await websocket.send_json(
                {
                    "type": "telemetry",
                    "interval_ms": hub.interval_ms,
                    "paused": hub.paused,
                    "data": initial,
                }
            )
            await hub.register(
                websocket,
                device_id=dev.device_id,
                device_name=dev.device_name,
                client_ip=client_host,
            )
            while True:
                msg = await websocket.receive_json()
                if not isinstance(msg, dict):
                    await websocket.send_json({"type": "error", "detail": "Invalid JSON command."})
                    continue
                cmd = msg.get("action")
                if cmd == "ping":
                    await websocket.send_json({"type": "pong", "ts": msg.get("ts")})
                elif cmd == "pause":
                    hub.set_paused(True)
                    await hub.broadcast_state_event()
                elif cmd == "resume":
                    hub.set_paused(False)
                    await hub.broadcast_state_event()
                elif cmd == "refresh":
                    await hub.trigger_refresh()
                elif cmd == "set_interval":
                    raw_ms = msg.get("interval_ms")
                    if isinstance(raw_ms, (int, float)):
                        hub.set_interval_ms(int(raw_ms))
                        await hub.broadcast_state_event()
                    else:
                        await websocket.send_json({"type": "error", "detail": "Invalid interval_ms."})
                else:
                    await websocket.send_json({"type": "error", "detail": f"Unsupported action: {cmd}"})
        except (WebSocketDisconnect, RuntimeError):
            logger.info("WebSocket disconnected: %s", dev.device_name)
        except Exception as exc:
            if "disconnect" in type(exc).__name__.lower() or "closed" in str(exc).lower():
                logger.info("WebSocket closed: %s", dev.device_name)
            else:
                raise
        finally:
            await hub.unregister(websocket)

    return app
