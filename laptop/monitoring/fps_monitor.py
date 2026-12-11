"""Gaming FPS & frame-time collector backed by PresentMon when installed & active."""

from __future__ import annotations

from collections import deque
import csv
import ctypes
import io
from pathlib import Path
import subprocess
import threading
import time

from .models import GamingMetrics


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


class FpsMonitor:
    """Parses PresentMon stdout CSV stream for live FPS, avg FPS, frame time, and 1% low."""

    def __init__(self, presentmon_dir: Path, enabled: bool = False) -> None:
        self._presentmon_dir = Path(presentmon_dir)
        self._enabled = enabled
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._frame_times_ms: deque[float] = deque(maxlen=600)
        self._last_frame_ts = 0.0
        self._active_app: str | None = None
        self._status_reason = "PresentMon disabled"
        self._exe_path = self._find_executable()

    def _find_executable(self) -> Path | None:
        if not self._presentmon_dir.exists():
            return None
        for p in sorted(self._presentmon_dir.glob("PresentMon*.exe")):
            return p
        return None

    def start(self) -> bool:
        if not self._enabled:
            self._status_reason = "PresentMon disabled in configuration"
            return False
        if self._exe_path is None or not self._exe_path.exists():
            self._status_reason = f"PresentMon executable not found in {self._presentmon_dir}"
            return False
        if not _is_admin():
            self._status_reason = "PresentMon requires Administrator privileges for ETW"
            return False
        if self._proc is not None and self._proc.poll() is None:
            return True

        self._stop_event.clear()
        try:
            self._proc = subprocess.Popen(
                [str(self._exe_path), "--output_stdout", "--stop_existing_session"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            self._thread = threading.Thread(target=self._reader_loop, daemon=True, name="lcc-presentmon")
            self._thread.start()
            self._status_reason = "Waiting for active 3D application frames"
            return True
        except Exception as exc:
            self._status_reason = f"Failed to launch PresentMon: {exc}"
            self._proc = None
            return False

    def _reader_loop(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        header: list[str] | None = None
        app_idx = -1
        ft_idx = -1

        for line in self._proc.stdout:
            if self._stop_event.is_set():
                break
            stripped = line.strip()
            if not stripped:
                continue
            row = next(csv.reader(io.StringIO(stripped)))
            if header is None:
                header = [h.strip() for h in row]
                for i, col in enumerate(header):
                    if col.lower() in ("application", "processname"):
                        app_idx = i
                    elif col.lower() in ("msbetweenpresents", "frametime"):
                        ft_idx = i
                continue

            if ft_idx < 0 or ft_idx >= len(row):
                continue
            try:
                ft_ms = float(row[ft_idx])
                if ft_ms <= 0 or ft_ms > 5000:
                    continue
                app = row[app_idx].strip() if 0 <= app_idx < len(row) else None
                with self._lock:
                    self._frame_times_ms.append(ft_ms)
                    self._last_frame_ts = time.monotonic()
                    if app:
                        self._active_app = app
            except ValueError:
                continue

    def collect(self) -> GamingMetrics:
        if not self._enabled:
            return GamingMetrics(available=False, status_reason=self._status_reason)

        if self._proc is None or self._proc.poll() is not None:
            self.start()

        with self._lock:
            if not self._frame_times_ms or (time.monotonic() - self._last_frame_ts) > 2.5:
                return GamingMetrics(available=False, status_reason=self._status_reason)
            samples = list(self._frame_times_ms)
            app = self._active_app

        recent = samples[-30:]
        recent_avg_ft = sum(recent) / len(recent)
        all_avg_ft = sum(samples) / len(samples)
        sorted_desc = sorted(samples, reverse=True)
        top_1pct_count = max(1, len(sorted_desc) // 100)
        one_pct_ft = sum(sorted_desc[:top_1pct_count]) / top_1pct_count

        return GamingMetrics(
            active_process=app,
            current_fps=round(1000.0 / recent_avg_ft, 1) if recent_avg_ft > 0 else None,
            avg_fps=round(1000.0 / all_avg_ft, 1) if all_avg_ft > 0 else None,
            frame_time_ms=round(recent_avg_ft, 2),
            one_percent_low_fps=round(1000.0 / one_pct_ft, 1) if one_pct_ft > 0 else None,
            available=True,
            status_reason="Active",
        )

    def close(self) -> None:
        self._stop_event.set()
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
