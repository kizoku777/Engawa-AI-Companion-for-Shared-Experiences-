# Cycle 5 / Agent 3 verification (Stage 15 temporal context & grounding re-port)

- Base branch/worktree: `t3/stage15-temporal-grounding` at `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`
  (`origin/t3/integrate-approved-engawa-work` / PR #33 Method C + v6 canonical base)
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Paid API calls: 0 / external services: 0 / new dependencies: 0 / DB schema changes: 0 / GPU: 0 / emulator: not used
- Scope: limited re-port of `origin/engawa/t3-backend` d9591b3 Stage 15 temporal context and grounding onto
  PR #33 Method C / v6 canonical code. No `Stage15MemorySearchAdapter`, no Phase 16 ledger parallel memory layer,
  no v5 adapter; existing v6 `SharedExperienceMemory` / `Store.searchMemories` contract is untouched.

## Changes

1. `Stage15TemporalContext.java` (new pure-Java helper, no deps/weights/schema/network)
   - Temporal windows 5 s / 30 s / 2 m / 5 m, reset after > 5 minutes, known-duration timestamp bounds,
     watched-range check, meaningful-unit check, sentence units, compact duplicate removal, and
     observed-line / title `groundedPoint`.
2. `SocialWebScreenEngine.java`
   - Optional known `duration(ms)` input. Out-of-range timestamps become `META` (excluded from
     subtitle/dialogue/important/claims/body/memory) and record `sw_time_out_of_range`.
     **Round 1 correction:** existing product paths (`AutonomyHost.phase19Input` / `SocialWebExperienceBridge.fromFrame`)
     have no known media duration source and leave `durationMs=0`; this range feature is API-limited/unconnected in
     production and is NOT claimed as a product-path improvement.
   - Injected lines are quarantined as `META` before classification; injected raw lines are excluded from
     title/attribution/category-handle extraction, `combinedText`, headings/longestVisible, watched range and
     X thread snippets. (Round 1 privacy fix.)
   - Records `sw_temporal_window=<5s|30s|2m|5m>` from `session.previousAt` and
     `sw_temporal_context_reset` from `state.lastAt` (> 5 min gap clears accumulated observed/watched range).
   - Important-point candidates use existing Method C `importantScore` unchanged, with meaningful-unit filter
     and compact dedupe before ranking; claims use `sentenceUnits`.
   - `offline`/`deviceOnly` + low-confidence or long text (> 1800 compact chars) resolve to
     `Consult.SILENT` / `offline_or_device_only_no_cloud` without consuming the 120/hour `consultTimes` quota.
     High-confidence stays `DEVICE_ONLY`, duplicates stay `SILENT`; router cloudText/cloudImage blocks remain.
3. `SocialWebExperienceBridge.java`
   - `promptHint` / `localReaction` / `memorySummary` only use important points grounded in observed lines/title
     (non-injected, content role) and claims whose cited line is a live observed content line and whose text is a
     verbatim sentence unit of that line; ungrounded basis line IDs are dropped.
   - `ob.uncertain()` screens return empty `localReaction` / `memorySummary` (no inference or auto-memory save)
     and `promptHint` adds the `確信不足` caution. Existing `sw_consent_denied` fail-closed and title PII/sanitize
     protections are retained; C2-F03 consent UI labels/prose contract unchanged.
4. Tests
   - `Phase19Stage15CognitionTest.java` (new, 4 tests): window/range/unit contract, grounded point, meaningful
     unit/compact dedupe selection, temporal reason/reset and offline/device-only quota suppression.
   - `Phase19SocialWebTest.java`: kept all existing 15 tests, added 4 tests (local-only abstention & uncertain
     memory, offline/device-only router plan blocking, out-of-range/injected quarantine, bridge grounding filter).
     No existing test deleted, skipped or weakened.

## Before / after

- Baseline (unchanged HEAD): proxy scorecard `baseline-scorecard.json`: X 132/140 = 0.9429,
  YouTube 131/139 = 0.9424, Web 134/140 = 0.9571, revisit suppression 84/84, abstain 32/32 each.
- After: `proxy-scorecard-after.json` identical values (no domain regression), same frozen JVM DOM-proxy fixture.
- Baseline full JVM (from task): 153 suites / 852 tests. After full JVM: 154 suites / 860 tests
  (one new test class + 8 new tests; 0 failures, 0 errors, 0 skipped) on both JDK 17 and JDK 21.
- Behavior change verified by tests: out-of-range/injected lines are META and absent from important points,
  claims, memory; temporal window/reset reasons appear; offline/device-only low-confidence/long observations are
  `SILENT(offline_or_device_only_no_cloud)` and do not consume the 120/hour quota; uncertain screens abstain from
  reaction and memory; bridge drops fabricated line IDs / forged claim text.

## Commands and results

1. Baseline targeted JVM (before edits, JDK 17.0.20.1):
   `gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase19SocialWebTest`
   -> BUILD SUCCESSFUL (log `baseline-targeted-jvm17.log`). Baseline proxy scorecard also captured.
2. Targeted JDK 17 (after edits, `--rerun-tasks`):
   `:app:testDebugUnitTest --tests dev.muse.plus.Phase19SocialWebTest --tests dev.muse.plus.Phase19Stage15CognitionTest`
   -> BUILD SUCCESSFUL; Phase19SocialWebTest 19 tests / 0 failures / 0 errors / 0 skipped;
   Phase19Stage15CognitionTest 4 tests / 0 failures / 0 errors / 0 skipped. Log: `targeted-jvm17.log`.
3. Targeted JDK 21 (Temurin 21.0.7, `--rerun-tasks`):
   same two test classes -> BUILD SUCCESSFUL; 19 + 4 tests, 0 failures/errors/skipped. Log: `targeted-jvm21.log`.
4. Full JVM + AndroidTest compile, JDK 21 (`--rerun-tasks`):
   `:app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac`
   -> BUILD SUCCESSFUL; 154 suites / 860 tests / 0 failures / 0 errors / 0 skipped; AndroidTest compile SUCCESS
   (compile only, not executed). Log: `full-jvm-and-androidtest-compile-jdk21.log`.
5. Full JVM, JDK 17 (`--rerun-tasks`):
   `:app:testDebugUnitTest` -> BUILD SUCCESSFUL; 154 suites / 860 tests / 0 failures / 0 errors / 0 skipped.
   Log: `full-jvm-jdk17.log`.
6. Lint, JDK 21: `:app:lintDebug` -> BUILD SUCCESSFUL; 0 errors / 51 warnings.
   Log: `lint-jdk21.log`.
7. Proxy evaluation (part of Phase19SocialWebTest): `proxy-scorecard-after.json`
   X 132/140 = 0.9429, YouTube 131/139 = 0.9424, Web 134/140 = 0.9571; abstain 32/32 each;
   revisit 84/84. Side-effect files generated by evaluation tests were restored to HEAD after logging.

## Limits / unresolved

- Proxy evaluation is synthetic JVM DOM-proxy evidence only; NOT real-screen, NOT device, NOT human acceptance.
- Android instrumentation was compile-verified only; emulator was not used and no physical device is attached.
- No paid API, no GPU/Colab, no new external service/dependency, no voice-output feature changes.
