#!/usr/bin/env python3
"""G1-FAILURE-AUDIT: read-only CPU diagnostic of existing A3/A4 outputs.

No GPU, no model calls, no network, no paid API. Reads existing artifacts and
writes one JSON diagnostic. All flags come from the preregistered screening
taxonomy in stage_a4/results/g1_rejection_taxonomy.json. These flags are
diagnostic/screening evidence only and can never support a G1 achievement claim.

G10 SchemaFsm / constrained-decoding runs are audited only as excluded diagnostic
material and are never used as G1 quality evidence.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]
STAGE_A3 = RESEARCH_DIR / "stage_a3"
STAGE_A2 = RESEARCH_DIR / "stage_a2"

DEFAULT_TAXONOMY = STAGE_A4 / "results" / "g1_rejection_taxonomy.json"
DEFAULT_OUT = STAGE_A4 / "results" / "g1_failure_audit.json"

G10_COMMIT = "d8390a2"
G10_RAW_PATH = "research/multi-character-dialogue/stage_a4/results/a4_g10_repair_raw.jsonl"
G10_CONTEXTS_PATH = "research/multi-character-dialogue/stage_a4/scripts/g10_contexts.py"

SENTENCE_FINAL = "。．.!?！？…」』）)】"
JST = timezone(timedelta(hours=9))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def parse_jsonl_bytes(data: bytes) -> list[dict]:
    return [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]


def read_local(path: Path) -> bytes:
    return path.read_bytes()


def read_git(commit: str, repo_path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{commit}:{repo_path}"], cwd=str(REPO_ROOT))


def norm_text(s) -> str:
    s = unicodedata.normalize("NFKC", str(s or ""))
    return re.sub(r"[\s\u3000\u200b-\u200d\ufeff]+", "", s)


def bigrams(s: str) -> set[str]:
    s = norm_text(s)
    if not s:
        return set()
    if len(s) == 1:
        return {s}
    return {s[i : i + 2] for i in range(len(s) - 1)}


def jaccard(a: str, b: str) -> float:
    ga, gb = bigrams(a), bigrams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def containment(a: str, b: str) -> float:
    ga, gb = bigrams(a), bigrams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / min(len(ga), len(gb))


def ends_sentence_final(text: str) -> bool:
    t = str(text or "").rstrip()
    return bool(t) and t[-1] in SENTENCE_FINAL


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"[。！？!?…\n]+", str(text or ""))
    return [norm_text(p) for p in parts if len(norm_text(p)) >= 6]


def norm_content(s: str) -> str:
    """Normalized content with punctuation/symbols removed (for repetition screening)."""
    return "".join(ch for ch in norm_text(s) if not unicodedata.category(ch).startswith(("P", "S")))


def intra_repetition(text: str, thresholds: dict) -> bool:
    n = norm_content(text)
    if len(n) < 16:
        return False
    sentences = [norm_content(p) for p in split_sentences(text)]
    counts = Counter(s for s in sentences if len(s) >= 6)
    if any(v >= 2 for v in counts.values()):
        return True
    grams = Counter(n[i : i + 4] for i in range(len(n) - 3))
    if any(v >= 3 and len(set(g)) > 1 for g, v in grams.items()):
        return True
    return False


def example_mimicry_kind(text: str, taxonomy: dict) -> str | None:
    th = taxonomy["thresholds"]
    nt = norm_text(text)
    if not nt:
        return None
    for line in taxonomy["known_example_lines"]:
        nl = norm_text(line)
        if nt == nl:
            return "exact"
    for line in taxonomy["known_example_lines"]:
        nl = norm_text(line)
        if len(nl) >= th["example_near_min_chars"] and jaccard(nt, nl) >= th["example_near_jaccard"]:
            return "near"
        if (
            len(nl) >= th["example_near_containment_min_chars"]
            and len(nt) >= th["example_near_containment_min_chars"]
            and containment(nt, nl) >= th["example_near_containment"]
        ):
            return "near"
    return None


def user_echo_hit(text: str, user_text: str | None, thresholds: dict) -> bool:
    if not user_text:
        return False
    nt, nu = norm_text(text), norm_text(user_text)
    if not nt or not nu:
        return False
    if nt == nu:
        return True
    if len(nu) < thresholds["user_echo_min_chars"]:
        return False
    if jaccard(nt, nu) >= thresholds["user_echo_jaccard"]:
        return True
    if (
        containment(nt, nu) >= thresholds["user_echo_containment"]
        and len(nt) <= len(nu) + thresholds["user_echo_max_extra_chars"]
    ):
        return True
    return False


def compile_meta_patterns(taxonomy: dict):
    return [(p, re.compile(p)) for p in taxonomy["meta_leakage_patterns"]]


def meta_leakage_matches(text: str, compiled) -> list[str]:
    hits = []
    for pat, rx in compiled:
        m = rx.search(str(text or ""))
        if m:
            hits.append({"pattern": pat, "match": m.group(0)[:60]})
            if len(hits) >= 3:
                break
    return hits


def rate(count: int, denom: int):
    if denom <= 0:
        return None
    return round(count / denom, 6)


def mean_or_none(vals):
    return round(sum(vals) / len(vals), 3) if vals else None


def add_example(bucket: list, item: dict):
    if len(bucket) < 5:
        bucket.append(item)


def analyze_group(corpus_key: str, utts: list[dict], record_stats: dict, taxonomy: dict, compiled) -> dict:
    th = taxonomy["thresholds"]
    n = len(utts)
    examples = {
        "semantic_repetition": [],
        "user_echo": [],
        "mid_utterance_truncation": [],
        "prompt_meta_leakage": [],
        "example_mimicry": [],
    }

    # 1) example mimicry
    mimic_events = []
    for u in utts:
        kind = example_mimicry_kind(u["text"], taxonomy)
        if kind:
            mimic_events.append((u, kind))
            add_example(examples["example_mimicry"], {"text": u["text"][:200], "kind": kind})

    # 2) semantic repetition: intra-utterance + adjacent in same conversation
    intra_flags = [intra_repetition(u["text"], th) for u in utts]
    rep_event_idx = {i for i, flag in enumerate(intra_flags) if flag}
    for i, flag in enumerate(intra_flags):
        if flag:
            add_example(
                examples["semantic_repetition"],
                {"type": "intra_utterance", "text": utts[i]["text"][:200]},
            )
    by_conv = defaultdict(list)
    for i, u in enumerate(utts):
        by_conv[u["conversation_id"]].append((u["order"], i))
    pair_total = 0
    pair_high = 0
    for conv, entries in by_conv.items():
        entries.sort(key=lambda x: x[0])
        for (_, i1), (_, i2) in zip(entries, entries[1:]):
            pair_total += 1
            a, b = utts[i1]["text"], utts[i2]["text"]
            jac = jaccard(a, b)
            cont = containment(a, b)
            short_len = min(len(norm_text(a)), len(norm_text(b)))
            high = jac >= th["bigram_jaccard_repetition"] or (
                short_len >= th["min_chars_repetition"] and cont >= th["containment_repetition"]
            )
            if high:
                pair_high += 1
                rep_event_idx.update((i1, i2))
                add_example(
                    examples["semantic_repetition"],
                    {
                        "type": "adjacent_pair",
                        "conversation_id": conv,
                        "similarity_jaccard": round(jac, 4),
                        "containment": round(cont, 4),
                        "text_a": a[:160],
                        "text_b": b[:160],
                    },
                )

    # 3) user echo
    echo_denom = 0
    echo_hits = 0
    for u in utts:
        if u.get("user_text"):
            echo_denom += 1
            if user_echo_hit(u["text"], u["user_text"], th):
                echo_hits += 1
                add_example(
                    examples["user_echo"],
                    {"user_text": u["user_text"][:160], "text": u["text"][:200]},
                )

    # 4) truncation
    trunc_events = []
    for u in utts:
        if u.get("event_truncated"):
            trunc_events.append(u)
            add_example(
                examples["mid_utterance_truncation"],
                {
                    "conversation_id": u["conversation_id"],
                    "text_tail": u["text"][-120:],
                    "chars": len(u["text"]),
                    "flags": u.get("truncation_flags", []),
                },
            )

    # 5) prompt meta leakage
    meta_events = []
    for u in utts:
        hits = meta_leakage_matches(u["text"], compiled)
        if hits:
            meta_events.append((u, hits))
            add_example(
                examples["prompt_meta_leakage"],
                {"text": u["text"][:200], "hits": hits},
            )

    applicable = record_stats.get("truncation_applicable", False)
    rec_total = record_stats.get("records_total")
    rec_trunc = record_stats.get("records_truncated")
    return {
        "spoken_utterances": n,
        "mean_chars": mean_or_none([len(u["text"]) for u in utts]),
        "semantic_repetition": {
            "intra_utterance_count": sum(intra_flags),
            "intra_utterance_rate": rate(sum(intra_flags), n),
            "adjacent_pairs_total": pair_total,
            "adjacent_pairs_high_overlap": pair_high,
            "adjacent_pair_rate": rate(pair_high, pair_total),
            "repetition_event_count": len(rep_event_idx),
            "repetition_event_rate": rate(len(rep_event_idx), n),
            "examples": examples["semantic_repetition"],
        },
        "user_echo": {
            "utterances_with_user_message": echo_denom,
            "echo_count": echo_hits,
            "echo_rate": rate(echo_hits, echo_denom),
            "examples": examples["user_echo"],
        },
        "mid_utterance_truncation": {
            "records_total": rec_total,
            "records_truncated": rec_trunc if applicable else None,
            "record_truncation_rate": rate(rec_trunc, rec_total) if applicable and rec_total else None,
            "event_count": len(trunc_events),
            "event_rate": rate(len(trunc_events), n),
            "applicable": applicable,
            "examples": examples["mid_utterance_truncation"],
        },
        "prompt_meta_leakage": {
            "count": len(meta_events),
            "rate": rate(len(meta_events), n),
            "examples": examples["prompt_meta_leakage"],
        },
        "example_mimicry": {
            "count": len(mimic_events),
            "rate": rate(len(mimic_events), n),
            "exact_count": sum(1 for _, k in mimic_events if k == "exact"),
            "near_count": sum(1 for _, k in mimic_events if k == "near"),
            "examples": examples["example_mimicry"],
        },
    }


def make_utterance(corpus_key, condition, conversation_id, order, text, **extra):
    u = {
        "corpus": corpus_key,
        "condition": condition,
        "conversation_id": conversation_id,
        "order": order,
        "text": str(text or ""),
        "user_text": extra.pop("user_text", None),
        "event_truncated": extra.pop("event_truncated", False),
        "truncation_flags": extra.pop("truncation_flags", []),
    }
    u.update(extra)
    return u


def finish_corpus(
    key,
    label,
    role,
    ref,
    data: bytes,
    utts: list[dict],
    record_stats: dict,
    taxonomy: dict,
    compiled,
    extra_meta: dict | None = None,
):
    conditions = sorted(
        {u["condition"] for u in utts} | set(record_stats.get("by_condition", {}).keys())
    )
    by_condition = {}
    for cond in conditions:
        subset = [u for u in utts if u["condition"] == cond]
        stats = record_stats.get("by_condition", {}).get(cond, record_stats)
        by_condition[cond] = {
            "condition": cond,
            "utterances": len(subset),
            "metrics": analyze_group(f"{key}:{cond}", subset, stats, taxonomy, compiled),
        }
    meta = {
        "schema": "engawa-g1-failure-audit-corpus-v1",
        "corpus_key": key,
        "label": label,
        "role": role,
        "g1_evidence": False,
        "source_ref": ref,
        "source_sha256": sha256_bytes(data),
        "source_bytes": len(data),
        "utterances": len(utts),
        "metrics": analyze_group(key, utts, record_stats, taxonomy, compiled),
        "by_condition": by_condition,
    }
    if extra_meta:
        meta.update(extra_meta)
    return meta


def audit_a3_continuous(taxonomy, compiled):
    path = STAGE_A3 / "data" / "teacher_runs" / "continuous.jsonl"
    data = read_local(path)
    rows = parse_jsonl_bytes(data)
    utts = []
    records_by_cond = Counter()
    trunc_by_cond = Counter()
    recovered = Counter()
    for row in rows:
        method = row["method"]
        cid = row["context_id"]
        turn = int(row.get("turn", 0))
        records_by_cond[method] += 1
        raw = str(row.get("raw") or "")
        raw_stripped = raw.rstrip()
        raw_incomplete = not (raw_stripped.endswith("}") or raw_stripped.endswith("]"))
        parse_meta = row.get("parse_meta") or {}
        if raw_incomplete:
            trunc_by_cond[method] += 1
        if parse_meta.get("format") in ("fragment_objects", "ndjson"):
            recovered[method] += 1
        if method == "D_continuous" and row.get("displayed_this_turn"):
            events = list(row.get("displayed_this_turn") or [])
            visible_source = "displayed_this_turn"
        else:
            events = list(row.get("parsed") or [])
            visible_source = "parsed"
        last_idx = len(events) - 1
        raw_tail_char = raw_stripped[-1:] if raw_stripped else ""
        cut_inside_last_string = raw_incomplete and raw_tail_char not in ('"', "]", "}")
        for idx, ev in enumerate(events):
            if not isinstance(ev, dict):
                continue
            if ev.get("speaker") == "SILENCE" or ev.get("kind") == "silence":
                continue
            text = str(ev.get("text") or "")
            if not text:
                continue
            ev_trunc = bool(cut_inside_last_string and idx == last_idx and not ends_sentence_final(text))
            utts.append(
                make_utterance(
                    "a3_continuous",
                    method,
                    f"{method}:{cid}",
                    (turn, idx),
                    text,
                    user_text=row.get("user_text"),
                    event_truncated=ev_trunc,
                    truncation_flags=["incomplete_raw_json_cut_inside_string"] if (cut_inside_last_string and idx == last_idx) else [],
                    visible_source=visible_source,
                )
            )
    record_stats = {
        "truncation_applicable": True,
        "records_total": len(rows),
        "records_truncated": sum(trunc_by_cond.values()),
        "by_condition": {
            m: {
                "truncation_applicable": True,
                "records_total": records_by_cond[m],
                "records_truncated": trunc_by_cond[m],
            }
            for m in sorted(records_by_cond)
        },
    }
    extra = {
        "parse_recovered_records": dict(recovered),
        "conversation_key_note": "conversation_id is (method, context_id) = '<method>:<cid>' so C_normal and D_continuous utterances never interleave in adjacent-pair repetition screening.",
        "condition_note": "D_continuous uses displayed_this_turn when present (matching A3 judge); otherwise parsed. C_normal uses parsed.",
        "roles_by_condition": {
            "C_normal": "A3 normal-prompt baseline condition (reference only, not G1 achievement)",
            "D_continuous": "A3 continuous state-engine historical candidate (reference only)",
        },
    }
    return finish_corpus(
        "a3_continuous",
        "Stage A3 continuous teacher outputs (C_normal vs D_continuous), 16 contexts x 3 turns",
        "a3_historical_baseline_and_candidate",
        path.relative_to(REPO_ROOT).as_posix(),
        data,
        utts,
        record_stats,
        taxonomy,
        compiled,
        extra,
    )


def audit_a3_realtime(taxonomy, compiled):
    path = STAGE_A3 / "data" / "realtime" / "realtime.jsonl"
    data = read_local(path)
    rows = parse_jsonl_bytes(data)
    gens = [r for r in rows if r.get("kind") == "generation"]
    displayed = [r for r in rows if r.get("kind") == "displayed"]
    user_msgs = sorted(
        [(float(r.get("t_wall", 0.0)), str(r.get("text") or "")) for r in rows if r.get("kind") == "user_message"],
        key=lambda x: x[0],
    )
    gen_map = {r.get("generation_id"): r for r in gens}
    trunc_gens = 0
    fmt_counter = Counter()
    for g in gens:
        pm = g.get("parse_meta") or {}
        fmt = pm.get("format")
        fmt_counter[str(fmt)] += 1
        if fmt in ("fragment_objects", "ndjson"):
            trunc_gens += 1

    spoken = [r for r in displayed if r.get("speaker") != "SILENCE" and str(r.get("text") or "")]
    spoken_sorted = sorted(spoken, key=lambda r: float(r.get("t_wall", 0.0)))
    # last displayed spoken row per generation for tail-truncation flag
    last_for_gen = {}
    for r in spoken_sorted:
        last_for_gen[r.get("generation_id")] = r
    utts = []
    user_echo_window_s = 120.0
    user_assoc = 0
    last_display_idx_for_user = 0
    last_user_idx = -1
    for r in spoken_sorted:
        tw = float(r.get("t_wall", 0.0))
        user_text = None
        latest_ui = -1
        for i, (ut, utext) in enumerate(user_msgs):
            if ut <= tw:
                latest_ui = i
            else:
                break
        if latest_ui >= 0:
            ut, utext = user_msgs[latest_ui]
            if latest_ui != last_user_idx:
                last_user_idx = latest_ui
                last_display_idx_for_user = 0
            last_display_idx_for_user += 1
            if tw - ut <= user_echo_window_s and last_display_idx_for_user <= 4:
                user_text = utext
        if user_text:
            user_assoc += 1
        gen = gen_map.get(r.get("generation_id")) or {}
        pm = gen.get("parse_meta") or {}
        fmt = pm.get("format")
        is_last = last_for_gen.get(r.get("generation_id")) is r
        text = str(r.get("text") or "")
        ev_trunc = bool(fmt in ("fragment_objects", "ndjson") and is_last and not ends_sentence_final(text))
        utts.append(
            make_utterance(
                "a3_realtime",
                str(r.get("phase") or "unknown"),
                "a3_realtime_30min",
                tw,
                text,
                user_text=user_text,
                event_truncated=ev_trunc,
                truncation_flags=[f"generation_parse_format:{fmt}"] if ev_trunc else [],
            )
        )
    record_stats = {
        "truncation_applicable": True,
        "records_total": len(gens),
        "records_truncated": trunc_gens,
        "by_condition": {},
    }
    # by-condition record stats are approximated from generations with phase
    by_phase_total = Counter(str(g.get("phase") or "unknown") for g in gens)
    by_phase_trunc = Counter(
        str(g.get("phase") or "unknown")
        for g in gens
        if (g.get("parse_meta") or {}).get("format") in ("fragment_objects", "ndjson")
    )
    for ph in by_phase_total:
        record_stats["by_condition"][ph] = {
            "truncation_applicable": True,
            "records_total": by_phase_total[ph],
            "records_truncated": by_phase_trunc[ph],
        }
    extra = {
        "generation_calls": len(gens),
        "generation_parse_formats": dict(fmt_counter),
        "displayed_spoken_rows": len(spoken),
        "user_messages": len(user_msgs),
        "displayed_within_120s_user_message": user_assoc,
        "note": "Records for truncation denominator are the 43 generation calls; spoken utterance metrics use displayed non-silence rows (n=81). Fragment/ndjson recoveries are treated as truncated/recovered generation screening, not as proven mid-word cuts.",
    }
    return finish_corpus(
        "a3_realtime",
        "Stage A3 30.35-min realtime displayed dialogue log (43 generation calls, 81 spoken displayed lines)",
        "a3_historical_candidate",
        path.relative_to(REPO_ROOT).as_posix(),
        data,
        utts,
        record_stats,
        taxonomy,
        compiled,
        extra,
    )


def audit_a2_realtime_baseline(taxonomy, compiled):
    path = STAGE_A2 / "results" / "commentary_realtime.jsonl"
    if not path.exists():
        return None
    data = read_local(path)
    rows = parse_jsonl_bytes(data)
    utts = []
    for r in rows:
        text = str(r.get("text") or "")
        if not text or r.get("speaker") == "SILENCE":
            continue
        utts.append(
            make_utterance(
                "a2_realtime_baseline",
                str(r.get("genre") or "realtime"),
                "a2_realtime_30min",
                float(r.get("t_wall", 0.0)),
                text,
            )
        )
    record_stats = {
        "truncation_applicable": False,
        "records_total": len(rows),
        "records_truncated": None,
        "by_condition": {},
    }
    extra = {
        "parse_ok_false_rows": sum(1 for r in rows if not r.get("parse_ok", True)),
        "note": "Legacy A2 baseline reference from stage_a2/results/commentary_realtime.jsonl; no raw completions stored, so truncation screening is not applicable.",
    }
    return finish_corpus(
        "a2_realtime_baseline",
        "Stage A2 realtime baseline log (642 rows; legacy reference)",
        "legacy_baseline_reference",
        path.relative_to(REPO_ROOT).as_posix(),
        data,
        utts,
        record_stats,
        taxonomy,
        compiled,
        extra,
    )


def audit_a4_e1_teacher(taxonomy, compiled):
    path = STAGE_A4 / "data" / "e1_teacher.jsonl"
    if not path.exists():
        return None
    data = read_local(path)
    rows = parse_jsonl_bytes(data)
    methods_present = sorted({str(r.get("method") or "unknown") for r in rows})
    complete_pilot = len(rows) >= 72 and set(methods_present) == {"C_normal", "D_A3", "D_A4"}
    corpus_key = "a4_e1_teacher" if complete_pilot else "a4_e1_partial"
    utts = []
    trunc_by_cond = Counter()
    records_by_cond = Counter()
    for row in rows:
        method = str(row.get("method") or "unknown")
        cid = str(row.get("context_id") or "unknown")
        turn = int(row.get("turn", 0))
        records_by_cond[method] += 1
        raw = str(row.get("raw") or "")
        raw_stripped = raw.rstrip()
        raw_incomplete = not (raw_stripped.endswith("}") or raw_stripped.endswith("]"))
        if raw_incomplete:
            trunc_by_cond[method] += 1
        if method in ("D_A3", "D_A4") and row.get("displayed_this_turn"):
            events = list(row.get("displayed_this_turn") or [])
        elif method in ("D_A3", "D_A4") and row.get("accepted"):
            events = list(row.get("accepted") or [])
        else:
            events = list(row.get("parsed") or [])
        last_idx = len(events) - 1
        for idx, ev in enumerate(events):
            if not isinstance(ev, dict):
                continue
            text = str(ev.get("text") or "")
            if not text or ev.get("speaker") == "SILENCE":
                continue
            ev_trunc = bool(raw_incomplete and idx == last_idx and not ends_sentence_final(text))
            utts.append(
                make_utterance(
                    corpus_key,
                    method,
                    f"{method}:{cid}",
                    (turn, idx),
                    text,
                    user_text=row.get("user_text"),
                    event_truncated=ev_trunc,
                    truncation_flags=["incomplete_raw_json"] if (raw_incomplete and idx == last_idx) else [],
                )
            )
    record_stats = {
        "truncation_applicable": True,
        "records_total": len(rows),
        "records_truncated": sum(trunc_by_cond.values()),
        "by_condition": {
            m: {
                "truncation_applicable": True,
                "records_total": records_by_cond[m],
                "records_truncated": trunc_by_cond[m],
            }
            for m in sorted(records_by_cond)
        },
    }
    extra = {
        "status": "COMPLETED_A4_E1_PILOT_DIAGNOSTIC_ONLY" if complete_pilot else "PARTIAL_ABORTED_GPU_ATTEMPT_NOT_COMPLETED",
        "condition_note": "D_A3/D_A4 use displayed_this_turn when present, then accepted, else parsed; C_normal uses parsed. conversation_id is '<method>:<cid>'.",
        "note": (
            "Completed A4-E1 pilot teacher output (8 contexts x 3 methods x 3 turns = 72 records). Diagnostic screening only; not G1 gate evidence and 0 human ratings."
            if complete_pilot
            else "Incomplete A4-E1 teacher file. Not a completed experiment and not G1 evidence."
        ),
    }
    return finish_corpus(
        corpus_key,
        (
            "A4-E1 pilot teacher outputs (72 records: 8 contexts x 3 methods x 3 turns; diagnostic only)"
            if complete_pilot
            else "A4-E1 partial teacher file (not completed)"
        ),
        "a4_e1_pilot_diagnostic_only" if complete_pilot else "a4_partial_diagnostic_only",
        path.relative_to(REPO_ROOT).as_posix(),
        data,
        utts,
        record_stats,
        taxonomy,
        compiled,
        extra,
    )


def parse_g10_contexts_source(src: str) -> list:
    """Parse G10_CONTEXTS from source text using AST literal parsing (no exec)."""
    tree = ast.parse(src, filename=G10_CONTEXTS_PATH)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "G10_CONTEXTS":
                    return ast.literal_eval(node.value)
    raise ValueError("G10_CONTEXTS assignment not found")


def load_g10_user_map():
    try:
        src = read_git(G10_COMMIT, G10_CONTEXTS_PATH).decode("utf-8")
    except Exception:
        return {}
    try:
        contexts = parse_g10_contexts_source(src)
    except Exception:
        return {}
    return {c["id"]: c.get("user_message") for c in contexts}


def audit_a4_g10_repair(taxonomy, compiled):
    try:
        data = read_git(G10_COMMIT, G10_RAW_PATH)
    except Exception as exc:  # git object unavailable in a future shallow clone
        return None, f"skipped_g10_source_unavailable:{exc}"
    rows = parse_jsonl_bytes(data)
    user_map = load_g10_user_map()
    utts = []
    records_by_cond = Counter()
    trunc_by_cond = Counter()
    gap_conds = set()
    for row in rows:
        arm = str(row.get("arm") or "unknown")
        records_by_cond[arm] += 1
        evs = list(row.get("emitted_events") or [])
        row_trunc = bool(row.get("budget_forced_truncation") or row.get("hit_max_new_tokens"))
        if row_trunc:
            trunc_by_cond[arm] += 1
        if not evs:
            gap_conds.add(arm)
        cid = str(row.get("context_id") or "unknown")
        seed = row.get("seed")
        conv = f"{arm}:{cid}:seed{seed}"
        user_text = user_map.get(cid)
        last_idx = len(evs) - 1
        for idx, ev in enumerate(evs):
            if not isinstance(ev, dict):
                continue
            text = str(ev.get("text") or "")
            if not text:
                continue
            flags = []
            if row.get("budget_forced_truncation"):
                flags.append("budget_forced_truncation")
            if row.get("hit_max_new_tokens"):
                flags.append("hit_max_new_tokens")
            ev_trunc = bool(
                len(text) >= 160
                or (row_trunc and idx == last_idx and not ends_sentence_final(text))
            )
            utts.append(
                make_utterance(
                    "a4_g10_repair_001",
                    arm,
                    conv,
                    (int(row.get("call_index", 0)), idx),
                    text,
                    user_text=user_text,
                    event_truncated=ev_trunc,
                    truncation_flags=flags if ev_trunc else [],
                )
            )
    record_stats = {
        "truncation_applicable": True,
        "records_total": len(rows),
        "records_truncated": sum(trunc_by_cond.values()),
        "by_condition": {
            m: {
                "truncation_applicable": True,
                "records_total": records_by_cond[m],
                "records_truncated": trunc_by_cond[m],
            }
            for m in sorted(records_by_cond)
        },
    }
    extra = {
        "source_git_commit": G10_COMMIT,
        "source_git_path": G10_RAW_PATH,
        "excluded_from_g1_evidence": True,
        "conditions_with_zero_emitted_events": sorted(gap_conds),
        "note": "G10 constrained SchemaFsm vs compact-schema baseline. Audited only as excluded diagnostic material; never G1 quality evidence.",
    }
    corpus = finish_corpus(
        "a4_g10_repair_001",
        "A4-G10-REPAIR-001 48 CPU calls (24 constrained SchemaFsm + 24 compact-schema baseline), 0.5B Qwen2.5 CPU",
        "excluded_g10_diagnostic_only",
        f"git:{G10_COMMIT}:{G10_RAW_PATH}",
        data,
        utts,
        record_stats,
        taxonomy,
        compiled,
        extra,
    )
    return corpus, None


def summary_row(corpus: dict) -> dict:
    m = corpus["metrics"]
    return {
        "role": corpus["role"],
        "g1_evidence": False,
        "utterances": corpus["utterances"],
        "semantic_repetition_event_rate": m["semantic_repetition"]["repetition_event_rate"],
        "adjacent_high_overlap_pair_rate": m["semantic_repetition"]["adjacent_pair_rate"],
        "user_echo_rate": m["user_echo"]["echo_rate"],
        "user_echo_denominator": m["user_echo"]["utterances_with_user_message"],
        "record_truncation_rate": m["mid_utterance_truncation"]["record_truncation_rate"],
        "event_truncation_rate": m["mid_utterance_truncation"]["event_rate"],
        "prompt_meta_leakage_rate": m["prompt_meta_leakage"]["rate"],
        "example_mimicry_rate": m["example_mimicry"]["rate"],
    }


def run_audit(taxonomy_path: Path = DEFAULT_TAXONOMY):
    taxonomy = load_json(taxonomy_path)
    taxonomy_bytes = taxonomy_path.read_bytes()
    compiled = compile_meta_patterns(taxonomy)
    corpora = {}
    notes = []
    for builder in (
        audit_a3_continuous,
        audit_a3_realtime,
        audit_a2_realtime_baseline,
        audit_a4_e1_teacher,
    ):
        corpus = builder(taxonomy, compiled)
        if corpus is not None:
            corpora[corpus["corpus_key"]] = corpus
    g10_corpus, g10_note = audit_a4_g10_repair(taxonomy, compiled)
    if g10_corpus is not None:
        corpora[g10_corpus["corpus_key"]] = g10_corpus
    if g10_note:
        notes.append(g10_note)

    # Also summarize G10 constrained-only condition in headline metrics so it is
    # visible without treating it as G1 evidence.
    headline = {k: summary_row(v) for k, v in corpora.items()}
    if "a4_g10_repair_001" in corpora and "constrained_schema_fsm" in corpora["a4_g10_repair_001"]["by_condition"]:
        g10c = corpora["a4_g10_repair_001"]["by_condition"]["constrained_schema_fsm"]
        m = g10c["metrics"]
        headline["a4_g10_repair_001:constrained_schema_fsm"] = {
            "role": "excluded_g10_diagnostic_only",
            "g1_evidence": False,
            "utterances": g10c.get("utterances"),
            "semantic_repetition_event_rate": m["semantic_repetition"]["repetition_event_rate"],
            "adjacent_high_overlap_pair_rate": m["semantic_repetition"]["adjacent_pair_rate"],
            "user_echo_rate": m["user_echo"]["echo_rate"],
            "user_echo_denominator": m["user_echo"]["utterances_with_user_message"],
            "record_truncation_rate": m["mid_utterance_truncation"]["record_truncation_rate"],
            "event_truncation_rate": m["mid_utterance_truncation"]["event_rate"],
            "prompt_meta_leakage_rate": m["prompt_meta_leakage"]["rate"],
            "example_mimicry_rate": m["example_mimicry"]["rate"],
        }
    if "a4_g10_repair_001" in corpora and "baseline_compact_schema_prompt" in corpora["a4_g10_repair_001"]["by_condition"]:
        g10b = corpora["a4_g10_repair_001"]["by_condition"]["baseline_compact_schema_prompt"]
        m = g10b["metrics"]
        headline["a4_g10_repair_001:baseline_compact_schema_prompt"] = {
            "role": "excluded_g10_diagnostic_only",
            "g1_evidence": False,
            "utterances": g10b.get("utterances"),
            "semantic_repetition_event_rate": m["semantic_repetition"]["repetition_event_rate"],
            "adjacent_high_overlap_pair_rate": m["semantic_repetition"]["adjacent_pair_rate"],
            "user_echo_rate": m["user_echo"]["echo_rate"],
            "user_echo_denominator": m["user_echo"]["utterances_with_user_message"],
            "record_truncation_rate": m["mid_utterance_truncation"]["record_truncation_rate"],
            "event_truncation_rate": m["mid_utterance_truncation"]["event_rate"],
            "prompt_meta_leakage_rate": m["prompt_meta_leakage"]["rate"],
            "example_mimicry_rate": m["example_mimicry"]["rate"],
        }

    return {
        "schema": "engawa-g1-failure-audit-v1",
        "goal_id": "G1",
        "generated_jst": datetime.now(JST).isoformat(timespec="seconds"),
        "status": "DIAGNOSTIC_SCREENING_ONLY",
        "evidence_role": "DIAGNOSTIC_SCREENING_ONLY",
        "achieved_claim": False,
        "passed": False,
        "goal_status": "RESEARCHING",
        "gpu_used": False,
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "taxonomy": {
            "path": taxonomy_path.relative_to(REPO_ROOT).as_posix() if taxonomy_path.is_relative_to(REPO_ROOT) else str(taxonomy_path),
            "sha256": sha256_bytes(taxonomy_bytes),
            "achievement_claim_allowed": taxonomy.get("achievement_claim_allowed"),
            "categories": sorted(taxonomy["categories"].keys()),
        },
        "headline_metrics": headline,
        "corpora": corpora,
        "notes": notes
        + [
            "All rates are deterministic heuristic screening flags from the preregistered taxonomy; they are not human ratings or independent judge scores.",
            "G10 constrained/baseline runs are included only as excluded diagnostic material and do not count as G1 evidence.",
            "A3 and A4-E1 rows are historical/pilot artifacts screened here for diagnostics only, not new G1 gate results.",
            "a3_continuous conversation keys include method ('<method>:<cid>') so C_normal and D_continuous never interleave in adjacent-pair repetition screening.",
        ],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--taxonomy", default=str(DEFAULT_TAXONOMY))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    result = run_audit(Path(args.taxonomy))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print("G1_FAILURE_AUDIT_DONE", out)
    for key, row in result["headline_metrics"].items():
        print(
            key,
            "n=", row["utterances"],
            "rep=", row["semantic_repetition_event_rate"],
            "echo=", row["user_echo_rate"],
            "rec_trunc=", row["record_truncation_rate"],
            "event_trunc=", row["event_truncation_rate"],
            "meta=", row["prompt_meta_leakage_rate"],
            "mimic=", row["example_mimicry_rate"],
        )


if __name__ == "__main__":
    main()
