"""Local 127.0.0.1 HTTP API and static Web UI server for Legion M5 Pro open driver."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from typing import Any

import autoswitch
import m5pro_codec as codec
import m5pro_hid as hid

APP_VERSION = "0.4.1"
VALID_CONNECTION_MODES = ("auto", "wired", "wireless")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OFFICIAL_DIR = os.path.dirname(BASE_DIR)
WEB_DIR = os.path.join(BASE_DIR, "web")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")


def build_demo_buffers() -> tuple[bytes, bytes]:
    """Generate realistic baseline M5 Pro buffers when inspecting offline without hardware."""
    bg = bytearray(codec.B_GENERAL_LEN)
    bg[0x00] = 0x64
    bg[0x01] = 0x17
    bg[0x02] = 0x04  # 1000Hz
    bg[0x03] = (2 << 4) | 4  # stage 1 active, 4 stages
    bg[0x04] = 0x02  # LOD 2mm
    bg[0x05] = 0x00
    demo_dpis = [400, 800, 1600, 3200]
    demo_colors = [(0, 128, 255), (0, 255, 128), (255, 200, 0), (255, 50, 80)]
    for i, dpi in enumerate(demo_dpis):
        code = codec.encode_dpi_value(dpi, fine_step=False)
        bg[0x07 + i * 2] = code & 0xFF
        bg[0x08 + i * 2] = (code >> 8) & 0xFF
        bg[0x1B + i * 2] = code & 0xFF
        bg[0x1C + i * 2] = (code >> 8) & 0xFF
        r, g, b = demo_colors[i]
        bg[0x2F + i * 3] = r
        bg[0x30 + i * 3] = g
        bg[0x31 + i * 3] = b
    bg[0x4D] = 0x01
    km = bytearray(codec.KEY_MATRIX_LEN)
    defaults = [
        (0, {"kind": "mouse", "code": 1}),
        (1, {"kind": "mouse", "code": 2}),
        (2, {"kind": "mouse", "code": 3}),
        (3, {"kind": "mouse", "code": 5}),
        (4, {"kind": "mouse", "code": 4}),
        (5, {"kind": "special", "code": 4}),
    ]
    km = bytearray(codec.patch_key_matrix(bytes(km), [{"slot": s, **spec} for s, spec in defaults]))
    return bytes(bg), bytes(km)


class AppState:
    """Thread-safe driver state holding HID transport, snapshots, macros, profiles, startup, and auto-switch."""

    def __init__(
        self,
        backup_dir: str = BACKUP_DIR,
        data_dir: str | None = None,
        start_desktop_ui: bool = False,
        startup_reg_subkey: str = autoswitch.DEFAULT_RUN_SUBKEY,
        port: int = 18750,
    ) -> None:
        root = data_dir or BASE_DIR
        self.device = hid.M5ProDevice()
        self.store = hid.SnapshotStore(backup_dir)
        self.macros = hid.MacroStore(os.path.join(root, "macros.json"))
        self.profiles = hid.ProfileStore(os.path.join(root, "profiles"))
        self.lock = threading.RLock()
        self._prefs_path = os.path.join(root, "ui_prefs.json")
        prefs = self._load_prefs()
        self.lang: str = "en" if str(prefs.get("lang", "")).lower().startswith("en") else "zh"
        pref_conn = str(prefs.get("connection_mode", "auto")).lower()
        self.connection_mode: str = pref_conn if pref_conn in VALID_CONNECTION_MODES else "auto"
        self._auto_listen: bool = bool(start_desktop_ui)
        self.demo_general, self.demo_keymap = build_demo_buffers()
        self._last_battery: int | None = None
        self._live_wired_battery: int | None = None
        last_w_bat = prefs.get("last_wireless_battery")
        self._last_wireless_battery: int | None = int(last_w_bat) if isinstance(last_w_bat, int) and 0 <= last_w_bat <= 100 else None
        self._last_wireless_battery_at: str | None = str(prefs.get("last_wireless_battery_at")) if prefs.get("last_wireless_battery_at") else None
        self._last_online: bool = False
        self._last_conn_mode: str = ""
        self._live_dpi_stage_idx: int | None = None
        self._last_decoded: dict[str, Any] = codec.decode_b_general(self.demo_general)
        self.tray: autoswitch.Win32TrayIcon | None = None
        self._shutdown_cb: Callable[[], None] | None = None

        self.autoswitch = autoswitch.ForegroundAutoSwitcher(
            os.path.join(root, "autoswitch_rules.json"),
            apply_profile_fn=self._autoswitch_apply,
        )
        self.startup = autoswitch.WindowsStartupManager(
            BASE_DIR,
            port=port,
            reg_subkey=startup_reg_subkey,
        )
        self.device.on_input_event = self._on_device_input_event

        if self.autoswitch.enabled:
            self.autoswitch.start()

    def _load_prefs(self) -> dict[str, Any]:
        try:
            with open(self._prefs_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_prefs(self) -> None:
        try:
            payload: dict[str, Any] = {
                "lang": self.lang,
                "connection_mode": self.connection_mode,
            }
            if self._last_wireless_battery is not None:
                payload["last_wireless_battery"] = self._last_wireless_battery
            if self._last_wireless_battery_at:
                payload["last_wireless_battery_at"] = self._last_wireless_battery_at
            with open(self._prefs_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _record_battery_sample(self, bat: int, persist: bool = True) -> None:
        if 0 <= int(bat) <= 100:
            self._last_wireless_battery = int(bat)
            self._last_wireless_battery_at = time.strftime("%Y-%m-%d %H:%M:%S")
            if persist:
                self._save_prefs()

    def set_language(self, lang: str) -> str:
        norm = "en" if str(lang).lower().startswith("en") else "zh"
        with self.lock:
            self.lang = norm
            self._save_prefs()
            if self.tray is not None:
                self.tray.set_language(norm)
                self._sync_tray()
        return norm

    def set_connection_mode(self, mode: str) -> dict[str, Any]:
        norm = str(mode or "auto").strip().lower()
        if norm not in VALID_CONNECTION_MODES:
            raise ValueError(f"Unsupported connection mode: {mode!r}")
        with self.lock:
            self.connection_mode = norm
            self._save_prefs()
            interfaces = hid.enumerate_m5pro_interfaces()
            switched = False
            if interfaces and not hid.check_official_process_running():
                target, _ = self._select_target_interface(interfaces)
                if target is None:
                    self.device.close()
                else:
                    try:
                        self._ensure_active_device(interfaces)
                        switched = True
                    except Exception:
                        self.device.close()
            else:
                self.device.close()
            return {
                "connection_mode": self.connection_mode,
                "switched": switched,
                "available_modes": {
                    "wired": any(d["pid"] == hid.PID_WIRED for d in interfaces),
                    "wireless": any(d["pid"] == hid.PID_WIRELESS for d in interfaces),
                },
            }

    def _select_target_interface(self, interfaces: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str | None]:
        if not interfaces:
            return None, None
        if self.connection_mode == "wired":
            for d in interfaces:
                if d["pid"] == hid.PID_WIRED:
                    return d, None
            return None, "已锁定「有线 USB (0x618A)」模式，但未检测到有线 USB 接口；请插上数据线或切回「自动 (有线优先)」"
        if self.connection_mode == "wireless":
            for d in interfaces:
                if d["pid"] == hid.PID_WIRELESS:
                    return d, None
            return None, "已锁定「2.4G 无线 (0x618B)」模式，但未检测到 2.4G 接收器；请插入接收器或切回「自动 (有线优先)」"
        return interfaces[0], None

    def _ensure_active_device(self, interfaces: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        devs = hid.enumerate_m5pro_interfaces() if interfaces is None else interfaces
        if not devs:
            self.device.close()
            raise RuntimeError("未检测到 Legion M5 Pro 控制接口 (VID=0x17EF, PID=0x618A/0x618B)")
        target, unavail_err = self._select_target_interface(devs)
        if target is None:
            self.device.close()
            raise RuntimeError(unavail_err or "未检测到匹配连接模式的 M5 Pro 设备")
        cur = self.device.device_info if self.device.is_open() else None
        if not cur or cur.get("pid") != target["pid"] or cur.get("path") != target["path"]:
            self._live_wired_battery = None
            self.device.open(preferred_pid=target["pid"], strict_pid=True)
        return dict(self.device.device_info or target)

    def attach_tray(self, tray: autoswitch.Win32TrayIcon | None) -> None:
        self.tray = tray
        if self.tray is not None:
            self.tray.set_language(self.lang)
        self._sync_tray()

    def attach_shutdown_cb(self, cb: Callable[[], None]) -> None:
        self._shutdown_cb = cb

    def shutdown_services(self) -> None:
        self.autoswitch.stop()
        self.device.close()

    def _sync_tray(self) -> None:
        tray = self.tray
        if tray is None:
            return
        dec = self._last_decoded
        stage = int(dec.get("current_dpi_stage", 0))
        stages = dec.get("dpi_stages") or []
        dpi_val = stages[stage]["x_dpi"] if 0 <= stage < len(stages) else None
        tray.update_status(
            battery=self._last_battery,
            online=self._last_online,
            dpi_val=dpi_val,
            dpi_stage=stage,
            polling_hz=int(dec.get("polling_hz") or 0),
            autoswitch_on=self.autoswitch.enabled,
            connection_mode=self._last_conn_mode,
        )

    def _on_device_input_event(self, entry: dict[str, Any]) -> None:
        ev = entry.get("event_type")
        val = entry.get("value")
        if ev == "dpi_change":
            with self.lock:
                dec = dict(self._last_decoded)
                cnt = max(1, min(10, int(dec.get("dpi_count", 8))))
                hint_stage: int | None = None
                if val is not None:
                    v_int = int(val)
                    hint_stage = 0 if v_int <= 0 else min(cnt - 1, v_int - 1)
                if not hid.check_official_process_running() and self.device.is_open():
                    try:
                        raw_bg = self.device.read_b_general()
                        dec = codec.decode_b_general(raw_bg)
                        self._last_online = True
                    except Exception:
                        pass
                # Preserve hardware button DPI stage even when EEPROM cmd 0x44 stays stale
                if hint_stage is not None:
                    dec["current_dpi_stage"] = hint_stage
                self._live_dpi_stage_idx = int(dec.get("current_dpi_stage", 0))
                self._last_decoded = dec
            self._sync_tray()
            if self.tray:
                st_i = int(dec.get("current_dpi_stage", 0))
                cnt = int(dec.get("dpi_count", 5))
                stages = dec.get("dpi_stages") or []
                dpi_txt = f"{stages[st_i]['x_dpi']} DPI" if 0 <= st_i < len(stages) else f"val={val}"
                if self.lang == "en":
                    self.tray.show_balloon("Legion M5 Pro DPI Switched", f"Stage {st_i + 1}/{cnt} · {dpi_txt}")
                else:
                    self.tray.show_balloon("Legion M5 Pro DPI 切换", f"第 {st_i + 1}/{cnt} 档 · {dpi_txt}")
        elif ev == "battery" and val is not None:
            bat = int(val)
            with self.lock:
                self._last_battery = bat
                self._last_online = True
                if self.device.device_info and self.device.device_info.get("pid") == hid.PID_WIRED:
                    self._live_wired_battery = bat
                self._record_battery_sample(bat, persist=True)
            self._sync_tray()
            if self.tray and bat <= 20:
                if self.lang == "en":
                    self.tray.show_balloon("Legion M5 Pro Low Battery", f"Remaining wireless battery: {bat}%")
                else:
                    self.tray.show_balloon("Legion M5 Pro 低电量提醒", f"当前无线电量仅剩 {bat}%")

    def _autoswitch_apply(self, profile_id: str, exe_name: str) -> dict[str, Any]:
        return self.apply_profile(profile_id, save_auto_undo=False, simulate_if_offline=False)

    def get_status(self, try_connect: bool = True) -> dict[str, Any]:
        with self.lock:
            official_procs = hid.check_official_process_running()
            interfaces = hid.enumerate_m5pro_interfaces()
            available_modes = {
                "wired": any(d["pid"] == hid.PID_WIRED for d in interfaces),
                "wireless": any(d["pid"] == hid.PID_WIRELESS for d in interfaces),
            }
            connected = False
            read_error = None
            device_info = None
            battery = None
            online = None
            raw_general = self.demo_general
            raw_keymap = self.demo_keymap
            mode = "offline_demo"

            if interfaces and not official_procs and try_connect:
                target, unavail_err = self._select_target_interface(interfaces)
                if unavail_err:
                    if self.device.is_open():
                        self.device.close()
                    self._live_wired_battery = None
                    read_error = unavail_err
                else:
                    last_exc: Exception | None = None
                    for attempt in range(2):
                        try:
                            self._ensure_active_device(interfaces)
                            device_info = self.device.device_info
                            online = self.device.check_online()
                            if online:
                                raw_general = self.device.read_b_general()
                                raw_keymap = self.device.read_key_matrix()
                                battery = self.device.read_battery()
                                is_wired_now = bool(device_info and device_info.get("pid") == hid.PID_WIRED)
                                if battery is not None:
                                    self._record_battery_sample(battery, persist=True)
                                elif is_wired_now and self._live_wired_battery is not None:
                                    battery = self._live_wired_battery
                                connected = True
                                mode = "hardware"
                                if self._auto_listen:
                                    try:
                                        self.device.start_listener()
                                    except Exception:
                                        pass
                            else:
                                mode = "dongle_sleeping"
                                read_error = "2.4G 接收器在线但鼠标处于休眠/关机状态，晃动鼠标或按左键唤醒后点击刷新"
                            last_exc = None
                            break
                        except Exception as exc:
                            last_exc = exc
                            self.device.close()
                            self._live_wired_battery = None
                            if attempt == 0:
                                time.sleep(0.05)
                    if last_exc is not None:
                        read_error = str(last_exc)
            elif official_procs:
                if self.device.is_open():
                    self.device.close()
                self._live_wired_battery = None
                read_error = "检测到官方 LEGION EDGE.exe 正在运行，为防并发写冲突已暂停硬件读写；请先完全退出官方驱动"

            is_wired = bool(connected and device_info and device_info.get("pid") == hid.PID_WIRED)
            charging = bool(is_wired)
            if connected:
                connection_type = "wired" if is_wired else "wireless"
            elif mode == "dongle_sleeping":
                connection_type = "dongle_sleeping"
            else:
                connection_type = "offline"

            if battery is not None:
                battery_source = "live"
            elif is_wired:
                battery_source = "wired_unsupported"
            else:
                battery_source = "offline"

            decoded = codec.decode_b_general(raw_general)
            eeprom_stage = int(decoded.get("current_dpi_stage", 0))
            if self._live_dpi_stage_idx is not None and connected:
                cnt = max(1, min(10, int(decoded.get("dpi_count", 5))))
                decoded["current_dpi_stage"] = max(0, min(cnt - 1, self._live_dpi_stage_idx))
            decoded["eeprom_dpi_stage"] = eeprom_stage
            self._last_decoded = decoded
            self._last_battery = battery
            self._last_online = bool(connected)
            self._last_conn_mode = str(device_info.get("connection_mode", "")) if (connected and device_info) else ""
            self._sync_tray()

            snapshots = self.store.list_snapshots()
            has_golden = any(s["is_golden"] for s in snapshots)

            return {
                "version": APP_VERSION,
                "mode": mode,
                "connected": connected,
                "connection_type": connection_type,
                "charging": charging,
                "battery_source": battery_source,
                "last_wireless_battery": self._last_wireless_battery,
                "last_wireless_battery_at": self._last_wireless_battery_at,
                "connection_mode_pref": self.connection_mode,
                "available_modes": available_modes,
                "official_processes": official_procs,
                "interfaces": interfaces,
                "device_info": device_info or (interfaces[0] if interfaces else None),
                "online": online,
                "battery": battery,
                "read_error": read_error,
                "has_golden_backup": has_golden,
                "ack_wait_ms": self.device.ack_wait_ms,
                "read_wait_ms": self.device.read_wait_ms,
                "capabilities": codec.FIRMWARE_CAPABILITIES,
                "listener_active": bool(self.device._listener_thread and self.device._listener_thread.is_alive()),
                "decoded": decoded,
                "keymap": codec.decode_key_matrix(raw_keymap),
                "b_general_bytes": list(raw_general),
                "key_matrix_bytes": list(raw_keymap),
                "snapshots": snapshots,
                "profiles": self.profiles.list_profiles(),
                "autoswitch": self.autoswitch.status(),
                "startup": self.startup.status(tray_added=self.tray.tray_added if self.tray else None),
                "lang": self.lang,
            }

    def _require_hardware_ready(self) -> tuple[bytes, bytes, int | None]:
        procs = hid.check_official_process_running()
        if procs:
            raise RuntimeError("安全拦截：官方 LEGION EDGE.exe 仍在运行，请先关闭后再下发配置")
        self._ensure_active_device()
        bg = self.device.read_b_general()
        km = self.device.read_key_matrix()
        bat = self.device.read_battery()
        self._last_battery = bat
        self._last_online = True
        self._last_conn_mode = str((self.device.device_info or {}).get("connection_mode", ""))
        return bg, km, bat

    def _read_current_buffers(self, try_hardware: bool = True) -> tuple[str, bytes, bytes]:
        interfaces = hid.enumerate_m5pro_interfaces() if try_hardware else []
        if interfaces and not hid.check_official_process_running():
            bg, km, _ = self._require_hardware_ready()
            return "hardware", bg, km
        return "offline_demo", self.demo_general, self.demo_keymap

    def create_snapshot(self, label: str, is_golden: bool = False) -> dict[str, Any]:
        with self.lock:
            bg, km, bat = self._require_hardware_ready()
            return self.store.save_snapshot(
                label=label or ("出厂黄金快照" if is_golden else "手动快照"),
                b_general=bg,
                key_matrix=km,
                device_info=self.device.device_info,
                battery=bat,
                is_golden=is_golden,
            )

    def apply_general_patch(self, patch: dict[str, Any], simulate_if_offline: bool = False) -> dict[str, Any]:
        with self.lock:
            eff_patch = dict(patch)
            if (
                self._live_dpi_stage_idx is not None
                and "current_dpi_stage" not in eff_patch
                and "dpi_stages" not in eff_patch
            ):
                eff_patch["current_dpi_stage"] = self._live_dpi_stage_idx

            interfaces = hid.enumerate_m5pro_interfaces()
            if not interfaces and simulate_if_offline:
                new_bg = codec.patch_b_general(self.demo_general, eff_patch)
                self.demo_general = new_bg
                dec = codec.decode_b_general(new_bg)
                self._last_decoded = dec
                self._live_dpi_stage_idx = int(dec["current_dpi_stage"])
                self._sync_tray()
                return {
                    "mode": "offline_demo",
                    "verified": True,
                    "decoded": dec,
                    "b_general_bytes": list(new_bg),
                }

            cur_bg, cur_km, bat = self._require_hardware_ready()
            auto_snap = self.store.save_snapshot(
                label="写入前自动快照 (bGeneral)",
                b_general=cur_bg,
                key_matrix=cur_km,
                device_info=self.device.device_info,
                battery=bat,
                is_golden=False,
            )
            target_bg = codec.patch_b_general(cur_bg, eff_patch)
            readback_bg = self.device.write_b_general(target_bg)
            dec = codec.decode_b_general(readback_bg)
            self._last_decoded = dec
            self._live_dpi_stage_idx = int(dec["current_dpi_stage"])
            self._last_battery = bat
            self._last_online = True
            self._sync_tray()
            return {
                "mode": "hardware",
                "verified": readback_bg == target_bg,
                "auto_backup_id": auto_snap["id"],
                "diffs_from_written": codec.diff_bytes(target_bg, readback_bg, codec.annotate_byte),
                "decoded": dec,
                "b_general_bytes": list(readback_bg),
            }

    def apply_keymap_patch(
        self,
        updates: list[dict[str, Any]],
        allow_unsafe_left_click: bool = False,
        simulate_if_offline: bool = False,
    ) -> dict[str, Any]:
        with self.lock:
            interfaces = hid.enumerate_m5pro_interfaces()
            if not interfaces and simulate_if_offline:
                new_km = codec.patch_key_matrix(self.demo_keymap, updates, allow_unsafe_left_click)
                self.demo_keymap = new_km
                return {
                    "mode": "offline_demo",
                    "verified": True,
                    "keymap": codec.decode_key_matrix(new_km),
                    "key_matrix_bytes": list(new_km),
                }

            cur_bg, cur_km, bat = self._require_hardware_ready()
            auto_snap = self.store.save_snapshot(
                label="写入前自动快照 (KeyMatrix)",
                b_general=cur_bg,
                key_matrix=cur_km,
                device_info=self.device.device_info,
                battery=bat,
                is_golden=False,
            )
            target_km = codec.patch_key_matrix(cur_km, updates, allow_unsafe_left_click)
            readback_km = self.device.write_key_matrix(target_km)
            return {
                "mode": "hardware",
                "verified": readback_km == target_km,
                "auto_backup_id": auto_snap["id"],
                "keymap": codec.decode_key_matrix(readback_km),
                "key_matrix_bytes": list(readback_km),
            }

    def upload_macros(self, simulate_if_offline: bool = True) -> dict[str, Any]:
        with self.lock:
            blob = self.macros.build_table_blob()
            total_pkts = (len(blob) + 511) // 512
            interfaces = hid.enumerate_m5pro_interfaces()
            if not interfaces and simulate_if_offline:
                return {
                    "mode": "offline_demo",
                    "byte_len": len(blob),
                    "packets": total_pkts,
                    "blob_hex_preview": blob[:64].hex(" "),
                }
            self._require_hardware_ready()
            self.device.write_macro_table(blob)
            return {
                "mode": "hardware",
                "byte_len": len(blob),
                "packets": total_pkts,
                "blob_hex_preview": blob[:64].hex(" "),
            }

    def save_current_as_profile(self, profile_id: str, name: str, notes: str = "") -> dict[str, Any]:
        with self.lock:
            _, bg, km = self._read_current_buffers(try_hardware=True)
            return self.profiles.save_profile(profile_id, name, bg, km, notes)

    def apply_profile(
        self,
        profile_id: str,
        save_auto_undo: bool = True,
        simulate_if_offline: bool = True,
    ) -> dict[str, Any]:
        with self.lock:
            prof = self.profiles.load_profile(profile_id)
            target_bg = bytes.fromhex(prof["b_general_hex"])
            target_km = bytes.fromhex(prof["key_matrix_hex"])

            interfaces = hid.enumerate_m5pro_interfaces()
            if not interfaces:
                if not simulate_if_offline:
                    raise RuntimeError("未检测到 M5 Pro 硬件接口")
                self.demo_general = target_bg
                self.demo_keymap = target_km
                return {"mode": "offline_demo", "profile_id": profile_id, "verified": True}

            cur_bg, cur_km, bat = self._require_hardware_ready()
            if save_auto_undo:
                self.store.save_snapshot(
                    label=f"切换方案前备份 ({prof['name']})",
                    b_general=cur_bg,
                    key_matrix=cur_km,
                    device_info=self.device.device_info,
                    battery=bat,
                )
            rb_bg = self.device.write_b_general(target_bg) if target_bg != cur_bg else cur_bg
            rb_km = self.device.write_key_matrix(target_km) if target_km != cur_km else cur_km
            return {
                "mode": "hardware",
                "profile_id": profile_id,
                "verified": (rb_bg == target_bg and rb_km == target_km),
            }

    def restore_snapshot(self, snap_id: str, sanitize_official: bool = False) -> dict[str, Any]:
        with self.lock:
            snap = self.store.load_snapshot(snap_id)
            target_bg = bytes(snap["b_general_bytes"])
            target_km = bytes(snap["key_matrix_bytes"])
            if sanitize_official:
                target_bg = codec.sanitize_for_official(target_bg)

            interfaces = hid.enumerate_m5pro_interfaces()
            if not interfaces:
                self.demo_general = target_bg
                self.demo_keymap = target_km
                return {"mode": "offline_demo", "restored_id": snap_id, "verified": True}

            cur_bg, cur_km, bat = self._require_hardware_ready()
            self.store.save_snapshot(
                label=f"回滚前临时备份 (目标={snap_id})",
                b_general=cur_bg,
                key_matrix=cur_km,
                device_info=self.device.device_info,
                battery=bat,
            )
            rb_bg = self.device.write_b_general(target_bg)
            rb_km = self.device.write_key_matrix(target_km)
            return {
                "mode": "hardware",
                "restored_id": snap_id,
                "sanitize_official": sanitize_official,
                "verified": (rb_bg == target_bg and rb_km == target_km),
            }

    def sanitize_current_to_official(self) -> dict[str, Any]:
        with self.lock:
            self.autoswitch.update_config(enabled=False)
            interfaces = hid.enumerate_m5pro_interfaces()
            if not interfaces:
                self.demo_general = codec.sanitize_for_official(self.demo_general)
                return {
                    "mode": "offline_demo",
                    "verified": True,
                    "decoded": codec.decode_b_general(self.demo_general),
                }

            cur_bg, cur_km, bat = self._require_hardware_ready()
            self.store.save_snapshot(
                label="切换官方兼容前自动快照",
                b_general=cur_bg,
                key_matrix=cur_km,
                device_info=self.device.device_info,
                battery=bat,
            )
            safe_bg = codec.sanitize_for_official(cur_bg)
            rb_bg = self.device.write_b_general(safe_bg)
            return {
                "mode": "hardware",
                "verified": rb_bg == safe_bg,
                "decoded": codec.decode_b_general(rb_bg),
            }

    def get_diagnostics(self, include_hid: bool = True) -> dict[str, Any]:
        with self.lock:
            collections = hid.enumerate_all_vendor_collections() if include_hid else []
            return {
                "version": APP_VERSION,
                "connection_mode_pref": self.connection_mode,
                "vendor_collections": collections,
                "official_health": hid.check_official_files_health(OFFICIAL_DIR),
                "capabilities": codec.FIRMWARE_CAPABILITIES,
                "timing": {
                    "read_wait_ms": self.device.read_wait_ms,
                    "ack_wait_ms": self.device.ack_wait_ms,
                },
            }

    def run_opcode_scan(self, full_range: bool = False) -> dict[str, Any]:
        with self.lock:
            procs = hid.check_official_process_running()
            if procs:
                raise RuntimeError("安全拦截：官方 LEGION EDGE.exe 正在运行，请先退出")
            self._ensure_active_device()
            return {"full_range": full_range, "results": hid.scan_readonly_opcodes(self.device, full_range=full_range)}

    def run_latency_benchmark(self, apply_recommended: bool = True) -> dict[str, Any]:
        with self.lock:
            procs = hid.check_official_process_running()
            if procs:
                raise RuntimeError("安全拦截：官方 LEGION EDGE.exe 正在运行，请先退出")
            self._ensure_active_device()
            return hid.benchmark_latency(self.device, apply_recommended=apply_recommended)


def make_handler(state: AppState):
    class M5ProRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def _serve_static(self, rel_path: str) -> None:
            clean = os.path.normpath(rel_path).lstrip("\\/")
            if clean in ("", "."):
                clean = "index.html"
            full_path = os.path.abspath(os.path.join(WEB_DIR, clean))
            if not full_path.startswith(os.path.abspath(WEB_DIR)) or not os.path.isfile(full_path):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "File not found"})
                return
            ctype, _ = mimetypes.guess_type(full_path)
            if full_path.lower().endswith(".ico"):
                ctype = "image/x-icon"
            with open(full_path, "rb") as f:
                data = f.read()
            self.send_response(HTTPStatus.OK)
            ct_hdr = ctype or "application/octet-stream"
            if ct_hdr.startswith("text/") or "javascript" in ct_hdr or "json" in ct_hdr:
                ct_hdr += "; charset=utf-8"
            self.send_header("Content-Type", ct_hdr)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            try:
                if path == "/api/status":
                    try_conn = qs.get("connect", ["1"])[0] != "0"
                    self._send_json(HTTPStatus.OK, state.get_status(try_connect=try_conn))
                elif path == "/api/annotations":
                    annotations = [
                        {"start": s, "end": e, "category": c, "desc": d}
                        for s, e, c, d in codec.FIELD_ANNOTATIONS
                    ]
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "annotations": annotations,
                            "consumer_usages": codec.CONSUMER_USAGES,
                            "common_hid_keys": codec.COMMON_HID_KEYS,
                        },
                    )
                elif path == "/api/snapshots":
                    self._send_json(HTTPStatus.OK, {"snapshots": state.store.list_snapshots()})
                elif path.startswith("/api/snapshot/"):
                    snap_id = urllib.parse.unquote(path[len("/api/snapshot/") :])
                    self._send_json(HTTPStatus.OK, state.store.load_snapshot(snap_id))
                elif path == "/api/diff":
                    id_a = qs.get("a", [""])[0]
                    id_b = qs.get("b", [""])[0]
                    if not id_a or not id_b:
                        raise ValueError("需要参数 a 和 b")
                    sa = state.store.load_snapshot(id_a)
                    sb = state.store.load_snapshot(id_b)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "a": {"id": sa["id"], "label": sa["label"]},
                            "b": {"id": sb["id"], "label": sb["label"]},
                            "b_general_diffs": codec.diff_bytes(
                                bytes(sa["b_general_bytes"]),
                                bytes(sb["b_general_bytes"]),
                                codec.annotate_byte,
                            ),
                            "key_matrix_diffs": codec.diff_bytes(
                                bytes(sa["key_matrix_bytes"]),
                                bytes(sb["key_matrix_bytes"]),
                            ),
                        },
                    )
                elif path == "/api/input-log":
                    self._send_json(HTTPStatus.OK, {"logs": state.device.input_log})
                elif path == "/api/diagnostics":
                    inc_hid = qs.get("hid", ["1"])[0] != "0"
                    self._send_json(HTTPStatus.OK, state.get_diagnostics(include_hid=inc_hid))
                elif path == "/api/macros":
                    self._send_json(HTTPStatus.OK, state.macros.load_all())
                elif path == "/api/profiles":
                    self._send_json(HTTPStatus.OK, {"profiles": state.profiles.list_profiles()})
                elif path == "/api/profiles/export":
                    pid = qs.get("id", [""])[0]
                    self._send_json(HTTPStatus.OK, state.profiles.load_profile(pid))
                elif path == "/api/autoswitch":
                    self._send_json(HTTPStatus.OK, state.autoswitch.status())
                elif path == "/api/startup":
                    self._send_json(
                        HTTPStatus.OK,
                        state.startup.status(tray_added=state.tray.tray_added if state.tray else None),
                    )
                elif not path.startswith("/api/"):
                    self._serve_static(path)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint {path}"})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
                if path == "/api/snapshot":
                    snap = state.create_snapshot(
                        label=str(body.get("label", "")),
                        is_golden=bool(body.get("is_golden", False)),
                    )
                    self._send_json(HTTPStatus.OK, snap)
                elif path == "/api/snapshot/delete":
                    res = state.store.delete_snapshot(str(body["id"]))
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/apply/general":
                    res = state.apply_general_patch(
                        patch=body.get("patch", body),
                        simulate_if_offline=bool(body.get("simulate_if_offline", True)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/apply/keymap":
                    res = state.apply_keymap_patch(
                        updates=body.get("updates", []),
                        allow_unsafe_left_click=bool(body.get("allow_unsafe_left_click", False)),
                        simulate_if_offline=bool(body.get("simulate_if_offline", True)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/macros/save":
                    saved = state.macros.save_macro(
                        macro_id=int(body["id"]),
                        name=str(body.get("name", "")),
                        steps=body.get("steps", []),
                    )
                    self._send_json(HTTPStatus.OK, saved)
                elif path == "/api/macros/delete":
                    state.macros.delete_macro(int(body["id"]))
                    self._send_json(HTTPStatus.OK, {"deleted": int(body["id"])})
                elif path == "/api/macros/upload":
                    res = state.upload_macros(simulate_if_offline=bool(body.get("simulate_if_offline", True)))
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/profiles/save":
                    prof = state.save_current_as_profile(
                        profile_id=str(body["id"]),
                        name=str(body.get("name", "")),
                        notes=str(body.get("notes", "")),
                    )
                    self._send_json(HTTPStatus.OK, prof)
                elif path == "/api/profiles/apply":
                    res = state.apply_profile(
                        profile_id=str(body["id"]),
                        save_auto_undo=True,
                        simulate_if_offline=bool(body.get("simulate_if_offline", True)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/profiles/delete":
                    state.profiles.delete_profile(str(body["id"]))
                    self._send_json(HTTPStatus.OK, {"deleted": str(body["id"])})
                elif path == "/api/profiles/import":
                    prof = state.profiles.import_profile(body)
                    self._send_json(HTTPStatus.OK, prof)
                elif path == "/api/autoswitch":
                    st = state.autoswitch.update_config(
                        enabled=body.get("enabled"),
                        default_profile_id=body.get("default_profile_id"),
                        rules=body.get("rules"),
                    )
                    self._send_json(HTTPStatus.OK, st)
                elif path == "/api/startup":
                    res = state.startup.set_enabled(
                        bool(body.get("enabled", False)),
                        tray_added=state.tray.tray_added if state.tray else None,
                    )
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/shortcut/create":
                    dest_mode = str(body.get("target", "desktop"))
                    dest_dir = BASE_DIR if dest_mode in ("workspace", "folder") else None
                    lnk = state.startup.create_shortcut(dest_dir=dest_dir)
                    self._send_json(HTTPStatus.OK, {"shortcut_path": lnk})
                elif path == "/api/language":
                    saved_lang = state.set_language(str(body.get("lang", "zh")))
                    self._send_json(HTTPStatus.OK, {"lang": saved_lang})
                elif path == "/api/connection/mode":
                    res = state.set_connection_mode(str(body.get("mode", "auto")))
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/server/exit":
                    self._send_json(HTTPStatus.OK, {"exiting": True})
                    if state._shutdown_cb is not None:
                        threading.Thread(target=state._shutdown_cb, daemon=True).start()
                elif path == "/api/restore":
                    res = state.restore_snapshot(
                        snap_id=str(body["id"]),
                        sanitize_official=bool(body.get("sanitize_official", False)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/sanitize-official":
                    res = state.sanitize_current_to_official()
                    self._send_json(HTTPStatus.OK, res)
                elif path == "/api/listener":
                    with state.lock:
                        action = body.get("action", "start")
                        if action == "start":
                            state._ensure_active_device()
                            state.device.start_listener()
                        else:
                            state.device.stop_listener()
                        active = bool(state.device._listener_thread and state.device._listener_thread.is_alive())
                    self._send_json(
                        HTTPStatus.OK,
                        {"listener_active": active},
                    )
                elif path == "/api/timing":
                    if "ack_wait_ms" in body:
                        state.device.ack_wait_ms = max(2, min(100, int(body["ack_wait_ms"])))
                    if "read_wait_ms" in body:
                        state.device.read_wait_ms = max(0, min(100, int(body["read_wait_ms"])))
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ack_wait_ms": state.device.ack_wait_ms,
                            "read_wait_ms": state.device.read_wait_ms,
                        },
                    )
                elif path == "/api/probe/cmd05":
                    with state.lock:
                        state._ensure_active_device()
                        raw = state.device.probe_get_password()
                    self._send_json(HTTPStatus.OK, {"cmd05_hex": raw.hex(" "), "bytes": list(raw)})
                elif path == "/api/probe/opcodes":
                    full_range = bool(body.get("full_range", False))
                    self._send_json(HTTPStatus.OK, state.run_opcode_scan(full_range=full_range))
                elif path == "/api/probe/benchmark":
                    apply_rec = bool(body.get("apply_recommended", True))
                    self._send_json(HTTPStatus.OK, state.run_latency_benchmark(apply_recommended=apply_rec))
                elif path == "/api/disconnect":
                    state.device.close()
                    self._send_json(HTTPStatus.OK, {"closed": True})
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint {path}"})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    return M5ProRequestHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 18750,
    backup_dir: str = BACKUP_DIR,
    data_dir: str | None = None,
    start_desktop_ui: bool = False,
    startup_reg_subkey: str = autoswitch.DEFAULT_RUN_SUBKEY,
) -> tuple[ThreadingHTTPServer, AppState]:
    state = AppState(
        backup_dir=backup_dir,
        data_dir=data_dir,
        start_desktop_ui=start_desktop_ui,
        startup_reg_subkey=startup_reg_subkey,
        port=port,
    )
    srv = ThreadingHTTPServer((host, port), make_handler(state))
    state.attach_shutdown_cb(srv.shutdown)
    return srv, state


def _check_existing_instance(host: str, port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/status?connect=0", timeout=0.8) as r:
            return r.status == 200
    except Exception:
        return False


def _stop_existing_instance(host: str, port: int) -> bool:
    try:
        req = urllib.request.Request(
            f"http://{host}:{port}/api/server/exit",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=1.5):
            pass
    except Exception:
        return False
    deadline = time.time() + 3.0
    while time.time() < deadline:
        if not _check_existing_instance(host, port):
            time.sleep(0.15)
            return True
        time.sleep(0.1)
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Legion M5 Pro 127.0.0.1 Open Driver Web Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=18750, help="Listen port (default 18750)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    parser.add_argument("--tray", action="store_true", help="Enable Windows system tray icon")
    parser.add_argument("--replace", action="store_true", help="Gracefully replace an already running instance")
    args = parser.parse_args()

    if BASE_DIR not in sys.path:
        sys.path.insert(0, BASE_DIR)

    url = f"http://{args.host}:{args.port}/"
    if _check_existing_instance(args.host, args.port):
        if args.replace:
            _stop_existing_instance(args.host, args.port)
        else:
            print(f"Legion M5 Pro 开源控制端已在运行: {url}")
            if not args.no_browser:
                webbrowser.open(url)
            return

    srv, state = create_server(host=args.host, port=args.port, start_desktop_ui=True)
    actual_port = srv.server_address[1]
    url = f"http://{args.host}:{actual_port}/"
    print(f"Legion M5 Pro 开源控制端 v{APP_VERSION} 已启动: {url}")
    print("提示: 请确保官方 LEGION EDGE.exe 已完全退出，再进行硬件读写或黄金备份。")

    tray: autoswitch.Win32TrayIcon | None = None
    if args.tray:
        def toggle_as() -> None:
            state.autoswitch.update_config(enabled=not state.autoswitch.enabled)

        def refresh_now() -> None:
            try:
                state.get_status(try_connect=True)
            except Exception:
                pass

        def status_summary() -> str:
            is_wired = state._last_online and ("有线" in state._last_conn_mode or "USB" in state._last_conn_mode.upper())
            if is_wired and state._last_battery is not None:
                power_str = f"Charging {state._last_battery}%" if state.lang == "en" else f"⚡有线充电 {state._last_battery}%"
            elif is_wired:
                power_str = "USB Charging" if state.lang == "en" else "⚡有线充电中"
            elif state._last_battery is not None:
                power_str = f"{state._last_battery}%"
            else:
                power_str = "--"
            dec = state._last_decoded
            st_i = int(dec.get("current_dpi_stage", 0))
            dpi = dec["dpi_stages"][st_i]["x_dpi"] if 0 <= st_i < len(dec.get("dpi_stages", [])) else "--"
            if state.lang == "en":
                return f"Power: {power_str} | {dpi} DPI"
            return f"状态: {power_str} | {dpi} DPI"

        def sanitize_and_exit() -> None:
            try:
                state.sanitize_current_to_official()
            except Exception:
                pass
            threading.Thread(target=srv.shutdown, daemon=True).start()

        def do_exit() -> None:
            threading.Thread(target=srv.shutdown, daemon=True).start()

        tray = autoswitch.Win32TrayIcon(
            url,
            toggle_as,
            sanitize_and_exit,
            do_exit,
            on_refresh_status=refresh_now,
            get_status_summary=status_summary,
            lang=state.lang,
        )
        tray.start()
        state.attach_tray(tray)

    # Initial async hardware poll to populate tray tooltip immediately
    threading.Thread(target=lambda: state.get_status(try_connect=True), daemon=True).start()

    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭服务并释放 HID 句柄...")
    finally:
        state.shutdown_services()
        if tray:
            tray.stop()
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()
