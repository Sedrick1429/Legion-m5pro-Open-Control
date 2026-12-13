"""Pure Win32 ctypes foreground process auto-switcher, simple tray icon, and Windows startup helper."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import datetime
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from typing import Any, Callable

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None  # type: ignore[assignment]

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)
_gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIIF_INFO = 0x00000001

TPM_LEFTALIGN = 0x0000
TPM_BOTTOMALIGN = 0x0020
MF_STRING = 0x0000
MF_GRAYED = 0x0001
MF_SEPARATOR = 0x0800
IDI_APPLICATION = 32512

CMD_OPEN_WEB = 1001
CMD_TOGGLE_AUTOSWITCH = 1002
CMD_SANITIZE_EXIT = 1003
CMD_EXIT = 1004
CMD_REFRESH_STATUS = 1005


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HICON),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", ctypes.c_wchar * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", ctypes.c_wchar * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", ctypes.c_wchar * 64),
        ("dwInfoFlags", wintypes.DWORD),
    ]


_user32.GetForegroundWindow.argtypes = []
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_user32.FindWindowW.restype = wintypes.HWND
_user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
_user32.RegisterWindowMessageW.restype = wintypes.UINT

_kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_kernel32.GetModuleHandleW.restype = wintypes.HMODULE
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
]
_kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL

_user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
_user32.DefWindowProcW.restype = LRESULT
_user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
_user32.LoadIconW.restype = wintypes.HICON
_user32.CreateIconIndirect.argtypes = [ctypes.POINTER(ICONINFO)]
_user32.CreateIconIndirect.restype = wintypes.HICON
_user32.DestroyIcon.argtypes = [wintypes.HICON]
_user32.DestroyIcon.restype = wintypes.BOOL
_gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
_gdi32.CreateBitmap.restype = wintypes.HBITMAP
_gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
_gdi32.DeleteObject.restype = wintypes.BOOL
_user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
_user32.RegisterClassExW.restype = wintypes.ATOM
_user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
]
_user32.CreateWindowExW.restype = wintypes.HWND
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
_user32.PostMessageW.restype = wintypes.BOOL
_user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_user32.GetMessageW.restype = wintypes.BOOL
_user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
_user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
_user32.PostQuitMessage.argtypes = [ctypes.c_int]
_user32.CreatePopupMenu.argtypes = []
_user32.CreatePopupMenu.restype = wintypes.HMENU
_user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, WPARAM, wintypes.LPCWSTR]
_user32.TrackPopupMenu.argtypes = [
    wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, wintypes.HWND, ctypes.c_void_p,
]
_user32.DestroyMenu.argtypes = [wintypes.HMENU]
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
_shell32.Shell_NotifyIconW.restype = wintypes.BOOL


def build_mouse_icon_bgra(online: bool = True) -> tuple[bytes, bytes]:
    """Generate a crisp 32x32 BGRA mouse icon bitmap + 1bpp transparency mask."""
    w, h = 32, 32
    bgra = bytearray(w * h * 4)
    mask = bytearray(w * (h // 8))
    accent = (248, 189, 56, 255) if online else (160, 174, 192, 255)
    body = (24, 30, 42, 255)
    seam = (58, 72, 92, 255)
    wheel = (255, 255, 255, 255)
    led = (68, 68, 239, 255) if online else (100, 116, 139, 255)

    for y in range(h):
        for x in range(w):
            dx = (x - 15.5) / 10.5
            dy = (y - 16.0) / 13.5
            r2 = dx * dx + dy * dy
            idx = (y * w + x) * 4
            if r2 <= 1.0:
                if r2 >= 0.78:
                    c = accent
                elif 14 <= x <= 17 and 6 <= y <= 12:
                    c = wheel
                elif y == 13 and 7 <= x <= 24:
                    c = accent
                elif x in (15, 16) and 4 <= y <= 12:
                    c = seam
                elif 11 <= x <= 20 and 22 <= y <= 25:
                    c = led
                else:
                    c = body
                bgra[idx : idx + 4] = bytes(c)
            else:
                # Mask bit 1 = transparent background in Win32 ICONINFO
                mask[y * 4 + (x >> 3)] |= 0x80 >> (x & 7)
    return bytes(bgra), bytes(mask)


def create_custom_mouse_hicon(online: bool = True) -> wintypes.HICON:
    """Create a custom-drawn 32x32 Win32 HICON for the Legion M5 Pro system tray."""
    bgra, mask = build_mouse_icon_bgra(online=online)
    hbm_c = _gdi32.CreateBitmap(32, 32, 1, 32, bgra)
    hbm_m = _gdi32.CreateBitmap(32, 32, 1, 1, mask)
    try:
        if hbm_c and hbm_m:
            ii = ICONINFO(True, 0, 0, hbm_m, hbm_c)
            hicon = _user32.CreateIconIndirect(ctypes.byref(ii))
            if hicon:
                return hicon
    finally:
        if hbm_c:
            _gdi32.DeleteObject(hbm_c)
        if hbm_m:
            _gdi32.DeleteObject(hbm_m)
    return _user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))


def write_mouse_ico_file(path: str, online: bool = True) -> None:
    """Write a standard 32-bit RGBA Windows .ico file containing the custom mouse icon."""
    w, h = 32, 32
    bgra, mask = build_mouse_icon_bgra(online=online)
    xor_rows = b"".join(bgra[y * w * 4 : (y + 1) * w * 4] for y in range(h - 1, -1, -1))
    and_rows = b"".join(mask[y * 4 : (y + 1) * 4] for y in range(h - 1, -1, -1))
    bih = struct.pack("<IIIHHIIIIII", 40, w, h * 2, 1, 32, 0, len(xor_rows) + len(and_rows), 0, 0, 0, 0)
    img_data = bih + xor_rows + and_rows
    icondir = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(img_data), 6 + 16)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(icondir + entry + img_data)


def has_desktop_shell_tray() -> bool:
    """Return True when the Explorer taskbar (Shell_TrayWnd) exists in the current desktop session."""
    return bool(_user32.FindWindowW("Shell_TrayWnd", None))


def get_foreground_exe() -> str:
    """Return lowercased executable filename (e.g. 'cs2.exe') of the active foreground window."""
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    hproc = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        if not _kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            return ""
        return os.path.basename(buf.value).lower()
    finally:
        _kernel32.CloseHandle(hproc)


class ForegroundAutoSwitcher:
    """Polls active foreground window and triggers registered profile switches automatically."""

    def __init__(
        self,
        config_path: str,
        apply_profile_fn: Callable[[str, str], dict[str, Any]],
    ) -> None:
        self.config_path = config_path
        self.apply_profile_fn = apply_profile_fn
        self._lock = threading.RLock()
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None

        self.enabled: bool = False
        self.default_profile_id: str = ""
        self.rules: list[dict[str, Any]] = []

        self.current_exe: str = ""
        self.recent_exes: list[str] = []
        self.active_profile_id: str = ""
        self.last_error: str | None = None
        self.history: list[dict[str, Any]] = []

        self._load_config()

    def _load_config(self) -> None:
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.enabled = bool(data.get("enabled", False))
            self.default_profile_id = str(data.get("default_profile_id", ""))
            self.rules = list(data.get("rules", []))
        except Exception:
            pass

    def _save_config(self) -> None:
        os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
        data = {
            "enabled": self.enabled,
            "default_profile_id": self.default_profile_id,
            "rules": self.rules,
        }
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def match_profile(self, exe_name: str) -> str:
        """Return matching profile_id for exe_name or fallback default_profile_id."""
        norm = exe_name.strip().lower()
        for r in self.rules:
            if not r.get("enabled", True):
                continue
            target_exe = str(r.get("exe", "")).strip().lower()
            if target_exe and target_exe == norm:
                return str(r.get("profile_id", ""))
        return self.default_profile_id

    def update_config(
        self,
        enabled: bool | None = None,
        default_profile_id: str | None = None,
        rules: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if enabled is not None:
                self.enabled = bool(enabled)
            if default_profile_id is not None:
                self.default_profile_id = str(default_profile_id)
            if rules is not None:
                cleaned = []
                for r in rules:
                    exe = str(r.get("exe", "")).strip().lower()
                    pid = str(r.get("profile_id", "")).strip()
                    if exe and pid:
                        cleaned.append({
                            "exe": exe,
                            "profile_id": pid,
                            "enabled": bool(r.get("enabled", True)),
                        })
                self.rules = cleaned
            self._save_config()

        if self.enabled:
            self.start()
        else:
            self.stop()
        return self.status()

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop_evt.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def tick_once(self, exe_override: str | None = None) -> str | None:
        """Run one detection/switch cycle (also usable directly in unit tests)."""
        exe = (exe_override if exe_override is not None else get_foreground_exe()).strip().lower()
        if not exe:
            return None
        with self._lock:
            self.current_exe = exe
            if exe not in self.recent_exes:
                self.recent_exes.insert(0, exe)
                self.recent_exes = self.recent_exes[:15]
            if not self.enabled:
                return None
            target_profile = self.match_profile(exe)
            if not target_profile or target_profile == self.active_profile_id:
                return None

        try:
            self.apply_profile_fn(target_profile, exe)
            with self._lock:
                self.active_profile_id = target_profile
                self.last_error = None
                self.history.insert(0, {
                    "ts": datetime.datetime.now().strftime("%H:%M:%S"),
                    "exe": exe,
                    "profile_id": target_profile,
                    "ok": True,
                    "msg": "切换成功",
                })
                self.history = self.history[:30]
            return target_profile
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
                self.history.insert(0, {
                    "ts": datetime.datetime.now().strftime("%H:%M:%S"),
                    "exe": exe,
                    "profile_id": target_profile,
                    "ok": False,
                    "msg": str(exc),
                })
                self.history = self.history[:30]
            return None

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            self.tick_once()
            self._stop_evt.wait(0.6)

    def status(self) -> dict[str, Any]:
        live_exe = get_foreground_exe()
        with self._lock:
            if live_exe and live_exe not in self.recent_exes:
                self.recent_exes.insert(0, live_exe)
                self.recent_exes = self.recent_exes[:15]
            return {
                "enabled": self.enabled,
                "running": bool(self._thread and self._thread.is_alive()),
                "default_profile_id": self.default_profile_id,
                "rules": list(self.rules),
                "current_exe": live_exe or self.current_exe,
                "recent_exes": list(self.recent_exes),
                "active_profile_id": self.active_profile_id,
                "last_error": self.last_error,
                "history": list(self.history),
            }


class Win32TrayIcon:
    """Clean Windows notification-area tray icon for quick console access and safe exit."""

    def __init__(
        self,
        url: str,
        on_toggle_autoswitch: Callable[[], None],
        on_sanitize_exit: Callable[[], None],
        on_exit: Callable[[], None],
        on_refresh_status: Callable[[], None] | None = None,
        get_status_summary: Callable[[], str] | None = None,
        lang: str = "zh",
    ) -> None:
        self.url = url
        self.on_toggle_autoswitch = on_toggle_autoswitch
        self.on_sanitize_exit = on_sanitize_exit
        self.on_exit = on_exit
        self.on_refresh_status = on_refresh_status
        self.get_status_summary = get_status_summary
        self.lang = "en" if str(lang).lower().startswith("en") else "zh"

        self._tray_lock = threading.Lock()
        self._hwnd: wintypes.HWND | None = None
        self._nid: NOTIFYICONDATAW | None = None
        self._custom_hicon: wintypes.HICON | None = None
        self._last_online_icon: bool | None = None
        self._last_status_args: dict[str, Any] | None = None
        self._thread: threading.Thread | None = None
        self._wndproc_ref = None
        self.tray_added: bool = False
        self.last_error: str | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._hwnd:
            try:
                _user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        with self._tray_lock:
            if self._custom_hicon:
                _user32.DestroyIcon(self._custom_hicon)
                self._custom_hicon = None

    def get_menu_labels(self) -> dict[str, str]:
        """Return localized tray menu & fallback labels matching current language."""
        if self.lang == "en":
            return {
                "title": "Legion M5 Pro Open Control",
                "open_web": f"Open Control Hub ({self.url})",
                "refresh": "Refresh Mouse Status",
                "toggle_as": "Toggle Foreground Auto-Switch",
                "sanitize_exit": "Restore Official Compat & Exit",
                "exit": "Exit Open Control",
            }
        return {
            "title": "Legion M5 Pro 开源控制端",
            "open_web": f"打开控制台 ({self.url})",
            "refresh": "立即刷新状态",
            "toggle_as": "开启 / 暂停前台自动切配置",
            "sanitize_exit": "转为官方兼容模式并退出",
            "exit": "退出开源控制端",
        }

    def format_tooltip(
        self,
        battery: int | None = None,
        online: bool = False,
        dpi_val: int | None = None,
        dpi_stage: int | None = None,
        polling_hz: int | None = None,
        autoswitch_on: bool = False,
        initialized: bool = True,
        connection_mode: str = "",
    ) -> str:
        """Format localized tray hover tooltip text within Win32 128-char szTip limit."""
        if not initialized:
            if self.lang == "en":
                return f"Legion M5 Pro Open Control\nDouble-click: {self.url}"[:125]
            return f"Legion M5 Pro 开源控制端\n双击打开: {self.url}"[:125]
        is_wired = ("有线" in connection_mode) or ("USB" in connection_mode.upper()) or ("WIRED" in connection_mode.upper())
        if self.lang == "en":
            if online and is_wired and battery is not None:
                stat_str = f"Online · USB Charging {battery}%"
            elif online and is_wired:
                stat_str = "Online · USB Charging"
            elif online and battery is not None:
                stat_str = f"Online · Bat {battery}%"
            elif online:
                stat_str = "Online"
            else:
                stat_str = "Offline / Sleep"
            perf_parts = []
            if dpi_val:
                st_txt = f"Stage {dpi_stage + 1} " if dpi_stage is not None else ""
                perf_parts.append(f"{st_txt}{dpi_val} DPI")
            if polling_hz:
                perf_parts.append(f"{polling_hz}Hz")
            perf_str = " · ".join(perf_parts) if perf_parts else "--"
            tip = f"Legion M5 Pro Open Control\nState: {stat_str}\nPerf: {perf_str} | Auto-Switch: {'ON' if autoswitch_on else 'OFF'}"
            return tip[:125]
        if online and is_wired and battery is not None:
            stat_str = f"在线 · 有线充电 {battery}%"
        elif online and is_wired:
            stat_str = "在线 · 有线充电中"
        elif online and battery is not None:
            stat_str = f"在线 · 电量 {battery}%"
        elif online:
            stat_str = "在线"
        else:
            stat_str = "离线/休眠"
        perf_parts = []
        if dpi_val:
            st_txt = f"第{dpi_stage + 1}档 " if dpi_stage is not None else ""
            perf_parts.append(f"{st_txt}{dpi_val} DPI")
        if polling_hz:
            perf_parts.append(f"{polling_hz}Hz")
        perf_str = " · ".join(perf_parts) if perf_parts else "--"
        tip = f"Legion M5 Pro 开源控制端\n状态: {stat_str}\n性能: {perf_str} | 自切换: {'开' if autoswitch_on else '关'}"
        return tip[:125]

    def set_language(self, lang: str) -> None:
        """Switch tray tooltip and context menu language cleanly at runtime."""
        self.lang = "en" if str(lang).lower().startswith("en") else "zh"
        if self._last_status_args is not None:
            self.update_status(**self._last_status_args)
            return
        with self._tray_lock:
            if not self._nid or not self._hwnd or not self.tray_added:
                return
            self._nid.uFlags = NIF_TIP
            self._nid.szTip = self.format_tooltip(initialized=False)
            _shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))

    def update_status(
        self,
        battery: int | None,
        online: bool = True,
        dpi_val: int | None = None,
        dpi_stage: int | None = None,
        polling_hz: int | None = None,
        autoswitch_on: bool = False,
        connection_mode: str = "",
    ) -> None:
        """Update tray custom mouse icon & rich multi-line hover tooltip cleanly."""
        self._last_status_args = {
            "battery": battery,
            "online": online,
            "dpi_val": dpi_val,
            "dpi_stage": dpi_stage,
            "polling_hz": polling_hz,
            "autoswitch_on": autoswitch_on,
            "connection_mode": connection_mode,
        }
        tip_text = self.format_tooltip(**self._last_status_args, initialized=True)

        with self._tray_lock:
            if not self._nid or not self._hwnd or not self.tray_added:
                return
            uflags = NIF_TIP
            old_icon = None
            if self._last_online_icon != bool(online):
                new_icon = create_custom_mouse_hicon(online=bool(online))
                old_icon = self._custom_hicon
                self._custom_hicon = new_icon
                self._last_online_icon = bool(online)
                self._nid.hIcon = new_icon
                uflags |= NIF_ICON
            self._nid.uFlags = uflags
            self._nid.szTip = tip_text[:125]
            _shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))
            if old_icon:
                _user32.DestroyIcon(old_icon)

    def show_balloon(self, title: str, msg: str) -> None:
        """Display a native Windows tray balloon tooltip when tray icon is mounted."""
        with self._tray_lock:
            if not self._nid or not self._hwnd or not self.tray_added:
                return
            self._nid.uFlags = NIF_INFO
            self._nid.szInfoTitle = title[:60]
            self._nid.szInfo = msg[:240]
            self._nid.dwInfoFlags = NIIF_INFO
            _shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))

    def _add_tray_icon(self) -> None:
        with self._tray_lock:
            if not self._nid or not self._hwnd:
                return
            ok = bool(_shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid)))
            self.tray_added = ok
            if not ok:
                err = ctypes.get_last_error()
                self.last_error = f"Shell_NotifyIconW failed (err=0x{err & 0xFFFFFFFF:08x})"
            else:
                self.last_error = None

    def _run_loop(self) -> None:
        cls_name = f"M5ProOpenTray_{int(time.time() * 1000)}"
        wm_taskbar_created = _user32.RegisterWindowMessageW("TaskbarCreated")
        hinst = _kernel32.GetModuleHandleW(None)

        def wnd_proc(hwnd: wintypes.HWND, msg: int, wparam: int, lparam: int) -> int:
            if msg == wm_taskbar_created and wm_taskbar_created != 0:
                self._add_tray_icon()
                return 0
            if msg == WM_TRAYICON:
                ev = lparam & 0xFFFF
                if ev == WM_LBUTTONDBLCLK:
                    webbrowser.open(self.url)
                elif ev == WM_RBUTTONUP:
                    pt = wintypes.POINT()
                    _user32.GetCursorPos(ctypes.byref(pt))
                    hmenu = _user32.CreatePopupMenu()
                    labels = self.get_menu_labels()
                    if self.get_status_summary:
                        try:
                            sum_txt = self.get_status_summary()
                        except Exception:
                            sum_txt = labels["title"]
                        _user32.AppendMenuW(hmenu, MF_STRING | MF_GRAYED, 0, sum_txt[:80])
                        _user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                    _user32.AppendMenuW(hmenu, MF_STRING, CMD_OPEN_WEB, labels["open_web"])
                    if self.on_refresh_status:
                        _user32.AppendMenuW(hmenu, MF_STRING, CMD_REFRESH_STATUS, labels["refresh"])
                    _user32.AppendMenuW(hmenu, MF_STRING, CMD_TOGGLE_AUTOSWITCH, labels["toggle_as"])
                    _user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                    _user32.AppendMenuW(hmenu, MF_STRING, CMD_SANITIZE_EXIT, labels["sanitize_exit"])
                    _user32.AppendMenuW(hmenu, MF_STRING, CMD_EXIT, labels["exit"])
                    _user32.SetForegroundWindow(hwnd)
                    _user32.TrackPopupMenu(hmenu, TPM_LEFTALIGN | TPM_BOTTOMALIGN, pt.x, pt.y, 0, hwnd, None)
                    _user32.DestroyMenu(hmenu)
                return 0
            if msg == WM_COMMAND:
                cid = wparam & 0xFFFF
                if cid == CMD_OPEN_WEB:
                    webbrowser.open(self.url)
                elif cid == CMD_REFRESH_STATUS and self.on_refresh_status:
                    threading.Thread(target=self.on_refresh_status, daemon=True).start()
                elif cid == CMD_TOGGLE_AUTOSWITCH:
                    self.on_toggle_autoswitch()
                elif cid == CMD_SANITIZE_EXIT:
                    self.on_sanitize_exit()
                elif cid == CMD_EXIT:
                    self.on_exit()
                return 0
            if msg == WM_DESTROY:
                with self._tray_lock:
                    if self._nid and self.tray_added:
                        _shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
                        self.tray_added = False
                    if self._custom_hicon:
                        _user32.DestroyIcon(self._custom_hicon)
                        self._custom_hicon = None
                _user32.PostQuitMessage(0)
                return 0
            return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(wnd_proc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = cls_name
        _user32.RegisterClassExW(ctypes.byref(wc))

        hwnd = _user32.CreateWindowExW(0, cls_name, "M5ProTray", 0, 0, 0, 0, 0, None, None, hinst, None)
        if not hwnd:
            self.last_error = f"CreateWindowExW failed (err={ctypes.get_last_error()})"
            return
        self._hwnd = hwnd

        init_hicon = create_custom_mouse_hicon(online=True)
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = init_hicon
        nid.szTip = self.format_tooltip(initialized=False)
        with self._tray_lock:
            self._custom_hicon = init_hicon
            self._last_online_icon = True
            self._nid = nid
        self._add_tray_icon()

        msg = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(msg))
            _user32.DispatchMessageW(ctypes.byref(msg))


DEFAULT_RUN_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
DEFAULT_RUN_VALUE = "LegionM5ProOpenDriver"


class WindowsStartupManager:
    """Manage HKCU CurrentVersion\\Run entry and launcher path resolution cleanly."""

    def __init__(
        self,
        base_dir: str,
        port: int = 18750,
        reg_subkey: str = DEFAULT_RUN_SUBKEY,
        value_name: str = DEFAULT_RUN_VALUE,
    ) -> None:
        self.base_dir = base_dir
        self.port = int(port)
        self.reg_subkey = reg_subkey
        self.value_name = value_name

    def find_pythonw(self) -> str:
        exe_dir = os.path.dirname(sys.executable)
        cand = os.path.join(exe_dir, "pythonw.exe")
        if os.path.exists(cand):
            return cand
        which_pyw = shutil.which("pythonw.exe")
        if which_pyw and os.path.exists(which_pyw):
            return which_pyw
        return sys.executable

    def expected_command(self) -> str:
        pyw = self.find_pythonw()
        srv = os.path.join(self.base_dir, "server.py")
        return f'"{pyw}" "{srv}" --host 127.0.0.1 --port {self.port} --tray --no-browser --replace'

    def status(self, tray_added: bool | None = None) -> dict[str, Any]:
        reg_cmd = ""
        enabled = False
        reg_err = None
        if winreg is not None:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.reg_subkey, 0, winreg.KEY_READ) as key:
                    val, _ = winreg.QueryValueEx(key, self.value_name)
                    reg_cmd = str(val)
                    enabled = bool(reg_cmd.strip())
            except FileNotFoundError:
                pass
            except OSError as exc:
                reg_err = str(exc)

        shell_tray = has_desktop_shell_tray()
        ico_path = os.path.join(self.base_dir, "web", "m5pro.ico")
        if not os.path.exists(ico_path):
            try:
                write_mouse_ico_file(ico_path, online=True)
            except Exception:
                pass
        return {
            "enabled": enabled,
            "command": reg_cmd,
            "expected_command": self.expected_command(),
            "pythonw_path": self.find_pythonw(),
            "bat_path": os.path.join(self.base_dir, "start_web_driver.bat"),
            "vbs_path": os.path.join(self.base_dir, "start_tray_silent.vbs"),
            "hub_vbs_path": os.path.join(self.base_dir, "start_hub_shortcut.vbs"),
            "ico_path": ico_path,
            "workspace_lnk_path": os.path.join(self.base_dir, "Legion M5 Pro.lnk"),
            "tray_supported": shell_tray,
            "tray_added": bool(tray_added) if tray_added is not None else shell_tray,
            "error": reg_err,
        }

    def create_shortcut(self, dest_dir: str | None = None, filename: str = "Legion M5 Pro.lnk") -> str:
        """Create a double-clickable Windows .lnk shortcut using the custom M5 Pro mouse icon."""
        ico_path = os.path.join(self.base_dir, "web", "m5pro.ico")
        write_mouse_ico_file(ico_path, online=True)
        vbs_path = os.path.join(self.base_dir, "start_hub_shortcut.vbs")
        target_dir = dest_dir or os.path.join(os.environ.get("USERPROFILE", self.base_dir), "Desktop")
        os.makedirs(target_dir, exist_ok=True)
        lnk_path = os.path.join(target_dir, filename)

        env = os.environ.copy()
        env["M5P_LNK_PATH"] = lnk_path
        env["M5P_VBS_PATH"] = vbs_path
        env["M5P_ICO_PATH"] = ico_path
        env["M5P_WORK_DIR"] = self.base_dir
        ps_cmd = (
            "$ws = New-Object -ComObject WScript.Shell; "
            "$sc = $ws.CreateShortcut($env:M5P_LNK_PATH); "
            "$sc.TargetPath = 'wscript.exe'; "
            "$sc.Arguments = '\"' + $env:M5P_VBS_PATH + '\"'; "
            "$sc.WorkingDirectory = $env:M5P_WORK_DIR; "
            "$sc.IconLocation = $env:M5P_ICO_PATH + ',0'; "
            "$sc.Description = 'Legion M5 Pro Open Driver Hub'; "
            "$sc.Save()"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode != 0 or not os.path.exists(lnk_path):
            raise RuntimeError(f"创建快捷方式失败: {proc.stderr or proc.stdout}")
        return lnk_path

    def set_enabled(self, enable: bool, tray_added: bool | None = None) -> dict[str, Any]:
        if winreg is None:
            raise RuntimeError("当前平台不支持 Windows 注册表自启")
        if enable:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.reg_subkey) as key:
                winreg.SetValueEx(key, self.value_name, 0, winreg.REG_SZ, self.expected_command())
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.reg_subkey, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, self.value_name)
            except FileNotFoundError:
                pass
        return self.status(tray_added=tray_added)
