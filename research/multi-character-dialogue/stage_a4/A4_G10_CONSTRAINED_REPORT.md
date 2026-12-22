# A4-G10-CONSTRAINED-001 / A4-G10-FAILCLOSED-002: G10 constrained JSON decoding report

- Date: 2026-12-22 JST
- Goal: G10 (multi-event dialogue JSON via one call; parent G1 natural Japanese conversation)
- Branch: `t3/g10-constrained-json-decoding`
- Hardware / budget: **CPU only, 0 GPU CU, $0 paid API, GPU session none**, cached `Qwen/Qwen2.5-0.5B-Instruct` float32, local `local_files_only=True`.
- Evidence label: **REAL local CPU mechanism test of a small 0.5B instruct model. Structural schema/parser result only; NOT Japanese naturalness, NOT representative Qwen3-8B/L4 or device validation. G10 is NOT achieved because the pre-registered multi-event completion gate failed.**

## 1. Pre-registration and disclosed amendment

- Initial pre-registration: `results/a4_g10_constrained_prereg_initial.json` (`2026-12-22T19:43:03+09:00`).
- A 3-call development pilot on `g10_h001` (raw retained in `results/a4_g10_dev_pilot_raw.jsonl`) showed:
  - the constrained arm completed 2 exact-schema events but started a 3rd event and hit `max_new_tokens=120` mid-3rd event (truncation),
  - the baseline emitted a markdown code fence and omitted required fields, hitting 120 tokens,
  - 4 CPU threads gave ~4.9 output tokens/s, projecting over the ~45 min timebox for 144 calls.
- Amended pre-registration before the primary run: `results/a4_g10_constrained_prereg.json` (`2026-12-22T19:54:25+09:00`), preserving the initial file and recording all changes:
  - `max_new_tokens` 120 -> 104; CPU threads 4 -> 8;
  - prompt text-length guidance 20–45 -> 5–25 chars (identical prompt across arms; schema maxLength remains 160);
  - constrained decoder adds token-budget feasibility masking so any allowed token leaves enough remaining tokens to close a valid array; the unconstrained baseline has no such mask.
- Two additional pre-primary smoke calls on the registered configuration (`results/a4_g10_dev2_raw.jsonl`) are not part of primary metrics. The primary run executed 24 contexts x 3 seeds x 2 arms = 144 paired calls.
- Observed primary wall-clock `run_elapsed_s = 2895.23 s` (~48.25 min), slightly over the ~45 min timebox because actual CPU throughput was ~5 output tokens/s (honest note).

## 2. Decoder feasibility check (passed before model run)

`results/a4_g10_decoder_feasibility.json` (`all_checks_passed = true`):

- No compatible constrained-decoding library was installed (`outlines`, `lmformatenforcer`, `xgrammar`, `llguidance`, `jsonschema` all absent). Implemented a small schema FSM (`scripts/a4_g10_schema.py`) over the tokenizer vocabulary via a transformers `LogitsProcessor`; no network/GPU/dependency added.
- FSM accepts valid 1/2/3-event exact-schema arrays and rejects bad speaker/kind/emotion, timing <100 or >3000, bad reply_to, empty text, extra/missing fields, 4 events, empty array, truncation, code fences, and wrong object wrapper.
- Tokenizer mask from start allows only `[` / `[{`; invalid token `A` is masked to -inf; a synthetic path completes a valid 2-event array; EOS is allowed only in the done state.
- Budget-forced completion check: arbitrary allowed-token choices with `max_new_tokens=104` completed strict-valid arrays in 96, 82 and 80 tokens.
- Strict incremental parser emits only complete exact-schema objects, never partial/malformed objects; truncation/cancel/over-cap are counted as failures; chunked emissions match re-parsing.

## 3. Primary paired results (24 fresh contexts x 3 seeds, 72 calls/arm)

Contexts: newly authored `g10_h001`..`g10_h024` (no A3/A4 context IDs; 12 with viewer question, 12 screen-only). Same prompt, seeds `[11, 29, 47]`, `max_new_tokens=104`, sampling `temperature=0.7, top_p=0.8, top_k=20, repetition_penalty=1.0`, `eos_token_ids=[151645, 151643]`.

| Metric | Baseline compact-schema prompt | Constrained schema FSM |
|---|---:|---:|
| Calls | 72 | 72 |
| Strict schema pass rate (call-level) | **0.0%** (0/72) | **100.0%** (72/72) |
| Zero-event rate | **100.0%** (72/72) | **0.0%** (0/72) |
| Malformed/truncation rate (non-cancel) | **100.0%** (72/72) | **0.0%** (0/72) |
| Calls with >=2 complete valid events | 0.0% | **40.28%** (29/72) |
| Calls with 3 complete valid events + closed array | 0.0% | **1.39%** (1/72) |
| Complete event count histogram | `{0: 72}` | `{1: 43, 2: 28, 3: 1}` |
| Per-event validity | n/a (0 events) | **100.0%** (102/102) |
| Mean latency ms | 19951.73 | 20242.81 |
| Median latency ms | 20026.44 | 19827.68 |
| p95 latency ms | 23318.96 | 26060.58 |
| Mean output tokens | 103.5 | 100.4 |
| Tokens/s | 5.188 | 4.96 |
| Hit max_new_tokens count | 66/72 | 57/72 |
| Ended with EOS count | 6/72 | 15/72 |
| Grammar mask overhead | n/a | total 11.75 s; mean 163.14 ms/call; 1.625 ms/generated token |
| Example mimicry rate | n/a (0 events) | **1.96%** (2/102 events; both copied recent history line "この橋を渡ればすぐだよ。" on `g10_h003`) |

Pairing integrity: `pairing_ok = true`; prompt hashes and prompt token counts identical within all 72 pairs. Baseline failure category: all 72 were malformed/truncated under strict parsing (mostly code fences or non-JSON/plain text; some code-fenced JSON with omitted required fields). Constrained per-seed event-count split: seed 11 `{1:15, 2:8, 3:1}`, seed 29 `{2:13, 1:11}`, seed 47 `{1:17, 2:7}`.

## 4. Pre-registered gate outcome (honest negative result)

| Gate | Threshold | Result | Evidence |
|---|---|---|---|
| G10_A strict schema validity | constrained == 1.00 | **PASS** | 72/72 strict pass, 102/102 events exact schema |
| G10_B multi-event completion | constrained >= 0.90 | **FAIL** | 28/72 = **38.9%** calls with 2 events, 1/72 = 1.4% with 3; total >=2 = **40.28%**; 43/72 calls closed after 1 event |
| G10_C non-cancel malformed/truncation | constrained <= 0.02 | **PASS** | 0/72 constrained; baseline 72/72 measured on same contexts |

`all_primary_gates_passed = false`; **`achievedClaim = false`.** Constraint-forced schema validity and zero malformed output passed, but multi-event completion did not. Per the pre-registered stop rule, this is recorded as a **negative result** for G10; no prompt-variant escalation or additional 0.5B latency runs were done, and no reusable constrained-decoding recipe was handed to a G3/G9 follow-up.

Key interpretation: constrained decoding fixes the structural/schema bottleneck deterministically (100% strict vs 0% baseline; 0% malformed vs 100% baseline), but on this 0.5B CPU model/token budget the model mostly closes after one event (43/72) or gets budget-closed after one event, so reliable multi-event output (`>=90%` calls with >=2 events) is not established. Japanese quality/dialogue usefulness is also not established (e.g., 2/102 emitted events copied recent context lines; outputs are often repetitive/unnatural). Gate C's constrained pass is partly by construction of the token-budget-aware mask.

## 5. A4-G10-FAILCLOSED-002 (passed)

`results/a4_g10_failclosed_results.json` (`all_failclosed_checks_passed = true`, failures `[]`):

- Parsed **all 156 raw outputs** (12 from A4-G3-CPU-REAL-001 with legacy `{"events":[...]}` wrapper + 144 from A4-G10-CONSTRAINED-001 top-level arrays) at chunk sizes 1/3/7/whole; `malformed_emitted_events_total = 0`; complete-event counts and emitted objects matched independent re-parsing for every raw output; truncated/malformed/over-cap streams were counted as failures.
- Injected checks passed: 204 proper char-prefix truncations of a valid 2-event array; token-boundary truncations of a valid 3-event array; cancel streams at 6 positions; 22 malformed/wrong-container/schema-invalid/trailing-garbage/code-fence/over-cap cases; valid 1/2/3-event controls and exact events-object control; parser defaults and fragment recovery disabled.
- Constrained decoder mask replay over all 144 G10 raw rows: zero disallowed tokens; all 72 constrained raw outputs pass strict schema and are accepted by the FSM char replay.
- Hardened `IncrementalJsonEventParser` in `scripts/a4_g3_cpu_real.py` (imported from `a4_g10_schema.py`) to exact schema with cancel/truncation failure accounting; `malformed_emitted_events` in the G3 harness summary is now computed dynamically rather than hardcoded. G3-specific p95 and user_reply-priority changes were deliberately NOT made (out of scope for G10).

## 6. Tests and artifacts

- Full stage_a4 suite: **44/44 tests pass** (`python -m unittest discover -s research/multi-character-dialogue/stage_a4/scripts -p "test_a4*.py"`), including new G10 schema/FSM/mask/parser/failclosed tests and updated exact-schema G3 parser tests.
- Primary raw: `results/a4_g10_constrained_raw.jsonl` (144 rows); primary results: `results/a4_g10_constrained_results.json`; schema: `results/a4_g10_exact_schema.json`; feasibility: `results/a4_g10_decoder_feasibility.json`; failclosed: `results/a4_g10_failclosed_results.json`.
- Scripts: `scripts/a4_g10_schema.py`, `scripts/a4_g10_constrained.py`, `scripts/a4_g10_failclosed.py`, `scripts/g10_contexts.py`, `scripts/test_a4_g10_constrained.py`, hardened `scripts/a4_g3_cpu_real.py` and `scripts/test_a4_g3_cpu_real.py`.
- No canonical ledger or stage_a3 file was modified by this branch.
