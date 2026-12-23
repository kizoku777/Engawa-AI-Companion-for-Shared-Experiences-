#!/usr/bin/env python3
"""R10 generator: actual OpenCode Go DeepSeek calls on frozen prompts only.

Uses frozen prompts from data/r10_prompts_frozen.json (hash verified against
data/r10_preregistration.json). Clean temp workspaces outside the repository,
dedicated conversation-only agent, all tools denied, fresh CLI process/session
per call, stdin prompt only. No paid direct API. No GPU.
"""
from __future__ import annotations
import argparse
import concurrent.futures
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import r10_prompts as RP

OPENCODE_EXE = r"C:\Users\junca\AppData\Roaming\npm\node_modules\@opencode\cli\bin\opencode.exe"
AGENT_ID = "engawa-dialogue-r10"
AGENT_PROMPT = (
    "あなたはEngawaの会話生成専用モデルです。入力メッセージに含まれる観測情報（現在の画面、HUD、画面変化、直近履歴、記憶、人格、ユーザー発言）だけを使い、"
    "未来の出来事を捏造せず、指定された形式のみを返します。説明・コードフェンス・メタ発言は禁止です。ツールは使用しません。"
)
MAX_TOTAL_CALLS = 300


def now_jst():
    import datetime
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def make_agent_config(workdir: Path):
    cfg = {
        "$schema": "https://opencode.ai/config.json",
        "agent": {
            AGENT_ID: {
                "description": "Engawa R10 conversation generator (isolated; frozen format only; no tools)",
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


def call_model(prompt: str, sc: dict, condition: str, attempt: int, workdir: Path, model: str,
               timeout_s: float, prompt_kind: str, expected_sha: str) -> dict:
    psha = sha256_text(prompt)
    t0 = time.perf_counter()
    cmd = [OPENCODE_EXE, "run", "--standalone", "-m", model, "--agent", AGENT_ID, "--format", "json"]
    rec = {
        "schema": "engawa-a72-r10-generation-v1",
        "experiment_id": "G19-R10-COMBINED-CONTRACT-001",
        "timestamp_jst": now_jst(),
        "scenario_id": sc["id"], "mode": sc["mode"], "genre": sc["genre"],
        "condition": condition, "prompt_kind": prompt_kind, "attempt": attempt,
        "call_id": f"{condition}:{sc['id']}:a{attempt}",
        "method_name": "frozen_A7_H_baseline" if condition == "baseline" else "combined_U_head_reminder_ndjson_st",
        "model_requested": model, "agent": AGENT_ID, "worker_dir": str(workdir),
        "worker_dir_inside_repo": False,
        "prompt_chars": len(prompt), "prompt_sha256": psha,
        "prompt_sha_expected": expected_sha, "prompt_sha_match": psha == expected_sha,
        "timeout_s": timeout_s,
    }
    if psha != expected_sha:
        raise RuntimeError(f"frozen prompt hash mismatch for {condition}:{sc['id']} attempt {attempt}")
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
        ev = RP.evaluate_output(assistant_text, sc["mode"], condition, timed_out=timed_out)
        total_tokens = tokens_sum["input"] + tokens_sum["output"] + tokens_sum["reasoning"]
        rec.update({
            "wall_ms": wall_ms, "timed_out": timed_out, "returncode": proc.returncode,
            "assistant_text": assistant_text,
            "strict_parse": bool(ev["strict_parse"]), "contract_pass": bool(ev["contract_pass"]),
            "parse_error": ev["parse_error"], "failure_category": ev["failure_category"],
            "filler_only": bool(ev["filler_only"]), "parsed_lines": ev["lines"], "line_count": ev["line_count"],
            "code_fence_present": ev["code_fence_present"],
            "tokens": {**tokens_sum, "total_accounted": total_tokens, "cost": cost},
            "session_ids": sorted(session_ids), "event_types": events, "tool_calls": tool_calls,
            "stderr_tail": (err or "")[-400:], "events_count": len(events),
        })
        rec["success"] = bool((not timed_out) and proc.returncode == 0 and rec["contract_pass"])
    except Exception as e:
        wall_ms = round((time.perf_counter() - t0) * 1000, 2)
        rec.update({"wall_ms": wall_ms, "timed_out": False, "returncode": None, "assistant_text": "",
                    "strict_parse": False, "contract_pass": False,
                    "parse_error": f"harness_error:{type(e).__name__}:{e}", "failure_category": "harness_error",
                    "filler_only": False, "parsed_lines": [], "line_count": 0,
                    "code_fence_present": False, "tokens": {}, "session_ids": [], "event_types": [],
                    "tool_calls": 0, "stderr_tail": "", "events_count": 0, "success": False})
    return rec


def append_row(path: Path, row: dict, lock: threading.Lock):
    with lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())


def load_rows(path: Path):
    rows = []
    if path.exists():
        for l in path.read_text(encoding="utf-8").splitlines():
            if l.strip():
                try:
                    rows.append(json.loads(l))
                except Exception:
                    pass
    return rows


def write_meta(path: Path, args, rows, new_rows, elapsed):
    latest = {r["call_id"]: r for r in rows if r.get("call_id")}
    rows = list(latest.values())
    by_cond = {}
    for r in rows:
        c = r.get("condition") or "?"
        b = by_cond.setdefault(c, {"calls": 0, "contract_pass": 0, "retry_calls": 0, "timeout": 0,
                                   "tokens": 0, "wall_ms": []})
        b["calls"] += 1
        b["contract_pass"] += 1 if r.get("contract_pass") else 0
        b["retry_calls"] += 1 if r.get("attempt") == 2 else 0
        b["timeout"] += 1 if r.get("timed_out") else 0
        b["tokens"] += int((r.get("tokens") or {}).get("total_accounted") or 0)
        if isinstance(r.get("wall_ms"), (int, float)):
            b["wall_ms"].append(r["wall_ms"])
    breakdown = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    for r in rows:
        t = r.get("tokens") or {}
        for k in breakdown:
            breakdown[k] += int(t.get(k) or 0)
    for c, b in by_cond.items():
        w = sorted(b.pop("wall_ms"))
        if w:
            b["wall_p50_ms"] = w[len(w) // 2]
            b["wall_p95_ms"] = w[min(len(w) - 1, int(len(w) * 0.95))]
    meta = {
        "schema": "engawa-a72-r10-generation-meta-v1",
        "experiment_id": "G19-R10-COMBINED-CONTRACT-001",
        "updated_jst": now_jst(),
        "model": args.model, "agent": AGENT_ID,
        "policy": "OpenCode Go existing subscription; no direct paid DeepSeek API; no GPU; research/eval only until training-use terms confirmed",
        "prompts_file": str(args.prompts), "holdout_file": str(args.holdout),
        "rows_total_in_file": len(rows),
        "new_rows_this_run": len(new_rows),
        "elapsed_seconds_this_run": elapsed,
        "tokens_total_this_file": sum(int((r.get("tokens") or {}).get("total_accounted") or 0) for r in rows),
        "tokens_breakdown": breakdown,
        "by_condition": by_cond,
        "workers": args.workers, "timeout_s": args.timeout,
        "isolation": "Fresh OpenCode CLI process/session per call; worker dir is under OS temp outside repository; only opencode.json dedicated agent config; tools denied; stdin frozen prompt only.",
        "wall_latency_note": "T3/OpenCode CLI wall time is harness latency, NOT direct-API TTFT/latency.",
    }
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", required=True, choices=["baseline", "combined"])
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--model", default="opencode-go/deepseek-v4.1-flash")
    ap.add_argument("--holdout", default=str(ROOT / "data" / "r10_holdout.jsonl"))
    ap.add_argument("--prompts", default=str(ROOT / "data" / "r10_prompts_frozen.json"))
    ap.add_argument("--prereg", default=str(ROOT / "data" / "r10_preregistration.json"))
    ap.add_argument("--out", default=str(ROOT / "data" / "r10_generations.jsonl"))
    ap.add_argument("--meta", default=str(ROOT / "data" / "r10_generation_meta.json"))
    ap.add_argument("--workers-dir", default=str(Path(tempfile.gettempdir()) / "engawa_r10_workers"))
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    prompts_obj = json.loads(Path(args.prompts).read_text(encoding="utf-8"))
    if hashlib.sha256(Path(args.prompts).read_bytes()).hexdigest() != prereg["hashes"]["r10_prompts_frozen.json"]:
        raise SystemExit("FROZEN PROMPTS FILE HASH MISMATCH vs preregistration")
    if hashlib.sha256(Path(args.holdout).read_bytes()).hexdigest() != prereg["holdout"]["sha256"]:
        raise SystemExit("HOLDOUT FILE HASH MISMATCH vs preregistration")
    ordered = [json.loads(l) for l in Path(args.holdout).read_text(encoding="utf-8").splitlines() if l.strip()]
    selected = ordered[args.start: args.start + args.limit if args.limit > 0 else None]
    out_path = Path(args.out); out_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path = Path(args.meta); meta_path.parent.mkdir(parents=True, exist_ok=True)

    existing = load_rows(out_path)
    done_first = {}
    done_retry = {}
    for r in existing:
        key = (r.get("condition"), r.get("scenario_id"))
        if r.get("attempt") == 1:
            done_first[key] = r
        elif r.get("attempt") == 2:
            done_retry[key] = r

    tasks = []
    for sc in selected:
        sid = sc["id"]
        if args.condition == "combined":
            a1 = done_first.get(("combined", sid))
            if args.resume and a1 is not None:
                if a1.get("contract_pass"):
                    continue
                if ("combined", sid) in done_retry:
                    continue
            tasks.append(sc)
        else:
            if args.resume and ("baseline", sid) in done_first:
                continue
            tasks.append(sc)

    existing_calls = len([r for r in existing if r.get("call_id")])
    max_new_calls = MAX_TOTAL_CALLS - existing_calls
    if args.condition == "combined":
        # worst-case new calls = 2 per task (base + at most one retry)
        if len(tasks) * 2 > max_new_calls + len([1 for sc in tasks if ("combined", sc["id"]) in done_first and not done_first[("combined", sc["id"])].get("contract_pass")]):
            pass
    if existing_calls >= MAX_TOTAL_CALLS and tasks:
        raise SystemExit(f"CALL CAP REACHED: existing={existing_calls}, cap={MAX_TOTAL_CALLS}")

    workers_dir = Path(args.workers_dir)
    run_dir = workers_dir / f"run_{int(time.time())}_{os.getpid()}"
    worker_dirs = []
    for wi in range(max(1, args.workers)):
        wd = run_dir / f"w{wi}"
        if wd.exists():
            shutil.rmtree(wd, ignore_errors=True)
        make_agent_config(wd)
        worker_dirs.append(wd)
    q: queue.Queue = queue.Queue()
    for wd in worker_dirs:
        q.put(wd)
    lock = threading.Lock()
    new_rows = []
    started = time.time()
    print(f"R10_GEN_START condition={args.condition} start={args.start} limit={args.limit} tasks={len(tasks)} workers={args.workers} timeout={args.timeout} existing_calls={existing_calls} run_dir={run_dir}", flush=True)

    def job(sc):
        wd = q.get()
        local_rows = []
        try:
            sid = sc["id"]
            ps = prompts_obj["prompts"][sid]
            hs = prompts_obj["sha256"][sid]
            if args.condition == "baseline":
                rec = call_model(ps["baseline"], sc, "baseline", 1, wd, args.model, args.timeout,
                                 "baseline", hs["baseline"])
                local_rows.append(rec)
            else:
                a1 = done_first.get(("combined", sid)) if args.resume else None
                if a1 is None:
                    a1 = call_model(ps["combined"], sc, "combined", 1, wd, args.model, args.timeout,
                                    "combined", hs["combined"])
                    append_row(out_path, a1, lock)
                    local_rows.append(a1)
                if not a1.get("contract_pass"):
                    r2 = call_model(ps["combined_retry"], sc, "combined", 2, wd, args.model, args.timeout,
                                    "combined_retry", hs["combined_retry"])
                    append_row(out_path, r2, lock)
                    local_rows.append(r2)
            return local_rows
        finally:
            q.put(wd)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(job, sc) for sc in tasks]
        completed_scenes = 0
        for fut in concurrent.futures.as_completed(futs):
            try:
                rows = fut.result()
            except Exception as e:
                rows = [{"schema": "engawa-a72-r10-generation-v1", "call_id": f"error:{time.time()}",
                         "condition": args.condition, "contract_pass": False,
                         "parse_error": f"fut_error:{type(e).__name__}:{e}", "timed_out": False,
                         "tokens": {}, "timestamp_jst": now_jst()}]
            if args.condition == "combined" and existing_calls + 2 * completed_scenes < 0:
                pass
            with lock:
                new_rows.extend(rows)
            completed_scenes += 1
            if completed_scenes <= 6 or completed_scenes % 10 == 0 or completed_scenes == len(tasks):
                last = rows[-1] if rows else {}
                tok = last.get("tokens") or {}
                print(f"R10_GEN_PROGRESS {completed_scenes}/{len(tasks)} sc={last.get('scenario_id')} cond={last.get('condition')} attempt={last.get('attempt')} pass={last.get('contract_pass')} lines={last.get('line_count')} wall_ms={last.get('wall_ms')} tok={tok.get('total_accounted')} timeout={last.get('timed_out')} err={last.get('parse_error')}", flush=True)
    elapsed = round(time.time() - started, 2)
    all_rows = load_rows(out_path)
    meta = write_meta(meta_path, args, all_rows, new_rows, elapsed)
    print("R10_GEN_DONE", json.dumps({"rows_in_file": meta["rows_total_in_file"], "new_rows": len(new_rows),
                                      "elapsed_s": elapsed, "tokens_total": meta["tokens_total_this_file"],
                                      "by_condition": meta["by_condition"]}, ensure_ascii=False), flush=True)
    if meta["rows_total_in_file"] > MAX_TOTAL_CALLS:
        raise SystemExit(f"CALL CAP EXCEEDED: {meta['rows_total_in_file']} > {MAX_TOTAL_CALLS}")


if __name__ == "__main__":
    main()
