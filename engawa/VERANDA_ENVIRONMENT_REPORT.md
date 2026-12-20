# Veranda Environment & Time-Theme Report (Phase 3)

## 1. Design Continuity (Issue #5 §2, §8, §10)

- **Single Home, Single Garden**: All time slots, seasons, and weather states preserve the exact same wooden veranda, shoji frame, cushion, tea tray, garden stepping stones, pond, trees, and distant horizon (`assets/veranda/*` reused without destructive replacement).
- **Zero Relocation Effect**: Changing from morning to evening or night never teleports the character to a different room or location.

## 2. Time-Linked Lighting & Adopted Issue #5 §8.2 Palette

Implemented in `TimeTheme.java` and `VerandaEnvironment.java`, synchronized automatically with `VerandaScene.java`, `Veranda.java`, `Ui.java`, `UsageChart.java`, `Composer.java`, and `MainActivity.java`:

| Slot | Local Hours | Theme Name | Background | Card | Accent | Visual Verification |
|---|---|---|---|---|---|---|
| `MORNING` | 06:00–10:00 | 若葉と生成り | `#F4F0E7` | `#FFFDF7` | `#829B7C` | `SCENARIO_SCREENSHOTS/sc02_morning_veranda.png` |
| `DAY_SKY` | 10:00–16:00 (50% daily) | 空色と白雲 | `#ECF3F7` | `#FBFDFF` | `#7C9FB5` | `SCENARIO_SCREENSHOTS/sc03b_game_comeback_win.png` |
| `DAY_SAKURA` | 10:00–16:00 (50% daily) | 桜と白磁 | `#FAF1F0` | `#FFFBF9` | `#BB8993` | `SCENARIO_SCREENSHOTS/sc05_reading_rain_quiet.png` |
| `EVENING` | 16:00–19:00 | 蜂蜜と木漏れ日 | `#F5EADC` | `#FFFAEF` | `#B48D58` | `SCENARIO_SCREENSHOTS/sc04_anime_tense_insight.png` |
| `NIGHT` | 19:00–06:00 | 月夜と藤色 | `#222532` | `#303442` | `#AD9FCB` | `SCENARIO_SCREENSHOTS/sc08_night_rest.png` |

- **Deterministic Daily Day-Theme Seed**: `DAY_SKY` vs `DAY_SAKURA` is chosen once per local calendar date (`LocalDate` hash). Restarting, switching tabs, or resuming on the same day never re-rolls the theme (`ImmersiveVerandaUxTest`).
- **Night Comfort**: Bottom 5-tab bar, speech bubbles, Settings switches/checkboxes, and Profile cards dynamically resolve `Ui.textColor()` / `Ui.surface()` / `Ui.accentSoft()` so night glare is suppressed while preserving contrast.

## 3. Weather, Seasons, and Living Presence

- **Weather (App-Internal, 0 Network / 0 Location APIs)**: Deterministic multi-hour weather windows (`CLEAR`, `BREEZY`, `CLOUDY`, `RAIN`, `AFTER_RAIN`) — never re-rolled on tab switch or chat turns.
  - Gentle drifting clouds, subtle foliage/wind sway, slanted rain streaks, eaves droplets, pond ripples, komorebi dappled sunlight, and warm teacup steam in cool morning/night scenes.
- **Seasonal Layers**: `SPRING` (cherry petals), `SUMMER` (rich sunlit canopy & clouds), `AUTUMN` (warm amber foliage & falling maple leaves, visible in `sc04`), `WINTER` (crisp clear air & subtle frost light, visible in `sc06` and `sc08`).
- **Daily-Life Activities**: Integrates cleanly with existing tea, reading (`sc08_night_rest.png`), resting, and sleep behaviors without competing for attention.

## 4. Power & Lifecycle Efficiency

- **Independent Lightweight Rendering**: Static base artwork + small procedural overlay layers; frame rate decoupled from character animation loop.
- **Zero Background Drain**: `VerandaScene.onVisibilityChanged` and `onDetachedFromWindow` immediately cancel frame callbacks; resuming re-syncs smoothly to current local time and environment state.
- **Low-Power Degradation**: When battery-saver / low-power mode is active, particle density and animation cadence drop automatically.
- **Zero External API Calls**: 100% on-device procedural rendering.
