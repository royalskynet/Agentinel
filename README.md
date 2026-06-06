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
- **agent 辨識**:Claude Code、Codex、Gemini CLI、TermHive session、MCP server、
  dev server(vite/next/remix…)、Ollama、Claude Desktop 等自動分類。
- **專案歸屬**:從命令列 / 工作目錄推斷每個 session 屬於哪個專案。
- **規則引擎**(零成本、離線、即時):
  - 記憶體洩漏(dev/node 程序吃過量 RAM)
  - 閒置卻佔用大量記憶體
  - 重複 session(同專案開太多)
  - 長壽 session(存活過久)
  - 孤兒程序(父程序已消失)
  - 系統記憶體吃緊
- **AI 判讀**:按「⚡ 問 AI 分析」,把當下快照丟給你已安裝的 `claude -p` 或
  `codex exec`,拿回自然語言的判讀與建議(走你現有訂閱,免額外 API key)。
- **只建議、不亂動**:所有結束 / 暫停操作都要你在 UI 確認後才執行。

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

## 架構

```
app.py                  pywebview 視窗 + JS↔Python 橋接 (js_api)
agent_monitor/
  engine.py             程序偵測、分類、專案歸屬、規則引擎、快照
  actions.py            kill / kill-tree / suspend / resume(皆需明確呼叫)
  ai.py                 偵測並呼叫 claude / codex CLI 做判讀
ui/
  index.html            儀表板
  style.css             深色主題
  app.js                前端邏輯(自動刷新、動作、AI drawer)
```

## 偵錯

設環境變數 `AGENTMON_DEBUG=1` 啟動可開啟 WebView 開發者工具。

## 路線圖(可選)

- [ ] 系統匣常駐 + 記憶體超標彈通知
- [ ] 歷史曲線(記憶體隨時間,抓洩漏更準)
- [ ] 規則閾值可在 UI 調整
- [ ] 半自動模式(白名單規則自動回收)
- [ ] 打包成單一執行檔(PyInstaller)
