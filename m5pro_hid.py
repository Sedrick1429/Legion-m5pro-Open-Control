"""Win32 ctypes HID transport and snapshot manager for Lenovo Legion M5 Pro.

Zero third-party dependencies. Uses setupapi.dll, hid.dll, kernel32.dll directly.
Implements the exact CDevG5MS 520-byte Feature Report protocol and 8-byte Interrupt listener
verified from LENOVOAPI_M5PRO_20240523.dll.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import datetime
import json
import os
import subprocess
import threading
import time
import uuid
from typing import Any, Callable

import m5pro_codec as codec

VENDOR_ID = 0x17EF
PID_WIRED = 0x618A
PID_WIRELESS = 0x618B
TARGET_PIDS = {PID_WIRED: "有线 USB", PID_WIRELESS: "2.4G 无线接收器"}

REQ_USAGE_PAGE = 0xFF02
REQ_USAGE = 0x02
REQ_FEATURE_LEN = 520
REQ_INPUT_LEN = 8
REPORT_ID = 0x09

# Win32 constants
DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
IS_64BIT = ctypes.sizeof(ctypes.c_void_p) == 8


class OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_size_t),
        ("InternalHigh", ctypes.c_size_t),
        ("Offset", wintypes.DWORD),
        ("OffsetHigh", wintypes.DWORD),
        ("hEvent", wintypes.HANDLE),
    ]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.c_size_t),
    ]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("VendorID", wintypes.USHORT),
        ("ProductID", wintypes.USHORT),
        ("VersionNumber", wintypes.USHORT),
    ]


class HIDP_VALUE_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", wintypes.USHORT),
        ("ReportID", ctypes.c_ubyte),
        ("IsAlias", ctypes.c_ubyte),
        ("BitField", wintypes.USHORT),
        ("LinkCollection", wintypes.USHORT),
        ("LinkUsage", wintypes.USHORT),
        ("LinkUsagePage", wintypes.USHORT),
        ("IsRange", ctypes.c_ubyte),
        ("IsStringRange", ctypes.c_ubyte),
        ("IsDesignatorRange", ctypes.c_ubyte),
        ("IsAbsolute", ctypes.c_ubyte),
        ("HasNull", ctypes.c_ubyte),
        ("Reserved", ctypes.c_ubyte),
        ("BitSize", wintypes.USHORT),
        ("ReportCount", wintypes.USHORT),
        ("Reserved2", wintypes.USHORT * 5),
        ("UnitsExp", wintypes.ULONG),
        ("Units", wintypes.ULONG),
        ("LogicalMin", ctypes.c_long),
        ("LogicalMax", ctypes.c_long),
        ("PhysicalMin", ctypes.c_long),
        ("PhysicalMax", ctypes.c_long),
        ("UsageMin", wintypes.USHORT),
        ("UsageMax", wintypes.USHORT),
        ("StringMin", wintypes.USHORT),
        ("StringMax", wintypes.USHORT),
        ("DesignatorMin", wintypes.USHORT),
        ("DesignatorMax", wintypes.USHORT),
        ("DataIndexMin", wintypes.USHORT),
        ("DataIndexMax", wintypes.USHORT),
        ("Reserved3", wintypes.USHORT * 2),
    ]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


# Bind Win32 DLLs lazily/safely
_hid = ctypes.WinDLL("hid.dll")
_setupapi = ctypes.WinDLL("setupapi.dll")
_kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)

_hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
_hid.HidD_GetHidGuid.restype = None

_hid.HidD_GetAttributes.argtypes = [wintypes.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
_hid.HidD_GetAttributes.restype = wintypes.BOOLEAN

_hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
_hid.HidD_GetPreparsedData.restype = wintypes.BOOLEAN

_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidD_FreePreparsedData.restype = wintypes.BOOLEAN

_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
_hid.HidP_GetCaps.restype = ctypes.c_long

_hid.HidP_GetValueCaps.argtypes = [
    ctypes.c_int,
    ctypes.POINTER(HIDP_VALUE_CAPS),
    ctypes.POINTER(wintypes.USHORT),
    ctypes.c_void_p,
]
_hid.HidP_GetValueCaps.restype = ctypes.c_long

_hid.HidD_GetProductString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_GetProductString.restype = wintypes.BOOLEAN

_hid.HidD_GetManufacturerString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_GetManufacturerString.restype = wintypes.BOOLEAN

_hid.HidD_GetIndexedString.argtypes = [wintypes.HANDLE, wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_GetIndexedString.restype = wintypes.BOOLEAN

_hid.HidD_SetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_SetFeature.restype = wintypes.BOOLEAN

_hid.HidD_GetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_GetFeature.restype = wintypes.BOOLEAN

_setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p

_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(GUID),
    wintypes.DWORD,
    ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
]
_setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOLEAN

_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
_setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOLEAN

_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
_setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOLEAN

_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
_kernel32.CreateFileW.restype = wintypes.HANDLE

_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOLEAN

_kernel32.ReadFile.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
_kernel32.ReadFile.restype = wintypes.BOOLEAN

_kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
_kernel32.CancelIoEx.restype = wintypes.BOOLEAN

_kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateEventW.restype = wintypes.HANDLE

_kernel32.SetEvent.argtypes = [wintypes.HANDLE]
_kernel32.SetEvent.restype = wintypes.BOOL

_kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
_kernel32.ResetEvent.restype = wintypes.BOOL

_kernel32.WaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL, wintypes.DWORD]
_kernel32.WaitForMultipleObjects.restype = wintypes.DWORD

_kernel32.GetOverlappedResult.argtypes = [wintypes.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wintypes.DWORD), wintypes.BOOL]
_kernel32.GetOverlappedResult.restype = wintypes.BOOL


def check_official_process_running() -> list[dict[str, Any]]:
    """Detect whether LEGION EDGE.exe is running so we prevent shared-handle contention."""
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq LEGION EDGE.exe", "/FO", "CSV", "/NH"],
            text=True,
            creationflags=0x08000000,
        )
        procs = []
        for line in out.strip().splitlines():
            if "LEGION EDGE.exe" in line:
                parts = [p.strip('"') for p in line.split(",")]
                if len(parts) >= 2:
                    procs.append({"name": parts[0], "pid": parts[1]})
        return procs
    except Exception:
        return []


def _read_hid_string(handle: Any, fn: Any, *prefix_args: Any) -> str | None:
    sbuf = ctypes.create_unicode_buffer(256)
    if fn(handle, *prefix_args, sbuf, ctypes.sizeof(sbuf)):
        return sbuf.value or None
    return None


def _inspect_vendor_hid_collection(handle: Any, path: str, attrs: HIDD_ATTRIBUTES, caps: HIDP_CAPS, preparsed: Any) -> dict[str, Any]:
    """Extract USB strings, Feature/Input value caps, and safe read-only Feature probes (FF00/FF01)."""
    value_caps: list[dict[str, Any]] = []
    for rtype_id, rtype_name, count in [
        (0, "Input", caps.NumberInputValueCaps),
        (2, "Feature", caps.NumberFeatureValueCaps),
    ]:
        if count > 0:
            arr = (HIDP_VALUE_CAPS * count)()
            n = wintypes.USHORT(count)
            if _hid.HidP_GetValueCaps(rtype_id, arr, ctypes.byref(n), preparsed) >= 0:
                for i in range(n.value):
                    vc = arr[i]
                    value_caps.append({
                        "type": rtype_name,
                        "report_id": vc.ReportID,
                        "usage_page": f"0x{vc.UsagePage:04x}",
                        "usage_min": f"0x{vc.UsageMin:04x}",
                        "usage_max": f"0x{vc.UsageMax:04x}",
                        "bit_size": vc.BitSize,
                        "report_count": vc.ReportCount,
                    })

    idx_strs: dict[int, str] = {}
    for si in range(1, 5):
        s = _read_hid_string(handle, _hid.HidD_GetIndexedString, si)
        if s:
            idx_strs[si] = s

    # Safely read Feature Report ONLY for passive extra vendor pages (never SetFeature here).
    safe_feature_reads: list[dict[str, Any]] = []
    if caps.UsagePage in (0xFF00, 0xFF01) and caps.FeatureReportByteLength > 0:
        fids = sorted({vc["report_id"] for vc in value_caps if vc["type"] == "Feature"} or {0})
        for rid in fids:
            fbuf = (ctypes.c_ubyte * caps.FeatureReportByteLength)()
            fbuf[0] = rid & 0xFF
            ok = bool(_hid.HidD_GetFeature(handle, fbuf, caps.FeatureReportByteLength))
            safe_feature_reads.append({
                "report_id": rid,
                "ok": ok,
                "data_hex": bytes(fbuf).hex(" ") if ok else None,
            })

    return {
        "path": path,
        "vid": attrs.VendorID,
        "vid_hex": f"0x{attrs.VendorID:04x}",
        "pid": attrs.ProductID,
        "pid_hex": f"0x{attrs.ProductID:04x}",
        "connection_mode": TARGET_PIDS.get(attrs.ProductID, "其他 Lenovo 设备"),
        "fw_version": attrs.VersionNumber,
        "fw_version_hex": f"0x{attrs.VersionNumber:04x}",
        "usage_page": caps.UsagePage,
        "usage_page_hex": f"0x{caps.UsagePage:04x}",
        "usage": caps.Usage,
        "usage_hex": f"0x{caps.Usage:02x}",
        "in_len": caps.InputReportByteLength,
        "out_len": caps.OutputReportByteLength,
        "feat_len": caps.FeatureReportByteLength,
        "manufacturer": _read_hid_string(handle, _hid.HidD_GetManufacturerString),
        "product": _read_hid_string(handle, _hid.HidD_GetProductString),
        "indexed_strings": idx_strs,
        "value_caps": value_caps,
        "safe_feature_reads": safe_feature_reads,
    }


def _scan_hid_interfaces(vid_filter: int = VENDOR_ID, collect_all_collections: bool = False) -> list[dict[str, Any]]:
    """Shared SetupDi/HID enumeration for M5 Pro control endpoints or all vendor collections."""
    hid_guid = GUID()
    _hid.HidD_GetHidGuid(ctypes.byref(hid_guid))

    dev_info = _setupapi.SetupDiGetClassDevsW(
        ctypes.byref(hid_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if dev_info == INVALID_HANDLE_VALUE:
        return []

    found: list[dict[str, Any]] = []
    try:
        idx = 0
        if_data = SP_DEVICE_INTERFACE_DATA()
        if_data.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
        while _setupapi.SetupDiEnumDeviceInterfaces(
            dev_info, None, ctypes.byref(hid_guid), idx, ctypes.byref(if_data)
        ):
            idx += 1
            req_size = wintypes.DWORD(0)
            _setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, ctypes.byref(if_data), None, 0, ctypes.byref(req_size), None
            )
            if req_size.value == 0:
                continue

            buf = ctypes.create_string_buffer(req_size.value)
            # Detail struct cbSize is 8 on 64-bit Windows, 6 on 32-bit Windows.
            ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = 8 if IS_64BIT else 6
            if not _setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, ctypes.byref(if_data), buf, req_size.value, None, None
            ):
                continue

            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            handle = _kernel32.CreateFileW(
                path,
                GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                0,
                None,
            )
            if handle == INVALID_HANDLE_VALUE:
                handle = _kernel32.CreateFileW(
                    path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None
                )
            if handle == INVALID_HANDLE_VALUE:
                continue

            try:
                attrs = HIDD_ATTRIBUTES()
                attrs.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
                if not _hid.HidD_GetAttributes(handle, ctypes.byref(attrs)):
                    continue
                if attrs.VendorID != vid_filter:
                    continue
                if not collect_all_collections and attrs.ProductID not in TARGET_PIDS:
                    continue

                preparsed = ctypes.c_void_p()
                if not _hid.HidD_GetPreparsedData(handle, ctypes.byref(preparsed)):
                    continue
                try:
                    caps = HIDP_CAPS()
                    if _hid.HidP_GetCaps(preparsed, ctypes.byref(caps)) < 0:
                        continue
                    if collect_all_collections:
                        found.append(_inspect_vendor_hid_collection(handle, path, attrs, caps, preparsed))
                    else:
                        matched = (
                            caps.UsagePage == REQ_USAGE_PAGE
                            and caps.Usage == REQ_USAGE
                            and caps.FeatureReportByteLength == REQ_FEATURE_LEN
                            and caps.InputReportByteLength == REQ_INPUT_LEN
                        )
                        if matched:
                            found.append({
                                "path": path,
                                "vid": attrs.VendorID,
                                "pid": attrs.ProductID,
                                "pid_hex": f"0x{attrs.ProductID:04x}",
                                "connection_mode": TARGET_PIDS[attrs.ProductID],
                                "fw_version": attrs.VersionNumber,
                                "fw_version_hex": f"0x{attrs.VersionNumber:04x}",
                                "usage_page": caps.UsagePage,
                                "usage": caps.Usage,
                                "feature_len": caps.FeatureReportByteLength,
                                "input_len": caps.InputReportByteLength,
                            })
                finally:
                    _hid.HidD_FreePreparsedData(preparsed)
            finally:
                _kernel32.CloseHandle(handle)
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(dev_info)
    return found


def enumerate_m5pro_interfaces() -> list[dict[str, Any]]:
    """Enumerate all HID interfaces matching Legion M5 Pro vendor/product/vendor-page caps."""
    found = _scan_hid_interfaces(vid_filter=VENDOR_ID, collect_all_collections=False)
    # Prefer wired interface first if both wired cable and 2.4G receiver are plugged in
    found.sort(key=lambda d: 0 if d["pid"] == PID_WIRED else 1)
    return found


def enumerate_all_vendor_collections(vid: int = VENDOR_ID) -> list[dict[str, Any]]:
    """Enumerate every HID collection for VID_17EF including 0xFF00/0xFF01 vendor pages."""
    return _scan_hid_interfaces(vid_filter=vid, collect_all_collections=True)


class M5ProDevice:
    """Thread-safe HID Feature transport for Legion M5 Pro."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._handle: Any = None
        self._listen_handle: Any = None
        self.device_info: dict[str, Any] | None = None
        self.ack_wait_ms: int = 25
        self.read_wait_ms: int = 5
        self._listener_thread: threading.Thread | None = None
        self._listener_stop = threading.Event()
        self._stop_os_event: Any = None
        self._ack_event = threading.Event()
        self._wired_battery_supported: bool | None = None
        self.input_log: list[dict[str, Any]] = []
        self.on_input_event: Callable[[dict[str, Any]], None] | None = None

    def is_open(self) -> bool:
        return self._handle is not None

    def open(self, preferred_pid: int | None = None, strict_pid: bool = False) -> dict[str, Any]:
        with self._lock:
            self.close()
            devs = enumerate_m5pro_interfaces()
            if not devs:
                raise RuntimeError("未检测到 Legion M5 Pro 控制接口 (VID=0x17EF, PID=0x618A/0x618B)")
            target = None
            if preferred_pid is not None:
                for d in devs:
                    if d["pid"] == preferred_pid:
                        target = d
                        break
                if target is None and strict_pid:
                    mode_name = TARGET_PIDS.get(preferred_pid, f"0x{preferred_pid:04x}")
                    raise RuntimeError(f"未检测到指定的连接模式接口：{mode_name} (PID=0x{preferred_pid:04x})")
            if target is None:
                target = devs[0]

            handle = _kernel32.CreateFileW(
                target["path"],
                GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                0,
                None,
            )
            if handle == INVALID_HANDLE_VALUE:
                err = ctypes.get_last_error()
                raise OSError(err, f"打开 M5 Pro HID 节点失败 (WinErr={err})，请检查是否被官方驱动占用或权限不足")

            self._handle = handle
            self.device_info = target
            return dict(target)

    def close(self) -> None:
        with self._lock:
            self.stop_listener()
            self._wired_battery_supported = None
            if self._handle is not None:
                _kernel32.CloseHandle(self._handle)
                self._handle = None
                self.device_info = None

    def start_listener(self) -> bool:
        with self._lock:
            if not self._handle or not self.device_info:
                raise RuntimeError("设备未打开")
            if self._listener_thread and self._listener_thread.is_alive():
                return True
            if self._listen_handle is None:
                lh = _kernel32.CreateFileW(
                    self.device_info["path"],
                    GENERIC_READ,
                    FILE_SHARE_READ | FILE_SHARE_WRITE,
                    None,
                    OPEN_EXISTING,
                    FILE_FLAG_OVERLAPPED,
                    None,
                )
                if lh == INVALID_HANDLE_VALUE:
                    err = ctypes.get_last_error()
                    raise OSError(err, f"打开异步监听句柄失败 (WinErr={err})")
                self._listen_handle = lh
            if self._stop_os_event is None:
                self._stop_os_event = _kernel32.CreateEventW(None, True, False, None)
            else:
                _kernel32.ResetEvent(self._stop_os_event)
            self._listener_stop.clear()
            self._listener_thread = threading.Thread(target=self._listen_loop, daemon=True)
            self._listener_thread.start()
            return True

    def stop_listener(self) -> None:
        self._listener_stop.set()
        if self._stop_os_event is not None:
            _kernel32.SetEvent(self._stop_os_event)
        if self._listen_handle is not None:
            try:
                _kernel32.CancelIoEx(self._listen_handle, None)
            except Exception:
                pass
        if self._listener_thread and self._listener_thread.is_alive():
            self._listener_thread.join(timeout=1.0)
        self._listener_thread = None
        if self._listen_handle is not None:
            _kernel32.CloseHandle(self._listen_handle)
            self._listen_handle = None
        if self._stop_os_event is not None:
            _kernel32.CloseHandle(self._stop_os_event)
            self._stop_os_event = None

    def _listen_loop(self) -> None:
        io_evt = _kernel32.CreateEventW(None, True, False, None)
        if not io_evt:
            return
        buf = (ctypes.c_ubyte * REQ_INPUT_LEN)()
        bytes_read = wintypes.DWORD(0)
        handles = (wintypes.HANDLE * 2)(io_evt, self._stop_os_event)
        try:
            while not self._listener_stop.is_set() and self._listen_handle is not None:
                _kernel32.ResetEvent(io_evt)
                ov = OVERLAPPED()
                ov.hEvent = io_evt
                ok = _kernel32.ReadFile(self._listen_handle, buf, REQ_INPUT_LEN, ctypes.byref(bytes_read), ctypes.byref(ov))
                if not ok:
                    err = ctypes.get_last_error()
                    if err != ERROR_IO_PENDING:
                        time.sleep(0.05)
                        continue
                    wait_res = _kernel32.WaitForMultipleObjects(2, handles, False, 500)
                    if wait_res == WAIT_OBJECT_0 + 1 or self._listener_stop.is_set():
                        _kernel32.CancelIoEx(self._listen_handle, ctypes.byref(ov))
                        break
                    if wait_res != WAIT_OBJECT_0:
                        _kernel32.CancelIoEx(self._listen_handle, ctypes.byref(ov))
                        continue
                    if not _kernel32.GetOverlappedResult(self._listen_handle, ctypes.byref(ov), ctypes.byref(bytes_read), False):
                        continue

                if bytes_read.value == 0:
                    continue
                raw = bytes(buf[: bytes_read.value])
                entry = {
                    "ts": datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3],
                    "hex": raw.hex(" "),
                    "bytes": list(raw),
                }
                if len(raw) >= 4 and raw[0] == REPORT_ID and raw[1] == 0x0A:
                    kind_map = {
                        0x02: ("dpi_change", f"DPI 档位通知 (val={raw[3]})"),
                        0x03: ("mode_change", f"配置/模式事件 (val={raw[3]})"),
                        0x04: ("status_ignore", f"状态帧 (val={raw[3]})"),
                        0x05: ("battery", f"电量上报 ({raw[3]}%)"),
                        0x06: ("ack", "Feature 应答就绪 ACK"),
                    }
                    ev_type, ev_note = kind_map.get(raw[2], ("unknown", f"未知子事件 0x{raw[2]:02x}"))
                    entry["event_type"] = ev_type
                    entry["value"] = raw[3]
                    entry["note"] = ev_note
                    if raw[2] == 0x06:
                        self._ack_event.set()
                    elif raw[2] in (0x02, 0x03, 0x05) and self.on_input_event is not None:
                        cb = self.on_input_event
                        threading.Thread(target=self._safe_emit_event, args=(cb, dict(entry)), daemon=True).start()
                self.input_log.append(entry)
                if len(self.input_log) > 200:
                    self.input_log = self.input_log[-200:]
        finally:
            _kernel32.CloseHandle(io_evt)

    @staticmethod
    def _safe_emit_event(cb: Callable[[dict[str, Any]], None], entry: dict[str, Any]) -> None:
        try:
            cb(entry)
        except Exception:
            pass

    def _feature_tx_rx(
        self,
        cmd: int,
        subcmd: int,
        chunk_len: int,
        total_pkts: int = 1,
        pkt_idx: int = 0,
        payload: bytes = b"",
        expect_response: bool = True,
        retries: int = 4,
    ) -> bytes:
        with self._lock:
            if self._handle is None:
                self.open()

            out_buf = bytearray(REQ_FEATURE_LEN)
            out_buf[0] = REPORT_ID
            out_buf[1] = 0x00
            out_buf[2] = cmd & 0xFF
            out_buf[3] = subcmd & 0xFF
            out_buf[4] = total_pkts & 0xFF
            out_buf[5] = pkt_idx & 0xFF
            out_buf[6] = chunk_len & 0xFF
            out_buf[7] = (chunk_len >> 8) & 0xFF
            if payload:
                out_buf[8 : 8 + len(payload)] = payload
            out_buf[1] = codec.calc_checksum(out_buf)

            c_out = (ctypes.c_ubyte * REQ_FEATURE_LEN).from_buffer(out_buf)
            last_err = ""

            for attempt in range(retries):
                self._ack_event.clear()
                if not _hid.HidD_SetFeature(self._handle, c_out, REQ_FEATURE_LEN):
                    err = ctypes.get_last_error()
                    last_err = f"HidD_SetFeature failed (WinErr={err})"
                    time.sleep(0.025)
                    continue

                if not expect_response:
                    if self._listener_thread and self._listener_thread.is_alive():
                        self._ack_event.wait(timeout=max(0.025, self.ack_wait_ms / 1000.0))
                    else:
                        time.sleep(max(0.025, self.ack_wait_ms / 1000.0))
                    return b""

                # Wait cleanly: writes enforce safe >=20ms EEPROM settle, reads use tuned read_wait_ms.
                wait_s = max(0, self.read_wait_ms) / 1000.0
                if wait_s > 0:
                    if self._listener_thread and self._listener_thread.is_alive():
                        self._ack_event.wait(timeout=wait_s)
                    else:
                        time.sleep(wait_s)

                in_buf = bytearray(REQ_FEATURE_LEN)
                in_buf[0] = REPORT_ID
                c_in = (ctypes.c_ubyte * REQ_FEATURE_LEN).from_buffer(in_buf)
                if not _hid.HidD_GetFeature(self._handle, c_in, REQ_FEATURE_LEN):
                    err = ctypes.get_last_error()
                    last_err = f"HidD_GetFeature failed (WinErr={err})"
                    time.sleep(0.025)
                    continue

                if in_buf[2] != (cmd & 0xFF):
                    last_err = f"Cmd mismatch: sent 0x{cmd:02x}, got 0x{in_buf[2]:02x}"
                    time.sleep(0.025)
                    continue

                return bytes(in_buf[8 : 8 + chunk_len])

            raise RuntimeError(f"HID 交互失败 (cmd=0x{cmd:02x}, 尝试 {retries} 次): {last_err}")

    def read_b_general(self) -> bytes:
        return self._feature_tx_rx(cmd=0x44, subcmd=0x00, chunk_len=codec.B_GENERAL_LEN, expect_response=True)

    def write_b_general(self, data: bytes) -> bytes:
        if len(data) != codec.B_GENERAL_LEN:
            raise ValueError(f"Expected {codec.B_GENERAL_LEN} bytes")
        rb = b""
        for attempt in range(3):
            self._feature_tx_rx(cmd=0x04, subcmd=0x00, chunk_len=len(data), total_pkts=1, pkt_idx=0, payload=data, expect_response=False)
            rb = self.read_b_general()
            if rb == data:
                return rb
            if attempt < 2:
                time.sleep(0.06)
        return rb

    def read_key_matrix(self) -> bytes:
        return self._feature_tx_rx(cmd=0x41, subcmd=0x00, chunk_len=codec.KEY_MATRIX_LEN, expect_response=True)

    def write_key_matrix(self, data: bytes) -> bytes:
        if len(data) != codec.KEY_MATRIX_LEN:
            raise ValueError(f"Expected {codec.KEY_MATRIX_LEN} bytes")
        rb = b""
        for attempt in range(3):
            self._feature_tx_rx(cmd=0x01, subcmd=0x00, chunk_len=len(data), total_pkts=1, pkt_idx=0, payload=data, expect_response=False)
            rb = self.read_key_matrix()
            if rb == data:
                return rb
            if attempt < 2:
                time.sleep(0.06)
        return rb

    def read_battery(self) -> int | None:
        # Wired USB firmware (PID 0x618A) normally draws VBUS power and ignores cmd 0x09.
        # Probe once per opened wired handle so firmware revisions that report % work automatically,
        # without penalizing polling latency when unsupported.
        if self.device_info and self.device_info["pid"] == PID_WIRED:
            if self._wired_battery_supported is False:
                return None
            try:
                resp = self._feature_tx_rx(cmd=0x09, subcmd=0x01, chunk_len=1, expect_response=True, retries=1)
                val = int(resp[0])
                if 1 <= val <= 100:
                    self._wired_battery_supported = True
                    return val
            except Exception:
                pass
            self._wired_battery_supported = False
            return None
        resp = self._feature_tx_rx(cmd=0x09, subcmd=0x01, chunk_len=1, expect_response=True)
        return resp[0]

    def check_online(self) -> int:
        if self.device_info and self.device_info["pid"] == PID_WIRED:
            return 1
        resp = self._feature_tx_rx(cmd=0x07, subcmd=0x00, chunk_len=1, expect_response=True)
        return resp[0]

    def probe_get_password(self) -> bytes:
        """Read the orphaned cmd 0x05 (GetPassword / pairing ID) 6-byte response."""
        return self._feature_tx_rx(cmd=0x05, subcmd=0x01, chunk_len=6, expect_response=True, retries=2)

    def write_macro_table(self, macro_blob: bytes) -> None:
        """Upload compiled macro directory+bodies blob via cmd 0x03 in 512-byte Feature chunks."""
        if not macro_blob:
            raise ValueError("宏表数据不能为空")
        chunk_max = 512
        total_len = len(macro_blob)
        total_pkts = (total_len + chunk_max - 1) // chunk_max
        for pkt_idx in range(total_pkts):
            start = pkt_idx * chunk_max
            chunk = macro_blob[start : start + chunk_max]
            self._feature_tx_rx(
                cmd=0x03,
                subcmd=0x00,
                chunk_len=len(chunk),
                total_pkts=total_pkts,
                pkt_idx=pkt_idx,
                payload=chunk,
                expect_response=False,
            )

    def probe_raw_read(
        self,
        cmd: int,
        subcmd: int = 0x00,
        chunk_len: int = 64,
        wait_ms: int = 10,
    ) -> dict[str, Any]:
        """Execute one read-only HID Feature probe and return raw echo header + timing."""
        with self._lock:
            if self._handle is None:
                self.open()
            t0 = time.perf_counter()
            out_buf = bytearray(REQ_FEATURE_LEN)
            out_buf[0] = REPORT_ID
            out_buf[2] = cmd & 0xFF
            out_buf[3] = subcmd & 0xFF
            out_buf[4] = 1
            out_buf[5] = 0
            out_buf[6] = chunk_len & 0xFF
            out_buf[7] = (chunk_len >> 8) & 0xFF
            out_buf[1] = codec.calc_checksum(out_buf)
            c_out = (ctypes.c_ubyte * REQ_FEATURE_LEN).from_buffer(out_buf)
            if not _hid.HidD_SetFeature(self._handle, c_out, REQ_FEATURE_LEN):
                return {"cmd": f"0x{cmd:02x}", "ok": False, "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1), "error": f"SetFeature WinErr={ctypes.get_last_error()}"}
            if wait_ms > 0:
                time.sleep(wait_ms / 1000.0)
            in_buf = bytearray(REQ_FEATURE_LEN)
            in_buf[0] = REPORT_ID
            c_in = (ctypes.c_ubyte * REQ_FEATURE_LEN).from_buffer(in_buf)
            if not _hid.HidD_GetFeature(self._handle, c_in, REQ_FEATURE_LEN):
                return {"cmd": f"0x{cmd:02x}", "ok": False, "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1), "error": f"GetFeature WinErr={ctypes.get_last_error()}"}
            dt_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            echo_ok = in_buf[2] == (cmd & 0xFF)
            payload = bytes(in_buf[8 : 8 + chunk_len])
            return {
                "cmd": f"0x{cmd:02x}",
                "subcmd": f"0x{subcmd:02x}",
                "ok": echo_ok,
                "elapsed_ms": dt_ms,
                "echo_cmd": f"0x{in_buf[2]:02x}",
                "echo_len": in_buf[6] | (in_buf[7] << 8),
                "nonzero_bytes": sum(1 for b in payload if b != 0),
                "preview_hex": payload[:24].hex(" "),
            }


class MacroStore:
    """Persists named onboard macro definitions (slots 0..11) to macros.json."""

    def __init__(self, path: str) -> None:
        self.path = path
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

    def load_all(self) -> dict[str, Any]:
        if not os.path.exists(self.path):
            return {"macros": {}}
        with open(self.path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or "macros" not in data:
            return {"macros": {}}
        return data

    def save_macro(self, macro_id: int, name: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
        if not (0 <= macro_id < codec.MAX_MACROS):
            raise ValueError(f"宏槽位必须为 0..{codec.MAX_MACROS - 1}")
        compiled = codec.compile_single_macro(steps)
        data = self.load_all()
        data["macros"][str(macro_id)] = {
            "id": macro_id,
            "name": name or f"宏 #{macro_id}",
            "steps": steps,
            "compiled_hex": compiled.hex(),
            "byte_len": len(compiled),
            "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return data["macros"][str(macro_id)]

    def delete_macro(self, macro_id: int) -> None:
        data = self.load_all()
        data["macros"].pop(str(macro_id), None)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def build_table_blob(self) -> bytes:
        data = self.load_all()
        table: dict[int, list[dict[str, Any]]] = {}
        for k, item in data.get("macros", {}).items():
            steps = item.get("steps") or []
            if steps:
                table[int(k)] = steps
        return codec.compile_macro_table(table)


class ProfileStore:
    """Manages reusable human-readable named device profiles (DPI/Polling/LOD/LED + Keymap)."""

    def __init__(self, profile_dir: str) -> None:
        self.profile_dir = profile_dir
        os.makedirs(self.profile_dir, exist_ok=True)

    def _path(self, profile_id: str) -> str:
        safe = "".join(c for c in profile_id if c.isalnum() or c in ("_", "-"))
        if not safe:
            raise ValueError("无效配置文件 ID")
        return os.path.join(self.profile_dir, f"{safe}.json")

    def save_profile(
        self,
        profile_id: str,
        name: str,
        b_general: bytes,
        key_matrix: bytes,
        notes: str = "",
    ) -> dict[str, Any]:
        dec = codec.decode_b_general(b_general)
        km = codec.decode_key_matrix(key_matrix)
        record = {
            "id": profile_id,
            "name": name or profile_id,
            "notes": notes,
            "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "general_patch": {
                "polling_hz": dec["polling_hz"] or 1000,
                "dpi_count": dec["dpi_count"] or 4,
                "current_dpi_stage": dec["current_dpi_stage"],
                "param1_lod": dec["param1_lod"],
                "param0_hidden": dec["param0_hidden"],
                "dpi_stages": dec["dpi_stages"][:10],
                "active_led_mode": dec["active_led_mode"],
            },
            "b_general_hex": b_general.hex(),
            "key_matrix_hex": key_matrix.hex(),
            "summary": {
                "polling_hz": dec["polling_hz"],
                "dpi_count": dec["dpi_count"],
                "active_dpi": dec["dpi_stages"][dec["current_dpi_stage"]]["x_dpi"],
                "official_compatible": dec["official_compatible"]["compatible"],
                "keys_preview": [f"{k['slot']}:{k['label']}" for k in km[:6]],
            },
        }
        with open(self._path(profile_id), "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        return record

    def import_profile(self, record: dict[str, Any]) -> dict[str, Any]:
        pid = str(record.get("id") or ("imp_" + uuid.uuid4().hex[:6]))
        bg = bytes.fromhex(record["b_general_hex"])
        km = bytes.fromhex(record["key_matrix_hex"])
        if len(bg) != codec.B_GENERAL_LEN or len(km) != codec.KEY_MATRIX_LEN:
            raise ValueError("导入的 Profile 长度非法")
        return self.save_profile(pid, str(record.get("name", pid)), bg, km, str(record.get("notes", "")))

    def load_profile(self, profile_id: str) -> dict[str, Any]:
        p = self._path(profile_id)
        if not os.path.exists(p):
            raise FileNotFoundError(f"Profile 不存在: {profile_id}")
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)

    def list_profiles(self) -> list[dict[str, Any]]:
        items = []
        for fn in sorted(os.listdir(self.profile_dir)):
            if not fn.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.profile_dir, fn), "r", encoding="utf-8") as f:
                    rec = json.load(f)
                items.append({
                    "id": rec["id"],
                    "name": rec["name"],
                    "notes": rec.get("notes", ""),
                    "updated_at": rec.get("updated_at", ""),
                    "summary": rec.get("summary", {}),
                })
            except Exception:
                continue
        return items

    def delete_profile(self, profile_id: str) -> None:
        p = self._path(profile_id)
        if os.path.exists(p):
            os.remove(p)


class SnapshotStore:
    """Manages golden backups and timestamped hardware state snapshots on disk."""

    def __init__(self, backup_dir: str) -> None:
        self.backup_dir = backup_dir
        os.makedirs(self.backup_dir, exist_ok=True)

    def save_snapshot(
        self,
        label: str,
        b_general: bytes,
        key_matrix: bytes,
        device_info: dict[str, Any] | None = None,
        battery: int | None = None,
        is_golden: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        snap_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        if is_golden:
            snap_id = "golden_" + snap_id

        record = {
            "id": snap_id,
            "label": label,
            "is_golden": is_golden,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "device_info": device_info or {},
            "battery": battery,
            "b_general_hex": b_general.hex(),
            "key_matrix_hex": key_matrix.hex(),
            "extra": extra or {},
        }
        path = os.path.join(self.backup_dir, f"{snap_id}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        return self._summarize(record)

    def _summarize(self, record: dict[str, Any]) -> dict[str, Any]:
        bg = bytes.fromhex(record["b_general_hex"])
        km = bytes.fromhex(record["key_matrix_hex"])
        return {
            "id": record["id"],
            "label": record["label"],
            "is_golden": record.get("is_golden", False),
            "created_at": record["created_at"],
            "device_info": record.get("device_info", {}),
            "battery": record.get("battery"),
            "decoded": codec.decode_b_general(bg),
            "keymap": codec.decode_key_matrix(km),
            "b_general_bytes": list(bg),
            "key_matrix_bytes": list(km),
            "extra": record.get("extra", {}),
        }

    def list_snapshots(self) -> list[dict[str, Any]]:
        out = []
        for fn in sorted(os.listdir(self.backup_dir), reverse=True):
            if not fn.endswith(".json"):
                continue
            p = os.path.join(self.backup_dir, fn)
            try:
                with open(p, "r", encoding="utf-8") as f:
                    rec = json.load(f)
                out.append({
                    "id": rec["id"],
                    "label": rec["label"],
                    "is_golden": rec.get("is_golden", False),
                    "created_at": rec["created_at"],
                    "battery": rec.get("battery"),
                    "pid_hex": rec.get("device_info", {}).get("pid_hex", ""),
                })
            except Exception:
                continue
        out.sort(key=lambda x: (0 if x["is_golden"] else 1, x["created_at"]), reverse=False)
        # Keep golden first, others newest-first
        golden = [x for x in out if x["is_golden"]]
        others = sorted([x for x in out if not x["is_golden"]], key=lambda x: x["created_at"], reverse=True)
        return golden + others

    def load_snapshot(self, snap_id: str) -> dict[str, Any]:
        safe_id = os.path.basename(snap_id)
        if not safe_id.endswith(".json"):
            safe_id += ".json"
        path = os.path.join(self.backup_dir, safe_id)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Snapshot not found: {snap_id}")
        with open(path, "r", encoding="utf-8") as f:
            rec = json.load(f)
        return self._summarize(rec)

    def delete_snapshot(self, snap_id: str) -> dict[str, Any]:
        safe_id = os.path.basename(str(snap_id or "").strip())
        if not safe_id or safe_id in (".", ".."):
            raise ValueError("Invalid snapshot id")
        if not safe_id.endswith(".json"):
            safe_id += ".json"
        path = os.path.join(self.backup_dir, safe_id)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Snapshot not found: {snap_id}")
        was_golden = False
        try:
            with open(path, "r", encoding="utf-8") as f:
                rec = json.load(f)
            was_golden = bool(rec.get("is_golden", False))
        except Exception:
            pass
        os.remove(path)
        return {"deleted": snap_id, "was_golden": was_golden}


def scan_readonly_opcodes(dev: M5ProDevice, full_range: bool = False) -> list[dict[str, Any]]:
    """Probe read opcodes safely. Note: silent/unsupported commands wait ~2-3s USB NAK timeout."""
    if full_range:
        cmd_list = list(range(0x40, 0x50)) + [0x05, 0x07, 0x09]
    else:
        cmd_list = [0x41, 0x42, 0x43, 0x44, 0x05, 0x07, 0x09]
    specs = [
        (c, 0x01 if c in (0x05, 0x09) else 0x00, {0x44: 400, 0x41: 80, 0x05: 6, 0x07: 1, 0x09: 1}.get(c, 64))
        for c in cmd_list
    ]
    results = []
    for cmd, sub, req_len in specs:
        results.append(dev.probe_raw_read(cmd, subcmd=sub, chunk_len=req_len, wait_ms=10))
    return results


def benchmark_latency(dev: M5ProDevice, apply_recommended: bool = False) -> dict[str, Any]:
    """Benchmark cmd 0x44 read latency across settle delays without writing to device EEPROM."""
    with dev._lock:
        if not dev.is_open():
            dev.open()
        info = dict(dev.device_info) if dev.device_info else {}
        baseline = dev.read_b_general()
        orig_read_wait = dev.read_wait_ms
        steps = [25, 15, 5, 2, 0]
        rows = []
        best_safe: int | None = None
        try:
            for wait_ms in steps:
                dev.read_wait_ms = wait_ms
                ok_cnt = 0
                match_cnt = 0
                t0 = time.perf_counter()
                for _ in range(3):
                    try:
                        rb = dev.read_b_general()
                        ok_cnt += 1
                        if rb == baseline:
                            match_cnt += 1
                    except Exception:
                        pass
                avg_ms = round(((time.perf_counter() - t0) * 1000.0) / 3.0, 2)
                stable = (ok_cnt == 3 and match_cnt == 3)
                rows.append({
                    "wait_ms": wait_ms,
                    "avg_rtt_ms": avg_ms,
                    "ok": ok_cnt,
                    "match": match_cnt,
                    "stable": stable,
                })
                if stable:
                    # Prefer slight safety margin >= 2ms if both 2ms and 0ms pass cleanly
                    if best_safe is None or (wait_ms < best_safe and wait_ms >= 2):
                        best_safe = wait_ms
        finally:
            recommended = best_safe if best_safe is not None else orig_read_wait
            dev.read_wait_ms = recommended if apply_recommended else orig_read_wait

    return {
        "rows": rows,
        "recommended_read_wait_ms": recommended,
        "applied": apply_recommended,
        "current_read_wait_ms": dev.read_wait_ms,
        "pid_hex": info.get("pid_hex"),
        "connection_mode": info.get("connection_mode"),
    }


benchmark_24g_latency = benchmark_latency


def check_official_files_health(official_dir: str) -> dict[str, Any]:
    """Read-only inspection of official LEGION EDGE artifacts (Mouse.json syntax, DLL stubs)."""
    findings: list[dict[str, str]] = []
    mouse_json_path = os.path.join(official_dir, "DefaultData", "1", "Mouse.json")
    if os.path.exists(mouse_json_path):
        try:
            with open(mouse_json_path, "r", encoding="utf-8", errors="ignore") as f:
                json.load(f)
            findings.append({"target": "DefaultData/1/Mouse.json", "status": "ok", "detail": "JSON 解析正常"})
        except json.JSONDecodeError as exc:
            findings.append({
                "target": "DefaultData/1/Mouse.json",
                "status": "bug",
                "detail": f"官方配置语法缺陷: 第 {exc.lineno} 行第 {exc.colno} 列 ({exc.msg}) — 常见于缺少逗号导致配置文件默认模板回退异常",
            })
    else:
        findings.append({"target": "DefaultData/1/Mouse.json", "status": "missing", "detail": "未找到官方默认 JSON"})

    dll_path = os.path.join(official_dir, "LENOVOAPI_M5PRO_20240523.dll")
    if os.path.exists(dll_path):
        with open(dll_path, "rb") as f:
            dll = f.read()
        stub_ok = len(dll) > 0x3ED3 and dll[0x3ED0:0x3ED3] == b"\x33\xc0\xc3"
        param_zero_skip = b"\x8a\x46\x01\x84\xc0\x74\x0e" in dll
        findings.append({
            "target": "LENOVOAPI_M5PRO_20240523.dll",
            "status": "analyzed",
            "detail": (
                f"固件升级/板载多档案导出 (LNV_UpdateFirmware / LNV_GetOnBoard / LNV_SetOnBoard) "
                f"{'确认均为 xor eax,eax; ret 空桩' if stub_ok else '未命中预期空桩偏移'}; "
                f"LNV_SetParam {'含非零跳过逻辑 (0x04/0x05置非零后官方无法清零)' if param_zero_skip else '未检出跳过特征'}"
            ),
        })
    else:
        findings.append({"target": "LENOVOAPI_M5PRO_20240523.dll", "status": "missing", "detail": "未找到官方协议 DLL"})

    return {"official_dir": official_dir, "findings": findings}
