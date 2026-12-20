# Agent 3 local QA artifacts (2026-12-21)

Base tree: `8e91f74` (same tree as `origin/main` `3a5ba66`). Branch: `engawa/t3-qa`.

| File | Contents |
| --- | --- |
| `logs/full-qa.log` | Full offline Gradle run: `:app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac` |
| `logs/budget-tests.log` | Targeted budget contracts: `CoreProductP0RepairTest`, `Phase16EscalationBudgetTest`, `UsageBudgetTest`, `ApiCostGateTest` |
| `logs/fixture-build.log` | `tests/screen-fixture` `assembleDebug` for Android instrumentation |
| `logs/android-full-suite.log` | Android 15 isolated emulator full instrumentation excluding `UpgradeFrom051Test` |
| `logs/deletion-restart.log` | Phase15/16/17 deletion/restart pair tests (`phase15Kill/phase16Kill/phase17Kill=1`) |
| `android-summary.txt` | Parsed Android 15 QA counts, key classes, deletion/restart results |
| `jvm-summary.json` | Per-suite JVM summary from the full run |
| `lint-summary.txt` | Lint error/warning counts and warning IDs |
| `build-summary.txt` | Build/APK summary |

## Reproduction (PowerShell)

```powershell
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot"
$env:Path = "$env:JAVA_HOME\bin;$env:Path"

# From repository root; engawa/local.properties must point to the SDK (gitignored).
cd engawa
.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:lintDebug `
  :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac
.\gradlew.bat --offline --no-daemon -p tests\screen-fixture assembleDebug
```

Android 15 QA used isolated `ANDROID_AVD_HOME=C:\Users\junca\AppData\Local\Temp\opencode\avd-t3qa`,
dedicated AVD `t3qa_api35` (API 35, x86_64, 320x640, density 160, RAM 2560 MB) on port **5600**.
The pre-existing `emulator-5580` and default AVD home were not touched. The self-started emulator was stopped after QA.

CI note: GitHub Actions uses Temurin JDK 21 while this local run used JDK 17.0.20.1;
`Phase19SocialWebTest` on PR #30 exposed a JDK 21 vs 17 `\b` regex difference after Japanese text.
