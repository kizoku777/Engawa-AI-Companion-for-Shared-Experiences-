# Cycle 1 Agent 3 verification (ChatPanel local-save consent propagation)

- Date: 2026-12-21
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Base branch in worktree: `t3/prevent-chat-memory-leaks` at `5289e46` (integration candidate)
- Paid API calls: 0
- External services / new dependencies: none
- GPU / Colab: none used (CPU-only Gradle/JVM verification)
- New voice output development: none

## Change summary

- `ChatPanel.send()` passes `save.isChecked()` (local "会話を残す" switch) through `MuseOverlay.userText(message, localSave)`.
- `MuseOverlay.userText(String, boolean)` forwards the local switch to `AutonomyHost.userSaid(observation, localSave)`. The legacy single-argument overload is fail-closed (`false`).
- `AutonomyHost` records the per-turn ChatPanel consent. ChatPanel-originated turns never use the automatic user-turn memory writer:
  - local save OFF: zero `CompanionMemory.observeTurn`/`remember`, zero episodic DB rows, zero promptContext leakage even with global `history=true` (and opt-in canonical/Phase17 user writes are skipped).
  - local save ON: the single write path stays ChatPanel's explicit APIs (`observeTurnExplicit`/`rememberExplicit`), so global `history=true` cannot duplicate the user utterance or chat rows.
- Non-ChatPanel `AutonomyHost.userSaid(Observation)` and observation/spontaneous paths keep the existing `history`/`narrativeMemory` consent contract unchanged.
- `MemoryConsentRetentionTest` keeps all 9 existing pure contracts and adds 2 JVM tests (4-combination automatic-write gate + explicit source/API wiring).
- `ChatPanelConsentDeviceTest` added for the Android instrumentation matrix (`ChatPanel -> MuseOverlay.userText -> AutonomyHost.userSaid -> CompanionMemory`) with OFF/OFF, OFF/ON, ON/OFF, ON/ON counts, promptContext non-leak, global history invariance, and an isolated 127.0.0.1 loopback chat stub (no external/paid API).

## Commands and results

1. Baseline targeted JVM test (before edits):
   - `gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests "dev.muse.plus.MemoryConsentRetentionTest"`
   - BUILD SUCCESSFUL; `MemoryConsentRetentionTest`: 9 tests / 0 failures / 0 errors / 0 skipped
2. Targeted JVM tests (after edits):
   - `gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.MemoryConsentRetentionTest --tests dev.muse.plus.AutonomyBridgeTest --tests dev.muse.plus.AutonomyScenarioTest --tests dev.muse.plus.AutonomyStateTest --tests dev.muse.plus.AutonomyCostTest --tests dev.muse.plus.AutonomyParityTest`
   - BUILD SUCCESSFUL; `MemoryConsentRetentionTest` 11/0 failures, `AutonomyBridgeTest` 7/0, `AutonomyCostTest` 1/0, `AutonomyParityTest` 4/0, `AutonomyScenarioTest` 9/0, `AutonomyStateTest` 4/0 (36 tests total, 0 failures/errors/skipped).
3. Full JVM regression (after edits):
   - `gradlew.bat --offline --no-daemon :app:testDebugUnitTest`
   - BUILD SUCCESSFUL; 152 suites / 829 tests / 0 failures / 0 errors / 0 skipped.
4. Android instrumentation test compilation (compile only, NOT executed):
   - `gradlew.bat --offline --no-daemon :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL.
5. Release Java compilation:
   - `gradlew.bat --offline --no-daemon :app:compileReleaseJavaWithJavac`
   - BUILD SUCCESSFUL.

## Not executed / unresolved

- Android emulator/device was not used and `connectedDebugAndroidTest` was not run. `ChatPanelConsentDeviceTest` and `ObservationRetentionDeviceTest` compiled only.
- The four-combination device counts (0/0/ON-explicit/ON-explicit, no ON/ON duplication) are asserted by the new instrumentation test but remain to be executed on a physical device/isolated emulator gate. Local JVM contract verification covers the pure consent decision and wiring only, not SQLite device counts.
- On-device `ChatPanelConsentDeviceTest` relies on starting `MuseOverlay` with overlay permission and a localhost loopback SSE chat response; it must be run in the project's instrumentation gate to obtain device counts.
- Pre-existing `AutonomyHost` engine narrative state (`autonomy:v3`) still uses `store.flag("history")` via `retention(store)`; the issue scope fixed `CompanionMemory` automatic `observeTurn`/`remember`, episodic DB and promptContext paths. Any stricter policy for engine-internal state should be reviewed separately.
- Worktree test execution caused unrelated generated quality files to change transiently; those were restored to HEAD and are not part of this commit.
