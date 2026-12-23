#!/usr/bin/env python3
"""Stage A7.2 DeepSeek generation harness via isolated OpenCode Go sessions.

Same isolation as Stage A7 (clean temp workspace, conversation-only agent with
tools denied, fresh session per call, observation-only scenario input), extended
for A7.2 prompt/format/user-priority/single/banter experiments.
No paid direct DeepSeek API. Outputs research/eval only (training-use terms held).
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
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import prompts_a72 as P

OPENCODE_EXE = r"C:\Users\junca\AppData\Roaming\npm\node_modules\@opencode\cli\bin\opencode.exe"
AGENT_ID = "engawa-dialogue-a72"
AGENT_PROMPT = (
    "あなたはEngawaの会話生成専用モデルです。入力メッセージに含まれる観測情報（現在の画面、HUD、画面変化、直近履歴、記憶、人格、ユーザー発言）だけを使い、"
    "未来の出来事を捏造せず、指定された形式のみを返します。説明・コードフェンス・メタ発言は禁止です。ツールは使用しません。"
)


def now_iso():
    import datetime
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def make_agent_config(workdir: Path):
    cfg = {
        "$schema": "https://opencode.ai/config.json",
        "agent": {
            AGENT_ID: {
                "description": "Engawa A7.2 conversation generator (isolated; exact output format; no tools)",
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


def run_one(sc, method, workdir: Path, model: str, timeout_s: float, experiment: str) -> dict:
    prompt = P.build_prompt(sc, method)
    prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    fmt = P.FORMAT_PARSE.get(method, "json_full")
    t0 = time.perf_counter()
    cmd = [OPENCODE_EXE, "run", "--standalone", "-m", model, "--agent", AGENT_ID, "--format", "json"]
    rec = {
        "schema": "engawa-a72-deepseek-generation-v1", "experiment": experiment,
        "timestamp_jst": now_iso(), "scenario_id": sc["id"], "method": method,
        "method_name": P.METHOD_NAMES.get(method, method), "format": fmt,
        "mode": sc["mode"], "genre": sc["genre"], "model_requested": model, "agent": AGENT_ID,
        "worker_dir": str(workdir), "prompt_chars": len(prompt), "prompt_sha256": prompt_hash, "timeout_s": timeout_s,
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
        events = []; texts = []
        tokens_sum = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
        cost = 0.0; session_ids = set(); tool_calls = 0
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
        parsed = P.parse_output(assistant_text, sc["mode"], fmt)
        total_tokens = tokens_sum["input"] + tokens_sum["output"] + tokens_sum["reasoning"]
        rec.update({
            "wall_ms": wall_ms, "timed_out": timed_out, "returncode": proc.returncode,
            "assistant_text": assistant_text, "strict_parse": bool(parsed.get("strict_parse")) and not timed_out,
            "parse_error": parsed.get("error"), "parsed_lines": parsed.get("lines", []),
            "line_count": len(parsed.get("lines", [])),
            "tokens": {**tokens_sum, "total_accounted": total_tokens, "cost": cost},
            "session_ids": sorted(session_ids), "event_types": events, "tool_calls": tool_calls,
            "stderr_tail": (err or "")[-400:], "events_count": len(events),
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
    ap.add_argument("--experiment", default="a72")
    ap.add_argument("--scenarios", required=True)
    ap.add_argument("--methods", required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--model", default="opencode-go/deepseek-v4.1-flash")
    ap.add_argument("--out", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--retry-errors", action="store_true")
    ap.add_argument("--workers-dir", default=str(ROOT / "tmp" / "opencode_workers_a72"))
    args = ap.parse_args()
    sc_lines = [l for l in Path(args.scenarios).read_text(encoding="utf-8").splitlines() if l.strip()]
    scenarios = [json.loads(l) for l in sc_lines]
    scenarios = scenarios[args.start: args.start + args.limit if args.limit > 0 else None]
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    for m in methods:
        if m not in P.METHODS:
            raise SystemExit(f"unknown method {m} (valid: {P.METHODS})")
    out_path = Path(args.out); out_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path = Path(args.meta); meta_path.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if out_path.exists() and args.resume:
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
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
    print(f"A72_GEN_START experiment={args.experiment} tasks={len(tasks)} scenarios={len(scenarios)} methods={methods} workers={args.workers} timeout={args.timeout}", flush=True)

    def job(sc, method):
        wd = q.get()
        try:
            return run_one(sc, method, wd, args.model, args.timeout, args.experiment)
        finally:
            q.put(wd)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(job, sc, m) for sc, m in tasks]
        for fut in concurrent.futures.as_completed(futs):
            try:
                rec = fut.result()
            except Exception as e:
                rec = {"schema": "engawa-a72-deepseek-generation-v1", "experiment": args.experiment,
                       "success": False, "parse_error": f"fut_error:{type(e).__name__}:{e}", "timestamp_jst": now_iso()}
            with write_lock:
                with open(out_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())
                new_rows.append(rec); completed += 1
                if completed <= 6 or completed % 10 == 0 or completed == len(tasks):
                    tok = rec.get("tokens") or {}
                    print(f"A72_GEN_PROGRESS {completed}/{len(tasks)} sc={rec.get('scenario_id')} method={rec.get('method')} mode={rec.get('mode')} strict={rec.get('strict_parse')} lines={rec.get('line_count')} wall_ms={rec.get('wall_ms')} tok={tok.get('total_accounted')} timeout={rec.get('timed_out')} err={rec.get('parse_error')}", flush=True)
    elapsed = round(time.time() - started, 2)
    rows = []
    if out_path.exists():
        latest = {}
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                    latest[(r.get("scenario_id"), r.get("method"))] = r
                except Exception:
                    pass
        rows = list(latest.values())
    by_method = {}
    for r in rows:
        m = r.get("method") or "?"
        b = by_method.setdefault(m, {"n": 0, "strict": 0, "timeout": 0, "lines": 0, "tokens": 0, "wall_ms": []})
        b["n"] += 1; b["strict"] += 1 if r.get("strict_parse") else 0; b["timeout"] += 1 if r.get("timed_out") else 0
        b["lines"] += int(r.get("line_count") or 0); b["tokens"] += int((r.get("tokens") or {}).get("total_accounted") or 0)
        if isinstance(r.get("wall_ms"), (int, float)):
            b["wall_ms"].append(r["wall_ms"])
    tokens_total = sum(v["tokens"] for v in by_method.values())
    breakdown = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    for r in rows:
        t = r.get("tokens") or {}
        for k in breakdown:
            breakdown[k] += int(t.get(k) or 0)
    meta = {
        "schema": "engawa-a72-deepseek-run-meta-v1", "experiment": args.experiment, "updated_jst": now_iso(),
        "model": args.model, "agent": AGENT_ID,
        "policy": "OpenCode Go existing subscription; no direct paid DeepSeek API; outputs research/eval only until training-use terms confirmed",
        "scenarios_file": args.scenarios, "scenarios_total": len(scenarios), "methods": methods,
        "rows_total_in_file_unique": len(rows), "new_rows_this_run": len(new_rows),
        "started_epoch": started, "elapsed_seconds_this_run": elapsed,
        "tokens_total_this_file": tokens_total, "tokens_breakdown": breakdown,
        "by_method": by_method, "workers": args.workers, "timeout_s": args.timeout,
        "note": "Fresh isolated sessions in clean temp workspace with tools denied; input only A7/A7.2 scenario observation. Usage from OpenCode step_finish events. T3/OpenCode wall is not direct API latency.",
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A72_GEN_DONE", json.dumps({"rows": len(rows), "new": len(new_rows), "elapsed_s": elapsed, "tokens_total": tokens_total,
                                       "by_method": {k: {"n": v["n"], "strict": v["strict"], "timeout": v["timeout"], "lines": v["lines"], "tokens": v["tokens"]} for k, v in by_method.items()}}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
