# Stage 10.5 — Real-Game Semantic Evaluation Dataset Report (Phase 2)

- Branch: `research/stage10.5-game-teacher-distillation` (base `research/stage10-game-understanding @ 49ce508`). Local CPU preparation, 0 CU spent (GPU sessions blocked; `CU_USAGE.md`).
- Artifacts: `inputs/semantic_events.json` (event + negative window spec, full evidence strings, splits), `fixtures/semantic_evidence.npz` (146 JPEG evidence thumbnails at event time, max width 480, 3.30 MB), `results/semantic_dataset_stats.json`, `scripts/build_semantic_dataset.py`, `scripts/make_evidence_thumbs.py`.
- **Label provenance warning:** every annotation is **analyst/OCR-assisted frame-inspection with timestamp + visible evidence**. It is **NOT crowd/expert human ground truth**, and **NOT a teacher-VLM output**. Teacher outputs (if ever produced) are kept strictly separate and never called human labels.

## 1. Source videos (existing licensed recordings, raw files not committed)

All 16 Stage 10 public open-source gameplay recordings were found locally in the work environment (13 reused Stage 8/9 videos under `%TEMP%\opencode\stage9\games\s8_work\games\`, 3 extra Stage 10 Commons videos under `%TEMP%\opencode\stage10-data\games-extra\`) and **SHA256-verified against `stage10/inputs/games_s10_meta.json`** (all 16 matched). Raw videos are not committed; only compact annotations/thumbnails are. Licenses remain as audited in Stage 10 (`LICENSE_AUDIT` in `stage10/` and `CU_USAGE`/`FINAL_REPORT` notes here): 13 reused recordings (GPL / CC BY / CC BY-SA / public domain) plus Bob's game (CC BY-SA 4.0), Piano Tiles 12 (CC BY-SA 4.0), Junk Runner 64 (MIT).

Full-video durations (not just Stage 10's first 90 s) were used for annotation where helpful: e.g., Xonotic 183 s, Red Eclipse 138 s, OpenArena 99 s, Anarch 97 s, SuperTux 475 s, Junk Runner 64 676 s, Hedgewars 245 s.

**No game-API / emulator RAM / replay state log exists for these public recordings.** "Observed state" is on-screen HUD/overlays (health/armor/ammo/score numbers, respawn/loadout screens, kill feed, flag feed, victory banners). Public game environments with state APIs (e.g., emulator RAM, MineRL) were not run in this stage; using telemetry from an executable open-source game remains a possible future extension, not part of this dataset.

## 2. Annotation protocol and taxonomy

- **Review method:** 1 fps full-frame sheets + enlarged 1 fps HUD-strip sheets (2,000+ px) generated from raw video; RapidOCR 1 fps timelines for four FPS titles (openarena 99 frames, xonotic 183, redeclipse 138, anarch 97); WinOCR Phase 1 1 fps outputs for other titles. Timestamps are on a 1 s grid (coarse 2 s contact-sheet review for SuperTux/Junk Runner events).
- **Required semantic event types (10):** `victory, defeat, damage, heal, death, revive, warning, reward, comeback, retry`.
  - `damage`: player health HUD sharp drop (normally ≥8–10 within 1 s) or explicit red hit/flash HUD signal.
  - `heal`: player health HUD sharp rise / pickup/recovery burst.
  - `death`: death/down overlay, kill-feed death line, or death frame followed by HUD disappearance.
  - `revive`: first respawn/return to gameplay after a death in the match.
  - `retry`: subsequent respawn/retry attempt after a previous failure (Red Eclipse respawns 2/3); distinct convention from first `revive`.
  - `reward`: frag/score counter increment, "You fragged …", multi-kill feed, flag capture/secured/returned objective feed, level repair/pickup confirmation.
  - `warning`: low-health red/critical HUD state or explicit warning banner ("15 rounds till Sudden Death!", red HUD alert bar).
  - `victory` / `defeat`: explicit match/level win/lose banner or level-complete transition ("team alpha won the match…", "LEVEL DONE", "You win!", "defeat", "FINISH", igloo/exit → map transition).
  - `comeback`: operational definition — health recovery from ≤25% critical state to ≥60 within ~8–10 s without death (or similar explicit recovery trajectory); **inferential**, only 3 instances, all from player health trajectories.
- **Subject metadata:** `player` (103 events), `feed_reported` (37: visible kill feed/objective feed referring to some player/entity, not guaranteed to be the camera player), `team` (6). Medium-confidence rows (59) are mostly kill-feed OCR and 2 s-sheet annotations; high-confidence rows (87) are HUD-sheet/OCR-overlay events. Users can filter by subject/confidence for stricter evaluation.
- **Evidence:** each event stores an evidence string (e.g., health 107→92, OCR text snippet with frame range, banner text), evidence source, confidence, timestamp precision, split. `fixtures/semantic_evidence.npz` holds the JPEG thumbnail at event time for traceability (all 146 extracted, 0 missing).

## 3. Dataset size and composition (achieved: 146 events, below the 200–500 stretch target)

| Dimension | Counts |
|---|---|
| Semantic events | **146** across 9 games / 9 video keys (Xonotic 31, OpenArena 31, Red Eclipse 57, Anarch 11, SuperTux 3, Junk Runner 64 7, Bob's game 3, Tux Racer 2, Hedgewars 1) |
| Split by game title (unit = title) | **train titles 66** (Xonotic, OpenArena, SuperTux, Hedgewars); **held-out test titles 70** (Red Eclipse, Anarch, Tux Racer); **unseen extra titles 10** (Bob's game, Junk Runner 64) |
| By event type | `damage` 36, `death` 37, `reward` 34, `heal` 14, `warning` 8, `victory` 7, `comeback` 3, `revive` 3, `defeat` 2, `retry` 2 |
| Evidence type | analyst HUD sheet ± RapidOCR 83, RapidOCR kill feed 32, analyst sheet (0.5 fps) 20, WinOCR keyword 7, RapidOCR objective feed 4, RapidOCR HUD crop 2 |
| Subject | player 103, feed-reported 37, team 6 |
| Confidence | high 87, medium 59 |
| RapidOCR kill-feed + HUD-derived only  | 114 events excluding feed-reported-only rows |
| Negative (event-free) windows | 98 sampled (5–8/video) across 16 videos; 50 lie in videos with 2 fps low-res caches and are used in feature evaluation (19 train / 31 held-out) |

**Why only 146 rather than 200–500+:** only three titles (Xonotic, Red Eclipse, OpenArena, plus partially Anarch) had dense, OCR-readable HUD/feed event streams; WinOCR on non-FPS titles produced almost no event-readable text; manual frame inspection at scale was time-bounded; no game-state logs exist for these public videos; no teacher VLM was available to assist (and even if it were, teacher labels could not be counted as human GT). No synthetic or teacher-generated events were added to pad the count. This falls short of the 200–500 stretch goal and is a primary limitation.

### 3.1 Class coverage by split (exposes severe sparsity)

| Split | victory | defeat | damage | heal | death | revive | warning | reward | comeback | retry |
|---|---|---|---|---|---|---|---|---|---|---|
| train_title (66) | 3 | 0 | 20 | 12 | 2 | 2 | 6 | 19 | 2 | 0 |
| test_title (70) | 3 | 0 | 10 | 2 | 35 | 1 | 2 | 14 | 1 | 2 |
| unseen_extra_title (10) | 1 | 2 | 6 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |

Consequences: `defeat`, `retry`, `revive`, `comeback` have ≤3 examples each; event-type classification metrics are therefore dominated by a few classes and have very wide uncertainty. Held-out windows used in evaluation: 111 total (80 events + 31 negatives) after excluding videos without 2 fps low-res caches.

## 4. Splits, leakage controls, and evidence boundaries

- **Title split:** train titles = Hedgewars, Minetest/Luanti, OpenArena, SuperTux, SuperTuxKart, Xonotic; held-out test titles = 0 A.D., Tux Racer, Red Eclipse, Anarch, Gigalomania; unseen extra titles = Bob's game, Piano Tiles, Junk Runner 64. Same-title recordings stay in one split.
- **No title separations were tuned on held-out labels:** thresholds/classifiers use train-title windows only.
- **Negative windows** are "event-free by annotation schedule (no annotated event within ±5 s)" — not exhaustive human negative ground truth; unannotated real events may exist and inflate apparent false triggers.
- **Evidence limits:** timestamps ±1 s; OCR may garble player names in kill-feed rows; 0.5 fps sheet annotations (SuperTux/Junk Runner) are coarse ±2 s; `comeback` is an operational proxy label; some "victory" rows in SuperTux are level-completion transitions rather than final game victory.
- **Redistribution:** Do not call this dataset human-annotated GT. It is a small, evidence-grounded research evaluation set suitable for error analysis and baseline calibration, not for final product acceptance.

## 5. What would improve the dataset most

1. Human adjudication (or a second independent annotator) of all 146 rows plus additional candidates, with inter-annotator agreement.
2. Multi-script OCR (Tesseract jpn/chi_sim/eng or RapidOCR multilingual) on native-resolution HUD crops for non-FPS titles, plus RapidOCR timelines across full videos.
3. Game-state telemetry from an open-source executable game/emulator (RAM variables for HP/score/win/lose) to produce dense, exact timestamps, while still reporting human-screen readability separately.
4. Expanding event-mining to full durations of SuperTux/Junk Runner/Gigalomania with 1 fps HUD-specific crops.
5. Adding more titles/genres (>=12 titles with events) so held-out title coverage is not dominated by three FPS/action recordings.
