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
        self._ai_jobs: dict[str, dict] = {}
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
        if name in ("claude", "codex") and ai.detect_cli().get(name):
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

    # ---- AI advice (non-blocking, cached per scope with timestamp) ----
    def _start_job(self, scope: str, title: str, runner) -> dict:
        with self._ai_lock:
            existing = self._ai_jobs.get(scope)
            if existing and existing["state"] == "running":
                return {"state": "running"}
            self._ai_jobs[scope] = {
                "state": "running", "engine": self._engine, "title": title,
                "text": "", "error": "", "started": time.time(), "finished": None,
            }
        engine_name = self._engine

        def worker():
            res = runner(engine_name)
            with self._ai_lock:
                job = self._ai_jobs.get(scope, {})
                job["finished"] = time.time()
                job["engine"] = res.get("engine", engine_name)
                if res.get("ok"):
                    job.update(state="done", text=res.get("text", ""), error="")
                else:
                    job.update(state="error", error=res.get("error", "未知錯誤"))
                self._ai_jobs[scope] = job

        threading.Thread(target=worker, daemon=True).start()
        return {"state": "running"}

    def ai_run_system(self) -> dict:
        snap = self.monitor.snapshot()
        return self._start_job("system", "系統整體分析",
                               lambda eng: ai.analyze(snap, which=eng))

    def ai_run_process(self, pid: int) -> dict:
        pid = int(pid)
        proc = self._find_proc(pid)
        if not proc:
            return {"state": "error", "error": "程序已不存在"}
        return self._start_job(f"pid:{pid}", proc.get("label", f"PID {pid}"),
                               lambda eng: ai.analyze_process(proc, which=eng))

    def ai_job(self, scope: str) -> dict:
        """Return the cached job for a scope WITHOUT starting a new one."""
        with self._ai_lock:
            job = self._ai_jobs.get(scope)
            return dict(job) if job else {"state": "none"}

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
