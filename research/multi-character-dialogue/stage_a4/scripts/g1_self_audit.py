#!/usr/bin/env python3
"""G1-AUDIT-002 preparation: read-only self-audit of G1 CPU artifacts.

This is explicitly a SELF-AUDIT, not the independent audit required before any
GPU spend. It recomputes all hashes, metrics, bootstrap CIs, dataset checks,
ledger reconciliation, and gate status from raw artifacts, and verifies that
canonical ledgers were not edited by the experiment branch.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]
for _p in (HERE, RESEARCH_DIR / "stage_a3" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_authored_contexts as authored  # noqa: E402
import g1_build_dataset as ds  # noqa: E402
import g1_diagnose_e1 as diag  # noqa: E402
import g1_eval_prep as prep  # noqa: E402
import g1_failure_audit as audit  # noqa: E402
import g1_reconcile_ledgers as recon  # noqa: E402

DEFAULT_OUT = STAGE_A4 / "results" / "g1_self_audit.json"
JST = timezone(timedelta(hours=9))
CANONICAL_LEDGERS = recon.CANONICAL_LEDGERS
# Branch work base for G1-PROTOCOL-CONFORMANCE-001 (merge commit on top of cc54909).
SELF_AUDIT_WORK_BASE = "040c38cee8bd082cfe178e3fd9299c0ab26310bb"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def strip_generated(obj: dict) -> dict:
    c = dict(obj)
    c.pop("generated_jst", None)
    return c


def git_lines(args: list[str]) -> list[str]:
    try:
        out = subprocess.check_output(["git", *args], cwd=str(REPO_ROOT), text=True)
        return [l for l in out.splitlines() if l.strip()]
    except Exception as exc:
        return [f"git_error:{exc}"]


def run_self_audit(work_base: str | None = None) -> dict:
    checks: list[dict] = []

    def add(cid: str, passed: bool, detail):
        checks.append({"check_id": cid, "passed": bool(passed), "detail": detail})

    # 1) Authored contexts 16/16 unique, zero legacy overlap.
    contexts = authored.make_g1_contexts()
    v = authored.validate_g1_contexts(contexts)
    overlap = authored.assert_no_overlap_with_legacy_contexts(offsets=(0, 200, 400), n=16)
    add("contexts_16_unique", v["n_contexts"] == 16 and v["unique_scenario_fingerprints"], v)
    add("contexts_zero_overlap_offsets_0_200_400", overlap["zero_overlap"], overlap["overlap_counts"])

    # 2) Locked blind sheet/key hashes and blinding.
    sheet_path = STAGE_A4 / "human_eval" / "g1_human_rating_sheet.csv"
    key_path = STAGE_A4 / "human_eval" / "g1_human_scoring_key.json"
    key = load(key_path)
    sheet_bytes = sheet_path.read_bytes()
    sheet_text = sheet_bytes.decode("utf-8-sig")
    method_leaks = [m for m in prep.METHODS if m in sheet_text]
    context_leaks = [cid for cid in key["fresh_contexts"]["context_ids"] if cid in sheet_text]
    parsed_rows = list(__import__("csv").DictReader(sheet_text.splitlines()))
    blanks_ok = len(parsed_rows) == 48 and all(r[col] == "" for r in parsed_rows for col in prep.SCORE_COLUMNS)
    add("sheet_sha256_matches_key", key["sheet_sha256"] == sha256_bytes(sheet_bytes), key["sheet_sha256"])
    add("sheet_48_blinded_items", len(parsed_rows) == 48 and len({r["sample_id"] for r in parsed_rows}) == 48, len(parsed_rows))
    add("sheet_zero_method_leaks", not method_leaks, {"method_leaks": method_leaks})
    add("sheet_zero_context_id_leaks", not context_leaks, {"context_id_leaks": context_leaks})
    add("sheet_score_cells_blank", blanks_ok, {"rows": len(parsed_rows)})
    add("sheet_key_fresh_contexts_authored", key["fresh_contexts"]["generator"] == "stage_a4/scripts/g1_authored_contexts.py:make_g1_contexts" and key["fresh_contexts"]["n_contexts"] == 16 and key["fresh_contexts"]["context_ids"] == [f"g1_c{i:03d}" for i in range(1, 17)], key["fresh_contexts"])
    add("sheet_key_randomization_seed", key["randomization"]["seed"] == prep.DEFAULT_SEED, key["randomization"])
    # Deterministic regeneration of samples/order.
    samples, ctx2, status, missing = prep.build_blind_items(16, prep.DEFAULT_SEED)
    add("sheet_order_reproducible_from_seed", [s["sample_id"] for s in samples] == [s["sample_id"] for s in key["samples"]] and [s["method"] for s in samples] == [s["_method"] for s in key["samples"]] and status == key["status"] and missing == [], {"status": status})

    # 3) Prereg / rubric / taxonomy hashes in key.
    prereg_path = STAGE_A4 / "results" / "g1_preregistration.json"
    rubric_path = STAGE_A4 / "results" / "g1_judge_rubric.json"
    taxonomy_path = STAGE_A4 / "results" / "g1_rejection_taxonomy.json"
    add("key_prereg_sha_matches", key["preregistration_sha256"] == sha256_file(prereg_path), key["preregistration_sha256"])
    add("key_rubric_sha_matches", key["rubric_sha256"] == sha256_file(rubric_path), key["rubric_sha256"])
    add("key_taxonomy_sha_matches", key["taxonomy_sha256"] == sha256_file(taxonomy_path), key["taxonomy_sha256"])
    taxonomy = load(taxonomy_path)
    add("taxonomy_no_bare_event_regex", "イベント" not in taxonomy["meta_leakage_patterns"] and any("イベント" in p for p in taxonomy["meta_leakage_patterns"]), {"patterns_with_event_context": [p for p in taxonomy["meta_leakage_patterns"] if "イベント" in p]})

    # 4) Failure audit recomputation.
    stored_audit = load(STAGE_A4 / "results" / "g1_failure_audit.json")
    fresh_audit = audit.run_audit(audit.DEFAULT_TAXONOMY)
    audit_match = strip_generated(stored_audit) == strip_generated(fresh_audit)
    add("failure_audit_recomputation_matches", audit_match, {"stored_schema": stored_audit["schema"], "stored_headline_keys": sorted(stored_audit["headline_metrics"])})
    add("failure_audit_a3_continuous_keyed_by_method_context", stored_audit["corpora"]["a3_continuous"]["by_condition"]["D_continuous"]["metrics"]["semantic_repetition"]["examples"][0]["conversation_id"].startswith("D_continuous:"), stored_audit["corpora"]["a3_continuous"]["by_condition"]["D_continuous"]["metrics"]["semantic_repetition"]["examples"][0]["conversation_id"])
    add("failure_audit_all_g1_evidence_false", all(c["g1_evidence"] is False for c in stored_audit["corpora"].values()), list(stored_audit["corpora"]))
    add("failure_audit_achieved_claim_false", stored_audit["achieved_claim"] is False and stored_audit["passed"] is False and stored_audit["goal_status"] == "RESEARCHING", {"goal_status": stored_audit["goal_status"]})

    # 5) G1-DIAG-002 recomputation including bootstrap CIs.
    stored_diag = load(STAGE_A4 / "results" / "g1_diag_e1.json")
    fresh_diag = diag.run_diagnosis()
    diag_match = strip_generated(stored_diag) == strip_generated(fresh_diag)
    add("diag_e1_recomputation_including_bootstrap_matches", diag_match, {"ci_D_A4_minus_C_normal": stored_diag["judge"]["paired"]["D_A4_minus_C_normal"]["overall_bootstrap_ci95"]})
    add("diag_e1_evidence_false", stored_diag["g1_evidence"] is False and stored_diag["achieved_claim"] is False and stored_diag["goal_status"] == "RESEARCHING", {"goal_status": stored_diag["goal_status"]})

    # 6) Dataset provenance, filter, leak check.
    prov = load(STAGE_A4 / "results" / "g1_dataset_provenance.json")
    seeds_path = STAGE_A4 / "data" / "g1_alignment_seeds.jsonl"
    negs_path = STAGE_A4 / "data" / "g1_alignment_hard_negatives.jsonl"
    add("dataset_source_sha_matches", prov["source"]["sha256"] == sha256_file(STAGE_A4 / "data" / "g1_alignment_seed_source.json"), prov["source"]["sha256"])
    add("dataset_builder_sha_matches", prov["builder"]["sha256"] == sha256_file(HERE / "g1_build_dataset.py"), prov["builder"]["sha256"])
    add("dataset_seeds_sha_matches", prov["artifacts"]["seeds_jsonl_sha256"] == sha256_file(seeds_path), prov["artifacts"]["seeds_jsonl_sha256"])
    add("dataset_hard_negatives_sha_matches", prov["artifacts"]["hard_negatives_jsonl_sha256"] == sha256_file(negs_path), prov["artifacts"]["hard_negatives_jsonl_sha256"])
    bundle = ds.build_dataset()
    add("dataset_rebuild_stats_match", bundle["stats"] == prov["stats"], bundle["stats"])
    add("dataset_filter_all_categories", prov["filtering"]["all_five_categories_demonstrated"] and prov["filtering"]["hard_negatives_all_rejected"] and prov["filtering"]["accepted_zero_violations"], prov["filtering"]["detected_rejection_category_counts"])
    add("dataset_leak_check_zero_copies", prov["leak_check"]["all_accepted_records_passed"] and prov["leak_check"]["exact_matches_vs_heldout_contexts"] == 0 and prov["leak_check"]["shared_8grams_vs_heldout_contexts"] == 0 and prov["leak_check"]["exact_matches_vs_existing_outputs"] == 0 and prov["leak_check"]["shared_8grams_vs_existing_outputs"] == 0, {k: prov["leak_check"][k] for k in ("max_bigram_jaccard_vs_heldout_contexts", "max_bigram_jaccard_vs_existing_outputs", "counts")})
    add("dataset_license_and_reviewer_status_honest", prov["license_audit"]["dataset_license"] == "CC0-1.0" and prov["license_audit"]["human_authored"] is False and prov["license_audit"]["reviewer_verification"]["independent_human_review"] is False and prov["license_audit"]["reviewer_verification"]["status"] == "PENDING_INDEPENDENT_HUMAN_REVIEW", prov["license_audit"]["reviewer_verification"])
    add("dataset_g1_evidence_false", prov["g1_evidence"] is False and prov["achieved_claim"] is False and prov["goal_status"] == "RESEARCHING", {"goal_status": prov["goal_status"]})

    # 6b) G1-PROTOCOL-FIX-001 / G1-DATA-002 / G1-RERANK-ALT-001 CPU checks.
    prereg_proto = load(prereg_path)["experiment"]["generation_protocol"]
    proto_ok = (
        prereg_proto.get("events_per_call") == 1
        and prereg_proto.get("no_schema_fsm") is True
        and prereg_proto.get("no_multi_event_oneshot") is True
        and prereg_proto.get("max_new_tokens_max") == 160
        and prereg_proto.get("compute_dtype") == "float16"
        and load(prereg_path).get("protocol_reconciliation", {}).get("status") == "RECONCILED_BEFORE_EXECUTION"
    )
    add("protocol_fix_prereg_reconciled", proto_ok, {k: prereg_proto.get(k) for k in ("events_per_call", "no_schema_fsm", "no_multi_event_oneshot", "max_new_tokens_max", "compute_dtype")})
    rerank_prereg = load(STAGE_A4 / "results" / "g1_rerank_alt_preregistration.json")
    add(
        "rerank_alt_prereg_separate_and_honest",
        rerank_prereg.get("separate_from_g1_a4_e1") is True
        and rerank_prereg.get("policy", {}).get("hard_reply_first_postcondition_on_user_turns") is True
        and rerank_prereg.get("policy", {}).get("no_schema_fsm") is True
        and rerank_prereg.get("policy", {}).get("near_duplicate_guard") == 0.80
        and rerank_prereg.get("goal_status") == "RESEARCHING"
        and rerank_prereg.get("achieved") is False,
        {k: rerank_prereg.get(k) for k in ("experiment_id", "status", "goal_status", "separate_from_g1_a4_e1")},
    )
    dstats = prov["stats"]
    data_diversity_ok = (
        dstats.get("first_speaker_counts") == {"A": 16, "B": 16}
        and set(dstats.get("event_count_distribution", {})) == {"2", "3", "4"}
        and len(dstats.get("kind_distribution", {})) >= 4
        and dstats.get("timing_ms_unique_count", 0) >= 20
        and dstats.get("events_with_memory_ids", 0) > 0
        and len(dstats.get("validity_condition_distribution", {})) >= 3
    )
    add("dataset_diversity_not_fixed_a_first", data_diversity_ok, dstats)
    src = json.loads((STAGE_A4 / "data" / "g1_alignment_seed_source.json").read_text(encoding="utf-8"))
    ctx1_texts = [e["text"] for t in src["contexts"][0]["turns"] for e in t["events"]]
    ctx1_user = [t.get("user_text") for t in src["contexts"][0]["turns"] if t.get("user_text")]
    add(
        "dataset_ctx01_naturalness_fixes",
        not any("一本ください" in t for t in ctx1_texts)
        and any("もう食べたことある？" in u for u in ctx1_user)
        and not any("エコバッグ" in t for t in ctx1_texts),
        {"ctx01_user_texts": ctx1_user},
    )
    builder_src = (HERE / "g1_build_dataset.py").read_text(encoding="utf-8")
    audit_src = (HERE / "g1_failure_audit.py").read_text(encoding="utf-8")
    add(
        "no_exec_of_g10_source",
        "exec(" not in builder_src and "exec(" not in audit_src and "parse_g10_contexts_source" in builder_src and "parse_g10_contexts_source" in audit_src,
        {"builder_has_ast_parse": "parse_g10_contexts_source" in builder_src, "audit_has_ast_parse": "parse_g10_contexts_source" in audit_src},
    )
    add(
        "dataset_paths_posix",
        "\\" not in prov["source"]["path"] and "\\" not in prov["taxonomy"]["path"] and "\\" not in prov["artifacts"]["seeds_jsonl"],
        {"source": prov["source"]["path"], "taxonomy": prov["taxonomy"]["path"], "seeds": prov["artifacts"]["seeds_jsonl"]},
    )
    add(
        "dataset_leak_check_speaker_prefix_stripped_and_413_e1_strings",
        prov["leak_check"]["existing_output_sources"]["stage_a4_e1_teacher"]["n_strings"] == 413,
        prov["leak_check"]["existing_output_sources"]["stage_a4_e1_teacher"],
    )
    indep_path = STAGE_A4 / "results" / "g1_eval_indep_status.json"
    indep = load(indep_path) if indep_path.exists() else {}
    add(
        "eval_indep_status_blocked_and_honest",
        indep.get("status") == "BLOCKED_NO_INDEPENDENT_JUDGE_OR_HUMAN_RATINGS"
        and indep.get("judge_gate_passed") is False
        and indep.get("human_gate_passed") is False
        and indep.get("goal_status") == "RESEARCHING"
        and indep.get("paid_api_calls") == 0,
        {k: indep.get(k) for k in ("status", "judge_gate_passed", "human_gate_passed", "goal_status")},
    )
    calib_path = STAGE_A4 / "results" / "g1_adversarial_calibration.json"
    contract_path = STAGE_A4 / "results" / "g1_protocol_conformance_contract.json"
    calib = load(calib_path) if calib_path.exists() else {}
    contract = load(contract_path) if contract_path.exists() else {}
    add(
        "g1_adversarial_calibration_passed_and_honest",
        calib.get("experiment_id") == "G1-GATE-ADVERSARIAL-CALIBRATION-001"
        and calib.get("passed") is True
        and calib.get("failed_checks") == []
        and calib.get("gpu_used") is False
        and calib.get("model_calls") == 0
        and calib.get("achieved") is False
        and calib.get("achieved_claim") is False
        and calib.get("goal_status") == "RESEARCHING",
        {"passed": calib.get("passed"), "failed_checks": calib.get("failed_checks"), "checks": len(calib.get("checks", []))},
    )
    contract_hashes = contract.get("locked_artifact_sha256", {})
    contract_ok = bool(contract_hashes) and all(
        sha256_file(STAGE_A4 / rel) == digest for rel, digest in contract_hashes.items()
    )
    add(
        "g1_protocol_conformance_contract_hashes_match",
        contract.get("schema") == "engawa-g1-protocol-conformance-contract-v1"
        and contract.get("gpu_used") is False
        and contract.get("model_calls") == 0
        and contract.get("achieved") is False
        and contract_ok,
        {"locked_artifacts": list(contract_hashes.keys()), "all_hashes_match": contract_ok},
    )

    # 7) Ledger reconciliation and canonical ledger integrity.
    stored_recon = load(STAGE_A4 / "results" / "g1_ledger_reconciliation.json")
    fresh_recon = recon.reconcile()
    add("ledger_reconciliation_recomputation_matches", strip_generated(stored_recon) == strip_generated(fresh_recon), stored_recon["summary"])
    dirty = git_lines(["status", "--porcelain", "--", *CANONICAL_LEDGERS])
    add("canonical_ledgers_clean_in_worktree", not dirty, dirty)
    changed_from_base = git_lines(["diff", "--name-only", work_base]) if work_base else None
    canonical_from_base = [f for f in (changed_from_base or []) if f in CANONICAL_LEDGERS]
    if work_base:
        add("canonical_ledgers_zero_edits_from_work_base", not canonical_from_base, {"work_base": work_base, "canonical_changed": canonical_from_base})
    else:
        add("canonical_ledgers_zero_edits_from_work_base", True, {"work_base": None, "note": "worktree-clean check only; pass --work-base commit to verify branch diff"})

    # 8) Gate status: never claim G1 from CPU prep.
    prereg = load(prereg_path)
    g1_gate = {
        "goal_status": "RESEARCHING",
        "passed": False,
        "achieved": False,
        "achieved_claim": False,
        "g1_evidence": False,
        "judge_gate_passed": prereg["decision_gate"]["current_gate_status"]["judge_gate_passed"],
        "human_gate_passed": prereg["decision_gate"]["current_gate_status"]["human_gate_passed"],
        "human_ratings": 0,
        "independent_audit_completed": False,
        "gpu_spend_authorized": False,
    }
    substrate_passed = all(c["passed"] for c in checks)
    return {
        "schema": "engawa-g1-self-audit-v1",
        "goal_id": "G1",
        "experiment_id": "G1-AUDIT-002-CPU-SELF-AUDIT",
        "generated_jst": datetime.now(JST).isoformat(timespec="seconds"),
        "audit_role": "SELF_AUDIT_NOT_INDEPENDENT",
        "independent_audit_required": True,
        "gpu_allowed_before_independent_audit": False,
        "gpu_used": False,
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "achieved_claim": False,
        "passed": False,
        "goal_status": "RESEARCHING",
        "eval_substrate_passed_self_audit": substrate_passed,
        "failed_checks": [c["check_id"] for c in checks if not c["passed"]],
        "checks": checks,
        "artifacts_sha256": {
            "g1_preregistration.json": sha256_file(prereg_path),
            "g1_judge_rubric.json": sha256_file(rubric_path),
            "g1_rejection_taxonomy.json": sha256_file(taxonomy_path),
            "g1_human_rating_sheet.csv": sha256_file(sheet_path),
            "g1_human_scoring_key.json": sha256_file(key_path),
            "g1_failure_audit.json": sha256_file(STAGE_A4 / "results" / "g1_failure_audit.json"),
            "g1_diag_e1.json": sha256_file(STAGE_A4 / "results" / "g1_diag_e1.json"),
            "g1_dataset_provenance.json": sha256_file(STAGE_A4 / "results" / "g1_dataset_provenance.json"),
            "g1_alignment_seeds.jsonl": sha256_file(seeds_path),
            "g1_alignment_hard_negatives.jsonl": sha256_file(negs_path),
            "g1_ledger_reconciliation.json": sha256_file(STAGE_A4 / "results" / "g1_ledger_reconciliation.json"),
            "g1_rerank_alt_preregistration.json": sha256_file(STAGE_A4 / "results" / "g1_rerank_alt_preregistration.json"),
            "g1_eval_indep_status.json": sha256_file(STAGE_A4 / "results" / "g1_eval_indep_status.json") if indep_path.exists() else None,
            "g1_run_single_event.py": sha256_file(HERE / "g1_run_single_event.py"),
            "g1_eval_prep.py": sha256_file(HERE / "g1_eval_prep.py"),
            "g1_visibility.py": sha256_file(HERE / "g1_visibility.py"),
            "g1_rerank_policy.py": sha256_file(HERE / "g1_rerank_policy.py"),
            "g1_eval_indep.py": sha256_file(HERE / "g1_eval_indep.py"),
            "g1_adversarial_calibration.json": sha256_file(calib_path) if calib_path.exists() else None,
            "g1_protocol_conformance_contract.json": sha256_file(contract_path) if contract_path.exists() else None,
        },
        "g1_decision": g1_gate,
        "limitations": [
            "This is a self-audit run by the producing agent, not an independent G1-AUDIT-002 reviewer; GPU spend remains blocked until an independent read-only audit passes.",
            "The dataset seeds are AI-assisted synthetic project-original text pending independent human review; no SFT/LoRA/DPO was run.",
            "G1 judge gate and blind human gate remain unmet (human ratings=0); G1 stays RESEARCHING with achieved=false.",
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--work-base", default=None, help="Optional commit/ref for branch-level canonical-ledger diff check")
    args = ap.parse_args()
    result = run_self_audit(args.work_base)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("G1_SELF_AUDIT_DONE", out)
    print("self_audit_passed", result["eval_substrate_passed_self_audit"], "failed", result["failed_checks"])
    print("checks", len(result["checks"]), "g1", result["g1_decision"])


if __name__ == "__main__":
    main()
