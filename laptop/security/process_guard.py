"""Critical Windows process protection rules shared by monitoring and task termination."""

from __future__ import annotations

import os
from pathlib import Path


CRITICAL_SYSTEM_PROCESSES: dict[str, str] = {
    "system": "Windows kernel system process",
    "system idle process": "Windows idle pseudo-process",
    "registry": "Windows kernel registry hive process",
    "smss.exe": "Session Manager Subsystem",
    "csrss.exe": "Client/Server Runtime Subsystem",
    "wininit.exe": "Windows Start-Up Application",
    "services.exe": "Service Control Manager",
    "lsass.exe": "Local Security Authority Subsystem",
    "lsm.exe": "Local Session Manager",
    "winlogon.exe": "Windows Logon Application",
    "svchost.exe": "Windows Service Host",
    "dwm.exe": "Desktop Window Manager",
    "fontdrvhost.exe": "Usermode Font Driver Host",
    "sihost.exe": "Shell Infrastructure Host",
    "taskhostw.exe": "Host Process for Windows Tasks",
    "ctfmon.exe": "CTF Loader",
    "audiodg.exe": "Windows Audio Device Graph Isolation",
    "spoolsv.exe": "Print Spooler Service",
    "memory compression": "Windows Memory Compression",
    "memcompression": "Windows Memory Compression",
    "secure system": "Windows Secure System (VBS/HVCI)",
    "ntoskrnl.exe": "Windows NT Kernel & System",
    "vmmem": "Hyper-V / WSL memory process",
    "vmmemwsl": "WSL2 virtual machine memory process",
    "msmpeng.exe": "Microsoft Defender Antivirus Service",
    "securityhealthservice.exe": "Windows Security Health Service",
    "explorer.exe": "Windows Shell (Explorer)",
}


def assess_process_protection(
    pid: int,
    process_name: str,
    exe_path: str | None = None,
    username: str | None = None,
    current_pid: int | None = None,
) -> tuple[bool, str | None]:
    """Return (is_protected, reason) for a Windows process."""
    if pid <= 4:
        return True, "Kernel / System PID (<= 4)"

    if current_pid is not None and pid == current_pid:
        return True, "Laptop Command Center backend process"

    if pid == os.getpid():
        return True, "Laptop Command Center backend process"

    lower_name = (process_name or "").strip().lower()
    if lower_name in CRITICAL_SYSTEM_PROCESSES:
        return True, CRITICAL_SYSTEM_PROCESSES[lower_name]

    if username:
        upper_user = username.upper()
        if any(
            acct in upper_user
            for acct in ("NT AUTHORITY\\SYSTEM", "NT AUTHORITY\\LOCAL SERVICE", "NT AUTHORITY\\NETWORK SERVICE")
        ):
            return True, f"System service account ({username})"

    if exe_path:
        norm = str(Path(exe_path)).lower()
        win_dir = os.environ.get("WINDIR", r"C:\Windows").lower()
        if norm.startswith(os.path.join(win_dir, "system32")) and lower_name.endswith(".exe"):
            # Protect core System32 executables unless they are user-launched utilities like notepad/calc.
            if lower_name not in {"notepad.exe", "calc.exe", "mspaint.exe", "cmd.exe", "windowsterminal.exe"}:
                return True, "Core Windows System32 executable"

    return False, None
