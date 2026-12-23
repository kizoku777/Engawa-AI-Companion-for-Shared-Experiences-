# G19 CPU-ONLY RETRY — Stage A7.2 Android candidate differential audit

- Date: 2026-12-23 JST
- Goal: **G19** (Stage A7 DeepSeek-first real-time companion conversation research)
- Model / harness: **`opencode-go/deepseek-v4.1-flash`** (display: DeepSeek V4.1 Flash 1214; this turn; audit code is deterministic and calls no model)
- Mode: **bounded CPU-only post-hoc differential audit / replay**. New model generations: **0**. GPU: **0 CU / no GPU session**. Paid API: **0 calls / $0**. Network calls: **0**.
- Runtime: **host-JVM OpenJDK 17.0.20.1 (NOT Android device/emulator)**.
- Input scope: committed Stage A7.2 Android candidate Java sources (`android/src/dev/muse/research/dialogue/*.java`), Python reference scripts (`a72_core.py`, `prompts_a72.py`, `a72_user_arbiter.py`, `a7_prompts_snapshot.py`), committed vector/result files (`data/android_a72_parser_vectors.tsv`, `data/android_a72_user_cases.tsv`, `results/android_a72_runtime_parity.json`), committed Stage A7/A7.2 raw outputs and scenarios (read-only), and claim files (`ANDROID_INTEGRATION_HANDOFF.md`, `FINAL_REPORT.md`).
- Status: **G19 remains RESEARCHING / not achieved (`achievedClaim=false`).** This retry verifies and stress-tests parity of an Android research candidate; it does not supply Android-device, human, independent-judge, direct-API, or product-speed validation.
- Canonical ledgers (`GOAL_REGISTRY.json`, `RESEARCH_STATE.json`, `EXPERIMENT_LEDGER.json`, token/GPU ledgers) were **not** modified; workflow owns ledger reconciliation. All original artifacts/source were read-only.

## 1. Primary failure reason and alternative method

- **Primary failure reason:** The primary research agent failed because **its turn was stopped because it was not done after 15 minutes (15m)**, before producing a completed result. A broad new generation/analysis pass cannot reliably finish in one bounded retry turn.
- **Alternative method (this retry):** Do not launch another broad generation batch and do not use GPU or paid API. Run a deterministic, bounded **CPU-only host-JVM differential audit/replay** of the already committed Stage A7.2 Android candidate:
  1. pin SHA-256 hashes of read-only inputs;
  2. compile the committed pure-Java candidate and a temporary differential harness with host `javac`/`java` into a temporary directory (no repo build residue);
  3. rerun the existing 145-vector/45-user-case runtime test and compare its structural output with the stored parity artifact;
  4. independently compare Java vs committed Python strict parser on the 145 vectors, **all 1,081 committed A7/A7.2 raw rows cross-applied to all 6 output formats (6,486 cases)**, 101 synthetic edge cases, and 336 deterministic mutations;
  5. audit incremental streaming parser chunking/fail-closed behavior on committed format rows and synthetic probes;
  6. compare Java `A72UserArbiter` decision fields with Python `UserTurnArbiter` on the 45 committed cases, all 47 unique committed scenario user utterances, and 1,341 synthetic phrases;
  7. record parser/arbiter defects, test-coverage gaps, and G19 non-achievement without modifying sources or primary artifacts.
- **Deferred work (not attempted here):** new bounded DeepSeek generation shards, human blind evaluation by ≥2 raters, independent Antigravity Neon judge, separately approved direct DeepSeek API TTFT/usage/cache/cost measurement, Android real-device E2E/PSD regression, and 2-3 s product-speed verification.

Failure reason and alternative method are also stored in `results/g19_cpu_retry_android_differential_audit.json` under `retry_context`.

## 2. Verified baseline reproduction

- Input manifest: 32 read-only files hashed in the audit JSON (`input_manifest_sha256` `4f729898cc4c17e64ecb9cfffa8603ef9cc86d1435eb5576125b77304954c812`).
- Existing `A72CandidateRuntimeTest` reproduced every structural field of `results/android_a72_runtime_parity.json` (`all_compared_keys_equal=true`): 145 vectors, 97 strict vectors, 145/145 parser agreement, 45 user cases, 45/45 classify agreement, 45/45 decision agreement, incremental/scheduler flags all true. Timing columns are excluded as machine/load dependent.
- Fresh differential parser baseline: **145/145** committed vectors agree; raw outputs cross-applied to all 6 formats: **6,486/6,486 agree** (1,081 rows = 920 A7 latest-wins + 161 A7.2). Raw rows currently contain none of the adversarial features that trigger the defects below (0 astral code points, 0 BOM, 0 lone CR, 0 U+2028/U+2029, 0 NBSP; 1 row has U+3000).
- Fresh user-arbiter baseline: the committed 45-case vector file reproduces 45/45 expected types and 45/45 Python/Java classifications, **but the vector file omits `allowBanterBeforeAnswer` (and `deadlineMs`/`firstLineDirectAnswer` as independent columns), so it missed a real decision mismatch (R7-U1).**

## 3. Audit findings

### 3.1 R7-U1 (high): Java `A72UserArbiter` misrecognition decision differs from Python

- Differential result: **263/1,433 mismatches** (committed 3/45, scenario 1/47, synthetic 259/1,341), **all** on field `allow_banter` and **all** for `misrecognition -> misrecognition`.
- Python `UserTurnArbiter.decide` builds the P5 `clarify` decision with `allow_character_banter_before_answer=False`; Java `A72UserArbiter.decide` constructs `Decision(ut,"P5","clarify",false,false,1,false,false,true,true,500)` where the 9th boolean is `allowBanterBeforeAnswer=true`.
- The existing TSV parity test still reports `user_decision_agree=45/45` because it never compares `allowBanterBeforeAnswer`; `A72CandidateRuntimeTest` also does not receive an independent expected value for `firstLineDirectAnswer` (it derives `expFDDummy` from the action). This is a genuine Java-vs-Python behavior mismatch, not merely a test omission.

### 3.2 R7-I5 / R7-I6 (high): incremental parser drops unterminated final lines and never finalizes natural `END`

- Across the 34 committed strict-success format rows (3 chunkings each = 102 cases), incremental emitted lines equal to batch strict lines in only **18/102 cases**; **51/102** strict cases emitted exactly the batch lines minus the final utterance.
- Only `stream_end` rows matched (their utterance lines precede a separate newline-terminated `END` line); `pipe`/`quote`/`ndjson` final lines without a trailing newline remain in `buf` and are never emitted. Example: feeding `A|hello` or `A|hello\nB|world` (no trailing newline) loses the last utterance. The class has **no `finish()`/`flush()`/`close()` API** to resolve buffered tail text.
- For `stream_end`, `done=true` occurred in **0/102** strict chunk cases: the natural committed output ends with `END` and no trailing newline, and `A72IncrementalParser` only recognizes `END` when a newline (`\n`) is received. Even when all utterances were emitted, `done` stays false.

### 3.3 R7-I1 to R7-I4 (medium) and R7-I7 (high): incremental parser is not fail-closed or chunk-safe

- Missing `END`: `A|hello\nB|world\n` emits both lines with `error=null` and `done=false`; batch rejects with `missing_END_marker`.
- Partial `END`: `A|hello\nEN` emits `A|hello`, leaves `error=null`, `done=false`; trailing partial marker stays in internal buffer.
- Fifth line: `A|1\nB|2\nA|3\nB|4\nA|5\n` emits the first 4 lines before setting `error=too_many_lines`; there is no fatal latch or retraction/close status.
- Invalid middle line: `A|1\nC|bad\nB|2\n` emits `A|1` and `B|2` while setting `error=invalid_speaker:C`; later lines are still emitted although batch rejects the entire output.
- Aggregate on committed format rows: **6/42** batch-rejected chunk cases emitted at least one line, **24/42** had `error=null`; on synthetic incremental probes **21/21** batch-rejected chunk cases emitted lines and **9/21** had `error=null`.
- **R7-I7 (high) post-END chunk dependence:** 59/60 chunk groups are identical across char/size-3/whole feeds, but `stream_extra_after_END` (`A|hello\nEND\nB|world\n`) differs: char and size-3 chunks emit **2 lines** (`A|hello`, `B|world`) after `done=true`, while a whole-string feed emits only **1 line** (`A|hello`) and leaves the trailing buffer ignored. `feed()` does not short-circuit when `done=true`; behavior after END depends on where chunk boundaries fall.

### 3.4 R7-P2 to R7-P5: parser edge-case divergences (synthetic/mutated only)

- Overall parser differential: **7,005/7,068 agree (99.11%)**; **60 strict mismatches + 3 both-strict line mismatches** = 63 disagreements. All are in synthetic (29) or BOM-mutated (34) cases; committed vectors (145/145) and real raw cross-format cases (6,486/6,486) agree.
- **R7-P3 (medium) BOM/U+FEFF:** 46 BOM mismatches (12 synthetic + 34 mutated strict raw rows). Java `A7DialogueParser.pyStrip` explicitly strips `U+FEFF`, while Python `str.strip()`/`json.loads` keeps it (BOM-led valid JSON accepted by Java, rejected by Python; BOM-only text accepted by Python, rejected by Java).
- **R7-P4 (high) astral text length:** 6 emoji-60 mismatches (all formats). Python `len(text)` counts Unicode code points (60 → accepted); Java `String.length()` counts UTF-16 code units (120 → `line_0_text_too_long:120`). ASCII/Japanese 60-char controls agree.
- **R7-P5 (medium) Unicode whitespace/line splitting:** 11 mismatches across lone `\r`, U+2028, U+3000/NBSP blank or inner lines, and trailing spaces after quote/END. Java uses `String.trim()`, `split("\\r?\\n")`, and `endsWith("」")`; Python uses Unicode `strip()`, `splitlines()`, and regex patterns that allow trailing whitespace (`A「...」 ` accepted by Python, rejected by Java; lone CR splits lines in Python, not Java).
- **R7-P6 (medium) test coverage:** the committed 145-vector/45-case harness only covers committed outputs and derives some expectations from implementation actions; it does not test cross-format fallback, BOM, astral length, Unicode whitespace/line separators, quote trailing spaces, or independent `firstLineDirectAnswer`/`allowBanter`/`deadline` fields. The 145/145 parity claim is true for its narrow input set and should not be generalized without the fixes/tests below.

### 3.5 R7-S1 (medium) API/integration coverage gap

- Java `A72UserArbiter` implements `classify`, `priorityOf`, `decide`, and `orderPriorities`; Python `UserTurnArbiter` additionally has `user_priority_events`, `pick_first_speaker`, `should_answer`, and `validate_model_lines`. Those integration behaviors are not mirrored or tested by the Android candidate/45-case package. No Android runtime/ART, microphone/ASR, PSD, or device-latency test exists in this audit.

## 4. Recommended fixes before Android handoff (not implemented in this audit)

1. Change the Java misrecognition `Decision` `allowBanterBeforeAnswer` flag to `false` to match Python, and extend the TSV/test to carry and independently assert all decision fields (`allowBanterBeforeAnswer`, `deadlineMs`, `firstLineDirectAnswer`) rather than deriving expectations from the action.
2. Align parser edge semantics with the Python reference (or explicitly revise both references plus docs): handle BOM consistently, count text length in Unicode code points (or document UTF-16 cap), use Unicode-aware whitespace/line splitting matching Python, and allow/document trailing whitespace on quote/END lines.
3. Add a finalization/flush API and a fatal error latch to `A72IncrementalParser`: require either final `done=true` or a non-null error at stream end, emit an error when `END` is missing/partial, stop/flag output after `done=true` or a fatal malformed line rather than continuing to emit later chunks/lines, and make post-END buffered text behavior independent of chunk boundaries. If early streaming display is intentional, define whether already-displayed lines are retained/retracted and make the caller contract explicit.
4. Add the synthetic/mutation corpus above to Android host-JVM tests (and later Android instrumentation/device tests), and port/test the missing Python arbiter integration methods if they are part of the handoff. Recheck all original reports' wording (`145/145` = narrow vector set only).
5. Do not treat this audit as G19 achievement or Android product validation. Keep G19 RESEARCHING until human blind ratings, independent judge, separately approved direct API measurements, Android real-device E2E, and 2-3 s product speed are actually measured.

## 5. G19 decision, limitations, and budget

- **G19 stays RESEARCHING; `achievedClaim=false`.** This is a deterministic host-JVM parity/audit result, not dialogue quality, naturalness, speed, or device evidence.
- Human blind evaluation = **0 raters** (UNVERIFIED); independent Antigravity Neon judge not run; direct DeepSeek API TTFT/full/usage/cache/cost = **0 calls/$0** (UNVERIFIED, separate approval); Android real-device E2E absent; 2-3 s product target unverified.
- New model generations: **0**; new research tokens: **0**; GPU this retry: **0 CU**; paid API: **$0**. Read-only budget context reported in Stage A7.2 state: GPU cumulative 30.4/80 CU (balance/remaining reported), paid API 0/$0; canonical ledgers untouched.
- Model state: `opencode-go/deepseek-v4.1-flash` (DeepSeek V4.1 Flash 1214); the audit code itself calls no model, network, GPU, or paid API.

## 6. Reproduction and evidence

From repo root:

```powershell
python -X utf8 -B research/multi-character-dialogue/stage_a7_2/scripts/audit_a72_android_g19_retry.py
python -X utf8 -B -m unittest discover -s research/multi-character-dialogue/stage_a7_2/tests -p "test_g19_android_differential.py" -v
```

- Script: `research/multi-character-dialogue/stage_a7_2/scripts/audit_a72_android_g19_retry.py` (stdlib only; deterministic; compiles committed Java + generated temp harness with host `javac`/`java`; no network/model/GPU/paid-API calls)
- Result JSON: `research/multi-character-dialogue/stage_a7_2/results/g19_cpu_retry_android_differential_audit.json` (deterministic SHA-256 `3173f23ff39d4484e7f424e4f38e02e5ca3871c1167c1a0b3aab6f2bc40aa490`; includes input manifest, all summaries, mismatch examples, findings, retry_context)
- Tests: `research/multi-character-dialogue/stage_a7_2/tests/test_g19_android_differential.py` (see test result below)
- Files added by this retry: this report, audit script, audit JSON, and test file (4 files under `stage_a7_2/`). No original source/artifact/ledger was modified.
