"""Phase 3 tests for pairing, local IP guard, REST API, WebSocket streaming, UDP discovery, and ADB."""

from __future__ import annotations

import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest

from fastapi.testclient import TestClient

LAPTOP_ROOT = Path(__file__).resolve().parents[2]
if str(LAPTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(LAPTOP_ROOT))

from laptop.backend.app import create_app
from laptop.backend.discovery import DISCOVERY_REQUEST, LanDiscoveryResponder
from laptop.backend.usb_adb import UsbAdbWatcher, _parse_adb_devices, find_adb_executable, inspect_usb_adb
from laptop.config.settings import MonitoringConfig, ServerConfig
from laptop.monitoring.aggregator import TelemetryAggregator
from laptop.security.auth import AuthManager, PairingError, is_local_network_ip


class TestSecurityAndUsb(unittest.TestCase):
    def test_local_network_ip_guard(self) -> None:
        for ip in ("127.0.0.1", "192.168.1.42", "10.0.0.15", "172.16.2.8", "::1", "::ffff:192.168.1.10"):
            self.assertTrue(is_local_network_ip(ip), f"{ip} should be local")
        for ip in ("8.8.8.8", "1.1.1.1", "172.32.0.1", "not-an-ip", None):
            self.assertFalse(is_local_network_ip(ip), f"{ip} should be rejected")

    def test_pairing_lockout_and_hashed_storage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "auth_state.json"
            auth = AuthManager(state_path=state_path, pin_ttl_seconds=120)
            pin, _ = auth.start_pairing()

            # 5 bad attempts invalidate the PIN
            for _ in range(AuthManager.MAX_PIN_FAILURES):
                with self.assertRaises(PairingError):
                    auth.pair_with_pin("000000" if pin != "000000" else "999999", "BadPhone")
            self.assertFalse(auth.has_active_pin())

            # Fresh PIN pairs successfully and token is never written in plaintext
            pin2, _ = auth.start_pairing()
            dev, token = auth.pair_with_pin(pin2, "LeEco Le 2 X526")
            self.assertIsNotNone(auth.verify_token(token))
            self.assertNotIn(token, state_path.read_text(encoding="utf-8"))

            # Reloading from disk preserves token verification
            reloaded = AuthManager(state_path=state_path)
            self.assertIsNotNone(reloaded.verify_token(token))
            self.assertTrue(reloaded.revoke_device(dev.device_id))
            self.assertIsNone(reloaded.verify_token(token))

    def test_adb_detection_and_parser(self) -> None:
        parsed = _parse_adb_devices(
            "List of devices attached\n"
            "TESTSERIAL0001         device product:sample model:TestDevice device:dev\n"
            "TESTSERIAL0002         unauthorized\n"
        )
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0].state, "device")
        self.assertEqual(parsed[0].model, "TestDevice")
        self.assertEqual(parsed[1].state, "unauthorized")

        status = inspect_usb_adb(port=5050, setup_reverse=False)
        self.assertIsInstance(status.adb_available, bool)

        watcher = UsbAdbWatcher(port=5050, poll_interval_s=2.0)
        watcher.start()
        watcher.stop()


class TestDiscoveryAndApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        state_path = Path(cls._tmp.name) / "auth_state.json"
        cls.s_cfg = ServerConfig(
            port=5050,
            discovery_udp_port=0,
            enable_udp_discovery=False,
            auto_usb_reverse=False,
            auth_state_path=state_path,
        )
        cls.auth = AuthManager(state_path=state_path, pin_ttl_seconds=120)
        cls.agg = TelemetryAggregator(MonitoringConfig())
        cls.app = create_app(
            monitoring_config=cls.agg.config,
            server_config=cls.s_cfg,
            auth_manager=cls.auth,
            aggregator=cls.agg,
        )
        cls.client_cm = TestClient(cls.app)
        cls.client = cls.client_cm.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client_cm.__exit__(None, None, None)
        cls.agg.close()
        cls._tmp.cleanup()

    def test_udp_lan_discovery_responder(self) -> None:
        # Pick an ephemeral free UDP port
        probe_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe_sock.bind(("127.0.0.1", 0))
        udp_port = probe_sock.getsockname()[1]
        probe_sock.close()

        responder = LanDiscoveryResponder(udp_port=udp_port, api_port=5050, laptop_model="Test Laptop")
        responder.start()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(2.0)
                sock.sendto(DISCOVERY_REQUEST, ("127.0.0.1", udp_port))
                raw, _ = sock.recvfrom(2048)
                payload = json.loads(raw.decode("utf-8"))
                self.assertEqual(payload["service"], "laptop_command_center")
                self.assertEqual(payload["port"], 5050)
                self.assertEqual(payload["model"], "Test Laptop")
        finally:
            responder.stop()

    def test_rest_auth_telemetry_and_websocket(self) -> None:
        # Health works unauthenticated
        h = self.client.get("/api/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["status"], "ok")

        # Protected endpoints reject unauthenticated calls
        self.assertEqual(self.client.get("/api/telemetry").status_code, 401)
        self.assertEqual(self.client.get("/api/processes").status_code, 401)

        # Pair using generated PIN
        pin, _ = self.auth.start_pairing()
        bad_pair = self.client.post("/api/auth/pair", json={"pin": "111111" if pin != "111111" else "222222"})
        self.assertEqual(bad_pair.status_code, 403)

        good_pair = self.client.post("/api/auth/pair", json={"pin": pin, "device_name": "LeEco Le 2 X526"})
        self.assertEqual(good_pair.status_code, 200)
        token = good_pair.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Authenticated REST checks
        tel = self.client.get("/api/telemetry", headers=headers)
        self.assertEqual(tel.status_code, 200)
        self.assertIn("cpu", tel.json()["data"])
        self.assertIn("gpu", tel.json()["data"])

        procs = self.client.get("/api/processes?limit=10&sort_by=memory", headers=headers)
        self.assertEqual(procs.status_code, 200)
        self.assertGreater(procs.json()["count"], 0)

        conn_info = self.client.get("/api/connection/info", headers=headers)
        self.assertEqual(conn_info.status_code, 200)
        self.assertIn("usb_adb", conn_info.json())

        # Monitoring controls
        ctrl = self.client.post(
            "/api/monitoring/control",
            headers=headers,
            json={"action": "set_interval", "interval_ms": 500},
        )
        self.assertEqual(ctrl.status_code, 200)
        self.assertEqual(ctrl.json()["interval_ms"], 500)

        # WebSocket rejects invalid token
        with self.assertRaises(Exception):
            with self.client.websocket_connect("/ws/telemetry?token=invalid"):
                pass

        # Authenticated WebSocket receives live telemetry and responds to commands
        with self.client.websocket_connect(f"/ws/telemetry?token={token}") as ws:
            first = ws.receive_json()
            self.assertEqual(first["type"], "telemetry")
            self.assertIn("cpu", first["data"])

            ws.send_json({"action": "ping", "ts": 12345})
            pong = ws.receive_json()
            while pong.get("type") == "telemetry":
                pong = ws.receive_json()
            self.assertEqual(pong, {"type": "pong", "ts": 12345})

            ws.send_json({"action": "pause"})
            paused_evt = ws.receive_json()
            while paused_evt.get("type") == "telemetry":
                paused_evt = ws.receive_json()
            self.assertEqual(paused_evt["type"], "state")
            self.assertTrue(paused_evt["paused"])

            ws.send_json({"action": "resume"})
            resumed_evt = ws.receive_json()
            while resumed_evt.get("type") == "telemetry":
                resumed_evt = ws.receive_json()
            self.assertEqual(resumed_evt["type"], "state")
            self.assertFalse(resumed_evt["paused"])

            ws.send_json({"action": "refresh"})
            refreshed = ws.receive_json()
            while refreshed.get("type") != "telemetry":
                refreshed = ws.receive_json()
            self.assertEqual(refreshed["type"], "telemetry")

    def test_multi_phone_session_tracking_and_disconnect(self) -> None:
        pin1, _ = self.auth.start_pairing()
        p1 = self.client.post("/api/auth/pair", json={"pin": pin1, "device_name": "PhoneOne"}).json()
        pin2, _ = self.auth.start_pairing()
        p2 = self.client.post("/api/auth/pair", json={"pin": pin2, "device_name": "PhoneTwo"}).json()

        id1, tok1 = p1["device"]["device_id"], p1["token"]
        id2, tok2 = p2["device"]["device_id"], p2["token"]
        hub = self.app.state.hub

        with self.client.websocket_connect(f"/ws/telemetry?token={tok1}") as ws1:
            self.assertEqual(ws1.receive_json()["type"], "telemetry")
            with self.client.websocket_connect(f"/ws/telemetry?token={tok2}") as ws2:
                self.assertEqual(ws2.receive_json()["type"], "telemetry")
                sessions = hub.get_connected_sessions_snapshot()
                self.assertIn(id1, sessions)
                self.assertIn(id2, sessions)
                self.assertEqual(sessions[id1][0]["device_name"], "PhoneOne")
                self.assertEqual(sessions[id2][0]["device_name"], "PhoneTwo")

                # Disconnect only PhoneOne via hub; PhoneTwo stays connected
                hub.disconnect_device_threadsafe(id1, code=1000, reason="Test disconnect")
                import time as _time
                for _ in range(20):
                    if id1 not in hub.get_connected_sessions_snapshot():
                        break
                    _time.sleep(0.05)
                self.assertNotIn(id1, hub.get_connected_sessions_snapshot())
                self.assertIn(id2, hub.get_connected_sessions_snapshot())

                ws2.send_json({"action": "ping", "ts": 77})
                msg = ws2.receive_json()
                self.assertIn(msg["type"], ("telemetry", "pong"))

                # Remove PhoneTwo via REST -> revokes token & closes WS
                del_res = self.client.delete(
                    f"/api/auth/devices/{id2}",
                    headers={"Authorization": f"Bearer {tok1}"},
                )
                self.assertEqual(del_res.status_code, 200)
                self.assertIsNone(self.auth.verify_token(tok2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
