# Cycle 2 / Agent 3 (PR #36 android-tests timeout fix) verification

- Date: 2026-12-21
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback/switch)
- Branch: `t3/fix-android-tests-timeout-1` (based on PR #36 head `63c6e04`)
- Paid API calls: 0
- GPU / Colab: none used (CPU-only Gradle/JVM verification)
- New dependencies / external services: none
- New voice-output development: none
- Emulator / physical device: not executed locally (compile-only for Android instrumentation)

## Root cause

`Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree`
launched `dev.muse.fixture.Reader` with free-text content and no observable Web source/category
signal. `SocialWebScreenEngine.ruleCategory` returned `other`, which makes the observation
`uncertain = true` (`SocialWebScreenEngine.java:336, 1018-1025`), so Stage 15
`SocialWebExperienceBridge.memorySummary` returned blank (`SocialWebExperienceBridge.java:143-147`)
and `remember` returned `-1` (`SocialWebExperienceBridge.java:288-297`). The device await therefore
timed out waiting for a `source=screen19` row.

## Changes

- `engawa/tests/screen-fixture/src/main/java/dev/muse/fixture/Reader.java`: added opt-in
  `separateLines` extra so fixture lines render as separate visible TextViews (default behavior
  unchanged).
- `engawa/app/src/androidTest/java/dev/muse/plus/Phase19SocialWebDeviceTest.java`: the ON-mode
  fixture now renders an observable Web article (`灯台の歴史` / `出典: https://news.example.org/lighthouse`
  / grounded body / `広告 半額`) with `separateLines=true`, producing `platform=WEB`,
  `category=web`, `attribution=news.example.org(site_host)`, `uncertain=false`. Added an assertion
  that the persisted summary keeps the grounded article body. No existing assertion was removed,
  skipped, or weakened. Product code (Stage 15 uncertain suppression, injection quarantine,
  grounded-only memory) was not modified.

## Before / after fixture-shape probe (JVM, same compiled engine/bridge)

Log: `fixture-shape-probe-before-after.txt`, `fixture-shape-probe-after-separate-lines.txt`

- Before: `platform=UNKNOWN category=other uncertain=true`, `summaryBlank=true`.
- After (separate visible lines): `platform=WEB category=web uncertain=false`,
  `url=https://news.example.org/lighthouse`, `attribution=news.example.org`,
  `summaryBlank=false`; summary contains `カテゴリ:web`, `言語:ja`, `欠損:`,
  `出典:news.example.org(site_host)` and the grounded body `灯台は1890年に建設され、現在も保存活動が続いている。`.
  Ad line (`広告 半額`) is classified `AD` and excluded from the summary.
- Uncertain contract (free-text observation without source/category): still `category=other`,
  `uncertain=true`, `summaryBlank=true`.

## Local commands and results

Environment: `ANDROID_HOME=C:/Users/junca/AppData/Local/Android/Sdk`, Gradle `--offline --no-daemon`.

1. JDK17 (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`):
   `.\gradlew.bat :app:testDebugUnitTest --tests "dev.muse.plus.Phase19SocialWebTest" --tests "dev.muse.plus.Phase19Stage15CognitionTest" :app:compileDebugAndroidTestJavaWithJavac --rerun-tasks --offline --no-daemon`
   - BUILD SUCCESSFUL.
   - `Phase19SocialWebTest`: 21 tests / 0 failures / 0 errors / 0 skipped.
   - `Phase19Stage15CognitionTest`: 4 tests / 0 failures / 0 errors / 0 skipped.
   - `:app:compileDebugAndroidTestJavaWithJavac` SUCCESS (compile only, not executed).
   - Log: `jdk17-targeted-and-compile.log`.
2. JDK21 (`C:\Users\junca\.gradle\jdks\eclipse_adoptium-21-amd64-windows.2`, Temurin 21.0.7):
   same command.
   - BUILD SUCCESSFUL; `Phase19SocialWebTest` 21/21, `Phase19Stage15CognitionTest` 4/4,
     0 failures/errors/skipped; `:app:compileDebugAndroidTestJavaWithJavac` SUCCESS.
   - Log: `jdk21-targeted-and-compile.log`.
3. Screen fixture build (JDK17):
   `.\gradlew.bat -p tests/screen-fixture assembleDebug --offline --no-daemon`
   - BUILD SUCCESSFUL.
   - Log: `fixture-assemble.log`.
4. Test side-effect generated scorecard files were restored to HEAD before commit.
5. `git diff --check`: clean.

## Baseline (before change, PR #36 CI run 50734277569)

- `android-tests`: 106 passed / 1 failed / 21 skipped; failure
  `Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree`
  timeout `phase19 on report and canonical memory`.

## Not verified / unresolved

- Android instrumentation execution (`connectedDebugAndroidTest`, CI android-tests) was not run
  locally by instruction (no emulator/physical device locally). After push, CI android-tests must be
  observed to confirm the timeout is resolved and all tests pass (expected 107 passed / 0 failed /
  21 skipped on the same suite, or 106+ passed / 0 failed / 21 skipped per task wording).
- No claim of real-device / human evaluation improvement.
- Draft PR creation / main merge: left to integration owner.
