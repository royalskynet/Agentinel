"""
Agent Monitor — desktop entry point.

A native window (pywebview: WebView2 on Windows, WKWebView on macOS) hosting an
HTML dashboard. The JavaScript front-end talks to Python through `window.pywebview.api`.

Read-only by default. Kill / Suspend are exposed but only fire on an explicit
button click that the UI confirms first.

Run:  python app.py
"""
from __future__ import annotations

import os
import sys
import threading
import time

import webview

from agent_monitor import engine, actions, ai, disk, plan

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, "ui", "index.html")


class Api:
    def __init__(self):
        self.monitor = engine.Monitor()
        # The first psutil enumeration of a busy machine takes several seconds.
        # Do it on a background thread so the WINDOW APPEARS INSTANTLY instead of
        # hanging on a blank screen. The UI shows a "warming up" state until done.
        self._ready = False

        def _warmup():
            self.monitor.scan()  # builds caches + primes cpu_percent counters
            self._ready = True

        threading.Thread(target=_warmup, daemon=True).start()

        # AI runs on background daemon threads so it can NEVER block the UI or
        # window teardown. Results are cached per "scope" ("system" or "pid:N")
        # WITH a timestamp, so the UI can show the last analysis and let the user
        # decide whether to re-run — we don't re-analyze on every click.
        self._ai_lock = threading.Lock()
        # conversational AI per scope ("system" or "pid:N") — keeps a transcript
        self._chats: dict[str, dict] = {}
        # AI findings assessment (separate, slower cadence than table refresh)
        self._assess = {"state": "none"}
        # which CLI to use for analysis; user can switch (e.g. claude <-> codex)
        self._engine = ai.preferred()

        # disk scan is cached + run on a background thread (sizing can be slow
        # on machines with huge Downloads/Docker folders)
        self._disk_lock = threading.Lock()
        self._disk = {"state": "none", "data": None, "ts": None}
        self._deep = {"state": "none", "data": None}
        self._deep_prog = {"dirs": 0}

        # action-plan engine (Phase 2)
        self._plan_lock = threading.Lock()
        self._plan = {"state": "none"}
        self._plan_exec = {"state": "none"}

    # ---- read-only ----
    def snapshot(self, include_noise: bool = False) -> dict:
        if not self._ready:
            return {"ok": True, "warming": True}
        try:
            return {"ok": True, "data": self.monitor.snapshot(include_noise=include_noise)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def cli_status(self) -> dict:
        return {"available": ai.detect_cli(), "current": self._engine}

    def set_engine(self, name: str) -> dict:
        if name in ai.ENGINES and ai.detect_cli().get(name):
            self._engine = name
        return {"current": self._engine}

    # ---- actions (explicit user clicks only) ----
    def describe(self, pid: int) -> dict:
        return actions.describe(int(pid))

    def kill(self, pid: int, tree: bool = False) -> dict:
        return actions.kill(int(pid), tree=bool(tree))

    def suspend(self, pid: int) -> dict:
        return actions.suspend(int(pid))

    def resume(self, pid: int) -> dict:
        return actions.resume(int(pid))

    # ---- conversational AI (per scope: "system" or "pid:N") ----
    def chat_history(self, scope: str) -> dict:
        """Return the transcript + state for a scope WITHOUT sending anything."""
        with self._ai_lock:
            c = self._chats.get(scope)
            if not c:
                return {"messages": [], "state": "idle", "label": "", "engine": None}
            return {"messages": list(c["messages"]), "state": c["state"],
                    "label": c.get("label", ""), "engine": c.get("engine")}

    def chat_send(self, scope: str, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            return {"state": "idle"}
        with self._ai_lock:
            c = self._chats.get(scope)
            if c is None:
                c = {"messages": [], "proc": None, "state": "idle", "label": scope}
                self._chats[scope] = c
            if c["state"] == "running":
                return {"state": "running"}
            # capture the context once, on the first message of the scope
            if scope.startswith("pid:") and c["proc"] is None:
                try:
                    c["proc"] = self._find_proc(int(scope.split(":")[1]))
                except (ValueError, IndexError):
                    c["proc"] = None
                if c.get("proc"):
                    c["label"] = c["proc"].get("label", scope)
            elif scope.startswith("tree:") and c["proc"] is None:
                try:
                    root_pid = int(scope.split(":")[1])
                    c["proc"] = next((t for t in self.monitor.agent_trees()
                                      if t["pid"] == root_pid), None)
                except (ValueError, IndexError):
                    c["proc"] = None
                if c.get("proc"):
                    c["label"] = c["proc"].get("label", scope)
            c["messages"].append({"role": "user", "content": text})
            c["state"] = "running"
            messages = list(c["messages"])
            proc = c.get("proc")
        engine_name = self._engine

        def worker():
            if scope.startswith("pid:"):
                ctx = ai.build_process_context(proc) if proc else "(此程序的資訊已不可用,可能已關閉)"
            elif scope.startswith("tree:"):
                ctx = ai.build_tree_context(proc) if proc else "(此程序樹已不可用,可能已關閉)"
            else:
                ctx = ai.build_system_context(self.monitor.snapshot())
            res = ai.chat(ctx, messages, which=engine_name)
            reply = res.get("text", "") if res.get("ok") else ("✗ " + res.get("error", "分析失敗"))
            with self._ai_lock:
                cc = self._chats.get(scope)
                if cc is not None:
                    cc["messages"].append({"role": "assistant", "content": reply})
                    cc["state"] = "done"
                    cc["engine"] = res.get("engine", engine_name)
                    cc["finished"] = time.time()

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "running"}

    def chat_reset(self, scope: str) -> dict:
        with self._ai_lock:
            self._chats.pop(scope, None)
        return {"ok": True}

    # ---- AI findings assessment (manual / interval — NOT every refresh) ----
    def assess_run(self) -> dict:
        with self._ai_lock:
            if self._assess.get("state") == "running":
                return {"state": "running"}
            self._assess = {"state": "running"}
        engine_name = self._engine

        def worker():
            snap = self.monitor.snapshot()
            res = ai.assess_cached(snap, which=engine_name)   # shared with the mini panel
            with self._ai_lock:
                if res.get("ok"):
                    self._assess = {"state": "done", "findings": res.get("findings", []),
                                    "engine": res.get("engine"), "ts": time.time()}
                else:
                    self._assess = {"state": "error", "error": res.get("error", "失敗"),
                                    "ts": time.time()}

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "running"}

    def assess_get(self) -> dict:
        with self._ai_lock:
            return dict(self._assess)

    def process_tree(self) -> dict:
        """Agent processes with their spawned descendant subtrees (incl. shells)."""
        try:
            return {"ok": True, "trees": self.monitor.agent_trees()}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    # ---- disk / storage ----
    def disk_drives(self) -> dict:
        """Instant per-drive usage (no hotspot sizing)."""
        return {"drives": disk.list_drives()}

    def disk_scan(self) -> dict:
        """Kick off a background hotspot scan (sizes caches/models/docker/etc)."""
        with self._disk_lock:
            if self._disk["state"] == "scanning":
                return {"state": "scanning"}
            self._disk["state"] = "scanning"

        def worker():
            try:
                data = disk.scan(record_history=True)
                with self._disk_lock:
                    self._disk = {"state": "done", "data": data, "ts": data["ts"]}
            except Exception as e:  # noqa: BLE001
                with self._disk_lock:
                    self._disk = {"state": "error", "data": None, "ts": None, "error": str(e)}

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "scanning"}

    def disk_result(self) -> dict:
        with self._disk_lock:
            return dict(self._disk)

    def disk_deep_scan(self, root: str) -> dict:
        """Full walk of `root` (e.g. 'C:\\\\') to find the biggest folders anywhere
        — adapts to any machine, not just the predefined hotspot list."""
        with self._disk_lock:
            if self._deep["state"] == "scanning":
                return {"state": "scanning"}
            self._deep = {"state": "scanning", "data": None}
            self._deep_prog = {"dirs": 0}
        prog = self._deep_prog

        def worker():
            try:
                data = disk.deep_scan(root, progress=prog)
                with self._disk_lock:
                    self._deep = {"state": "done", "data": data}
            except Exception as e:  # noqa: BLE001
                with self._disk_lock:
                    self._deep = {"state": "error", "data": None, "error": str(e)}

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "scanning"}

    def disk_deep_result(self) -> dict:
        with self._disk_lock:
            r = dict(self._deep)
        if r.get("state") == "scanning":
            r["progress"] = self._deep_prog.get("dirs", 0)
        return r

    # ---- action plan (Phase 2) ----
    def plan_build(self) -> dict:
        with self._plan_lock:
            if self._plan.get("state") == "building":
                return {"state": "building"}
            self._plan = {"state": "building"}
        engine_name = self._engine

        def worker():
            try:
                ram = self.monitor.snapshot()
                dsk = disk.scan(record_history=False)
                cands = plan.build_candidates(ram, dsk)
                context = {"system": ram.get("system", {}), "drives": dsk.get("drives", [])}
                review = ai.plan_review(cands, context, which=engine_name)
                summary = ""
                if review.get("ok"):
                    summary = review.get("summary", "")
                    by_id = {it.get("id"): it for it in review.get("items", [])}
                    for c in cands:
                        it = by_id.get(c["id"])
                        if it:
                            if isinstance(it.get("recommend"), bool):
                                c["recommend"] = it["recommend"]
                            if it.get("risk") in ("safe", "low", "medium", "high"):
                                c["risk"] = it["risk"]
                            if it.get("note"):
                                c["ai_note"] = it["note"]
                with self._plan_lock:
                    self._plan = {"state": "done", "candidates": cands,
                                  "summary": summary, "ai_ok": review.get("ok", False),
                                  "engine": engine_name}
            except Exception as e:  # noqa: BLE001
                with self._plan_lock:
                    self._plan = {"state": "error", "error": str(e)}

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "building"}

    def plan_status(self) -> dict:
        with self._plan_lock:
            return dict(self._plan)

    def plan_execute(self, ids: list) -> dict:
        ids = set(ids or [])
        with self._plan_lock:
            cands = self._plan.get("candidates", []) if self._plan.get("state") == "done" else []
            selected = [c for c in cands if c["id"] in ids]
            if not selected:
                return {"state": "error", "error": "沒有選取的動作"}
            self._plan_exec = {"state": "running", "total": len(selected),
                               "done": 0, "results": []}

        def worker():
            c_before = plan.free_gb("C:\\")
            results = []
            for i, c in enumerate(selected):
                r = plan.execute_action(c)
                results.append({"id": c["id"], "label": c["label"],
                                "ok": r.get("ok"), "message": r.get("message", "")})
                with self._plan_lock:
                    self._plan_exec = {"state": "running", "total": len(selected),
                                       "done": i + 1, "results": list(results)}
            c_after = plan.free_gb("C:\\")
            with self._plan_lock:
                self._plan_exec = {"state": "done", "total": len(selected),
                                   "done": len(selected), "results": results,
                                   "freed_gb": round(c_after - c_before, 2)}

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "running"}

    def plan_exec_status(self) -> dict:
        with self._plan_lock:
            return dict(self._plan_exec)

    def _find_proc(self, pid: int) -> dict | None:
        data = self.monitor.snapshot(include_noise=True)
        for p in data["processes"]:
            if p["pid"] == pid:
                return p
        return None


def main():
    api = Api()
    window = webview.create_window(
        "Agentinel — 本機 AI agent 資源哨兵",
        url=UI,
        js_api=api,
        width=1100,
        height=760,
        min_size=(820, 560),
    )
    # debug=True opens devtools; allow opt-in via env for troubleshooting
    webview.start(debug=os.environ.get("AGENTMON_DEBUG") == "1")


if __name__ == "__main__":
    main()
