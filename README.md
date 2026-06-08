<p align="center">
  <img src="ui/banner.png" alt="Agentinel — a local resource sentinel for the multi-agent era" width="860">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS-3f7bf6" alt="platform">
  <img src="https://img.shields.io/badge/python-3.9%2B-1fb877" alt="python">
  <img src="https://img.shields.io/badge/UI-EN%20%7C%20%E7%B9%81%E9%AB%94%20%7C%20%E7%AE%80%E4%BD%93-e0962f" alt="languages">
  <img src="https://img.shields.io/badge/license-MIT-7c8698" alt="license">
</p>

<p align="center">
  <b>English</b> · <a href="#中文">繁體中文</a>
</p>

---

## English

**Agentinel** = *Agent + Sentinel*. A cross-platform (Windows + macOS) desktop app that
watches the resource footprint of the many AI agents you run at once — and gives you AI
advice on what to clean up.

It does what a normal Task Manager can't: **identifies agent processes, groups them by
project, tracks parent/child trees, detects leaks / zombies / duplicate sessions, and
explains it all using your own Claude / Codex / Gemini / OpenCode CLI** — no extra API key.
Read-only by design: every kill / suspend / cleanup runs only after you click.

### Highlights

- **One tray app, two windows.** Launch `agentinel.py` and it lives in the system tray:
  a resident **mini panel** for glances, and the **full dashboard** opened on demand. Both
  share one process and one scanner. Closing the dashboard just hides it (state preserved —
  no AI re-run); quit only from the tray.
- **Modern, frameless UI.** Custom title bar with native OS dragging (no lag), light/dark
  themes, theme-aware logo, sidebar navigation and a system-health hero strip.
- **Multilingual (UI + AI).** English-primary, switch to **繁體中文 / 简体中文** anytime.
  The AI answers in whatever language you pick (one call + a language directive — no wasted
  tokens), shared between both windows.
- **Agent identification.** Claude Code, Codex, Gemini CLI, OpenCode, Hermes, TermHive,
  MCP servers, dev servers (vite/next/remix…), Ollama, Claude Desktop — auto-classified.
  `argv[0]` fallback recognizes agents even when they rewrite their process title (e.g.
  Claude Code showing a version number like `2.1.152`).
- **Whole-system view.** Scans every process by default, not just agents — Chrome / Slack /
  Docker / forgotten CLIs included. Heavy non-agents (≥200 MB) carry their full command line
  so the AI can identify them without asking you to run `ps`.
- **Idle detection.** Tracks "time since last CPU activity" per process — a far better zombie
  signal than uptime alone (long-running ≠ abandoned).
- **Process tree + AI reading.** Tree view tucks an agent's spawned shells (cmd / bash /
  node / bun) underneath; ask the AI to read each child's command line and explain the pile
  in plain language.
- **Two-tier findings.** A **rule engine** (free, offline, every 5s) flags leaks, idle
  zombies, duplicate sessions, orphans, memory pressure. An **AI assessment** (decoupled
  cadence — manual or chosen interval, never tied to refresh) re-judges them with proper
  context, and a process-level cache means the two windows never run a duplicate analysis.
- **Conversational AI.** Open a chat about a single process, a whole tree, or the system.
  Auto-detects `claude / codex / gemini / opencode` with fallback (`ENGINES` dispatch table
  in `agent_monitor/ai.py` — add an engine in one line).
- **💾 Disk module.** Fast hotspot scan (HF / Ollama / Docker / pip / npm… with reclaim
  estimate + 7-day growth) plus a full deep scan that walks the whole drive to surface the
  biggest folders on *any* machine.
- **🤖 Cleanup plan.** The AI scans RAM + disk and proposes a checklist (reclaim measured,
  AI only judges risk) — nothing runs until you tick it. The AI may only use a set of **safe
  action blocks** (purge-cache / docker-prune / kill / delete-path with a path allow-list…),
  never arbitrary commands.

### Install

```bash
pip install -r requirements.txt
```

Python 3.9+. Windows needs the WebView2 Runtime (built into Win11); macOS uses the built-in
WKWebView.

### Run

```bash
python agentinel.py     # ⭐ recommended — tray icon + mini panel + dashboard (one process)
python app.py           # full dashboard only
python mini.py          # mini tray panel only
```

From the tray: left-click the icon to show/hide the mini panel, "Open full dashboard" to
open the main window, "Quit" to exit.

**CLI (no GUI, ~12 MB vs ~250 MB for the GUI)** — great for terminals / scripts / Skills:

```bash
./agentinel scan                  # whole-system top 20, text table
./agentinel scan --agents-only    # agents only
./agentinel scan --json | jq      # JSON for scripts / Skills / MCP
./agentinel advise                # run the AI, render markdown advice
./agentinel advise --engine codex # switch engine
./agentinel doctor                # show detected AI CLIs + fallback order
```

(or `python -m agent_monitor <subcmd>`.)

### Architecture

```
agentinel.py            ⭐ unified launcher — one process owns the tray + mini + dashboard
app.py                  full-dashboard window + JS↔Python bridge (js_api) + window controls
mini.py                 tray / menu-bar mini panel (pystray icon + frameless popover)
agentinel               bash wrapper for the CLI (auto-finds .venv)
agent_monitor/
  __main__.py           enables `python -m agent_monitor` (CLI)
  cli.py                CLI subcommands: scan / advise / doctor (rich rendering)
  engine.py             detection, classification, project attribution, idle tracking,
                        process trees, rule engine, snapshots (thread-safe Monitor)
  actions.py            kill / kill-tree / suspend / resume (explicit calls only)
  ai.py                 ENGINES dispatch (claude/codex/gemini/opencode); chat / assess /
                        tree reading / plan review; output-language directive (EN/繁/简)
  disk.py               disk hotspot scan + growth history + full deep scan
  plan.py               cleanup plan: candidate actions + safe action blocks + executor
ui/
  index.html  app.js    full dashboard (sidebar, health strip, processes/disk/plan, drawer)
  mini.html             mini panel (live tiles, AI alerts, inline Q&A)
  style.css             design system (light/dark)
  logo-*.png  icon*.png  banner.png   branding assets
data/                   runtime data (lang.txt, disk_history.json…) — gitignored
```

### Debug

Launch with `AGENTMON_DEBUG=1` to open the WebView devtools.

### Roadmap

- [x] Unified single-process tray app (mini panel + dashboard, shared Monitor)
- [x] SaaS dashboard redesign + light/dark + frameless window with native drag
- [x] Multilingual UI + AI output (EN / 繁體中文 / 简体中文)
- [x] Disk module (hotspots + full deep scan + growth) and cleanup-plan engine
- [x] AI conversation + decoupled AI findings assessment
- [ ] Resident janitor: periodic scan + notify on RAM/disk threshold breach
- [ ] UI-tunable rule thresholds, persisted AI assessments
- [ ] Single-file packaging (PyInstaller); later evaluate a Tauri/Rust rewrite

---

<a name="中文"></a>

## 中文

**Agentinel** = *Agent + Sentinel*(替你站哨的 agent 哨兵)。一個跨平台(Windows + macOS)
桌面 App,看守你同時開的一堆 AI agent 吃了多少資源,並用 AI 給你清理建議。

它做的是傳統工作管理員做不到的事:**辨識 agent 程序、依專案分組、追父子程序樹、偵測洩漏 /
殭屍 / 重複 session,並用你自己的 Claude / Codex / Gemini / OpenCode CLI 判讀** —— 免額外
API key。全程唯讀:所有 kill / suspend / 清理都要你按下去才會動。

### 特色

- **一個常駐 App,兩個視窗。** 啟動 `agentinel.py`,它就常駐在系統匣:一個隨時可看的
  **迷你面板**,加上需要時才開的**完整儀表板**。兩者同一個程序、共用一個掃描器。關掉儀表板
  只是隱藏(狀態保留、不重跑 AI);要結束只從系統匣退出。
- **現代無邊框介面。** 自訂標題列 + **原生 OS 拖曳**(不卡頓)、淺色/深色主題、跟著主題切換的
  logo、側欄導覽與系統健康狀態列。
- **多語(介面 + AI)。** 以英文為主,可隨時切換 **繁體中文 / 简体中文**。AI 會用你選的語言
  回答(單次呼叫 + 語言指令,不浪費 token),兩個視窗共用同一語言設定。
- **agent 辨識。** Claude Code、Codex、Gemini CLI、OpenCode、Hermes、TermHive、MCP server、
  dev server(vite/next/remix…)、Ollama、Claude Desktop 自動分類。**argv[0] fallback**:即使
  process title 被改寫(如 Claude Code 顯示版本號「2.1.152」),仍能從命令列認出來。
- **全系統視角。** 預設掃全部程序、不只 agent —— Chrome / Slack / Docker / 忘關的 CLI 都看得到。
  重佔用(≥200 MB)非 agent 會帶完整 cmdline,讓 AI 不必叫你回頭跑 `ps`。
- **閒置偵測。** 追蹤每個程序「距上次 CPU 活動多久」,比單看存活時間更能抓出真正的殭屍
  session(開很久 ≠ 沒在用)。
- **程序樹 + AI 解讀。** 樹狀檢視把 agent 衍生的 shell(cmd / bash / node / bun)收在底下;
  讓 AI 讀每個子程序的命令列,把看不懂的一堆程序講成白話清單。
- **雙層 findings。** **規則引擎**(零成本、離線、每 5 秒)標記洩漏、閒置殭屍、重複 session、
  孤兒程序、記憶體吃緊;**AI 評估**(與刷新分離 —— 手動或自選間隔,絕不綁在刷新上)用完整脈絡
  重新判讀,並用程序級快取讓兩個視窗不會重複跑同一次分析。
- **對話式 AI。** 可對單一程序、整棵樹、或整個系統開對話。自動偵測 `claude / codex / gemini /
  opencode` 並 fallback(`agent_monitor/ai.py` 的 `ENGINES` dispatch table,加引擎一行搞定)。
- **💾 磁碟模組。** hotspot 快掃(HF / Ollama / Docker / pip / npm… + 可回收估計 + 近 7 天成長)
  加全盤深掃(走遍整顆磁碟找最大資料夾,適應任何機器)。
- **🤖 清理計畫。** AI 掃描 RAM + 磁碟 → 提一份可勾選清單(回收量實測、AI 只判斷風險)→ 你勾選
  才執行。AI 只能用一組**安全動作積木**(purge-cache / docker-prune / kill / delete-path,含
  路徑白名單…),不能跑任意指令。

### 安裝

```bash
pip install -r requirements.txt
```

需要 Python 3.9+。Windows 需 WebView2 Runtime(Win11 內建);macOS 用內建 WKWebView。

### 執行

```bash
python agentinel.py     # ⭐ 推薦 —— 系統匣圖示 + 迷你面板 + 儀表板(單一程序)
python app.py           # 只開完整儀表板
python mini.py          # 只開迷你面板
```

系統匣操作:左鍵點圖示顯示/隱藏迷你面板、「Open full dashboard」開主視窗、「Quit」離開。

**CLI(不開 GUI,~12 MB vs GUI 約 ~250 MB)** —— 適合 terminal / script / Skill 串接:

```bash
./agentinel scan                  # 全系統 top 20,文字表格
./agentinel scan --agents-only    # 只顯示 agent 程序
./agentinel scan --json | jq      # JSON 給 script / Skill / MCP 用
./agentinel advise                # 跑 AI,渲染 markdown 建議
./agentinel advise --engine codex # 切換引擎
./agentinel doctor                # 顯示偵測到的 AI CLI 與 fallback 順序
```

(也可走 `python -m agent_monitor <subcmd>`。)

### 架構

```
agentinel.py            ⭐ 統一啟動器 —— 單一程序管系統匣 + 迷你面板 + 儀表板
app.py                  完整儀表板視窗 + JS↔Python 橋接 (js_api) + 視窗控制
mini.py                 系統匣迷你面板(pystray 圖示 + 無邊框 popover)
agentinel               CLI 的 bash wrapper(自動找 .venv)
agent_monitor/
  __main__.py           讓 `python -m agent_monitor` 可呼叫 CLI
  cli.py                CLI 子命令:scan / advise / doctor(rich 渲染)
  engine.py             偵測、分類、專案歸屬、閒置追蹤、程序樹、規則引擎、快照(執行緒安全 Monitor)
  actions.py            kill / kill-tree / suspend / resume(皆需明確呼叫)
  ai.py                 ENGINES dispatch(claude/codex/gemini/opencode);對話 / 評估 / 程序樹
                        解讀 / 清理計畫審閱;輸出語言指令(EN/繁/简)
  disk.py               磁碟:hotspot 快掃 + 成長歷史 + 全盤深掃
  plan.py               清理計畫:候選動作 + 安全動作積木 + 執行器
ui/
  index.html  app.js    完整儀表板(側欄、健康狀態列、程序/磁碟/計畫、AI 抽屜)
  mini.html             迷你面板(即時磚、AI 警示、行內 Q&A)
  style.css             設計系統(淺色/深色)
  logo-*.png  icon*.png  banner.png   品牌素材
data/                   執行期資料(lang.txt、disk_history.json…)—— 已 gitignore
```

### 偵錯

設環境變數 `AGENTMON_DEBUG=1` 啟動可開啟 WebView 開發者工具。

### 路線圖

- [x] 統一單一程序的系統匣 App(迷你面板 + 儀表板,共用 Monitor)
- [x] SaaS 儀表板改版 + 淺色/深色 + 無邊框視窗 + 原生拖曳
- [x] 多語介面 + AI 輸出(EN / 繁體中文 / 简体中文)
- [x] 磁碟模組(hotspot + 全盤深掃 + 成長)與清理計畫引擎
- [x] AI 對話 + 分離節奏的 AI findings 評估
- [ ] 常駐 janitor:定期掃描 + RAM/磁碟超標彈通知
- [ ] 規則閾值可在 UI 調整、AI 評估結果持久化
- [ ] 打包成單一執行檔(PyInstaller),之後評估 Tauri/Rust 重寫
