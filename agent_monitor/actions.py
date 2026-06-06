"""
Process actions. Everything here is gated behind an explicit user click in the
UI — the monitor never acts on its own. Cross-platform via psutil.
"""
from __future__ import annotations

import psutil


def _proc(pid: int) -> psutil.Process:
    return psutil.Process(pid)


def describe(pid: int) -> dict:
    """Used to confirm what we're about to act on, before acting."""
    try:
        p = _proc(pid)
        return {
            "pid": pid,
            "name": p.name(),
            "cmdline": " ".join(p.cmdline()),
            "children": [c.pid for c in p.children(recursive=True)],
        }
    except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
        return {"pid": pid, "error": str(e)}


def kill(pid: int, tree: bool = False, timeout: float = 5.0) -> dict:
    """Terminate a process (and optionally its descendants). Graceful first,
    then force. Returns a per-pid result map."""
    try:
        p = _proc(pid)
    except psutil.NoSuchProcess:
        return {"ok": False, "error": "程序已不存在"}
    except psutil.AccessDenied:
        return {"ok": False, "error": "存取被拒(可能需要系統管理員)"}

    targets = []
    if tree:
        try:
            targets.extend(p.children(recursive=True))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    targets.append(p)  # parent last

    for t in targets:
        try:
            t.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    gone, alive = psutil.wait_procs(targets, timeout=timeout)
    for t in alive:
        try:
            t.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return {"ok": True, "terminated": [t.pid for t in targets]}


def suspend(pid: int) -> dict:
    try:
        _proc(pid).suspend()
        return {"ok": True}
    except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
        return {"ok": False, "error": str(e)}


def resume(pid: int) -> dict:
    try:
        _proc(pid).resume()
        return {"ok": True}
    except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
        return {"ok": False, "error": str(e)}
