#!/usr/bin/env python3
"""Evaluate official SenseNova-Decision-4B Q4_K_M GGUF (with F16 mmproj) on the Engawa benchmark.

Starts one persistent worker process (official llama.cpp Decision build with a harness-only
argument fix to pass the mmproj path to --worker), sends native 3-question requests, records
latency, worker peak RSS and GPU memory. No text generation is requested.
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, time, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from eval_teacher import make_payload, parse_result

DEF_BIN = "/content/SenseNova-Decision/build/cuda/bin/sensenova-decision-infer"
DEF_MODEL = "/content/SenseNova-Decision/model_gguf/model.gguf"
DEF_MMPROJ = "/content/SenseNova-Decision/model_gguf/mmproj-SenseNova-Decision-4B-F16.gguf"


def proc_mem(pid):
    try:
        d = {}
        for l in Path(f"/proc/{pid}/status").read_text().splitlines():
            if l.startswith(("VmRSS:", "VmHWM:")):
                d[l.split(":")[0]] = round(float(l.split()[1]) / 1024.0, 1)
        return d
    except Exception:
        return {}


def gpu_used_mb():
    try:
        return int(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).strip().splitlines()[0])
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/content/sensenova_data")
    ap.add_argument("--out", default="/content/sensenova_out/q4_predictions.jsonl")
    ap.add_argument("--splits", default="val,test")
    ap.add_argument("--binary", default=DEF_BIN)
    ap.add_argument("--model", default=DEF_MODEL)
    ap.add_argument("--mmproj", default=DEF_MMPROJ)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--max-ctx", default="4096")
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    recs = [json.loads(l) for l in (Path(args.data) / "dataset_manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    split_set = set(args.splits.split(","))
    todo = [r for r in recs if r["split"] in split_set]
    if args.limit: todo = todo[:args.limit]
    done = set()
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            try: done.add(json.loads(l)["id"])
            except Exception: pass
    todo = [r for r in todo if r["id"] not in done]
    print("GGUF_TODO", len(todo), "already", len(done), flush=True)
    if not todo:
        print("GGUF_NOTHING_TO_DO", flush=True); return
    env = os.environ.copy(); env["SENSENOVA_DECISION_MAX_CTX"] = args.max_ctx
    cmd = [args.binary, args.model, args.mmproj, "--worker"]
    print("LAUNCH", " ".join(cmd), "MAX_CTX", args.max_ctx, flush=True)
    t0 = time.time()
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    ready_line = p.stdout.readline()
    load_s = time.time() - t0
    print("GGUF_READY_LINE", ready_line[:500], "load_s", round(load_s, 2), "proc_mem", proc_mem(p.pid), "gpu_mb", gpu_used_mb(), flush=True)
    try:
        ready = json.loads(ready_line)
        if not ready.get("ready"):
            raise RuntimeError("worker not ready: " + ready_line[:300])
    except Exception:
        err = ""
        try: err = p.stderr.read()[-2000:]
        except Exception: pass
        print("GGUF_START_ERROR", err, flush=True); p.kill(); raise
    f = out.open("a", encoding="utf-8"); lat = []; fails = 0
    t1 = time.time()
    for i, r in enumerate(todo):
        jpeg = (Path(args.data) / r["image_rel"]).read_bytes()
        payload = make_payload(jpeg)
        ts = time.time(); res = None
        try:
            p.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n"); p.stdin.flush()
            line = p.stdout.readline()
            if not line:
                err = p.stderr.read()[-2000:]
                raise RuntimeError("worker exited: " + err)
            res = json.loads(line)
            if "answers" not in res:
                raise RuntimeError("worker error: " + str(res)[:500])
            parsed = parse_result(res); err = None
        except Exception as e:
            parsed = None; err = f"{type(e).__name__}: {str(e)[:500]}"; fails += 1
            traceback.print_exc()
        dt = time.time() - ts
        row = {"id": r["id"], "source_id": r["source_id"], "split": r["split"], "category": r["category"],
               "frame_idx": r["frame_idx"], "latency_s": round(dt, 4), "error": err, "wall_ms_remote": res.get("wall_ms") if parsed else None}
        if parsed: row.update(parsed)
        row.update({"worker_mem": proc_mem(p.pid), "gpu_used_mb": gpu_used_mb()})
        f.write(json.dumps(row, ensure_ascii=False) + "\n"); f.flush()
        if parsed: lat.append(dt)
        if (i + 1) % 5 == 0 or i == 0 or args.smoke:
            avg = sum(lat[-10:]) / max(1, len(lat[-10:]))
            print("PROGRESS", json.dumps({"i": i + 1, "n": len(todo), "id": r["id"], "speak": None if not parsed else round(parsed["speak"], 3),
                  "scene": None if not parsed else parsed["scene"], "latency_s": round(dt, 3), "avg10_s": round(avg, 3),
                  "elapsed_s": round(time.time() - t1, 1), "eta_s": round(avg * (len(todo) - i - 1), 1),
                  "proc_mem": proc_mem(p.pid), "gpu_mb": row["gpu_used_mb"], "error": err}, ensure_ascii=False), flush=True)
        if args.smoke:
            print("SMOKE_ROW", json.dumps(row, ensure_ascii=False), flush=True); break
    f.close()
    try:
        p.stdin.close(); p.terminate(); p.wait(timeout=15)
    except Exception:
        p.kill()
    summary = {"wall_s": round(time.time() - t1, 2), "load_s": round(load_s, 2), "n_lat": len(lat), "fails": fails,
               "latency_mean_s": round(sum(lat) / max(1, len(lat)), 4),
               "latency_median_s": round(sorted(lat)[len(lat)//2], 4) if lat else None,
               "proc_mem_final": proc_mem(p.pid) if p.poll() is None else None, "gpu_used_mb_final": gpu_used_mb()}
    print("GGUF_DONE", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
