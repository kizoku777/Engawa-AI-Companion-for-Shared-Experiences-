#!/usr/bin/env python3
"""G18-E0 CPU-only preflight: prompt dedup / equalization / token regression.

No GPU, no Colab, no model weights, no network. If local Qwen tokenizer
snapshots exist in the Hugging Face cache they are loaded strictly from disk
(`local_files_only=True`) to measure actual prompt token reductions; otherwise
the script records that tokenizer audit as unavailable instead of fabricating
counts. The dependency-free prompt invariants still run either way.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import platform
import re
from pathlib import Path
from statistics import mean
from typing import Any

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
import sys

sys.path.insert(0, str(HERE))
import a4_latency_core as C

CAPS = (24, 48, 64, 96, 128)
MODES = ("single", "duo")
N_UTTERANCE_COUNTS = (1, 2, 3, 4)
TOKENIZER_IDS = ("Qwen/Qwen3-8B", "Qwen/Qwen2.5-0.5B-Instruct")
LEGACY_DUPLICATED_FORMATS = ("ndjson", "custom")


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def token_proxy(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9_]+|[\u3040-\u30ff\u3400-\u9fff]|[^\s]", text))


def legacy_prompt_parts(sc: dict[str, Any], fmt: str, n_utterances: int = 3) -> tuple[str, str]:
    """Reconstruct the pre-fix prompt only for before/after token accounting."""
    sys_text, user_text = C.build_prompt(sc, fmt, n_utterances=n_utterances)
    instr = C.FORMAT_INSTRUCTIONS[fmt]
    if fmt in LEGACY_DUPLICATED_FORMATS:
        return C.SYSTEM_PROMPT + "\n" + instr, user_text
    return sys_text, user_text


def load_local_tokenizers(cache_root: Path | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    if cache_root is None:
        hf_home = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
        cache_root = hf_home / "hub"
    available: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    try:
        from transformers import AutoTokenizer
    except Exception as e:  # pragma: no cover - environment-specific
        return {}, {m: f"transformers_import_error:{type(e).__name__}" for m in TOKENIZER_IDS}
    for model_id in TOKENIZER_IDS:
        folder = "models--" + model_id.replace("/", "--")
        snapshots = sorted((cache_root / folder / "snapshots").glob("*"))
        snapshot = next((p for p in snapshots if (p / "tokenizer.json").exists()), None)
        if snapshot is None:
            errors[model_id] = f"snapshot_missing:{cache_root / folder}"
            continue
        try:
            tok = AutoTokenizer.from_pretrained(str(snapshot), local_files_only=True)
            available[model_id] = {
                "tokenizer": tok,
                "snapshot": snapshot.name,
                "vocab_size": int(len(tok)),
            }
        except Exception as e:  # pragma: no cover - environment-specific
            errors[model_id] = f"load_error:{type(e).__name__}:{e}"
    return available, errors


def count_prompt_tokens(tok: Any, sys_text: str, user_text: str) -> int:
    messages = [
        {"role": "system", "content": sys_text},
        {"role": "user", "content": user_text},
    ]
    try:
        rendered = tok.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
    except TypeError:
        rendered = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    return int(len(tok.encode(rendered, add_special_tokens=False)))


def _stats(values: list[int | float]) -> dict[str, float | int | None]:
    if not values:
        return {"n": 0, "mean": None, "p50": None, "p95": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean": round(mean(values), 3),
        "p50": C.percentile(values, 50),
        "p95": C.percentile(values, 95),
        "min": min(values),
        "max": max(values),
    }


def evaluate_system_token_equality(prompt_matrix: list[dict[str, Any]]) -> dict[str, Any]:
    """Assert cross-format equality of fixed system token counts per prompt key.

    For each (tokenizer, scenario_id, mode, n_utterances), every format must be
    present and report the same fixed_system_tokens value. A per-format
    min==max check alone would wrongly pass when each format has a stable count
    but the counts differ between formats.
    """
    groups: dict[tuple[str, str, str, int], dict[str, int]] = {}
    for row in prompt_matrix:
        for tok_id, tok_counts in (row.get("tokenizer_tokens") or {}).items():
            key = (tok_id, row["scenario_id"], row["mode"], int(row["n_utterances"]))
            groups.setdefault(key, {})[row["format"]] = int(tok_counts["fixed_system_tokens"])
    mismatches: list[dict[str, Any]] = []
    for (tok_id, scenario_id, mode, n_utt), by_fmt in sorted(groups.items()):
        values = set(by_fmt.values())
        if len(by_fmt) != len(C.FORMAT_KEYS) or len(values) != 1:
            mismatches.append({
                "tokenizer": tok_id,
                "scenario_id": scenario_id,
                "mode": mode,
                "n_utterances": n_utt,
                "fixed_system_tokens_by_format": by_fmt,
            })
    return {
        "passed": bool(groups) and not mismatches,
        "groups_checked": len(groups),
        "formats_per_group": len(C.FORMAT_KEYS),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches[:20],
        "basis": "cross-format equality per (tokenizer, scenario, mode, n_utterances); not per-format min==max",
    }


def build_preflight(
    research_root: Path | None = None,
    cache_root: Path | None = None,
    reconciliation_path: Path | None = None,
) -> dict[str, Any]:
    if research_root is None:
        research_root = STAGE_A4.parent
    root = Path(research_root)
    tokenizers, tokenizer_errors = load_local_tokenizers(cache_root)

    format_counts = {
        fmt: {"system_count": 0, "user_count": 0, "combined_count": 0, "format_heading_count": 0, "system_equals_base": True}
        for fmt in C.FORMAT_KEYS
    }
    mode_rule_checks = {"single_omits_persona_b": True, "duo_includes_persona_b": True, "single_is_A_only": True, "duo_allows_A_and_B": True}
    cap_configs: dict[int, dict[str, Any]] = {
        cap: {"configs_checked": 0, "all_equal_for_same_key": True, "fingerprints": set(), "unique_fingerprints": 0}
        for cap in CAPS
    }
    proxy_totals = {"fixed": {}, "legacy": {}, "delta": {}}
    prompt_matrix = []  # one row per scenario/mode/fmt/n (cap-independent)
    total_configs_with_caps = 0
    fixed_prompts_hasher = hashlib.sha256()

    for scenario in C.SCENARIOS:
        for mode in MODES:
            sc = C.scenario_for_mode(scenario, mode)
            for fmt in C.FORMAT_KEYS:
                instr = C.FORMAT_INSTRUCTIONS[fmt]
                for n in N_UTTERANCE_COUNTS:
                    sys_text, user_text = C.build_prompt(sc, fmt, n_utterances=n)
                    legacy_sys, legacy_user = legacy_prompt_parts(sc, fmt, n_utterances=n)
                    combined = sys_text + "\n" + user_text
                    legacy_combined = legacy_sys + "\n" + legacy_user
                    fixed_fp = sha256_text(sys_text + "\0" + user_text)
                    legacy_fp = sha256_text(legacy_sys + "\0" + legacy_user)

                    fc = format_counts[fmt]
                    fc["system_count"] += sys_text.count(instr)
                    fc["user_count"] += user_text.count(instr)
                    fc["combined_count"] += combined.count(instr)
                    fc["format_heading_count"] += combined.count("【出力形式】")
                    fc["system_equals_base"] = bool(fc["system_equals_base"] and sys_text == C.SYSTEM_PROMPT)

                    if mode == "single":
                        if "【キャラクターB】" in user_text or (scenario.get("persona_b") and scenario["persona_b"] in user_text):
                            mode_rule_checks["single_omits_persona_b"] = False
                        if "話者はAのみ" not in user_text:
                            mode_rule_checks["single_is_A_only"] = False
                    else:
                        if "【キャラクターB】" not in user_text or (scenario.get("persona_b") and scenario["persona_b"] not in user_text):
                            mode_rule_checks["duo_includes_persona_b"] = False
                        if "話者はAとB" not in user_text:
                            mode_rule_checks["duo_allows_A_and_B"] = False

                    # Every cap uses the same request text for this key; cap is a
                    # decoding budget, not a prompt input.
                    fprints_for_key = set()
                    for cap in CAPS:
                        cap_configs[cap]["configs_checked"] += 1
                        cap_configs[cap]["fingerprints"].add(fixed_fp)
                        fprints_for_key.add(fixed_fp)
                        total_configs_with_caps += 1
                    if len(fprints_for_key) != 1:
                        for cap in CAPS:
                            cap_configs[cap]["all_equal_for_same_key"] = False

                    fixed_proxy = token_proxy(combined)
                    legacy_proxy = token_proxy(legacy_combined)
                    proxy_totals["fixed"].setdefault(fmt, []).append(fixed_proxy)
                    proxy_totals["legacy"].setdefault(fmt, []).append(legacy_proxy)
                    proxy_totals["delta"].setdefault(fmt, []).append(legacy_proxy - fixed_proxy)

                    row: dict[str, Any] = {
                        "scenario_id": scenario["id"],
                        "mode": mode,
                        "format": fmt,
                        "n_utterances": n,
                        "fixed_fingerprint": fixed_fp,
                        "legacy_fingerprint": legacy_fp,
                        "fixed_prompt_proxy_tokens": fixed_proxy,
                        "legacy_prompt_proxy_tokens": legacy_proxy,
                        "proxy_delta": legacy_proxy - fixed_proxy,
                        "tokenizer_tokens": {},
                    }
                    for tok_id, info in tokenizers.items():
                        tok = info["tokenizer"]
                        fixed_total = count_prompt_tokens(tok, sys_text, user_text)
                        legacy_total = count_prompt_tokens(tok, legacy_sys, legacy_user)
                        fixed_sys_tokens = count_prompt_tokens(tok, sys_text, "")
                        legacy_sys_tokens = count_prompt_tokens(tok, legacy_sys, "")
                        row["tokenizer_tokens"][tok_id] = {
                            "fixed_total": fixed_total,
                            "legacy_total": legacy_total,
                            "delta": legacy_total - fixed_total,
                            "fixed_system_tokens": fixed_sys_tokens,
                            "legacy_system_tokens": legacy_sys_tokens,
                            "fixed_user_tokens": fixed_total - fixed_sys_tokens,
                            "legacy_user_tokens": legacy_total - legacy_sys_tokens,
                        }
                    prompt_matrix.append(row)
                    fixed_prompts_hasher.update(f"{scenario['id']}|{mode}|{fmt}|{n}|{fixed_fp}\n".encode("utf-8"))

    for cap in CAPS:
        cap_configs[cap]["unique_fingerprints"] = len(cap_configs[cap]["fingerprints"])
        cap_configs[cap]["fingerprints"] = sorted(cap_configs[cap]["fingerprints"])

    # Aggregate tokenizer counts by tokenizer x format.
    tokenizer_audit: dict[str, dict[str, Any]] = {}
    for tok_id, info in tokenizers.items():
        by_fmt: dict[str, Any] = {}
        for fmt in C.FORMAT_KEYS:
            rows = [r["tokenizer_tokens"][tok_id] for r in prompt_matrix if r["format"] == fmt]
            by_fmt[fmt] = {
                "fixed_total": _stats([r["fixed_total"] for r in rows]),
                "legacy_total": _stats([r["legacy_total"] for r in rows]),
                "delta_legacy_minus_fixed": _stats([r["delta"] for r in rows]),
                "fixed_system": _stats([r["fixed_system_tokens"] for r in rows]),
                "legacy_system": _stats([r["legacy_system_tokens"] for r in rows]),
                "fixed_user": _stats([r["fixed_user_tokens"] for r in rows]),
                "legacy_user": _stats([r["legacy_user_tokens"] for r in rows]),
            }
        tokenizer_audit[tok_id] = {
            "snapshot": info["snapshot"],
            "vocab_size": info["vocab_size"],
            "by_format": by_fmt,
        }

    # Format-level invariance checks.
    format_checks = {}
    for fmt in C.FORMAT_KEYS:
        fc = format_counts[fmt]
        format_checks[fmt] = {
            "format_instruction_in_system_count": fc["system_count"],
            "format_instruction_in_user_count": fc["user_count"],
            "format_instruction_in_combined_count": fc["combined_count"],
            "output_format_heading_count": fc["format_heading_count"],
            "system_prompt_equals_base": fc["system_equals_base"],
            "placement": "user_only_once",
            "passed": bool(
                fc["system_count"] == 0
                and fc["user_count"] == len(C.SCENARIOS) * len(MODES) * len(N_UTTERANCE_COUNTS)
                and fc["combined_count"] == fc["user_count"]
                and fc["format_heading_count"] == fc["user_count"]
                and fc["system_equals_base"]
            ),
        }

    proxy_audit = {
        fmt: {
            "fixed_total": _stats(proxy_totals["fixed"][fmt]),
            "legacy_total": _stats(proxy_totals["legacy"][fmt]),
            "delta_legacy_minus_fixed": _stats(proxy_totals["delta"][fmt]),
            "duplicate_copy_removed": fmt in LEGACY_DUPLICATED_FORMATS,
        }
        for fmt in C.FORMAT_KEYS
    }

    tokenizer_checks = {}
    for tok_id in TOKENIZER_IDS:
        if tok_id not in tokenizers:
            tokenizer_checks[tok_id] = {"available": False, "error": tokenizer_errors.get(tok_id), "passed": None}
            continue
        by_fmt = tokenizer_audit[tok_id]["by_format"]
        ndjson_delta = by_fmt["ndjson"]["delta_legacy_minus_fixed"]
        custom_delta = by_fmt["custom"]["delta_legacy_minus_fixed"]
        json_delta = by_fmt["json_min"]["delta_legacy_minus_fixed"]
        tokenizer_checks[tok_id] = {
            "available": True,
            "ndjson_delta_mean": ndjson_delta["mean"],
            "custom_delta_mean": custom_delta["mean"],
            "json_min_delta_mean": json_delta["mean"],
            "ndjson_minus_custom_delta_difference": round(ndjson_delta["mean"] - custom_delta["mean"], 3),
            "passed": bool(
                ndjson_delta["mean"] > 0
                and custom_delta["mean"] > 0
                and ndjson_delta["min"] > 0
                and custom_delta["min"] > 0
                and json_delta["mean"] == 0
                and json_delta["max"] == 0
            ),
        }

    # The fixed prompts must give identical system token counts ACROSS formats
    # (not merely a constant count within each format). Only the user-turn
    # format instruction may differ, so for each (tokenizer, scenario, mode,
    # n_utterances) the fixed_system_tokens across json_min/ndjson/custom must
    # be exactly equal.
    system_token_check = evaluate_system_token_equality(prompt_matrix) if tokenizers else {
        "passed": None,
        "groups_checked": 0,
        "formats_per_group": len(C.FORMAT_KEYS),
        "mismatch_count": 0,
        "mismatches": [],
    }
    system_equal_across_formats = system_token_check["passed"]

    cap_audit = {}
    for cap in CAPS:
        c = cap_configs[cap]
        cap_audit[str(cap)] = {
            "configs_checked": c["configs_checked"],
            "all_equal_for_same_key": c["all_equal_for_same_key"],
            "unique_fingerprints": c["unique_fingerprints"],
            "same_fingerprint_set_as_other_caps": None,
        }
    sets = [set(cap_configs[cap]["fingerprints"]) for cap in CAPS]
    fingerprint_sets_equal = all(s == sets[0] for s in sets)
    for cap in CAPS:
        cap_audit[str(cap)]["same_fingerprint_set_as_other_caps"] = fingerprint_sets_equal
        cap_audit[str(cap)]["passed"] = bool(cap_configs[cap]["all_equal_for_same_key"] and fingerprint_sets_equal)

    checks = {
        "format_instructions_once_all_formats_modes": all(v["passed"] for v in format_checks.values()),
        "system_prompt_identical_across_all_formats_modes": all(v["system_equals_base"] for v in format_counts.values()),
        "prompts_identical_across_caps_24_48_64_96_128": fingerprint_sets_equal and all(v["all_equal_for_same_key"] for v in cap_configs.values()),
        "mode_rules_preserved": all(mode_rule_checks.values()),
        "proxy_token_count_regression_ndjson_custom_removed": bool(
            proxy_audit["ndjson"]["delta_legacy_minus_fixed"]["min"] > 0
            and proxy_audit["custom"]["delta_legacy_minus_fixed"]["min"] > 0
            and proxy_audit["json_min"]["delta_legacy_minus_fixed"]["max"] == 0
        ),
        "actual_tokenizer_token_count_regression": all(
            v["passed"] is True for v in tokenizer_checks.values() if v["available"]
        ) if tokenizers else None,
        "tokenizer_system_tokens_equal_across_formats": system_equal_across_formats if tokenizers else None,
    }
    checks["all_available_checks_passed"] = all(v is True for v in checks.values() if v is not None)

    reconciliation_summary = None
    if reconciliation_path is not None and Path(reconciliation_path).exists():
        rp = Path(reconciliation_path)
        rec = json.loads(rp.read_text(encoding="utf-8"))
        try:
            rec_path = rp.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rec_path = str(rp)
        reconciliation_summary = {
            "path": rec_path,
            "sha256": sha256_file(rp),
            "passed": rec.get("passed"),
            "owned_cumulative_cu": rec.get("owned_cumulative_cu"),
            "unowned_drift_latest_cu": rec.get("unowned_concurrent_drift", {}).get("latest_cu"),
            "account_side_latest_cu": rec.get("g18_budget", {}).get("latest_account_side_cumulative_cu"),
            "g18_dedicated_gpu_cu_spent": rec.get("g18_budget", {}).get("g18_dedicated_gpu_cu_spent"),
        }

    return {
        "schema": "engawa-g18-e0-preflight-v1",
        "generated_at_jst": now_iso(),
        "goal_id": "G18",
        "experiment_id": "A4-G18-E0-CPU-PREFLIGHT-001",
        "evidence_kind": "cpu_prompt_preflight_no_gpu_no_model_weights",
        "achievedClaim": False,
        "g18_achievement_evidence": False,
        "gpuUsed": False,
        "gpuSession": "none (CPU-only; no GPU startup, no Colab calls)",
        "paid_api": {"calls": 0, "usd_spent": 0},
        "scope": {
            "scenario_count": len(C.SCENARIOS),
            "modes": list(MODES),
            "formats": list(C.FORMAT_KEYS),
            "caps": list(CAPS),
            "n_utterances": list(N_UTTERANCE_COUNTS),
            "configs_without_cap": len(prompt_matrix),
            "configs_with_cap": total_configs_with_caps,
            "format_instruction_placement": "user_turn_only_for_all_formats",
            "legacy_bug": "ndjson/custom previously duplicated FORMAT_INSTRUCTIONS in system and user turns",
            "prompt_matrix_sha256": fixed_prompts_hasher.hexdigest(),
        },
        "format_checks": format_checks,
        "cap_equalization": cap_audit,
        "mode_rule_checks": mode_rule_checks,
        "proxy_token_audit": proxy_audit,
        "tokenizer_audit": tokenizer_audit,
        "tokenizer_system_cross_format_check": system_token_check,
        "tokenizer_errors": tokenizer_errors,
        "tokenizer_checks": tokenizer_checks,
        "checks": checks,
        "reconciliation_summary": reconciliation_summary,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "transformers": getattr(__import__("transformers"), "__version__", None) if tokenizers else None,
            "tokenizers_local_only": True,
            "model_weights_loaded": False,
        },
        "note": "CPU preflight only: prompt equality/token counts and CU ledger reconciliation. Not real GPU latency or quality evidence; G18 remains not achieved.",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(STAGE_A4 / "results" / "g18_e0_preflight.json"))
    ap.add_argument("--reconciliation", default=str(STAGE_A4 / "results" / "g18_gpu_cu_reconciliation.json"))
    ap.add_argument("--cache-root", default="")
    args = ap.parse_args()
    result = build_preflight(
        research_root=STAGE_A4.parent,
        cache_root=Path(args.cache_root) if args.cache_root else None,
        reconciliation_path=Path(args.reconciliation) if args.reconciliation else None,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print("G18_E0_PREFLIGHT", json.dumps({
        "out": str(out),
        "prompt_matrix_sha256": result["scope"]["prompt_matrix_sha256"],
        "checks": result["checks"],
        "tokenizer_checks": result["tokenizer_checks"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
