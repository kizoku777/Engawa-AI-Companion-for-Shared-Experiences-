# EVALUATION_PACKAGE_REPORT — Stage A7.2 blind human + independent judge preparation (A7-EVAL-PACKAGE-001)

- Status: **FROZEN PREPARATION ONLY / 0 human ratings / 0 independent-judge ratings**.
- Human blind evaluation and independent judge evaluation are **UNVERIFIED / NOT RUN**. No human or independent evidence is claimed.
- A6 commentary data: **HELD** pending rights/contract confirmation. OpenCode Go/DeepSeek outputs: **HELD** for training use pending terms confirmation.

## 1. Corrected 920-row screening audit

- Rows: **920** (latest-wins; duplicates ignored 41).
- Outcome counts: {'strict_success': 644, 'empty_output': 151, 'parse_failure': 38, 'contamination/meta_leak': 82, 'timeout': 5}.
- Eligible for human quality rating (strict success, ≥1 line, not intended silence): **644**; screened out: **276**.
- Screening flags per row: attempt outcome, strict success, explicit intended silence, contamination/meta-leak diagnostic, screen grounded, user present/reply, duo both speakers, repeat flag, sentence end, memory used, rule score, eligible flag.
- Zero-line non-strict failures are flagged as failures, never silence; raw-text leak/meta labels are marked non-human-adjudicated.

## 2. Blind human evaluation sheet and UI

- `evaluation/HUMAN_BLIND_SHEET.csv`: **48 items** (4 per method A–L; 2 single + 2 duo per method where available; unique scenes; seed 20261223).
- Method/model names and scenario ids are hidden from the sheet; scores are blank. Hidden key is in `evaluation/HUMAN_BLIND_KEY.json` (do not show to raters).
- `evaluation/human_blind_ui.html`: offline single-file HUMAN_BLIND_EVALUATION UI; loads items only, hides key, scores 6 dimensions /100, saves local draft, exports CSV. No network resources, no key embedded.
- `evaluation/future_direct_api_sheet_template.csv`: blank rubric template for future approved direct-API outputs.

## 3. Independent judge protocol

- `evaluation/INDEPENDENT_JUDGE_PROTOCOL.md` and `evaluation/judge_rubric.json` are frozen.
- Judge **must not be DeepSeek family** (`deepseek`, `opencode-go/deepseek` excluded); candidates: Antigravity Neon (availability gated), non-DeepSeek local offline judge (e.g. Qwen2.5-7B/14B as offline control only), or other non-DeepSeek family after separate approval.
- Same 100-point rubric and explicit screening flags; all-attempt and strict-conditional denominators reported side by side; bootstrap 95% CI and human–judge agreement (Spearman/Krippendorff) planned.
- No claim until actual ratings exist. Current counts: human **0**, independent judge **0**.

## 4. Reproduction

```powershell
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/build_eval_package_a7_2.py
python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/scripts -p "test_eval_package_a7_2.py" -v
```
