# Phase 15.1 quality-recovery evidence artifacts

These files are fixed evidence for the five Issue #21 Android 15 regressions. Paths are relative to
`engawa/quality/phase15_1/`. No real personal data, signing key, or paid API output is included.

## Before the fix (main `147f6db` / CI `a81a3cb`, run 50588679530)

- `before/ci-android/android-test-results.xml` — CI UTP JUnit XML: 74 tests, 5 failures, 0 errors, 10 skipped
  (59 passed / 5 failed / 10 skipped).
- `before/ci-android/ci-failed-lines.log` — failed Android test lines from GitHub Actions run 50588679530.
- `before/ci-android/issue21-snapshot.json` — Issue #21 body snapshot at audit time.
- `before/jvm-xml/TEST-*.xml` — baseline local JVM run on unmodified `147f6db` working tree: 123 suites / **645**
  tests / 0 failures / 0 errors / 0 skipped.
- `before/sanitizer-probe-before.txt` — deterministic probe compiled against `147f6db` `PrivacySanitizer.java`:
  ordinary 12-digit marker strings glued to words are flagged and redacted as `[REDACTED_ID]`.
- `before/companion-memory-mojibake.txt` — `147f6db` `CompanionMemory.java` lines 625/640 containing literal
  `?` runs instead of Japanese.

## After the fix (branch `fix/phase15-release-reliability`)

- `after/full-android-instrumentation-raw.txt` — UTF-8 conversion of raw `am instrument -w -r` output from the
  dedicated Android 15 emulator (AVD `Phase15QA`, serial `emulator-5580`): 74 tests, 64 passed, 0 failed, 10
  skipped (existing opt-in tests), `Time: 255.017`, `OK (74 tests)`.
- `after/full-android-test-results.xml` / `after/full-android-test-summary.txt` — JUnit XML derived from that raw
  stream (`parse_am_instrument.py` style parser) for diffable test counts; the raw stream is authoritative.
- `after/individual-narrative.txt`, `after/individual-phase11-memory.txt`, `after/individual-store.txt` — each
  `QUALITY_FREEZE.md` reproduction command run separately on a cleared app process on `emulator-5580`.
- `after/kill-restart-phase1.txt` / `after/kill-restart-phase2.txt` — `Phase15DeletionRestartDeviceTest`:
  phase 1 ends with `Process crashed.` (`Runtime.halt(0)`), app pid empty; phase 2 after restart `OK (1 test)`.
- `after/soak-coving-31min-raw.txt`, `after/soak-coving-31min-status.txt`, `after/soak-coving-31min/` —
  dedicated emulator real-time 31-minute `CoViewingProductDeviceTest` soak and its pulled metrics (filled when the
  run completes).
- `after/emulator-Phase15QA-info.txt` — emulator serial/AVD/API/uptime/device list at the time of the targeted runs
  (uptime 795 s, still inside the 12-digit `System.nanoTime()` window that reproduced the CI failure).
- `after/sanitizer-probe-after.txt` — same deterministic probe compiled against the fixed sanitizer.
- `after/jvm-xml/TEST-*.xml`, `after/jvm-summary.json`, `after/lint-summary.txt`, `after/build-summary.txt` —
  final local JVM/lint/assemble/release-compile evidence (filled after the final run).
- `after/audit-privacy-probes/`, `after/runtime-replay/` — adapted 12 privacy probes and 25 fault probes output
  (filled after the probe runs).
