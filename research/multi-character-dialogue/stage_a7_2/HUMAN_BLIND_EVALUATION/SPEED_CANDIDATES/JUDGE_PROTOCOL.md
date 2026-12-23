# A4-E2-QUAL-03 — Speed-candidate blind quality gate (UNVALIDATED)

Status: **UNVALIDATED / NOT RATED** (`raters=0`, `judge_calls=0`). No fast method is acceptable until quality is rated.

## Why
G18 wire-time optimization changes output format (json_min / ndjson / custom pipe) and output caps.
Faster client parsing/streaming and lower token counts do not establish naturalness, interest, screen grounding,
persona consistency or user-reply quality. This gate routes frozen A7.2 speed-candidate outputs into the existing
human blind evaluation UI and defines an independent non-DeepSeek judge protocol.

## Artifacts
- Existing UI: `HUMAN_BLIND_EVALUATION/index.html` (extended with strict speed-candidate pairs; anonymous ids only).
- 48-item blind sheet: `HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/speed_candidates_sheet_48.csv`
  (all 48 frozen format rows = 8 scenes x 6 formats, shuffled; scoring columns blank).
- Blind key (do not show raters): `HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/blind_key_48.json`.
- Routing manifest: `results/a4_e2/A4_E2_QUAL_03.json`.

## Human rating rubric (0-100, same as existing blind UI)
- naturalness_20, banter_or_single_25, tempo_20, screen_fit_15, persona_10, relationship_memory_10.
- Record rater_id, confidence_1to5, comments. Failed/empty output rows are scored as non-displayable (0) and kept,
  not silently removed.

## Independent non-DeepSeek judge protocol (not executed)
- Judge must be independent of DeepSeek (e.g. Antigravity Neon or another approved non-DeepSeek model); it must not be
  the generator family and must not use the frozen A7.2 rule evaluator as a substitute.
- Input: blind item_id + scene context + dialogue text only (no format/method/token/speed metadata).
- Output: per-item rubric 0-100 + failure flag (timeout/unresponded/filler-only/hit-cap/truncation/meta-leak) +
  short rationale. Randomize item order per judge; run at least 2 independent judges if available.
- Aggregate only after both human sheet and judge outputs are collected; report human-judge agreement and keep
  human and LLM-judge results in separate sections. Do not convert rule scores or mock latency into quality ratings.
- Current availability: human raters 0; independent non-DeepSeek judge unavailable in this cycle; status UNVALIDATED.
