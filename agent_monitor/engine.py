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
    "termhive":      Category("termhive", "TermHive session"),
    "mcp-server":    Category("mcp-server", "MCP server"),
    "dev-server":    Category("dev-server", "Dev server"),
    "ollama":        Category("ollama", "Ollama / local LLM"),
    "claude-desktop":Category("claude-desktop", "Claude Desktop"),
    "node-other":    Category("node-other", "Node (other)"),
    "python-agent":  Category("python-agent", "Python agent"),
    "other":         Category("other", "Other", is_agent=False),
}


# Only these process names can possibly be an AI agent we track. Everything else
# is skipped *before* we pay for cmdline()/cwd(), which is what makes scans cheap.
AGENT_NAME_HINTS = (
    "node", "claude", "codex", "python", "py", "ollama", "gemini",
    "bun", "deno", "npm", "npx", "electron", "tsx", "ts-node",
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


def _short_label(category: str, cmdline: str, project: str | None) -> str:
    """A compact human label, e.g. 'vite:dev :3002' or 'claude · SuiXu'."""
    cat = CATEGORIES.get(category)
    base = cat.label if cat else category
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
        # scan() mutates shared caches; serialize so the background warm-up and
        # the UI's polling calls can't race on the dicts.
        self._lock = threading.Lock()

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
            "label": _short_label(category, cmdline, project),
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

    def scan(self, include_noise: bool = False) -> list[ProcInfo]:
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
        # prune dead pids from both caches
        for dead in [pid for pid in self._cache if pid not in live_pids]:
            self._cache.pop(dead, None)
            self._static.pop(dead, None)

        for p, info in raw:
            candidate = _is_candidate(info["name"])
            # cheap skip: non-candidate names can't be agents — don't pay for
            # cmdline()/cwd() unless the user explicitly wants the noise too.
            if not candidate and not include_noise:
                continue
            if not candidate:
                # noise-mode passthrough: minimal info, no expensive lookups
                ppid = info["ppid"]
                results.append(ProcInfo(
                    pid=info["pid"], ppid=ppid, name=info["name"],
                    category="other", label=info["name"], project=None,
                    mem_mb=round(_safe_mem(p), 1), cpu=0.0,
                    age_hr=round((now - info["create_time"]) / 3600, 1),
                    status="", parent_name=name_by_pid.get(ppid, "?"),
                    parent_alive=ppid in live_pids,
                    children=child_count.get(info["pid"], 0),
                    ports=sorted(ports.get(info["pid"], [])), cmdline=info["name"]))
                continue
            static = self._static_for(p, info)
            category = static["category"]
            cat = CATEGORIES.get(category)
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
                ports=sorted(ports.get(info["pid"], [])),
                cmdline=static["cmdline"],
            ))

        results.sort(key=lambda r: r.mem_mb, reverse=True)
        return results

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

        # 2) idle resource hog: lots of RAM, ~no CPU, old
        for p in procs:
            if p.mem_mb >= 1500 and p.cpu < 1.0 and p.age_hr >= 6 and p.category != "claude-desktop":
                if not any(p.pid in f.pids for f in out):
                    out.append(Finding(
                        "warn", "idle-hog",
                        f"閒置卻佔用大量記憶體:{p.label}",
                        f"PID {p.pid} 佔 {p.mem_mb:.0f} MB 但 CPU 幾乎為 0,已 {p.age_hr:.0f} 小時。"
                        f"可能是忘了關的 session。",
                        [p.pid], "review",
                    ))

        # 3) duplicate sessions: same project running many agent CLIs
        groups: dict[tuple, list[ProcInfo]] = {}
        for p in procs:
            if p.category in ("claude-code", "termhive", "codex") and p.project:
                groups.setdefault((p.category, p.project), []).append(p)
        for (cat, project), members in groups.items():
            if len(members) > 2:
                pids = [m.pid for m in members]
                total = sum(m.mem_mb for m in members)
                out.append(Finding(
                    "warn", "duplicate",
                    f"重複 session:{project} 有 {len(members)} 個 {CATEGORIES[cat].label}",
                    f"同一專案開了 {len(members)} 個 session,合計 {total:.0f} MB。"
                    f"通常保留 1 個即可,其餘可能是殘留。",
                    pids, "review",
                ))

        # 4) stale sessions: agent CLIs alive for a very long time
        for p in procs:
            if p.category in ("claude-code", "termhive", "codex") and p.age_hr >= 48:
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
    def snapshot(self, include_noise: bool = False) -> dict:
        procs = self.scan(include_noise=include_noise)
        sysinfo = self.system()
        findings = self.findings(procs, sysinfo)
        # group counts for the header
        by_cat: dict[str, dict] = {}
        for p in procs:
            g = by_cat.setdefault(p.category, {"count": 0, "mem_mb": 0.0,
                                               "label": CATEGORIES.get(p.category, Category(p.category, p.category)).label})
            g["count"] += 1
            g["mem_mb"] += p.mem_mb
        for g in by_cat.values():
            g["mem_mb"] = round(g["mem_mb"], 1)
        return {
            "system": sysinfo,
            "groups": by_cat,
            "processes": [asdict(p) for p in procs],
            "findings": [asdict(f) for f in findings],
            "ts": int(now_ms()),
        }


def now_ms() -> float:
    return time.time() * 1000
