<a id="top"></a>

<div align="center">

# Legion M5 Pro Open Control

**Pure User-Mode HID Control Hub & Win32 System Tray for Lenovo Legion M5 Pro**

*Zero kernel drivers · Zero official client modification · Instant official rollback · Local `127.0.0.1` Web UI*

<p>
  <img src="https://img.shields.io/badge/Version-v0.4.1-EF4444?style=for-the-badge" alt="Version v0.4.1" />
  <img src="https://img.shields.io/badge/OS-Windows%2010%20%2F%2011-0078D6?style=for-the-badge&logo=windows" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/Python-3.10%2B%20Stdlib-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Transport-USB%20Wired%20%26%202.4G%20HID-10B981?style=for-the-badge" alt="Dual-Mode Win32 HID" />
  <img src="https://img.shields.io/badge/Dependencies-Zero%20pip%20Packages-8B5CF6?style=for-the-badge" alt="Zero Dependencies" />
</p>

<p>
  <strong>Select Language / 选择语言：</strong>
  <a href="#english"><strong>🇬🇧 English</strong></a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="#简体中文"><strong>🇨🇳 简体中文</strong></a>
</p>

</div>

---

```mermaid
flowchart LR
  UI["Web Control Hub (127.0.0.1:18750 · Dark/Light · EN/ZH)"] <--> SRV["Python HTTP & State Server (server.py)"]
  TRAY["Win32 Tray & Foreground Auto-Switch (autoswitch.py)"] <--> SRV
  SRV <--> CODEC["400B/80B/Macro Protocol Codec (m5pro_codec.py)"]
  CODEC <--> HID["Pure User-Mode Win32 HID (m5pro_hid.py)"]
  HID <-->|"Report 0x09 (520B Feature / 8B Input)"| HW["Legion M5 Pro (Wired 0x618A / 2.4G 0x618B)"]
```

---

## English

> **Switch Language:** **English** | [简体中文](#简体中文)

### Overview

**Legion M5 Pro Open Control** is a lightweight, zero-dependency, open-source control workbench for the **Lenovo Legion M5 Pro** wireless gaming mouse (`VID_17EF`, Wired `PID_618A` / 2.4G Receiver `PID_618B`).

Built strictly on standard Win32 user-mode HID calls (`HidD_SetFeature` / `HidD_GetFeature` and `FILE_FLAG_OVERLAPPED` interrupt `ReadFile`), it never modifies official binaries, injects kernel drivers, or alters vendor software files—while keeping automatic pre-write snapshots and 1-click official rollback.

### System Requirements & Prerequisites

| Item | Requirement / Condition | Notes |
| :--- | :--- | :--- |
| **Operating System** | **Windows 10 / Windows 11** (`x64` / `x86`) | Relies on native Win32 DLLs (`hid.dll`, `setupapi.dll`, `user32.dll`, `shell32.dll`, `winreg`). Linux/macOS are not supported. |
| **Python Runtime** | **Python 3.10+** (tested on **Python 3.11.4**) | Uses **stdlib only** (zero external `pip` packages; see [`requirements.txt`](./requirements.txt)). |
| **PATH Setup** | `python.exe` & `pythonw.exe` in Windows `PATH` | Required for double-clicking `start.bat` directly. |
| **Web Browser** | Modern Chromium / Firefox / Edge | Renders the local `http://127.0.0.1:18750/` Web Hub (no Internet connection needed). |
| **Hardware Device** | **Lenovo Legion M5 Pro** (`PID_618A` / `PID_618B`) | Works in **Offline Demo Mode** without a mouse attached for safe UI/protocol testing. |
| **Official Driver** | Exit `LEGION EDGE.exe` before R/W | Built-in safety interlock blocks hardware writes if `LEGION EDGE.exe` is active to prevent HID contention. |
| **Desktop & Port** | Active Windows Explorer session & port `18750` | Explorer taskbar (`Shell_TrayWnd`) enables the Win32 tray icon; default local port `127.0.0.1:18750` is configurable via `--port`. |

### What It Unlocks Beyond Official Software

| Capability | Official `LEGION EDGE.exe` | Legion M5 Pro Open Control |
| :--- | :--- | :--- |
| **Dual-Mode Transport (`0x618A` / `0x618B`)** | Priority hardcoded | Full **USB Wired (`PID_618A`) & 2.4G Wireless (`PID_618B`)** hot-plug switching + topbar mode lock (`Auto` / `Wired` / `2.4G`), wired USB-powered status & fast `online=1` path |
| **Active DPI Stages** | Capped at `1..5` stages | Full **`1..10`** EEPROM stages (`bGeneral[0x03]`) |
| **X / Y Axis DPI** | Coupled (`X = Y`) | **Independent X & Y DPI** (`50..26,000`) |
| **High-DPI Stepping** | Forced `200` DPI step above `10,000` | Fine **`50` DPI stepping** across `50..26,000` |
| **Key Matrix (`80B / 20 Slots`)** | Limited preset slots | Full 20-slot editor, interactive SVG mouse hover map, Left-Click anti-lockout guard, Wheel Tilt (`01 08`/`01 09`), Rapid-Fire (`03`), Multimedia (`02`), Keyboard (`00`) |
| **Onboard Macros (`cmd 0x03`)** | Official UI presets | Full 4B/step compiler for **12 onboard macro slots** (`<= 1024B` each) |
| **RGB Lighting (`0x4D..0x16B`)** | Basic preset tuning | All **11 presets**, **1-click LED Off & LED On recovery**, and **Active DPI Lock Guard** (prevents stale `bGeneral[0x03]` overwrite) |
| **Physical DPI Sync** | — | Auto-started `FILE_FLAG_OVERLAPPED` interrupt listener tracks `Report 0x09` physical DPI button & battery events live |
| **App Auto-Switch & Profiles** | — | Named profile library (`profiles/*.json`) + Win32 foreground `.exe` switcher |
| **Safety & Rollback** | — | Auto-snapshot before every write (`backups/`), golden backup, snapshot delete, byte-level Diff analyzer, 1-click **Official Compatibility Sanitizer** |
| **Interface & Footprint** | Heavy desktop client | Local `127.0.0.1` Web Hub (`Dark / Light`, `EN / 中文`) + custom-drawn Win32 System Tray (`--replace` single-instance) |

### Quick Start

1. **Optional Check**: Verify dependencies cleanly (`pip` installs 0 third-party packages):
   ```powershell
   pip install -r requirements.txt
   ```
2. **Exit Official Software**: Ensure `LEGION EDGE.exe` is completely closed before reading/writing hardware. (If testing in 2.4G wireless mode, move/click the mouse to wake it from sleep.)
3. **Launch** (single portable `start.bat` using relative `%~dp0` paths—zero hardcoded directories, no `.vbs` / `.lnk` / PowerShell scripts):
   - Double-click **`start.bat`**: Launches the system tray + opens `http://127.0.0.1:18750/` with no lingering console window.
   - `start.bat tray`: Tray icon only (no browser popup).
   - `start.bat console`: Keeps the console window open with logs and `LEGION EDGE.exe` check.
   - Or run directly in terminal:
     ```bat
     python server.py --host 127.0.0.1 --port 18750 --tray --replace
     ```
   - *(Optional)* Need a desktop shortcut? Right-click `start.bat` → **Send to → Desktop (create shortcut)** locally (`.lnk` files are ignored by `.gitignore` so personal paths are never committed). In Tab **6** (`Profiles · Auto-Switch · Startup`), you can also toggle Windows login auto-start (`HKCU\...\Run`).
4. **First Recommended Step**: Click **Save Golden Backup** in the top bar before changing mouse settings.

### Hardware, Web Tabs & Protocol Summary

- **USB / Bridge**: SINO WEALTH bridge (`VID 0x17EF`), Wired `PID 0x618A` (USB bus-powered direct HID, verified on `FW 0x0111`) / 2.4G `PID 0x618B`, Vendor `UsagePage 0xFF02` (`Usage 0x02`), PAW3395 sensor, nRF52850 SoC.
- **Connection Selector & Hot-Plug**: Header selector supports **Auto (Wired First)**, **Wired USB (`0x618A`)**, and **2.4G Receiver (`0x618B`)** with live handle switching when both USB-C cable and 2.4G dongle are attached.
- **Packet Framing**: `520`-byte Feature Report (`Report ID 0x09`, `buf[1] = sum(buf[2:]) & 0xFF`).
- **Core Opcodes**:
  - `0x44` / `0x04`: Read / Write `400`-byte `bGeneral` via Read-Modify-Write (preserves header `[0x00..0x01]` and unmapped bytes)
  - `0x41` / `0x01`: Read / Write `80`-byte Key Matrix (`20` slots × `4B`)
  - `0x03`: Multi-packet `512B` onboard macro table flash
  - `0x05`: Hardware bridge probe (`6B`) · `0x07`: 2.4G wireless online status (`PID 0x618A` wired bypasses directly to `1`) · `0x09 (sub 0x01)`: 2.4G battery % (wired `PID 0x618A` reports charging state, displays live % if supported, or falls back cleanly to last observed 2.4G reading)
- **7 Web Hub Tabs**: `1. Snapshots & Probe` · `2. DPI & Performance` · `3. Key Map & Mouse View` · `4. Lighting & LED Off` · `5. Onboard Macros` · `6. Profiles · Auto-Switch · Startup` · `7. Backup & Rollback`.
- **Returning to Official Software**: Click **Restore Official Compat** (`<= 5` DPI stages, `X = Y`, `bGeneral[0x05] = 0`), verify, and exit before reopening `LEGION EDGE.exe`.

### Changelog

- **v0.4.1**: Enhanced **USB Wired (`PID_618A`) charging & auto-reconnect UX** — added distinct wired `⚡ USB Charging` status + optional `cmd 0x09`/last-2.4G battery display, same-port USB replug recovery retry, and lightweight `2.5s` Web UI hot-plug auto-polling.
- **v0.4.0**: Complete **USB Wired (`PID_618A`)** & dual-transport support (empirical wired `cmd 0x09` bypass + `USB Wired` power pill/tray status, hot-plug promotion `0x618B -> 0x618A`, topbar `Auto / Wired / 2.4G` selector via `POST /api/connection/mode`, and generalized Wired/2.4G latency benchmark).
- **v0.3.x**: Full EN/ZH UI & Win32 tray sync, RGB LED Off/On + DPI Lock Guard, 10-stage/X-Y DPI & 80B KeyMatrix SVG workbench, zero-dependency cleanup & `.gitignore` hardening.

### Repository Layout & Tests

```text
M5Pro_Open_Control/
├── server.py                  # Local 127.0.0.1 HTTP server, state lock, REST API & tray orchestration
├── m5pro_codec.py             # Binary RMW codec for 400B bGeneral, 80B KeyMatrix & cmd 0x03 macros
├── m5pro_hid.py               # Pure Win32 HID Feature transport, OVERLAPPED input listener & audit helpers
├── autoswitch.py              # Foreground .exe auto-switcher, custom HICON/.ico, Win32 tray & auto-start
├── web/                       # Zero-framework HTML/CSS/JS frontend (Dark/Light, EN/中文, interactive SVG map)
├── tests/                     # Codec, protocol, REST API & Win32 lifecycle unit test suite
├── requirements.txt           # Documents zero third-party PyPI dependencies (Python >= 3.10 stdlib only)
├── .gitignore                 # Excludes __pycache__, local snapshots/profiles/prefs, and local *.lnk files
└── start.bat                  # Single portable launcher (%~dp0): default Hub+Tray | tray | console
```

Run the test suite offline (plus real-HID enumeration smoke test when hardware is attached):

```powershell
python -m unittest discover -s tests -v
```

<p align="right"><a href="#top">Back to Top</a></p>

---

## 简体中文

> **切换语言：** [English](#english) | **简体中文**

### 项目简介

**Legion M5 Pro Open Control** 是专为 **Lenovo 拯救者 Legion M5 Pro** 无线游戏鼠标（`VID_17EF`，有线 `PID_618A` / 2.4G 接收器 `PID_618B`）打造的轻量级开源控制端与协议工作台。

项目完全基于标准 Win32 用户态 HID 接口（`HidD_SetFeature` / `HidD_GetFeature` 与 `FILE_FLAG_OVERLAPPED` 异步中断 `ReadFile`）实现——**不篡改官方客户端任何文件、不安装内核驱动**，并内置每次写入前自动备份快照与一键退回官方兼容模式的安全机制。

### 环境要求与前置条件

| 项目 | 版本 / 运行条件 | 说明 |
| :--- | :--- | :--- |
| **操作系统** | **Windows 10 / Windows 11**（`x64` / `x86`） | 依赖 Win32 系统原生动态库（`hid.dll`、`setupapi.dll`、`user32.dll`、`shell32.dll`、`winreg`），不支持 Linux / macOS。 |
| **Python 版本** | **Python 3.10+**（已在 **Python 3.11.4** 实机验证） | **零第三方 `pip` 依赖**，仅使用 Python 标准库与系统 `ctypes`（详见 [`requirements.txt`](./requirements.txt)）。 |
| **环境变量** | 需将 `python.exe` 与 `pythonw.exe` 加入 `PATH` | 双击启动脚本 `start.bat` 时需要系统能够直接解析 `python` 与 `pythonw.exe`。 |
| **浏览器** | 现代 Edge / Chrome / Firefox | 用于访问本地 `http://127.0.0.1:18750/` 控制台（纯本地运行，无需联网）。 |
| **硬件设备** | **Lenovo Legion M5 Pro**（`PID_618A` / `PID_618B`） | 未插鼠标时会自动进入 **离线演示模式（Offline Demo）**，便于预览界面与接口测试。 |
| **官方驱动互斥** | 读写硬件前必须退出 `LEGION EDGE.exe` | 内置冲突拦截保护：检测到官方客户端在运行时会自动阻止并发硬件写入。 |
| **桌面会话与端口** | 桌面 Explorer 会话及本地端口 `18750` | 挂载右下角系统托盘需在图形桌面会话下运行；默认绑定 `127.0.0.1:18750`（可通过 `--port` 修改）。 |

### 相比官方驱动的增强与解锁能力

| 功能项 | 官方 `LEGION EDGE.exe` | Legion M5 Pro Open Control |
| :--- | :--- | :--- |
| **双模连接支持 (`0x618A` / `0x618B`)** | 固定内部优先级 | 完整支持 **有线 USB (`PID_618A`) 与 2.4G 无线 (`PID_618B`)** 热插拔自动切换、顶栏模式锁定（`自动(有线优先)` / `有线 USB` / `2.4G 无线`）、有线 USB 供电状态与免等快速在线判定 |
| **DPI 总档位上限** | UI 限制 `1..5` 档 | 实机持久化 **`1..10`** 档（`bGeneral[0x03]`） |
| **X / Y 轴独立 DPI** | 强制同步（`X = Y`） | 支持 **X / Y 轴独立 DPI**（`50..26,000`） |
| **高 DPI 步进精度** | `>10,000` 强制 `200` 步进 | 全段保留 **`50` DPI 精细步进**（`50..26,000`） |
| **按键矩阵 (`80B / 20 槽位`)** | 受限映射 | 完整 20 槽位编排、SVG 鼠标交互悬浮映射图、**左键防锁死护栏**、滚轮左右摆 (`01 08`/`01 09`)、板载连发 (`03`)、多媒体 (`02`)、标准键盘 (`00`) |
| **板载宏编解码 (`cmd 0x03`)** | 预设界面 | 完整 4B/步编译器，支持 **12 组板载宏**（单条 `<= 1024B`） |
| **RGB 灯效 (`0x4D..0x16B`)** | 基础调节 | **11 套硬件预设**、**一键熄灯 / 一键恢复亮灯**、以及 **DPI 档位锁定防跳变保护**（避免 `cmd 0x04` 写灯效时覆盖物理键切换后的 DPI） |
| **物理按键与电量监听** | — | 自动开启 `FILE_FLAG_OVERLAPPED` 中断监听，实时同步 `Report 0x09` 物理 DPI 键切换与电量变化 |
| **前台自动切配置 & 配置库** | — | 本地配置方案库（`profiles/*.json`）+ 纯 Win32 前台 `.exe` 自动切换 |
| **安全护栏与回滚** | — | 每次写入前自动备份至 `backups/`、黄金基准快照、快照删除、字节级 Diff 对比、一键**切回官方兼容模式** |
| **交互前端 & 托盘** | 较重客户端 | 本地 `127.0.0.1` 网页控制台（**深/浅色主题**、**简体中文 / English 实时切换**）+ 自绘鼠标 Win32 系统托盘（支持 `--replace` 单实例接管） |

### 快速开始

1. **依赖检查（可选）**：确认无需安装第三方包（执行会正常无下载结束）：
   ```powershell
   pip install -r requirements.txt
   ```
2. **退出官方软件**：读写硬件前请完全退出 `LEGION EDGE.exe`（2.4G 无线模式下若鼠标处于休眠，请轻晃或点击左键唤醒）。
3. **启动控制端**（单个完整便携脚本 `start.bat`，采用 `%~dp0` 纯相对路径——无硬编码本地目录、无 `.vbs` / `.lnk` / PowerShell 指令，可随文件夹任意移动并安全上传 GitHub）：
   - 双击 **`start.bat`**：启动系统托盘并自动打开 `http://127.0.0.1:18750/` 控制台，无常驻黑框。
   - `start.bat tray`：仅后台启动系统托盘（不自动弹浏览器）。
   - `start.bat console`：保留控制台日志窗口并检测 `LEGION EDGE.exe` 是否运行。
   - 或在终端直接执行：
     ```bat
     python server.py --host 127.0.0.1 --port 18750 --tray --replace
     ```
   - *（可选）* 需要桌面图标的话，在本机右键 `start.bat` → **发送到 → 桌面快捷方式** 即可（`.gitignore` 已忽略 `*.lnk`，不会泄露本机路径）。第 **6** 页签「配置库 · 自切换 · 启动」仍可按需开关当前用户开机自启（`HKCU\...\Run`）。
4. **首次建议**：修改任何鼠标参数前，先点击右上角 **「创建黄金出厂快照」**。

### 硬件、控制台页签与协议摘要

- **主控与桥接**：中颖（SINO WEALTH）USB 桥接芯片（`VID 0x17EF`，有线 `PID 0x618A`（已在实机固件 `0x0111` 验证）/ 2.4G `PID 0x618B`）、厂商接口 `UsagePage 0xFF02`（`Usage 0x02`）、PAW3395 传感器、nRF52850 主控。
- **双模切换与热插拔**：顶栏下拉支持 **自动（有线优先）**、**有线 USB (`0x618A`)**、**2.4G 无线 (`0x618B`)**；同时插着接收器与数据线时可一键切换通信通道并自动重连中断监听。
- **报文封装**：`520` 字节 Feature 报告（`Report ID 0x09`，校验和 `buf[1] = sum(buf[2:]) & 0xFF`）。
- **核心指令**：
  - `0x44` / `0x04`：按 Read-Modify-Write 读写 `400B` `bGeneral` 配置区（原样保留头部 `[0x00..0x01]` 与未归类寄存器）
  - `0x41` / `0x01`：读写 `80B` 按键矩阵（`20` 槽位 × `4B`）
  - `0x03`：`512B` 分包烧录板载宏表
  - `0x05`：硬件桥接探测（`6B`） · `0x07`：2.4G 鼠标在线状态（有线 `0x618A` 直接直连判定在线=`1`） · `0x09 (sub 0x01)`：2.4G 电量百分比（有线 `0x618A` 自动显示充电中状态，支持固件回传 % 或展示上次 2.4G 电量记录）
- **7 大功能页签**：`1. 快照与黑盒探针` · `2. DPI 与性能` · `3. 按键映射 & 鼠标图` · `4. 灯效控制 & 熄灯` · `5. 板载宏编辑器` · `6. 配置库 · 自切换 · 启动` · `7. 备份与回滚中心`。
- **无缝退回官方驱动**：点击 **「切回官方兼容模式」**（恢复为 `<= 5` 档 DPI、`X = Y`、`bGeneral[0x05] = 0`）并校验通过后，退出本控制端即可原样使用 `LEGION EDGE.exe`。

### 版本更新记录

- **v0.4.1**：增强 **有线 USB (`PID_618A`) 充电显示与热插拔自动刷新**——新增明确的 `⚡ 有线充电中` 胶囊与托盘状态（兼容固件可选电量回传 / 上次 2.4G 电量参考）、同口重插自动重连重试，以及网页端 `2.5s` 后台状态轻量轮询（插拔免手动刷新）。
- **v0.4.0**：完善 **有线 USB (`PID_618A`)** 与双模连接支持——基于实机有线探测兼容 `cmd 0x09`、支持 `2.4G <-> 有线` 热插拔切换与 `POST /api/connection/mode` 模式锁定、测速工具兼容有线与无线接口。
- **v0.3.x**：全量中英文与系统托盘联动、一键熄灯/恢复亮灯及 DPI 档位锁定防跳变、10 档与 X/Y 独立 DPI、SVG 按键映射交互图与零依赖清理。

### 目录结构与测试

```text
M5Pro_Open_Control/
├── server.py                  # 本地 127.0.0.1 HTTP 服务、线程锁、REST API 与托盘联动
├── m5pro_codec.py             # 400B bGeneral、80B 按键矩阵与 cmd 0x03 板载宏二进制编解码器
├── m5pro_hid.py               # 纯 Win32 HID 通讯封装、OVERLAPPED 中断监听与快照管理
├── autoswitch.py              # 前台 .exe 自动切换、自绘鼠标图标/.ico、Win32 托盘与开机自启
├── web/                       # 无框架原生前端（深浅主题、中英双语、SVG 鼠标交互图）
├── tests/                     # 编解码、协议、REST API 与托盘生命周期单元测试
├── requirements.txt           # 声明零第三方 pip 依赖（仅 Python >= 3.10 标准库）
├── .gitignore                 # 忽略 __pycache__、本机快照/配置/语言偏好及含绝对路径的 *.lnk
└── start.bat                  # 唯一完整启动脚本（%~dp0）：双击开网页+托盘 | tray | console
```

运行完整离线单元测试（接入实机时同步执行 HID 枚举冒烟测试）：

```powershell
python -m unittest discover -s tests -v
```

<p align="right"><a href="#top">返回顶部</a></p>
