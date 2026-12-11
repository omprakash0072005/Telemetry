"""Phase 5 & 6 tests for authenticated remote task termination, process protection, and power commands."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

LAPTOP_ROOT = Path(__file__).resolve().parents[2]
if str(LAPTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(LAPTOP_ROOT))

from laptop.backend.app import create_app
from laptop.commands.power_actions import build_power_command
from laptop.config.settings import MonitoringConfig, ServerConfig
from laptop.monitoring.aggregator import TelemetryAggregator
from laptop.security.auth import AuthManager


class TestRemoteCommands(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        state_path = Path(cls._tmp.name) / "auth_state.json"
        cls.executed_power_cmds: list[list[str]] = []

        def fake_power_runner(cmd: list[str]) -> int:
            cls.executed_power_cmds.append(cmd)
            return 0

        cls.auth = AuthManager(state_path=state_path, pin_ttl_seconds=120)
        cls.agg = TelemetryAggregator(MonitoringConfig())
        cls.app = create_app(
            monitoring_config=cls.agg.config,
            server_config=ServerConfig(enable_udp_discovery=False, auth_state_path=state_path),
            auth_manager=cls.auth,
            aggregator=cls.agg,
            power_runner=fake_power_runner,
        )
        cls.client_cm = TestClient(cls.app)
        cls.client = cls.client_cm.__enter__()

        pin, _ = cls.auth.start_pairing()
        res = cls.client.post("/api/auth/pair", json={"pin": pin, "device_name": "CommandTestPhone"})
        cls.headers = {"Authorization": f"Bearer {res.json()['token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client_cm.__exit__(None, None, None)
        cls.agg.close()
        cls._tmp.cleanup()

    def test_commands_require_auth(self) -> None:
        r1 = self.client.post("/api/commands/end-task", json={"pid": 999999, "confirmed": True})
        r2 = self.client.post("/api/commands/power", json={"action": "restart", "confirmed": True})
        self.assertEqual(r1.status_code, 401)
        self.assertEqual(r2.status_code, 401)

    def test_end_task_requires_confirmation_and_protects_critical_processes(self) -> None:
        unconfirmed = self.client.post(
            "/api/commands/end-task",
            headers=self.headers,
            json={"pid": 999999, "confirmed": False},
        )
        self.assertEqual(unconfirmed.status_code, 400)

        # Kernel PID 4 and current backend PID must be blocked
        import os
        for protected_pid in (4, os.getpid()):
            blocked = self.client.post(
                "/api/commands/end-task",
                headers=self.headers,
                json={"pid": protected_pid, "confirmed": True},
            )
            self.assertEqual(blocked.status_code, 403)

        # Any live critical process (e.g., explorer.exe or MemCompression) must also be blocked
        procs = self.agg.list_processes(limit=200, include_gpu=False)
        protected_live = [p for p in procs if p.is_protected and p.pid > 4]
        self.assertGreater(len(protected_live), 0)
        blocked_live = self.client.post(
            "/api/commands/end-task",
            headers=self.headers,
            json={"pid": protected_live[0].pid, "confirmed": True},
        )
        self.assertEqual(blocked_live.status_code, 403)

    def test_end_task_terminates_safe_user_child_process(self) -> None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            time.sleep(0.2)
            resp = self.client.post(
                "/api/commands/end-task",
                headers=self.headers,
                json={"pid": child.pid, "confirmed": True, "force": False},
            )
            self.assertEqual(resp.status_code, 200, resp.text)
            self.assertTrue(resp.json()["terminated"])
            rc = child.wait(timeout=3)
            self.assertIsNotNone(rc)
        finally:
            if child.poll() is None:
                child.kill()

    def test_power_commands_validation_and_allowlist(self) -> None:
        self.assertEqual(build_power_command("sleep", 2), ["powrprof.SetSuspendState", "sleep", "2"])
        self.assertEqual(build_power_command("restart", 5)[:3], ["shutdown", "/r", "/t"])
        self.assertEqual(build_power_command("shutdown", 10)[:3], ["shutdown", "/s", "/t"])

        # Arbitrary action rejected by Pydantic Literal validation
        bad = self.client.post(
            "/api/commands/power",
            headers=self.headers,
            json={"action": "format_disk", "confirmed": True},
        )
        self.assertEqual(bad.status_code, 422)

        # Unconfirmed rejected
        unconf = self.client.post(
            "/api/commands/power",
            headers=self.headers,
            json={"action": "sleep", "confirmed": False},
        )
        self.assertEqual(unconf.status_code, 400)

        # Confirmed sleep, restart & shutdown invoke allowlisted commands via injected runner
        self.executed_power_cmds.clear()
        ok_sl = self.client.post(
            "/api/commands/power",
            headers=self.headers,
            json={"action": "sleep", "confirmed": True, "delay_seconds": 2},
        )
        ok_r = self.client.post(
            "/api/commands/power",
            headers=self.headers,
            json={"action": "restart", "confirmed": True, "delay_seconds": 5},
        )
        ok_s = self.client.post(
            "/api/commands/power",
            headers=self.headers,
            json={"action": "shutdown", "confirmed": True, "delay_seconds": 15},
        )
        self.assertEqual(ok_sl.status_code, 200)
        self.assertEqual(ok_r.status_code, 200)
        self.assertEqual(ok_s.status_code, 200)
        self.assertEqual(self.executed_power_cmds[0], ["powrprof.SetSuspendState", "sleep", "2"])
        self.assertEqual(self.executed_power_cmds[1][:4], ["shutdown", "/r", "/t", "5"])
        self.assertEqual(self.executed_power_cmds[2][:4], ["shutdown", "/s", "/t", "15"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
