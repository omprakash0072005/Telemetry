"""Authenticated Windows process termination with strict critical-process protection."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os

import psutil

from laptop.security.process_guard import assess_process_protection


logger = logging.getLogger("lcc.commands.task")


class CommandValidationError(Exception):
    """Raised when a command payload fails validation or confirmation checks."""


class CommandBlockedError(Exception):
    """Raised when a safety rule blocks the requested operation."""


class ProcessNotFoundError(Exception):
    """Raised when the target PID does not exist."""


@dataclass
class EndTaskResult:
    pid: int
    process_name: str
    terminated: bool
    forced: bool
    message: str


def end_task(
    pid: int,
    confirmed: bool,
    force: bool = False,
    actor_device: str = "unknown",
) -> EndTaskResult:
    """Terminate a non-critical Windows process after explicit user confirmation."""
    if not confirmed:
        raise CommandValidationError("Explicit user confirmation is required to end a task.")
    if pid <= 4 or pid == os.getpid():
        raise CommandBlockedError("Cannot terminate kernel or Command Center backend process.")

    try:
        proc = psutil.Process(pid)
        with proc.oneshot():
            name = proc.name()
            try:
                exe_path = proc.exe()
            except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                exe_path = None
            try:
                username = proc.username()
            except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                username = None
    except psutil.NoSuchProcess as exc:
        raise ProcessNotFoundError(f"Process PID {pid} no longer exists.") from exc
    except psutil.AccessDenied as exc:
        raise CommandBlockedError(f"Access denied inspecting PID {pid}.") from exc

    is_prot, reason = assess_process_protection(
        pid=pid,
        process_name=name,
        exe_path=exe_path,
        username=username,
        current_pid=os.getpid(),
    )
    if is_prot:
        logger.warning("Blocked End Task on protected process %s (PID %d) by %s: %s", name, pid, actor_device, reason)
        raise CommandBlockedError(f"Protected Windows process '{name}' (PID {pid}): {reason}")

    try:
        if force:
            proc.kill()
        else:
            proc.terminate()
        try:
            proc.wait(timeout=2.5)
        except psutil.TimeoutExpired:
            if not force:
                raise CommandBlockedError(
                    f"Process '{name}' (PID {pid}) did not exit within 2.5s. Retry with Force End Task if needed."
                )
        logger.info("Ended process %s (PID %d, force=%s) requested by %s", name, pid, force, actor_device)
        return EndTaskResult(
            pid=pid,
            process_name=name,
            terminated=True,
            forced=force,
            message=f"Terminated {name} (PID {pid})",
        )
    except psutil.NoSuchProcess:
        return EndTaskResult(
            pid=pid,
            process_name=name,
            terminated=True,
            forced=force,
            message=f"Process {name} (PID {pid}) exited",
        )
    except psutil.AccessDenied as exc:
        raise CommandBlockedError(f"Windows denied permission to end '{name}' (PID {pid}).") from exc
