#!/usr/bin/env python3
"""Autonomous GPU experiment worker for A4 latency/E2 benchmark.

Designed to run from T3 automation (every ~5 minutes) reading the scout-owned
GPU_ACQUISITION.json. It never stops or uses sessions it does not own.

Lifecycle:
  1) If GPU_ACQUISITION.status == AVAILABLE (owned scout session), claim it,
     budget-check, upload scripts/plan, launch remote driver asynchronously on
     the owned Colab session, write A4_LATENCY_RUN_STATUS.json state=RUNNING.
  2) While state=RUNNING, probe remote DONE.json; download artifacts; verify
     summary/results; stop the owned session; verify; record CU delta; state=DONE.
  3) On hard timeout, download partial artifacts, stop owned session, state=TIMEOUT.
Idle invocations do no Colab calls when state is IDLE and no AVAILABLE session.
"""
from __future__ import annotations
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # research/multi-character-dialogue/stage_a4
RESEARCH_ROOT = ROOT.parent
SCRIPTS = ROOT / "scripts"
DATA = ROOT / "data"
ACQ_PATH = ROOT / "GPU_ACQUISITION.json"
STATUS_PATH = ROOT / "A4_LATENCY_RUN_STATUS.json"
LEDGER_PATH = RESEARCH_ROOT / "GPU_RESOURCE_LEDGER.json"
LOCK_PATH = ROOT / ".gpu_worker.lock"
COLAB = "/home/sou/.local/bin/colab"
MAX_RUNTIME_SEC = 3300.0  # 55 minutes hard cap for a worker-run experiment
REMOTE_SCRIPTS = "/content/a4_latency_scripts"
TEMP_DIR = Path(tempfile.gettempdir()) / "engawa_a4_worker"
TEMP_DIR.mkdir(parents=True, exist_ok=True)
# Stage A7.1 Priority 0: durable experiment registry / duplicate-execution guard.
A71_SCRIPTS = RESEARCH_ROOT / "stage_a7_1" / "scripts"
if str(A71_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(A71_SCRIPTS))
try:
    import experiment_registry as ER
    import gpu_execution_guard as GEG
    _GUARD_IMPORT_ERROR = None
except Exception as _e:
    ER = None; GEG = None; _GUARD_IMPORT_ERROR = f"{type(_e).__name__}:{_e}"
REGISTRY_PATH = RESEARCH_ROOT / "stage_a7_1" / "EXPERIMENT_REGISTRY.json"


def guard_claim_plan(plan: dict, gpu: str):
    if ER is None or GEG is None:
        return None, ("REGISTRY_UNAVAILABLE", str(_GUARD_IMPORT_ERROR))
    try:
        reg = ER.ExperimentRegistry(REGISTRY_PATH)
        spec = GEG.spec_from_plan(plan, gpu=gpu, repo_dir=RESEARCH_ROOT)
        rec = reg.claim(spec, owner=f"gpu_worker:{os.getpid()}", lease_seconds=MAX_RUNTIME_SEC + 900)
        return rec, None
    except ER.ExperimentAlreadyCompleted as e:
        return None, ("COMPLETED_DUPLICATE_BLOCKED", str(e))
    except ER.ExperimentClaimConflict as e:
        return None, ("CLAIM_CONFLICT_BLOCKED", str(e))
    except ER.RetryLimitExceeded as e:
        return None, ("RETRY_LIMIT_BLOCKED", str(e))
    except Exception as e:
        return None, ("REGISTRY_ERROR_BLOCKED", f"{type(e).__name__}:{e}")


def guard_mark_running(status: dict):
    if ER is None or not status.get("experiment_id"):
        return
    try:
        ER.ExperimentRegistry(REGISTRY_PATH).mark_running(status["experiment_id"], status.get("claim_token"), lease_seconds=MAX_RUNTIME_SEC + 900)
    except Exception as e:
        print("WORKER_GUARD_MARK_RUNNING_ERR", repr(e))


def guard_fail(status: dict, error: str, retryable: bool = True):
    if ER is None or not status.get("experiment_id") or not status.get("claim_token"):
        return
    try:
        ER.ExperimentRegistry(REGISTRY_PATH).fail(status["experiment_id"], status["claim_token"], error, retryable=retryable)
    except Exception as e:
        print("WORKER_GUARD_FAIL_ERR", repr(e))


def guard_finish(status: dict, final_state: str, note: str = ""):
    if ER is None or not status.get("experiment_id") or not status.get("claim_token"):
        return
    try:
        reg = ER.ExperimentRegistry(REGISTRY_PATH)
        eid = status["experiment_id"]; tok = status["claim_token"]
        local_dir = Path((status.get("artifact_summary") or {}).get("local_dir") or "")
        done = local_dir / "DONE.json"
        if final_state in ("DONE", "PARTIAL") and done.exists():
            reg.complete(eid, tok, str(done), {"final_state": final_state, "run_id": status.get("run_id"), "note": note})
        else:
            reg.fail(eid, tok, f"{final_state}: {note}"[:500], retryable=True)
    except Exception as e:
        print("WORKER_GUARD_FINISH_ERR", repr(e))


def now_iso():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {} if default is None else default


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def wsl_path(p: Path) -> str:
    s = str(p.resolve())
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", s)
    if m:
        return "/mnt/" + m.group(1).lower() + "/" + m.group(2).replace("\\", "/")
    return s.replace("\\", "/")


def wsl_run(cmd: str, timeout: float = 60.0) -> tuple[str, int, bool]:
    try:
        r = subprocess.run(["wsl", "-d", "Ubuntu", "--", "bash", "-lc", cmd], capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "") + "\n" + (r.stderr or ""), r.returncode, False
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") if isinstance(e.stdout, str) else ""
        return out + "\nTIMEOUT", -999, True
    except Exception as e:
        return f"WSL_ERROR:{type(e).__name__}:{e}", -1, False


def colab_usage():
    text, rc, to = wsl_run(f"timeout 20 {COLAB} --auth adc usage 2>&1", 30)
    balance = rate = active = None
    m = re.search(r"Current balance:\s*([0-9.]+)", text)
    if m: balance = float(m.group(1))
    m = re.search(r"Usage rate:\s*([0-9.]+)", text)
    if m: rate = float(m.group(1))
    m = re.search(r"Active assignments:\s*([0-9]+)", text)
    if m: active = int(m.group(1))
    return {"ok": balance is not None, "balance_cu": balance, "rate_cu_per_hr": rate, "active": active, "raw": text.strip()[:300], "timeout": to}


def colab_sessions():
    text, rc, to = wsl_run(f"timeout 20 {COLAB} --auth adc sessions 2>&1", 30)
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("Error")]


def session_active(session: str) -> bool:
    return any(session in ln for ln in colab_sessions())


def colab_stop_owned(session: str):
    text, rc, to = wsl_run(f"timeout 30 {COLAB} --auth adc stop -s {session} 2>&1", 45)
    time.sleep(1.0)
    sessions = colab_sessions()
    still = any(session in ln for ln in sessions)
    return {"session": session, "stop_output": text.strip()[-300:], "returncode": rc, "still_active": still, "sessions_tail": sessions[:3]}


def colab_upload(session: str, local: Path, remote: str):
    text, rc, to = wsl_run(f"timeout 45 {COLAB} --auth adc upload -s {session} '{wsl_path(local)}' '{remote}' 2>&1", 60)
    return {"local": str(local), "remote": remote, "rc": rc, "tail": text.strip()[-200:]}


def colab_download(session: str, remote: str, local: Path):
    local.parent.mkdir(parents=True, exist_ok=True)
    text, rc, to = wsl_run(f"timeout 45 {COLAB} --auth adc download -s {session} '{remote}' '{wsl_path(local)}' 2>&1", 60)
    return {"remote": remote, "local": str(local), "rc": rc, "exists": local.exists(), "tail": text.strip()[-160:]}


def colab_exec_file(session: str, local_script: Path, timeout_s: int = 45):
    return wsl_run(f"timeout {timeout_s} {COLAB} --auth adc exec -s {session} -f '{wsl_path(local_script)}' --timeout {timeout_s - 5} 2>&1", timeout_s + 10)


def ledger_budget():
    g = read_json(LEDGER_PATH, {})
    try:
        return float(g.get("usage", {}).get("total_used_cu", 0.0)), float(g.get("usage", {}).get("remaining_cu", 80.0))
    except Exception:
        return None, None


def build_plan(run_id: str, gpu: str, acq: dict) -> dict:
    """Focused A4-LAT-002 plan after L4 baseline (A4-LAT-001) negative result.

    Tests prompt sentence-end fix + custom-only caps 48/64/96/128, focused E2 methods
    (including event cancel and parallel policies), warmed constrained packages, and a
    stronger auxiliary judge. Prefix cache/full JSON sweep already answered negative.
    """
    gpu_u = str(gpu or "").upper()
    models = ["Qwen/Qwen3-1.7B"] if "T4" in gpu_u else ["Qwen/Qwen3-1.7B", "Qwen/Qwen3-4B"]
    limits = {"main": 300, "e2": 420, "constrained": 240, "judge": 360}
    commands = []
    for model in models:
        tag = model.split("/")[-1].replace(".", "").replace("-", "_")
        common = ["--model", model, "--load-4bit", "--timeout-s", "8", "--temperature", "0.75", "--top-p", "0.9"]
        commands.append({
            "name": f"latency_custom_{tag}",
            "script": "run_a4_latency_bench.py",
            "out_dir": f"latency_custom_{tag}",
            "args": ["--out-dir", "{OUT_DIR}"] + common + [
                "--caps", "48,64,96,128", "--formats", "custom", "--modes", "single,duo",
                "--scenario-ids", "lat_001,lat_002,lat_009,lat_010,lat_011",
                "--max-total-seconds", str(limits["main"]),
            ],
            "hard_timeout_s": limits["main"] + 240,
        })
        commands.append({
            "name": f"e2_methods_{tag}",
            "script": "run_a4_e2_bench.py",
            "out_dir": f"e2_methods_{tag}",
            "args": ["--out-dir", "{OUT_DIR}"] + common + [
                "--methods", "A,B,D,E,F,G,H,I", "--modes", "duo,single",
                "--scenario-ids", "lat_001,lat_002,lat_003,lat_009", "--cap", "64", "--event-ms", "600",
                "--parallel-playback-ms", "1500", "--max-total-seconds", str(limits["e2"]),
            ],
            "hard_timeout_s": limits["e2"] + 240,
        })
    commands.append({
        "name": "constrained_packages",
        "script": "run_a4_constrained_packages.py",
        "out_dir": "constrained_packages",
        "args": ["--out-dir", "{OUT_DIR}", "--model", models[0], "--load-4bit",
                 "--backends", "unconstrained,xgrammar,llguidance", "--caps", "64,96",
                 "--modes", "single,duo", "--scenario-ids", "lat_001,lat_002",
                 "--timeout-s", "8", "--temperature", "0.75", "--top-p", "0.9",
                 "--try-install", "--max-total-seconds", str(limits["constrained"])],
        "hard_timeout_s": limits["constrained"] + 900,
    })
    result_paths = []
    for model in models:
        tag = model.split("/")[-1].replace(".", "").replace("-", "_")
        result_paths.append("{RUN_DIR}/latency_custom_" + tag + "/results.jsonl")
    result_paths.append("{RUN_DIR}/e2_methods_Qwen3_17B/results.jsonl")
    commands.append({
        "name": "quality_judge",
        "script": "run_a4_latency_judge.py",
        "out_dir": "quality_judge",
        "args": ["--out-dir", "{OUT_DIR}", "--model", "Qwen/Qwen2.5-7B-Instruct", "--load-4bit",
                 "--max-samples", "40", "--batch-size", "2", "--max-new-tokens", "120",
                 "--max-total-seconds", "360", "--results"] + result_paths,
        "hard_timeout_s": 720,
    })
    return {
        "schema": "engawa-a4-latency-plan-v1",
        "plan_version": "A4-LAT-002",
        "run_id": run_id,
        "gpu": gpu,
        "session": acq.get("session"),
        "models": models,
        "scripts_dir": REMOTE_SCRIPTS,
        "commands": commands,
        "note": "Focused follow-up after A4-LAT-001: sentence-final punctuation prompt + custom-only caps 48/64/96/128, E2 A/B/D/E/F/G/H/I, warmed constrained packages, stronger Qwen2.5-7B judge. Real OSS GPU only; no paid API; no T4 heavy framework migration; timeouts/truncation/fillers are failures.",
    }

def probe_remote(session: str, run_id: str) -> dict:
    remote_dir = f"/content/a4_latency/{run_id}"
    probe_file = TEMP_DIR / f"probe_{run_id}.py"
    probe_src = f'''import json, os, pathlib
rd=pathlib.Path({remote_dir!r})
out={{"remote_dir": str(rd)}}
for name in ["DONE.json", "pid.txt"]:
    p=rd/name
    if p.exists():
        try:
            txt=p.read_text(encoding="utf-8", errors="replace")
            out[name]=txt if name=="pid.txt" else txt[:300000]
        except Exception as e: out[name]=repr(e)
p=rd/"driver.log"
out["log_tail"]="\\n".join(p.read_text(encoding="utf-8", errors="replace").splitlines()[-10:]) if p.exists() else ""
pid=out.get("pid.txt")
if isinstance(pid, str) and pid.strip().isdigit():
    pidn=int(pid.strip())
    try:
        os.kill(pidn, 0); out["pid_alive"]=True
    except Exception:
        out["pid_alive"]=False
for sub in ["latency_main_Qwen3_17B","latency_prefix_Qwen3_17B","e2_methods_Qwen3_17B","latency_main_Qwen3_4B","latency_prefix_Qwen3_4B","e2_methods_Qwen3_4B","constrained_packages","speculative_probe","quality_judge"]:
    sp=rd/sub/"progress.log"
    if sp.exists():
        out[sub]="\\n".join(sp.read_text(encoding="utf-8", errors="replace").splitlines()[-2:])
print("PROBE_JSON "+json.dumps(out, ensure_ascii=False))
'''
    probe_file.write_text(probe_src, encoding="utf-8")
    out, rc, to = colab_exec_file(session, probe_file, timeout_s=45)
    m = re.search(r"PROBE_JSON (\{.*\})", out)
    parsed = None
    if m:
        try:
            parsed = json.loads(m.group(1))
        except Exception:
            parsed = None
    parsed = parsed or {}
    parsed["_raw_tail"] = out.strip()[-500:]
    parsed["_rc"] = rc
    parsed["_timeout"] = to
    return parsed


def download_artifacts(session: str, run_id: str, status: dict) -> list[dict]:
    local_root = DATA / f"a4_latency_{run_id}"
    remote_root = f"/content/a4_latency/{run_id}"
    plan = status.get("plan") or {}
    names = [c.get("out_dir") for c in plan.get("commands", []) if c.get("out_dir")]
    downloads = []
    # top-level metadata
    for fname in ["DONE.json", "driver.log", "setup.log", "pid.txt"]:
        downloads.append(colab_download(session, f"{remote_root}/{fname}", local_root / fname))
    for sub in names:
        for fname in ["results.jsonl", "summary.json", "meta.json", "progress.log", "cmd.log", "judge_results.jsonl", "speculative_probe.json"]:
            downloads.append(colab_download(session, f"{remote_root}/{sub}/{fname}", local_root / sub / fname))
    return downloads


def summarize_local_artifacts(run_id: str, plan: dict) -> dict:
    local_root = DATA / f"a4_latency_{run_id}"
    out = {"local_dir": str(local_root), "commands": []}
    for cmd in plan.get("commands", []):
        sub = cmd.get("out_dir", cmd["name"])
        sp = local_root / sub / "summary.json"
        entry = {"name": cmd["name"], "sub": sub, "summary_exists": sp.exists()}
        if sp.exists():
            try:
                s = json.loads(sp.read_text(encoding="utf-8"))
                ov = s.get("overall", {})
                entry["overall"] = {
                    "n": ov.get("n"), "failures": ov.get("failures"), "timeouts": ov.get("timeouts"),
                    "strict_success_rate": ov.get("strict_success_rate"),
                    "first_meaningful_p50": (ov.get("first_meaningful_ms") or {}).get("p50"),
                    "full_generation_p95": (ov.get("full_generation_ms") or {}).get("p95"),
                    "full_under_3000ms_rate": ov.get("full_under_3000ms_rate"),
                }
                entry["by_config_count"] = len(s.get("by_config", {}))
                if "by_method" in s:
                    entry["by_method"] = {k: {"n": v.get("n"), "method_success_rate": v.get("method_success_rate"), "first_meaningful_p50_ms": v.get("first_meaningful_p50_ms"), "full_generation_p95_ms": v.get("full_generation_p95_ms"), "interrupt_processing_p50_ms": v.get("interrupt_processing_p50_ms")} for k, v in s["by_method"].items()}
                entry["meta"] = s.get("meta", {})
            except Exception as e:
                entry["summary_parse_error"] = repr(e)
        out["commands"].append(entry)
    return out


def stop_and_finish(status: dict, acq: dict, final_state: str, note: str = "", probe: dict | None = None):
    session = status.get("session")
    downloads = []
    if session:
        downloads = download_artifacts(session, status["run_id"], status)
        stop_res = colab_stop_owned(session)
        status["stop_result"] = stop_res
    else:
        stop_res = None
    usage_after = colab_usage()
    balance_before = status.get("balance_before")
    balance_after = usage_after.get("balance_cu")
    cu_delta = round(balance_before - balance_after, 3) if isinstance(balance_before, (int, float)) and isinstance(balance_after, (int, float)) else None
    status.update({
        "state": final_state, "updated_jst": now_iso(), "finished_jst": now_iso(),
        "usage_after": usage_after, "cu_delta_actual_balance": cu_delta,
        "downloads_count": len(downloads), "downloads_ok": len([d for d in downloads if d.get("exists")]),
        "note": note,
    })
    if probe:
        status["last_probe_tail"] = {k: probe.get(k) for k in ("log_tail", "pid_alive") if k in probe}
    status["artifact_summary"] = summarize_local_artifacts(status["run_id"], status.get("plan") or {})
    guard_finish(status, final_state, note)
    # Best-effort markdown report for unattended handoff/reporting.
    try:
        local_dir = Path(status["artifact_summary"].get("local_dir") or "")
        analyzer = SCRIPTS / "analyze_a4_latency.py"
        if local_dir.exists() and analyzer.exists():
            report_path = local_dir / "A4_LATENCY_REPORT.md"
            r = subprocess.run([sys.executable, "-X", "utf8", str(analyzer), "--run-dir", str(local_dir), "--out", str(report_path)], capture_output=True, text=True, timeout=90)
            status["report_path"] = str(report_path) if report_path.exists() else None
            status["report_error"] = None if report_path.exists() else (r.stderr or r.stdout or "")[-300:]
    except Exception as e:
        status["report_error"] = f"{type(e).__name__}:{e}"
    write_json(STATUS_PATH, status)
    acq2 = read_json(ACQ_PATH, {})
    if acq2.get("session") == session:
        acq2.update({"status": "COMPLETED_AND_STOPPED" if final_state == "DONE" else final_state, "session": None, "gpu": None,
                     "finished_at_jst": now_iso(), "run_id": status["run_id"], "stop_result": stop_res,
                     "note": f"Owned GPU worker session finished state={final_state}; artifacts {status['artifact_summary'].get('local_dir')}"})
        write_json(ACQ_PATH, acq2)
    # GPU live status update (best-effort; canonical ledger integration follows in report step)
    gpu_live_p = RESEARCH_ROOT / "GPU_LIVE_STATUS.json"
    live = read_json(gpu_live_p, {})
    if live:
        live.update({
            "updated_jst": now_iso(),
            "gpu_session": None,
            "gpu_state": "STOPPED" if (not stop_res or not stop_res.get("still_active")) else "STOP_FAILED",
            "gpu_active_assignments": usage_after.get("active"),
            "gpu_balance_cu": balance_after,
            "gpu_cu_rate_per_hr": usage_after.get("rate_cu_per_hr"),
            "last_measured_jst": now_iso(),
            "current_experiment": f"A4 latency/E2 GPU benchmark {status['run_id']} state={final_state}",
            "next_experiment": "Analyze A4 latency/E2 metrics (P50/P95, caps/formats/single/duo, A-G methods), integrate ledgers, independent judge/quality eval; continue scout",
            "last_latency_run": {"run_id": status["run_id"], "state": final_state, "session": session, "gpu": status.get("gpu"), "models": status.get("models"),
                                 "cu_delta_actual_balance": cu_delta, "local_dir": status["artifact_summary"].get("local_dir")},
        })
        if isinstance(balance_after, (int, float)):
            live["gpu_used_cu"] = read_json(LEDGER_PATH, {}).get("usage", {}).get("total_used_cu")
            live["gpu_remaining_cu"] = read_json(LEDGER_PATH, {}).get("usage", {}).get("remaining_cu")
        write_json(gpu_live_p, live)
    print(f"WORKER_FINISHED state={final_state} run_id={status['run_id']} cu_delta={cu_delta} downloads_ok={status['downloads_ok']}/{status['downloads_count']} stop={stop_res}")


def start_job(acq: dict):
    session = acq.get("session")
    gpu = acq.get("gpu") or ""
    usage = colab_usage()
    used_cu, remaining_cu = ledger_budget()
    if not usage.get("ok"):
        print("WORKER_USAGE_FAIL", usage)
        return
    if usage.get("balance_cu", 0) < 30:
        stop_res = colab_stop_owned(session) if session else None
        acq.update({"status": "BLOCKED_RESERVE_AND_STOPPED", "session": None, "gpu": None, "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_BLOCKED_RESERVE", usage, stop_res)
        return
    if used_cu is not None and used_cu >= 80.0:
        stop_res = colab_stop_owned(session)
        acq.update({"status": "BLOCKED_CUMULATIVE_CAP_AND_STOPPED", "session": None, "gpu": None, "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_BLOCKED_CUMULATIVE_CAP", used_cu, stop_res)
        return
    sessions = colab_sessions()
    if not any(session in s for s in sessions):
        acq.update({"status": "LOST_SESSION_NOT_ACTIVE", "session": None, "gpu": None, "note": "Scout-recorded owned session not found in active sessions; nothing stopped, no duplicate allocated."})
        write_json(ACQ_PATH, acq)
        print("WORKER_LOST_SESSION", session)
        return
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    run_id = "lat_" + now.strftime("%Y%m%d_%H%M%S")
    remote_dir = f"/content/a4_latency/{run_id}"
    plan = build_plan(run_id, gpu, acq)
    exp_rec, guard_err = guard_claim_plan(plan, gpu)
    status = {
        "schema": "engawa-a4-latency-run-status-v1",
        "state": "STARTING", "run_id": run_id, "session": session, "gpu": gpu, "models": plan["models"],
        "started_jst": now_iso(), "updated_jst": now_iso(), "balance_before": usage.get("balance_cu"),
        "ledger_used_before": used_cu, "ledger_remaining_before": remaining_cu,
        "plan": plan, "remote_dir": remote_dir, "local_dir": str(DATA / f"a4_latency_{run_id}"),
        "experiment_id": (exp_rec or {}).get("experiment_id"), "claim_token": (exp_rec or {}).get("claim_token"),
        "experiment_attempt": (exp_rec or {}).get("attempts"),
    }
    if exp_rec is None:
        stop_res = colab_stop_owned(session)
        status.update({"state": "BLOCKED_GUARD_" + (guard_err or ("UNKNOWN", ""))[0], "guard": guard_err, "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
        write_json(STATUS_PATH, status)
        acq.update({"status": "BLOCKED_GUARD_SESSION_STOPPED", "session": None, "gpu": None, "guard": guard_err, "stop_result": stop_res, "note": "Newly acquired GPU stopped immediately: no runnable/unique experiment or guard blocked launch (A7.1 duplicate prevention)."})
        write_json(ACQ_PATH, acq)
        print("WORKER_BLOCKED_GUARD_STOPPED", guard_err, stop_res)
        return
    write_json(STATUS_PATH, status)
    # Create remote dirs via a tiny setup script first.
    setup_file = TEMP_DIR / f"setup_{run_id}.py"
    setup_file.write_text(f"import os, json\nos.makedirs({REMOTE_SCRIPTS!r}, exist_ok=True)\nos.makedirs({remote_dir!r}, exist_ok=True)\nprint('REMOTE_DIRS_READY')\n", encoding="utf-8")
    out, rc, to = colab_exec_file(session, setup_file, timeout_s=45)
    if "REMOTE_DIRS_READY" not in out:
        guard_fail(status, "remote setup dirs failed", retryable=True)
        stop_res = colab_stop_owned(session)
        status.update({"state": "FAILED_REMOTE_SETUP_DIRS", "error": out[-500:], "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
        write_json(STATUS_PATH, status)
        acq.update({"status": "FAILED_REMOTE_SETUP_DIRS", "session": None, "gpu": None, "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_FAILED_SETUP_DIRS", out[-300:])
        return
    uploads = []
    for fname in ["a4_latency_core.py", "run_a4_latency_bench.py", "run_a4_e2_bench.py", "run_a4_latency_judge.py", "run_a4_constrained_packages.py", "run_a4_speculative_probe.py", "a4_remote_driver.py"]:
        uploads.append(colab_upload(session, SCRIPTS / fname, f"{REMOTE_SCRIPTS}/{fname}"))
    plan_local = TEMP_DIR / f"plan_{run_id}.json"
    plan_local.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    uploads.append(colab_upload(session, plan_local, f"{remote_dir}/plan.json"))
    status["uploads"] = uploads
    failed_uploads = [u for u in uploads if u.get("rc") != 0]
    if failed_uploads:
        guard_fail(status, "upload failed", retryable=True)
        stop_res = colab_stop_owned(session)
        status.update({"state": "FAILED_UPLOAD", "uploads": uploads, "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
        write_json(STATUS_PATH, status)
        acq.update({"status": "FAILED_UPLOAD", "session": None, "gpu": None, "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_FAILED_UPLOAD", failed_uploads[:2])
        return
    # Launch asynchronously so the automation invocation returns promptly.
    launch_file = TEMP_DIR / f"launch_{run_id}.py"
    launch_src = f'''import pathlib, subprocess, sys, json
rd=pathlib.Path({remote_dir!r})
log=open(rd/"driver.log","a",encoding="utf-8")
p=subprocess.Popen([sys.executable,"-u",{REMOTE_SCRIPTS + "/a4_remote_driver.py"!r},"--run-dir",str(rd),"--plan",str(rd/"plan.json")], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
(rd/"pid.txt").write_text(str(p.pid), encoding="utf-8")
print("LAUNCHED_PID", p.pid)
'''
    launch_file.write_text(launch_src, encoding="utf-8")
    out, rc, to = colab_exec_file(session, launch_file, timeout_s=45)
    m = re.search(r"LAUNCHED_PID\s+(\d+)", out)
    if not m:
        guard_fail(status, "remote launch failed", retryable=True)
        stop_res = colab_stop_owned(session)
        status.update({"state": "FAILED_LAUNCH", "launch_output": out[-600:], "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
        write_json(STATUS_PATH, status)
        acq.update({"status": "FAILED_LAUNCH", "session": None, "gpu": None, "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_FAILED_LAUNCH", out[-300:])
        return
    status.update({"state": "RUNNING", "remote_pid": int(m.group(1)), "updated_jst": now_iso(), "launch_output": out.strip()[-300:]})
    guard_mark_running(status)
    write_json(STATUS_PATH, status)
    acq.update({"status": "CLAIMED", "run_id": run_id, "claimed_at_jst": now_iso(), "worker_plan_models": plan["models"]})
    write_json(ACQ_PATH, acq)
    print(f"WORKER_LAUNCHED run_id={run_id} session={session} gpu={gpu} models={plan['models']} pid={m.group(1)}")


def poll_job(status: dict):
    session = status.get("session")
    run_id = status.get("run_id")
    if not session or not run_id:
        status.update({"state": "FAILED_BAD_STATUS", "updated_jst": now_iso()})
        write_json(STATUS_PATH, status)
        print("WORKER_BAD_STATUS")
        return
    # elapsed
    elapsed = 0.0
    try:
        started = datetime.datetime.fromisoformat(str(status.get("started_jst")))
        elapsed = (datetime.datetime.now(started.tzinfo) - started).total_seconds()
    except Exception:
        pass
    if elapsed > MAX_RUNTIME_SEC:
        stop_and_finish(status, read_json(ACQ_PATH, {}), "TIMEOUT", note=f"hard runtime cap {MAX_RUNTIME_SEC}s exceeded")
        return
    # Session presence check via probe (one exec call; also fetches progress)
    probe = probe_remote(session, run_id)
    done_raw = probe.get("DONE.json")
    if isinstance(done_raw, str) and done_raw.strip().startswith("{"):
        try:
            done = json.loads(done_raw)
        except Exception:
            done = None
        if done:
            status["remote_done"] = done
            final_state = "DONE" if done.get("status") == "DONE" else "PARTIAL"
            status["updated_jst"] = now_iso()
            # Download before stopping; if summary missing after downloads, still stop (owned) and report.
            stop_and_finish(status, read_json(ACQ_PATH, {}), final_state, note=f"remote driver status={done.get('status')}", probe=probe)
            return
    # If pid not alive and no DONE and enough time passed, treat as crashed.
    if probe.get("pid_alive") is False and elapsed > 90 and not done_raw:
        # Try once more after short wait in case DONE is being written.
        time.sleep(2.0)
        probe2 = probe_remote(session, run_id)
        if isinstance(probe2.get("DONE.json"), str) and probe2.get("DONE.json", "").strip().startswith("{"):
            status["remote_done"] = json.loads(probe2["DONE.json"])
            stop_and_finish(status, read_json(ACQ_PATH, {}), "DONE" if status["remote_done"].get("status") == "DONE" else "PARTIAL", note="remote DONE observed on second probe", probe=probe2)
            return
        stop_and_finish(status, read_json(ACQ_PATH, {}), "FAILED_REMOTE_CRASH", note=f"remote pid not alive without DONE.json; probe_tail={str(probe2.get('log_tail',''))[-300:]}", probe=probe2)
        return
    # probe may fail if session vanished; check sessions only if probe has no useful data
    if not probe.get("DONE.json") and not probe.get("log_tail") and probe.get("_rc") not in (0, None):
        if not session_active(session):
            status.update({"state": "FAILED_SESSION_LOST", "updated_jst": now_iso(), "finished_jst": now_iso(), "last_probe_tail": probe.get("_raw_tail")})
            write_json(STATUS_PATH, status)
            print("WORKER_SESSION_LOST", session)
            return
    status.update({"updated_jst": now_iso(), "elapsed_s": round(elapsed, 1), "last_probe": {"log_tail": probe.get("log_tail", "")[-600:], "pid_alive": probe.get("pid_alive")}})
    write_json(STATUS_PATH, status)
    print(f"WORKER_RUNNING run_id={run_id} elapsed_s={round(elapsed,1)} alive={probe.get('pid_alive')} tail={str(probe.get('log_tail',''))[-160:]!r}")


def acquire_lock():
    try:
        if LOCK_PATH.exists():
            age = time.time() - LOCK_PATH.stat().st_mtime
            if age < 900:
                return False
            LOCK_PATH.unlink()
        fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, f"{os.getpid()} {now_iso()}".encode())
        os.close(fd)
        return True
    except FileExistsError:
        return False
    except Exception:
        return False


def release_lock():
    try:
        if LOCK_PATH.exists():
            LOCK_PATH.unlink()
    except Exception:
        pass


def main():
    if not acquire_lock():
        print("WORKER_LOCKED")
        return
    try:
        status = read_json(STATUS_PATH, {})
        acq = read_json(ACQ_PATH, {})
        state = status.get("state")
        if state == "RUNNING":
            poll_job(status)
            return
        if state == "STARTING":
            # Previous worker died during start; if remote session exists, inspect/cleanup.
            session = status.get("session")
            if session and session_active(session):
                # Try probing to see if launch actually happened
                run_id = status.get("run_id")
                probe = probe_remote(session, run_id) if run_id else {}
                if probe.get("pid_alive"):
                    status["state"] = "RUNNING"
                    write_json(STATUS_PATH, status)
                    print("WORKER_RESUMED_RUNNING", run_id)
                    return
                stop_res = colab_stop_owned(session)
                status.update({"state": "FAILED_STARTING_ORPHAN_STOPPED", "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
                write_json(STATUS_PATH, status)
                acq2 = read_json(ACQ_PATH, {})
                if acq2.get("session") == session:
                    acq2.update({"status": "FAILED_STARTING_ORPHAN_STOPPED", "session": None, "gpu": None, "stop_result": stop_res})
                    write_json(ACQ_PATH, acq2)
                print("WORKER_ORPHAN_STOPPED", session)
                return
            status.update({"state": "FAILED_STARTING", "updated_jst": now_iso()})
            write_json(STATUS_PATH, status)
            print("WORKER_FAILED_STARTING")
            return
        if acq.get("status") == "AVAILABLE" and acq.get("session"):
            start_job(acq)
            return
        print(f"WORKER_IDLE state={state or 'IDLE'} acq={acq.get('status') or 'NONE'}")
    finally:
        release_lock()


if __name__ == "__main__":
    main()
