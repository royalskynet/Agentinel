"""
AI bridge. Reuses the user's already-installed `claude` or `codex` CLI in
non-interactive ("print") mode, so there is no extra API key and it bills
against whatever subscription they already have.

The model is asked only to *advise*. All actions remain manual button clicks.

NOTE: each call spawns a fresh one-shot CLI process (e.g. `claude -p`) and exits
— this is NOT a long-running daemon. State (results + timestamps) is held by the
app layer, not the CLI.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time

# Serializes assessment so two windows (mini + dashboard) in the SAME process
# never run a duplicate AI call: the first computes + writes the shared cache, the
# second waits on this lock and then reads the fresh cache instead of re-running.
_ASSESS_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Engine dispatch table — the source of truth for which AI CLIs we know how
# to drive. Adding a new engine = one entry here + one _invoke_* function.
#
# Insertion order is the fallback priority used by preferred():
#   claude → codex → gemini → opencode
# We picked this order because (a) claude/codex are the most reliable for the
# non-interactive print pattern we depend on, (b) gemini's headless mode is
# documented and stable, (c) opencode is wildly popular OSS but its
# non-interactive pipeline has known quirks (see opencode#13851).
# ---------------------------------------------------------------------------
def _invoke_claude(path: str, prompt: str, on_win: bool):
    # Windows: claude is a .CMD shim, must go through cmd.exe; prompt via stdin
    # to sidestep argv quoting hell. Use the FULL resolved path (quoted) so it
    # works even when %AppData%\npm isn't on the launching process's PATH.
    if on_win:
        return f'"{path}" -p', prompt, True
    return [path, "-p"], prompt, False


def _invoke_codex(path: str, prompt: str, on_win: bool):
    if on_win:
        return f'"{path}" exec -', prompt, True
    return [path, "exec", "-"], prompt, False


def _invoke_gemini(path: str, prompt: str, on_win: bool):
    # gemini in headless mode reads from stdin when invoked with no prompt arg
    # (verified at google-gemini.github.io/gemini-cli/docs/cli/headless.html)
    if on_win:
        return f'"{path}"', prompt, True
    return [path], prompt, False


def _invoke_opencode(path: str, prompt: str, on_win: bool):
    # opencode wants the prompt as a positional arg (`opencode run <prompt>`);
    # stdin piping is documented broken (issue #13851). list-form sidesteps
    # any shell quoting concerns with multi-line prompts.
    return [path, "run", prompt], None, False


ENGINES: dict[str, dict] = {
    "claude":   {"label": "Claude Code", "bin": "claude",   "invoke": _invoke_claude},
    "codex":    {"label": "Codex CLI",   "bin": "codex",    "invoke": _invoke_codex},
    "gemini":   {"label": "Gemini CLI",  "bin": "gemini",   "invoke": _invoke_gemini},
    "opencode": {"label": "OpenCode",    "bin": "opencode", "invoke": _invoke_opencode},
}


def _resolve(bin_name: str) -> str | None:
    """Find a CLI even when it isn't on the launching process's PATH.

    A GUI launched from Explorer / a non-dev shell often has a narrower PATH than
    a terminal, so shutil.which() alone can miss npm-global shims. Fall back to
    the well-known install locations before giving up."""
    p = shutil.which(bin_name)
    if p:
        return p
    cands = []
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            for ext in (".CMD", ".cmd", ".EXE", ".exe", ".BAT", ""):
                cands.append(os.path.join(appdata, "npm", bin_name + ext))
    else:
        home = os.path.expanduser("~")
        for d in ("/usr/local/bin", "/opt/homebrew/bin",
                  os.path.join(home, ".local", "bin"),
                  os.path.join(home, ".bun", "bin"),
                  os.path.join(home, ".deno", "bin")):
            cands.append(os.path.join(d, bin_name))
    return next((c for c in cands if os.path.isfile(c)), None)


def detect_cli() -> dict:
    """Return {engine_name: path_or_None} for every engine in the dispatch table."""
    return {name: _resolve(meta["bin"]) for name, meta in ENGINES.items()}


def preferred() -> str | None:
    """First engine that's installed, in ENGINES insertion order."""
    cli = detect_cli()
    for name in ENGINES:
        if cli[name]:
            return name
    return None


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Output-language control. EN is primary; the user can switch to Traditional or
# Simplified Chinese. We DON'T generate multiple languages per call (that would
# triple token cost) — instead one strong directive tells the model which
# language to write its human-readable output in. The preference is persisted to
# a small file so the dashboard and the mini panel (separate processes) agree.
# ---------------------------------------------------------------------------
_LANG_NAME = {
    "en": "English",
    "zh-TW": "Traditional Chinese (繁體中文)",
    "zh-CN": "Simplified Chinese (简体中文)",
}
_LANG_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "lang.txt")


def get_lang() -> str:
    try:
        with open(_LANG_FILE, encoding="utf-8") as f:
            v = f.read().strip()
        if v in _LANG_NAME:
            return v
    except OSError:
        pass
    return "en"


def set_lang(lang: str) -> str:
    lang = lang if lang in _LANG_NAME else "en"
    try:
        os.makedirs(os.path.dirname(_LANG_FILE), exist_ok=True)
        with open(_LANG_FILE, "w", encoding="utf-8") as f:
            f.write(lang)
    except OSError:
        pass
    return lang


def _lang_line(lang: str | None) -> str:
    name = _LANG_NAME.get(lang or "en", "English")
    return ("IMPORTANT: Write ALL human-readable output (titles, details, verdicts, "
            f"summaries, notes and chat replies) in {name}, regardless of the "
            "language of these instructions or of the data below.\n")


_SYSTEM_PRIMER = (
    "You are a local resource-governance assistant helping the user manage the "
    "running processes on their machine. Focus on the many concurrent AI agents "
    "(Claude Code / Codex / Gemini / OpenCode / Hermes, MCP servers, dev servers, "
    "etc.), but also watch other heavy processes (browsers, Slack, Docker "
    "containers, forgotten tools) — real resource problems aren't limited to "
    "agents.\n"
    "Below is the current system snapshot plus anomalies the rule engine flagged. "
    "Be concise:\n"
    "1) Summarise in a sentence or two what most deserves attention right now;\n"
    "2) For each item worth handling, give the PID, the reason, and a suggested "
    "action (kill / suspend / keep / watch);\n"
    "3) Call out suspected leaks, duplicate leftover sessions, or non-agent heavy "
    "users — say clearly which are safe to reclaim and which to keep.\n"
    "You only ADVISE; never pretend to have performed any action. Every real "
    "operation is decided by the user's button click.\n"
)

_PROCESS_PRIMER = (
    "You are a local process-identification assistant. The user sees the process "
    "below on their machine and wants to know what it actually is. Be concise:\n"
    "1) What this process is and what tool/framework launched it (infer from the "
    "command line);\n"
    "2) What it is probably doing right now;\n"
    "3) Whether its resource use looks normal, or shows signs of a leak / leftover "
    "/ being stuck;\n"
    "4) Is it safe to end? What would it affect? Recommend: keep / safe to end / "
    "suspend and watch first.\n"
    "Only judge and advise; never pretend to have performed any action.\n"
)


def build_system_context(snapshot: dict) -> str:
    """The system info block (no primer) — shared by one-shot analyze and chat."""
    sysinfo = snapshot.get("system", {})
    findings = snapshot.get("findings", [])
    procs = snapshot.get("processes", [])[:20]  # cap to keep the prompt small

    lines = ["=== 系統 ==="]
    lines.append(
        f"RAM 使用 {sysinfo.get('ram_used_gb')}/{sysinfo.get('ram_total_gb')} GB "
        f"({sysinfo.get('ram_pct')}%) | swap {sysinfo.get('swap_used_gb')}/"
        f"{sysinfo.get('swap_total_gb')} GB | CPU {sysinfo.get('cpu_pct')}%"
    )
    lines.append("")
    lines.append("=== 規則引擎已標記的異常 ===")
    if findings:
        for f in findings:
            lines.append(f"[{f['severity']}] {f['title']} — {f['detail']} "
                         f"(PIDs: {f['pids']}, 建議: {f['action']})")
    else:
        lines.append("(無)")
    lines.append("")
    lines.append("=== 目前 top 20 程序 (依記憶體排序) ===")
    for p in procs:
        idle = p.get("idle_min", 0)
        idle_str = f"{idle/60:.1f}h" if idle >= 60 else f"{idle:.0f}m"
        lines.append(
            f"PID {p['pid']} | {p['label']} | {p['category']} | "
            f"{p['mem_mb']:.0f}MB | CPU {p['cpu']}% | 存活 {p['age_hr']}h | 閒置 {idle_str} | "
            f"parent={p['parent_name']}({'alive' if p['parent_alive'] else 'GONE'}) | "
            f"ports={p['ports']}"
        )
        # Include the command line for any process whose label doesn't already
        # identify it — this is what lets the AI resolve mystery processes (e.g.
        # a non-agent showing label '2.1.152') without having to ask the user
        # to run `ps`. Heavy non-agents now carry cmdline via engine.py.
        cmd = (p.get("cmdline") or "").strip()
        if cmd and cmd != p.get("name") and cmd != p.get("label"):
            if len(cmd) > 240:
                cmd = cmd[:240] + "…"
            lines.append(f"    cmdline: {cmd}")
    return "\n".join(lines)


def build_system_prompt(snapshot: dict, lang: str | None = None) -> str:
    return _lang_line(lang) + _SYSTEM_PRIMER + "\n\n" + build_system_context(snapshot)


def build_process_context(p: dict) -> str:
    """The process info block (no primer) — shared by one-shot analyze and chat."""
    lines = ["=== 程序資訊 ==="]
    lines.append(f"PID: {p.get('pid')}  (父程序 PID {p.get('ppid')} = "
                 f"{p.get('parent_name')}, {'存活' if p.get('parent_alive') else '已消失'})")
    lines.append(f"名稱/分類: {p.get('name')} / {p.get('category')}")
    lines.append(f"專案: {p.get('project') or '(未知)'}")
    lines.append(f"記憶體: {p.get('mem_mb')} MB | CPU: {p.get('cpu')}% | "
                 f"存活: {p.get('age_hr')} 小時 | 子程序: {p.get('children')} | "
                 f"監聽 port: {p.get('ports')}")
    lines.append("")
    lines.append("=== 完整命令列 ===")
    lines.append(p.get("cmdline") or "(取不到)")
    return "\n".join(lines)


def build_process_prompt(p: dict, lang: str | None = None) -> str:
    return _lang_line(lang) + _PROCESS_PRIMER + "\n\n" + build_process_context(p)


def build_tree_context(node: dict) -> str:
    """Flatten an agent process tree (with each node's command line) into text
    the model can read — this is what lets it explain cryptic node/bun/cmd
    children in plain language."""
    lines = ["=== Agent 程序樹(含每個程序的命令列)==="]

    def walk(n, depth):
        idle = n.get("idle_min", 0)
        idle_s = f"{idle/60:.1f}h" if idle >= 60 else f"{idle:.0f}m"
        indent = "  " * depth + ("└─ " if depth else "")
        lines.append(f"{indent}{n.get('label')} [{n.get('category')}] "
                     f"PID {n.get('pid')} | {n.get('mem_mb')}MB | 閒置 {idle_s}")
        cmd = (n.get("cmdline") or "").strip()
        if cmd:
            if len(cmd) > 300:
                cmd = cmd[:300] + "…"
            lines.append("  " * depth + f"   cmdline: {cmd}")
        for c in n.get("children", []):
            walk(c, depth + 1)

    walk(node, 0)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Conversational chat — re-sends the running transcript each turn (the CLIs are
# one-shot/stateless), so the user can ask follow-ups about a process or the
# whole system. Engine-agnostic; works with claude/codex/gemini/opencode.
# ---------------------------------------------------------------------------
_CHAT_PRIMER = (
    "You are a local resource & process advisor talking with the user. Answer "
    "their questions using the context below — concise, practical. You may infer "
    "and recommend (keep / end / watch, etc.), but only judge and advise; never "
    "pretend to have performed any action. If the info is insufficient, say what "
    "else you'd need to see.\n"
)


def build_chat_prompt(context_text: str, messages: list[dict], lang: str | None = None) -> str:
    lines = [_lang_line(lang) + _CHAT_PRIMER, "", context_text, "", "=== conversation ==="]
    for m in messages:
        who = "User" if m.get("role") == "user" else "Assistant"
        lines.append(f"{who}: {m.get('content', '')}")
    lines.append("Assistant:")
    return "\n".join(lines)


def chat(context_text: str, messages: list[dict],
         which: str | None = None, timeout: float = 150.0, lang: str | None = None) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "No usable AI CLI found (check it's on PATH)."}
    return _run_cli(which, build_chat_prompt(context_text, messages, lang), timeout)


# ---------------------------------------------------------------------------
# CLI runner
# ---------------------------------------------------------------------------
def _run_cli(which: str, prompt: str, timeout: float) -> dict:
    meta = ENGINES.get(which)
    if not meta:
        return {"ok": False, "error": f"未知引擎:{which}"}
    path = _resolve(meta["bin"])
    if not path:
        return {"ok": False, "error": f"找不到 {which} CLI(PATH 與 npm 全域目錄都沒有)。"}

    on_win = sys.platform.startswith("win")
    cmd, stdin_input, shell = meta["invoke"](path, prompt, on_win)

    try:
        proc = subprocess.run(
            cmd,
            input=stdin_input,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=shell,
            cwd=os.path.expanduser("~"),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"{which} 分析逾時({int(timeout)}s)。", "engine": which}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"呼叫 {which} 失敗:{e}", "engine": which}

    out = (proc.stdout or "").strip()
    if not out and proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or "未知錯誤").strip()[:500], "engine": which}
    return {"ok": True, "engine": which, "text": out}


def analyze(snapshot: dict, which: str | None = None, timeout: float = 180.0,
            lang: str | None = None) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "No claude/codex CLI found (check it's on PATH)."}
    return _run_cli(which, build_system_prompt(snapshot, lang), timeout)


def analyze_process(proc: dict, which: str | None = None, timeout: float = 120.0,
                    lang: str | None = None) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "No claude/codex CLI found (check it's on PATH)."}
    return _run_cli(which, build_process_prompt(proc, lang), timeout)


# ---------------------------------------------------------------------------
# Action-plan review — the LLM TRIAGES app-built candidates (it never invents
# paths or sizes). Returns JSON the app merges back onto the candidates.
# ---------------------------------------------------------------------------
import json as _json
import re as _re

_PLAN_PRIMER = (
    "You are a local resource-cleanup advisor. Below are cleanup candidates the "
    "app has already computed (paths and reclaim sizes were measured by a real "
    "scan — do NOT change the numbers). Your job is to triage: which to do now, "
    "which to leave alone, how risky each is, and a one-line reason. Output ONLY "
    "JSON in this exact shape, no other text:\n"
    '{"summary":"one or two sentences summarising the overall recommendation",'
    '"items":[{"id":"<candidate id>","recommend":true/false,'
    '"risk":"safe|low|medium|high","note":"one-line reason"}]}\n'
    "Write the summary and every note in the requested output language.\n"
)


def build_plan_prompt(candidates: list[dict], context: dict, lang: str | None = None) -> str:
    lines = [_lang_line(lang) + _PLAN_PRIMER, "", "=== 系統概況 ==="]
    s = context.get("system", {})
    lines.append(f"RAM {s.get('ram_used_gb')}/{s.get('ram_total_gb')} GB ({s.get('ram_pct')}%)")
    for d in context.get("drives", []):
        lines.append(f"磁碟 {d.get('mount')} 可用 {d.get('free_gb')} GB / {d.get('total_gb')} GB ({d.get('pct')}%)")
    lines.append("\n=== 候選動作 ===")
    for c in candidates:
        lines.append(
            f"id={c['id']} | {c['label']} | 回收≈{c.get('reclaim_gb',0)}GB "
            f"({c.get('reclaim_kind','')}) | 預設風險={c['risk']} | {c['reason']}"
        )
    return "\n".join(lines)


def _extract_json(text: str) -> dict | None:
    m = _re.search(r"\{.*\}", text or "", _re.DOTALL)
    if not m:
        return None
    try:
        return _json.loads(m.group(0))
    except _json.JSONDecodeError:
        return None


def plan_review(candidates: list[dict], context: dict,
                which: str | None = None, timeout: float = 150.0, lang: str | None = None) -> dict:
    """Ask the CLI to triage candidates. Returns {ok, summary, items} or a
    graceful fallback (ok=False) so the app can still show rule-based defaults."""
    which = which or preferred()
    if not which or not candidates:
        return {"ok": False, "error": "no-cli-or-candidates"}
    res = _run_cli(which, build_plan_prompt(candidates, context, lang), timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error", "cli-failed")}
    data = _extract_json(res.get("text", ""))
    if not data or "items" not in data:
        return {"ok": False, "error": "bad-json", "raw": res.get("text", "")[:400]}
    return {"ok": True, "engine": res.get("engine"),
            "summary": data.get("summary", ""), "items": data.get("items", [])}


# ---------------------------------------------------------------------------
# AI assessment — replaces the crude rule-engine findings with contextual ones.
# Runs on a SEPARATE, slower cadence than the table refresh (manual / interval),
# so we never call the CLI every few seconds.
# ---------------------------------------------------------------------------
_ASSESS_PRIMER = (
    "You are a local resource-analysis advisor. Using the system snapshot below "
    "(which includes the rule engine's preliminary flags — these may be wrong), "
    "decide which problems TRULY deserve the user's attention and analyse them in "
    "depth. Focus on: AI-agent memory leaks, zombie/orphan processes, duplicate "
    "leftover agent sessions in the same project, runaway heavy users (agent or "
    "not).\n"
    "Be sure to correctly identify system processes (Memory Compression, dwm, "
    "svchost, System, Registry, the browser itself, etc.) — these are usually "
    "normal; do NOT mistake them for 'forgotten sessions' or leaks. Prefer "
    "under-reporting to false alarms.\n"
    "Each finding's analysis must be specific and evidence-based, not just "
    "'can I kill it'.\n"
    "Output ONLY JSON, no other text, in this exact shape:\n"
    '{"findings":[{"severity":"critical|warn|info","title":"concise title naming the problem",'
    '"detail":"2-3 sentences of deep analysis: what this process is doing, why it deserves '
    'attention (cite concrete evidence — memory size/growth, idle time, child count, bound '
    'ports, parent state), and what happens if ignored",'
    '"pids":[related PID numbers],"action":"kill|kill-tree|review|none",'
    '"verdict":"one credible conclusion + reason, e.g. \'Safe to end — idle 6h with no unsaved work\'",'
    '"confidence":"high|medium|low"}]}\n'
    "Write the title, detail and verdict in the requested output language. "
    "When nothing deserves attention, return an empty array: findings: []."
)


# ---------------------------------------------------------------------------
# Mini-panel AI: a one-line "safe to end?" verdict + a free-text Q&A. English,
# to match the redesign. Keeps the glance-sized panel trustworthy.
# ---------------------------------------------------------------------------
_VERDICT_PRIMER = (
    "You judge a single process on the user's machine and tell them whether it is safe to end. "
    "Reply with ONLY JSON, no other text: "
    '{"verdict":"one short sentence","confidence":"high|medium|low"}. '
    "Verdict style examples: 'Safe to end — grew while idle, no unsaved work.', "
    "'Not a leak — holding a loaded model; ending reclaims the RAM.', "
    "'Normal for a browser — not an agent; quit it from the app.'. Keep the verdict under ~18 words."
)

_MINI_ASK_PRIMER = (
    "You are a concise resource assistant answering questions about ONE process, in English. "
    "Use the process info below. 1-2 sentences, practical. Only advise; never claim to have acted. "
    "If you can't tell from the info, say so and suggest opening the full chat."
)


def verdict(proc: dict, which: str | None = None, timeout: float = 90.0,
            lang: str | None = None) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "no-cli"}
    res = _run_cli(which, _lang_line(lang) + _VERDICT_PRIMER + "\n\n" + build_process_context(proc), timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error", "cli-failed")}
    data = _extract_json(res.get("text", ""))
    if not data or "verdict" not in data:
        return {"ok": True, "engine": res.get("engine"),
                "verdict": (res.get("text", "").strip()[:180] or "No clear verdict."),
                "confidence": "medium"}
    conf = data.get("confidence") if data.get("confidence") in ("high", "medium", "low") else "medium"
    return {"ok": True, "engine": res.get("engine"),
            "verdict": str(data.get("verdict", ""))[:220], "confidence": conf}


def mini_ask(proc: dict, messages: list[dict], which: str | None = None,
             timeout: float = 90.0, lang: str | None = None) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "no-cli"}
    ctx = _lang_line(lang) + _MINI_ASK_PRIMER + "\n\n" + build_process_context(proc) + "\n\n=== conversation ===\n"
    for m in messages:
        who = "User" if m.get("role") == "user" else "You"
        ctx += f"{who}: {m.get('content','')}\n"
    ctx += "You:"
    return _run_cli(which, ctx, timeout)


_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_ASSESS_CACHE = os.path.join(_DATA_DIR, "assess_cache.json")


def assess_cached(snapshot: dict, which: str | None = None, ttl: float = 900.0,
                  lang: str | None = None) -> dict:
    """Shared on-disk assessment cache so the mini panel and the full dashboard
    (separate processes) reuse one AI assessment instead of each running its own.
    Returns the cached findings if fresh (< ttl) AND in the same language, else
    runs assess() and stores it."""
    lang = lang or get_lang()

    def _fresh():
        try:
            with open(_ASSESS_CACHE, encoding="utf-8") as f:
                c = _json.load(f)
            if ((time.time() - c.get("ts", 0)) < ttl and isinstance(c.get("findings"), list)
                    and c.get("lang", "en") == lang):
                return {"ok": True, "findings": c["findings"], "engine": c.get("engine"), "cached": True}
        except (OSError, ValueError):
            pass
        return None

    hit = _fresh()
    if hit:
        return hit
    # Miss: serialize so a concurrent caller (the other window) doesn't run a
    # duplicate AI pass — it'll wait here, then find the cache the first one wrote.
    with _ASSESS_LOCK:
        hit = _fresh()
        if hit:
            return hit
        res = assess(snapshot, which=which, lang=lang)
        if res.get("ok"):
            try:
                os.makedirs(_DATA_DIR, exist_ok=True)
                with open(_ASSESS_CACHE, "w", encoding="utf-8") as f:
                    _json.dump({"ts": time.time(), "findings": res.get("findings", []),
                                "engine": res.get("engine"), "lang": lang}, f, ensure_ascii=False)
            except OSError:
                pass
        return res


def assess(snapshot: dict, which: str | None = None, timeout: float = 150.0,
           lang: str | None = None) -> dict:
    """Ask the CLI to write contextual findings. Returns {ok, findings, engine}
    or {ok: False} so the UI can fall back to the rule-engine findings."""
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "No usable AI CLI found."}
    prompt = _lang_line(lang) + _ASSESS_PRIMER + "\n\n" + build_system_context(snapshot)
    res = _run_cli(which, prompt, timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error", "cli-failed")}
    data = _extract_json(res.get("text", ""))
    if data is None or "findings" not in data:
        return {"ok": False, "error": "bad-json", "raw": res.get("text", "")[:400]}
    # keep only well-formed findings
    clean = []
    for f in data.get("findings", []):
        if not isinstance(f, dict) or not f.get("title"):
            continue
        clean.append({
            "severity": f.get("severity") if f.get("severity") in ("critical", "warn", "info") else "info",
            "rule": "ai",
            "title": str(f.get("title", ""))[:120],
            "detail": str(f.get("detail", ""))[:400],
            "pids": [int(p) for p in f.get("pids", []) if isinstance(p, (int, float, str)) and str(p).isdigit()],
            "action": f.get("action") if f.get("action") in ("kill", "kill-tree", "review", "none") else "review",
            "verdict": str(f.get("verdict", ""))[:220],
            "confidence": f.get("confidence") if f.get("confidence") in ("high", "medium", "low") else "medium",
        })
    return {"ok": True, "engine": res.get("engine"), "findings": clean}
