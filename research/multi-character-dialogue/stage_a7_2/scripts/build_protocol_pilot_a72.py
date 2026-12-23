#!/usr/bin/env python3
"""G19-ALT-002 preregistration: freeze 24 scenes (12 single / 12 duo) and
compute frozen FMT_pipe / FMT_json_full baseline on the 8 paired format scenes.
CPU-only; no generation, GPU, paid API, or network.
"""
from __future__ import annotations
import datetime
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESEARCH = ROOT.parent
STAGE_A7 = RESEARCH / "stage_a7"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(STAGE_A7 / "scripts"))
import protocol_eval_a72 as EV  # noqa: E402


def now_jst():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def sha256_file(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    data = ROOT / "data"
    fmt_rows = [json.loads(l) for l in (data / "scenarios_a72_format.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    a7_rows = [json.loads(l) for l in (data / "scenarios_a7.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    used_ids = set(r["id"] for r in fmt_rows)
    for f in ["scenarios_a72_single.jsonl", "scenarios_a72_banter.jsonl", "scenarios_a72_user.jsonl", "scenarios_a72_retry.jsonl"]:
        for r in [json.loads(l) for l in (data / f).read_text(encoding="utf-8").splitlines() if l.strip()]:
            used_ids.add(r["id"])
    a7_by_id = {r["id"]: r for r in a7_rows}
    fmt_ids = [r["id"] for r in fmt_rows]
    # Frozen format scenes must be byte-equivalent objects to the A7 pool.
    for r in fmt_rows:
        assert a7_by_id[r["id"]] == r
    heldout_single_pool = sorted(r["id"] for r in a7_rows if r["mode"] == "single" and r["id"] not in used_ids)
    heldout_duo_pool = sorted(r["id"] for r in a7_rows if r["mode"] == "duo" and r["id"] not in used_ids)
    rng = random.Random(20261223)
    sh_single = list(heldout_single_pool); rng.shuffle(sh_single)
    sh_duo = list(heldout_duo_pool); rng.shuffle(sh_duo)
    heldout_single = sorted(sh_single[:8])
    heldout_duo = sorted(sh_duo[:8])
    assert len(heldout_single) == 8 and len(heldout_duo) == 8
    selected = list(fmt_rows) + [a7_by_id[i] for i in heldout_single] + [a7_by_id[i] for i in heldout_duo]
    assert len(selected) == 24 and len({r["id"] for r in selected}) == 24
    modes = Counter(r["mode"] for r in selected)
    assert modes == Counter({"single": 12, "duo": 12}), modes
    splits = {}
    for r in fmt_rows:
        splits[r["id"]] = "paired_format"
    for i in heldout_single + heldout_duo:
        splits[i] = "heldout"
    proto_path = data / "scenarios_a72_protocol.jsonl"
    proto_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in selected) + "\n", encoding="utf-8", newline="\n")

    # Frozen format baseline on paired scenes.
    scs = {r["id"]: r for r in selected}
    fmt_latest, fmt_raw_n = EV.load_rows(data / "deepseek_formats.jsonl")
    baseline = {"schema": "engawa-a72-protocol-baseline-v1", "created": now_jst(),
                "source": "frozen data/deepseek_formats.jsonl (actual OpenCode Go generations)",
                "paired_scene_ids": fmt_ids, "by_method": {}}
    for method in ["FMT_pipe", "FMT_json_full"]:
        evals = []
        for sid in fmt_ids:
            row = fmt_latest.get((sid, method))
            assert row is not None, (sid, method)
            evals.append(EV.evaluate_row(row, scs[sid], split="paired_format"))
        baseline["by_method"][method] = {
            "format": EV.P.FORMAT_PARSE[method],
            "aggregate": EV.aggregate(evals),
            "rows": [{
                "scenario_id": e["scenario_id"], "mode": e["mode"], "attempt_outcome": e["attempt_outcome"],
                "strict_parse": e["strict_parse"], "line_count": e["line_count"], "parse_error": e["parse_error"],
                "tokens_output": e["tokens_output"], "tokens_total": e["tokens_total"], "wall_ms": e["wall_ms"],
                "speaker_assignment": e["speaker_assignment"],
            } for e in evals],
        }
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "protocol_pilot_baseline.json").write_text(
        json.dumps(baseline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    pipe = baseline["by_method"]["FMT_pipe"]["aggregate"]
    jsonf = baseline["by_method"]["FMT_json_full"]["aggregate"]
    gate = {
        "preregistered_before_pilot_generation": True,
        "paired_scenes_n": 8,
        "frozen_pipe_paired_strict_count": pipe["strict_n"],
        "frozen_pipe_paired_strict_rate": pipe["contract_strict_success_all_attempts"]["rate"],
        "frozen_json_full_paired_strict_count": jsonf["strict_n"],
        "continue_rule": {
            "primary": "At least one protocol (P0 or P1) must have paired all-attempt contract strict success count >= 7/8 (strictly greater than frozen FMT_pipe 6/8).",
            "early_stop": "After the first 8 serial attempts (4 paired scenes x P0/P1), if (empty_output + timeout + contamination/meta_leak) / 8 >= 0.50, stop the pilot immediately and do not run the remaining 40 attempts.",
            "overall_failure_guard": "Across all pilot attempts, empty_output + timeout + contamination/meta_leak must be < 50% of attempts.",
            "no_proxy_regression_vs_frozen_pipe_on_paired_scenes": {
                "screen_grounding_proxy_refined_all_attempts_min": round(pipe["screen_grounding_proxy"]["refined_all_attempts"] - 0.05, 4),
                "user_reply_proxy_refined_all_attempts_min": round(pipe["user_reply_proxy"]["all_attempts"] - 0.05, 4) if pipe["user_reply_proxy"]["all_attempts"] is not None else None,
                "banter_proxy_given_strict_min": round((pipe["banter_proxy_100_duo"]["strict_conditional"] or 0) - 5.0, 3),
                "single_proxy_given_strict_min": round((pipe["single_proxy_100"]["strict_conditional"] or 0) - 5.0, 3),
                "output_tokens_per_valid_line_all_attempt_max": pipe["output_tokens_per_valid_line"]["all_attempt_tokens_over_strict_valid_lines"],
                "rule": "absolute proxy drop <= 5 percentage points / 5 proxy points; output tokens per valid line (all-attempt tokens / strict valid lines) <= frozen pipe value",
            },
            "incremental_display_requirement": "Both line-delimited protocol parsers must verify complete-line incremental compatibility in CPU parser replay (P0 client-assigned speakers; P1 A:/B: labels).",
        },
        "decision_on_fail": "If gate fails, stop prompt-only iteration and escalate to owner-gated direct API + human validation; do not claim 99.5%/98% from this 48-row pilot.",
        "limitations": "n=24 scenes/protocol (8 paired with frozen pipe); heuristic proxies only; T3/OpenCode CLI wall includes harness overhead and is NOT direct API latency; no human ratings, no paid API, no GPU.",
    }
    manifest = {
        "schema": "engawa-a72-protocol-pilot-manifest-v1",
        "experiment_ids": ["G19-ALT-001", "G19-ALT-002", "G19-ALT-003"],
        "created_jst": now_jst(),
        "selection_seed": 20261223,
        "scenarios_total": 24, "modes": dict(modes),
        "scenario_file": "data/scenarios_a72_protocol.jsonl",
        "scenario_file_sha256": sha256_file(proto_path),
        "paired_format_ids": fmt_ids,
        "heldout_single_ids": heldout_single,
        "heldout_duo_ids": heldout_duo,
        "splits": splits,
        "heldout_pool_remaining_single": [i for i in heldout_single_pool if i not in heldout_single],
        "heldout_pool_remaining_duo": [i for i in heldout_duo_pool if i not in heldout_duo],
        "excluded_prior_a72_subset_ids_count": len(used_ids),
        "protocols": {
            "P0_plain_lines": {
                "format": "proto_plain",
                "prompt_rule": "Japanese utterance text only, one per line, 1-4 lines, no JSON/speaker labels/prefixes; client deterministically assigns A (single) or alternating A/B (duo).",
                "speaker_assignment": "client_single_A / client_alternating_AB",
            },
            "P1_labeled_lines": {
                "format": "proto_labeled",
                "prompt_rule": "One utterance per line as A:text or B:text (single A only), 1-4 lines, <=60 chars each; no JSON/prose.",
                "speaker_assignment": "parsed A:/B: labels (ASCII or fullwidth colon), single restricts A only",
            },
        },
        "baseline": {
            "source_file": "data/deepseek_formats.jsonl",
            "raw_rows_in_file": fmt_raw_n,
            "frozen_pipe_paired_strict": f"{pipe['strict_n']}/8",
            "frozen_json_full_paired_strict": f"{jsonf['strict_n']}/8",
            "frozen_pipe_aggregate": pipe,
            "frozen_json_full_aggregate": jsonf,
        },
        "gate": gate,
        "execution": {
            "path": "existing isolated OpenCode Go research path (generate_a72.py), opencode-go/deepseek-v4.1-flash",
            "serial": True, "workers": 1, "attempts_per_row": 1,
            "clean_temp_workspace": True, "tools_denied": True, "conversation_only": True,
            "paid_api_calls": 0, "gpu_cu": 0.0,
        },
        "prompt_code_sha256": sha256_file(HERE / "prompts_a72.py"),
        "eval_code_sha256": sha256_file(HERE / "protocol_eval_a72.py"),
    }
    (data / "protocol_pilot_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    md = f"""# PROTOCOL_PILOT_PREREGISTRATION — Stage A7.2 G19-ALT-002 / G19-ALT-003

- Created (JST): {manifest['created_jst']}
- Status: **PREREGISTERED BEFORE PILOT GENERATION**; CPU-only preparation; 0 paid API calls/$0; 0 GPU CU; 0 new pilot tokens at registration.
- Model / path: `opencode-go/deepseek-v4.1-flash` via existing isolated OpenCode Go research path (`scripts/generate_a72.py`: clean temp workspace, tools denied, conversation-only, fresh session, serial `workers=1`, one attempt recorded). Not paid direct API.
- Frozen scene file: `data/scenarios_a72_protocol.jsonl` (sha256 `{manifest['scenario_file_sha256']}`), **24 scenes = 12 single + 12 duo**:
  - 8 existing format scenes for paired comparison against frozen FMT_pipe / FMT_json_full (`{', '.join(fmt_ids)}`).
  - 16 held-out scenes (8 single / 8 duo) sampled with seed 20261223 from the frozen A7 pool excluding all prior A7.2 subset IDs (format/single/banter/user/retry).
- Protocols (48 rows = 24 scenes x 2):
  - **P0 (`P0_plain_lines`)**: plain Japanese utterance text only, one per line, 1-4 lines, no JSON, no speaker labels, no prefixes. Client deterministically assigns speaker: single -> A; duo -> alternating A/B by line index. Reasoning/emotion/display/cancel are not generated.
  - **P1 (`P1_labeled_lines`)**: same with single-letter `A:`/`B:` tags (single allows A only; ASCII/fullwidth colon accepted); 1-4 lines, <=60 chars/line.
  - Both use the same G dynamic content base as the frozen format baseline, with the inline JSON literal/zero-line allowance and `speaker` instruction sanitized for plain-line output (prompt isolation approximately format-only; exact prompt builder is `scripts/prompts_a72.py`).
- Strict parser contract (fail-closed): non-empty, 1-4 non-empty lines, each <=60 chars, no JSON/code fence/markdown/list/speaker-prefix/meta leak; timeout or empty output fails. For P0 any `A:`/`B:`/`A|` prefix fails; for P1 every line must match `A:`/`B:`.

## Pre-registered decision gate (computed against frozen baseline before pilot)

Frozen baseline on the same 8 paired scenes (actual rows in `data/deepseek_formats.jsonl`):
- FMT_pipe strict: **{pipe['strict_n']}/8 ({pipe['contract_strict_success_all_attempts']['rate']:.4f})**; failures = {pipe['attempt_outcome_counts']}.
- FMT_json_full strict: **{jsonf['strict_n']}/8 ({jsonf['contract_strict_success_all_attempts']['rate']:.4f})**; failures = {jsonf['attempt_outcome_counts']}.
- Pipe screen-grounding refined all-attempts: {pipe['screen_grounding_proxy']['refined_all_attempts']:.4f}; user-reply refined all-attempts: {pipe['user_reply_proxy']['all_attempts']}; banter strict: {pipe['banter_proxy_100_duo']['strict_conditional']}; single strict: {pipe['single_proxy_100']['strict_conditional']}; output tokens / valid line (all-attempt): {pipe['output_tokens_per_valid_line']['all_attempt_tokens_over_strict_valid_lines']}.

**Continue only if ALL hold:**
1. At least one of P0/P1 has paired all-attempt contract strict success **>= 7/8** (strictly greater than frozen pipe 6/8).
2. Across all pilot attempts, empty_output + timeout + contamination/meta_leak **< 50%**.
3. No proxy regression vs frozen pipe on the paired scenes: refined screen-grounding all-attempt rate >= {gate['continue_rule']['no_proxy_regression_vs_frozen_pipe_on_paired_scenes']['screen_grounding_proxy_refined_all_attempts_min']}; refined user-reply all-attempt rate >= {gate['continue_rule']['no_proxy_regression_vs_frozen_pipe_on_paired_scenes']['user_reply_proxy_refined_all_attempts_min']}; strict banter proxy >= {gate['continue_rule']['no_proxy_regression_vs_frozen_pipe_on_paired_scenes']['banter_proxy_given_strict_min']}; strict single proxy >= {gate['continue_rule']['no_proxy_regression_vs_frozen_pipe_on_paired_scenes']['single_proxy_given_strict_min']}; all-attempt output tokens per valid line <= {gate['continue_rule']['no_proxy_regression_vs_frozen_pipe_on_paired_scenes']['output_tokens_per_valid_line_all_attempt_max']}.
4. Complete-line incremental parser replay passes for the protocol (line-delimited output, complete lines emitted before end; not direct-API streaming latency).

**Early stop (inspected after first 8 serial attempts = 4 paired scenes x P0/P1):** if (empty_output + timeout + contamination/meta_leak) / 8 >= 0.50, stop immediately; record `stopped_early=true`; do not run remaining 40 rows.

**On gate failure:** stop prompt-only iteration and escalate to owner-gated direct API (G19-GATE-001) and human validation (G19-VALIDATE-001). No 99.5% / 98% claims from this 48-row pilot.

## Reporting contract (G19-ALT-003)
- Report all-attempt and strict-conditional denominators separately for contract success, empty/timeout/meta-leak, output tokens per valid line, user-reply/screen-grounding/banter proxies, incremental-display compatibility, and wall time.
- Proxies are deterministic heuristics, not human ratings. Wall time is explicitly **T3/OpenCode CLI wall including harness overhead — NOT direct API latency/TTFT**.
- Paid direct API stays 0 calls/$0; human ratings 0; independent non-DeepSeek judge 0; Android device E2E unverified; GPU disabled/0 CU.
"""
    (ROOT / "PROTOCOL_PILOT_PREREGISTRATION.md").write_text(md, encoding="utf-8", newline="\n")
    print("PROTOCOL_PREREG_DONE", json.dumps({
        "scenes": 24, "modes": dict(modes), "paired": len(fmt_ids),
        "heldout_single": heldout_single, "heldout_duo": heldout_duo,
        "pipe_paired_strict": f"{pipe['strict_n']}/8", "json_full_paired_strict": f"{jsonf['strict_n']}/8",
        "pipe_tokens_per_valid_line": pipe["output_tokens_per_valid_line"]["all_attempt_tokens_over_strict_valid_lines"],
        "pipe_user_reply_all": pipe["user_reply_proxy"]["all_attempts"],
        "pipe_screen_all": pipe["screen_grounding_proxy"]["refined_all_attempts"],
        "pipe_banter_strict": pipe["banter_proxy_100_duo"]["strict_conditional"],
        "pipe_single_strict": pipe["single_proxy_100"]["strict_conditional"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
