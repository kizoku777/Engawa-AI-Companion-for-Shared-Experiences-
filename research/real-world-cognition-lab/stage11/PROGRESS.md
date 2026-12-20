# Stage 11 進捗ログ（PROGRESS）— 確定版

- ブランチ: `research/stage11-acoustic-understanding`（起点 `origin/main` `4a61653`、worktree `Engawa-stage11-acoustic-understanding`）
- 記録: 2026-12-20 (JST)。すべての実測は Colab L4 / ホストCPU / ローカルCPU。有料API 0回。

## Phase 1 — 調査・再利用マトリクス・計画（完了）
- [x] 参照コミット確認: Stage 9 `5f157e6`, Stage 8 `7b54684`, `integration/phase14-unified-companion` `9b9745e`, `fix/phase14-privacy-persistence` `a30a2b8`, `astra-phase15-independent-review` `96346db`, 人格研究2ブランチ `fa72c5b`。Stage 10 は作業中（結果未確認）のため完成を待たず、読み取り専用参照も実質未使用。
- [x] 既存研究の一次資料収集（`inputs/prior/`）: Perception Lab (`PERCEPTION_LAB_REPORT.md`, `MODEL_COMPARISON.md`, `AUDIO_BENCHMARK.csv`, `LICENSE_AUDIT.md`, `phase3/phase5 metrics`, scripts), Stage 7 `MULTI_SOURCE_AUDIO_REPORT`, Stage 8 `AUDIO_EVENT_REPORT`, `audio_s8.json`, `s8_audio.py`, Stage 9 `FINAL_REPORT`/`END_TO_END_REPORT`/`FAILURE_ANALYSIS`/`audio_s9.json`/`s9_phase4_audio.py`/`s9_setup.py`。
- [x] `PRIOR_RESEARCH_REUSE.md`（A/B/C分類）、`OSS_AUDIO_SURVEY.md`、`LICENSE_AUDIT.md`、`RESEARCH_PLAN.md`、`DATASET_MANIFEST.json` 作成。OSSライセンス・取得性をGitHub/HF APIで確認（EfficientAT入手不可、AudioMAE CC BY-NC、PaSST推論コード不明、pyannote gated、BEATs torchaudioにpipelineなし）。
- [x] 初期コミット `c928a17` をpush（Phase 1成果物）。

## Phase 2/3 — データ取得・評価スイート・教師比較（完了）
- [x] Colab L4セッション `engawa-s11-lead` 作成。`s11_setup.py` 実行（623.6s）: ESC-50 2,000、FSD50K 5,480/5,576（429で96失敗）→ `s11_setup_fix.py` で低並列リトライ**5,576/5,576**（残0）、FLEURS test ja650/en647/zh945、TW TTS female 25クリップ（`s11_twfix.py`でmeta修正）、YAMNet/Silero VAD/SenseVoice/PANNs取得・SHA記録。
- [x] バグ修正: `_make_noise` のRandom互換、`std_decode_summary` の集計バグ（`s11_recover_phase23.py`で保存済みトレースから復旧）、CLAP processor `audios`→`audio`（transformers 5.24対応）。
- [x] 全5モデル評価完了:
  - YAMNet TFLite + 521→50 linear probe: clean top1 .8275、macro-F1 .817、ECE .2071、unknown AUROC .685、val_mix F1 .179、std decode event F1 .1938（FA 40.3/min）。
  - AST (86.2M): clean .8962/.887/.0957/unknown .813、event F1 .1649。
  - CLAP (193.9M): clean .9463/.9442/.0109、unknown .823、ゼロショット .8912、event F1 .2479。
  - PANNs Cnn14 DecisionLevelMax (81.8M): clean .8200/.8138/.1731、unknown .635（neg-entropy .764）、event F1 .0803。
  - Stage 9既存 student9 (597,706 params): clean .6875/.6759/.0686、unknown .641、val_mix .4154、event F1 .4043。
- [x] スイート: test 14スイート（GT 610イベント/4,000s + no-event 20分）、val 478クリップ。`results/phase23_results_models.json` 保存。

## Phase 4 — 誤発火削減 A〜J（完了）
- [x] primary=student9、secondary=CLAP。val greedy→test 1回評価。`results/phase4_results.json`, `ABLATION_RESULTS.csv`, `FALSE_TRIGGER_ANALYSIS.md`。
- [x] 結果: A F1 .194/FA 20.1; C .322/6.4; D .432/4.38; E .431/onset .793; G .409/bgmFA 3.25; H .272/R .185（不採用）; I TCN .250（不採用）; **J融合 .658 (P .714/R .610/dup 0.3%/FA 2.22/bgm 1.38/no-event 2.60)**。REF_all_quiet F1 0を禁止参考として明記。B クラス別閾値は F1 .027/FA 244.7/minで失敗。

## Phase 5 — 重要度・未知音・融合（完了）
- [x] `phase5_results.json`, `AUDIO_VISUAL_FUSION_REPORT.md`。クリーン taxonomy: CLAP .9775/ECE .0303、AST .9363/.0557、YAMNet .905/.284、student9 .789/.055。未知音棄却（90%被覆）: CLAP .560、AST .453、YAMNet .303、student9 .138。重要イベント F1: CLAP .459（FA 3.07/min）、student9 .419（FA .75/min）。
- [x] 融合シミュレーション（合成視覚キュー、test 550）: 視覚のみ F1 .336、student9音声 .367（衝突130件中44.6% abstain、fused同一判定+10.5% abstain）、YAMNet音声 .618（衝突200件中12.0% abstain、4.4% abstain）。音声欠落ゲート Python 6 + Java 8 ケースPASS。win/lose jingleは未検証。

## Phase 6 — 会話タイミング・VAD・ASR共存（完了）
- [x] バグ修正: 発話の無音トリム（energy trim）、Silero state-machineの秒/フレーム変換バグ、ASRのsoft trim分離（`s11_phase6_asrfix.py`）。
- [x] VAD（24会話/571.2s/114ターン）: Silero default segF1 clean .917/BGM0 .797/BGM+3 .822、状態機械 .884/.775/.808（フレームPrecision BGM下+2〜4pt、短い間 .75）。SoundWindow(-49dB) clean .894→BGM0 .281→BGM+3 .523に崩壊。
- [x] barge-in: naive 142トリガー（GT発話中48/playback 68/短い間23）→ safe（ユーザー後0.4s+0.2s再確認）26トリガー、短い間0、応答20/21、GT発話中6（BGM下VAD漏れ）、playback6。channel metadataありでplayback誤0/カバレッジ .952、音響のみはunknown棄権。
- [x] ASR（SenseVoice int8 auto）: noVAD = gate_full = clean .1516/BGM0 .1689/BGM+3 .1801（ja .112/en .051/zh .065 clean）、segment decodeは .1693/.2374/.2626に悪化。非音声幻覚 100%→4.17%。台湾華語TTS CER .378（参考値・合成/表記差）。

## Phase 7 — モバイル蒸留・監査（完了）
- [x] `phase7_results.json`, `MODEL_COMPARISON.csv`, `ANDROID_INTEGRATION_HANDOFF.md`。教師優位（CLAP .4767 vs student9 .4088, advantage +.0679≥.02）→KD学習実施。
- [x] 1,600step版（.185）→3,200step版（test F1 .300, P .331, R .274, dup 12.6%, bgmFA 9.63）へ改善も既存student9(.409)/CLAP(.477)に劣り**不採用**。`tiny_student_int8.onnx`（239,841 B、fp32 883,450 B）を研究用成果物として保存。量子化パリティ max .0347/mean .00175、CPU 3.92ms/clip、torch GPU .1ms/clip(batch16)。
- [x] バグ修正: `load_probe` のCPU/GPU不一致、`TinyTCNStudent.proj` の入力チャネル数、ONNX dynamic batch/`onnx`未導入（`s11_phase7_export.py`でエクスポート完了）。
- [x] Java `AcousticEventStateMachine.java` + パリティテスト2/2（デコーダ・音声欠落ゲート）。

## Phase 8 — 30/60/120分連続試験（完了）
- [x] `phase8_results.json`, `CONTINUOUS_AUDIO_REPORT.md`。合成セッション: 30分=49イベント/29発話/5未知、60分=93/58/10、120分=192/62/40。
- [x] student9 best: 30分 F1 .361 (P .565/R .265, FA .33/min, 長期 .067, dup 0, 未知全クラス棄権100%)、60分 .183（長期 .897, dup 13.3%）、120分 .353（長期 .869, BGM 1.19/min, dup 4.8%, 未知棄権60%）。CLAP 30分 F1 .396だが onset 2.457s/dup 32%/発話中6.2/min/未知棄権0%。AST .287、YAMNet .148–.180、PANNs .077–.087、TinyTCN .142–.248。**全モデル targets_all_passed=false**。
- [x] ASRセッション内チェックは合成時の無音未トリム不具合で CER .678（方式によらず同水準）→証拠不採用（F21）。Phase 6管理条件を正とする。
- [x] バグ修正: `_loop_to` の引数（秒→サンプル数）。

## ローカル検証・成果物確定
- [x] `scripts/export_csvs.py` で `AUDIO_TEACHER_COMPARISON.csv`（5行）、`MODEL_COMPARISON.csv`（8行）、`ABLATION_RESULTS.csv`（11行）をJSONから自動生成。
- [x] ローカルテスト: `tests/test_stage11_common.py` 4/4、`tests/test_state_machine_parity.py` 2/2、`tests/test_suite_helpers.py` 2/2。
- [x] `FINAL_REPORT.md`, `CONVERSATION_TIMING_REPORT.md`, `AUDIO_VISUAL_FUSION_REPORT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `LICENSE_AUDIT.md`（確定版）, `FAILURE_CASES.json`（22件）, `CU_USAGE.md`, `REPRODUCE.md`, `RESEARCH_STATE.json`, `SHA256SUMS.txt` 更新。
- [x] `scripts/check_artifacts.py` で必須成果物・JSON/CSV・SHA256・生メディア非混入を検証。
- [x] 最終commit `7cb938e` をpush（`research/stage11-acoustic-understanding`）→ **GPUセッション `engawa-s11-lead` を停止** → 最終残高 **83.82 CU**、usage rate 0.00/hr、Active 0、sessions空を確認（総消費 6.27 CU、予算内・予備20 CUを大幅に上回る）。
- [x] 停止状態を `CU_USAGE.md` / `RESEARCH_STATE.json` に反映し、SHA256SUMS再生成・`scripts/check_artifacts.py` 再検証のうえ最終commit/push。
