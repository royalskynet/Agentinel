"""
Agentinel Mini — a tray / menu-bar resident mini panel.

The "glance" entry point (vs. the full dashboard in app.py): a small frameless
popover that lives in the system tray (Windows) or menu bar (macOS), shows live
RAM/CPU + the top leak/zombie alert, and links to the full dashboard.

  python mini.py

Tray icon: left-click toggles the panel; right-click for the menu.
"""
from __future__ import annotations

import ctypes
import os
import sys
import subprocess
import threading
import time

import webview
from PIL import Image, ImageDraw
import pystray

from agent_monitor import engine, actions, ai

HERE = os.path.dirname(os.path.abspath(__file__))
MINI_UI = os.path.join(HERE, "ui", "mini.html")
APP_PY = os.path.join(HERE, "app.py")

# The pywebview Window must NOT live on the js_api object: pywebview serializes
# the api object's attributes for JS, and walking window.native (a WinForms/COM
# object) recurses infinitely → the JS bridge fails to init. Keep it module-level.
_WIN = {"window": None, "visible": True}

W, H = 372, 524
IS_WIN = sys.platform.startswith("win")


def _screen_size() -> tuple[int, int]:
    if IS_WIN:
        try:
            u = ctypes.windll.user32
            u.SetProcessDPIAware()
            return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        except Exception:  # noqa: BLE001
            pass
    return 1920, 1080


def _anchor() -> tuple[int, int]:
    sw, sh = _screen_size()
    if IS_WIN:                       # bottom-right, above the taskbar
        return sw - W - 14, sh - 48 - H - 10
    return sw - W - 14, 36           # macOS: top-right, under the menu bar


class MiniApi:
    def __init__(self):
        self.monitor = engine.Monitor()
        # prime cpu counters in the BACKGROUND — the first scan can take many
        # seconds on a busy machine and must NOT block window creation.
        threading.Thread(target=self._safe_warm, daemon=True).start()
        self._lock = threading.Lock()
        self._verdicts: dict[int, dict] = {}   # pid -> {state, verdict, confidence}
        self._asks: dict[int, dict] = {}       # pid -> {state, thread:[{q,a}]}
        self._proccache: dict[int, dict] = {}  # pid -> full ProcInfo (for AI context)
        self._assess = {"state": "none", "findings": [], "ts": 0.0}

    def _safe_warm(self):
        try:
            self.monitor.scan()
        except Exception:  # noqa: BLE001
            pass

    _SEV_RANK = {"critical": 0, "warn": 1, "info": 2}
    _ASSESS_TTL = 180.0   # re-assess at most every 3 min

    def _maybe_assess(self):
        """Kick off an AI assessment in the background if none/stale."""
        with self._lock:
            st, age = self._assess["state"], time.time() - self._assess["ts"]
            if st == "running":
                return
            if st != "none" and age < self._ASSESS_TTL:
                return
            self._assess["state"] = "running"

        def worker():
            snap = self.monitor.snapshot()
            res = ai.assess(snap)
            with self._lock:
                if res.get("ok"):
                    self._assess = {"state": "done", "findings": res.get("findings", []), "ts": time.time()}
                else:
                    self._assess = {"state": "error", "findings": [], "ts": time.time()}

        threading.Thread(target=worker, daemon=True).start()

    def mini_snapshot(self) -> dict:
        snap = self.monitor.snapshot()
        s = snap["system"]
        # cache full proc dicts (with cmdline) for AI context
        self._proccache = {p["pid"]: p for p in snap["processes"]}

        self._maybe_assess()
        with self._lock:
            ai_findings = list(self._assess["findings"])
            astate = self._assess["state"]
        rule_findings = snap.get("findings", [])

        def most_severe(fs):
            for f in sorted(fs, key=lambda x: self._SEV_RANK.get(x.get("severity"), 3)):
                return {"title": f.get("title", ""), "detail": f.get("detail", ""),
                        "pid": (f["pids"][0] if f.get("pids") else None)}
            return None

        # alert: AI's most-severe when ready; rule fallback if AI failed (so we
        # never falsely say "all clear" just because the AI call timed out);
        # "analyzing" while the first AI pass is still running.
        assessing = False
        if astate == "done" and ai_findings:
            alert, active = most_severe(ai_findings), ai_findings
        elif astate == "error":
            alert, active = most_severe(rule_findings), rule_findings
        elif astate in ("running", "none"):
            alert, active, assessing = None, [], True
        else:                                   # AI done, genuinely nothing
            alert, active = None, []

        sev_by_pid = {}
        for f in active:
            for pid in f.get("pids", []):
                sev_by_pid.setdefault(pid, f.get("severity", "info"))

        # only AGENT processes (claude/codex/termhive/node/mcp/ollama…), NOT
        # browsers/docker/system — this is an agent sentinel, Chrome is noise here.
        agents = [p for p in snap["processes"] if p["category"] != "other"]
        top = sorted(agents, key=lambda p: p["mem_mb"], reverse=True)[:5]
        procs = [{"pid": p["pid"], "label": p["label"], "category": p["category"],
                  "mem_mb": p["mem_mb"], "flag": sev_by_pid.get(p["pid"])} for p in top]
        return {"system": {"ram_used_gb": s["ram_used_gb"], "ram_total_gb": s["ram_total_gb"],
                           "ram_pct": s["ram_pct"], "cpu_pct": s["cpu_pct"]},
                "issues": len(active), "alert": alert, "procs": procs,
                "assessing": assessing}

    def _proc(self, pid: int) -> dict | None:
        p = self._proccache.get(pid)
        if p:
            return p
        for x in self.monitor.snapshot(include_noise=True)["processes"]:
            if x["pid"] == pid:
                return x
        return None

    # ---- AI verdict (one-line "safe to end?"), async + cached per pid ----
    def verdict_get(self, pid: int) -> dict:
        pid = int(pid)
        with self._lock:
            v = self._verdicts.get(pid)
            if v and v["state"] in ("done", "error"):
                return dict(v)
            if v and v["state"] == "running":
                return {"state": "running"}
            self._verdicts[pid] = {"state": "running"}
        proc = self._proc(pid)

        def worker():
            res = ai.verdict(proc) if proc else {"ok": False, "error": "gone"}
            with self._lock:
                if res.get("ok"):
                    self._verdicts[pid] = {"state": "done", "verdict": res["verdict"],
                                           "confidence": res.get("confidence", "medium")}
                else:
                    self._verdicts[pid] = {"state": "error", "error": res.get("error", "")}

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "running"}

    # ---- inline Q&A, async + per-pid thread ----
    def ask_send(self, pid: int, question: str) -> dict:
        pid = int(pid)
        q = (question or "").strip()
        if not q:
            return {"state": "idle"}
        with self._lock:
            a = self._asks.setdefault(pid, {"state": "idle", "thread": []})
            if a["state"] == "running":
                return {"state": "running"}
            a["thread"].append({"q": q, "a": None})
            a["state"] = "running"
            thread = list(a["thread"])
        proc = self._proc(pid)
        messages = []
        for turn in thread:
            messages.append({"role": "user", "content": turn["q"]})
            if turn["a"]:
                messages.append({"role": "assistant", "content": turn["a"]})

        def worker():
            res = ai.mini_ask(proc, messages) if proc else {"ok": False, "error": "gone"}
            ans = res.get("text", "") if res.get("ok") else ("(" + res.get("error", "failed") + ")")
            with self._lock:
                a2 = self._asks.get(pid)
                if a2 and a2["thread"]:
                    a2["thread"][-1]["a"] = ans
                    a2["state"] = "done"

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "running"}

    def ask_get(self, pid: int) -> dict:
        with self._lock:
            a = self._asks.get(int(pid))
            return {"state": a["state"], "thread": list(a["thread"])} if a else {"state": "idle", "thread": []}

    def ask_reset(self, pid: int) -> dict:
        with self._lock:
            self._asks.pop(int(pid), None)
        return {"ok": True}

    def kill(self, pid: int) -> dict:
        return actions.kill(int(pid))

    def hide_panel(self):
        try:
            if _WIN["window"]:
                _WIN["window"].hide()
                _WIN["visible"] = False
        except Exception:  # noqa: BLE001
            pass

    def open_dashboard(self):
        # Don't stack duplicate dashboards — each is ~250-540MB and reruns AI on
        # launch. If one is already running, just don't spawn another.
        if not _dashboard_running():
            try:
                flags = 0x00000008 if IS_WIN else 0  # DETACHED_PROCESS
                subprocess.Popen([sys.executable, APP_PY], creationflags=flags) if IS_WIN \
                    else subprocess.Popen([sys.executable, APP_PY])
            except Exception:  # noqa: BLE001
                pass
        self.hide_panel()
        return {"already_open": _dashboard_running()}


def _dashboard_running() -> bool:
    """True if a full dashboard (app.py) python process is already running."""
    import psutil
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            cl = p.info["cmdline"] or []
            if p.info["name"] in ("python.exe", "pythonw.exe") and cl and cl[-1].endswith("app.py"):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def _tray_image() -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 6, 58, 58], radius=16, fill=(63, 123, 246, 255))
    # simple shield/check mark
    d.line([(22, 33), (29, 41), (44, 23)], fill=(255, 255, 255, 255), width=6, joint="curve")
    return img


def main():
    api = MiniApi()
    x, y = _anchor()
    window = webview.create_window(
        "Agentinel Mini", url=MINI_UI, js_api=api,
        width=W, height=H, x=x, y=y,
        frameless=True, easy_drag=True, resizable=False,
        on_top=True, hidden=False,        # show on launch so it's obviously running
    )
    _WIN["window"] = window

    def toggle(icon=None, item=None):
        try:
            if _WIN["visible"]:
                window.hide(); _WIN["visible"] = False
            else:
                window.show(); _WIN["visible"] = True
        except Exception as e:  # noqa: BLE001
            print(f"[tray] toggle error: {e!r}", flush=True)

    def open_dash(icon=None, item=None):
        api.open_dashboard()

    def quit_app(icon=None, item=None):
        try:
            icon.stop()
        except Exception:  # noqa: BLE001
            pass
        os._exit(0)

    menu = pystray.Menu(
        pystray.MenuItem("Show / hide panel", toggle, default=True),
        pystray.MenuItem("Open full dashboard", open_dash),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_app),
    )
    icon = pystray.Icon("Agentinel", _tray_image(), "Agentinel — resource sentinel", menu)

    def start_tray():
        icon.run()        # blocks in this worker thread; tray callbacks fire here

    webview.start(start_tray, debug=os.environ.get("AGENTMON_DEBUG") == "1")


if __name__ == "__main__":
    main()
