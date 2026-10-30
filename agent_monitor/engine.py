"""
Core engine: cross-platform (Windows + macOS) detection of AI-agent processes,
resource accounting, and rule-based anomaly detection.

Pure psutil so the exact same code runs on Windows and macOS. No OS-specific
shelling out — that is what makes this portable, unlike a PowerShell-only tool.
"""
from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass, field, asdict

import psutil


# ---------------------------------------------------------------------------
# Classification signatures
# ---------------------------------------------------------------------------
# Each agent process is bucketed into a category. Order matters: the first
# matching rule wins, so put the most specific signatures first.
#
# A signature matches against the lowercased full command line (joined argv).

@dataclass(frozen=True)
class Category:
    key: str
    label: str
    # processes in this category are "agents we care about"; everything else
    # is treated as background noise and hidden by default.
    is_agent: bool = True


CATEGORIES = {
    "claude-code":   Category("claude-code", "Claude Code (CLI)"),
    "codex":         Category("codex", "Codex (CLI)"),
    "gemini-cli":    Category("gemini-cli", "Gemini CLI"),
    "opencode":      Category("opencode", "OpenCode"),
    "hermes":        Category("hermes", "Hermes Agent"),
    "termhive":      Category("termhive", "TermHive session"),
    "mcp-server":    Category("mcp-server", "MCP server"),
    "dev-server":    Category("dev-server", "Dev server"),
    "ollama":        Category("ollama", "Ollama / local LLM"),
    "claude-desktop":Category("claude-desktop", "Claude Desktop"),
    "node-other":    Category("node-other", "Node (other)"),
    "python-agent":  Category("python-agent", "Python agent"),
    "other":         Category("other", "Other", is_agent=False),
}


# Names that get the full classification + cwd / cmdline lookup. Non-matching
# processes are STILL included in scans (so the user sees Chrome / Slack /
# Docker etc.), but with cheap minimal info — they're just background context,
# not things we know how to label or apply agent-specific rules to.
AGENT_NAME_HINTS = (
    "node", "claude", "codex", "python", "py", "ollama", "gemini",
    "bun", "deno", "npm", "npx", "electron", "tsx", "ts-node",
    "opencode", "hermes",
)


def _safe_mem(proc: "psutil.Process") -> float:
    try:
        return proc.memory_info().rss / 1024**2
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return 0.0


def _is_candidate(name: str) -> bool:
    n = (name or "").lower()
    if n.endswith(".exe"):
        n = n[:-4]
    return any(n == h or n.startswith(h) for h in AGENT_NAME_HINTS)


def _classify(name: str, cmdline: str) -> str:
    n = (name or "").lower()
    c = cmdline or ""

    # TermHive sessions are claude-code under the hood but worth their own bucket
    if ".termhive" in c:
        return "termhive"
    if "@anthropic-ai/claude-code" in c or "claude-code" in c or \
       re.search(r"\bclaude-code\b", c):
        return "claude-code"
    # Claude Desktop (Electron app) — has electron --type flags or WindowsApps/.app path
    if ("claude" in n or "claude" in c) and (
        "--type=" in c or "windowsapps" in c.lower() or "claude.app" in c.lower()
    ):
        return "claude-desktop"
    if "@openai/codex" in c or re.search(r"[\\/]codex(\.js)?\b", c) or n == "codex" or n == "codex.exe":
        return "codex"
    if "@google/gemini" in c or "gemini-cli" in c:
        return "gemini-cli"
    # OpenCode — Go binary or npm wrapper; match either the bare name or the
    # signature path / package marker.
    if n == "opencode" or n == "opencode.exe" or "@opencode" in c or \
       re.search(r"[\\/\s]opencode([\s/\\]|$)", c):
        return "opencode"
    # Hermes Agent (NousResearch). Binary is usually `hermes`; multi-agent
    # subagents show up with the same name + a session id in argv.
    if n == "hermes" or n == "hermes.exe" or "hermes-agent" in c or \
       re.search(r"[\\/\s]hermes([\s/\\]|$)", c):
        return "hermes"
    if "ollama" in n:
        return "ollama"
    # MCP servers — node processes that speak Model Context Protocol
    if re.search(r"(^|[\\/\s@])mcp\b", c) or "modelcontextprotocol" in c or \
       "-mcp@" in c or "/mcp/" in c or "\\mcp\\" in c or "mcp-server" in c:
        return "mcp-server"
    # Dev servers commonly spawned by agents while working
    if any(t in c for t in ("vite:dev", "vite dev", "next dev", "next/dist/bin/next",
                            "remix vite", "@remix-run", "remotion", "webpack",
                            "nodemon", "ng serve", "react-scripts")):
        return "dev-server"
    # argv[0] fallback. Many agent CLIs overwrite their process title — Claude
    # Code re-titles to its version string (e.g. "2.1.152"), so AGENT_NAME_HINTS
    # misses it and the noise filter throws away a real agent session. Looking
    # at the first cmdline token (the actual binary path/name) catches these.
    toks = c.strip().split()
    if toks:
        arg0 = toks[0].rsplit("/", 1)[-1].rsplit("\\", 1)[-1].lower()
        if arg0.endswith(".exe"):
            arg0 = arg0[:-4]
        if arg0 == "claude":
            return "claude-code"
        if arg0 == "codex":
            return "codex"
        if arg0 == "gemini":
            return "gemini-cli"
        if arg0 == "opencode":
            return "opencode"
        if arg0 == "hermes":
            return "hermes"
    if "claude" in n:
        # bare claude.exe with no other markers -> treat as claude-code
        return "claude-code"
    if n.startswith("node"):
        return "node-other"
    if n.startswith("python") or n.startswith("py"):
        # only flag python that looks like an agent runtime
        if any(t in c for t in ("codex", "agent", "mcp", "openai", "anthropic", "langchain")):
            return "python-agent"
    return "other"


# ---------------------------------------------------------------------------
# Project attribution
# ---------------------------------------------------------------------------
_TERMHIVE_RE = re.compile(r"(?:shared_content|wiki)[\\/]([^\\/\"\s]+)", re.I)
_PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\"]+?|/Users/[^\"]+?|/home/[^\"]+?)(?=[\"\s]|$)")


def _project_for(proc: "psutil.Process", cmdline: str) -> str | None:
    m = _TERMHIVE_RE.search(cmdline or "")
    if m:
        return m.group(1)
    # current working directory is the most reliable signal for dev servers / clis
    try:
        cwd = proc.cwd()
        if cwd:
            base = os.path.basename(cwd.rstrip("\\/"))
            if base and base.lower() not in ("", "system32", "windows"):
                return base
    except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
        pass
    # fall back to a project-looking folder in the command line
    for hit in _PATH_RE.findall(cmdline or ""):
        parts = re.split(r"[\\/]", hit)
        # the segment right before node_modules / .next / build is usually the repo
        for i, seg in enumerate(parts):
            if seg.lower() in ("node_modules", ".next", "build", "dist") and i > 0:
                return parts[i - 1]
    return None


def _short_label(category: str, cmdline: str, project: str | None, name: str = "") -> str:
    """A compact human label, e.g. 'vite:dev :3002' or 'claude · SuiXu'.

    For non-agent processes (category="other" etc.), the OS-level process name
    ("Safari", "Numbers", "com.apple.WebKit.WebContent") is the most useful
    label — better than "Other · <cwd-basename>", since the cwd basename has
    no project meaning for those.
    """
    cat = CATEGORIES.get(category)
    if not (cat and cat.is_agent):
        return name or (cat.label if cat else category)
    base = cat.label
    port = None
    pm = re.search(r"--port[ =](\d+)", cmdline or "") or re.search(r"-p[ =](\d{2,5})\b", cmdline or "")
    if pm:
        port = pm.group(1)
    bits = [base]
    if project:
        bits.append(f"· {project}")
    if port:
        bits.append(f":{port}")
    return " ".join(bits)


# ---------------------------------------------------------------------------
# Snapshot data model
# ---------------------------------------------------------------------------
@dataclass
class ProcInfo:
    pid: int
    ppid: int
    name: str
    category: str
    label: str
    project: str | None
    mem_mb: float
    cpu: float
    age_hr: float
    status: str
    parent_name: str
    parent_alive: bool
    children: int
    idle_min: float = 0.0   # minutes since this process last used CPU (observed)
    ports: list = field(default_factory=list)
    cmdline: str = ""


@dataclass
class Finding:
    severity: str          # "critical" | "warn" | "info"
    rule: str
    title: str
    detail: str
    pids: list             # affected pids
    action: str            # suggested action: "kill" | "kill-tree" | "suspend" | "review" | "none"


class Monitor:
    """Stateful so CPU% deltas and process handles persist across refreshes.

    Heavy, rarely-changing per-process facts (command line, working directory,
    category, project, label) are computed once per pid and cached. This is what
    keeps the 3-5s refresh loop cheap — recomputing cwd()/cmdline for ~600
    processes every tick was the original cause of UI jank.
    """

    PORTS_TTL = 8.0  # seconds; listening ports rarely change

    def __init__(self):
        self._cache: dict[int, psutil.Process] = {}
        # static facts per pid: {create_time, cmdline, category, project, label}
        self._static: dict[int, dict] = {}
        self._ports_cache: dict[int, list] = {}
        self._ports_at: float = 0.0
        # per-pid timestamp of the last time we saw it use CPU — lets us report
        # "idle for X" (a far better zombie signal than raw uptime). Only as
        # accurate as how long Agentinel has been observing.
        self._last_active: dict[int, float] = {}
        # scan() mutates shared caches; serialize so the background warm-up and
        # the UI's polling calls can't race on the dicts.
        self._lock = threading.Lock()

    IDLE_CPU_EPS = 0.3  # CPU% below this counts as "not active" this tick

    def _idle_min(self, pid: int, cpu: float, now: float) -> float:
        la = self._last_active.get(pid)
        if la is None or cpu >= self.IDLE_CPU_EPS:
            la = now
            self._last_active[pid] = la
        return round((now - la) / 60, 1)

    def _static_for(self, proc: "psutil.Process", info: dict) -> dict:
        pid = info["pid"]
        st = self._static.get(pid)
        # reuse only if the slot really is the same process (pid reuse guard)
        if st is not None and st["create_time"] == info["create_time"]:
            return st
        try:
            cmdline = " ".join(proc.cmdline())
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            cmdline = info["name"] or ""
        category = _classify(info["name"], cmdline)
        project = _project_for(proc, cmdline)
        st = {
            "create_time": info["create_time"],
            "cmdline": cmdline,
            "category": category,
            "project": project,
            "label": _short_label(category, cmdline, project, info["name"]),
        }
        self._static[pid] = st
        return st

    # -- system-wide ------------------------------------------------------
    def system(self) -> dict:
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        return {
            "ram_total_gb": round(vm.total / 1024**3, 2),
            "ram_used_gb": round((vm.total - vm.available) / 1024**3, 2),
            "ram_pct": vm.percent,
            "swap_total_gb": round(sw.total / 1024**3, 2),
            "swap_used_gb": round(sw.used / 1024**3, 2),
            "cpu_pct": psutil.cpu_percent(interval=None),
        }

    # -- per-process scan -------------------------------------------------
    def _ports_by_pid(self) -> dict[int, list]:
        """Cached with a short TTL — net_connections() is expensive on Windows."""
        now = time.time()
        if self._ports_cache and (now - self._ports_at) < self.PORTS_TTL:
            return self._ports_cache
        out: dict[int, list] = {}
        try:
            for c in psutil.net_connections(kind="inet"):
                if c.status == psutil.CONN_LISTEN and c.pid and c.laddr:
                    out.setdefault(c.pid, [])
                    port = c.laddr.port
                    if port not in out[c.pid]:
                        out[c.pid].append(port)
        except (psutil.AccessDenied, OSError):
            pass
        self._ports_cache = out
        self._ports_at = now
        return out

    def scan(self, include_noise: bool = True) -> list[ProcInfo]:
        with self._lock:
            return self._scan_locked(include_noise)

    def _scan_locked(self, include_noise: bool) -> list[ProcInfo]:
        now = time.time()
        ports = self._ports_by_pid()
        results: list[ProcInfo] = []
        child_count: dict[int, int] = {}
        name_by_pid: dict[int, str] = {}

        # single pass over the process table; build name map + child counts here
        # so we never construct an extra Process() per row just to read a name.
        # NOTE: deliberately NOT requesting "status" — on Windows it opens a
        # handle per process and cost ~5s for 600 procs. We don't display it.
        raw = []
        for proc in psutil.process_iter(["pid", "ppid", "name", "create_time"]):
            try:
                info = proc.info
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            pid = info["pid"]
            name_by_pid[pid] = info["name"] or "?"
            child_count[info["ppid"]] = child_count.get(info["ppid"], 0) + 1
            # cache the handle so cpu_percent() deltas stay stable across refreshes
            p = self._cache.get(pid)
            if p is None:
                p = proc
                self._cache[pid] = p
            raw.append((p, info))

        live_pids = set(name_by_pid)
        # prune dead pids from all caches
        for dead in [pid for pid in self._cache if pid not in live_pids]:
            self._cache.pop(dead, None)
            self._static.pop(dead, None)
            self._last_active.pop(dead, None)
        self._name_by_pid = name_by_pid   # kept for the tree builder

        for p, info in raw:
            candidate = _is_candidate(info["name"])
            if not candidate:
                mem_mb_quick = round(_safe_mem(p), 1)
                # Light non-candidates: 30 MB menubar daemons are true noise.
                # In agents-only mode skip them entirely (the original cheap
                # skip); in noise mode keep them but don't pay for cmdline/cwd.
                if mem_mb_quick < 200:
                    if not include_noise:
                        continue
                    ppid = info["ppid"]
                    results.append(ProcInfo(
                        pid=info["pid"], ppid=ppid, name=info["name"],
                        category="other", label=info["name"], project=None,
                        mem_mb=mem_mb_quick, cpu=0.0,
                        age_hr=round((now - info["create_time"]) / 3600, 1),
                        status="", parent_name=name_by_pid.get(ppid, "?"),
                        parent_alive=ppid in live_pids,
                        children=child_count.get(info["pid"], 0),
                        ports=sorted(ports.get(info["pid"], [])), cmdline=info["name"]))
                    continue
                # Heavy non-candidate — fall through to the static + classify
                # path. This is what lets re-titled agents (Claude Code uses
                # its version string as process title, so AGENT_NAME_HINTS
                # misses it) get promoted to their real category, and even
                # for plain Chrome / Slack it gives the AI prompt cmdline.
            static = self._static_for(p, info)
            category = static["category"]
            cat = CATEGORIES.get(category)
            # In agents-only mode (include_noise=False), drop non-agent
            # categories — e.g. a heavy Chrome promoted to "other" here.
            if not include_noise and cat and not cat.is_agent:
                continue
            try:
                mem = p.memory_info().rss / 1024**2
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            try:
                cpu = p.cpu_percent(None)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                cpu = 0.0
            ppid = info["ppid"]
            parent_alive = ppid in live_pids
            parent_name = name_by_pid.get(ppid, "") if parent_alive else (name_by_pid.get(ppid, "") or "?")
            results.append(ProcInfo(
                pid=info["pid"],
                ppid=ppid,
                name=info["name"],
                category=category,
                label=static["label"],
                project=static["project"],
                mem_mb=round(mem, 1),
                cpu=round(cpu, 1),
                age_hr=round((now - info["create_time"]) / 3600, 1),
                status="",
                parent_name=parent_name,
                parent_alive=parent_alive,
                children=child_count.get(info["pid"], 0),
                idle_min=self._idle_min(info["pid"], cpu, now),
                ports=sorted(ports.get(info["pid"], [])),
                cmdline=static["cmdline"],
            ))

        results.sort(key=lambda r: r.mem_mb, reverse=True)
        return results

    # -- process tree (agent → spawned shells/children) ------------------
    # Roots are the "primary" agent processes; their FULL descendant subtree is
    # included (even low-RAM cmd/bash/node shells that claude/codex spawn), so
    # the user can see who spawned what. Runs on demand, not every refresh.
    # only the primary agent CLIs anchor a tree; their spawned node/cmd/bash
    # helpers show up nested underneath rather than as their own roots.
    _TREE_ROOT_CATS = {"claude-code", "codex", "gemini-cli", "opencode",
                       "hermes", "termhive"}
    _TREE_SKIP_NAMES = {"conhost.exe", "conhost"}  # pure console-host noise

    def agent_trees(self) -> list[dict]:
        with self._lock:
            return self._agent_trees_locked()

    def _agent_trees_locked(self) -> list[dict]:
        now = time.time()
        info: dict[int, dict] = {}
        children: dict[int, list] = {}
        for proc in psutil.process_iter(["pid", "ppid", "name"]):
            try:
                i = proc.info
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            info[i["pid"]] = i
            children.setdefault(i["ppid"], []).append(i["pid"])

        def cat_of(pid):
            st = self._static.get(pid)
            return st["category"] if st else "other"

        def mem_of(pid):
            try:
                return round(psutil.Process(pid).memory_info().rss / 1024**2, 1)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                return 0.0

        def cmdline_of(pid):
            st = self._static.get(pid)
            if st:
                return st["cmdline"]
            try:                              # shells aren't in the static cache
                return " ".join(psutil.Process(pid).cmdline())
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                return info.get(pid, {}).get("name", "")

        def build(pid, depth=0):
            st = self._static.get(pid)
            node = {
                "pid": pid,
                "name": info.get(pid, {}).get("name", ""),
                "label": st["label"] if st else (info.get(pid, {}).get("name") or str(pid)),
                "category": cat_of(pid),
                "mem_mb": mem_of(pid),
                "idle_min": round((now - self._last_active.get(pid, now)) / 60, 1),
                "cmdline": cmdline_of(pid),
                "children": [],
            }
            if depth < 30:
                for c in sorted(children.get(pid, [])):
                    if c == pid or (info.get(c, {}).get("name") or "").lower() in self._TREE_SKIP_NAMES:
                        continue
                    node["children"].append(build(c, depth + 1))
            return node

        roots = []
        for pid, i in info.items():
            if cat_of(pid) not in self._TREE_ROOT_CATS:
                continue
            if cat_of(i["ppid"]) in self._TREE_ROOT_CATS:   # nested under another agent
                continue
            roots.append(pid)

        trees = [build(pid) for pid in roots]

        def subtree_mem(n):
            return n["mem_mb"] + sum(subtree_mem(c) for c in n["children"])

        trees.sort(key=subtree_mem, reverse=True)
        return trees

    # -- anomaly rules ----------------------------------------------------
    def findings(self, procs: list[ProcInfo], sysinfo: dict) -> list[Finding]:
        out: list[Finding] = []

        # 1) memory leak: a single dev/node process hogging a lot of RAM
        for p in procs:
            if p.category in ("dev-server", "node-other") and p.mem_mb >= 4000:
                out.append(Finding(
                    "critical", "leak",
                    f"疑似記憶體洩漏:{p.label}",
                    f"PID {p.pid} 吃了 {p.mem_mb/1024:.1f} GB,已存活 {p.age_hr:.0f} 小時。"
                    f"dev server 長時間累積到這個量級通常是洩漏。",
                    [p.pid], "kill-tree",
                ))

        # 2) idle agent session: an AGENT CLI sitting idle with lots of RAM.
        # Scoped to agent-session categories only — otherwise Windows system
        # processes (Memory Compression, dwm…) and browsers get mislabelled as
        # "forgotten sessions", which is exactly the kind of dumb false positive
        # the rule engine is bad at. The AI assessment layer handles nuance.
        idle_cats = ("claude-code", "termhive", "codex", "gemini-cli",
                     "opencode", "hermes", "python-agent")
        for p in procs:
            # idle for ≥2h is a far better zombie signal than raw uptime — a
            # session can be hours old yet still in active use.
            if p.category in idle_cats and p.idle_min >= 120 and p.mem_mb >= 300:
                if not any(p.pid in f.pids for f in out):
                    hrs = p.idle_min / 60
                    out.append(Finding(
                        "warn", "idle-session",
                        f"閒置 session:{p.label}",
                        f"PID {p.pid} 已 {hrs:.1f} 小時沒有任何 CPU 活動(佔 {p.mem_mb:.0f} MB),"
                        f"很可能是忘了關的殭屍 session。",
                        [p.pid], "review",
                    ))

        # 3) duplicate sessions: same project running many agent CLIs
        dup_cats = ("claude-code", "termhive", "codex", "gemini-cli", "opencode", "hermes")
        groups: dict[tuple, list[ProcInfo]] = {}
        for p in procs:
            if p.category in dup_cats and p.project:
                groups.setdefault((p.category, p.project), []).append(p)
        for (cat, project), members in groups.items():
            pids_in = {m.pid for m in members}
            roots = [m for m in members if m.ppid not in pids_in]
            if len(roots) > 2:
                pids = [m.pid for m in members]
                total = sum(m.mem_mb for m in members)
                out.append(Finding(
                    "warn", "duplicate",
                    f"重複 session:{project} 有 {len(roots)} 個 {CATEGORIES[cat].label}",
                    f"同一專案開了 {len(roots)} 個 session,合計 {total:.0f} MB。"
                    f"通常保留 1 個即可,其餘可能是殘留。",
                    pids, "review",
                ))

        # 4) stale sessions: agent CLIs alive for a very long time
        stale_cats = ("claude-code", "termhive", "codex", "gemini-cli", "opencode", "hermes")
        # Group by (category, project) so we can skip sibling processes and only
        # report the root session per group.
        group_pids: dict[tuple, set[int]] = {}
        for proc in procs:
            if proc.category in stale_cats and proc.project:
                group_pids.setdefault((proc.category, proc.project), set()).add(proc.pid)
        for p in procs:
            if p.category in stale_cats and p.age_hr >= 48:
                # Skip sibling processes in the same group – only report the root.
                if p.ppid in group_pids.get((p.category, p.project), set()):
                    continue
                # Skip hermes gateway wrapper launched by osascript; the service
                # itself is meant to stay alive and should not be flagged as stale.
                if p.category == "hermes" and p.parent_name == "osascript":
                    continue
                if not any(p.pid in f.pids for f in out):
                    out.append(Finding(
                        "info", "stale",
                        f"長壽 session({p.age_hr:.0f} 小時):{p.label}",
                        f"PID {p.pid} 已存活超過 2 天,確認是否還需要。",
                        [p.pid], "review",
                    ))

        # 5) orphans: parent process is gone
        for p in procs:
            if not p.parent_alive and p.category != "other":
                out.append(Finding(
                    "warn", "orphan",
                    f"孤兒程序:{p.label}",
                    f"PID {p.pid} 的父程序 (PPID {p.ppid}) 已不存在,可能是殭屍殘留。",
                    [p.pid], "review",
                ))

        # 6) system memory pressure
        if sysinfo["ram_pct"] >= 85:
            out.insert(0, Finding(
                "critical" if sysinfo["ram_pct"] >= 92 else "warn", "pressure",
                f"系統記憶體吃緊:{sysinfo['ram_pct']:.0f}%",
                f"已用 {sysinfo['ram_used_gb']:.1f} / {sysinfo['ram_total_gb']:.1f} GB。"
                f"建議優先處理下方紅色項目。",
                [], "none",
            ))

        sev_rank = {"critical": 0, "warn": 1, "info": 2}
        out.sort(key=lambda f: sev_rank.get(f.severity, 3))
        return out

    # -- full snapshot for the UI ----------------------------------------
    def snapshot(self, include_noise: bool = True, limit: int | None = None) -> dict:
        """Full system snapshot.

        `include_noise=True` (the new default) gives the user / AI a full-system
        view, not just AI-agent processes — a resource sentinel should see the
        Chrome / Slack / Docker tax too. When True the visible process list is
        capped at the heaviest 100 by RAM so the UI doesn't drown; the findings
        engine and the per-category counts still operate on the full list, so
        rules and aggregates stay accurate even past the cap.

        `include_noise=False` keeps the legacy focused mode (agents only). The
        GUI still exposes this as a toggle for users who want the tight view.
        """
        procs = self.scan(include_noise=include_noise)
        sysinfo = self.system()
        # findings operate on the FULL list so a small duplicate session sitting
        # at rank 120 by RAM still gets flagged.
        findings = self.findings(procs, sysinfo)
        # group counts use the full list too — they're a header summary, not
        # tied to whatever the visible cap is.
        by_cat: dict[str, dict] = {}
        for p in procs:
            g = by_cat.setdefault(p.category, {"count": 0, "mem_mb": 0.0,
                                               "label": CATEGORIES.get(p.category, Category(p.category, p.category)).label})
            g["count"] += 1
            g["mem_mb"] += p.mem_mb
        for g in by_cat.values():
            g["mem_mb"] = round(g["mem_mb"], 1)

        if include_noise and limit is None:
            limit = 100
        visible = procs[:limit] if limit else procs

        return {
            "system": sysinfo,
            "groups": by_cat,
            "processes": [asdict(p) for p in visible],
            "total_processes": len(procs),
            "findings": [asdict(f) for f in findings],
            "ts": int(now_ms()),
        }


def now_ms() -> float:
    return time.time() * 1000
