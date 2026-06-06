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
import time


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
_SYSTEM_PRIMER = (
    "你是一個本機資源治理助手,正在協助使用者管理他電腦上的執行中程序。**重點**關注同時"
    "運行的多個 AI agent(Claude Code / Codex / Gemini / OpenCode / Hermes、MCP server、"
    "dev server 等),但也要看其他大佔用的程序(瀏覽器、Slack、Docker container、忘關的"
    "工具等)— 真正的資源問題不限於 agent。\n"
    "以下提供目前的系統快照與規則引擎已標記的異常。請用繁體中文,精簡地:\n"
    "1) 用一兩句總結現在最該注意什麼;\n"
    "2) 針對每個值得處理的項目,指出 PID、原因、以及建議動作(關閉 / 暫停 / 保留 / 觀察);\n"
    "3) 若有疑似洩漏、重複殘留 session、或非 agent 的大資源消耗者,明確指出可安全回收哪些、"
    "哪些建議保留。\n"
    "重要:你只負責建議,不要假裝已經執行任何動作。所有實際操作由使用者按鈕決定。\n"
)

_PROCESS_PRIMER = (
    "你是一個本機程序鑑定助手。使用者在他的電腦上看到下面這個程序,想知道「這到底是什麼」。"
    "請用繁體中文,精簡地回答:\n"
    "1) 這個程序是什麼、由什麼工具/框架啟動的(從命令列推斷);\n"
    "2) 它現在大概在做什麼;\n"
    "3) 佔用的資源是否正常,有沒有疑似洩漏 / 殘留 / 卡住;\n"
    "4) 關閉它安全嗎?會影響什麼?建議:保留 / 可關閉 / 先暫停觀察。\n"
    "只做判斷與建議,不要假裝已經執行任何動作。\n"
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


def build_system_prompt(snapshot: dict) -> str:
    return _SYSTEM_PRIMER + "\n\n" + build_system_context(snapshot)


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


def build_process_prompt(p: dict) -> str:
    return _PROCESS_PRIMER + "\n\n" + build_process_context(p)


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
    "你是本機資源與程序顧問,正在跟使用者對話。根據下方提供的「情境資訊」回答他的問題,"
    "繁體中文、精簡、實用。可以推斷與給建議(保留 / 關閉 / 觀察等),但只做判斷與建議,"
    "不要假裝已經執行任何動作。若資訊不足,直接說明還需要看什麼。\n"
)


def build_chat_prompt(context_text: str, messages: list[dict]) -> str:
    lines = [_CHAT_PRIMER, "", context_text, "", "=== 對話紀錄 ==="]
    for m in messages:
        who = "使用者" if m.get("role") == "user" else "助手"
        lines.append(f"{who}:{m.get('content', '')}")
    lines.append("助手:")
    return "\n".join(lines)


def chat(context_text: str, messages: list[dict],
         which: str | None = None, timeout: float = 150.0) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "找不到可用的 AI CLI(請確認在 PATH 上)。"}
    return _run_cli(which, build_chat_prompt(context_text, messages), timeout)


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


def analyze(snapshot: dict, which: str | None = None, timeout: float = 180.0) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "找不到 claude 或 codex CLI(請確認在 PATH 上)。"}
    return _run_cli(which, build_system_prompt(snapshot), timeout)


def analyze_process(proc: dict, which: str | None = None, timeout: float = 120.0) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "找不到 claude 或 codex CLI(請確認在 PATH 上)。"}
    return _run_cli(which, build_process_prompt(proc), timeout)


# ---------------------------------------------------------------------------
# Action-plan review — the LLM TRIAGES app-built candidates (it never invents
# paths or sizes). Returns JSON the app merges back onto the candidates.
# ---------------------------------------------------------------------------
import json as _json
import re as _re

_PLAN_PRIMER = (
    "你是一個本機資源清理顧問。下面是 app 已經算好的「候選清理動作」(路徑與回收量都是"
    "實際掃描出來的,不要更動數字)。請你做判斷:哪些建議現在做、哪些先別動、風險多高、"
    "用一句話說明。只輸出 JSON,格式如下,不要有其他文字:\n"
    '{"summary":"一兩句總結整體建議",'
    '"items":[{"id":"<候選id>","recommend":true/false,'
    '"risk":"safe|low|medium|high","note":"一句話原因"}]}\n'
)


def build_plan_prompt(candidates: list[dict], context: dict) -> str:
    lines = [_PLAN_PRIMER, "", "=== 系統概況 ==="]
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
                which: str | None = None, timeout: float = 150.0) -> dict:
    """Ask the CLI to triage candidates. Returns {ok, summary, items} or a
    graceful fallback (ok=False) so the app can still show rule-based defaults."""
    which = which or preferred()
    if not which or not candidates:
        return {"ok": False, "error": "no-cli-or-candidates"}
    res = _run_cli(which, build_plan_prompt(candidates, context), timeout)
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
    "你是本機資源分析顧問。根據下面的系統快照(含規則引擎的初步標記,可能有誤),"
    "判斷『真正值得使用者注意』的問題並做出有深度的分析。重點關注:AI agent 記憶體洩漏、"
    "殭屍/孤兒程序、同專案重複殘留的 agent session、失控的大佔用者(含非 agent)。\n"
    "務必正確辨識系統程序(Memory Compression、dwm、svchost、System、Registry、瀏覽器本體等)"
    "—— 這些通常正常,不要誤判成『忘了關的 session』或洩漏。寧可少報也不要亂報。\n"
    "每筆 finding 的分析要具體、有證據,不要只說『能不能砍』。\n"
    "只輸出 JSON,不要任何其他文字,格式如下:\n"
    '{"findings":[{"severity":"critical|warn|info","title":"精簡標題(點出是什麼問題)",'
    '"detail":"2-3 句深入分析:這程序在做什麼、為什麼值得注意(引用具體證據如記憶體大小/成長、'
    '閒置多久、子程序數、佔用的 port、父程序狀態)、不處理會怎樣",'
    '"pids":[相關PID數字],"action":"kill|kill-tree|review|none",'
    '"verdict":"繁體中文,一句可信的結論+理由,例如『可安全結束 — 閒置 6 小時且無未存檔工作』",'
    '"confidence":"high|medium|low"}]}\n'
    "detail 與 verdict 都用繁體中文。沒有值得注意的問題時,findings 給空陣列 []。"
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


def verdict(proc: dict, which: str | None = None, timeout: float = 90.0) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "no-cli"}
    res = _run_cli(which, _VERDICT_PRIMER + "\n\n" + build_process_context(proc), timeout)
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
             timeout: float = 90.0) -> dict:
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "no-cli"}
    ctx = _MINI_ASK_PRIMER + "\n\n" + build_process_context(proc) + "\n\n=== conversation ===\n"
    for m in messages:
        who = "User" if m.get("role") == "user" else "You"
        ctx += f"{who}: {m.get('content','')}\n"
    ctx += "You:"
    return _run_cli(which, ctx, timeout)


_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_ASSESS_CACHE = os.path.join(_DATA_DIR, "assess_cache.json")


def assess_cached(snapshot: dict, which: str | None = None, ttl: float = 180.0) -> dict:
    """Shared on-disk assessment cache so the mini panel and the full dashboard
    (separate processes) reuse one AI assessment instead of each running its own.
    Returns the cached findings if fresh (< ttl), else runs assess() and stores it."""
    try:
        with open(_ASSESS_CACHE, encoding="utf-8") as f:
            c = _json.load(f)
        if (time.time() - c.get("ts", 0)) < ttl and isinstance(c.get("findings"), list):
            return {"ok": True, "findings": c["findings"], "engine": c.get("engine"), "cached": True}
    except (OSError, ValueError):
        pass
    res = assess(snapshot, which=which)
    if res.get("ok"):
        try:
            os.makedirs(_DATA_DIR, exist_ok=True)
            with open(_ASSESS_CACHE, "w", encoding="utf-8") as f:
                _json.dump({"ts": time.time(), "findings": res.get("findings", []),
                            "engine": res.get("engine")}, f, ensure_ascii=False)
        except OSError:
            pass
    return res


def assess(snapshot: dict, which: str | None = None, timeout: float = 150.0) -> dict:
    """Ask the CLI to write contextual findings. Returns {ok, findings, engine}
    or {ok: False} so the UI can fall back to the rule-engine findings."""
    which = which or preferred()
    if not which:
        return {"ok": False, "error": "找不到可用的 AI CLI。"}
    prompt = _ASSESS_PRIMER + "\n\n" + build_system_context(snapshot)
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
