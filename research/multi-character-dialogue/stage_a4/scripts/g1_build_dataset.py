#!/usr/bin/env python3
"""G1-DATA-001: build the curated, license-audited G1 alignment seed dataset.

CPU only. Reads the explicitly authored seed source JSON, normalizes each turn
to C_normal's concise reply-first JSON-events format, runs the preregistered
hard-negative screening filter, checks zero copying against all held-out G1/A3/A4
contexts and G10 one-shot outputs, and writes provenance JSON + JSONL artifacts.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import re
import json
import statistics
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]
STAGE_A3 = RESEARCH_DIR / "stage_a3"
for _p in (HERE, STAGE_A3 / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_authored_contexts as authored  # noqa: E402
import g1_failure_audit as audit  # noqa: E402
from a3_contexts import make_contexts  # noqa: E402

DEFAULT_SOURCE = STAGE_A4 / "data" / "g1_alignment_seed_source.json"
DEFAULT_SEEDS_OUT = STAGE_A4 / "data" / "g1_alignment_seeds.jsonl"
DEFAULT_NEG_OUT = STAGE_A4 / "data" / "g1_alignment_hard_negatives.jsonl"
DEFAULT_PROVENANCE = STAGE_A4 / "results" / "g1_dataset_provenance.json"
DEFAULT_TAXONOMY = STAGE_A4 / "results" / "g1_rejection_taxonomy.json"

G10_COMMIT = "d8390a2"
G10_CONTEXTS_PATH = "research/multi-character-dialogue/stage_a4/scripts/g10_contexts.py"
G10_RAW_PATH = "research/multi-character-dialogue/stage_a4/results/a4_g10_repair_raw.jsonl"
FILTER_CATEGORIES = [
    "semantic_repetition",
    "user_echo",
    "fragmented_ending",
    "example_mimicry",
    "prompt_meta_leakage",
]
JST = timezone(timedelta(hours=9))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def norm_text(s) -> str:
    return audit.norm_text(s)


_SPEAKER_PREFIX_RE = re.compile(r"^\s*(?:(?:キャラクター)?[AB]|ユーザー|USER|ユーザ)\s*[:：]\s*")


def strip_speaker_prefix(s) -> str:
    return _SPEAKER_PREFIX_RE.sub("", str(s or ""), count=1).strip()


def ngrams(s: str, n: int) -> set[str]:
    s = norm_text(s)
    return {s[i : i + n] for i in range(len(s) - n + 1)} if len(s) >= n else set()


def build_prompt(ctx: dict, event: dict, user_text: str | None) -> str:
    """C_normal's concise prompt format (run_a4_e1_teacher.build_normal_prompt)."""
    return "\n".join(
        [
            f"キャラクターA: {ctx['persona_a']}",
            f"キャラクターB: {ctx['persona_b']}",
            f"場面: {ctx['world']}",
            f"現在の画面: {json.dumps(event, ensure_ascii=False)}",
            f"ユーザーの最新発言: {user_text if user_text else 'なし'}",
            "この場面でキャラクターAとBの短い掛け合いを最大4発言生成してください。未来の出来事は捏造しない。説明やメタ発言は禁止。",
            "出力は次の構造のJSONオブジェクトのみ（例文なし）: {\"events\":[{\"speaker\":\"<AまたはB>\",\"kind\":\"<kind>\",\"text\":\"<日本語の発言>\",\"emotion\":\"<emotion>\",\"stance\":\"<stance>\",\"reply_to\":<整数|\"user\"|null>,\"timing_ms\":<整数|null>,\"memory_ids\":[],\"validity_condition\":\"<条件>\"}]}",
        ]
    )


def normalize_target_events(raw_events: list[dict]) -> list[dict]:
    target = []
    for idx, ev in enumerate(raw_events):
        timing = ev.get("timing_ms")
        if timing is None:
            timing = (idx + 1) * 300
        target.append(
            {
                "speaker": ev["speaker"],
                "kind": ev.get("kind", "dialogue"),
                "text": ev["text"],
                "emotion": ev.get("emotion", "neutral"),
                "stance": ev.get("stance", "neutral"),
                "reply_to": ev.get("reply_to"),
                "timing_ms": int(timing),
                "memory_ids": list(ev.get("memory_ids") or []),
                "validity_condition": str(ev.get("validity_condition") or "true"),
            }
        )
    return target


def completion_json(target_events: list[dict]) -> str:
    return json.dumps({"events": target_events}, ensure_ascii=False, separators=(",", ":"))


def detect_violations(texts: list[str], user_text: str | None, taxonomy: dict, compiled) -> dict[str, list[str]]:
    """Deterministic hard-negative filter using preregistered G1 screening taxonomy."""
    th = taxonomy["thresholds"]
    out: dict[str, list[str]] = {}

    def add(cat: str, reason: str):
        out.setdefault(cat, []).append(reason)

    for i, t in enumerate(texts):
        if not audit.ends_sentence_final(t):
            add("fragmented_ending", f"event[{i}] does not end with sentence-final punctuation: {t[-20:]}")
        if audit.intra_repetition(t, th):
            add("semantic_repetition", f"event[{i}] fails intra-utterance repetition screen")
        kind = audit.example_mimicry_kind(t, taxonomy)
        if kind:
            add("example_mimicry", f"event[{i}] {kind} match against known example lines")
        hits = audit.meta_leakage_matches(t, compiled)
        if hits:
            add("prompt_meta_leakage", f"event[{i}] matched {hits[0]['pattern']}")
        if user_text and audit.user_echo_hit(t, user_text, th):
            add("user_echo", f"event[{i}] repeats user_text")
    for i, (a, b) in enumerate(zip(texts, texts[1:])):
        jac = audit.jaccard(a, b)
        cont = audit.containment(a, b)
        short_len = min(len(norm_text(a)), len(norm_text(b)))
        if jac >= th["bigram_jaccard_repetition"] or (
            short_len >= th["min_chars_repetition"] and cont >= th["containment_repetition"]
        ):
            add(
                "semantic_repetition",
                f"adjacent pair {i}-{i+1} jaccard={jac:.3f} containment={cont:.3f}",
            )
    return out


def validate_reply_first_and_structure(ctx_turn: dict, target_events: list[dict], completion: str) -> None:
    if not (2 <= len(target_events) <= 4):
        raise AssertionError(f"event count out of range: {len(target_events)}")
    user_text = ctx_turn.get("user_text")
    texts = [e["text"] for e in target_events]
    if len({norm_text(t) for t in texts}) != len(texts):
        raise AssertionError("duplicate normalized utterance within record")
    for idx, e in enumerate(target_events):
        if e["speaker"] not in ("A", "B"):
            raise AssertionError(f"bad speaker: {e['speaker']}")
        if not (4 <= len(e["text"]) <= 80):
            raise AssertionError(f"utterance length out of range: {len(e['text'])}")
        rt = e["reply_to"]
        if user_text:
            if idx == 0:
                if rt != "user":
                    raise AssertionError("user-present record must be reply_first with reply_to='user'")
            elif rt == "user":
                raise AssertionError("only the first event may reply_to='user'")
            elif rt is not None and not (isinstance(rt, int) and 0 <= rt < idx):
                raise AssertionError(f"invalid reply_to at index {idx}: {rt}")
        else:
            if rt == "user":
                raise AssertionError("reply_to='user' without user_text")
            if rt is not None and not (isinstance(rt, int) and 0 <= rt < idx):
                raise AssertionError(f"invalid reply_to at index {idx}: {rt}")
    parsed = json.loads(completion)
    if list(parsed.keys()) != ["events"] or len(parsed["events"]) != len(target_events):
        raise AssertionError("completion JSON does not match target events")


def build_record(ctx: dict, turn_idx: int, turn: dict, source_hash: str, builder_hash: str, taxonomy_hash: str, taxonomy: dict, compiled) -> dict:
    event = turn["event"]
    user_text = turn.get("user_text")
    target_events = normalize_target_events(turn["events"])
    completion = completion_json(target_events)
    prompt = build_prompt(ctx, event, user_text)
    texts = [e["text"] for e in target_events]
    violations = detect_violations(texts, user_text, taxonomy, compiled)
    if violations:
        raise AssertionError(f"accepted seed {ctx['context_id']} turn {turn_idx} failed filter: {violations}")
    validate_reply_first_and_structure(turn, target_events, completion)
    return {
        "record_id": f"g1d_sft_{int(ctx['context_id'][-2:]) * 10 + turn_idx + 1:03d}",
        "source_id": f"{ctx['context_id']}_turn{turn_idx}",
        "dataset_id": "engawa-g1-alignment-seeds-v1",
        "format": "C_normal_reply_first_json_events_v1",
        "license": "CC0-1.0",
        "license_status": "PROJECT_ORIGINAL_SYNTHETIC_CC0",
        "provenance": {
            "source_path": "stage_a4/data/g1_alignment_seed_source.json",
            "source_sha256": source_hash,
            "builder_path": "stage_a4/scripts/g1_build_dataset.py",
            "builder_sha256": builder_hash,
            "taxonomy_sha256": taxonomy_hash,
            "authorship": "AI-assisted project-original synthetic seed (opencode-go/deepseek-v4.1-flash via OpenCode); no copied human or third-party text",
            "human_authored": False,
            "third_party_text": False,
            "reviewer_verification": {
                "automated_reviewer": "stage_a4/scripts/g1_build_dataset.py",
                "automated_checks_passed": True,
                "independent_human_review": False,
                "status": "PENDING_INDEPENDENT_HUMAN_REVIEW",
            },
        },
        "meta": {
            "context_id": ctx["context_id"],
            "scenario": ctx["scenario"],
            "turn_index": turn_idx,
            "relationship_stage": ctx["relationship_stage"],
            "user_text": user_text,
            "reply_first": bool(user_text),
            "event": event,
        },
        "prompt": prompt,
        "completion": completion,
        "target_events": target_events,
        "filter": {"passed": True, "violations": {}, "categories_checked": FILTER_CATEGORIES},
    }


def _collect_strings(obj) -> list[str]:
    out = []
    if isinstance(obj, str):
        if obj.strip():
            out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_collect_strings(v))
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out.extend(_collect_strings(v))
    return out


def _git_show(commit: str, path: str) -> bytes | None:
    try:
        return subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=str(REPO_ROOT), stderr=subprocess.DEVNULL)
    except Exception:
        return None


def parse_g10_contexts_source(src: str) -> list:
    """AST-literal parsing of G10_CONTEXTS without executing the source."""
    tree = ast.parse(src, filename=G10_CONTEXTS_PATH)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "G10_CONTEXTS":
                    return ast.literal_eval(node.value)
    raise ValueError("G10_CONTEXTS assignment not found")


def collect_heldout_context_corpora() -> tuple[dict[str, list[str]], dict]:
    """Collect all held-out context strings: new G1 16 + legacy A3/A4 offsets + G10."""
    corpora: dict[str, list[str]] = {}
    meta: dict = {}

    new_ctx = authored.make_g1_contexts()
    new_strings = []
    for c in new_ctx:
        new_strings.extend([c["persona_a"], c["persona_b"], c["relationship_stage"], c["scene"]["world"], c["scene"]["event_desc"]])
        new_strings.extend(m["text"] for m in c["memories"])
        new_strings.extend(e["description"] for e in c["events"])
        new_strings.extend(j for j in c["relationship_init"]["a_b"].get("inside_jokes", []))
    corpora["g1_authored_16"] = new_strings
    meta["g1_authored_16"] = {"n_contexts": len(new_ctx), "n_strings": len(new_strings), "source": "stage_a4/scripts/g1_authored_contexts.py:make_g1_contexts"}

    legacy_strings = []
    legacy_offsets = [0, 40, 80, 100, 200, 300, 400]
    for off in legacy_offsets:
        for c in make_contexts(n=16, offset=off):
            legacy_strings.extend([c["persona_a"], c["persona_b"], c["relationship_stage"], c["scene"]["world"], c["scene"]["event_desc"]])
            legacy_strings.extend(m["text"] for m in c["memories"])
            legacy_strings.extend(e["description"] for e in c["events"])
            legacy_strings.extend(j for j in c["relationship_init"]["a_b"].get("inside_jokes", []))
    corpora["legacy_a3_a4_offsets_0_40_80_100_200_300_400"] = legacy_strings
    meta["legacy_a3_a4_offsets_0_40_80_100_200_300_400"] = {
        "offsets": legacy_offsets,
        "n_per_offset": 16,
        "n_strings": len(legacy_strings),
        "source": "stage_a3/scripts/a3_contexts.py:make_contexts",
    }

    g10_ctx_bytes = _git_show(G10_COMMIT, G10_CONTEXTS_PATH)
    g10_raw_bytes = _git_show(G10_COMMIT, G10_RAW_PATH)
    g10_strings = []
    g10_outputs = []
    if g10_ctx_bytes is not None:
        g10_strings.extend(_collect_strings(parse_g10_contexts_source(g10_ctx_bytes.decode("utf-8"))))
    if g10_raw_bytes is not None:
        for line in g10_raw_bytes.decode("utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            g10_outputs.extend(strip_speaker_prefix(str(e.get("text") or "")) for e in row.get("emitted_events") or [] if isinstance(e, dict) and e.get("text"))
    corpora["g10_contexts"] = g10_strings
    meta["g10_contexts"] = {
        "git_commit": G10_COMMIT,
        "path": G10_CONTEXTS_PATH,
        "available": g10_ctx_bytes is not None,
        "n_strings": len(g10_strings),
    }
    meta["g10_one_shot_outputs"] = {
        "git_commit": G10_COMMIT,
        "path": G10_RAW_PATH,
        "available": g10_raw_bytes is not None,
        "n_strings": len(g10_outputs),
    }
    return corpora, {"context_sources": meta, "g10_outputs": g10_outputs}


def collect_existing_g1_outputs() -> tuple[list[str], dict]:
    outputs = []
    sources = {}
    e1 = STAGE_A4 / "data" / "e1_teacher.jsonl"
    if e1.exists():
        n = 0
        for line in e1.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            for key in ("parsed", "displayed_this_turn", "accepted"):
                for e in row.get(key) or []:
                    if isinstance(e, dict) and e.get("text"):
                        outputs.append(strip_speaker_prefix(e["text"]))
                        n += 1
        sources["stage_a4_e1_teacher"] = {"path": e1.relative_to(REPO_ROOT).as_posix(), "n_strings": n, "available": True}
    for rel in (
        "stage_a3/data/teacher_runs/continuous.jsonl",
        "stage_a3/data/teacher_runs/lookahead.jsonl",
        "stage_a3/data/teacher_runs/preference_candidates.jsonl",
    ):
        p = RESEARCH_DIR / rel
        if not p.exists():
            continue
        n = 0
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            for key in ("parsed", "displayed_this_turn", "accepted", "candidates", "events"):
                val = row.get(key)
                if isinstance(val, list):
                    for e in val:
                        if isinstance(e, dict) and e.get("text"):
                            outputs.append(strip_speaker_prefix(e["text"]))
                            n += 1
        sources[rel] = {"path": rel, "n_strings": n, "available": True}
    sources["g10_one_shot_outputs"] = {"path": f"git:{G10_COMMIT}:{G10_RAW_PATH}", "available": True}
    return outputs, sources


def leak_check_record(record: dict, heldout_strings: list[str], heldout_bigram_sets: list[set[str]], heldout_8grams: set[str], output_strings: list[str], output_bigram_sets: list[set[str]], output_8grams: set[str]) -> dict:
    """Check no exact copy and no shared 8-char substring against held-out material."""
    meta = record["meta"]
    prompt_lines = record["prompt"].split("\n")
    context_fields = [
        strip_speaker_prefix(prompt_lines[0].split(":", 1)[-1]),
        strip_speaker_prefix(prompt_lines[1].split(":", 1)[-1]),
        strip_speaker_prefix(prompt_lines[2].split(":", 1)[-1]),
        meta["event"]["description"],
    ]
    if meta["user_text"]:
        context_fields.append(meta["user_text"])
    dialogue_texts = [strip_speaker_prefix(e["text"]) for e in record["target_events"]]
    all_ours = context_fields + dialogue_texts
    norm_ours = [norm_text(s) for s in all_ours]
    heldout_norm = [norm_text(s) for s in heldout_strings]
    output_norm = [norm_text(s) for s in output_strings]
    exact_ctx = sorted({s for s in norm_ours if s in set(heldout_norm)})
    exact_out = sorted({norm_text(t) for t in dialogue_texts if norm_text(t) in set(output_norm)})
    shared_ctx_8 = sorted({g for s in all_ours for g in ngrams(s, 8) if g in heldout_8grams})
    shared_out_8 = sorted({g for t in dialogue_texts for g in ngrams(t, 8) if g in output_8grams})
    max_jac_ctx = 0.0
    max_jac_out = 0.0
    for s in all_ours:
        gs = audit.bigrams(s)
        if not gs:
            continue
        for hs in heldout_bigram_sets:
            if hs:
                j = len(gs & hs) / len(gs | hs)
                if j > max_jac_ctx:
                    max_jac_ctx = j
        if s in dialogue_texts:
            for os_ in output_bigram_sets:
                if os_:
                    j = len(gs & os_) / len(gs | os_)
                    if j > max_jac_out:
                        max_jac_out = j
    return {
        "exact_matches_vs_heldout_contexts": len(exact_ctx),
        "exact_matches_vs_existing_outputs": len(exact_out),
        "shared_8grams_vs_heldout_contexts": len(shared_ctx_8),
        "shared_8grams_vs_existing_outputs": len(shared_out_8),
        "max_bigram_jaccard_vs_heldout_contexts": round(max_jac_ctx, 4),
        "max_bigram_jaccard_vs_existing_outputs": round(max_jac_out, 4),
        "passed": not exact_ctx and not exact_out and not shared_ctx_8 and not shared_out_8,
    }


def build_dataset(source_path: Path = DEFAULT_SOURCE, taxonomy_path: Path = DEFAULT_TAXONOMY):
    source_bytes = source_path.read_bytes()
    source_hash = sha256_bytes(source_bytes)
    builder_hash = sha256_file(Path(__file__).resolve())
    taxonomy_bytes = taxonomy_path.read_bytes()
    taxonomy_hash = sha256_bytes(taxonomy_bytes)
    taxonomy = json.loads(taxonomy_bytes.decode("utf-8"))
    compiled = audit.compile_meta_patterns(taxonomy)
    source = json.loads(source_bytes.decode("utf-8"))

    seeds = []
    for ctx in source["contexts"]:
        for turn_idx, turn in enumerate(ctx["turns"]):
            seeds.append(build_record(ctx, turn_idx, turn, source_hash, builder_hash, taxonomy_hash, taxonomy, compiled))

    # Hard-negative candidates must all be rejected and must demonstrate every filter category.
    hard_negatives = []
    detected_by_category = Counter()
    for cand in source["hard_negatives"]:
        target_events = normalize_target_events(cand["events"])
        completion = completion_json(target_events)
        prompt = build_prompt(cand, cand["event"], cand.get("user_text"))
        texts = [e["text"] for e in target_events]
        violations = detect_violations(texts, cand.get("user_text"), taxonomy, compiled)
        expected = cand["expected_violation"]
        if expected not in violations:
            raise AssertionError(f"hard negative {cand['candidate_id']} expected {expected} but got {sorted(violations)}")
        for cat in violations:
            detected_by_category[cat] += 1
        record = {
            "candidate_id": cand["candidate_id"],
            "source_id": cand["candidate_id"],
            "expected_violation": expected,
            "detected_violations": violations,
            "violation_categories": sorted(violations),
            "filter_passed": False,
            "prompt": prompt,
            "completion": completion,
            "target_events": target_events,
            "meta": {
                "context_id": cand["context_id"],
                "scenario": "hard_negative_candidate",
                "user_text": cand.get("user_text"),
                "event": cand["event"],
            },
        }
        hard_negatives.append(record)

    # Leak checks against every held-out context source and existing / G10 outputs.
    heldout_corpora, extra = collect_heldout_context_corpora()
    g10_outputs = extra["g10_outputs"]
    existing_outputs, existing_sources = collect_existing_g1_outputs()
    output_corpus = g10_outputs + existing_outputs
    all_heldout_strings = [s for vals in heldout_corpora.values() for s in vals]
    heldout_bigram_sets = [audit.bigrams(s) for s in all_heldout_strings]
    heldout_8grams = {g for s in all_heldout_strings for g in ngrams(s, 8)}
    output_bigram_sets = [audit.bigrams(s) for s in output_corpus]
    output_8grams = {g for s in output_corpus for g in ngrams(s, 8)}
    for rec in seeds:
        lc = leak_check_record(rec, all_heldout_strings, heldout_bigram_sets, heldout_8grams, output_corpus, output_bigram_sets, output_8grams)
        rec["leak_check"] = lc
        if not lc["passed"]:
            raise AssertionError(f"leak check failed for {rec['record_id']}: {lc}")

    # Context-id disjointness against all known held-out context ids.
    heldout_ids = {c["context_id"] for c in authored.make_g1_contexts()}
    for off in [0, 40, 80, 100, 200, 300, 400]:
        heldout_ids |= {c["context_id"] for c in make_contexts(n=16, offset=off)}
    source_ctx_ids = {c["context_id"] for c in source["contexts"]}
    if source_ctx_ids & heldout_ids:
        raise AssertionError(f"dataset context ids overlap held-out ids: {source_ctx_ids & heldout_ids}")

    # Ensure accepted records have no cross-record duplicate utterances.
    all_texts = [e["text"] for r in seeds for e in r["target_events"]]
    if len({norm_text(t) for t in all_texts}) != len(all_texts):
        dup = [t for t, n in Counter(norm_text(t) for t in all_texts).items() if n > 1]
        raise AssertionError(f"duplicate accepted utterances across records: {dup[:5]}")

    # Stats.
    all_user_records = [r for r in seeds if r["meta"]["user_text"]]
    all_nonuser_records = [r for r in seeds if not r["meta"]["user_text"]]
    user_reply_first = sum(1 for r in all_user_records if r["target_events"][0]["reply_to"] == "user")
    nonuser_reply_user = sum(1 for r in all_nonuser_records if any(e["reply_to"] == "user" for e in r["target_events"]))
    event_counts = Counter(len(r["target_events"]) for r in seeds)
    first_speakers = Counter(r["target_events"][0]["speaker"] for r in seeds)
    kind_counts = Counter(e["kind"] for r in seeds for e in r["target_events"])
    validity_counts = Counter(e["validity_condition"] for r in seeds for e in r["target_events"])
    timing_values = [e["timing_ms"] for r in seeds for e in r["target_events"]]
    memory_tagged = sum(1 for r in seeds for e in r["target_events"] if e["memory_ids"])
    char_lengths = [len(e["text"]) for r in seeds for e in r["target_events"]]
    max_jac_ctx = max(r["leak_check"]["max_bigram_jaccard_vs_heldout_contexts"] for r in seeds)
    max_jac_out = max(r["leak_check"]["max_bigram_jaccard_vs_existing_outputs"] for r in seeds)
    expected_neg_counts = Counter(r["expected_violation"] for r in hard_negatives)
    return {
        "source": source,
        "source_hash": source_hash,
        "builder_hash": builder_hash,
        "taxonomy_hash": taxonomy_hash,
        "seeds": seeds,
        "hard_negatives": hard_negatives,
        "detected_by_category": dict(detected_by_category),
        "expected_neg_counts": dict(expected_neg_counts),
        "heldout_corpora_meta": extra["context_sources"],
        "existing_output_sources": existing_sources,
        "all_heldout_strings_count": len(all_heldout_strings),
        "output_corpus_count": len(output_corpus),
        "g10_output_count": len(g10_outputs),
        "existing_output_count": len(existing_outputs),
        "stats": {
            "accepted_seeds": len(seeds),
            "rejected_hard_negatives": len(hard_negatives),
            "source_contexts": len(source["contexts"]),
            "user_turn_records": len(all_user_records),
            "non_user_turn_records": len(all_nonuser_records),
            "user_records_reply_first": user_reply_first,
            "user_records_reply_first_rate": round(user_reply_first / len(all_user_records), 4) if all_user_records else None,
            "non_user_records_with_reply_to_user": nonuser_reply_user,
            "event_count_distribution": {str(k): v for k, v in sorted(event_counts.items())},
            "first_speaker_counts": {str(k): v for k, v in sorted(first_speakers.items())},
            "kind_distribution": {str(k): v for k, v in sorted(kind_counts.items())},
            "validity_condition_distribution": {str(k): v for k, v in sorted(validity_counts.items())},
            "timing_ms_min": min(timing_values),
            "timing_ms_max": max(timing_values),
            "timing_ms_unique_count": len(set(timing_values)),
            "events_with_memory_ids": memory_tagged,
            "utterances": len(all_texts),
            "mean_chars_per_utterance": round(statistics.mean(char_lengths), 2),
            "min_chars_per_utterance": min(char_lengths),
            "max_chars_per_utterance": max(char_lengths),
            "mean_events_per_record": round(len(all_texts) / len(seeds), 3),
            "unique_utterances": len({norm_text(t) for t in all_texts}),
            "max_bigram_jaccard_vs_heldout_contexts": round(max_jac_ctx, 4),
            "max_bigram_jaccard_vs_existing_outputs": round(max_jac_out, 4),
        },
    }


def write_dataset(bundle: dict, seeds_out: Path, neg_out: Path, provenance_out: Path, source_path: Path, taxonomy_path: Path):
    seeds_lines = "\n".join(json.dumps(r, ensure_ascii=False) for r in bundle["seeds"]) + "\n"
    neg_lines = "\n".join(json.dumps(r, ensure_ascii=False) for r in bundle["hard_negatives"]) + "\n"
    seeds_out.parent.mkdir(parents=True, exist_ok=True)
    seeds_out.write_text(seeds_lines, encoding="utf-8", newline="\n")
    neg_out.write_text(neg_lines, encoding="utf-8", newline="\n")
    seeds_sha = sha256_bytes(seeds_lines.encode("utf-8"))
    neg_sha = sha256_bytes(neg_lines.encode("utf-8"))
    stats = bundle["stats"]
    provenance = {
        "schema": "engawa-g1-dataset-provenance-v1",
        "dataset_id": "engawa-g1-alignment-seeds-v1",
        "experiment_id": "G1-DATA-001",
        "generated_jst": datetime.now(JST).isoformat(timespec="seconds"),
        "status": "PARKED_FOR_SFT_PENDING_INDEPENDENT_HUMAN_REVIEW",
        "dataset_parked_for_sft": True,
        "sft_blocked": True,
        "sft_block_reason": "Independent human review/edit of revised G1-DATA-002 seeds is unavailable in this CPU-only turn; dataset is parked and no GPU SFT/DPO is authorized.",
        "g1_evidence": False,
        "gpu_used": False,
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "achieved_claim": False,
        "passed": False,
        "goal_status": "RESEARCHING",
        "scope": "Small CPU-only alignment SFT seed dataset (32 accepted turns + 10 rejected hard negatives) normalized to C_normal's concise reply-first JSON-events format. Not a model evaluation or G1 achievement claim.",
        "license_audit": {
            "dataset_license": "CC0-1.0",
            "license_status": "PROJECT_ORIGINAL_SYNTHETIC_CC0",
            "third_party_sources": [],
            "copied_g1_contexts_or_g10_outputs": False,
            "human_authored": False,
            "authorship": bundle["source"]["authorship"],
            "license_note": bundle["source"]["license_note"],
            "reviewer_verification": {
                "automated_reviewer": "stage_a4/scripts/g1_build_dataset.py",
                "automated_checks_passed": True,
                "independent_human_review": False,
                "status": "PENDING_INDEPENDENT_HUMAN_REVIEW",
                "training_gate": "PARKED: Do not run GPU SFT/DPO until an independent reviewer/human verifies license provenance, Japanese naturalness, and the G1-DATA-002 revisions (first-speaker balance, event-count variation, per-event metadata, ctx01 fixes).",
            "dataset_parked_for_sft": True,
            "sft_blocked": True,
            },
        },
        "source": {
            "path": source_path.relative_to(REPO_ROOT).as_posix() if source_path.is_relative_to(REPO_ROOT) else str(source_path),
            "sha256": bundle["source_hash"],
            "schema": bundle["source"]["schema"],
        },
        "builder": {"path": "stage_a4/scripts/g1_build_dataset.py", "sha256": bundle["builder_hash"]},
        "taxonomy": {"path": taxonomy_path.relative_to(REPO_ROOT).as_posix() if taxonomy_path.is_relative_to(REPO_ROOT) else str(taxonomy_path), "sha256": bundle["taxonomy_hash"]},
        "counts": {
            "accepted_seeds": stats["accepted_seeds"],
            "rejected_hard_negatives": stats["rejected_hard_negatives"],
            "source_contexts": stats["source_contexts"],
            "user_turn_records": stats["user_turn_records"],
            "non_user_turn_records": stats["non_user_turn_records"],
            "utterances": stats["utterances"],
        },
        "stats": stats,
        "reply_first_contract": {
            "format": "C_normal_reply_first_json_events_v1",
            "prompt_source": "run_a4_e1_teacher.build_normal_prompt (concise C_normal prompt, no A3/A4 state scaffold)",
            "user_records_reply_first": stats["user_records_reply_first"],
            "user_records_total": stats["user_turn_records"],
            "user_records_reply_first_rate": stats["user_records_reply_first_rate"],
            "non_user_records_with_reply_to_user": stats["non_user_records_with_reply_to_user"],
            "strict_json_serialization": "single json.dumps object {'events':[...]} with nine C_normal fields per event",
        },
        "filtering": {
            "categories": FILTER_CATEGORIES,
            "thresholds": json.loads((STAGE_A4 / "results" / "g1_rejection_taxonomy.json").read_text(encoding="utf-8"))["thresholds"],
            "accepted_zero_violations": all(r["filter"]["passed"] and not r["filter"]["violations"] for r in bundle["seeds"]),
            "hard_negatives_all_rejected": all((not r["filter_passed"]) and r["detected_violations"] for r in bundle["hard_negatives"]),
            "expected_hard_negative_counts": bundle["expected_neg_counts"],
            "detected_rejection_category_counts": bundle["detected_by_category"],
            "all_five_categories_demonstrated": all(cat in bundle["detected_by_category"] for cat in FILTER_CATEGORIES),
            "hard_negative_summaries": [
                {
                    "candidate_id": r["candidate_id"],
                    "expected_violation": r["expected_violation"],
                    "violation_categories": r["violation_categories"],
                    "rejection_reasons": r["detected_violations"],
                }
                for r in bundle["hard_negatives"]
            ],
        },
        "leak_check": {
            "method": "NFKC+whitespace-stripped normalized exact comparison and shared character 8-gram check against all held-out context strings and existing/G10 output strings; character-bigram Jaccard tracked as similarity diagnostic.",
            "heldout_context_sources": bundle["heldout_corpora_meta"],
            "existing_output_sources": bundle["existing_output_sources"],
            "counts": {
                "heldout_context_strings": bundle["all_heldout_strings_count"],
                "g10_one_shot_output_strings": bundle["g10_output_count"],
                "existing_g1_a3_output_strings": bundle["existing_output_count"],
                "output_corpus_strings": bundle["output_corpus_count"],
            },
            "accepted_records_checked": len(bundle["seeds"]),
            "exact_matches_vs_heldout_contexts": 0,
            "exact_matches_vs_existing_outputs": 0,
            "shared_8grams_vs_heldout_contexts": 0,
            "shared_8grams_vs_existing_outputs": 0,
            "max_bigram_jaccard_vs_heldout_contexts": stats["max_bigram_jaccard_vs_heldout_contexts"],
            "max_bigram_jaccard_vs_existing_outputs": stats["max_bigram_jaccard_vs_existing_outputs"],
            "context_id_overlap_with_heldout": 0,
            "all_accepted_records_passed": True,
        },
        "artifacts": {
            "seeds_jsonl": seeds_out.relative_to(REPO_ROOT).as_posix() if seeds_out.is_relative_to(REPO_ROOT) else str(seeds_out),
            "seeds_jsonl_sha256": seeds_sha,
            "seeds_jsonl_bytes": len(seeds_lines.encode("utf-8")),
            "hard_negatives_jsonl": neg_out.relative_to(REPO_ROOT).as_posix() if neg_out.is_relative_to(REPO_ROOT) else str(neg_out),
            "hard_negatives_jsonl_sha256": neg_sha,
            "hard_negatives_jsonl_bytes": len(neg_lines.encode("utf-8")),
            "provenance_json": provenance_out.relative_to(REPO_ROOT).as_posix() if provenance_out.is_relative_to(REPO_ROOT) else str(provenance_out),
        },
        "accepted_record_ids": [r["record_id"] for r in bundle["seeds"]],
        "rejected_candidate_ids": [r["candidate_id"] for r in bundle["hard_negatives"]],
        "limitations": [
            "Seeds are AI-assisted project-original synthetic text, not human-authored; CC0 provenance is clear but independent human review/human-authored curation is still required before GPU training. Dataset is parked for SFT.",
            "G1-DATA-002 revisions (ctx01 naturalness fixes, balanced A/B first speaker, varied 2-4 event counts, per-event kind/timing_ms/memory_ids/validity_condition) were made by the AI author and still require independent human review/edit.",
            "Small size (32 accepted turns, 10 hard negatives) is sufficient only for a pilot SFT feasibility test, not a final alignment corpus.",
            "Leak checks prove absence of copied substrings/8-grams against collected held-out contexts and outputs, not semantic independence of every concept.",
            "No model training, GPU spend, human rating, or G1 quality claim was made; G1 remains RESEARCHING with passed=false/achieved=false.",
        ],
        "g1_status": {"goal_status": "RESEARCHING", "passed": False, "achieved": False, "achieved_claim": False, "g1_evidence": False},
    }
    provenance_out.parent.mkdir(parents=True, exist_ok=True)
    provenance_out.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return provenance, seeds_sha, neg_sha


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=str(DEFAULT_SOURCE))
    ap.add_argument("--taxonomy", default=str(DEFAULT_TAXONOMY))
    ap.add_argument("--seeds-out", default=str(DEFAULT_SEEDS_OUT))
    ap.add_argument("--neg-out", default=str(DEFAULT_NEG_OUT))
    ap.add_argument("--provenance-out", default=str(DEFAULT_PROVENANCE))
    args = ap.parse_args()
    source_path = Path(args.source)
    taxonomy_path = Path(args.taxonomy)
    bundle = build_dataset(source_path, taxonomy_path)
    provenance, seeds_sha, neg_sha = write_dataset(
        bundle, Path(args.seeds_out), Path(args.neg_out), Path(args.provenance_out), source_path, taxonomy_path
    )
    print("G1_BUILD_DATASET_DONE", args.seeds_out, args.neg_out, args.provenance_out)
    print("accepted", provenance["counts"]["accepted_seeds"], "rejected", provenance["counts"]["rejected_hard_negatives"])
    print("stats", json.dumps(provenance["stats"], ensure_ascii=False))
    print("detected", json.dumps(provenance["filtering"]["detected_rejection_category_counts"], ensure_ascii=False))
    print("leak", json.dumps(provenance["leak_check"]["counts"], ensure_ascii=False))
    print("seeds_sha256", seeds_sha, "neg_sha256", neg_sha)


if __name__ == "__main__":
    main()
