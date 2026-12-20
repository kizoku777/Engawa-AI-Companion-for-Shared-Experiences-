# UX Integration Contract (Stage 4 portable character packs)

This contract defines how the debug-only Stage 4 pack renderer integrates with the existing overlay UI without
adding user-facing settings or changing cognition/memory behavior. It describes what exists in this branch and what
a future UX integration may rely on.

## 1. Shipped defaults

- **Stage 4 + portable pack are OFF by default.** `CharacterAnimationFlags.stage4(store)` requires Debug build +
  `characterAnimationV2` + `characterAnimationStage4`; `portablePack(store)` additionally requires
  `characterAnimationPortablePack`. Release builds always resolve to LEGACY.
- No new preference key is shown in user settings and no new settings screen is added. The three booleans and
  `characterPackId` are existing-style debug `SharedPreferences` keys in `Store.prefs` used only by developer builds.
- `characterPackId` defaults to `"itako"`; invalid characters fall back to `"itako"` in `CharacterAnimationFlags.packId`.
- With flags off (or any load failure), `MuseOverlay` creates `WebpMascot` exactly as before and never attaches a
  portable controller; `WebpMascot.update/draw` take the unchanged legacy path.

## 2. Service hook points (`MuseOverlay` / `WebpMascot`)

- `MuseOverlay` (mascot creation thread, ~line 694): after `new WebpMascot(...)`, if `portablePack(store)` is true it
  calls `PortableCharacterController.create(getAssets(), store)` inside a `try/catch (RuntimeException)` and attaches
  only if non-null. Failure is swallowed so legacy drawing continues.
- `WebpMascot.attachPortable(controller)`: stores the controller and invalidates. Null = legacy.
- `WebpMascot.update(expression, stage, speaking, mouth, amplitude, now)`: if `portable != null`, forwards the same
  semantic inputs to `portable.update(...)` before legacy invalidation logic. The legacy track state is still updated
  as before.
- `WebpMascot.draw(canvas)`: when `portable != null && portable.active()`, calls
  `portable.draw(canvas, getBounds(), now)` and reschedules `tick` at `max(16, frameIntervalMs)` unless saving or
  amplitude is 0; returns without running legacy `track.choose`. Otherwise legacy drawing is untouched (no extra
  branches when controller is null).
- All existing `MuseOverlay` behaviors (touch/drag, lifecycle, saving state, amplitude, speech/mouth signals, privacy,
  interactivity predicate) are unchanged. The pack renderer is purely a replacement for how the mascot bitmap is drawn
  when debug flags are on.

## 3. Input contract to the controller

| Input | Meaning | Behavior |
| --- | --- | --- |
| `expression` | Existing expression token/filename (`idle`, `happy`, `curious.webp`, path-suffixed, etc.) | Lowercased; path prefix and `.webp`/`.png` stripped; resolved direct style → alias → pack `fallback` → pack `default`. Unknown tokens never throw. |
| `stage` | Existing life/stage token | Stored for diagnostics; does not switch packs or mutate memory/life state. |
| `speaking`, `mouth` | Existing speech signal (`talk_small`/`talk_large`/other) | `talkOpen` level set (0.55/0.9/0.75 × clamped amplitude) when speaking, else 0; mouth opening never drops below `speech·9.5` while speaking (lip-sync protection). |
| `amplitude` | Existing mascot display amplitude | Clamped 0..1.2; drives emotion power (soft-clamped >1.0 in Stage 4) and talk scale. |
| `now` | `SystemClock.elapsedRealtime()` milliseconds, or draw time in ms | `dt` clamped 0.001..0.05 s so pauses/background jumps cannot destabilize springs; first frame initializes `lastStepMs`. |
| `onAction(actionId, variation, now)` | Semantic legacy action id (53 vocabulary) | Resolves through pack `motions.json` + fallback chain; applies pack-defined motion envelope to the shared rig; returns false only if no resolution exists (valid packs never have unresolved defaults). |

Rendering contract:

- `draw(canvas, bounds, now)` draws into `bounds` (translation applied; aspect preserved inside bounds), always
  restores the canvas save count, and never throws to the UI: runtime exceptions increment `renderFailures()` and
  leave the frame to the caller/next tick.
- `frameIntervalMs()` returns `33` ms when low power or `maxFps <= 30`, else `16` ms (the 16/33 ms clamp is applied by
  `WebpMascot` scheduling).
- `rig().setLowPower(true)` reduces secondary motion gain inside the renderer (`lowPowerFactor = 0.55` for ears);
  callers may forward the existing power-saving state via `setLowPower`.

## 4. Pack swap and bubble anchor contract

- Debug pack switching uses `PortableCharacterController.switchPack(packId)`:
  - success: `pack`, `renderer`, `canvasAdapter` are replaced, rig resets (`resetAll`), `stage4Mode=true`, pack spring
    coefficients re-applied, expression resets to pack default; diagnostic `packId()` / `selectedPackId()` update;
  - failure: returns false, keeps the last-good pack and renderer untouched, records `lastError()` (stable code) and
    `lastErrorPackId()`.
- Pack failure at service creation falls back to `itako`; if that fails too, `create` returns null and
  `MuseOverlay` never attaches, so the legacy path remains authoritative.
- **Bubble anchor**: each pack defines `rig.json -> bubbleAnchor` normalized 0..1 (Itako `(0.58, 0.26)`, Aurora
  `(0.5, 0.085)`). `Stage4CharacterRenderer.bubbleAnchorX()/bubbleAnchorY()` and
  `PortableCharacterController.bubbleAnchorX()/bubbleAnchorY()` expose it. This branch does not re-layout the
  existing speech bubble UI; a future UX integration may read these values when Stage 4 is active (keep legacy bubble
  positions unchanged when flags are off). No character-specific bubble coordinate is hard-coded in Java.
- **Swap isolation**: pack swaps touch only visual/render objects and animation state. They do not read/write Store
  tables, memory/history, personality, narrative, API settings, consent or lifecycle state. A conversation in progress
  keeps its history/memory and the next frame simply uses the new pack's art/rig/mappings.

## 5. Observable diagnostics (developer only)

- `PortableCharacterController`: `active()`, `packId()`, `selectedPackId()`, `lastError()`, `lastErrorPackId()`,
  `frames()`, `renderFailures()`, `maxFps()`, `lowPower()`, `bubbleAnchorX/Y()`, `rig()`.
- `Stage4CharacterRenderer.telemetry()` (after each render): `trianglesChecked`, `inversions`, `triangleDrawCalls`,
  `meshCells`, `earMeshes`, `bangsPasses`, `baseDraws`, `featurePasses`, `mouthDraws`, `humorAccents`, `minAreaRatio`,
  `maxAreaRatio`, `footAnchorX/Y`, `maxFootDriftPx`, `packId`, `stage4Mode`, `expression`.
- No diagnostics are sent off-device; no new log files are created by the pack layer.

## 6. Failure UX

| Situation | User-visible behavior |
| --- | --- |
| Flags off (default), any build | Unchanged legacy character; no pack code loaded or validated |
| Flags on, requested pack invalid/missing | Try bundled `itako`; if valid, render it; otherwise legacy character (no crash, no dialog) |
| Flags on, runtime `switchPack` failure | Last-good pack keeps rendering; `lastError` code available to debug tooling |
| Corrupt/missing texture during decode | `AndroidCharacterCanvas.bitmapFailures++`; region/triangle draw is skipped for that texture; rest continues; no crash |
| Renderer exception | Frame skipped, `renderFailures++`, canvas restored; next tick retries; legacy fallback remains available by disabling flags |
| Release build | Always LEGACY; Stage 4/portable flags are false even if prefs were set |

## 7. Compatibility promises

- Existing 53 semantic action IDs remain valid inputs; packs may map some through fallbacks.
- Existing expressions (`idle`, `happy`, `curious`, `surprise`, `sad`, `relaxed`, `sleep`, `blink`, `tear`, `worry`,
  etc.) keep working; packs may alias/fallback them.
- No change to existing ZIP character import (`CharacterZip` path) or life/animation settings screens; the bundled
  pack system is separate and debug-gated.
- No new permissions, services, receivers, intents, analytics, network calls, or paid APIs.
