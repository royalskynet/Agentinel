"""Headless smoke test — exercises the engine without opening a GUI window."""
import json
from agent_monitor import engine, ai

m = engine.Monitor()
m.scan()  # warm up cpu counters
snap = m.snapshot()

print("=== SYSTEM ===")
print(json.dumps(snap["system"], ensure_ascii=False, indent=2))

print("\n=== GROUPS ===")
for cat, g in sorted(snap["groups"].items(), key=lambda kv: -kv[1]["mem_mb"]):
    print(f"  {g['label']:<22} x{g['count']:<3} {g['mem_mb']:>9.1f} MB")

print(f"\n=== TOP AGENT PROCESSES ({len(snap['processes'])}) ===")
for p in snap["processes"][:15]:
    par = p["parent_name"] + ("" if p["parent_alive"] else " ✗GONE")
    ports = (" ports=" + ",".join(map(str, p["ports"]))) if p["ports"] else ""
    print(f"  PID {p['pid']:<7} {p['label'][:38]:<38} {p['mem_mb']:>8.1f}MB "
          f"cpu {p['cpu']:>4}% {p['age_hr']:>5}h  parent={par}{ports}")

print(f"\n=== FINDINGS ({len(snap['findings'])}) ===")
for f in snap["findings"]:
    print(f"  [{f['severity']:<8}] {f['title']}  -> {f['action']} pids={f['pids']}")
    print(f"             {f['detail']}")

print("\n=== AI CLI DETECT ===")
print(json.dumps(ai.detect_cli(), ensure_ascii=False, indent=2))
print("preferred:", ai.preferred())
print("\nOK")
