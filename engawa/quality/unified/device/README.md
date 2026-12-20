# Android 15 emulator evidence — Unified Engawa Experience

- AVD: `EngawaUnifiedQA` (created for this check; API 35, `default/x86_64`, device profile `pixel_6`), port **5592** (`emulator-5592`). Other agents' AVDs/emulators were not used or touched.
- Emulator flags: `-no-window -no-audio -no-boot-anim -gpu swiftshader_indirect -no-snapshot -no-snapshot-save` (software rendering; no GPU compute).
- Expected 10 existing opt-in skips remain (soak/co-viewing/embodied trial runner arguments, `phase15Kill=1`, etc.).
- Screen fixture: built offline from `engawa/tests/screen-fixture` (`gradlew.bat --offline -p tests\screen-fixture assembleDebug`), `MuseFixture-debug.apk` 14,053 bytes SHA-256 `a818568caca124f60bf9f4ace7d2cea827907ab4d72482bdc9be1336c5181b46`, installed with `adb install -r -t`.

## Commands used

```powershell
adb -s emulator-5592 install -r app\build\outputs\apk\debug\app-debug.apk
adb -s emulator-5592 install -r app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
adb -s emulator-5592 install -r -t tests\screen-fixture\build\outputs\apk\debug\MuseFixture-debug.apk

# Integration device test
adb -s emulator-5592 shell am instrument -w -e class dev.muse.plus.UnifiedStoreDeviceTest dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# Existing regression set
adb -s emulator-5592 shell am instrument -w -e class "dev.muse.plus.StoreTest,dev.muse.plus.NarrativeTest,dev.muse.plus.Phase11MemoryStage2DeviceTest,dev.muse.plus.ConsentDeviceTest,dev.muse.plus.CharacterPackTest,dev.muse.plus.ActivityTest,dev.muse.plus.OverlayTest" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# UX capture + Phase 14
adb -s emulator-5592 shell am instrument -w -e class "dev.muse.plus.UxAfterCaptureAndRegressionDeviceTest,dev.muse.plus.Phase14DeviceTest" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# Full suite (same filter/args as Phase 15.1 CI)
adb -s emulator-5592 shell am instrument -w -r -e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

## Results

| Log file | Scope | Result |
|---|---|---|
| `unified-device-unifiedstore.txt` | `UnifiedStoreDeviceTest` (3 tests: related beyond 500, opt-in import tombstone, derived digest cascade) | **OK (3 tests)**, 10.595 s |
| `unified-device-regression.txt` | StoreTest, NarrativeTest, Phase11MemoryStage2DeviceTest, ConsentDeviceTest, CharacterPackTest, ActivityTest, OverlayTest | **OK (20 tests)**, 26.757 s |
| `unified-device-ux-phase14.txt` | UxAfterCaptureAndRegressionDeviceTest + Phase14DeviceTest | **OK (4 tests)**, 93.485 s |
| `unified-device-full.txt` | Full suite, **before** screen-fixture was installed | 78 tests, **6 failures** — all `ActivityNotFoundException {dev.muse.fixture/dev.muse.fixture.Reader}` (missing fixture environment, not product assertion) |
| `unified-device-full-with-fixture.txt` | Full suite after installing fixture (run 2) | 78 tests, **1 failure**: `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt` |
| `unified-device-full-run3.txt` | Full suite after installing fixture (run 3, repeat) | 78 tests = 67 passed, **1 failure** (same test), 10 assumption-skipped (same 10 skips as Phase 15.1 baseline) |
| `unified-device-screenobs-rerun-fixture.txt` | `-e rebindFixtureService true -e class dev.muse.plus.ScreenObservationTest` (real run of 4 tests; the earlier log without `rebindFixtureService` was removed because 3 tests were assumption-skipped) | 4 tests, **1 failure**: `oneTapSeesReaderAndConversationOperatesIt` at line 218 |
| `unified-device-onetap-alone.txt` | Single method `ScreenObservationTest#oneTapSeesReaderAndConversationOperatesIt` with `rebindFixtureService=true`, clean force-stop before | **1 test, 1 failure** (same line 218) |
| `unified-device-screenobs-anim0.txt` | Same class with system animation scales set to 0 | 4 tests, **1 failure** (same) |

## Open failure detail — `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt`

- Failing assertion: `await("spontaneous bubble", () -> field(overlay,"bubble").contains("ガウス"))` times out after 35 s (`ScreenObservationTest.java:218`, helper at :194).
- Diagnostic (temporary test-only edit, reverted before final build; not in committed test sources) showed the observation decision trace:
  - `AI に相談 / 注目度 68 / 基準 19 / 重要度40・新規性100 ...` and `AI 提案: wait スコア0 感情- 活動0 理由 発言価値が不確実`.
  - Mock AI `Ai.mock` only returns the Gauss question when `request.screen.contains("ガウス")`; the response was the `wait` fallback, so the first captured fixture frame did not contain the lesson text (race/first-frame accessibility capture), and the static screen then produced no retry within 35 s.
- Phase 15.1 baseline raw log (`quality/phase15_1/after/full-android-instrumentation-raw.txt`) shows this test passing on the baseline AVD. On this branch/AVD it fails alone, with animation scales 0, and in full-suite runs. This is recorded as an **open issue** (`FAILURE_CASES.json` `UNI-OPEN-13`) requiring investigation (candidate cause: capture timing around first fixture frame after merged UX changes; not yet fixed).
- Phase 15.1 pre-existing opt-in skips/behaviour and the other 67 passing full-suite tests are unaffected; the other 20+3+4 device tests above pass with real dots in output.

## Not verified

- Real-pixel Android Canvas rendering of the Phase 7 portable renderer (only JVM/Java2D evidence exists; engine is debug-only opt-in).
- Physical Motorola edge 40 performance/battery/thermal/30–120 min sessions, real game/DRM apps, 200% font scale and TalkBack.
- Real DeepSeek API calls, human ratings, real 15-min × 5-activity sessions.
