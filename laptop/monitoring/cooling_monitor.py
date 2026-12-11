"""Cooling and fan sensor monitoring collector."""

from __future__ import annotations

from .hp_wmi_provider import HpWmiProvider
from .models import CoolingMetrics


class CoolingMonitor:
    """Collects hardware-exposed CPU/GPU fan RPM and chassis temperatures."""

    def __init__(self, hp_wmi: HpWmiProvider) -> None:
        self._hp_wmi = hp_wmi

    def collect(self) -> CoolingMetrics:
        snap = self._hp_wmi.read()
        if not snap.available:
            return CoolingMetrics(available=False, source="N/A")

        return CoolingMetrics(
            cpu_fan_rpm=snap.cpu_fan_rpm,
            gpu_fan_rpm=snap.gpu_fan_rpm,
            temperatures_c=dict(snap.temperatures_c),
            available=(snap.cpu_fan_rpm is not None or snap.gpu_fan_rpm is not None),
            source="hp_wmi",
        )
