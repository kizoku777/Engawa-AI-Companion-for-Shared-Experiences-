# Before vs. After Visual & Functional Comparison

- **Before Baseline**: `origin/main` @ `0aef4e9` (verified baseline captures in `BEFORE_SCREENSHOTS/`)
- **After Branch**: `feature/character-experience-and-portable-animation` (verified Android 15 captures in `SCENARIO_SCREENSHOTS/` and `DEMO_MEDIA/`)
- **Combined 8-Tile Contact Sheet**: [`DEMO_MEDIA/before_after_and_swap_sheet.png`](DEMO_MEDIA/before_after_and_swap_sheet.png)
- **Animated Walkthrough GIFs**:
  - [`DEMO_MEDIA/demo1_ten_scenarios.gif`](DEMO_MEDIA/demo1_ten_scenarios.gif)
  - [`DEMO_MEDIA/demo2_portable_character_swap.gif`](DEMO_MEDIA/demo2_portable_character_swap.gif)
  - [`DEMO_MEDIA/demo3_veranda_and_humor.gif`](DEMO_MEDIA/demo3_veranda_and_humor.gif)
- **Local Blind Human A/B Evaluation Page**: [`HUMAN_AB_EVALUATION.html`](HUMAN_AB_EVALUATION.html)

## Side-by-Side Summary

| Dimension | Before (`origin/main 0aef4e9`) | After (`feature/character-experience-and-portable-animation`) | Evidence |
|---|---|---|---|
| **Animation Engine** | Legacy WebP frames only; no independent eye/brow/ear/hair/torso rig channels | Legacy WebP **preserved as default ON** + Developer opt-in **Stage 4 Portable Mesh Rig** (`Canvas.drawBitmapMesh`, `0.0 px` foot drift, jerk `< 45,000`, feathered `S4-RES-01` back-hair seam fix, `6.486 ms` Android 15 mean) | `SCENARIO_SCREENSHOTS/sc07_humor_stage4_mesh_itako.png` |
| **Character Portability** | Tohoku Itako assets hardcoded in app | Zero hardcoded character geometry in engine; `manifest.json` + JSON Schema + CLI & runtime validators + live verified swap to **Hikari Minimal (640×800, 1:3.2, ear-free, CC0)** | `SCENARIO_SCREENSHOTS/sc09_portable_swap_hikari.png` |
| **Veranda Environment** | Static veranda visuals with limited time cohesion | Continuous single veranda across Morning / Day Sky / Day Sakura / Evening / Night / Rain / 4 Seasons + Issue #5 §8.2 palettes | `BEFORE_SCREENSHOTS/before_01_veranda_morning.png` vs `SCENARIO_SCREENSHOTS/sc02_morning_veranda.png` |
| **Night Readability** | Light/dark contrast inconsistencies at night | Harmonized 月夜と藤色 (`#222532` / `#303442` / `#AD9FCB`) across veranda, bubbles, Settings, Profile, and bottom 5-tab bar | `BEFORE_SCREENSHOTS/before_04_veranda_night.png` vs `SCENARIO_SCREENSHOTS/sc08_night_rest.png` |
| **First-Launch Onboarding** | No guided welcome; privacy & API setup scattered in Settings | 6-step companion welcome with live Step 3 reaction preview, optional profile/API (usable offline), separate screen/audio/cloud consents, 1-tap skip & interrupt/resume | `BEFORE_SCREENSHOTS/before_11_settings_tab.png` vs `SCENARIO_SCREENSHOTS/sc01a_onboarding_welcome.png`, `sc01b`, `sc01c` |
| **Speech Bubbles & Humor** | Flat single-style bubble; no non-verbal humor choreography | 11 accessible emotion styles (accent bar + symbol cue + reading-time dismiss + expand/history) + 10 choreographed non-verbal humor expressions + Stage 12 read-only adapter | `BEFORE_SCREENSHOTS/before_06_veranda_bubble.png` vs `SCENARIO_SCREENSHOTS/sc03b`, `sc04`, `sc07` |
| **Emergency Stop & Rollback** | Stop gate existed; no portable character rollback | Immediate emergency stop clears bubbles/delayed speech AND `Veranda.rollbackToLegacyArt()` restores legacy WebP Itako cleanly in 1 call | `SCENARIO_SCREENSHOTS/sc10_stop_interrupt_resume.png` |

> **Note**: Real human preference scores across these pairs have **not** been collected yet; use [`HUMAN_AB_EVALUATION.html`](HUMAN_AB_EVALUATION.html) to run blind human A/B evaluation.
