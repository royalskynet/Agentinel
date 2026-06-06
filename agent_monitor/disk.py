"""
Disk / storage engine. Cross-platform (Windows + macOS).

Instead of walking the whole drive (slow, minutes), we size a curated list of
known "hotspots" — the caches, model stores, container data and dev artefacts
that actually grow without bound on an AI/dev machine. This is both far faster
and far more actionable than a generic tree-map.

History is persisted so the UI can show GROWTH ("Docker grew 12 GB this week"),
which is the real signal for catching slow leaks.
"""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, asdict, field

import psutil

HOME = os.path.expanduser("~")
IS_WIN = sys.platform.startswith("win")
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
HISTORY_FILE = os.path.join(DATA_DIR, "disk_history.json")


# ---------------------------------------------------------------------------
# Hotspot registry — categorised, resolved per-OS, with a "reclaimability" hint
# ---------------------------------------------------------------------------
# reclaim: "safe"      = pure cache, tool rebuilds it (delete freely)
#          "redownload"= models/images, deleting means re-fetching
#          "container" = docker (use docker prune, vhdx compact)
#          "devdep"    = node_modules etc.
#          "user"      = user data, never auto-touch
#          "system"    = pagefile etc.
def _hf_home() -> str:
    return os.environ.get("HF_HOME") or os.path.join(HOME, ".cache", "huggingface")


def _ollama_models() -> str:
    return os.environ.get("OLLAMA_MODELS") or os.path.join(HOME, ".ollama", "models")


def hotspot_defs() -> list[dict]:
    """Return the list of hotspot definitions for the current OS."""
    L = os.path.join  # local alias
    if IS_WIN:
        local = os.path.join(HOME, "AppData", "Local")
        defs = [
            ("huggingface", "HuggingFace 模型快取", "model", "redownload", _hf_home()),
            ("ollama", "Ollama 模型", "model", "redownload", _ollama_models()),
            ("docker", "Docker 資料", "container", "container", L(local, "Docker")),
            ("pip", "pip 快取", "cache", "safe", L(local, "pip")),
            ("npm", "npm 快取", "cache", "safe", L(local, "npm-cache")),
            ("uv", "uv 快取", "cache", "safe", L(local, "uv", "cache")),
            ("yarn", "Yarn 快取", "cache", "safe", L(local, "Yarn")),
            ("pnpm", "pnpm store", "cache", "safe", L(local, "pnpm-store")),
            ("torch", "Torch 快取", "model", "redownload", L(HOME, ".cache", "torch")),
            ("temp", "暫存檔 (Temp)", "cache", "safe", L(local, "Temp")),
            ("downloads", "下載資料夾", "user", "user", L(HOME, "Downloads")),
            ("pagefile", "分頁檔 pagefile.sys", "system", "system", "C:\\pagefile.sys"),
        ]
    else:  # macOS
        caches = os.path.join(HOME, "Library", "Caches")
        defs = [
            ("huggingface", "HuggingFace 模型快取", "model", "redownload", _hf_home()),
            ("ollama", "Ollama 模型", "model", "redownload", _ollama_models()),
            ("docker", "Docker 資料", "container", "container",
             L(HOME, "Library", "Containers", "com.docker.docker", "Data")),
            ("pip", "pip 快取", "cache", "safe", L(caches, "pip")),
            ("npm", "npm 快取", "cache", "safe", L(HOME, ".npm")),
            ("uv", "uv 快取", "cache", "safe", L(HOME, ".cache", "uv")),
            ("yarn", "Yarn 快取", "cache", "safe", L(caches, "Yarn")),
            ("torch", "Torch 快取", "model", "redownload", L(HOME, ".cache", "torch")),
            ("downloads", "下載資料夾", "user", "user", L(HOME, "Downloads")),
        ]
    return [
        {"key": k, "label": lbl, "category": cat, "reclaim": rc, "path": p}
        for (k, lbl, cat, rc, p) in defs
    ]


# ---------------------------------------------------------------------------
# Fast directory sizing
# ---------------------------------------------------------------------------
def _dir_size(path: str) -> int:
    """Recursive size via os.scandir — much faster than shell globbing."""
    total = 0
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue  # don't follow junctions/symlinks (avoid double-count)
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        else:
                            total += entry.stat(follow_symlinks=False).st_size
                    except (OSError, PermissionError):
                        continue
        except (OSError, PermissionError):
            continue
    return total


def classify_path(path: str) -> tuple[str, str]:
    """Best-effort (category, reclaim) for an ARBITRARY folder found by deep scan,
    so even things we never predefined get a sensible tag + risk hint."""
    p = path.lower().replace("/", "\\")
    name = os.path.basename(path.rstrip("\\/")).lower()
    if "node_modules" in p:
        return ("devdep", "devdep")
    if any(s in p for s in ("huggingface", ".ollama", "\\torch", "/torch", "stable-diffusion", "\\models", "/models", ".cache\\whisper")):
        return ("model", "redownload")
    if any(s in p for s in ("npm-cache", "\\pip", "\\uv\\cache", "\\yarn", "pnpm", "\\.cache", "/.cache", "\\caches", "\\temp", "\\tmp")):
        return ("cache", "safe")
    if "docker" in p or "\\wsl" in p:
        return ("container", "container")
    if any(s in p for s in ("\\downloads", "\\documents", "\\videos", "\\pictures", "\\desktop", "\\music", "onedrive")):
        return ("user", "user")
    if name in ("windows", "program files", "program files (x86)", "programdata", "$recycle.bin"):
        return ("system", "system")
    return ("other", "unknown")


BIG_FILE_BYTES = 1024**3  # flag individual files >= 1 GB


def deep_scan(root: str, max_depth: int = 4, top_dirs: int = 40, top_files: int = 15,
              progress: dict | None = None) -> dict:
    """Single-pass full walk of `root` (like WizTree/du). Returns the biggest
    directories (up to max_depth) and biggest individual files anywhere — so it
    adapts to ANY machine instead of relying on a predefined list.

    Memory-bounded: only directories at depth <= max_depth are retained; deeper
    subtree sizes are rolled up into ancestors but not stored individually.
    """
    t0 = time.time()
    dirs: list[tuple] = []
    files: list[tuple] = []
    counter = {"n": 0}

    def walk(path: str, depth: int) -> int:
        total = 0
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue  # don't follow junctions (avoid double-count / loops)
                        if e.is_dir(follow_symlinks=False):
                            total += walk(e.path, depth + 1)
                        else:
                            sz = e.stat(follow_symlinks=False).st_size
                            total += sz
                            if sz >= BIG_FILE_BYTES:
                                files.append((e.path, sz))
                    except (OSError, PermissionError):
                        continue
        except (OSError, PermissionError):
            pass
        counter["n"] += 1
        if progress is not None and counter["n"] % 2000 == 0:
            progress["dirs"] = counter["n"]
        if 1 <= depth <= max_depth:
            dirs.append((path, total, depth))
        return total

    walk(root, 0)
    dirs.sort(key=lambda r: r[1], reverse=True)
    files.sort(key=lambda r: r[1], reverse=True)

    out_dirs = []
    for path, size, depth in dirs[:top_dirs]:
        cat, rec = classify_path(path)
        out_dirs.append({
            "path": path, "name": os.path.basename(path.rstrip("\\/")) or path,
            "gb": round(size / 1024**3, 2), "depth": depth,
            "category": cat, "reclaim": rec,
        })
    out_files = [{"path": p, "gb": round(s / 1024**3, 2)} for p, s in files[:top_files]]

    return {
        "root": root,
        "dirs": out_dirs,
        "files": out_files,
        "scanned_dirs": counter["n"],
        "elapsed": round(time.time() - t0, 1),
    }


def _path_size(path: str) -> int:
    try:
        if not os.path.exists(path):
            return 0
        if os.path.isfile(path):
            return os.path.getsize(path)
        return _dir_size(path)
    except (OSError, PermissionError):
        return 0


# ---------------------------------------------------------------------------
# Drives
# ---------------------------------------------------------------------------
def list_drives() -> list[dict]:
    out = []
    seen = set()
    for part in psutil.disk_partitions(all=False):
        mp = part.mountpoint
        if mp in seen:
            continue
        seen.add(mp)
        try:
            u = psutil.disk_usage(mp)
        except (OSError, PermissionError):
            continue
        out.append({
            "mount": mp,
            "fstype": part.fstype,
            "total_gb": round(u.total / 1024**3, 1),
            "used_gb": round(u.used / 1024**3, 1),
            "free_gb": round(u.free / 1024**3, 1),
            "pct": u.percent,
        })
    return out


# ---------------------------------------------------------------------------
# History (for growth tracking)
# ---------------------------------------------------------------------------
def _load_history() -> list[dict]:
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return []


def _save_history(history: list[dict]) -> None:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history[-200:], f)  # keep last 200 snapshots
    except OSError:
        pass


def _growth_for(history: list[dict], key: str, current_gb: float) -> dict | None:
    """Compare against the oldest snapshot within ~the last 7 days."""
    if not history:
        return None
    now = time.time()
    week = now - 7 * 86400
    baseline = None
    for snap in history:
        if snap.get("ts", 0) >= week:
            baseline = snap
            break
    if baseline is None:
        baseline = history[0]
    prev = baseline.get("hotspots", {}).get(key)
    if prev is None:
        return None
    delta = round(current_gb - prev, 2)
    days = max((now - baseline.get("ts", now)) / 86400, 0.01)
    return {"delta_gb": delta, "days": round(days, 1)}


# ---------------------------------------------------------------------------
# Snapshot
# ---------------------------------------------------------------------------
def scan(record_history: bool = True) -> dict:
    drives = list_drives()
    history = _load_history()

    hotspots = []
    hist_sizes = {}
    for d in hotspot_defs():
        size = _path_size(d["path"])
        gb = round(size / 1024**3, 2)
        hist_sizes[d["key"]] = gb
        hotspots.append({
            **d,
            "gb": gb,
            "exists": os.path.exists(d["path"]),
            "on_drive": (os.path.splitdrive(os.path.realpath(d["path"]))[0] if d["path"] else ""),
            "growth": _growth_for(history, d["key"], gb),
        })

    hotspots.sort(key=lambda h: h["gb"], reverse=True)

    if record_history:
        history.append({"ts": time.time(), "hotspots": hist_sizes})
        _save_history(history)

    reclaimable = round(sum(h["gb"] for h in hotspots if h["reclaim"] in ("safe", "redownload")), 1)
    return {
        "drives": drives,
        "hotspots": hotspots,
        "reclaimable_gb": reclaimable,
        "ts": time.time(),
    }
