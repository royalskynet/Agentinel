// Agent Monitor — front-end logic. Talks to Python via window.pywebview.api.

const CAT_LABELS = {
  "claude-code": "Claude Code",
  "codex": "Codex",
  "gemini-cli": "Gemini",
  "termhive": "TermHive",
  "mcp-server": "MCP",
  "dev-server": "Dev server",
  "ollama": "Ollama",
  "claude-desktop": "Claude Desktop",
  "node-other": "Node",
  "python-agent": "Python",
  "other": "其他",
};

let autoRefresh = true;
// Show the full process tree by default (Chrome / Slack / Docker etc., not just
// AI agents). A resource sentinel should see the whole picture. Users who want
// the focused agent-only view can flip the toggle in the header.
let includeNoise = true;
let timer = null;
let lastFlags = {}; // pid -> severity, from findings

const $ = (id) => document.getElementById(id);

function toast(msg, kind = "") {
  const t = $("toast");
  t.textContent = msg;
  t.className = "toast show " + kind;
  setTimeout(() => (t.className = "toast " + kind), 2600);
}

function fmtMem(mb) {
  return mb >= 1024 ? (mb / 1024).toFixed(1) + " GB" : Math.round(mb) + " MB";
}
function memClass(mb) {
  if (mb >= 4000) return "num crit";
  if (mb >= 1500) return "num hot";
  return "num";
}
function fmtAge(hr) {
  if (hr >= 24) return (hr / 24).toFixed(1) + "d";
  if (hr >= 1) return hr.toFixed(0) + "h";
  return Math.round(hr * 60) + "m";
}
function fmtIdle(min) {
  if (min >= 1440) return (min / 1440).toFixed(1) + "d";
  if (min >= 60) return (min / 60).toFixed(1) + "h";
  return Math.round(min) + "m";
}

async function api() {
  // wait until pywebview bridge is ready
  if (window.pywebview && window.pywebview.api) return window.pywebview.api;
  await new Promise((r) => window.addEventListener("pywebviewready", r, { once: true }));
  return window.pywebview.api;
}

let refreshing = false;
async function refresh() {
  if (refreshing) return;   // guard: never let slow snapshots pile up
  refreshing = true;
  try {
    const a = await api();
    const res = await a.snapshot(includeNoise);
    if (!res.ok) { toast("讀取失敗:" + res.error, "err"); return; }
    if (res.warming) { showWarming(); return; }
    render(res.data);
  } finally {
    refreshing = false;
  }
}

function showWarming() {
  const pl = $("procList");
  if (!pl.dataset.warmed) {
    pl.innerHTML = `<div style="padding:24px;color:var(--muted)"><span class="spin"></span> 首次啟動,正在掃描程序…(約數秒)</div>`;
  }
}

function render(d) {
  firstDataSeen = true;
  // ---- system header ----
  const s = d.system;
  const fill = $("ramFill");
  fill.style.width = Math.min(s.ram_pct, 100) + "%";
  fill.className = "bar-fill" + (s.ram_pct >= 92 ? " crit" : s.ram_pct >= 85 ? " warn" : "");
  $("ramVal").textContent = `${s.ram_used_gb} / ${s.ram_total_gb} GB  (${s.ram_pct}%)`;
  $("cpuVal").textContent = s.cpu_pct + "%";
  $("swapVal").textContent = `${s.swap_used_gb} / ${s.swap_total_gb} GB`;

  // ---- findings (rule vs AI source) ----
  lastData = d;
  renderFindings();

  // ---- process list ----
  lastProcs = d.processes || [];
  renderProcView();
}

// Findings come from two sources at different cadences: the rule engine (every
// 5s refresh, instant but crude) and the AI assessment (manual/interval, smarter
// but slow). Once an AI assessment exists we show it; otherwise rule findings.
let lastData = null;
let aiFindings = null;   // {findings, ts, engine} | null
let assessing = false;   // an AI assessment is currently running

function activeFindings() {
  if (aiFindings) return aiFindings.findings;
  return (lastData && lastData.findings) || [];
}

function renderFindings() {
  const fc = $("findings");
  const src = $("findSource");

  // First-ever AI assessment in progress → show a message, NOT the rule version.
  if (assessing && !aiFindings) {
    lastFlags = {};
    src.className = "find-source ai";
    src.textContent = "異常偵測";
    fc.innerHTML = `<div class="empty-findings"><span class="spin"></span> AI 正在進行第一次分析…(可能需數十秒)</div>`;
    return;
  }

  const fs = activeFindings();
  // process-row severity dots come from whichever source is active
  lastFlags = {};
  const rank = { critical: 0, warn: 1, info: 2 };
  for (const f of fs) {
    for (const pid of f.pids || []) {
      if (!(pid in lastFlags) || rank[f.severity] < rank[lastFlags[pid]])
        lastFlags[pid] = f.severity;
    }
  }
  // source label
  if (aiFindings) {
    src.className = "find-source ai";
    src.textContent = `異常偵測:AI 評估 · ${fmtClock(aiFindings.ts)} · ${relTime(aiFindings.ts)} · ${aiFindings.engine || ""}`
      + (assessing ? " · 更新中…" : "");
  } else {
    src.className = "find-source";
    src.textContent = "異常偵測:規則引擎(即時)";
  }
  // cards
  fc.innerHTML = "";
  if (!fs.length) {
    fc.innerHTML = `<div class="empty-findings">✓ 目前沒有偵測到異常。</div>`;
  } else {
    for (const f of fs) fc.appendChild(findingEl(f));
  }
}

function fmtClock(epochSec) {
  return new Date(epochSec * 1000).toLocaleTimeString("zh-TW", { hour: "2-digit", minute: "2-digit" });
}
function relTime(epochSec) {
  const s = Date.now() / 1000 - epochSec;
  if (s < 60) return Math.round(s) + " 秒前";
  if (s < 3600) return Math.round(s / 60) + " 分前";
  if (s < 86400) return Math.round(s / 3600) + " 小時前";
  return Math.round(s / 86400) + " 天前";
}

// ---- AI findings assessment: separate cadence (manual button / chosen interval),
// never tied to the 5s table refresh ----
let assessPoll = null, assessTimer = null;
$("assessBtn").addEventListener("click", runAssess);
$("assessAuto").addEventListener("change", (e) => {
  const sec = Number(e.target.value);
  if (assessTimer) { clearInterval(assessTimer); assessTimer = null; }
  if (sec > 0) { assessTimer = setInterval(runAssess, sec * 1000); runAssess(); }
});

async function runAssess() {
  const a = await api();
  const btn = $("assessBtn");
  btn.disabled = true;
  assessing = true;
  renderFindings();   // shows "first analysis" message, or "更新中…" if re-assessing
  await a.assess_run();
  if (assessPoll) clearInterval(assessPoll);
  assessPoll = setInterval(async () => {
    const r = await a.assess_get();
    if (r.state === "running") return;
    clearInterval(assessPoll); assessPoll = null;
    btn.disabled = false;
    assessing = false;
    if (r.state === "done") {
      aiFindings = { findings: r.findings || [], ts: r.ts, engine: r.engine };
    } else {
      toast("AI 評估失敗:" + (r.error || ""), "err");   // keep prior findings (or rule fallback)
    }
    renderFindings();
    renderProcs();   // refresh severity dots from the new source
  }, 1500);
}

// ---- sortable process table ----
let lastProcs = [];
let sortKey = "mem_mb", sortDir = "desc";
const NUMERIC_COLS = new Set(["mem_mb", "cpu", "age_hr"]);

function applySort(procs) {
  const dir = sortDir === "asc" ? 1 : -1;
  return procs.slice().sort((a, b) => {
    let va = a[sortKey], vb = b[sortKey];
    if (NUMERIC_COLS.has(sortKey)) return ((va || 0) - (vb || 0)) * dir;
    va = (va || "").toString().toLowerCase();
    vb = (vb || "").toString().toLowerCase();
    return va < vb ? -dir : va > vb ? dir : 0;
  });
}

function renderProcs() {
  const pl = $("procList");
  pl.innerHTML = "";
  for (const p of applySort(lastProcs)) pl.appendChild(procRow(p));
}

// ---- tree view (agent → spawned shells/children) ----
let treeMode = false;
$("treeToggle").addEventListener("change", (e) => {
  treeMode = e.target.checked;
  $("procHead").style.display = treeMode ? "none" : "";
  renderProcView();
});

function renderProcView() {
  if (treeMode) loadTree();
  else renderProcs();
}

async function loadTree() {
  const a = await api();
  const r = await a.process_tree();
  const pl = $("procList");
  if (!r || !r.ok) { pl.innerHTML = `<div style="padding:20px;color:var(--crit)">樹載入失敗</div>`; return; }
  if (!r.trees.length) { pl.innerHTML = `<div style="padding:20px;color:var(--muted)">沒有偵測到 agent 程序樹(claude/codex/termhive…)</div>`; return; }
  pl.innerHTML = "";
  const walk = (n, depth) => { pl.appendChild(treeRow(n, depth)); for (const c of n.children) walk(c, depth + 1); };
  for (const t of r.trees) walk(t, 0);
}

function treeRow(n, depth) {
  const row = document.createElement("div");
  row.className = "tree-row";
  row.innerHTML = `
    <div class="tnode" style="padding-left:${depth * 20}px" title="PID ${n.pid}">
      ${depth ? '<span class="tbranch">└─</span> ' : ""}
      <span class="p-label">${esc(n.label)}</span>
      <span class="cat-chip">${CAT_LABELS[n.category] || n.category}</span>
      <span class="p-pid">PID ${n.pid}</span>
    </div>
    <div class="${memClass(n.mem_mb)} tcol">${fmtMem(n.mem_mb)}</div>
    <div class="num tcol${n.idle_min >= 120 ? " hot" : ""}" title="閒置">閒 ${fmtIdle(n.idle_min)}</div>
    <div class="row-actions">
      ${depth === 0
        ? `<button class="btn mini ai-mini" data-treeask="${n.pid}" data-treelabel="${esc(n.label)}" title="AI 解讀整棵樹">🔍 解讀</button>`
        : `<button class="btn mini ai-mini" data-aiask="${n.pid}" data-ailabel="${esc(n.label)}" title="問 AI 這個程序">🔍</button>`}
      <button class="btn danger mini" data-kill="${n.pid}" data-tree="true" title="關閉含子程序">關閉樹</button>
    </div>`;
  return row;
}

function updateSortInd() {
  document.querySelectorAll(".table-head .sortable").forEach((el) => {
    const ind = el.querySelector(".sort-ind");
    if (el.dataset.sort === sortKey) {
      el.classList.add("active");
      ind.textContent = sortDir === "asc" ? " ▲" : " ▼";
    } else {
      el.classList.remove("active");
      ind.textContent = "";
    }
  });
}

document.querySelectorAll(".table-head .sortable").forEach((el) => {
  el.addEventListener("click", () => {
    const k = el.dataset.sort;
    if (sortKey === k) sortDir = sortDir === "asc" ? "desc" : "asc";
    else { sortKey = k; sortDir = NUMERIC_COLS.has(k) ? "desc" : "asc"; }
    updateSortInd();
    renderProcs();
  });
});
updateSortInd();

function findingEl(f) {
  const el = document.createElement("div");
  el.className = "finding " + f.severity;
  const actBtns = [];
  if (f.action === "kill" || f.action === "kill-tree") {
    const tree = f.action === "kill-tree";
    actBtns.push(
      `<button class="btn danger mini" data-kill="${f.pids[0]}" data-tree="${tree}">關閉${tree ? "(含子程序)" : ""}</button>`
    );
  }
  el.innerHTML = `
    <span class="sev-tag ${f.severity}">${f.severity}</span>
    <div class="f-main">
      <div class="f-title">${esc(f.title)}</div>
      <div class="f-detail">${esc(f.detail)}</div>
    </div>
    <div class="f-actions">${actBtns.join("")}</div>`;
  return el;
}

function procRow(p) {
  const row = document.createElement("div");
  row.className = "proc-row";
  const flag = lastFlags[p.pid];
  const dot = flag ? `<span class="flag-dot ${flag}" title="${flag}"></span>` : "";
  const ports = p.ports.length ? `<span class="port-chip">:${p.ports.join(", :")}</span>` : "";
  const parentCls = p.parent_alive ? "parent" : "parent gone";
  const parentTxt = p.parent_alive ? esc(p.parent_name) : `${esc(p.parent_name || "?")} ✗`;
  const cpuCls = p.cpu >= 50 ? "num hot" : "num";
  const treeBtn = p.children > 0
    ? `<button class="btn danger mini" data-kill="${p.pid}" data-tree="true" title="關閉含 ${p.children} 個子程序">⛒ tree</button>` : "";

  row.innerHTML = `
    <div title="${esc(p.cmdline)}">
      ${dot}<span class="p-label">${esc(p.label)}</span>
      <div class="p-pid">PID ${p.pid}${p.children ? " · " + p.children + " 子" : ""}</div>
    </div>
    <div><span class="cat-chip">${CAT_LABELS[p.category] || p.category}</span></div>
    <div class="${memClass(p.mem_mb)}">${fmtMem(p.mem_mb)}</div>
    <div class="${cpuCls}">${p.cpu}%</div>
    <div class="num">${fmtAge(p.age_hr)}<div class="p-idle${p.idle_min >= 120 ? " hot" : ""}" title="閒置:距上次 CPU 活動">閒 ${fmtIdle(p.idle_min)}</div></div>
    <div><span class="${parentCls}">${parentTxt}</span> ${ports}</div>
    <div class="row-actions">
      <button class="btn mini ai-mini" data-aiask="${p.pid}" data-ailabel="${esc(p.label)}" title="問 AI:這是什麼程序?">🔍 AI</button>
      <button class="btn mini" data-suspend="${p.pid}" title="暫停(不結束)">⏸</button>
      <button class="btn danger mini" data-kill="${p.pid}" data-tree="false">關閉</button>
      ${treeBtn}
    </div>`;
  return row;
}

function esc(s) {
  return (s ?? "").toString()
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

// ---- actions (delegated) ----
document.addEventListener("click", async (e) => {
  const a = await api();
  const killPid = e.target.getAttribute?.("data-kill");
  const suspPid = e.target.getAttribute?.("data-suspend");
  const askPid = e.target.getAttribute?.("data-aiask");
  const treeAsk = e.target.getAttribute?.("data-treeask");

  if (treeAsk) {
    openAI(`tree:${treeAsk}`, "🌲 " + (e.target.getAttribute("data-treelabel") || ("PID " + treeAsk)));
    return;
  }
  if (askPid) {
    openAI(`pid:${askPid}`, "🔍 " + (e.target.getAttribute("data-ailabel") || ("PID " + askPid)));
    return;
  }

  if (killPid) {
    const tree = e.target.getAttribute("data-tree") === "true";
    const info = await a.describe(Number(killPid));
    const childTxt = tree && info.children?.length ? `\n含 ${info.children.length} 個子程序` : "";
    if (!confirm(`確定關閉 PID ${killPid}?\n${(info.cmdline || info.name || "").slice(0, 160)}${childTxt}`)) return;
    const r = await a.kill(Number(killPid), tree);
    if (r.ok) { toast(`已關閉 PID ${killPid}`, "ok"); refresh(); }
    else toast("關閉失敗:" + r.error, "err");
  }

  if (suspPid) {
    const r = await a.suspend(Number(suspPid));
    if (r.ok) { toast(`已暫停 PID ${suspPid}(再按一次恢復)`, "ok"); }
    else toast("暫停失敗:" + r.error, "err");
  }
});

// ---- conversational AI (chat per scope: "system" or "pid:<n>") ----
let chatPoll = null;
let currentScope = null;
const INITIAL_Q = {
  process: "這是什麼程序?在做什麼?佔用正常嗎?可以安全關閉嗎?",
  system: "目前系統資源有什麼該注意的?給我重點建議。",
  tree: "這棵 agent 程序樹在做什麼?請用清楚的條列,逐一解讀每個子程序(node/bun/cmd 等)各自的用途,並標出哪些正常、哪些可能是殭屍或可安全關閉。",
};

$("aiBtn").addEventListener("click", () => openAI("system", "⚡ 系統助手"));
$("aiClose").addEventListener("click", () => { stopChatPoll(); $("aiDrawer").classList.remove("open"); });
$("aiReset").addEventListener("click", async () => {
  if (!currentScope) return;
  const a = await api();
  await a.chat_reset(currentScope);
  renderChat([], false);
});
$("chatSend").addEventListener("click", sendChat);
$("chatBox").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
});

function openDrawer() { $("aiDrawer").classList.add("open"); }
function stopChatPoll() { if (chatPoll) { clearInterval(chatPoll); chatPoll = null; } }

async function openAI(scope, title) {
  currentScope = scope;
  openDrawer();
  $("aiDrawerTitle").textContent = title;
  $("chatBox").value = "";
  stopChatPoll();
  const a = await api();
  const h = await a.chat_history(scope);
  if (h.state === "running") { renderChat(h.messages, true); pollChat(); }
  else if (h.messages && h.messages.length) { renderChat(h.messages, false); }
  else {                       // fresh chat → kick off with the default question
    const q = scope.startsWith("pid:") ? INITIAL_Q.process
      : scope.startsWith("tree:") ? INITIAL_Q.tree : INITIAL_Q.system;
    doSend(q);
  }
  setTimeout(() => $("chatBox").focus(), 150);
}

function sendChat() {
  const box = $("chatBox");
  const text = box.value.trim();
  if (!text) return;
  box.value = "";
  doSend(text);
}

async function doSend(text) {
  const a = await api();
  // optimistic: show the user's message + a thinking bubble immediately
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
  box.innerHTML = "";
  for (const m of messages || []) {
    const div = document.createElement("div");
    div.className = "chat-msg " + (m.role === "user" ? "user" : "ai");
    if (m.role === "user") div.textContent = m.content;     // user stays plain
    else div.innerHTML = mdToHtml(m.content);               // AI rendered as markdown
    box.appendChild(div);
  }
  if (thinking) {
    const t = document.createElement("div");
    t.className = "chat-msg ai thinking";
    t.innerHTML = `<span class="spin"></span> 思考中…`;
    box.appendChild(t);
  }
  box.scrollTop = box.scrollHeight;
  $("chatSend").disabled = !!thinking;
}

// Minimal, dependency-free markdown → HTML (handles the subset CLIs emit:
// headings, bold/italic, inline + fenced code, bullet/numbered lists). Escapes
// HTML first so model output can't inject markup.
function mdToHtml(src) {
  const inline = (t) => esc(t)
    .replace(/`([^`]+)`/g, (_, c) => `<code>${c}</code>`)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1");   // drop link target, keep text
  const lines = (src || "").replace(/\r\n/g, "\n").split("\n");
  let html = "", i = 0, inUL = false, inOL = false;
  const closeLists = () => {
    if (inUL) { html += "</ul>"; inUL = false; }
    if (inOL) { html += "</ol>"; inOL = false; }
  };
  while (i < lines.length) {
    const line = lines[i];
    const fence = line.match(/^```/);
    if (fence) {
      closeLists(); i++;
      let code = "";
      while (i < lines.length && !/^```\s*$/.test(lines[i])) { code += lines[i] + "\n"; i++; }
      i++;
      html += `<pre><code>${esc(code)}</code></pre>`;
      continue;
    }
    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) { closeLists(); html += `<div class="md-h md-h${h[1].length}">${inline(h[2])}</div>`; i++; continue; }
    const ul = line.match(/^\s*[-*+]\s+(.*)$/);
    if (ul) { if (inOL) { html += "</ol>"; inOL = false; } if (!inUL) { html += "<ul>"; inUL = true; } html += `<li>${inline(ul[1])}</li>`; i++; continue; }
    const ol = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (ol) { if (inUL) { html += "</ul>"; inUL = false; } if (!inOL) { html += "<ol>"; inOL = true; } html += `<li>${inline(ol[1])}</li>`; i++; continue; }
    if (line.trim() === "") { closeLists(); i++; continue; }
    closeLists();
    html += `<div class="md-p">${inline(line)}</div>`;
    i++;
  }
  closeLists();
  return html;
}

// ---- toggles ----
$("noiseToggle").addEventListener("change", (e) => { includeNoise = e.target.checked; refresh(); });
$("autoToggle").addEventListener("change", (e) => {
  autoRefresh = e.target.checked;
  scheduleLoop();
});

function scheduleLoop() {
  if (timer) clearInterval(timer);
  if (autoRefresh) timer = setInterval(refresh, 5000);
}

// ---- engine selector (switch claude <-> codex) ----
let currentEngine = null;
async function initEngine() {
  const a = await api();
  const st = await a.cli_status();          // { available: {claude, codex}, current }
  const sel = $("engineSelect");
  sel.innerHTML = "";
  const avail = st.available || {};
  let any = false;
  for (const name of Object.keys(avail)) {
    if (avail[name]) {
      const o = document.createElement("option");
      o.value = name; o.textContent = name;
      sel.appendChild(o); any = true;
    }
  }
  if (!any) {
    const o = document.createElement("option");
    o.textContent = "無 CLI"; sel.appendChild(o);
    sel.disabled = true; $("aiBtn").disabled = true; currentEngine = null;
    return;
  }
  currentEngine = st.current || sel.options[0].value;
  sel.value = currentEngine;
  sel.addEventListener("change", async () => {
    const r = await a.set_engine(sel.value);
    currentEngine = r.current; sel.value = r.current;
    toast("AI 引擎切換為 " + r.current, "ok");
  });
}

// ---- tabs + disk view ----
document.querySelectorAll(".tab").forEach((t) =>
  t.addEventListener("click", () => switchView(t.dataset.view)));

function switchView(view) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.view === view));
  $("viewProcs").hidden = view !== "procs";
  $("viewDisk").hidden = view !== "disk";
  $("viewPlan").hidden = view !== "plan";
  if (view === "disk" && !diskLoaded) loadDisk();
}

let diskLoaded = false;
let diskPoll = null;
async function loadDisk() {
  const a = await api();
  diskLoaded = true;
  const dr = await a.disk_drives();        // drives are instant
  renderDrives(dr.drives);
  ensureDeepDrives();
  $("diskReclaim").textContent = "掃描中…";
  $("diskList").innerHTML = `<div style="padding:24px;color:var(--muted)"><span class="spin"></span> 正在計算各快取 / 模型 / Docker 大小…</div>`;
  await a.disk_scan();
  if (diskPoll) clearInterval(diskPoll);
  diskPoll = setInterval(async () => {
    const r = await a.disk_result();
    if (r.state === "scanning") return;
    clearInterval(diskPoll); diskPoll = null;
    if (r.state === "done") renderDisk(r.data);
    else $("diskList").innerHTML = `<div style="padding:24px;color:var(--crit)">掃描失敗:${esc(r.error || "")}</div>`;
  }, 1000);
}
$("diskRescan").addEventListener("click", loadDisk);

function renderDrives(drives) {
  const el = $("diskDrives"); el.innerHTML = "";
  for (const d of drives) {
    const cls = d.pct >= 90 ? "crit" : d.pct >= 75 ? "warn" : "";
    const card = document.createElement("div");
    card.className = "drive-card";
    card.innerHTML = `
      <div class="drive-name">${esc(d.mount)}</div>
      <div class="bar"><div class="bar-fill ${cls}" style="width:${Math.min(d.pct, 100)}%"></div></div>
      <div class="drive-num">已用 ${d.used_gb} / ${d.total_gb} GB (${d.pct}%) · 可用 ${d.free_gb} GB</div>`;
    el.appendChild(card);
  }
}

const RECLAIM_LABEL = { safe: "純快取", redownload: "可重抓", container: "Docker", devdep: "相依套件", user: "個人資料", system: "系統" };

function renderDisk(data) {
  renderDrives(data.drives);
  $("diskReclaim").textContent = `可回收估計:約 ${data.reclaimable_gb} GB(純快取 + 可重抓模型)`;
  const el = $("diskList"); el.innerHTML = "";
  for (const h of data.hotspots) {
    if (!h.exists && h.gb === 0) continue;
    el.appendChild(diskRow(h));
  }
}

function diskRow(h) {
  const row = document.createElement("div");
  row.className = "proc-row disk-row";
  let growth = `<span class="growth-flat">—</span>`;
  if (h.growth) {
    const d = h.growth.delta_gb;
    if (d > 0.1) growth = `<span class="growth-up">▲ +${d} GB</span><span class="growth-flat"> /${h.growth.days}d</span>`;
    else if (d < -0.1) growth = `<span class="growth-down">▼ ${d} GB</span>`;
    else growth = `<span class="growth-flat">~0</span>`;
  }
  row.innerHTML = `
    <div class="p-label" title="${esc(h.label)}">${esc(h.label)}</div>
    <div><span class="reclaim-tag reclaim-${h.reclaim}">${RECLAIM_LABEL[h.reclaim] || h.reclaim}</span></div>
    <div class="${memClassGb(h.gb)}">${h.gb} GB</div>
    <div class="num">${esc(h.on_drive || "-")}</div>
    <div>${growth}</div>
    <div class="disk-path" title="${esc(h.path)}">${esc(h.path)}</div>`;
  return row;
}
function memClassGb(gb) { return gb >= 50 ? "num crit" : gb >= 10 ? "num hot" : "num"; }

// ---- deep scan (full walk, adapts to any machine) ----
let deepPoll = null;
let deepDrivesLoaded = false;
async function ensureDeepDrives() {
  if (deepDrivesLoaded) return;
  const a = await api();
  const dr = await a.disk_drives();
  const sel = $("deepDrive");
  sel.innerHTML = "";
  for (const d of dr.drives) {
    const o = document.createElement("option");
    o.value = d.mount; o.textContent = d.mount;
    sel.appendChild(o);
  }
  deepDrivesLoaded = true;
}

$("deepBtn").addEventListener("click", async () => {
  const a = await api();
  const root = $("deepDrive").value;
  const btn = $("deepBtn");
  btn.disabled = true;
  $("deepSection").hidden = false;
  $("deepList").innerHTML = `<div style="padding:20px;color:var(--muted)"><span class="spin"></span> 深掃 ${esc(root)} 中…(可能 1–3 分鐘)<span id="deepProg"></span></div>`;
  $("deepFiles").innerHTML = "";
  await a.disk_deep_scan(root);
  if (deepPoll) clearInterval(deepPoll);
  deepPoll = setInterval(async () => {
    const r = await a.disk_deep_result();
    if (r.state === "scanning") {
      const dp = $("deepProg");
      if (dp && r.progress) dp.textContent = ` 已掃 ${r.progress.toLocaleString()} 個資料夾`;
      return;
    }
    clearInterval(deepPoll); deepPoll = null;
    btn.disabled = false;
    if (r.state === "done") renderDeep(r.data);
    else $("deepList").innerHTML = `<div style="padding:20px;color:var(--crit)">深掃失敗:${esc(r.error || "")}</div>`;
  }, 1200);
});

function renderDeep(data) {
  const el = $("deepList"); el.innerHTML = "";
  for (const d of data.dirs) {
    const row = document.createElement("div");
    row.className = "proc-row deep-row";
    row.innerHTML = `
      <div class="p-label" title="${esc(d.name)}">${esc(d.name)}</div>
      <div><span class="reclaim-tag reclaim-${d.reclaim}">${RECLAIM_LABEL[d.reclaim] || d.reclaim}</span></div>
      <div class="${memClassGb(d.gb)}">${d.gb} GB</div>
      <div class="disk-path" title="${esc(d.path)}">${esc(d.path)}</div>`;
    el.appendChild(row);
  }
  const fEl = $("deepFiles"); fEl.innerHTML = "";
  for (const f of data.files) {
    const div = document.createElement("div");
    div.className = "deep-file";
    div.innerHTML = `<span class="num">${f.gb} GB</span><span class="fp" title="${esc(f.path)}">${esc(f.path)}</span>`;
    fEl.appendChild(div);
  }
  const note = document.createElement("div");
  note.style.cssText = "padding:10px 2px;color:var(--muted);font-size:11px";
  note.textContent = `掃了 ${data.scanned_dirs.toLocaleString()} 個資料夾,耗時 ${data.elapsed}s · 分類「未知」的請自行判斷`;
  fEl.appendChild(note);
}

// ---- plan (Phase 2: agentic cleanup) ----
let planCands = [];
let planPoll = null, planExecPoll = null;
const RISK_LABEL = { safe: "零風險", low: "低風險", medium: "中風險", high: "高風險" };

$("planBuildBtn").addEventListener("click", async () => {
  const a = await api();
  const btn = $("planBuildBtn"); btn.disabled = true;
  $("planSummary").hidden = true;
  $("planFooter").hidden = true;
  $("planResults").innerHTML = "";
  $("planList").innerHTML = `<div style="padding:24px;color:var(--muted)"><span class="spin"></span> Agent 正在掃描 RAM + 磁碟並擬定計畫…(數十秒)</div>`;
  await a.plan_build();
  if (planPoll) clearInterval(planPoll);
  planPoll = setInterval(async () => {
    const r = await a.plan_status();
    if (r.state === "building") return;
    clearInterval(planPoll); planPoll = null;
    btn.disabled = false;
    if (r.state === "done") renderPlan(r);
    else $("planList").innerHTML = `<div style="padding:24px;color:var(--crit)">產生計畫失敗:${esc(r.error || "")}</div>`;
  }, 1500);
});

function renderPlan(r) {
  planCands = r.candidates || [];
  const sum = $("planSummary");
  if (r.summary) {
    sum.hidden = false;
    sum.innerHTML = `<span class="ai-tag">AI${r.ai_ok ? "" : "(規則)"}</span>${esc(r.summary)}`;
  } else if (!r.ai_ok) {
    sum.hidden = false;
    sum.innerHTML = `<span class="ai-tag">規則模式</span>AI 判讀未取得,以下用內建規則的預設建議。`;
  } else sum.hidden = true;

  const list = $("planList"); list.innerHTML = "";
  if (!planCands.length) {
    list.innerHTML = `<div class="empty-findings">✓ 目前沒有可清理的項目。</div>`;
    $("planFooter").hidden = true; return;
  }
  for (const c of planCands) list.appendChild(planItem(c));
  $("planFooter").hidden = false;
  updatePlanTotal();
}

function planItem(c) {
  const el = document.createElement("label");
  el.className = "plan-item";
  el.innerHTML = `
    <input type="checkbox" data-cid="${c.id}" ${c.recommend ? "checked" : ""}>
    <div class="pi-main">
      <div class="pi-label">${esc(c.label)}</div>
      <div class="pi-reason">${esc(c.reason || "")}</div>
      ${c.ai_note ? `<div class="pi-ai">${esc(c.ai_note)}</div>` : ""}
    </div>
    <div class="pi-right">
      <div class="pi-reclaim">${c.reclaim_gb} GB${c.reclaim_kind === "ram" ? " RAM" : ""}</div>
      <div class="risk-badge risk-${c.risk}">${RISK_LABEL[c.risk] || c.risk}</div>
    </div>`;
  el.querySelector("input").addEventListener("change", updatePlanTotal);
  return el;
}

function selectedPlanIds() {
  return [...document.querySelectorAll("#planList input[type=checkbox]:checked")].map((i) => i.dataset.cid);
}

function updatePlanTotal() {
  const ids = new Set(selectedPlanIds());
  const sel = planCands.filter((c) => ids.has(c.id));
  const total = sel.reduce((s, c) => s + (c.reclaim_gb || 0), 0);
  const ram = sel.filter((c) => c.reclaim_kind === "ram").reduce((s, c) => s + (c.reclaim_gb || 0), 0);
  $("planSelTotal").textContent = `已選 ${sel.length} 項 · 預估回收 ${total.toFixed(1)} GB`
    + (ram > 0 ? `(含釋放 RAM ${ram.toFixed(1)} GB)` : "");
  $("planRunBtn").disabled = sel.length === 0;
}

$("planRunBtn").addEventListener("click", async () => {
  const ids = selectedPlanIds();
  if (!ids.length) return;
  const sel = planCands.filter((c) => ids.includes(c.id));
  const risky = sel.some((c) => c.risk === "medium" || c.risk === "high");
  if (!confirm(`即將執行 ${ids.length} 個動作${risky ? "(含中/高風險)" : ""}。\n這會實際關閉程序 / 刪除快取,確定?`)) return;
  const a = await api();
  $("planRunBtn").disabled = true;
  $("planResults").innerHTML = `<div style="padding:14px;color:var(--muted)"><span class="spin"></span> 執行中…</div>`;
  await a.plan_execute(ids);
  if (planExecPoll) clearInterval(planExecPoll);
  planExecPoll = setInterval(async () => {
    const r = await a.plan_exec_status();
    if (r.state === "running") {
      $("planResults").innerHTML = `<div style="padding:8px;color:var(--muted)"><span class="spin"></span> 執行中 ${r.done}/${r.total}…</div>` + renderResultRows(r.results || []);
      return;
    }
    clearInterval(planExecPoll); planExecPoll = null;
    $("planRunBtn").disabled = false;
    if (r.state === "done") {
      $("planResults").innerHTML = renderResultRows(r.results || [])
        + `<div class="plan-freed">✓ 完成 · C: 實際釋放 ${r.freed_gb} GB</div>`;
      refresh(); diskLoaded = false;   // force disk re-scan next time it's opened
    } else {
      $("planResults").innerHTML = `<div style="padding:14px;color:var(--crit)">執行失敗:${esc(r.error || "")}</div>`;
    }
  }, 1000);
});

function renderResultRows(results) {
  return results.map((r) =>
    `<div class="plan-result ${r.ok ? "ok" : "fail"}"><span class="pr-ico">${r.ok ? "✓" : "✗"}</span><span>${esc(r.label)}</span><span class="pr-msg">${esc(r.message || "")}</span></div>`
  ).join("");
}

// ---- boot ----
let firstDataSeen = false;
(async () => {
  await initEngine();
  // AI-first findings: if an engine exists, mark "assessing" up-front so the
  // findings panel shows "AI 正在進行第一次分析…" from the first render — never
  // the rule version as a placeholder.
  if (currentEngine) assessing = true;
  await refresh();
  // poll quickly until the first real snapshot arrives (warm-up done),
  // then settle into the normal slower cadence
  const warm = setInterval(async () => {
    if (firstDataSeen) {
      clearInterval(warm);
      scheduleLoop();
      // run the one automatic assessment now that the snapshot is warm. After
      // this it's manual / chosen-interval only — never tied to table refresh.
      if (currentEngine) runAssess();
      else renderFindings();   // no engine → fall back to rule findings
    } else {
      await refresh();
    }
  }, 1000);
})();
