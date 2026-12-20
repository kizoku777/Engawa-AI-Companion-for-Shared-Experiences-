# OSS音響技術調査（OSS_AUDIO_SURVEY）— Stage 11 Phase 1

- 調査日: 2026-12-20 (JST)
- 調査方法: 公式GitHub / HuggingFace API・README・LICENSE、既存研究の実測記録（`inputs/prior/`）、公開モデルカードを直接確認。ライセンスは **コード / 重み / 学習データ・評価データ** を分離して記載する。
- 重要な原則: **クリップ分類器・時系列イベント検出器・VAD・話者交代検出・音源分離・ASRを混同しない。** あるモデルのクリップ分類精度は、イベントの onset/offset 検出性能を意味しない。
- 実測列の「既存」は Stage 7–9 / Perception Lab の数値の引用、「Stage 11」は本ブランチでの新規実測（Phase 3以降で追記）、「未測定」は取得・統合・ライセンス理由で今回実行しないことを示す。

---

## 1. タスク類型とStage 11での役割

| 類型 | 例 | 出力 | Stage 11での役割 |
|---|---|---|---|
| (a) クリップレベル音響タグ分類器 | YAMNet, AST, PANNs, BEATs, PaSST, AudioMAE, EfficientAT, MobileNet系 | クリップ/窓単位のクラス確率（一部はフレーム出力あり: YAMNet, PANNs） | 教師比較・イベント検出のバックボーン |
| (b) ゼロショット音声テキストモデル | CLAP | 音声埋め込みとテキスト埋め込みの類似度 | 教師比較・未知音/重要度のテキスト側参照 |
| (c) 時系列イベント検出器 (SED) | PANNs framewise, DCASE CRNN/TCN系, Transformer系 | フレーム単位のイベント確率 | **Stage 11の主対象**。分類器出力を時間平滑化・ヒステリシス・状態機械でイベント化するか、時系列モデルで直接検出する |
| (d) VAD（音声区間検出） | Silero VAD v5, WebRTC VAD, 既存 `SoundWindow(-49dB)` | 音声/非音声の区間 | 会話タイミング・ASRゲート。**イベント分類器ではない** |
| (e) 話者交代・ダイアライゼーション | pyannote, SpeechBrain ECAPA | 話者区間・話者埋め込み | 会話ターン検出・話者交代補助 |
| (f) 音源分離 | Demucs, Open-Unmix, Spleeter, Asteroid | 分離波形 | 既存研究でDemucsはASR前処理として**否定済み（C1）**。Stage 11の主線にしない |
| (g) ASR | SenseVoiceSmall, Whisper-large-v3-turbo (sherpa-onnx等) | 文字起こし・言語・イベント/感情タグ | 既存ASR品質維持の確認、会話タイミング検証の対象 |

---

## 2. 音響イベント分類・検出モデル

### 2.1 YAMNet（維持する強ベースライン）
- 提供: TensorFlow Models / MediaPipe Audio Classifier。
- 入手: `https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite`（Android既存 `YamNet.java` と同一系列）。
- 構成: MobileNetV1系のdepthwise-separable CNN、AudioSet 521クラス、16kHzモノラル、約0.975秒窓（15,600サンプル）スライド。フレームごとの521クラススコアを出力。
- ライセンス: **コード・重み: Apache-2.0**（TensorFlow Models / MediaPipe model）。学習データ: AudioSet（オントロジー CC-BY-4.0、音声クリップはYouTube由来で再配布不可）。
- サイズ・速度（既存実測/Stage 11確認）: TFLite 約4.1MB、ホストCPU 約10ms/window。
- 既存実測: ESC-50 8クラス Macro-F1 **.906 ID / .808 OOD**（Perception Lab）、Stage 8/9 の混合・イベント評価は低調（clean top1 .6275–.6913 のConformer-liteと比較し得る強 baseline）。Androidでは既にオプション外部ダウンロード・SHA-256確認の仕組みがある。
- Stage 11の扱い: **A1（そのまま再利用）**。全条件のベースライン、および「YAMNet再利用が優れるなら新モデル不要」の判定基準。

### 2.2 AST（Audio Spectrogram Transformer）
- 提供: `MIT/ast-finetuned-audioset-10-10-0.4593`（HuggingFace、perception-lab/Stage 9で使用）。原実装は MIT-SPARK/AST 系。
- 構成: 128メル×約10.24秒入力、16×16パッチのViT、AudioSet 527クラス。86,594,063 params（HF safetensors、約346MB）。
- ライセンス: **重み・モデルカード: BSD-3-Clause**（HF API `license: bsd-3-clause`）。学習データ: AudioSet。
- 既存実測: Perception Lab ESC-50 8クラス Macro-F1 .904 ID / .875 OOD（26ms GPU, 383MB VRAM）。Stage 9 AST教師（50クラス）clean top1 .925、mix default F1 .503 / mAP .711、val閾値調整後 .632。
- Stage 11の扱い: **B1**。クリップ分類ではなくスライディングウィンドウ/フレーム寄与からイベント検出を評価。必要なら軽量線形ヘッドでマルチラベル化（**知識蒸留の教師候補**）。

### 2.3 CLAP（Contrastive Language-Audio Pretraining）
- 提供: `laion/larger_clap_general`（HuggingFace; Stage 9・Perception Labで使用）。コード: LAION-AI/CLAP（GitHub CC0-1.0）。
- 構成: HTSAT音声エンコーダ + テキストエンコーダの対照学習。ゼロショットで任意テキストラベルに対して分類可能。10秒音声を48kHzへ再サンプルして入力（Stage 9実装では16k→48k resample）。
- ライセンス: **重み: Apache-2.0**（HF model card）。コード: CC0-1.0。学習データ: LAION-Audio-630K（FreesoundのCC0/CC-BY音、AudioSet/YouTubeリンク、その他ソースが混在し、ソースごとに元ライセンスが異なる）。
- 既存実測: Perception Lab ESC-50 8クラス Macro-F1 **.966 ID / .946 OOD**（74–85ms GPU, 786MB VRAM）。Stage 9 50クラス clean top1 .945、mix default F1 .497 / mAP .646。RAVDESS感情ゼロショットは .154/.364 と弱い。
- Stage 11の扱い: **B1**。ゼロショットのイベント検出・重要度・未知音評価。テキストプロンプトの影響を確認。

### 2.4 PANNs（Pretrained Audio Neural Networks）
- 提供: `qiuqiangkong/audioset_tagging_cnn`（GitHub）、重みは Zenodo record 3987831（例: `Cnn14_mAP=0.431.pth`）。HFに第三者によるLiteRT変換 `litert-community/PANNs-CNN14-AudioSet-LiteRT`（CC-BY-4.0）もある。
- 構成: CNN14 / CNN10 / CNN6、MobileNetV1/V2系（SoundNet系）。AudioSet 527クラス。**clipwise出力とframewise出力の両方**を持ち、フレーム単位SEDに直接用いやすい。
- ライセンス: **コード: MIT**（`qiuqiangkong/audioset_tagging_cnn`、GitHub API `MIT`）。公式重み: 同リポジトリの配布物（README記載のZenodo）。学習データ: AudioSet。第三者LiteRT変換はCC-BY-4.0。
- 既存実測: 本プロジェクトでの実測なし（Stage 7で未使用と明記）。Stage 11でCnn14のクリップ/フレーム推論・レイテンシ・サイズを実測予定。
- Stage 11の扱い: **B1**。フレーム出力を持つ教師/検出器候補として採用検討（Phase 3）。

### 2.5 PaSST
- 提供: `kkoutini/PaSST`（GitHub Apache-2.0）。推論パッケージ `kkoutini/passt_hear21` は**ライセンスファイルを確認できず**（GitHub API licenseフィールドなし）。
- 構成: パッチアウト（patchout）付きAudio Spectrogram Transformer、AudioSet 527クラス、効率的学習・推論。
- ライセンス: コード Apache-2.0、推論コードはライセンス不明、重み配布条件は別途確認要。学習データ: AudioSet。
- 既存実測: なし。
- Stage 11の扱い: **調査のみ（未測定）**。重み・推論コードのライセンス明確化までAndroid/蒸留に使わない。

### 2.6 BEATs
- 提供: `microsoft/unilm` のBEATs（コード MIT）、`torchaudio.pipelines` にBEATs系バンドルあり（公開重みはPyTorch側で配布、ライセンス表記は要確認）。HFには公式名義の明快なチェックポイントが見当たらない。
- 構成: Transformersベースの音声表現、AudioSet 527クラス、約90M params級。
- ライセンス: **コード: MIT**。重み: torchaudio配布物（実行時にモデルカード/同梱ライセンスを確認し、Apache/MIT/BSD等が確認できた場合のみ蒸留教師に使う）。
- 既存実測: なし（Stage 7で「BEATs/PANNs/YAMNet比較未実施」と明記）。
- Stage 11の扱い: **B1**。torchaudio経由で入手・実行可能ならクリップ/スライディングウィンドウ評価を追加。入手不可・ライセンス不明なら「未測定」と明記。

### 2.7 AudioMAE
- 提供: `facebookresearch/AudioMAE`（GitHub、archived）。
- ライセンス: **コード: CC BY-NC 4.0**（README/ LICENSEを確認、GitHub APIはNOASSERTION）。第三者HF重み `gaunernst/vit_base_patch16_1024_128.audiomae_as2m_ft_as20k` は CC-BY-4.0。学習データ: AudioSet。
- 既存実測: なし。
- Stage 11の扱い: **調査のみ（非商用制約のためAndroid・本番蒸留の対象外）**。研究評価で使う場合もコードのCC-BY-NCに従う。

### 2.8 EfficientAT
- 提供: GitHub `fh427/EfficientAT`（MobileNetV3ベースの効率的AudioSet分類器、mn10/mn20/mn40等）。
- 確認結果: 2026-12-20時点で GitHub API が **404**、HuggingFaceにも該当authorのモデルなし。公式配布元を確認できない。
- ライセンス: **確認不能**（コード・重みとも未確認）。
- Stage 11の扱い: **調査のみ（未測定）**。ライセンス・入手性が確認できるまで使用しない。

### 2.9 MobileNet系・小型分類器
- YAMNet（MobileNetV1系, Apache-2.0）は既にAndroidで稼働。
- PANNs内のMobileNetV1/V2（MITコード、AudioSet重み）は軽量候補。
- 画像由来のMobileNetV3-Small（torchvision, BSD-3-Clause）を音響メル入力に転用した蒸留生徒はPerception Labで単一ゲームPCA過学習（ID .349 / OOD .451）。**Stage 11では多様混合で再評価する場合のみ使用（B7）**。
- 純Javaのイベント状態管理（ヒステリシス・最短継続・ギャップ結合・再確認）はモデル不要でSoC/CPU負荷ほぼゼロ。Stage 11で実装・パリティテスト予定。

---

## 3. VAD・話者交代・会話タイミング

### 3.1 Silero VAD v5（第一候補）
- 提供: `snakers4/silero-vad`（GitHub MIT）。ONNXモデル `silero_vad.onnx` **約2.2MB**（2026-12-20 確認: 2,204,103 bytes）。
- 構成: RNN/CNN系の軽量VAD、16kHz/8kHz、30–32ms窓。確率に閾値・min_speech_duration・min_silence_duration・speech_pad を適用可能。既存Engawaは`sherpa-onnx` AAR内のONNX Runtimeを利用可能（追加ネイティブ依存なし）。
- ライセンス: **MIT**（コード・重みとも）。学習データは公開音声（ライセンスはMITリポジトリ内で確認）。
- 既存実測（Perception Lab）: 3スピーカーVADの turn gap 検出が BGM +3dB で **1.00→1.00**（Engawa `SoundWindow(-49dB)` は 1.00→0.20）。precision .965/.960、recall .663/.580、macro-F1 .655/.597、発話境界レイテンシ 190–200ms。ASR非音声ハルシネーションを 46.7%（SenseVoice noVAD）→ **6.7%** に低減。
- Stage 11の扱い: **A2**。会話タイミング・ASRゲート・ターン検出の基本。Stage 11では状態機械/ヒステリシス/短い間・長い間/再確認を追加評価（Phase 6）。

### 3.2 Engawa既存 `SoundWindow`（-49dB energy gate）
- 実装: `engawa` 既存 + `baseline_engawa.py` ミラー。純Java・モデル不要。音量(mean-square dB)とZCR、+12dBスパイク、EMA的な`AcousticEvents`（YAMNet 521→12グループ、0.68/0.32 EMA、soft/hard threshold）。
- 既存実測: BGM +3dB で turn gap 検出が 0.20 に崩壊（Perception Lab）。Stage 8/9でも音響イベントのFAが多い。
- Stage 11の扱い: 比較対象・改良対象（A9のグループ写像、B2/B3のデコーダ比較の原点）。

### 3.3 WebRTC VAD
- 提供: WebRTC（BSD-3-Clause）。GMMベースの軽量VAD、10/20/30msフレーム。学習重みなし。
- Stage 11の扱い: 調査のみ（Silero VAD v5 に対する対照候補。今回は未測定）。

### 3.4 pyannote（speaker diarization / turn detection）
- 提供: `pyannote/pyannote-audio`（コード MIT）、HF `pyannote/speaker-diarization-3.1`（MIT, **gated: auto**）、`pyannote/segmentation-3.0`（gated）。
- 制約: HuggingFaceアクセストークンとユーザー条件同意が必要。**Stage 11ではゲート未同意のため未使用（未測定）**。重みはMIT表記だが利用条件の同意が別途必要。
- 代替: SpeechBrain ECAPA話者埋め込み（Apache-2.0）、またはチャネル情報（mic / AudioPlaybackCapture）による区別。音響のみからの「ユーザー発話 vs ゲーム内発話」判定は原理的に困難であり、**unknow n棄権**を基本設計にする（Phase 6）。

---

## 4. ASR（既存ASR共存の評価対象）

### 4.1 SenseVoiceSmall int8（Android既存候補・オフライン）
- 提供: `FunAudioLLM/SenseVoice`（GitHub コード MIT）、`FunAudioLLM/SenseVoiceSmall`（HF 重み **license: other** = FunASR MODEL_LICENSE）、`sherpa-onnx`用ONNX `csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17`（`model.int8.onnx` **239,233,841 bytes**、`tokens.txt`）。
- 機能: zh/en/ja/ko/yue、`language=auto`、ITN、event/emotionタグ（タグは事実扱い禁止。RAVDESS OOD F1 .078）。
- 既存実測（Perception Lab）: FLEURS clean JA CER .103 / EN WER .092 / ZH CER .057（`language=auto`推奨）。BGM 0dB .088。VADなし非音声ハルシネーション 46.7% → Silero VADゲート 6.7%。
- Stage 11の扱い: **A5**。VADゲートあり/なし、BGM混合下でのCER/WER・ハルシネーション率・台湾華語TTS補助評価。

### 4.2 Whisper-large-v3-turbo（GPU教師・比較基準）
- 提供: `openai/whisper-large-v3-turbo`（HF **MIT**、808,878,080 params、約1.6GB）。
- 既存実測: FLEURS clean JA CER .050 / EN WER .063 / ZH CER .047。VADなしハルシネーション100%。GPU 263–425ms。
- Stage 11の扱い: 既存数値の引用のみ（必要に応じ比較参照。Android実機対象外）。有料APIは使わない。

---

## 5. 音源分離・DCASE・時系列後処理

### 5.1 軽量音源分離
- Demucs `htdemucs`（facebookresearch/demucs, MIT）: **C1として既に否定**（BGM 0dBでSenseVoice CER .088→.106、Whisper .076→.078、+180–253ms/600MB）。再実験しない。
- Open-Unmix（sigsep/open-unmix-pytorch, MIT）、Spleeter（deezer/spleeter, MIT）、Asteroid（asteroid-team/asteroid, MIT）: 調査のみ。Stage 11の主線にしない（分離は必要が実測で示された場合のみ）。
- 学習データ・重みのライセンスは各リポジトリで別途確認（例: Demucsの学習データはMUSDB18等）。

### 5.2 DCASE / DESED（Sound Event Detection）
- DESED（Domestic Environment Sound Event Detection）: DCASE Task 4系データセット、10クラス（Alarm_bell_ringing, Blender, Cat, Dishes, Dog, Electric_shaver_toothbrush, Frying, Running_water, Speech, Vacuum_cleaner）、10秒クリップ、`DESED_synthetic` + `DESED_public_eval`（Zenodo）。リポジトリ `turpaultn/desed` は **MIT バッジ**（README）。ただし実データはYouTube/Freesound/Ina等の混在で、各ソースの利用条件を別途確認する必要がある。
- Stage 11の扱い: **Phase 1調査のみ**。今回はDESEDをダウンロード・評価に使わない（ライセンス確認とデータ取得設計が未完了のため）。DCASE/SEDで標準的な後処理（median filtering、double-threshold hysteresis、minimum duration、gap merging、CRNN/TCN）はアルゴリズムとしてPhase 4のA〜Jに取り込む（**アルゴリズム応用**でありDESEDデータ利用ではない）。

### 5.3 時系列後処理・イベント状態機械（モデル不要）
- 標準的手法: 移動平均/中央値フィルタ、クラス別閾値、二重閾値（ヒステリシス）、最短継続時間、ギャップ結合（同一イベント統合）、リフラクタリ/再確認、背景音モデル、適応閾値。
- Stage 11の扱い: **B2**。純Java `AcousticEventStateMachine`（後述のPhase 4/7で実装）とPythonミラーを同一テストベクタでパリティ検証する。

---

## 6. ライセンス・入手性サマリ（Phase 1時点）

| モデル/技術 | コード | 重み | 学習/評価データ | 入手性 (2026-12-20) | Stage 11扱い |
|---|---|---|---|---|---|
| YAMNet TFLite | Apache-2.0 | Apache-2.0 | AudioSet (ont.: CC-BY-4.0; audio再配布不可) | 公開URL取得可 | A1: 実測ベースライン |
| AST | BSD-3-Clause (HF model) | BSD-3-Clause | AudioSet | HF取得可 | B1: 実測教師 |
| CLAP (`larger_clap_general`) | CC0-1.0 (GitHub) | Apache-2.0 | LAION-Audio-630K（混在） | HF取得可 | B1: 実測教師 |
| PANNs (Cnn14) | MIT | 公式配布 (Zenodo; ライセンスは配布元確認) | AudioSet | 取得可（要確認） | B1: 実測候補 |
| PaSST | Apache-2.0 | 要確認 | AudioSet | 推論コードlicense不明 | 調査のみ・未測定 |
| BEATs | MIT | torchaudio配布（要確認） | AudioSet | 試行可 | B1: 入手時のみ実測 |
| AudioMAE | CC BY-NC 4.0 | HF第三者CC-BY-4.0 | AudioSet | 取得可 | 調査のみ（NC） |
| EfficientAT | 不明 (GitHub 404) | 不明 | AudioSet | 入手不可 | 調査のみ・未測定 |
| Silero VAD v5 | MIT | MIT | 公開音声 | 2.2MB取得可 | A2: 実測VAD |
| WebRTC VAD | BSD-3-Clause | N/A | なし | 取得可 | 調査のみ |
| pyannote 3.1 / seg3.0 | MIT | MIT (**gated**) | 公開+自社 | gated | 調査のみ・未使用 |
| SenseVoiceSmall int8 | MIT (repo) | FunASR MODEL_LICENSE | 公開音声 | 239MB取得可 | A5: ASR共存評価 |
| Whisper-large-v3-turbo | MIT | MIT | 公開音声 | 取得可 | 引用のみ |
| sherpa-onnx | Apache-2.0 | N/A | N/A | 既存Android AAR / pip | 実行基盤 |
| Demucs | MIT | MIT | MUSDB等 | 取得可 | C1: 再実験しない |
| DESED / DCASE | MIT (repo) | — | ソース混在（要確認） | 未取得 | 調査のみ |

---

## 7. Stage 11 の技術選定（Phase 1結論）

1. **ベースライン**: YAMNet TFLite（A1）+ Engawa `SoundWindow`/`AcousticEvents` 写像（A9）。
2. **教師比較（Phase 3）**: YAMNet vs AST vs CLAP vs PANNs（+入手できればBEATs）。PaSST/AudioMAE/EfficientAT/pyannoteは調査のみ（理由を明記）。CLAPはゼロショット、他は公開重み + 必要最小限の線形/マルチラベルヘッドで評価し、大規模再学習はしない。
3. **蒸留（Phase 7）**: Phase 3で「教師がYAMNet/既存Stage 9生徒より明確に優位」と確認できたスコア/特徴のみを蒸留対象にする。蒸留せずYAMNet + 状態機械で十分なら、その結論を明記し新モデルを必須にしない。
4. **VAD・会話（Phase 6）**: Silero VAD v5（A2）+ ヒステリシス/状態機械。チャネル情報なしの話者役割判定は unknown 棄権を基本とする。
5. **ASR（Phase 6）**: SenseVoiceSmall int8（A5）+ VADゲート。台湾華語は合成TTS（CC-BY-SA-4.0）で補助確認。
6. **分離**: Demucsは再実験しない（C1）。軽量分離は必要性が実測で示されるまで導入しない。

---

## 8. 未確認・限界（Phase 1時点）
- EfficientAT は取得不可、PaSST推論コードはライセンス不明、BEATs重みのライセンス文言は実行環境で確認が必要。
- pyannoteはgatedのため今回未使用。
- DESED/DCASEデータはソース別ライセンス未確認のため未使用。
- 実ゲーム・実アニメ音声は権利・取得制約のため未使用（合成混合での制御評価のみ、ドメインギャップは未検証）。
- ここに記載した既存実測値はすべて既存研究の引用であり、Stage 11の新規実測ではない（Stage 11の数値はPhase 3以降の結果ファイルに記載）。

---

## 9. Stage 11 実測後の更新（2026-12-20）
- **実行できたモデル**: YAMNet TFLite（MediaPipe、4,126,810 B）、AST (HF, 86,187,264 params)、CLAP (`laion/larger_clap_general`, 193,913,882 params, 512-d)、PANNs Cnn14 DecisionLevelMax（81,837,071 params、公式`Cnn14_mAP=0.431.pth`とmissing/unexpected 0で互換、framewise 100Hz）、Silero VAD v5 ONNX（2,204,103 B、`silero-vad 6.3 onnx=True`）、SenseVoiceSmall int8 ONNX（sherpa-onnx 2.0.4）。
- **実行できなかったモデル（未測定）**: BEATs（`torchaudio 2.11.0` に `torchaudio.pipelines.BEATs` なし、公式HFチェックポイントも未確認）、PaSST（`passt_hear21`ライセンス不明・重み未確認）、AudioMAE（コードCC BY-NC 4.0）、EfficientAT（GitHub 404）、pyannote（HF gated）。DESED/DCASEはデータ条件未確認のため未使用。
- **実測からの技術的示唆**:
  - YAMNet TFLiteはホストCPUで5秒クリップ（0.96s窓×10）あたり14.9ms、L4でAST 36.1ms/clip・CLAP 55.0ms/clip（batch8）。軽量性ではYAMNetが圧倒的。
  - 大規模教師はクリーン分類・校正・未知音AUROCで強い（CLAP top1 .946 / ECE .011 / unknown AUROC .823）が、5秒窓によるイベント検出はonset MAE 1.4–1.6s・Precision .09–.15に留まる。フレーム単位線形プローブ（PANNs/YAMNet）は時間ジッタで誤発火が多い。
  - Silero VAD v5はBGM下でも安定（BGM+3dBでseg F1 .808、turn gap長 .972）し、ASR非音声幻覚を100%→4.17%に削減。既存SoundWindow(-49dB)はBGM0dBでseg F1 .281に崩壊。
  - 音源分離（Demucs等）はPhase 1調査のみで再実験せず（C1）。今回の音響イベント・会話タイミング評価でも分離を前提としない構成で一定の改善を確認した。
