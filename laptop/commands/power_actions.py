"""Strictly allowlisted Windows power management commands (sleep, restart & shutdown only)."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import logging
import subprocess
import threading
from typing import Callable, Literal

from .task_actions import CommandValidationError


logger = logging.getLogger("lcc.commands.power")

PowerAction = Literal["sleep", "restart", "shutdown"]


@dataclass
class PowerCommandResult:
    action: str
    delay_seconds: int
    scheduled: bool
    command: list[str]
    message: str


def build_power_command(action: PowerAction, delay_seconds: int = 5) -> list[str]:
    if action not in ("sleep", "restart", "shutdown"):
        raise CommandValidationError(f"Unsupported power action: {action}")
    delay = max(0, min(60, int(delay_seconds)))
    if action == "sleep":
        return ["powrprof.SetSuspendState", "sleep", str(delay)]
    flag = "/r" if action == "restart" else "/s"
    return [
        "shutdown",
        flag,
        "/t",
        str(delay),
        "/c",
        f"Laptop Command Center remote {action}",
    ]


def _trigger_windows_sleep() -> None:
    powrprof = ctypes.windll.powrprof
    powrprof.SetSuspendState.argtypes = [ctypes.c_bool, ctypes.c_bool, ctypes.c_bool]
    powrprof.SetSuspendState.restype = ctypes.c_bool
    ok = powrprof.SetSuspendState(False, False, False)
    if not ok:
        logger.error("Windows SetSuspendState(sleep) returned False")


def execute_power_action(
    action: PowerAction,
    confirmed: bool,
    delay_seconds: int = 5,
    actor_device: str = "unknown",
    runner: Callable[[list[str]], int] | None = None,
) -> PowerCommandResult:
    """Execute a validated Windows sleep, restart, or shutdown after explicit confirmation."""
    if not confirmed:
        raise CommandValidationError("Explicit confirmation is required for power operations.")

    delay = max(0, min(60, int(delay_seconds)))
    cmd = build_power_command(action, delay)

    if runner is not None:
        rc = runner(cmd)
        if rc != 0:
            raise RuntimeError(f"Windows power command returned code {rc}")
    elif action == "sleep":
        # Delay slightly so the HTTP 200 response reaches the phone before S3 suspend.
        wait_s = max(1, delay)
        timer = threading.Timer(wait_s, _trigger_windows_sleep)
        timer.daemon = True
        timer.start()
        delay = wait_s
    else:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        rc = proc.returncode
        if rc != 0:
            detail = (proc.stderr or proc.stdout or "").strip() or f"exit code {rc}"
            raise RuntimeError(f"Windows shutdown command failed: {detail}")

    logger.warning("Power action '%s' (delay=%ds) triggered by %s", action, delay, actor_device)
    return PowerCommandResult(
        action=action,
        delay_seconds=delay,
        scheduled=True,
        command=cmd,
        message=f"Windows {action} scheduled in {delay}s",
    )
