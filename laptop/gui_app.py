"""Simple, lightweight desktop GUI + System Tray launcher for Laptop Command Center."""

from __future__ import annotations

import argparse
import ctypes
from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import winreg

import uvicorn

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from laptop.backend.app import create_app
from laptop.backend.discovery import get_local_lan_ips
from laptop.backend.usb_adb import inspect_usb_adb
from laptop.config.settings import BUNDLE_DIR, DEFAULT_SERVER_PORT, IS_FROZEN, MonitoringConfig, ServerConfig
from laptop.security.auth import AuthManager


RUN_REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "Telemetry"
OLD_RUN_VALUE_NAME = "LaptopCommandCenter"


def _ensure_std_streams() -> None:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _configure_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "command_center.log"
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not root.handlers:
        fh = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)


def _startup_command() -> str:
    if IS_FROZEN:
        return f'"{sys.executable}" --minimized'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pyw) if pyw.exists() else sys.executable
    return f'"{exe}" "{Path(__file__).resolve()}" --minimized'


def is_startup_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_KEY, 0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, RUN_VALUE_NAME)
            return True
    except OSError:
        return False


def set_startup_enabled(enabled: bool) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_REG_KEY) as k:
        try:
            winreg.DeleteValue(k, OLD_RUN_VALUE_NAME)
        except FileNotFoundError:
            pass
        if enabled:
            winreg.SetValueEx(k, RUN_VALUE_NAME, 0, winreg.REG_SZ, _startup_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_VALUE_NAME)
            except FileNotFoundError:
                pass


def _format_ts(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%I:%M %p").lstrip("0")
    except Exception:
        return "--"


class TrayIconThread(threading.Thread):
    """Lightweight Windows Notification Area tray icon using pywin32 (zero extra packages)."""

    WM_TRAY = 0x0400 + 20
    CMD_OPEN = 1001
    CMD_NEW_PIN = 1002
    CMD_EXIT = 1003

    def __init__(self, on_open, on_new_pin, on_exit) -> None:
        super().__init__(daemon=True, name="lcc-tray")
        self._on_open = on_open
        self._on_new_pin = on_new_pin
        self._on_exit = on_exit
        self._hwnd = None

    def run(self) -> None:
        try:
            import win32api
            import win32con
            import win32gui
        except Exception:
            return

        wc = win32gui.WNDCLASS()
        hinst = win32api.GetModuleHandle(None)
        wc.hInstance = hinst
        wc.lpszClassName = "TelemetryTrayClass"
        wc.lpfnWndProc = self._wnd_proc
        try:
            class_atom = win32gui.RegisterClass(wc)
        except Exception:
            return

        self._hwnd = win32gui.CreateWindow(
            class_atom, "TelemetryTray", 0, 0, 0, 0, 0, 0, 0, hinst, None
        )
        ico_file = BUNDLE_DIR / "assets" / "app_icon.ico"
        hicon = None
        if ico_file.exists():
            try:
                hicon = win32gui.LoadImage(
                    0, str(ico_file), win32con.IMAGE_ICON, 0, 0, win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE
                )
            except Exception:
                hicon = None
        if not hicon:
            hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
        nid = (
            self._hwnd,
            0,
            win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
            self.WM_TRAY,
            hicon,
            "Telemetry",
        )
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, nid)
        win32gui.PumpMessages()

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        import win32con
        import win32gui

        if msg == self.WM_TRAY:
            if lparam in (win32con.WM_LBUTTONDBLCLK, win32con.WM_LBUTTONUP):
                self._on_open()
            elif lparam == win32con.WM_RBUTTONUP:
                menu = win32gui.CreatePopupMenu()
                win32gui.AppendMenu(menu, win32con.MF_STRING, self.CMD_OPEN, "Open Telemetry")
                win32gui.AppendMenu(menu, win32con.MF_STRING, self.CMD_NEW_PIN, "Generate Pairing PIN")
                win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
                win32gui.AppendMenu(menu, win32con.MF_STRING, self.CMD_EXIT, "Quit Server")
                pos = win32gui.GetCursorPos()
                win32gui.SetForegroundWindow(hwnd)
                win32gui.TrackPopupMenu(
                    menu, win32con.TPM_LEFTALIGN, pos[0], pos[1], 0, hwnd, None
                )
                win32gui.PostMessage(hwnd, win32con.WM_NULL, 0, 0)
        elif msg == win32con.WM_COMMAND:
            cmd = wparam & 0xFFFF
            if cmd == self.CMD_OPEN:
                self._on_open()
            elif cmd == self.CMD_NEW_PIN:
                self._on_new_pin()
            elif cmd == self.CMD_EXIT:
                self._on_exit()
        elif msg == win32con.WM_DESTROY:
            try:
                win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (hwnd, 0))
            except Exception:
                pass
            win32gui.PostQuitMessage(0)
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def stop(self) -> None:
        if self._hwnd is not None:
            try:
                import win32con
                import win32gui

                win32gui.PostMessage(self._hwnd, win32con.WM_CLOSE, 0, 0)
            except Exception:
                pass
            self._hwnd = None


class CommandCenterWindow:
    """Clean, beginner-friendly desktop control panel with per-phone management."""

    BG = "#080C12"
    CARD = "#101722"
    SUBCARD = "#141E2E"
    BORDER = "#223044"
    CYAN = "#00E5FF"
    GREEN = "#00FF66"
    AMBER = "#FFB300"
    RED = "#FF5252"
    TEXT = "#F1F5F9"
    MUTED = "#94A3B8"

    def __init__(self, port: int = DEFAULT_SERVER_PORT, start_minimized: bool = False) -> None:
        self.s_cfg = ServerConfig(port=port)
        self.m_cfg = MonitoringConfig()
        _configure_logging(self.s_cfg.log_dir)

        self.auth = AuthManager(
            state_path=self.s_cfg.auth_state_path,
            pin_ttl_seconds=self.s_cfg.pairing_pin_ttl_seconds,
        )
        self.app = create_app(
            monitoring_config=self.m_cfg,
            server_config=self.s_cfg,
            auth_manager=self.auth,
        )
        self.uvicorn_server: uvicorn.Server | None = None
        self.server_thread: threading.Thread | None = None
        self.current_pin: str | None = None
        self.pin_expires_at: float = 0.0
        self.closing = False
        self._last_devices_signature: object = None

        self.root = tk.Tk()
        self.root.title("Telemetry")
        self.root.geometry("520x590")
        self.root.minsize(480, 500)
        self.root.configure(bg=self.BG)
        ico_file = BUNDLE_DIR / "assets" / "app_icon.ico"
        if ico_file.exists():
            try:
                self.root.iconbitmap(str(ico_file))
            except Exception:
                pass
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        self._build_ui()
        self._start_backend()

        if not self.auth.list_devices():
            self.generate_new_pin()

        self.tray = TrayIconThread(
            on_open=lambda: self.root.after(0, self.show_window),
            on_new_pin=lambda: self.root.after(0, self._tray_new_pin),
            on_exit=lambda: self.root.after(0, self.quit_app),
        )
        self.tray.start()

        if start_minimized:
            self.root.withdraw()

        self._refresh_status_loop()

    def _build_ui(self) -> None:
        pad = tk.Frame(self.root, bg=self.BG, padx=16, pady=12)
        pad.pack(fill="both", expand=True)

        # Header
        hdr = tk.Frame(pad, bg=self.BG)
        hdr.pack(fill="x")
        tk.Label(
            hdr, text="TELEMETRY", fg=self.CYAN, bg=self.BG,
            font=("Segoe UI", 13, "bold")
        ).pack(side="left")
        self.lbl_server = tk.Label(
            hdr, text="STARTING...", fg=self.GREEN, bg=self.BG,
            font=("Segoe UI", 9, "bold")
        )
        self.lbl_server.pack(side="right")

        tk.Label(
            pad, text="Connect your phones over Wi-Fi or USB and manage each paired device below:",
            fg=self.MUTED, bg=self.BG, font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(2, 8))

        # Step 1: Network & USB Card
        c1 = tk.Frame(pad, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=12, pady=9)
        c1.pack(fill="x", pady=(0, 8))

        tk.Label(c1, text="STEP 1 · CONNECT PHONE (WI-FI OR USB)", fg=self.MUTED, bg=self.CARD, font=("Segoe UI", 8, "bold")).pack(anchor="w")

        ip_row = tk.Frame(c1, bg=self.CARD)
        ip_row.pack(fill="x", pady=(5, 3))
        self.lbl_ip = tk.Label(ip_row, text="Detecting Wi-Fi IP...", fg=self.CYAN, bg=self.CARD, font=("Consolas", 13, "bold"))
        self.lbl_ip.pack(side="left")
        tk.Button(
            ip_row, text="Copy IP", command=self._copy_ip,
            bg="#1A2436", fg=self.TEXT, relief="flat", padx=10, pady=2, font=("Segoe UI", 9)
        ).pack(side="right")

        usb_row = tk.Frame(c1, bg=self.CARD)
        usb_row.pack(fill="x")
        self.lbl_usb = tk.Label(usb_row, text="USB: Checking...", fg=self.MUTED, bg=self.CARD, font=("Segoe UI", 9))
        self.lbl_usb.pack(side="left")
        tk.Button(
            usb_row, text="Check USB", command=self._check_usb_now,
            bg="#1A2436", fg=self.TEXT, relief="flat", padx=10, pady=2, font=("Segoe UI", 8)
        ).pack(side="right")

        # Step 2: Pairing PIN Card
        c2 = tk.Frame(pad, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=12, pady=9)
        c2.pack(fill="x", pady=(0, 8))

        pin_top = tk.Frame(c2, bg=self.CARD)
        pin_top.pack(fill="x")
        tk.Label(pin_top, text="STEP 2 · PAIR PHONE (6-DIGIT PIN)", fg=self.MUTED, bg=self.CARD, font=("Segoe UI", 8, "bold")).pack(side="left")
        tk.Button(
            pin_top, text="Generate New PIN", command=self.generate_new_pin,
            bg="#2979FF", fg="#FFFFFF", relief="flat", padx=10, pady=2, font=("Segoe UI", 8, "bold")
        ).pack(side="right")

        self.lbl_pin = tk.Label(c2, text="PAIRED & READY", fg=self.GREEN, bg=self.CARD, font=("Consolas", 20, "bold"))
        self.lbl_pin.pack(pady=(4, 1))

        self.lbl_pin_hint = tk.Label(c2, text="", fg=self.MUTED, bg=self.CARD, font=("Segoe UI", 8))
        self.lbl_pin_hint.pack()

        # Footer Buttons (packed bottom-first so they are never clipped on scaled displays)
        ftr = tk.Frame(pad, bg=self.BG)
        ftr.pack(side="bottom", fill="x", pady=(6, 0))
        tk.Button(
            ftr, text="Hide to Tray (Keep Running)", command=self.hide_to_tray,
            bg="#141C29", fg=self.CYAN, relief="flat", padx=14, pady=7, font=("Segoe UI", 9, "bold")
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        tk.Button(
            ftr, text="Quit Server", command=self.quit_app,
            bg="#1F1418", fg=self.RED, relief="flat", padx=14, pady=7, font=("Segoe UI", 9, "bold")
        ).pack(side="right")

        # Startup Toggle Card (packed bottom above footer)
        c3 = tk.Frame(pad, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=12, pady=7)
        c3.pack(side="bottom", fill="x", pady=(6, 0))

        self.var_startup = tk.BooleanVar(value=is_startup_enabled())
        tk.Checkbutton(
            c3,
            text="Run automatically in background when Windows starts",
            variable=self.var_startup,
            command=self._toggle_startup,
            bg=self.CARD, fg=self.TEXT, selectcolor="#1A2436",
            activebackground=self.CARD, activeforeground=self.TEXT,
            font=("Segoe UI", 9)
        ).pack(anchor="w")

        # Connected & Paired Phones Card (scrollable for 2+ phones)
        c_phones = tk.Frame(pad, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1, padx=12, pady=8)
        c_phones.pack(fill="both", expand=True, pady=(0, 2))

        ph_hdr = tk.Frame(c_phones, bg=self.CARD)
        ph_hdr.pack(fill="x", pady=(0, 6))
        self.lbl_phones_hdr = tk.Label(
            ph_hdr, text="CONNECTED & PAIRED PHONES (0)", fg=self.MUTED, bg=self.CARD, font=("Segoe UI", 8, "bold")
        )
        self.lbl_phones_hdr.pack(side="left")
        self.lbl_clients = tk.Label(
            ph_hdr, text="Live: 0", fg=self.CYAN, bg=self.CARD, font=("Segoe UI", 8, "bold")
        )
        self.lbl_clients.pack(side="right")

        canvas_wrap = tk.Frame(c_phones, bg=self.CARD)
        canvas_wrap.pack(fill="both", expand=True)

        self.phones_canvas = tk.Canvas(canvas_wrap, bg=self.CARD, highlightthickness=0, bd=0, height=130)
        scrollbar = tk.Scrollbar(canvas_wrap, orient="vertical", command=self.phones_canvas.yview)
        self.phones_inner = tk.Frame(self.phones_canvas, bg=self.CARD)

        self.phones_inner.bind(
            "<Configure>",
            lambda _e: self.phones_canvas.configure(scrollregion=self.phones_canvas.bbox("all")),
        )
        self._canvas_window = self.phones_canvas.create_window((0, 0), window=self.phones_inner, anchor="nw")
        self.phones_canvas.bind(
            "<Configure>",
            lambda e: self.phones_canvas.itemconfigure(self._canvas_window, width=e.width),
        )
        self.phones_canvas.configure(yscrollcommand=scrollbar.set)
        self.phones_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _start_backend(self) -> None:
        config = uvicorn.Config(
            self.app,
            host=self.s_cfg.host,
            port=self.s_cfg.port,
            log_level="info",
            log_config=None,
            access_log=False,
        )
        self.uvicorn_server = uvicorn.Server(config)
        self.server_thread = threading.Thread(target=self.uvicorn_server.run, daemon=True, name="lcc-uvicorn")
        self.server_thread.start()

    def generate_new_pin(self) -> None:
        pin, exp = self.auth.start_pairing()
        self.current_pin = pin
        self.pin_expires_at = exp
        self._update_pin_ui()

    def _tray_new_pin(self) -> None:
        self.generate_new_pin()
        self.show_window()

    def _copy_ip(self) -> None:
        ips = get_local_lan_ips()
        ip_text = ips[0]["ip"] if ips else "127.0.0.1"
        self.root.clipboard_clear()
        self.root.clipboard_append(ip_text)
        self.lbl_pin_hint.configure(text=f"Copied {ip_text} to clipboard!")

    def _check_usb_now(self) -> None:
        def _worker() -> None:
            st = inspect_usb_adb(port=self.s_cfg.port, setup_reverse=True)
            self.root.after(0, lambda: self.lbl_usb.configure(
                text=("USB: Ready (127.0.0.1)" if st.reverse_tunnel_active else f"USB: {st.message[:48]}"),
                fg=(self.GREEN if st.reverse_tunnel_active else self.MUTED),
            ))
        threading.Thread(target=_worker, daemon=True).start()

    def _disconnect_phone(self, device_id: str, device_name: str) -> None:
        hub = getattr(self.app.state, "hub", None)
        if hub is not None:
            hub.disconnect_device_threadsafe(device_id, code=1000, reason="Disconnected by laptop")
        self.lbl_pin_hint.configure(text=f"Disconnected {device_name} ({device_id[:6]})")
        self.root.after(250, self._refresh_phones_list)

    def _remove_phone(self, device_id: str, device_name: str) -> None:
        if not messagebox.askyesno(
            "Remove Paired Phone",
            f"Remove '{device_name}' (ID {device_id[:8]})?\n\n"
            "It will be disconnected immediately and require a new 6-digit PIN to reconnect.",
        ):
            return
        hub = getattr(self.app.state, "hub", None)
        if hub is not None:
            hub.disconnect_device_threadsafe(device_id, code=4401, reason="Device removed by laptop")
        self.auth.revoke_device(device_id)
        self.lbl_pin_hint.configure(text=f"Removed {device_name}")
        self._last_devices_signature = None
        self._refresh_phones_list()

    def _toggle_startup(self) -> None:
        try:
            set_startup_enabled(self.var_startup.get())
        except Exception as exc:
            messagebox.showerror("Startup Setting", f"Could not update startup setting: {exc}")
            self.var_startup.set(is_startup_enabled())

    def _update_pin_ui(self) -> None:
        paired = len(self.auth.list_devices())
        if self.auth.has_active_pin() and self.current_pin:
            spaced = f"{self.current_pin[:3]} {self.current_pin[3:]}"
            rem = max(0, int(self.pin_expires_at - time.time()))
            self.lbl_pin.configure(text=spaced, fg=self.GREEN)
            self.lbl_pin_hint.configure(text=f"Enter this PIN on your phone · expires in {rem // 60}m {rem % 60:02d}s")
        elif paired > 0:
            self.current_pin = None
            self.lbl_pin.configure(text="PAIRED & READY", fg=self.CYAN)
            self.lbl_pin_hint.configure(text="Click 'Generate New PIN' anytime to pair another phone.")
        else:
            self.generate_new_pin()

    def _refresh_phones_list(self) -> None:
        devices = self.auth.list_devices()
        hub = getattr(self.app.state, "hub", None)
        sessions_by_id = hub.get_connected_sessions_snapshot() if hub else {}

        sig = []
        for d in devices:
            dev_id = str(d["device_id"])
            sess = sessions_by_id.get(dev_id, [])
            ips = tuple(f"{s.get('transport')}:{s.get('client_ip')}" for s in sess)
            sig.append((dev_id, d["device_name"], len(sess), ips, _format_ts(float(d.get("last_seen", 0)))))
        sig_tuple = tuple(sig)

        self.lbl_phones_hdr.configure(text=f"CONNECTED & PAIRED PHONES ({len(devices)})")
        if sig_tuple == self._last_devices_signature:
            return
        self._last_devices_signature = sig_tuple

        for child in self.phones_inner.winfo_children():
            child.destroy()

        if not devices:
            tk.Label(
                self.phones_inner,
                text="No phones paired yet. Enter the 6-digit PIN above in the Android app.",
                fg=self.MUTED, bg=self.CARD, font=("Segoe UI", 9), pady=18
            ).pack(anchor="center")
            return

        for d in devices:
            dev_id = str(d["device_id"])
            dev_name = str(d["device_name"])
            sess = sessions_by_id.get(dev_id, [])
            is_online = len(sess) > 0
            last_seen_str = _format_ts(float(d.get("last_seen", d.get("created_at", 0))))

            row = tk.Frame(
                self.phones_inner, bg=self.SUBCARD,
                highlightbackground=self.BORDER, highlightthickness=1,
                padx=10, pady=7
            )
            row.pack(fill="x", pady=(0, 6))

            left = tk.Frame(row, bg=self.SUBCARD)
            left.pack(side="left", fill="x", expand=True)

            title_line = tk.Frame(left, bg=self.SUBCARD)
            title_line.pack(anchor="w", fill="x")
            tk.Label(
                title_line,
                text="●" if is_online else "○",
                fg=self.GREEN if is_online else self.MUTED,
                bg=self.SUBCARD,
                font=("Segoe UI", 10, "bold"),
            ).pack(side="left", padx=(0, 5))
            tk.Label(
                title_line,
                text=dev_name,
                fg=self.TEXT,
                bg=self.SUBCARD,
                font=("Segoe UI", 10, "bold"),
            ).pack(side="left")

            if is_online:
                conn_desc = ", ".join(f"{s['transport']} · {s['client_ip']}" for s in sess)
                detail_text = f"ID {dev_id[:8]}  ·  LIVE ({conn_desc})"
                detail_color = self.CYAN
            else:
                detail_text = f"ID {dev_id[:8]}  ·  Offline · Last seen {last_seen_str}"
                detail_color = self.MUTED

            tk.Label(
                left,
                text=detail_text,
                fg=detail_color,
                bg=self.SUBCARD,
                font=("Segoe UI", 8),
            ).pack(anchor="w", pady=(2, 0))

            btns = tk.Frame(row, bg=self.SUBCARD)
            btns.pack(side="right", padx=(8, 0))

            btn_disc = tk.Button(
                btns,
                text="Disconnect",
                command=lambda did=dev_id, dname=dev_name: self._disconnect_phone(did, dname),
                state=("normal" if is_online else "disabled"),
                bg=("#1E293B" if is_online else "#121926"),
                fg=(self.AMBER if is_online else "#475569"),
                disabledforeground="#475569",
                relief="flat",
                padx=8,
                pady=4,
                font=("Segoe UI", 8, "bold"),
            )
            btn_disc.pack(side="left", padx=(0, 5))

            tk.Button(
                btns,
                text="Remove",
                command=lambda did=dev_id, dname=dev_name: self._remove_phone(did, dname),
                bg="#2A151B",
                fg=self.RED,
                relief="flat",
                padx=8,
                pady=4,
                font=("Segoe UI", 8, "bold"),
            ).pack(side="left")

    def _refresh_status_loop(self) -> None:
        if self.closing:
            return

        started = self.uvicorn_server is not None and self.uvicorn_server.started
        self.lbl_server.configure(
            text=(f"● RUNNING :{self.s_cfg.port}" if started else "STARTING..."),
            fg=(self.GREEN if started else self.CYAN),
        )

        ips = get_local_lan_ips()
        if ips:
            primary = ips[0]
            self.lbl_ip.configure(text=f"{primary['ip']} : {self.s_cfg.port}")
        else:
            self.lbl_ip.configure(text=f"127.0.0.1 : {self.s_cfg.port} (No Wi-Fi)")

        hub = getattr(self.app.state, "hub", None)
        ws_count = hub.client_count if hub else 0
        self.lbl_clients.configure(text=f"Live: {ws_count}")
        self._refresh_phones_list()
        self._update_pin_ui()

        self.root.after(1000, self._refresh_status_loop)

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide_to_tray(self) -> None:
        self.root.withdraw()

    def quit_app(self) -> None:
        self.closing = True
        self.tray.stop()
        if self.uvicorn_server is not None:
            self.uvicorn_server.should_exit = True
        self.root.destroy()

    def run(self) -> None:
        self._check_usb_now()
        self.root.mainloop()


def _acquire_single_instance_mutex():
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\TelemetryGuiMutex")
    already_exists = ctypes.windll.kernel32.GetLastError() == 183
    return mutex, already_exists


def main(argv: list[str] | None = None) -> None:
    _ensure_std_streams()
    parser = argparse.ArgumentParser(description="Telemetry GUI")
    parser.add_argument("--port", type=int, default=DEFAULT_SERVER_PORT)
    parser.add_argument("--minimized", action="store_true", help="Start minimized in system tray")
    args = parser.parse_args(argv)

    _mutex, exists = _acquire_single_instance_mutex()
    if exists:
        if not args.minimized:
            tmp = tk.Tk()
            tmp.withdraw()
            messagebox.showinfo(
                "Telemetry",
                "Telemetry is already running in the background (check your system tray).",
            )
            tmp.destroy()
        return

    win = CommandCenterWindow(port=args.port, start_minimized=args.minimized)
    win.run()


if __name__ == "__main__":
    main()
