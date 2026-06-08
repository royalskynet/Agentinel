// Agentinel — full dashboard front-end (vanilla JS, talks to Python via
// window.pywebview.api). Recreates the SaaS redesign: sidebar nav + health-strip
// hero + Processes / Disk / Plan views + AI drawer + confirm modal + toasts.

/* ============================================================ icons */
const ICON_P = {
  shield: '<path d="M12 2l8 3v6c0 5-3.5 8.5-8 11-4.5-2.5-8-6-8-11V5l8-3z"/><path d="M12 8v5"/><circle cx="12" cy="16" r=".6" fill="currentColor" stroke="none"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/>',
  memory: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 6v12M11 6v12M15 6v12M19 6v12"/>',
  activity: '<path d="M3 12h4l3 8 4-16 3 8h4"/>',
  drive: '<rect x="3" y="13" width="18" height="7" rx="2"/><path d="M5 13l2.5-7.5A2 2 0 0 1 9.4 4h5.2a2 2 0 0 1 1.9 1.5L19 13"/><circle cx="7.5" cy="16.5" r=".8" fill="currentColor" stroke="none"/>',
  layers: '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/>',
  gauge: '<path d="M12 14l4-4"/><path d="M3.5 16a9 9 0 1 1 17 0"/><circle cx="12" cy="14" r="1.4" fill="currentColor" stroke="none"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4-4"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>',
  zap: '<path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z"/>',
  sparkles: '<path d="M12 3l1.8 4.7L18.5 9.5 13.8 11.3 12 16l-1.8-4.7L5.5 9.5l4.7-1.8L12 3z"/><path d="M19 14l.8 2.2 2.2.8-2.2.8L19 20l-.8-2.2-2.2-.8 2.2-.8L19 14z"/>',
  x: '<path d="M18 6L6 18M6 6l12 12"/>',
  winmin: '<path d="M5 12h14"/>',
  winmax: '<rect x="5.5" y="5.5" width="13" height="13" rx="1.5"/>',
  winrestore: '<rect x="8" y="8" width="11" height="11" rx="1.5"/><path d="M5 16V6.5A1.5 1.5 0 0 1 6.5 5H16"/>',
  chevUp: '<path d="M6 15l6-6 6 6"/>',
  chevDown: '<path d="M6 9l6 6 6-6"/>',
  sort: '<path d="M8 9l4-4 4 4M8 15l4 4 4-4"/>',
  alertTri: '<path d="M12 3l9.5 16.5H2.5L12 3z"/><path d="M12 9v4"/><circle cx="12" cy="16.5" r=".6" fill="currentColor" stroke="none"/>',
  alertOct: '<path d="M8 2h8l6 6v8l-6 6H8l-6-6V8l6-6z"/><path d="M12 8v4"/><circle cx="12" cy="16" r=".6" fill="currentColor" stroke="none"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><circle cx="12" cy="8" r=".7" fill="currentColor" stroke="none"/>',
  check: '<path d="M5 12l4.5 4.5L19 7"/>',
  checkCircle: '<circle cx="12" cy="12" r="9"/><path d="M8.5 12l2.5 2.5 5-5.5"/>',
  trash: '<path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2M6 7l1 13a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-13"/>',
  pause: '<rect x="7" y="5" width="3.5" height="14" rx="1"/><rect x="13.5" y="5" width="3.5" height="14" rx="1"/>',
  play: '<path d="M7 5l12 7-12 7V5z"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4M21 4v5h-5"/>',
  scan: '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M4 12h16"/>',
  send: '<path d="M4 12l16-8-6 16-3-6-7-2z"/>',
  sliders: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2.2"/><circle cx="8" cy="17" r="2.2"/>',
  terminal: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M13 15h4"/>',
  box: '<path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8M12 13v8"/>',
  package: '<path d="M12 2l9 5v10l-9 5-9-5V7l9-5z"/><path d="M3 7l9 5 9-5M12 12v10"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
  file: '<path d="M6 3h8l5 5v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M14 3v5h5"/>',
  hammer: '<path d="M14 6l4 4M3 21l9-9M12.5 6.5l5-5 4 4-5 5-4-4z"/>',
  brain: '<path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-1 5 3 3 0 0 0 1 5 3 3 0 0 0 3 3V4zM15 4a3 3 0 0 1 3 3 3 3 0 0 1 1 5 3 3 0 0 1-1 5 3 3 0 0 1-3 3V4z"/>',
  model: '<circle cx="12" cy="6" r="2.4"/><circle cx="6" cy="17" r="2.4"/><circle cx="18" cy="17" r="2.4"/><path d="M11 8l-3.5 7M13 8l3.5 7M8 17h8"/>',
  flame: '<path d="M12 3s5 4 5 9a5 5 0 0 1-10 0c0-1.5.8-2.8 1.5-3.5C9 10 9 12 10 12c1.5 0 1-3.5 2-6 .3-1 0-3 0-3z"/>',
};
function ic(name, size = 18) {
  const d = ICON_P[name];
  if (!d) return "";
  return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
}

/* ============================================================ category meta */
const CATS = {
  "claude-code":    { label: "Claude Code",    color: "#e0962f", glyph: "CC" },
  "codex":          { label: "Codex",          color: "#1fb877", glyph: "Cx" },
  "gemini-cli":     { label: "Gemini CLI",     color: "#3f7bf6", glyph: "Gm" },
  "opencode":       { label: "OpenCode",       color: "#a06bf0", glyph: "Oc" },
  "termhive":       { label: "TermHive",       color: "#d9a441", glyph: "Th" },
  "mcp-server":     { label: "MCP Server",     color: "#16b6c4", glyph: "M" },
  "dev-server":     { label: "Dev Server",     color: "#8a5cf6", glyph: "ϟ" },
  "ollama":         { label: "Ollama",         color: "#ec5a8d", glyph: "Ol" },
  "claude-desktop": { label: "Claude Desktop", color: "#e0762f", glyph: "CD" },
  "node-other":     { label: "Node",           color: "#67a564", glyph: "N" },
  "python-agent":   { label: "Python",         color: "#3f7bf6", glyph: "Py" },
  "browser":        { label: "Browser",        color: "#7c8698", glyph: "◎" },
  "app":            { label: "App",            color: "#7c8698", glyph: "▢" },
  "system":         { label: "System",         color: "#7c8698", glyph: "◇" },
  "other":          { label: "Other",          color: "#7c8698", glyph: "·" },
};
const cat = (c) => CATS[c] || CATS.other;
const NOISE_CATS = new Set(["browser", "app", "system", "other"]);
// generic buckets are localized; agent/tool names (Claude Code, Codex…) are not
const catLabel = (c) => (["browser", "app", "system", "other"].includes(c) ? t("cat." + c) : cat(c).label);

/* ============================================================ formatters */
const fmtMem = (mb) => mb >= 1024 ? (mb / 1024).toFixed(1) + " GB" : Math.round(mb) + " MB";
const fmtAge = (hr) => hr >= 24 ? (hr / 24).toFixed(1) + "d" : hr >= 1 ? Math.round(hr) + "h" : Math.round(hr * 60) + "m";
const fmtIdle = (min) => min >= 1440 ? (min / 1440).toFixed(1) + "d" : min >= 60 ? (min / 60).toFixed(1) + "h" : Math.round(min) + "m";
const memTone = (mb) => mb >= 4000 ? "crit" : mb >= 1500 ? "hot" : "";
const esc = (s) => (s ?? "").toString().replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const $ = (id) => document.getElementById(id);

/* ============================================================ svg widgets */
function sparkline(data, color, h = 34) {
  const w = 160;
  if (!data || data.length < 2) data = [0, 0];
  const min = Math.min(...data), max = Math.max(...data), rng = (max - min) || 1;
  const step = w / (data.length - 1);
  const pts = data.map((v, i) => [i * step, h - 4 - ((v - min) / rng) * (h - 8)]);
  const line = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  const area = line + ` L${w} ${h} L0 ${h} Z`;
  const gid = "sg" + Math.abs(String(color).split("").reduce((a, c) => a + c.charCodeAt(0), 0));
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none">
    <defs><linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="${color}" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>
    <path d="${area}" fill="url(#${gid})"/>
    <path d="${line}" fill="none" stroke="${color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}
function donut(pct, color, label) {
  const r = 30, c = 2 * Math.PI * r, off = c * (1 - Math.min(pct, 100) / 100);
  return `<div class="donut"><svg viewBox="0 0 74 74" width="74" height="74">
    <circle cx="37" cy="37" r="${r}" fill="none" stroke="var(--track)" stroke-width="7"/>
    <circle cx="37" cy="37" r="${r}" fill="none" stroke="${color}" stroke-width="7" stroke-linecap="round"
      stroke-dasharray="${c}" stroke-dashoffset="${off}" transform="rotate(-90 37 37)" style="transition:stroke-dashoffset .6s ease"/></svg>
    <div class="dlabel" style="color:${color}">${label}</div></div>`;
}
const meter = (pct, tone) => `<div class="meter"><i class="${tone || ""}" style="width:${Math.min(pct, 100)}%"></i></div>`;
const catChip = (c) => { const m = cat(c); return `<span class="cat-chip"><i style="background:${m.color}"></i><span>${esc(catLabel(c))}</span></span>`; };

/* ============================================================ markdown */
function mdToHtml(src) {
  const inline = (t) => esc(t)
    .replace(/`([^`]+)`/g, (_, c) => `<code>${c}</code>`)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1");
  const lines = (src || "").replace(/\r\n/g, "\n").split("\n");
  let html = "", i = 0, inUL = false, inOL = false;
  const closeLists = () => { if (inUL) { html += "</ul>"; inUL = false; } if (inOL) { html += "</ol>"; inOL = false; } };
  while (i < lines.length) {
    const line = lines[i];
    if (/^```/.test(line)) { closeLists(); i++; let code = ""; while (i < lines.length && !/^```\s*$/.test(lines[i])) { code += lines[i] + "\n"; i++; } i++; html += `<pre><code>${esc(code)}</code></pre>`; continue; }
    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) { closeLists(); html += `<div class="md-h">${inline(h[2])}</div>`; i++; continue; }
    const ul = line.match(/^\s*[-*+]\s+(.*)$/);
    if (ul) { if (inOL) { html += "</ol>"; inOL = false; } if (!inUL) { html += "<ul>"; inUL = true; } html += `<li>${inline(ul[1])}</li>`; i++; continue; }
    const ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (ol) { if (inUL) { html += "</ul>"; inUL = false; } if (!inOL) { html += "<ol>"; inOL = true; } html += `<li>${inline(ol[1])}</li>`; i++; continue; }
    if (line.trim() === "") { closeLists(); i++; continue; }
    closeLists(); html += `<p>${inline(line)}</p>`; i++;
  }
  closeLists();
  return html;
}

/* ============================================================ bridge */
async function api() {
  if (window.pywebview && window.pywebview.api) return window.pywebview.api;
  await new Promise((r) => window.addEventListener("pywebviewready", r, { once: true }));
  return window.pywebview.api;
}

/* ============================================================ i18n */
const I18N = {
  en: {
    brandSub: "Resource sentinel", navMonitor: "Monitor", navProcs: "Processes",
    navDisk: "Disk & Storage", navPlan: "Cleanup Plan", aiEngine: "AI Engine",
    language: "Language", light: "Light", dark: "Dark", searchPh: "Search processes…",
    askAi: "Ask AI", cancel: "Cancel", close: "Close", reanalyze: "Re-analyze",
    chatPh: "Ask a follow-up…  (Enter to send · Shift+Enter newline)",
    "page.procs.title": "Processes & Memory", "page.procs.sub": "Live view of every agent and heavy process on this machine",
    "page.disk.title": "Disk & Storage", "page.disk.sub": "Find reclaimable space across caches, containers and dependencies",
    "page.plan.title": "Cleanup Plan", "page.plan.sub": "An AI-assembled, human-approved checklist of safe reclaim actions",
    // health
    memory: "Memory", cpu: "CPU", swap: "Swap", activeAgents: "Active agents", agentMem: "Agent memory",
    acrossProjects: "across {n} projects", ofTotalRam: "{p}% of total RAM",
    pressureHigh: "Heavy pressure", pressureLow: "Light pressure",
    // toolbar
    live: "Live · refreshing every 5s", paused: "Paused", list: "List", tree: "Tree", allProcs: "All processes",
    // source bar / findings
    anomalyDetection: "Anomaly detection", items: "{n} findings", collapse: "Collapse", expand: "Expand",
    aiAssessment: "AI assessment", ruleEngine: "Rule engine · live", autoOff: "Auto-assess: off",
    everyMin: "Every {n} min", reassess: "Re-assess with AI", assessing: "Assessing…",
    analyzingTitle: "AI is analyzing your processes…",
    analyzingDetail: "Reading each command line and correlating idle time — a few seconds.",
    noAnomalies: "No anomalies detected", allNormal: "Everything is behaving normally.",
    aiVerdict: "AI verdict:", confidence: "confidence {c}", kill: "Kill", ask: "Ask",
    // proc table
    processes: "Processes", processTree: "Process tree", procCount: "{n} processes",
    colProcess: "Process", colCategory: "Category", colMemory: "Memory", colCpu: "CPU",
    colAge: "Age", colParentPort: "Parent / Port", colActions: "Actions", idle: "idle {v}",
    treeLoadFail: "Failed to load tree", noTree: "No agent process tree detected",
    askAiTitle: "Ask AI", suspendTitle: "Suspend", killTitle: "Kill",
    // disk
    scanning: "Scanning…", reclaimHint: "Across caches, containers and rebuildable dev dependencies — your data is left untouched.",
    rescan: "Rescan", drives: "Drives", hotspots: "Storage hotspots",
    scanningSizes: "Computing cache / model / Docker sizes…",
    deepTitle: "Full deep scan", deepDesc: "walk the entire disk to surface <b>any</b> largest folder, not just the presets above. Adapts to your machine.",
    startDeep: "Start deep scan", scanAgain: "Scan again",
    walkingFs: "Walking filesystem… scanned {n} folders", diskScanFail: "Scan failed: {e}",
    deepFail: "Deep scan failed: {e}", driveFree: "{g} GB free", reclaimable: "~{g} GB reclaimable",
    colItem: "Item", colSize: "Size", colReclaim: "Reclaim", col7day: "7-day growth", colPath: "Path",
    stable: "stable", largestFolders: "Largest folders found", largestFiles: "Largest single files (>1 GB)",
    colFolder: "Folder", scannedSummary: "Scanned {n} folders in {s}s",
    // reclaim labels
    "rc.safe": "Safe to clear", "rc.redownload": "Re-downloadable", "rc.container": "Container",
    "rc.devdep": "Rebuildable", "rc.user": "Your data", "rc.system": "System",
    // plan
    planTitle: "AI cleanup plan",
    planDesc: "The agent scans RAM + disk and proposes a checklist. <b>Numbers are measured, AI only judges risk — nothing runs until you approve.</b>",
    generatePlan: "Generate plan", noPlan: "No plan yet",
    noPlanDesc: "Generate a plan and the agent will assemble reclaimable items for your review.",
    buildingPlan: "Building cleanup plan…", buildingDesc: "Correlating process memory with disk hotspots.",
    aiSummary: "AI summary", ruleMode: "Rule mode", proposedActions: "Proposed actions",
    selectedTotal: "Selected {n} · est. reclaim", withRam: "(incl. RAM {g} GB)",
    planFootSub: "RAM frees immediately · disk caches deleted on disk",
    runActions: "Run selected actions", running: "Running…",
    confirmCleanupTitle: "Run cleanup actions?", runConfirm: "Run",
    confirmCleanupBody: "About to run <b>{n}</b> actions{risk}. This will actually terminate processes / delete caches.",
    riskSuffix: " (incl. medium/high risk)", planResultDone: "done", planResultSkip: "skipped",
    planFreed: "✓ Complete · {g} GB actually freed on C:", planFallback: "AI review unavailable; showing built-in rule defaults.",
    "risk.safe": "Safe", "risk.low": "Low risk", "risk.medium": "Medium", "risk.high": "High risk",
    // drawer
    "suggest.process": ["Is it safe to kill?", "Why is this flagged?", "Will I lose unsaved work?"],
    "suggest.system": ["Draft a cleanup plan", "What's using the most RAM?", "Any duplicate sessions?"],
    "suggest.tree": ["What are the children doing?", "Is the whole tree safe to kill?"],
    "iq.process": "What is this process? What's it doing? Is its usage normal? Is it safe to kill?",
    "iq.system": "What about the current system resources deserves attention? Give me the key advice.",
    "iq.tree": "What is this agent process tree doing? Explain each child process in a clear list, and flag which are normal vs. safe to kill.",
    systemOverview: "System overview", agentsGb: "{n} agents · {g} GB",
    processTreeTitle: "Process tree · {x}", treeSub: "Interpreting children via {e}",
    askAboutProcess: "Ask the AI about this process", analyzingChat: "Analyzing…",
    // misc
    readFail: "Read failed: {e}", engineSwitched: "AI engine switched to {n}",
    assessFail: "AI assessment failed: {e}", suspended: "Suspended PID {pid}",
    suspendFail: "Suspend failed: {e}", killedToast: "Closed PID {pid}", freedSuffix: " · freed {m}",
    killFail: "Close failed: {e}", planFailToast: "Plan generation failed: {e}", noCli: "No CLI",
    langSwitched: "Language switched to {n}",
    confirmKillTitle: "Terminate process?", confirmKillBtn: "Kill process",
    confirmKillBody: "This sends a terminate signal to <b>{name}</b> (PID <b>{pid}</b>){free}{tree}. It runs only after you confirm.",
    confirmKillFree: ", freeing <b>{m}</b>", confirmKillTree: " and its child processes",
    "cat.browser": "Browser", "cat.app": "App", "cat.system": "System", "cat.other": "Other",
  },
  "zh-TW": {
    brandSub: "資源哨兵", navMonitor: "監控", navProcs: "程序", navDisk: "磁碟 / 儲存",
    navPlan: "清理計畫", aiEngine: "AI 引擎", language: "語言", light: "淺色", dark: "深色",
    searchPh: "搜尋程序…", askAi: "問 AI", cancel: "取消", close: "關閉", reanalyze: "重新分析",
    chatPh: "追問…（Enter 送出 · Shift+Enter 換行）",
    "page.procs.title": "程序與記憶體", "page.procs.sub": "本機每個 agent 與重量級程序的即時檢視",
    "page.disk.title": "磁碟與儲存", "page.disk.sub": "在快取、容器與相依套件中找出可回收空間",
    "page.plan.title": "清理計畫", "page.plan.sub": "AI 擬定、你核可的安全回收清單",
    memory: "記憶體", cpu: "CPU", swap: "Swap", activeAgents: "活躍 agents", agentMem: "Agent 記憶體",
    acrossProjects: "橫跨 {n} 個專案", ofTotalRam: "佔總 RAM {p}%",
    pressureHigh: "壓力偏高", pressureLow: "壓力輕微",
    live: "即時 · 每 5 秒刷新", paused: "已暫停", list: "列表", tree: "樹狀", allProcs: "顯示全部程序",
    anomalyDetection: "異常偵測", items: "{n} 項", collapse: "收合", expand: "展開",
    aiAssessment: "AI 評估", ruleEngine: "規則引擎 · 即時", autoOff: "自動評估:關閉",
    everyMin: "每 {n} 分鐘", reassess: "用 AI 重新評估", assessing: "分析中…",
    analyzingTitle: "AI 正在分析你的程序…",
    analyzingDetail: "逐一讀取命令列、比對閒置時間 — 需要幾秒到數十秒。",
    noAnomalies: "沒有偵測到異常", allNormal: "一切運作正常。",
    aiVerdict: "AI 判斷:", confidence: "信心 {c}", kill: "關閉", ask: "問 AI",
    processes: "程序", processTree: "程序樹", procCount: "{n} 程序",
    colProcess: "程序", colCategory: "分類", colMemory: "記憶體", colCpu: "CPU",
    colAge: "存活", colParentPort: "父程序 / Port", colActions: "動作", idle: "閒置 {v}",
    treeLoadFail: "樹載入失敗", noTree: "沒有偵測到 agent 程序樹",
    askAiTitle: "問 AI", suspendTitle: "暫停", killTitle: "關閉",
    scanning: "掃描中…", reclaimHint: "橫跨快取、容器與可重建的相依套件 — 你的個人資料不會被動到。",
    rescan: "重新掃描", drives: "磁碟", hotspots: "儲存熱點",
    scanningSizes: "正在計算各快取 / 模型 / Docker 大小…",
    deepTitle: "全盤深掃", deepDesc: "走遍整顆磁碟,找出<b>任何</b>最大資料夾,不只上面的預設清單。適應你這台機器。",
    startDeep: "開始深掃", scanAgain: "再掃一次",
    walkingFs: "走訪檔案系統… 已掃 {n} 個資料夾", diskScanFail: "掃描失敗:{e}",
    deepFail: "深掃失敗:{e}", driveFree: "{g} GB 可用", reclaimable: "~{g} GB 可回收",
    colItem: "項目", colSize: "大小", colReclaim: "回收", col7day: "近 7 天成長", colPath: "路徑",
    stable: "持平", largestFolders: "找到的最大資料夾", largestFiles: "最大單一檔案（>1 GB）",
    colFolder: "資料夾", scannedSummary: "掃了 {n} 個資料夾,耗時 {s}s",
    "rc.safe": "純快取", "rc.redownload": "可重抓", "rc.container": "Docker",
    "rc.devdep": "相依套件", "rc.user": "個人資料", "rc.system": "系統",
    planTitle: "AI 清理計畫",
    planDesc: "Agent 掃描 RAM + 磁碟並提出一份清單。<b>數字是實測、AI 只負責判斷風險 — 你核可前不會執行任何動作。</b>",
    generatePlan: "產生計畫", noPlan: "還沒有計畫",
    noPlanDesc: "產生一份計畫,agent 會替你彙整可回收項目供你審閱。",
    buildingPlan: "正在擬定清理計畫…", buildingDesc: "把程序記憶體與磁碟熱點交叉比對。",
    aiSummary: "AI 摘要", ruleMode: "規則模式", proposedActions: "建議動作",
    selectedTotal: "已選 {n} 項 · 預估回收", withRam: "(含 RAM {g} GB)",
    planFootSub: "RAM 立即釋放 · 磁碟快取會實際刪除",
    runActions: "執行選取的動作", running: "執行中…",
    confirmCleanupTitle: "執行清理動作?", runConfirm: "執行",
    confirmCleanupBody: "即將執行 <b>{n}</b> 個動作{risk}。這會實際關閉程序 / 刪除快取。",
    riskSuffix: "(含中/高風險)", planResultDone: "完成", planResultSkip: "略過",
    planFreed: "✓ 完成 · C: 實際釋放 {g} GB", planFallback: "AI 判讀未取得,以下用內建規則的預設建議。",
    "risk.safe": "零風險", "risk.low": "低風險", "risk.medium": "中風險", "risk.high": "高風險",
    "suggest.process": ["可以安全關閉嗎?", "為什麼被標記?", "會遺失未存檔的工作嗎?"],
    "suggest.system": ["幫我擬一份清理計畫", "什麼最吃 RAM?", "有重複的 session 嗎?"],
    "suggest.tree": ["子程序各自在做什麼?", "整棵樹可以安全關閉嗎?"],
    "iq.process": "這是什麼程序?在做什麼?佔用正常嗎?可以安全關閉嗎?",
    "iq.system": "目前系統資源有什麼該注意的?給我重點建議。",
    "iq.tree": "這棵 agent 程序樹在做什麼?請用清楚的條列逐一解讀每個子程序的用途,並標出哪些正常、哪些可能可安全關閉。",
    systemOverview: "系統總覽", agentsGb: "{n} 個 agents · {g} GB",
    processTreeTitle: "程序樹 · {x}", treeSub: "透過 {e} 解讀子程序",
    askAboutProcess: "詢問 AI 關於此程序", analyzingChat: "分析中…",
    readFail: "讀取失敗:{e}", engineSwitched: "AI 引擎切換為 {n}",
    assessFail: "AI 評估失敗:{e}", suspended: "已暫停 PID {pid}",
    suspendFail: "暫停失敗:{e}", killedToast: "已關閉 PID {pid}", freedSuffix: " · 釋放 {m}",
    killFail: "關閉失敗:{e}", planFailToast: "產生計畫失敗:{e}", noCli: "無 CLI",
    langSwitched: "語言已切換為 {n}",
    confirmKillTitle: "關閉程序?", confirmKillBtn: "關閉程序",
    confirmKillBody: "這會對 <b>{name}</b>(PID <b>{pid}</b>)送出結束訊號{free}{tree}。確認後才會執行。",
    confirmKillFree: ",釋放 <b>{m}</b>", confirmKillTree: " 並含其子程序",
    "cat.browser": "瀏覽器", "cat.app": "應用程式", "cat.system": "系統", "cat.other": "其他",
  },
  "zh-CN": {
    brandSub: "资源哨兵", navMonitor: "监控", navProcs: "进程", navDisk: "磁盘 / 存储",
    navPlan: "清理计划", aiEngine: "AI 引擎", language: "语言", light: "浅色", dark: "深色",
    searchPh: "搜索进程…", askAi: "问 AI", cancel: "取消", close: "关闭", reanalyze: "重新分析",
    chatPh: "追问…（Enter 发送 · Shift+Enter 换行）",
    "page.procs.title": "进程与内存", "page.procs.sub": "本机每个 agent 与重量级进程的实时视图",
    "page.disk.title": "磁盘与存储", "page.disk.sub": "在缓存、容器与依赖中找出可回收空间",
    "page.plan.title": "清理计划", "page.plan.sub": "AI 拟定、你核准的安全回收清单",
    memory: "内存", cpu: "CPU", swap: "Swap", activeAgents: "活跃 agents", agentMem: "Agent 内存",
    acrossProjects: "横跨 {n} 个项目", ofTotalRam: "占总内存 {p}%",
    pressureHigh: "压力偏高", pressureLow: "压力轻微",
    live: "实时 · 每 5 秒刷新", paused: "已暂停", list: "列表", tree: "树状", allProcs: "显示全部进程",
    anomalyDetection: "异常检测", items: "{n} 项", collapse: "收起", expand: "展开",
    aiAssessment: "AI 评估", ruleEngine: "规则引擎 · 实时", autoOff: "自动评估:关闭",
    everyMin: "每 {n} 分钟", reassess: "用 AI 重新评估", assessing: "分析中…",
    analyzingTitle: "AI 正在分析你的进程…",
    analyzingDetail: "逐一读取命令行、比对空闲时间 — 需要几秒到数十秒。",
    noAnomalies: "没有检测到异常", allNormal: "一切运行正常。",
    aiVerdict: "AI 判断:", confidence: "置信度 {c}", kill: "关闭", ask: "问 AI",
    processes: "进程", processTree: "进程树", procCount: "{n} 进程",
    colProcess: "进程", colCategory: "分类", colMemory: "内存", colCpu: "CPU",
    colAge: "存活", colParentPort: "父进程 / Port", colActions: "操作", idle: "空闲 {v}",
    treeLoadFail: "树加载失败", noTree: "没有检测到 agent 进程树",
    askAiTitle: "问 AI", suspendTitle: "暂停", killTitle: "关闭",
    scanning: "扫描中…", reclaimHint: "横跨缓存、容器与可重建的依赖 — 你的个人数据不会被动到。",
    rescan: "重新扫描", drives: "磁盘", hotspots: "存储热点",
    scanningSizes: "正在计算各缓存 / 模型 / Docker 大小…",
    deepTitle: "全盘深扫", deepDesc: "走遍整块磁盘,找出<b>任何</b>最大文件夹,不只上面的预设清单。适应你这台机器。",
    startDeep: "开始深扫", scanAgain: "再扫一次",
    walkingFs: "遍历文件系统… 已扫 {n} 个文件夹", diskScanFail: "扫描失败:{e}",
    deepFail: "深扫失败:{e}", driveFree: "{g} GB 可用", reclaimable: "~{g} GB 可回收",
    colItem: "项目", colSize: "大小", colReclaim: "回收", col7day: "近 7 天增长", colPath: "路径",
    stable: "持平", largestFolders: "找到的最大文件夹", largestFiles: "最大单个文件（>1 GB）",
    colFolder: "文件夹", scannedSummary: "扫了 {n} 个文件夹,耗时 {s}s",
    "rc.safe": "纯缓存", "rc.redownload": "可重下", "rc.container": "Docker",
    "rc.devdep": "依赖包", "rc.user": "个人数据", "rc.system": "系统",
    planTitle: "AI 清理计划",
    planDesc: "Agent 扫描 RAM + 磁盘并提出一份清单。<b>数字是实测、AI 只负责判断风险 — 你核准前不会执行任何操作。</b>",
    generatePlan: "生成计划", noPlan: "还没有计划",
    noPlanDesc: "生成一份计划,agent 会替你汇整可回收项目供你审阅。",
    buildingPlan: "正在拟定清理计划…", buildingDesc: "把进程内存与磁盘热点交叉比对。",
    aiSummary: "AI 摘要", ruleMode: "规则模式", proposedActions: "建议操作",
    selectedTotal: "已选 {n} 项 · 预估回收", withRam: "(含 RAM {g} GB)",
    planFootSub: "RAM 立即释放 · 磁盘缓存会实际删除",
    runActions: "执行选中的操作", running: "执行中…",
    confirmCleanupTitle: "执行清理操作?", runConfirm: "执行",
    confirmCleanupBody: "即将执行 <b>{n}</b> 个操作{risk}。这会实际关闭进程 / 删除缓存。",
    riskSuffix: "(含中/高风险)", planResultDone: "完成", planResultSkip: "跳过",
    planFreed: "✓ 完成 · C: 实际释放 {g} GB", planFallback: "AI 判读未取得,以下用内置规则的默认建议。",
    "risk.safe": "零风险", "risk.low": "低风险", "risk.medium": "中风险", "risk.high": "高风险",
    "suggest.process": ["可以安全关闭吗?", "为什么被标记?", "会丢失未保存的工作吗?"],
    "suggest.system": ["帮我拟一份清理计划", "什么最吃内存?", "有重复的 session 吗?"],
    "suggest.tree": ["子进程各自在做什么?", "整棵树可以安全关闭吗?"],
    "iq.process": "这是什么进程?在做什么?占用正常吗?可以安全关闭吗?",
    "iq.system": "目前系统资源有什么该注意的?给我重点建议。",
    "iq.tree": "这棵 agent 进程树在做什么?请用清楚的条列逐一解读每个子进程的用途,并标出哪些正常、哪些可能可安全关闭。",
    systemOverview: "系统总览", agentsGb: "{n} 个 agents · {g} GB",
    processTreeTitle: "进程树 · {x}", treeSub: "通过 {e} 解读子进程",
    askAboutProcess: "询问 AI 关于此进程", analyzingChat: "分析中…",
    readFail: "读取失败:{e}", engineSwitched: "AI 引擎切换为 {n}",
    assessFail: "AI 评估失败:{e}", suspended: "已暂停 PID {pid}",
    suspendFail: "暂停失败:{e}", killedToast: "已关闭 PID {pid}", freedSuffix: " · 释放 {m}",
    killFail: "关闭失败:{e}", planFailToast: "生成计划失败:{e}", noCli: "无 CLI",
    langSwitched: "语言已切换为 {n}",
    confirmKillTitle: "关闭进程?", confirmKillBtn: "关闭进程",
    confirmKillBody: "这会对 <b>{name}</b>(PID <b>{pid}</b>)发送结束信号{free}{tree}。确认后才会执行。",
    confirmKillFree: ",释放 <b>{m}</b>", confirmKillTree: " 并含其子进程",
    "cat.browser": "浏览器", "cat.app": "应用", "cat.system": "系统", "cat.other": "其他",
  },
};
function t(key, v) {
  const tbl = I18N[S.lang] || I18N.en;
  let s = tbl[key] !== undefined ? tbl[key] : I18N.en[key];
  if (s === undefined) s = key;
  if (Array.isArray(s)) return s;
  if (v) for (const k in v) s = s.split("{" + k + "}").join(v[k]);
  return s;
}
const LANG_NAME = { en: "English", "zh-TW": "繁體中文", "zh-CN": "简体中文" };

/* ============================================================ state */
const S = {
  view: "procs",
  lang: localStorage.getItem("agt-lang") || "en",
  theme: localStorage.getItem("agt-theme") || "dark",
  includeNoise: true,
  autoRefresh: true,
  treeMode: false,
  engine: null,
  sort: { key: "mem", dir: "desc" },
  search: "",
  system: null,
  procs: [],          // mapped process objects
  ruleFindings: [],
  aiFindings: null,   // {findings, ts, engine} | null
  aiByLang: {},       // lang -> last assessment, so toggling language is free/instant
  assessing: false,
  findingsCollapsed: false,
  assessIntervalMin: 0,   // auto re-assess interval (minutes); 0 = manual only
  _findSig: null,         // signature of last-painted findings (flicker guard)
  ramHist: [],
  cpuHist: [],
  flags: {},          // pid -> severity
  warming: true,
};

/* ============================================================ toast */
let toastSeq = 0;
function toast(msg, kind = "info") {
  const id = ++toastSeq;
  const w = $("toastWrap");
  const el = document.createElement("div");
  el.className = "toast " + kind;
  const i = { ok: "check", err: "x", info: "info" }[kind] || "info";
  el.innerHTML = `<span class="t-ico">${ic(i, 13)}</span>${esc(msg)}`;
  w.appendChild(el);
  setTimeout(() => el.remove(), 2800);
}

/* ============================================================ confirm modal */
let confirmCb = null;
function askConfirm({ tone, title, body, confirm, onConfirm }) {
  $("modalIco").className = "modal-ico " + (tone || "");
  $("modalIco").innerHTML = ic(tone === "warn" ? "pause" : "trash", 20);
  $("modalTitle").textContent = title;
  $("modalBody").innerHTML = body;
  const cbtn = $("modalConfirm");
  cbtn.textContent = confirm || t("runConfirm");
  cbtn.className = "btn " + (tone === "warn" ? "" : "danger");
  confirmCb = onConfirm;
  $("modalScrim").classList.add("show");
}
function closeModal() { $("modalScrim").classList.remove("show"); confirmCb = null; }

/* ============================================================ process mapping */
function mapProc(p) {
  return {
    pid: p.pid, name: p.label || p.name, cat: p.category, mem: p.mem_mb, cpu: p.cpu,
    age: p.age_hr, idle: p.idle_min, project: p.project,
    parent: p.parent_alive ? `${p.parent_name || "?"} · ${p.ppid}` : `✕ ${p.parent_name || "gone"}`,
    gone: !p.parent_alive, port: (p.ports && p.ports[0]) || null,
    children: p.children, cmdline: p.cmdline,
  };
}

/* ============================================================ health strip */
function renderHealth() {
  const s = S.system;
  const el = $("healthStrip");
  if (!s) { el.innerHTML = ""; return; }
  const agents = S.procs.filter((p) => !NOISE_CATS.has(p.cat));
  const agentCount = agents.length;
  const agentMemGb = +(agents.reduce((a, p) => a + p.mem, 0) / 1024).toFixed(1);
  const projects = new Set(agents.map((p) => p.project).filter(Boolean)).size;
  const ramTone = s.ram_pct >= 90 ? "crit" : s.ram_pct >= 80 ? "warn" : "ok";
  const cpuTone = s.cpu_pct >= 85 ? "crit" : s.cpu_pct >= 60 ? "warn" : "ok";
  const swapPct = s.swap_total_gb ? (s.swap_used_gb / s.swap_total_gb) * 100 : 0;
  const cpuColor = cpuTone === "crit" ? "var(--crit)" : cpuTone === "warn" ? "var(--warn)" : "var(--ok)";
  el.innerHTML = `
    <div class="hcard">
      <div class="h-top">
        <div class="h-label">${ic("memory", 14)}${t("memory")}</div>
        <span class="statpill ${ramTone}">${s.ram_pct}%</span></div>
      <div class="h-val">${s.ram_used_gb}<small>/ ${s.ram_total_gb} GB</small></div>
      ${meter(s.ram_pct, ramTone)}
      <div class="h-spark">${sparkline(S.ramHist, "var(--accent)")}</div>
    </div>
    <div class="hcard">
      <div class="h-top">
        <div class="h-label">${ic("cpu", 14)}${t("cpu")}</div>
        <span class="statpill ${cpuTone}">${s.cpu_pct}%</span></div>
      <div class="h-val">${s.cpu_pct}<small>%</small></div>
      <div class="h-spark" style="margin-top:2px">${sparkline(S.cpuHist, cpuColor)}</div>
    </div>
    <div class="hcard">
      <div class="h-label">${ic("drive", 14)}${t("swap")}</div>
      <div class="h-val">${s.swap_used_gb}<small>/ ${s.swap_total_gb}</small></div>
      ${meter(swapPct, swapPct >= 50 ? "warn" : "ok")}
      <div class="h-meta">${swapPct >= 50 ? t("pressureHigh") : t("pressureLow")}</div>
    </div>
    <div class="hcard">
      <div class="h-label">${ic("brain", 14)}${t("activeAgents")}</div>
      <div class="h-val">${agentCount}</div>
      <div class="h-meta">${t("acrossProjects", { n: projects })}</div>
    </div>
    <div class="hcard">
      <div class="h-label">${ic("layers", 14)}${t("agentMem")}</div>
      <div class="h-val">${agentMemGb}<small>GB</small></div>
      <div class="h-meta">${t("ofTotalRam", { p: s.ram_total_gb ? Math.round(agentMemGb / s.ram_total_gb * 100) : 0 })}</div>
    </div>`;
}

/* ============================================================ Processes view */
const SEV_ICON = { critical: "alertOct", warn: "alertTri", info: "info" };

function buildProcShell() {
  $("procToolbar").innerHTML = `
    <div style="display:flex;align-items:center;gap:14px;margin:0 2px 16px;flex-wrap:wrap">
      <div class="live-dot ${S.autoRefresh ? "on" : "off"}" id="liveDot"><i></i>${S.autoRefresh ? t("live") : t("paused")}</div>
      <div style="flex:1"></div>
      <div class="seg" id="modeSeg">
        <button class="${!S.treeMode ? "on" : ""}" data-mode="list">${ic("layers", 15)}${t("list")}</button>
        <button class="${S.treeMode ? "on" : ""}" data-mode="tree">${ic("box", 15)}${t("tree")}</button>
      </div>
      <div class="switch ${S.includeNoise ? "on" : ""}" data-switch="noise"><span class="track"><span class="knob"></span></span>${t("allProcs")}</div>
    </div>`;
  $("viewBody").innerHTML = `
    <div class="fade-in">
      <div class="source-bar" id="sourceBar"></div>
      <div id="findingsBox"></div>
      <div class="section-head">
        <h2 id="procTableTitle">${ic("layers", 17)}${t("processes")}</h2>
        <span class="count-tag" id="procCount"></span>
      </div>
      <div class="panel" id="procPanel"></div>
    </div>`;
}

function activeFindings() {
  if (S.aiFindings) return S.aiFindings.findings || [];
  return S.ruleFindings || [];
}
function recomputeFlags() {
  const rank = { critical: 0, warn: 1, info: 2 };
  const out = {};
  for (const f of activeFindings()) for (const pid of f.pids || []) {
    if (!(pid in out) || rank[f.severity] < rank[out[pid]]) out[pid] = f.severity;
  }
  S.flags = out;
  const crit = activeFindings().filter((f) => f.severity === "critical").length;
  const badge = $("navCrit");
  if (crit > 0) { badge.hidden = false; badge.textContent = crit; } else badge.hidden = true;
}

// Findings render is split so the periodic 5s refresh never re-paints the cards
// unless their content actually changed (no more flicker). The source-bar (with
// the live "分析中…" button) and the cards have separate lifecycles.
function findingsSignature(fs) {
  return fs.map((f) => f.severity + "|" + f.title + "|" + (f.pids || []).join(",")).join("§");
}

function renderFindings() {        // full render — view switch / assess start+end
  recomputeFlags();
  renderSourceBar();
  renderFindingCards(true);
}

function renderSourceBar() {
  const sb = $("sourceBar");
  if (!sb) return;
  const fs = activeFindings();
  const isAi = !!S.aiFindings;
  const chev = S.findingsCollapsed ? "chevDown" : "chevUp";
  sb.innerHTML = `
    <div class="section-head" style="margin:0;flex:1">
      <h2>${ic("activity", 17)}${t("anomalyDetection")}</h2>
      <span class="count-tag" id="findCount">${t("items", { n: fs.length })}</span>
      <button class="iconbtn sm" id="findCollapse" title="${S.findingsCollapsed ? t("expand") : t("collapse")}" style="width:26px;height:26px">${ic(chev, 15)}</button>
    </div>
    <div class="source-chip ${isAi ? "ai" : ""}">
      ${isAi ? ic("sparkles", 12) + `<span>${t("aiAssessment")} · <b>${esc(S.aiFindings.engine || S.engine || "")}</b></span>` : ic("gauge", 12) + t("ruleEngine")}
    </div>
    <select class="input" id="assessEvery" style="width:auto">
      <option value="0">${t("autoOff")}</option>
      <option value="2">${t("everyMin", { n: 2 })}</option>
      <option value="5">${t("everyMin", { n: 5 })}</option>
      <option value="10">${t("everyMin", { n: 10 })}</option>
      <option value="30">${t("everyMin", { n: 30 })}</option>
    </select>
    <button class="btn primary sm" id="assessBtn" ${S.assessing ? "disabled" : ""}>
      ${S.assessing ? '<span class="spin"></span>' : ic("sparkles", 13)}${S.assessing ? t("assessing") : t("reassess")}
    </button>`;
  $("assessEvery").value = String(S.assessIntervalMin);
}

function renderFindingCards(force) {
  const fb = $("findingsBox");
  if (!fb) return;
  const fs = activeFindings();
  const sig = (S.assessing && !S.aiFindings) ? "__assessing__" : findingsSignature(fs);
  if (!force && sig === S._findSig) { fb.hidden = S.findingsCollapsed; return; }
  S._findSig = sig;
  if (S.assessing && !S.aiFindings) {
    fb.innerHTML = `<div class="findings"><div class="finding info">
      <div class="f-ico"><span class="spin"></span></div>
      <div class="f-main"><div class="f-title">${t("analyzingTitle")}</div>
        <div class="f-detail">${t("analyzingDetail")}</div></div></div></div>`;
  } else if (!fs.length) {
    fb.innerHTML = `<div class="findings"><div class="empty-state">
      <div class="es-ico">${ic("checkCircle", 24)}</div>
      <b>${t("noAnomalies")}</b>${t("allNormal")}</div></div>`;
  } else {
    fb.innerHTML = `<div class="findings">${fs.map((f, i) => findingCard(f, i)).join("")}</div>`;
  }
  fb.hidden = S.findingsCollapsed;
}

// periodic refresh: only updates the count + re-paints cards if they changed
function updateFindingsLive() {
  recomputeFlags();
  const cnt = $("findCount");
  if (cnt) cnt.textContent = t("items", { n: activeFindings().length });
  renderFindingCards(false);
}

function toggleFindingsCollapse() {
  S.findingsCollapsed = !S.findingsCollapsed;
  const fb = $("findingsBox");
  if (fb) fb.hidden = S.findingsCollapsed;
  const btn = $("findCollapse");
  if (btn) { btn.innerHTML = ic(S.findingsCollapsed ? "chevDown" : "chevUp", 15); btn.title = S.findingsCollapsed ? t("expand") : t("collapse"); }
}

// auto re-assess on an interval (default off). Skips a tick if one is in-flight.
let assessEveryTimer = null;
function setAssessInterval(min) {
  S.assessIntervalMin = min;
  if (assessEveryTimer) { clearInterval(assessEveryTimer); assessEveryTimer = null; }
  if (min > 0) assessEveryTimer = setInterval(() => { if (!S.assessing) runAssess(); }, min * 60 * 1000);
}

function findingCard(f, i) {
  const detail = esc(f.detail).replace(/PID (\d+)/g, "PID <b>$1</b>").replace(/(\d[\d.]*\s?(GB|MB|h))/g, "<b>$1</b>");
  const canKill = f.action === "kill" || f.action === "kill-tree" || (f.pids && f.pids.length);
  const tree = f.action === "kill-tree";
  const verdict = f.verdict ? `<div class="f-detail" style="margin-top:5px;opacity:.92"><b>${t("aiVerdict")}</b>${esc(f.verdict)}${f.confidence ? ` <span style="opacity:.6">(${t("confidence", { c: esc(f.confidence) })})</span>` : ""}</div>` : "";
  return `<div class="finding ${f.severity} fade-in">
    <div class="f-ico">${ic(SEV_ICON[f.severity] || "info", 17)}</div>
    <div class="f-main">
      <div class="f-title">${esc(f.title)}<span class="sev-tag ${f.severity}">${f.severity}</span></div>
      <div class="f-detail">${detail}</div>${verdict}
    </div>
    <div class="f-actions">
      ${canKill ? `<button class="btn danger sm" data-kill="${f.pids[0]}" data-tree="${tree}">${ic("trash", 13)}${t("kill")}</button>` : ""}
      <button class="btn sm" data-ask-finding="${i}">${ic("sparkles", 13)}${t("ask")}</button>
    </div></div>`;
}

function filteredProcs() {
  let arr = S.procs.filter((p) => S.includeNoise || !NOISE_CATS.has(p.cat));
  const q = S.search.trim().toLowerCase();
  if (q) arr = arr.filter((p) => (p.name || "").toLowerCase().includes(q) || (p.project || "").toLowerCase().includes(q) || String(p.pid).includes(q));
  return arr;
}
function sortProcs(arr) {
  const k = S.sort.key, dir = S.sort.dir === "desc" ? -1 : 1;
  return arr.slice().sort((a, b) => {
    let av = a[k], bv = b[k];
    if (typeof av === "string") return av.localeCompare(bv) * dir;
    return ((av ?? 0) - (bv ?? 0)) * dir;
  });
}

async function renderProcTable() {
  const panel = $("procPanel"), title = $("procTableTitle"), count = $("procCount");
  if (!panel) return;
  if (S.treeMode) {
    title.innerHTML = ic("layers", 17) + t("processTree");
    const a = await api();
    const r = await a.process_tree();
    if (!r || !r.ok) { panel.innerHTML = `<div style="padding:20px;color:var(--crit-tx)">${t("treeLoadFail")}</div>`; return; }
    if (!r.trees.length) { panel.innerHTML = `<div style="padding:20px;color:var(--muted-solid)">${t("noTree")}</div>`; count.textContent = t("procCount", { n: 0 }); return; }
    let rows = "", n = 0;
    const walk = (node, depth, prefix, isLast) => {
      n++;
      const branch = depth === 0 ? "" : prefix + (isLast ? "└─ " : "├─ ");
      const m = cat(node.category);
      rows += `<div class="tree-row" data-ask-${depth === 0 ? "tree" : "proc"}="${node.pid}" data-label="${esc(node.label)}">
        <div class="tnode"><span class="tbranch">${esc(branch)}</span>
          <span class="tname${depth ? " child" : ""}">${esc(node.label)}</span>
          <span class="pid">· ${node.pid}</span></div>
        <div class="tcol">${esc(m.label)}</div>
        <div class="tcol ${memTone(node.mem_mb)}">${fmtMem(node.mem_mb)}</div></div>`;
      const ch = node.children || [];
      ch.forEach((c, i) => walk(c, depth + 1, prefix + (depth === 0 ? "" : (isLast ? "   " : "│  ")), i === ch.length - 1));
    };
    r.trees.forEach((t) => walk(t, 0, "", true));
    panel.innerHTML = `<div class="tbl-head" style="grid-template-columns:1fr 110px 80px">
      <span>${t("colProcess")}</span><span class="ralign">${t("colCategory")}</span><span class="ralign">${t("colMemory")}</span></div>${rows}`;
    count.textContent = t("procCount", { n });
    return;
  }
  title.innerHTML = ic("layers", 17) + t("processes");
  const procs = sortProcs(filteredProcs());
  count.textContent = t("procCount", { n: procs.length });
  const th = (id, label, ralign) => {
    const active = S.sort.key === id;
    const i = active ? (S.sort.dir === "desc" ? "chevDown" : "chevUp") : "sort";
    return `<span class="srt${active ? " active" : ""}${ralign ? " ralign" : ""}" data-sort="${id}">${label}${ic(i, 12)}</span>`;
  };
  panel.innerHTML = `<div class="tbl-head">
    ${th("name", t("colProcess"))}${th("cat", t("colCategory"))}${th("mem", t("colMemory"))}${th("cpu", t("colCpu"), true)}${th("age", t("colAge"), true)}
    <span>${t("colParentPort")}</span><span class="ralign">${t("colActions")}</span></div>${procs.map(procRow).join("")}`;
}

function procRow(p) {
  const m = cat(p.cat), tone = memTone(p.mem);
  const memPct = Math.min(100, (p.mem / 6000) * 100);
  const flag = S.flags[p.pid];
  return `<div class="prow">
    <div class="p-id">
      <span class="p-flag ${flag || ""}"></span>
      <span class="p-ico" style="background:${m.color}22;color:${m.color}">${m.glyph}</span>
      <div class="p-meta"><div class="p-name" title="${esc(p.cmdline)}">${esc(p.name)}</div>
        <div class="p-sub"><span class="pid">PID ${p.pid}</span>${p.project ? `<span class="proj">${esc(p.project)}</span>` : ""}</div></div>
    </div>
    <div>${catChip(p.cat)}</div>
    <div class="mem-cell"><span class="mv ${tone}">${fmtMem(p.mem)}</span>
      <div class="mbar"><i class="${tone}" style="width:${memPct}%"></i></div></div>
    <div class="cpu-cell${p.cpu >= 20 ? " hot" : ""}">${p.cpu.toFixed(1)}%</div>
    <div class="age-cell">${fmtAge(p.age)}<span class="idle${p.idle >= 120 ? " hot" : ""}">${t("idle", { v: fmtIdle(p.idle) })}</span></div>
    <div class="pp-cell"><span class="par${p.gone ? " gone" : ""}">${esc(p.parent)}</span>${p.port ? `<span class="port-chip">:${p.port}</span>` : ""}</div>
    <div class="row-actions">
      <button class="iconbtn sm" style="width:28px;height:28px" title="${t("askAiTitle")}" data-ask-proc="${p.pid}">${ic("sparkles", 14)}</button>
      <button class="iconbtn sm" style="width:28px;height:28px" title="${t("suspendTitle")}" data-suspend="${p.pid}">${ic("pause", 14)}</button>
      <button class="iconbtn sm" style="width:28px;height:28px;color:var(--crit-tx)" title="${t("killTitle")}" data-kill="${p.pid}" data-tree="false">${ic("trash", 14)}</button>
    </div></div>`;
}

/* ============================================================ Disk view */
const rcLabel = (k) => t("rc." + k);
let diskPoll = null, deepPoll = null, diskDirty = false;

function renderDiskShell() {
  $("viewBody").innerHTML = `
    <div class="fade-in">
      <div class="reclaim-banner">
        <div class="rb-ico">${ic("sparkles", 20)}</div>
        <div style="flex:1">
          <div class="rb-big" id="diskReclaim">${t("scanning")}</div>
          <div class="rb-sub">${t("reclaimHint")}</div>
        </div>
        <button class="btn" id="diskRescan">${ic("refresh", 15)}${t("rescan")}</button>
      </div>
      <div class="section-head"><h2>${ic("drive", 17)}${t("drives")}</h2></div>
      <div class="drive-grid" id="diskDrives"></div>
      <div class="section-head"><h2>${ic("flame", 17)}${t("hotspots")}</h2><span class="count-tag" id="diskCount"></span></div>
      <div class="panel" id="diskPanel"><div style="padding:24px;color:var(--muted-solid)"><span class="spin"></span> ${t("scanningSizes")}</div></div>
      <div class="deep-cta" style="flex-wrap:wrap">
        <div class="dc-ico">${ic("scan", 19)}</div>
        <div class="dc-txt"><b>${t("deepTitle")}</b> — ${t("deepDesc")}</div>
        <select class="input" id="deepDrive" style="width:auto"></select>
        <button class="btn primary" id="deepBtn">${ic("scan", 15)}${t("startDeep")}</button>
        <div id="deepProgWrap" style="flex-basis:100%" hidden>
          <div style="font-size:12px;color:var(--muted-solid);margin-bottom:4px" id="deepProgTxt"></div>
          <div class="deep-progress"><i id="deepBar" style="width:6%"></i></div>
        </div>
      </div>
      <div id="deepResults"></div>
    </div>`;
}

async function loadDisk(force) {
  const a = await api();
  renderDiskShell();
  const dr = await a.disk_drives();          // instant — always repopulate
  renderDrives(dr.drives);
  populateDeepDrives(dr.drives);
  if (!force && !diskDirty) {                 // reuse the server-side cache
    const cached = await a.disk_result();
    if (cached.state === "done") { renderDisk(cached.data); return; }
    if (cached.state === "scanning") { pollDisk(); return; }
  }
  diskDirty = false;
  await a.disk_scan();
  pollDisk();
}
function pollDisk() {
  if (diskPoll) clearInterval(diskPoll);
  diskPoll = setInterval(async () => {
    const a = await api();
    const r = await a.disk_result();
    if (r.state === "scanning") return;
    clearInterval(diskPoll); diskPoll = null;
    if (r.state === "done") renderDisk(r.data);
    else { const p = $("diskPanel"); if (p) p.innerHTML = `<div style="padding:24px;color:var(--crit-tx)">${t("diskScanFail", { e: esc(r.error || "") })}</div>`; }
  }, 1000);
}

function driveColor(pct) { return pct >= 90 ? "var(--crit)" : pct >= 75 ? "var(--warn)" : "var(--accent)"; }
function renderDrives(drives) {
  const el = $("diskDrives"); if (!el) return;
  el.innerHTML = drives.map((d) => {
    const pct = d.pct ?? Math.round((d.used_gb / d.total_gb) * 100);
    return `<div class="drive-card">${donut(pct, driveColor(pct), pct + "%")}
      <div class="drive-info"><div class="dn">${esc(d.mount)}</div>
        <div class="dmeta">${d.used_gb} / ${d.total_gb} GB</div>
        <div class="dfree">${t("driveFree", { g: d.free_gb ?? (d.total_gb - d.used_gb) })}</div></div></div>`;
  }).join("");
}

const DISK_ICON = { model: "model", docker: "box", node: "package", py: "terminal", build: "hammer", folder: "folder" };
function renderDisk(data) {
  renderDrives(data.drives);
  const rb = $("diskReclaim"); if (rb) rb.textContent = t("reclaimable", { g: data.reclaimable_gb });
  const hot = (data.hotspots || []).filter((h) => h.exists || h.gb > 0);
  const cnt = $("diskCount"); if (cnt) cnt.textContent = t("items", { n: hot.length });
  const panel = $("diskPanel"); if (!panel) return;
  let rows = `<div class="disk-head"><span>${t("colItem")}</span><span>${t("colCategory")}</span><span>${t("colSize")}</span><span>${t("colReclaim")}</span><span>${t("col7day")}</span><span>${t("colPath")}</span></div>`;
  rows += hot.map((h) => {
    let growth = `<span class="growth-flat">– ${t("stable")}</span>`;
    if (h.growth) {
      const d = h.growth.delta_gb;
      if (d > 0.1) growth = `<span class="growth-up">▲ +${d.toFixed(1)} GB</span>`;
      else if (d < -0.1) growth = `<span class="growth-down">▼ ${Math.abs(d).toFixed(1)} GB</span>`;
    }
    return `<div class="disk-row">
      <div class="disk-item"><span class="di-ico">${ic(DISK_ICON[h.icon] || "folder", 15)}</span>${esc(h.label)}</div>
      <span style="color:var(--muted-solid)">${esc(rcLabel(h.reclaim))}</span>
      <span class="num">${h.gb.toFixed(1)} GB</span>
      <span><span class="reclaim-tag reclaim-${h.reclaim}">${rcLabel(h.reclaim)}</span></span>
      ${growth}
      <span class="disk-path" title="${esc(h.path)}">${esc(h.path)}</span></div>`;
  }).join("");
  panel.innerHTML = rows;
}

function populateDeepDrives(drives) {
  const sel = $("deepDrive"); if (!sel) return;     // shell is rebuilt each visit → always repopulate
  sel.innerHTML = drives.map((d) => `<option value="${esc(d.mount)}">${esc(d.mount)}</option>`).join("");
}

async function startDeep() {
  const a = await api();
  const root = $("deepDrive").value;
  $("deepBtn").disabled = true;
  $("deepProgWrap").hidden = false;
  $("deepResults").innerHTML = "";
  await a.disk_deep_scan(root);
  if (deepPoll) clearInterval(deepPoll);
  let pct = 6;
  deepPoll = setInterval(async () => {
    const r = await a.disk_deep_result();
    if (r.state === "scanning") {
      pct = Math.min(94, pct + 3);
      $("deepBar").style.width = pct + "%";
      $("deepProgTxt").textContent = t("walkingFs", { n: (r.progress || 0).toLocaleString() });
      return;
    }
    clearInterval(deepPoll); deepPoll = null;
    $("deepBtn").disabled = false;
    $("deepProgWrap").hidden = true;
    if (r.state === "done") renderDeep(r.data);
    else $("deepResults").innerHTML = `<div style="padding:20px;color:var(--crit-tx)">${t("deepFail", { e: esc(r.error || "") })}</div>`;
  }, 1000);
}

function renderDeep(data) {
  const dirCols = "grid-template-columns:minmax(160px,1.6fr) 1fr .8fr 3fr";
  let html = `<div class="fade-in" style="margin-top:16px">
    <div class="section-head"><h2>${ic("folder", 16)}${t("largestFolders")}</h2></div>
    <div class="panel">
      <div class="disk-head" style="${dirCols}"><span>${t("colFolder")}</span><span>${t("colCategory")}</span><span>${t("colSize")}</span><span>${t("colPath")}</span></div>
      ${data.dirs.map((d) => `<div class="disk-row" style="${dirCols}">
        <div class="disk-item"><span class="di-ico">${ic("folder", 15)}</span>${esc(d.name)}</div>
        <span style="color:var(--muted-solid)">${esc(d.reclaim ? rcLabel(d.reclaim) : "")}</span>
        <span class="num">${d.gb.toFixed(1)} GB</span>
        <span class="disk-path" title="${esc(d.path)}">${esc(d.path)}</span></div>`).join("")}
    </div>
    <div class="section-head" style="margin-top:18px"><h2>${ic("file", 16)}${t("largestFiles")}</h2></div>
    <div class="panel">
      ${data.files.map((f) => `<div class="disk-row" style="grid-template-columns:.5fr 4fr">
        <span class="num" style="color:var(--warn-tx)">${f.gb.toFixed(1)} GB</span>
        <span class="disk-path" title="${esc(f.path)}">${esc(f.path)}</span></div>`).join("")}
      <div style="padding:10px 14px;color:var(--muted-solid);font-size:11px">${t("scannedSummary", { n: data.scanned_dirs.toLocaleString(), s: data.elapsed })}</div>
    </div></div>`;
  $("deepResults").innerHTML = html;
}

/* ============================================================ Plan view */
const rkLabel = (k) => t("risk." + k);
let planCands = [], planPoll = null, planExecPoll = null, planPhase = "empty";

function renderPlanShell() {
  $("viewBody").innerHTML = `
    <div class="fade-in">
      <div class="plan-intro">
        <div class="pi-ico">${ic("sparkles", 21)}</div>
        <div style="flex:1">
          <div class="pi-t">${t("planTitle")}</div>
          <div class="pi-d">${t("planDesc")}</div>
        </div>
        <button class="btn primary" id="planBuildBtn">${ic("zap", 15)}${t("generatePlan")}</button>
      </div>
      <div id="planBody"></div>
    </div>`;
  renderPlanBody();
}

function renderPlanBody() {
  const body = $("planBody"); if (!body) return;
  if (planPhase === "empty") {
    body.innerHTML = `<div class="empty-state" style="padding:60px 20px">
      <div class="es-ico" style="background:var(--accent-soft);color:var(--accent)">${ic("sparkles", 24)}</div>
      <b>${t("noPlan")}</b>${t("noPlanDesc")}</div>`;
    return;
  }
  if (planPhase === "building") {
    body.innerHTML = `<div class="empty-state" style="padding:60px 20px">
      <span class="spin lg" style="color:var(--accent)"></span>
      <b style="margin-top:6px">${t("buildingPlan")}</b>${t("buildingDesc")}</div>`;
    return;
  }
  // ready | running | done
  const total = planCands.filter((c) => c._checked).reduce((s, c) => s + (c.reclaim_gb || 0), 0);
  const sel = planCands.filter((c) => c._checked);
  const ram = sel.filter((c) => c.reclaim_kind === "ram").reduce((s, c) => s + (c.reclaim_gb || 0), 0);
  body.innerHTML = `
    ${S.planSummary ? `<div class="plan-summary"><div class="ps-head"><span class="ai-badge">${ic("sparkles", 12)}${S.planAiOk ? t("aiSummary") : t("ruleMode")}</span></div>${esc(S.planSummary)}</div>` : ""}
    <div class="section-head"><h2>${ic("sliders", 16)}${t("proposedActions")}</h2><span class="count-tag">${t("items", { n: planCands.length })}</span></div>
    <div class="plan-list">${planCands.map(planItem).join("")}</div>
    <div class="plan-footer">
      <div style="flex:1">
        <div class="pf-total">${t("selectedTotal", { n: sel.length })} <b>~${total.toFixed(1)} GB</b>${ram > 0 ? t("withRam", { g: ram.toFixed(1) }) : ""}</div>
        <div class="pf-sub">${t("planFootSub")}</div>
      </div>
      <button class="btn danger" id="planRunBtn" ${sel.length === 0 || planPhase === "running" ? "disabled" : ""}>
        ${planPhase === "running" ? '<span class="spin"></span>' : ic("play", 14)}${planPhase === "running" ? t("running") : t("runActions")}
      </button>
    </div>
    <div id="planResults"></div>`;
  if (S.planResults) $("planResults").innerHTML = S.planResults;
}

function planItem(c) {
  const reclaimColor = c.reclaim_kind === "ram" ? "var(--info-tx)" : "var(--ok-tx)";
  return `<div class="plan-item${c._checked ? " checked" : ""}">
    <div class="chk" data-plan-toggle="${c.id}">${ic("check", 13)}</div>
    <div class="pi-main">
      <div class="pi-label">${esc(c.label)}</div>
      <div class="pi-reason">${esc(c.reason || "")}</div>
      ${c.ai_note ? `<div class="pi-ai">${ic("sparkles", 13)}${esc(c.ai_note)}</div>` : ""}
    </div>
    <div class="pi-right">
      <div class="pi-reclaim" style="color:${reclaimColor}">${c.reclaim_gb} GB</div>
      <div style="font-size:10px;color:var(--muted-solid);font-weight:700;text-transform:uppercase;letter-spacing:.05em">${c.reclaim_kind === "ram" ? "RAM" : "DISK"}</div>
      <span class="risk-badge risk-${c.risk}">${rkLabel(c.risk)}</span>
    </div></div>`;
}

async function buildPlan() {
  const a = await api();
  planPhase = "building"; S.planSummary = ""; S.planResults = "";
  renderPlanBody();
  await a.plan_build();
  if (planPoll) clearInterval(planPoll);
  planPoll = setInterval(async () => {
    const r = await a.plan_status();
    if (r.state === "building") return;
    clearInterval(planPoll); planPoll = null;
    if (r.state === "done") {
      planCands = (r.candidates || []).map((c) => ({ ...c, _checked: !!c.recommend }));
      S.planSummary = r.summary || (r.ai_ok ? "" : t("planFallback"));
      S.planAiOk = r.ai_ok;
      planPhase = "ready";
    } else {
      planPhase = "empty";
      toast(t("planFailToast", { e: r.error || "" }), "err");
    }
    renderPlanBody();
  }, 1500);
}

async function runPlan() {
  const ids = planCands.filter((c) => c._checked).map((c) => c.id);
  if (!ids.length) return;
  const sel = planCands.filter((c) => c._checked);
  const risky = sel.some((c) => c.risk === "medium" || c.risk === "high");
  askConfirm({
    tone: "danger", title: t("confirmCleanupTitle"), confirm: t("runConfirm"),
    body: t("confirmCleanupBody", { n: ids.length, risk: risky ? t("riskSuffix") : "" }),
    onConfirm: async () => {
      closeModal();
      const a = await api();
      planPhase = "running"; S.planResults = `<div class="plan-results"><div style="padding:8px;color:var(--muted-solid)"><span class="spin"></span> ${t("running")}</div></div>`;
      renderPlanBody();
      await a.plan_execute(ids);
      if (planExecPoll) clearInterval(planExecPoll);
      planExecPoll = setInterval(async () => {
        const r = await a.plan_exec_status();
        const rows = (r.results || []).map((x) => `<div class="plan-result ${x.ok ? "ok" : "fail"}">
          <span class="pr-ico">${ic(x.ok ? "check" : "x", 14)}</span>
          <span style="font-weight:600">${esc(x.label)}</span>
          <span class="pr-msg">${esc(x.message || (x.ok ? t("planResultDone") : t("planResultSkip")))}</span></div>`).join("");
        if (r.state === "running") { S.planResults = `<div class="plan-results">${rows}</div>`; renderPlanBody(); return; }
        clearInterval(planExecPoll); planExecPoll = null;
        planPhase = "done";
        S.planResults = `<div class="plan-results">${rows}<div class="plan-freed fade-in">${t("planFreed", { g: r.freed_gb })}</div></div>`;
        renderPlanBody();
        diskDirty = true;     // force a fresh disk scan next time the tab opens
        refresh();
      }, 1000);
    },
  });
}

/* ============================================================ AI drawer */
let chatPoll = null, currentScope = null;

function drawerKind() {
  return currentScope.startsWith("pid:") ? "process" : currentScope.startsWith("tree:") ? "tree" : "system";
}
const suggestFor = (kind) => t("suggest." + kind);
const initialQ = (kind) => t("iq." + kind);
function openDrawer(scope, title, sub) {
  currentScope = scope;
  $("drawerTitle").textContent = title;
  $("drawerSub").textContent = sub || "";
  $("drawer").classList.add("open");
  $("drawerScrim").classList.add("show");
  $("chatSuggest").innerHTML = suggestFor(drawerKind()).map((s) => `<button data-suggest="${esc(s)}">${esc(s)}</button>`).join("");
  loadChat();
}
function closeDrawer() { stopChatPoll(); $("drawer").classList.remove("open"); $("drawerScrim").classList.remove("show"); }
function stopChatPoll() { if (chatPoll) { clearInterval(chatPoll); chatPoll = null; } }

async function loadChat() {
  $("chatBox").value = "";
  stopChatPoll();
  const a = await api();
  const h = await a.chat_history(currentScope);
  if (h.state === "running") { renderChat(h.messages, true); pollChat(); }
  else if (h.messages && h.messages.length) renderChat(h.messages, false);
  else doSend(initialQ(drawerKind()));
  setTimeout(() => $("chatBox").focus(), 150);
}
async function doSend(text) {
  const a = await api();
  const h = await a.chat_history(currentScope);
  const msgs = (h.messages || []).concat([{ role: "user", content: text }]);
  renderChat(msgs, true);
  await a.chat_send(currentScope, text);
  pollChat();
}
function pollChat() {
  stopChatPoll();
  chatPoll = setInterval(async () => {
    const a = await api();
    const h = await a.chat_history(currentScope);
    if (h.state === "running") { renderChat(h.messages, true); return; }
    stopChatPoll();
    renderChat(h.messages, false);
  }, 1200);
}
function renderChat(messages, thinking) {
  const box = $("chatMsgs");
  box.innerHTML = (messages || []).map((m) =>
    m.role === "user" ? `<div class="chat-msg user">${esc(m.content)}</div>`
      : `<div class="chat-msg ai">${mdToHtml(m.content)}</div>`).join("");
  if (thinking) box.innerHTML += `<div class="chat-msg ai"><span class="spin"></span> <span style="color:var(--muted-solid)">${t("analyzingChat")}</span></div>`;
  box.scrollTop = box.scrollHeight;
  $("chatSend").disabled = !!thinking;
}

/* ============================================================ assess */
let assessPoll = null;
async function runAssess() {
  const a = await api();
  S.assessing = true;
  renderFindings();
  await a.assess_run();
  if (assessPoll) clearInterval(assessPoll);
  assessPoll = setInterval(async () => {
    const r = await a.assess_get();
    if (r.state === "running") return;
    clearInterval(assessPoll); assessPoll = null;
    S.assessing = false;
    if (r.state === "done") { S.aiFindings = { findings: r.findings || [], ts: r.ts, engine: r.engine }; S.aiByLang[S.lang] = S.aiFindings; }
    else toast(t("assessFail", { e: r.error || "" }), "err");
    renderFindings();
    if (S.view === "procs" && !S.treeMode) renderProcTable();
  }, 1500);
}

/* ============================================================ refresh loop */
let refreshing = false, refreshTimer = null, firstData = false;
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    const a = await api();
    const res = await a.snapshot(S.includeNoise);
    if (!res.ok) { toast(t("readFail", { e: res.error }), "err"); return; }
    if (res.warming) { S.warming = true; return; }
    S.warming = false; firstData = true;
    const d = res.data;
    S.system = d.system;
    S.procs = (d.processes || []).map(mapProc);
    S.ruleFindings = d.findings || [];
    // rolling history for sparklines
    S.ramHist.push(d.system.ram_pct); if (S.ramHist.length > 40) S.ramHist.shift();
    S.cpuHist.push(d.system.cpu_pct); if (S.cpuHist.length > 40) S.cpuHist.shift();
    renderHealth();
    if (S.view === "procs") { updateFindingsLive(); if (!S.treeMode) renderProcTable(); }
  } finally {
    refreshing = false;
  }
}
function scheduleLoop() {
  if (refreshTimer) clearInterval(refreshTimer);
  if (S.autoRefresh) refreshTimer = setInterval(refresh, 5000);
}

// the unified launcher calls this when the dashboard window is hidden/shown, so
// we don't keep scanning the process table while the window isn't visible.
window.__agtActive = (on) => {
  S.autoRefresh = !!on;
  scheduleLoop();
  if (on) refresh();
};

/* ============================================================ view switching */
function setView(view) {
  S.view = view;
  document.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("active", n.dataset.view === view));
  $("pageTitle").textContent = t("page." + view + ".title");
  $("pageSub").textContent = t("page." + view + ".sub");
  $("procToolbar").innerHTML = "";
  if (view === "procs") { buildProcShell(); renderFindings(); renderProcTable(); }
  else if (view === "disk") { loadDisk(); }
  else if (view === "plan") { renderPlanShell(); }
}

/* ============================================================ chat / ask helpers */
function askProcess(pid) {
  const p = S.procs.find((x) => x.pid === pid);
  const title = p ? `${p.name} · PID ${pid}` : `PID ${pid}`;
  const sub = p ? catLabel(p.cat) + (p.project ? " · " + p.project : "") : t("askAboutProcess");
  openDrawer(`pid:${pid}`, title, sub);
}
function askSystem() {
  const agents = S.procs.filter((p) => !NOISE_CATS.has(p.cat));
  const gb = (agents.reduce((a, p) => a + p.mem, 0) / 1024).toFixed(1);
  openDrawer("system", t("systemOverview"), t("agentsGb", { n: agents.length, g: gb }));
}
function askTree(pid, label) {
  openDrawer(`tree:${pid}`, t("processTreeTitle", { x: label || "PID " + pid }), t("treeSub", { e: S.engine || "AI" }));
}

/* ============================================================ wiring */
// dark/light have separate logo art — swap the brand mark + title-bar logo
function applyLogo() {
  const f = S.theme === "dark" ? "icon-dark.png" : "icon-light.png";
  const bi = $("brandImg"); if (bi) bi.src = f;
  const tl = $("tbLogo"); if (tl) tl.src = f;
}

function setTheme(th) {
  S.theme = th;
  document.documentElement.setAttribute("data-theme", th);
  localStorage.setItem("agt-theme", th);
  const b = $("themeToggle");
  if (b) {                                    // show the mode you'll switch TO
    b.innerHTML = ic(th === "dark" ? "sun" : "moon", 16);
    b.title = th === "dark" ? t("light") : t("dark");
  }
  applyLogo();
}

// apply translations to the static shell (index.html elements tagged data-i18n*)
function applyStaticI18n() {
  document.documentElement.setAttribute("lang", S.lang);
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => { el.title = t(el.dataset.i18nTitle); });
}

// switch UI + AI language: persist, tell the backend (so AI output follows),
// re-render everything, and refresh the AI assessment in the new language.
async function setLang(lang) {
  if (!I18N[lang]) lang = "en";
  S.lang = lang;
  localStorage.setItem("agt-lang", lang);
  const sel = $("langSelect"); if (sel) sel.value = lang;
  // never fire an AI call on a language toggle. If we already analyzed in this
  // language, swap that cached analysis in (free + instant); otherwise keep the
  // current findings — the user re-assesses (button / interval) when they want.
  if (S.aiByLang[lang]) S.aiFindings = S.aiByLang[lang];
  applyStaticI18n();
  setTheme(S.theme);     // refresh the toggle's localized tooltip
  try { const a = await api(); await a.set_lang(lang); } catch (e) { /* offline */ }
  renderHealth();
  setView(S.view);
  toast(t("langSwitched", { n: LANG_NAME[lang] }), "ok");
}

async function initEngine() {
  const a = await api();
  const st = await a.cli_status();
  const sel = $("engineSelect");
  const avail = st.available || {};
  const names = Object.keys(avail).filter((n) => avail[n]);
  if (!names.length) {
    sel.innerHTML = `<option>${t("noCli")}</option>`; sel.disabled = true;
    $("askAiBtn").disabled = true; S.engine = null; return;
  }
  sel.innerHTML = names.map((n) => `<option value="${n}">${n}</option>`).join("");
  S.engine = st.current || names[0];
  sel.value = S.engine;
  sel.addEventListener("change", async () => {
    const r = await a.set_engine(sel.value);
    S.engine = r.current; sel.value = r.current;
    toast(t("engineSwitched", { n: r.current }), "ok");
  });
}

function hydrateStaticIcons() {
  document.querySelectorAll("[data-ico]").forEach((el) => { el.innerHTML = ic(el.dataset.ico, el.classList.contains("dh-ico") ? 17 : 16); });
  $("brandMark").innerHTML = `<img id="brandImg" alt="" />`;
  applyLogo();
}

// custom title-bar window controls (frameless window)
async function initWinControls() {
  $("winMin").innerHTML = ic("winmin", 14);
  $("winMax").innerHTML = ic("winmax", 14);
  $("winClose").innerHTML = ic("x", 14);
  const a = await api();
  $("winMin").addEventListener("click", () => { try { a.win_minimize(); } catch (e) {} });
  const toggleMax = async () => {
    const r = await a.win_maximize();
    $("winMax").innerHTML = ic(r && r.maximized ? "winrestore" : "winmax", 14);
  };
  $("winMax").addEventListener("click", toggleMax);
  $("winClose").addEventListener("click", () => { try { a.win_close(); } catch (e) {} });
  // native OS drag from the title bar (smooth — see Api.win_drag)
  const drag = $("tbDrag");
  if (drag) {
    drag.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || (e.target.closest && e.target.closest("button"))) return;
      try { a.win_drag(); } catch (err) {}
    });
    drag.addEventListener("dblclick", toggleMax);   // double-click title bar = maximize/restore
  }
}

function wireEvents() {
  // nav
  $("nav").addEventListener("click", (e) => { const item = e.target.closest(".nav-item"); if (item) setView(item.dataset.view); });
  // theme (single top-right toggle)
  $("themeToggle").addEventListener("click", () => setTheme(S.theme === "dark" ? "light" : "dark"));
  // language
  $("langSelect").addEventListener("change", (e) => setLang(e.target.value));
  // topbar
  $("askAiBtn").addEventListener("click", askSystem);
  $("searchInput").addEventListener("input", (e) => { S.search = e.target.value; if (S.view === "procs" && !S.treeMode) renderProcTable(); });
  // drawer
  $("drawerClose").addEventListener("click", closeDrawer);
  $("drawerScrim").addEventListener("click", closeDrawer);
  $("drawerReset").addEventListener("click", async () => { const a = await api(); await a.chat_reset(currentScope); doSend(initialQ(drawerKind())); });
  $("chatSend").addEventListener("click", () => { const v = $("chatBox").value.trim(); if (v) { $("chatBox").value = ""; doSend(v); } });
  $("chatBox").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); const v = $("chatBox").value.trim(); if (v) { $("chatBox").value = ""; doSend(v); } } });
  // auto re-assess interval select (re-rendered with the source-bar, so delegate)
  document.addEventListener("change", (e) => {
    if (e.target.id === "assessEvery") setAssessInterval(+e.target.value);
  });
  // modal
  $("modalCancel").addEventListener("click", closeModal);
  $("modalScrim").addEventListener("click", (e) => { if (e.target === $("modalScrim")) closeModal(); });
  $("modalConfirm").addEventListener("click", () => { if (confirmCb) confirmCb(); });

  // global delegation for dynamically rendered content
  document.addEventListener("click", async (e) => {
    const t = e.target;
    const chip = t.closest?.("[data-suggest]"); if (chip) { doSend(chip.dataset.suggest); return; }
    const seg = t.closest?.("[data-mode]"); if (seg) { S.treeMode = seg.dataset.mode === "tree"; document.querySelectorAll("#modeSeg button").forEach((b) => b.classList.toggle("on", b.dataset.mode === seg.dataset.mode)); renderProcTable(); return; }
    const sw = t.closest?.("[data-switch]");
    if (sw) {
      if (sw.dataset.switch === "noise") { S.includeNoise = !S.includeNoise; sw.classList.toggle("on", S.includeNoise); renderProcTable(); }
      return;
    }
    const findCol = t.closest?.("#findCollapse"); if (findCol) { toggleFindingsCollapse(); return; }
    const srt = t.closest?.("[data-sort]");
    if (srt) { const k = srt.dataset.sort; if (S.sort.key === k) S.sort.dir = S.sort.dir === "desc" ? "asc" : "desc"; else S.sort = { key: k, dir: "desc" }; renderProcTable(); return; }
    const askF = t.closest?.("[data-ask-finding]");
    if (askF) { const f = activeFindings()[+askF.dataset.askFinding]; if (f && f.pids && f.pids.length) askProcess(f.pids[0]); else askSystem(); return; }
    const askP = t.closest?.("[data-ask-proc]"); if (askP) { askProcess(+askP.dataset.askProc); return; }
    const askT = t.closest?.("[data-ask-tree]"); if (askT) { askTree(+askT.dataset.askTree, askT.dataset.label); return; }
    const assess = t.closest?.("#assessBtn"); if (assess) { runAssess(); return; }
    const diskRescan = t.closest?.("#diskRescan"); if (diskRescan) { loadDisk(true); return; }
    const deepBtn = t.closest?.("#deepBtn"); if (deepBtn) { startDeep(); return; }
    const planBuild = t.closest?.("#planBuildBtn"); if (planBuild) { buildPlan(); return; }
    const planRun = t.closest?.("#planRunBtn"); if (planRun) { runPlan(); return; }
    const planTog = t.closest?.("[data-plan-toggle]"); if (planTog) { const c = planCands.find((x) => x.id === planTog.dataset.planToggle); if (c) { c._checked = !c._checked; renderPlanBody(); } return; }
    const suspend = t.closest?.("[data-suspend]");
    if (suspend) { const a = await api(); const pid = suspend.dataset.suspend; const r = await a.suspend(+pid); toast(r.ok ? t("suspended", { pid }) : t("suspendFail", { e: r.error }), r.ok ? "ok" : "err"); return; }
    const kill = t.closest?.("[data-kill]");
    if (kill) {
      const pid = +kill.dataset.kill, tree = kill.dataset.tree === "true";
      const p = S.procs.find((x) => x.pid === pid);
      askConfirm({
        tone: "danger", title: t("confirmKillTitle"), confirm: t("confirmKillBtn"),
        body: t("confirmKillBody", {
          name: esc(p ? p.name : "PID " + pid), pid,
          free: p ? t("confirmKillFree", { m: fmtMem(p.mem) }) : "",
          tree: tree ? t("confirmKillTree") : "",
        }),
        onConfirm: async () => {
          closeModal();
          const a = await api();
          const r = await a.kill(pid, tree);
          if (r.ok) { toast(t("killedToast", { pid }) + (p ? t("freedSuffix", { m: fmtMem(p.mem) }) : ""), "ok"); refresh(); }
          else toast(t("killFail", { e: r.error }), "err");
        },
      });
      return;
    }
  });
}

/* ============================================================ boot */
(async () => {
  setTheme(S.theme);
  hydrateStaticIcons();
  initWinControls();
  $("langSelect").value = S.lang;
  applyStaticI18n();
  wireEvents();
  await initEngine();
  // adopt the backend's persisted language if the user set it elsewhere (mini panel)
  try { const a = await api(); const r = await a.get_lang(); if (r && r.lang && r.lang !== S.lang) { S.lang = r.lang; localStorage.setItem("agt-lang", r.lang); $("langSelect").value = r.lang; applyStaticI18n(); } } catch (e) { /* offline */ }
  if (S.engine) S.assessing = true;
  setView("procs");
  await refresh();
  const warm = setInterval(async () => {
    if (firstData) {
      clearInterval(warm);
      scheduleLoop();
      if (S.engine) runAssess(); else { S.assessing = false; renderFindings(); }
    } else await refresh();
  }, 1000);
})();
