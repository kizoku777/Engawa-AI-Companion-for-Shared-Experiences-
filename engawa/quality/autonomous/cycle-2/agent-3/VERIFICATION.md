# Cycle 2 / Agent 3 verification: Phase 18 memory prompt-context recovery

- Date: 2026-12-21
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Branch: `t3/phase18-memory-context` (based on PR #33 head / `origin/t3/integrate-approved-engawa-work` `7cb598c`)
- Base commit for comparison: `7cb598c` (target files match `5f173a4^`)
- Recovered upstream improvement: `5f173a4` (`Phase18 memory: dedupe and token-bound prompt context; add JVM regressions`)
- Paid API calls: 0
- GPU / Colab: none used (CPU-only Gradle/JVM verification)
- New dependencies / external services: none
- New voice-output development: none

## Scope

Only the three task target files were changed, by restoring the existing
`origin/t3-frontend` commit `5f173a4` content for those paths:

- `engawa/app/src/main/java/dev/muse/plus/SharedExperienceMemory.java`
- `engawa/app/src/main/java/dev/muse/plus/Phase17Coordinator.java`
- `engawa/app/src/test/java/dev/muse/plus/Phase18MemoryPersonalityJvmTest.java`

Task verification logs were added under
`engawa/quality/autonomous/cycle-2/agent-3/`.

## Before (baseline `7cb598c`)

- `SharedExperienceMemory.context` (lines 350-367) recalled only `maxItems`, did
  no event-key/body/citation deduplication, and skipped any line whose token
  estimate overflowed, so an over-budget first line produced an empty context.
- `Phase17Coordinator.promptContext`/`chatPromptContext` (lines 925-982) appended
  raw strings and clipped the whole block with `clip(...)`, allowing duplicate
  lines and mid-line cuts.
- `Phase18MemoryPersonalityJvmTest` was absent.
- Baseline full JVM suite (JDK 21 Temurin 21.0.7, `--offline --no-daemon`):
  152 suites / 830 tests / 0 failures / 0 errors / 0 skipped.
  Log: `baseline-jvm-jdk21.log`.

## After

- `SharedExperienceMemory.context` recalls a wider window
  (`Math.max(items * 3, items + 4)`) and delegates to pure `assembleContext`,
  which collapses duplicate event keys, normalized bodies, and citations, enforces
  `maxItems`/`maxTokens`, and clips an over-budget first line with an explicit
  ellipsis (`clipToTokens`) instead of returning empty.
- `Phase17Coordinator` uses whole-line `recallSection` (dedupe by id/normalized
  text, per-item clipping, line-level cap) and `joinSections` (whole sections
  under 900/800-char caps, no mid-line cut) for both prompt contexts.
- Added `Phase18MemoryPersonalityJvmTest` (12 JVM tests) covering context dedupe,
  item/token caps, over-budget first-line clipping with hedge preserved, prompt
  section packing, long-horizon retention/hedges, inside-joke deletion/rejection,
  personality recompute, and ledger no-resurrection.

### Commands and results (JDK 21, Temurin 21.0.7)

1. Targeted JVM regression (7 classes):
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase18MemoryPersonalityJvmTest --tests dev.muse.plus.Phase17PureIntegrationTest --tests dev.muse.plus.Phase17ExperienceReplayTest --tests dev.muse.plus.Phase16MemoryIntegrationTest --tests dev.muse.plus.MemoryConsentRetentionTest --tests dev.muse.plus.Phase18SearchLogicTest --tests dev.muse.plus.CoreProductP0RepairTest`
   - BUILD SUCCESSFUL; 7 suites / 52 tests / 0 failures / 0 errors / 0 skipped
     (`Phase18MemoryPersonalityJvmTest`: 12/12).
   - Log: `targeted-jvm-jdk21.log`.

2. Full JVM regression:
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest`
   - BUILD SUCCESSFUL; 153 suites / 842 tests / 0 failures / 0 errors / 0 skipped
     (baseline 830 + 12 new tests; no existing tests removed/skipped).
   - Log: `after-jvm-jdk21.log`.

### Complementary JDK 17 targeted run

- `JAVA_HOME=C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`,
  same 7-class targeted command:
  BUILD SUCCESSFUL; 7 suites / 52 tests / 0 failures / 0 errors / 0 skipped.
- Log: `targeted-jvm-jdk17.log`.

## Not executed / unresolved

- No real API or paid service was called; token estimates are the local
  `CallBudget.estimateTokens` contract, not measured billing reductions.
- Android instrumentation/emulator was not used; no device execution was needed
  or performed for these pure-JVM prompt-assembly changes.
- `Phase17Coordinator.chatPromptContext` work-key parameter remains unused as in
  the recovered upstream implementation; no behavior change beyond the recovered
  improvement.
