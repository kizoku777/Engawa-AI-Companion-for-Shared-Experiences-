# Non-Verbal Humor Expression & Stage 12 Contract Report (Phase 6)

## 1. Scope Boundary

- **In Scope**: Physical/facial choreography, timing beats (pre-beat → main beat → afterglow), Stage 4 rig execution, and a read-only adapter contract (`NonverbalHumorContract.java`) ready to receive Stage 12 humor signals.
- **Strictly Out of Scope**: Humor trigger decisions, joke generation, or policy modeling (owned by `research/stage12-japanese-humor`). This branch implements **zero** humor decision policies and makes **0 paid API calls**.

## 2. All 10 Non-Verbal Humor Expressions (`NonverbalHumorContract.Expression`)

Every expression models the **before → peak → afterglow** arc rather than a static face swap:

| # | Enum ID | Japanese Name | Pre-Beat | Main Beat | Afterglow | Dedicated New Original Artwork Needed? |
|---|---|---|---|---|---|---|
| 1 | `EXASPERATED` | 呆れ顔 | Subtle sigh & gaze drift (`180 ms`) | Half-lidded eye droop + slight head tilt (`900 ms`) | Soft recovery blink (`450 ms`) | No (well-supported by Stage 4 eyes/brows + `sad`/`relaxed` blend) |
| 2 | `HALF_EYE` | 半目 | Micro pause (`120 ms`) | Flat half-lidded stare (`850 ms`) | Slow neutral return (`400 ms`) | No (cleanly rendered via Stage 4 procedural eyelids; verified in `sc07`) |
| 3 | `WRY_SMILE` | 苦笑 | Tiny sweat/tilt hesitation (`160 ms`) | Asymmetric slight smile + gentle nod (`800 ms`) | Warm softening (`500 ms`) | No (supported by rig tilt + soft smile) |
| 4 | `SMUG_PROUD` | 得意げな顔 | Chin-up anticipation (`150 ms`) | Puff-up bob + lifted brows (`950 ms`) | Satisfied grin linger (`600 ms`) | **YES** — dedicated smug/triumphant mouth & eye illustration recommended |
| 5 | `SURPRISE_TO_LAUGH` | 驚きから笑いへの変化 | Sharp startle ear/brow pop (`220 ms`) | Double-beat transition into shoulder laugh (`1,100 ms`) | Happy chuckle residual (`700 ms`) | No (two-stage rig transition between `surprise` and `laugh` works smoothly) |
| 6 | `SILENT_TSUKKOMI` | 無言のツッコミ | Freeze beat (`240 ms`) | Side-eye glance + crisp head tilt (`900 ms`) | Quiet wry return (`450 ms`) | **YES** — dedicated sharp side-eye / deadpan brow asset will elevate clarity beyond procedural eyelids |
| 7 | `BRIEF_SILENCE` | 一瞬の沈黙 | Blink freeze (`320 ms`) | Stillness + micro gaze shift (`750 ms`) | Gentle exhale (`400 ms`) | No (timing & stillness are natively rig-driven) |
| 8 | `SHY_COVERUP` | 照れ隠し | Quick blush onset (`140 ms`) | Look-away head turn + ear droop (`850 ms`) | Shy peek back (`650 ms`) | **YES** — dedicated hand-near-cheek / shy cover pose needed (mesh warp must not fake missing hand pose) |
| 9 | `EXPECT_LETDOWN` | 期待と落胆 | Forward eager lean (`300 ms`) | Slumped bob + drooping ears (`950 ms`) | Quiet sigh recovery (`600 ms`) | No (two-phase lean-in → slump works naturally with grounded torso mesh) |
| 10 | `VICTORY_AFTERGLOW` | 勝利後の喜びの余韻 | Joy peak hold (`250 ms`) | Warm beaming sway (`1,200 ms`) | Extended serene smile (`1,400 ms`) | No (supported by `EmotionDynamics` afterglow tail) |

## 3. Honest Artwork Gap Policy

Per project discipline, **missing poses are never hidden behind unnatural mesh distortion**:
- `NonverbalHumorContract.expressionsNeedingNewArt()` programmatically exposes the exact 3 expressions (`SMUG_PROUD`, `SILENT_TSUKKOMI`, `SHY_COVERUP`) that should receive dedicated original illustrations in a future art pass.
- Until new art is commissioned, `MeshRigRenderer` renders conservative, non-distorted rig approximations (`0` inverted triangles, bounded spring jerk `< 45,000`).

## 4. Stage 12 Read-Only Interface Contract

Matches `research/stage12-japanese-humor/ANDROID_INTEGRATION_HANDOFF.md`:
- Input record: `NonverbalHumorContract.Stage12HumorSignal(decision, humorType, intensity, timing, bodyId)`
- Safety vetoes respected at adapter boundary:
  - `emergencyStopActive == true` → returns `null` (immediate silence).
  - `userSpeaking == true` → suppresses verbal overlap (`silentOnly = true` or defers).
  - `decision == "veto"` or `"suppress"` → returns `null`.
- Verified in `PortableCharacterAndStage4Test.nonverbalHumorCatalogCoversAllTenExpressionsAndStage12Safety` and rendered live on Android 15 in Scenario 7 (`SCENARIO_SCREENSHOTS/sc07_humor_stage4_mesh_itako.png`).
