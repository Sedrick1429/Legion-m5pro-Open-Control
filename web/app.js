let appState = null;
let lastDiagnostics = null;
let annotations = [];
let consumerUsages = {};
let commonHidKeys = {};
let macroData = { macros: {} };
let currentMacroSteps = [];
let currentTheme = localStorage.getItem("m5pro_theme") || "dark";
let currentLang = localStorage.getItem("m5pro_lang") || "zh";

const $ = (id) => document.getElementById(id);

const I18N = {
  zh: {
    page_title: "Legion M5 Pro 开源控制端 · 127.0.0.1",
    brand_badge: "开源协议工作台 v0.4.1",
    brand_sub: "纯用户态 HID · 127.0.0.1 本地运行 · 不篡改官方客户端",
    conn_init: "检测设备中...",
    conn_mode_title: "选择连接模式：自动 (有线优先) / 有线 USB / 2.4G 无线",
    conn_mode_auto: "自动 (有线优先)",
    conn_mode_wired: "有线 USB (0x618A)",
    conn_mode_wireless: "2.4G 无线 (0x618B)",
    fw_init: "固件: --",
    bat_init: "电量: --",
    dpi_init: "DPI: --",
    golden_init: "黄金快照: 未检查",
    lang_toggle_title: "切换简体中文 / English",
    btn_refresh: "刷新状态",
    btn_golden: "创建黄金出厂快照",
    btn_sanitize_top: "切回官方兼容模式",
    tab_1: "1. 快照与黑盒探针",
    tab_2: "2. DPI 与性能 (突破限制)",
    tab_3: "3. 按键映射 & 鼠标图",
    tab_4: "4. 灯效控制 & 熄灯",
    tab_5: "5. 板载宏编辑器 (cmd 0x03)",
    tab_6: "6. 配置库 · 自切换 · 启动",
    tab_7: "7. 备份与回滚中心",
    probe_snap_title: "抓包快照保存与硬件探测",
    probe_snap_hint: "建议操作：先点击右上角「创建黄金出厂快照」，随后在官方驱动里每次只改一个选项，切回这里按不同备注保存快照做对比。",
    snap_label_ph: "备注标签，例如：官方改LOD=2mm后",
    btn_save_snap: "保存当前快照 (400B+80B)",
    probe_orphan_title: "孤儿指令探测 & 读写延时调优",
    probe_orphan_hint: "实测 `read_wait_ms=2~5ms` 可将有线/2.4G 读取提速至 ~13~20ms/次，写入则保持 ≥25ms 安全落盘。",
    btn_probe_05: "探测 cmd 0x05",
    btn_probe_opcodes: "核心只读指令扫描",
    btn_probe_opcodes_title: "探测 0x41..0x44 + 0x05/0x07/0x09 (~6秒)",
    btn_probe_opcodes_full: "全段 0x40..0x4F",
    btn_probe_opcodes_full_title: "全扫 0x40..0x4F，无响应指令等待USB超时约需40秒",
    btn_bench_24g: "有线 / 2.4G 测速调优",
    lbl_read_wait: "读取等待 (ms):",
    lbl_write_wait: "写入等待 (ms):",
    btn_apply_timing: "应用双延时",
    probe_05_init: "cmd 0x05: 未探测",
    listener_title: "8 字节中断输入监听 (ReadFile)",
    btn_listener_poll: "刷新日志",
    listener_start: "开启监听",
    listener_hint: "开启后可抓按物理 DPI 键、电量变化或无线唤醒时鼠标主动发出的 8 字节 Report 0x09 通知。",
    listener_empty: "尚未开启监听或暂无报文...",
    diff_title: "快照字节差分对比器 (Diff)",
    diff_hint: "选择任意两次本地快照，精确锁定改动影响的 `bGeneral` 和 `KeyMatrix` 偏移字节。",
    btn_run_diff: "对比差异",
    diag_title: "硬件全景诊断 · 隐藏 HID 集合 & 固件实测边界报告",
    diag_hint: "整合实机探测结果：中颖 (SINO WEALTH) USB 桥接接口 (含 0xFF00/0xFF01)、官方文件/DLL 缺陷审计、及 400B EEPROM 实测持久化边界。",
    btn_diag_refresh: "刷新全量硬件 & 官方文件诊断",
    diag_log_init: "点击「有线 / 2.4G 测速调优」或「扫描 0x40..0x4F」查看实时硬件探测报告...",
    hex_title: "bGeneral 400 字节 (0x000..0x18F) 实时结构图谱",
    hex_hint: "悬停任意字节查看寄存器含义与当前值。实机已证实 `[0x04C]` 含出厂值 `0x5b`，且尾部 `[0x16C..0x18F]` (36B) 可稳定持久化读写。",
    leg_known: "已明确功能",
    leg_partial: "低4位已知 / 高4位保留",
    leg_exp: "0x05 官方写死屏蔽位",
    leg_unknown: "未知盲区",
    hex_tip_init: "鼠标悬停下方字节即可查看偏移解释",
    dpi_perf_title: "基础性能与传感参数",
    compat_init: "兼容状态检测中...",
    btn_apply_perf: "写入性能与 DPI 配置 (自动先备份)",
    lbl_polling: "USB 回报率 (bGeneral[0x02] 低4位)",
    perf_polling_title: "鼠标每秒向电脑上报次数，1000Hz 延迟最低 (1ms)",
    lbl_lod: "静默高度 LOD (bGeneral[0x04] 低4位)",
    perf_lod_title: "PAW3395 抬起响应高度：1mm / 2mm",
    opt_lod_0: "0 (保持/默认)",
    opt_lod_3: "3 (探测值 3)",
    lbl_dpi_count: "启用 DPI 总档数 (官方 5 / DLL 8 / EEPROM 10 档)",
    lbl_dpi_cur: "当前激活档位 (0起):",
    chk_xy_split: "解锁 X / Y 轴独立 DPI（取消勾则 Y 自动同步 X 以兼容官方）",
    chk_fine_step: "万点以上保留 50 DPI 精细步进（官方 >10000 强制 200 步进）",
    th_dpi_stage: "档位",
    th_dpi_x: "X 轴 DPI (50–26000)",
    th_dpi_y: "Y 轴 DPI (50–26000)",
    th_dpi_color: "指示灯色",
    th_dpi_code: "底层 16-bit 编码 (X / Y)",
    keys_title: "按键矩阵 (80 字节 = 20 槽位) & 鼠标交互悬浮提醒",
    keys_hint: "将鼠标悬停在左侧 M5 Pro 示意图各按键或灯带上，即可查看当前功能与悬浮提示；已开启左键防锁死护栏。",
    chk_show_all: "显示全部 20 槽位",
    btn_apply_keys: "写入按键配置 (自动先备份)",
    mouse_map_title: "M5 Pro 交互示意图 (悬停查看)",
    mouse_map_sub: "悬停任意区域看悬浮提醒，点击高亮对应行",
    th_slot: "槽位",
    th_hw_code: "当前硬件编码",
    th_target_type: "目标类型",
    th_param1: "动作 / 参数 1",
    th_param2: "附加参数 2 / 延迟参数 3",
    led_title: "11 套灯效预设与关闭灯效 (bGeneral[0x4D..0x16B])",
    led_hint: "支持 11 套预设（每套 26 字节，8 个色槽）以及一键「开启/关闭灯效」(自动保留快照可随时恢复)。",
    led_state_init: "灯效状态: --",
    btn_led_on: "一键开启灯效 (恢复亮灯)",
    btn_led_off: "一键关闭灯效 (熄灯)",
    btn_apply_led: "写入灯效配置 (自动先备份)",
    led_active_lbl: "当前激活灯效 (bGeneral[0x4D])",
    opt_led_off: "关闭灯效 (亮度0 + 全黑熄灯)",
    opt_led_0: "模式 0 (流光 / 出厂默认)",
    opt_led_1: "模式 1 (单色常亮)",
    opt_led_2: "模式 2 (七色呼吸)",
    opt_led_3: "模式 3 (霓虹)",
    opt_led_4: "模式 4 (混彩常亮)",
    opt_led_5: "模式 5 (按键反应)",
    opt_led_6: "模式 6 (扩展预设 6)",
    opt_led_7: "模式 7 (扩展预设 7)",
    opt_led_8: "模式 8 (扩展预设 8)",
    opt_led_9: "模式 9 (扩展预设 9)",
    opt_led_10: "模式 10 (扩展预设 10)",
    led_edit_slot_lbl: "正在编辑的预设槽位",
    opt_preset_0: "预设槽位 0",
    opt_preset_1: "预设槽位 1",
    opt_preset_2: "预设槽位 2",
    opt_preset_3: "预设槽位 3",
    opt_preset_4: "预设槽位 4",
    opt_preset_5: "预设槽位 5",
    opt_preset_6: "预设槽位 6",
    opt_preset_7: "预设槽位 7",
    opt_preset_8: "预设槽位 8",
    opt_preset_9: "预设槽位 9",
    opt_preset_10: "预设槽位 10",
    led_param_lbl: "参数 (亮度 0=熄灯..4 / 速度 0..4 / 方向)",
    led_param_lo_title: "亮度 / param_lo (0=关闭, 1..4=亮度)",
    led_param_hi_title: "速度 / param_hi (0..4=速度)",
    opt_dir_0: "方向 0",
    opt_dir_1: "方向 1 (0x80)",
    led_colors_title: "8 组颜色槽位",
    led_dpi_guard_lbl: "写入灯效时锁定 DPI 档位（防止物理键切换后被旧值覆盖）:",
    macro_editor_title: "板载宏编辑槽位 (0..11, 单条 ≤ 1024B)",
    macro_editor_hint: "编译为与官方一致的 4B/步固件序列，通过 cmd 0x03 打包写入鼠标板载存储，之后可在第 3 页绑定到任意按键。",
    btn_macro_upload: "烧录全部宏表至鼠标 (cmd 0x03)",
    macro_slot_lbl: "宏槽位 (macro_id: 0..11)",
    opt_macro_0: "宏 #0",
    opt_macro_1: "宏 #1",
    opt_macro_2: "宏 #2",
    opt_macro_3: "宏 #3",
    opt_macro_4: "宏 #4",
    opt_macro_5: "宏 #5",
    opt_macro_6: "宏 #6",
    opt_macro_7: "宏 #7",
    opt_macro_8: "宏 #8",
    opt_macro_9: "宏 #9",
    opt_macro_10: "宏 #10",
    opt_macro_11: "宏 #11",
    macro_name_lbl: "宏名称",
    macro_name_ph: "例如：一键复制 / 急停宏",
    macro_tpl_lbl: "快捷模板填充",
    btn_macro_tpl_dblclick: "左键双击",
    opt_target_kb: "键盘按键",
    opt_target_mouse: "鼠标按键",
    opt_act_down: "按下 (Down)",
    opt_act_up: "弹起 (Up)",
    opt_act_click: "完整一次 (按下+延迟+弹起)",
    macro_delay_title: "延迟(ms)",
    btn_macro_add_step: "+ 追加动作",
    th_m_idx: "#",
    th_m_dev: "设备",
    th_m_key: "键/按钮",
    th_m_act: "动作",
    th_m_delay: "延迟(ms)",
    th_m_op: "操作",
    btn_macro_save: "保存此槽位",
    btn_macro_delete: "清空此槽位",
    macro_lib_title: "已保存的板载宏库 (macros.json)",
    macro_lib_hint: "点击任意已保存的宏可载入左侧编辑；修改后记得点击「烧录全部宏表至鼠标 (cmd 0x03)」。",
    th_ml_id: "ID",
    th_ml_name: "名称",
    th_ml_len: "步数 / 字节",
    th_ml_time: "更新时间",
    th_ml_op: "操作",
    prof_lib_title: "命名配置文件库 (profiles/*.json)",
    prof_lib_hint: "将当前鼠标完整参数 + 按键矩阵保存为独立方案，随时一键切换或导入导出。",
    prof_id_ph: "英文ID 如 fps_cs2",
    prof_name_ph: "方案名称 如 CS2竞技",
    btn_prof_save: "存当前状态为此方案",
    btn_prof_import: "导入 JSON 方案",
    th_prof_name: "名称 (ID)",
    th_prof_sum: "摘要",
    th_prof_op: "操作",
    as_title: "前台游戏 / 软件自动切配置 (Auto-Switch)",
    as_hint: "后台纯 Win32 检测前台窗口 .exe，命中规则时毫秒级自动切配置，切回桌面恢复默认。",
    chk_as_enable: "启用后台自动切换",
    as_default_lbl: "未匹配时的默认回落方案",
    opt_no_fallback: "(不自动切换回落)",
    as_pick_lbl: "实时前台进程捕捉 (点击可填入规则)",
    btn_as_pick: "填入",
    as_rule_exe_ph: "进程名 如 cs2.exe",
    btn_as_add: "+ 添加规则",
    btn_as_save: "保存并应用自动切换配置",
    th_as_en: "启用",
    th_as_exe: "目标进程 (.exe)",
    th_as_prof: "触发切换方案",
    th_as_op: "操作",
    as_history_init: "暂无自动切换记录...",
    startup_title: "🚀 启动方式、快捷方式、Windows 托盘与开机自启",
    startup_hint: "在系统桌面直接启动时，程序会自动在右下角绘制自定义 M5 Pro 托盘图标并支持鼠标悬浮显示电量与 DPI。支持 --replace 自动接管旧进程，不会端口冲突。",
    startup_tray_init: "托盘环境检测中...",
    startup_reg_lbl: "开机自启（写入当前用户 HKCU\\...\\Run，无黑框托盘驻留）",
    chk_win_startup: "随 Windows 开机自动启动开源控制端",
    btn_startup_save: "保存开机自启设置",
    btn_desktop_lnk: "📌 一键生成 Windows 桌面快捷方式 (.lnk)",
    startup_warn: "提示：若启用了本开源端开机自启，请关闭官方 LEGION EDGE 的开机自启，避免双驱动同时争抢鼠标 HID。",
    startup_manual_lbl: "双击快捷打开方式说明",
    startup_m1_lbl: "双击即用快捷方式（无黑框 + 挂托盘 + 自动开 Hub）：",
    startup_m1_desc: "新文件夹内",
    startup_m2_lbl: "纯后台无黑框 + 仅驻留托盘：",
    startup_m2_desc: "双击",
    startup_m3_lbl: "带控制台日志窗口启动：",
    startup_m3_desc: "双击",
    startup_info_init: "加载启动器路径信息中...",
    rb_title: "官方驱动无缝回滚与安全撤离",
    rb_hint_pre: "每次写入前系统都会在",
    rb_hint_mid: "下自动留存备份。若准备重新打开官方",
    rb_hint_post: "，建议先执行下面一步后再退出本程序：",
    btn_sanitize_full: "一键转为官方兼容配置（≤5 档 DPI、X=Y、param0=0）",
    rb_note: "转换并校验成功后，关闭本服务即可原封不动使用官方客户端。",
    rb_list_title: "本地快照列表 (黄金快照 + 自动撤销快照，支持删除)",
    th_snap_id: "快照 ID",
    th_snap_lbl: "标签",
    th_snap_time: "时间",
    th_snap_dev: "连接接口 / 电量",
    th_snap_act: "操作",
  },
  en: {
    page_title: "Legion M5 Pro Open Control · 127.0.0.1",
    brand_badge: "Open HID Workbench v0.4.1",
    brand_sub: "Pure User-Mode HID · Local 127.0.0.1 · Official Files Untouched",
    conn_init: "Detecting device...",
    conn_mode_title: "Select connection mode: Auto (Wired Priority) / USB Wired / 2.4G Receiver",
    conn_mode_auto: "Auto (Wired First)",
    conn_mode_wired: "Wired USB (0x618A)",
    conn_mode_wireless: "2.4G Receiver (0x618B)",
    fw_init: "FW: --",
    bat_init: "Bat: --",
    dpi_init: "DPI: --",
    golden_init: "Golden Backup: Checking...",
    lang_toggle_title: "Switch Simplified Chinese / English",
    btn_refresh: "Refresh",
    btn_golden: "Save Golden Backup",
    btn_sanitize_top: "Restore Official Compat",
    tab_1: "1. Snapshots & Probe",
    tab_2: "2. DPI & Performance",
    tab_3: "3. Key Map & Mouse View",
    tab_4: "4. Lighting & LED Off",
    tab_5: "5. Onboard Macros",
    tab_6: "6. Profiles · Auto-Switch · Startup",
    tab_7: "7. Backup & Rollback",
    probe_snap_title: "Snapshot Capture & Hardware Probing",
    probe_snap_hint: "Tip: Create a Golden Backup first, then save labeled snapshots before/after changes to inspect exact byte diffs.",
    snap_label_ph: "Label note, e.g. after LOD=2mm",
    btn_save_snap: "Save Snapshot (400B+80B)",
    probe_orphan_title: "Opcode Probing & Read/Write Timing",
    probe_orphan_hint: "read_wait_ms=2~5ms boosts Wired/2.4G reads to ~13~20ms/op; keep write wait >=25ms for reliable flash commits.",
    btn_probe_05: "Probe cmd 0x05",
    btn_probe_opcodes: "Core Read Opcodes Scan",
    btn_probe_opcodes_title: "Probe 0x41..0x44 + 0x05/0x07/0x09 (~6s)",
    btn_probe_opcodes_full: "Full 0x40..0x4F",
    btn_probe_opcodes_full_title: "Scan 0x40..0x4F (~40s due to USB timeouts on silent opcodes)",
    btn_bench_24g: "USB / 2.4G Speed Benchmark",
    lbl_read_wait: "Read wait (ms):",
    lbl_write_wait: "Write wait (ms):",
    btn_apply_timing: "Apply Timings",
    probe_05_init: "cmd 0x05: not probed",
    listener_title: "8-Byte Interrupt Input Monitor (ReadFile)",
    btn_listener_poll: "Poll Logs",
    listener_start: "Start Monitor",
    listener_hint: "Captures unsolicited 8-byte Report 0x09 events on DPI button press, battery changes, or wireless wake.",
    listener_empty: "Monitor stopped or no packets captured yet...",
    diff_title: "Snapshot Byte Diff Analyzer",
    diff_hint: "Compare any two saved snapshots to inspect exact bGeneral and KeyMatrix byte changes.",
    btn_run_diff: "Compare Diff",
    diag_title: "Hardware Diagnostics · Hidden HID & Firmware Boundaries",
    diag_hint: "Live probe summary: SINO WEALTH USB bridge (0xFF00/0xFF01), official file/DLL audit, and 400B EEPROM persistence.",
    btn_diag_refresh: "Refresh Full Diagnostics",
    diag_log_init: "Click 'USB / 2.4G Speed Benchmark' or 'Core Read Opcodes Scan' to view live probe results...",
    hex_title: "bGeneral 400-Byte (0x000..0x18F) Live Map",
    hex_hint: "Hover any byte to inspect its field mapping & value. Factory [0x04C]=0x5b preserved; tail [0x16C..0x18F] (36B) persists cleanly.",
    leg_known: "Mapped Field",
    leg_partial: "Low Nibble Known / High Reserved",
    leg_exp: "0x05 Official Fixed Mask",
    leg_unknown: "Unmapped Zone",
    hex_tip_init: "Hover any byte below to inspect offset meaning",
    dpi_perf_title: "Sensor & Performance Settings",
    compat_init: "Checking official compatibility...",
    btn_apply_perf: "Apply DPI & Performance",
    lbl_polling: "USB Polling Rate (bGeneral[0x02])",
    perf_polling_title: "USB report rate per second (1000Hz = lowest 1ms latency)",
    lbl_lod: "Lift-Off Distance LOD (bGeneral[0x04])",
    perf_lod_title: "PAW3395 lift-off distance: 1mm / 2mm",
    opt_lod_0: "0 (Keep / Default)",
    opt_lod_3: "3 (Probed Value 3)",
    lbl_dpi_count: "Active DPI Stages (Official 5 / DLL 8 / FW 10)",
    lbl_dpi_cur: "Active Stage (0-idx):",
    chk_xy_split: "Unlock independent X/Y DPI (uncheck to sync Y=X)",
    chk_fine_step: "Keep 50-DPI step above 10,000 DPI",
    th_dpi_stage: "Stage",
    th_dpi_x: "X-Axis DPI (50–26000)",
    th_dpi_y: "Y-Axis DPI (50–26000)",
    th_dpi_color: "LED Indicator",
    th_dpi_code: "16-bit Code (X / Y)",
    keys_title: "Key Matrix (80B = 20 Slots) & Interactive Mouse Hover",
    keys_hint: "Hover over any button or LED strip on the M5 Pro diagram to inspect its current mapping & tips; Left-Click safety guard active.",
    chk_show_all: "Show all 20 slots",
    btn_apply_keys: "Apply Key Mapping",
    mouse_map_title: "M5 Pro Interactive Diagram (Hover)",
    mouse_map_sub: "Hover any zone for live tip, click to highlight row",
    th_slot: "Slot",
    th_hw_code: "Hardware Encoding",
    th_target_type: "Action Type",
    th_param1: "Action / Param 1",
    th_param2: "Param 2 / Delay",
    led_title: "11 LED Presets & LED Off Mode (bGeneral[0x4D..0x16B])",
    led_hint: "Supports 11 hardware presets (26B each, 8 RGB slots) plus one-click LED On / LED Off (auto-backed up before every write).",
    led_state_init: "LED State: --",
    btn_led_on: "Turn On LEDs",
    btn_led_off: "Turn Off LEDs",
    btn_apply_led: "Apply LED Config",
    led_active_lbl: "Active LED Mode (bGeneral[0x4D])",
    opt_led_off: "LED Off (Brightness 0 + Blackout)",
    opt_led_0: "Mode 0 (Stream / Default)",
    opt_led_1: "Mode 1 (Static Color)",
    opt_led_2: "Mode 2 (7-Color Breathing)",
    opt_led_3: "Mode 3 (Neon)",
    opt_led_4: "Mode 4 (Mixed Static)",
    opt_led_5: "Mode 5 (Reactive Press)",
    opt_led_6: "Mode 6 (Extended Preset 6)",
    opt_led_7: "Mode 7 (Extended Preset 7)",
    opt_led_8: "Mode 8 (Extended Preset 8)",
    opt_led_9: "Mode 9 (Extended Preset 9)",
    opt_led_10: "Mode 10 (Extended Preset 10)",
    led_edit_slot_lbl: "Editing Preset Slot",
    opt_preset_0: "Preset Slot 0",
    opt_preset_1: "Preset Slot 1",
    opt_preset_2: "Preset Slot 2",
    opt_preset_3: "Preset Slot 3",
    opt_preset_4: "Preset Slot 4",
    opt_preset_5: "Preset Slot 5",
    opt_preset_6: "Preset Slot 6",
    opt_preset_7: "Preset Slot 7",
    opt_preset_8: "Preset Slot 8",
    opt_preset_9: "Preset Slot 9",
    opt_preset_10: "Preset Slot 10",
    led_param_lbl: "Params (Brightness 0=Off..4 / Speed 0..4 / Dir)",
    led_param_lo_title: "Brightness / param_lo (0=Off, 1..4=Brightness)",
    led_param_hi_title: "Speed / param_hi (0..4=Speed)",
    opt_dir_0: "Direction 0",
    opt_dir_1: "Direction 1 (0x80)",
    led_colors_title: "8 RGB Color Slots",
    led_dpi_guard_lbl: "Lock DPI stage when writing LEDs (prevents stale EEPROM override):",
    macro_editor_title: "Onboard Macro Slot Editor (0..11, <=1024B)",
    macro_editor_hint: "Compiles into firmware 4B/step sequences written via cmd 0x03, bindable to any button in Tab 3.",
    btn_macro_upload: "Flash Macro Table (cmd 0x03)",
    macro_slot_lbl: "Macro Slot (macro_id: 0..11)",
    opt_macro_0: "Macro #0",
    opt_macro_1: "Macro #1",
    opt_macro_2: "Macro #2",
    opt_macro_3: "Macro #3",
    opt_macro_4: "Macro #4",
    opt_macro_5: "Macro #5",
    opt_macro_6: "Macro #6",
    opt_macro_7: "Macro #7",
    opt_macro_8: "Macro #8",
    opt_macro_9: "Macro #9",
    opt_macro_10: "Macro #10",
    opt_macro_11: "Macro #11",
    macro_name_lbl: "Macro Name",
    macro_name_ph: "e.g. Copy / Counter-Strafe",
    macro_tpl_lbl: "Quick Templates",
    btn_macro_tpl_dblclick: "Left Double-Click",
    opt_target_kb: "Keyboard Key",
    opt_target_mouse: "Mouse Button",
    opt_act_down: "Press (Down)",
    opt_act_up: "Release (Up)",
    opt_act_click: "Full Click (Down + Delay + Up)",
    macro_delay_title: "Delay (ms)",
    btn_macro_add_step: "+ Add Step",
    th_m_idx: "#",
    th_m_dev: "Device",
    th_m_key: "Key / Button",
    th_m_act: "Action",
    th_m_delay: "Delay (ms)",
    th_m_op: "Action",
    btn_macro_save: "Save This Slot",
    btn_macro_delete: "Clear This Slot",
    macro_lib_title: "Saved Onboard Macros (macros.json)",
    macro_lib_hint: "Click Edit to load a macro on the left; remember to click 'Flash Macro Table (cmd 0x03)' afterward.",
    th_ml_id: "ID",
    th_ml_name: "Name",
    th_ml_len: "Steps / Bytes",
    th_ml_time: "Updated At",
    th_ml_op: "Action",
    prof_lib_title: "Named Profiles Library (profiles/*.json)",
    prof_lib_hint: "Save full mouse config + keymap as named profiles for 1-click switching or JSON import/export.",
    prof_id_ph: "Profile ID e.g. fps_cs2",
    prof_name_ph: "Profile Name e.g. CS2 Comp",
    btn_prof_save: "Save Current Config as Profile",
    btn_prof_import: "Import JSON Profile",
    th_prof_name: "Name (ID)",
    th_prof_sum: "Summary",
    th_prof_op: "Actions",
    as_title: "Foreground App / Game Auto-Switch",
    as_hint: "Pure Win32 foreground .exe monitor switches mouse profiles automatically in milliseconds when rules match.",
    chk_as_enable: "Enable Auto-Switch",
    as_default_lbl: "Fallback Profile (when no rule matches)",
    opt_no_fallback: "(No auto-fallback)",
    as_pick_lbl: "Live Foreground Process Capture (click to fill)",
    btn_as_pick: "Fill",
    as_rule_exe_ph: "Process e.g. cs2.exe",
    btn_as_add: "+ Add Rule",
    btn_as_save: "Save & Apply Auto-Switch",
    th_as_en: "On",
    th_as_exe: "Target Process (.exe)",
    th_as_prof: "Target Profile",
    th_as_op: "Action",
    as_history_init: "No auto-switch events yet...",
    startup_title: "🚀 Launchers, Shortcut, Windows Tray & Auto-Start",
    startup_hint: "When started from your Windows desktop session, mounts a custom M5 Pro tray icon with hover battery/DPI status and --replace support.",
    startup_tray_init: "Checking tray session...",
    startup_reg_lbl: "Run at Windows Login (HKCU\\...\\Run, silent pythonw tray)",
    chk_win_startup: "Start M5 Pro Open Driver on Windows startup",
    btn_startup_save: "Save Startup Setting",
    btn_desktop_lnk: "📌 Create Windows Desktop Shortcut (.lnk)",
    startup_warn: "Note: Disable LEGION EDGE auto-start if enabling Open Driver auto-start to avoid HID contention.",
    startup_manual_lbl: "Quick Launch Methods",
    startup_m1_lbl: "One-Click Shortcut (no console + tray + opens Hub): ",
    startup_m1_desc: "Inside folder:",
    startup_m2_lbl: "Silent Tray Only (no browser popup): ",
    startup_m2_desc: "Double-click",
    startup_m3_lbl: "Console Log Launcher: ",
    startup_m3_desc: "Double-click",
    startup_info_init: "Loading launcher paths...",
    rb_title: "Official Compatibility & Safe Rollback",
    rb_hint_pre: "Every write saves an automatic snapshot under",
    rb_hint_mid: ". Run Sanitize below before reopening official",
    rb_hint_post: ":",
    btn_sanitize_full: "Convert to Official Compat (<=5 DPI, X=Y, param0=0)",
    rb_note: "Once converted & verified, close this driver and launch official software safely.",
    rb_list_title: "Local Snapshots (Golden + Auto-Undo, Deletable)",
    th_snap_id: "Snapshot ID",
    th_snap_lbl: "Label",
    th_snap_time: "Timestamp",
    th_snap_dev: "Interface / Battery",
    th_snap_act: "Actions",
  },
};

function tMsg(zh, en) {
  return currentLang === "en" ? en : zh;
}

const EN_FIELD_DESC = {
  0x00: "Reserved header [0..1] (live hardware reads fixed 64 17; preserved via RMW)",
  0x02: "Low nibble = polling rate (1..4 -> 125..1000Hz); High nibble = reserved (EEPROM persisted)",
  0x03: "High nibble = (active DPI stage + 1); Low nibble = enabled DPI count (Official 1..5 / DLL 1..8 / FW 1..10)",
  0x04: "Low nibble = param[1] (Official LOD 1/2, value 3 & high nibble also persist); High nibble = reserved",
  0x05: "Low nibble = param[0] (official EXE forces 0 & DLL skips zero writes; persists cleanly); High nibble = reserved",
  0x06: "Reserved byte [6] (persisted cleanly in 400B EEPROM; factory default 0x00)",
  0x07: "DPI-X lookup table (10 stages x 2B LE, (dpi/50)-1; all 10 stages & 50-DPI fine step persist)",
  0x1b: "DPI-Y lookup table (10 stages x 2B LE; X != Y independent storage persists cleanly)",
  0x2f: "DPI stage indicator RGB (10 stages x 3B; factory [0x4C]=0x5b preserved when <=8 stages)",
  0x4d: "nCurMode: Active RGB lighting preset index (0..10)",
  0x4e: "11 RGB lighting preset slots (11 x 26B = 286B: mode/brightness/speed/dir + 8 RGB slots)",
  0x16c: "Tail 36B extended EEPROM scratch region (persists cleanly; keep zeroed for official compat)",
};

function translateAnnotationDesc(a) {
  if (currentLang !== "en") return a.desc;
  return EN_FIELD_DESC[a.start] || a.desc;
}

const EN_SLOT_NAMES = {
  0: "Slot 0 (Left Click)",
  1: "Slot 1 (Right Click)",
  2: "Slot 2 (Middle Click)",
  3: "Slot 3 (Side / Tilt)",
  4: "Slot 4 (Side / Tilt)",
  5: "Slot 5 (Bottom DPI Button)",
};

function translateSlotName(slot, fallback) {
  if (currentLang !== "en") return fallback || `扩展槽位 ${slot}`;
  return EN_SLOT_NAMES[slot] || `Extended Slot ${slot}`;
}

const EN_MOUSE_FUNCS = {
  1: "Left Click",
  2: "Right Click",
  3: "Middle Click",
  4: "Back",
  5: "Forward",
  6: "Wheel Up (01 06 ff 32 · DLL UI=9)",
  7: "Wheel Down (01 07 ff 32 · DLL UI=8)",
  8: "Wheel Tilt Left (01 08 00 00 · DLL UI=6)",
  9: "Wheel Tilt Right (01 09 00 00 · DLL UI=7)",
};

const EN_CONSUMER_USAGES = {
  [0x0183]: "Media Player",
  [0x00cd]: "Play / Pause",
  [0x00b6]: "Previous Track",
  [0x00b5]: "Next Track",
  [0x00e9]: "Volume +",
  [0x00ea]: "Volume -",
  [0x00e2]: "Mute",
  [0x018a]: "Email",
  [0x0192]: "Calculator",
  [0x0194]: "This PC",
  [0x0223]: "Browser Home",
  [0x00b7]: "Stop",
};

function translateConsumerLabel(usage, fallback) {
  if (currentLang !== "en") return fallback;
  return EN_CONSUMER_USAGES[Number(usage)] || fallback;
}

function translateKeyLabel(k) {
  if (!k) return "";
  if (currentLang !== "en") return k.label;
  if (k.kind === "disabled") return "Disabled";
  if (k.kind === "mouse") return EN_MOUSE_FUNCS[Number(k.code)] || `Mouse Func #${k.code}`;
  if (k.kind === "keyboard") {
    const h = Number(k.hid_usage ?? 0).toString(16).padStart(2, "0");
    const m = Number(k.mod_mask ?? 0).toString(16).padStart(2, "0");
    return `Keyboard HID=0x${h} Mod=0x${m}`;
  }
  if (k.kind === "media") return translateConsumerLabel(k.usage, `Media Usage=0x${Number(k.usage ?? 0).toString(16).padStart(4, "0")}`);
  if (k.kind === "fire") return `Rapid-Fire (mask=${k.btn_mask}, p2=${k.count_param}, p3=${k.delay_param})`;
  if (k.kind === "macro") return `Onboard Macro #${k.macro_id}`;
  if (k.kind === "special") return `Special Func #0x${Number(k.code ?? 0).toString(16).padStart(2, "0")}`;
  return `Unknown [${k.raw_hex || ""}]`;
}

const EN_CAPABILITIES = {
  usb_bridge: {
    item: "USB Bridge & Dual-Mode Interfaces",
    status: "Live Verified",
    detail: "SINO WEALTH (Wired PID=0x618A / 2.4G PID=0x618B) + UP=0xFF00(RID=5)/0xFF01(RID=6)/0xFF02(RID=9)",
  },
  dpi_stages: {
    item: "Max DPI Stage Count",
    status: "10 Slots Persisted",
    detail: "Official EXE caps 1..5, DLL supports 1..8, 400B EEPROM persists stages 1..10 & cursor cleanly",
  },
  dpi_xy_split: {
    item: "Independent X/Y DPI",
    status: "Firmware Split Stored",
    detail: "0x07..0x1A(X) and 0x1B..0x2E(Y) write/readback independently in hardware EEPROM",
  },
  dpi_fine_50: {
    item: "50-DPI Fine Step >10k",
    status: "Firmware Supported",
    detail: "10050 (code=200) and all 50..26000 steps persist intact in 400B EEPROM",
  },
  param0_b5: {
    item: "Hidden Register bGeneral[0x05]",
    status: "Bypasses DLL Skip",
    detail: "Official EXE skips & DLL blocks clearing non-zero values; Open Driver resets/probes via RMW",
  },
  tail_scratch: {
    item: "Tail 36B Storage [0x16C..0x18F]",
    status: "Read/Write Persisted",
    detail: "Verified writable & persistent in hardware; keep zeroed for full official driver compatibility",
  },
  key_matrix_20: {
    item: "80B Key Matrix (20 Slots)",
    status: "All Slots Persisted",
    detail: "Slots 0..19 incl. hardware rapid-fire(03), chords(04), onboard macros(05 05 / 06) persist",
  },
  dll_stubs: {
    item: "Official DLL Empty Stubs",
    status: "Disassembly Proven",
    detail: "LNV_GetOnBoard / LNV_SetOnBoard / LNV_UpdateFirmware all execute xor eax,eax; ret",
  },
};

function translateCapability(c) {
  if (currentLang !== "en") return c;
  return EN_CAPABILITIES[c.id] || c;
}

function translateCompatReasons(reasons) {
  if (currentLang !== "en") return reasons;
  return (reasons || []).map((r) => {
    const m1 = r.match(/^DPI 档位数=(\d+)/);
    if (m1) return `DPI stages=${m1[1]} (official UI caps 1..5)`;
    const m2 = r.match(/^档位 (\d+) X\/Y 轴不一致 \((.+)\)$/);
    if (m2) return `Stage ${m2[1]} X/Y mismatch (${m2[2]})`;
    const m3 = r.match(/^bGeneral\[0x05\] 低4位=(\d+)/);
    if (m3) return `bGeneral[0x05] low nibble=${m3[1]} (official expects 0)`;
    return r;
  });
}

function translateHealthFinding(f) {
  if (currentLang !== "en") return f;
  if (f.target === "DefaultData/1/Mouse.json") {
    if (f.status === "ok") return { ...f, detail: "JSON parsed cleanly" };
    if (f.status === "missing") return { ...f, detail: "Official default Mouse.json not found" };
    return { ...f, detail: f.detail.replace("官方配置语法缺陷:", "Official JSON syntax bug:").replace("第 ", "line ").replace(" 行第 ", " col ").replace(" 列 ", " ").replace("— 常见于缺少逗号导致配置文件默认模板回退异常", "— missing comma breaks official default fallback") };
  }
  if (f.target === "LENOVOAPI_M5PRO_20240523.dll") {
    if (f.status === "missing") return { ...f, detail: "Official protocol DLL not found" };
    return {
      ...f,
      detail: "LNV_UpdateFirmware / LNV_GetOnBoard / LNV_SetOnBoard verified as xor eax,eax; ret empty stubs; LNV_SetParam skips zeroing 0x04/0x05 once non-zero",
    };
  }
  return f;
}

function applyTheme(theme) {
  currentTheme = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", currentTheme);
  localStorage.setItem("m5pro_theme", currentTheme);
  const btn = $("btn-theme-toggle");
  if (btn) {
    btn.textContent = currentTheme === "dark" ? tMsg("☀ 浅色", "☀ Light") : tMsg("🌙 深色", "🌙 Dark");
    btn.title = tMsg("切换深色 / 浅色外观", "Switch Dark / Light theme");
  }
}

function applyLanguage(lang, syncBackend = false) {
  currentLang = lang === "en" ? "en" : "zh";
  document.documentElement.lang = currentLang === "en" ? "en" : "zh-CN";
  localStorage.setItem("m5pro_lang", currentLang);
  if (syncBackend) {
    apiPost("/api/language", { lang: currentLang }).catch(() => {});
  }
  const dict = I18N[currentLang] || I18N.zh;
  document.title = dict.page_title || document.title;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.dataset.i18n;
    if (dict[k]) el.textContent = dict[k];
  });
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => {
    const k = el.dataset.i18nPh;
    if (dict[k]) el.placeholder = dict[k];
  });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    const k = el.dataset.i18nTitle;
    if (dict[k]) el.title = dict[k];
  });
  const langBtn = $("btn-lang-toggle");
  if (langBtn) langBtn.textContent = currentLang === "en" ? "中文" : "EN";
  applyTheme(currentTheme);
  populateMacroKeyDropdown();
  renderMacrosList();
  renderMacroSteps();
  if (appState) {
    renderStatusHeader(appState);
    renderHexGrid(appState.b_general_bytes);
    renderDpiTab(appState.decoded);
    renderKeyTab(appState.keymap);
    renderLedTab(appState.decoded);
    renderSnapshots(appState.snapshots);
    renderProfilesTab(appState.profiles || [], appState.autoswitch || {});
    renderStartupTab(appState.startup || {});
    if (lastDiagnostics) {
      renderDiagnosticsPanel(lastDiagnostics);
    } else {
      renderCapabilitiesCards(appState.capabilities || []);
    }
  }
}

function translateApiError(msg) {
  if (currentLang !== "en" || !msg) return msg;
  if (msg.includes("官方 LEGION EDGE.exe 仍在运行")) return "Safety Guard: Official LEGION EDGE.exe is still running; close it first";
  if (msg.includes("未检测到 M5 Pro 硬件接口") || msg.includes("未检测到 Legion M5 Pro 控制接口")) return "M5 Pro hardware HID interface not detected";
  if (msg.includes("已锁定「有线 USB (0x618A)」模式")) return "Locked to Wired USB (0x618A), but wired cable is not detected; plug in USB-C or switch back to Auto";
  if (msg.includes("已锁定「2.4G 无线 (0x618B)」模式")) return "Locked to 2.4G Receiver (0x618B), but 2.4G dongle is not detected; plug in dongle or switch back to Auto";
  if (msg.includes("未检测到指定的连接模式接口")) return "Selected connection interface PID not currently attached";
  if (msg.includes("Snapshot not found") || msg.includes("快照不存在")) return "Snapshot not found";
  return msg;
}

function showToast(msg, isErr = false) {
  const el = $("toast");
  el.textContent = isErr ? translateApiError(String(msg)) : msg;
  el.className = isErr ? "toast err" : "toast";
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => el.classList.add("hidden"), 3800);
}

async function apiGet(url) {
  const r = await fetch(url);
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

async function apiPost(url, payload = {}) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

function getAnnotation(offset) {
  for (const a of annotations) {
    if (offset >= a.start && offset <= a.end) {
      return { category: a.category, desc: translateAnnotationDesc(a) };
    }
  }
  return { category: "unknown", desc: tMsg("未归类偏移", "Unmapped offset") };
}

function initTabs() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      $("tab-" + btn.dataset.tab).classList.add("active");
    });
  });
}

function renderStatusHeader(st) {
  const connPill = $("conn-pill");
  const fwPill = $("fw-pill");
  const batPill = $("bat-pill");
  const dpiPill = $("dpi-pill");
  const goldenPill = $("golden-pill");
  const banner = $("alert-banner");

  const modeSelect = $("conn-mode-select");
  const avail = st.available_modes || {};
  if (modeSelect) {
    modeSelect.value = st.connection_mode_pref || "auto";
    const optWired = modeSelect.querySelector('option[value="wired"]');
    const optWireless = modeSelect.querySelector('option[value="wireless"]');
    if (optWired) {
      const baseW = (I18N[currentLang] || I18N.zh).conn_mode_wired;
      optWired.textContent = avail.wired ? `● ${baseW}` : baseW;
    }
    if (optWireless) {
      const baseWl = (I18N[currentLang] || I18N.zh).conn_mode_wireless;
      optWireless.textContent = avail.wireless ? `● ${baseWl}` : baseWl;
    }
  }

  if (st.mode === "hardware") {
    let connMode = st.device_info.connection_mode || "";
    const isWired = st.connection_type === "wired" || st.device_info?.pid_hex === "0x618a";
    if (currentLang === "en") {
      if (connMode.includes("2.4G")) connMode = "2.4G Wireless";
      else if (connMode.includes("有线") || connMode.includes("USB")) connMode = "USB Wired";
    } else if (isWired) {
      connMode = "有线连接 (USB)";
    }
    const dualTag = avail.wired && avail.wireless ? (isWired ? " [+2.4G]" : " [+USB]") : "";
    connPill.textContent = tMsg(
      `已连接 · ${connMode} (${st.device_info.pid_hex})${dualTag}`,
      `Connected · ${connMode} (${st.device_info.pid_hex})${dualTag}`
    );
    connPill.className = "pill ok";
  } else if (st.mode === "dongle_sleeping") {
    connPill.textContent = tMsg("2.4G 接收器在线 · 鼠标休眠", "2.4G Receiver Online · Mouse Sleeping");
    connPill.className = "pill warn";
  } else {
    connPill.textContent = tMsg("离线演示视图 (未接入鼠标硬件)", "Offline Demo Mode (No Mouse Attached)");
    connPill.className = "pill muted";
  }

  fwPill.textContent = st.device_info ? `${tMsg("固件", "FW")}: ${st.device_info.fw_version_hex}` : `${tMsg("固件", "FW")}: --`;
  if (st.charging) {
    if (st.battery !== null && st.battery !== undefined) {
      batPill.textContent = tMsg(`⚡ 有线充电中 · ${st.battery}%`, `⚡ USB Charging · ${st.battery}%`);
      batPill.title = tMsg("有线 USB 充电并获取到实时电量%", "Charging over USB Wired with live battery telemetry");
    } else if (st.last_wireless_battery !== null && st.last_wireless_battery !== undefined) {
      batPill.textContent = tMsg(
        `⚡ 有线充电中 (上次2.4G电量: ${st.last_wireless_battery}%)`,
        `⚡ USB Charging (Last 2.4G: ${st.last_wireless_battery}%)`
      );
      batPill.title = tMsg(
        `有线模式 (PID 0x618A) 硬件不回传实时%，此为上次 2.4G 读数 (${st.last_wireless_battery_at || "--"})`,
        `Wired PID 0x618A FW does not report live % via cmd 0x09; showing last 2.4G reading (${st.last_wireless_battery_at || "--"})`
      );
    } else {
      batPill.textContent = tMsg("⚡ 有线充电中 (固件不报%)", "⚡ USB Charging (FW N/A %)");
      batPill.title = tMsg(
        "M5 Pro 有线模式 (PID 0x618A) 通过 USB 供电充电，固件对 cmd 0x09 返回全 0 不上送实时%；需精确电量请切到 2.4G 无线模式",
        "M5 Pro Wired USB (PID 0x618A) charges over VBUS without exposing battery % on cmd 0x09 (same as official driver); switch to 2.4G to read %"
      );
    }
    batPill.className = "pill charging";
  } else if (st.battery !== null && st.battery !== undefined) {
    batPill.textContent = `${tMsg("电量", "Bat")}: ${st.battery}%`;
    batPill.title = "";
    batPill.className = st.battery <= 20 ? "pill warn" : "pill";
  } else {
    batPill.textContent = `${tMsg("电量", "Bat")}: --`;
    batPill.title = "";
    batPill.className = "pill muted";
  }
  if (dpiPill) {
    const dec = st.decoded;
    if (dec && Array.isArray(dec.dpi_stages) && dec.dpi_stages.length) {
      const idx = Math.max(0, Math.min(dec.dpi_stages.length - 1, Number(dec.current_dpi_stage ?? 0)));
      const dpiVal = dec.dpi_stages[idx]?.x_dpi ?? "--";
      dpiPill.textContent = `DPI: ${dpiVal} (${idx + 1}/${dec.dpi_count ?? "--"})`;
    } else {
      dpiPill.textContent = "DPI: --";
    }
  }

  if (st.has_golden_backup) {
    goldenPill.textContent = tMsg("黄金快照: 已保存", "Golden Backup: Saved");
    goldenPill.className = "pill ok";
  } else {
    goldenPill.textContent = tMsg("黄金快照: 尚未备份", "Golden Backup: Missing");
    goldenPill.className = "pill warn";
  }

  const msgs = [];
  if (st.official_processes && st.official_processes.length > 0) {
    msgs.push(
      tMsg(
        `检测到官方 LEGION EDGE.exe 正在运行 (PID: ${st.official_processes.map((p) => p.pid).join(",")})，请先完全退出后再做硬件写入！`,
        `Official LEGION EDGE.exe is running (PID: ${st.official_processes.map((p) => p.pid).join(",")}); exit it completely before hardware writes!`
      )
    );
  }
  if (st.read_error) {
    let rErr = translateApiError(st.read_error);
    if (currentLang === "en" && rErr.includes("2.4G 接收器在线但鼠标处于休眠")) {
      rErr = "2.4G receiver online but mouse is sleeping/off; wake the mouse and click Refresh";
    } else if (currentLang === "en" && rErr.includes("检测到官方 LEGION EDGE.exe 正在运行")) {
      rErr = "Official LEGION EDGE.exe running; HID R/W paused for safety — close official software first";
    }
    msgs.push(rErr);
  }
  if (st.connected && !st.has_golden_backup) {
    msgs.push(
      tMsg(
        "安全提示：你还未创建「出厂黄金快照」，请优先点击右上角「创建黄金出厂快照」再改动任何鼠标参数！",
        "Safety Notice: Save a Golden Backup first (top-right button) before modifying mouse settings!"
      )
    );
  }

  if (msgs.length > 0) {
    banner.textContent = msgs.join(" | ");
    banner.className = st.official_processes?.length ? "alert-banner error" : "alert-banner";
  } else {
    banner.className = "alert-banner hidden";
  }

  $("timing-input").value = st.ack_wait_ms ?? 25;
  if ($("read-timing-input")) $("read-timing-input").value = st.read_wait_ms ?? 5;
  $("btn-listener-toggle").textContent = st.listener_active
    ? tMsg("停止监听", "Stop Monitor")
    : tMsg("开启监听", "Start Monitor");
}

function renderHexGrid(bytesArr) {
  const grid = $("hex-grid");
  grid.replaceChildren();
  const tip = $("hex-inspector-tip");
  bytesArr.forEach((val, off) => {
    const info = getAnnotation(off);
    const cell = document.createElement("div");
    cell.className = `hex-cell ${info.category}${val !== 0 ? " nonzero" : ""}`;
    cell.textContent = val.toString(16).padStart(2, "0").toUpperCase();
    cell.addEventListener("mouseenter", () => {
      tip.textContent = `${tMsg("偏移", "Offset")} 0x${off.toString(16).padStart(3, "0").toUpperCase()} (${off}) = 0x${val
        .toString(16)
        .padStart(2, "0")
        .toUpperCase()} (${val})  |  ${info.desc}`;
    });
    grid.appendChild(cell);
  });
}

function renderDpiTab(dec) {
  $("perf-polling").value = String(dec.polling_hz || 1000);
  $("perf-lod").value = String(dec.param1_lod ?? 1);
  $("perf-dpi-count").value = dec.dpi_count || 4;
  $("perf-dpi-cur").value = dec.current_dpi_stage || 0;

  const compat = dec.official_compatible;
  const reasonsTxt = translateCompatReasons(compat.reasons || []).join("; ");
  $("compat-status").textContent = compat.compatible
    ? tMsg("官方驱动兼容状态：完全兼容（≤5 档、X=Y、0x05=0）", "Official Compatibility: Full Compat (<=5 stages, X=Y, 0x05=0)")
    : tMsg(`已启用扩展模式（官方不直接支持）: ${compat.reasons.join("；")}`, `Extended Mode Active (beyond official UI): ${reasonsTxt}`);

  const tbody = $("dpi-table-body");
  tbody.replaceChildren();
  const xySplit = $("chk-xy-split").checked;

  dec.dpi_stages.forEach((st, idx) => {
    const tr = document.createElement("tr");
    const isExtended910 = idx >= 8;
    const tag = isExtended910
      ? tMsg(`第 ${idx + 1} 档 (EEPROM 扩展槽)`, `Stage ${idx + 1} (EEPROM Ext)`)
      : tMsg(`第 ${idx + 1} 档`, `Stage ${idx + 1}`);

    const tdIdx = document.createElement("td");
    tdIdx.textContent = tag;

    const tdX = document.createElement("td");
    const inX = document.createElement("input");
    inX.type = "number";
    inX.min = "50";
    inX.max = "26000";
    inX.step = "50";
    inX.value = st.x_dpi;
    inX.dataset.dpiX = idx;
    tdX.appendChild(inX);

    const tdY = document.createElement("td");
    const inY = document.createElement("input");
    inY.type = "number";
    inY.min = "50";
    inY.max = "26000";
    inY.step = "50";
    inY.value = st.y_dpi;
    inY.dataset.dpiY = idx;
    inY.disabled = !xySplit;
    tdY.appendChild(inY);

    inX.addEventListener("input", () => {
      if (!$("chk-xy-split").checked) inY.value = inX.value;
    });

    const tdCol = document.createElement("td");
    const inCol = document.createElement("input");
    inCol.type = "color";
    inCol.value = st.color;
    inCol.dataset.dpiColor = idx;
    tdCol.appendChild(inCol);

    const tdCode = document.createElement("td");
    tdCode.className = "mono-tag";
    tdCode.textContent = `${st.x_code} / ${st.y_code}`;

    tr.append(tdIdx, tdX, tdY, tdCol, tdCode);
    tbody.appendChild(tr);
  });
}

function renderKeyTab(keymap) {
  const showAll = $("chk-show-all-slots").checked;
  const tbody = $("keys-table-body");
  tbody.replaceChildren();

  const visibleSlots = showAll ? keymap : keymap.filter((k) => [0, 1, 2, 3, 4, 5].includes(k.slot));
  visibleSlots.forEach((k) => {
    const tr = document.createElement("tr");
    tr.dataset.keySlot = k.slot;

    const tdName = document.createElement("td");
    tdName.textContent = translateSlotName(k.slot, k.slot_name);

    const tdRaw = document.createElement("td");
    tdRaw.className = "mono-tag";
    tdRaw.textContent = `${translateKeyLabel(k)} [${k.raw_hex}]`;

    const tdKind = document.createElement("td");
    const selKind = document.createElement("select");
    [
      ["mouse", tMsg("鼠标/DPI/横向滚轮", "Mouse / Wheel / Tilt")],
      ["fire", tMsg("硬件板载连发 (type=4)", "Hardware Rapid-Fire (type=4)")],
      ["media", tMsg("多媒体直通 (type=5)", "Multimedia Key (type=5)")],
      ["keyboard", tMsg("标准键盘HID (type=1)", "Keyboard HID (type=1)")],
      ["macro", tMsg("板载宏 (type=6)", "Onboard Macro (type=6)")],
      ["special", tMsg("DPI特殊键 (type=3)", "Special DPI Key (type=3)")],
      ["disabled", tMsg("禁用按键", "Disabled")],
    ].forEach(([val, txt]) => {
      const o = document.createElement("option");
      o.value = val;
      o.textContent = txt;
      if (k.kind === val) o.selected = true;
      selKind.appendChild(o);
    });
    tdKind.appendChild(selKind);

    const tdP1 = document.createElement("td");
    const tdP2 = document.createElement("td");

    function buildSubControls() {
      tdP1.replaceChildren();
      tdP2.replaceChildren();
      const kind = selKind.value;
      if (kind === "mouse") {
        const s = document.createElement("select");
        s.className = "kp1";
        [
          [1, tMsg("左键", "Left Click")],
          [2, tMsg("右键", "Right Click")],
          [3, tMsg("中键", "Middle Click")],
          [4, tMsg("后退", "Back")],
          [5, tMsg("前进", "Forward")],
          [6, tMsg("上滚轮 (01 06 ff 32 · DLL UI=9)", "Wheel Up (01 06 ff 32 · DLL UI=9)")],
          [7, tMsg("下滚轮 (01 07 ff 32 · DLL UI=8)", "Wheel Down (01 07 ff 32 · DLL UI=8)")],
          [8, tMsg("左摆/横向左滚 (01 08 00 00 · DLL UI=6)", "Wheel Tilt Left (01 08 00 00 · DLL UI=6)")],
          [9, tMsg("右摆/横向右滚 (01 09 00 00 · DLL UI=7)", "Wheel Tilt Right (01 09 00 00 · DLL UI=7)")],
        ].forEach(([c, lbl]) => {
          const o = document.createElement("option");
          o.value = String(c);
          o.textContent = lbl;
          if (k.kind === "mouse" && k.code === c) o.selected = true;
          s.appendChild(o);
        });
        tdP1.appendChild(s);
        const inp = document.createElement("input");
        inp.type = "number";
        inp.className = "kp2";
        inp.value = k.arg ?? 255;
        inp.placeholder = tMsg("附加参数(仅6/7)", "Arg (wheel 6/7)");
        inp.style.width = "100px";
        tdP2.appendChild(inp);
      } else if (kind === "special") {
        const s = document.createElement("select");
        s.className = "kp1";
        [
          [1, tMsg("特殊 #0x01 (DPI+)", "Special #0x01 (DPI+)")],
          [2, tMsg("特殊 #0x02 (DPI-)", "Special #0x02 (DPI-)")],
          [4, tMsg("特殊 #0x04 (DPI循环)", "Special #0x04 (DPI Cycle)")],
        ].forEach(([c, lbl]) => {
          const o = document.createElement("option");
          o.value = String(c);
          o.textContent = lbl;
          if (k.kind === "special" && k.code === c) o.selected = true;
          s.appendChild(o);
        });
        tdP1.appendChild(s);
      } else if (kind === "fire") {
        const s = document.createElement("select");
        s.className = "kp1";
        [
          [1, tMsg("连发左键 (mask=1)", "Rapid Left (mask=1)")],
          [2, tMsg("连发右键 (mask=2)", "Rapid Right (mask=2)")],
          [4, tMsg("连发中键 (mask=4)", "Rapid Middle (mask=4)")],
        ].forEach(([m, lbl]) => {
          const o = document.createElement("option");
          o.value = String(m);
          o.textContent = lbl;
          if (k.kind === "fire" && k.btn_mask === m) o.selected = true;
          s.appendChild(o);
        });
        tdP1.appendChild(s);
        const cIn = document.createElement("input");
        cIn.type = "number";
        cIn.className = "kp2";
        cIn.value = k.count_param ?? 3;
        cIn.title = tMsg("次数参数 p2", "Repeat count p2");
        cIn.style.width = "68px";
        const dIn = document.createElement("input");
        dIn.type = "number";
        dIn.className = "kp3";
        dIn.value = k.delay_param ?? 20;
        dIn.title = tMsg("间隔参数 p3", "Delay interval p3");
        dIn.style.width = "68px";
        dIn.style.marginLeft = "6px";
        tdP2.append(cIn, dIn);
      } else if (kind === "media") {
        const s = document.createElement("select");
        s.className = "kp1";
        Object.entries(consumerUsages).forEach(([u, lbl]) => {
          const o = document.createElement("option");
          o.value = u;
          o.textContent = translateConsumerLabel(u, lbl);
          if (k.kind === "media" && String(k.usage) === String(u)) o.selected = true;
          s.appendChild(o);
        });
        tdP1.appendChild(s);
      } else if (kind === "keyboard") {
        const uIn = document.createElement("input");
        uIn.type = "number";
        uIn.className = "kp1";
        uIn.value = k.hid_usage ?? 4;
        uIn.title = tMsg("USB HID Usage (如 4=A, 40=Enter)", "USB HID Usage (e.g. 4=A, 40=Enter)");
        uIn.style.width = "90px";
        const mIn = document.createElement("input");
        mIn.type = "number";
        mIn.className = "kp2";
        mIn.value = k.mod_mask ?? 0;
        mIn.title = tMsg("修饰键位掩码 (1=LCtrl,2=LShift,4=LAlt)", "Modifier bitmask (1=LCtrl,2=LShift,4=LAlt)");
        mIn.style.width = "90px";
        tdP1.appendChild(uIn);
        tdP2.appendChild(mIn);
      } else if (kind === "macro") {
        const mIn = document.createElement("input");
        mIn.type = "number";
        mIn.min = "0";
        mIn.max = "11";
        mIn.className = "kp1";
        mIn.value = k.macro_id ?? 0;
        tdP1.appendChild(mIn);
      } else {
        tdP1.textContent = "--";
      }
    }

    selKind.addEventListener("change", buildSubControls);
    buildSubControls();

    tr.append(tdName, tdRaw, tdKind, tdP1, tdP2);
    tbody.appendChild(tr);
  });
  renderMouseDiagram(keymap, appState?.decoded);
}

function showFloatingHover(title, body, ev) {
  const tip = $("mouse-hover-tip");
  if (!tip) return;
  tip.replaceChildren();
  const strong = document.createElement("strong");
  strong.textContent = title;
  const span = document.createElement("span");
  span.textContent = body;
  tip.append(strong, span);
  tip.classList.remove("hidden");
  moveFloatingHover(ev);
}

function moveFloatingHover(ev) {
  const tip = $("mouse-hover-tip");
  if (!tip || tip.classList.contains("hidden") || !ev) return;
  const x = Math.min(window.innerWidth - 315, ev.clientX + 16);
  const y = Math.min(window.innerHeight - 110, ev.clientY + 16);
  tip.style.left = `${Math.max(8, x)}px`;
  tip.style.top = `${Math.max(8, y)}px`;
}

function hideFloatingHover() {
  $("mouse-hover-tip")?.classList.add("hidden");
}

function renderMouseDiagram(keymap, dec) {
  const svg = $("mouse-svg-map");
  if (!svg) return;
  const ledPath = $("hs-led");
  if (ledPath && dec) {
    const modeIdx = Number(dec.active_led_mode ?? 0);
    const p = (dec.led_presets || [])[modeIdx] || dec.led_presets?.[0];
    const isOff = p && p.param_lo === 0 && (p.colors || []).every((c) => c === "#000000");
    if (isOff) {
      ledPath.setAttribute("stroke", "#334155");
    } else if (p && p.colors && p.colors[0] && p.colors[0] !== "#000000") {
      ledPath.setAttribute("stroke", p.colors[0]);
    } else {
      ledPath.setAttribute("stroke", "#38bdf8");
    }
  }
}

function getHotspotInfo(spotId) {
  const keymap = appState?.keymap || [];
  const dec = appState?.decoded;
  if (spotId === "led") {
    const m = dec ? Number(dec.active_led_mode ?? 0) : 0;
    const p = dec?.led_presets?.[m];
    const isOff = p && p.param_lo === 0 && (p.colors || []).every((c) => c === "#000000");
    return {
      title: tMsg("尾部 RGB 氛围灯带", "Tail RGB Light Strip"),
      body: isOff
        ? tMsg("当前灯效：已关闭熄灯 (亮度0 / 全黑)。可在第 4 页随时恢复。", "LED State: OFF (Brightness 0 / Blackout). Restore anytime in Tab 4.")
        : tMsg(`当前模式 #${m} · 亮度=${p?.param_lo ?? "--"} · 速度=${p?.param_hi ?? "--"}`, `Mode #${m} · Brightness=${p?.param_lo ?? "--"} · Speed=${p?.param_hi ?? "--"}`),
    };
  }
  const slot = Number(spotId);
  const k = keymap.find((item) => item.slot === slot);
  const tipsZh = {
    0: "左键（已启用安全护栏防止意外失去左键）",
    1: "右键（支持宏、连发或键盘快捷键）",
    2: "中键/滚轮按下（点击下方表行可改为其他功能）",
    3: "前侧键 X1（常用于改『左摆/横向左滚』或板载宏）",
    4: "后侧键 X2（常用于改『右摆/横向右滚』或 DPI 切换）",
    5: "底部物理 DPI 循环键（按一次切换一档 DPI）",
  };
  const tipsEn = {
    0: "Left Click (Protected by anti-lockout guard)",
    1: "Right Click (Supports macro, fire, or keyboard key)",
    2: "Middle / Wheel Click (Rebindable below)",
    3: "Forward Side Button X1 (Great for Horizontal Tilt or Macro)",
    4: "Back Side Button X2 (Great for Horizontal Tilt or DPI Switch)",
    5: "Bottom DPI Cycle Button (Cycles active DPI stage)",
  };
  return {
    title: k ? translateSlotName(k.slot, k.slot_name) : tMsg(`按键槽位 ${slot}`, `Slot ${slot}`),
    body: k
      ? `${tMsg("当前映射", "Current")}: ${translateKeyLabel(k)} [${k.raw_hex}] — ${(currentLang === "en" ? tipsEn : tipsZh)[slot] || ""}`
      : (currentLang === "en" ? tipsEn : tipsZh)[slot] || "",
  };
}

const FACTORY_LED_COLORS = ["#ff0000", "#00ff00", "#0000ff", "#ffff00", "#00ffff", "#ff00ff", "#ffffff", "#ffffff"];

function renderLedPresetFields(dec, editIdx, autoWake = false) {
  if (!dec || !dec.led_presets) return;
  const p = dec.led_presets[editIdx] || dec.led_presets[0];
  const allBlack = (p.colors || []).every((c) => c.toLowerCase() === "#000000");
  const isZero = p.param_lo === 0 && allBlack;

  $("led-param-lo").value = autoWake && p.param_lo === 0 ? 4 : p.param_lo;
  $("led-param-hi").value = autoWake && p.param_hi === 0 ? 4 : p.param_hi;
  $("led-direction").value = String(p.direction);

  const colors = autoWake && isZero ? FACTORY_LED_COLORS : p.colors;
  const grid = $("led-colors-grid");
  grid.replaceChildren();
  colors.forEach((hex, idx) => {
    const box = document.createElement("div");
    box.className = "color-slot";
    const inp = document.createElement("input");
    inp.type = "color";
    inp.value = hex;
    inp.dataset.ledColorIdx = idx;
    const lbl = document.createElement("span");
    lbl.textContent = `${tMsg("色槽", "Slot")} ${idx + 1} (${hex})`;
    inp.addEventListener("input", () => {
      lbl.textContent = `${tMsg("色槽", "Slot")} ${idx + 1} (${inp.value})`;
      if ($("led-active-mode").value === "off" && inp.value.toLowerCase() !== "#000000") {
        $("led-active-mode").value = $("led-edit-preset").value || "0";
      }
    });
    box.append(inp, lbl);
    grid.appendChild(box);
  });
}

function renderLedTab(dec) {
  const modeIdx = Number(dec.active_led_mode ?? 0);
  const activePreset = dec.led_presets[modeIdx] || dec.led_presets[0];
  const isAllBlackOff =
    activePreset &&
    activePreset.param_lo === 0 &&
    (activePreset.colors || []).every((c) => c.toLowerCase() === "#000000");

  $("led-active-mode").value = isAllBlackOff ? "off" : String(modeIdx);
  if (!isAllBlackOff) {
    $("led-edit-preset").value = String(modeIdx);
  }
  const statePill = $("led-state-pill");
  if (statePill) {
    if (isAllBlackOff) {
      statePill.textContent = tMsg("灯效状态: 已关闭 (熄灯)", "LED State: OFF");
      statePill.className = "pill warn";
    } else {
      statePill.textContent = tMsg(`灯效状态: 模式 ${modeIdx} · 亮度 ${activePreset?.param_lo ?? 0}`, `LED State: Mode ${modeIdx} · Bri ${activePreset?.param_lo ?? 0}`);
      statePill.className = "pill ok";
    }
  }

  const editIdx = Number($("led-edit-preset").value || 0);
  renderLedPresetFields(dec, editIdx, false);

  const dpiGuard = $("led-dpi-guard");
  if (dpiGuard) {
    dpiGuard.replaceChildren();
    const cnt = Math.max(1, Math.min(10, Number(dec.dpi_count || 5)));
    for (let i = 0; i < cnt; i++) {
      const s = dec.dpi_stages?.[i];
      const o = document.createElement("option");
      o.value = String(i);
      const dpiTxt = s ? `${s.x_dpi}${s.y_dpi !== s.x_dpi ? "/" + s.y_dpi : ""} DPI` : "--";
      o.textContent = tMsg(`第 ${i + 1} 档 · ${dpiTxt}`, `Stage ${i + 1} · ${dpiTxt}`);
      dpiGuard.appendChild(o);
    }
    const curIdx = Math.max(0, Math.min(cnt - 1, Number(dec.current_dpi_stage ?? 0)));
    dpiGuard.value = String(curIdx);
  }
}

function renderSnapshots(snapshots) {
  const selA = $("diff-a");
  const selB = $("diff-b");
  const prevA = selA.value;
  const prevB = selB.value;
  selA.replaceChildren();
  selB.replaceChildren();

  const tbody = $("snapshots-table-body");
  tbody.replaceChildren();

  snapshots.forEach((s) => {
    [selA, selB].forEach((sel) => {
      const o = document.createElement("option");
      o.value = s.id;
      o.textContent = `${s.is_golden ? tMsg("[黄金] ", "[Golden] ") : ""}${s.label} (${s.created_at})`;
      sel.appendChild(o);
    });

    const tr = document.createElement("tr");
    const tdId = document.createElement("td");
    tdId.className = "mono-tag";
    tdId.textContent = s.id;
    const tdLbl = document.createElement("td");
    tdLbl.textContent = (s.is_golden ? "🛡 " : "") + s.label;
    const tdTs = document.createElement("td");
    tdTs.textContent = s.created_at;
    const tdInfo = document.createElement("td");
    tdInfo.textContent = `${s.pid_hex || "--"} / ${tMsg("电量", "Bat")} ${s.battery ?? "--"}%`;
    const tdAct = document.createElement("td");
    tdAct.className = "row gap";

    const btnRestore = document.createElement("button");
    btnRestore.className = "btn warn-outline";
    btnRestore.textContent = tMsg("恢复此快照", "Restore");
    btnRestore.addEventListener("click", async () => {
      try {
        const res = await apiPost("/api/restore", { id: s.id });
        showToast(tMsg(`快照 ${s.id} 恢复成功 (校验=${res.verified})`, `Snapshot ${s.id} restored (verified=${res.verified})`));
        await refreshAll();
      } catch (e) {
        showToast(e.message, true);
      }
    });

    const btnDelSnap = document.createElement("button");
    btnDelSnap.className = "btn danger-outline";
    btnDelSnap.textContent = tMsg("删除", "Delete");
    btnDelSnap.addEventListener("click", async () => {
      if (s.is_golden) {
        const ok = window.confirm(
          tMsg("这是「出厂黄金快照」，确定要删除吗？删除后不可找回。", "This is a Golden Factory Snapshot. Delete permanently?")
        );
        if (!ok) return;
      }
      try {
        await apiPost("/api/snapshot/delete", { id: s.id });
        showToast(tMsg(`已删除快照 ${s.id}`, `Deleted snapshot ${s.id}`));
        await refreshAll();
      } catch (e) {
        showToast(e.message, true);
      }
    });

    tdAct.append(btnRestore, btnDelSnap);
    tr.append(tdId, tdLbl, tdTs, tdInfo, tdAct);
    tbody.appendChild(tr);
  });

  if (prevA && [...selA.options].some((o) => o.value === prevA)) selA.value = prevA;
  if (prevB && [...selB.options].some((o) => o.value === prevB)) {
    selB.value = prevB;
  } else if (selB.options.length > 1) {
    selB.selectedIndex = 1;
  }
}

async function refreshAll() {
  try {
    if (annotations.length === 0) {
      const meta = await apiGet("/api/annotations");
      annotations = meta.annotations || [];
      consumerUsages = meta.consumer_usages || {};
      commonHidKeys = meta.common_hid_keys || {};
      populateMacroKeyDropdown();
    }
    const isFirstLoad = !appState;
    const st = await apiGet("/api/status");
    appState = st;
    if (st.lang && st.lang !== currentLang) {
      apiPost("/api/language", { lang: currentLang }).catch(() => {});
    }

    // Auto-enable X/Y split checkbox if currently non-equal
    const dec = st.decoded;
    const hasSplit = dec.dpi_stages.slice(0, dec.dpi_count).some((s) => s.x_dpi !== s.y_dpi);
    if (hasSplit) $("chk-xy-split").checked = true;

    renderStatusHeader(st);
    renderHexGrid(st.b_general_bytes);
    renderDpiTab(dec);
    renderKeyTab(st.keymap);
    renderLedTab(dec);
    renderSnapshots(st.snapshots);
    renderProfilesTab(st.profiles || [], st.autoswitch || {});
    renderStartupTab(st.startup || {});
    renderCapabilitiesCards(st.capabilities || []);
    await refreshMacros();
    await refreshDiagnostics(isFirstLoad);
  } catch (e) {
    showToast(tMsg("加载状态失败: ", "Failed to load status: ") + e.message, true);
  }
}

function renderCapabilitiesCards(caps) {
  const box = $("diag-caps-grid");
  if (!box) return;
  box.replaceChildren();
  if (!caps.length) return;
  const tbl = document.createElement("table");
  tbl.className = "data-table";
  tbl.innerHTML =
    currentLang === "en"
      ? "<thead><tr><th>Hardware Probe Capability</th><th>Status</th><th>Details</th></tr></thead><tbody></tbody>"
      : "<thead><tr><th>实机探索验证项</th><th>结论</th><th>细节说明</th></tr></thead><tbody></tbody>";
  const tb = tbl.querySelector("tbody");
  caps.forEach((rawCap) => {
    const c = translateCapability(rawCap);
    const tr = document.createElement("tr");
    [c.item, c.status, c.detail].forEach((t, idx) => {
      const td = document.createElement("td");
      if (idx === 1) td.className = "mono-tag";
      td.textContent = t;
      tr.appendChild(td);
    });
    tb.appendChild(tr);
  });
  box.appendChild(tbl);
}

function renderDiagnosticsPanel(diag) {
  if (!diag) return;
  lastDiagnostics = diag;
  if (diag.capabilities) renderCapabilitiesCards(diag.capabilities);

  const hidBox = $("diag-hid-box");
  if (hidBox) {
    hidBox.replaceChildren();
    const cols = diag.vendor_collections || [];
    if (cols.length > 0) {
      const tbl = document.createElement("table");
      tbl.className = "data-table";
      tbl.innerHTML =
        currentLang === "en"
          ? "<thead><tr><th>PID / FW</th><th>UsagePage / Usage</th><th>In / Out / Feat</th><th>USB Descriptors</th><th>Read-Only Feature (FF00/FF01)</th></tr></thead><tbody></tbody>"
          : "<thead><tr><th>PID / 版本</th><th>UsagePage / Usage</th><th>In / Out / Feat</th><th>USB 描述符串</th><th>只读 Feature (FF00/FF01)</th></tr></thead><tbody></tbody>";
      const tb = tbl.querySelector("tbody");
      cols.forEach((c) => {
        const tr = document.createElement("tr");
        const strInfo = [c.manufacturer, c.product, c.indexed_strings?.[3]].filter(Boolean).join(" · ") || "--";
        const featTxt =
          c.safe_feature_reads && c.safe_feature_reads.length
            ? c.safe_feature_reads.map((f) => `RID=${f.report_id}: ${f.ok ? f.data_hex : "ERR"}`).join("; ")
            : "--";
        [
          `${c.pid_hex} (${c.fw_version_hex})`,
          `${c.usage_page_hex} / ${c.usage_hex}`,
          `${c.in_len} / ${c.out_len} / ${c.feat_len}`,
          strInfo,
          featTxt,
        ].forEach((txt, i) => {
          const td = document.createElement("td");
          if (i !== 3) td.className = "mono-tag";
          td.textContent = txt;
          tr.appendChild(td);
        });
        tb.appendChild(tr);
      });
      hidBox.appendChild(tbl);
    }
  }

  const healthBox = $("diag-health-box");
  if (healthBox) {
    healthBox.replaceChildren();
    const findings = diag.official_health?.findings || [];
    if (findings.length > 0) {
      const wrap = document.createElement("div");
      wrap.className = "hint";
      findings.forEach((rawF) => {
        const f = translateHealthFinding(rawF);
        const line = document.createElement("div");
        const stTag = document.createElement("strong");
        stTag.textContent = f.target;
        line.append(stTag, ` [${f.status}]: ${f.detail}`);
        wrap.appendChild(line);
      });
      healthBox.appendChild(wrap);
    }
  }
}

async function refreshDiagnostics(includeHid = true) {
  try {
    const diag = await apiGet(`/api/diagnostics?hid=${includeHid ? "1" : "0"}`);
    renderDiagnosticsPanel(diag);
  } catch (e) {
    showToast(tMsg("诊断刷新失败: ", "Diagnostics refresh failed: ") + e.message, true);
  }
}

function populateMacroKeyDropdown() {
  const target = $("macro-add-target").value;
  const sel = $("macro-add-key");
  sel.replaceChildren();
  if (target === "mouse") {
    [
      ["left", tMsg("鼠标左键", "Left Click")],
      ["right", tMsg("鼠标右键", "Right Click")],
      ["middle", tMsg("鼠标中键", "Middle Click")],
      ["back", tMsg("鼠标后退", "Mouse Back")],
      ["forward", tMsg("鼠标前进", "Mouse Forward")],
    ].forEach(([v, t]) => {
      const o = document.createElement("option");
      o.value = v;
      o.textContent = t;
      sel.appendChild(o);
    });
  } else {
    Object.entries(commonHidKeys).forEach(([name, code]) => {
      const o = document.createElement("option");
      o.value = String(code);
      o.textContent = `${name} (0x${Number(code).toString(16).toUpperCase().padStart(2, "0")})`;
      sel.appendChild(o);
    });
  }
}

function renderMacroSteps() {
  const tbody = $("macro-steps-body");
  tbody.replaceChildren();
  currentMacroSteps.forEach((st, idx) => {
    const tr = document.createElement("tr");
    const c1 = document.createElement("td");
    c1.textContent = String(idx + 1);
    const c2 = document.createElement("td");
    c2.textContent = st.target === "mouse" ? tMsg("鼠标", "Mouse") : tMsg("键盘", "Key");
    const c3 = document.createElement("td");
    let stepLbl = st.label || String(st.target === "mouse" ? st.button : st.code);
    if (currentLang === "en" && stepLbl === "左键") stepLbl = "Left Click";
    c3.textContent = stepLbl;
    const c4 = document.createElement("td");
    c4.textContent = st.action === "down" ? tMsg("按下 ↓", "Down ↓") : tMsg("弹起 ↑", "Up ↑");
    const c5 = document.createElement("td");
    c5.textContent = `${st.delay_ms} ms`;
    const c6 = document.createElement("td");
    const btnDel = document.createElement("button");
    btnDel.className = "btn secondary";
    btnDel.textContent = tMsg("删", "Del");
    btnDel.addEventListener("click", () => {
      currentMacroSteps.splice(idx, 1);
      renderMacroSteps();
    });
    c6.appendChild(btnDel);
    tr.append(c1, c2, c3, c4, c5, c6);
    tbody.appendChild(tr);
  });
}

function renderMacrosList() {
  const tbody = $("macros-list-body");
  if (!tbody) return;
  tbody.replaceChildren();
  const map = macroData.macros || {};
  Object.values(map)
    .sort((a, b) => a.id - b.id)
    .forEach((m) => {
      const tr = document.createElement("tr");
      const c1 = document.createElement("td");
      c1.textContent = `#${m.id}`;
      const c2 = document.createElement("td");
      c2.textContent = m.name;
      const c3 = document.createElement("td");
      c3.className = "mono-tag";
      c3.textContent = `${(m.steps || []).length} ${tMsg("步", "steps")} / ${m.byte_len}B`;
      const c4 = document.createElement("td");
      c4.textContent = m.updated_at || "";
      const c5 = document.createElement("td");
      const btnLoad = document.createElement("button");
      btnLoad.className = "btn secondary";
      btnLoad.textContent = tMsg("编辑", "Edit");
      btnLoad.addEventListener("click", () => {
        $("macro-slot-select").value = String(m.id);
        $("macro-name").value = m.name;
        currentMacroSteps = JSON.parse(JSON.stringify(m.steps || []));
        renderMacroSteps();
      });
      c5.appendChild(btnLoad);
      tr.append(c1, c2, c3, c4, c5);
      tbody.appendChild(tr);
    });
}

async function refreshMacros() {
  macroData = await apiGet("/api/macros");
  renderMacrosList();
  loadSelectedMacroToEditor();
}

function loadSelectedMacroToEditor() {
  const sid = $("macro-slot-select").value;
  const existing = (macroData.macros || {})[sid];
  if (existing) {
    $("macro-name").value = existing.name || "";
    currentMacroSteps = JSON.parse(JSON.stringify(existing.steps || []));
  } else {
    $("macro-name").value = tMsg(`宏 #${sid}`, `Macro #${sid}`);
    currentMacroSteps = [];
  }
  renderMacroSteps();
}

let cachedAsRules = [];
function renderProfilesTab(profiles, asStatus) {
  const tbody = $("profiles-table-body");
  tbody.replaceChildren();

  const defSel = $("autoswitch-default-prof");
  const ruleSel = $("as-rule-prof");
  const prevDef = asStatus.default_profile_id || defSel.value;
  defSel.replaceChildren();
  const emptyOpt = document.createElement("option");
  emptyOpt.value = "";
  emptyOpt.textContent = tMsg("(不自动回落)", "(No auto-fallback)");
  defSel.appendChild(emptyOpt);
  ruleSel.replaceChildren();

  profiles.forEach((p) => {
    [defSel, ruleSel].forEach((s) => {
      const o = document.createElement("option");
      o.value = p.id;
      o.textContent = `${p.name} (${p.id})`;
      s.appendChild(o);
    });

    const tr = document.createElement("tr");
    const c1 = document.createElement("td");
    c1.textContent = `${p.name} (${p.id})`;
    const c2 = document.createElement("td");
    const sum = p.summary || {};
    c2.textContent = tMsg(
      `${sum.polling_hz || "--"}Hz · ${sum.dpi_count || "--"}档 (当前${sum.active_dpi || "--"})`,
      `${sum.polling_hz || "--"}Hz · ${sum.dpi_count || "--"} stages (cur ${sum.active_dpi || "--"})`
    );
    const c3 = document.createElement("td");
    c3.className = "row gap";

    const btnApp = document.createElement("button");
    btnApp.className = "btn primary";
    btnApp.textContent = tMsg("应用", "Apply");
    btnApp.addEventListener("click", async () => {
      try {
        const res = await apiPost("/api/profiles/apply", { id: p.id, simulate_if_offline: true });
        showToast(tMsg(`方案 ${p.name} 已应用 (${res.mode}, 校验=${res.verified})`, `Profile ${p.name} applied (${res.mode}, verified=${res.verified})`));
        await refreshAll();
      } catch (e) {
        showToast(e.message, true);
      }
    });

    const btnExp = document.createElement("button");
    btnExp.className = "btn secondary";
    btnExp.textContent = tMsg("导出", "Export");
    btnExp.addEventListener("click", async () => {
      try {
        const data = await apiGet(`/api/profiles/export?id=${encodeURIComponent(p.id)}`);
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `m5pro_${p.id}.json`;
        a.click();
      } catch (e) {
        showToast(e.message, true);
      }
    });

    const btnDel = document.createElement("button");
    btnDel.className = "btn warn-outline";
    btnDel.textContent = tMsg("删", "Del");
    btnDel.addEventListener("click", async () => {
      try {
        await apiPost("/api/profiles/delete", { id: p.id });
        await refreshAll();
      } catch (e) {
        showToast(e.message, true);
      }
    });

    c3.append(btnApp, btnExp, btnDel);
    tr.append(c1, c2, c3);
    tbody.appendChild(tr);
  });

  if (prevDef) defSel.value = prevDef;
  $("chk-autoswitch-enable").checked = Boolean(asStatus.enabled);
  $("autoswitch-cur-exe").textContent = asStatus.current_exe || "--";

  const recSel = $("autoswitch-recent-exes");
  recSel.replaceChildren();
  (asStatus.recent_exes || []).forEach((ex) => {
    const o = document.createElement("option");
    o.value = ex;
    o.textContent = ex;
    recSel.appendChild(o);
  });

  cachedAsRules = JSON.parse(JSON.stringify(asStatus.rules || []));
  renderAsRulesTable();

  const hist = asStatus.history || [];
  $("as-history-box").textContent =
    hist.length > 0
      ? hist.map((h) => `[${h.ts}] ${h.exe} -> ${h.profile_id} (${h.ok ? "OK" : "ERR: " + h.msg})`).join("\n")
      : tMsg("暂无自动切换记录...", "No auto-switch events yet...");
}

function renderStartupTab(su) {
  if (!$("chk-win-startup") || !su) return;
  $("chk-win-startup").checked = Boolean(su.enabled);
  const badge = $("startup-tray-badge");
  if (badge) {
    if (su.tray_added) {
      badge.textContent = tMsg("托盘状态: 已挂载到 Windows 任务栏托盘", "Tray Status: Active in Windows Taskbar");
    } else if (!su.tray_supported) {
      badge.textContent = tMsg(
        "托盘状态: 当前处于无桌面后台会话，请双击 .lnk/.vbs 重启即可显示托盘",
        "Tray Status: Headless background session; double-click .lnk/.vbs to show tray"
      );
    } else {
      badge.textContent = tMsg("托盘状态: 未带 --tray 参数启动", "Tray Status: Started without --tray");
    }
  }
  const lines = [
    `${tMsg("一键快捷方式", "Double-Click Shortcut")}: ${su.workspace_lnk_path || "--"}`,
    `${tMsg("无黑框启动(带网页+托盘)", "Silent Hub+Tray VBS")}: ${su.hub_vbs_path || "--"}`,
    `${tMsg("纯托盘静默 VBS", "Silent Tray Only VBS")}: ${su.vbs_path || "--"}`,
    `${tMsg("带日志窗口启动 BAT", "Console Launcher BAT")}: ${su.bat_path || "--"}`,
    `${tMsg("开机自启状态", "Windows Auto-Start")}: ${su.enabled ? tMsg("已开启", "Enabled") : tMsg("未开启", "Disabled")}`,
    `${tMsg("计划注册表命令", "Run Command")}: ${su.expected_command || "--"}`,
  ];
  if (su.command) lines.push(`${tMsg("当前注册表值", "Registry Value")}: ${su.command}`);
  if (su.error) lines.push(`${tMsg("提示", "Note")}: ${su.error}`);
  $("startup-info-box").textContent = lines.join("\n");
}

function renderAsRulesTable() {
  const tbody = $("as-rules-body");
  tbody.replaceChildren();
  cachedAsRules.forEach((r, idx) => {
    const tr = document.createElement("tr");
    const c1 = document.createElement("td");
    const chk = document.createElement("input");
    chk.type = "checkbox";
    chk.checked = r.enabled !== false;
    chk.addEventListener("change", () => (cachedAsRules[idx].enabled = chk.checked));
    c1.appendChild(chk);

    const c2 = document.createElement("td");
    c2.className = "mono-tag";
    c2.textContent = r.exe;

    const c3 = document.createElement("td");
    c3.textContent = r.profile_id;

    const c4 = document.createElement("td");
    const btnDel = document.createElement("button");
    btnDel.className = "btn secondary";
    btnDel.textContent = tMsg("删", "Del");
    btnDel.addEventListener("click", () => {
      cachedAsRules.splice(idx, 1);
      renderAsRulesTable();
    });
    c4.appendChild(btnDel);
    tr.append(c1, c2, c3, c4);
    tbody.appendChild(tr);
  });
}

function bindEvents() {
  $("btn-refresh").addEventListener("click", refreshAll);

  $("btn-golden").addEventListener("click", async () => {
    try {
      const snap = await apiPost("/api/snapshot", {
        label: tMsg("出厂黄金快照", "Golden Factory Snapshot"),
        is_golden: true,
      });
      showToast(tMsg(`黄金快照已保存: ${snap.id}`, `Golden backup saved: ${snap.id}`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-save-snap").addEventListener("click", async () => {
    try {
      const lbl = $("snap-label").value.trim() || tMsg("手动检查点", "Manual Checkpoint");
      const snap = await apiPost("/api/snapshot", { label: lbl, is_golden: false });
      $("snap-label").value = "";
      showToast(tMsg(`已保存快照: ${snap.label}`, `Saved snapshot: ${snap.label}`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-run-diff").addEventListener("click", async () => {
    try {
      const a = $("diff-a").value;
      const b = $("diff-b").value;
      if (!a || !b) throw new Error(tMsg("请先至少保存 2 份快照", "Please save at least 2 snapshots first"));
      const res = await apiGet(`/api/diff?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
      const out = $("diff-output");
      out.replaceChildren();
      if (res.b_general_diffs.length === 0 && res.key_matrix_diffs.length === 0) {
        out.textContent = tMsg(
          "两份快照的 400B + 80B 数据完全一致，没有任何差异。",
          "No differences found across all 400B + 80B bytes."
        );
        return;
      }
      if (res.b_general_diffs.length > 0) {
        const tbl = document.createElement("table");
        tbl.className = "data-table";
        tbl.innerHTML =
          currentLang === "en"
            ? "<thead><tr><th>bGeneral Offset</th><th>Before</th><th>After</th><th>XOR Diff</th><th>Field Annotation</th></tr></thead><tbody></tbody>"
            : "<thead><tr><th>bGeneral 偏移</th><th>修改前</th><th>修改后</th><th>异或变化</th><th>字段归属说明</th></tr></thead><tbody></tbody>";
        const tb = tbl.querySelector("tbody");
        res.b_general_diffs.forEach((d) => {
          const tr = document.createElement("tr");
          const mappedDesc = translateAnnotationDesc({ start: d.offset, desc: d.desc });
          [d.offset_hex, d.before_hex, d.after_hex, d.xor_hex, mappedDesc].forEach((t) => {
            const td = document.createElement("td");
            td.textContent = t;
            tr.appendChild(td);
          });
          tb.appendChild(tr);
        });
        out.appendChild(tbl);
      }
      if (res.key_matrix_diffs.length > 0) {
        const p = document.createElement("p");
        p.className = "mt-12 mono-tag";
        p.textContent =
          tMsg("KeyMatrix 差异偏移: ", "KeyMatrix diffs: ") +
          res.key_matrix_diffs.map((d) => `${d.offset_hex}: ${d.before_hex}->${d.after_hex}`).join(" | ");
        out.appendChild(p);
      }
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-probe-05").addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/probe/cmd05");
      $("probe-05-result").textContent = tMsg(`cmd 0x05 返回: [${res.cmd05_hex}]`, `cmd 0x05 reply: [${res.cmd05_hex}]`);
    } catch (e) {
      $("probe-05-result").textContent = tMsg(`cmd 0x05 错误: ${e.message}`, `cmd 0x05 error: ${e.message}`);
    }
  });

  $("btn-apply-timing").addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/timing", {
        read_wait_ms: Number($("read-timing-input").value),
        ack_wait_ms: Number($("timing-input").value),
      });
      showToast(
        tMsg(
          `通讯双延时已调为 读取=${res.read_wait_ms}ms / 写入=${res.ack_wait_ms}ms`,
          `USB timings updated: read=${res.read_wait_ms}ms / write=${res.ack_wait_ms}ms`
        )
      );
    } catch (e) {
      showToast(e.message, true);
    }
  });

  async function runOpcodeProbe(fullRange) {
    try {
      $("probe-diag-log").textContent = fullRange
        ? tMsg(
            "正在全段扫描 0x40..0x4F + 0x05/0x07/0x09（静默指令存在约3s USB超时，请稍候约40秒）...",
            "Scanning full range 0x40..0x4F + 0x05/0x07/0x09 (~40s due to USB timeouts)..."
          )
        : tMsg(
            "正在扫描核心只读指令 0x41..0x44 + 0x05/0x07/0x09（约6秒）...",
            "Scanning core read opcodes 0x41..0x44 + 0x05/0x07/0x09 (~6s)..."
          );
      const res = await apiPost("/api/probe/opcodes", { full_range: fullRange });
      const lines = (res.results || []).map(
        (r) =>
          `${r.cmd} (sub=${r.subcmd || "0x00"}, ${r.elapsed_ms ?? "--"}ms): ${
            r.ok ? tMsg("应答", "ACK") : tMsg("静默", "TIMEOUT")
          } echo=${r.echo_cmd || "--"} len=${r.echo_len ?? 0} nz=${r.nonzero_bytes ?? 0} | ${r.preview_hex || r.error || ""}`
      );
      $("probe-diag-log").textContent =
        `=== ${tMsg("只读指令扫描", "Read Opcode Scan")} (${
          fullRange ? tMsg("全段 0x40..0x4F", "Full 0x40..0x4F") : tMsg("核心只读", "Core")
        }) ===\n` + lines.join("\n");
      showToast(tMsg("只读指令扫描完成", "Opcode scan finished"));
    } catch (e) {
      showToast(e.message, true);
    }
  }

  $("btn-probe-opcodes")?.addEventListener("click", () => runOpcodeProbe(false));
  $("btn-probe-opcodes-full")?.addEventListener("click", () => runOpcodeProbe(true));

  $("btn-bench-24g")?.addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/probe/benchmark", { apply_recommended: true });
      const lines = (res.rows || []).map(
        (r) =>
          `wait=${String(r.wait_ms).padStart(2)}ms -> ${tMsg("平均", "avg")}=${r.avg_rtt_ms}ms | ${tMsg("通过", "ok")}=${r.ok}/3 ${tMsg("校验", "match")}=${r.match}/3 ${
            r.stable ? tMsg("[稳定]", "[STABLE]") : tMsg("[异常]", "[UNSTABLE]")
          }`
      );
      lines.push(
        `\n${tMsg("已自动应用推荐读取延时", "Applied recommended read wait")}: read_wait_ms = ${res.recommended_read_wait_ms} ms`
      );
      const linkMode = res.pid_hex === "0x618a" ? tMsg("有线 USB (0x618A)", "USB Wired (0x618A)") : tMsg("2.4G 无线 (0x618B)", "2.4G Receiver (0x618B)");
      $("probe-diag-log").textContent =
        `=== ${tMsg(`${linkMode} 读取基准测速 (cmd 0x44 400B)`, `${linkMode} Read Benchmark (cmd 0x44 400B)`)} ===\n` + lines.join("\n");
      if ($("read-timing-input")) $("read-timing-input").value = res.recommended_read_wait_ms;
      showToast(
        tMsg(
          `${linkMode} 测速完成：推荐 read_wait_ms=${res.recommended_read_wait_ms}ms`,
          `${linkMode} benchmark done: read_wait_ms=${res.recommended_read_wait_ms}ms`
        )
      );
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-diag-refresh")?.addEventListener("click", async () => {
    await refreshDiagnostics(true);
    showToast(tMsg("全景硬件 HID 与官方文件健康诊断完成", "Hardware HID & official audit refreshed"));
  });

  $("btn-listener-toggle").addEventListener("click", async () => {
    try {
      const action = appState?.listener_active ? "stop" : "start";
      await apiPost("/api/listener", { action });
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-listener-poll").addEventListener("click", async () => {
    try {
      const res = await apiGet("/api/input-log");
      $("input-log-box").textContent =
        res.logs.length > 0
          ? res.logs.map((l) => `[${l.ts}] ${l.hex}  ${l.note || ""}`).join("\n")
          : tMsg("暂无收到 8 字节中断报文...", "No 8-byte interrupt packets received yet...");
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("chk-xy-split").addEventListener("change", () => {
    if (appState) renderDpiTab(appState.decoded);
  });

  $("btn-apply-perf").addEventListener("click", async () => {
    try {
      const count = Number($("perf-dpi-count").value);
      const stageLimit = count > 8 ? 10 : 8;
      const stages = [];
      for (let i = 0; i < stageLimit; i++) {
        const xVal = Number(document.querySelector(`[data-dpi-x="${i}"]`).value);
        const yEl = document.querySelector(`[data-dpi-y="${i}"]`);
        const yVal = $("chk-xy-split").checked ? Number(yEl.value) : xVal;
        const cVal = document.querySelector(`[data-dpi-color="${i}"]`).value;
        stages.push({ index: i, x_dpi: xVal, y_dpi: yVal, color: cVal });
      }
      const patch = {
        polling_hz: Number($("perf-polling").value),
        param1_lod: Number($("perf-lod").value),
        dpi_count: Number($("perf-dpi-count").value),
        current_dpi_stage: Number($("perf-dpi-cur").value),
        fine_step: $("chk-fine-step").checked,
        dpi_stages: stages,
      };
      const res = await apiPost("/api/apply/general", { patch, simulate_if_offline: true });
      showToast(tMsg(`DPI 与性能配置下发完成 (${res.mode}, 校验=${res.verified})`, `DPI & performance applied (${res.mode}, verified=${res.verified})`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("chk-show-all-slots").addEventListener("change", () => {
    if (appState) renderKeyTab(appState.keymap);
  });

  $("btn-apply-keys").addEventListener("click", async () => {
    try {
      const updates = [];
      document.querySelectorAll("#keys-table-body tr").forEach((tr) => {
        const slot = Number(tr.dataset.keySlot);
        const kind = tr.querySelector("select").value;
        const item = { slot, kind };
        if (kind === "mouse") {
          item.code = Number(tr.querySelector(".kp1").value);
          item.arg = Number(tr.querySelector(".kp2").value || 0);
        } else if (kind === "fire") {
          item.btn_mask = Number(tr.querySelector(".kp1").value);
          item.count_param = Number(tr.querySelector(".kp2").value || 3);
          item.delay_param = Number(tr.querySelector(".kp3").value || 20);
        } else if (kind === "media") {
          item.usage = Number(tr.querySelector(".kp1").value);
        } else if (kind === "keyboard") {
          item.hid_usage = Number(tr.querySelector(".kp1").value);
          item.mod_mask = Number(tr.querySelector(".kp2").value || 0);
        } else if (kind === "macro") {
          item.macro_id = Number(tr.querySelector(".kp1").value || 0);
        } else if (kind === "special") {
          item.code = Number(tr.querySelector(".kp1").value || 4);
        }
        updates.push(item);
      });
      const res = await apiPost("/api/apply/keymap", { updates, simulate_if_offline: true });
      showToast(tMsg(`按键矩阵下发完成 (${res.mode}, 校验=${res.verified})`, `Key matrix applied (${res.mode}, verified=${res.verified})`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("led-active-mode")?.addEventListener("change", () => {
    const v = $("led-active-mode").value;
    if (v !== "off") {
      $("led-edit-preset").value = v;
      if (appState?.decoded) renderLedPresetFields(appState.decoded, Number(v), true);
    } else if (appState?.decoded) {
      $("led-param-lo").value = 0;
    }
  });

  $("led-edit-preset").addEventListener("change", () => {
    const editIdx = Number($("led-edit-preset").value || 0);
    if ($("led-active-mode").value === "off") {
      $("led-active-mode").value = String(editIdx);
    }
    if (appState?.decoded) renderLedPresetFields(appState.decoded, editIdx, false);
  });

  $("led-param-lo")?.addEventListener("input", () => {
    if ($("led-active-mode").value === "off" && Number($("led-param-lo").value || 0) > 0) {
      $("led-active-mode").value = $("led-edit-preset").value || "0";
    }
  });

  $("btn-led-on")?.addEventListener("click", async () => {
    try {
      const mVal = $("led-active-mode").value;
      const targetMode = mVal === "off" ? Number($("led-edit-preset").value || 0) : Number(mVal);
      const guardEl = $("led-dpi-guard");
      const patch = { led_on: true, active_led_mode: targetMode };
      if (guardEl && guardEl.value !== "") patch.current_dpi_stage = Number(guardEl.value);
      const res = await apiPost("/api/apply/general", {
        patch,
        simulate_if_offline: true,
      });
      showToast(tMsg(`已开启鼠标灯效 (${res.mode}, 校验=${res.verified})`, `Mouse LEDs turned ON (${res.mode}, verified=${res.verified})`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-led-off")?.addEventListener("click", async () => {
    try {
      const guardEl = $("led-dpi-guard");
      const patch = { led_off: true, led_off_blackout: true };
      if (guardEl && guardEl.value !== "") patch.current_dpi_stage = Number(guardEl.value);
      const res = await apiPost("/api/apply/general", {
        patch,
        simulate_if_offline: true,
      });
      showToast(tMsg(`已一键关闭鼠标灯效 (${res.mode}, 校验=${res.verified})`, `Mouse LEDs turned OFF (${res.mode}, verified=${res.verified})`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-apply-led").addEventListener("click", async () => {
    try {
      const modeVal = $("led-active-mode").value;
      const editIdx = Number($("led-edit-preset").value || 0);
      const guardEl = $("led-dpi-guard");
      let paramLo = Number($("led-param-lo").value || 0);
      let paramHi = Number($("led-param-hi").value || 0);
      const colors = [];
      document.querySelectorAll("[data-led-color-idx]").forEach((el) => colors.push(el.value));
      const allBlack = colors.every((c) => c.toLowerCase() === "#000000");

      if (modeVal === "off" && paramLo === 0 && allBlack) {
        const offPatch = { led_off: true, led_off_blackout: true };
        if (guardEl && guardEl.value !== "") offPatch.current_dpi_stage = Number(guardEl.value);
        const res = await apiPost("/api/apply/general", {
          patch: offPatch,
          simulate_if_offline: true,
        });
        showToast(tMsg(`已关闭灯效 (${res.mode}, 校验=${res.verified})`, `LEDs turned OFF (${res.mode}, verified=${res.verified})`));
        await refreshAll();
        return;
      }

      const activeMode = modeVal === "off" ? editIdx : Number(modeVal);
      if (paramLo === 0 && allBlack) {
        paramLo = 4;
        paramHi = paramHi || 4;
      }
      const patchColors = allBlack ? FACTORY_LED_COLORS : colors;
      const patch = {
        active_led_mode: activeMode,
        led_preset: {
          preset_index: editIdx,
          param_lo: paramLo,
          param_hi: paramHi,
          direction: Number($("led-direction").value),
          colors: patchColors,
        },
      };
      if (guardEl && guardEl.value !== "") patch.current_dpi_stage = Number(guardEl.value);
      const res = await apiPost("/api/apply/general", { patch, simulate_if_offline: true });
      showToast(tMsg(`灯效预设下发完成 (${res.mode}, 校验=${res.verified})`, `LED preset applied (${res.mode}, verified=${res.verified})`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  async function doSanitize() {
    try {
      const res = await apiPost("/api/sanitize-official");
      showToast(
        tMsg(
          `已转换为官方兼容状态 (${res.mode}, 校验=${res.verified})，现可安全关闭本工具并打开官方驱动。`,
          `Converted to Official Compat (${res.mode}, verified=${res.verified}). Safe to reopen LEGION EDGE.exe.`
        )
      );
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  }
  $("btn-sanitize-official").addEventListener("click", doSanitize);
  $("btn-sanitize-top").addEventListener("click", doSanitize);

  // Macro events
  $("macro-add-target").addEventListener("change", populateMacroKeyDropdown);
  $("macro-slot-select").addEventListener("change", loadSelectedMacroToEditor);
  $("btn-macro-add-step").addEventListener("click", () => {
    const target = $("macro-add-target").value;
    const keyEl = $("macro-add-key");
    const label = keyEl.options[keyEl.selectedIndex]?.textContent || keyEl.value;
    const action = $("macro-add-action").value;
    const delay = Number($("macro-add-delay").value || 25);
    const makeStep = (act, d) =>
      target === "mouse"
        ? { target: "mouse", button: keyEl.value, action: act, delay_ms: d, label }
        : { target: "keyboard", code: Number(keyEl.value), action: act, delay_ms: d, label };

    if (action === "click") {
      currentMacroSteps.push(makeStep("down", delay));
      currentMacroSteps.push(makeStep("up", 15));
    } else {
      currentMacroSteps.push(makeStep(action, delay));
    }
    renderMacroSteps();
  });

  $("btn-macro-tpl-copy").addEventListener("click", () => {
    currentMacroSteps = [
      { target: "keyboard", code: 0xe0, action: "down", delay_ms: 15, label: "LCtrl" },
      { target: "keyboard", code: 0x06, action: "down", delay_ms: 20, label: "C" },
      { target: "keyboard", code: 0x06, action: "up", delay_ms: 15, label: "C" },
      { target: "keyboard", code: 0xe0, action: "up", delay_ms: 10, label: "LCtrl" },
    ];
    $("macro-name").value = tMsg("一键复制 (Ctrl+C)", "Copy (Ctrl+C)");
    renderMacroSteps();
  });

  $("btn-macro-tpl-dblclick").addEventListener("click", () => {
    const leftLbl = tMsg("左键", "Left Click");
    currentMacroSteps = [
      { target: "mouse", button: "left", action: "down", delay_ms: 15, label: leftLbl },
      { target: "mouse", button: "left", action: "up", delay_ms: 20, label: leftLbl },
      { target: "mouse", button: "left", action: "down", delay_ms: 15, label: leftLbl },
      { target: "mouse", button: "left", action: "up", delay_ms: 10, label: leftLbl },
    ];
    $("macro-name").value = tMsg("左键极速双击", "Rapid Left Double-Click");
    renderMacroSteps();
  });

  $("btn-macro-save").addEventListener("click", async () => {
    try {
      const id = Number($("macro-slot-select").value);
      const name = $("macro-name").value.trim() || tMsg(`宏 #${id}`, `Macro #${id}`);
      const res = await apiPost("/api/macros/save", { id, name, steps: currentMacroSteps });
      showToast(tMsg(`宏 #${id} 已保存 (${res.byte_len} 字节)`, `Macro #${id} saved (${res.byte_len} bytes)`));
      await refreshMacros();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-macro-delete").addEventListener("click", async () => {
    try {
      const id = Number($("macro-slot-select").value);
      await apiPost("/api/macros/delete", { id });
      currentMacroSteps = [];
      showToast(tMsg(`已清空宏 #${id}`, `Cleared Macro #${id}`));
      await refreshMacros();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-macro-upload").addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/macros/upload", { simulate_if_offline: true });
      $("macro-upload-info").textContent = tMsg(
        `已烧录 (${res.mode}): ${res.byte_len}B / ${res.packets}包`,
        `Flashed (${res.mode}): ${res.byte_len}B / ${res.packets} pkts`
      );
      showToast(tMsg(`全部板载宏已烧录到鼠标 (${res.mode}, ${res.byte_len}B)`, `All macros flashed to mouse (${res.mode}, ${res.byte_len}B)`));
    } catch (e) {
      showToast(e.message, true);
    }
  });

  // Profile & AutoSwitch events
  $("btn-prof-save").addEventListener("click", async () => {
    try {
      const id = $("prof-id").value.trim();
      const name = $("prof-name").value.trim() || id;
      if (!id) throw new Error(tMsg("请填写方案英文 ID", "Please enter a Profile ID"));
      await apiPost("/api/profiles/save", { id, name });
      $("prof-id").value = "";
      $("prof-name").value = "";
      showToast(tMsg(`已保存配置方案 ${name}`, `Saved profile ${name}`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-prof-import").addEventListener("click", async () => {
    try {
      const file = $("prof-import-file").files[0];
      if (!file) throw new Error(tMsg("请先选择一个导出的 Profile .json 文件", "Please select a .json Profile file first"));
      const data = JSON.parse(await file.text());
      const res = await apiPost("/api/profiles/import", data);
      showToast(tMsg(`已导入配置方案: ${res.name}`, `Imported profile: ${res.name}`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-as-pick-exe").addEventListener("click", () => {
    const val = $("autoswitch-recent-exes").value;
    if (val) $("as-rule-exe").value = val;
  });

  $("btn-as-add-rule").addEventListener("click", () => {
    const exe = $("as-rule-exe").value.trim().toLowerCase();
    const pid = $("as-rule-prof").value;
    if (!exe || !pid) {
      showToast(tMsg("请输入目标 exe 名并先保存至少一个方案", "Enter target .exe name and save at least one profile first"), true);
      return;
    }
    cachedAsRules = cachedAsRules.filter((r) => r.exe.toLowerCase() !== exe);
    cachedAsRules.push({ exe, profile_id: pid, enabled: true });
    $("as-rule-exe").value = "";
    renderAsRulesTable();
  });

  $("btn-as-save").addEventListener("click", async () => {
    try {
      const st = await apiPost("/api/autoswitch", {
        enabled: $("chk-autoswitch-enable").checked,
        default_profile_id: $("autoswitch-default-prof").value,
        rules: cachedAsRules,
      });
      showToast(tMsg(`自动切换已更新 (${st.enabled ? "已开启" : "已暂停"})`, `Auto-switch updated (${st.enabled ? "Enabled" : "Paused"})`));
      await refreshAll();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-startup-save")?.addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/startup", {
        enabled: $("chk-win-startup").checked,
      });
      renderStartupTab(res);
      showToast(
        res.enabled
          ? tMsg("已添加到 Windows 开机自启 (静默托盘模式)", "Added to Windows startup (silent tray)")
          : tMsg("已取消 Windows 开机自启", "Removed from Windows startup")
      );
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-create-desktop-lnk")?.addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/shortcut/create", { target: "desktop" });
      showToast(tMsg(`已创建桌面快捷方式: ${res.shortcut_path}`, `Created Desktop shortcut: ${res.shortcut_path}`));
    } catch (e) {
      showToast(e.message, true);
    }
  });

  $("btn-theme-toggle")?.addEventListener("click", () => {
    applyTheme(currentTheme === "dark" ? "light" : "dark");
  });

  $("btn-lang-toggle")?.addEventListener("click", () => {
    applyLanguage(currentLang === "zh" ? "en" : "zh", true);
  });

  $("conn-mode-select")?.addEventListener("change", async (ev) => {
    try {
      const mode = ev.target.value;
      await apiPost("/api/connection/mode", { mode });
      await refreshAll();
      const label = (I18N[currentLang] || I18N.zh)[`conn_mode_${mode}`] || mode;
      showToast(tMsg(`已切换连接偏好：${label}`, `Connection mode set: ${label}`));
    } catch (e) {
      showToast(e.message, true);
    }
  });

  document.querySelectorAll("#mouse-svg-map .mouse-hotspot").forEach((el) => {
    el.addEventListener("mouseenter", (ev) => {
      const info = getHotspotInfo(el.dataset.hotspot);
      showFloatingHover(info.title, info.body, ev);
    });
    el.addEventListener("mousemove", moveFloatingHover);
    el.addEventListener("mouseleave", hideFloatingHover);
    el.addEventListener("click", () => {
      const spot = el.dataset.hotspot;
      if (spot === "led") {
        document.querySelector('.tab[data-tab="led"]')?.click();
        return;
      }
      document.querySelectorAll("#keys-table-body tr").forEach((tr) => tr.classList.remove("row-highlight"));
      const row = document.querySelector(`#keys-table-body tr[data-key-slot="${spot}"]`);
      if (row) {
        row.classList.add("row-highlight");
        row.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });
  });
}

let __pollInFlight = false;
async function pollConnectionStatus() {
  if (__pollInFlight || document.hidden) return;
  __pollInFlight = true;
  try {
    const st = await apiGet("/api/status");
    const prev = appState;
    const prevKey = prev
      ? `${prev.mode}|${prev.connected}|${prev.device_info?.pid_hex || ""}|${(prev.official_processes || []).length}|${prev.connection_mode_pref || ""}`
      : "";
    const nextKey = `${st.mode}|${st.connected}|${st.device_info?.pid_hex || ""}|${(st.official_processes || []).length}|${st.connection_mode_pref || ""}`;
    if (!prev || prevKey !== nextKey) {
      await refreshAll();
    } else {
      const prevBattery = prev.battery;
      const prevCharging = prev.charging;
      const prevStage = prev.decoded?.current_dpi_stage;
      appState = st;
      if (
        prevBattery !== st.battery ||
        prevCharging !== st.charging ||
        prevStage !== st.decoded?.current_dpi_stage ||
        prev.read_error !== st.read_error ||
        JSON.stringify(prev.available_modes) !== JSON.stringify(st.available_modes)
      ) {
        renderStatusHeader(st);
      }
    }
  } catch (_) {
    // Ignore transient poll errors while server restarts
  } finally {
    __pollInFlight = false;
  }
}

window.addEventListener("DOMContentLoaded", () => {
  applyTheme(currentTheme);
  applyLanguage(currentLang);
  initTabs();
  bindEvents();
  refreshAll();
  setInterval(pollConnectionStatus, 2500);
});
