# Cycle 5 / Agent 3 verification (Stage 15 temporal context & grounding re-port)

- Base branch/worktree: `t3/stage15-temporal-grounding` at `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`
  (`origin/t3/integrate-approved-engawa-work` / PR #33 Method C + v6 canonical base)
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Paid API calls: 0 / external services: 0 / new dependencies: 0 / DB schema changes: 0 / GPU: 0 / emulator: not used
- Scope: limited re-port of `origin/engawa/t3-backend` d9591b3 Stage 15 temporal context and grounding onto
  PR #33 Method C / v6 canonical code. No `Stage15MemorySearchAdapter`, no Phase 16 ledger parallel memory layer,
  no v5 adapter; existing v6 `SharedExperienceMemory` / `Store.searchMemories` contract is untouched.

## Changes (including Round 1 review fixes)

1. `Stage15TemporalContext.java` (new pure-Java helper, no deps/weights/schema/network)
   - Temporal windows 5 s / 30 s / 2 m / 5 m, reset after > 5 minutes, known-duration timestamp bounds,
     watched-range validation, meaningful-unit check, sentence units, compact duplicate removal, and
     observed-line / title `groundedPoint`.
   - Round 1: removed unused `substanceLength`; `inWatchedRange` is now actually used by the bridge to validate
     watched ranges before citing them.
2. `SocialWebScreenEngine.java`
   - Optional known `duration(ms)` input. Out-of-range timestamps become `META` (excluded from
     subtitle/dialogue/important/claims/body/memory) and record `sw_time_out_of_range`.
     **Round 1 correction:** existing product paths (`AutonomyHost.phase19Input` / `SocialWebExperienceBridge.fromFrame`)
     have no known media duration source and leave `durationMs=0`; this range feature is API-limited/unconnected in
     production and is NOT claimed as a product-path improvement.
   - Injected lines are quarantined as `META` before classification (no effect on heading/comment/reply/quote/title
     state or watched range). Injected raw lines are excluded from title (`headings`/`longestVisible`/base title),
     attribution handles, `combinedText`/category, and X thread snippets (first non-injected content line is used;
     never `lines.get(0)` when that line is injected/META). (Round 1 privacy fix.)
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
   - `Phase19SocialWebTest.java`: kept all existing 15 tests, added 5 tests (local-only abstention & uncertain
     memory, offline/device-only router plan blocking, out-of-range/injected quarantine, bridge grounding filter,
     and Round 1 regression: explicitly title-less screen with injected AX line + normal body -> injected remnant
     never becomes title/attribution/important/claim/thread snippet/promptHint/memorySummary/memoryEventKey).
   - `Phase19SocialWebDeviceTest.java` (Android instrumentation, compile-only here): added Round 1 regression
     asserting engine -> `remember` -> canonical schema v6 `Store.memoryRow` body never contains the injected
     remnant while normal content persists. Not executed locally (emulator prohibited, no device).

## Before / after

- Baseline (unchanged HEAD): proxy scorecard `baseline-scorecard.json`: X 132/140 = 0.9429,
  YouTube 131/139 = 0.9424, Web 134/140 = 0.9571, revisit suppression 84/84, abstain 32/32 each.
- After Round 1: `round1-proxy-scorecard-after.json` identical values (no domain regression), same frozen JVM
  DOM-proxy fixture.
- Baseline full JVM (from task): 153 suites / 852 tests. After Round 1 full JVM: 154 suites / 861 tests
  (one new test class + 9 new JVM tests; 0 failures, 0 errors, 0 skipped) on both JDK 17 and JDK 21.
- Behavior change verified by tests: injected line remnants are excluded from title/attribution/category/handles/
  thread snippets/prompt/memory/remember-path summary; temporal window/reset reasons appear; offline/device-only
  low-confidence/long observations are `SILENT(offline_or_device_only_no_cloud)` and do not consume the 120/hour
  quota; uncertain screens abstain from reaction and memory; bridge drops fabricated line IDs / forged claim text.
- Duration out-of-range quarantine is tested at the engine API (`Input.duration`) but not connected to product
  `AutonomyHost.phase19Input`/`fromFrame` because no known media duration source exists in the current product path.

## Commands and results (Round 1 final)

1. Targeted JDK 17 (17.0.20.1, `--offline --no-daemon`):
   `:app:testDebugUnitTest --tests dev.muse.plus.Phase19SocialWebTest --tests dev.muse.plus.Phase19Stage15CognitionTest :app:compileDebugAndroidTestJavaWithJavac`
   -> BUILD SUCCESSFUL; Phase19SocialWebTest 20 tests / 0 failures / 0 errors / 0 skipped;
   Phase19Stage15CognitionTest 4 tests / 0 failures / 0 errors / 0 skipped;
   compileDebugAndroidTestJavaWithJavac SUCCESS. Log: `round1-targeted-jvm17.log`.
2. Targeted JDK 21 (Temurin 21.0.7, `--rerun-tasks`):
   same two test classes + AndroidTest compile -> BUILD SUCCESSFUL; 20 + 4 tests, 0 failures/errors/skipped;
   AndroidTest compile SUCCESS. Log: `round1-targeted-jvm21.log`.
3. Full JVM + AndroidTest compile, JDK 21 (`--rerun-tasks`):
   `:app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac`
   -> BUILD SUCCESSFUL; 154 suites / 861 tests / 0 failures / 0 errors / 0 skipped; AndroidTest compile SUCCESS
   (compile only, not executed). Log: `round1-full-jvm-androidtest-jdk21.log`.
4. Full JVM, JDK 17 (`--rerun-tasks`):
   `:app:testDebugUnitTest` -> BUILD SUCCESSFUL; 154 suites / 861 tests / 0 failures / 0 errors / 0 skipped.
   Log: `round1-full-jvm-jdk17.log`.
5. Lint, JDK 21: `:app:lintDebug` -> BUILD SUCCESSFUL; 0 errors / 51 warnings.
   Log: `round1-lint-jdk21.log`.
6. Proxy evaluation (part of Phase19SocialWebTest): `round1-proxy-scorecard-after.json`
   X 132/140 = 0.9429, YouTube 131/139 = 0.9424, Web 134/140 = 0.9571; abstain 32/32 each;
   revisit 84/84. Side-effect files generated by evaluation tests were restored to HEAD after logging.

## Limits / unresolved

- Duration range quarantine is API-limited/unconnected in product paths (no media duration source in
  `ScreenAccess.Frame`/`AutonomyBridge.Observation`/`AutonomyHost`); product improvement claims are corrected.
- Proxy evaluation is synthetic JVM DOM-proxy evidence only; NOT real-screen, NOT device, NOT human acceptance.
- Android instrumentation (including the new injected-remnant `remember` regression) was compile-verified only;
  emulator was not used and no physical device is attached.
- No paid API, no GPU/Colab, no new external service/dependency, no voice-output feature changes.
