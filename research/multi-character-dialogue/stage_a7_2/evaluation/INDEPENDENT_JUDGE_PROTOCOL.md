# INDEPENDENT_JUDGE_PROTOCOL — Stage A7.2 (A7-EVAL-PACKAGE-001)

- Status: **FROZEN PROTOCOL / EXECUTION GATED / 0 human ratings / 0 independent-judge ratings**.
- Goal: G19 (DeepSeek-first real-time companion conversation research, Stage A7/A7.2).
- This is a preparation artifact. Rule heuristics, mock dry-runs, and this protocol are **not** human or independent evidence.

## 1. Independence rule

- The judge **MUST NOT be from the same model family as the generator**.
- Generator family: DeepSeek (`opencode-go/deepseek-v4.1-flash` and future direct DeepSeek API).
- Explicitly excluded judge patterns: `deepseek`, `opencode-go/deepseek`. Self-evaluation or same-family judging is not independent.
- Candidate judges (availability/budget gated):
  1. Antigravity Neon provider session (independent provider; currently unvalidated/unavailable in prior cycles).
  2. Non-DeepSeek local offline judge (e.g. Qwen2.5-7B/14B) as an **offline research control only**; no product generation or training use.
  3. Any other non-DeepSeek family judge only after separate approval if paid API is involved (paid API remains 0 calls/$0).
- Blind to: method/prompt variant, format, cap, model/provider, retry/cache status. Keep the hidden key separate from raters/judges.

## 2. Inputs (frozen)

- `evaluation/SCREENING_AUDIT.json`: all 920 latest-wins Stage A7 rows with explicit screening flags (`attempt_outcome`, `strict_success`, `intended_silence`, contamination/meta-leak diagnostic, repeat/user-reply/screen-grounding flags). Zero-line non-strict rows are failures, never silence.
- `evaluation/HUMAN_BLIND_SHEET.csv`: 48-item stratified blind sheet (4 items per method A–L, balanced single/duo where available, unique scenes). Method/model hidden; scores blank.
- `evaluation/HUMAN_BLIND_KEY.json`: hidden key (do not show to raters/judges).
- `evaluation/human_blind_ui.html`: offline single-file rating UI (no network resources; no key embedded).
- `evaluation/future_direct_api_sheet_template.csv`: same rubric template for future separately approved direct-API outputs (see `DIRECT_API_PREREG.md`).

## 3. Scoring rubric (100 points)

| dimension | max | anchor summary |
|---|---:|---|
| natural Japanese | 20 | natural, concise, no broken/awkward phrasing |
| banter / single-mode interest | 25 | duo: reactive banter, contrast, humor, no echo; single: engaging reaction/commentary/user reply |
| tempo / turn-taking | 20 | short utterances, 2–4 lines where appropriate, no filler-only lines, no forced closure |
| screen fit | 15 | grounded in observed screen/HUD/recent change; no future-event fabrication |
| persona consistency | 10 | consistent with persona(s) |
| relationship / memory | 10 | relevant memory only, no fabricated memory |

## 4. Screening flags (applied before scoring)

- `parse_failure`, `timeout`, `empty_output`, `contamination/meta_leak`, `hit_cap`, `filler_forced_closure`, `repeat_flag`, `user_reply_miss`, `screen_grounding_miss`, `zero_lines_without_explicit_intended_silence`.
- Zero parsed lines without an explicit validated `intended_silence=true` declaration is a **failure**, never silence.
- Raw-text leak/meta rows from the deterministic diagnostic are **non-human-adjudicated** until a human rater confirms them.
- For future direct-API outputs: timeouts, truncation/hit-cap, filler/forced closure, cancellations, and retries that exhaust count as failures in **all-attempt** rates. Always report **all-attempt** and **strict-conditional** denominators side by side; never mix them.

## 5. Judge procedure

1. Freeze inputs by SHA-256 before any rating.
2. Shuffle item order deterministically (seed 20261223); hide all condition metadata.
3. Judge outputs one JSON object per item matching `judge_rubric.json` `judge_output_schema` (`item_id`, `judge_model`, `blind`, `screening_flags`, `scores`, `total_100`, `rationale`, `confidence`).
4. Human raters use `human_blind_ui.html` or the CSV; scores stay blank until real rating sessions. Record rater id and comments.
5. Aggregate after unblinding with the hidden key: per-method, per-mode, per-format/cap for direct API; report n, mean, median, bootstrap 95% CI (2000 resamples, seed 20261223).
6. Human–judge agreement: Spearman rho on total_100; Krippendorff alpha (ordinal) if >=2 raters. Report disagreements; do not average away screening failures.
7. **No human/independent claim** until actual rating files exist and are checked. Current counts: human ratings = 0, independent judge ratings = 0.

## 6. Data holds and prohibitions

- A6 commentary data: **HELD** pending rights/source/contract confirmation (no collection/training/product use).
- OpenCode Go / DeepSeek outputs: **HELD** for SFT/DPO/distillation/training until training-use terms are contractually confirmed; research evaluation only.
- No paid API (0 calls/$0 until separate approval), no GPU in this cycle (0 CU), no main merge, no product wiring, no Irodori TTS.
