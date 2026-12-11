"""Phase 6 stability & reconnection soak tests over live Uvicorn TCP + WebSocket."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest

import httpx
import uvicorn
import websockets

LAPTOP_ROOT = Path(__file__).resolve().parents[2]
if str(LAPTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(LAPTOP_ROOT))

from laptop.backend.app import create_app
from laptop.config.settings import MonitoringConfig, ServerConfig
from laptop.security.auth import AuthManager


class TestStabilityAndRecovery(unittest.TestCase):
    def test_sustained_500ms_stream_and_reconnect_recovery(self) -> None:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "auth_state.json"
            s_cfg = ServerConfig(
                host="127.0.0.1",
                port=port,
                enable_udp_discovery=False,
                auth_state_path=state_path,
            )
            auth = AuthManager(state_path=state_path)
            pin, _ = auth.start_pairing()
            app = create_app(MonitoringConfig(default_interval_ms=500), s_cfg, auth)

            config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
            server = uvicorn.Server(config)
            thread = threading.Thread(target=server.run, daemon=True)
            thread.start()
            try:
                for _ in range(50):
                    if server.started:
                        break
                    time.sleep(0.1)
                self.assertTrue(server.started)

                r = httpx.post(
                    f"http://127.0.0.1:{port}/api/auth/pair",
                    json={"pin": pin, "device_name": "SoakTestPhone"},
                )
                self.assertEqual(r.status_code, 200)
                token = r.json()["token"]

                async def run_soak() -> None:
                    uri = f"ws://127.0.0.1:{port}/ws/telemetry?token={token}"
                    frames = 0
                    # Session 1: stream >= 5 frames at 500ms interval, then drop socket
                    async with websockets.connect(uri) as ws:
                        while frames < 5:
                            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=3.0))
                            if msg["type"] == "telemetry":
                                frames += 1
                                self.assertIn("cpu", msg["data"])
                                self.assertIn("memory", msg["data"])

                    # Session 2: reconnect using same persisted token after abrupt drop
                    async with websockets.connect(uri) as ws2:
                        msg = json.loads(await asyncio.wait_for(ws2.recv(), timeout=3.0))
                        self.assertEqual(msg["type"], "telemetry")

                asyncio.run(run_soak())
            finally:
                server.should_exit = True
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
