# Phase 18 Evidence Index

Branch: `integration/phase18-canonical-memory` (PR #29; base `main` `11cde2a`, before-repair head `f046236`, P0 repair code commit `233b0cc`).
All data is synthetic; no paid API, GPU, human participant, LLM judge or physical device was used.
Dedicated Android 15 emulator: `Phase15QA` (API 35 x86_64, port 5580, isolated AVD home).
P0 repair evidence (independent audit `87a2fd0` before/after): `p0-repair/` and `../../CORE_PRODUCT_INTEGRATION_REPORT.md`.

| File | Produced by | Contents |
| --- | --- | --- |
| `phase18_natural_search_eval.json` | `Phase18SearchEvaluationDeviceTest` (`-e phase18Eval 1`) | 41 natural Japanese questions over 6,017 synthetic memories: direct, title omission/paraphrase, orthographic variants, old-vs-recent/importance, unknown abstention, kanji-kana limitation, per-case rows, category/summary metrics |
| `phase18_longterm_eval.json` | `Phase18LongTermEvaluationDeviceTest` (`-e phase18Eval 1`) | Virtual 30/90/365/1095-day checkpoints, retention stats, 120 conversation comparisons, context tokens, cost projection, 60h `UnifiedBudgetGuard` simulation (baseline vs +240 context tokens) |
| `phase18_conversation_comparisons.csv` | `Phase18LongTermEvaluationDeviceTest` | 120 per-case comparison rows (checkpoint, category, query, expected id, hit/citation/abstention/hedge, context tokens, latency) |
| `phase18_reflection_humor_eval.json` | `Phase18CognitionEvaluationDeviceTest` (`-e phase18Eval 1`) | 32 reflection evidence/timing/correction/unknown/deleted cases and 46 humor grounded/repeat/rejection/interruption/unknown/deleted cases with per-case rows |
| `memory_search_benchmark_*.json` | `Phase16MemorySearchBenchmarkDeviceTest` (`-e phase16Bench 1 -e phase16BenchScales ...`) | 1k/10k/100k/300k scale benchmark raw JSON from the device (methods A–F, postchecks) |
| `memory_search_benchmark.csv` / `../../MEMORY_SEARCH_BENCHMARK.csv` | derived from benchmark JSON | Flat 24-row benchmark table (6 methods × 4 scales) |
| `retention_results.json` | `Phase16RetentionSimulationTest` (JVM) | 30/90/365/1095-day forgetting policy comparison (CURRENT/LRU/FIXED_TTL/ADAPTIVE/HIERARCHICAL, 5 seeds) |
| `jvm-summary.json`, `jvm-full-gradle.log` | `gradlew testDebugUnitTest` | Full JVM suite counts and log |
| `lint-summary.txt`, `lint-results-debug.xml` | `gradlew lintDebug` | Lint error/warning counts and report |
| `full-android-instrumentation-raw.txt`, `full-android-test-summary.txt`, `full-android-test-results.xml` | Full device instrumentation (`-e notClass UpgradeFrom051Test`) | Full Android 15 emulator regression |
| `phase18-device-tests.txt` | `Phase18SharedMemoryDeviceTest`, `Phase16MemorySchemaDeviceTest`, `Phase16DeletionRestartDeviceTest`, `Phase16UnifiedDeviceTest` | Focused schema/ledger/deletion/shared-memory device tests |
| `benchmark-suite-output.txt`, `benchmark-suite-output-300k.txt` | `Phase16MemorySearchBenchmarkDeviceTest` | Instrumentation output for the benchmark runs |
| `phase18-eval-fast-output.txt`, `phase18-eval-longterm-output.txt` | Opt-in Phase 18 eval runs | Instrumentation outputs (all OK) |
| `emulator-Phase18-info.txt`, `full-android-run.txt` | Full Android script | Emulator properties and full-suite run output |
| `summary.json` | Rollup from the above | Machine-readable summary of verification/evaluation metrics |
| `apk-audit.txt` | `app-debug.apk` | Size / SHA-256 of verified debug APK (copy kept outside repo) |
| `p0-repair/` | PR #29 P0 repair pass (2026-12-21) | Full JVM 150 suites/805 tests; lint/build/APK; Android 15 full suite 114 tests (93 pass/21 existing skips/0 fail); new `Phase18CanonicalRuntimeDeviceTest` (device + cloud/deepseek offline); before/after report in `CORE_PRODUCT_INTEGRATION_REPORT.md` |

Known limitations and failure cases are listed in `../../FAILURE_CASES.json` and the Phase 18 reports.
