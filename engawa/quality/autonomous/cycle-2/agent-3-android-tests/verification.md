# Cycle 2 / Agent 3 verification: PR #36 android-tests timeout fixture fix

- Date: 2026-12-21
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Branch: `t3/fix-android-tests-timeout`
- Base commit: `63c6e04` (PR #36 integration candidate `origin/integration/engawa-auto-a9bf6034-c1`)
- Paid API calls: 0 / New dependencies: 0 / New external services: 0 / GPU: none (CPU-only local Gradle/JVM)
- Emulator/device instrumentation: not executed locally (prohibited by task); compile-only + CI verification

## Root cause confirmed

- Baseline CI run 50734277569: `android-tests` 106 passed / 1 failed / 21 skipped.
- `Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree`
  timed out at `await("phase19 on report and canonical memory")`.
- The v3 fixture rendered one plain `TextView` containing `灯台の歴史\n…\n広告 半額` under the fixture app
  (`platform=UNKNOWN`, window title `Muse test reader`). `ruleCategory()` returned `other`, so
  `SocialWebScreenEngine` marked the observation `uncertain=true` (line 823), and Stage 15's
  `SocialWebExperienceBridge.memorySummary()` returned `""` (lines 143-147), so `remember()` returned `-1`
  (lines 288-297) and no `source=screen19` canonical row was ever stored.
- Stage 15's uncertain suppression is an intended contract protected by
  `Phase19SocialWebTest.stage15LocalOnlyAbstainsFromNeedlessConsultationAndUncertainMemory` (lines 694-728);
  product code was not changed.

## Changes

- `engawa/tests/screen-fixture/src/main/java/dev/muse/fixture/Reader.java`
  - Added opt-in web-article fixture mode when `title` or `source` extras are supplied: sets the Activity/window
    title, renders a heading `TextView` (`setAccessibilityHeading(true)`), a visible source/citation line
    (carrying an observable URL), and each article line as its own `TextView` so AX nodes represent heading,
    source and body lines separately.
  - Existing `film` / `secure` / `silentCaptions` / `controls` / plain `text` paths are unchanged, so other
    device tests using `Reader` with only `text` are unaffected.
- `engawa/app/src/androidTest/java/dev/muse/plus/Phase19SocialWebDeviceTest.java`
  - Only the fixture launch intents in `mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree`
    were updated to supply `title` / `source` plus the same article body lines:
    - ON: title `灯台の歴史`, source `出典: 地域ニュース https://news.example.org/lighthouse-history`,
      body `灯台は1890年に建設され、現在も保存活動が続いている。\n広告 半額`.
    - SHADOW: title `別の記事のタイトル`, source
      `出典: 地域ニュース https://news.example.org/another-article`,
      body `本文のサンプルがここに表示されています。`.
  - All existing assertions (source=screen19, event_key `shared:web:obs_*`, body contains 出典/言語/欠損,
    decision trace/silence, `Store.delete` removal, SHADOW no memory write and no Phase19 decision change) are
    unchanged. No test was removed, skipped, or weakened.

## Before / after probe (temporary JVM test, removed before commit)

The temporary `ZzFixtureShapeProbeTest` fed the two Reader AX layouts into the real unmodified
`SocialWebScreenEngine` + `SocialWebExperienceBridge`. Output in `fixture-shape-probe.log`:

- BEFORE (old one-TextView fixture): `platform=UNKNOWN category=other attribution=[Muse test reader]
  type=page_title uncertain=true summaryEmpty=true` -> `remember()` would return -1 (timeout root cause).
- AFTER (new web-article fixture): `platform=WEB category=web attribution=[news.example.org] type=site_host
  url=[https://news.example.org/lighthouse-history] uncertain=false
  eventKey=shared:web:obs_loyw3v28_87f3518f hasCitationLanguageMissing=true keepsGroundedBody=true
  excludesAd=true`.

This is a JVM proxy for the fixture AX shape, not an instrumentation run.

## Commands and results

Environment: `ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk`, Gradle `--offline --no-daemon`.

1. Baseline targeted JVM (JDK 17.0.20.101), before edits:
   - `gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase19SocialWebTest`
   - BUILD SUCCESSFUL; `Phase19SocialWebTest` tests=21 failures=0 errors=0 skipped=0.
   - Log: `baseline-jvm-jdk17-targeted.log`.
2. Targeted JVM + Android test compile (JDK 17.0.20.101), after edits:
   - `gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase19SocialWebTest :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL in 54s; 21 tests, 0 failures; `compileDebugAndroidTestJavaWithJavac` executed.
   - Log: `jdk17-targeted-jvm-and-androidtest-compile.log`.
3. Screen fixture build (JDK 17.0.20.101):
   - `gradlew.bat --offline --no-daemon -p tests/screen-fixture assembleDebug`
   - BUILD SUCCESSFUL in 26s; `tests/screen-fixture/build/outputs/apk/debug/MuseFixture-debug.apk` produced.
   - Log: `jdk17-fixture-assemble.log`.
4. Targeted JVM + Android test compile (JDK 21.0.7, `~/.gradle/jdks/eclipse_adoptium-21-amd64-windows.2`):
   - `gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase19SocialWebTest :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL in 1m31s; 21 tests, 0 failures; `compileDebugAndroidTestJavaWithJavac` executed.
   - Log: `jdk21-targeted-jvm-and-androidtest-compile.log`.
5. Screen fixture build (JDK 21.0.7):
   - `gradlew.bat --offline --no-daemon -p tests/screen-fixture assembleDebug`
   - BUILD SUCCESSFUL in 21s.
   - Log: `jdk21-fixture-assemble.log`.
6. Full JVM suite (JDK 21.0.7):
   - `gradlew.bat --offline --no-daemon :app:testDebugUnitTest`
   - BUILD SUCCESSFUL in 3m4s; XML results: 154 suites / 864 tests / 0 failures / 0 errors / 0 skipped.
   - Log: `jdk21-full-jvm.log`.
7. Fixture-shape probe (JDK 17.0.20.101), temporary test removed:
   - `fixture-shape-probe.log`.

Test side-effect rewrites to unrelated `engawa/SCORECARD.csv`, `engawa/quality/phase16/**` and
`engawa/quality/autonomous/cycle-1/**` were reverted before commit. Only the two target files and this log
directory are changed.

## Not executed / unresolved

- Local Android emulator/device instrumentation was not run (prohibited). The ON/SHADOW device test itself is
  compile-verified locally; CI `android-tests` must confirm the runtime pass after push.
- CI result at submission time is recorded in the final handoff / PR #36 checks.
- JVM probe is a proxy for the Reader AX layout; it does not prove Android Accessibility node ordering.
