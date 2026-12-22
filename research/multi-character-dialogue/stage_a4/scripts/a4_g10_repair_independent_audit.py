#!/usr/bin/env python3
"""Independent read-only audit for A4-G10-REPAIR-001.

Recomputes prompt hashes/token counts, all rates, gate booleans, and the
strict-schema-vs-natural-completion confusion matrix from raw JSONL; verifies
FAILCLOSED-002/diagnostic artifacts, unit tests, no GPU/API, zero canonical
ledger or stage_a3 edits, and provenance.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
RESULTS = STAGE / "results"
REPO = STAGE.parent.parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import a4_g10_schema as S  # noqa: E402
from g10_contexts import build_messages, get_contexts_by_ids  # noqa: E402

PREREG_PATH = RESULTS / "a4_g10_repair_prereg.json"
MANIFEST_PATH = RESULTS / "a4_g10_repair_prompt_manifest.json"
RAW_PATH = RESULTS / "a4_g10_repair_raw.jsonl"
RESULTS_PATH = RESULTS / "a4_g10_repair_results.json"
FEASIBILITY_PATH = RESULTS / "a4_g10_repair_feasibility.json"
FAILCLOSED_PATH = RESULTS / "a4_g10_repair_failclosed_results.json"
DIAGNOSTIC_PATH = RESULTS / "a4_g10_repair_truncation_diagnostic.json"
AUDIT_OUT_PATH = RESULTS / "a4_g10_repair_audit.json"
MODEL_DIR = (
    Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B-Instruct/snapshots"
    / "7ae557604adf67be50417f59c2c2f167def9a775"
)
CANONICAL_LEDGERS = [
    "GOAL_REGISTRY.json",
    "RESEARCH_STATE.json",
    "EXPERIMENT_LEDGER.json",
    "GPU_RESOURCE_LEDGER.json",
    "TOKEN_USAGE_LEDGER.json",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def recompute_row(row: dict, max_new_tokens: int, eos_ids: list[int]) -> dict:
    raw = row.get("raw", "")
    strict = S.strict_parse_array(raw)
    p = S.IncrementalJsonEventParser(container="array")
    emitted = p.feed_text(raw) + p.finish()
    token_ids = row.get("output_token_ids") or []
    ended_with_eos = bool(token_ids and int(token_ids[-1]) in eos_ids)
    output_tokens = len(token_ids)
    hit_max = bool(output_tokens >= max_new_tokens and not ended_with_eos)
    arm = row["arm"]
    grammar_done = row.get("grammar_final_state_done")
    budget_forced = bool(row.get("budget_forced_truncation"))
    grammar_ok = (grammar_done is True) if arm == "constrained_schema_fsm" else True
    natural = bool(strict["strict_schema_pass"] and ended_with_eos and grammar_ok and not budget_forced)
    ge2_natural = bool(natural and len(emitted) >= 2 and p.array_closed)
    malformed_or_truncated = bool(
        strict.get("malformed_or_truncated")
        or strict.get("error_category") in ("wrong_container", "malformed_or_truncated")
    )
    return {
        "strict_schema_pass": bool(strict["strict_schema_pass"]),
        "malformed_or_truncated": malformed_or_truncated,
        "emitted_count": len(emitted),
        "zero_events": len(emitted) == 0,
        "ended_with_eos": ended_with_eos,
        "hit_max_new_tokens": hit_max,
        "budget_forced_truncation": budget_forced,
        "natural_completion": natural,
        "ge2_natural_events": ge2_natural,
        "array_closed": bool(p.array_closed),
        "complete_objects_seen": p.complete_objects_seen,
        "objects_emitted": p.objects_emitted,
    }


def main():
    prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    feasibility = json.loads(FEASIBILITY_PATH.read_text(encoding="utf-8"))
    failclosed = json.loads(FAILCLOSED_PATH.read_text(encoding="utf-8"))
    diagnostic = json.loads(DIAGNOSTIC_PATH.read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in RAW_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    max_new_tokens = int(prereg["decoding"]["max_new_tokens"])
    eos_ids = [int(x) for x in prereg["decoding"]["eos_token_ids"]]
    expected_ids = list(prereg["contexts"]["ids"])
    expected_seeds = [int(x) for x in prereg["decoding"]["seeds"]]
    arms = ["baseline_compact_schema_prompt", "constrained_schema_fsm"]
    failures = []
    checks = {}

    # 1) Prompt hashes/token counts: manifest, prereg, raw rows, recomputation.
    manifest_sha = sha256_file(MANIFEST_PATH)
    checks["manifest_sha256"] = manifest_sha
    checks["manifest_sha_matches_prereg"] = manifest_sha == prereg["final_prompt"]["prompt_manifest_file_sha256"]
    if not checks["manifest_sha_matches_prereg"]:
        failures.append("manifest_sha_mismatch_prereg")
    checks["manifest_sha_matches_results"] = manifest_sha == results["prompt_manifest"]["sha256"]
    if not checks["manifest_sha_matches_results"]:
        failures.append("manifest_sha_mismatch_results")
    prompt_text_has_5_25 = "5〜25字目安" in "\n".join(manifest["prompt_schema_lines"])
    prompt_text_has_old_20_45 = "20〜45字目安" in "\n".join(manifest["prompt_schema_lines"])
    checks["prompt_text_has_5_25_guidance"] = prompt_text_has_5_25
    checks["prompt_text_lacks_old_20_45_guidance"] = not prompt_text_has_old_20_45
    if not prompt_text_has_5_25 or prompt_text_has_old_20_45:
        failures.append("prompt_text_guidance_not_repaired")
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(MODEL_DIR), local_files_only=True)
    contexts = get_contexts_by_ids(expected_ids)
    expected_prompt = {}
    for ctx in contexts:
        prompt = tok.apply_chat_template(build_messages(ctx), tokenize=False, add_generation_prompt=True)
        expected_prompt[ctx["id"]] = {
            "prompt_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            "prompt_tokens": int(tok([prompt], return_tensors="pt")["input_ids"].shape[1]),
        }
    manifest_by_id = {c["context_id"]: c for c in manifest["contexts"]}
    prompt_mismatches = []
    for cid, exp in expected_prompt.items():
        m = manifest_by_id.get(cid)
        if not m:
            prompt_mismatches.append(f"manifest_missing:{cid}")
            continue
        if m["prompt_hash"] != exp["prompt_hash"] or int(m["prompt_tokens"]) != exp["prompt_tokens"]:
            prompt_mismatches.append(f"manifest_prompt_mismatch:{cid}")
        if hashlib.sha256(m["prompt"].encode("utf-8")).hexdigest() != exp["prompt_hash"]:
            prompt_mismatches.append(f"manifest_prompt_text_hash_mismatch:{cid}")
    for row in rows:
        cid = row["context_id"]
        exp = expected_prompt.get(cid)
        if not exp:
            prompt_mismatches.append(f"raw_unknown_context:{cid}")
            continue
        if row["prompt_hash"] != exp["prompt_hash"] or int(row["prompt_tokens"]) != exp["prompt_tokens"]:
            prompt_mismatches.append(f"raw_prompt_mismatch:{row['arm']}:{cid}:seed{row['seed']}")
    checks["prompt_recompute_mismatches"] = prompt_mismatches
    if prompt_mismatches:
        failures.extend(prompt_mismatches[:20])

    # 2) Run design / pairing.
    checks["raw_row_count"] = len(rows)
    expected_row_count = len(expected_ids) * len(expected_seeds) * len(arms)
    checks["expected_row_count"] = expected_row_count
    checks["row_count_complete"] = len(rows) == expected_row_count
    if len(rows) != expected_row_count:
        failures.append(f"row_count_incomplete:{len(rows)}!={expected_row_count}")
    keys = [(r["arm"], r["context_id"], int(r["seed"])) for r in rows]
    checks["no_duplicate_keys"] = len(set(keys)) == len(keys)
    if len(set(keys)) != len(keys):
        failures.append("duplicate_raw_keys")
    checks["all_contexts_in_prereg_only"] = sorted({r["context_id"] for r in rows}) == sorted(expected_ids)
    checks["pilot_context_absent"] = "g10_h001" not in {r["context_id"] for r in rows}
    if not checks["all_contexts_in_prereg_only"] or not checks["pilot_context_absent"]:
        failures.append("context_set_mismatch_or_pilot_present")
    pair_ok = True
    for cid in expected_ids:
        for seed in expected_seeds:
            pair = {r["arm"]: r for r in rows if r["context_id"] == cid and int(r["seed"]) == seed}
            if set(pair.keys()) != set(arms):
                pair_ok = False
                continue
            if pair[arms[0]]["prompt_hash"] != pair[arms[1]]["prompt_hash"]:
                pair_ok = False
            if int(pair[arms[0]]["prompt_tokens"]) != int(pair[arms[1]]["prompt_tokens"]):
                pair_ok = False
    checks["pairing_prompt_hashes_and_tokens_equal_across_arms"] = pair_ok
    if not pair_ok:
        failures.append("pairing_prompt_mismatch")

    # 3) Recompute per-row fields, rates, confusion matrix.
    recomputed = []
    row_field_mismatches = []
    for row in rows:
        rec = recompute_row(row, max_new_tokens, eos_ids)
        recomputed.append({**row, "_rec": rec})
        for field in (
            "strict_schema_pass", "malformed_or_truncated", "ended_with_eos",
            "hit_max_new_tokens", "budget_forced_truncation", "natural_completion",
            "ge2_natural_events",
        ):
            if bool(row.get(field)) != bool(rec[field]):
                row_field_mismatches.append(
                    f"{row['arm']}:{row['context_id']}:seed{row['seed']}:{field}:stored={row.get(field)} rec={rec[field]}"
                )
        if int(row.get("incremental_events_emitted", -1)) != rec["emitted_count"]:
            row_field_mismatches.append(
                f"{row['arm']}:{row['context_id']}:seed{row['seed']}:emitted_count"
            )
    checks["row_field_recompute_mismatches"] = row_field_mismatches
    if row_field_mismatches:
        failures.extend(row_field_mismatches[:20])

    recomputed_metrics = {}
    for arm in arms:
        arm_rows = [x for x in recomputed if x["arm"] == arm]
        n = len(arm_rows)
        recs = [x["_rec"] for x in arm_rows]
        strict_pass = sum(1 for x in recs if x["strict_schema_pass"])
        natural = sum(1 for x in recs if x["natural_completion"])
        ge2_nat = sum(1 for x in recs if x["ge2_natural_events"])
        zero = sum(1 for x in recs if x["zero_events"])
        mal = sum(1 for x in recs if x["malformed_or_truncated"])
        hit = sum(1 for x in recs if x["hit_max_new_tokens"])
        eos_false = sum(1 for x in recs if not x["ended_with_eos"])
        bforced = sum(1 for x in recs if x["budget_forced_truncation"])
        misclassified = sum(
            1 for x in recs
            if ((not x["ended_with_eos"]) or x["budget_forced_truncation"]) and x["natural_completion"]
        )
        grammar_done = sum(1 for x in arm_rows if x.get("grammar_final_state_done") is True)
        confusion = {
            "strict_pass_natural_completion": sum(
                1 for x in recs if x["strict_schema_pass"] and x["natural_completion"]),
            "strict_pass_not_natural_completion": sum(
                1 for x in recs if x["strict_schema_pass"] and not x["natural_completion"]),
            "strict_fail_natural_completion": sum(
                1 for x in recs if (not x["strict_schema_pass"]) and x["natural_completion"]),
            "strict_fail_not_natural_completion": sum(
                1 for x in recs if (not x["strict_schema_pass"]) and not x["natural_completion"]),
        }
        recomputed_metrics[arm] = {
            "calls": n,
            "strict_schema_pass_count": strict_pass,
            "call_strict_schema_pass_rate": round(strict_pass / n, 4) if n else None,
            "natural_completion_count": natural,
            "natural_completion_rate": round(natural / n, 4) if n else None,
            "calls_with_ge2_natural_events": ge2_nat,
            "calls_with_ge2_natural_events_rate": round(ge2_nat / n, 4) if n else None,
            "zero_event_count": zero,
            "zero_event_rate": round(zero / n, 4) if n else None,
            "malformed_or_truncation_count": mal,
            "malformed_or_truncation_rate": round(mal / n, 4) if n else None,
            "hit_max_new_tokens_count": hit,
            "hit_max_new_tokens_rate": round(hit / n, 4) if n else None,
            "ended_with_eos_false_count": eos_false,
            "ended_with_eos_false_rate": round(eos_false / n, 4) if n else None,
            "budget_forced_truncation_count": bforced,
            "budget_forced_truncation_rate": round(bforced / n, 4) if n else None,
            "misclassified_truncation_count": misclassified,
            "grammar_final_state_done_true_count": grammar_done,
            "grammar_final_state_done_true_rate": round(grammar_done / n, 4) if (n and arm == "constrained_schema_fsm") else None,
            "strict_schema_vs_natural_completion_confusion": confusion,
        }
    metric_mismatches = []
    for arm in arms:
        stored = results["metrics"][arm]
        rec = recomputed_metrics[arm]
        for key, val in rec.items():
            if key == "strict_schema_vs_natural_completion_confusion":
                if stored.get(key) != val:
                    metric_mismatches.append(f"{arm}:{key}:stored={stored.get(key)} rec={val}")
            elif stored.get(key) != val:
                metric_mismatches.append(f"{arm}:{key}:stored={stored.get(key)} rec={val}")
    checks["rate_recompute_mismatches"] = metric_mismatches
    if metric_mismatches:
        failures.extend(metric_mismatches[:20])
    checks["recomputed_metrics"] = recomputed_metrics

    # 4) Gates recomputed from prereg specs.
    gates_recomputed = {}
    for name, spec in prereg["pre_registered_gates"].items():
        arm = spec.get("arm", "constrained_schema_fsm")
        metric = spec["metric"]
        op = spec["op"]
        threshold = spec["threshold"]
        val = recomputed_metrics[arm].get(metric)
        if val is None:
            passed = False
        elif op == ">=":
            passed = val >= threshold
        elif op == "<=":
            passed = val <= threshold
        elif op == "==":
            passed = val == threshold
        elif op == ">":
            passed = val > threshold
        elif op == "<":
            passed = val < threshold
        else:
            passed = False
        gates_recomputed[name] = {
            "passed": bool(passed), "arm": arm, "metric": metric,
            "op": op, "threshold": threshold, "value": val,
        }
        stored_gate = results.get("gates", {}).get(name, {})
        if bool(stored_gate.get("passed")) != bool(passed) or stored_gate.get("value") != val:
            failures.append(f"gate_mismatch:{name}:stored={stored_gate} rec={gates_recomputed[name]}")
    gates_all = bool(gates_recomputed) and all(g["passed"] for g in gates_recomputed.values())
    checks["gates_recomputed"] = gates_recomputed
    checks["all_gates_passed_recomputed"] = gates_all
    checks["all_primary_gates_passed_stored"] = results.get("all_primary_gates_passed")
    if bool(results.get("all_primary_gates_passed")) != bool(
        gates_all and pair_ok and feasibility.get("all_checks_passed") and len(rows) == expected_row_count
    ):
        failures.append("all_primary_gates_passed_mismatch")
    checks["results_achieved_claim_is_false"] = results.get("achieved_claim") is False
    if results.get("achieved_claim") is not False:
        failures.append("achieved_claim_not_false_in_runner_results")

    # 5) Failclosed / truncation diagnostic consistency.
    checks["failclosed_all_passed"] = bool(failclosed.get("all_failclosed_checks_passed"))
    checks["failclosed_malformed_emitted_total"] = failclosed.get("malformed_emitted_events_total")
    checks["failclosed_complete_counts_match_reparse"] = bool(failclosed.get("complete_event_counts_match_reparse"))
    checks["failclosed_g10_rows_checked"] = failclosed.get("g10_raw_outputs_checked")
    checks["diagnostic_no_truncated_call_reported_natural_success"] = bool(
        diagnostic.get("no_truncated_call_reported_natural_success")
    )
    checks["diagnostic_misclassified_natural_success_count"] = diagnostic.get("misclassified_natural_success_count")
    checks["diagnostic_flagged_truncation_count"] = diagnostic.get("flagged_truncation_count")
    checks["diagnostic_hidden_by_json_closure_count"] = diagnostic.get("hidden_by_json_closure_count")
    checks["diagnostic_all_checks_passed"] = bool(diagnostic.get("all_diagnostic_checks_passed"))
    checks["diagnostic_flagged_rows_have_event_endings"] = all(
        bool(e.get("event_text_endings")) for e in diagnostic.get("flagged_rows", [])
        if e.get("strict_schema_pass")
    )
    if not checks["failclosed_all_passed"]:
        failures.append("failclosed_not_passed")
    if checks["failclosed_malformed_emitted_total"] != 0:
        failures.append("failclosed_malformed_emitted_nonzero")
    if not checks["failclosed_complete_counts_match_reparse"]:
        failures.append("failclosed_reparse_mismatch")
    if not checks["diagnostic_no_truncated_call_reported_natural_success"]:
        failures.append("diagnostic_truncated_call_reported_natural_success")
    if not checks["diagnostic_all_checks_passed"]:
        failures.append("diagnostic_not_passed")
    if not checks["diagnostic_flagged_rows_have_event_endings"]:
        failures.append("diagnostic_missing_event_endings")
    if int(failclosed.get("g10_raw_outputs_checked", 0)) < len(rows):
        failures.append("failclosed_missing_repair_rows")

    # 6) Unit tests, GPU/API, canonical ledgers, provenance.
    test_cmd = [sys.executable, "-m", "unittest", "discover", "-p", "test_a4*.py"]
    test_proc = subprocess.run(test_cmd, cwd=str(HERE), capture_output=True, text=True)
    test_tail = (test_proc.stdout + "\n" + test_proc.stderr).strip().splitlines()[-6:]
    checks["unit_tests"] = {
        "returncode": test_proc.returncode,
        "tail": test_tail,
        "passed": test_proc.returncode == 0,
    }
    if test_proc.returncode != 0:
        failures.append("stage_a4_unit_tests_failed")
    checks["no_gpu_used"] = bool(
        results.get("gpu_used") is False
        and results.get("environment", {}).get("gpu_used") is False
        and results.get("environment", {}).get("cuda_available") is False
        and results.get("gpu_session") == "none"
    )
    checks["paid_api_usd_zero"] = bool(
        results.get("paid_api_usd") == 0
        and results.get("environment", {}).get("paid_api_usd") == 0
    )
    if not checks["no_gpu_used"]:
        failures.append("gpu_flag_not_clean")
    if not checks["paid_api_usd_zero"]:
        failures.append("paid_api_flag_not_zero")
    ledger_diff = subprocess.run(
        ["git", "diff", "--name-only", "1b3f60f", "--", *CANONICAL_LEDGERS],
        cwd=str(REPO), capture_output=True, text=True,
    ).stdout.strip().splitlines()
    stage_a3_diff = subprocess.run(
        ["git", "diff", "--name-only", "1b3f60f", "--", "research/multi-character-dialogue/stage_a3"],
        cwd=str(REPO), capture_output=True, text=True,
    ).stdout.strip().splitlines()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(REPO), capture_output=True, text=True).stdout.strip()
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=str(REPO), capture_output=True, text=True).stdout.strip()
    status = subprocess.run(["git", "status", "--porcelain"], cwd=str(REPO), capture_output=True, text=True).stdout.strip().splitlines()
    checks["canonical_ledger_edits"] = ledger_diff
    checks["stage_a3_edits"] = stage_a3_diff
    checks["git_head_at_audit"] = head
    checks["git_branch_at_audit"] = branch
    checks["working_tree_status_at_audit"] = status
    if ledger_diff:
        failures.append(f"canonical_ledger_edits:{ledger_diff}")
    if stage_a3_diff:
        failures.append(f"stage_a3_edits:{stage_a3_diff}")

    audit = {
        "schema": "engawa-a4-g10-repair-independent-audit-v1",
        "experiment_id": "A4-G10-REPAIR-001",
        "goal_id": "G10",
        "independent_read_only": True,
        "checks": checks,
        "failures": failures,
        "independent_audit_passed": len(failures) == 0,
        "gates_all_passed_recomputed": gates_all,
        "achieved_claim_recommended": False,
        "achieved_claim_note": (
            "Independent audit verifies recomputed rates/gates and provenance. "
            "achieved_claim remains false unless pre-registered gates pass AND independent "
            "verification passes; these structural 0.5B CPU results are not evaluated under G1 "
            "and do not establish natural Japanese quality or representative-runtime performance."
        ),
    }
    if gates_all and len(failures) == 0:
        audit["achieved_claim_note"] = (
            "Independent audit passed and all pre-registered structural gates passed; however "
            "this is a 0.5B CPU structural mechanism test, not a G1 quality or representative-runtime claim."
        )
    AUDIT_OUT_PATH.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n",
    )
    print(json.dumps({
        "independent_audit_passed": audit["independent_audit_passed"],
        "gates_all_passed_recomputed": gates_all,
        "failures": failures[:10],
        "recomputed_metrics": recomputed_metrics,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
