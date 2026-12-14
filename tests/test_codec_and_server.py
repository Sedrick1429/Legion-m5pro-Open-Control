"""Automated unit and HTTP API integration tests for M5 Pro open driver."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import m5pro_codec as codec
import m5pro_hid as hid
import autoswitch
import server


class TestM5ProCodec(unittest.TestCase):
    def test_checksum_520(self) -> None:
        pkt = bytearray(520)
        pkt[0] = 0x09
        pkt[2] = 0x44
        pkt[4] = 0x01
        pkt[6] = 0x90
        pkt[7] = 0x01
        pkt[8] = 0xFF
        expected = (0x44 + 0x01 + 0x90 + 0x01 + 0xFF) & 0xFF
        self.assertEqual(codec.calc_checksum(pkt), expected)

    def test_dpi_encoding_fine_and_official(self) -> None:
        self.assertEqual(codec.encode_dpi_value(50), 0)
        self.assertEqual(codec.encode_dpi_value(800), 15)
        self.assertEqual(codec.encode_dpi_value(10000), 199)
        # Fine step preserves 50 DPI above 10000
        self.assertEqual(codec.encode_dpi_value(10050, fine_step=True), 200)
        self.assertEqual(codec.decode_dpi_code(200), 10050)
        # Official mode snaps >10000 down to 200 step
        self.assertEqual(codec.encode_dpi_value(10050, fine_step=False), 199)
        self.assertEqual(codec.encode_dpi_value(26000), 519)

    def test_rmw_preserves_reserved_and_blackbox_bytes(self) -> None:
        raw = bytearray(codec.B_GENERAL_LEN)
        raw[0x00] = 0xA5
        raw[0x01] = 0x5A
        raw[0x02] = 0xC4  # high nibble C, low 4
        raw[0x04] = 0xB1  # high nibble B, low 1
        raw[0x05] = 0xD0  # high nibble D, low 0
        raw[0x06] = 0x77
        raw[0x11E] = 0x42
        raw[0x16C] = 0x7E
        raw[0x18F] = 0x99

        patched = codec.patch_b_general(
            bytes(raw),
            {
                "polling_hz": 500,
                "param1_lod": 2,
                "param0_hidden": 7,
                "dpi_count": 7,
                "current_dpi_stage": 5,
                "fine_step": True,
                "dpi_stages": [{"x_dpi": 1200, "y_dpi": 1600, "color": "#112233"}] * 8,
            },
        )
        self.assertEqual(patched[0x00], 0xA5)
        self.assertEqual(patched[0x01], 0x5A)
        self.assertEqual(patched[0x02], 0xC3)  # high C kept, low 3 (500Hz)
        self.assertEqual(patched[0x04], 0xB2)  # high B kept, low 2
        self.assertEqual(patched[0x05], 0xD7)  # high D kept, low 7
        self.assertEqual(patched[0x06], 0x77)
        self.assertEqual(patched[0x11E], 0x42)
        self.assertEqual(patched[0x16C], 0x7E)
        self.assertEqual(patched[0x18F], 0x99)

        dec = codec.decode_b_general(patched)
        self.assertFalse(dec["official_compatible"]["compatible"])
        self.assertEqual(dec["dpi_count"], 7)
        self.assertEqual(dec["dpi_stages"][0]["x_dpi"], 1200)
        self.assertEqual(dec["dpi_stages"][0]["y_dpi"], 1600)

        sanitized = codec.sanitize_for_official(patched)
        self.assertEqual(sanitized[0x02], 0xC3)
        self.assertEqual(sanitized[0x05], 0xD0)
        self.assertEqual(sanitized[0x11E], 0x42)
        san_dec = codec.decode_b_general(sanitized)
        self.assertTrue(san_dec["official_compatible"]["compatible"])
        self.assertEqual(san_dec["dpi_count"], 5)
        self.assertEqual(san_dec["dpi_stages"][0]["x_dpi"], san_dec["dpi_stages"][0]["y_dpi"])

    def test_key_matrix_guard_and_special_codes(self) -> None:
        _, km = server.build_demo_buffers()
        # Removing only Left Click must fail
        with self.assertRaises(ValueError):
            codec.patch_key_matrix(km, [{"slot": 0, "kind": "disabled"}])

        # Assigning Tilt Left (code 8) and Hardware Fire (type=4 -> byte0=3) to side buttons succeeds
        updated = codec.patch_key_matrix(
            km,
            [
                {"slot": 3, "kind": "mouse", "code": 8},
                {"slot": 4, "kind": "fire", "btn_mask": 1, "count_param": 5, "delay_param": 15},
            ],
        )
        slots = codec.decode_key_matrix(updated)
        self.assertEqual(slots[3]["raw"], [0x01, 0x08, 0x00, 0x00])
        self.assertEqual(slots[4]["raw"], [0x03, 0x01, 0x05, 0x0F])

    def test_macro_compiler_and_directory_parity(self) -> None:
        # 1. Single macro: Ctrl down (15ms), Left mouse click down/up (20ms/10ms), Ctrl up
        body = codec.compile_single_macro([
            {"target": "keyboard", "code": "LCtrl", "action": "down", "delay_ms": 15},
            {"target": "mouse", "button": "left", "action": "down", "delay_ms": 0x10020},
            {"target": "mouse", "button": "left", "action": "up", "delay_ms": 10},
            {"target": "keyboard", "code": 0xE0, "action": "up", "delay_ms": 5},
        ])
        self.assertEqual(len(body), 2 + 4 * 4)
        self.assertEqual(body[0], 0x01)
        self.assertEqual(body[1], 4)
        # Step 0: kbd down (0x80 | 0x10 | 0x00 = 0x90), delay 15, usage 0xE0
        self.assertEqual(list(body[2:6]), [0x90, 0x00, 15, 0xE0])
        # Step 1: mouse down (0x80 | 0x20 | 0x01 = 0xA1), delay 0x010020, mask 0x01
        self.assertEqual(list(body[6:10]), [0xA1, 0x00, 0x20, 0x01])
        # Step 2: mouse up (0x20), delay 10, mask 0x01
        self.assertEqual(list(body[10:14]), [0x20, 0x00, 10, 0x01])
        # Step 3: kbd up (0x10), delay 5, usage 0xE0
        self.assertEqual(list(body[14:18]), [0x10, 0x00, 5, 0xE0])

        # 2. Macro table directory for sparse IDs (0 empty, 2 present -> max_id=2 -> hdr=12 bytes)
        blob = codec.compile_macro_table({
            2: [{"target": "keyboard", "code": "A", "action": "down", "delay_ms": 10}]
        })
        # Entry 0: offset=12, len=4; Entry 1: offset=16, len=4; Entry 2: offset=20, len=6
        self.assertEqual(int.from_bytes(blob[0:2], "little"), 12)
        self.assertEqual(int.from_bytes(blob[2:4], "little"), 4)
        self.assertEqual(int.from_bytes(blob[4:6], "little"), 16)
        self.assertEqual(int.from_bytes(blob[6:8], "little"), 4)
        self.assertEqual(int.from_bytes(blob[8:10], "little"), 20)
        self.assertEqual(int.from_bytes(blob[10:12], "little"), 6)
        self.assertEqual(len(blob), 26)


class TestLocalHttpServer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        # Keep unit/HTTP server tests hermetic so they never mutate connected user hardware.
        self._enum_patch = mock.patch.object(hid, "enumerate_m5pro_interfaces", return_value=[])
        self._enum_patch.start()
        self.addCleanup(self._enum_patch.stop)
        self._test_reg_key = r"Software\LegionM5ProOpenDriver_UnitTest"
        self.srv, self.state = server.create_server(
            host="127.0.0.1",
            port=0,
            backup_dir=os.path.join(self._tmp.name, "backups"),
            data_dir=self._tmp.name,
            startup_reg_subkey=self._test_reg_key,
        )
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.state.shutdown_services()
        self.srv.shutdown()
        self.srv.server_close()
        try:
            import winreg
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, self._test_reg_key)
        except Exception:
            pass
        self._tmp.cleanup()

    def _get(self, path: str) -> tuple[int, bytes, str]:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
            return r.status, r.read(), r.headers.get("Content-Type", "")

    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_static_and_api_flow(self) -> None:
        # 1. Static files served on 127.0.0.1
        code, html, ctype = self._get("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", ctype)
        self.assertIn("LEGION M5 PRO", html.decode("utf-8"))

        code, js, _ = self._get("/app.js")
        self.assertEqual(code, 200)
        self.assertIn("refreshAll", js.decode("utf-8"))

        # 2. Status & annotations
        _, st_raw, _ = self._get("/api/status?connect=0")
        st = json.loads(st_raw.decode("utf-8"))
        self.assertEqual(len(st["b_general_bytes"]), 400)
        self.assertEqual(len(st["key_matrix_bytes"]), 80)

        # 3. Snapshot save & diff via SnapshotStore + /api/diff
        s1 = self.state.store.save_snapshot("base", self.state.demo_general, self.state.demo_keymap, is_golden=True)
        mod_bg = codec.patch_b_general(self.state.demo_general, {"param0_hidden": 4, "polling_hz": 500})
        s2 = self.state.store.save_snapshot("modified", mod_bg, self.state.demo_keymap)
        _, diff_raw, _ = self._get(f"/api/diff?a={s1['id']}&b={s2['id']}")
        diff_json = json.loads(diff_raw.decode("utf-8"))
        offs = [d["offset"] for d in diff_json["b_general_diffs"]]
        self.assertEqual(offs, [0x02, 0x05])

        # 4. Offline apply & sanitize-official endpoints
        code, res = self._post("/api/apply/general", {"patch": {"dpi_count": 7}, "simulate_if_offline": True})
        self.assertEqual(code, 200)
        self.assertEqual(res["decoded"]["dpi_count"], 7)

        code, san = self._post("/api/sanitize-official", {})
        self.assertEqual(code, 200)
        self.assertTrue(san["decoded"]["official_compatible"]["compatible"])

    def test_macros_profiles_and_autoswitch_api(self) -> None:
        # 1. Save & upload macro via HTTP
        code, saved_m = self._post(
            "/api/macros/save",
            {
                "id": 0,
                "name": "QuickCopy",
                "steps": [
                    {"target": "keyboard", "code": 0xE0, "action": "down", "delay_ms": 10},
                    {"target": "keyboard", "code": 0x06, "action": "down", "delay_ms": 15},
                ],
            },
        )
        self.assertEqual(code, 200)
        self.assertEqual(saved_m["byte_len"], 10)

        code, up = self._post("/api/macros/upload", {"simulate_if_offline": True})
        self.assertEqual(code, 200)
        self.assertEqual(up["packets"], 1)
        self.assertEqual(up["byte_len"], 14)

        # 2. Save named profiles & export/import round-trip
        self._post("/api/profiles/save", {"id": "desk", "name": "办公默认"})
        self._post("/api/apply/general", {"patch": {"dpi_count": 6}, "simulate_if_offline": True})
        self._post("/api/profiles/save", {"id": "game", "name": "FPS竞技"})

        _, exp_raw, _ = self._get("/api/profiles/export?id=game")
        exp_obj = json.loads(exp_raw.decode("utf-8"))
        exp_obj["id"] = "game_copy"
        self._post("/api/profiles/import", exp_obj)

        _, plist_raw, _ = self._get("/api/profiles")
        pids = [p["id"] for p in json.loads(plist_raw.decode("utf-8"))["profiles"]]
        self.assertEqual(sorted(pids), ["desk", "game", "game_copy"])

        # 3. ForegroundAutoSwitcher rule matching & deduplication
        applied: list[tuple[str, str]] = []
        watcher = autoswitch.ForegroundAutoSwitcher(
            os.path.join(self._tmp.name, "as_test.json"),
            apply_profile_fn=lambda pid, exe: applied.append((pid, exe)) or {"ok": True},
        )
        watcher.update_config(
            enabled=True,
            default_profile_id="desk",
            rules=[{"exe": "CS2.EXE", "profile_id": "game", "enabled": True}],
        )
        watcher.stop()  # drive deterministically in test
        watcher.enabled = True
        self.assertEqual(watcher.tick_once("cs2.exe"), "game")
        self.assertIsNone(watcher.tick_once("cs2.exe"))  # deduplicated
        self.assertEqual(watcher.tick_once("explorer.exe"), "desk")
        self.assertEqual(applied, [("game", "cs2.exe"), ("desk", "explorer.exe")])
        self.assertIsInstance(autoswitch.get_foreground_exe(), str)

    def test_10_stage_dpi_and_preserves_0x4c_below_9(self) -> None:
        raw = bytearray(codec.B_GENERAL_LEN)
        raw[0x4C] = 0x5B  # Real hardware factory value observed at 0x4C
        # Patching <= 8 stages must preserve factory 0x4C untouched
        p8 = codec.patch_b_general(
            bytes(raw),
            {
                "dpi_count": 6,
                "current_dpi_stage": 5,
                "dpi_stages": [{"x_dpi": 800 * (i + 1), "y_dpi": 800 * (i + 1), "color": "#112233"} for i in range(8)],
            },
        )
        self.assertEqual(p8[0x4C], 0x5B)
        self.assertEqual(codec.decode_b_general(p8)["dpi_count"], 6)

        # Patching 10 stages updates all 10 slots and active stage 9
        p10 = codec.patch_b_general(
            bytes(raw),
            {
                "dpi_count": 10,
                "current_dpi_stage": 9,
                "dpi_stages": [{"x_dpi": 400 + i * 200, "y_dpi": 400 + i * 200, "color": "#445566"} for i in range(10)],
            },
        )
        dec10 = codec.decode_b_general(p10)
        self.assertEqual(dec10["dpi_count"], 10)
        self.assertEqual(dec10["current_dpi_stage"], 9)
        self.assertEqual(dec10["dpi_stages"][9]["x_dpi"], 2200)
        self.assertFalse(dec10["official_compatible"]["compatible"])

    def test_diagnostics_and_dual_timing_endpoints(self) -> None:
        code, diag_raw, _ = self._get("/api/diagnostics?hid=0")
        self.assertEqual(code, 200)
        diag = json.loads(diag_raw.decode("utf-8"))
        self.assertGreaterEqual(len(diag["capabilities"]), 6)
        targets = {f["target"]: f for f in diag["official_health"]["findings"]}
        self.assertIn("DefaultData/1/Mouse.json", targets)
        if os.path.exists(os.path.join(server.OFFICIAL_DIR, "DefaultData", "1", "Mouse.json")):
            self.assertEqual(targets["DefaultData/1/Mouse.json"]["status"], "bug")
        else:
            self.assertEqual(targets["DefaultData/1/Mouse.json"]["status"], "missing")
        self.assertIn("LENOVOAPI_M5PRO_20240523.dll", targets)
        if os.path.exists(os.path.join(server.OFFICIAL_DIR, "LENOVOAPI_M5PRO_20240523.dll")):
            self.assertIn("空桩", targets["LENOVOAPI_M5PRO_20240523.dll"]["detail"])
        else:
            self.assertEqual(targets["LENOVOAPI_M5PRO_20240523.dll"]["status"], "missing")

        code, t_res = self._post("/api/timing", {"ack_wait_ms": 30, "read_wait_ms": 2})
        self.assertEqual(code, 200)
        self.assertEqual(t_res["ack_wait_ms"], 30)
        self.assertEqual(t_res["read_wait_ms"], 2)

    def test_startup_api_and_win32_tray_lifecycle(self) -> None:
        code0, st0_raw, _ = self._get("/api/startup")
        self.assertEqual(code0, 200)
        st0 = json.loads(st0_raw.decode("utf-8"))
        self.assertFalse(st0["enabled"])
        self.assertTrue(os.path.exists(st0["bat_path"]))
        self.assertTrue(st0["bat_path"].endswith("start.bat"))
        with open(st0["bat_path"], "r", encoding="utf-8") as bf:
            bat_txt = bf.read()
        self.assertIn("%~dp0", bat_txt)
        self.assertIn("tray", bat_txt)
        self.assertIn("console", bat_txt)
        self.assertIn("--tray --no-browser --replace", st0["expected_command"])

        code1, st1 = self._post("/api/startup", {"enabled": True})
        self.assertEqual(code1, 200)
        self.assertTrue(st1["enabled"])
        self.assertEqual(st1["command"], st1["expected_command"])

        _, status_raw, _ = self._get("/api/status?connect=0")
        st_full = json.loads(status_raw.decode("utf-8"))
        self.assertTrue(st_full["startup"]["enabled"])
        self.assertIn("tray_supported", st_full["startup"])

        code2, st2 = self._post("/api/startup", {"enabled": False})
        self.assertEqual(code2, 200)
        self.assertFalse(st2["enabled"])

        # Tray lifecycle stays safe and responsive even in headless/CI sessions
        tray = autoswitch.Win32TrayIcon(
            f"http://127.0.0.1:{self.port}/",
            lambda: None,
            lambda: None,
            lambda: None,
        )
        tray.start()
        time.sleep(0.15)
        tray.update_status(battery=85, online=True, dpi_val=1600, dpi_stage=2)
        tray.stop()

    def test_single_instance_replace_and_exit_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp2:
            srv2, state2 = server.create_server(
                host="127.0.0.1",
                port=0,
                backup_dir=os.path.join(tmp2, "backups"),
                data_dir=tmp2,
                startup_reg_subkey=self._test_reg_key,
            )
            p2 = srv2.server_address[1]
            t2 = threading.Thread(target=srv2.serve_forever, daemon=True)
            t2.start()
            try:
                self.assertTrue(server._check_existing_instance("127.0.0.1", p2))
                self.assertTrue(server._stop_existing_instance("127.0.0.1", p2))
                t2.join(timeout=2.0)
                self.assertFalse(t2.is_alive())
            finally:
                state2.shutdown_services()
                srv2.shutdown()
                srv2.server_close()

    def test_led_off_patch_and_snapshot_delete_and_shortcut(self) -> None:
        # 1. LED Off sets active preset brightness=0 and blacks out colors while keeping other bytes
        bg, _ = server.build_demo_buffers()
        lit = codec.patch_b_general(bg, {
            "active_led_mode": 2,
            "led_preset": {"preset_index": 2, "param_lo": 4, "param_hi": 3, "direction": 1, "colors": ["#ff2244"] * 8},
        })
        off_bg = codec.patch_b_general(lit, {"led_off": True, "led_off_blackout": True})
        dec_off = codec.decode_b_general(off_bg)
        self.assertEqual(dec_off["led_presets"][2]["param_lo"], 0)
        self.assertEqual(dec_off["led_presets"][2]["param_hi"], 0)
        self.assertTrue(all(c == "#000000" for c in dec_off["led_presets"][2]["colors"]))
        self.assertEqual(off_bg[:0x4D], lit[:0x4D])

        code_off, off_res = self._post("/api/apply/general", {"patch": {"led_off": True}, "simulate_if_offline": True})
        self.assertEqual(code_off, 200)
        self.assertEqual(off_res["decoded"]["led_presets"][off_res["decoded"]["active_led_mode"]]["param_lo"], 0)

        # Turn LEDs back ON cleanly from blackout state
        code_on, on_res = self._post("/api/apply/general", {"patch": {"led_on": True, "active_led_mode": 0}, "simulate_if_offline": True})
        self.assertEqual(code_on, 200)
        p0_on = on_res["decoded"]["led_presets"][0]
        self.assertGreater(p0_on["param_lo"], 0)
        self.assertFalse(all(c == "#000000" for c in p0_on["colors"]))

        # Physical DPI button interrupt tracking preserves active stage across LED updates
        self.state._on_device_input_event({"event_type": "dpi_change", "value": 3})
        self.assertEqual(self.state._live_dpi_stage_idx, 2)
        code_l2, res_l2 = self._post("/api/apply/general", {"patch": {"active_led_mode": 1}, "simulate_if_offline": True})
        self.assertEqual(code_l2, 200)
        self.assertEqual(res_l2["decoded"]["current_dpi_stage"], 2)

        # Tray & backend language synchronization via /api/language
        code_len, lang_en = self._post("/api/language", {"lang": "en"})
        self.assertEqual(code_len, 200)
        self.assertEqual(lang_en["lang"], "en")
        tray_tmp = autoswitch.Win32TrayIcon(f"http://127.0.0.1:{self.port}/", lambda: None, lambda: None, lambda: None, lang="zh")
        self.assertIn("退出", tray_tmp.get_menu_labels()["exit"])
        tray_tmp.set_language("en")
        self.assertIn("Exit Open Control", tray_tmp.get_menu_labels()["exit"])
        self.assertIn("Auto-Switch: ON", tray_tmp.format_tooltip(battery=80, online=True, dpi_val=1600, dpi_stage=1, polling_hz=1000, autoswitch_on=True))
        code_lzh, lang_zh = self._post("/api/language", {"lang": "zh"})
        self.assertEqual(code_lzh, 200)
        self.assertEqual(lang_zh["lang"], "zh")

        # 2. Snapshot save & delete endpoint
        s_del = self.state.store.save_snapshot("temp_to_delete", off_bg, self.state.demo_keymap, is_golden=False)
        self.assertTrue(any(s["id"] == s_del["id"] for s in self.state.store.list_snapshots()))
        code_d, del_res = self._post("/api/snapshot/delete", {"id": s_del["id"]})
        self.assertEqual(code_d, 200)
        self.assertEqual(del_res["deleted"], s_del["id"])
        self.assertFalse(any(s["id"] == s_del["id"] for s in self.state.store.list_snapshots()))

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/snapshot/delete", {"id": "../bad_id"})
        self.assertEqual(ctx.exception.code, 400)

        # 3. Custom mouse HICON and .ico file serving
        hicon = autoswitch.create_custom_mouse_hicon(online=True)
        self.assertTrue(bool(hicon))
        self.assertTrue(bool(autoswitch._user32.DestroyIcon(hicon)))

        with open(os.path.join(ROOT, "web", "m5pro.ico"), "rb") as ico_f:
            ico_bytes = ico_f.read()
        self.assertEqual(ico_bytes[:4], b"\x00\x00\x01\x00")
        c_ico, ico_raw, ico_ct = self._get("/m5pro.ico")
        self.assertEqual(c_ico, 200)
        self.assertEqual(ico_ct, "image/x-icon")
        self.assertEqual(ico_raw, ico_bytes)

    def test_wired_pid618a_hotplug_mode_switch_and_version(self) -> None:
        wired_dev = {
            "path": r"\\?\hid#vid_17ef&pid_618a&mi_01&col03#demo",
            "vid": hid.VENDOR_ID,
            "pid": hid.PID_WIRED,
            "pid_hex": "0x618a",
            "connection_mode": "有线 USB",
            "fw_version": 0x0111,
            "fw_version_hex": "0x0111",
            "usage_page": hid.REQ_USAGE_PAGE,
            "usage": hid.REQ_USAGE,
            "feature_len": hid.REQ_FEATURE_LEN,
            "input_len": hid.REQ_INPUT_LEN,
        }
        wireless_dev = {
            "path": r"\\?\hid#vid_17ef&pid_618b&mi_01&col03#demo",
            "vid": hid.VENDOR_ID,
            "pid": hid.PID_WIRELESS,
            "pid_hex": "0x618b",
            "connection_mode": "2.4G 无线接收器",
            "fw_version": 0x0111,
            "fw_version_hex": "0x0111",
            "usage_page": hid.REQ_USAGE_PAGE,
            "usage": hid.REQ_USAGE,
            "feature_len": hid.REQ_FEATURE_LEN,
            "input_len": hid.REQ_INPUT_LEN,
        }
        demo_bg, demo_km = server.build_demo_buffers()
        opened_pids: list[int | None] = []

        def fake_open(preferred_pid: int | None = None, strict_pid: bool = False) -> dict[str, object]:
            opened_pids.append(preferred_pid)
            chosen = wired_dev if preferred_pid == hid.PID_WIRED else wireless_dev
            self.state.device._handle = 999
            self.state.device.device_info = chosen
            self.state.device._wired_battery_supported = None
            return chosen

        def fake_close() -> None:
            self.state.device._handle = None
            self.state.device.device_info = None
            self.state.device._wired_battery_supported = None

        tray_tmp = autoswitch.Win32TrayIcon(f"http://127.0.0.1:{self.port}/", lambda: None, lambda: None, lambda: None, lang="zh")
        self.assertIn(
            "有线充电中",
            tray_tmp.format_tooltip(battery=None, online=True, dpi_val=1600, dpi_stage=1, polling_hz=1000, connection_mode="有线 USB"),
        )
        self.assertIn(
            "有线充电 66%",
            tray_tmp.format_tooltip(battery=66, online=True, dpi_val=1600, dpi_stage=1, polling_hz=1000, connection_mode="有线 USB"),
        )
        tray_tmp.set_language("en")
        self.assertIn(
            "USB Charging",
            tray_tmp.format_tooltip(battery=None, online=True, dpi_val=1600, dpi_stage=1, polling_hz=1000, connection_mode="有线 USB"),
        )

        # Direct unit check of M5ProDevice wired read_battery (once-probed unsupported -> None, then cached False)
        raw_dev = hid.M5ProDevice()
        raw_dev._handle = 1
        raw_dev.device_info = wired_dev
        self.assertIsNone(raw_dev.read_battery())
        self.assertFalse(raw_dev._wired_battery_supported)
        self.assertIsNone(raw_dev.read_battery())
        self.assertEqual(raw_dev.check_online(), 1)
        raw_dev._handle = None

        current_devs = [wireless_dev]
        with (
            mock.patch.object(hid, "check_official_process_running", return_value=[]),
            mock.patch.object(hid, "enumerate_m5pro_interfaces", side_effect=lambda: list(current_devs)),
            mock.patch.object(self.state.device, "open", side_effect=fake_open),
            mock.patch.object(self.state.device, "close", side_effect=fake_close),
            mock.patch.object(self.state.device, "read_b_general", return_value=demo_bg),
            mock.patch.object(self.state.device, "read_key_matrix", return_value=demo_km),
            mock.patch.object(self.state.device, "start_listener", return_value=True),
        ):
            with mock.patch.object(self.state.device, "_feature_tx_rx", return_value=bytes([88])):
                # 1) Start in 2.4G wireless (battery read = 88%)
                code1, raw1, _ = self._get("/api/status")
                st1 = json.loads(raw1.decode("utf-8"))
                self.assertEqual(code1, 200)
                self.assertEqual(st1["version"], "0.4.1")
                self.assertEqual(st1["connection_type"], "wireless")
                self.assertFalse(st1["charging"])
                self.assertEqual(st1["device_info"]["pid_hex"], "0x618b")
                self.assertEqual(st1["battery"], 88)

            # 2) Hot-plug USB-C wired cable while 2.4G handle is open -> auto switches to PID_618A
            #    When wired firmware ignores cmd 0x09 -> charging=True, battery=None, last_wireless_battery=88
            current_devs = [wired_dev, wireless_dev]
            with mock.patch.object(self.state.device, "_feature_tx_rx", side_effect=RuntimeError("cmd 0x09 unsupported")):
                _, raw2, _ = self._get("/api/status")
                st2 = json.loads(raw2.decode("utf-8"))
                self.assertEqual(st2["device_info"]["pid_hex"], "0x618a")
                self.assertEqual(st2["connection_type"], "wired")
                self.assertTrue(st2["charging"])
                self.assertIsNone(st2["battery"])
                self.assertEqual(st2["battery_source"], "wired_unsupported")
                self.assertEqual(st2["last_wireless_battery"], 88)
                self.assertTrue(st2["available_modes"]["wired"])
                self.assertTrue(st2["available_modes"]["wireless"])

                # 2b) Unsolicited wired battery interrupt frame updates live wired charging %
                self.state._on_device_input_event({"event_type": "battery", "value": 91})
                _, raw2b, _ = self._get("/api/status")
                st2b = json.loads(raw2b.decode("utf-8"))
                self.assertTrue(st2b["charging"])
                self.assertEqual(st2b["battery"], 91)
                self.assertEqual(st2b["battery_source"], "live")

            with mock.patch.object(self.state.device, "_feature_tx_rx", return_value=bytes([88])):
                # 3) Explicit switch to wireless (0x618B) via API
                code_m, m_res = self._post("/api/connection/mode", {"mode": "wireless"})
                self.assertEqual(code_m, 200)
                self.assertEqual(m_res["connection_mode"], "wireless")
                _, raw3, _ = self._get("/api/status")
                st3 = json.loads(raw3.decode("utf-8"))
                self.assertEqual(st3["connection_mode_pref"], "wireless")
                self.assertEqual(st3["device_info"]["pid_hex"], "0x618b")

            # 4) Lock to wired while only wireless dongle is attached -> surfaces unavailable error safely
            current_devs = [wireless_dev]
            self._post("/api/connection/mode", {"mode": "wired"})
            _, raw4, _ = self._get("/api/status")
            st4 = json.loads(raw4.decode("utf-8"))
            self.assertFalse(st4["connected"])
            self.assertIn("0x618A", st4["read_error"])
            self._post("/api/connection/mode", {"mode": "auto"})

        fake_close()


class TestRealHidSmoke(unittest.TestCase):
    def test_real_hid_enumerators(self) -> None:
        # Must run cleanly on Windows even with 0 M5 Pro devices attached
        devs = hid.enumerate_m5pro_interfaces()
        self.assertIsInstance(devs, list)
        all_cols = hid.enumerate_all_vendor_collections()
        self.assertIsInstance(all_cols, list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
