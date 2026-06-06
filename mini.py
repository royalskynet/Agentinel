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

import webview
from PIL import Image, ImageDraw
import pystray

from agent_monitor import engine, actions

HERE = os.path.dirname(os.path.abspath(__file__))
MINI_UI = os.path.join(HERE, "ui", "mini.html")
APP_PY = os.path.join(HERE, "app.py")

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
        self.monitor.scan()          # prime cpu counters
        self.window = None           # set after window creation
        self.visible = True          # window starts shown

    def mini_snapshot(self) -> dict:
        snap = self.monitor.snapshot()
        s = snap["system"]
        findings = snap.get("findings", [])
        # top actionable alert (critical first, then warn)
        alert = None
        for sev in ("critical", "warn"):
            f = next((x for x in findings if x["severity"] == sev), None)
            if f:
                alert = {"title": f["title"], "detail": f["detail"],
                         "pid": (f["pids"][0] if f.get("pids") else None)}
                break
        agents = [p for p in snap["processes"] if p["category"] != "other"]
        top = sorted(agents, key=lambda p: p["mem_mb"], reverse=True)[:4]
        procs = [{"label": p["label"], "category": p["category"], "mem_mb": p["mem_mb"]}
                 for p in top]
        return {"system": {"ram_used_gb": s["ram_used_gb"], "ram_total_gb": s["ram_total_gb"],
                           "ram_pct": s["ram_pct"], "cpu_pct": s["cpu_pct"]},
                "issues": len(findings), "alert": alert, "procs": procs}

    def kill(self, pid: int) -> dict:
        return actions.kill(int(pid))

    def hide_panel(self):
        try:
            if self.window:
                self.window.hide()
                self.visible = False
        except Exception:  # noqa: BLE001
            pass

    def open_dashboard(self):
        try:
            flags = 0x00000008 if IS_WIN else 0  # DETACHED_PROCESS
            subprocess.Popen([sys.executable, APP_PY], creationflags=flags) if IS_WIN \
                else subprocess.Popen([sys.executable, APP_PY])
        except Exception:  # noqa: BLE001
            pass
        self.hide_panel()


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
    api.window = window

    def toggle(icon=None, item=None):
        try:
            if api.visible:
                window.hide(); api.visible = False
            else:
                window.show(); api.visible = True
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
