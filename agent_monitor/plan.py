"""
Action-plan engine — the "agentic cleanup" layer.

Design contract (safety first):
  * The app builds CANDIDATE actions deterministically, with ACCURATE reclaim
    numbers from the real scan. The LLM never invents paths or sizes — it only
    triages/explains/orders the candidates (see ai.plan_review).
  * Every action is one of a small, fixed vocabulary of SAFE templates, each with
    a dedicated handler. There is no "run arbitrary shell" action.
  * Destructive handlers are guarded (path allow-list, existence checks) and the
    user must explicitly select + confirm before execution.

This generalises the manual C: cleanup done on 2026-06-06 into a reusable engine.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

import psutil

from . import actions

HOME = os.path.expanduser("~")
IS_WIN = sys.platform.startswith("win")

RISK_RANK = {"safe": 0, "low": 1, "medium": 2, "high": 3}


# ---------------------------------------------------------------------------
# Candidate generation (deterministic, grounded in the real scan)
# ---------------------------------------------------------------------------
def _docker_reclaimable_gb() -> float:
    """Ask docker how much a safe prune would reclaim (build cache + dangling)."""
    try:
        out = subprocess.run(
            "docker system df --format \"{{.Type}}|{{.Reclaimable}}\"",
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=20, shell=True,
        ).stdout or ""
    except Exception:  # noqa: BLE001
        return 0.0
    total = 0.0
    for line in out.splitlines():
        if "|" not in line:
            continue
        recl = line.split("|", 1)[1].strip()
        # forms like "10.92GB (38%)" or "0B"
        num = recl.split("(")[0].strip().upper()
        try:
            if num.endswith("GB"):
                total += float(num[:-2])
            elif num.endswith("MB"):
                total += float(num[:-2]) / 1024
            elif num.endswith("TB"):
                total += float(num[:-2]) * 1024
        except ValueError:
            continue
    return round(total, 1)


def build_candidates(ram: dict, disk: dict) -> list[dict]:
    """Return a list of candidate actions with accurate reclaim + sensible defaults."""
    cands: list[dict] = []
    pid_proc = {p["pid"]: p for p in ram.get("processes", [])}
    seen_pids = set()

    # --- RAM: kill candidates from the rule-engine findings ---
    for f in ram.get("findings", []):
        act = f.get("action")
        if act not in ("kill", "kill-tree", "review"):
            continue
        tree = act == "kill-tree"
        for pid in f.get("pids", []):
            if pid in seen_pids or pid not in pid_proc:
                continue
            seen_pids.add(pid)
            p = pid_proc[pid]
            sev = f.get("severity", "info")
            risk = "low" if sev == "critical" else "medium"
            cands.append({
                "id": f"kill-{pid}",
                "type": "kill-process",
                "params": {"pid": pid, "tree": tree},
                "label": f"關閉 {p['label']} (PID {pid})",
                "reason": f.get("title", ""),
                "reclaim_gb": round(p.get("mem_mb", 0) / 1024, 2),
                "reclaim_kind": "ram",
                "risk": risk,
                "reversible": False,
                "recommend": sev == "critical",
            })

    # --- DISK: cache purges, temp, docker ---
    PURGE_TOOLS = {"pip", "npm", "uv", "yarn"}
    for h in disk.get("hotspots", []):
        key, gb = h.get("key"), h.get("gb", 0)
        if key in PURGE_TOOLS and gb >= 0.2:
            cands.append({
                "id": f"purge-{key}",
                "type": "purge-cache",
                "params": {"tool": key},
                "label": f"清 {key} 快取",
                "reason": "純快取,下次安裝會自動重建",
                "reclaim_gb": gb, "reclaim_kind": "disk",
                "risk": "safe", "reversible": True, "recommend": True,
            })
        elif key == "temp" and gb >= 0.5:
            cands.append({
                "id": "empty-temp",
                "type": "empty-temp",
                "params": {"days": 7},
                "label": "清 7 天前的暫存檔",
                "reason": "只刪 7 天前、未使用中的暫存,避開正在用的檔",
                "reclaim_gb": gb, "reclaim_kind": "disk",
                "risk": "low", "reversible": True, "recommend": True,
            })

    docker = next((h for h in disk.get("hotspots", []) if h.get("key") == "docker"), None)
    if docker and docker.get("gb", 0) >= 5:
        recl = _docker_reclaimable_gb()
        if recl >= 0.5:
            cands.append({
                "id": "docker-prune",
                "type": "docker-prune",
                "params": {},
                "label": "Docker 安全清理 (system prune)",
                "reason": "只清已停止容器/懸空映像/建置快取,不碰運作中的或 volume",
                "reclaim_gb": recl, "reclaim_kind": "disk",
                "risk": "medium", "reversible": False, "recommend": True,
            })

    cands.sort(key=lambda c: (-c.get("reclaim_gb", 0)))
    return cands


# ---------------------------------------------------------------------------
# Safe executor — one guarded handler per action type
# ---------------------------------------------------------------------------
_PROTECTED = {
    "c:\\", "c:\\windows", "c:\\windows\\system32", "c:\\program files",
    "c:\\program files (x86)", "c:\\users", "c:\\programdata", HOME.lower(), "/",
}


def _is_safe_path(path: str) -> bool:
    """Only allow deletion under the user's home (caches/models live there)."""
    try:
        rp = os.path.realpath(path).lower().rstrip("\\/")
    except OSError:
        return False
    if not rp or rp in _PROTECTED or len(rp) < 8:
        return False
    return rp.startswith(HOME.lower())


def _run(cmd: str, timeout: float = 120) -> tuple[bool, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, shell=True,
                           cwd=os.path.expanduser("~"))
        out = (r.stdout or "").strip() + (("\n" + r.stderr.strip()) if r.stderr else "")
        return (r.returncode == 0, out.strip())
    except Exception as e:  # noqa: BLE001
        return (False, str(e))


def _h_purge_cache(p: dict) -> dict:
    cmds = {"pip": "pip cache purge", "npm": "npm cache clean --force",
            "uv": "uv cache clean", "yarn": "yarn cache clean"}
    tool = p.get("tool")
    if tool not in cmds:
        return {"ok": False, "message": f"未知快取工具:{tool}"}
    ok, out = _run(cmds[tool])
    return {"ok": ok, "message": out[:300] or ("已清除 " + tool)}


def _h_empty_temp(p: dict) -> dict:
    import time
    days = p.get("days", 7)
    cut = time.time() - days * 86400
    temp = os.path.join(HOME, "AppData", "Local", "Temp") if IS_WIN else "/tmp"
    removed = 0
    try:
        for name in os.listdir(temp):
            if name == "claude":
                continue
            fp = os.path.join(temp, name)
            try:
                if os.path.getmtime(fp) >= cut:
                    continue
                if os.path.isdir(fp):
                    shutil.rmtree(fp, ignore_errors=True)
                else:
                    os.remove(fp)
                removed += 1
            except OSError:
                continue
    except OSError as e:
        return {"ok": False, "message": str(e)}
    return {"ok": True, "message": f"清理了 {removed} 個暫存項目"}


def _h_docker_prune(p: dict) -> dict:
    ok, out = _run("docker system prune -f", timeout=180)
    line = next((l for l in out.splitlines() if "reclaimed" in l.lower()), "")
    return {"ok": ok, "message": (line or out[-200:]).strip()}


def _h_kill_process(p: dict) -> dict:
    r = actions.kill(int(p["pid"]), tree=bool(p.get("tree")))
    return {"ok": r.get("ok", False), "message": r.get("error") or f"已關閉 PID {p['pid']}"}


def _h_delete_path(p: dict) -> dict:
    path = p.get("path", "")
    if not _is_safe_path(path):
        return {"ok": False, "message": f"安全防護:拒絕刪除受保護路徑 {path}"}
    if not os.path.exists(path):
        return {"ok": False, "message": "路徑不存在"}
    try:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.remove(path)
        return {"ok": True, "message": f"已刪除 {path}"}
    except OSError as e:
        return {"ok": False, "message": str(e)}


def _h_ollama_rm(p: dict) -> dict:
    ok, out = _run(f'ollama rm "{p.get("model","")}"')
    return {"ok": ok, "message": out[:200]}


ACTION_HANDLERS = {
    "purge-cache": _h_purge_cache,
    "empty-temp": _h_empty_temp,
    "docker-prune": _h_docker_prune,
    "kill-process": _h_kill_process,
    "delete-path": _h_delete_path,
    "ollama-rm": _h_ollama_rm,
}


def execute_action(action: dict) -> dict:
    """Validate the action type against the vocabulary, then run its handler."""
    t = action.get("type")
    handler = ACTION_HANDLERS.get(t)
    if handler is None:
        return {"ok": False, "message": f"不支援的動作類型:{t}(已拒絕)"}
    try:
        return handler(action.get("params", {}))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "message": f"執行失敗:{e}"}


def free_gb(drive: str = "C:\\") -> float:
    try:
        return round(psutil.disk_usage(drive).free / 1024**3, 2)
    except OSError:
        return 0.0
