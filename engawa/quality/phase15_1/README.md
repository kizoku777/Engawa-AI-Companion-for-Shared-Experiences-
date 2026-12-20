# Phase 15.1 quality-recovery evidence artifacts

Fixed evidence for the five Issue #21 Android 15 regressions. Paths are relative to `engawa/quality/phase15_1/`.
No real personal data, release signing key, or paid API output is included. The temporary disposable keys used by
the local upgrade check existed only in a temp directory and were deleted.

## Before the fix (main `147f6db` / CI `a81a3cb`, run 50588679530)

- `before/ci-android/android-test-results.xml` — CI UTP JUnit XML: 74 tests, 5 failures, 0 errors, 10 skipped
  (59 passed / 5 failed / 10 skipped).
- `before/ci-android/ci-failed-lines.log` — failed Android test lines from GitHub Actions run 50588679530.
- `before/ci-android/issue21-snapshot.json` — Issue #21 body snapshot at audit time.
- `before/jvm-xml/TEST-*.xml` — baseline local JVM run on unmodified `147f6db` working tree: 123 suites / **645**
  tests / 0 failures / 0 errors / 0 skipped.
- `before/sanitizer-probe-before.txt` — deterministic probe compiled against `147f6db` `PrivacySanitizer.java`:
  ordinary 12-digit marker strings glued to Japanese words were flagged and redacted as `[REDACTED_ID]`.
- `before/companion-memory-mojibake.txt` — `147f6db` `CompanionMemory.java` lines 625/640 with literal `?` runs.

## After the fix (branch `fix/phase15-release-reliability`, fix commit `39e8cb0`)

- `after/full-android-instrumentation-raw.txt` — UTF-8 conversion of raw `am instrument -w -r` output from the
  dedicated Android 15 emulator (isolated AVD `Phase15QA`, serial `emulator-5580`, API 35): 74 tests,
  64 passed, 0 failed, 10 skipped (same existing opt-in skips), `Time: 255.017`, `OK (74 tests)`.
- `after/full-android-test-results.xml` / `after/full-android-test-summary.txt` — JUnit XML derived from that raw
  stream for diffing; raw stream is authoritative and CI after merge will produce UTP XML.
- `after/individual-narrative.txt`, `after/individual-phase11-memory.txt`, `after/individual-store.txt` — each
  `QUALITY_FREEZE.md` reproduction command run separately on a cleared app process on `emulator-5580` (uptime 795 s,
  inside the 12-digit `System.nanoTime()` window): `OK (1 test)`, `OK (1 test)`, `OK (4 tests)`.
- `after/kill-restart-phase1.txt` / `after/kill-restart-phase2.txt` — `Phase15DeletionRestartDeviceTest`:
  phase 1 `Process crashed.` with empty pid (`Runtime.halt(0)`); phase 2 after restart `OK (1 test)`.
- `after/soak-coving-31min-status.txt`, `after/soak-coving-31min-raw.txt`,
  `after/soak-coving-31min/engawa-phase7/` — dedicated emulator real-time 31-minute `CoViewingProductDeviceTest`
  (offline counting model): `OK (1 test)`, `Time: 1,860.529`, elapsed 1,860,002 ms, 620 frames/decisions,
  `modelRequests=44`, `actualApiCalls=0`, `engineMeanMs=3.7371`, PSS 35,539→37,342 kB, Java 2,776→3,720 kB,
  native 6,213→6,751 kB; `coving_progress` for all 31 minutes and `coving_final`.
- `after/upgrade-check.log`, `after/upgrade-051-seed/`, `after/upgrade-051-old-test-build.log` — CI-equivalent
  `ci/prepare-upgrade.sh` + `ci/check-upgrade.sh` check on `emulator-5580` using a temporary disposable key:
  published v0.5.1-preview APK SHA-256 verified (`09940282…`), 0.5.1 source `1bf2881` + `SeedFrom051` exported
  6 memories, other-key 0.6 rejected (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`), same-key in-place update
  `updatedOver051` OK, force-stop `restartedAfterForceStop` OK, fresh install + 0.5.1 JSON import
  `reinstalledAndImported051Export` OK (6 restored, no duplicates). Release signing key remains owner-blocked.
- `after/emulator-Phase15QA-info.txt` — emulator serial/AVD/API/uptime/device list at targeted runs (uptime 795 s;
  other sessions' `emulator-5554` and `emulator-5584` untouched).
- `after/sanitizer-probe-after.txt` — same deterministic probe compiled against the fixed sanitizer: glued ordinary
  markers preserved; standalone/separated/labelled MyNumber still `FLAG [REDACTED_ID]`.
- `after/jvm-xml/TEST-*.xml`, `after/jvm-summary.json` — final JVM run: 123 suites / **647 tests** / 0 failures /
  0 errors / 0 skipped (645 preserved + 2 new regression tests).
- `after/lint-summary.txt`, `after/build-summary.txt`, `after/apk-audit.txt` — lint 0 errors / 40 warnings;
  `BUILD SUCCESSFUL in 6m 30s`; debug APK 108,903,301 bytes SHA-256
  `086cd46b2e720b9da4f7dc66a263f5ca94426a2621a01e73c719584a1e7b8ea4`; AndroidTest APK 1,862,208 bytes;
  `compileReleaseJavaWithJavac` success; APK entry audit (704 entries, no research/portable/fixture/test entries).
- `after/audit-privacy-probes/` — adapted independent audit privacy probes at ref `39e8cb0`: 12 tests / 0 failures
  / 0 errors (118.7 s).
- `after/runtime-replay/` — runtime reliability replay at ref `39e8cb0`: 28 tests / 0 failures / 0 errors
  (121.3 s); `FAULT_INJECTION_RESULTS.json` total=25 pass=25 fail=0, MEM-02/MEM-03 PASS; 24h/72h virtual runs
  safety violations 0; paid/external API calls 0.
