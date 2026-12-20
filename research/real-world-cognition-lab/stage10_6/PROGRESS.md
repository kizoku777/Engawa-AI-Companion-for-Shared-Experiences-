# Stage 10.6 — Progress Log (Final)

Branch: `research/stage10.6-semantic-game-distillation` (base `cef05dd`). Worktree: `C:\Users\junca\AppData\Local\Temp\opencode\stage10.6-semantic-game-distillation`. No paid API calls. Sibling stages read-only; no product/APK code changed.

## Status board

| Phase | Status | Evidence |
|---|---|---|
| 0. OSS/technology survey | **Done (CPU)** | `OSS_TECHNOLOGY_SURVEY.md`, `LICENSE_AUDIT.md` |
| 1. Dataset v2 (500–2,000 events, title splits) | **Partially met** — 865 total events = 147 analyst semantic + 718 OCR-proxy; 164 negatives; semantic tier below 500 | `inputs/semantic_events_v2.json`, `results/dataset_v2_stats.json`, `fixtures/teacher_windows_v2.npz`, `results/teacher_windows_v2_stats.json` |
| 2. Teacher comparison (Qwen3-VL 2B/4B/8B, InternVL, DINO/SigLIP) | **Executed in bounded scope** — DINOv2-small/SigLIP2-base on all 294 windows (CPU); Qwen3-VL-2B modes A–G on `mode42` (42 windows, 294 generations); Qwen3-VL-4B and 8B mode C on `model30` (30 windows each); InternVL3-2B attempted (load failed under transformers 5.24.1); full 294-window × 7-mode VLM run not performed | `TEACHER_COMPARISON.csv`, `results/teacher_v2_scored.json`, `results/teacher_v2_analysis.json`, `results/teacher_v2_*.json`, `results/teacher_v2_InternVL3_2B_error.json` |
| 2b. Teacher failure analysis | **Done for executed scope** | `TEACHER_FAILURE_ANALYSIS.md`, `FAILURE_CASES.json` (21 cases) |
| 3. Active perception / 5-layer cascade + OCR | **Done (CPU)**; JA OCR unverified | `ACTIVE_PERCEPTION_REPORT.md`, `OCR_MULTILINGUAL_REPORT.md`, `results/cascade_eval.json`, `results/ocr_multilingual.json` |
| 4. Selective distillation | **Done (CPU)** — no new model adopted (no teacher win over baselines on validation); tiny CNN/TCN/GRU strongest val lead but rejected | `DISTILLATION_REPORT.md`, `results/v2_window_eval.json`, `results/feature_teacher_eval.json`, `results/student_arch_extra.json`, `results/baseline_subset_metrics.json` |
| 5. Integration specs (memory/truth/humor) | **Done (specs only)** | `MEMORY_INTEGRATION_SPEC.md`, `HUMOR_INTEGRATION_SPEC.md` |
| 6. Android handoff | **Done (handoff only, no device benchmark, no new model)** | `ANDROID_INTEGRATION_HANDOFF.md` |
| 7. Long-run 15/30/60/120 min | **Done (virtual synthetic only)** | `results/longrun_cascade_results.json`, `API_COST_ESTIMATION.md` |
| Deliverables / manifest / SHA / tests / commit+push | **Done** | `DATASET_MANIFEST.json`, `SHA256SUMS.txt`, `tests/test_stage10_6.py`, `FINAL_REPORT.md` |

## Key timeline (2026-12-20)

- 14:00–15:38: concurrent `engawa-s11-lead` L4 active; A100/L4/T4 requests refused (`Allocation refused (precondition failed)`); Stage 10.6 used 0 CU. CPU work completed: dataset v2, fixture v2, baselines/candidates, DINOv2/SigLIP CPU feature teachers, multilingual OCR, cascade/long-run, surveys/specs.
- 15:38:53: Stage 11 session ended (`No active sessions`); balance 83.82 CU.
- ~15:40–15:43: A100 retry → HTTP 503 capacity; L4 retry → session READY `engawa-s10.6-lead` (`gpu-l4-s-ut-ass1a0-1hhveiwam6574`, rate 2.73 CU/hr, start balance 83.59 CU).
- 15:45–16:01: remote setup; probes; Qwen3-VL-2B pilot (8 windows, verbose prompt, 240 tokens: 0/8 valid JSON) → compact prompt + 520 tokens → pilot2 4/4 valid (~10.9 s/window, VRAM 4.53 GB).
- 16:04/16:05–16:56:22: Qwen3-VL-2B modes C,A,B,D,E,F,G on `mode42` (42 windows; 294 generations; 100% valid JSON; 8.9–11.4 s/window; VRAM 4.53–4.59 GB). Results: multi-frame/OCR modes C–G over-claim importance (97.6–100%) with 71–79% `normal_play` self-contradiction; strict recall .219–.375; type accuracy 9.4–12.5%; unfounded win/loss 8.1–10.8%; A/B abstain 38%/33%.
- 16:56:54: 2B JSONs downloaded; unrelated `engawa-sw-cpu` CPU session appeared (not touched).
- 16:57:27–17:10:21: 4B/8B/InternVL model comparison on `model30` (mode C): Qwen3-VL-4B 30/30 (8.48 s mean, 9.23 GB VRAM, 100% valid; over-abstains 90%, P 1.000/R .130/F1 .231); Qwen3-VL-8B 30/30 (13.19 s mean, 17.93 GB VRAM, 100% valid; abstains 46.7%, P 1.000/R .435/F1 .606, strict R .348, type acc 17.4%); InternVL3-2B load failed.
- 17:10–17:12: dedicated InternVL3-2B retry (`AutoModel` trust_remote_code with/without `device_map`) also failed (`'InternVLChatModel' object has no attribute 'all_tied_weights_keys'`); no records.
- **17:12:39: own L4 session stopped** (`colab stop -s engawa-s10.6-lead` → `Session terminated.`). 17:12:49 usage: **79.69 CU**, rate 0.08 CU/h (only unrelated `engawa-sw-cpu` CPU session remains), active assignments 1. Stage 10.6 account delta **3.90 CU** (83.59 → 79.69; cap 30 CU, reserve 79.69 CU ≥ 30 CU).
- Finalization: scoring/analysis, tables, manifest, SHA256SUMS, tests, commit/push (see git log and final summary).

## Explicitly unmet / deferred

- Human-verified semantic GT: 147 semantic events are analyst/OCR-assisted; 718 are OCR proxy; only 5 negative windows in the teacher-window train split.
- Genre coverage: no real RPG / grand-strategy / simulation title events; FPS/action/racing/RTS/strategy/puzzle/sandbox/rhythm only.
- Teacher scope: 2B A–G on 42 windows; 4B/8B mode C on 30 windows; InternVL3-2B load failed; InternVL3-8B/3.5 and Qwen3-VL-4B/8B modes A/B/D–G not run; full 294-window fixture not evaluated with VLM teachers.
- No teacher win on validation → no selective distillation; no new student model adopted.
- Japanese real-game OCR unverified; Chinese OCR synthetic-only; WinOCR English-only.
- No Android device/emulator/APK integration or real-time cascade measurement; long-run is virtual synthetic.
- No real cloud API consultation (mock only, 0 calls).
