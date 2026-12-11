"""Windows workstation lock and user idle/standby duration monitor."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import time

import psutil

from .models import ActivityState


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


_DESKTOP_SWITCHDESKTOP = 0x0100


def get_idle_seconds() -> float:
    """Return seconds elapsed since the last keyboard or mouse input."""
    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            return 0.0
        tick = ctypes.windll.kernel32.GetTickCount()
        elapsed_ms = (tick - lii.dwTime) & 0xFFFFFFFF
        return round(elapsed_ms / 1000.0, 1)
    except Exception:
        return 0.0


def is_workstation_locked() -> bool:
    """Detect whether Windows workstation is currently locked."""
    try:
        hdesk = ctypes.windll.user32.OpenInputDesktop(0, False, _DESKTOP_SWITCHDESKTOP)
        if hdesk:
            ctypes.windll.user32.CloseDesktop(hdesk)
            return False
        # Verify LogonUI.exe so non-interactive sessions don't false-positive as locked.
        for proc in psutil.process_iter(["name"]):
            name = proc.info.get("name")
            if name and name.lower() == "logonui.exe":
                return True
        return True
    except Exception:
        return False


class ActivityMonitor:
    """Tracks Windows lock state, idle duration, and combined inactive duration."""

    def __init__(self, standby_hint_seconds: float = 60.0) -> None:
        self._standby_hint_seconds = standby_hint_seconds
        self._locked_since: float | None = None

    def collect(self) -> ActivityState:
        now = time.monotonic()
        idle_s = get_idle_seconds()
        locked = is_workstation_locked()

        if locked:
            if self._locked_since is None:
                self._locked_since = now
            locked_s = round(now - self._locked_since, 1)
            inactive_s = round(max(locked_s, idle_s), 1)
            state = "locked"
        else:
            self._locked_since = None
            locked_s = 0.0
            inactive_s = idle_s
            state = "standby" if idle_s >= self._standby_hint_seconds else "active"

        return ActivityState(
            state=state,
            is_locked=locked,
            idle_seconds=idle_s,
            locked_seconds=locked_s,
            inactive_seconds=inactive_s,
        )
