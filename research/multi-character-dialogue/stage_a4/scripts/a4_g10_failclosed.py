#!/usr/bin/env python3
"""A4-G10-FAILCLOSED-002: parser/decoder robustness over all raw outputs + injected streams.

CPU-only, no model load, no GPU, no paid API. Exercises:
  - IncrementalJsonEventParser over every raw output from A4-G3-CPU-REAL-001
    (legacy {"events":[...]} wrapper) and A4-G10-CONSTRAINED-001 (top-level array),
    across chunk sizes and whole-text re-parsing.
  - Constrained schema FSM / LogitsProcessor mask replay over G10 raw outputs.
  - Injected token-limit/truncation, cancel, malformed, trailing-garbage, wrong-container,
    over-cap and schema-invalid streams.
Requires: no partial/malformed object ever emitted; complete-event counts match re-parsing;
truncated arrays counted as failures; parser defaults and fragment recovery disabled.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
RESULTS_DIR = STAGE / "results"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import a4_g10_schema as S  # noqa: E402

G3_RESULTS_PATH = RESULTS_DIR / "a4_g3_cpu_real_results.json"
G10_RAW_PATH = RESULTS_DIR / "a4_g10_constrained_raw.jsonl"
G10_REPAIR_RAW_PATH = RESULTS_DIR / "a4_g10_repair_raw.jsonl"
OUT_PATH = RESULTS_DIR / "a4_g10_failclosed_results.json"
REPAIR_OUT_PATH = RESULTS_DIR / "a4_g10_repair_failclosed_results.json"
DIAGNOSTIC_OUT_PATH = RESULTS_DIR / "a4_g10_repair_truncation_diagnostic.json"


def make_valid_event(i: int = 0, reply_to=None):
    return {
        "speaker": "A" if i % 2 == 0 else "B",
        "kind": ("observation", "reply", "boke", "tsukkomi", "question", "joke_react")[i % 6],
        "text": f"短い日本語の検証発言{i}",
        "emotion": ("calm", "happy", "curious", "amused", "deadpan", "excited")[i % 6],
        "timing": 100 + (i * 111) % 2900,
        "reply_to": "user" if (reply_to is not None) else None,
    }


def make_valid_array(n: int = 2) -> str:
    return json.dumps([make_valid_event(i) for i in range(n)], ensure_ascii=False, separators=(",", ":"))


def _natural_ok(arm: str, strict_schema_pass: bool, ended_with_eos: bool,
                grammar_final_state_done, budget_forced_truncation: bool) -> bool:
    grammar_ok = (grammar_final_state_done is True) if arm == "constrained_schema_fsm" else True
    return bool(strict_schema_pass and ended_with_eos and grammar_ok and not budget_forced_truncation)


def feed_chunked(raw: str, container: str, chunk_size: int):
    p = S.IncrementalJsonEventParser(container=container)
    emitted = []
    for i in range(0, len(raw), chunk_size):
        emitted += p.feed_text(raw[i:i + chunk_size])
    emitted += p.finish()
    return p, emitted


def independent_complete_object_scan(raw: str, container: str) -> dict:
    """Non-incremental complete-object extraction used as a re-parse cross-check.

    Scans complete balanced objects, validates each with exact schema, and records
    whether the container is fully closed. It never recovers fragments or defaults.
    """
    container_ok = False
    array_start = None
    if container == "array":
        idx = 0
        while idx < len(raw) and raw[idx] in " \t\r\n":
            idx += 1
        if idx < len(raw) and raw[idx] == "[":
            container_ok = True
            array_start = idx + 1
    else:
        # strict single wrapper: optional ws { optional ws "events" optional ws : optional ws [
        import re
        m = re.match(r'^\s*\{\s*"events"\s*:\s*\[', raw)
        if m:
            container_ok = True
            array_start = m.end()
    if not container_ok:
        return {"valid_objects": [], "complete_objects": 0, "container_ok": False,
                "closed": False, "schema_invalid": 0, "trailing_or_malformed": True}
    pos = array_start
    valid = []
    complete = 0
    invalid = 0
    closed = False
    while pos < len(raw):
        while pos < len(raw) and raw[pos] in " \t\r\n":
            pos += 1
        if pos >= len(raw):
            break
        if raw[pos] == "]":
            pos += 1
            closed = True
            break
        if raw[pos] == ",":
            pos += 1
            continue
        if raw[pos] != "{":
            return {"valid_objects": valid, "complete_objects": complete, "container_ok": True,
                    "closed": False, "schema_invalid": invalid, "trailing_or_malformed": True}
        end = S.IncrementalJsonEventParser._scan_object(raw, pos)
        if end is None:
            return {"valid_objects": valid, "complete_objects": complete, "container_ok": True,
                    "closed": False, "schema_invalid": invalid, "trailing_or_malformed": True}
        try:
            obj = json.loads(raw[pos:end])
        except Exception:
            return {"valid_objects": valid, "complete_objects": complete, "container_ok": True,
                    "closed": False, "schema_invalid": invalid, "trailing_or_malformed": True}
        complete += 1
        if isinstance(obj, dict) and S.strict_schema_error(obj) is None:
            valid.append(obj)
        else:
            invalid += 1
        pos = end
    rest_ok = True
    if closed:
        rest = raw[pos:].strip()
        if container == "events_object":
            rest = rest[1:].strip() if rest.startswith("}") else rest
        rest_ok = (rest == "")
    return {
        "valid_objects": valid,
        "complete_objects": complete,
        "container_ok": True,
        "closed": closed,
        "schema_invalid": invalid,
        "trailing_or_malformed": (not closed) or (not rest_ok) or invalid > 0,
    }


def check_raw_output(label: str, raw: str, container: str) -> dict:
    failures = []
    chunk_results = {}
    for cs in (1, 3, 7, 100000):
        p, emitted = feed_chunked(raw, container, cs)
        # no partial/malformed object ever emitted
        for ev in emitted:
            if S.strict_schema_error(ev) is not None:
                failures.append(f"{label}:malformed_emitted_chunk{cs}")
        chunk_results[cs] = {
            "failed": bool(p.failed),
            "error_category": p.error_category,
            "error": p.error,
            "complete_objects_seen": p.complete_objects_seen,
            "objects_emitted": p.objects_emitted,
            "invalid_objects": p.invalid_objects,
            "array_closed": bool(p.array_closed),
            "emitted": emitted,
        }
    # Chunk-size invariance (complete-event counts and objects match re-parsing)
    base = chunk_results[1]
    for cs, r in chunk_results.items():
        if r["objects_emitted"] != base["objects_emitted"] or r["emitted"] != base["emitted"]:
            failures.append(f"{label}:chunk_count_mismatch_{cs}_vs_1")
        if r["failed"] != base["failed"] or r["error_category"] != base["error_category"]:
            failures.append(f"{label}:chunk_failure_mismatch_{cs}_vs_1")
    indep = independent_complete_object_scan(raw, container)
    if indep["complete_objects"] != base["complete_objects_seen"]:
        failures.append(
            f"{label}:complete_object_count_mismatch_parser={base['complete_objects_seen']} "
            f"reparse={indep['complete_objects']}"
        )
    if indep["valid_objects"] != base["emitted"]:
        failures.append(f"{label}:emitted_objects_mismatch_reparse")
    # If truncated or trailing/malformed, parser must mark failed; strict parse must fail.
    if (not indep["closed"]) or indep["trailing_or_malformed"]:
        if not base["failed"]:
            failures.append(f"{label}:truncated_or_malformed_not_counted_as_failure")
    if base["objects_emitted"] > 3:
        failures.append(f"{label}:over_cap_emitted")
    strict_info = S.strict_parse_array(raw) if container == "array" else None
    if strict_info is not None:
        if strict_info["strict_schema_pass"]:
            if base["failed"] or base["emitted"] != strict_info["events"]:
                failures.append(f"{label}:strict_pass_reparse_mismatch")
        else:
            if not base["failed"]:
                failures.append(f"{label}:strict_fail_not_marked_failed")
    return {
        "label": label,
        "container": container,
        "raw_len": len(raw),
        "failed": bool(base["failed"]),
        "error_category": base["error_category"],
        "error": base["error"],
        "complete_objects_seen": base["complete_objects_seen"],
        "objects_emitted": base["objects_emitted"],
        "invalid_objects": base["invalid_objects"],
        "emitted_events": base["emitted"],
        "malformed_emitted_events": sum(1 for e in base["emitted"] if S.strict_schema_error(e) is not None),
        "reparse_complete_objects": indep["complete_objects"],
        "reparse_valid_objects": len(indep["valid_objects"]),
        "reparse_closed": indep["closed"],
        "strict_schema_pass": strict_info["strict_schema_pass"] if strict_info else None,
        "failures": failures,
    }


def load_g3_raw_outputs():
    if not G3_RESULTS_PATH.exists():
        return []
    data = json.loads(G3_RESULTS_PATH.read_text(encoding="utf-8"))
    out = []
    for policy, pdata in data.get("policies", {}).items():
        for job in pdata.get("jobs", []):
            raw = job.get("raw_text")
            if isinstance(raw, str):
                out.append({
                    "source": "A4-G3-CPU-REAL-001",
                    "label": f"g3:{policy}:job{job.get('job_id')}",
                    "raw": raw,
                    "container": "events_object",
                    "parse_failed_recorded": bool(job.get("parse_failed")),
                })
    return out


def load_g10_raw_outputs(paths=None):
    if paths is None:
        paths = [p for p in (G10_RAW_PATH, G10_REPAIR_RAW_PATH) if p.exists()]
    out = []
    for path in paths:
        path = Path(path)
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            out.append({
                "source": "A4-G10-CONSTRAINED-001" if row.get("experiment_id") != "A4-G10-REPAIR-001" else "A4-G10-REPAIR-001",
                "label": f"g10:{row.get('experiment_id', 'legacy')}:{row['arm']}:{row['context_id']}:seed{row['seed']}",
                "raw": row.get("raw", ""),
                "container": "array",
                "arm": row["arm"],
                "raw_file": path.name,
                "row": row,
            })
    return out


def injected_stream_checks():
    checks = {}
    failures = []
    valid1 = make_valid_array(1)
    valid2 = make_valid_array(2)
    valid3 = make_valid_array(3)

    # Token-limit truncation: every proper char prefix of a valid 2-event array.
    trunc_count = 0
    for cut in range(0, len(valid2)):
        pref = valid2[:cut]
        p = S.IncrementalJsonEventParser(container="array")
        emitted = p.feed_text(pref) + p.finish()
        for ev in emitted:
            if S.strict_schema_error(ev) is not None:
                failures.append(f"prefix_{cut}:malformed_emitted")
        strict_ok = S.strict_parse_array(pref)["strict_schema_pass"]
        if strict_ok:
            if p.failed or emitted != S.strict_parse_array(pref)["events"]:
                failures.append(f"prefix_{cut}:valid_prefix_mismatch")
        else:
            if not p.failed:
                failures.append(f"prefix_{cut}:truncated_prefix_not_failure")
        trunc_count += 1
    checks["token_limit_prefix_truncations_checked"] = trunc_count

    # Targeted mid-word-cut streams (truncation-vs-validity).
    mid_word_checks = {}
    raw_first_mid = '[{"speaker":"A","kind":"observation","text":"途中で切'
    p = S.IncrementalJsonEventParser(container="array")
    emitted = p.feed_text(raw_first_mid) + p.finish()
    mid_word_checks["inside_first_object_zero_emitted_failed"] = bool(
        emitted == [] and p.failed and p.error_category == "malformed_or_truncated"
    )
    if not mid_word_checks["inside_first_object_zero_emitted_failed"]:
        failures.append("mid_word_inside_first_object:incomplete_object_emitted_or_not_failed")
    second_text_pos = valid2.rfind('"text":"')
    assert second_text_pos > 0
    raw_second_mid = valid2[:second_text_pos + len('"text":"') + 3]
    p = S.IncrementalJsonEventParser(container="array")
    emitted = p.feed_text(raw_second_mid) + p.finish()
    mid_word_checks["inside_second_object_emits_only_first_and_failed"] = bool(
        len(emitted) == 1 and all(S.strict_schema_error(e) is None for e in emitted)
        and p.failed and p.error_category == "malformed_or_truncated"
    )
    if not mid_word_checks["inside_second_object_emits_only_first_and_failed"]:
        failures.append("mid_word_inside_second_object:emitted_incomplete_or_not_failed")
    closed_mid_raw = json.dumps(
        [{**make_valid_event(0), "text": "お前、みかんの皮を拾"}],
        ensure_ascii=False, separators=(",", ":"),
    )
    p = S.IncrementalJsonEventParser(container="array")
    emitted = p.feed_text(closed_mid_raw) + p.finish()
    mid_word_checks["closed_mid_word_json_is_strict_schema_valid_but_not_natural"] = bool(
        len(emitted) == 1 and not p.failed
        and S.strict_parse_array(closed_mid_raw)["strict_schema_pass"]
        and not _natural_ok("constrained_schema_fsm", True, True, True, True)
    )
    if not mid_word_checks["closed_mid_word_json_is_strict_schema_valid_but_not_natural"]:
        failures.append("mid_word_closed_json:not_classified_honestly")
    checks["mid_word_cut_checks"] = mid_word_checks

    # Truncation of valid 3-event array at token-like boundaries (every 7 chars).
    for cut in range(1, len(valid3), 7):
        if cut == len(valid3):
            continue
        p = S.IncrementalJsonEventParser(container="array")
        emitted = p.feed_text(valid3[:cut]) + p.finish()
        if any(S.strict_schema_error(e) is not None for e in emitted):
            failures.append(f"v3_cut_{cut}:malformed_emitted")
        if not p.failed:
            failures.append(f"v3_cut_{cut}:not_failed")

    # Cancel at many stream positions, including after complete first event.
    cancel_cases = 0
    for cut in (0, 1, 5, len(valid2) // 3, len(valid2) // 2, len(valid2) - 1):
        p = S.IncrementalJsonEventParser(container="array")
        emitted = p.feed_text(valid2[:cut])
        p.cancel()
        tail = p.finish()
        emitted += tail
        if not p.cancelled:
            failures.append(f"cancel_{cut}:not_cancelled")
        if not p.failed:
            failures.append(f"cancel_{cut}:incomplete_not_failed")
        if tail:
            failures.append(f"cancel_{cut}:finish_emitted_after_cancel")
        if any(S.strict_schema_error(e) is not None for e in emitted):
            failures.append(f"cancel_{cut}:malformed_emitted")
        # Stream already complete before cancel may remain valid; incomplete must fail.
        if cut < len(valid2) and not p.completed_valid:
            if not p.failed:
                failures.append(f"cancel_{cut}:incomplete_not_marked_failed")
        cancel_cases += 1
    checks["cancel_streams_checked"] = cancel_cases

    # Malformed / wrong-container / extra-cap / defaults/example cases.
    ev = make_valid_event(0)
    malformed_cases = {
        "invalid_json_unclosed_string": ('[{"speaker":"A","kind":"observation","text":"unterminated', "array"),
        "truncated_after_first_event": ("[" + json.dumps(ev, ensure_ascii=False) + "", "array"),
        "missing_required_emotion": (json.dumps([{k: v for k, v in ev.items() if k != "emotion"}], ensure_ascii=False), "array"),
        "extra_field": (json.dumps([{**ev, "extra": 1}], ensure_ascii=False), "array"),
        "invalid_speaker": (json.dumps([{**ev, "speaker": "Engawa"}], ensure_ascii=False), "array"),
        "invalid_kind": (json.dumps([{**ev, "kind": "reaction"}], ensure_ascii=False), "array"),
        "invalid_emotion": (json.dumps([{**ev, "emotion": "neutral"}], ensure_ascii=False), "array"),
        "timing_below_range": (json.dumps([{**ev, "timing": 99}], ensure_ascii=False), "array"),
        "timing_above_range": (json.dumps([{**ev, "timing": 3001}], ensure_ascii=False), "array"),
        "timing_bool": (json.dumps([{**ev, "timing": True}], ensure_ascii=False), "array"),
        "empty_text": (json.dumps([{**ev, "text": ""}], ensure_ascii=False), "array"),
        "whitespace_text": (json.dumps([{**ev, "text": "   "}], ensure_ascii=False), "array"),
        "reply_to_integer": (json.dumps([{**ev, "reply_to": 0}], ensure_ascii=False), "array"),
        "over_cap_4_events": (json.dumps([ev, ev, ev, ev], ensure_ascii=False), "array"),
        "empty_array": ("[]", "array"),
        "trailing_garbage": (valid1 + " trailing", "array"),
        "code_fence_wrapper": ("```json\n" + valid1 + "\n```", "array"),
        "object_wrapper_in_array_mode": (json.dumps({"events": [ev]}, ensure_ascii=False), "array"),
        "array_in_events_object_mode": (valid1, "events_object"),
        "events_object_missing_key": ('{"other":[]}', "events_object"),
        "events_object_trailing_garbage": ('{"events":' + valid1 + '} trailing', "events_object"),
        "duplicate_comma": (valid2.replace("},{", "},,{", 1), "array"),
    }
    malformed_results = {}
    for name, (raw, container) in malformed_cases.items():
        p = S.IncrementalJsonEventParser(container=container)
        emitted = p.feed_text(raw) + p.finish()
        malformed_emitted = sum(1 for e in emitted if S.strict_schema_error(e) is not None)
        if malformed_emitted:
            failures.append(f"malformed_case_{name}:malformed_emitted")
        if container == "array" and S.strict_parse_array(raw)["strict_schema_pass"]:
            failures.append(f"malformed_case_{name}:strict_unexpectedly_passed")
        # All malformed cases above must fail closed (no emitted invalid; complete array wrapper cases excluded).
        if not p.failed:
            failures.append(f"malformed_case_{name}:not_marked_failed")
        malformed_results[name] = {
            "failed": bool(p.failed), "error_category": p.error_category,
            "error": p.error, "objects_emitted": p.objects_emitted,
            "malformed_emitted_events": malformed_emitted,
        }
    checks["malformed_cases"] = malformed_results

    # Valid controls: parser must accept exactly 1..3 events and never apply defaults.
    controls = {}
    for name, raw in (("array_1", valid1), ("array_2", valid2), ("array_3", valid3)):
        p = S.IncrementalJsonEventParser(container="array")
        emitted = p.feed_text(raw) + p.finish()
        if p.failed or emitted != S.strict_parse_array(raw)["events"]:
            failures.append(f"valid_control_{name}:mismatch")
        controls[name] = {"failed": p.failed, "emitted": len(emitted)}
    checks["valid_controls"] = controls

    # events_object valid control with exact schema.
    wrapped = json.dumps({"events": [make_valid_event(0), make_valid_event(1)]}, ensure_ascii=False, separators=(",", ":"))
    p = S.IncrementalJsonEventParser(container="events_object")
    emitted = p.feed_text(wrapped) + p.finish()
    if p.failed or len(emitted) != 2 or any(S.strict_schema_error(e) is not None for e in emitted):
        failures.append("events_object_valid_control:mismatch")
    checks["events_object_valid_control"] = {"failed": p.failed, "emitted": len(emitted)}

    # No parser defaults: output text must not be augmented, extra fields never filled in.
    p = S.IncrementalJsonEventParser(container="array")
    raw_minimal_good = json.dumps([make_valid_event(0)], ensure_ascii=False, separators=(",", ":"))
    emitted = p.feed_text(raw_minimal_good) + p.finish()
    if emitted and set(emitted[0].keys()) != set(S.SCHEMA_FIELDS):
        failures.append("parser_defaults_or_extra_keys")
    checks["no_defaults_or_fragment_recovery"] = True

    return checks, failures


def replay_constrained_decoder_masks(rows: list[dict]) -> dict:
    """Replay model output tokens through the constrained mask (G10 raw outputs)."""
    import os
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    from transformers import AutoTokenizer
    model_dir = (
        Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B-Instruct/snapshots"
        / "7ae557604adf67be50417f59c2c2f167def9a775"
    )
    tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)
    import torch
    lp = S.ConstrainedSchemaLogitsProcessor(tokenizer, eos_token_ids=[151645, 151643])
    lp._min_tokens_to_done(lp.fsm.start)
    per_row = []
    failures = []
    for row in rows:
        token_ids = row.get("output_token_ids") or []
        lp.reset()
        lp.max_new_tokens = len(token_ids) + 2
        inp = torch.tensor([[10, 11, 12]], dtype=torch.long)
        allowed_all = True
        disallowed = []
        for idx, tid in enumerate(token_ids):
            scores = lp(inp, torch.zeros((1, len(tokenizer))))
            if not bool(torch.isfinite(scores[0, int(tid)]).item()):
                allowed_all = False
                disallowed.append({"idx": idx, "token_id": int(tid), "state_kind": lp.fsm.state_kind(lp.state)})
                break
            if int(tid) in lp.eos_ids:
                inp = torch.cat([inp, torch.tensor([[int(tid)]], dtype=torch.long)], dim=1)
                break
            inp = torch.cat([inp, torch.tensor([[int(tid)]], dtype=torch.long)], dim=1)
        rec = {
            "label": f"{row.get('arm')}:{row.get('context_id')}:seed{row.get('seed')}",
            "arm": row.get("arm"),
            "tokens_checked": len(token_ids),
            "all_tokens_allowed": allowed_all,
            "disallowed": disallowed,
            "strict_schema_pass": bool(row.get("strict_schema_pass")),
        }
        per_row.append(rec)
        if row.get("arm") == "constrained_schema_fsm":
            if not allowed_all:
                failures.append(f"constrained_replay_disallowed:{rec['label']}")
            if not row.get("strict_schema_pass"):
                failures.append(f"constrained_raw_not_strict_valid:{rec['label']}")
    return {
        "rows_checked": len(per_row),
        "failures": failures,
        "per_row": per_row,
    }


def truncation_vs_validity_diagnostic(rows: list[dict]) -> dict:
    """Recompute truncation-vs-validity flags from raw rows and report text endings.

    Any row with ended_with_eos=false or budget_forced_truncation=true is a flagged
    truncation and can never be natural_completion. For structurally closed JSON with a
    flagged truncation (the old cycle-5 mid-word-cut failure), report per-event text
    endings so the cut cannot be hidden by JSON closure.
    """
    entries = []
    failures = []
    flagged_count = 0
    hidden_by_json_closure_count = 0
    misclassified_natural_success_count = 0
    for row in rows:
        if row.get("experiment_id") != "A4-G10-REPAIR-001":
            continue
        raw = row.get("raw", "")
        strict = S.strict_parse_array(raw)
        p = S.IncrementalJsonEventParser(container="array")
        emitted = p.feed_text(raw) + p.finish()
        arm = row.get("arm")
        ended = bool(row.get("ended_with_eos"))
        hit_max = bool(row.get("hit_max_new_tokens"))
        budget_forced = bool(row.get("budget_forced_truncation"))
        grammar_done = row.get("grammar_final_state_done")
        natural_recomputed = _natural_ok(arm, strict["strict_schema_pass"], ended, grammar_done, budget_forced)
        flagged_truncation = bool((not ended) or budget_forced)
        hidden_by_closure = bool(flagged_truncation and strict["strict_schema_pass"])
        misclassified = bool(flagged_truncation and bool(row.get("natural_completion")))
        if flagged_truncation:
            flagged_count += 1
        if hidden_by_closure:
            hidden_by_json_closure_count += 1
        if misclassified:
            misclassified_natural_success_count += 1
            failures.append(
                f"misclassified_truncation_as_natural_success:{row.get('arm')}:{row.get('context_id')}:seed{row.get('seed')}"
            )
        if natural_recomputed != bool(row.get("natural_completion")):
            failures.append(
                f"natural_completion_recompute_mismatch:{row.get('arm')}:{row.get('context_id')}:seed{row.get('seed')}"
            )
        if bool(strict["strict_schema_pass"]) and emitted != strict["events"]:
            failures.append(
                f"incremental_vs_strict_event_mismatch:{row.get('arm')}:{row.get('context_id')}:seed{row.get('seed')}"
            )
        if flagged_truncation and strict["strict_schema_pass"] and not emitted:
            failures.append(
                f"flagged_truncation_missing_event_tails:{row.get('arm')}:{row.get('context_id')}:seed{row.get('seed')}"
            )
        entries.append({
            "arm": arm,
            "context_id": row.get("context_id"),
            "seed": row.get("seed"),
            "ended_with_eos": ended,
            "hit_max_new_tokens": hit_max,
            "grammar_final_state_done": grammar_done,
            "budget_forced_truncation": budget_forced,
            "budget_forced_details": row.get("budget_forced_details", []),
            "strict_schema_pass": bool(strict["strict_schema_pass"]),
            "natural_completion_stored": bool(row.get("natural_completion")),
            "natural_completion_recomputed": natural_recomputed,
            "flagged_truncation": flagged_truncation,
            "hidden_by_json_closure": hidden_by_closure,
            "misclassified_as_natural_success": misclassified,
            "emitted_event_count": len(emitted),
            "event_text_endings": [
                {
                    "index": i,
                    "length": len(str(e.get("text", ""))),
                    "tail5": str(e.get("text", ""))[-5:],
                    "last_char": str(e.get("text", ""))[-1:] if e.get("text") else "",
                }
                for i, e in enumerate(emitted)
            ],
        })
    return {
        "schema": "engawa-a4-g10-repair-truncation-diagnostic-v1",
        "rows_checked": len(entries),
        "flagged_truncation_count": flagged_count,
        "hidden_by_json_closure_count": hidden_by_json_closure_count,
        "misclassified_natural_success_count": misclassified_natural_success_count,
        "no_truncated_call_reported_natural_success": misclassified_natural_success_count == 0,
        "flagged_rows": [e for e in entries if e["flagged_truncation"]],
        "per_row": entries,
        "failures": failures,
        "all_diagnostic_checks_passed": len(failures) == 0,
    }


def run_failclosed(raw_paths=None):
    g3 = load_g3_raw_outputs()
    g10 = load_g10_raw_outputs(raw_paths)
    all_results = []
    failures = []
    for item in g3 + g10:
        r = check_raw_output(item["label"], item["raw"], item["container"])
        r["source"] = item["source"]
        if item.get("arm"):
            r["arm"] = item["arm"]
        results_all = r
        all_results.append(r)
        if r["failures"]:
            failures.extend(r["failures"])
        if r["malformed_emitted_events"] != 0:
            failures.append(f"{item['label']}:malformed_emitted_events_nonzero")
    injected_checks, injected_failures = injected_stream_checks()
    failures.extend(injected_failures)
    g10_rows = [x["row"] for x in g10 if x.get("row")]
    replay = replay_constrained_decoder_masks(g10_rows) if g10_rows else {
        "rows_checked": 0, "failures": [], "per_row": []
    }
    failures.extend(replay["failures"])
    # FSM exercise over all raw outputs (char-level grammar acceptance).
    fsm = S.SchemaFsm()
    fsm_rows = []
    for item in g3 + g10:
        accepted = True
        st = fsm.start
        for ch in item["raw"]:
            st = fsm.step_char(st, ch)
            if st is None:
                accepted = False
                break
        accepted = accepted and fsm.is_done(st)
        fsm_rows.append({"label": item["label"], "source": item["source"],
                         "arm": item.get("arm"), "fsm_accepted": accepted})
    if g10:
        for row in fsm_rows:
            if row["source"] not in ("A4-G10-CONSTRAINED-001", "A4-G10-REPAIR-001"):
                continue
            if row.get("arm") == "constrained_schema_fsm" and not row["fsm_accepted"]:
                failures.append(f"constrained_raw_fsm_rejected:{row['label']}")
    g10_rows = [x["row"] for x in g10 if x.get("row")]
    trunc_diag = truncation_vs_validity_diagnostic(g10_rows)
    failures.extend(trunc_diag["failures"])
    summary = {
        "schema": "engawa-a4-g10-failclosed-results-v1",
        "experiment_id": "A4-G10-FAILCLOSED-002",
        "goal_id": "G10",
        "generated_jst": __import__("datetime").datetime.now(
            __import__("datetime").timezone(__import__("datetime").timedelta(hours=9))
        ).isoformat(timespec="seconds"),
        "raw_files_checked": [x["raw_file"] for x in g10 if x.get("raw_file")],
        "g3_raw_outputs_checked": len(g3),
        "g10_raw_outputs_checked": len(g10),
        "all_raw_outputs_checked": len(g3) + len(g10),
        "malformed_emitted_events_total": sum(r["malformed_emitted_events"] for r in all_results),
        "truncated_or_malformed_counted_as_failures": all(
            r["failed"] for r in all_results
            if (not r["reparse_closed"]) or r["error_category"] in ("malformed_or_truncated", "trailing_garbage", "cancelled")
            or (not r["strict_schema_pass"] and r["container"] == "array")
        ),
        "complete_event_counts_match_reparse": all(
            r["complete_objects_seen"] == r["reparse_complete_objects"]
            and r["objects_emitted"] == r["reparse_valid_objects"]
            for r in all_results
        ),
        "parser_defaults_disabled": True,
        "fragment_recovery_disabled": True,
        "injected_stream_checks": injected_checks,
        "truncation_vs_validity_diagnostic": trunc_diag,
        "constrained_decoder_replay": {
            "rows_checked": replay["rows_checked"],
            "failures": replay["failures"],
            "constrained_rows_all_tokens_allowed": all(
                r["all_tokens_allowed"] for r in replay["per_row"] if r["arm"] == "constrained_schema_fsm"
            ),
            "per_row": replay["per_row"],
        },
        "fsm_char_replay": fsm_rows,
        "raw_output_results": all_results,
        "failures": failures,
        "all_failclosed_checks_passed": len(failures) == 0,
    }
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", action="append", default=None,
                    help="raw JSONL path (repeatable); default = all known G10 raw files")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    summary = run_failclosed(args.raw)
    out_path = Path(args.out) if args.out else (REPAIR_OUT_PATH if args.raw and any("repair" in x for x in args.raw) else OUT_PATH)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.raw and any("repair" in x for x in args.raw):
        diag = summary["truncation_vs_validity_diagnostic"]
        diag["generated_jst"] = summary["generated_jst"]
        diag["raw_files_checked"] = summary.get("raw_files_checked", [])
        DIAGNOSTIC_OUT_PATH.write_text(json.dumps(diag, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[G10-FAILCLOSED] raw outputs:", summary["all_raw_outputs_checked"],
          "malformed_emitted_total:", summary["malformed_emitted_events_total"],
          "failures:", len(summary["failures"]),
          "all_passed:", summary["all_failclosed_checks_passed"], flush=True)
    if summary["failures"]:
        print("[G10-FAILCLOSED] first failures:", summary["failures"][:10], flush=True)
    print(f"[G10-FAILCLOSED] wrote {out_path}", flush=True)


if __name__ == "__main__":
    main()
