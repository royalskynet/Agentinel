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

W, H = 372, 668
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
    def __init__(self, monitor=None, open_dashboard_cb=None):
        # accept a shared Monitor (unified launcher) or make our own (standalone
        # `python mini.py`). Monitor is thread-safe across both windows.
        self.monitor = monitor or engine.Monitor()
        # When run inside the unified process the launcher passes a callback that
        # opens the dashboard as a sibling WINDOW (no second process). Standalone
        # mini.py leaves this None and falls back to spawning app.py.
        self._open_dashboard_cb = open_dashboard_cb
        # prime cpu counters in the BACKGROUND — the first scan can take many
        # seconds on a busy machine and must NOT block window creation.
        threading.Thread(target=self._safe_warm, daemon=True).start()
        self._lock = threading.Lock()
        self._asks: dict[int, dict] = {}       # pid -> {state, thread:[{q,a}]}
        self._proccache: dict[int, dict] = {}  # pid -> full ProcInfo (for AI context)
        self._assess = {"state": "none", "findings": [], "ts": 0.0}
        self._auto = False     # auto re-assess off by default (manual / on-open only)

    def _safe_warm(self):
        try:
            self.monitor.scan()
        except Exception:  # noqa: BLE001
            pass

    _SEV_RANK = {"critical": 0, "warn": 1, "info": 2}
    _ASSESS_TTL = 900.0   # re-assess at most every 15 min (shared cache throttles token spend)

    def _start_assess(self, force=False):
        with self._lock:
            if self._assess["state"] == "running":
                return
            self._assess["state"] = "running"

        def worker():
            snap = self.monitor.snapshot()
            # force=True (manual ↻) bypasses cache for a fresh analysis; else
            # the 15-min shared cache throttles token spend.
            res = ai.assess_cached(snap, ttl=0 if force else 900.0, lang=ai.get_lang())
            with self._lock:
                if res.get("ok"):
                    self._assess = {"state": "done", "findings": res.get("findings", []), "ts": time.time()}
                else:
                    self._assess = {"state": "error", "findings": [], "ts": time.time()}

        threading.Thread(target=worker, daemon=True).start()

    def _maybe_assess(self):
        """First assessment always runs (so the panel isn't empty); after that it
        only auto-repeats when the user has turned auto on."""
        with self._lock:
            st, age = self._assess["state"], time.time() - self._assess["ts"]
            if st == "running":
                return
            if st == "none":
                pass                              # first pass: always
            elif not self._auto:
                return                            # manual mode: no auto repeat
            elif age < self._ASSESS_TTL:
                return
        self._start_assess()

    def set_auto(self, on: bool) -> dict:
        self._auto = bool(on)
        return {"auto": self._auto}

    def reassess(self) -> dict:
        """Manual re-analyze — fresh AI pass, bypassing the cache."""
        self._start_assess(force=True)
        return {"state": "running"}

    def get_lang(self) -> dict:
        return {"lang": ai.get_lang()}

    def set_lang(self, lang: str) -> dict:
        # shared with the dashboard via data/lang.txt — AI output follows it. We
        # do NOT auto re-run analysis on a language switch (token-frugal); the
        # next manual ↻ / auto pass produces alerts in the new language.
        return {"lang": ai.set_lang(lang)}

    def win_drag(self) -> dict:
        """Native OS drag (Win32 WM_NCLBUTTONDOWN/HTCAPTION) — smooth, no per-frame
        JS↔native round-trips like pywebview's easy_drag."""
        if not IS_WIN:
            return {}
        w = _WIN.get("window")
        form = getattr(w, "native", None) if w else None
        if form is None:
            return {}
        import ctypes

        def _do():
            try:
                u = ctypes.windll.user32
                u.ReleaseCapture()
                hwnd = int(form.Handle.ToInt64())
                u.SendMessageW(ctypes.c_void_p(hwnd), 0xA1, 0x0002, 0)  # WM_NCLBUTTONDOWN, HTCAPTION
            except Exception:  # noqa: BLE001
                pass

        try:
            if form.InvokeRequired:
                from System import Action
                form.Invoke(Action(_do))
            else:
                _do()
        except Exception:  # noqa: BLE001
            pass
        return {}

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

        def to_alert(f):
            return {"title": f.get("title", ""), "detail": f.get("detail", ""),
                    "pid": (f["pids"][0] if f.get("pids") else None),
                    "severity": f.get("severity", "info"),
                    "verdict": f.get("verdict"), "confidence": f.get("confidence")}

        # alerts: ALL AI findings (severity-sorted) so the panel can page through
        # them; rule fallback if AI failed (never a false "all clear"); empty +
        # assessing while the first AI pass runs.
        assessing = False
        if astate == "done" and ai_findings:
            active = ai_findings
        elif astate == "error":
            active = rule_findings
        elif astate in ("running", "none"):
            active, assessing = [], True
        else:                                   # AI done, genuinely nothing
            active = []
        alerts = [to_alert(f) for f in sorted(active, key=lambda x: self._SEV_RANK.get(x.get("severity"), 3))]

        sev_by_pid = {}
        for f in active:
            for pid in f.get("pids", []):
                sev_by_pid.setdefault(pid, f.get("severity", "info"))

        # only AGENT processes (claude/codex/termhive/node/mcp/ollama…), NOT
        # browsers/docker/system — this is an agent sentinel, Chrome is noise here.
        agents = [p for p in snap["processes"] if p["category"] != "other"]
        top = sorted(agents, key=lambda p: p["mem_mb"], reverse=True)[:4]
        procs = [{"pid": p["pid"], "label": p["label"], "category": p["category"],
                  "mem_mb": p["mem_mb"], "flag": sev_by_pid.get(p["pid"])} for p in top]
        return {"system": {"ram_used_gb": s["ram_used_gb"], "ram_total_gb": s["ram_total_gb"],
                           "ram_pct": s["ram_pct"], "cpu_pct": s["cpu_pct"]},
                "issues": len(active), "alerts": alerts, "procs": procs,
                "assessing": assessing}

    def _proc(self, pid: int) -> dict | None:
        p = self._proccache.get(pid)
        if p:
            return p
        for x in self.monitor.snapshot(include_noise=True)["processes"]:
            if x["pid"] == pid:
                return x
        return None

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
            res = ai.mini_ask(proc, messages, lang=ai.get_lang()) if proc else {"ok": False, "error": "gone"}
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
        # Unified process: open the dashboard as a sibling window (no 2nd process,
        # no AI re-run — the launcher just shows the existing window).
        if self._open_dashboard_cb:
            try:
                self._open_dashboard_cb()
            except Exception:  # noqa: BLE001
                pass
            self.hide_panel()
            return {"already_open": True}
        # Standalone fallback: don't stack duplicate dashboards — each is its own
        # process (~250-540MB). If one is already running, don't spawn another.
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
    # use the real app logo for the tray / menu-bar icon
    try:
        p = os.path.join(HERE, "ui", "icon-256.png")
        return Image.open(p).convert("RGBA").resize((64, 64), Image.LANCZOS)
    except Exception:  # noqa: BLE001 — fall back to a drawn shield
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([6, 6, 58, 58], radius=16, fill=(63, 123, 246, 255))
        d.line([(22, 33), (29, 41), (44, 23)], fill=(255, 255, 255, 255), width=6, joint="curve")
        return img


def main():
    api = MiniApi()
    x, y = _anchor()
    window = webview.create_window(
        "Agentinel Mini", url=MINI_UI, js_api=api,
        width=W, height=H, x=x, y=y,
        frameless=True, easy_drag=False, resizable=False,   # native drag via win_drag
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
