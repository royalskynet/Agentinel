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


def detect_cli() -> dict:
    """Return which agent CLIs are available on PATH (path or None)."""
    return {
        "claude": shutil.which("claude"),
        "codex": shutil.which("codex"),
    }


def preferred() -> str | None:
    cli = detect_cli()
    if cli["claude"]:
        return "claude"
    if cli["codex"]:
        return "codex"
    return None


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------
_SYSTEM_PRIMER = (
    "你是一個本機資源治理助手,正在協助使用者管理他電腦上同時執行的多個 AI agent "
    "(Claude Code / Codex CLI、MCP server、dev server 等)。以下提供目前的系統快照與"
    "規則引擎已標記的異常。請用繁體中文,精簡地:\n"
    "1) 用一兩句總結現在最該注意什麼;\n"
    "2) 針對每個值得處理的項目,指出 PID、原因、以及建議動作(關閉 / 暫停 / 保留 / 觀察);\n"
    "3) 若有疑似洩漏或重複殘留 session,明確指出可安全回收哪些、哪些建議保留。\n"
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


def build_system_prompt(snapshot: dict) -> str:
    sysinfo = snapshot.get("system", {})
    findings = snapshot.get("findings", [])
    procs = snapshot.get("processes", [])[:20]  # cap to keep the prompt small

    lines = [_SYSTEM_PRIMER, "", "=== 系統 ==="]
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
    lines.append("=== 目前 agent 程序 (前 20,依記憶體排序) ===")
    for p in procs:
        lines.append(
            f"PID {p['pid']} | {p['label']} | {p['category']} | "
            f"{p['mem_mb']:.0f}MB | CPU {p['cpu']}% | {p['age_hr']}h | "
            f"parent={p['parent_name']}({'alive' if p['parent_alive'] else 'GONE'}) | "
            f"ports={p['ports']}"
        )
    return "\n".join(lines)


def build_process_prompt(p: dict) -> str:
    lines = [_PROCESS_PRIMER, "", "=== 程序資訊 ==="]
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


# ---------------------------------------------------------------------------
# CLI runner
# ---------------------------------------------------------------------------
def _run_cli(which: str, prompt: str, timeout: float) -> dict:
    path = shutil.which(which)
    if not path:
        return {"ok": False, "error": f"{which} 不在 PATH 上。"}

    # Feed the prompt via STDIN to sidestep all command-line quoting/newline
    # problems — critical on Windows where the CLI is a .CMD shim run via cmd.exe.
    on_win = sys.platform.startswith("win")
    if which == "claude":
        cmd = "claude -p" if on_win else [path, "-p"]
    else:  # codex
        cmd = "codex exec -" if on_win else [path, "exec", "-"]

    try:
        proc = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=on_win,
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
