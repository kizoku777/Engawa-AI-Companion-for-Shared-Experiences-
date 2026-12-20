# ライセンス・蒸留適法性監査（LICENSE_AUDIT）— Stage 11

- 監査日: 2026-12-20 (JST)。Phase 1 時点の初版であり、Phase 3/7 の実測・蒸留後に使用モデル/重み・生成物を追記して確定する。
- 原則: **コード / 重み / 学習データ・評価データ** を分離。モデルの出力を蒸留に使えるか、重みをAndroidアプリに同梱できるか、を別々に判定する。本監査は法的助言ではなく研究運用上の整理である。

## 1. モデル・コード

| モデル/技術 | ソース・固定 | コードライセンス | 重みライセンス | 蒸留利用 | Android同梱 | 備考 |
|---|---|---|---|---|---|---|
| YAMNet TFLite | MediaPipe `yamnet.tflite` (`storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite`) | Apache-2.0 (TensorFlow Models / MediaPipe) | Apache-2.0 | 可 | **既存どおり任意ダウンロード**（SHA-256検証） | 既存Android資産。AudioSet学習（AudioSet音声自体は再配布不可） |
| AST | `MIT/ast-finetuned-audioset-10-10-0.4593` | BSD-3-Clause (HF model card) | BSD-3-Clause | 可（著作権表示保持） | 非現実的（346MB, GPU） | GPU教師 |
| CLAP | `laion/larger_clap_general` / code `LAION-AI/CLAP` | CC0-1.0 (GitHub) | Apache-2.0 (HF) | 可（Apache-2.0表示保持） | 非現実的（~700MB, GPU） | 学習データLAION-Audio-630Kはソース混在、配布物自体のライセンスは上記 |
| PANNs (Cnn14等) | `qiuqiangkong/audioset_tagging_cnn` + Zenodo 3987831 | MIT | 公式配布物（MIT repo経由; 配布元の表記を保持） | 可 | 研究用（サイズ大） | 実行時にチェックポイント取得元・ライセンスを`setup_status.json`へ記録 |
| BEATs | `microsoft/unilm` (MIT) / torchaudio pipeline | MIT | torchaudio配布物（実行時にライセンス確認） | 確認後に可 | 非現実的 | 未確認のまま蒸留教師にしない |
| PaSST | `kkoutini/PaSST` (Apache-2.0) / `passt_hear21` (license不明) | Apache-2.0 / 一部不明 | 未確認 | **不可（確認まで）** | 不可 | 調査のみ・未測定 |
| AudioMAE | `facebookresearch/AudioMAE` | **CC BY-NC 4.0** | HF第三者重み CC-BY-4.0 | 非商用のみ（Android/commercial不可） | 不可 | 調査のみ |
| EfficientAT | `fh427/EfficientAT` (GitHub API 404) | 不明 | 不明 | 不可 | 不可 | 入手不可・未測定 |
| Silero VAD v5 | `snakers4/silero-vad` ONNX | MIT | MIT | 可 | **可**（~2.2MB ONNX, 既存`sherpa-onnx` AARで実行、MIT表示保持） | Perception Lab推奨・Stage 11 VAD第一候補 |
| pyannote 3.1 / seg3.0 | `pyannote/pyannote-audio` / HF | MIT | MIT (**gated**) | 条件同意が必要 | 非現実的 | 今回は未使用 |
| Whisper-large-v3-turbo | `openai/whisper-large-v3-turbo` | MIT | MIT | 引用のみ | 非現実的（1.6GB, GPU） | 既存数値の比較参照 |
| SenseVoiceSmall int8 | `FunAudioLLM/SenseVoiceSmall` / `csukuangfj/sherpa-onnx-sense-voice-...` | MIT (GitHub repo) | **other (FunASR MODEL_LICENSE)** | **安易な商用蒸留は不可（要レビュー）** | 既存どおりユーザー同意の任意ダウンロード（同梱しない） | Android既存ASR。Stage 11では評価利用のみ |
| sherpa-onnx | `k2-fsa/sherpa-onnx` | Apache-2.0 | — | — | 既存AAR | 実行基盤 |
| Demucs | `facebookresearch/demucs` | MIT | MIT | **C1で否定済み・再実験しない** | 不採用 | 学習データMUSDB等 |
| Open-Unmix / Spleeter / Asteroid | 各GitHub | MIT | 各配布元 | 調査のみ | 不採用 | Stage 11主線外 |
| WebRTC VAD | WebRTC | BSD-3-Clause | — | — | 候補だが未使用 | 調査のみ |
| Stage 8/9 Conformer-lite 生徒 | 既存研究ブランチ `weights/` | 本プロジェクト内研究物 | 研究物（ESC-50 CC-BY-NC系素材で学習） | 評価のみ | **非商用研究のみ** | 再学習せず評価基準として利用 |

## 2. データセット

| データセット | ライセンス | 商用利用 | 蒸留・学習への利用 | Git/APK同梱 | 備考 |
|---|---|---|---|---|---|
| ESC-50 | **CC-BY-NC-4.0** | **不可（非商用研究のみ）** | 非商用研究の学習・評価のみ可。ESC-50由来学習モデルは研究限定 | 生音声は**禁止**（gitignore） | 2,000 clips, 50 classes |
| FSD50K selected subset | **CC0-1.0 (2,789) / CC-BY-3.0 (2,787)** のみ | 可（CC-BYは表示義務） | 可 | 生音声は禁止 | `inputs/fsd50k_selected_manifest.csv` SHA-256 `8cf48223…3da697` |
| google/fleurs (ja/en/zh) | CC-BY-4.0 | 可（表示義務） | 可（評価・学習） | 生音声は禁止 | 発話・会話・ASR評価 |
| Taiwan Mandarin TTS 24k subset | CC-BY-SA-4.0 | 条件付き（ShareAlike） | 評価利用のみ、改変物の配布なし | 生音声は禁止 | **合成音声**・2声のみ。台湾華語の補助確認 |
| AudioSet (学習元) | ontology CC-BY-4.0 / 音声クリップはYouTube利用規約 | 音声再配布不可 | モデル重みは各モデルライセンスに従う | — | 生クリップは取得・配布しない |
| DESED / DCASE | repo MIT但しデータソース混在・未確認 | 未確認 | 今回は未使用 | — | Phase 1調査のみ |
| Blender Open Movies (参考) | CC-BY (2.5/3.0) | 可（表示義務） | 今回は未使用 | 生メディア禁止 | Stage 9で利用済み・Stage 11は合成混合のみ |

## 3. 蒸留の適法性・運用ルール（Stage 11）
1. **蒸留教師候補は Apache-2.0 / MIT / BSD-3-Clause のものに限定**（YAMNet, AST, CLAP, PANNs, BEATs(確認後)）。AudioMAE (CC BY-NC) や PaSST (重み不明) は教師にしない。SenseVoice出力（FunASR MODEL_LICENSE）を商用蒸留に使わない。
2. **学習データの制約はモデルに継承される**: Stage 11でESC-50系音声を少しでも学習に使ったモデル（既存Stage 8/9生徒含む）は **研究・非商用限定**。`LICENSE_AUDIT.md`・`FINAL_REPORT.md`・`ANDROID_INTEGRATION_HANDOFF.md` に明記し、商用配布前にCC0/CC-BY/Apache-2.0/自社許諾音声のみで再学習する。
3. Androidへの即時推奨候補は **Silero VAD v5 (MIT)** と既存 **YAMNet (Apache-2.0)** の再利用、および純Java状態機械。新規学習の重みをAndroidに同梱する場合は上記研究限定を解除できるデータで再学習したものに限る。
4. Drive/Colab一時領域の生音声・大容量特徴キャッシュはコミットしない（`.gitignore`）。出力JSON/CSV/MDと小さいスクリプト・テストのみコミットする。
5. 有料APIは0回。クラウドAPI出力の蒸留なし。

## 4. 監査チェックリスト（Phase 3/7後に更新）
- [ ] 実際に使用した教師のHFリビジョン/SHAとライセンスを `results/setup/setup_status.json` に記録したか。
- [ ] 蒸留元教師・蒸留生徒・学習データの3層でライセンスを記録したか。
- [ ] 新規学習した重みの学習データ（ESC-50/FSD/FLEURS等）と商用可否を明記したか。
- [ ] 生メディア・NPZキャッシュがgit履歴に含まれていないか（`git status`/`git ls-files`確認）。
- [ ] 第三者のコード/重みをコピーした場合のNOTICE表示を記載したか。
