# Comprehensive UX Evaluation Report (Phase 7)

## 1. Evaluation Integrity Policy

1. **AI Inspection ≠ Human Evaluation**: Technical checks and visual defect inspections performed by the engineering agent are explicitly labeled **AI / Automated Engineering Check**. Subjective aesthetic/attachment scores require real humans using [`HUMAN_AB_EVALUATION.html`](HUMAN_AB_EVALUATION.html) and are currently marked **PENDING HUMAN EVALUATION (`n = 0`)**.
2. **Android Emulator ≠ Physical Hardware**: All Android runtime numbers below come from **Android 15 Emulator (`MuseCI10`, 1080×2400 @ 420dpi, SwiftShader)**. Physical **Motorola edge 40** numbers are explicitly marked **NOT MEASURED**.
3. **Host JVM ≠ Android Canvas**: Pure physics/rig benchmarks on Windows JVM are reported in their own column and never conflated with Android frame rendering.

## 2. 10-Scenario Real-Render Verification Matrix (Android 15)

Executed automatically via `CharacterExperienceTenScenariosDeviceTest` (PASSED in `27.184s`):

| # | Scenario | Screenshot Evidence | Technical Verification (Automated / AI Visual Check) | Human A/B Evaluation |
|---|---|---|---|---|
| 1 | First-launch onboarding (Steps 1, 3 preview, 5 privacy) | `SCENARIO_SCREENSHOTS/sc01a_onboarding_welcome.png`, `sc01b_onboarding_preview.png`, `sc01c_onboarding_privacy.png` | **PASS**: 6-step flow renders cleanly; Skip works; live Step 3 reaction visible; separate screen/audio/cloud consent toggles OFF by default | Pending (`HUMAN_AB_EVALUATION.html` Pair 3) |
| 2 | Morning Veranda | `SCENARIO_SCREENSHOTS/sc02_morning_veranda.png` | **PASS**: 若葉と生成り palette, sunlit cherry garden, one-time non-blocking tap coachmark, bottom 5 tabs intact | Pending (`HUMAN_AB_EVALUATION.html` Pair 1) |
| 3 | Game loss → comeback win | `SCENARIO_SCREENSHOTS/sc03a_game_loss.png`, `sc03b_game_comeback_win.png` | **PASS**: Distinct Sad → Joy bubble styles & cues (`♪ わくわく`), Day Sky palette synced | Pending |
| 4 | Anime tense foreshadowing | `SCENARIO_SCREENSHOTS/sc04_anime_tense_insight.png` | **PASS**: Autumn evening theme + `✦ 考察` bubble, no internal LLM reasoning leaked | Pending |
| 5 | Quiet reading company | `SCENARIO_SCREENSHOTS/sc05_reading_rain_quiet.png` | **PASS**: Day Sakura + rain streaks, speech bubble cleanly hidden so reading is undisturbed | Pending |
| 6 | Study encouragement | `SCENARIO_SCREENSHOTS/sc06_study_encouragement.png` | **PASS**: Winter clear sky + calm recall/encouragement tone | Pending |
| 7 | Non-verbal humor & silent tsukkomi (Stage 4 Mesh Rig) | `SCENARIO_SCREENSHOTS/sc07_humor_stage4_mesh_itako.png` | **PASS**: Real Android `Canvas.drawBitmapMesh` on Itako (`6.486 ms` mean), half-lidded side-eye + `> ちょっと！` bubble, **0 visible back-hair seam** (`S4-RES-01` resolved) | Pending (`HUMAN_AB_EVALUATION.html` Pair 4) |
| 8 | Night rest / sleep | `SCENARIO_SCREENSHOTS/sc08_night_rest.png` | **PASS**: 月夜と藤色 dark palette, moon & starry sky, glare-free dark bubble & bottom tabs, character reading peacefully | Pending (`HUMAN_AB_EVALUATION.html` Pair 2) |
| 9 | Portable character pack swap (Hikari CC0) | `SCENARIO_SCREENSHOTS/sc09_portable_swap_hikari.png` | **PASS**: Live swap to 640×800 1:3.2 ear-free CC0 Hikari without touching `MuseOverlay`/`CompanionPolicy`; grounded cleanly on veranda | Pending (`HUMAN_AB_EVALUATION.html` Pair 5) |
| 10 | Emergency stop / interrupt / rollback | `SCENARIO_SCREENSHOTS/sc10_stop_interrupt_resume.png` | **PASS**: Immediate stop + instant rollback from Hikari back to legacy Itako WebP + `▲ お知らせ` confirmation | Pending |

## 3. Evaluation Criteria Coverage

| Criterion | Automated / Technical Evidence | Human Evaluation Status |
|---|---|---|
| Visual appeal & character attachment | Real Android 15 renders + 3 animated demo GIFs (`DEMO_MEDIA/*.gif`) | **Pending human scoring** (`HUMAN_AB_EVALUATION.html`) |
| Expression readability | High-contrast icons + 11 bubble styles + Stage 4 eyelids (`sc03a..sc08`) | **Pending human scoring** (note: 3 humor poses flagged for future original art) |
| Animation naturalness | Peak jerk `< 45,000` across 53 actions, `0.0 px` foot drift, `0` inverted mesh triangles | **Pending human scoring** |
| Dialogue non-intrusiveness | Reading-time dismiss, quiet mode (`sc05`), dedupe, immediate emergency clear (`sc10`) | **Pending human scoring** |
| Ease of understanding & first-launch friction | 0 mandatory fields, 1-tap skip, live Step 3 preview, separate consents | **Pending human timing trial** |
| Rendering FPS, memory, low-power | Measured on Host JVM & Android 15 Emulator (see `PERFORMANCE_REPORT.md`) | Hardware Motorola edge 40 **Not measured** |

## 4. How to Run the Human A/B Study

Open [`HUMAN_AB_EVALUATION.html`](HUMAN_AB_EVALUATION.html) locally in any desktop/mobile browser (works completely offline). Keep **Blind Mode** enabled, complete all 5 pairs, and click **評価結果をJSON出力** to save `engawa_human_ab_<evaluatorId>.json`.
