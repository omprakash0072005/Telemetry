"""RAM monitoring collector."""

from __future__ import annotations

import psutil

from .models import MemoryMetrics


class MemoryMonitor:
    """Collects physical memory capacity, used, available, and utilization percentage."""

    def collect(self) -> MemoryMetrics:
        vm = psutil.virtual_memory()
        gb = 1024**3
        return MemoryMetrics(
            total_gb=round(vm.total / gb, 2),
            used_gb=round(vm.used / gb, 2),
            available_gb=round(vm.available / gb, 2),
            utilization_percent=round(float(vm.percent), 1),
        )
