"""Phase 2 integration and unit tests for Windows monitoring & process protection."""

from __future__ import annotations

from pathlib import Path
import sys
import time
import unittest

LAPTOP_ROOT = Path(__file__).resolve().parents[2]
if str(LAPTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(LAPTOP_ROOT))

from laptop.config.settings import MonitoringConfig
from laptop.monitoring.aggregator import TelemetryAggregator
from laptop.security.process_guard import assess_process_protection


class TestMonitoringModules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.aggregator = TelemetryAggregator(MonitoringConfig())
        # Allow background ping thread and psutil deltas a brief window to settle.
        cls.aggregator.collect_snapshot()
        time.sleep(0.6)
        cls.snapshot = cls.aggregator.collect_snapshot()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.aggregator.close()

    def test_cpu_metrics_real(self) -> None:
        cpu = self.snapshot.cpu
        self.assertIn("i7-7700HQ", cpu.name)
        self.assertEqual(cpu.core_count, 4)
        self.assertEqual(cpu.thread_count, 8)
        self.assertEqual(len(cpu.per_thread_utilization), 8)
        self.assertIsNotNone(cpu.utilization_percent)
        self.assertGreaterEqual(cpu.utilization_percent, 0.0)
        self.assertLessEqual(cpu.utilization_percent, 100.0)
        self.assertIsNotNone(cpu.clock_mhz)
        self.assertGreater(cpu.clock_mhz, 200.0)
        # Temperature should come from HP WMI or LHM, never fabricated.
        if cpu.temperature_c is not None:
            self.assertGreater(cpu.temperature_c, 15.0)
            self.assertLess(cpu.temperature_c, 115.0)

    def test_gpu_metrics_real(self) -> None:
        gpu = self.snapshot.gpu
        self.assertTrue(gpu.available)
        self.assertIn("Quadro M2200", gpu.name or "")
        self.assertIsNotNone(gpu.vram_total_mb)
        self.assertGreater(gpu.vram_total_mb, 3500.0)
        self.assertIsNotNone(gpu.temperature_c)
        self.assertIsNotNone(gpu.utilization_percent)
        # Quadro M2200 does not support NVML power reading -> must be None, not 0.0.
        self.assertIsNone(gpu.power_watts)

    def test_memory_and_cooling_metrics(self) -> None:
        mem = self.snapshot.memory
        self.assertGreater(mem.total_gb, 7.0)
        self.assertGreater(mem.used_gb, 0.5)
        self.assertGreater(mem.available_gb, 0.1)

        cool = self.snapshot.cooling
        self.assertTrue(cool.available)
        self.assertEqual(cool.source, "hp_wmi")
        self.assertIsNotNone(cool.cpu_fan_rpm)
        self.assertIsNotNone(cool.gpu_fan_rpm)

    def test_network_and_system_metrics(self) -> None:
        net = self.snapshot.network
        self.assertGreater(len(net.interfaces), 0)
        self.assertGreaterEqual(net.total_downloaded_bytes, 0)
        self.assertGreaterEqual(net.total_uploaded_bytes, 0)

        sys_info = self.snapshot.system
        self.assertIn("ZBook", sys_info.laptop_model)
        self.assertGreater(len(sys_info.storage), 0)
        self.assertGreater(sys_info.uptime_seconds, 0)
        self.assertIsNotNone(sys_info.battery_percent)

        act = self.snapshot.activity
        self.assertIn(act.state, ("active", "standby", "locked"))
        self.assertIsInstance(act.is_locked, bool)
        self.assertGreaterEqual(act.idle_seconds, 0.0)
        self.assertGreaterEqual(act.inactive_seconds, 0.0)

    def test_gaming_metrics_disabled_cleanly(self) -> None:
        game = self.snapshot.gaming
        self.assertFalse(game.available)
        self.assertIsNone(game.current_fps)
        self.assertIsNone(game.frame_time_ms)

    def test_process_monitoring_and_protection(self) -> None:
        procs = self.aggregator.list_processes(sort_by="memory", limit=25)
        self.assertGreater(len(procs), 5)
        # Verify memory sort descending
        mems = [p.memory_mb for p in procs]
        self.assertEqual(mems, sorted(mems, reverse=True))

        # Critical Windows processes must be marked protected
        for name in ("csrss.exe", "lsass.exe", "services.exe", "svchost.exe", "explorer.exe", "MemCompression"):
            protected, reason = assess_process_protection(pid=500, process_name=name)
            self.assertTrue(protected, f"{name} should be protected")
            self.assertIsNotNone(reason)

        # Normal user app must not be marked protected
        protected, _ = assess_process_protection(
            pid=4242,
            process_name="notepad.exe",
            exe_path=r"C:\Windows\System32\notepad.exe",
            username=r"LAPTOP\User",
        )
        self.assertFalse(protected)

        # Single-process detail lookup works on first returned process
        detail = self.aggregator.get_process_detail(procs[0].pid)
        self.assertIsNotNone(detail)
        self.assertEqual(detail.pid, procs[0].pid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
