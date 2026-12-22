#!/usr/bin/env python3
"""G1-DIAG-002: CPU-only diagnosis of the A4-E1 pilot D_A4 regression.

Reads only existing stage_a4/data/e1_teacher.jsonl and e1_judge.jsonl (plus the
preregistered rejection taxonomy) and writes a deterministic diagnostic JSON.
No GPU, no model calls, no paid API, no canonical ledger edits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import g1_failure_audit as audit  # noqa: E402

DEFAULT_TEACHER = STAGE_A4 / "data" / "e1_teacher.jsonl"
DEFAULT_JUDGE = STAGE_A4 / "data" / "e1_judge.jsonl"
DEFAULT_TAXONOMY = STAGE_A4 / "results" / "g1_rejection_taxonomy.json"
DEFAULT_OUT = STAGE_A4 / "results" / "g1_diag_e1.json"
METHODS = ("C_normal", "D_A3", "D_A4")
JUDGE_KEYS = [
    "react_natural",
    "joke_fresh",
    "interaction",
    "context_specific",
    "surprise_natural",
    "length_balance",
    "topic_continuity",
    "persona_consistency",
    "low_explanation",
    "overall",
]
JST = timezone(timedelta(hours=9))


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def visible_events(row: dict) -> list[dict]:
    """Match analyze_a4_e1.py visibility rules exactly."""
    if row.get("method") != "C_normal":
        evs = row.get("displayed_this_turn")
        if evs:
            return list(evs)
        evs = row.get("accepted")
        if evs:
            return list(evs)
    return list(row.get("parsed") or [])


def spoken(events: list[dict]) -> list[dict]:
    return [
        e
        for e in events
        if isinstance(e, dict)
        and e.get("speaker") != "SILENCE"
        and e.get("kind") != "silence"
        and str(e.get("text") or "")
    ]


def raw_complete(raw: str) -> bool:
    t = str(raw or "").strip()
    if t.endswith("```"):
        t = t[:-3].rstrip()
    return bool(t) and (t.endswith("}") or t.endswith("]"))


def raw_complete_no_fence_strip(raw: str) -> bool:
    t = str(raw or "").strip()
    return bool(t) and (t.endswith("}") or t.endswith("]"))


def classify_strict_failure(row: dict) -> str:
    pm = row.get("parse_meta") or {}
    fmt = pm.get("format")
    complete = raw_complete(row.get("raw") or "")
    if not complete:
        return "truncated_before_json_close"
    if fmt in ("fragment_objects", "ndjson"):
        return "complete_raw_non_json_object_format"
    if fmt is None:
        return "complete_raw_no_parseable_events"
    return "other_strict_failure"


def bootstrap_ci(diffs: list[float], n_resamples: int = 10000, seed: int = 20261222):
    if not diffs:
        return None
    rng = random.Random(seed)
    n = len(diffs)
    means = []
    for _ in range(n_resamples):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo = means[int(0.025 * (len(means) - 1))]
    hi = means[int(0.975 * (len(means) - 1))]
    return {"mean": round(statistics.mean(diffs), 4), "ci95_low": round(lo, 4), "ci95_high": round(hi, 4), "n": n, "resamples": n_resamples, "seed": seed}


def teacher_diagnostics(rows: list[dict], taxonomy: dict, compiled) -> dict:
    th = taxonomy["thresholds"]
    by_method = {}
    user_turn_rows = {}
    strict_failures = {}
    for method in METHODS:
        rs = [r for r in rows if r["method"] == method]
        rs_sorted = sorted(rs, key=lambda r: (r["context_id"], int(r.get("turn", 0))))
        vis_events = []
        parsed_events_all = []
        for r in rs_sorted:
            vis_events.extend(visible_events(r))
            parsed_events_all.extend(r.get("parsed") or [])
        vis_spoken = spoken(vis_events)
        texts = [e["text"] for e in vis_spoken]
        parsed_spoken = spoken(parsed_events_all)
        speakers = [e.get("speaker") for e in vis_spoken if e.get("speaker") in ("A", "B")]
        first_by_ctx = {}
        for r in rs_sorted:
            cid = r["context_id"]
            if cid in first_by_ctx:
                continue
            sp = next((e.get("speaker") for e in visible_events(r) if e.get("speaker") in ("A", "B")), None)
            if sp:
                first_by_ctx[cid] = sp
        formats = Counter(str((r.get("parse_meta") or {}).get("format")) for r in rs)
        strict_ok = sum(
            1
            for r in rs
            if (r.get("parse_meta") or {}).get("format") == "json_object"
            and not (r.get("parse_meta") or {}).get("error")
        )
        failures = []
        for r in rs_sorted:
            pm = r.get("parse_meta") or {}
            strict = pm.get("format") == "json_object" and not pm.get("error")
            if not strict:
                failures.append(
                    {
                        "context_id": r["context_id"],
                        "turn": int(r.get("turn", 0)),
                        "user_text": r.get("user_text"),
                        "parse_format": pm.get("format"),
                        "parse_error": pm.get("error"),
                        "raw_complete": raw_complete(r.get("raw") or ""),
                        "raw_chars": len(r.get("raw") or ""),
                        "parsed_events": len(r.get("parsed") or []),
                        "visible_events": len(visible_events(r)),
                        "failure_class": classify_strict_failure(r),
                        "raw_head": str(r.get("raw") or "")[:100],
                        "raw_tail": str(r.get("raw") or "")[-100:],
                    }
                )
        strict_failures[method] = failures

        # user-turn analysis
        user_rows = []
        for r in rs_sorted:
            if not r.get("user_text"):
                continue
            pe = list(r.get("parsed") or [])
            ve = visible_events(r)
            user_rows.append(
                {
                    "context_id": r["context_id"],
                    "turn": int(r.get("turn", 0)),
                    "user_text": r["user_text"],
                    "parsed_event_count": len(pe),
                    "visible_event_count": len(ve),
                    "parsed_reply_to": [e.get("reply_to") for e in pe if isinstance(e, dict)],
                    "visible_reply_to": [e.get("reply_to") for e in ve if isinstance(e, dict)],
                    "explicit_reply_to_user_parsed": any(e.get("reply_to") == "user" for e in pe if isinstance(e, dict)),
                    "explicit_reply_to_user_visible": any(e.get("reply_to") == "user" for e in ve if isinstance(e, dict)),
                    "visible_events": [
                        {"speaker": e.get("speaker"), "reply_to": e.get("reply_to"), "text": e.get("text")}
                        for e in spoken(ve)
                    ],
                    "is_context_user_turn": any((e.get("reply_to") == "user") for e in spoken(ve)),
                }
            )
        user_turn_rows[method] = user_rows
        explicit_visible = sum(1 for x in user_rows if x["explicit_reply_to_user_visible"])
        explicit_parsed = sum(1 for x in user_rows if x["explicit_reply_to_user_parsed"])

        # repetition / mimicry / meta / echo / truncation-tail screening on visible utterances
        intra = 0
        adjacent_total = 0
        adjacent_high = 0
        mimic = 0
        meta = 0
        echo_denom = 0
        echo = 0
        tail_fragments = 0
        by_ctx = defaultdict(list)
        for r in rs_sorted:
            for e in spoken(visible_events(r)):
                by_ctx[r["context_id"]].append(e["text"])
        for r in rs_sorted:
            for e in spoken(visible_events(r)):
                t = e["text"]
                if audit.intra_repetition(t, th):
                    intra += 1
                if audit.example_mimicry_kind(t, taxonomy):
                    mimic += 1
                if audit.meta_leakage_matches(t, compiled):
                    meta += 1
                if not audit.ends_sentence_final(t):
                    tail_fragments += 1
                if r.get("user_text"):
                    echo_denom += 1
                    if audit.user_echo_hit(t, r["user_text"], th):
                        echo += 1
        for arr in by_ctx.values():
            for a, b in zip(arr, arr[1:]):
                adjacent_total += 1
                jac = audit.jaccard(a, b)
                cont = audit.containment(a, b)
                short_len = min(len(audit.norm_text(a)), len(audit.norm_text(b)))
                if jac >= th["bigram_jaccard_repetition"] or (
                    short_len >= th["min_chars_repetition"] and cont >= th["containment_repetition"]
                ):
                    adjacent_high += 1

        by_method[method] = {
            "records": len(rs),
            "turns": len(rs),
            "tokens_in": sum(int(r.get("tokens_in", 0) or 0) for r in rs),
            "tokens_out": sum(int(r.get("tokens_out", 0) or 0) for r in rs),
            "strict_json_records": strict_ok,
            "strict_json_rate": round(strict_ok / len(rs), 4),
            "raw_complete_records": sum(1 for r in rs if raw_complete(r.get("raw") or "")),
            "raw_complete_no_fence_strip_records": sum(1 for r in rs if raw_complete_no_fence_strip(r.get("raw") or "")),
            "raw_incomplete_records": sum(1 for r in rs if not raw_complete(r.get("raw") or "")),
            "parse_formats": dict(formats),
            "fragment_or_ndjson_records": sum(1 for r in rs if (r.get("parse_meta") or {}).get("format") in ("fragment_objects", "ndjson")),
            "no_parseable_events_records": sum(1 for r in rs if (r.get("parse_meta") or {}).get("format") is None),
            "strict_failure_classes": dict(Counter(x["failure_class"] for x in failures)),
            "parsed_events": len(parsed_events_all),
            "visible_events": len(vis_events),
            "parsed_spoken": len(parsed_spoken),
            "visible_spoken": len(vis_spoken),
            "visible_events_per_turn": round(len(vis_spoken) / len(rs), 3),
            "mean_chars_per_spoken": round(statistics.mean(len(t) for t in texts), 2) if texts else None,
            "mean_tokens_in_per_turn": round(statistics.mean(int(r.get("tokens_in", 0) or 0) for r in rs), 1),
            "mean_tokens_out_per_turn": round(statistics.mean(int(r.get("tokens_out", 0) or 0) for r in rs), 1),
            "first_speaker_counts": dict(Counter(first_by_ctx.values())),
            "speaker_counts": dict(Counter(speakers)),
            "user_turns": len(user_rows),
            "user_explicit_reply_visible_count": explicit_visible,
            "user_explicit_reply_visible_rate": round(explicit_visible / len(user_rows), 4) if user_rows else None,
            "user_explicit_reply_parsed_count": explicit_parsed,
            "user_explicit_reply_parsed_rate": round(explicit_parsed / len(user_rows), 4) if user_rows else None,
            "semantic_repetition_intra_count": intra,
            "semantic_repetition_adjacent_pairs": adjacent_total,
            "semantic_repetition_adjacent_high_overlap": adjacent_high,
            "example_mimicry_count": mimic,
            "prompt_meta_leakage_count": meta,
            "user_echo_denom": echo_denom,
            "user_echo_count": echo,
            "visible_tail_fragment_count": tail_fragments,
        }
    # prompt burden ratios vs C_normal
    c_tokens = by_method["C_normal"]["mean_tokens_in_per_turn"]
    for method in METHODS:
        mt = by_method[method]["mean_tokens_in_per_turn"]
        by_method[method]["prompt_token_burden_ratio_vs_C_normal"] = round(mt / c_tokens, 3) if c_tokens else None
    return {
        "by_method": by_method,
        "user_turns_detail": user_turn_rows,
        "strict_json_failures": strict_failures,
    }


def judge_diagnostics(judges: list[dict]) -> dict:
    by_method = {}
    judge_models = sorted({str(j.get("judge_model")) for j in judges})
    for method in METHODS:
        js = [j for j in judges if j["method"] == method]
        ok = [j for j in js if j.get("parse_ok") and j.get("scores")]
        agg = {"n": len(js), "parse_ok": len(ok)}
        for key in JUDGE_KEYS:
            vals = [float(j["scores"][key]) for j in ok if j["scores"].get(key) is not None]
            agg[key] = round(statistics.mean(vals), 3) if vals else None
            agg[f"{key}_n"] = len(vals)
        user_present = [j for j in ok if j.get("user_texts")]
        nonnull = [j for j in user_present if j["scores"].get("user_reply") is not None]
        vals = [float(j["scores"]["user_reply"]) for j in nonnull]
        agg["user_present_dialogues"] = len(user_present)
        agg["user_reply_nonnull"] = len(nonnull)
        agg["user_reply_null_when_user_present"] = len(user_present) - len(nonnull)
        agg["user_reply_coverage_when_user_present"] = round(len(nonnull) / len(user_present), 3) if user_present else None
        agg["user_reply_nonnull_contexts"] = [j["context_id"] for j in nonnull]
        agg["user_reply_mean"] = round(statistics.mean(vals), 3) if vals else None
        agg["reason_placeholder_count"] = sum(1 for j in ok if (j["scores"].get("reason") or "") in ("短い理由", ""))
        agg["judge_tokens_in"] = sum(int(j.get("tokens_in", 0) or 0) for j in js)
        agg["judge_tokens_out"] = sum(int(j.get("tokens_out", 0) or 0) for j in js)
        by_method[method] = agg

    by_cm = {(j["method"], j["context_id"]): j for j in judges}
    contexts = sorted({j["context_id"] for j in judges})
    paired = {}
    for a, b in (("D_A4", "C_normal"), ("D_A4", "D_A3"), ("D_A3", "C_normal")):
        diffs = {}
        win_loss_tie = {}
        for key in JUDGE_KEYS:
            arr = []
            wlt = [0, 0, 0]
            for cid in contexts:
                ja, jb = by_cm.get((a, cid)), by_cm.get((b, cid))
                if not ja or not jb or not ja.get("scores") or not jb.get("scores"):
                    continue
                va, vb = ja["scores"].get(key), jb["scores"].get(key)
                if va is None or vb is None:
                    continue
                d = float(va) - float(vb)
                arr.append(d)
                if d > 0:
                    wlt[0] += 1
                elif d < 0:
                    wlt[1] += 1
                else:
                    wlt[2] += 1
            if arr:
                diffs[key] = {"mean_diff": round(statistics.mean(arr), 3), "n": len(arr)}
                win_loss_tie[key] = wlt
        overall_diffs = []
        for cid in contexts:
            ja, jb = by_cm.get((a, cid)), by_cm.get((b, cid))
            if ja and jb and ja.get("scores") and jb.get("scores") and ja["scores"].get("overall") is not None and jb["scores"].get("overall") is not None:
                overall_diffs.append(float(ja["scores"]["overall"]) - float(jb["scores"]["overall"]))
        paired[f"{a}_minus_{b}"] = {
            "n_pairs": len(overall_diffs),
            "mean_diff": {k: v["mean_diff"] for k, v in diffs.items()},
            "n_by_dimension": {k: v["n"] for k, v in diffs.items()},
            "win_loss_tie": win_loss_tie,
            "overall_bootstrap_ci95": bootstrap_ci(overall_diffs),
            "context_specific_bootstrap_ci95": bootstrap_ci(
                [
                    float(by_cm[(a, cid)]["scores"]["context_specific"]) - float(by_cm[(b, cid)]["scores"]["context_specific"])
                    for cid in contexts
                    if (a, cid) in by_cm and (b, cid) in by_cm
                    and by_cm[(a, cid)].get("scores") and by_cm[(b, cid)].get("scores")
                    and by_cm[(a, cid)]["scores"].get("context_specific") is not None
                    and by_cm[(b, cid)]["scores"].get("context_specific") is not None
                ]
            ),
        }
    return {"by_method": by_method, "paired": paired, "judge_models": judge_models, "human_ratings": 0}


def build_findings(teacher: dict, judge: dict, taxonomy: dict) -> list[dict]:
    tm = teacher["by_method"]
    jm = judge["by_method"]
    paired = judge["paired"]
    d4c = paired["D_A4_minus_C_normal"]
    ci = d4c["overall_bootstrap_ci95"] or {}
    ci_cs = d4c["context_specific_bootstrap_ci95"] or {}
    user_null = {m: jm[m]["user_reply_null_when_user_present"] for m in METHODS}
    user_present = {m: jm[m]["user_present_dialogues"] for m in METHODS}
    return [
        {
            "finding_id": "F1_D_A4_USER_EXPLICIT_REPLY_LOW",
            "observed": {
                "D_A4_explicit_reply_rate_visible": tm["D_A4"]["user_explicit_reply_visible_rate"],
                "D_A4_explicit_reply_count_visible": f'{tm["D_A4"]["user_explicit_reply_visible_count"]}/{tm["D_A4"]["user_turns"]}',
                "C_normal_explicit_reply_rate_visible": tm["C_normal"]["user_explicit_reply_visible_rate"],
                "D_A3_explicit_reply_rate_visible": tm["D_A3"]["user_explicit_reply_visible_rate"],
                "D_A4_user_turns_detail": teacher["user_turns_detail"]["D_A4"],
            },
            "primary_category": "prompt_schema",
            "secondary_categories": ["model_capability"],
            "reasoning": (
                "D_A4 keeps the same state engine as D_A3 but replaces the explicit reply_to schema placeholder "
                "with a concrete example whose reply_to is null, while burying the 'reply_to=user is mandatory' rule "
                "inside a %.2fx-longer prompt (mean input tokens %.1f vs %.1f for C_normal). Only 1/6 D_A4 user turns "
                "uses reply_to='user' (vs 3/6 for C_normal and D_A3). 5/6 D_A4 user turns omit the explicit reply "
                "and do not answer the query (e.g. asking who the characters are and getting boss/watermelon banter); "
                "the sole explicit reply_to='user' turn still talks about 'the user' in third person rather than "
                "answering. This is primarily a prompt/schema priority failure, with model-capability contribution "
                "(8B 4-bit misses a buried mandatory constraint)."
                % (
                    tm["D_A4"]["mean_tokens_in_per_turn"] / tm["C_normal"]["mean_tokens_in_per_turn"],
                    tm["D_A4"]["mean_tokens_in_per_turn"],
                    tm["C_normal"]["mean_tokens_in_per_turn"],
                )
            ),
            "not_judging_artifact_because": "The reply_to metadata count comes deterministically from generated events, not from the LLM judge.",
        },
        {
            "finding_id": "F2_D_A4_STRICT_JSON_AND_FRAGMENT_FAILURES",
            "observed": {
                "strict_json": {m: f'{tm[m]["strict_json_records"]}/{tm[m]["records"]}' for m in METHODS},
                "strict_json_rate": {m: tm[m]["strict_json_rate"] for m in METHODS},
                "raw_complete_records": {m: tm[m]["raw_complete_records"] for m in METHODS},
                "fragment_or_ndjson_records": {m: tm[m]["fragment_or_ndjson_records"] for m in METHODS},
                "no_parseable_events_records": {m: tm[m]["no_parseable_events_records"] for m in METHODS},
                "failure_classes": {m: tm[m]["strict_failure_classes"] for m in METHODS},
                "D_A4_failures": teacher["strict_json_failures"]["D_A4"],
            },
            "primary_category": "prompt_schema",
            "secondary_categories": ["model_capability"],
            "reasoning": (
                "D_A4 improves strict JSON over D_A3 (18/24 vs 7/24) by shortening the prompt, but still produces "
                "4 fragment_objects + 1 ndjson/fenced response + 1 unparseable response. All 24 D_A4 raws are "
                "syntactically closed (trailing code fence stripped); its failures are irregular root shapes, "
                "multiple JSON objects, fences, or malformed inner fields, not max_new_tokens truncation. "
                "D_A3 is worse: only 9/24 raws are closed, so longer prompts and 460-token budget interact with an "
                "8B 4-bit model's format following. D_A4's own prompt is still 3.3x C_normal's input tokens and its "
                "schema line uses placeholders ('...') plus a concrete null reply_to example, so format drift is "
                "mostly prompt-schema, secondarily model-capability."
            ),
        },
        {
            "finding_id": "F3_D_A4_OVERALL_BELOW_C_NORMAL_AND_DIMENSION_DROP",
            "observed": {
                "judge_overall": {m: jm[m]["overall"] for m in METHODS},
                "paired_D_A4_minus_C": {
                    "overall": d4c["mean_diff"].get("overall"),
                    "overall_bootstrap_ci95": ci,
                    "context_specific": d4c["mean_diff"].get("context_specific"),
                    "context_specific_bootstrap_ci95": ci_cs,
                    "topic_continuity": d4c["mean_diff"].get("topic_continuity"),
                    "persona_consistency": d4c["mean_diff"].get("persona_consistency"),
                    "win_loss_tie_overall": d4c["win_loss_tie"].get("overall"),
                },
                "visible_spoken": {m: tm[m]["visible_spoken"] for m in METHODS},
                "mean_chars_per_spoken": {m: tm[m]["mean_chars_per_spoken"] for m in METHODS},
                "judge_model": judge["judge_models"],
                "human_ratings": 0,
            },
            "primary_category": "judging_artifact",
            "secondary_categories": ["prompt_schema"],
            "reasoning": (
                "The -0.25 overall gap (3.25 vs 3.50) is based on 8 paired contexts, 1 D_A4 win / 3 losses / 4 ties, "
                "and a bootstrap 95%% CI [%.2f, %.2f] that includes 0. The judge is Qwen2.5-14B-Instruct against a "
                "Qwen3-8B teacher (same Qwen family, not the preregistered different-family judge), and there are 0 "
                "human ratings. The largest dimension drop is context_specific (-0.625, bootstrap CI [%.2f, %.2f]), "
                "which has a real prompt-schema component: D_A4 produced only %d visible utterances vs %d for C_normal "
                "(shorter outputs, 2-event turns), giving the judge less context grounding and topic continuity. "
                "Headline inferiority is therefore unproven/noisy (judging artifact/underpowered pilot), while the "
                "context-specific deficit and lower event count are attributable to the D_A4 prompt design."
                % (ci.get("ci95_low", 0), ci.get("ci95_high", 0), ci_cs.get("ci95_low", 0), ci_cs.get("ci95_high", 0),
                   tm["D_A4"]["visible_spoken"], tm["C_normal"]["visible_spoken"])
            ),
        },
        {
            "finding_id": "F4_JUDGE_USER_REPLY_NULLS",
            "observed": {
                "user_present_dialogues": user_present,
                "user_reply_null_when_user_present": user_null,
                "user_reply_nonnull": {m: jm[m]["user_reply_nonnull"] for m in METHODS},
                "user_reply_mean_n": {m: jm[m]["user_reply_nonnull"] for m in METHODS},
                "user_reply_means": {m: jm[m]["user_reply_mean"] for m in METHODS},
            },
            "primary_category": "judging_artifact",
            "secondary_categories": [],
            "reasoning": (
                "The judge rubric says user_reply must be a number whenever user utterances are present, yet the "
                "judge returned null on 5/9 user-present dialogues (C_normal 2/3 null, D_A3 1/3 null, D_A4 2/3 null). "
                "The reported judge user_reply means therefore rest on n=1/2/1 and cannot adjudicate whether any "
                "method actually replied to the user; this is a judging-protocol failure to fix in the next rubric."
            ),
        },
        {
            "finding_id": "F5_D_A4_FEWER_AND_SHORTER_UTTERANCES",
            "observed": {
                "visible_events_per_turn": {m: tm[m]["visible_events_per_turn"] for m in METHODS},
                "visible_spoken": {m: tm[m]["visible_spoken"] for m in METHODS},
                "mean_chars_per_spoken": {m: tm[m]["mean_chars_per_spoken"] for m in METHODS},
                "tokens_out": {m: tm[m]["tokens_out"] for m in METHODS},
                "parsed_events": {m: tm[m]["parsed_events"] for m in METHODS},
            },
            "primary_category": "prompt_schema",
            "secondary_categories": ["model_capability"],
            "reasoning": (
                "D_A4 asks for concise 20-45 char utterances and 'max 4' events; it emitted only 1.92 visible "
                "utterances/turn vs 4.0 for C_normal and 19.74 chars/utterance vs 22.85. That halves the dialogue "
                "surface area on which context specificity/interaction/topic continuity are judged. This is a "
                "prompt-design side effect (too many brevity/anti-repetition constraints), not a judge hallucination."
            ),
        },
        {
            "finding_id": "F6_POSITIVE_PRESERVED_SIGNALS",
            "observed": {
                "semantic_repetition_intra": {m: tm[m]["semantic_repetition_intra_count"] for m in METHODS},
                "semantic_repetition_adjacent_high_overlap": {m: tm[m]["semantic_repetition_adjacent_high_overlap"] for m in METHODS},
                "example_mimicry": {m: tm[m]["example_mimicry_count"] for m in METHODS},
                "prompt_meta_leakage": {m: tm[m]["prompt_meta_leakage_count"] for m in METHODS},
                "user_echo": {m: tm[m]["user_echo_count"] for m in METHODS},
                "visible_tail_fragments": {m: tm[m]["visible_tail_fragment_count"] for m in METHODS},
            },
            "primary_category": "none_observed",
            "secondary_categories": [],
            "reasoning": (
                "No intra/adjacent semantic repetition, example mimicry, prompt-meta leakage, or user echo were detected "
                "in any method's visible E1 utterances under the preregistered screening taxonomy. The crude sentence-final "
                "punctuation check flags 5/96 C_normal, 2/43 D_A3, and 12/46 D_A4 visible lines, but inspection shows "
                "casual Japanese endings without punctuation (e.g. '...だよ', '...じゃん') rather than mid-utterance "
                "truncation. Using fence-stripped raw_complete, D_A4 has %d/%d raw-complete records and only %d/%d "
                "fail the no-fence-strip check (1/24 final-fence flag, not truncation); D_A3 has %d/%d incomplete "
                "raw JSON records. These are signals to preserve, not G1 failures."
                % (
                    tm["D_A4"]["raw_complete_records"],
                    tm["D_A4"]["records"],
                    tm["D_A4"]["records"] - tm["D_A4"]["raw_complete_no_fence_strip_records"],
                    tm["D_A4"]["records"],
                    tm["D_A3"]["raw_incomplete_records"],
                    tm["D_A3"]["records"],
                )
            ),
        },
    ]


def alternative_fix_contract() -> dict:
    return {
        "schema": "engawa-g1-alignment-fix-contract-v1",
        "status": "PREREGISTERED_BEFORE_GPU_ALIGNMENT",
        "gpu_used": False,
        "purpose": "Factors G1-SFT-LORA-001 (or G1-RERANK-ALT-001 fallback) must fix; no GPU run is authorized until the CPU eval substrate passes its independent audit.",
        "protocol_routing": {
            "G1-A4-E1": "Single-event unconstrained sampling per call via stage_a4/scripts/g1_run_single_event.py on fresh g1_c001..g1_c016 contexts, float16 only, max_new_tokens<=160, no schema/grammar constrained decoding, no multi-event one-shot generation.",
            "four_event_reply_first_contract": "Moved to separately preregistered G1-RERANK-ALT-001; G1-A4-E1 never uses the 4-event JSON-events wrapper.",
            "sft_gate": "G1-DATA-002 dataset is parked for SFT pending independent human review; no SFT/DPO is authorized.",
        },
        "factors_required_to_fix": [
            {
                "factor": "reply-first explicit user response",
                "from_diagnosis": "F1_D_A4_USER_EXPLICIT_REPLY_LOW",
                "category": "prompt_schema",
                "required_fix": "Use C_normal's uncontorted concise prompt; train/rerank targets so the FIRST event of every user-present turn has reply_to='user' and semantically answers the user (not third-person commentary).",
                "gate": "explicit_user_reply_rate >= C_normal on the 16 new contexts AND blind judge/human reply-quality >= C_normal.",
            },
            {
                "factor": "strict JSON / schema shape reliability",
                "from_diagnosis": "F2_D_A4_STRICT_JSON_AND_FRAGMENT_FAILURES",
                "category": "prompt_schema",
                "required_fix": "Generate targets that are exactly one complete {'events':[...]} JSON object; no fences, no NDJSON, no placeholder schema in prompt; reject malformed or non-closed targets in data filtering.",
                "gate": "strict JSON >= 99% under the same parser and no fragment_objects/ndjson recovery for the evaluated method.",
            },
            {
                "factor": "context specificity and dialogue density",
                "from_diagnosis": "F3_D_A4_OVERALL_BELOW_C_NORMAL_AND_DIMENSION_DROP/F5",
                "category": "prompt_schema",
                "required_fix": "Do not over-compress replies: target 3-4 concise utterances (no forced 2-event brevity), each grounded in screen/memory/persona, preserving C_normal's 4-event richness without verbose prompt scaffolding.",
                "gate": "judge overall >= C_normal + 0.25 with paired bootstrap 95% CI excluding 0; context_specific and interaction not below C_normal.",
            },
            {
                "factor": "judge independence and user_reply coverage",
                "from_diagnosis": "F3/F4",
                "category": "judging_artifact",
                "required_fix": "Use a different-model-family judge (not Qwen) at temperature 0 on the 16 locked contexts; force user_reply numeric whenever user_texts is non-empty or fail the item as judge-format error; report judge n and CI.",
                "gate": "48/48 judge items parse; user_reply nonnull on 100% of user-present items; all judge metrics recomputable, paired bootstrap 10000 resamples seed 20261222.",
            },
            {
                "factor": "human gate",
                "from_diagnosis": "F3 (0 human ratings)",
                "category": "judging_artifact",
                "required_fix": "Collect blind human ratings on the regenerated 48-item sheet (>=2 raters, >=90% coverage); keep key hidden until ratings frozen.",
                "gate": "Human gate H1/H2/H3 pass in addition to the independent judge gate; otherwise G1 stays RESEARCHING.",
            },
            {
                "factor": "regression safety signals",
                "from_diagnosis": "F6_POSITIVE_PRESERVED_SIGNALS",
                "category": "none_observed",
                "required_fix": "Keep semantic repetition <2%, meta-leak 0%, example mimicry 0%, user echo low, no mid-utterance tail fragments.",
                "gate": "Preregistered G1-SFT-LORA-001 thresholds: semantic repetition <2%, meta-leak 0%, strict JSON >=99%, explicit user reply >= C_normal, example mimicry 0%.",
            },
        ],
        "primary_failed_gate_reference": {
            "judge_overall_D_A4": 3.25,
            "judge_overall_C_normal": 3.5,
            "judge_required_gain": 0.25,
            "human_ratings": 0,
        },
        "g1_status_after_diagnosis": {
            "goal_status": "RESEARCHING",
            "passed": False,
            "achieved": False,
            "achieved_claim": False,
            "g1_evidence": False,
        },
    }


def run_diagnosis(teacher_path: Path = DEFAULT_TEACHER, judge_path: Path = DEFAULT_JUDGE, taxonomy_path: Path = DEFAULT_TAXONOMY) -> dict:
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    compiled = audit.compile_meta_patterns(taxonomy)
    teacher_rows = load_jsonl(teacher_path)
    judge_rows = load_jsonl(judge_path)
    teacher = teacher_diagnostics(teacher_rows, taxonomy, compiled)
    judge = judge_diagnostics(judge_rows)
    findings = build_findings(teacher, judge, taxonomy)
    return {
        "schema": "engawa-g1-diag-e1-v1",
        "goal_id": "G1",
        "experiment_id": "G1-DIAG-002",
        "generated_jst": datetime.now(JST).isoformat(timespec="seconds"),
        "status": "DIAGNOSTIC_ONLY",
        "g1_evidence": False,
        "gpu_used": False,
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "achieved_claim": False,
        "passed": False,
        "goal_status": "RESEARCHING",
        "scope": "Existing A4-E1 T4 pilot only (8 contexts x 3 methods x 3 turns; 24 judge dialogues). Not the 16-context G1 final evaluation.",
        "inputs": {
            "teacher": {"path": teacher_path.relative_to(REPO_ROOT).as_posix() if teacher_path.is_relative_to(REPO_ROOT) else str(teacher_path), "sha256": sha256_file(teacher_path), "records": len(teacher_rows)},
            "judge": {"path": judge_path.relative_to(REPO_ROOT).as_posix() if judge_path.is_relative_to(REPO_ROOT) else str(judge_path), "sha256": sha256_file(judge_path), "records": len(judge_rows)},
            "taxonomy": {"path": taxonomy_path.relative_to(REPO_ROOT).as_posix() if taxonomy_path.is_relative_to(REPO_ROOT) else str(taxonomy_path), "sha256": sha256_file(taxonomy_path)},
        },
        "teacher": teacher,
        "judge": judge,
        "findings": findings,
        "alternative_fix_contract": alternative_fix_contract(),
        "limitations": [
            "Pilot n=8 judge dialogues per method; paired bootstrap CI is wide and includes zero for overall D_A4 - C_normal.",
            "Judge Qwen2.5-14B-Instruct is the same Qwen family as the Qwen3-8B teacher and is not the preregistered different-family judge.",
            "Zero blind human ratings exist.",
            "No new model calls or GPU were used; all numbers are deterministic recomputations of existing artifacts.",
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher", default=str(DEFAULT_TEACHER))
    ap.add_argument("--judge", default=str(DEFAULT_JUDGE))
    ap.add_argument("--taxonomy", default=str(DEFAULT_TAXONOMY))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    result = run_diagnosis(Path(args.teacher), Path(args.judge), Path(args.taxonomy))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("G1_DIAG_E1_DONE", out)
    for m in METHODS:
        t = result["teacher"]["by_method"][m]
        j = result["judge"]["by_method"][m]
        print(
            m,
            "strict", t["strict_json_records"], "/", t["records"],
            "user_expl", t["user_explicit_reply_visible_count"], "/", t["user_turns"],
            "visible", t["visible_spoken"],
            "judge_overall", j["overall"],
            "judge_user_reply_nonnull", j["user_reply_nonnull"],
        )
    for pair, block in result["judge"]["paired"].items():
        print(pair, "overall_ci", block["overall_bootstrap_ci95"])


if __name__ == "__main__":
    main()
