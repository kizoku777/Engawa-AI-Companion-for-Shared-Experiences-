#!/usr/bin/env python3
"""A4-G10-CONSTRAINED-001: paired CPU constrained JSON decoding vs compact-schema prompt.

CPU-only, no GPU, no paid API, no network (cached Qwen2.5-0.5B-Instruct only).
Pre-registration must exist before any model execution. Runs a decoder/tokenizer-mask
feasibility check first; only then loads the model and executes 24 fresh held-out
contexts x 3 fixed seeds x 2 arms (baseline unconstrained vs schema-FSM constrained).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

# CPU-only guards before torch/transformers import.
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
RESULTS_DIR = STAGE / "results"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import a4_g10_schema as S  # noqa: E402
from g10_contexts import (  # noqa: E402
    G10_CONTEXTS,
    PROMPT_SCHEMA_LINES,
    PROMPT_SYSTEM,
    build_messages,
    get_contexts_by_ids,
    validate_unique_fresh,
)

MODEL_ID = "Qwen/Qwen2.5-0.5B-Instruct"
MODEL_REVISION = "7ae557604adf67be50417f59c2c2f167def9a775"
DEFAULT_MODEL_DIR = (
    Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B-Instruct/snapshots" / MODEL_REVISION
)
PREREG_PATH = RESULTS_DIR / "a4_g10_repair_prereg.json"
FEASIBILITY_PATH = RESULTS_DIR / "a4_g10_repair_feasibility.json"
RAW_PATH = RESULTS_DIR / "a4_g10_repair_raw.jsonl"
RESULTS_PATH = RESULTS_DIR / "a4_g10_repair_results.json"
PROMPT_MANIFEST_PATH = RESULTS_DIR / "a4_g10_repair_prompt_manifest.json"
EXACT_SCHEMA_PATH = RESULTS_DIR / "a4_g10_exact_schema.json"

MAX_NEW_TOKENS = 160
SEEDS = [101, 202]
TORCH_THREADS = 8
DO_SAMPLE = True
TEMPERATURE = 0.7
TOP_P = 0.8
TOP_K = 20
REPETITION_PENALTY = 1.0
EOS_TOKEN_IDS = [151645, 151643]
ARMS = ["baseline_compact_schema_prompt", "constrained_schema_fsm"]
FORBIDDEN_EXAMPLE_LINES = {"え、今の見た？", "見た見た、すごいな。"}
META_MARKERS = ('"speaker"', '"kind"', "<日本語>", "JSON")


def now_jst() -> str:
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_valid_event(speaker="A", kind="observation", text="短い日本語のテスト発言", emotion="calm", timing=400, reply_to=None):
    return {
        "speaker": speaker, "kind": kind, "text": text, "emotion": emotion,
        "timing": timing, "reply_to": reply_to,
    }


def fsm_accepts(fsm: S.SchemaFsm, text: str) -> bool:
    st = fsm.start
    for ch in text:
        st = fsm.step_char(st, ch)
        if st is None:
            return False
    return fsm.is_done(st)


def compute_natural_completion(
    arm: str,
    strict_schema_pass: bool,
    ended_with_eos: bool,
    grammar_final_state_done,
    budget_forced_truncation: bool,
) -> bool:
    """Natural completion requires full schema, EOS, grammar done (constrained), and no
    token-budget-forced truncation/closure. Budget-forced closure is never natural success."""
    if arm == "constrained_schema_fsm":
        grammar_ok = grammar_final_state_done is True
    else:
        # Baseline has no grammar FSM; grammar_final_state_done is recorded as null.
        grammar_ok = grammar_final_state_done is None or grammar_final_state_done is True
    return bool(strict_schema_pass and ended_with_eos and grammar_ok and not budget_forced_truncation)


def build_prompt_manifest(tokenizer, contexts: list[dict], experiment_id: str) -> dict:
    entries = []
    for ctx in contexts:
        messages = build_messages(ctx)
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        enc = tokenizer([prompt], return_tensors="pt")
        prompt_tokens = int(enc["input_ids"].shape[1])
        entries.append({
            "context_id": ctx["id"],
            "prompt_hash": prompt_hash,
            "prompt_tokens": prompt_tokens,
            "prompt": prompt,
        })
    return {
        "schema": "engawa-a4-g10-repair-prompt-manifest-v1",
        "experiment_id": experiment_id,
        "model_repo_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "text_length_guidance": "5-25 chars (schema maxLength remains 160)",
        "prompt_system": PROMPT_SYSTEM,
        "prompt_schema_lines": list(PROMPT_SCHEMA_LINES),
        "contexts": entries,
    }


def run_decoder_feasibility_check(tokenizer, max_new_tokens: int = MAX_NEW_TOKENS) -> dict:
    """Tokenizer-mask/FSM/parser unit checks run before model execution."""
    torch = __import__("torch")
    fsm = S.SchemaFsm()
    checks = {}

    # 1) FSM exact-schema acceptance / rejection.
    ev1 = make_valid_event("A", "observation", "宝箱が開いたよ", "excited", 400, None)
    ev2 = make_valid_event("B", "tsukkomi", "いやいや、本当かな", "deadpan", 300, "user")
    ev3 = make_valid_event("A", "question", "次はどうするの", "curious", 100, "user")
    valid_texts = {
        "array_1": json.dumps([ev1], ensure_ascii=False, separators=(",", ":")),
        "array_2": json.dumps([ev1, ev2], ensure_ascii=False, separators=(",", ":")),
        "array_3": json.dumps([ev1, ev2, ev3], ensure_ascii=False, separators=(",", ":")),
    }
    checks["fsm_accepts_valid"] = {k: fsm_accepts(fsm, v) for k, v in valid_texts.items()}

    invalid_cases = {
        "speaker_bad": json.dumps([{**ev1, "speaker": "Engawa"}], ensure_ascii=False, separators=(",", ":")),
        "kind_bad": json.dumps([{**ev1, "kind": "reaction"}], ensure_ascii=False, separators=(",", ":")),
        "emotion_bad": json.dumps([{**ev1, "emotion": "neutral"}], ensure_ascii=False, separators=(",", ":")),
        "timing_low": json.dumps([{**ev1, "timing": 99}], ensure_ascii=False, separators=(",", ":")),
        "timing_high": json.dumps([{**ev1, "timing": 3001}], ensure_ascii=False, separators=(",", ":")),
        "reply_to_bad": json.dumps([{**ev1, "reply_to": 0}], ensure_ascii=False, separators=(",", ":")),
        "empty_text": json.dumps([{**ev1, "text": ""}], ensure_ascii=False, separators=(",", ":")),
        "extra_field": json.dumps([{**ev1, "extra": 1}], ensure_ascii=False, separators=(",", ":")),
        "missing_field": json.dumps([{k: v for k, v in ev1.items() if k != "emotion"}], ensure_ascii=False, separators=(",", ":")),
        "too_many_events": json.dumps([ev1, ev1, ev1, ev1], ensure_ascii=False, separators=(",", ":")),
        "truncated_array": valid_texts["array_2"][:-1],
        "empty_array": "[]",
        "code_fence": "```json\n" + valid_texts["array_1"] + "\n```",
        "object_wrapper": json.dumps({"events": [ev1]}, ensure_ascii=False, separators=(",", ":")),
    }
    checks["fsm_rejects_invalid"] = {k: (not fsm_accepts(fsm, v)) for k, v in invalid_cases.items()}
    checks["strict_parser_accepts_valid"] = {
        k: S.strict_parse_array(v)["strict_schema_pass"] for k, v in valid_texts.items()
    }
    checks["strict_parser_rejects_invalid"] = {
        k: (not S.strict_parse_array(v)["strict_schema_pass"]) for k, v in invalid_cases.items()
    }

    # 2) Tokenizer mask feasibility and synthetic path completion.
    libs = S.available_constrained_decoding_libraries()
    checks["available_libraries"] = libs
    lp = S.ConstrainedSchemaLogitsProcessor(tokenizer, eos_token_ids=EOS_TOKEN_IDS)
    dummy_prompt = torch.tensor([[10, 11, 12]], dtype=torch.long)
    start_scores = lp(dummy_prompt, torch.zeros((1, len(tokenizer))))
    start_allowed = (start_scores[0].isfinite()).nonzero().squeeze(1).tolist()
    checks["start_allowed_count"] = len(start_allowed)
    checks["start_allowed_texts"] = [lp.tok_text[i] for i in start_allowed[:20]]
    checks["start_all_allowed_advance"] = all(
        fsm.advance_text(fsm.start, lp.tok_text[tid]) is not None for tid in start_allowed
    )
    invalid_token_id = tokenizer.convert_tokens_to_ids("A")
    checks["invalid_start_token_masked"] = bool(
        torch.isinf(start_scores[0, invalid_token_id]) and start_scores[0, invalid_token_id] < 0
    )

    lp.reset()
    target = valid_texts["array_2"]
    input_ids = dummy_prompt.clone()
    remaining = target
    steps = 0
    path_ok = True
    while remaining and steps < 250:
        scores = lp(input_ids, torch.zeros((1, len(tokenizer))))
        allowed = (scores[0].isfinite()).nonzero().squeeze(1).tolist()
        best = None
        for tid in allowed:
            text = lp.tok_text[tid]
            if text and remaining.startswith(text):
                if best is None or len(text) > len(best[1]):
                    best = (tid, text)
        if best is None:
            path_ok = False
            break
        tid, text = best
        input_ids = torch.cat([input_ids, torch.tensor([[tid]], dtype=torch.long)], dim=1)
        remaining = remaining[len(text):]
        steps += 1
    end_scores = lp(input_ids, torch.zeros((1, len(tokenizer)))) if path_ok else None
    end_allowed = (
        [i for i in EOS_TOKEN_IDS if end_scores[0, i].isfinite()] if end_scores is not None else []
    )
    checks["synthetic_path_completed_valid_array"] = bool(path_ok and remaining == "" and lp.state == fsm.done)
    checks["synthetic_path_steps"] = steps
    checks["eos_allowed_only_at_done"] = bool(
        end_scores is not None
        and sorted(end_allowed) == sorted(EOS_TOKEN_IDS)
        and len((end_scores[0].isfinite()).nonzero().squeeze(1).tolist()) == len(EOS_TOKEN_IDS)
    )
    checks["synthetic_path_mask_time_s"] = round(lp.mask_time_s, 4)

    # 2b) Token-budget-aware mask feasibility: arbitrary allowed choices must still
    # finish a strict-valid array within max_new_tokens (no truncation possible).
    budget = int(max_new_tokens)
    budget_ok = True
    budget_details = []
    for trial, mult in enumerate((7919, 104729, 15485863)):
        lp.reset()
        lp.max_new_tokens = budget
        inp = dummy_prompt.clone()
        text_parts = []
        finished_done = False
        for step in range(budget):
            out_scores = lp(inp, torch.zeros((1, len(tokenizer))))
            if lp.state == lp.fsm.done:
                finished_done = True
                break
            allowed = (out_scores[0].isfinite()).nonzero().squeeze(1).tolist()
            if not allowed:
                budget_ok = False
                break
            tid = allowed[(step * mult) % len(allowed)]
            if tid in EOS_TOKEN_IDS:
                finished_done = True
                break
            text_parts.append(lp.tok_text[tid])
            inp = torch.cat([inp, torch.tensor([[tid]], dtype=torch.long)], dim=1)
        candidate = "".join(text_parts)
        parse_ok = S.strict_parse_array(candidate)["strict_schema_pass"]
        budget_details.append({
            "trial": trial, "finished_done": bool(finished_done or parse_ok),
            "tokens_used": int(len(text_parts)), "parse_ok": bool(parse_ok),
            "state_done_at_check": bool(lp.state == lp.fsm.done), "error": lp.failed_closed_error,
        })
        if not (parse_ok and len(text_parts) <= budget):
            budget_ok = False
    checks["budget_forced_completion_valid"] = bool(budget_ok)
    checks["budget_forced_completion_details"] = budget_details
    checks["budget_forced_completion_max_new_tokens"] = budget

    # 2c) Token-budget feasibility for naturally closing at least two short events.
    sample_ev1 = make_valid_event("A", "observation", "短い日本語の発言です", "calm", 400, None)
    sample_ev2 = make_valid_event("B", "reply", "はい、そうですね", "happy", 500, "user")
    sample_two_event = json.dumps([sample_ev1, sample_ev2], ensure_ascii=False, separators=(",", ":"))
    sample_two_event_ids = tokenizer(sample_two_event, add_special_tokens=False)["input_ids"]
    checks["two_event_compact_sample_text"] = sample_two_event
    checks["two_event_compact_sample_tokens"] = int(len(sample_two_event_ids))
    checks["two_event_budget_feasible"] = bool(len(sample_two_event_ids) <= budget)

    # 3) Incremental parser fail-closed unit checks (exact schema, no fragment recovery).
    p = S.IncrementalJsonEventParser(container="array")
    evs = []
    for i in range(0, len(valid_texts["array_2"]), 3):
        evs += p.feed_text(valid_texts["array_2"][i:i + 3])
    evs += p.finish()
    checks["parser_valid_chunked_emits_2"] = len(evs) == 2 and not p.failed

    p = S.IncrementalJsonEventParser(container="array")
    trunc = valid_texts["array_2"][:-12]
    evs = p.feed_text(trunc)
    evs += p.finish()
    checks["parser_truncated_marks_failed_and_no_malformed"] = bool(
        p.failed and p.error_category == "malformed_or_truncated"
        and all(S.strict_schema_error(e) is None for e in evs)
    )

    p = S.IncrementalJsonEventParser(container="array")
    evs = p.feed_text(valid_texts["array_2"][:-8])
    canc = list(evs)
    p.cancel()
    canc += p.finish()
    checks["parser_cancel_fail_closed"] = bool(
        p.cancelled and p.failed and p.error_category == "cancelled"
        and all(S.strict_schema_error(e) is None for e in canc)
        and len(canc) <= 1
    )

    p = S.IncrementalJsonEventParser(container="array")
    bad_obj = json.dumps([{**ev1, "speaker": "Engawa"}], ensure_ascii=False, separators=(",", ":"))
    evs = p.feed_text(bad_obj) + p.finish()
    checks["parser_rejects_invalid_event_no_emit"] = bool(evs == [] and p.failed and p.invalid_objects == 1)

    failed = []
    for k in ("fsm_accepts_valid", "strict_parser_accepts_valid"):
        for sub, ok in checks[k].items():
            if not ok:
                failed.append(f"{k}.{sub}")
    for k in ("fsm_rejects_invalid", "strict_parser_rejects_invalid"):
        for sub, ok in checks[k].items():
            if not ok:
                failed.append(f"{k}.{sub}")
    bool_keys = [
        "start_all_allowed_advance", "invalid_start_token_masked",
        "synthetic_path_completed_valid_array", "eos_allowed_only_at_done",
        "parser_valid_chunked_emits_2", "parser_truncated_marks_failed_and_no_malformed",
        "parser_cancel_fail_closed", "parser_rejects_invalid_event_no_emit",
        "budget_forced_completion_valid", "two_event_budget_feasible",
    ]
    for k in bool_keys:
        if not checks.get(k):
            failed.append(k)
    checks["failed_checks"] = failed
    checks["all_checks_passed"] = len(failed) == 0
    checks["checked_jst"] = now_jst()
    checks["no_compatible_library_present"] = not any(libs.values())
    checks["fallback"] = "schema FSM over tokenizer vocabulary via transformers LogitsProcessor"
    return checks


def normalize_text(s: str) -> str:
    import re
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def example_mimicry_for_events(ctx: dict, events: list[dict]) -> dict:
    history_norm = {normalize_text(tx) for _, tx in ctx["history"] if tx}
    mimic = []
    for ev in events:
        tx = str(ev.get("text", ""))
        ntx = normalize_text(tx)
        reasons = []
        if ntx and ntx in history_norm:
            reasons.append("recent_history_copy")
        if tx in FORBIDDEN_EXAMPLE_LINES:
            reasons.append("forbidden_example_line")
        if any(m in tx for m in META_MARKERS):
            reasons.append("schema_meta_marker")
        if reasons:
            mimic.append({"text": tx, "reasons": reasons})
    return {"mimic_count": len(mimic), "event_count": len(events), "samples": mimic[:5]}


def analyze_raw_output(raw: str, ctx: dict) -> dict:
    info = S.strict_parse_array(raw)
    # Incremental strict fail-closed parsing in small chunks.
    p = S.IncrementalJsonEventParser(container="array")
    events = []
    for i in range(0, len(raw), 5):
        events += p.feed_text(raw[i:i + 5])
    events += p.finish()
    malformed_or_truncated = bool(
        info.get("malformed_or_truncated")
        or info.get("error_category") in ("wrong_container", "malformed_or_truncated")
    )
    mimic = example_mimicry_for_events(ctx, events)
    event_validity_denom = p.complete_objects_seen
    return {
        "strict_schema_pass": bool(info["strict_schema_pass"]),
        "strict_error": info.get("error"),
        "strict_error_category": info.get("error_category"),
        "strict_event_errors": info.get("event_errors", []),
        "malformed_or_truncated": malformed_or_truncated,
        "incremental_events_emitted": len(events),
        "incremental_complete_objects_seen": p.complete_objects_seen,
        "incremental_invalid_objects": p.invalid_objects,
        "incremental_malformed_objects": p.malformed_objects,
        "incremental_parse_failed": bool(p.failed),
        "incremental_error": p.error,
        "incremental_error_category": p.error_category,
        "incremental_array_closed": bool(p.array_closed),
        "emitted_events": events,
        "zero_events": len(events) == 0,
        "ge2_complete_events": len(events) >= 2,
        "ge2_complete_events_closed": len(events) >= 2 and bool(p.array_closed) and bool(p.completed_valid),
        "three_events_closed": len(events) == 3 and bool(p.array_closed) and bool(p.completed_valid),
        "event_validity_denom": event_validity_denom,
        "valid_events": sum(1 for e in events if S.strict_schema_error(e) is None),
        "event_text_tails": [
            {
                "index": i,
                "length": len(str(e.get("text", ""))),
                "tail5": str(e.get("text", ""))[-5:],
            }
            for i, e in enumerate(events)
        ],
        "example_mimicry": mimic,
    }


def percentile(values, p):
    if not values:
        return None
    vals = sorted(values)
    idx = min(len(vals) - 1, int(round((p / 100.0) * (len(vals) - 1))))
    return vals[idx]


def summarize_rows(rows: list[dict], arm: str) -> dict:
    arm_rows = [r for r in rows if r["arm"] == arm]
    n = len(arm_rows)
    if n == 0:
        return {"arm": arm, "calls": 0}
    strict_pass = sum(1 for r in arm_rows if r["strict_schema_pass"])
    zero_events = sum(1 for r in arm_rows if r["zero_events"])
    mal_trunc = sum(1 for r in arm_rows if r["malformed_or_truncated"])
    ge2 = sum(1 for r in arm_rows if r["ge2_complete_events"])
    ge2_closed = sum(1 for r in arm_rows if r["ge2_complete_events_closed"])
    three_closed = sum(1 for r in arm_rows if r["three_events_closed"])
    complete_seen = sum(r["incremental_complete_objects_seen"] for r in arm_rows)
    valid_emitted = sum(r["valid_events"] for r in arm_rows)
    total_emitted = sum(r["incremental_events_emitted"] for r in arm_rows)
    mimic_count = sum(r["example_mimicry"]["mimic_count"] for r in arm_rows)
    durations = [r["duration_ms"] for r in arm_rows]
    out_tokens = [r["output_tokens"] for r in arm_rows]
    prompt_tokens = [r["prompt_tokens"] for r in arm_rows]
    mask_ms = [r.get("grammar_mask_ms", 0.0) for r in arm_rows if arm == "constrained_schema_fsm"]
    mask_calls = [r.get("grammar_mask_calls", 0) for r in arm_rows if arm == "constrained_schema_fsm"]
    mask_tokens = [r.get("grammar_mask_time_s", 0.0) for r in arm_rows if arm == "constrained_schema_fsm"]
    event_counts = [r["incremental_events_emitted"] for r in arm_rows]
    from collections import Counter
    count_hist = dict(sorted(Counter(event_counts).items()))
    error_cats = Counter(str(r.get("strict_error_category")) for r in arm_rows if not r["strict_schema_pass"])
    parse_err_cats = Counter(str(r.get("incremental_error_category")) for r in arm_rows if r["incremental_parse_failed"])
    total_tokens = sum(out_tokens)
    total_gen_s = sum(durations) / 1000.0
    natural = sum(1 for r in arm_rows if r.get("natural_completion"))
    ge2_natural = sum(1 for r in arm_rows if r.get("ge2_natural_events"))
    hit_max = sum(1 for r in arm_rows if r["hit_max_new_tokens"])
    eos_false = sum(1 for r in arm_rows if not r["ended_with_eos"])
    budget_forced = sum(1 for r in arm_rows if r.get("budget_forced_truncation"))
    misclassified = sum(
        1 for r in arm_rows
        if ((not r["ended_with_eos"]) or r.get("budget_forced_truncation")) and r.get("natural_completion")
    )
    grammar_done_true = sum(1 for r in arm_rows if r.get("grammar_final_state_done") is True)
    confusion = {
        "strict_pass_natural_completion": sum(1 for r in arm_rows if r["strict_schema_pass"] and r.get("natural_completion")),
        "strict_pass_not_natural_completion": sum(1 for r in arm_rows if r["strict_schema_pass"] and not r.get("natural_completion")),
        "strict_fail_natural_completion": sum(1 for r in arm_rows if (not r["strict_schema_pass"]) and r.get("natural_completion")),
        "strict_fail_not_natural_completion": sum(1 for r in arm_rows if (not r["strict_schema_pass"]) and not r.get("natural_completion")),
    }
    return {
        "arm": arm,
        "calls": n,
        "strict_schema_pass_count": strict_pass,
        "call_strict_schema_pass_rate": round(strict_pass / n, 4),
        "natural_completion_count": natural,
        "natural_completion_rate": round(natural / n, 4),
        "calls_with_ge2_natural_events": ge2_natural,
        "calls_with_ge2_natural_events_rate": round(ge2_natural / n, 4),
        "strict_schema_vs_natural_completion_confusion": confusion,
        "zero_event_count": zero_events,
        "zero_event_rate": round(zero_events / n, 4),
        "malformed_or_truncation_count": mal_trunc,
        "malformed_or_truncation_rate": round(mal_trunc / n, 4),
        "hit_max_new_tokens_count": hit_max,
        "hit_max_new_tokens_rate": round(hit_max / n, 4),
        "ended_with_eos_false_count": eos_false,
        "ended_with_eos_false_rate": round(eos_false / n, 4),
        "budget_forced_truncation_count": budget_forced,
        "budget_forced_truncation_rate": round(budget_forced / n, 4),
        "misclassified_truncation_count": misclassified,
        "grammar_final_state_done_true_count": grammar_done_true,
        "grammar_final_state_done_true_rate": round(grammar_done_true / n, 4) if arm == "constrained_schema_fsm" else None,
        "calls_with_ge2_complete_valid_events": ge2,
        "calls_with_ge2_complete_valid_events_rate": round(ge2 / n, 4),
        "calls_with_ge2_complete_valid_events_closed": ge2_closed,
        "calls_with_ge2_complete_valid_events_closed_rate": round(ge2_closed / n, 4),
        "three_event_completion_count": three_closed,
        "three_event_completion_rate": round(three_closed / n, 4),
        "complete_event_objects_seen": complete_seen,
        "valid_events_emitted": valid_emitted,
        "total_events_emitted": total_emitted,
        "per_event_validity_rate": round(valid_emitted / complete_seen, 4) if complete_seen else None,
        "event_count_histogram": count_hist,
        "strict_failure_error_categories": dict(error_cats),
        "incremental_parse_error_categories": dict(parse_err_cats),
        "latency_ms": {
            "mean": round(statistics.mean(durations), 2),
            "median": round(statistics.median(durations), 2),
            "p95": round(percentile(durations, 95), 2),
            "min": round(min(durations), 2),
            "max": round(max(durations), 2),
            "total_s": round(sum(durations) / 1000.0, 2),
        },
        "prompt_tokens": {
            "mean": round(statistics.mean(prompt_tokens), 2),
            "min": min(prompt_tokens), "max": max(prompt_tokens),
        },
        "output_tokens": {
            "mean": round(statistics.mean(out_tokens), 2),
            "median": statistics.median(out_tokens),
            "p95": percentile(out_tokens, 95),
            "min": min(out_tokens), "max": max(out_tokens),
            "total": total_tokens,
        },
        "tokens_per_second": round(total_tokens / total_gen_s, 3) if total_gen_s > 0 else None,
        "eos_hit_count": sum(1 for r in arm_rows if r["ended_with_eos"]),
        "grammar_mask_overhead": ({
            "total_mask_time_s": round(sum(mask_tokens), 4),
            "mean_mask_ms_per_call": round(statistics.mean(mask_ms), 3) if mask_ms else 0.0,
            "total_mask_calls": sum(mask_calls),
            "mask_ms_per_generated_token": round(
                (sum(mask_tokens) * 1000.0) / max(1, total_tokens), 4
            ),
        } if arm == "constrained_schema_fsm" else {"not_applicable": True}),
        "example_mimicry_count": mimic_count,
        "example_mimicry_rate": round(mimic_count / total_emitted, 4) if total_emitted else None,
    }


def evaluate_gates(prereg: dict, arm_metrics: dict) -> dict:
    gates = {}
    specs = prereg.get("pre_registered_gates", {})
    for name, spec in specs.items():
        if not isinstance(spec, dict) or "metric" not in spec:
            raise SystemExit(f"unstructured gate spec not supported: {name}")
        arm = spec.get("arm", "constrained_schema_fsm")
        metric = spec["metric"]
        op = spec["op"]
        threshold = spec["threshold"]
        val = arm_metrics.get(arm, {}).get(metric)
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
            raise SystemExit(f"unknown gate op: {op}")
        gates[name] = {
            "passed": bool(passed),
            "arm": arm,
            "metric": metric,
            "op": op,
            "threshold": threshold,
            "value": val,
        }
    return gates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR))
    ap.add_argument("--prereg", default=str(PREREG_PATH))
    ap.add_argument("--prompt-manifest", default=str(PROMPT_MANIFEST_PATH))
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--out", default=str(RESULTS_PATH))
    ap.add_argument("--raw", default=str(RAW_PATH))
    ap.add_argument("--feasibility", default=str(FEASIBILITY_PATH))
    ap.add_argument("--max-wall-seconds", type=float, default=0.0)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--max-calls", type=int, default=0, help="0 = all preregistered calls (debug only)")
    args = ap.parse_args()

    prereg_path = Path(args.prereg)
    if not prereg_path.exists():
        raise SystemExit(f"pre-registration missing: {prereg_path}")
    prereg = json.loads(prereg_path.read_text(encoding="utf-8"))
    experiment_id = prereg.get("experiment_id")
    if not experiment_id:
        raise SystemExit("prereg experiment_id missing")
    if prereg.get("goal_id") != "G10":
        raise SystemExit("prereg goal_id must be G10")
    if not prereg.get("registered_before_model_execution"):
        raise SystemExit("prereg must be marked registered_before_model_execution")
    validate_unique_fresh()
    prereg_ctx_ids = prereg["contexts"]["ids"]
    contexts = get_contexts_by_ids(prereg_ctx_ids)
    pilot_ids = set(prereg.get("contexts", {}).get("development_pilot_used_ids", []))
    if pilot_ids & set(prereg_ctx_ids):
        raise SystemExit(f"prereg contexts overlap development pilot: {sorted(pilot_ids & set(prereg_ctx_ids))}")
    seeds = [int(s) for s in prereg["decoding"]["seeds"]]
    max_new_tokens = int(prereg["decoding"]["max_new_tokens"])
    do_sample = bool(prereg["decoding"].get("do_sample", DO_SAMPLE))
    temperature = float(prereg["decoding"].get("temperature", TEMPERATURE))
    top_p = float(prereg["decoding"].get("top_p", TOP_P))
    top_k = int(prereg["decoding"].get("top_k", TOP_K))
    repetition_penalty = float(prereg["decoding"].get("repetition_penalty", REPETITION_PENALTY))
    eos_token_ids = [int(x) for x in prereg["decoding"].get("eos_token_ids", EOS_TOKEN_IDS)]
    prereg_threads = int(prereg.get("model_plan", {}).get("torch_threads", TORCH_THREADS))
    threads = args.threads if args.threads > 0 else prereg_threads
    max_wall_seconds = (
        float(args.max_wall_seconds) if args.max_wall_seconds > 0
        else float(prereg.get("timebox_minutes_cpu_wall_clock", 30)) * 60.0
    )

    model_dir = Path(args.model_dir)
    if not (model_dir / "model.safetensors").exists():
        raise SystemExit(f"model weights missing at {model_dir}")

    # Import transformers/torch only after prereg validation; still no model load.
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, LogitsProcessorList

    torch.set_num_threads(threads)
    if torch.cuda.is_available():
        raise SystemExit("GPU unexpectedly visible; this experiment is CPU-only")
    tok = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)

    # Record/verify final prompt text, SHA-256 hashes and token counts BEFORE model execution.
    manifest = build_prompt_manifest(tok, contexts, experiment_id)
    manifest_path = Path(args.prompt_manifest)
    write_json(manifest_path, manifest)
    manifest_sha = sha256_file(manifest_path)
    expected_manifest_sha = prereg.get("prompt_manifest_file_sha256")
    if expected_manifest_sha and manifest_sha != expected_manifest_sha:
        raise SystemExit(f"prompt manifest sha256 mismatch: {manifest_sha} != {expected_manifest_sha}")
    expected_ctx_entries = {
        c["context_id"]: c for c in prereg.get("prompt_manifest", {}).get("contexts", [])
    }
    if expected_ctx_entries:
        for entry in manifest["contexts"]:
            exp = expected_ctx_entries.get(entry["context_id"])
            if not exp:
                raise SystemExit(f"prompt manifest context missing from prereg: {entry['context_id']}")
            if exp.get("prompt_hash") != entry["prompt_hash"] or int(exp.get("prompt_tokens", -1)) != entry["prompt_tokens"]:
                raise SystemExit(f"prompt manifest mismatch for {entry['context_id']}")

    print(f"[G10] prereg ok ({experiment_id} @ {prereg['registered_jst']}); prompt manifest sha={manifest_sha[:12]}; running decoder feasibility check", flush=True)
    feasibility = run_decoder_feasibility_check(tok, max_new_tokens=max_new_tokens)
    feasibility["prereg_path"] = str(prereg_path)
    feasibility["environment"] = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "torch": torch.__version__,
        "transformers": __import__("transformers").__version__,
        "cuda_available": bool(torch.cuda.is_available()),
    }
    write_json(Path(args.feasibility), feasibility)
    if not feasibility["all_checks_passed"]:
        raise SystemExit(f"decoder feasibility check failed: {feasibility['failed_checks']}")
    print(f"[G10] feasibility PASS: start_allowed={feasibility['start_allowed_count']} "
          f"path_steps={feasibility['synthetic_path_steps']} mask_time={feasibility['synthetic_path_mask_time_s']}s; "
          f"two_event_sample_tokens={feasibility.get('two_event_compact_sample_tokens')} budget={max_new_tokens}; "
          f"no compatible libs={feasibility['no_compatible_library_present']}", flush=True)

    write_json(EXACT_SCHEMA_PATH, {
        "schema": "engawa-a4-g10-exact-schema-v1",
        "event": S.EXACT_EVENT_SCHEMA,
        "array": S.EXACT_ARRAY_SCHEMA,
        "no_fragment_recovery": True,
        "no_parser_defaults": True,
        "constrained_decoder": "SchemaFsm over tokenizer vocabulary via transformers LogitsProcessor",
    })

    # Load cached 0.5B CPU float32 model.
    load_t0 = time.perf_counter()
    print(f"[G10] loading {MODEL_ID}@{MODEL_REVISION[:12]} CPU float32 threads={threads}", flush=True)
    model = AutoModelForCausalLM.from_pretrained(
        str(model_dir), local_files_only=True, dtype=torch.float32
    )
    model.eval()
    load_seconds = round(time.perf_counter() - load_t0, 2)
    print(f"[G10] model loaded in {load_seconds}s", flush=True)

    processor = S.ConstrainedSchemaLogitsProcessor(tok, eos_token_ids=eos_token_ids)
    warm_t0 = time.perf_counter()
    min_tokens_start = processor._min_tokens_to_done(processor.fsm.start)
    warm_min_tokens_seconds = round(time.perf_counter() - warm_t0, 3)
    print(f"[G10] decoder min-token warmup: min_tokens(start)={min_tokens_start} "
          f"in {warm_min_tokens_seconds}s", flush=True)

    # Resume support: read existing raw rows keyed by (arm, context, seed).
    existing_rows = []
    done_keys = set()
    if args.resume and Path(args.raw).exists():
        for line in Path(args.raw).read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                existing_rows.append(row)
                done_keys.add((row["arm"], row["context_id"], row["seed"]))
        print(f"[G10] resume: {len(existing_rows)} existing rows", flush=True)
    raw_f = Path(args.raw)
    raw_f.parent.mkdir(parents=True, exist_ok=True)
    raw_f.write_text("", encoding="utf-8") if not args.resume else None
    if args.resume:
        raw_f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in existing_rows), encoding="utf-8")

    total_planned = len(contexts) * len(seeds) * len(ARMS)
    calls_run = len(existing_rows)
    started_jst = now_jst()
    t_run_start = time.perf_counter()
    stop_reason = None
    timed_out = False

    with open(raw_f, "a", encoding="utf-8") as f:
        for ctx in contexts:
            messages = build_messages(ctx)
            prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
            for seed in seeds:
                for arm in ARMS:
                    key = (arm, ctx["id"], seed)
                    if key in done_keys:
                        continue
                    if args.max_calls and calls_run >= args.max_calls:
                        stop_reason = "max_calls"
                        break
                    if max_wall_seconds > 0 and (time.perf_counter() - t_run_start) >= max_wall_seconds:
                        stop_reason = "timebox_hard_stop"
                        timed_out = True
                        break
                    constrained = arm == "constrained_schema_fsm"
                    enc = tok([prompt], return_tensors="pt")
                    prompt_tokens = int(enc["input_ids"].shape[1])
                    torch.manual_seed(int(seed))
                    gen_kwargs = dict(
                        **enc,
                        max_new_tokens=max_new_tokens,
                        do_sample=do_sample,
                        temperature=temperature,
                        top_p=top_p,
                        top_k=top_k,
                        repetition_penalty=repetition_penalty,
                        eos_token_id=eos_token_ids,
                        pad_token_id=tok.pad_token_id,
                    )
                    if constrained:
                        processor.reset()
                        processor.max_new_tokens = max_new_tokens
                        gen_kwargs["logits_processor"] = LogitsProcessorList([processor])
                    t0 = time.perf_counter()
                    out = model.generate(**gen_kwargs)
                    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    gen_ids = out[0, prompt_tokens:]
                    output_token_ids = [int(x) for x in gen_ids.tolist()]
                    output_tokens = len(output_token_ids)
                    raw = tok.decode(gen_ids, skip_special_tokens=True)
                    ended_with_eos = bool(output_token_ids and output_token_ids[-1] in eos_token_ids)
                    hit_max = bool(output_tokens >= max_new_tokens and not ended_with_eos)
                    analysis = analyze_raw_output(raw, ctx)
                    if constrained:
                        grammar_final_state_done = bool(processor.state == processor.fsm.done)
                        budget_forced_truncation = bool(processor.budget_forced_truncation or hit_max)
                        budget_forced_details = list(processor.budget_forced_details)
                        budget_filtered_steps = int(processor.budget_filtered_steps)
                    else:
                        grammar_final_state_done = None
                        budget_forced_truncation = bool(hit_max)
                        budget_forced_details = []
                        budget_filtered_steps = 0
                    natural_completion = compute_natural_completion(
                        arm,
                        analysis["strict_schema_pass"],
                        ended_with_eos,
                        grammar_final_state_done,
                        budget_forced_truncation,
                    )
                    ge2_natural_events = bool(
                        natural_completion
                        and analysis["incremental_events_emitted"] >= 2
                        and analysis["incremental_array_closed"]
                    )
                    row = {
                        "call_index": calls_run + 1,
                        "experiment_id": experiment_id,
                        "arm": arm,
                        "context_id": ctx["id"],
                        "seed": int(seed),
                        "prompt_hash": prompt_hash,
                        "prompt_tokens": prompt_tokens,
                        "output_tokens": output_tokens,
                        "duration_ms": duration_ms,
                        "ended_with_eos": ended_with_eos,
                        "hit_max_new_tokens": hit_max,
                        "grammar_final_state_done": grammar_final_state_done,
                        "budget_forced_truncation": budget_forced_truncation,
                        "budget_forced_details": budget_forced_details,
                        "budget_filtered_steps": budget_filtered_steps,
                        "natural_completion": natural_completion,
                        "ge2_natural_events": ge2_natural_events,
                        "raw": raw,
                        "output_token_ids": output_token_ids,
                    }
                    if constrained:
                        row["grammar_mask_calls"] = int(processor.mask_calls)
                        row["grammar_mask_time_s"] = round(float(processor.mask_time_s), 5)
                        row["grammar_mask_ms"] = round(float(processor.mask_time_s) * 1000.0, 3)
                        row["grammar_states_visited"] = int(len(processor.states_seen))
                        row["grammar_cache_hits"] = int(processor.cache_hits)
                        row["grammar_failed_closed_error"] = processor.failed_closed_error
                    row.update(analysis)
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    f.flush()
                    existing_rows.append(row)
                    done_keys.add(key)
                    calls_run += 1
                    print(
                        f"[G10] {calls_run}/{total_planned} {arm} {ctx['id']} seed={seed} "
                        f"strict={analysis['strict_schema_pass']} natural={natural_completion} "
                        f"events={analysis['incremental_events_emitted']} eos={ended_with_eos} "
                        f"gdone={grammar_final_state_done} budget_forced={budget_forced_truncation} "
                        f"mal_trunc={analysis['malformed_or_truncated']} tok={output_tokens} "
                        f"dur={duration_ms:.0f}ms raw={raw[:70]!r}",
                        flush=True,
                    )
                if stop_reason:
                    break
            if stop_reason:
                break

    # Pairing integrity check.
    pairing_ok = True
    pairing_errors = []
    by_ctx_seed = {}
    for r in existing_rows:
        by_ctx_seed.setdefault((r["context_id"], r["seed"]), {})[r["arm"]] = r
    for ctx in contexts:
        for seed in seeds:
            pair = by_ctx_seed.get((ctx["id"], seed), {})
            if set(pair.keys()) != set(ARMS):
                pairing_ok = False
                pairing_errors.append(f"missing_pair:{ctx['id']}:{seed}")
                continue
            if pair[ARMS[0]]["prompt_hash"] != pair[ARMS[1]]["prompt_hash"]:
                pairing_ok = False
                pairing_errors.append(f"prompt_hash_mismatch:{ctx['id']}:{seed}")
            if pair[ARMS[0]]["prompt_tokens"] != pair[ARMS[1]]["prompt_tokens"]:
                pairing_ok = False
                pairing_errors.append(f"prompt_tokens_mismatch:{ctx['id']}:{seed}")

    arm_metrics = {arm: summarize_rows(existing_rows, arm) for arm in ARMS}
    base_m = arm_metrics["baseline_compact_schema_prompt"]
    cons_m = arm_metrics["constrained_schema_fsm"]
    gates = evaluate_gates(prereg, arm_metrics)
    all_gates = bool(gates) and all(g["passed"] for g in gates.values())
    complete_run = len(existing_rows) == total_planned
    all_primary = bool(all_gates and pairing_ok and feasibility["all_checks_passed"] and complete_run)
    try:
        rel_prereg = str(prereg_path.resolve().relative_to(STAGE.parent.parent.resolve())).replace("\\", "/")
    except Exception:
        rel_prereg = str(prereg_path)
    try:
        rel_manifest = str(manifest_path.resolve().relative_to(STAGE.parent.parent.resolve())).replace("\\", "/")
    except Exception:
        rel_manifest = str(manifest_path)
    results = {
        "schema": (
            "engawa-a4-g10-repair-results-v1"
            if experiment_id == "A4-G10-REPAIR-001"
            else "engawa-a4-g10-constrained-results-v1"
        ),
        "experiment_id": experiment_id,
        "goal_id": "G10",
        "generated_jst": now_jst(),
        "run_started_jst": started_jst,
        "run_elapsed_s": round(time.perf_counter() - t_run_start, 2),
        "evidence_label": "REAL local CPU execution of cached Qwen2.5-0.5B-Instruct (float32) schema-FSM constrained decoding vs paired unconstrained compact-schema prompt baseline; structural reliability mechanism test only",
        "preregistration": {
            "path": rel_prereg,
            "registered_jst": prereg["registered_jst"],
            "exists": True,
            "prereg_sha256": sha256_file(prereg_path),
        },
        "prompt_manifest": {
            "path": rel_manifest,
            "sha256": manifest_sha,
            "text_length_guidance": manifest["text_length_guidance"],
            "contexts": [
                {"context_id": c["context_id"], "prompt_hash": c["prompt_hash"], "prompt_tokens": c["prompt_tokens"]}
                for c in manifest["contexts"]
            ],
        },
        "natural_completion_definition": (
            "strict_schema_pass AND ended_with_eos AND "
            "(constrained_schema_fsm: grammar_final_state_done == true; baseline: grammar not applicable) "
            "AND NOT budget_forced_truncation"
        ),
        "decoder_feasibility": feasibility,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "torch": torch.__version__,
            "transformers": __import__("transformers").__version__,
            "cuda_available": bool(torch.cuda.is_available()),
            "gpu_used": False,
            "gpu_session": "none",
            "paid_api_usd": 0,
            "torch_threads": threads,
            "model_load_seconds": load_seconds,
            "model_local_dir": str(model_dir),
            "weights_sha256": sha256_file(model_dir / "model.safetensors"),
            "model_download_network": False,
            "registry_cache": "weights already cached; local_files_only=True",
            "decoder_warmup": {
                "min_tokens_to_done_from_start": min_tokens_start,
                "warmup_seconds": warm_min_tokens_seconds,
            },
        },
        "decoding": {
            "max_new_tokens": max_new_tokens,
            "do_sample": do_sample,
            "temperature": temperature,
            "top_p": top_p,
            "top_k": top_k,
            "repetition_penalty": repetition_penalty,
            "seeds": seeds,
            "eos_token_ids": eos_token_ids,
            "identical_prompts_across_arms": True,
            "prompt_hashes_equal_within_pairs": pairing_ok,
        },
        "paired_design": {
            "contexts": len(contexts),
            "seeds": len(seeds),
            "arms": ARMS,
            "calls_per_arm_expected": len(contexts) * len(seeds),
            "planned_calls_total": total_planned,
            "calls_completed_raw": len(existing_rows),
            "complete_run": complete_run,
            "stop_reason": stop_reason,
            "stopped_due_to_timebox": bool(timed_out),
            "pairing_ok": pairing_ok,
            "pairing_errors": pairing_errors[:20],
            "fresh_context_ids": [c["id"] for c in contexts],
            "contexts_with_user_message": sum(1 for c in contexts if c.get("user_message")),
        },
        "metrics": arm_metrics,
        "paired_contrast": {
            "strict_schema_pass_rate_delta_constrained_minus_baseline": round(
                cons_m["call_strict_schema_pass_rate"] - base_m["call_strict_schema_pass_rate"], 4
            ),
            "natural_completion_rate_delta": round(
                cons_m["natural_completion_rate"] - base_m["natural_completion_rate"], 4
            ),
            "calls_with_ge2_natural_events_rate_delta": round(
                cons_m["calls_with_ge2_natural_events_rate"] - base_m["calls_with_ge2_natural_events_rate"], 4
            ),
            "zero_event_rate_delta": round(
                cons_m["zero_event_rate"] - base_m["zero_event_rate"], 4
            ),
            "ge2_complete_events_rate_delta": round(
                cons_m["calls_with_ge2_complete_valid_events_rate"] - base_m["calls_with_ge2_complete_valid_events_rate"], 4
            ),
            "malformed_or_truncation_rate_delta": round(
                cons_m["malformed_or_truncation_rate"] - base_m["malformed_or_truncation_rate"], 4
            ),
            "hit_max_new_tokens_rate_delta": round(
                cons_m["hit_max_new_tokens_rate"] - base_m["hit_max_new_tokens_rate"], 4
            ),
            "ended_with_eos_false_rate_delta": round(
                cons_m["ended_with_eos_false_rate"] - base_m["ended_with_eos_false_rate"], 4
            ),
            "budget_forced_truncation_rate_delta": round(
                cons_m["budget_forced_truncation_rate"] - base_m["budget_forced_truncation_rate"], 4
            ),
            "mean_latency_ms_delta": round(
                cons_m["latency_ms"]["mean"] - base_m["latency_ms"]["mean"], 2
            ),
            "mean_output_tokens_delta": round(
                cons_m["output_tokens"]["mean"] - base_m["output_tokens"]["mean"], 2
            ),
        },
        "gates": gates,
        "all_primary_gates_passed": all_primary,
        "claim_eligible_pending_independent_audit": all_primary,
        "independent_audit_required": True,
        "achieved_claim": False,
        "achieved_claim_note": (
            "Runner never auto-sets achieved_claim. Any claim requires all pre-registered gates, "
            "a complete paired run, decoder feasibility, and independent read-only audit; these are "
            "structural results only and are not evaluated under G1 or as natural Japanese quality."
        ),
        "gpu_used": False,
        "gpu_session": "none",
        "paid_api_usd": 0,
    }
    write_json(Path(args.out), results)
    print("[G10] gates:", json.dumps({k: v["passed"] for k, v in gates.items()}, ensure_ascii=False),
          "all_primary=", results["all_primary_gates_passed"], flush=True)
    print(f"[G10] wrote {args.out} and {args.raw}", flush=True)


if __name__ == "__main__":
    main()
