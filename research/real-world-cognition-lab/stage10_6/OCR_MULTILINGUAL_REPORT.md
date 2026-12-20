# Stage 10.6 — Multilingual OCR & HUD-Text Report (Phase 3, Layer 3)

- Branch `research/stage10.6-semantic-game-distillation`. Local CPU tests (0 CU). No paid OCR API.
- Artifacts: `scripts/ocr_multilingual_eval.py`, `scripts/rapid_ocr_multilingual_batch.py`, `results/ocr_multilingual.json`, `results/ocr_multilingual_winocr.json`; real-game OCR ablations in `../stage10_5/RESOLUTION_FPS_ABLATION.csv` and `../stage10_5/inputs/rapid_ocr/`.

## 1. Engines available in this environment

| Engine | Languages effectively available | License / availability | Notes |
|---|---|---|---|
| Windows OCR (`winocr` wrapper over `Windows.Media.Ocr`) | **English only** on this machine (no JP/ZH language packs installed) | Wrapper MIT; OS API proprietary, not an Android component | Used in Stage 10.5 Phase 1 and in this report's WinOCR column. |
| RapidOCR (`rapidocr_onnxruntime` 1.x, ONNX Runtime 1.32 in WSL native venv) | **Chinese + English** (bundled `ch_PP-OCRv3_det/rec`); **Japanese model not installed** | Apache-2.0 code; PP-OCR model redistribution subject to PaddleOCR Apache-2.0 terms (verify per model) | Used for offline FPS HUD/kill-feed timelines and this report's RapidOCR column; latency measured on CPU, not Android. |
| Tesseract (jpn/chi_sim/eng traineddata) | Not installed | Apache-2.0 | Could not be installed locally in Stage 10/10.5 (admin rights); **not measured**. |
| Google ML Kit Text Recognition (product path) | On-device multi-script (Latin/CJK etc. depending on bundled models) | Proprietary Google API terms; already used by product | **Not run in Stage 10.6** (no Android device/emulator); integration is a design premise only. |
| PaddleOCR full / other multilingual OCR | Not installed | Apache-2.0 | Surveyed only. |

**Explicit statement:** Japanese OCR is **not adequately measured** (default RapidOCR has no Japanese recognizer; WinOCR lacks the language pack). Chinese OCR is measured only on synthetic simulator frames, not on real Chinese game screens. English OCR is measured on synthetic and real-game frames.

## 2. Synthetic multilingual benchmark (180 frames: 72 EN / 45 JA / 63 ZH)

Protocol: Stage 10 simulator templates (`test_unknown` + `test_known`) rendered at 160×90 with 10 text-overlay event types (`warning, death, revive, victory, defeat, reward, menu, loading, comeback, retry`), frame 12 upscaled 4× to 640×360; ground truth = simulator `TEXT[event][lang]` strings. "GT contains" = normalized GT string appears inside OCR text (or vice versa); "exact" = normalized string equality; OCR text in these low-res synthetic frames frequently also contains HUD numbers/labels, so exact match is strict.

| Language | Engine | Frames | Non-empty OCR | GT contains rate | Exact match | Latency p50 (CPU) |
|---|---|---|---|---|---|---|
| **EN** | WinOCR (English pack) | 72 | 90.3% | 65.3% | 37.5% | n/a (Stage 10.5: 140 ms @960×540; ~43 ms @480 input) |
| **EN** | RapidOCR (ch+en) | 72 | 98.6% | **77.8%** | 11.1% | 687 ms |
| **JA** | WinOCR (English pack) | 45 | 31.1% (Latin garbage) | **0.0%** | 0.0% | n/a |
| **JA** | RapidOCR default (no JA model) | 45 | 66.7% | **17.8%** (only shared kanji like 死亡/復活; kana missed) | 0.0% | 828 ms |
| **ZH** | WinOCR (English pack) | 63 | 28.6% (garbage/empty) | **0.0%** | 0.0% | n/a |
| **ZH** | RapidOCR (ch+en) | 63 | 95.2% | **87.3%** | 12.7% | 724 ms |

- RapidOCR is far better than WinOCR for **Chinese** synthetic overlays (87.3% vs 0% GT-contains) and slightly better for English (77.8% vs 65.3%), but exact-string accuracy is low (11–13% EN/ZH); text is useful for keyword/cue rules, not exact transcription.
- **Japanese remains unverified/unmet:** RapidOCR default reaches only 17.8% GT-contains on JA (kanji-only partial), and WinOCR 0%. A dedicated Japanese recognizer (PP-OCR JA / Tesseract jpn / ML Kit JA) must be evaluated before claiming JA support.
- RapidOCR CPU latency at 640×360 (~0.7–0.8 s/frame under CPU) is much slower than WinOCR on small inputs (tens of ms); this is a desktop CPU proxy (ONNX Runtime CPU, WSL), not an Android measurement. On-device multi-script OCR (ML Kit or a mobile engine) is required for real-time use.

## 3. Real-game OCR evidence (English; from Stage 10.5 and offline timelines)

- **Stage 10.5 Phase 1 (WinOCR, 16 videos, 1,245 frames, 1 fps; English only):**
  - 160×90 (upscaled 480×270): non-empty 5.7%, digit frames 2.25%, numeric-change proxy AUROC .489.
  - 320×180: 16.7% / 8.1% / .539.
  - 640×360: 40.0% / 23.1% / .643.
  - 960×540: 52.0% / 30.3% / **.706** (positive detect .571, negative false-alarm .166).
  - Native HUD ROI (top 28% + bottom 36%, ≤1920 wide): **64.4% / 50.9%** / .683 (positive detect **.718**, false-alarm .363).
  - **Conclusion:** high-resolution / native HUD-ROI OCR is essential; low-res 160×90 OCR is nearly useless (5.7%). Latency p50 43 ms (480 input) / 70 ms (640) / 140 ms (960) / 155 ms (native ROI) under 6-way loaded local CPU.
- **RapidOCR offline timelines (1 fps, 960 px 1fps frames; committed under `../stage10_5/inputs/rapid_ocr/`):** read English HUD/kill feeds in openarena/xonotic/redeclipse/anarch, e.g., `"You fragged Skelebot"`, `"fragged Angelyss... 1st place with 12"`, `"Respawn in: 1.05"`, `"team alpha won the match with a total score of 5"`, `"one minute remains"`, `"Stability: Down for X"`. These enabled 32 kill-feed + objective annotations; however output is noisy (garbled player names, missed digits, false text) and was used only with analyst verification/medium confidence, never as human GT.
- **No real-game JP/ZH evaluation:** no real-game JP/ZH ground-truth labels exist in our corpus, and installed engines lack JA support. **Status: JA not measured; ZH synthetic only; EN measured.**

## 4. Layer-3 OCR usage policy in the cascade

1. Use low-res (160×90/320×180) visual features at 2–5 fps to gate OCR; never run OCR on every low-res frame.
2. When OCR is triggered (change/HUD/ROI trigger or periodic heartbeat), crop **relative HUD bands** (top 25–28% + bottom 36–38%, no fixed game coordinates) at native resolution (capped ~1920 wide) and run **one** OCR engine asynchronously.
3. Prefer **one** multi-script engine on device (existing ML Kit adapter or a single Apache-2.0 engine such as RapidOCR/PaddleOCR mobile models or Tesseract with jpn/chi_sim/eng). Do not duplicate ML Kit + a second OCR engine at constant cadence.
4. Extract only low-dimensional text cues (digit-token changes, EN/JA/ZH keyword flags, text length, token counts), not raw OCR text, into memory/privacy-sensitive logs; keep evidence opaque.
5. Because OCR informativeness is only moderately predictable from low-res features (Stage 10.5 HGB selector AUROC .621; top 10% frames capture 31–35% of informative frames), **do not** aggressively skip OCR on predicted-uninformative frames; use a conservative cadence floor (e.g., 4–12 calls/min or on-change) until a better selector/teacher signal is validated.
6. Do not use OCR as sole evidence for win/loss/comeback assertions: "finish/defeat/one minute remains" cues must be cross-checked with visual event evidence and tracked as observed vs inferred with confidence and abstention.
