"""CLI entry — surfaces the same Monitor + AI engine as the desktop app, with
zero WebView overhead. Lets the user (and any Claude Code Skill / MCP shim) hit
the engine from a terminal:

    agentinel scan              # plain text table
    agentinel scan --json       # JSON snapshot for downstream tools
    agentinel advise            # snapshot → local claude/codex → advice
    agentinel advise --json     # same but structured (advice + snapshot)

Invoked via `python -m agent_monitor <subcmd>` or the `./agentinel` wrapper.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import ai, engine


# ---------------------------------------------------------------------------
# formatting helpers (kept tiny — no rich/tabulate dep so the CLI stays light)
# ---------------------------------------------------------------------------
def _fmt_mem(mb: float) -> str:
    return f"{mb/1024:.1f}GB" if mb >= 1024 else f"{mb:.0f}MB"


def _fmt_age(hr: float) -> str:
    if hr >= 24:
        return f"{hr/24:.1f}d"
    if hr >= 1:
        return f"{hr:.0f}h"
    return f"{hr*60:.0f}m"


_SEV_TAG = {"critical": "!!", "warn": " !", "info": " ·"}


def _print_table(snap: dict, top: int) -> None:
    s = snap["system"]
    print(
        f"RAM {s['ram_used_gb']:.1f}/{s['ram_total_gb']:.1f} GB ({s['ram_pct']:.0f}%)"
        f"  |  CPU {s['cpu_pct']:.0f}%"
        f"  |  swap {s['swap_used_gb']:.1f}/{s['swap_total_gb']:.1f} GB"
    )

    findings = snap.get("findings") or []
    if findings:
        print()
        print(f"=== Findings ({len(findings)}) ===")
        for f in findings:
            tag = _SEV_TAG.get(f["severity"], "  ")
            print(f"{tag} {f['title']}")
            print(f"     {f['detail']}")
            if f["pids"]:
                pids = ", ".join(str(p) for p in f["pids"])
                print(f"     PIDs: {pids}  →  建議: {f['action']}")

    procs = snap.get("processes") or []
    if not procs:
        print("\n(沒有偵測到 agent 程序)")
        return

    print()
    print(f"=== Processes (top {top}, 依 RAM 排序) ===")
    print(f"{'PID':>6}  {'MEM':>7}  {'CPU':>5}  {'AGE':>5}  {'CATEGORY':<14}  LABEL")
    for p in procs[:top]:
        cpu_str = f"{p['cpu']:.0f}%"
        print(
            f"{p['pid']:>6}  {_fmt_mem(p['mem_mb']):>7}  {cpu_str:>5}  "
            f"{_fmt_age(p['age_hr']):>5}  {p['category']:<14}  {p['label']}"
        )

    extra = len(procs) - top
    if extra > 0:
        print(f"… {extra} 個其他程序未顯示(用 --top 調整)")


# ---------------------------------------------------------------------------
# snapshot helper — cpu_percent needs a prime-then-sleep-then-read to get real
# deltas, exactly like the desktop app's background warmup. We do it inline
# here so a one-shot `scan` actually shows useful CPU numbers, not zeros.
#
# Default is the new full-system view (include_noise=True) so AI advice and
# user scans see Chrome / Slack / Docker etc., not just AI-tagged sessions.
# ---------------------------------------------------------------------------
def _snapshot(include_noise: bool = True) -> dict:
    mon = engine.Monitor()
    mon.scan(include_noise=include_noise)   # primes cpu_percent baselines
    time.sleep(0.4)
    return mon.snapshot(include_noise=include_noise)


# ---------------------------------------------------------------------------
# subcommands
# ---------------------------------------------------------------------------
def cmd_scan(args: argparse.Namespace) -> int:
    snap = _snapshot(include_noise=not args.agents_only)
    if args.json:
        json.dump(snap, sys.stdout, ensure_ascii=False, indent=2, default=str)
        sys.stdout.write("\n")
    else:
        _print_table(snap, args.top)
    return 0


def _try_rich():
    """Returns (stdout_console, stderr_console) if rich is importable, else
    (None, None). Kept optional so missing rich falls back to plain output
    instead of crashing — `scan` doesn't need it at all."""
    try:
        from rich.console import Console
        return Console(), Console(stderr=True)
    except ImportError:
        return None, None


def cmd_advise(args: argparse.Namespace) -> int:
    cli_avail = ai.detect_cli()
    which = args.engine or ai.preferred()
    if not which:
        print("找不到 claude 或 codex CLI(請確認在 PATH 上)。", file=sys.stderr)
        return 2
    if not cli_avail.get(which):
        usable = [k for k, v in cli_avail.items() if v] or ["(無)"]
        print(f"指定的引擎 {which} 不在 PATH 上。可用:{usable}", file=sys.stderr)
        return 2

    snap = _snapshot()
    out_con, err_con = _try_rich()

    # Spinner on stderr while the AI is thinking — but only when stderr is a TTY,
    # so logs / non-interactive runs don't get garbled with cursor escapes.
    if args.json:
        res = ai.analyze(snap, which=which, timeout=args.timeout)
    elif err_con and sys.stderr.isatty():
        with err_con.status(f"[cyan]使用 {which} 分析中…[/]  "
                            f"[dim](通常 30-90 秒)[/]", spinner="dots"):
            res = ai.analyze(snap, which=which, timeout=args.timeout)
    else:
        print(f"使用 {which} 分析中…(可能 30-90 秒)", file=sys.stderr)
        res = ai.analyze(snap, which=which, timeout=args.timeout)

    if args.json:
        out = {
            "ok": bool(res.get("ok")),
            "engine": res.get("engine"),
            "advice": res.get("text", ""),
            "error": res.get("error"),
            "snapshot": snap,
        }
        json.dump(out, sys.stdout, ensure_ascii=False, indent=2, default=str)
        sys.stdout.write("\n")
        return 0 if res.get("ok") else 1

    if not res.get("ok"):
        if err_con:
            err_con.print(f"[red]✗ 分析失敗:[/]{res.get('error')}")
        else:
            print(f"✗ 分析失敗:{res.get('error')}", file=sys.stderr)
        return 1

    text = res["text"]
    # Render markdown when writing to a TTY (pretty headers / lists / code blocks).
    # When piped or redirected, emit the raw markdown so it round-trips cleanly
    # into a file or downstream tool.
    if out_con and sys.stdout.isatty():
        from rich.markdown import Markdown
        from rich.panel import Panel
        from rich.rule import Rule
        engine_used = res.get("engine") or which
        out_con.print(Rule(f"[bold cyan]Agentinel · {engine_used} 建議[/]",
                           style="cyan"))
        out_con.print(Markdown(text))
        out_con.print(Rule(style="cyan"))
    else:
        print(text)
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    """Show which AI CLIs are detected on PATH and which one `advise` will use
    by default. This is the visible side of ai.preferred()'s silent fallback
    chain (claude → codex → none)."""
    detected = ai.detect_cli()
    pref = ai.preferred()

    if args.json:
        json.dump(
            {"detected": detected, "preferred": pref},
            sys.stdout, ensure_ascii=False, indent=2,
        )
        sys.stdout.write("\n")
        return 0 if pref else 1

    out_con, _ = _try_rich()
    if out_con and sys.stdout.isatty():
        from rich.table import Table
        t = Table(title="Agentinel · 偵測到的 AI CLI", title_style="bold cyan",
                  show_lines=False, header_style="bold")
        t.add_column("Engine", style="bold")
        t.add_column("狀態")
        t.add_column("路徑", overflow="fold")
        for name, path in detected.items():
            ok = bool(path)
            status = "[green]✓ 可用[/]" if ok else "[dim]✗ 未安裝[/]"
            if name == pref:
                status += "  [bold cyan]← advise 預設[/]"
            t.add_row(name, status, path or "[dim]-[/]")
        out_con.print(t)
        if not pref:
            out_con.print("\n[yellow]⚠  沒有偵測到任何可用的 AI CLI,"
                          "[bold]advise[/] 無法執行。[/]")
        else:
            out_con.print(f"\n[dim]覆寫:[/] [bold]./agentinel advise "
                          f"--engine {('codex' if pref == 'claude' else 'claude')}[/]")
    else:
        for name, path in detected.items():
            mark = "✓" if path else "✗"
            star = "  (advise default)" if name == pref else ""
            print(f"{mark} {name}: {path or '(not installed)'}{star}")
        if not pref:
            print("\n⚠ 沒有偵測到任何 AI CLI;advise 無法執行。", file=sys.stderr)
    return 0 if pref else 1


# ---------------------------------------------------------------------------
# arg parsing
# ---------------------------------------------------------------------------
def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agentinel",
        description="本機 AI agent 資源哨兵 — CLI 介面(零 WebView 開銷)",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("scan",
                        help="掃描所有程序快照(預設全系統,不限 agent)")
    ps.add_argument("--json", action="store_true",
                    help="輸出 JSON(給 skill/script 用)")
    ps.add_argument("--agents-only", action="store_true",
                    help="只顯示已知的 agent 程序(舊版預設行為)")
    ps.add_argument("--top", type=int, default=20,
                    help="文字模式顯示前 N 個(預設 20)")
    ps.set_defaults(func=cmd_scan)

    pd = sub.add_parser("doctor", help="顯示偵測到的 AI CLI 與預設選擇")
    pd.add_argument("--json", action="store_true", help="輸出 JSON")
    pd.set_defaults(func=cmd_doctor)

    pa = sub.add_parser("advise", help="掃描後請本機 claude/codex CLI 給建議(只建議不動手)")
    pa.add_argument("--json", action="store_true",
                    help="輸出結構化 JSON(advice + snapshot)")
    pa.add_argument("--engine", choices=list(ai.ENGINES.keys()),
                    help="指定 AI 引擎(預設依 PATH 上有哪個,fallback 順序見 doctor)")
    pa.add_argument("--timeout", type=float, default=180.0,
                    help="AI 呼叫逾時秒數(預設 180)")
    pa.set_defaults(func=cmd_advise)

    return p


def main(argv=None) -> int:
    # Force UTF-8 stdio. Windows' locale codec (cp950/cp1252) can't encode the
    # ✓/✗/box glyphs or emoji we print, and crashes the moment stdout isn't a
    # UTF-8 TTY (i.e. piped to a file, jq, or another tool). This also keeps
    # `scan --json` / `advise --json` byte-clean for downstream consumers.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    args = _build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
