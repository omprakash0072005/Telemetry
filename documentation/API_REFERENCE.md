# Telemetry API Reference

All endpoints except `/api/health` and `/api/auth/pair` require `Authorization: Bearer <token>` (or `X-Auth-Token: <token>`) and reject non-local/public IP addresses.

## REST Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | No | Server liveness and pairing status |
| `POST` | `/api/auth/pair` | No (PIN) | Exchange `{pin, device_name}` for bearer token |
| `GET` | `/api/auth/devices` | Yes | List paired devices |
| `DELETE` | `/api/auth/devices/{device_id}` | Yes | Revoke a paired device token |
| `GET` | `/api/telemetry` | Yes | Collect a fresh telemetry snapshot |
| `GET` | `/api/processes` | Yes | List processes (`search`, `sort_by=cpu\|memory\|name`, `limit`, `include_gpu`) |
| `GET` | `/api/processes/{pid}` | Yes | Fetch detailed info for one process |
| `POST` | `/api/monitoring/control` | Yes | `{action: "pause"\|"resume"\|"refresh"\|"set_interval", interval_ms}` |
| `GET` | `/api/connection/info` | Yes | Active LAN IPs, WS client count, and ADB USB status |
| `POST` | `/api/connection/usb/setup` | Yes | Run `adb reverse tcp:<PORT> tcp:<PORT>` |
| `POST` | `/api/commands/end-task` | Yes | `{pid, confirmed: true, force: false}` — blocked for protected Windows processes |
| `POST` | `/api/commands/power` | Yes | `{action: "sleep"\|"restart"\|"shutdown", confirmed: true, delay_seconds}` |

## WebSocket Endpoint

- `WS /ws/telemetry?token=<token>` (or `Authorization: Bearer <token>` header)
- **Server -> Client frames**:
  - `{"type": "telemetry", "interval_ms": 1000, "paused": false, "data": {...}}`
  - `{"type": "state", "timestamp": ..., "interval_ms": ..., "paused": ...}`
  - `{"type": "pong", "ts": ...}`
  - `{"type": "error", "detail": "..."}`
- **Client -> Server frames**:
  - `{"action": "ping", "ts": 123}`
  - `{"action": "pause"}` / `{"action": "resume"}` / `{"action": "refresh"}`
  - `{"action": "set_interval", "interval_ms": 500}` (`500–5000`)

## UDP Wi-Fi Discovery

- Laptop listens on the configured discovery UDP port (default `5051`) for payload `LCC_DISCOVER_V1`.
- Replies with JSON containing `service`, `hostname`, `model`, `port`, and `ips`.
