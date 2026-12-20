# Stage 11 進捗ログ（PROGRESS）

- ブランチ: `research/stage11-acoustic-understanding`（worktree `Engawa-stage11-acoustic-understanding`, 起点 `origin/main` `4a61653`）
- 記録時刻は特記なき限り JST。

## 2026-12-20 — 開始・棚卸し（Phase 1）

- [x] 参照コミット確認: Stage 9 `5f157e6`, Stage 8 `7b54684`, `integration/phase14-unified-companion` `9b9745e`, `fix/phase14-privacy-persistence` `a30a2b8`。追加fetch: `origin/research/astra-phase15-independent-review` `96346db` ほか。
- [x] Colab残高確認: 12:59 JST 時点 **90.09 CU / usage rate 0.00 / Active 0**（`colab --auth adc usage`）。Stage 9 L4セッションは停止済み。Stage 11 GPUセッションは未作成。
- [x] 既存研究棚卸し（一次資料をコピーして `inputs/prior/` に保存）:
  - `research/perception-lab`（`origin/feature/perception-integration` 系 `3058970`、worktree `phase14-privacy-fix` / `psm-gpu-lab` の両方に存在）: `PERCEPTION_LAB_REPORT.md`, `MODEL_COMPARISON.md`, `AUDIO_BENCHMARK.csv`(40行), `LICENSE_AUDIT.md`, `DATASET_AUDIT.md`, `ANDROID_PERCEPTION_HANDOFF.md`, `phase3_audio_metrics.json`, `phase5_distill_metrics.json`, `REPRODUCE.md`, スクリプト3本。
  - Stage 9: `END_TO_END_REPORT.md`, `FINAL_REPORT.md`, `FAILURE_ANALYSIS.md`, `results/phase4/audio_s9.json`, `results/integrated/integrated_s9.json`, `gpu/s9_phase4_audio.py`, `gpu/s9_setup.py`, `weights/phase4/s9_audio_student_improved.pt`（597,706 params, 2.37MB）。
  - Stage 8: `AUDIO_EVENT_REPORT.md`, `results/audio/audio_s8.json`, `gpu/s8_audio.py`, `weights/audio/s8_audio_student_mtl.pt`（2.37MB）。
  - Stage 7: `MULTI_SOURCE_AUDIO_REPORT.md`（AST/CLAP教師ヘッド、Conformer-lite clean .615 / mix .470、BEATs/PANNs/YAMNet比較未実施の記載）。
  - Phase 14 unified / fix、Astra独立監査 `96346db`、人格研究 `personality-shared-memory-lab` / `personality-shared-memory-gpu-lab`（`fa72c5b`）: 音響関連の再利用可能知見・失敗事例を確認。
  - Stage 10 (`research/stage10-game-understanding`) は `a30a2b8` 起点で `research/real-world-cognition-lab/stage10/` が未追跡の作業中（スクリプトのみ、結果未確認）。**完成を待たず**、参照可能になった時点で読み取り専用参照する方針。
- [x] Phase 1ドラフト作成: `RESEARCH_PLAN.md`, `PRIOR_RESEARCH_REUSE.md`, `OSS_AUDIO_SURVEY.md`, `LICENSE_AUDIT.md`（初版）, `DATASET_MANIFEST.json`（初版）, `CU_USAGE.md`。
- [x] OSS事実確認（2026-12-20）: GitHub/HuggingFace APIでライセンス・取得性を確認。EfficientAT は GitHub API 404・HF author 不在のため本環境では入手不可（調査のみ）。pyannote 重みは HF gated。AudioMAE code LICENSE は CC BY-NC 4.0。BEATs は `microsoft/unilm` MIT。PaSST code Apache-2.0（推論コード `passt_hear21` はライセンス不明）。PANNs repo MIT（重みは Zenodo record 3987831）。AST `MIT/ast-finetuned-audioset-10-10-0.4593` BSD-3-Clause。CLAP `laion/larger_clap_general` Apache-2.0。SenseVoiceSmall HF license は `other`（FunASR MODEL_LICENSE）で、コードは MIT。YAMNet TFLite は `storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite`（Apache-2.0）。Silero VAD ONNX 2.2MB（MIT）。

### 次の作業
- [ ] Phase 1 初期コミット/push。
- [ ] Colab L4 セッション作成 → `gpu/s11_setup.py` でデータ・モデル取得（pilot ≤3 CU 監視）。
- [ ] Phase 2/3 評価スイート生成・教師比較（YAMNet/AST/CLAP/PANNs/BEATs試行）。
- [ ] Phase 4 A〜J アブレーション、Phase 5 重要度・融合、Phase 6 会話タイミング/ASR、Phase 7 蒸留/モバイル、Phase 8 連続試験。
- [ ] 全成果物・テスト・SHA256SUMS・commit/push・GPU停止・残高記録。
