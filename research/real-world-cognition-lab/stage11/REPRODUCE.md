# 再現手順（REPRODUCE）— Stage 11 Robust Acoustic Event Understanding

- 対象ブランチ: `research/stage11-acoustic-understanding`
- 成果物ルート: `research/real-world-cognition-lab/stage11/`（以下 `STAGE11`）
- 実行環境（実測）: NVIDIA L4 23,034 MiB / Python 3.13 / torch 2.14.1+cu130 / torchaudio 2.11.0+cu130 / transformers 5.24.1 / sherpa-onnx 2.0.4 / silero-vad 6.3 / onnxruntime 1.32.0 / scikit-learn 1.6.1 / librosa 0.11.0 / ai-edge-litert（YAMNet TFLite）
- ローカル検証環境: Windows + Python 3.15 + JDK 17（`javac`/`java`）
- 生メディア・大容量特徴キャッシュ・NPZは **コミット対象外**（`.gitignore`）。GitHubに含まれるのはスクリプト・結果JSON/CSV/MD・小さい研究用重み（該当時）のみ。
- 有料API呼び出し: 0回（$0）。GPU予算: 追加上限18 CU / pilot最大3 CU / 残高20 CU維持（実績は `CU_USAGE.md`）。

## 0. 事前準備（ローカル）
1. worktree と成果物ディレクトリ:
   ```powershell
   git worktree add ..\Engawa-stage11-acoustic-understanding research/stage11-acoustic-understanding
   cd Engawa-stage11-acoustic-understanding\research\real-world-cognition-lab\stage11
   ```
2. ローカル単体テスト（GPU不要）:
   ```powershell
   $env:S11_LOCAL="1"
   python tests\test_stage11_common.py        # taxonomy / decoder / 1:1 event matching / metrics
   python tests\test_state_machine_parity.py  # Java <-> Python parity (needs javac/java 17) + audio gate contract
   ```
3. 共有ベースライン重み（Stage 9の既存研究成果）をColabへアップロードするためローカルに配置（Gitには入れない）:
   - `weights/baseline/s9_audio_student_improved.pt`（597,706 params, 2,430,794 bytes, SHA-256 `e252f9f266c8677c465d277c731b757deab75874378f501d2ea38a4bb80928da`）
     ← Stage 9 ブランチ `research/stage9-integrated-perception` の `research/real-world-cognition-lab/stage9/weights/phase4/s9_audio_student_improved.pt` からコピー（再学習しない）。

## 1. Colabセッション作成とファイル投入
```bash
# 残高確認（20 CUを下回らないこと）
colab --auth adc usage
colab --auth adc new -s engawa-s11-lead --gpu L4     # A100がHTTP 503等ならL4へフォールバック
# ディレクトリ作成
colab --auth adc exec -s engawa-s11-lead --timeout 60 -f s11_dirs.py
# アップロード（/content/s11_code と /content/s11_inputs）
#   gpu/s11_common.py, s11_models.py, s11_suites.py, s11_phase23.py, s11_phase4.py,
#   s11_phase5.py, s11_phase6.py, s11_phase7.py, s11_phase8.py, s11_setup_fix.py, s11_recover_phase23.py
#   inputs/fsd50k_selected_manifest.csv -> /content/s11_inputs/
#   weights/baseline/s9_audio_student_improved.pt -> /content/s11_inputs/s9_audio_student_improved.pt
```
注: `colab exec --file (-f)` は **ローカル側** のスクリプトパスを渡す。スクリプトは `/content/s11_code` を `sys.path` に追加してモジュールをimportする。

## 2. Phase 1（ローカル作成済み・GPU不要）
`OSS_AUDIO_SURVEY.md`, `PRIOR_RESEARCH_REUSE.md`, `LICENSE_AUDIT.md`, `DATASET_MANIFEST.json`, `RESEARCH_PLAN.md` はGitに含まれる。再生成不要。

## 3. セットアップ（GPU、L4: 約10分 = 約0.45 CU）
`gpu/s11_setup.py` をColabで実行:
```bash
colab --auth adc exec -s engawa-s11-lead --timeout 1500 -f gpu/s11_setup.py
```
- 取得物: ESC-50 zip/2,000 wav、FSD50K選定5,576 wav（CC0/CC-BYのみ、SHA-256検証）、FLEURS test ja_jp/en_us/cmn_hans_cn（650/647/945 wav）、YAMNet TFLite・Silero VAD ONNX・SenseVoice int8 ONNX・PANNs Cnn14・PANNsリポジトリ。
- HuggingFaceのHTTP 429で一部FSD50Kが失敗した場合は `gpu/s11_setup_fix.py` を実行（少並列リトライ + Taiwan Mandarin TTS `first-rows` 25 clip、meta.json修正）。
- 結果: `/content/s11_outputs/setup/setup_status.json`（ローカル控え: `results/setup_status.json`）。
- 追加依存: `torchlibrosa`（PANNs用。`s11_setup.py` のpipに含まれる。後から入れる場合は `pip install -q torchlibrosa`）。
- `s11_models.py` はPANNsを `Cnn14_DecisionLevelMax` として読み込み（`Cnn14_mAP=0.431.pth` と missing/unexpected 0 で互換）、framewise出力 100Hz（5s→501 frames）を得る。YAMNetはMediaPipe TFLiteの入力形状 `[15600]`（1-D）・出力 `[1,521]`。

## 4. Phase 2/3（評価スイート構築・教師比較、L4: 約5〜15分）
```bash
colab --auth adc exec -s engawa-s11-lead --timeout 1800 --env S11_MODELS=yamnet,student9,panns -f gpu/s11_phase23.py
colab --auth adc exec -s engawa-s11-lead --timeout 1800 --env S11_MODELS=ast,clap -f gpu/s11_phase23.py
```
※ 2回に分けるのは実行時間短縮のため。1回で `S11_MODELS=yamnet,student9,panns,ast,clap` でも可。結果は `/content/s11_outputs/phase23/` の `results_models.json`・`traces_<model>.npz`・`probes/<model>_probe.npz`・`clip_probs_<model>.npz`・`gt_suites.json`。
- 主な固定条件: ESC-50 folds1-2/3/4-5、FSD50K dev400val+2876train/eval2300test（seed808）、FLEURS test先頭60val/次60test（言語別）、train_mixes 800（seed909, FSD背景30%）。SEED=1111(test)/611(val)/909(train mix)。
- probe: 凍結特徴（YAMNet 521 / PANNs framewise 527 / AST 768 / CLAP 音声埋め込み）上の線形プローブ（60〜80 epochs、BCE）。CLAPはゼロショット50クラスも別途評価。
- 注意: Colabカーネルに古い `s11_models`/`s11_suites` がキャッシュされる場合があるため、モジュール更新後は `colab --auth adc restart-kernel -s engawa-s11-lead` を実行する。
- 旧実装の要約バグで `results_models.json` がエラーだけになった場合の復旧: `gpu/s11_recover_phase23.py`（保存済みtraces/clip_probsから再計算）。

## 5. Phase 4（誤発火削減 A〜J、L4/CPU: 約2〜5分）
```bash
colab --auth adc exec -s engawa-s11-lead --timeout 1200 -f gpu/s11_phase4.py
```
出力 `/content/s11_outputs/phase4/phase4_results.json`。primary=標準decode F1最良モデル、secondary=次点（J融合用）。valで greedy に閾値・平滑化・ヒステリシス・最短継続・不応期・マージ・背景差分・適応閾値を選択し、testで1回評価。IはTraceTCN（val traceで学習）、REF_all_quietは参考行。

## 6. Phase 5（重要度・未知音・音声視覚融合シミュレーション: 約1分）
```bash
colab --auth adc exec -s engawa-s11-lead --timeout 600 -f gpu/s11_phase5.py
```
出力 `/content/s11_outputs/phase5/phase5_results.json`。視覚キューは**スクリプト生成の合成シナリオ**（実映像フレームではない）。`audio_available<0.5 → audio寄与0` のゲート契約も検証。

## 7. Phase 6（会話タイミング・ASR共存: CPUで約5〜8分）
```bash
colab --auth adc exec -s engawa-s11-lead --timeout 1200 -f gpu/s11_phase6.py
```
FLEURS test発話 + FSD eval BGMで会話タイムラインを合成（24会話、clean/BGM 0dB/BGM +3dB）。Silero VAD default / Silero frame-prob状態機械 / SoundWindow(-49dB)を比較。SenseVoice int8 (`language=auto`) をVADゲートあり/なしで CER/WER と非音声ハルシネーション率で評価（FLEURS 15発話×3言語 + 台湾華語TTS 15、合成音声は評価のみ）。出力 `/content/s11_outputs/phase6/phase6_results.json`。

## 8. Phase 7（モバイル蒸留の判定・学習・エクスポート: 判定のみCPU即時 / 学習時L4約4〜6分）
```bash
colab --auth adc exec -s engawa-s11-lead --timeout 1800 -f gpu/s11_phase7.py
# ONNX export / dynamic INT8 quantization / parity（学習後に実行）
colab --auth adc exec -s engawa-s11-lead --timeout 300 -f gpu/s11_phase7_export.py
```
- 最良教師のevent F1が既存軽量（YAMNet+probe / 既存Stage 9生徒）を `S11_TEACHER_MARGIN`（既定0.02）以上上回る場合のみ `TinyTCNStudent`（CNN+TCN, 約0.26M params, 5s log-mel→125×50）を教師soft+hardラベルで学習（KD）。
- 学習時はAMPなし、batch16、AdamW lr 2.5e-3、3,200 steps（`S11_TRAIN_STEPS`、既定3200）。ONNX export（dynamic batch, opset17）→ `onnxruntime.quantization.quantize_dynamic`（QUInt8重み）でINT8化。`onnx`/`onnxscript` が必要（`gpu/s11_phase7_export.py` がpip導入とエクスポート・CPUレイテンシ・量子化パリティを実施）。
- 出力 `/content/s11_outputs/phase7/phase7_results.json`、`tiny_student_best.pt`、`tiny_student_int8.onnx`（採用時は `weights/` へコピーしてresearch-only注記でコミット）。
- 学習をスキップした場合も `phase7_results.json` に判定根拠を保存。

## 9. Phase 8（30/60/120分 連続混合音響試験: L4で約5〜15分）
```bash
colab --auth adc exec -s engawa-s11-lead --timeout 1800 -f gpu/s11_phase8.py
```
- test split素材のみから30/60/120分の連続WAVを `/content/s11_work/sessions/` に合成（seed 1111+dur、60秒ブロック×n、event/speech/bgm_only/noise_silence/unknownの混在）。
- `fast_models`（yamnet, panns, student9, tiny_student採用時）は30/60/120分、`window_models`（ast, clap）は計算予算のため30分のみ。`results/phase8_results.json` にターゲット合否・未知音棄権・発話中誤発火・ASRセッション確認を保存。

## 10. 結果の回収とテーブル生成（ローカル）
Colabから以下をダウンロードし `STAGE11/results/` に保存（ファイル名は下記に正規化）:
`setup_status.json`, `phase23_results_models.json`（phase23/results_models.json）, `phase4_results.json`, `phase5_results.json`, `phase6_results.json`, `phase7_results.json`, `phase8_results.json`。
```powershell
python scripts\export_csvs.py      # AUDIO_TEACHER_COMPARISON.csv / MODEL_COMPARISON.csv / ABLATION_RESULTS.csv
```
（数値はすべて result JSON から自動生成。手入力しない）

## 11. 検証・チェックサム・コミット
```powershell
$env:S11_LOCAL="1"
python tests\test_stage11_common.py
python tests\test_state_machine_parity.py
# SHA256SUMS.txt 生成（成果物ファイル一式。SHA256SUMS.txt自身は除外）
# ★生成手順は scripts/gen_sha256sums.py を参照
python scripts\gen_sha256sums.py
python scripts\check_artifacts.py  # ARTIFACT_CHECK_OK を確認
git add ... && git commit && git push
colab --auth adc stop -s engawa-s11-lead   # push後にGPU停止
colab --auth adc usage                     # 残高・CU記録を CU_USAGE.md へ
```

## ライセンス・注意（再掲）
- ESC-50 (CC-BY-NC-4.0) 由来の学習・評価を含むため、Stage 11の学習済み重み・学生モデルは **研究/非商用限定**。商用配布前にCC0/CC-BY/Apache-2.0/自社許諾データのみで再学習が必要。
- 生媒体・データセット音声・大容量NPZは再配布しない。本手順は各自のColab環境で公開URLから再取得する。
- 数値はすべて合成混合物・制御タイムラインでの実測。Android実機（Motorola edge 40等）・実ゲーム/アニメ音声での検証は未実施。
