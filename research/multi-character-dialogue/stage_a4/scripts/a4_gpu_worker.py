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
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import g18_launch_gate
import g18_fp16_micro as FP16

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
EXPECTED_PREREG_V2_SHA256 = "7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c"
PREREG_V2_PATH = ROOT / "results" / "g18_staged_preregistration_v2.json"
SCREEN_VARIANTS = ("primary", "fp16_micro")
EXPECTED_FP16_MICRO_SHA256 = "8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a"
FP16_MICRO_PREREG_PATH = ROOT / "results" / "g18_fp16_micro_preregistration.json"
SCREEN_STAGE_CU_CAP = 1.0
MANUAL_REVIEW_REASON_MARKERS = (
    "manual_review",
    "manual_next_stage",
    "primary_verdict_unreadable",
)
TEMP_DIR = Path(tempfile.gettempdir()) / "engawa_a4_worker"
TEMP_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except Exception:
        return None


def verify_prereg_pin(path: Path | None = None, expected: str = EXPECTED_PREREG_V2_SHA256):
    p = Path(path) if path else PREREG_V2_PATH
    if expected == EXPECTED_FP16_MICRO_SHA256:
        return FP16.verify_prereg_sha256(p, expected)
    actual = sha256_file(p)
    return bool(actual and actual == expected), actual


def screen_variant_spec(variant: str = "primary") -> dict:
    """Frozen launch/upload spec for the primary screen or its FP16 micro alternative."""
    if variant == "fp16_micro":
        return {
            "variant": "fp16_micro",
            "experiment_id": FP16.EXPERIMENT_ID,
            "prereg_path": FP16_MICRO_PREREG_PATH,
            "prereg_filename": "g18_fp16_micro_preregistration.json",
            "expected_sha256": EXPECTED_FP16_MICRO_SHA256,
            "command_name": "g18_screen_fp16_micro",
            "script": "run_a4_g18_fp16_micro.py",
            "out_dir": "g18_screen_fp16_micro",
            "extra_scripts": ["g18_fp16_micro.py", "run_a4_g18_fp16_micro.py"],
            "attempt_dirs": ["attempt_0_Qwen25_15B_Instruct", "attempt_1_Qwen25_05B_Instruct"],
            "models": [FP16.PRIMARY_MODEL],
            "fallback_models": [FP16.FALLBACK_MODEL],
            "load_4bit": False,
            "hard_timeout_s": 900,
            "stage_cu_cap": SCREEN_STAGE_CU_CAP,
        }
    return {
        "variant": "primary",
        "experiment_id": "A4-LAT-GPU-SCREEN-001",
        "prereg_path": PREREG_V2_PATH,
        "prereg_filename": "g18_staged_preregistration_v2.json",
        "expected_sha256": EXPECTED_PREREG_V2_SHA256,
        "command_name": "g18_screen",
        "script": "run_a4_g18_staged.py",
        "out_dir": "g18_screen",
        "extra_scripts": [],
        "attempt_dirs": [
            "attempt_0_Qwen3_17B",
            "attempt_1_Qwen25_15B_Instruct",
            "attempt_2_Qwen25_05B_Instruct",
        ],
        "models": ["Qwen/Qwen3-1.7B"],
        "fallback_models": ["Qwen/Qwen2.5-1.5B-Instruct", "Qwen/Qwen2.5-0.5B-Instruct"],
        "load_4bit": True,
        "hard_timeout_s": 1500,
        "stage_cu_cap": SCREEN_STAGE_CU_CAP,
    }


def requires_manual_review(trigger_reason: str) -> bool:
    """True when variant selection says an outcome already needs human review.

    Such triggers must never fall through to an automatic upload/launch (e.g.
    re-running the primary screen after it already PASSed, or auto-chaining
    after an FP16 micro verdict already exists).  Explicit operator overrides
    are returned as ``explicit_screen_variant:*`` and are not matched here.
    """
    r = str(trigger_reason or "")
    return any(marker in r for marker in MANUAL_REVIEW_REASON_MARKERS)


def evaluate_stage_cu_cap(balance_before, usage: dict | None, cap_cu) -> dict:
    """Estimate owned stage CU from the balance delta and compare to its cap.

    Fails open (``exceeded`` False, ``used_cu`` None) when either balance or
    the cap is unavailable so a transient usage-query failure cannot stop a
    healthy run; every available reading records the estimate for the ledger.
    """
    b0 = balance_before if isinstance(balance_before, (int, float)) and not isinstance(balance_before, bool) else None
    b1 = (usage or {}).get("balance_cu") if isinstance(usage, dict) else None
    b1_ok = b1 if isinstance(b1, (int, float)) and not isinstance(b1, bool) else None
    cap = cap_cu if isinstance(cap_cu, (int, float)) and not isinstance(cap_cu, bool) else None
    if b0 is None or b1_ok is None or cap is None:
        return {"used_cu": None, "cap_cu": float(cap) if cap is not None else None,
                "exceeded": False, "balance_now_cu": b1_ok,
                "usage_ok": bool((usage or {}).get("ok")) if isinstance(usage, dict) else False}
    used = round(float(b0) - float(b1_ok), 3)
    return {"used_cu": used, "cap_cu": float(cap), "exceeded": used >= float(cap),
            "balance_now_cu": b1_ok,
            "usage_ok": bool((usage or {}).get("ok")) if isinstance(usage, dict) else False}


def select_screen_variant(acq: dict | None = None, data_dir: Path | None = None,
                           env: dict | None = None) -> tuple[str, str]:
    """Select primary first; auto-select FP16 micro only after a failed primary verdict.

    Explicit selection is accepted from GPU_ACQUISITION.json ``screen_variant`` or
    env ``G18_SCREEN_VARIANT`` for an operator-approved trigger (e.g. primary
    blocked by slot/attempt failure). Without an explicit override, the worker
    runs the primary screen whenever no failed primary verdict is present. After
    a failed primary verdict and before any FP16 micro result exists, the next
    fresh owned slot selects the pre-registered FP16 batch-1 micro alternative.
    If an FP16 micro verdict already exists, stop auto-chaining and require
    manual review (reported as trigger reason).  Callers must check
    ``requires_manual_review(reason)`` and refuse to upload/launch on such
    triggers; only explicit operator overrides bypass the hold.
    """
    acq = acq or {}
    envd = os.environ if env is None else env
    explicit = envd.get("G18_SCREEN_VARIANT") or acq.get("screen_variant")
    if explicit in SCREEN_VARIANTS:
        return explicit, f"explicit_screen_variant:{explicit}"
    root = Path(data_dir) if data_dir is not None else DATA
    primary = sorted(root.glob("a4_latency_*/g18_screen/screen_verdict.json"),
                     key=lambda p: p.stat().st_mtime, reverse=True)
    alt = sorted(root.glob("a4_latency_*/g18_screen_fp16_micro/screen_verdict.json"),
                 key=lambda p: p.stat().st_mtime, reverse=True)
    if primary:
        try:
            verdict = json.loads(primary[0].read_text(encoding="utf-8"))
        except Exception:
            return "primary", "primary_verdict_unreadable_manual_review_required"
        selected = verdict.get("selected_verdict")
        if selected in ("PASS", "NEAR_MISS"):
            return "primary", f"primary_screen_{selected}_manual_next_stage"
        if alt:
            return "primary", "fp16_micro_verdict_exists_manual_review_required"
        return "fp16_micro", "primary_screen_failed_trigger"
    # A primary remote run can fail before the runner writes screen_verdict.json
    # (e.g. dependency setup/NF4/bitsandbytes error). Treat a downloaded primary
    # DONE.json without a PASS/NEAR_MISS verdict as a failed primary attempt too.
    done_files = sorted(root.glob("a4_latency_*/DONE.json"),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    for done_p in done_files:
        try:
            done = json.loads(done_p.read_text(encoding="utf-8"))
        except Exception:
            continue
        plan_variant = ((done.get("plan") or {}).get("screen_variant") or "primary")
        if plan_variant != "primary":
            continue
        if (done_p.parent / "g18_screen" / "screen_verdict.json").exists():
            continue
        if alt:
            return "primary", "fp16_micro_verdict_exists_manual_review_required"
        return "fp16_micro", "primary_run_failed_before_verdict_trigger"
    if alt:
        return "primary", "fp16_micro_verdict_exists_manual_review_required"
    return "primary", "primary_default_no_prior_screen_verdict"


GATE_REQUIRED_CHECKS = (
    "pin_ok",
    "plan_counts_ok",
    "spend_recompute_ok",
    "budget_cap_ok",
    "budget_reserve_ok",
    "acquisition_fresh",
    "owned_slot_present",
)


def run_launch_gate_check(acq: dict | None = None, variant: str = "primary") -> dict:
    """Fail-closed precondition check before any upload or remote launch.

    Wraps the hardened offline ``g18_launch_gate.evaluate_launch_gate`` and
    independently re-verifies the variant's frozen prereg SHA-256.  Upload/launch
    is allowed only when status is READY_FOR_OWNED_GPU_LAUNCH, launch_allowed is
    true, the owned slot is fresh, and the pinned preregistration hash matches.
    """
    spec = screen_variant_spec(variant)
    expected_sha = spec["expected_sha256"]
    gate = g18_launch_gate.evaluate_launch_gate(
        prereg_path=spec["prereg_path"],
        acquisition_path=ACQ_PATH,
        ledger_path=LEDGER_PATH,
        screen_variant=variant,
    )
    pin_ok, pin_sha = verify_prereg_pin(spec["prereg_path"], expected_sha)
    checks = gate.get("checks") if isinstance(gate.get("checks"), dict) else {}
    prereg = gate.get("preregistration") if isinstance(gate.get("preregistration"), dict) else {}
    acq_info = gate.get("acquisition") if isinstance(gate.get("acquisition"), dict) else {}
    budget = gate.get("budget") if isinstance(gate.get("budget"), dict) else {}

    checks_ok = all(checks.get(k) is True for k in GATE_REQUIRED_CHECKS if k in checks)
    if not checks:
        checks_ok = False
    pin_fields_ok = True
    if prereg.get("expected_sha256") is not None and prereg.get("expected_sha256") != expected_sha:
        pin_fields_ok = False
    if prereg.get("actual_sha256") is not None and prereg.get("actual_sha256") != expected_sha:
        pin_fields_ok = False
    if variant == "fp16_micro":
        if prereg.get("frozen_v2_unchanged") is False:
            pin_fields_ok = False
        if prereg.get("design_ok") is False:
            pin_fields_ok = False
    pin_verified = bool(pin_ok and pin_sha == expected_sha and pin_fields_ok
                        and checks.get("pin_ok") is True)
    session_ok = True
    requested_session = (acq or {}).get("session")
    gate_session = acq_info.get("session")
    if requested_session and gate_session and requested_session != gate_session:
        session_ok = False
    status_ok = bool(gate.get("status") == "READY_FOR_OWNED_GPU_LAUNCH"
                     and gate.get("launch_allowed") is True)
    ok = bool(status_ok and checks_ok and pin_verified and session_ok)
    return {
        "ok": ok,
        "screen_variant": variant,
        "experiment_id": spec["experiment_id"],
        "gate_status": gate.get("status"),
        "launch_allowed": bool(gate.get("launch_allowed")),
        "pin_ok": bool(pin_ok),
        "pin_sha256": pin_sha,
        "pin_verified": pin_verified,
        "checks_ok": bool(checks_ok),
        "session_ok": bool(session_ok),
        "checks": checks,
        "blocking_reasons": gate.get("blocking_reasons") or [],
        "acquisition": {
            k: acq_info.get(k) for k in (
                "status", "session", "gpu", "owned_slot_present", "fresh",
                "acquired_age_seconds", "freshness_timestamp_source",
            )
        },
        "budget": {
            k: budget.get(k) for k in (
                "gpu_cap_cu", "reserve_min_cu", "recomputed_owned_cu",
                "owned_room_cu", "min_account_balance_cu", "cap_ok", "reserve_ok",
            )
        },
        "plans": gate.get("plans") or {},
        "generated_jst": gate.get("generated_jst"),
    }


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


def build_plan(run_id: str, gpu: str, acq: dict, screen_variant: str = "primary",
               trigger_reason: str | None = None) -> dict:
    """G18 staged micro-screen first (pre-registered). No broad 150-request sweep.

    The primary plan runs the frozen v2 screen.  When triggered (primary failed
    or explicit pre-registered alternative), ``screen_variant='fp16_micro'``
    builds the separate frozen FP16 batch-1 micro-screen plan (2 smoke + 24 gate,
    cap 24/48, ndjson/custom, single/duo, 3 scenarios, no 4-bit flag).  Expand/E2
    and additional candidate probes are intentionally NOT launched here: they
    require reviewing the screen verdict (and human review for E2/ACHIEVED).
    """
    spec = screen_variant_spec(screen_variant)
    prereg_path = f"{REMOTE_SCRIPTS}/{spec['prereg_filename']}"
    args = ["--stage", "screen", "--prereg", prereg_path,
            "--expected-prereg-sha256", spec["expected_sha256"],
            "--out-dir", "{OUT_DIR}"]
    if spec["load_4bit"]:
        args.append("--load-4bit")
    commands = [{
        "name": spec["command_name"],
        "script": spec["script"],
        "out_dir": spec["out_dir"],
        "args": args,
        "hard_timeout_s": spec["hard_timeout_s"],
    }]
    if spec["variant"] == "fp16_micro":
        note = ("G18 pre-registered alternative FP16 batch-1 micro-screen only: "
                "Qwen/Qwen2.5-1.5B-Instruct non-quantized float16, 2 smoke + 24 gate requests "
                "(cap 24/48, ndjson/custom, single/duo, 3 scenarios, seed 20261222), early stop, "
                "0.5B fallback only on pre-registered trigger; wall<=420s, stage CU<=1.0. "
                "Real OSS model GPU run; local comms=0; no paid API; timeouts/truncations/fillers "
                "count as failures. Expand/E2 require PASS/NEAR_MISS and review.")
    else:
        note = ("G18 staged screen only: 2-request smoke + 32 pre-registered gate requests "
                "(cap48, ndjson/custom, single/duo, 4 scenarios x 2 seeds), early stop, then "
                "fallback only on primary failure. Real OSS model GPU run; local comms=0; "
                "no paid API; timeouts/truncations/fillers count as failures. Expand/E2 and "
                "additional candidates (xgrammar/llguidance constrained decoding, parallel "
                "Latest/Oldest/Random policies, L4/A100-only EAGLE-3/Suffix speculation) are "
                "follow-up stages requiring verdict/human review.")
    return {
        "schema": "engawa-a4-latency-plan-v2",
        "run_id": run_id,
        "gpu": gpu,
        "session": acq.get("session"),
        "screen_variant": spec["variant"],
        "experiment_id": spec["experiment_id"],
        "trigger_reason": trigger_reason,
        "prereg_sha256": spec["expected_sha256"],
        "stage_cu_cap": spec["stage_cu_cap"],
        "models": list(spec["models"]),
        "fallback_models": list(spec["fallback_models"]),
        "scripts_dir": REMOTE_SCRIPTS,
        "prereg_path": prereg_path,
        "attempt_dirs": list(spec["attempt_dirs"]),
        "commands": commands,
        "note": note,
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
        try: out[name]=p.read_text(encoding="utf-8", errors="replace")[:12000]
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
for sub in ["latency_main_Qwen3_17B","latency_prefix_Qwen3_17B","e2_methods_Qwen3_17B","latency_main_Qwen3_4B","latency_prefix_Qwen3_4B","e2_methods_Qwen3_4B","g18_screen","g18_screen/attempt_0_Qwen3_17B","g18_screen/attempt_1_Qwen25_15B_Instruct","g18_screen/attempt_2_Qwen25_05B_Instruct","g18_screen_fp16_micro","g18_screen_fp16_micro/attempt_0_Qwen25_15B_Instruct","g18_screen_fp16_micro/attempt_1_Qwen25_05B_Instruct","constrained_packages","speculative_probe","quality_judge"]:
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
        for fname in ["results.jsonl", "summary.json", "meta.json", "progress.log", "cmd.log",
                      "screen_verdict.json", "expand_verdict.json", "e2_verdict.json",
                      "blind_review.json", "blind_key.json"]:
            downloads.append(colab_download(session, f"{remote_root}/{sub}/{fname}", local_root / sub / fname))
        att_dirs = list(plan.get("attempt_dirs") or [])
        for att in att_dirs:
            for fname in ["results.jsonl", "summary.json", "blind_review.json", "blind_key.json", "progress.log"]:
                downloads.append(colab_download(session, f"{remote_root}/{sub}/{att}/{fname}", local_root / sub / att / fname))
        if not att_dirs:
            for att in ["attempt_0_Qwen3_17B", "attempt_1_Qwen25_15B_Instruct", "attempt_2_Qwen25_05B_Instruct"]:
                for fname in ["results.jsonl", "summary.json", "blind_review.json", "blind_key.json", "progress.log"]:
                    downloads.append(colab_download(session, f"{remote_root}/{sub}/{att}/{fname}", local_root / sub / att / fname))
    return downloads


def summarize_local_artifacts(run_id: str, plan: dict) -> dict:
    local_root = DATA / f"a4_latency_{run_id}"
    out = {"local_dir": str(local_root), "screen_variant": plan.get("screen_variant"),
           "experiment_id": plan.get("experiment_id"), "commands": []}
    for cmd in plan.get("commands", []):
        sub = cmd.get("out_dir", cmd["name"])
        sp = local_root / sub / "summary.json"
        entry = {"name": cmd["name"], "sub": sub, "summary_exists": sp.exists()}
        sv = local_root / sub / "screen_verdict.json"
        if sv.exists():
            try:
                sd = json.loads(sv.read_text(encoding="utf-8"))
                entry["screen_verdict"] = {
                    "selected_model": sd.get("selected_model"), "selected_verdict": sd.get("selected_verdict"),
                    "next_action": sd.get("next_action"),
                    "attempts": [{"model": a.get("model"), "verdict": a.get("verdict"), "metrics": a.get("metrics"), "dir": a.get("dir")} for a in sd.get("attempts", [])],
                }
            except Exception as e:
                entry["screen_verdict_parse_error"] = repr(e)
        attempt_summaries = []
        for ap in sorted((local_root / sub).glob("attempt_*/summary.json")):
            try:
                s = json.loads(ap.read_text(encoding="utf-8"))
                ev = s.get("evaluation", {})
                attempt_summaries.append({
                    "dir": str(ap.parent), "verdict": ev.get("verdict"),
                    "completed_requests": ev.get("completed_requests"),
                    "metrics": {k: (ev.get("metrics") or {}).get(k) for k in (
                        "n", "failure_rate", "strict_success_rate", "first_meaningful_p50_ms",
                        "full_generation_p95_ms", "display_gap_within_150_600_rate",
                        "repetition_flag_rate", "screen_grounded_rate", "user_reply_heuristic_rate")},
                    "research_evidence": (s.get("meta") or {}).get("research_evidence"),
                    "gpu": (s.get("meta") or {}).get("gpu"),
                })
            except Exception as e:
                attempt_summaries.append({"dir": str(ap.parent), "error": repr(e)})
        if attempt_summaries:
            entry["attempt_summaries"] = attempt_summaries
        if not sp.exists():
            out["commands"].append(entry)
            continue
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
    variant, trigger_reason = select_screen_variant(acq)
    spec = screen_variant_spec(variant)
    expected_sha = spec["expected_sha256"]
    if requires_manual_review(trigger_reason):
        stop_res = colab_stop_owned(session) if session else None
        status = {
            "schema": "engawa-a4-latency-run-status-v1",
            "state": "BLOCKED_MANUAL_REVIEW",
            "screen_variant": variant,
            "experiment_id": spec["experiment_id"],
            "trigger_reason": trigger_reason,
            "manual_review_required": True,
            "stop_result": stop_res,
            "updated_jst": now_iso(), "finished_jst": now_iso(),
        }
        write_json(STATUS_PATH, status)
        acq.update({
            "status": "BLOCKED_MANUAL_REVIEW", "session": None, "gpu": None,
            "manual_review_required": True, "manual_review_reason": trigger_reason,
            "note": "prior screen verdict requires manual review; owned slot released, no upload/launch performed",
            "stop_result": stop_res,
        })
        write_json(ACQ_PATH, acq)
        print("WORKER_MANUAL_REVIEW_BLOCKED", variant, trigger_reason)
        return
    gate = run_launch_gate_check(acq, variant=variant)
    pin_ok, pin_sha = verify_prereg_pin(spec["prereg_path"], expected_sha)
    if not gate.get("ok"):
        gate_status = gate.get("gate_status") or "UNKNOWN"
        is_pin_mismatch = (not pin_ok) or gate_status == "BLOCKED_PREREG_HASH_MISMATCH"
        state = "FAILED_PREREG_HASH_MISMATCH" if is_pin_mismatch else "BLOCKED_LAUNCH_GATE"
        stop_res = colab_stop_owned(session) if session else None
        status = {
            "schema": "engawa-a4-latency-run-status-v1",
            "state": state,
            "screen_variant": variant,
            "experiment_id": spec["experiment_id"],
            "trigger_reason": trigger_reason,
            "gate_status": gate_status,
            "launch_gate": gate,
            "expected_prereg_sha256": expected_sha,
            "actual_prereg_sha256": pin_sha,
            "stop_result": stop_res,
            "updated_jst": now_iso(), "finished_jst": now_iso(),
        }
        write_json(STATUS_PATH, status)
        acq.update({
            "status": state, "session": None, "gpu": None,
            "gate_status": gate_status, "launch_gate": gate,
            "screen_variant": variant,
            "note": ("frozen preregistration sha256 mismatch; no upload/launch performed"
                     if is_pin_mismatch else
                     f"hardened G18 launch gate blocked launch ({gate_status}); no upload/launch performed"),
            "stop_result": stop_res,
        })
        write_json(ACQ_PATH, acq)
        if is_pin_mismatch:
            print("WORKER_PREREG_HASH_MISMATCH", pin_sha)
        else:
            print("WORKER_LAUNCH_GATE_BLOCKED", state, gate_status, pin_sha)
        return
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
    plan = build_plan(run_id, gpu, acq, screen_variant=variant, trigger_reason=trigger_reason)
    status = {
        "schema": "engawa-a4-latency-run-status-v1",
        "state": "STARTING", "run_id": run_id, "session": session, "gpu": gpu, "models": plan["models"],
        "screen_variant": variant, "experiment_id": spec["experiment_id"], "trigger_reason": trigger_reason,
        "stage_cu_cap": spec["stage_cu_cap"],
        "started_jst": now_iso(), "updated_jst": now_iso(), "balance_before": usage.get("balance_cu"),
        "ledger_used_before": used_cu, "ledger_remaining_before": remaining_cu,
        "plan": plan, "remote_dir": remote_dir, "local_dir": str(DATA / f"a4_latency_{run_id}"),
    }
    write_json(STATUS_PATH, status)
    # Create remote dirs via a tiny setup script first.
    setup_file = TEMP_DIR / f"setup_{run_id}.py"
    setup_file.write_text(f"import os, json\nos.makedirs({REMOTE_SCRIPTS!r}, exist_ok=True)\nos.makedirs({remote_dir!r}, exist_ok=True)\nprint('REMOTE_DIRS_READY')\n", encoding="utf-8")
    out, rc, to = colab_exec_file(session, setup_file, timeout_s=45)
    if "REMOTE_DIRS_READY" not in out:
        stop_res = colab_stop_owned(session)
        status.update({"state": "FAILED_REMOTE_SETUP_DIRS", "error": out[-500:], "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
        write_json(STATUS_PATH, status)
        acq.update({"status": "FAILED_REMOTE_SETUP_DIRS", "session": None, "gpu": None, "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_FAILED_SETUP_DIRS", out[-300:])
        return
    uploads = []
    for fname in ["a4_latency_core.py", "run_a4_latency_bench.py", "run_a4_e2_bench.py", "a4_remote_driver.py",
                  "run_a4_latency_judge.py", "g18_staged.py", "run_a4_g18_staged.py",
                  "run_a4_constrained_packages.py", "run_a4_speculative_probe.py"] + list(spec["extra_scripts"]):
        uploads.append(colab_upload(session, SCRIPTS / fname, f"{REMOTE_SCRIPTS}/{fname}"))
    prereg_names = ["g18_staged_preregistration.json", "g18_staged_preregistration_v2.json"]
    if spec["prereg_filename"] not in prereg_names:
        prereg_names.append(spec["prereg_filename"])
    for fname in prereg_names:
        uploads.append(colab_upload(session, ROOT / "results" / fname, f"{REMOTE_SCRIPTS}/{fname}"))
    plan_local = TEMP_DIR / f"plan_{run_id}.json"
    plan_local.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    uploads.append(colab_upload(session, plan_local, f"{remote_dir}/plan.json"))
    status["uploads"] = uploads
    failed_uploads = [u for u in uploads if u.get("rc") != 0]
    if failed_uploads:
        stop_res = colab_stop_owned(session)
        status.update({"state": "FAILED_UPLOAD", "uploads": uploads, "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
        write_json(STATUS_PATH, status)
        acq.update({"status": "FAILED_UPLOAD", "session": None, "gpu": None, "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_FAILED_UPLOAD", failed_uploads[:2])
        return
    # Verify the variant's frozen prereg pin again immediately before launch, after uploads.
    pre_launch_ok, pre_launch_sha = verify_prereg_pin(spec["prereg_path"], expected_sha)
    if not pre_launch_ok:
        stop_res = colab_stop_owned(session)
        status.update({"state": "FAILED_PREREG_HASH_MISMATCH", "uploads": uploads,
                       "expected_prereg_sha256": expected_sha,
                       "actual_prereg_sha256": pre_launch_sha,
                       "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
        write_json(STATUS_PATH, status)
        acq.update({"status": "FAILED_PREREG_HASH_MISMATCH", "session": None, "gpu": None,
                    "note": "frozen preregistration sha256 mismatch at launch; upload performed but no remote launch",
                    "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_PREREG_HASH_MISMATCH_AT_LAUNCH", pre_launch_sha)
        return
    status["launch_gate"] = gate
    status["preregistration_sha256_verified_at_launch"] = True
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
        stop_res = colab_stop_owned(session)
        status.update({"state": "FAILED_LAUNCH", "launch_output": out[-600:], "stop_result": stop_res, "updated_jst": now_iso(), "finished_jst": now_iso()})
        write_json(STATUS_PATH, status)
        acq.update({"status": "FAILED_LAUNCH", "session": None, "gpu": None, "stop_result": stop_res})
        write_json(ACQ_PATH, acq)
        print("WORKER_FAILED_LAUNCH", out[-300:])
        return
    status.update({"state": "RUNNING", "remote_pid": int(m.group(1)), "updated_jst": now_iso(), "launch_output": out.strip()[-300:]})
    write_json(STATUS_PATH, status)
    acq.update({"status": "CLAIMED", "run_id": run_id, "claimed_at_jst": now_iso(),
                "worker_plan_models": plan["models"], "screen_variant": variant})
    write_json(ACQ_PATH, acq)
    print(f"WORKER_LAUNCHED run_id={run_id} session={session} gpu={gpu} variant={variant} models={plan['models']} pid={m.group(1)}")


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
    # Owned stage CU hard cap (screen 1.0 CU): stop as soon as the running
    # balance delta reaches the cap instead of waiting for the 55-min timeout.
    cap = status.get("stage_cu_cap")
    if cap is None:
        cap = (status.get("plan") or {}).get("stage_cu_cap", SCREEN_STAGE_CU_CAP)
    usage_now = colab_usage()
    cu_check = evaluate_stage_cu_cap(status.get("balance_before"), usage_now, cap)
    status["last_cu_check"] = cu_check
    if cu_check["exceeded"]:
        stop_and_finish(
            status, read_json(ACQ_PATH, {}), "STAGE_CU_CAP_EXCEEDED",
            note=f"owned stage CU cap {cu_check['cap_cu']} reached: used={cu_check['used_cu']} CU",
        )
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
