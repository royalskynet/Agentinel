# Agentinel

> **A local resource sentinel for the multi-agent era.**
> Agent + Sentinel — 替你站哨,看守一群 AI agent 的資源消耗。

本機 AI agent 資源治理工具 — 一個跨平台(Windows + macOS)桌面 App,專門解決
「同時開很多 AI agent CLI / 桌面 App,工作管理員看不清楚誰在吃資源」的問題。

它做的事是傳統 Task Manager 做不到的:**辨識 agent 程序、依專案分組、追父子關係、
偵測洩漏 / 殭屍 / 重複 session,並用你現有的 Claude / Codex CLI 給判讀建議**。
全程唯讀,Kill / Suspend 都要你按按鈕才會動。

## 特色

- **跨平台核心**:純 `psutil`,同一份程式碼在 Windows 與 macOS 都能抓命令列、
  父程序、監聽 port、CPU/記憶體(不像只能跑 Windows 的 PowerShell 腳本)。
- **agent 辨識**:Claude Code、Codex、Gemini CLI、OpenCode、Hermes Agent、TermHive
  session、MCP server、dev server(vite/next/remix…)、Ollama、Claude Desktop 等
  自動分類。**argv[0] fallback**:即使 process title 被改寫(如 Claude Code 把標題
  換成版本號「2.1.152」),仍能從 cmdline 第一個 token 認出來。
- **全系統視角**:預設掃全部程序、不只 agent — Chrome / Slack / Docker / 忘關的
  CLI 都看得到。重佔用(≥200 MB)非 agent 程序會帶完整 cmdline,讓 AI 判讀時不必
  叫你回頭跑 `ps`。
- **專案歸屬**:從命令列 / 工作目錄推斷每個 session 屬於哪個專案。
- **閒置偵測**:追蹤每個程序「距上次 CPU 活動多久」(idle),比單看存活時間更能抓出
  真正的殭屍 session(久沒用 ≠ 開很久)。
- **程序樹 + AI 解讀**:切「樹狀檢視」把 agent 衍生的 shell(cmd / bash / node / bun)
  收在底下;按「🔍 解讀」讓 AI 讀每個子程序的命令列,把看不懂的一堆程序講成白話清單。
- **規則引擎**(零成本、離線、每 5 秒即時):記憶體洩漏、閒置殭屍 session、重複 session、
  孤兒程序、系統記憶體吃緊。
- **AI 評估**(與刷新分離的節奏):findings 可改由 AI 重新評估(正確辨識系統程序,不像
  規則會把 Memory Compression 誤判成 session)。**開 app 自動評估一次,之後手動 /
  自選間隔**,絕不綁在 5 秒刷新上,不會狂 call AI。
- **對話式 AI**:對單一程序、整棵樹、或整個系統都能開對話(可追問),走你已安裝的
  **claude / codex / gemini / opencode** 自動偵測 + fallback,免額外 API key
  (`agent_monitor/ai.py` 的 `ENGINES` dispatch table,加引擎一行搞定)。
- **💾 磁碟模組**:hotspot 快掃(HF / Ollama / Docker / pip / npm…分類 + 可回收估計 +
  近 7 天成長追蹤)+ 全盤深掃(走遍整顆磁碟找最大資料夾,適應任何機器)。
- **🤖 清理計畫**:AI 掃描 RAM + 磁碟 → 提一份可勾選的清理計畫(回收量實測、AI 判斷
  風險)→ 你勾選才執行。AI 只能用一組**安全動作積木**(purge-cache / docker-prune /
  kill / delete-path…,有路徑白名單),不能跑任意指令。
- **只建議、不亂動**:所有結束 / 暫停 / 清理都要你在 UI 確認後才執行。

## 安裝

```bash
pip install -r requirements.txt
```
需要 Python 3.9+。Windows 需有 WebView2 Runtime(Win11 內建);macOS 用內建 WKWebView。

## 執行

- Windows:雙擊 `run.cmd`,或 `python app.py`
- macOS / Linux:`./run.sh`,或 `python3 app.py`

無頭測試(不開視窗,純文字輸出引擎結果):
```bash
python smoke_test.py
```

## CLI 介面

不開 GUI 也能用。CLI 直接打到同一份 Monitor + AI engine,**零 WebView 開銷**
(實測 ~12 MB RSS,GUI 約 ~250 MB),適合 terminal 工作流 / Skill / script 串接。

```bash
./agentinel scan                  # 全系統 top 20,文字表格
./agentinel scan --top 50         # 看更多
./agentinel scan --agents-only    # 只顯示 agent 程序(GUI 預設模式)
./agentinel scan --json | jq      # JSON 給 script / Skill / MCP 用

./agentinel advise                # 跑 AI,渲染 markdown 建議 + spinner
./agentinel advise --engine codex # 切換引擎
./agentinel advise --json         # 結構化 (advice + snapshot)
./agentinel advise > out.md       # 非 TTY 時自動退回原始 markdown

./agentinel doctor                # 顯示已偵測到的 AI CLI 與 fallback 順序
```

也可以走 `python -m agent_monitor <subcmd>`(`./agentinel` 只是個 wrapper,
會自動找旁邊的 `.venv/`)。

## 架構

```
app.py                  pywebview 視窗 + JS↔Python 橋接 (js_api)
agentinel               bash wrapper:`./agentinel <subcmd>` → 自動找 .venv
agent_monitor/
  __main__.py           讓 `python -m agent_monitor` 可呼叫 CLI
  cli.py                CLI 子命令:scan / advise / doctor(rich 渲染)
  engine.py             程序偵測、分類、專案歸屬、閒置追蹤、程序樹、規則引擎、快照
                        - 全系統掃描 + 重 non-agent (≥200 MB) 富化 cmdline
                        - argv[0] fallback 認出 re-titled agent
  actions.py            kill / kill-tree / suspend / resume(皆需明確呼叫)
  ai.py                 ENGINES dispatch table(claude/codex/gemini/opencode);
                        對話 / 評估 / 程序樹解讀 / 清理計畫審閱
  disk.py               磁碟:hotspot 快掃 + 成長歷史 + 全盤深掃
  plan.py               清理計畫:候選動作 + 安全動作積木 + 執行器
ui/
  index.html            三分頁儀表板(程序/RAM · 磁碟 · 清理計畫)
  style.css             深色主題
  app.js                前端:可排序表格 / 樹狀檢視 / 對話抽屜 / 磁碟 / 計畫
data/                   disk_history.json 等執行期資料(.gitignore,不進 repo)
```

## 偵錯

設環境變數 `AGENTMON_DEBUG=1` 啟動可開啟 WebView 開發者工具。

## 路線圖

- [x] 磁碟模組(hotspot + 全盤深掃 + 成長追蹤)
- [x] AI 對話(單一程序 / 程序樹 / 系統)+ AI findings 評估(分離節奏)
- [x] 閒置偵測 / 程序樹 / 可排序表格
- [x] 清理計畫引擎(安全動作積木 + 人工核准)
- [ ] 系統匣常駐 + 記憶體/磁碟超標彈通知
- [ ] 規則閾值可在 UI 調整
- [ ] 一鍵解讀全部程序樹、AI 評估結果持久化
- [ ] 打包成單一執行檔(PyInstaller)、之後評估 Tauri 重寫
