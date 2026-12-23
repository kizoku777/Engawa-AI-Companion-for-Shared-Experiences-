#!/usr/bin/env python3
"""Build Stage A7.2 reports, state snapshots, ledger update proposals, and freeze manifest.

Works only inside stage_a7_2/. Canonical parent ledgers are read-only inputs and
are NOT modified here; workflow owns canonical ledger updates.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A7_2 = HERE.parent
PARENT = STAGE_A7_2.parent
STAGE_A7 = PARENT / "stage_a7"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_json(path: Path, doc):
    write_text(path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def build_contract_report(metrics):
    o = metrics["overall"]
    oc = o["attempt_outcome_counts"]
    bm = metrics["by_method"]
    lines = [
        "# CONTRACT_REPORT — Stage A7.2 metric-contract repair (A7-CONTRACT-001)",
        "",
        "- Goal: **G19** (DeepSeek-first real-time companion conversation research, Stage A7/A7.2).",
        "- Scope: CPU-only recomputation of the frozen 920 latest-wins Stage A7 rows; **0 new generations, 0 GPU CU, 0 paid API calls/$0, 0 new tokens**.",
        "- Status: **G19 remains RESEARCHING / achieved=false**. This repairs the measurement contract and ledgers on existing data only.",
        "",
        "## 1. Contract adopted",
        "",
        "- Primary per-attempt outcome enum: `strict_success`, `parse_failure`, `timeout`, `empty_output`, `contamination/meta_leak`, `hit_cap`, `other`.",
        "- Detailed sub-outcomes retained for diagnostics (`timeout_empty`, `timeout_nonempty`, `schema_rejection`, `system_prompt_leak`, `tool_dsml_leak`, `meta_or_dev_prose`, `code_fence_wrapped_json`, `prefixed_or_wrapped_json`, `malformed_or_non_json`, `hit_cap_explicit`, `other`).",
        "- `intended_silence` is counted **only** when a raw row explicitly declares `intended_silence`/`explicit_silence`/`silence_declared=true` AND outcome is `strict_success` AND line_count == 0. Zero parsed lines without declaration is never silence.",
        "- Metrics are reported with **all-attempt** and **strict-conditional** denominators side by side.",
        "- Removed misleading interpretations: `empty_silence_rate` (conflated failures with silence) and parsed-only `meta_leak_rate` (hid 82 raw leak/meta rows).",
        "",
        "## 2. Frozen input reproduction",
        "",
        f"- Inputs: `stage_a7/data/deepseek_raw.jsonl`, `stage_a7/data/deepseek_extension.jsonl`, `stage_a7/data/scenarios_a7.jsonl`, `stage_a7/results/a7_metrics.json` (SHA-256 in `data_freeze_manifest.json`).",
        f"- Raw lines {metrics['scope']['raw_jsonl_lines_total']} → duplicates ignored (latest-wins) {metrics['scope']['duplicates_ignored_latest_wins']} → evaluated rows **{metrics['scope']['evaluated_rows']}**; scenarios {metrics['scope']['scenarios']}; measured existing tokens **{o['tokens_total']:,}**.",
        f"- Reproduction against stored `a7_metrics.json`: **{metrics['stored_metrics_reproduction']['matches']}** (rows, duplicates, scenarios, failure counts, tokens, `overall_by_method` match).",
        "",
        "## 3. Attempt outcomes (n=920)",
        "",
        "| primary outcome | rows | rate of all attempts |",
        "|---|---:|---:|",
    ]
    for k in metrics["contract"]["primary_outcome_enum"]:
        lines.append(f"| {k} | {oc[k]} | {o['attempt_outcome_rates_all_attempts'][k]*100:.2f}% |")
    lines += [
        "",
        f"- Strict success: **{o['strict_n']}/920 = {o['strict_parse_rate']*100:.2f}%**; non-strict failures: **{o['non_strict_n']}**.",
        f"- Intended silence (explicit/validated): **{o['intended_silence_n']}**; strict zero-line rows: **{metrics['intended_silence']['strict_zero_line_count']}**; zero-line non-strict failures: **{metrics['intended_silence']['zero_line_non_strict_count']}**.",
        f"- Raw-text contamination/meta-leak diagnostic: **{metrics['leak_diagnostic']['total_rows']} rows = {metrics['leak_diagnostic']['rate_all_attempts']*100:.2f}% of all attempts / {metrics['leak_diagnostic']['rate_non_strict']*100:.2f}% of non-strict attempts** ({metrics['leak_diagnostic']['suboutcome_counts']}). **Adjudication: deterministic heuristic, NON-HUMAN-ADJUDICATED.**",
        "- `hit_cap`: 0 rows in Stage A7 because raw rows carry no explicit finish_reason/truncation indicator; explicit indicators are required by the contract.",
        "",
        "## 4. All-attempt vs strict-conditional quality (n=920, strict n=644)",
        "",
        "| metric | all attempts | strict-conditional |",
        "|---|---:|---:|",
        f"| screen grounded | {o['screen_grounded_rate_all_attempts']*100:.2f}% | {o['screen_grounded_rate_given_strict']*100:.2f}% |",
        f"| user reply (rows with user utterance) | {o['user_reply_rate_all_attempts']*100:.2f}% | {o['user_reply_rate_given_strict']*100:.2f}% |",
        f"| duo both speakers | {o['duo_both_speakers_rate_all_attempts']*100:.2f}% | {o['duo_both_speakers_rate_given_strict']*100:.2f}% |",
        f"| mean rule score /100 | {o['mean_rule_score_100_all_attempts']:.2f} | {o['mean_rule_score_100_given_strict']:.2f} |",
        "",
        "### By method (all-attempt / strict-conditional)",
        "",
        "| method | n | strict n | strict rate | screen all→strict | rule all→strict |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for m in sorted(bm):
        a = bm[m]
        lines.append(
            f"| {m} | {a['n_all_attempts']} | {a['strict_n']} | {a['strict_parse_rate']*100:.1f}% | "
            f"{a['screen_grounded_rate_all_attempts']*100:.1f}% → {a['screen_grounded_rate_given_strict']*100:.1f}% | "
            f"{a['mean_rule_score_100_all_attempts']:.2f} → {a['mean_rule_score_100_given_strict']:.2f} |"
        )
    lines += [
        "",
        "## 5. Limitations and G19 decision",
        "",
        "- These are deterministic rule/heuristic metrics over OpenCode Go DeepSeek generations, **not human evaluation and not independent judge evaluation**.",
        "- T3/OpenCode wall time (P50 14,356 ms / P95 24,147 ms) includes CLI/agent/session overhead and is **not** direct DeepSeek API latency; the 2–3s target remains UNVERIFIED.",
        "- Direct paid DeepSeek API: **0 calls / $0**; human blind eval: **0 ratings**; independent judge: **0 ratings**; Android device E2E: **UNVERIFIED**.",
        "- **G19 stays RESEARCHING / achieved=false.** The next gated steps are frozen in `DIRECT_API_PREREG.md` and `EVALUATION_PACKAGE_REPORT.md`.",
        "",
        "## 6. Reproduction",
        "",
        "```powershell",
        "python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/contract_eval_a7_2.py",
        "python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/scripts -p \"test_contract_a7_2.py\" -v",
        "```",
    ]
    return "\n".join(lines) + "\n"


def build_direct_api_report(protocol, cost_est, dry):
    m = protocol["matrix"]
    est = protocol["planning_cost_estimate_not_billed"]["estimates_usd"]
    agg = dry["aggregate"]
    lines = [
        "# DIRECT_API_PREREG — Stage A7.2 separately gated direct DeepSeek API protocol (A7-DIRECT-API-PREREG-001)",
        "",
        "- Status: **FROZEN PREREGISTERED / NOT EXECUTED**. Paid API: **0 calls / $0**. No network client exists in the harness; live transport is hard-blocked.",
        "- Mock dry-run: 324 mock requests through `MockTransport`; **paid_api_calls=0**, **paid_api_usd=0**; labeled `MOCK_ONLY_NOT_LIVE_EVIDENCE`.",
        "- T3/OpenCode wall time is **never** used as direct DeepSeek API latency.",
        "",
        "## 1. G18 target definitions carried forward",
        "",
        "| target | definition |",
        "|---|---|",
        f"| first meaningful complete utterance | P50 ≤ {protocol['target_definitions_from_G18']['first_meaningful_utterance_p50_ms_le']:.0f} ms |",
        f"| all complete utterances | P95 ≤ {protocol['target_definitions_from_G18']['all_utterances_complete_p95_ms_le']:.0f} ms (aim ≤ {protocol['target_definitions_from_G18']['all_utterances_complete_p95_ms_aim_le']:.0f} ms) |",
        f"| normal utterance display gap | {protocol['target_definitions_from_G18']['normal_utterance_gap_min_ms']:.0f}–{protocol['target_definitions_from_G18']['normal_utterance_gap_max_ms']:.0f} ms |",
        f"| user interrupt processing | ≤ {protocol['target_definitions_from_G18']['interrupt_ack_ms_le']:.0f} ms |",
        f"| format strict success | ≥ {protocol['target_definitions_from_G18']['format_strict_success_rate_ge']*100:.1f}% (all attempts) |",
        "| quality gates | no contamination/meta-leak, no filler/forced closure, screen grounded ≥85% strict-conditional, user reply ≥60% strict-conditional, duo both speakers ≥95% strict-conditional |",
        "",
        "## 2. Reduced matrix (324 requests)",
        "",
        "| phase | requests | notes |",
        "|---|---:|---|",
    ]
    for p in m["phases"]:
        lines.append(f"| {p['phase']} | {p['requests']} | prefix_cache={p['prefix_cache']} |")
    lines += [
        "",
        f"- Scenes: {m['scenes_total']} balanced single/duo (12+12) drawn deterministically from the 100 Stage A7 scenes; scene ids frozen in `results/direct_api_protocol.json`.",
        f"- Methods: primary {m['methods_primary']}; alternatives {m['methods_alternatives']}.",
        f"- Formats: custom first (`custom_a7_json`), comparison {m['formats_comparison']}.",
        f"- Caps: primary {m['caps_primary']}; bounded exploration {m['caps_bounded_exploration']}.",
        "- Settings: streaming, non-thinking, prefix/cache where provider supports; max_retries=1; timeout 3000 ms; provider cache hit/miss recorded from usage (never assumed).",
        "- Timing fields separated: request-start → TTFT → first meaningful complete utterance → all complete utterances → parse → display; interrupt ack; timeout; truncation; filler/forced closure; retries; cancellations; usage; cache hit/miss; cost.",
        "",
        "## 3. Cost model and planning estimate (NOT billed)",
        "",
        "- Official DeepSeek Flash pricing snapshot 2026-12-23 (USD per 1M tokens): off-peak hit $0.003 / miss $0.15 / output $0.6; peak hit $0.006 / miss $0.3 / output $1.2; FX 165 JPY/USD. Verify at approval time.",
        "- Formula: `cost_usd = hit/1e6*price_hit + (input-hit)/1e6*price_miss + output/1e6*price_out`; reasoning-token billing treatment recorded separately as a sensitivity.",
        f"- Stage A7 measured per-row token means used only for planning: input {protocol['planning_cost_estimate_not_billed']['stage_a7_measured_means_per_row']['input_tokens']}, output {protocol['planning_cost_estimate_not_billed']['stage_a7_measured_means_per_row']['output_tokens']}, reasoning {protocol['planning_cost_estimate_not_billed']['stage_a7_measured_means_per_row']['reasoning_tokens']}.",
        "",
        "| cache-hit assumption / tier | planning estimate USD (324 requests) |",
        "|---|---:|",
    ]
    for k, v in est.items():
        lines.append(f"| {k} | ${v:.6f} |")
    lines += [
        "",
        f"- Proposed approval envelope: max_calls **{protocol['execution_gate']['proposed_max_calls']}**, max_usd **${protocol['execution_gate']['proposed_max_usd']:.2f}**; requires separate approval file with `approved=true`, `approver`, `approved_at`, `max_calls`, `max_usd`.",
        "- No approval file exists (only `approval/PAID_API_APPROVAL.example.json` with `approved=false`). Paid API remains **0 calls / $0**.",
        "",
        "## 4. Mock-only dry-run branch coverage (NOT live evidence)",
        "",
        f"- Mock requests: {dry['mock_requests']}; mock transport calls (incl. retries): {dry['mock_transport_calls']}; paid calls: {dry['paid_api_calls']}; paid USD: {dry['paid_api_usd']}.",
        f"- Injected mock outcomes: {agg['all_attempt']['attempt_outcome_counts']}.",
        f"- Mock timing split (ms): TTFT P50/P95 {agg['latency']['ttft_ms']['p50']}/{agg['latency']['ttft_ms']['p95']}; first meaningful P50/P95 {agg['latency']['first_meaningful_utterance_ms']['p50']}/{agg['latency']['first_meaningful_utterance_ms']['p95']}; all complete P50/P95 {agg['latency']['all_utterances_complete_ms']['p50']}/{agg['latency']['all_utterances_complete_ms']['p95']}; display-last P50/P95 {agg['latency']['display_last_ms']['p50']}/{agg['latency']['display_last_ms']['p95']}.",
        f"- Mock cache status counts: {agg['cache_status_counts']}; mock cost (off-peak, not billed): ${agg['cost_usd_off_peak_total']:.6f}.",
        f"- Mock target checks: {agg['target_checks']}. Mock `all_targets_met={agg['all_targets_met']}` is **not** a live result and never an achievement claim.",
        "- Branches mock-tested by unit tests: success fast, success cache-hit, slow first-meaningful, slow full, timeout, empty output, parse failure, contamination/meta-leak, truncated/hit-cap, filler/forced closure, retry→success, retry exhausted, cancelled, late interrupt ack, user-priority miss, approval gate, live-transport hard block.",
        "",
        "## 5. Execution gate",
        "",
        "- `run_benchmark(live=True)` returns `BLOCKED_PAID_API` without approval and `BLOCKED_LIVE_TRANSPORT_NOT_IMPLEMENTED` even with a fake approval; it never makes a network call.",
        "- A later implementation cycle must add the approved live transport and budget guard before any paid call. Until then: **0 calls / $0**.",
        "",
        "## 6. Reproduction",
        "",
        "```powershell",
        "python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/direct_api_prereg_a7_2.py --write-dry-run",
        "python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/scripts -p \"test_direct_api_a7_2.py\" -v",
        "```",
    ]
    return "\n".join(lines) + "\n"


def build_eval_report(manifest, audit):
    lines = [
        "# EVALUATION_PACKAGE_REPORT — Stage A7.2 blind human + independent judge preparation (A7-EVAL-PACKAGE-001)",
        "",
        "- Status: **FROZEN PREPARATION ONLY / 0 human ratings / 0 independent-judge ratings**.",
        "- Human blind evaluation and independent judge evaluation are **UNVERIFIED / NOT RUN**. No human or independent evidence is claimed.",
        "- A6 commentary data: **HELD** pending rights/contract confirmation. OpenCode Go/DeepSeek outputs: **HELD** for training use pending terms confirmation.",
        "",
        "## 1. Corrected 920-row screening audit",
        "",
        f"- Rows: **{audit['source_rows']}** (latest-wins; duplicates ignored {audit['latest_wins_duplicates_ignored']}).",
        f"- Outcome counts: {audit['outcome_counts']}.",
        f"- Eligible for human quality rating (strict success, ≥1 line, not intended silence): **{audit['eligible_for_human_quality_rating_n']}**; screened out: **{audit['screened_out_n']}**.",
        "- Screening flags per row: attempt outcome, strict success, explicit intended silence, contamination/meta-leak diagnostic, screen grounded, user present/reply, duo both speakers, repeat flag, sentence end, memory used, rule score, eligible flag.",
        "- Zero-line non-strict failures are flagged as failures, never silence; raw-text leak/meta labels are marked non-human-adjudicated.",
        "",
        "## 2. Blind human evaluation sheet and UI",
        "",
        f"- `evaluation/HUMAN_BLIND_SHEET.csv`: **{manifest['counts']['blind_human_items']} items** (4 per method A–L; 2 single + 2 duo per method where available; unique scenes; seed {manifest['seed']}).",
        "- Method/model names and scenario ids are hidden from the sheet; scores are blank. Hidden key is in `evaluation/HUMAN_BLIND_KEY.json` (do not show to raters).",
        "- `evaluation/human_blind_ui.html`: offline single-file HUMAN_BLIND_EVALUATION UI; loads items only, hides key, scores 6 dimensions /100, saves local draft, exports CSV. No network resources, no key embedded.",
        "- `evaluation/future_direct_api_sheet_template.csv`: blank rubric template for future approved direct-API outputs.",
        "",
        "## 3. Independent judge protocol",
        "",
        "- `evaluation/INDEPENDENT_JUDGE_PROTOCOL.md` and `evaluation/judge_rubric.json` are frozen.",
        "- Judge **must not be DeepSeek family** (`deepseek`, `opencode-go/deepseek` excluded); candidates: Antigravity Neon (availability gated), non-DeepSeek local offline judge (e.g. Qwen2.5-7B/14B as offline control only), or other non-DeepSeek family after separate approval.",
        "- Same 100-point rubric and explicit screening flags; all-attempt and strict-conditional denominators reported side by side; bootstrap 95% CI and human–judge agreement (Spearman/Krippendorff) planned.",
        "- No claim until actual ratings exist. Current counts: human **0**, independent judge **0**.",
        "",
        "## 4. Reproduction",
        "",
        "```powershell",
        "python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/build_eval_package_a7_2.py",
        "python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/scripts -p \"test_eval_package_a7_2.py\" -v",
        "```",
    ]
    return "\n".join(lines) + "\n"


def build_gpu_plan():
    return """# GPU_CONTROL_MODEL_PLAN — Stage A7.2 (CPU-only cycle, GPU disabled)

- This cycle is **CPU-only**: GPU disabled, no Colab session, **0 new GPU CU**, no paid API.
- Existing Stage A7 T4 weak-label study is preserved unchanged: 5 shared-encoder MLP models (linear/h32/h64/h128/h256), 14 heads (R1–R14 / M1–M9 coverage), 21.02 s wall, 33.11 MB peak, **0.07 CU** already recorded in the canonical GPU ledger (cumulative 30.32 / 80 CU, reserve ≥30 CU, balance 240.75 CU).
- A7.2 GPU control-model improvement work is **BLOCKED this cycle** by (1) GPU disabled directive, and (2) training-use data holds:
  - A6 commentary data: HELD pending rights/source/contract confirmation.
  - OpenCode Go / DeepSeek outputs: HELD for SFT/DPO/distillation/training pending terms confirmation.
- No new GPU training was run and no DeepSeek/A6 data was used for training. `results/gpu_control_status.json` records `gpu_used=false`, `gpu_cu=0`, `gpu_session=""`.
- A7.2 frozen data manifest pins the Stage A7 inputs for future contract-aware evaluation; it does not authorize training use.
- When GPU + rights are separately enabled, the candidate plan is: device-observable features only; existing rule baselines + Stage A7 M1–M9 models as baselines; synthetic weak-label smoke test first; adopt only on measured improvement with independent validation; no additional API; preserve deletion/consent/budget/safety guards.
"""


def build_readme(state):
    return f"""# Stage A7.2 — DeepSeek-first conversation research contract, direct-API prereg, evaluation package

- Goal: **G19** — DeepSeek-first real-time companion conversation research (Stage A7/A7.2).
- Status: **RESEARCHING / achieved=false**. CPU-only cycle: **0 new generations, 0 GPU CU, 0 paid API calls/$0, 0 new tokens**.
- Work is confined to `stage_a7_2/`; `stage_a7/` artifacts and canonical parent ledgers are read-only inputs and were not modified.
- Model context: Stage A7 generations used `opencode-go/deepseek-v4.1-flash` via isolated OpenCode Go sessions; T3/OpenCode wall time is not direct API latency.

## Experiments executed (CPU-only)

1. **A7-CONTRACT-001** — split `attempt_outcome` + explicit `intended_silence` + all-attempt/strict-conditional contract recomputed on the frozen 920 latest-wins rows (`CONTRACT_REPORT.md`, `results/a7_2_contract_metrics.json`, `results/a7_2_leak_diagnostic.json`, `scripts/contract_eval_a7_2.py`, `scripts/test_contract_a7_2.py`).
2. **A7-DIRECT-API-PREREG-001** — separately gated direct DeepSeek API protocol + mock-only adapter/dry-run harness covering every branch; paid API remains 0 (`DIRECT_API_PREREG.md`, `results/direct_api_protocol.json`, `results/direct_api_dry_run_report.json`, `scripts/direct_api_prereg_a7_2.py`, `scripts/test_direct_api_a7_2.py`).
3. **A7-EVAL-PACKAGE-001** — frozen 920-row screening audit, 48-item blind human sheet + offline UI, non-DeepSeek independent judge protocol; 0 ratings (`EVALUATION_PACKAGE_REPORT.md`, `evaluation/`, `scripts/build_eval_package_a7_2.py`, `scripts/test_eval_package_a7_2.py`).
4. **Android handoff** — contract-aware vectors and handoff referencing the unchanged Stage A7 Java candidate; device E2E still UNVERIFIED (`ANDROID_HANDOFF.md`, `android/`).
5. **GPU control models** — not run (GPU disabled + data hold); plan/status in `GPU_CONTROL_MODEL_PLAN.md`, `results/gpu_control_status.json`.

## Key measured results (existing data only)

- 920 latest-wins rows (41 duplicates ignored); existing measured tokens 1,653,888 (not re-billed).
- Strict success 644/920 = 70.00%; non-strict 276 = parse_failure 38 + timeout 5 + empty_output 151 + contamination/meta_leak 82 + hit_cap 0 + other 0.
- Explicit intended silence = 0; all 276 zero-line rows are non-strict failures (never silence).
- All-attempt → strict-conditional: screen grounded 63.04% → 90.06%; user reply 43.75% → 60.87%; duo both speakers 69.35% → 100.00%; mean rule score 65.26 → 93.08.
- Raw-text leak/meta diagnostic: 82 rows (8.91% all attempts; 29.71% non-strict) = 17 system-prompt leaks + 3 tool/DSML + 62 meta/dev prose; deterministic heuristic, **non-human-adjudicated**.
- Direct API mock dry-run: 324 mock requests, 0 paid calls/$0, planning estimate $0.030–$0.177 (not billed); all targets met = false (mock injected failures only, not evidence).
- Human ratings 0; independent judge ratings 0; Android device E2E UNVERIFIED; 2–3s direct-API target UNVERIFIED.

## Budgets (from canonical ledgers, unchanged)

- GPU cumulative: 30.32 / 80 CU (remaining 49.68; reserve min 30; balance 240.75 CU); A7.2 GPU spend 0.00 CU; no active sessions.
- Research tokens: 7,386,612 / 1,000,000,000 (A7 existing 1,653,888 already counted; A7.2 adds 0).
- Paid API: 0 calls / $0; additional CU purchase: false; main merge: not done.

## Reproduce

```powershell
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/contract_eval_a7_2.py
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/direct_api_prereg_a7_2.py --write-dry-run
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/build_eval_package_a7_2.py
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/build_android_handoff_a7_2.py
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/build_reports_a7_2.py
python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/scripts -p "test_*_a7_2.py" -v
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/check_a7_2_deliverables.py
```

## Honest limits

- Rule/heuristic metrics are not human or independent evaluation.
- T3/OpenCode wall time is not direct DeepSeek API latency; no direct API call was made.
- Mock dry-run is harness verification only, never speed/quality/cost evidence.
- No Android device E2E; no PSD/product/main changes; no Irodori TTS.
"""


def build_state(metrics, protocol, dry, manifest, audit, android, now):
    o = metrics["overall"]
    return {
        "schema": "engawa-stage-a7-2-research-state-v1",
        "updated": now,
        "stage": "stage_a7_2",
        "branch": "t3/stage-a72-deepseek-research",
        "status": "researching_unvalidated",
        "goal_id": "G19",
        "achieved": False,
        "achieved_claim": False,
        "policy": "DEEPSEEK_FIRST_RESEARCH_POLICY.md",
        "generation_model": "opencode-go/deepseek-v4.1-flash",
        "execution_model": "opencode-go/deepseek-v4.1-flash",
        "data": {
            "frozen_source": "stage_a7/data/deepseek_raw.jsonl + deepseek_extension.jsonl (read-only)",
            "evaluated_rows_latest_wins": metrics["scope"]["evaluated_rows"],
            "duplicates_ignored": metrics["scope"]["duplicates_ignored_latest_wins"],
            "scenarios": metrics["scope"]["scenarios"],
            "existing_measured_tokens": o["tokens_total"],
            "new_generations_this_stage": 0,
            "new_tokens_this_stage": 0,
            "training_use": "HELD_PENDING_OPENCODE_GO_DEEPSEEK_TERMS; A6 data HELD_PENDING_RIGHTS",
        },
        "contract_metrics": {
            "primary_outcomes": o["attempt_outcome_counts"],
            "strict_success_n": o["strict_n"],
            "strict_parse_rate": o["strict_parse_rate"],
            "intended_silence_explicit_n": o["intended_silence_n"],
            "zero_line_non_strict_n": metrics["intended_silence"]["zero_line_non_strict_count"],
            "raw_text_contamination_meta_leak_rows": metrics["leak_diagnostic"]["total_rows"],
            "raw_text_leak_adjudication": "NON_HUMAN_ADJUDICATED_DETERMINISTIC_DIAGNOSTIC",
            "all_attempt": {
                "screen_grounded_rate": o["screen_grounded_rate_all_attempts"],
                "user_reply_rate": o["user_reply_rate_all_attempts"],
                "duo_both_speakers_rate": o["duo_both_speakers_rate_all_attempts"],
                "mean_rule_score_100": o["mean_rule_score_100_all_attempts"],
            },
            "strict_conditional": {
                "screen_grounded_rate": o["screen_grounded_rate_given_strict"],
                "user_reply_rate": o["user_reply_rate_given_strict"],
                "duo_both_speakers_rate": o["duo_both_speakers_rate_given_strict"],
                "mean_rule_score_100": o["mean_rule_score_100_given_strict"],
            },
            "stored_metrics_reproduced": metrics["stored_metrics_reproduction"]["matches"],
        },
        "direct_api": {
            "status": protocol["status"],
            "paid_api_calls": 0,
            "paid_api_usd": 0.0,
            "protocol_requests": protocol["matrix"]["total_requests"],
            "approval_present": False,
            "live_transport_implemented": False,
            "mock_dry_run_requests": dry["mock_requests"],
            "mock_dry_run_paid_calls": dry["paid_api_calls"],
            "mock_evidence_label": dry["evidence_label"],
            "planning_estimate_usd_not_billed": protocol["planning_cost_estimate_not_billed"]["estimates_usd"],
        },
        "evaluation_package": {
            "status": manifest["status"],
            "screening_rows": manifest["counts"]["screening_rows"],
            "blind_human_items": manifest["counts"]["blind_human_items"],
            "human_ratings": 0,
            "independent_judge_ratings": 0,
            "judge_family_excludes_deepseek": True,
            "hold_flags": manifest["hold_flags"],
        },
        "android": {
            "handoff": "ANDROID_HANDOFF.md",
            "vectors_total": android["vectors_total"],
            "stage_a7_host_jvm_parity": android["stage_a7_host_jvm_parity"],
            "android_device_e2e": android["android_device_e2e"],
            "product_wiring": False,
            "main_merge": False,
        },
        "gpu": {
            "gpu_used": False,
            "gpu_cu_this_stage": 0.0,
            "gpu_session": "",
            "status": "BLOCKED_GPU_DISABLED_AND_DATA_HOLD",
            "existing_stage_a7_gpu_cu": 0.07,
        },
        "budgets": {
            "gpu_cap_total_cu": 80,
            "gpu_used_cu": 30.32,
            "gpu_remaining_cu": 49.68,
            "reserve_min_cu": 30,
            "colab_balance_cu": 240.75,
            "token_cap": 1000000000,
            "token_measured_total_from_ledger": 7386612,
            "token_added_this_stage": 0,
            "paid_api_calls": 0,
            "paid_api_usd": 0.0,
            "additional_cu_purchase": False,
        },
        "evaluation_limits": {
            "human_blind_eval": "NOT_RUN_UNVERIFIED_0_RATINGS",
            "independent_judge": "NOT_RUN_UNVERIFIED_0_RATINGS",
            "direct_deepseek_api_latency_cost_cache": "BLOCKED_0_CALLS_UNVERIFIED",
            "android_device_e2e": "NOT_RUN_UNVERIFIED",
            "product_speed_2_3s": "UNVERIFIED",
            "t3_opencode_wall_time_is_not_direct_api_latency": True,
            "mock_dry_run_is_not_live_evidence": True,
        },
        "experiments": ["A7-CONTRACT-001", "A7-DIRECT-API-PREREG-001", "A7-EVAL-PACKAGE-001"],
        "reports": [
            "README.md", "CONTRACT_REPORT.md", "DIRECT_API_PREREG.md", "EVALUATION_PACKAGE_REPORT.md",
            "ANDROID_HANDOFF.md", "GPU_CONTROL_MODEL_PLAN.md", "CURRENT_EXPERIMENT.md", "PROGRESS.md",
            "LEDGER_UPDATE_PROPOSAL.json", "data_freeze_manifest.json", "RESEARCH_STATE.json",
        ],
        "next_priorities": [
            "Separate paid-API approval -> implement approved live transport -> run frozen direct API protocol (currently 0 calls/$0)",
            "Human blind ratings using evaluation/human_blind_ui.html or HUMAN_BLIND_SHEET.csv (currently 0)",
            "Independent non-DeepSeek judge execution using frozen protocol/rubric (currently 0)",
            "Android device E2E for contract vectors + PSD/T3ExpressionBridge regression (UNVERIFIED)",
            "GPU control-model work only when GPU enabled AND training-use terms/rights confirmed (currently blocked)",
        ],
    }


def build_ledger_proposal(metrics, protocol, dry, manifest, android, now):
    o = metrics["overall"]
    return {
        "schema": "engawa-a7-2-ledger-update-proposal-v1",
        "created": now,
        "note": (
            "Canonical parent ledgers were NOT modified by stage_a7_2 (workflow owns canonical ledger updates). "
            "This proposal and stage_a7_2/state/* snapshots contain the consistent measured updates."
        ),
        "canonical_ledgers_modified": False,
        "canonical_budget_invariants": {
            "gpu_total_used_cu": 30.32,
            "gpu_cap_cu": 80,
            "gpu_remaining_cu": 49.68,
            "reserve_min_cu": 30,
            "balance_cu": 240.75,
            "token_measured_total": 7386612,
            "token_cap": 1000000000,
            "paid_api_calls": 0,
            "paid_api_usd": 0.0,
            "a7_2_gpu_cu_added": 0.0,
            "a7_2_tokens_added": 0,
        },
        "proposed_updates": {
            "GOAL_REGISTRY.json": {
                "goal_id": "G19",
                "status": "RESEARCHING",
                "achieved": False,
                "current_measurement": (
                    f"Stage A7.2 contract repair on frozen 920 rows: strict 644/920 (70.00%), intended_silence=0, "
                    f"outcomes={o['attempt_outcome_counts']}, raw leak/meta diagnostic 82 (non-human-adjudicated); "
                    f"all-attempt vs strict-conditional screen {o['screen_grounded_rate_all_attempts']*100:.2f}%->{o['screen_grounded_rate_given_strict']*100:.2f}%, "
                    f"rule {o['mean_rule_score_100_all_attempts']:.2f}->{o['mean_rule_score_100_given_strict']:.2f}; "
                    "direct API prereg 324 requests/mock-only 0 paid calls/$0; human/judge 0 ratings; GPU 0 CU; G19 not achieved."
                ),
                "evidence_files_add": [
                    "stage_a7_2/CONTRACT_REPORT.md", "stage_a7_2/results/a7_2_contract_metrics.json",
                    "stage_a7_2/DIRECT_API_PREREG.md", "stage_a7_2/results/direct_api_protocol.json",
                    "stage_a7_2/EVALUATION_PACKAGE_REPORT.md", "stage_a7_2/evaluation/evaluation_package_manifest.json",
                    "stage_a7_2/ANDROID_HANDOFF.md", "stage_a7_2/RESEARCH_STATE.json",
                ],
            },
            "EXPERIMENT_LEDGER.json": {
                "add_experiments": [
                    {"id": "A7-CONTRACT-001", "goal_ids": ["G19"], "date": "2026-12-23",
                     "hypothesis": "Split attempt_outcome/intended_silence/all-attempt/strict-conditional contract fixes misleading silence/meta-leak metrics on frozen 920 rows.",
                     "setup": "CPU-only deterministic recomputation of stage_a7 920 latest-wins rows; 0 generations/GPU/API.",
                     "result": f"strict 644/920; outcomes {o['attempt_outcome_counts']}; intended_silence 0; leak diagnostic 82 non-human-adjudicated; stored metrics reproduced={metrics['stored_metrics_reproduction']['matches']}.",
                     "verdict": "CONTRACT_REPAIRED_G19_STILL_RESEARCHING", "gpu_cu": 0, "tokens": 0,
                     "evidence": ["stage_a7_2/CONTRACT_REPORT.md", "stage_a7_2/results/a7_2_contract_metrics.json"]},
                    {"id": "A7-DIRECT-API-PREREG-001", "goal_ids": ["G19"], "date": "2026-12-23",
                     "hypothesis": "Frozen direct-API protocol + mock harness can validate all timing/failure/cache/cost branches before any paid call.",
                     "setup": "CPU-only protocol (324 requests) + MockTransport dry-run; 0 network/API.",
                     "result": f"mock requests {dry['mock_requests']}, paid calls {dry['paid_api_calls']}/$0; all branches exercised; live blocked; planning estimate not billed.",
                     "verdict": "PREREGISTERED_MOCK_TESTED_NOT_EXECUTED", "gpu_cu": 0, "tokens": 0,
                     "evidence": ["stage_a7_2/DIRECT_API_PREREG.md", "stage_a7_2/results/direct_api_dry_run_report.json"]},
                    {"id": "A7-EVAL-PACKAGE-001", "goal_ids": ["G19"], "date": "2026-12-23",
                     "hypothesis": "Blind human sheet/UI + non-DeepSeek judge protocol with screening flags can freeze evaluation before any ratings exist.",
                     "setup": "CPU-only preparation over 920 screening rows + 48-item blind sheet + UI + judge protocol; 0 ratings.",
                     "result": "48 blind items (12 methods), 920 screening rows, 0 human/judge ratings, holds preserved; no claims.",
                     "verdict": "FROZEN_PREPARATION_NO_RATINGS", "gpu_cu": 0, "tokens": 0,
                     "evidence": ["stage_a7_2/EVALUATION_PACKAGE_REPORT.md", "stage_a7_2/evaluation/evaluation_package_manifest.json"]},
                ],
            },
            "GPU_RESOURCE_LEDGER.json": {
                "total_used_cu": 30.32, "remaining_cu": 49.68, "balance_cu": 240.75,
                "stage_a7_2_gpu_cu": 0.0, "gpu_session": "", "active_sessions": 0,
                "note": "CPU-only cycle; GPU disabled; existing stage_a7_gpu_cu 0.07 preserved; no new CU.",
            },
            "TOKEN_USAGE_LEDGER.json": {
                "total_measured_tokens": 7386612, "remaining_measured_tokens": 992613388,
                "stage_a7_2_measured_tokens": 0,
                "note": "No new generation/token spend; stage_a7 1,653,888 already counted and not double-counted; paid API 0/$0.",
            },
            "RESEARCH_STATE.json": {"stage": "stage_a7_2", "status": "researching_unvalidated", "achieved": False,
                                     "note": "Use stage_a7_2/RESEARCH_STATE.json for detailed state."},
            "CURRENT_EXPERIMENT.md": {"active_experiment": "none (A7.2 CPU-only prep complete; direct API/human/judge/GPU blocked/gated)",
                                      "note": "See stage_a7_2/CURRENT_EXPERIMENT.md."},
        },
    }


def build_freeze_manifest(now):
    input_rel = [
        "stage_a7/data/deepseek_raw.jsonl",
        "stage_a7/data/deepseek_extension.jsonl",
        "stage_a7/data/scenarios_a7.jsonl",
        "stage_a7/data/scenarios_a7_extension.jsonl",
        "stage_a7/results/a7_metrics.json",
        "stage_a7/results/a7_extra.json",
        "stage_a7/results/FAILURE_CASES.json",
        "stage_a7/scripts/evaluate_a7.py",
        "stage_a7/scripts/prompts_a7.py",
        "stage_a7/scripts/scenarios_a7.py",
        "stage_a7/android/src/dev/muse/research/dialogue/A7DialogueParser.java",
        "stage_a7/android/src/dev/muse/research/dialogue/A7DisplayScheduler.java",
        "stage_a7/android/src/dev/muse/research/dialogue/A7CandidateRuntimeTest.java",
    ]
    inputs = []
    for rel in input_rel:
        p = PARENT / rel
        if p.exists():
            inputs.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    output_rel = [
        "stage_a7_2/results/a7_2_contract_metrics.json",
        "stage_a7_2/results/a7_2_model_comparison.csv",
        "stage_a7_2/results/a7_2_leak_diagnostic.json",
        "stage_a7_2/results/direct_api_protocol.json",
        "stage_a7_2/results/direct_api_cost_estimate.json",
        "stage_a7_2/results/direct_api_dry_run_report.json",
        "stage_a7_2/evaluation/SCREENING_AUDIT.json",
        "stage_a7_2/evaluation/HUMAN_BLIND_SHEET.csv",
        "stage_a7_2/evaluation/HUMAN_BLIND_KEY.json",
        "stage_a7_2/evaluation/human_blind_ui.html",
        "stage_a7_2/evaluation/INDEPENDENT_JUDGE_PROTOCOL.md",
        "stage_a7_2/evaluation/judge_rubric.json",
        "stage_a7_2/evaluation/future_direct_api_sheet_template.csv",
        "stage_a7_2/evaluation/evaluation_package_manifest.json",
        "stage_a7_2/android/android_contract_vectors.jsonl",
        "stage_a7_2/android/android_contract_summary.json",
        "stage_a7_2/results/gpu_control_status.json",
    ]
    outputs = []
    for rel in output_rel:
        p = PARENT / rel
        if p.exists():
            outputs.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    return {
        "schema": "engawa-a7-2-data-freeze-manifest-v1",
        "created": now,
        "note": "Stage A7 inputs are frozen read-only references (not copied/duplicated); Stage A7.2 outputs are derived CPU-only. Training use of A6/DeepSeek data remains HELD.",
        "inputs": inputs,
        "outputs": outputs,
    }


def main():
    now = datetime.now().isoformat(timespec="seconds")
    metrics = load_json(STAGE_A7_2 / "results" / "a7_2_contract_metrics.json")
    protocol = load_json(STAGE_A7_2 / "results" / "direct_api_protocol.json")
    cost_est = load_json(STAGE_A7_2 / "results" / "direct_api_cost_estimate.json")
    dry = load_json(STAGE_A7_2 / "results" / "direct_api_dry_run_report.json")
    manifest = load_json(STAGE_A7_2 / "evaluation" / "evaluation_package_manifest.json")
    audit = load_json(STAGE_A7_2 / "evaluation" / "SCREENING_AUDIT.json")
    android = load_json(STAGE_A7_2 / "android" / "android_contract_summary.json")

    gpu_status = {
        "schema": "engawa-a7-2-gpu-control-status-v1",
        "experiment_id": "A7-GPU-CONTROL-PLAN-001",
        "gpu_used": False,
        "gpu_cu_this_stage": 0.0,
        "gpu_session": "",
        "status": "BLOCKED_GPU_DISABLED_AND_DATA_HOLD",
        "existing_stage_a7_gpu": {"cu_used": 0.07, "models": 5, "labels": "synthetic weak-label rules; no DeepSeek/A6 training data"},
        "data_hold": {
            "a6_commentary_data": "HELD_PENDING_RIGHTS_CONTRACT_CONFIRMATION",
            "opencode_go_deepseek_training_use": "HELD_PENDING_TERMS_CONFIRMATION",
        },
        "budget": {"gpu_total_used_cu": 30.32, "gpu_cap_cu": 80, "remaining_cu": 49.68, "reserve_min_cu": 30, "balance_cu": 240.75},
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "note": "No GPU session started; no Colab call; existing stage_a7 GPU artifacts preserved.",
    }
    write_json(STAGE_A7_2 / "results" / "gpu_control_status.json", gpu_status)

    write_text(STAGE_A7_2 / "CONTRACT_REPORT.md", build_contract_report(metrics))
    write_text(STAGE_A7_2 / "DIRECT_API_PREREG.md", build_direct_api_report(protocol, cost_est, dry))
    write_text(STAGE_A7_2 / "EVALUATION_PACKAGE_REPORT.md", build_eval_report(manifest, audit))
    write_text(STAGE_A7_2 / "GPU_CONTROL_MODEL_PLAN.md", build_gpu_plan())

    state = build_state(metrics, protocol, dry, manifest, audit, android, now)
    write_json(STAGE_A7_2 / "RESEARCH_STATE.json", state)
    write_text(STAGE_A7_2 / "README.md", build_readme(state))

    proposal = build_ledger_proposal(metrics, protocol, dry, manifest, android, now)
    write_json(STAGE_A7_2 / "LEDGER_UPDATE_PROPOSAL.json", proposal)

    current = f"""# CURRENT_EXPERIMENT — Stage A7.2 ({now})

## Active experiment
- **None running** (CPU-only preparation cycle complete). GPU disabled; no Colab session; paid API 0 calls/$0.

## Completed this cycle (measured, CPU-only, 0 new generations / 0 GPU CU / 0 new tokens)
- **A7-CONTRACT-001**: corrected contract on frozen 920 latest-wins Stage A7 rows. Strict 644/920 (70.00%); outcomes {metrics['overall']['attempt_outcome_counts']}; explicit intended silence 0; zero-line non-strict failures 276; raw leak/meta diagnostic 82 (non-human-adjudicated); all-attempt→strict-conditional screen 63.04%→90.06%, user reply 43.75%→60.87%, duo both 69.35%→100.00%, rule score 65.26→93.08; stored metrics reproduced=True.
- **A7-DIRECT-API-PREREG-001**: frozen 324-request protocol (single/duo, D/G + H/E, custom first + json_min/ndjson, caps 64/96 + bounded 24/48/128, streaming/non-thinking/prefix-cache, 5 phases); mock dry-run exercised all branches with 0 paid calls/$0; live transport hard-blocked; planning estimate $0.030–$0.177 (not billed).
- **A7-EVAL-PACKAGE-001**: 920-row screening audit; 48-item blind human sheet + offline UI + hidden key; non-DeepSeek independent judge protocol/rubric; 0 human ratings, 0 judge ratings; A6 and DeepSeek training-use data held.
- **Android handoff**: 926 contract vectors (920 + 6 synthetic), contract-aware handoff; device E2E UNVERIFIED.
- **GPU control models**: blocked (GPU disabled + data hold); 0 CU; existing Stage A7 0.07 CU artifacts preserved.

## Budget (canonical ledgers unchanged; proposal in LEDGER_UPDATE_PROPOSAL.json)
- GPU cumulative 30.32 / 80 CU (remaining 49.68; reserve ≥30; balance 240.75 CU); A7.2 added 0.00 CU.
- Research tokens 7,386,612 / 1,000,000,000; A7.2 added 0; A7 existing 1,653,888 already counted.
- Paid API 0 calls/$0; additional CU purchase false; main merge false.

## Unverified / gated
- Direct DeepSeek API TTFT/full/usage/cache/cost and 2–3s target: **UNVERIFIED / BLOCKED** (0 calls/$0; separate approval required).
- Human blind evaluation: **NOT RUN** (0 ratings). Independent non-DeepSeek judge: **NOT RUN** (0 ratings).
- Android device/emulator E2E, PSD/T3ExpressionBridge regression: **UNVERIFIED**.
- OpenCode Go/DeepSeek training use: **HELD** pending terms; A6 commentary data: **HELD** pending rights.
- T3/OpenCode wall time is not direct API latency; mock dry-run is not live evidence.

## Main artifacts
`CONTRACT_REPORT.md`, `DIRECT_API_PREREG.md`, `EVALUATION_PACKAGE_REPORT.md`, `ANDROID_HANDOFF.md`, `GPU_CONTROL_MODEL_PLAN.md`, `RESEARCH_STATE.json`, `LEDGER_UPDATE_PROPOSAL.json`, `data_freeze_manifest.json`, `results/`, `evaluation/`, `android/`, `scripts/`, `state/`.
"""
    write_text(STAGE_A7_2 / "CURRENT_EXPERIMENT.md", current)

    progress = f"""# PROGRESS — Stage A7.2 ({now})

- [x] Read frozen Stage A7 state/reports and preserved prior artifacts (read-only).
- [x] A7-CONTRACT-001: split attempt_outcome + explicit intended_silence + all-attempt/strict-conditional recomputation on 920 rows; synthetic regression tests.
- [x] A7-DIRECT-API-PREREG-001: frozen protocol, cost model, approval gate, mock adapter covering every branch; 0 network/0 paid calls.
- [x] A7-EVAL-PACKAGE-001: 920 screening audit, 48-item blind sheet, offline UI, hidden key, non-DeepSeek judge protocol; 0 ratings.
- [x] Android contract handoff vectors (926) referencing unchanged stage_a7 Java candidate.
- [x] GPU control-model plan/status: blocked (GPU disabled + data hold), 0 CU.
- [x] Stage-local state snapshots + ledger update proposal (canonical parent ledgers untouched).
- [ ] Direct DeepSeek API live measurement (gated: separate approval; 0 calls/$0).
- [ ] Human blind ratings (0), independent non-DeepSeek judge (0), Android device E2E (UNVERIFIED), GPU control-model improvement (blocked).
"""
    write_text(STAGE_A7_2 / "PROGRESS.md", progress)

    # Stage-local state snapshots derived from canonical parent ledgers (read-only).
    state_dir = STAGE_A7_2 / "state"
    goal = load_json(PARENT / "GOAL_REGISTRY.json")
    goal["updated"] = now
    for g in goal.get("goals", []):
        if g.get("id") == "G19":
            g["status"] = "RESEARCHING"
            g["achieved"] = False
            g["current_measurement"] = proposal["proposed_updates"]["GOAL_REGISTRY.json"]["current_measurement"]
            for ev in proposal["proposed_updates"]["GOAL_REGISTRY.json"]["evidence_files_add"]:
                if ev not in g.setdefault("evidence_files", []):
                    g["evidence_files"].append(ev)
            g.setdefault("unresolved_problems", []).append(
                "Stage A7.2 (2026-12-23): metric contract repaired and direct-API protocol/mock harness + evaluation package frozen; "
                "G19 remains RESEARCHING because direct API (0 calls/$0), human ratings (0), independent judge (0), Android device E2E, "
                "and 2-3s product-speed verification are still absent/gated."
            )
            g["next_experiment"] = (
                "Separate paid-API approval -> live direct API measurement on frozen 324-request protocol; "
                "collect human blind ratings (48-item sheet/UI) and non-DeepSeek independent judge ratings; "
                "Android device E2E; GPU control-model work only after GPU enable + data-rights confirmation."
            )
    write_json(state_dir / "GOAL_REGISTRY.json", goal)

    exp = load_json(PARENT / "EXPERIMENT_LEDGER.json")
    exp["updated"] = now
    existing_ids = {e.get("id") for e in exp.get("experiments", [])}
    for e in proposal["proposed_updates"]["EXPERIMENT_LEDGER.json"]["add_experiments"]:
        if e["id"] not in existing_ids:
            exp.setdefault("experiments", []).append(e)
    write_json(state_dir / "EXPERIMENT_LEDGER.json", exp)

    gpu = load_json(PARENT / "GPU_RESOURCE_LEDGER.json")
    gpu["updated"] = now
    gpu["usage"]["stage_a7_2_gpu_cu"] = 0.0
    gpu["usage"]["stage_a7_2_gpu_note"] = "CPU-only cycle: GPU disabled, no Colab session, 0 new CU; existing stage_a7_gpu_cu 0.07 preserved."
    gpu.setdefault("stage_a7_2_gpu", {
        "session": "", "gpu": "none (GPU disabled)", "cu_used": 0.0,
        "status": "not_run_cpu_only_cycle", "note": "No active sessions; no paid API.",
    })
    gpu["paid_api"] = {"calls": 0, "usd_spent": 0}
    write_json(state_dir / "GPU_RESOURCE_LEDGER.json", gpu)

    tok = load_json(PARENT / "TOKEN_USAGE_LEDGER.json")
    tok["updated"] = now
    tok["updated_jst"] = now
    tok["usage"]["stage_a7_2_measured_tokens"] = 0
    tok["usage"]["stage_a7_2_note"] = (
        "CPU-only cycle: no new generations/tokens; stage_a7 1,653,888 tokens already counted and not double-counted; paid API 0/$0."
    )
    tok["paid_api"] = {"calls": 0, "usd_spent": 0}
    tok["stage_a7_2"] = {
        "measured_tokens": 0, "new_generations": 0, "gpu_cu": 0.0,
        "experiments": ["A7-CONTRACT-001", "A7-DIRECT-API-PREREG-001", "A7-EVAL-PACKAGE-001"],
        "note": "Existing frozen 920-row data re-evaluated on CPU only; no token spend.",
    }
    write_json(state_dir / "TOKEN_USAGE_LEDGER.json", tok)

    write_text(state_dir / "CURRENT_EXPERIMENT.md", current)
    write_json(state_dir / "RESEARCH_STATE.json", state)
    write_text(state_dir / "README.md", (
        "# stage_a7_2/state — stage-local ledger snapshots\n\n"
        "These files are consistent measured snapshots derived from the canonical parent ledgers plus A7.2 results.\n"
        "Canonical parent ledgers (`research/multi-character-dialogue/*.json`) were **not modified**; workflow owns canonical updates.\n"
    ))

    freeze = build_freeze_manifest(now)
    write_json(STAGE_A7_2 / "data_freeze_manifest.json", freeze)
    print(json.dumps({
        "reports_written": True,
        "inputs_frozen": len(freeze["inputs"]),
        "outputs_hashed": len(freeze["outputs"]),
        "state_snapshots": ["GOAL_REGISTRY.json", "EXPERIMENT_LEDGER.json", "GPU_RESOURCE_LEDGER.json", "TOKEN_USAGE_LEDGER.json", "RESEARCH_STATE.json", "CURRENT_EXPERIMENT.md"],
        "canonical_ledgers_modified": False,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
