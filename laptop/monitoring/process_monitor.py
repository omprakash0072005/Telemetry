"""Windows process enumeration, search/sort, and per-PID PDH GPU usage."""

from __future__ import annotations

import os
from pathlib import Path
import re
import threading
import time

import psutil

from laptop.security.process_guard import assess_process_protection
from .models import ProcessEntry


_GPU_PID_RE = re.compile(r"pid_(\d+)_")


def _friendly_app_name(proc_name: str, exe_path: str | None) -> str:
    if exe_path:
        stem = Path(exe_path).stem
        if stem:
            return stem
    if proc_name.lower().endswith(".exe"):
        return proc_name[:-4]
    return proc_name or "Unknown"


class _GpuProcessUsageSampler:
    """Samples per-PID GPU utilization using Windows PDH \\GPU Engine(*)\\Utilization Percentage."""

    def __init__(self, min_interval_s: float = 1.5) -> None:
        self._min_interval_s = max(0.5, min_interval_s)
        self._lock = threading.Lock()
        self._last_ts = 0.0
        self._cached: dict[int, float] = {}
        self._available = True

    def sample(self) -> dict[int, float]:
        if not self._available:
            return {}
        now = time.monotonic()
        with self._lock:
            if (now - self._last_ts) < self._min_interval_s and self._last_ts > 0:
                return dict(self._cached)

            result: dict[int, float] = {}
            hq = None
            try:
                import win32pdh

                paths = win32pdh.ExpandCounterPath(r"\GPU Engine(*)\Utilization Percentage")
                hq = win32pdh.OpenQuery()
                counters = []
                for p in paths[:256]:
                    try:
                        counters.append((p, win32pdh.AddCounter(hq, p)))
                    except Exception:
                        continue
                if counters:
                    win32pdh.CollectQueryData(hq)
                    time.sleep(0.12)
                    win32pdh.CollectQueryData(hq)
                    for path, hc in counters:
                        try:
                            _, val = win32pdh.GetFormattedCounterValue(hc, win32pdh.PDH_FMT_DOUBLE)
                            if val > 0.0:
                                m = _GPU_PID_RE.search(path)
                                if m:
                                    pid = int(m.group(1))
                                    result[pid] = round(result.get(pid, 0.0) + float(val), 1)
                        except Exception:
                            continue
                self._cached = result
                self._last_ts = time.monotonic()
                return dict(result)
            except Exception:
                self._available = False
                return {}
            finally:
                if hq is not None:
                    try:
                        import win32pdh

                        win32pdh.CloseQuery(hq)
                    except Exception:
                        pass


class ProcessMonitor:
    """Enumerates Windows processes with normalized CPU %, RAM, GPU %, and protection flags."""

    def __init__(self, gpu_pdh_min_interval_s: float = 1.5) -> None:
        self._logical_cpus = psutil.cpu_count(logical=True) or 1
        self._backend_pid = os.getpid()
        self._gpu_sampler = _GpuProcessUsageSampler(min_interval_s=gpu_pdh_min_interval_s)
        self._proc_cache: dict[int, psutil.Process] = {}
        self._lock = threading.Lock()
        self._prime_cpu_counters()

    def _prime_cpu_counters(self) -> None:
        for proc in psutil.process_iter(["pid"]):
            try:
                proc.cpu_percent(interval=None)
                self._proc_cache[proc.pid] = proc
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

    def _build_entry(
        self,
        proc: psutil.Process,
        gpu_by_pid: dict[int, float],
        include_details: bool = False,
    ) -> ProcessEntry | None:
        try:
            with proc.oneshot():
                pid = proc.pid
                if pid == 0:
                    return None
                name = proc.name()
                raw_cpu = proc.cpu_percent(interval=None)
                cpu_pct = round(min(100.0, max(0.0, raw_cpu / self._logical_cpus)), 1)
                mem_info = proc.memory_info()
                mem_mb = round(mem_info.rss / (1024**2), 1)
                mem_pct = round(float(proc.memory_percent()), 1)
                status = str(proc.status())

                exe_path: str | None = None
                username: str | None = None
                num_threads: int | None = None
                try:
                    exe_path = proc.exe()
                except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                    exe_path = None
                try:
                    username = proc.username()
                except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
                    username = None
                if include_details:
                    try:
                        num_threads = proc.num_threads()
                    except (psutil.AccessDenied, psutil.NoSuchProcess):
                        num_threads = None

            is_prot, prot_reason = assess_process_protection(
                pid=pid,
                process_name=name,
                exe_path=exe_path,
                username=username,
                current_pid=self._backend_pid,
            )

            return ProcessEntry(
                pid=pid,
                app_name=_friendly_app_name(name, exe_path),
                process_name=name,
                cpu_percent=cpu_pct,
                memory_mb=mem_mb,
                memory_percent=mem_pct,
                gpu_percent=gpu_by_pid.get(pid, 0.0) if gpu_by_pid else None,
                status=status,
                is_protected=is_prot,
                protection_reason=prot_reason,
                username=username if include_details else None,
                exe_path=exe_path if include_details else None,
                num_threads=num_threads,
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            return None

    def list_processes(
        self,
        search: str = "",
        sort_by: str = "cpu",
        limit: int | None = None,
        include_gpu: bool = True,
    ) -> list[ProcessEntry]:
        gpu_by_pid = self._gpu_sampler.sample() if include_gpu else {}
        entries: list[ProcessEntry] = []
        seen_pids: set[int] = set()
        query = search.strip().lower()

        with self._lock:
            for proc in psutil.process_iter():
                pid = proc.pid
                if pid == 0:
                    continue
                seen_pids.add(pid)
                cached = self._proc_cache.get(pid)
                if cached is None:
                    try:
                        proc.cpu_percent(interval=None)
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
                    self._proc_cache[pid] = proc
                    cached = proc

                entry = self._build_entry(cached, gpu_by_pid, include_details=False)
                if entry is None:
                    continue
                if query:
                    if (
                        query not in entry.process_name.lower()
                        and query not in entry.app_name.lower()
                        and query not in str(entry.pid)
                    ):
                        continue
                entries.append(entry)

            stale = [pid for pid in self._proc_cache if pid not in seen_pids]
            for pid in stale:
                self._proc_cache.pop(pid, None)

        if sort_by == "memory":
            entries.sort(key=lambda e: (e.memory_mb, e.cpu_percent), reverse=True)
        elif sort_by == "name":
            entries.sort(key=lambda e: e.app_name.lower())
        else:
            entries.sort(key=lambda e: (e.cpu_percent, e.memory_mb), reverse=True)

        if limit is not None and limit > 0:
            entries = entries[:limit]
        return entries

    def get_process_detail(self, pid: int) -> ProcessEntry | None:
        gpu_by_pid = self._gpu_sampler.sample()
        with self._lock:
            proc = self._proc_cache.get(pid)
            if proc is None:
                try:
                    proc = psutil.Process(pid)
                    proc.cpu_percent(interval=None)
                    self._proc_cache[pid] = proc
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    return None
            return self._build_entry(proc, gpu_by_pid, include_details=True)
