#!/usr/bin/env python3
"""Small T3/OpenCode Go streaming-event timestamp probe (NOT direct API TTFT).

Reads `opencode run --format json` stdout lines as they arrive and timestamps
first JSON event, first text event, last event and process completion for a few
actual calls. Outputs raw event timestamps and summary; clearly separate from
direct DeepSeek API TTFT / Android E2E.
"""
from __future__ import annotations
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import generate_a72 as G
import prompts_a72 as P
import a72_core as C


def probe_one(sc, method, timeout_s=120.0):
    wd = ROOT / "tmp" / "opencode_workers_a72" / "stream_probe"
    G.make_agent_config(wd)
    prompt = P.build_prompt(sc, method)
    t0 = time.perf_counter()
    cmd = [G.OPENCODE_EXE, "run", "--standalone", "-m", "opencode-go/deepseek-v4.1-flash", "--agent", G.AGENT_ID, "--format", "json"]
    proc = subprocess.Popen(cmd, cwd=str(wd), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", bufsize=1)
    events = []

    def reader():
        for line in proc.stdout:
            ts = round((time.perf_counter() - t0) * 1000, 2)
            s = line.strip()
            if not s.startswith("{"):
                continue
            try:
                ev = json.loads(s)
            except Exception:
                continue
            typ = ev.get("type"); part = ev.get("part") or {}
            txt_len = len(part.get("text") or "") if typ == "text" else 0
            events.append({"ts_ms": ts, "type": typ, "text_len": txt_len, "finish": ev.get("finish"), "sessionID": ev.get("sessionID")})

    def err_reader():
        for _ in proc.stderr:
            pass
    th = threading.Thread(target=reader, daemon=True); te = threading.Thread(target=err_reader, daemon=True)
    th.start(); te.start()
    try:
        proc.stdin.write(prompt); proc.stdin.close()
    except Exception:
        pass
    try:
        proc.wait(timeout=timeout_s)
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True; G.kill_tree(proc.pid)
    th.join(timeout=5)
    wall_ms = round((time.perf_counter() - t0) * 1000, 2)
    text_events = [e for e in events if e["type"] == "text" and e["text_len"] > 0]
    return {
        "scenario_id": sc["id"], "mode": sc["mode"], "method": method, "format": P.FORMAT_PARSE.get(method),
        "timed_out": timed_out, "wall_ms": wall_ms,
        "first_json_event_ms": events[0]["ts_ms"] if events else None,
        "first_text_event_ms": text_events[0]["ts_ms"] if text_events else None,
        "last_event_ms": events[-1]["ts_ms"] if events else None,
        "event_count": len(events), "text_events": [{"ts_ms": e["ts_ms"], "text_len": e["text_len"]} for e in text_events],
        "event_types": [e["type"] for e in events],
        "note": "Observed OpenCode CLI JSON event arrival on T3; includes CLI/agent/session overhead; NOT direct DeepSeek API TTFT or token-level streaming.",
    }


def main():
    scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_format.jsonl"))
    ids = sorted(scs)[:2]
    methods = ["FMT_pipe", "FMT_json_full"]
    rows = []
    for sid in ids:
        for m in methods:
            r = probe_one(scs[sid], m)
            rows.append(r)
            print("STREAM_PROBE", json.dumps({k: r[k] for k in ["scenario_id", "method", "wall_ms", "first_json_event_ms", "first_text_event_ms", "last_event_ms", "event_count", "timed_out"]}, ensure_ascii=False), flush=True)
    out = ROOT / "results" / "latency_stream_probe.json"
    out.write_text(json.dumps({"schema": "engawa-a72-stream-probe-v1", "note": "T3/OpenCode Go CLI event timing; NOT direct API TTFT; small n exploratory", "rows": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("STREAM_PROBE_DONE", len(rows))


if __name__ == "__main__":
    main()