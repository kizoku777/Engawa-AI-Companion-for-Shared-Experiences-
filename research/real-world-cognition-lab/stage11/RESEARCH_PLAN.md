# Stage 11: Robust Acoustic Event Understanding — 研究計画

- ブランチ: `research/stage11-acoustic-understanding`（起点: `origin/main` `4a61653`）
- Worktree: `Engawa-stage11-acoustic-understanding`
- 成果物: `research/real-world-cognition-lab/stage11/`
- 予算: 追加GPU消費 **上限18 CU** / pilot最大3 CU / **残高20 CUを下回らない** / 有料API 0回
- 日付: 2026-12-20 (JST)

## 0. 目的と非目的

連続して流れるゲーム・アニメ・映画・生活音から、**重要音響イベントを高い再現率と低い誤発火で抽出**し、安全な身体反応・会話タイミングへ接続するための音響理解基盤を評価する。

- 非目的: 人物の内心・感情の断定（音響から推定した感情は `emotion_estimate` として事実と分離）、既存製品・`main`・他研究ブランチの変更、実機未検証の性能主張、有料API利用、生メディアのコミット。
- 既存研究の重複禁止: Stage 3〜9、`research/perception-lab`、人格研究2ブランチ、Phase 14、Astra独立監査の棚卸しを `PRIOR_RESEARCH_REUSE.md` に A/B/C 分類してから着手する。特に Stage 9 の DINOv2 部分蒸留、CLIP/SigLIP/VideoMAE 変化検出、Stage 8 の蒸留TCN失敗は同一条件で再実験しない。

## 1. 前提となる既存資産（要約）

| 資産 | 場所 | Stage 11での扱い |
|---|---|---|
| YAMNet TFLite (MediaPipe, Apache-2.0) | Android `SoundModel.java` / `inputs/prior/` 参照 | **維持する強ベースライン**（4.1MB, 10ms CPU, ESC-50 8クラス Macro-F1 .906/.808） |
| Silero VAD v5 (MIT, ~2MB ONNX) | `sherpa-onnx` 既存AAR | **VAD/発話区間の第一候補**として評価・再利用 |
| AST (`MIT/ast-finetuned-audioset-10-10-0.4593`, BSD-3-Clause) | perception-lab / Stage 9 | GPU教師候補。クリップ分類ではなくイベント検出器として再評価 |
| CLAP (`laion/larger_clap_general`, Apache-2.0) | perception-lab / Stage 9 | ゼロショット教師候補。イベント検出・重要度・未知音で評価 |
| Stage 8/9 Conformer-lite 生徒 (597,706 params, 2.37MB) | `inputs/prior/`, `weights/baseline/` | 既存蒸留生徒の再評価。同一条件の再学習はしない |
| SenseVoiceSmall int8 (sherpa-onnx, 239MB) | Android optional download | ASR共存・VADゲート・会話タイミング評価に使用 |
| `research/perception-lab` 測定結果 | `inputs/prior/perception_lab/` | 引用・評価設計再利用。重複実験しない |

## 2. Phase構成と実施内容

### Phase 1: OSS音響技術・既存研究棚卸し（`OSS_AUDIO_SURVEY.md`, `PRIOR_RESEARCH_REUSE.md`, `LICENSE_AUDIT.md`）
- クリップ分類器 / 時系列イベント検出器 / VAD / 話者交代検出 / 音源分離 / ASR を**混同せず分類**。
- コード・重み・学習データのライセンスを分離して記録。
- 既存研究の A（そのまま再利用）/ B（条件変更で再研究価値）/ C（効果否定済み・再実験不要）を明示。
- 教師モデルは「教師が既存軽量モデル/ルールより優れることを実測」してから蒸留に進む。

### Phase 2: データセット・評価スイート構築（`DATASET_MANIFEST.json`）
- データ:
  - ESC-50 (CC BY-NC 4.0, 2,000クリップ, 50クラス; folds 1-2 train / fold 3 val / folds 4-5 test)。
  - FSD50K 選定サブセット (CC0 / CC-BY 3.0 のみ, 5,576クリップ; dev 3,276 を train/val、eval 2,300 を test)。
  - FLEURS (`google/fleurs`, CC-BY-4.0) ja_jp / en_us / cmn_hans_cn の test/dev（発話・会話タイミング・ASR共存用）。
  - Taiwan Mandarin TTS 24kHz (`justin0711/taiwan-mandarin-tts-24k`, CC-BY-SA-4.0, 合成音声) を台湾華語ASR共存の補助評価に使用（**合成音声**と明記、評価のみ）。
  - 合成混合音: 上記の実録音をミックスして生成（BGM+SFX, BGM+会話, 会話+環境音, BGM+警告音, 複数音源重複, 小音量, 突然音, 同音反復, 長時間, 無音/雑音, 圧縮劣化, 音量変化）。
  - 実ゲーム・実アニメ映像音声は権利・取得制約のため使わず、**合成混合音による制御評価**であることを明記（ドメインギャップは未検証欄へ）。
- **音源単位分割**: ESC-50は公式fold、FSD50KはクリップID単位・dev/eval分離、FLEURSはtest/dev分離。同一録音の断片をtrain/testに跨がせない。混合に使う素材は学習側splitからもテスト側splitからも混ぜない（test混合物はtestプールのみ）。
- 既存 `inputs/fsd50k_selected_manifest.csv` のSHA-256・URL・ライセンス列を再利用し、取得ファイルのSHA-256を検証。

### Phase 3: 教師モデル比較（`AUDIO_TEACHER_COMPARISON.csv`）
- 比較対象: YAMNet（ベースライン）、AST、CLAP、PANNs（入手・実行可能なもの）、BEATs（torchaudio経由で可能なら）。PaSST/AudioMAE/EfficientAT/pyannote はライセンス・取得性を監査し、実行不能ならその理由を明記（未測定を測定と偽らない）。
- 評価軸: クリップ分類だけでなく、**発生/終了時刻、音量変化、背景音との区別、重複イベント、未知音、信頼度校正(ECE)**。1:1イベントマッチング。
- 大規模教師の推論レイテンシ・VRAMを実測。教師優位が確認できたものだけ蒸留対象。

### Phase 4: 誤発火削減 A〜J（`ABLATION_RESULTS.csv`, `FALSE_TRIGGER_ANALYSIS.md`）
- A: 単発分類、B: クラス別閾値、C: 時間平滑化、D: ヒステリシス、E: onset/offset状態機械、F: 同一イベント統合、G: 背景音モデル、H: adaptive threshold、I: 軽量TCN/GRU、J: 融合。
- 検証splitで閾値・ハイパラを選択し、testで1回評価。**イベント単位1:1マッチング**（IoU≥0.1、追加検出は重複発火として別集計）。
- 「閾値を上げて全イベントを無視」を禁止: 全条件で Recall / Precision / F1 / FA/min / onset MAE / 重複発火率 / 検出クラス被覆を併記。全抑制の参考行を明示。
- 連続BGM区間（イベントなし）と突発的イベント区間を分けて集計。

### Phase 5: 重要度認識・音声視覚融合（`AUDIO_VISUAL_FUSION_REPORT.md`）
- クラス分類から重要度へ写像: 突発的危険音、警告音、勝利/敗北音（実データに存在しないため合成トーン/代理音は**未検証**と明記）、笑い、泣き、叫び、拍手、衝突、爆発、足音、会話、音楽、無音、未知音。
- 音響のみから内心を断定しない。不確実時は unknown/abstain。
- 融合: Stage 10 は作業中のため完成を待たず、**合成シナリオ上の音声×画面/字幕コンテキスト融合シミュレーション**（制御ラベル、実映像ではない）と、Stage 9統合結果（読み取り専用）の引用で評価。音響欠落時に視覚系が誤動作しないことをゲート/契約テストで確認。

### Phase 6: 会話タイミング（`CONVERSATION_TIMING_REPORT.md`）
- 発話開始/終了、短い間（0.2–0.5s）、長い間（≥1.0s）、話者交代、割り込み禁止、発話直前の再確認。
- VAD: Engawa `SoundWindow (-49dB)` 相当 vs Silero VAD v5 vs ヒステリシス/状態機械。BGM 0/+3dB 下で評価。
- ユーザー発話・ゲーム内会話・キャラクター発話: 音響のみでは区別不能 → **入力チャネル情報がない場合は unknown に棄権**する設計を検証。合成チャネル（mic/playback）メタデータを与えた場合の規則を別条件で評価。
- 既存ASR（SenseVoice int8）をVADゲートあり/なしで、ja/en/zh（+台湾華語TTS）の発話+BGM混合に対して評価し、CER/WERと非音声ハルシネーション率を比較。
- Android制約（AudioPlaybackCapture / DRM / マイク）は仕様記述のみ、実機未検証を明記。

### Phase 7: モバイル蒸留（`MODEL_COMPARISON.csv`, `ANDROID_INTEGRATION_HANDOFF.md`）
- 候補: 既存YAMNet再利用、既存Stage 9生徒、蒸留小型CNN/MobileNet系、小型TCN（事後時系列器）、線形分類器（YAMNet埋め込み）、純Javaイベント状態管理。
- 目標: 新規モデル合計 ≤10MB（INT8/量子化込み）、**YAMNet再利用が優れるなら新モデル不要**と結論してよい。
- 蒸留は Phase 3 で教師優位が実測できた場合のみ実施。背景抑制・時系列イベント化を含めて比較。
- ホストCPUレイテンシのみ実測（Android実機は未検証）。

### Phase 8: 30/60/120分 連続混合音響試験（`CONTINUOUS_AUDIO_REPORT.md`）
- テストsplit素材のみから生成した30/60/120分の連続混合音響（BGM・会話・重要イベント・雑音・低音量・音量変化・圧縮劣化を含む）。
- 目標: 重要イベント Recall ≥ .80 / Precision ≥ .80 / 誤発火 ≤ 2回/分 / 長期BGM ≤ 0.5回/分 / onset MAE ≤ 0.40s / 同一音多重発火率 ≤ 5% / ユーザー発話中の不要発話抑制 / 未知音棄権の改善 / 既存ASR品質維持。
- 未達項目も隠さず報告。
- 音響欠落時に視覚系が誤動作しないこと: 融合ゲートの縮退テスト（`audio_available=false`）で確認。

## 3. 成果物一覧（必須）

`FINAL_REPORT.md`, `OSS_AUDIO_SURVEY.md`, `DATASET_MANIFEST.json`, `AUDIO_TEACHER_COMPARISON.csv`, `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`, `FALSE_TRIGGER_ANALYSIS.md`, `CONTINUOUS_AUDIO_REPORT.md`, `CONVERSATION_TIMING_REPORT.md`, `AUDIO_VISUAL_FUSION_REPORT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `LICENSE_AUDIT.md`, `FAILURE_CASES.json`, `CU_USAGE.md`, `REPRODUCE.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `SHA256SUMS.txt`
追加: `PRIOR_RESEARCH_REUSE.md`, `RESEARCH_PLAN.md`, `inputs/`, `gpu/`, `scripts/`, `results/`, `tests/`.

## 4. 品質ゲート・誠実性規則
1. 生メディア・大容量特徴キャッシュはコミットしない（`.gitignore`）。結果JSON/CSV/MDと小さいスクリプト・テストのみコミット。
2. 数値はすべて実測ログから生成。合成・推定・実機未検証を区別して記載。
3. テスト（metric/decoder/Java状態機械パリティ・再現スクリプト）を実行しログを残す。
4. commit/push 後にGPUセッションを停止し、`SHA256SUMS.txt` を更新する。
5. 予算: pilot ≤3 CU、累計 ≤18 CU、残高 ≥20 CU を常時確認。超過兆候で即停止。
