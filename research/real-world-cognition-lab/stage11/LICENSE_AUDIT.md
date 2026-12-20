# ライセンス・蒸留適法性監査（LICENSE_AUDIT）— Stage 11（確定版）

- 監査日: 2026-12-20 (JST)。Phase 1初版を実測・学習・エクスポート結果で更新した確定版。
- 原則: **コード / 重み / 学習データ・評価データ** を分離。モデル出力の蒸留可否、重みのAndroid同梱可否を別判定とする。本監査は法的助言ではなく研究運用上の整理である。
- 確認方法: HuggingFace API / GitHub API / 配布元README・LICENSEの直接確認（2026-12-20）。

## 1. 実際に使用したモデル・コード

| モデル/コード | 取得元・固定 | コードライセンス | 重みライセンス | 蒸留利用 | Android同梱 | 実測での扱い |
|---|---|---|---|---|---|---|
| **YAMNet TFLite** | MediaPipe `.../audio_classifier/yamnet/float32/1/yamnet.tflite`（4,126,810 B, SHA-256 `4d8b4a53…84faf`） | Apache-2.0 (TensorFlow Models / MediaPipe) | Apache-2.0 | 可 | **既存どおり任意ダウンロード**（既存Android資産） | Phase 3ベースライン（521クラス TFLite、0.96s窓） |
| **AST** | HF `MIT/ast-finetuned-audioset-10-10-0.4593`（86,187,264 params, 約346MB） | BSD-3-Clause (HF model card) | BSD-3-Clause | 可（著作権表示保持） | 不可（GPU・大容量） | Phase 3教師（embedding 768 + 線形プローブ、window 5s/1s hop） |
| **CLAP** | HF `laion/larger_clap_general`（193,913,882 params, 512-d audio embedding, 約776MB） / code `LAION-AI/CLAP` | CC0-1.0 (GitHub) | Apache-2.0 (HF model card) | 可（Apache-2.0表示保持） | 不可（GPU・大容量） | Phase 3教師（ゼロショット + 線形プローブ）、**Phase 7 KD教師**（clean top1 .946 / event F1 .477で相対優位） |
| **PANNs Cnn14** | `qiuqiangkong/audioset_tagging_cnn`（GitHub）+ Zenodo record 3987831 `Cnn14_mAP=0.431.pth`（327,428,481 B, SHA-256 `0dc499e4…34b31`） | MIT (repo) | 公式配布物（配布元README記載のZenodo、リポジトリMIT） | 可 | 不可（327MB・GPU） | Phase 3教師（`Cnn14_DecisionLevelMax` framewise 100Hz、527クラス） |
| **Silero VAD v5** | `snakers4/silero-vad` ONNX（2,204,103 B, SHA-256 `f6f4407b…09b31`）、pip `silero-vad 6.3` | MIT | MIT | 可 | **可**（~2.2MB ONNX、既存`sherpa-onnx` AARで実行可能） | Phase 6 VAD（標準 + 状態機械）、ASRゲート |
| **SenseVoiceSmall int8** | `csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17`（`model.int8.onnx` 239,233,841 B, SHA-256 `c71f0ce0…2cd51`、`tokens.txt` 315,894 B） | `FunAudioLLM/SenseVoice` GitHub は MIT | **HF model card license: other（FunASR MODEL_LICENSE）** | **安易な商用蒸留は不可（要レビュー）** | 既存どおりユーザー同意の任意ダウンロード（同梱しない） | Phase 6 ASR共存評価（評価利用のみ、蒸留には不使用） |
| **sherpa-onnx** | Python wheel 2.0.4 / 既存Android AAR | Apache-2.0 | — | — | 既存 | ONNX実行基盤 |
| **Stage 8/9 Conformer-lite 生徒** | 既存研究ブランチ `research/stage9-integrated-perception` `5f157e6` の `weights/phase4/s9_audio_student_improved.pt`（597,706 params, 2,430,794 B, SHA-256 `e252f9f2…0928da`） | 本プロジェクト内研究物 | 研究物（ESC-50 CC-BY-NC由来素材で学習済み） | 評価のみ | **非商用研究のみ** | Phase 3/4/5/8の既存生徒ベースライン（**再学習せず**） |
| **TinyTCNStudent（新規KD生徒, Phase 7）** | 本Stage 11で learning（CLAP教師のsoft+hardラベル、ESC-50 train由来混合物 2,200クリップ） | 本プロジェクト内研究コード | **研究/非商用限定**（ESC-50 CC-BY-NC-4.0由来データで学習） | — | **商用/本番APK不可**。研究用成果物としてのみ保存 | Phase 7 `phase7_results.json` / `tiny_student_int8.onnx`（研究用・必要時のみコミット） |
| **5つの線形プローブ**（YAMNet 521→50、PANNs 527→50、AST 768→50、CLAP 512→50、student9除く） | 本Stage 11で ESC-50 train clean 800 + train mixes 800 から学習 | 研究コード | ESC-50由来学習のため**研究/非商用限定** | — | 研究用のみ（YAMNetプローブは26,100 params ≈ 0.03–0.10MB） | Phase 3/4/5/7 |
| Demucs | `facebookresearch/demucs` | MIT | MIT | **C1で否定済み・再実験しない** | 不採用 | 未使用（再実験せず） |
| BEATs | `microsoft/unilm` MIT / `torchaudio.pipelines.BEATs` | MIT | 取得環境で未利用（`torchaudio 2.11.0` に BEATs pipelineなし） | 未使用 | — | **未測定**（調査のみ） |
| PaSST | `kkoutini/PaSST` Apache-2.0 / `passt_hear21` license未確認 | 一部不明 | 未確認 | 不可 | 不可 | **未測定**（調査のみ） |
| AudioMAE | `facebookresearch/AudioMAE` | **CC BY-NC 4.0** | HF第三者CC-BY-4.0 | 非商用のみ | 不可 | **未測定**（調査のみ・NC） |
| EfficientAT | `fh427/EfficientAT`（GitHub API 404） | 不明 | 不明 | 不可 | 不可 | **未測定**（入手不可） |
| pyannote 3.1 / seg3.0 | HF gated | MIT | MIT（gated） | 条件同意が必要 | 不可 | **未使用**（未同意） |
| Whisper-large-v3-turbo | `openai/whisper-large-v3-turbo` | MIT | MIT | 引用のみ | 不可 | 既存Perception Lab値の引用のみ |
| DESED/DCASE | repo MIT、データソース混在 | MIT | 未確認 | 未使用 | — | 調査のみ |
| Open-Unmix / Spleeter / Asteroid / WebRTC VAD | 各OSS | MIT / BSD-3 | — | 未使用 | — | 調査のみ |

## 2. データセット（実取得・検証結果）

| データセット | 取得・検証 | ライセンス | 商用利用 | 扱い |
|---|---|---|---|---|
| **ESC-50** | zip取得・展開、**2,000 wav**、meta確認 | **CC-BY-NC-4.0** | **不可（非商用研究のみ）** | 2,000クリップを学習/評価に使用（fold split）。生音声はGit管理外。ESC-50由来の学習重みは研究限定 |
| **FSD50K 選定サブセット** | `inputs/fsd50k_selected_manifest.csv`（SHA-256 `8cf48223…3da697`）に基づき **5,576/5,576 wav** 取得・各ファイルSHA-256検証（初回HTTP 429で96件失敗→低並列リトライで全件成功、残0） | **CC0-1.0 (2,789) / CC-BY-3.0 (2,787) のみ** | 可（CC-BYは表示義務） | BGM・イベント・未知音プール（eval/dev分離）。生音声はGit管理外 |
| **google/fleurs** (ja_jp/en_us/cmn_hans_cn) | test tar.gz 取得・展開、wav数 **650 / 647 / 945**（TSV行数と一致）、CC-BY-4.0 | CC-BY-4.0 | 可（表示義務） | 評価のみ（先頭60 val / 次60 test、ASR 15発話/言語）。学習には不使用。生音声Git管理外 |
| **Taiwan Mandarin TTS 24k** (`justin0711/taiwan-mandarin-tts-24k`) | datasets-server `first-rows` から **female 25クリップ**取得（male splitはAPI 501で未取得、`/rows`は422）、CC-BY-SA-4.0 | CC-BY-SA-4.0 | 条件付き（ShareAlike） | **合成TTS音声・評価のみ・Git非配布**。台湾華語の補助確認で、実話者音声の代替ではない |
| AudioSet | ontology CC-BY-4.0 / 音声はYouTube | — | 再配布不可 | 生クリップは不使用（教師モデルの学習元としてのみ言及） |
| Blender Open Movies | 今回は未取得（Stage 7–9で使用済み） | CC-BY (2.5/3.0) | 可 | Stage 11では未使用 |
| 有料API (DeepSeek等) | **0回** | — | — | 出力の蒸留なし |

## 3. 蒸留の適法性・運用ルール（Stage 11実施結果）
1. **蒸留教師**: Phase 3/4で最良教師は **CLAP (`laion/larger_clap_general`, Apache-2.0)**（event F1 .4767 vs 既存最良 student9 .4088、advantage +.0679 ≥ 0.02）。Apache-2.0モデルの出力をKD教師に使用可（Apache-2.0表示を保持）。AST(BSD-3)/PANNs(MIT)/YAMNet(Apache-2.0)も研究評価に使用。
2. **蒸留生徒の学習データ**: ESC-50 train (CC-BY-NC-4.0) + FSD50K dev-train (CC0/CC-BY-3.0) の合成混合物。したがって **TinyTCNStudent と全線形プローブは研究・非商用限定**。商用配布・本番APK同梱の前に、ESC-50を除いたCC0/CC-BY/Apache-2.0/自社許諾データのみで再学習が必要。
3. Androidへの即時推奨候補は **Silero VAD v5 (MIT)**、既存 **YAMNet (Apache-2.0)**、**純Java `AcousticEventStateMachine`**（モデル重み0バイト）、既存SenseVoice(SenseVoiceのモデルライセンスに従う既存任意DL)。TinyTCNStudent(INT8 ONNX)は研究用成果物であり、商用・実機展開にはデータ再学習と実機検証が必要。
4. **SenseVoice出力の蒸留なし**（評価利用のみ）。RAVDESS等の感情データは未使用（感情推定は行わない）。
5. 生音声・生映像・大容量NPZはすべてGit管理外（`.gitignore`）。Git追跡はコード・結果JSON/CSV/MD・小さい研究用成果物のみ。`scripts/check_artifacts.py` で生メディア混入を検査する。

## 4. 監査チェックリスト
- [x] 使用教師のHF名・SHA-256/サイズを `results/setup_status.json` と `DATASET_MANIFEST.json` に記録した。
- [x] 蒸留元教師(CLAP, Apache-2.0)・蒸留生徒(TinyTCNStudent)・学習データ(ESC-50 NC + FSD50K CC0/CC-BY)の3層でライセンスを記録した。
- [x] 新規学習した重みの学習データと商用可否を明記した（研究/非商用限定）。
- [x] 生メディア・NPZキャッシュがGitに含まれないことを `scripts/check_artifacts.py` で確認した。
- [x] サードパーティコード/重みはコピー同梱せず、各環境で公開配布元から取得する手順にした（`REPRODUCE.md`）。
- [x] 未使用モデル（PaSST/AudioMAE/EfficientAT/pyannote/BEATs/DESED）は「未測定・理由」を明記し、ライセンス不明のものを蒸留に使っていない。
