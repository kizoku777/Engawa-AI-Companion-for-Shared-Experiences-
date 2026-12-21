# PrivacySanitizer non-JP / dotted phone detection verification

- Task: cycle 1 / owner Agent 3 (assignment 2 of 3), priority P1, issue unnumbered
- Branch: `t3/sanitize-phone-detection`
- Base: `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc` (branch also contains Cycle 4 integration candidate commits, head before this work = `470708d`)
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback/switch)
- Environment: OpenJDK 17.0.20.1 (Microsoft), Android SDK via `%LOCALAPPDATA%\Android\Sdk`, Gradle `--offline --no-daemon`
- Paid API calls: 0; GPU: none (CPU-only JVM); Android emulator/real device: not used; new dependencies: 0; real PII: none

## Changes

- `engawa/app/src/main/java/dev/engawa/policy/PrivacySanitizer.java`
  - Added non-JP 3-3-4 local phone shapes: hyphen/space grouped (`415-555-2671`, `415 555 2671`) and parenthesized area code (`(415) 555-2671`), validated as 10 digits with 1-9 first digit.
  - Added dotted phone detector constrained to exactly three groups with strict dot boundaries: zero-leading local (`090.1234.5678`, 10-11 digits) and non-JP 3.3.4 (`415.555.2671`, 10 digits). Decimals, dotted dates, IPv4, versions and timestamps do not match.
  - Added label-gated compact non-JP 10-digit detection (`tel`/`phone`/`call`/`mobile`/`cell`/`telephone`/`電話`/`電話番号`/`携帯`/`携帯電話`/`連絡先` before or after the number, not crossing markers or digits). Unlabeled compact 10-digit numbers stay untouched.
  - Preserved existing JP domestic, full-width via NFKC, `+` international, PAN/card-after-phone, MyNumber, OTP overlaps and priorities.
- `engawa/app/src/test/java/dev/engawa/policy/PrivacySanitizerTest.java`
  - Added positive regression asserting kind `PHONE`, redaction marker, idempotence and marker-only non-detection for non-JP hyphen/paren/space/dot, JP dot, labeled compact and full-width forms.
  - Added negative regression for decimals, dates, IPv4, versions, timestamps, scores, plain grouped numbers, unlabeled compact 10-digit numbers and marker safety.
- `engawa/app/src/test/resources/privacy/synthetic_vectors.json`
  - Added 7 positive PHONE vectors and 9 negative vectors; no existing vector removed or edited.

## Before/after probe (pure JVM, synthetic inputs only)

Baseline was measured on the unmodified tree with compiled `PrivacySanitizer` before edits.

| Input | Baseline | After |
| --- | --- | --- |
| `415-555-2671` | not detected / unchanged | PHONE -> `[REDACTED_PHONE]` |
| `(415) 555-2671` | not detected / unchanged | PHONE -> `[REDACTED_PHONE]` |
| `090.1234.5678` | not detected / unchanged | PHONE -> `[REDACTED_PHONE]` |
| `415.555.2671` | not detected / unchanged | PHONE -> `[REDACTED_PHONE]` |
| `tel 4155552671` | not detected / unchanged | PHONE -> `tel [REDACTED_PHONE]` |
| `0.1234567890` | unchanged | unchanged |
| `3.141592653589793` | unchanged | unchanged |
| `2026.12.20` | unchanged | unchanged |
| `20261220` | unchanged | unchanged |
| `192.168.0.1` | unchanged | unchanged |
| `version 1.2.3` | unchanged | unchanged |
| `turn:1734567890123456789` | unchanged | unchanged |
| `score: 12 - 7` | unchanged | unchanged |
| `10 20 30 40 50` | unchanged | unchanged |
| `4155552671` (unlabeled) | unchanged | unchanged |

Synthetic benchmark (`app/build/phase15/privacy_benchmark.json`):
- Baseline: positives 46, negatives 30, detected 46, detection_rate 1.0, false_positives 0, mean_ms 2.5492, p95_ms 3.6893.
- After: positives 53, negatives 39, detected 53, detection_rate 1.0, false_positives 0, mean_ms 4.8139, p95_ms 6.172, max_ms 9.145 (2000 runs, sample corpus 1880 chars).
- Limits: synthetic corpus only, not real-device/real-data evaluation; latency is JVM local microbenchmark and varies per run (still far below the 25 ms contract).

## Tests

1. Targeted baseline before edits:
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests "dev.engawa.policy.PrivacySanitizerTest"`
   - `PrivacySanitizerTest`: 10 tests, 0 failures, 0 errors, 0 skipped.
2. After edits, related JVM tests:
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests "dev.engawa.policy.PrivacySanitizerTest" --tests "dev.muse.plus.Phase15PrivacyIntegrationTest" --tests "dev.muse.plus.RulesTest" --rerun-tasks`
   - `PrivacySanitizerTest` 12/12, `Phase15PrivacyIntegrationTest` 6/6, `RulesTest` 18/18 (total 36 tests, 0 failures, 0 errors, 0 skipped).
3. Full JVM regression after edits:
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --rerun-tasks`
   - 153 suites / 854 tests / 0 failures / 0 errors / 0 skipped (baseline full suite was 852; +2 new tests). Test side-effect changes to unrelated quality score files were reverted and not committed.
4. `git diff --check`: clean (exit 0).

## Unresolved / handoff

- Android instrumentation execution (`connectedDebugAndroidTest`) was not run (emulator prohibited for this task; no device available). JVM tests cover the sanitizer contract; no Android-only production path changed.
- Real-device/real-data evaluation and integration merge remain for the integration owner.
