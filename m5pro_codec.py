"""M5 Pro binary protocol codec for the 400-byte bGeneral config and 80-byte key matrix.

Strictly derived from LENOVOAPI_M5PRO_20240523.dll, LEGION EDGE.exe, and MSAccess.dll.
Preserves all unknown/reserved bytes via Read-Modify-Write semantics.
"""

from __future__ import annotations

import copy
from typing import Any

B_GENERAL_LEN = 400  # 0x190
KEY_MATRIX_LEN = 80  # 20 slots * 4 bytes
KEY_SLOT_COUNT = 20

DEFAULT_LED_PALETTE: tuple[str, ...] = (
    "#ff0000",
    "#00ff00",
    "#0000ff",
    "#ffff00",
    "#00ffff",
    "#ff00ff",
    "#ffffff",
    "#ffffff",
)

POLLING_CODE_TO_HZ = {1: 125, 2: 250, 3: 500, 4: 1000}
POLLING_HZ_TO_CODE = {v: k for k, v in POLLING_CODE_TO_HZ.items()}

CONSUMER_USAGES = {
    0x0183: "媒体播放器",
    0x00CD: "播放/暂停",
    0x00B6: "上一曲",
    0x00B5: "下一曲",
    0x00E9: "音量+",
    0x00EA: "音量-",
    0x00E2: "静音",
    0x018A: "邮件",
    0x0192: "计算器",
    0x0194: "我的电脑",
    0x0223: "浏览器主页",
    0x00B7: "停止",
}

MOUSE_FUNC_NAMES = {
    1: "左键",
    2: "右键",
    3: "中键",
    4: "后退",
    5: "前进",
    6: "上滚轮 (01 06 ff 32 · DLL UI=9)",
    7: "下滚轮 (01 07 ff 32 · DLL UI=8)",
    8: "滚轮左摆/横向左滚 (01 08 00 00 · DLL UI=6)",
    9: "滚轮右摆/横向右滚 (01 09 00 00 · DLL UI=7)",
}

# Verified hardware capabilities established via live M5 Pro HID/EEPROM round-trip probes.
FIRMWARE_CAPABILITIES: list[dict[str, str]] = [
    {"id": "usb_bridge", "item": "USB 桥接芯片与双模接口", "status": "已实测", "detail": "SINO WEALTH (有线 PID=0x618A / 2.4G PID=0x618B) + UP=0xFF00(RID=5)/0xFF01(RID=6)/0xFF02(RID=9)"},
    {"id": "dpi_stages", "item": "DPI 档位数上限", "status": "固件10槽持久化", "detail": "官方EXE限制1..5，DLL支持1..8，实机400B EEPROM完整持久化1..10档及激活游标"},
    {"id": "dpi_xy_split", "item": "X/Y 轴独立 DPI", "status": "固件独立存储", "detail": "0x07..0x1A(X) 与 0x1B..0x2E(Y) 实机写入回读独立持久化不被覆盖"},
    {"id": "dpi_fine_50", "item": "万点以上 50 精细步进", "status": "固件支持", "detail": "10050 (code=200) 及 50..26000 编码在400B EEPROM原样持久化"},
    {"id": "param0_b5", "item": "隐藏寄存器 bGeneral[0x05]", "status": "突破DLL跳过限制", "detail": "官方EXE写死跳过且DLL含非零跳过逻辑，开源端可直接RMW归零或步进探测"},
    {"id": "tail_scratch", "item": "尾部 36B 存储区 [0x16C..0x18F]", "status": "可读写持久化", "detail": "实机验证可稳定写入并回读，可用于板载元信息标签（默认保持全0兼容官方）"},
    {"id": "key_matrix_20", "item": "80B 按键矩阵 (20槽)", "status": "全槽位持久化", "detail": "Slots 0..19 含硬件连发(03)/组合键(04)/板载宏(05 05 / 06)均原样持久化"},
    {"id": "dll_stubs", "item": "官方 DLL 空实现接口", "status": "反汇编实证", "detail": "LNV_GetOnBoard / LNV_SetOnBoard / LNV_UpdateFirmware 均直接 xor eax,eax; ret"},
]

# Field ownership map for bGeneral[0..399] so the Web hex inspector can annotate every byte.
FIELD_ANNOTATIONS: list[tuple[int, int, str, str]] = [
    (0x00, 0x01, "unknown", "保留头部 [0..1]（实机读取固定为 64 17；RMW 原样透传保留）"),
    (0x02, 0x02, "known_partial", "低4位=回报率(1..4 -> 125..1000Hz); 高4位=保留（实测EEPROM独立持久化）"),
    (0x03, 0x03, "known", "高4位=(当前DPI档位+1), 低4位=启用DPI档位数（官方UI 1..5 / DLL 1..8 / EEPROM支持1..10）"),
    (0x04, 0x04, "known_partial", "低4位=param[1](官方UI LOD 1/2，实测0x03及高4位均持久化); 高4位=保留"),
    (0x05, 0x05, "experimental", "低4位=param[0](官方EXE写死跳过，DLL非零后无法写0!); 高4位=保留（实测可持久化）"),
    (0x06, 0x06, "unknown", "保留字节 [6]（实测400B EEPROM可读写持久化，出厂值为 0x00）"),
    (0x07, 0x1A, "known", "DPI-X 编码表（10档×2B小端，(dpi/50)-1；实测10档及10050步进全持久化）"),
    (0x1B, 0x2E, "known", "DPI-Y 编码表（10档×2B小端；实测X!=Y独立存储不被覆盖）"),
    (0x2F, 0x4C, "known", "DPI 档位指示灯 RGB（10档×3B；实机出厂[0x4C]=0x5b，≤8档时默认保留原值）"),
    (0x4D, 0x4D, "known", "nCurMode：当前激活的灯效模式编号 (0..10)"),
    (0x4E, 0x16B, "known", "11套灯效预设槽位（11×26B = 286B，每套含模式/亮速/方向+8组RGB）"),
    (0x16C, 0x18F, "experimental", "尾部36B扩展EEPROM区（实测可持久化读写，可用于板载扩展标记，默认全0兼容官方）"),
]


def calc_checksum(packet_520: bytes | bytearray) -> int:
    """Compute the 8-bit modulo-256 sum of bytes [2:520] used in buf[1]."""
    if len(packet_520) != 520:
        raise ValueError(f"Expected 520-byte report, got {len(packet_520)}")
    return sum(packet_520[2:]) & 0xFF


def encode_dpi_value(dpi: int, fine_step: bool = True) -> int:
    """Encode a DPI integer to the 16-bit sensor code.

    Linear formula in LENOVOAPI_M5PRO_20240523.dll is (DPI // 50) - 1.
    When fine_step is False, mirrors official table behavior (>10000 rounded to 200 step).
    """
    dpi = max(50, min(26000, int(dpi)))
    if not fine_step and dpi > 10000:
        dpi = 10000 + ((dpi - 10000) // 200) * 200
    else:
        dpi = (dpi // 50) * 50
    return (dpi // 50) - 1


def decode_dpi_code(code: int) -> int:
    """Decode a 16-bit sensor code back to DPI."""
    if code < 0 or code > 0x0FFF:
        return 0
    return (code + 1) * 50


def annotate_byte(offset: int) -> dict[str, str]:
    """Return status/category and description for a single bGeneral byte offset."""
    for start, end, category, desc in FIELD_ANNOTATIONS:
        if start <= offset <= end:
            return {"category": category, "desc": desc}
    return {"category": "unknown", "desc": "未归类偏移"}


def decode_b_general(raw: bytes) -> dict[str, Any]:
    """Decode the 400-byte bGeneral buffer into structured fields + preservation metadata."""
    if len(raw) != B_GENERAL_LEN:
        raise ValueError(f"bGeneral must be {B_GENERAL_LEN} bytes, got {len(raw)}")

    b2 = raw[0x02]
    b3 = raw[0x03]
    b4 = raw[0x04]
    b5 = raw[0x05]

    polling_code = b2 & 0x0F
    polling_hz = POLLING_CODE_TO_HZ.get(polling_code, 0)

    dpi_count = b3 & 0x0F
    current_dpi_stage = max(0, ((b3 >> 4) & 0x0F) - 1)

    # Read up to all 10 reserved DPI slots so hidden slots 9-10 are visible too.
    dpi_stages = []
    for i in range(10):
        x_code = raw[0x07 + i * 2] | (raw[0x08 + i * 2] << 8)
        y_code = raw[0x1B + i * 2] | (raw[0x1C + i * 2] << 8)
        r = raw[0x2F + i * 3]
        g = raw[0x30 + i * 3]
        b = raw[0x31 + i * 3]
        dpi_stages.append({
            "index": i,
            "x_dpi": decode_dpi_code(x_code),
            "y_dpi": decode_dpi_code(y_code),
            "x_code": x_code,
            "y_code": y_code,
            "color": f"#{r:02x}{g:02x}{b:02x}",
            "r": r,
            "g": g,
            "b": b,
        })

    active_led_mode = raw[0x4D]
    led_presets = []
    for idx in range(11):
        base = 0x4E + idx * 26
        meta0 = raw[base]
        meta1 = raw[base + 1]
        colors = []
        for c_i in range(8):
            off = base + 2 + c_i * 3
            cr, cg, cb = raw[off], raw[off + 1], raw[off + 2]
            colors.append(f"#{cr:02x}{cg:02x}{cb:02x}")
        led_presets.append({
            "preset_index": idx,
            "param_lo": meta0 & 0x0F,
            "param_hi": (meta0 >> 4) & 0x0F,
            "direction": 1 if (meta1 & 0x80) else 0,
            "meta1_low": meta1 & 0x7F,
            "colors": colors,
        })

    tail_non_zero = [
        {"offset": off, "hex": f"0x{off:03x}", "val": raw[off], "val_hex": f"0x{raw[off]:02x}"}
        for off in range(0x16C, B_GENERAL_LEN)
        if raw[off] != 0
    ]

    return {
        "polling_hz": polling_hz,
        "polling_code": polling_code,
        "polling_high_nibble": (b2 >> 4) & 0x0F,
        "dpi_count": dpi_count,
        "current_dpi_stage": current_dpi_stage,
        "param1_lod": b4 & 0x0F,
        "param1_high_nibble": (b4 >> 4) & 0x0F,
        "param0_hidden": b5 & 0x0F,
        "param0_high_nibble": (b5 >> 4) & 0x0F,
        "reserved_0": raw[0x00],
        "reserved_1": raw[0x01],
        "reserved_6": raw[0x06],
        "dpi_stages": dpi_stages,
        "active_led_mode": active_led_mode,
        "led_presets": led_presets,
        "tail_non_zero": tail_non_zero,
        "official_compatible": check_official_compatibility(raw),
    }


def check_official_compatibility(raw: bytes) -> dict[str, Any]:
    """Check whether bGeneral falls strictly inside LEGION EDGE.exe UI bounds."""
    reasons = []
    dpi_count = raw[0x03] & 0x0F
    if not (1 <= dpi_count <= 5):
        reasons.append(f"DPI 档位数={dpi_count}（官方 UI 限制 1..5 档）")
    for i in range(min(dpi_count, 8)):
        x_code = raw[0x07 + i * 2] | (raw[0x08 + i * 2] << 8)
        y_code = raw[0x1B + i * 2] | (raw[0x1C + i * 2] << 8)
        if x_code != y_code:
            reasons.append(f"档位 {i + 1} X/Y 轴不一致 ({decode_dpi_code(x_code)} vs {decode_dpi_code(y_code)})")
            break
    if (raw[0x05] & 0x0F) != 0:
        reasons.append(f"bGeneral[0x05] 低4位={raw[0x05] & 0x0F}（官方固定写入 0）")
    return {"compatible": len(reasons) == 0, "reasons": reasons}


def patch_b_general(raw: bytes, patch: dict[str, Any]) -> bytes:
    """Apply safe Read-Modify-Write updates to a 400-byte bGeneral buffer."""
    if len(raw) != B_GENERAL_LEN:
        raise ValueError(f"Expected {B_GENERAL_LEN} bytes, got {len(raw)}")
    buf = bytearray(raw)

    if "polling_hz" in patch and patch["polling_hz"] is not None:
        hz = int(patch["polling_hz"])
        if hz not in POLLING_HZ_TO_CODE:
            raise ValueError(f"Unsupported polling rate: {hz}")
        buf[0x02] = (buf[0x02] & 0xF0) | POLLING_HZ_TO_CODE[hz]

    if "param1_lod" in patch and patch["param1_lod"] is not None:
        lod = int(patch["param1_lod"]) & 0x0F
        buf[0x04] = (buf[0x04] & 0xF0) | lod

    if "param0_hidden" in patch and patch["param0_hidden"] is not None:
        p0 = int(patch["param0_hidden"]) & 0x0F
        buf[0x05] = (buf[0x05] & 0xF0) | p0

    if "dpi_stages" in patch or "dpi_count" in patch or "current_dpi_stage" in patch:
        cur_dec = decode_b_general(bytes(buf))
        stages = patch.get("dpi_stages", cur_dec["dpi_stages"])
        dpi_count = int(patch.get("dpi_count", cur_dec["dpi_count"]))
        dpi_count = max(1, min(10, dpi_count))
        cur_stage = int(patch.get("current_dpi_stage", cur_dec["current_dpi_stage"]))
        cur_stage = max(0, min(dpi_count - 1, cur_stage))

        buf[0x03] = (((cur_stage + 1) & 0x0F) << 4) | (dpi_count & 0x0F)

        fine_step = bool(patch.get("fine_step", True))
        # Update 8 slots normally (preserving [0x4C] if caller passed <=8 stages & dpi_count<=8),
        # or up to 10 slots when explicitly supplied or dpi_count > 8.
        if "dpi_stages" in patch:
            slot_limit = max(dpi_count, min(10, len(stages)))
            if slot_limit < 8:
                slot_limit = 8
        else:
            slot_limit = max(8, dpi_count)
        for i in range(slot_limit):
            st = stages[i] if i < len(stages) else cur_dec["dpi_stages"][i]
            x_dpi = int(st.get("x_dpi", 800))
            y_dpi = int(st.get("y_dpi", x_dpi))
            xc = encode_dpi_value(x_dpi, fine_step=fine_step)
            yc = encode_dpi_value(y_dpi, fine_step=fine_step)
            buf[0x07 + i * 2] = xc & 0xFF
            buf[0x08 + i * 2] = (xc >> 8) & 0xFF
            buf[0x1B + i * 2] = yc & 0xFF
            buf[0x1C + i * 2] = (yc >> 8) & 0xFF

            if "color" in st and isinstance(st["color"], str) and len(st["color"]) == 7 and st["color"].startswith("#"):
                r = int(st["color"][1:3], 16)
                g = int(st["color"][3:5], 16)
                b = int(st["color"][5:7], 16)
            else:
                r = int(st.get("r", 255)) & 0xFF
                g = int(st.get("g", 0)) & 0xFF
                b = int(st.get("b", 0)) & 0xFF
            buf[0x2F + i * 3] = r
            buf[0x30 + i * 3] = g
            buf[0x31 + i * 3] = b

    if "active_led_mode" in patch and patch["active_led_mode"] is not None:
        buf[0x4D] = int(patch["active_led_mode"]) & 0x0F

    if patch.get("led_on"):
        p_idx = max(0, min(10, int(patch.get("active_led_mode", buf[0x4D]))))
        buf[0x4D] = p_idx
        base = 0x4E + p_idx * 26
        cur_lo = buf[base] & 0x0F
        cur_hi = (buf[base] >> 4) & 0x0F
        lo = cur_lo if cur_lo > 0 else max(1, min(15, int(patch.get("brightness", 4))))
        hi = cur_hi if cur_hi > 0 else max(1, min(15, int(patch.get("speed", 4))))
        buf[base] = (hi << 4) | lo
        if all(buf[base + 2 + c_i] == 0 for c_i in range(24)):
            for c_i, c_hex in enumerate(DEFAULT_LED_PALETTE):
                off = base + 2 + c_i * 3
                buf[off] = int(c_hex[1:3], 16)
                buf[off + 1] = int(c_hex[3:5], 16)
                buf[off + 2] = int(c_hex[5:7], 16)
    elif patch.get("led_off"):
        p_idx = max(0, min(10, int(buf[0x4D])))
        base = 0x4E + p_idx * 26
        # Set brightness/param_lo=0 (official slider=0 off) and zero colors so every preset stays dark.
        buf[base] = buf[base] & 0xF0
        if patch.get("led_off_blackout", True):
            buf[base] = 0x00
            for c_i in range(24):
                buf[base + 2 + c_i] = 0

    if "led_preset" in patch and isinstance(patch["led_preset"], dict):
        lp = patch["led_preset"]
        p_idx = max(0, min(10, int(lp.get("preset_index", buf[0x4D]))))
        base = 0x4E + p_idx * 26
        lo = int(lp.get("param_lo", buf[base] & 0x0F)) & 0x0F
        hi = int(lp.get("param_hi", (buf[base] >> 4) & 0x0F)) & 0x0F
        buf[base] = (hi << 4) | lo
        direction = 1 if lp.get("direction", 0) else 0
        if direction:
            buf[base + 1] |= 0x80
        else:
            buf[base + 1] &= 0x7F
        colors = lp.get("colors", [])
        for c_i in range(min(8, len(colors))):
            c_hex = colors[c_i]
            if isinstance(c_hex, str) and len(c_hex) == 7 and c_hex.startswith("#"):
                off = base + 2 + c_i * 3
                buf[off] = int(c_hex[1:3], 16)
                buf[off + 1] = int(c_hex[3:5], 16)
                buf[off + 2] = int(c_hex[5:7], 16)

    # Optional explicit single-byte probe for controlled black-box discovery.
    if "raw_byte_patch" in patch and isinstance(patch["raw_byte_patch"], dict):
        for k_str, v_int in patch["raw_byte_patch"].items():
            off = int(k_str, 0) if isinstance(k_str, str) else int(k_str)
            if not (0 <= off < B_GENERAL_LEN):
                raise ValueError(f"Byte offset out of range: {off}")
            buf[off] = int(v_int) & 0xFF

    return bytes(buf)


def decode_key_entry(b0: int, b1: int, b2: int, b3: int) -> dict[str, Any]:
    """Decode one 4-byte hardware key matrix slot to human-readable dict."""
    raw_hex = f"{b0:02x} {b1:02x} {b2:02x} {b3:02x}"
    if (b0, b1, b2, b3) == (0, 0, 0, 0) or b0 == 0x08:
        return {"kind": "disabled", "label": "禁用", "raw": [b0, b1, b2, b3], "raw_hex": raw_hex}
    if b0 == 0x01:
        label = MOUSE_FUNC_NAMES.get(b1, f"鼠标功能 #{b1}")
        return {
            "kind": "mouse",
            "code": b1,
            "arg": b2,
            "label": label,
            "raw": [b0, b1, b2, b3],
            "raw_hex": raw_hex,
        }
    if b0 == 0x00:
        return {
            "kind": "keyboard",
            "hid_usage": b1,
            "mod_mask": b2,
            "label": f"键盘 HID=0x{b1:02x} Mod=0x{b2:02x}",
            "raw": [b0, b1, b2, b3],
            "raw_hex": raw_hex,
        }
    if b0 == 0x02:
        usage = b1 | (b2 << 8)
        label = CONSUMER_USAGES.get(usage, f"多媒体 Usage=0x{usage:04x}")
        return {
            "kind": "media",
            "usage": usage,
            "label": label,
            "raw": [b0, b1, b2, b3],
            "raw_hex": raw_hex,
        }
    if b0 == 0x03:
        return {
            "kind": "fire",
            "btn_mask": b1,
            "count_param": b2,
            "delay_param": b3,
            "label": f"硬件连发 (mask={b1}, p2={b2}, p3={b3})",
            "raw": [b0, b1, b2, b3],
            "raw_hex": raw_hex,
        }
    if b0 == 0x05 and b1 == 0x05:
        return {
            "kind": "macro",
            "macro_id": b3,
            "label": f"板载宏 #{b3}",
            "raw": [b0, b1, b2, b3],
            "raw_hex": raw_hex,
        }
    if b0 == 0x05:
        return {
            "kind": "special",
            "code": b1,
            "label": f"特殊功能 #0x{b1:02x}",
            "raw": [b0, b1, b2, b3],
            "raw_hex": raw_hex,
        }
    return {"kind": "unknown", "label": f"未知 [{raw_hex}]", "raw": [b0, b1, b2, b3], "raw_hex": raw_hex}


def decode_key_matrix(raw: bytes) -> list[dict[str, Any]]:
    """Decode all 20 4-byte key slots from an 80-byte keymap buffer."""
    if len(raw) != KEY_MATRIX_LEN:
        raise ValueError(f"Key matrix must be {KEY_MATRIX_LEN} bytes, got {len(raw)}")
    slot_names = {
        0: "物理槽位 0 (左键)",
        1: "物理槽位 1 (右键)",
        2: "物理槽位 2 (中键)",
        3: "物理槽位 3 (侧键/滚轮)",
        4: "物理槽位 4 (侧键/滚轮)",
        5: "物理槽位 5 (底部DPI键)",
        6: "扩展槽位 6",
        7: "扩展槽位 7",
    }
    slots = []
    for i in range(KEY_SLOT_COUNT):
        off = i * 4
        entry = decode_key_entry(raw[off], raw[off + 1], raw[off + 2], raw[off + 3])
        entry["slot"] = i
        entry["slot_name"] = slot_names.get(i, f"扩展槽位 {i}")
        slots.append(entry)
    return slots


def encode_key_entry(spec: dict[str, Any]) -> tuple[int, int, int, int]:
    """Encode a structured key assignment spec into 4 firmware bytes."""
    kind = spec["kind"]
    if kind == "disabled":
        return (0x08, 0x00, 0x00, 0x00)
    if kind == "mouse":
        code = int(spec["code"]) & 0xFF
        arg = int(spec.get("arg", 0)) & 0xFF
        if code in (1, 2, 3, 4, 5):
            return (0x01, code, 0x01, 0x00)
        if code in (6, 7):
            b2 = int(spec.get("arg", 0xFF)) & 0xFF
            b3 = int(spec.get("arg2", 0x32)) & 0xFF
            return (0x01, code, b2, b3)
        if code in (8, 9):
            return (0x01, code, 0x00, 0x00)
        raise ValueError(f"Unsupported mouse function code: {code}")
    if kind == "keyboard":
        return (0x00, int(spec["hid_usage"]) & 0xFF, int(spec.get("mod_mask", 0)) & 0xFF, 0x00)
    if kind == "media":
        usage = int(spec["usage"]) & 0xFFFF
        return (0x02, usage & 0xFF, (usage >> 8) & 0xFF, 0x00)
    if kind == "fire":
        mask = int(spec.get("btn_mask", 1)) & 0xFF
        c_p = int(spec.get("count_param", 3)) & 0xFF
        d_p = int(spec.get("delay_param", 20)) & 0xFF
        return (0x03, mask, c_p, d_p)
    if kind == "macro":
        mid = int(spec.get("macro_id", 0)) & 0xFF
        return (0x05, 0x05, 0x00, mid)
    if kind == "special":
        code = int(spec.get("code", 1)) & 0xFF
        return (0x05, code, 0x00, 0x00)
    if kind == "raw":
        arr = spec["raw"]
        return (int(arr[0]) & 0xFF, int(arr[1]) & 0xFF, int(arr[2]) & 0xFF, int(arr[3]) & 0xFF)
    raise ValueError(f"Unsupported key kind: {kind}")


def patch_key_matrix(raw: bytes, updates: list[dict[str, Any]], allow_unsafe_left_click: bool = False) -> bytes:
    """Apply key updates to an 80-byte key matrix with built-in left-click lockout prevention."""
    if len(raw) != KEY_MATRIX_LEN:
        raise ValueError(f"Expected {KEY_MATRIX_LEN} bytes, got {len(raw)}")
    buf = bytearray(raw)
    for item in updates:
        slot = int(item["slot"])
        if not (0 <= slot < KEY_SLOT_COUNT):
            raise ValueError(f"Key slot out of range: {slot}")
        b0, b1, b2, b3 = encode_key_entry(item)
        buf[slot * 4 : slot * 4 + 4] = bytes((b0, b1, b2, b3))

    if not allow_unsafe_left_click:
        has_left_click = any(
            buf[i * 4] == 0x01 and buf[i * 4 + 1] == 0x01 for i in range(KEY_SLOT_COUNT)
        )
        if not has_left_click:
            raise ValueError("安全护栏拦截：禁止在没有替代键的情况下取消或覆盖全部『左键』映射，防止鼠标无法点击！")

    return bytes(buf)


def sanitize_for_official(raw: bytes) -> bytes:
    """Convert bGeneral back to strict LEGION EDGE.exe UI-safe bounds (<=5 DPI stages, X==Y, param0==0)."""
    dec = decode_b_general(raw)
    buf = bytearray(raw)

    dpi_count = max(1, min(5, dec["dpi_count"] or 4))
    cur_stage = max(0, min(dpi_count - 1, dec["current_dpi_stage"]))
    buf[0x03] = (((cur_stage + 1) & 0x0F) << 4) | (dpi_count & 0x0F)
    buf[0x05] = buf[0x05] & 0xF0  # reset low nibble param[0] back to 0

    for i in range(8):
        if i < dpi_count:
            x_dpi = dec["dpi_stages"][i]["x_dpi"] or 800
            xc = encode_dpi_value(x_dpi, fine_step=False)
        else:
            xc = 0
        # Mirror X to Y
        lo, hi = xc & 0xFF, (xc >> 8) & 0xFF
        buf[0x07 + i * 2] = lo
        buf[0x08 + i * 2] = hi
        buf[0x1B + i * 2] = lo
        buf[0x1C + i * 2] = hi

    return bytes(buf)


MAX_MACROS = 12
MAX_MACRO_BYTES = 0x400  # 1024 bytes per macro slot
MAX_MACRO_DELAY_MS = 0x0FFFFF  # 20-bit delay limit

MACRO_MOUSE_CODES = {
    "left": (0xF0, 0x01),
    "right": (0xF1, 0x02),
    "middle": (0xF2, 0x04),
    "back": (0xF3, 0x08),
    "forward": (0xF4, 0x10),
}

COMMON_HID_KEYS: dict[str, int] = {
    "A": 0x04, "B": 0x05, "C": 0x06, "D": 0x07, "E": 0x08, "F": 0x09, "G": 0x0A,
    "H": 0x0B, "I": 0x0C, "J": 0x0D, "K": 0x0E, "L": 0x0F, "M": 0x10, "N": 0x11,
    "O": 0x12, "P": 0x13, "Q": 0x14, "R": 0x15, "S": 0x16, "T": 0x17, "U": 0x18,
    "V": 0x19, "W": 0x1A, "X": 0x1B, "Y": 0x1C, "Z": 0x1D,
    "1": 0x1E, "2": 0x1F, "3": 0x20, "4": 0x21, "5": 0x22,
    "6": 0x23, "7": 0x24, "8": 0x25, "9": 0x26, "0": 0x27,
    "Enter": 0x28, "Esc": 0x29, "Backspace": 0x2A, "Tab": 0x2B, "Space": 0x2C,
    "F1": 0x3A, "F2": 0x3B, "F3": 0x3C, "F4": 0x3D, "F5": 0x3E, "F6": 0x3F,
    "F7": 0x40, "F8": 0x41, "F9": 0x42, "F10": 0x43, "F11": 0x44, "F12": 0x45,
    "Right": 0x4F, "Left": 0x50, "Down": 0x51, "Up": 0x52,
    "LCtrl": 0xE0, "LShift": 0xE1, "LAlt": 0xE2, "LWin": 0xE3,
    "RCtrl": 0xE4, "RShift": 0xE5, "RAlt": 0xE6, "RWin": 0xE7,
}


def compile_single_macro(steps: list[dict[str, Any]], repeat_mode: int = 1) -> bytes:
    """Compile one macro step list into exact M5 Pro firmware format (2-byte header + 4B/step).

    Matches LENOVOAPI_M5PRO_20240523.dll LNV_SetMacro byte-for-byte:
      body[0] = 0x01 (fixed header flag / mode)
      body[1] = step_count
      step[0] = ((delay >> 16) & 0x0F) | ((dev_type & 0x0F) << 4) | (0x80 if down else 0)
      step[1] = (delay >> 8) & 0xFF
      step[2] = delay & 0xFF
      step[3] = usage_or_mask
    """
    if not steps:
        raise ValueError("宏动作列表不能为空")
    step_count = len(steps)
    total_len = 2 + step_count * 4
    if total_len > MAX_MACRO_BYTES or step_count > 255:
        raise ValueError(f"单条宏超出固件上限 ({total_len}B > {MAX_MACRO_BYTES}B)")

    buf = bytearray(total_len)
    buf[0] = int(repeat_mode) & 0xFF or 0x01
    buf[1] = step_count & 0xFF

    for i, st in enumerate(steps):
        target = str(st.get("target", "keyboard"))
        action = str(st.get("action", "down")).lower()
        is_down = action in ("down", "press", "1", "true")
        delay = max(0, min(MAX_MACRO_DELAY_MS, int(st.get("delay_ms", 10))))

        if target == "mouse":
            btn_name = str(st.get("button", "left")).lower()
            if btn_name in MACRO_MOUSE_CODES:
                _, mask = MACRO_MOUSE_CODES[btn_name]
            else:
                mask = int(st.get("code", 1)) & 0xFF
            dev_type = 0x02
            usage_byte = mask
        else:
            code_raw = st.get("code", 0x04)
            if isinstance(code_raw, str):
                if code_raw in COMMON_HID_KEYS:
                    code_int = COMMON_HID_KEYS[code_raw]
                elif code_raw.startswith("0x"):
                    code_int = int(code_raw, 16)
                else:
                    code_int = COMMON_HID_KEYS.get(code_raw.upper(), int(code_raw, 0))
            else:
                code_int = int(code_raw)

            if 0xF0 <= code_int <= 0xF4:
                dev_type = 0x02
                usage_byte = 1 << (code_int - 0xF0)
            else:
                dev_type = 0x01
                usage_byte = code_int & 0xFF

        b0 = ((delay >> 16) & 0x0F) | ((dev_type & 0x0F) << 4)
        if dev_type <= 2 and is_down:
            b0 |= 0x80
        b1 = (delay >> 8) & 0xFF
        b2 = delay & 0xFF
        off = 2 + i * 4
        buf[off] = b0
        buf[off + 1] = b1
        buf[off + 2] = b2
        buf[off + 3] = usage_byte

    return bytes(buf)


def compile_macro_table(macros_by_id: dict[int, list[dict[str, Any]]]) -> bytes:
    """Pack up to 12 macros into the exact cmd 0x03 table format built at DLL 0x100045b0.

    Layout:
      Directory entries 0..max_id (each 4 bytes: uint16 offset, uint16 len)
      Followed by concatenated macro bodies (empty slots get 4-byte placeholder + len=4).
    """
    valid_ids = [int(k) for k, v in macros_by_id.items() if v]
    if not valid_ids:
        raise ValueError("至少需要一条非空宏才能生成宏表")
    max_id = max(valid_ids)
    if not (0 <= max_id < MAX_MACROS):
        raise ValueError(f"宏编号必须位于 0..{MAX_MACROS - 1}")

    hdr_len = 4 * (max_id + 1)
    directory = bytearray(hdr_len)
    bodies = bytearray()
    cur_offset = hdr_len

    for idx in range(max_id + 1):
        steps = macros_by_id.get(idx) or macros_by_id.get(str(idx))  # type: ignore[arg-type]
        if steps:
            body = compile_single_macro(steps)
            blen = len(body)
        else:
            # Matches 0x3a6e..0x3aa0: dummy 4-byte slot with len=4
            body = hdr_len.to_bytes(4, "little")
            blen = 4

        directory[idx * 4 + 0] = cur_offset & 0xFF
        directory[idx * 4 + 1] = (cur_offset >> 8) & 0xFF
        directory[idx * 4 + 2] = blen & 0xFF
        directory[idx * 4 + 3] = (blen >> 8) & 0xFF
        bodies.extend(body)
        cur_offset += blen

    return bytes(directory + bodies)


def diff_bytes(before: bytes, after: bytes, annotate_fn=None) -> list[dict[str, Any]]:
    """Compute exact byte-level diff between two snapshots."""
    n = min(len(before), len(after))
    diffs = []
    for off in range(n):
        if before[off] != after[off]:
            item: dict[str, Any] = {
                "offset": off,
                "offset_hex": f"0x{off:03x}",
                "before": before[off],
                "before_hex": f"0x{before[off]:02x}",
                "after": after[off],
                "after_hex": f"0x{after[off]:02x}",
                "xor_hex": f"0x{before[off] ^ after[off]:02x}",
            }
            if annotate_fn is not None:
                info = annotate_fn(off)
                item["category"] = info["category"]
                item["desc"] = info["desc"]
            diffs.append(item)
    return diffs
