<p align="center">
  <img src="ui/banner.png" alt="Agentinel — 多 agent 时代的本机资源哨兵" width="860">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS-3f7bf6" alt="platform">
  <img src="https://img.shields.io/badge/python-3.9%2B-1fb877" alt="python">
  <img src="https://img.shields.io/badge/UI-EN%20%7C%20%E7%B9%81%E9%AB%94%20%7C%20%E7%AE%80%E4%BD%93-e0962f" alt="languages">
  <img src="https://img.shields.io/badge/license-MIT-7c8698" alt="license">
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.zh-TW.md">繁體中文</a> · <b>简体中文</b>
</p>

---

**Agentinel** = *Agent + Sentinel*(替你站岗的 agent 哨兵)。一个跨平台(Windows + macOS)
桌面 App,看守你同时开的一堆 AI agent 占了多少资源,并用 AI 给你清理建议。

它做的是传统任务管理器做不到的事:**识别 agent 进程、按项目分组、追踪父子进程树、检测泄漏 /
僵尸 / 重复 session,并用你自己的 Claude / Codex / Gemini / OpenCode CLI 解读** —— 免额外
API key。全程只读:所有 kill / suspend / 清理都要你按下去才会动。

## 屏幕截图

**完整仪表板** —— 实时进程、系统健康状态栏,以及 AI 异常检测。

![Agentinel 完整仪表板](docs/full-dashboard.png)

**菜单栏迷你面板** —— 从系统托盘一眼掌握:实时 RAM/CPU、AI 标记的泄漏、以及你的主要 agents。

<p><img src="docs/menu-bar-app.png" alt="Agentinel 迷你面板" width="360" /></p>

## 特色

- **一个常驻 App,两个窗口。** 启动 `agentinel.py`,它就常驻在系统托盘:一个随时可看的
  **迷你面板**,加上需要时才开的**完整仪表板**。两者同一个进程、共用一个扫描器。关掉仪表板
  只是隐藏(状态保留、不重跑 AI);要退出只从系统托盘退出。
- **现代无边框界面。** 自定义标题栏 + **原生 OS 拖动**(不卡顿)、浅色/深色主题、跟着主题切换的
  logo、侧栏导航与系统健康状态栏。
- **多语(界面 + AI)。** 以英文为主,可随时切换 **繁體中文 / 简体中文**。AI 会用你选的语言
  回答(单次调用 + 语言指令,不浪费 token),两个窗口共用同一语言设置。
- **agent 识别。** Claude Code、Codex、Gemini CLI、OpenCode、Hermes、TermHive、MCP server、
  dev server(vite/next/remix…)、Ollama、Claude Desktop 自动分类。**argv[0] fallback**:即使
  进程标题被改写(如 Claude Code 显示版本号「2.1.152」),仍能从命令行认出来。
- **全系统视角。** 默认扫全部进程、不只 agent —— Chrome / Slack / Docker / 忘关的 CLI 都看得到。
  重占用(≥200 MB)的非 agent 会带完整 cmdline,让 AI 不必叫你回头跑 `ps`。
- **空闲检测。** 跟踪每个进程「距上次 CPU 活动多久」,比单看存活时间更能抓出真正的僵尸
  session(开很久 ≠ 没在用)。
- **进程树 + AI 解读。** 树状视图把 agent 派生的 shell(cmd / bash / node / bun)收在底下;
  让 AI 读每个子进程的命令行,把看不懂的一堆进程讲成白话清单。
- **双层 findings。** **规则引擎**(零成本、离线、每 5 秒)标记泄漏、空闲僵尸、重复 session、
  孤儿进程、内存吃紧;**AI 评估**(与刷新分离 —— 手动或自选间隔,绝不绑在刷新上)用完整脉络
  重新判断,并用进程级缓存让两个窗口不会重复跑同一次分析。
- **对话式 AI。** 可对单个进程、整棵树、或整个系统开对话。自动检测 `claude / codex / gemini /
  opencode` 并 fallback(`agent_monitor/ai.py` 的 `ENGINES` dispatch table,加引擎一行搞定)。
- **💾 磁盘模块。** hotspot 快扫(HF / Ollama / Docker / pip / npm… + 可回收估计 + 近 7 天增长)
  加全盘深扫(走遍整块磁盘找最大文件夹,适应任何机器)。
- **🤖 清理计划。** AI 扫描 RAM + 磁盘 → 提一份可勾选清单(回收量实测、AI 只判断风险)→ 你勾选
  才执行。AI 只能用一组**安全动作积木**(purge-cache / docker-prune / kill / delete-path,含
  路径白名单…),不能跑任意命令。
- **CLI + AI Skill。** 只读 CLI(`agentinel scan --json` / `advise` / `doctor`,~12 MB、无
  WebView),外加给 **Claude Code** 与 **Codex** 的现成 skill —— 让 agent 随时帮你检查机器并
  给建议。

## 安装

```bash
pip install -r requirements.txt
```

需要 Python 3.9+。Windows 需 WebView2 Runtime(Win11 内置);macOS 用内置 WKWebView。

## 运行

```bash
python agentinel.py     # ⭐ 推荐 —— 系统托盘图标 + 迷你面板 + 仪表板(单一进程)
python app.py           # 只开完整仪表板
python mini.py          # 只开迷你面板
```

系统托盘操作:左键点图标显示/隐藏迷你面板、「Open full dashboard」开主窗口、「Quit」退出。

## CLI

不开 GUI,~12 MB(GUI 约 ~250 MB)—— 适合 terminal、script 与 AI skill。打到跟 App 同一份
Monitor + AI 引擎。

```bash
./agentinel scan                  # 全系统 top 20,文字表格
./agentinel scan --agents-only    # 只显示 agent 进程
./agentinel scan --top 50         # 文字模式前 50
./agentinel scan --json | jq      # JSON 给 script / skill / MCP 用
./agentinel advise                # 跑 AI,渲染 markdown 建议
./agentinel advise --engine codex # 切换引擎(claude|codex|gemini|opencode)
./agentinel doctor                # 显示检测到的 AI CLI 与 fallback 顺序
```

(也可走 `python -m agent_monitor <subcommand>`;`./agentinel` 只是自动找旁边 `.venv` 的 wrapper。)

## 当成 AI Skill 用(Claude Code / Codex)

CLI 设计就是给另一个 agent 驱动的。这个 repo 附了现成的 **skill**,让 Claude Code 或 Codex
在你问「什么在吃我的 RAM / 有没有僵尸 agent / 磁盘可以清什么?」时,自动跑 Agentinel 并解读
结果 —— 同一份 skill,两种工具都能用。

- **Claude Code** —— [`.claude/skills/agentinel/SKILL.md`](.claude/skills/agentinel/SKILL.md)。
  在这个 repo 内自动可用;要在任何项目用,把那个文件夹复制到 `~/.claude/skills/agentinel/`。
- **Codex** —— [`.codex/prompts/agentinel.md`](.codex/prompts/agentinel.md)。复制到
  `~/.codex/prompts/agentinel.md`,用 `/agentinel` 叫出来。

两者都包装同一份**只读** CLI(`scan --json` / `advise`);skill 不会 kill 或删除 —— 破坏性
动作只留在 GUI 的「确认才执行」流程。

## 架构

```
agentinel.py            ⭐ 统一启动器 —— 单一进程管系统托盘 + 迷你面板 + 仪表板
app.py                  完整仪表板窗口 + JS↔Python 桥接 (js_api) + 窗口控制
mini.py                 系统托盘迷你面板(pystray 图标 + 无边框 popover)
agentinel               CLI 的 bash wrapper(自动找 .venv)
.claude/skills/agentinel/SKILL.md   给 Claude Code 的 AI skill(只读资源检查)
.codex/prompts/agentinel.md         同一份指引,作为 Codex 的 /agentinel prompt
agent_monitor/
  __main__.py           让 `python -m agent_monitor` 可调用 CLI
  cli.py                CLI 子命令:scan / advise / doctor(rich 渲染)
  engine.py             检测、分类、项目归属、空闲跟踪、进程树、规则引擎、快照(线程安全 Monitor)
  actions.py            kill / kill-tree / suspend / resume(都需明确调用)
  ai.py                 ENGINES dispatch(claude/codex/gemini/opencode);对话 / 评估 / 进程树
                        解读 / 清理计划审阅;输出语言指令(EN/繁/简)
  disk.py               磁盘:hotspot 快扫 + 增长历史 + 全盘深扫
  plan.py               清理计划:候选动作 + 安全动作积木 + 执行器
ui/
  index.html  app.js    完整仪表板(侧栏、健康状态栏、进程/磁盘/计划、AI 抽屉)
  mini.html             迷你面板(实时磁贴、AI 警示、行内 Q&A)
  style.css             设计系统(浅色/深色)
  logo-*.png  icon*.png  banner.png   品牌素材
data/                   运行期数据(lang.txt、disk_history.json…)—— 已 gitignore
```

## 调试

设环境变量 `AGENTMON_DEBUG=1` 启动可开启 WebView 开发者工具。

## 路线图

- [x] 统一单一进程的系统托盘 App(迷你面板 + 仪表板,共用 Monitor)
- [x] SaaS 仪表板改版 + 浅色/深色 + 无边框窗口 + 原生拖动
- [x] 多语界面 + AI 输出(EN / 繁體中文 / 简体中文)
- [x] 磁盘模块(hotspot + 全盘深扫 + 增长)与清理计划引擎
- [x] AI 对话 + 分离节奏的 AI findings 评估
- [ ] 常驻 janitor:定期扫描 + RAM/磁盘超标弹通知
- [ ] 规则阈值可在 UI 调整、AI 评估结果持久化
- [ ] 打包成单一可执行文件(PyInstaller),之后评估 Tauri/Rust 重写
