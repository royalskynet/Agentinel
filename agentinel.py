"""
Agentinel — unified single-process entry point.

ONE program owns the system-tray icon and BOTH windows:
  - the resident mini panel (frameless popover that lives in the tray), and
  - the full dashboard (a normal window, opened on demand).

Behaviour (the conventional tray/menu-bar app pattern):
  - Launches into the tray with the mini panel visible.
  - "Open full dashboard" shows the dashboard window. The FIRST open creates it;
    after that, closing the dashboard only HIDES it (state preserved → instant
    reopen, no page reload, no AI re-assessment) and reopening just shows it.
  - Closing the dashboard never quits the app — the tray + mini panel stay alive.
  - Quit only from the tray menu.
  - A single Monitor instance is shared by both windows, so we scan the process
    table once, not twice (it's thread-safe). No second Python process.

  python agentinel.py
"""
from __future__ import annotations

import os
import threading

import webview
import pystray

from agent_monitor import engine
from app import Api, UI as DASH_UI, ICON, set_dashboard_window
import mini as minimod

# dashboard window state (created lazily on first open, then reused)
_DASH = {"window": None, "api": None, "visible": False}
_MINI = {"window": None, "visible": True}


def _hide_dashboard():
    w = _DASH["window"]
    if not w:
        return
    try:
        w.hide()
        _DASH["visible"] = False
        _set_dash_active(False)
    except Exception:  # noqa: BLE001
        pass


def _set_dash_active(on: bool):
    """Tell the dashboard page to pause/resume its 5s scan loop when hidden."""
    w = _DASH["window"]
    if not w:
        return
    try:
        w.evaluate_js(f"window.__agtActive && window.__agtActive({'true' if on else 'false'})")
    except Exception:  # noqa: BLE001
        pass


def open_dashboard():
    """Show the dashboard window — create it once, thereafter just reveal it."""
    w = _DASH["window"]
    if w is not None:
        try:
            w.show()
            _DASH["visible"] = True
            _set_dash_active(True)
        except Exception:  # noqa: BLE001
            pass
        return

    win = webview.create_window(
        "Agentinel", url=DASH_UI, js_api=_DASH["api"],
        width=1100, height=760, min_size=(820, 560),
        frameless=True,     # custom title bar (ui/index.html .titlebar)
        easy_drag=False,    # drag only from the title bar's drag region
    )
    _DASH["window"] = win
    _DASH["visible"] = True
    # title-bar close button → hide (state preserved, no AI re-run on reopen)
    set_dashboard_window(win, on_close=_hide_dashboard)

    def _on_closing():
        _hide_dashboard()
        return False  # cancel the real close (Alt+F4 etc.) → window survives

    try:
        win.events.closing += _on_closing
    except Exception:  # noqa: BLE001
        pass


def main():
    # one shared, thread-safe Monitor for BOTH windows (single scan, single set
    # of caches). Each Api warms it on its own background thread.
    monitor = engine.Monitor()

    _DASH["api"] = Api(monitor=monitor)
    mini_api = minimod.MiniApi(monitor=monitor, open_dashboard_cb=open_dashboard)

    x, y = minimod._anchor()
    mini_win = webview.create_window(
        "Agentinel Mini", url=minimod.MINI_UI, js_api=mini_api,
        width=minimod.W, height=minimod.H, x=x, y=y,
        frameless=True, easy_drag=False, resizable=False,   # native drag via MiniApi.win_drag
        on_top=True, hidden=False,
    )
    _MINI["window"] = mini_win
    minimod._WIN["window"] = mini_win  # so MiniApi.hide_panel()/toggle work

    def toggle_mini(icon=None, item=None):
        try:
            if _MINI["visible"]:
                mini_win.hide(); _MINI["visible"] = False; minimod._WIN["visible"] = False
            else:
                mini_win.show(); _MINI["visible"] = True; minimod._WIN["visible"] = True
        except Exception as e:  # noqa: BLE001
            print(f"[tray] toggle error: {e!r}", flush=True)

    def open_dash(icon=None, item=None):
        open_dashboard()

    def quit_app(icon=None, item=None):
        try:
            icon.stop()
        except Exception:  # noqa: BLE001
            pass
        os._exit(0)

    menu = pystray.Menu(
        pystray.MenuItem("Show / hide mini panel", toggle_mini, default=True),
        pystray.MenuItem("Open full dashboard", open_dash),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_app),
    )
    icon = pystray.Icon("Agentinel", minimod._tray_image(),
                        "Agentinel — resource sentinel", menu)

    def start_tray():
        icon.run()  # blocks in this worker thread; tray callbacks fire here

    # The mini window is never closed (frameless, only hidden), so webview keeps
    # at least one window → the process stays alive until the tray's Quit.
    webview.start(start_tray, icon=ICON, debug=os.environ.get("AGENTMON_DEBUG") == "1")


if __name__ == "__main__":
    main()
