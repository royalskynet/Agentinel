<p align="center">
  <img src="ui/banner.png" alt="Agentinel — 多 agent 時代的本機資源哨兵" width="860">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS-3f7bf6" alt="platform">
  <img src="https://img.shields.io/badge/python-3.9%2B-1fb877" alt="python">
  <img src="https://img.shields.io/badge/UI-EN%20%7C%20%E7%B9%81%E9%AB%94%20%7C%20%E7%AE%80%E4%BD%93-e0962f" alt="languages">
  <img src="https://img.shields.io/badge/license-MIT-7c8698" alt="license">
</p>

<p align="center">
  <a href="README.md">English</a> · <b>繁體中文</b> · <a href="README.zh-CN.md">简体中文</a>
</p>

---

**Agentinel** = *Agent + Sentinel*(替你站哨的 agent 哨兵)。一個跨平台(Windows + macOS)
桌面 App,看守你同時開的一堆 AI agent 吃了多少資源,並用 AI 給你清理建議。

它做的是傳統工作管理員做不到的事:**辨識 agent 程序、依專案分組、追父子程序樹、偵測洩漏 /
殭屍 / 重複 session,並用你自己的 Claude / Codex / Gemini / OpenCode CLI 判讀** —— 免額外
API key。全程唯讀:所有 kill / suspend / 清理都要你按下去才會動。

## 螢幕截圖

**完整儀表板** —— 即時程序、系統健康狀態列,以及 AI 異常偵測。

![Agentinel 完整儀表板](docs/full-dashboard.png)

**選單列迷你面板** —— 從系統匣一眼掌握:即時 RAM/CPU、AI 標記的洩漏、以及你的主要 agents。

<p><img src="docs/menu-bar-app.png" alt="Agentinel 迷你面板" width="360" /></p>

## 特色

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
- **CLI + AI Skill。** 唯讀 CLI(`agentinel scan --json` / `advise` / `doctor`,~12 MB、無
  WebView),外加給 **Claude Code** 與 **Codex** 的現成 skill —— 讓 agent 隨時幫你檢查機器並
  給建議。

## 安裝

```bash
pip install -r requirements.txt
```

需要 Python 3.9+。Windows 需 WebView2 Runtime(Win11 內建);macOS 用內建 WKWebView。

## 執行

```bash
python agentinel.py     # ⭐ 推薦 —— 系統匣圖示 + 迷你面板 + 儀表板(單一程序)
python app.py           # 只開完整儀表板
python mini.py          # 只開迷你面板
```

系統匣操作:左鍵點圖示顯示/隱藏迷你面板、「Open full dashboard」開主視窗、「Quit」離開。

## CLI

不開 GUI,~12 MB(GUI 約 ~250 MB)—— 適合 terminal、script 與 AI skill。打到跟 App 同一份
Monitor + AI 引擎。

```bash
./agentinel scan                  # 全系統 top 20,文字表格
./agentinel scan --agents-only    # 只顯示 agent 程序
./agentinel scan --top 50         # 文字模式前 50
./agentinel scan --json | jq      # JSON 給 script / skill / MCP 用
./agentinel advise                # 跑 AI,渲染 markdown 建議
./agentinel advise --engine codex # 切換引擎(claude|codex|gemini|opencode)
./agentinel doctor                # 顯示偵測到的 AI CLI 與 fallback 順序
```

(也可走 `python -m agent_monitor <subcommand>`;`./agentinel` 只是自動找旁邊 `.venv` 的 wrapper。)

## 當成 AI Skill 用(Claude Code / Codex)

CLI 設計就是給另一個 agent 驅動的。這個 repo 附了現成的 **skill**,讓 Claude Code 或 Codex
在你問「什麼在吃我的 RAM / 有沒有殭屍 agent / 磁碟可以清什麼?」時,自動跑 Agentinel 並解讀
結果 —— 同一份 skill,兩種工具都能用。

- **Claude Code** —— [`.claude/skills/agentinel/SKILL.md`](.claude/skills/agentinel/SKILL.md)。
  在這個 repo 內自動可用;要在任何專案用,把那個資料夾複製到 `~/.claude/skills/agentinel/`。
- **Codex** —— [`.codex/prompts/agentinel.md`](.codex/prompts/agentinel.md)。複製到
  `~/.codex/prompts/agentinel.md`,用 `/agentinel` 叫出來。

兩者都包裝同一份**唯讀** CLI(`scan --json` / `advise`);skill 不會 kill 或刪除 —— 破壞性
動作只留在 GUI 的「確認才執行」流程。

## 架構

```
agentinel.py            ⭐ 統一啟動器 —— 單一程序管系統匣 + 迷你面板 + 儀表板
app.py                  完整儀表板視窗 + JS↔Python 橋接 (js_api) + 視窗控制
mini.py                 系統匣迷你面板(pystray 圖示 + 無邊框 popover)
agentinel               CLI 的 bash wrapper(自動找 .venv)
.claude/skills/agentinel/SKILL.md   給 Claude Code 的 AI skill(唯讀資源檢查)
.codex/prompts/agentinel.md         同一份指引,作為 Codex 的 /agentinel prompt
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

## 偵錯

設環境變數 `AGENTMON_DEBUG=1` 啟動可開啟 WebView 開發者工具。

## 路線圖

- [x] 統一單一程序的系統匣 App(迷你面板 + 儀表板,共用 Monitor)
- [x] SaaS 儀表板改版 + 淺色/深色 + 無邊框視窗 + 原生拖曳
- [x] 多語介面 + AI 輸出(EN / 繁體中文 / 简体中文)
- [x] 磁碟模組(hotspot + 全盤深掃 + 成長)與清理計畫引擎
- [x] AI 對話 + 分離節奏的 AI findings 評估
- [ ] 常駐 janitor:定期掃描 + RAM/磁碟超標彈通知
- [ ] 規則閾值可在 UI 調整、AI 評估結果持久化
- [ ] 打包成單一執行檔(PyInstaller),之後評估 Tauri/Rust 重寫
