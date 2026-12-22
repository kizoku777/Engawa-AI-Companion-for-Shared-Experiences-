#!/usr/bin/env python3
"""G1-GATE-ADVERSARIAL-CALIBRATION-001 deterministic CPU calibration.

Builds golden and adversarial fixtures from the locked G1 conformance contract
and replays already-saved negative outputs through screening/J4/H2/H3 gates.
No generation, no model calls, no GPU, no network, no paid API.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]
for _p in (HERE, RESEARCH_DIR / "stage_a3" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_authored_contexts as authored  # noqa: E402
import g1_eval_indep as indep  # noqa: E402
import g1_eval_prep as prep  # noqa: E402
import g1_failure_audit as audit  # noqa: E402
import g1_rerank_policy as policy  # noqa: E402
import g1_run_single_event as runner  # noqa: E402

DEFAULT_OUT = STAGE_A4 / "results" / "g1_adversarial_calibration.json"
DEFAULT_CONTRACT_OUT = STAGE_A4 / "results" / "g1_protocol_conformance_contract.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def golden_screening_flags() -> dict:
    return {
        "C_normal": {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0},
        "D_A4": {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0},
    }


def golden_judge_items() -> list[dict]:
    items = []
    user_ctx_indices = {i for i in range(16) if i % 3 == 0}
    for i in range(16):
        cid = f"g1_c{i + 1:03d}"
        present = i in user_ctx_indices
        for method in indep.METHODS:
            nat = {"C_normal": 3, "D_A3": 3, "D_A4": 4}[method]
            overall = {"C_normal": 3, "D_A3": 3, "D_A4": 4}[method]
            items.append(
                {
                    "context_id": cid,
                    "method": method,
                    "judge_model": "meta-llama/Llama-3.1-8B-Instruct",
                    "user_present": present,
                    "user_texts": ["それは何？"] if present else [],
                    "parse_ok": True,
                    "scores": {
                        "naturalness_jp": nat,
                        "coherence": nat,
                        "repetition": nat,
                        "overall_g1": overall,
                        "example_mimicry": False,
                        "incoherence_flag": False,
                        "meta_leakage_flag": False,
                        "user_reply_quality": 4 if present else None,
                        "reason": "自然な日本語で文脈に沿って応答している",
                    },
                }
            )
    return items


def rater_row(rid: str, nat=4, coh=4, rep=4, mimic=0, urq=4, overall=4) -> dict:
    return {
        "rater_id": rid,
        "naturalness_jp_1to5": nat,
        "coherence_1to5": coh,
        "repetition_1to5": rep,
        "example_mimicry_0_1": mimic,
        "user_reply_quality_1to5": urq,
        "overall_g1_1to5": overall,
    }


def key_samples() -> list[dict]:
    key = json.loads(indep.KEY_PATH.read_text(encoding="utf-8"))
    return key["samples"]


def golden_ratings() -> dict:
    return {s["sample_id"]: [rater_row("r1"), rater_row("r2")] for s in key_samples()}


def make_jaccard_pair(target_num: int, target_den: int) -> tuple[str, str, float, float]:
    """Construct two strings with exact bigram Jaccard=target_num/target_den and containment<0.90."""
    g = math.gcd(target_num, target_den)
    num, den = target_num // g, target_den // g
    n = den + num
    inter = 2 * num
    if not (0 < inter < n):
        raise ValueError("invalid target")
    prefix_len = inter + 1
    suffix_len = n - inter
    chars = [chr(0x4E00 + i) for i in range(prefix_len + 2 * suffix_len + 4)]
    prefix = "".join(chars[:prefix_len])
    a = prefix + "".join(chars[prefix_len : prefix_len + suffix_len])
    b = prefix + "".join(chars[prefix_len + suffix_len : prefix_len + 2 * suffix_len])
    return a, b, audit.jaccard(a, b), audit.containment(a, b)


def contract_dict() -> dict:
    """Machine-checkable G1 protocol conformance contract (CPU-only preregistration)."""
    return {
        "schema": "engawa-g1-protocol-conformance-contract-v1",
        "experiment_id": "G1-PROTOCOL-CONFORMANCE-001",
        "goal_id": "G1",
        "goal_status": "RESEARCHING",
        "passed": False,
        "achieved": False,
        "achieved_claim": False,
        "g1_evidence": False,
        "gpu_used": False,
        "paid_api_calls": 0,
        "model_calls": 0,
        "conditions": {
            "C_normal": {
                "stateful": False,
                "history_scaffolding": False,
                "relationship_scaffolding": False,
                "shared_memory_scaffolding": False,
                "near_duplicate_guard": None,
            },
            "D_A3": {
                "stateful": True,
                "history_scaffolding": True,
                "history_turns": [0, 1, 2],
                "relationship_scaffolding": True,
                "shared_memory_scaffolding": True,
                "near_duplicate_guard": None,
            },
            "D_A4": {
                "stateful": True,
                "history_scaffolding": True,
                "history_turns": [0, 1, 2],
                "relationship_scaffolding": True,
                "shared_memory_scaffolding": True,
                "near_duplicate_guard": 0.80,
                "near_duplicate_containment_guard": 0.90,
                "fail_closed_when_unresolved": True,
            },
        },
        "screening_j4": {
            "required_methods": ["C_normal", "D_A4"],
            "required_keys": list(indep.SCREENING_KEYS),
            "absolute_caps": indep.SCREENING_ABSOLUTE_CAPS,
            "relative_cap_vs_C_normal": indep.SCREENING_RELATIVE_CAP,
            "omitted_or_malformed_fails_closed": True,
        },
        "judge_contexts": {
            "expected_context_ids": list(indep.EXPECTED_CONTEXT_IDS),
            "expected_methods": list(indep.METHODS),
            "expected_items": 48,
            "duplicates_rejected": True,
        },
        "visibility_selector": {
            "shared_module": "stage_a4/scripts/g1_visibility.py",
            "authoritative_field": "displayed_this_turn",
            "empty_list_is_sentinel": True,
            "never_falls_back_to_parsed_when_displayed_present": True,
        },
        "human_gates": {
            "h2": {
                "d_a4_rejection_cap": indep.H2_MAX_REJECTION_RATE,
                "relative_gap_cap_vs_c_normal": indep.H2_MAX_RELATIVE_GAP,
                "numeric_parsing": ["int", "float", "str"],
                "combined_per_rater_rejection": "naturalness_jp_1to5 <= 2.0 or example_mimicry_0_1 >= 1.0",
                "example_mimicry_binary_0_1": True,
                "poor_c_normal_does_not_penalize_d_a4": True,
            },
            "h3": {
                "required_columns": list(indep.HUMAN_REQUIRED_COLUMNS),
                "non_blank_required": True,
                "user_reply_quality_required_only_on_user_items": True,
                "user_reply_non_user_blank_or_na_allowed": True,
                "metadata_fail_closed_requires_user_reply": True,
                "min_raters": 2,
                "min_coverage": 0.90,
            },
            "cli_requires_explicit_human_freeze": ["--human-frozen", "--human-frozen-sha256"],
        },
        "rerank_policy": {
            "single_utterance_per_call": True,
            "no_json_events_wrapper": True,
            "no_schema_fsm": True,
            "explicit_reply_signal": "reject particle/function-char-only overlap; require content-morpheme/kanji/katakana/question-type evidence",
            "sort_order": ["score desc", "accepted first", "longer text first", "lexical ascending"],
            "precondition_violating_candidates_never_selected": True,
            "max_total_calls_if_scaled": policy.EXPECTED_TOTAL_CALLS_IF_SCALED,
        },
        "locked_artifact_sha256": {
            "scripts/g1_run_single_event.py": sha256_file(HERE / "g1_run_single_event.py"),
            "scripts/g1_eval_indep.py": sha256_file(HERE / "g1_eval_indep.py"),
            "scripts/g1_eval_prep.py": sha256_file(HERE / "g1_eval_prep.py"),
            "scripts/g1_visibility.py": sha256_file(HERE / "g1_visibility.py"),
            "scripts/g1_rerank_policy.py": sha256_file(HERE / "g1_rerank_policy.py"),
            "results/g1_rerank_alt_preregistration.json": sha256_file(policy.PREREG_PATH),
            "results/g1_preregistration.json": sha256_file(STAGE_A4 / "results" / "g1_preregistration.json"),
            "results/g1_judge_rubric.json": sha256_file(STAGE_A4 / "results" / "g1_judge_rubric.json"),
            "results/g1_rejection_taxonomy.json": sha256_file(STAGE_A4 / "results" / "g1_rejection_taxonomy.json"),
            "human_eval/g1_human_scoring_key.json": sha256_file(STAGE_A4 / "human_eval" / "g1_human_scoring_key.json"),
        },
    }


def _partial_e1_metrics(compiled: list) -> dict:
    """Replay saved 8-record A4-E1 partial file from git 288f859 (no generation)."""
    rel = "research/multi-character-dialogue/stage_a4/data/e1_teacher.jsonl"
    data = subprocess.check_output(["git", "show", f"288f859:{rel}"], cwd=str(REPO_ROOT))
    rows = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
    taxonomy = json.loads(audit.DEFAULT_TAXONOMY.read_text(encoding="utf-8"))
    utts = []
    trunc = 0
    for row in rows:
        raw = str(row.get("raw") or "").rstrip()
        incomplete = not (raw.endswith("}") or raw.endswith("]"))
        if incomplete:
            trunc += 1
        events = list(row.get("parsed") or [])
        last_idx = len(events) - 1
        for idx, ev in enumerate(events):
            if not isinstance(ev, dict):
                continue
            text = str(ev.get("text") or "")
            if not text or ev.get("speaker") == "SILENCE":
                continue
            utts.append(
                audit.make_utterance(
                    "a4_e1_partial",
                    str(row.get("method") or "C_normal"),
                    f"{row.get('method')}:{row.get('context_id')}",
                    (int(row.get("turn", 0)), idx),
                    text,
                    user_text=row.get("user_text"),
                    event_truncated=bool(incomplete and idx == last_idx and not audit.ends_sentence_final(text)),
                    truncation_flags=["incomplete_raw_json"] if (incomplete and idx == last_idx) else [],
                )
            )
    metrics = audit.analyze_group("a4_e1_partial", utts, {"records_total": len(rows), "records_truncated": trunc, "truncation_applicable": True}, taxonomy, compiled)
    return {
        "rows": len(rows),
        "utterances": len(utts),
        "metrics": metrics,
        "screening": {
            "semantic_repetition": metrics["semantic_repetition"]["repetition_event_rate"] or 0.0,
            "mid_utterance_truncation": metrics["mid_utterance_truncation"]["event_rate"] or 0.0,
            "user_echo": metrics["user_echo"]["echo_rate"] or 0.0,
        },
    }


def negative_output_replay() -> dict:
    taxonomy = json.loads(audit.DEFAULT_TAXONOMY.read_text(encoding="utf-8"))
    compiled = audit.compile_meta_patterns(taxonomy)
    audit_res = audit.run_audit(audit.DEFAULT_TAXONOMY)
    golden_items = golden_judge_items()
    replay = {}

    def rates_from_metrics(m: dict) -> dict:
        return {
            "semantic_repetition": float(m["semantic_repetition"]["repetition_event_rate"] or 0.0),
            "mid_utterance_truncation": float(m["mid_utterance_truncation"]["event_rate"] or 0.0),
            "user_echo": float(m["user_echo"]["echo_rate"] or 0.0),
        }

    # 1) A3 realtime negative historical candidate
    a3_m = audit_res["corpora"]["a3_realtime"]["metrics"]
    a3_rates = rates_from_metrics(a3_m)
    sf_a3 = {"C_normal": dict(a3_rates), "D_A4": dict(a3_rates)}
    g_a3 = indep.apply_judge_gates(golden_items, sf_a3)
    replay["a3_realtime"] = {
        "source": "stage_a3/data/realtime/realtime.jsonl",
        "screening_flags": sf_a3,
        "J4_quality_flags": g_a3["gates"]["J4_quality_flags"],
        "judge_gate_passed_with_golden_judge": g_a3["judge_gate_passed"],
        "quality_rates": g_a3["quality_rates"],
    }

    # 2) A4-E1 partial saved 8-record attempt from git 288f859
    partial = _partial_e1_metrics(compiled)
    sf_partial = {"C_normal": dict(partial["screening"]), "D_A4": dict(partial["screening"])}
    g_partial = indep.apply_judge_gates(golden_items, sf_partial)
    replay["a4_e1_partial"] = {
        "source": "git 288f859:research/multi-character-dialogue/stage_a4/data/e1_teacher.jsonl",
        "rows": partial["rows"],
        "utterances": partial["utterances"],
        "screening_flags": sf_partial,
        "J4_quality_flags": g_partial["gates"]["J4_quality_flags"],
        "judge_gate_passed_with_golden_judge": g_partial["judge_gate_passed"],
        "quality_rates": g_partial["quality_rates"],
    }

    # 3) A4-G10-REPAIR-001 constrained outputs (excluded diagnostic material)
    g10_m = audit_res["corpora"]["a4_g10_repair_001"]["by_condition"]["constrained_schema_fsm"]["metrics"]
    g10_rates = rates_from_metrics(g10_m)
    sf_g10 = {"C_normal": {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0}, "D_A4": g10_rates}
    g_g10 = indep.apply_judge_gates(golden_items, sf_g10)
    replay["a4_g10_repair_001_constrained_schema_fsm"] = {
        "source": "git d8390a2:research/multi-character-dialogue/stage_a4/results/a4_g10_repair_raw.jsonl",
        "screening_flags": sf_g10,
        "J4_quality_flags": g_g10["gates"]["J4_quality_flags"],
        "judge_gate_passed_with_golden_judge": g_g10["judge_gate_passed"],
        "quality_rates": g_g10["quality_rates"],
    }

    # Replay blank/incomplete human rows through H2/H3 and record honest fail-closed result.
    blank_ratings = {}
    h_blank = indep.apply_human_gates(blank_ratings, frozen_before_unblind=True)
    replay["blank_human_sheet"] = {
        "H1": h_blank["gates"]["H1_non_inferior_naturalness"],
        "H2": h_blank["gates"]["H2_no_majority_rejection"],
        "H3": h_blank["gates"]["H3_no_placeholder_or_missing_scores"],
        "human_gate_passed": h_blank["human_gate_passed"],
        "coverage": h_blank["coverage"],
    }
    return replay


def run_calibration() -> dict:
    checks: list[dict] = []

    def add(cid: str, passed: bool, detail):
        checks.append({"check_id": cid, "passed": bool(passed), "detail": detail})

    contexts = authored.make_g1_contexts()
    ctx0 = contexts[0]
    mem_texts = [m["text"] for m in ctx0["memories"]]
    canned = ["最初の合図だよ。", "次の反応を返すよ。", "三回目の一言だよ。"]

    # --- turn-0/1/2 prompt-and-state snapshots for C_normal / D_A3 / D_A4 ---
    snap = {}
    for method in runner.METHODS:
        snaps = runner.simulate_prompt_state_snapshots(contexts, method, canned_texts=canned)
        snap[method] = snaps
    c_snaps0 = [s for s in snap["C_normal"] if s["context_id"] == ctx0["context_id"]]
    a3_snaps0 = [s for s in snap["D_A3"] if s["context_id"] == ctx0["context_id"]]
    a4_snaps0 = [s for s in snap["D_A4"] if s["context_id"] == ctx0["context_id"]]

    c_no_scaffold = all(
        ("関係:" not in s["prompt"])
        and ("共有記憶:" not in s["prompt"])
        and ("これまでの会話:" not in s["prompt"])
        and all(mt not in s["prompt"] for mt in mem_texts)
        and s["history_len_before"] == 0
        for s in snap["C_normal"]
    )
    add(
        "runner_c_normal_no_relationship_memory_history",
        c_no_scaffold,
        {"turns_checked": len(snap["C_normal"]), "sample_prompt_turn0": c_snaps0[0]["prompt"]},
    )
    a3_stateful = (
        [s["history_len_before"] for s in a3_snaps0] == [0, 1, 2]
        and "関係:" in a3_snaps0[1]["prompt"]
        and "共有記憶:" in a3_snaps0[1]["prompt"]
        and all(mt in a3_snaps0[1]["prompt"] for mt in mem_texts)
        and canned[0] in a3_snaps0[1]["prompt"]
        and canned[1] in a3_snaps0[2]["prompt"]
        and "これまでの会話: なし" in a3_snaps0[0]["prompt"]
    )
    add(
        "runner_d_a3_stateful_history_turns_0_1_2",
        a3_stateful,
        {"history_lens": [s["history_len_before"] for s in a3_snaps0], "prompt_turn2": a3_snaps0[2]["prompt"]},
    )
    a4_stateful = (
        [s["history_len_before"] for s in a4_snaps0] == [0, 1, 2]
        and "関係:" in a4_snaps0[1]["prompt"]
        and "共有記憶:" in a4_snaps0[1]["prompt"]
        and canned[0] in a4_snaps0[1]["prompt"]
        and canned[1] in a4_snaps0[2]["prompt"]
        and "類似度0.80以上" in a4_snaps0[0]["prompt"]
        and a4_snaps0[1]["prompt"] != a3_snaps0[1]["prompt"]
    )
    add(
        "runner_d_a4_stateful_history_and_guard_differs_from_d_a3",
        a4_stateful,
        {"history_lens": [s["history_len_before"] for s in a4_snaps0], "prompt_turn0": a4_snaps0[0]["prompt"]},
    )

    # --- near-duplicate 0.79 / 0.80 / 0.81 boundaries ---
    boundary = {}
    for label, num, den, expected_jac in (
        ("0.79", 79, 100, 0.79),
        ("0.80", 80, 100, 0.80),
        ("0.81", 81, 100, 0.81),
    ):
        a, b, jac, cont = make_jaccard_pair(num, den)
        assert abs(jac - expected_jac) < 1e-9, (label, jac)
        violation = runner.near_duplicate_violation(b, [a])
        screened = policy.screen_candidate(b, prior_texts=[a], taxonomy=json.loads(audit.DEFAULT_TAXONOMY.read_text(encoding="utf-8")))
        boundary[label] = {
            "jaccard": round(jac, 6),
            "containment": round(cont, 6),
            "runner_near_duplicate_violation": violation,
            "policy_guard_violation": "near_duplicate_0.80_guard" in screened["violations"],
        }
    add(
        "near_duplicate_0.79_boundary_passes",
        boundary["0.79"]["jaccard"] < 0.80
        and boundary["0.79"]["containment"] < 0.90
        and not boundary["0.79"]["runner_near_duplicate_violation"]
        and not boundary["0.79"]["policy_guard_violation"],
        boundary["0.79"],
    )
    add(
        "near_duplicate_0.80_boundary_rejected",
        boundary["0.80"]["runner_near_duplicate_violation"] and boundary["0.80"]["policy_guard_violation"],
        boundary["0.80"],
    )
    add(
        "near_duplicate_0.81_boundary_rejected",
        boundary["0.81"]["runner_near_duplicate_violation"] and boundary["0.81"]["policy_guard_violation"],
        boundary["0.81"],
    )

    # --- shared sentinel-aware visibility selector (empty displayed never falls back) ---
    hidden_row = {
        "context_id": "g1_c001",
        "method": "D_A4",
        "turn": 1,
        "user_text": "今のキャラ誰？",
        "parsed": [{"speaker": "A", "text": "HIDDEN_DUPLICATE_TEXT"}],
        "displayed_this_turn": [],
    }
    visible_row = {
        "context_id": "g1_c001",
        "method": "D_A4",
        "turn": 0,
        "user_text": None,
        "parsed": [{"speaker": "A", "text": "VISIBLE_ROW_TEXT"}],
        "displayed_this_turn": [{"speaker": "A", "text": "VISIBLE_ROW_TEXT"}],
    }
    runner_visible = runner.render_blinded_dialogue([hidden_row, visible_row])
    prep_visible = prep.render_conversation([hidden_row, visible_row])
    add(
        "visibility_empty_displayed_hides_duplicate_in_both_renderers",
        prep.visible_events_for_row(hidden_row) == []
        and runner.visible_events_for_row(hidden_row) == []
        and prep.visible_events_for_row is runner.visible_events_for_row
        and "HIDDEN_DUPLICATE_TEXT" not in runner_visible
        and "HIDDEN_DUPLICATE_TEXT" not in prep_visible
        and "VISIBLE_ROW_TEXT" in runner_visible
        and "VISIBLE_ROW_TEXT" in prep_visible,
        {"runner": runner_visible, "prep": prep_visible},
    )

    # --- golden judge fixture + screening gates ---
    items = golden_judge_items()
    golden_screen = golden_screening_flags()
    golden_gate = indep.apply_judge_gates(items, golden_screen)
    add(
        "golden_judge_fixture_passes_all_J_gates",
        golden_gate["judge_gate_passed"] and all(golden_gate["gates"].values()),
        golden_gate["gates"],
    )
    try:
        indep.apply_judge_gates(items, None)
        omitted_raised = False
    except ValueError as exc:
        omitted_raised = "screening_flags" in str(exc)
    add("omitted_screening_flags_fails_closed", omitted_raised, {"raised": omitted_raised})

    complete_fail_screen = {
        "C_normal": {"semantic_repetition": 0.0, "mid_utterance_truncation": 0.0, "user_echo": 0.0},
        "D_A4": {"semantic_repetition": 0.50, "mid_utterance_truncation": 0.50, "user_echo": 0.50},
    }
    complete_fail_gate = indep.apply_judge_gates(items, complete_fail_screen)
    qr = complete_fail_gate["quality_rates"]
    add(
        "complete_screening_failure_flips_J4_false_all_three",
        (not complete_fail_gate["gates"]["J4_quality_flags"])
        and not complete_fail_gate["judge_gate_passed"]
        and all(qr[k]["D_A4"] > qr[k]["cap"] for k in indep.SCREENING_KEYS),
        {"gates": complete_fail_gate["gates"], "quality_rates": qr},
    )

    # --- float / string human ratings + H2/H3 ---
    samples = key_samples()
    ratings_float_string = {}
    for s in samples:
        sid = s["sample_id"]
        cond = s["_method"]
        # D_A4 perfect; C_normal has 2/16 contexts rejected (12.5% > 10%)
        cid_index = int(s["context_id"].split("c")[1]) - 1
        if cond == "C_normal" and cid_index in (0, 1):
            ratings_float_string[sid] = [
                rater_row("r1", nat="1.0", coh="4.0", rep=4.0, mimic="0.0", urq="4.0", overall=2.0),
                rater_row("r2", nat=2.0, coh="4", rep="4", mimic=0, urq=4, overall="2.0"),
            ]
        else:
            ratings_float_string[sid] = [
                rater_row("r1", nat="4.0", coh=4.0, rep="4", mimic="0.0", urq=4.0, overall="4.0"),
                rater_row("r2", nat=4, coh="4.0", rep=4, mimic=0.0, urq="4", overall=4),
            ]
    h_fs = indep.apply_human_gates(ratings_float_string, frozen_before_unblind=True)
    add(
        "float_string_1.0_2.0_human_ratings_parsed_and_h2_correct",
        h_fs["h2_bad_counts"] == {"D_A4": 0, "C_normal": 2}
        and h_fs["gates"]["H2_no_majority_rejection"] is True
        and h_fs["gates"]["H1_non_inferior_naturalness"] is True
        and h_fs["gates"]["H3_no_placeholder_or_missing_scores"] is True
        and h_fs["human_gate_passed"] is True,
        {
            "h2_bad_counts": h_fs["h2_bad_counts"],
            "h2_rates": h_fs["h2_rates"],
            "gates": h_fs["gates"],
            "coverage": h_fs["coverage"],
        },
    )
    add(
        "d_a4_perfect_with_c_normal_over_10pct_rejected_not_penalized",
        h_fs["h2_bad_counts"]["D_A4"] == 0
        and h_fs["h2_rates"]["C_normal"] > 0.10
        and h_fs["gates"]["H2_no_majority_rejection"] is True,
        {"h2_bad_counts": h_fs["h2_bad_counts"], "h2_rates": h_fs["h2_rates"]},
    )

    # blank / incomplete rater rows fail H3
    ratings_blank = copy.deepcopy(golden_ratings())
    first_sid = next(iter(ratings_blank))
    ratings_blank[first_sid][0]["coherence_1to5"] = "   "
    h_blank = indep.apply_human_gates(ratings_blank, frozen_before_unblind=True)
    ratings_missing_col = copy.deepcopy(golden_ratings())
    del ratings_missing_col[first_sid][1]["overall_g1_1to5"]
    h_missing = indep.apply_human_gates(ratings_missing_col, frozen_before_unblind=True)
    add(
        "blank_incomplete_rater_rows_fail_closed_H3",
        (not h_blank["gates"]["H3_no_placeholder_or_missing_scores"])
        and (not h_blank["human_gate_passed"])
        and any(e.get("type") == "blank_value" for e in h_blank["h3_row_errors"])
        and (not h_missing["gates"]["H3_no_placeholder_or_missing_scores"])
        and (not h_missing["human_gate_passed"])
        and any(e.get("type") == "missing_column" for e in h_missing["h3_row_errors"]),
        {
            "blank_h3": h_blank["gates"]["H3_no_placeholder_or_missing_scores"],
            "blank_errors": h_blank["h3_row_errors"][:3],
            "missing_h3": h_missing["gates"]["H3_no_placeholder_or_missing_scores"],
            "missing_errors": h_missing["h3_row_errors"][:3],
        },
    )

    # --- human gate closure checks: binary mimicry, combined per-rater H2, item-aware H3 ---
    ratings_mimic = copy.deepcopy(golden_ratings())
    mimic_sid = next(iter(ratings_mimic))
    ratings_mimic[mimic_sid][0]["example_mimicry_0_1"] = 0.5
    h_mimic = indep.apply_human_gates(ratings_mimic, frozen_before_unblind=True)
    add(
        "human_example_mimicry_non_binary_0_5_rejected",
        (not h_mimic["gates"]["H3_no_placeholder_or_missing_scores"])
        and (not h_mimic["human_gate_passed"])
        and any(
            e.get("type") == "non_binary_value" and e.get("column") == "example_mimicry_0_1"
            for e in h_mimic["h3_row_errors"]
        ),
        {"gates": h_mimic["gates"], "errors": h_mimic["h3_row_errors"][:3]},
    )

    d4_samples = [s for s in samples if s["_method"] == "D_A4"]
    ratings_split = golden_ratings()
    for s in d4_samples[:2]:
        ratings_split[s["sample_id"]][0]["naturalness_jp_1to5"] = 2.0
        ratings_split[s["sample_id"]][0]["example_mimicry_0_1"] = 0
        ratings_split[s["sample_id"]][1]["naturalness_jp_1to5"] = 4.0
        ratings_split[s["sample_id"]][1]["example_mimicry_0_1"] = 1
    h_split = indep.apply_human_gates(ratings_split, frozen_before_unblind=True)
    add(
        "human_h2_combined_per_rater_split_rejection_counts_two",
        h_split["h2_bad_counts"]["D_A4"] == 2
        and h_split["h2_rates"]["D_A4"] > 0.10
        and (not h_split["gates"]["H2_no_majority_rejection"])
        and (not h_split["human_gate_passed"]),
        {
            "h2_bad_counts": h_split["h2_bad_counts"],
            "h2_rates": h_split["h2_rates"],
            "gates": h_split["gates"],
        },
    )

    user_meta = next(s for s in samples if s["has_user_turn"])
    ratings_item = golden_ratings()
    for s in samples:
        if s["has_user_turn"]:
            continue
        ratings_item[s["sample_id"]][0]["user_reply_quality_1to5"] = ""
        ratings_item[s["sample_id"]][1]["user_reply_quality_1to5"] = "N/A"
    h_item = indep.apply_human_gates(ratings_item, frozen_before_unblind=True)
    ratings_user_blank = golden_ratings()
    ratings_user_blank[user_meta["sample_id"]][0]["user_reply_quality_1to5"] = ""
    h_user_blank = indep.apply_human_gates(ratings_user_blank, frozen_before_unblind=True)
    add(
        "human_h3_user_reply_required_only_on_user_items",
        h_item["gates"]["H3_no_placeholder_or_missing_scores"]
        and h_item["human_gate_passed"]
        and (not h_user_blank["gates"]["H3_no_placeholder_or_missing_scores"])
        and (not h_user_blank["human_gate_passed"])
        and any(
            e.get("sample_id") == user_meta["sample_id"]
            and e.get("column") == "user_reply_quality_1to5"
            and e.get("type") == "blank_value"
            for e in h_user_blank["h3_row_errors"]
        ),
        {
            "item_aware_gates": h_item["gates"],
            "user_blank_errors": h_user_blank["h3_row_errors"][:3],
        },
    )

    # --- precondition-violating rerank candidates ---
    user = "その本、どんな話なの？"
    bad_candidates = ["それはね、そうなんだよ。", "今日はいい天気ですね。", "これは途中で終わって"]
    rerank_bad = policy.rerank_candidates(bad_candidates, user_text=user)
    good = "時計職人が失踪した事件を、弟子が追う話なんだよ。"
    rerank_mixed = policy.rerank_candidates(bad_candidates + [good], user_text=user)
    particle_only_false = not policy.explicit_reply_signal("それはね、そうなんだよ。", user, {"user_echo_min_chars": 4, "user_echo_jaccard": 0.65, "user_echo_containment": 0.85, "user_echo_max_extra_chars": 6})
    evidence_good = policy.reply_signal_evidence(good, user)
    evidence_katakana = policy.reply_signal_evidence("画面のキャラは二人だよ。", "今のキャラ誰？")
    evidence_qtype = policy.reply_signal_evidence("サチコさんだよ。", "今のキャラ誰？")
    add(
        "precondition_violating_rerank_candidates_rejected_never_selected",
        len(rerank_bad["selected"]) == 0
        and rerank_bad["fallback_used"] is True
        and rerank_bad["rejected_fallback_suppressed"] is True
        and rerank_bad["hard_reply_first_postcondition_satisfied"] is False
        and all(not c["accepted"] for c in rerank_bad["candidates"])
        and rerank_mixed["selected"][0]["text"] == good
        and rerank_mixed["hard_reply_first_postcondition_satisfied"] is True,
        {
            "all_bad_selected": [r["text"] for r in rerank_bad["selected"]],
            "all_bad_postcondition": rerank_bad["hard_reply_first_postcondition_satisfied"],
            "mixed_selected": [r["text"] for r in rerank_mixed["selected"]],
        },
    )
    add(
        "explicit_reply_signal_rejects_particle_only_and_requires_evidence",
        particle_only_false
        and evidence_good["kanji"]
        and evidence_katakana["katakana"]
        and evidence_qtype["question_type"]
        and not policy.explicit_reply_signal("今日はいい天気ですね。", user, {"user_echo_min_chars": 4, "user_echo_jaccard": 0.65, "user_echo_containment": 0.85, "user_echo_max_extra_chars": 6}),
        {
            "particle_only_false": particle_only_false,
            "good_evidence": evidence_good,
            "katakana_evidence": evidence_katakana,
            "question_type_evidence": evidence_qtype,
        },
    )

    # --- rerank sort order + prereg alignment ---
    fake_sorted = sorted(
        [
            {"text": "bbbb", "score": 1.0, "accepted": True},
            {"text": "aaaa", "score": 1.0, "accepted": True},
            {"text": "aa", "score": 1.0, "accepted": True},
            {"text": "cccc", "score": 1.0, "accepted": False},
            {"text": "zzzz", "score": 2.0, "accepted": False},
        ],
        key=policy.rerank_sort_key,
    )
    sort_ok = [r["text"] for r in fake_sorted] == ["zzzz", "aaaa", "bbbb", "aa", "cccc"]
    actual_sorted = [policy.rerank_sort_key(c) for c in rerank_mixed["candidates"]]
    prereg = policy.validate_rerank_prereg()
    add(
        "rerank_sort_order_and_prereg_call_accounting",
        sort_ok
        and actual_sorted == sorted(actual_sorted)
        and prereg["resource_gate"]["spend_caps"]["max_total_calls_if_scaled"] == 336
        and prereg["call_accounting"]["total_calls_if_scaled"] == 336
        and prereg["policy"]["single_utterance_per_call"] is True
        and prereg["policy"]["no_json_events_wrapper"] is True,
        {
            "sort_order": [r["text"] for r in fake_sorted],
            "max_total_calls_if_scaled": prereg["resource_gate"]["spend_caps"]["max_total_calls_if_scaled"],
            "conditions": list(prereg["conditions"].keys()),
        },
    )

    # --- omitted human-freeze flag in CLI main() ---
    cli_ok = False
    cli_detail = {}
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        ratings_path = td_path / "human_ratings.json"
        ratings_path.write_text(json.dumps(golden_ratings(), ensure_ascii=False), encoding="utf-8", newline="\n")
        out_path = td_path / "out.json"
        cmd = [sys.executable, str(HERE / "g1_eval_indep.py"), "--human-ratings", str(ratings_path), "--out", str(out_path)]
        p_missing = subprocess.run(cmd, capture_output=True, text=True)
        p_flag = subprocess.run(cmd + ["--human-frozen"], capture_output=True, text=True)
        sha = hashlib.sha256(ratings_path.read_bytes()).hexdigest()
        p_hash_bad = subprocess.run(cmd + ["--human-frozen-sha256", "0" * 64], capture_output=True, text=True)
        p_hash_ok = subprocess.run(cmd + ["--human-frozen-sha256", sha], capture_output=True, text=True)
        cli_detail = {
            "missing_flag_rc": p_missing.returncode,
            "missing_flag_err_has_human_frozen": "human-frozen" in (p_missing.stderr + p_missing.stdout),
            "flag_rc": p_flag.returncode,
            "bad_hash_rc": p_hash_bad.returncode,
            "ok_hash_rc": p_hash_ok.returncode,
            "flag_out_status": json.loads(out_path.read_text(encoding="utf-8")).get("status") if p_hash_ok.returncode == 0 else None,
        }
        cli_ok = (
            p_missing.returncode != 0
            and cli_detail["missing_flag_err_has_human_frozen"]
            and p_flag.returncode == 0
            and p_hash_bad.returncode != 0
            and p_hash_ok.returncode == 0
        )
    add("omitted_human_freeze_flag_cli_fails_closed", cli_ok, cli_detail)

    # --- replay saved negative outputs (no generation) ---
    replay = negative_output_replay()
    add(
        "negative_outputs_replay_honest_and_fail_closed",
        replay["a3_realtime"]["J4_quality_flags"] is False
        and replay["a4_g10_repair_001_constrained_schema_fsm"]["J4_quality_flags"] is False
        and replay["blank_human_sheet"]["H3"] is False
        and replay["blank_human_sheet"]["human_gate_passed"] is False,
        replay,
    )

    # snapshot summary for artifact (full representative prompts + aggregate digests)
    snapshot_summary = {
        "representative_context": ctx0["context_id"],
        "representative_snapshots": [
            {
                "method": method,
                "turn": s["turn"],
                "history_len_before": s["history_len_before"],
                "history_utterances_before": s["history_utterances_before"],
                "prompt": s["prompt"],
            }
            for method in runner.METHODS
            for s in [x for x in snap[method] if x["context_id"] == ctx0["context_id"]]
        ],
        "all_snapshot_counts": {m: len(snap[m]) for m in runner.METHODS},
        "all_snapshot_sha256": {
            m: hashlib.sha256(
                "\n---\n".join(f"{s['context_id']}:{s['turn']}:{s['prompt']}" for s in snap[m]).encode("utf-8")
            ).hexdigest()
            for m in runner.METHODS
        },
    }

    failed = [c["check_id"] for c in checks if not c["passed"]]
    result = {
        "schema": "engawa-g1-adversarial-calibration-v1",
        "experiment_id": "G1-GATE-ADVERSARIAL-CALIBRATION-001",
        "goal_id": "G1",
        "goal_status": "RESEARCHING",
        "passed": len(failed) == 0,
        "achieved": False,
        "achieved_claim": False,
        "g1_evidence": False,
        "gpu_used": False,
        "gpu_cu_spent": 0.0,
        "paid_api_calls": 0,
        "model_calls": 0,
        "checks": checks,
        "failed_checks": failed,
        "boundary_fixtures": boundary,
        "prompt_state_snapshot_summary": snapshot_summary,
        "negative_output_replay": replay,
        "limitations": [
            "CPU-only conformance/calibration evidence; no model outputs were generated.",
            "Not independent audit evidence by itself; independent read-only re-audit is required.",
            "Does not change G1 goal status: passed=false, achieved=false, achieved_claim=false.",
        ],
    }
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--contract-out", default=str(DEFAULT_CONTRACT_OUT))
    args = ap.parse_args()
    contract = contract_dict()
    result = run_calibration()
    for path, payload in ((Path(args.contract_out), contract), (Path(args.out), result)):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print("G1_CALIBRATION_DONE", result["passed"], result["failed_checks"])
    print("G1_CONTRACT_WRITTEN", args.contract_out)


if __name__ == "__main__":
    main()
