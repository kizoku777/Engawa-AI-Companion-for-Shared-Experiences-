#!/usr/bin/env python3
"""Stage A7 DeepSeek conversation generator via isolated OpenCode Go sessions.

- Uses model opencode-go/deepseek-v4.1-flash (existing T3/OpenCode Go subscription; no direct paid API).
- Each call runs in a clean temp workspace with a dedicated conversation-only agent,
  tools denied, no repository/dev context, fresh session (no chat history carryover).
- Input is only the Stage A7 scenario prompt (observed screen/history/persona/memory).
- Records full raw output, strict parse, available token usage (step_finish), wall time.
- No output is treated as training data until OpenCode Go terms are confirmed.
"""
from __future__ import annotations
import argparse
import concurrent.futures
import hashlib
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import prompts_a7 as P

OPENCODE_EXE = r"C:\Users\junca\AppData\Roaming\npm\node_modules\@opencode\cli\bin\opencode.exe"
AGENT_ID = "engawa-dialogue"
AGENT_PROMPT = (
    "あなたはEngawaの会話生成専用モデルです。入力メッセージに含まれる観測情報（現在の画面、HUD、画面変化、直近履歴、記憶、人格）だけを使い、"
    "未来の出来事を捏造せず、指定されたJSON形式のみを返します。説明・コードフェンス・メタ発言は禁止です。ツールは使用しません。"
)


def now_iso():
    import datetime
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def make_agent_config(workdir: Path):
    cfg = {
        "$schema": "https://opencode.ai/config.json",
        "agent": {
            AGENT_ID: {
                "description": "Engawa conversation generator (isolated; JSON only; no tools)",
                "mode": "primary",
                "model": "opencode-go/deepseek-v4.1-flash",
                "prompt": AGENT_PROMPT,
                "steps": 1,
                "tools": {"read": False, "write": False, "edit": False, "bash": False, "glob": False, "grep": False,
                          "list": False, "webfetch": False, "websearch": False, "task": False, "question": False},
            }
        },
    }
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "opencode.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def kill_tree(pid: int):
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True, timeout=15)
    except Exception:
        pass


def run_one(sc: dict, method: str, workdir: Path, model: str, timeout_s: float) -> dict:
    prompt = P.build_prompt(sc, method)
    prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    t0 = time.perf_counter()
    cmd = [OPENCODE_EXE, "run", "--standalone", "-m", model, "--agent", AGENT_ID, "--format", "json"]
    rec = {
        "schema": "engawa-a7-deepseek-generation-v1",
        "timestamp_jst": now_iso(),
        "scenario_id": sc["id"], "method": method, "method_name": P.METHOD_NAMES[method],
        "mode": sc["mode"], "genre": sc["genre"],
        "model_requested": model, "agent": AGENT_ID, "worker_dir": str(workdir),
        "prompt_chars": len(prompt), "prompt_sha256": prompt_hash,
        "timeout_s": timeout_s,
    }
    proc = None
    try:
        proc = subprocess.Popen(cmd, cwd=str(workdir), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        try:
            out, err = proc.communicate(input=prompt, timeout=timeout_s)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tree(proc.pid)
            try:
                out, err = proc.communicate(timeout=15)
            except Exception:
                out, err = "", ""
        wall_ms = round((time.perf_counter() - t0) * 1000, 2)
        events = []
        texts = []
        tokens_sum = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
        cost = 0.0
        session_ids = set()
        tool_calls = 0
        for line in (out or "").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            events.append(ev.get("type"))
            part = ev.get("part") or {}
            if ev.get("sessionID"):
                session_ids.add(str(ev.get("sessionID")))
            if ev.get("type") == "text":
                t = part.get("text")
                if isinstance(t, str) and t:
                    texts.append(t)
            elif ev.get("type") == "tool_use":
                tool_calls += 1
            elif ev.get("type") == "step_finish":
                tk = part.get("tokens") or {}
                tokens_sum["input"] += int(tk.get("input") or 0)
                tokens_sum["output"] += int(tk.get("output") or 0)
                tokens_sum["reasoning"] += int(tk.get("reasoning") or 0)
                cache = tk.get("cache") or {}
                tokens_sum["cache_read"] += int(cache.get("read") or 0)
                tokens_sum["cache_write"] += int(cache.get("write") or 0)
                try:
                    cost += float(part.get("cost") or 0)
                except Exception:
                    pass
        assistant_text = "\n".join(texts).strip()
        parsed = P.parse_output(assistant_text, sc["mode"])
        total_tokens = tokens_sum["input"] + tokens_sum["output"] + tokens_sum["reasoning"]
        rec.update({
            "wall_ms": wall_ms,
            "timed_out": timed_out,
            "returncode": proc.returncode,
            "assistant_text": assistant_text,
            "strict_parse": parsed.get("strict_parse"),
            "parse_error": parsed.get("error"),
            "code_fence_present": parsed.get("code_fence_present"),
            "meta_or_extra_keys": parsed.get("meta_or_extra_keys"),
            "parsed_lines": parsed.get("lines", []),
            "line_count": parsed.get("line_count", 0),
            "tokens": {**tokens_sum, "total_accounted": total_tokens, "cost": cost},
            "session_ids": sorted(session_ids),
            "event_types": events,
            "tool_calls": tool_calls,
            "stderr_tail": (err or "")[-400:],
            "events_count": len(events),
        })
        rec["success"] = bool((not timed_out) and proc.returncode == 0 and rec["strict_parse"])
    except Exception as e:
        wall_ms = round((time.perf_counter() - t0) * 1000, 2)
        rec.update({"wall_ms": wall_ms, "timed_out": False, "returncode": None, "assistant_text": "",
                    "strict_parse": False, "parse_error": f"harness_error:{type(e).__name__}:{e}",
                    "parsed_lines": [], "line_count": 0, "tokens": {}, "session_ids": [], "event_types": [],
                    "tool_calls": 0, "stderr_tail": "", "events_count": 0, "success": False})
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--methods", default="A,B,C,D,E,F,G,H")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=float, default=90.0)
    ap.add_argument("--model", default="opencode-go/deepseek-v4.1-flash")
    ap.add_argument("--out", default=str(ROOT / "data" / "deepseek_raw.jsonl"))
    ap.add_argument("--meta", default=str(ROOT / "data" / "deepseek_run_meta.json"))
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--retry-errors", action="store_true")
    ap.add_argument("--workers-dir", default=str(ROOT / "tmp" / "opencode_workers"))
    args = ap.parse_args()
    scenarios = [json.loads(l) for l in open(args.scenarios, encoding="utf-8") if l.strip()]
    scenarios = scenarios[args.start: args.start + args.limit if args.limit > 0 else None]
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    for m in methods:
        if m not in P.METHODS:
            raise SystemExit(f"unknown method {m}")
    out_path = Path(args.out); out_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path = Path(args.meta); meta_path.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if out_path.exists() and args.resume:
        for l in open(out_path, encoding="utf-8"):
            if not l.strip():
                continue
            try:
                r = json.loads(l)
                existing[(r.get("scenario_id"), r.get("method"))] = r
            except Exception:
                pass
    tasks = []
    for sc in scenarios:
        for m in methods:
            key = (sc["id"], m)
            if args.resume and key in existing:
                r = existing[key]
                if not args.retry_errors:
                    continue
                if r.get("success") and not r.get("timed_out"):
                    continue
            tasks.append((sc, m))
    workers_dir = Path(args.workers_dir); workers_dir.mkdir(parents=True, exist_ok=True)
    worker_dirs = []
    for wi in range(max(1, args.workers)):
        wd = workers_dir / f"w{wi}_{os.getpid()}"
        make_agent_config(wd)
        worker_dirs.append(wd)
    q: queue.Queue = queue.Queue()
    for wd in worker_dirs:
        q.put(wd)
    write_lock = threading.Lock()
    completed = 0
    new_rows = []
    started = time.time()
    print(f"A7_DEEPSEEK_START tasks={len(tasks)} scenarios={len(scenarios)} methods={methods} workers={args.workers} timeout={args.timeout}", flush=True)

    def job(sc, method):
        wd = q.get()
        try:
            return run_one(sc, method, wd, args.model, args.timeout)
        finally:
            q.put(wd)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(job, sc, m) for sc, m in tasks]
        for fut in concurrent.futures.as_completed(futs):
            try:
                rec = fut.result()
            except Exception as e:
                rec = {"schema": "engawa-a7-deepseek-generation-v1", "success": False, "parse_error": f"fut_error:{type(e).__name__}:{e}", "timestamp_jst": now_iso()}
            with write_lock:
                with open(out_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())
                new_rows.append(rec)
                completed += 1
                if completed <= 8 or completed % 10 == 0 or completed == len(tasks):
                    tok = rec.get("tokens") or {}
                    print(f"A7_DEEPSEEK_PROGRESS {completed}/{len(tasks)} sc={rec.get('scenario_id')} method={rec.get('method')} mode={rec.get('mode')} strict={rec.get('strict_parse')} lines={rec.get('line_count')} wall_ms={rec.get('wall_ms')} tok={tok.get('total_accounted')} timeout={rec.get('timed_out')} err={rec.get('parse_error')}", flush=True)
    elapsed = round(time.time() - started, 2)
    # reload all rows for meta
    rows = []
    if out_path.exists():
        for l in open(out_path, encoding="utf-8"):
            if l.strip():
                try: rows.append(json.loads(l))
                except Exception: pass
    by_method = {}
    for r in rows:
        m = r.get("method") or "?"
        b = by_method.setdefault(m, {"n": 0, "strict_parse": 0, "timed_out": 0, "lines_total": 0, "tokens": 0, "wall_ms": []})
        b["n"] += 1
        b["strict_parse"] += 1 if r.get("strict_parse") else 0
        b["timed_out"] += 1 if r.get("timed_out") else 0
        b["lines_total"] += int(r.get("line_count") or 0)
        b["tokens"] += int(((r.get("tokens") or {}).get("total_accounted") or 0))
        if isinstance(r.get("wall_ms"), (int, float)):
            b["wall_ms"].append(r["wall_ms"])
    tokens_total = sum(int(((r.get("tokens") or {}).get("total_accounted") or 0)) for r in rows)
    breakdown = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    for r in rows:
        t = r.get("tokens") or {}
        for k in breakdown:
            breakdown[k] += int(t.get(k) or 0)
    meta = {
        "schema": "engawa-a7-deepseek-run-meta-v1",
        "updated_jst": now_iso(),
        "model": args.model, "agent": AGENT_ID, "policy": "OpenCode Go existing subscription; no direct paid DeepSeek API; outputs research-only until training-use terms confirmed",
        "scenarios_file": args.scenarios, "scenarios_total": len(scenarios), "methods": methods,
        "rows_total_in_file": len(rows), "new_rows_this_run": len(new_rows),
        "started_epoch": started, "elapsed_seconds_this_run": elapsed,
        "tokens_total_this_file": tokens_total, "tokens_breakdown": breakdown,
        "by_method": by_method,
        "workers": args.workers, "timeout_s": args.timeout,
        "note": "Each call uses an isolated fresh OpenCode session in a clean temp workspace with tools denied; input is only the A7 scenario prompt. Token counts are from OpenCode step_finish events (available usage).",
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A7_DEEPSEEK_DONE", json.dumps({"rows": len(rows), "new": len(new_rows), "elapsed_s": elapsed, "tokens_total": tokens_total, "by_method": {k: {"n": v["n"], "strict": v["strict_parse"], "timeout": v["timed_out"], "lines": v["lines_total"]} for k, v in by_method.items()}}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
