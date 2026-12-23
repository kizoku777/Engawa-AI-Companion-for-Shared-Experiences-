#!/usr/bin/env python3
"""A4-E2-WIRE-00: freeze the G18 production DeepSeek wire-time method matrix.

CPU-only, zero GPU, zero paid API calls, no new generation.
Freezes the matrix (methods A-G primary, caps 24/48/64/96/128, json_min/ndjson/custom
plus registered json_full baseline, batch 1/2/4, single/duo), T0-T7 timestamps,
failure criteria, and the fixed Pilot 1 manifest (8 frozen format scenes).
"""
from __future__ import annotations
import datetime
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
A7 = ROOT.parent / "stage_a7"
OUT = ROOT / "results" / "a4_e2"
sys.path.insert(0, str(HERE))
import a7_prompts_snapshot as A7P
import a72_core as C

CAPS = [24, 48, 64, 96, 128]
FORMAT_FAMILIES = [
    {"family": "json_min", "parser_variant": "json_compact", "frozen_method": "FMT_json_compact",
     "definition": '{"l":[{"s":"A|B","t":"text"}]} short-key compact JSON (one complete parse at end)'},
    {"family": "ndjson", "parser_variant": "ndjson", "frozen_method": "FMT_ndjson",
     "definition": "one JSON object per line {\"s\":\"A|B\",\"t\":\"text\"} (incremental emit per complete line)"},
    {"family": "custom", "parser_variant": "pipe", "frozen_method": "FMT_pipe",
     "definition": "one utterance per line \"speaker|text\" (incremental emit per complete line)"},
    {"family": "json_full", "parser_variant": "json_full", "frozen_method": "FMT_json_full",
     "definition": 'registered reference baseline {"lines":[{"speaker":"A|B","text":"text"}]}'},
]
METHODS_PRIMARY = list("ABCDEFG")
METHODS_EXTENDED = list("HIJKL")
BATCHES = [1, 2, 4]
MODES = ["single", "duo"]

TIMESTAMPS = [
    {"id": "T0", "name": "event_origin", "meaning": "screen change or user input event occurs",
     "measured_by": "device event timestamp (UNVERIFIED); scenarios have no wall timestamp; replay uses synthetic origin 0"},
    {"id": "T1", "name": "urgency_priority_decided", "meaning": "UserTurnArbiter P0-P6 decision complete",
     "measured_by": "host Python CPU benchmark in A4-E2-REPLAY-01 (client overhead only); Android device UNVERIFIED"},
    {"id": "T2", "name": "request_start", "meaning": "prompt/context assembled and HTTP request about to be sent",
     "measured_by": "host prompt build not timed in replay; T3=request_start is the first network timestamp"},
    {"id": "T3", "name": "request_start", "meaning": "HTTP POST /chat/completions request start (request_start_epoch_ms)",
     "measured_by": "direct API live: UNVERIFIED; A4-E2-MOCK-02 on local mock SSE server: MOCK_ONLY_NOT_LIVE_EVIDENCE; T3/OpenCode wall is NOT this"},
    {"id": "T4", "name": "first_token", "meaning": "first non-empty SSE delta.content (TTFT)",
     "measured_by": "direct API live: UNVERIFIED; mock SSE: measured; TTFT alone is not success"},
    {"id": "T5", "name": "first_complete_utterance", "meaning": "first complete, validated utterance parsed/emitted (partial text never displayed)",
     "measured_by": "direct API live: UNVERIFIED; mock SSE: measured; replay: pure host CPU parse/emit overhead only (NOT generation time)"},
    {"id": "T6", "name": "first_display_due", "meaning": "first utterance scheduled for display by A7DisplayScheduler",
     "measured_by": "host display-scheduler formula/plan simulation only; Android device UNVERIFIED"},
    {"id": "T7", "name": "full_generation_complete", "meaning": "finish_reason received / all utterances emitted (request-start to all-utterance completion = T3->T7)",
     "measured_by": "direct API live: UNVERIFIED (T3->T7 is the G18 production metric); T3/OpenCode wall is non-API evidence only; mock SSE: measured locally"},
]

FAILURE_CRITERIA = [
    {"code": "timeout", "definition": "no finish_reason before timeout_s or overall deadline exceeded"},
    {"code": "unresponded", "definition": "user_utterance present (P0/P1/P2) and line 1/any line fails type-aware direct response assessment"},
    {"code": "filler_backchannel_only", "definition": "all emitted lines are fillers/backchannels (e.g. あ/うん/へえ/そう/なるほど/たしかに/はい) or <=2 normalized chars"},
    {"code": "hit_cap", "definition": "measured output+reasoning tokens >= max_tokens cap, or finish_reason=='length'; replay inference when frozen usage > cap"},
    {"code": "forced_json_closure", "definition": "output required wrapper stripping/embedded JSON extraction/loose JSON closure to parse; raw strict parse fails"},
    {"code": "truncation", "definition": "output ends mid-JSON/mid-line or stream_end lacks END; unbalanced braces/quotes or incomplete final utterance"},
    {"code": "parse_failure", "definition": "empty output, invalid speaker/text/length/line count, or schema mismatch per frozen strict parser"},
    {"code": "priority_violation", "definition": "P0 stop ack >1 line or banter before direct answer; ambient/misrecognition fabricated as user answer"},
]

G18_TARGETS = {
    "request_start_to_first_meaningful_p50_ms": 1000,
    "request_start_to_all_utterance_p95_ms": 3000,
    "request_start_to_all_utterance_aim_ms": 2000,
    "normal_utterance_gap_ms": [150, 600],
    "user_interrupt_processing_max_ms": 100,
    "note": "All generation targets remain UNVERIFIED until live direct API measurement after owner approval; CPU client replay is not generation speed.",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    a7_files = [A7 / "data" / "deepseek_raw.jsonl", A7 / "data" / "deepseek_extension.jsonl",
                A7 / "data" / "scenarios_a7.jsonl", A7 / "data" / "scenarios_a7_extension.jsonl"]
    a72_files = [DATA / "deepseek_formats.jsonl", DATA / "scenarios_a72_format.jsonl",
                 DATA / "android_a72_parser_vectors.tsv", DATA / "android_a72_user_cases.tsv",
                 DATA / "official_pricing_20261223.json"]
    provenance = {}
    for p in a7_files + a72_files:
        provenance[str(p.relative_to(ROOT.parent))] = {
            "exists": p.exists(), "bytes": p.stat().st_size if p.exists() else None,
            "sha256": sha256(p) if p.exists() else None,
        }
    a7_rows = C.load_a7_unique_rows()
    fmt_rows = C.load_jsonl(DATA / "deepseek_formats.jsonl")
    fmt_scs = C.load_scenarios(str(DATA / "scenarios_a72_format.jsonl"))
    vectors = [ln for ln in (DATA / "android_a72_parser_vectors.tsv").read_text(encoding="utf-8").splitlines() if ln.strip()]
    user_cases = [ln for ln in (DATA / "android_a72_user_cases.tsv").read_text(encoding="utf-8").splitlines() if ln.strip()]

    configs = []
    for method in METHODS_PRIMARY:
        for cap in CAPS:
            for fam in FORMAT_FAMILIES:
                for batch in BATCHES:
                    for mode in MODES:
                        configs.append({
                            "method": method, "method_name": A7P.METHOD_NAMES[method],
                            "cap": cap, "format": fam["family"], "parser_variant": fam["parser_variant"],
                            "batch": batch, "mode": mode,
                        })
    # fixed Pilot 1 (A4-E2-API-01, gated): 8 frozen scenes x 3 requested formats x 2 caps = 48 calls
    pilot1_scenes = sorted(fmt_scs.keys())
    pilot1_configs = []
    for sid in pilot1_scenes:
        sc = fmt_scs[sid]
        for fmt_family, parser_variant in [("custom", "pipe"), ("ndjson", "ndjson"), ("json_full", "json_full")]:
            for cap in [48, 96]:
                pilot1_configs.append({
                    "scenario_id": sid, "mode": sc["mode"], "genre": sc["genre"],
                    "format": fmt_family, "parser_variant": parser_variant, "cap": cap,
                })
    matrix = {
        "schema": "engawa-a4-e2-wire-matrix-v1",
        "experiment": "A4-E2-WIRE-00",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "status": "FROZEN_FOR_REPLAY_AND_GATED_PILOT",
        "gpu_used": False, "paid_api_calls": 0, "paid_api_usd": 0.0, "new_generation": False,
        "evidence_label": "FROZEN_PREREGISTRATION_NO_NEW_GENERATION",
        "method_matrix": {
            "methods_primary": [{"id": m, "name": A7P.METHOD_NAMES[m]} for m in METHODS_PRIMARY],
            "methods_extended_reference": [{"id": m, "name": A7P.METHOD_NAMES[m]} for m in METHODS_EXTENDED],
            "caps": CAPS, "batch_sizes": BATCHES, "modes": MODES,
            "formats": FORMAT_FAMILIES,
            "config_count_primary": len(configs),
            "config_count_primary_formula": "7 methods * 5 caps * 4 formats (3 requested + json_full baseline) * 3 batch * 2 modes",
        },
        "timestamps": TIMESTAMPS,
        "failure_criteria": FAILURE_CRITERIA,
        "success_definition": {
            "strict_success": "strict_parse == True AND not timeout AND not hit_cap AND not truncation AND not forced_json_closure",
            "quality_gate": "A fast candidate is NOT acceptable until human blind rating and independent non-DeepSeek judge are recorded (A4-E2-QUAL-03).",
        },
        "g18_targets": G18_TARGETS,
        "frozen_datasets": {
            "a7_unique_rows": len(a7_rows),
            "a7_method_counts": {m: sum(1 for k in a7_rows if k[1] == m) for m in A7P.METHODS},
            "a7_mode_counts": {m: sum(1 for r in a7_rows.values() if r.get("mode") == m) for m in MODES},
            "a72_format_rows": len(fmt_rows),
            "a72_format_counts": {f: sum(1 for r in fmt_rows if r.get("format") == f) for f in sorted({r.get("format") for r in fmt_rows})},
            "android_parser_vectors": len(vectors),
            "android_user_cases": len(user_cases),
        },
        "pilot1_gated_manifest": {
            "experiment": "A4-E2-API-01",
            "status": "GATED_NOT_EXECUTED_OWNER_APPROVAL_REQUIRED",
            "scenes": pilot1_scenes,
            "scene_modes": {sid: fmt_scs[sid]["mode"] for sid in pilot1_scenes},
            "calls_planned": len(pilot1_configs),
            "budget_cap_jpy": 10.0,
            "peak_window": "off-peak required (UTC weekday outside 01-04 and 06-10)",
            "guards": ["max_calls=48", "jpy_allocated=10.0", "max_tokens<=96", "kill_switch_file", "timeout_s=30", "no retries beyond 1"],
            "configs": pilot1_configs,
            "paid_api_calls_now": 0,
        },
        "provenance_sha256": provenance,
        "budget_policy": {"gpuCapCu": 80, "reserveMinCu": 30, "tokenCap": 1000000000, "paidApiUsd": 0, "noAdditionalCuPurchase": True},
    }
    (OUT / "A4_E2_WIRE_MATRIX.json").write_text(json.dumps(matrix, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "A4_E2_WIRE_CONFIGS.csv").write_text(
        "method,method_name,cap,format,parser_variant,batch,mode\n" +
        "\n".join(",".join(str(c[k]) for k in ["method", "method_name", "cap", "format", "parser_variant", "batch", "mode"]) for c in configs) + "\n",
        encoding="utf-8")
    print("A4_E2_WIRE_00", json.dumps({"configs": len(configs), "pilot1_calls": len(pilot1_configs),
                                       "a7_rows": len(a7_rows), "format_rows": len(fmt_rows), "vectors": len(vectors),
                                       "paid_api_calls": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
