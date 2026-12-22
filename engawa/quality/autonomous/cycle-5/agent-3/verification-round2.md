# Cycle 5 / Agent 3 verification — Round 2 review fix (injected page/window titles)

- Branch: `t3/stage15-temporal-grounding` (base `470708d`, prior head `d32b060`)
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Paid API calls: 0 / external services: 0 / new dependencies: 0 / DB schema changes: 0 / GPU: 0 / emulator: not used

## Round 2 blocker fix

- `SocialWebScreenEngine`: injected `pageTitle` / `windowTitle` lines no longer contribute to `titleRaw`,
  `cleanTitle`, `lowTitleUrl`, `platform`/`category`, `attribution`, `sourceId`, T1/important points, claims,
  `promptHint`, `localReaction`, `memorySummary`, `memoryEventKey`, or `remember` workTitle/body. Only a
  non-injected `pageTitleLine` (or, when that is empty/absent, a non-injected `windowTitleLine`) may supply
  `titleRaw`; both injected -> `titleRaw=""`. `injectionQuarantined` / `sw_injection_quarantined` still flag it.
- Added JVM regression `Phase19SocialWebTest.stage15InjectedPageAndWindowTitlesNeverReachTitleMemoryOrReaction`
  covering `.pageTitle(injected)`, `.windowTitle(injected)`, and both injected with a benign non-injected
  heading + body; asserts no remnant/handle/domain in title/titleSource/attribution/category/platform/
  importantPoints/claims/promptHint/memorySummary/localReaction/memoryEventKey.
- Extended AndroidTest `Phase19SocialWebDeviceTest.injectedLineRemnantIsQuarantinedBeforeCanonicalMemoryPersist`
  with an injected `windowTitle` observation passed through `remember(store, ob, now)` (title workTitle
  overload) and asserts persisted `body` and `work_key` never contain the injected title remnant while normal
  grounded content persists (compiled only, not executed; emulator prohibited/no device).
- Existing Round 1 fixes retained: injected AX/OCR lines META before classification and excluded from all
  extractions/thread snippets; duration range quarantine remains API-limited/unconnected in product paths
  (`AutonomyHost.phase19Input` / `Bridge.fromFrame` have no known media duration source -> `durationMs=0`);
  `substanceLength` removed; `inWatchedRange` used for bridge watched-range validation.

## Commands and results (Round 2 final)

1. JDK 17 targeted (17.0.20.1, `--rerun-tasks`):
   `:app:testDebugUnitTest --tests dev.muse.plus.Phase19SocialWebTest --tests dev.muse.plus.Phase19Stage15CognitionTest :app:compileDebugAndroidTestJavaWithJavac`
   -> BUILD SUCCESSFUL; Phase19SocialWebTest **21 tests** / 0 failures / 0 errors / 0 skipped;
   Phase19Stage15CognitionTest **4 tests** / 0 failures / 0 errors / 0 skipped; AndroidTest compile SUCCESS.
   Log: `round2-targeted-jvm17.log`.
2. JDK 21 targeted (Temurin 21.0.7, `--rerun-tasks`):
   same classes + AndroidTest compile -> BUILD SUCCESSFUL; 21 + 4 tests, 0 failures/errors/skipped.
   Log: `round2-targeted-jvm21.log`.
3. JDK 21 full JVM + AndroidTest compile (`--rerun-tasks`):
   `:app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac` -> BUILD SUCCESSFUL;
   **154 suites / 862 tests / 0 failures / 0 errors / 0 skipped**; AndroidTest compile SUCCESS (compile only).
   Log: `round2-full-jvm-androidtest-jdk21.log`.
4. JDK 17 full JVM (`--rerun-tasks`):
   `:app:testDebugUnitTest` -> BUILD SUCCESSFUL; **154 suites / 862 tests / 0 failures / 0 errors / 0 skipped**.
   Log: `round2-full-jvm-jdk17.log`.
5. JDK 21 lint: `:app:lintDebug` -> BUILD SUCCESSFUL; 0 errors / 51 warnings. Log: `round2-lint-jdk21.log`.
6. Proxy evaluation (same frozen JVM DOM-proxy fixture): `round2-proxy-scorecard-after.json`
   X 132/140 = 0.9429, YouTube 131/139 = 0.9424, Web 134/140 = 0.9571; abstain 32/32 each; revisit 84/84
   (unchanged from baseline; proxy-only, NOT device/human acceptance).
   Evaluation side-effect files were restored to HEAD after logging.

## Limits / unresolved

- Known-duration range quarantine is API-limited/unconnected in product paths (no media duration source);
  not claimed as a product-path improvement.
- Proxy evaluation is synthetic JVM DOM-proxy evidence only; not real-screen/device/human acceptance.
- Android instrumentation (including the injected windowTitle `remember` regression) is compile-only here;
  emulator not used and no physical device attached.
