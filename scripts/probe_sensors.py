"""Hardware sensor probe for Laptop Command Center (Phase 2 verification)."""

from __future__ import annotations

import ctypes
import os
import sys
import time


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def probe_psutil() -> None:
    import psutil

    print("=== PSUTIL ===")
    print(f"CPU Total: {psutil.cpu_percent(interval=0.2)}%")
    print(f"CPU Per-Thread: {psutil.cpu_percent(interval=0.2, percpu=True)}")
    freq = psutil.cpu_freq()
    print(f"CPU Freq: {freq.current:.1f} MHz (max {freq.max:.1f} MHz)" if freq else "CPU Freq: N/A")
    mem = psutil.virtual_memory()
    print(
        f"RAM: {mem.used / (1024**3):.2f} / {mem.total / (1024**3):.2f} GB "
        f"(avail {mem.available / (1024**3):.2f} GB, {mem.percent}%)"
    )
    bat = psutil.sensors_battery()
    print(f"Battery: {bat}" if bat else "Battery: N/A")


def probe_nvml() -> None:
    import pynvml

    print("\n=== NVML ===")
    pynvml.nvmlInit()
    try:
        count = pynvml.nvmlDeviceGetCount()
        for idx in range(count):
            handle = pynvml.nvmlDeviceGetHandleByIndex(idx)
            name = pynvml.nvmlDeviceGetName(handle)
            temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            clk_sm = pynvml.nvmlDeviceGetClockInfo(handle, pynvml.NVML_CLOCK_SM)
            try:
                pwr = f"{pynvml.nvmlDeviceGetPowerUsage(handle) / 1000.0:.2f} W"
            except pynvml.NVMLError:
                pwr = "N/A"
            print(
                f"GPU[{idx}] {name}: util={util.gpu}%, temp={temp} C, "
                f"clk={clk_sm} MHz, vram={mem.used // (1024**2)}/{mem.total // (1024**2)} MiB, pwr={pwr}"
            )
    finally:
        pynvml.nvmlShutdown()


def probe_hp_wmi() -> None:
    import wmi

    print("\n=== HP WMI (root\\HP\\InstrumentedBIOS) ===")
    t0 = time.perf_counter()
    try:
        hp = wmi.WMI(namespace=r"root\HP\InstrumentedBIOS")
        sensors = hp.HPBIOS_BIOSNumericSensor()
        for s in sensors:
            unit = "RPM" if s.BaseUnits == 19 else ("C" if s.BaseUnits == 2 else f"unit({s.BaseUnits})")
            print(f"  {s.Name}: {s.CurrentReading} {unit}")
        print(f"  Query time: {(time.perf_counter() - t0) * 1000:.1f} ms")
    except Exception as exc:
        print(f"  Unavailable: {exc}")


def probe_lhm() -> None:
    import clr

    lhm_dir = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "laptop", "vendor", "lhm")
    )
    print(f"\n=== LibreHardwareMonitorLib ({lhm_dir}) ===")
    if not os.path.exists(os.path.join(lhm_dir, "LibreHardwareMonitorLib.dll")):
        print("  LibreHardwareMonitorLib.dll not found.")
        return

    sys.path.append(lhm_dir)
    clr.AddReference("LibreHardwareMonitorLib")
    from LibreHardwareMonitor import Hardware

    comp = Hardware.Computer()
    comp.IsCpuEnabled = True
    comp.IsGpuEnabled = True
    comp.IsMemoryEnabled = True
    comp.IsMotherboardEnabled = True
    comp.IsControllerEnabled = True
    comp.IsBatteryEnabled = True
    comp.Open()
    try:
        for hw in comp.Hardware:
            hw.Update()
            if hw.HardwareType in (Hardware.HardwareType.Cpu, Hardware.HardwareType.Motherboard):
                print(f"HARDWARE: [{hw.HardwareType}] {hw.Name}")
                for s in hw.Sensors:
                    print(f"  [{s.SensorType}] {s.Name} = {s.Value}")
                for sub in hw.SubHardware:
                    sub.Update()
                    print(f"  SUBHW: [{sub.HardwareType}] {sub.Name}")
                    for s in sub.Sensors:
                        print(f"    [{s.SensorType}] {s.Name} = {s.Value}")
    finally:
        comp.Close()


if __name__ == "__main__":
    print(f"Running as Admin: {is_admin()}")
    probe_psutil()
    probe_nvml()
    probe_hp_wmi()
    probe_lhm()
