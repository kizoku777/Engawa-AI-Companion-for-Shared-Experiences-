# Cycle 1 integration candidate verification (`integration/engawa-auto-a9bf6034-c1`)

- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback/switch; no extra billing)
- Base: `origin/main` = `c361391dc7a5fe362fe5549c2dcb80ac5da42f39`
- Branch: `integration/engawa-auto-a9bf6034-c1` (new Draft PR; main not merged; owner approval pending)
- Merged approved branches (`--no-ff`, clean, no conflicts):
  - `origin/t3/sanitize-phone-detection` @ `6cf96a01dafc05c114c3fd16c7145614d05a57ca`
  - `origin/t3/stage15-temporal-grounding` @ `28a10867a7f2116b058eda1d56fdf7b7fba4511b`
- Excluded: `origin/t3/pr33-ci-integration-readiness` (unapproved; Round 3 blocker for stale PR-state docs) and all unapproved/unmerged branches, PRs (#30, #25, #23, #3 etc).
- Existing candidate status: PR #33 was already merged into main (`38c044b`); PR #34 docs consolidation merged (`c361391`). No open Draft integration candidate PR existed, so a new branch from latest `origin/main` was created per procedure.

## Changes integrated

1. `PrivacySanitizer`: non-JP local phone shapes (`415-555-2671`, `(415) 555-2671`, space form) and dotted phone forms (`090.1234.5678`, `415.555.2671`, sentence-final period allowed) detected as PHONE and redacted to `[REDACTED_PHONE]`; label-gated compact non-JP 10-digit only; decimals, dates, IPv4, versions, timestamps, scores, grouped plain numbers and unlabeled compact numbers remain untouched. Existing JP/+ international/card-after-phone/MyNumber/OTP behavior preserved. Regression tests and synthetic vectors added.
2. Stage15 temporal context / grounding limited re-port to PR #33 Method C/v6 canonical base: `Stage15TemporalContext` helper added; injected pageTitle/windowTitle and injected AX/OCR lines quarantined; bridge uses only grounded important points/claims on observed lines/title; uncertain screens do not produce speculative memory/reaction; offline/deviceOnly screens do not consume consultation quota; v6 consent fail-closed, C2-F03, source=screen19 deletion contract preserved; old v5 adapter/Phase16 parallel memory layer not imported.

## Local verification (actual results)

- Environment: `ANDROID_HOME=C:/Users/junca/AppData/Local/Android/Sdk`, Gradle `--offline --no-daemon`, `--rerun-tasks`.
- JDK17 (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`):
  - Targeted: `PrivacySanitizerTest` 12/12, `Phase15PrivacyIntegrationTest` 6/6, `RulesTest` 18/18, `Phase19SocialWebTest` 21/21, `Phase19Stage15CognitionTest` 4/4 (0 failures/errors/skipped), `:app:compileDebugAndroidTestJavaWithJavac` SUCCESS.
  - Full JVM: `:app:testDebugUnitTest` -> **154 suites / 864 tests / 0 failures / 0 errors / 0 skipped**, BUILD SUCCESSFUL. Log: `jdk17-full.log`.
- JDK21 (`C:\Users\junca\.gradle\jdks\eclipse_adoptium-21-amd64-windows.2`):
  - Full JVM + AndroidTest compile + lint: `:app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac :app:lintDebug` -> **154 suites / 864 tests / 0 failures / 0 errors / 0 skipped**; AndroidTest compile SUCCESS (compile only, not executed); `lintDebug` BUILD SUCCESSFUL, **0 errors / 51 warnings**. Log: `jdk21-full.log`.
- `git diff --check`: clean.
- Proxy evaluation: unchanged from branch evidence on the same frozen JVM DOM-proxy fixture — X 132/140 = 0.9429, YouTube 131/139 = 0.9424, Web 134/140 = 0.9571; abstain 32/32 each; revisit 84/84 (synthetic JVM DOM-proxy only, NOT device/human acceptance). Integration merge touches no proxy fixture/engine scoring path beyond approved branches.
- Test side-effect score files were restored to HEAD before commit.
- Paid API calls: 0; GPU: 0; new dependencies: 0; DB schema changes: 0; emulator not used; real PII data not used.

## Unresolved / handoff

- Main merge / tag / release / public exposure: not performed; Draft PR awaiting owner approval.
- Android instrumentation tests (including `Phase19SocialWebDeviceTest` injected windowTitle regression and `Phase18*` device tests): compile-only locally; execution requires CI android-tests / dedicated AVD / physical device; emulator prohibited for this task.
- Stage15 duration range quarantine is JVM/API-verified but product-unconnected: `AutonomyHost.phase19Input` / `SocialWebExperienceBridge.fromFrame` have no known media duration source (`durationMs=0`); enabling in product requires future approved media-duration source wiring. Non-blocker from review: out-of-range META check runs after handles/headings/combinedText extraction; consider moving earlier when product wiring happens.
- PrivacySanitizer covers representative non-JP shapes only; unlabeled compact non-JP 10-digit numbers and other group shapes are intentionally not detected to keep false positives low.
- Physical Motorola edge 40 / real-screen OCR / human evaluation / live DeepSeek API billing / Issue #26 acceptance: not executed; not claimed.
- CI status after push must be checked once via `gh pr checks`; pending/failure to be recorded as unresolved without waiting/polling.
