# ANDROID_HANDOFF — Stage A7.2 contract-aware handoff

- Status: **research candidate handoff only**. No Android device/emulator E2E, no product wiring, no main merge, no PSD changes, no Irodori TTS.
- The existing pure-Java candidate in `stage_a7/android/src/dev/muse/research/dialogue/` (`A7DialogueParser`, `A7DisplayScheduler`, `A7CandidateRuntimeTest`) is **unchanged** and remains the implementation reference. Stage A7 host-JVM parity was 920/920 (strict 644/644); host-JVM timing is NOT device timing.

## A7.2 contract additions for the Android candidate

1. **Attempt outcome enum** on parser/transport result: `strict_success`, `parse_failure`, `timeout`, `empty_output`, `contamination/meta_leak`, `hit_cap`, `other` (plus explicit `intended_silence` flag and deterministic raw-text screening diagnostic).
2. **Intended silence only when explicit and validated**: `intended_silence=true` AND strict parse AND zero lines. Zero parsed lines without explicit declaration must be rejected as failure (`empty_output`/`parse_failure`), never displayed as silence.
3. **Hit-cap/truncation detection**: surface provider `finish_reason=length`/`max_tokens` or explicit truncation as `hit_cap`; never attempt repair/display of partial JSON.
4. **Contamination/meta-leak screening**: system-prompt/tool-DSML/dev-prose output is rejected before display. The 82-row Stage A7 raw-text diagnostic is deterministic/non-human-adjudicated; on-device screening should fail closed.
5. **Display scheduler unchanged**: gap = `clamp(150, 600, 120 + 12*chars)` ms; prefetched turn cancels on user interrupt or `semanticDelta > 0.5`; only confirmed displayed lines trigger expression/gesture updates (IC-001 / T3ExpressionBridge), displayed lines are never retroactively changed.
6. **Direct API timing fields to measure on device after approval**: request-start → TTFT → first meaningful complete utterance → all complete utterances → parse → display; interrupt ack <= 100 ms; normal utterance gap 150–600 ms; timeouts/truncation/filler/forced closure count as failures. Direct paid API remains **0 calls/$0** until separate approval.

## Frozen vectors

- `android/android_contract_vectors.jsonl`: 920 Stage A7 latest-wins vectors + 6 synthetic contract edge cases = **926** vectors. Each has `attempt_outcome`, `intended_silence`, `strict_success`, `expected_action`, `display_gaps_ms`, `display_gap_bounds_ok`.
- `android/android_contract_summary.json`: counts and status.

## Next steps for Android owner (gated)

1. Import the unchanged candidate as a research module and run host-JVM tests on the 926 contract vectors (expected action mapping above).
2. Add instrumented tests on a real device (e.g. Motorola edge 40) for interrupt <=100 ms, 150–600 ms gaps, 60 fps/PSD 18-expression regression, memory/thermal/battery.
3. Keep direct-API path disabled until separate paid-API approval; demo evidence must label fixed script / pre-generated replay / T3 / direct API / emulator / device separately.
4. Do not merge to main, enable by default, publish APK, modify PSD assets, or use Irodori TTS.
