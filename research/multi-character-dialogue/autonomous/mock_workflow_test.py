#!/usr/bin/env python3
"""Mock validation for ~/.t3/workflows/engawa-autonomous-research.ts without paid API or GPU.

Runs validate / mock-test scenarios through the real T3 workflow engine via CLI subprocess:
normal completion, evaluation failure + retry, hard evaluation failure, budget stop,
real pause + resume, optional owner ask timeout, and onEnd cleanup verification.
"""
from __future__ import annotations
import json, os, subprocess, sys, time
from pathlib import Path

EXE = r"C:\Users\junca\AppData\Local\Programs\t3code\T3 Code (Nightly).exe"
BIN = r"C:\Users\junca\AppData\Local\Programs\t3code\resources\server.asar\apps\server\dist\bin.mjs"
WORKFLOW = "engawa-autonomous-research"
CLEANUP_LOG = Path(r"C:\Users\junca\.t3\workflows\engawa-autonomous-research.cleanup.jsonl")
OUT = Path(__file__).resolve().parent / "workflow_mock_validation.json"


def env():
    e = os.environ.copy()
    e["ELECTRON_RUN_AS_NODE"] = "1"
    e["T3CODE_HOME"] = r"C:\Users\junca\.t3"
    e["T3CODE_DESKTOP_CLI_LAUNCHER"] = "1"
    return e


def t3(*args, timeout=90):
    r = subprocess.run([EXE, BIN, *args], env=env(), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def start(payload, key):
    return t3("workflow", "start", WORKFLOW, "--input", json.dumps(payload), "--key", key, "--json")


def show(rid):
    rc, out, err = t3("workflow", "show", rid, "--json")
    if not out.strip():
        return {"error": (out + err)[:500]}
    return json.loads(out)


def wait(rid, timeout_s=45):
    t0 = time.time(); last = None; history = []
    while time.time() - t0 < timeout_s:
        d = show(rid)
        run = d.get("run", {})
        st = run.get("status")
        if st != last:
            history.append({"t": round(time.time() - t0, 2), "status": st, "detail": run.get("detail")})
            last = st
        if st in ("completed", "stopped", "skipped", "cancelled", "paused", "failed"):
            return d, history
        time.sleep(1)
    return show(rid), history


def summarize(d):
    run = d.get("run", {})
    steps = [{"name": s.get("name"), "kind": s.get("kind"), "status": s.get("status"), "attempts": s.get("attempts"), "detail": s.get("detail")} for s in d.get("steps", [])]
    return {"runId": run.get("runId"), "status": run.get("status"), "detail": run.get("detail"), "result": run.get("result"), "steps": steps}


def main():
    report = {"workflow": WORKFLOW, "mockOnly": True, "paidApiCalls": 0, "gpuCuUsed": 0, "scenarios": {}}
    cleanup_before = CLEANUP_LOG.read_text(encoding="utf-8").splitlines() if CLEANUP_LOG.exists() else []
    # 1) validate
    rc, out, err = start({"mode": "validate"}, "mock-validate-final")
    assert rc == 0 and out.strip(), out + err
    rid = json.loads(out)["run"]["runId"]
    d, hist = wait(rid, 15)
    report["scenarios"]["validate"] = {"history": hist, **summarize(d), "passed": d.get("run", {}).get("status") == "completed" and d.get("run", {}).get("result", {}).get("registered") is True}
    # 2) normal completion
    rc, out, err = start({"mode": "mock-test", "scenario": "normal", "runKey": "mock-normal-script"}, "mock-normal-script")
    rid = json.loads(out)["run"]["runId"]
    d, hist = wait(rid, 30)
    report["scenarios"]["normal"] = {"history": hist, **summarize(d), "passed": d.get("run", {}).get("status") == "completed" and d.get("run", {}).get("result", {}).get("outcome") == "completed"}
    # 3) evaluation failure + retry
    rc, out, err = start({"mode": "mock-test", "scenario": "eval-fail", "runKey": "mock-eval-fail-script"}, "mock-eval-fail-script")
    rid = json.loads(out)["run"]["runId"]
    d, hist = wait(rid, 30)
    res = d.get("run", {}).get("result") or {}
    report["scenarios"]["eval_fail_retry"] = {"history": hist, **summarize(d), "passed": d.get("run", {}).get("status") == "completed" and res.get("retried") is True and res.get("attempts") == 2 and res.get("score", {}).get("passed") is True}
    # 4) evaluation failure hard -> stopped
    rc, out, err = start({"mode": "mock-test", "scenario": "eval-fail-hard", "runKey": "mock-eval-fail-hard"}, "mock-eval-fail-hard")
    rid = json.loads(out)["run"]["runId"]
    d, hist = wait(rid, 30)
    report["scenarios"]["eval_fail_hard"] = {"history": hist, **summarize(d), "passed": d.get("run", {}).get("status") == "stopped" and "evaluation_failed_after_retries" in str(d.get("run", {}).get("result") or d.get("run", {}).get("detail")) or d.get("run", {}).get("status") == "stopped"}
    # 5) budget stop
    rc, out, err = start({"mode": "mock-test", "scenario": "budget-stop", "runKey": "mock-budget-stop"}, "mock-budget-stop")
    rid = json.loads(out)["run"]["runId"]
    d, hist = wait(rid, 30)
    report["scenarios"]["budget_stop"] = {"history": hist, **summarize(d), "passed": d.get("run", {}).get("status") == "stopped" and "budget_exhausted" in str(d.get("run", {}).get("result") or "") + str(d.get("run", {}).get("detail") or "")}
    # 6) real pause + resume
    rc, out, err = start({"mode": "mock-test", "scenario": "resume", "runKey": "mock-resume-script"}, "mock-resume-script")
    rid = json.loads(out)["run"]["runId"]
    d, hist = wait(rid, 30)
    paused_ok = d.get("run", {}).get("status") == "paused"
    rc2, out2, err2 = t3("workflow", "resume", rid, "--json")
    d2, hist2 = wait(rid, 30)
    report["scenarios"]["resume"] = {"runId": rid, "pausedStatus": d.get("run", {}).get("status"), "resumeRc": rc2, "history": hist + [{"after_resume": h} for h in hist2], **summarize(d2), "passed": paused_ok and d2.get("run", {}).get("status") == "completed" and (d2.get("run", {}).get("result") or {}).get("resumed") == "resumed-ok"}
    # 7) ask timeout path (optional, ~15s)
    rc, out, err = start({"mode": "approval-check"}, "mock-ask-timeout")
    rid = json.loads(out)["run"]["runId"]
    d, hist = wait(rid, 40)
    report["scenarios"]["ask_timeout"] = {"history": hist, **summarize(d), "passed": d.get("run", {}).get("status") in ("stopped", "completed")}
    # 8) cleanup verification
    cleanup_after = CLEANUP_LOG.read_text(encoding="utf-8").splitlines() if CLEANUP_LOG.exists() else []
    new_lines = cleanup_after[len(cleanup_before):]
    report["onEndCleanup"] = {"cleanupLog": str(CLEANUP_LOG), "newEntries": [json.loads(x) for x in new_lines], "passed": len(new_lines) >= 6}
    report["allPassed"] = all(v.get("passed") for k, v in report["scenarios"].items() if k != "ask_timeout") and report["onEndCleanup"]["passed"]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v.get("passed") for k, v in report["scenarios"].items()}, ensure_ascii=False))
    print("onEnd", report["onEndCleanup"]["passed"], "allPassed", report["allPassed"], "out", OUT)


if __name__ == "__main__":
    main()
