"""ADB USB transport detection and reverse-tunnel management."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

from laptop.config.settings import BUNDLE_DIR, DEFAULT_SERVER_PORT


logger = logging.getLogger("lcc.usb_adb")


def find_adb_executable() -> Path | None:
    """Locate adb.exe in PATH, ANDROID_HOME, or standard D:\\Android\\Sdk install."""
    from_path = shutil.which("adb")
    if from_path:
        return Path(from_path)

    candidates = [
        str(Path(sys.executable).parent),
        str(BUNDLE_DIR),
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk"),
    ]
    for root in candidates:
        if not root:
            continue
        exe = Path(root) / "platform-tools" / "adb.exe"
        if exe.exists():
            return exe
    return None


@dataclass
class AdbDeviceInfo:
    serial: str
    state: str
    model: str | None = None


@dataclass
class UsbTransportStatus:
    adb_available: bool
    adb_path: str | None
    devices: list[AdbDeviceInfo]
    reverse_tunnel_active: bool
    tunnel_endpoint: str | None
    message: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _parse_adb_devices(output: str) -> list[AdbDeviceInfo]:
    devices: list[AdbDeviceInfo] = []
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("List of devices attached") or stripped.startswith("*"):
            continue
        parts = stripped.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = None
        for token in parts[2:]:
            if token.startswith("model:"):
                model = token.split(":", 1)[1]
                break
        devices.append(AdbDeviceInfo(serial=serial, state=state, model=model))
    return devices


def inspect_usb_adb(port: int = DEFAULT_SERVER_PORT, setup_reverse: bool = False) -> UsbTransportStatus:
    """Inspect attached ADB devices and optionally configure `adb reverse tcp:<port> tcp:<port>`."""
    adb = find_adb_executable()
    if adb is None:
        return UsbTransportStatus(
            adb_available=False,
            adb_path=None,
            devices=[],
            reverse_tunnel_active=False,
            tunnel_endpoint=None,
            message="adb.exe not found. Install Android platform-tools and set ANDROID_HOME.",
        )

    try:
        out = subprocess.check_output(
            [str(adb), "devices", "-l"],
            text=True,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception as exc:
        return UsbTransportStatus(
            adb_available=True,
            adb_path=str(adb),
            devices=[],
            reverse_tunnel_active=False,
            tunnel_endpoint=None,
            message=f"Failed to query ADB devices: {exc}",
        )

    devices = _parse_adb_devices(out)
    ready_devices = [d for d in devices if d.state == "device"]
    if not devices:
        return UsbTransportStatus(
            adb_available=True,
            adb_path=str(adb),
            devices=[],
            reverse_tunnel_active=False,
            tunnel_endpoint=None,
            message="No Android USB device detected. Enable USB Debugging and connect via data cable.",
        )

    if not ready_devices:
        states = ", ".join(f"{d.serial}={d.state}" for d in devices)
        return UsbTransportStatus(
            adb_available=True,
            adb_path=str(adb),
            devices=devices,
            reverse_tunnel_active=False,
            tunnel_endpoint=None,
            message=f"USB device not ready ({states}). Accept the USB Debugging RSA prompt on the phone.",
        )

    target = ready_devices[0]
    reverse_active = False
    msg = f"ADB device ready: {target.serial}"
    if setup_reverse:
        try:
            subprocess.check_call(
                [str(adb), "-s", target.serial, "reverse", f"tcp:{port}", f"tcp:{port}"],
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            reverse_active = True
            msg = f"ADB reverse tunnel active on {target.serial}: phone 127.0.0.1:{port} -> laptop 127.0.0.1:{port}"
        except Exception as exc:
            msg = f"ADB reverse failed on {target.serial}: {exc}"
    else:
        try:
            rev_out = subprocess.check_output(
                [str(adb), "-s", target.serial, "reverse", "--list"],
                text=True,
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if f"tcp:{port}" in rev_out:
                reverse_active = True
                msg = f"ADB reverse tunnel active on {target.serial} (tcp:{port})"
        except Exception:
            pass

    return UsbTransportStatus(
        adb_available=True,
        adb_path=str(adb),
        devices=devices,
        reverse_tunnel_active=reverse_active,
        tunnel_endpoint=f"127.0.0.1:{port}" if reverse_active else None,
        message=msg,
    )


class UsbAdbWatcher:
    """Periodically ensures `adb reverse` is active whenever an authorized Android USB device connects."""

    def __init__(self, port: int = DEFAULT_SERVER_PORT, poll_interval_s: float = 6.0) -> None:
        self._port = port
        self._poll_interval_s = max(2.0, poll_interval_s)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._active_serials: set[str] = set()

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        if find_adb_executable() is None:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="lcc-usb-adb-watcher")
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                status = inspect_usb_adb(port=self._port, setup_reverse=False)
                ready_serials = {d.serial for d in status.devices if d.state == "device"}
                if ready_serials and (not status.reverse_tunnel_active or ready_serials != self._active_serials):
                    setup = inspect_usb_adb(port=self._port, setup_reverse=True)
                    if setup.reverse_tunnel_active:
                        logger.info("USB ADB auto-tunnel ready: %s", setup.message)
                self._active_serials = ready_serials
            except Exception:
                pass
            self._stop_event.wait(self._poll_interval_s)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
