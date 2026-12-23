#!/usr/bin/env python3
"""Freeze the R10 holdout, prompts, and preregistered gates BEFORE generation.

Run once before any OpenCode Go/DeepSeek call for G19-R10-COMBINED-CONTRACT-001.
"""
from __future__ import annotations
import collections
import hashlib
import json
import random
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import a72_core as C
import r10_prompts as RP

DATA = ROOT / "data"
SEED_HOLDOUT = 20261224
SEED_ORDER = 20261225
EXPECTED_SINGLE = 50
EXPECTED_DUO = 50


def now_jst():
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def utype_priority(sc):
    u = sc.get("user_utterance")
    if not u:
        return None, None
    t = C.classify_user_type(u)
    return t, C.PRIORITY_BY_TYPE.get(t)


def main():
    base = C.load_jsonl(DATA / "scenarios_a7.jsonl")
    base_by_id = {r["id"]: r for r in base}
    synth = [r for r in C.load_jsonl(DATA / "scenarios_a72_user.jsonl") if r["id"] not in base_by_id]
    pool = list(base) + synth
    assert len(base_by_id) == 100, len(base_by_id)
    assert len({r["id"] for r in pool}) == len(pool) == 109, len(pool)

    out = []
    for mode, target in (("single", EXPECTED_SINGLE), ("duo", EXPECTED_DUO)):
        mandatory = [r for r in synth if r["mode"] == mode]
        base_mode = [r for r in base if r["mode"] == mode]
        rng = random.Random(SEED_HOLDOUT + (0 if mode == "single" else 1))
        by_genre = collections.defaultdict(list)
        for r in base_mode:
            by_genre[r["genre"]].append(r)
        for g in by_genre:
            rng.shuffle(by_genre[g])
        selected = list(mandatory)
        need = target - len(selected)
        genres = sorted(by_genre)
        pos = {g: 0 for g in genres}
        while need > 0:
            progressed = False
            for g in genres:
                if need <= 0:
                    break
                if pos[g] < len(by_genre[g]):
                    selected.append(by_genre[g][pos[g]])
                    pos[g] += 1
                    need -= 1
                    progressed = True
            if not progressed:
                break
        assert len(selected) == target, (mode, len(selected))
        out.extend(selected)
    assert len(out) == 100 and len({r["id"] for r in out}) == 100
    assert collections.Counter(r["mode"] for r in out) == {"single": 50, "duo": 50}

    # Freeze holdout order: stratify by (mode, P1). First 20 = 5 from each of
    # the 4 strata (10 single / 10 duo, 10 P1 / 10 non-P1).
    strata = collections.defaultdict(list)
    for r in out:
        t, p = utype_priority(r)
        r["_r10_user_type"] = t
        r["_r10_priority"] = p
        strata[(r["mode"], p == "P1")].append(r)
    rng_order = random.Random(SEED_ORDER)
    for k in strata:
        strata[k].sort(key=lambda x: x["id"])
        rng_order.shuffle(strata[k])
    order_keys = [("single", True), ("single", False), ("duo", True), ("duo", False)]
    ordered = []
    idx = 0
    while len(ordered) < 100:
        progressed = False
        for k in order_keys:
            if idx < len(strata[k]):
                ordered.append(strata[k][idx])
                progressed = True
        idx += 1
        if not progressed:
            break
    assert len(ordered) == 100
    for i, r in enumerate(ordered):
        r["r10_order"] = i
        r["holdout_priority"] = r.pop("_r10_priority")
        r["holdout_user_type"] = r.pop("_r10_user_type")
    assert all(len(strata[k]) >= 5 for k in order_keys)

    holdout_path = DATA / "r10_holdout.jsonl"
    holdout_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in ordered) + "\n", encoding="utf-8")

    frozen = {
        "schema": "engawa-a72-r10-frozen-prompts-v1",
        "frozen_at_jst": now_jst(),
        "baseline_method": "H",
        "baseline_prompt_note": "Frozen Stage A7 method H prompt via a7_prompts_snapshot.build_prompt(sc,'H'); strict JSON-full parser unchanged.",
        "combined_format": "strict line-delimited NDJSON {\"s\",\"t\"} 1..4 lines, exact keys, speaker in {A} for single / {A,B} for duo, non-empty text <=60 chars",
        "retry_suffix": RP.RETRY_SUFFIX,
        "prompts": {},
        "sha256": {},
    }
    for r in ordered:
        sid = r["id"]
        bp = RP.build_baseline_prompt(r)
        cp = RP.build_combined_prompt(r)
        rp = RP.build_retry_prompt(cp)
        frozen["prompts"][sid] = {"baseline": bp, "combined": cp, "combined_retry": rp}
        frozen["sha256"][sid] = {
            "baseline": sha256_text(bp),
            "combined": sha256_text(cp),
            "combined_retry": sha256_text(rp),
        }
    prompts_path = DATA / "r10_prompts_frozen.json"
    prompts_path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    counts = collections.Counter(r["mode"] for r in ordered)
    prio_counts = collections.Counter(r["holdout_priority"] or "none" for r in ordered)
    first20 = ordered[:20]
    first20_prio = collections.Counter(r["holdout_priority"] or "none" for r in first20)
    first20_mode = collections.Counter(r["mode"] for r in first20)
    used = {}
    for name in ["format", "single", "banter", "retry", "user"]:
        p = DATA / f"scenarios_a72_{name}.jsonl"
        if p.exists():
            ids = [json.loads(l)["id"] for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
            used[name] = sorted(set(ids) & {r["id"] for r in ordered})
    script_hashes = {}
    for name in ["r10_prompts.py", "a7_prompts_snapshot.py", "a72_core.py", "prompts_a72.py",
                 "build_r10_holdout.py", "generate_r10.py", "evaluate_r10.py"]:
        p = HERE / name
        if p.exists():
            script_hashes[name] = sha256_file(p)
    prereg = {
        "schema": "engawa-a72-r10-preregistration-v1",
        "experiment_id": "G19-R10-COMBINED-CONTRACT-001",
        "frozen_at_jst": now_jst(),
        "frozen_before_any_r10_generation": True,
        "goal": "Test whether combining U/user-priority prompt, prompt-head format declaration, tail output reminder, strict line-delimited NDJSON {s,t} format, and one validator-triggered schema-only retry closes the strict contract and P1 user-response gaps on frozen holdout scenes.",
        "model": "opencode-go/deepseek-v4.1-flash",
        "harness": "Isolated copy of Stage A7 OpenCode Go generation harness in stage_a7_2: fresh process/session per call, clean temp workspace outside repository, tools denied, no repo/dev/chat context, stdin prompt only, CLI --format json event parsing.",
        "holdout": {
            "file": "data/r10_holdout.jsonl",
            "sha256": sha256_file(holdout_path),
            "scenes": 100, "single": counts["single"], "duo": counts["duo"],
            "source_pool": "stage_a7_2 unique scenarios: scenarios_a7.jsonl (100) + 9 synthetic critical scenarios from scenarios_a72_user.jsonl = 109 unique IDs",
            "selection": "All 9 synthetic critical scenes mandatory; remaining 46 single / 45 duo base scenes sampled deterministically (seed 20261224/20261225) round-robin across genres within mode.",
            "order": "Holdout order stratified by (mode, P1) with seed 20261225 so first 20 contain 10 single/10 duo and 10 P1/10 non-P1 for early-stop gate.",
            "priority_counts": dict(prio_counts),
            "first20_priority_counts": dict(first20_prio),
            "first20_mode_counts": dict(first20_mode),
            "overlap_with_prior_a72_tuning_subsets_yet_in_holdout_count": {k: len(v) for k, v in used.items()},
        },
        "conditions": {
            "a_baseline": {
                "description": "Frozen A7 method H prompt (JSON full output) via a7_prompts_snapshot; single attempt, no retry.",
                "calls": "100 (1 per scene)",
            },
            "b_combined": {
                "description": "U/user-priority + prompt-head format declaration + tail output reminder + strict line-delimited NDJSON {s,t} format; exactly one validator-triggered retry if and only if first attempt fails contract.",
                "retry_prompt": "Identical combined prompt + frozen schema-only retry suffix; no failed output echoed, no content repair.",
                "calls": "100 base + up to 100 retry = up to 200",
            },
        },
        "parser_and_failure_rules": {
            "combined_parser": "prompts_a72.parse_output(text, mode, 'ndjson'): each non-empty line must be a JSON object with exact keys {'s','t'}, s in allowed speakers, t non-empty <=60 chars, 1..4 lines; fences/explanations/arrays fail.",
            "baseline_parser": "a7_prompts_snapshot.parse_output: strict JSON object {'lines':[{'speaker','text'}]} only; no normalization/repair.",
            "failures": "timeouts, empty output, truncated/invalid JSON, forced JSON closure, schema-invalid rows, and filler-only rows (every parsed line in FILLERS after punctuation strip) count as contract failures. No destructive repair.",
            "scoring_denominator": "P1 user addressing scored on ALL P1 user-utterance rows with parse/contract failures counted as failures (not strict-only).",
            "p1_metric": "a72_core.assess_user_response(lines, user_utterance): responded (type-aware refined reply using first two lines) on after-retry output; also report reply_first_line separately.",
        },
        "metrics_separated": ["strict_format_contract_first_attempt", "strict_format_contract_after_retry",
                              "retry_rate_retry_success_total_calls", "p1_user_addressing_all_rows",
                              "p1_first_line_addressing_all_rows", "all_user_rows_by_priority",
                              "banter_duo_speakers_uniqueness", "repetition_repeat_flag",
                              "persona_memory_meta_leak_memory_suspect", "tokens_calls_wall_harness_latency"],
        "gates": {
            "primary_success": "after-retry strict contract >= 0.995 (Wilson 95% CI reported) AND P1 user addressing >= 0.98 on all applicable P1 rows; retry rate and total calls disclosed.",
            "early_stop": "After first 20 combined scenes: if after-retry strict contract < 0.95 OR P1 user addressing < 0.90, stop holdout generation and report NEGATIVE without tuning on holdout.",
            "if_fail": "Report negative; do not tune on holdout; do not proceed to G19-R10-VALIDATION-003.",
            "if_pass": "Proceed to G19-R10-VALIDATION-003: replicate on 100 new held-out scenes under same frozen protocol, export 40-pair blind sample into HUMAN_BLIND_EVALUATION UI, attempt non-DeepSeek independent judge; quality remains unvalidated until human ratings.",
        },
        "call_budget": {"max_total_calls": 300, "combined_base": 100, "combined_retries_max": 100, "baseline": 100,
                        "enforcement": "Generator refuses to exceed 300 R10 rows and refuses retry after a passing first attempt."},
        "budgets": {"gpu_cu_used_this_cycle": 0.0, "gpu_disabled": True, "paid_api_calls": 0, "paid_api_usd": 0,
                    "token_cap": 1000000000},
        "hashes": {
            "r10_prompts_frozen.json": sha256_file(prompts_path),
            "scripts": script_hashes,
            "policy_note": "Hashes frozen before generation; prompt file must not be edited after freeze.",
        },
    }
    prereg_path = DATA / "r10_preregistration.json"
    prereg_path.write_text(json.dumps(prereg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "holdout": len(ordered), "modes": dict(counts), "priorities": dict(prio_counts),
        "first20_modes": dict(first20_mode), "first20_priorities": dict(first20_prio),
        "holdout_sha256": prereg["holdout"]["sha256"], "prompts_sha256": prereg["hashes"]["r10_prompts_frozen.json"],
        "prereg": str(prereg_path),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
