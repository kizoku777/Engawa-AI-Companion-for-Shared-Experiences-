# Phase 16 License & Asset Audit

## 1. New assets added by Phase 16 (only two files)

| Asset | Size | Origin | License / data basis | Handling |
| --- | ---: | --- | --- | --- |
| `app/src/main/assets/humor/linear_authored.tsv` | 3,229 B | `research/stage12-japanese-humor/models/linear_authored.tsv` @ `481528d` | Authored synthetic Stage 12 research model generated inside this project from synthetic authored data; research `FINAL_REPORT.md` states no personal data, no sealed eval data, no paid external LLM calls, human evaluation 0. | Bundled in debug product assets; only loaded when debug flag `phase16TinyHumorModel` enabled. |
| `app/src/main/assets/humor/mlp_authored.tsv` | 8,975 B | `research/stage12-japanese-humor/models/mlp_authored.tsv` @ `481528d` | Same as above. | Same; both files <100 KB (~12 KB total); fallback if missing/corrupt. |

Test-only copies of the same two TSVs plus `parity_vectors.tsv` (2,037 B) and `eval_scenarios.jsonl` (671,398 B, Stage 12 frozen synthetic evaluation scenarios) were copied into `app/src/test/resources/humor/`; they are not shipped in the APK.

## 2. Code ported / adapted

- `UnifiedHumorPolicy`, `TinyHumorModel`, `HumorStateStore` semantics derived from `research/stage12-japanese-humor` (`rules.py`, `inside_joke.py`, `nonverbal.py`, `android/TinyHumorModel.java`) and `research/personality-shared-memory-lab` (`HumorGuard`, `DeletionGuard`) — project-owned research artifacts; no external library code copied.
- `AcousticEventStateMachine` and `Stage11AcousticGate` semantics derived from `research/real-world-cognition-lab/stage11` pure-Java reference — project-owned; no Silero ONNX, SenseVoice weights, YAMNet TFLite, Conformer-lite student, TinyTCN, CLAP or other model weights were added or modified by Phase 16.
- `UnifiedPerceptionRouter` role filter/simhash/dedupe is new local code; **no** Social/Web Understanding research model/weights or third-party extractor was imported.
- SQLite schema unchanged (existing `Store.VERSION = 5`; all new records inside existing `narrative` key/value table). No new dependency in `app/build.gradle`.

## 3. Existing third-party / model boundary unchanged

- Existing dependencies remain as in base `650a21b`: ML Kit text-recognition Japanese/Chinese 16.0.1, TensorFlow Lite 2.16.1 optional, sherpa-onnx 1.12.14 AAR (verified SHA-256), Kotlin stdlib 2.0.1; optional user-downloaded YAMNet/SenseVoice/etc. are governed by prior notices/license terms (`engawa/OSS_DEPENDENCIES.md`, `THIRD_PARTY_NOTICES.md`).
- No ESC-50 (CC-BY-NC) derived student or research probe, no remote CLAP/teacher weights, no new ONNX Runtime, no app-operation automation, no Qwen/OmniParser/UI-TARS.
- Stage 11 handoff restrictions respected: pure-Java code only; no commercial-distribution issue introduced.
- Character/animation/veranda assets were not imported or changed by Phase 16; existing 53 animation clips and bundled fan-art asset licenses remain under prior audit files.

## 4. Deterministic model/resource limits

- Added APK assets: **12,204 bytes** (both humor TSVs combined), well below 10 MB budget and <100 KB per model rule.
- No network downloads in build/tests (offline Gradle only); no paid API called; no GPU used.
- Synthetic evaluation/safety data cannot be used as evidence of real-world accuracy or human funniness; see `FAILURE_CASES.json` and `HUMOR_INTEGRATION_REPORT.md`.

## 5. Attribution / distribution note

Phase 16 branch is an internal development integration; release signing keys, real-device validation, human evaluation and owner approval are pending. Distribution of the debug APK is limited to development artifacts; release remains gated by `QUALITY_FREEZE.md` and `SIGNING.md`.
