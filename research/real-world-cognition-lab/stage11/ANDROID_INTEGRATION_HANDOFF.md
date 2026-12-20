# Android統合ハンドオフ（ANDROID_INTEGRATION_HANDOFF）— Stage 11

- 研究ブランチ: `research/stage11-acoustic-understanding`（成果物のみ。既存Androidアプリ・`main`は未変更）。
- 実行検証: Colab L4 GPU / Linux x86 CPU のみ。**Motorola edge 40等のAndroid実機・実ゲーム/実アニメ音声・AudioPlaybackCapture/DRM環境での検証は未実施**。
- 結論: 即時採用できる安全な改善は **Silero VAD v5（MIT, 2.2MB ONNX、既存 sherpa-onnx AAR 経由）+ 純Javaイベント状態機械 + `audio_available` ゲート**。イベント検出の研究最良は student9+CLAP 融合（GPU研究）だが、モバイル単体では **既存 Stage 9 Conformer-lite（2.37MB, 研究/非商用限定）** が YAMNet+線形プローブや新規 TinyTCNStudent を上回る。ただし全モデルともPhase 8目標（P/R≥.8, FA≤2/min等）は未達のため、**重要反応の自動実行には使わず、候補提示・保留・conflict abstain の補助**に限定する。

## 1. 推奨アーキテクチャ（段階導入）

| Tier | コンポーネント | サイズ / ライセンス | 測定性能（合成混合・ホスト実測） | 備考 |
|---|---|---|---|---|
| **Tier 0 既存維持** | YAMNet TFLite（MediaPipe、任意DL） | 4,126,810 B / Apache-2.0 | 521クラス出力。5秒クリップ処理 14.9ms（L4環境CPU, 0.96s窓×10） | 既存 `YamNet.java` を維持。12グループAcousticEventsはBGM/会話で誤発火が多い |
| **Tier 1 推奨（追加ネイティブ依存なし）** | **Silero VAD v5 ONNX**（`sherpa-onnx` 既存AAR内ONNX Runtime） | 2,204,103 B / MIT | BGM下turn-gap検出 0.68–0.75（短い間）/ .93–1.0（長い間）、frame F1 ~.90、ASR幻覚 100%→4.17% | `silero_vad.onnx` を既存AARで実行。見つからない/破損時は既存 `SoundWindow(-49dB)` にフォールバック（ただしBGM崩壊に注意） |
| **Tier 1 推奨** | **純Java `AcousticEventStateMachine`** + `AcousticFusionGate`（`scripts/java/AcousticEventStateMachine.java`） | 0 B（コードのみ、依存なし） / プロジェクト内 | Python<->Javaパリティ 2/2（`tests/test_state_machine_parity.py`）。ヒステリシス/最短継続/ギャップ統合/不応期/音声欠落ゲート | イベント後処理に必須。閾値・設定は下記 |
| **Tier 2 研究用（要ライセンス再学習）** | 既存 Stage 9 Conformer-lite student（2.37MB, 597,706 params, 25fps×250クラス出力） | 2,430,794 B / **研究・非商用限定（ESC-50由来）** | Phase 4最終decoder（G構成, student9単体）: test P .493 / R .349 / F1 .409 / onset MAE .663s / dup 1.8% / FA 3.23/min / BGM-only 3.25/min | 既存研究ブランチの重み。商用配布前にCC0/CC-BY/許諾データで再学習が必要。Android移植（ONNX/TFLite/Java前処理）は未検証 |
| **Tier 2 研究用（不採用）** | TinyTCNStudent（Phase 7新規KD, 220,578 params） | fp32 882KB / **INT8 ONNX 239,841 B**（fp32 ONNX 883,450 B） | 3,200 step KD（教師CLAP）: val F1 .3179、test P .331 / R .274 / **F1 .300** / onset 1.398s / dup 12.6% / BGM-only 9.63/min。INT8量子化パリティ max diff .0347 / mean .00175、CPU 3.92ms/clip（host） | **性能が既存student9/CLAPに劣るため採用せず**。研究用成果物として `weights/`（research-only）に保管可。ONNX Runtimeは既存AARに含まれるが統合未検証 |
| **Tier 3 GPU研究のみ** | CLAP teacher / AST / PANNs Cnn14 / J融合（student9+CLAP） | 数百MB–GB級 / Apache-2.0・BSD-3・MIT | Phase 4 J: test P .714 / R .610 / F1 .658 / FA 2.22/min / BGM-only 1.38/min / dup 0.3% / onset 1.23s | 端末非搭載。CLAPはGPU教師・クラウド研究のみ |
| **Tier 1 既存ASR** | SenseVoiceSmall int8 ONNX（既存任意DL） | 239MB / モデル: FunASR MODEL_LICENSE | VAD gate full: CER/WER clean .1516 / BGM0 .1689 / BGM+3 .1801（noVADと同一、幻覚100%→4.17%） | `language="auto"`。VADは**ゲートのみ**に使用し、区間分割デコードはCERを悪化させるため行わない。感情タグは事実扱いしない |

### 端末で動く推奨フロー
1. **音声取得**: mic入力と `AudioPlaybackCapture`（または既存の音声キャプチャ経路）を分離。チャネル情報が無い場合は「user発話かゲーム内発話か」を unknown として**応答を棄権**（音響のみでの役割判定は不可）。
2. **VAD**: Silero VAD v5 (32msフレーム) → 純Java状態機械（high .5 / low .3 / min_speech 160ms / merge gap 224ms）または標準 `get_speech_timestamps`（pad 60ms）。フレーズ確定は「無音 ≥0.4秒 + 0.2秒後の再確認」で行い、**短い間（<0.6秒）はbarge-in/発話終了とみなさない**。
3. **イベント検出**: YAMNet TFLite（Tier 0）または研究用student9（Tier 2）のフレーム確率を、`AcousticEventStateMachine` でイベント化。Phase 4の設定例: `smooth=3, high=0.5, low=0.05, min_dur=0.1s, merge_gap<=0.4s`（Phase 4最適値0.9sは反復音を吸収するため**反復音を拾いたい場合は0.4s以下に制限**）, `bg_win=3.0s, bg_beta=0.4`, `adapt_gain=0`（適応閾値は今回不採用）。
4. **反応ゲート**: `audio_available < 0.5 → 音響寄与0`、視覚シグナルは不変（Java `applyAudioGate`/`combineWithVisual`）。重要度は urgent（危険/警告/泣き/叫び）と positive（笑い/拍手）を非対称に扱い、**不確実時は abstain**。
5. **ASR**: VADが発話を検出した場合のみ既存 SenseVoice で**クリップ全体/十分な長さの文脈**をデコード。無音・BGM・雑音ではデコードしない。
6. **フォールバック**: Silero ONNXが読めない/失敗時は既存 SoundWindow へフォールバックするが、BGM下でturn gapが崩壊するため「重要イベント反応の自動実行はしない」に格下げする。

## 2. 実測コンポーネントサイズ・速度・ライセンス

| ファイル | サイズ | ライセンス | 取り扱い |
|---|---:|---|---|
| `yamnet.tflite` | 4,126,810 B | Apache-2.0 | Android既存の任意ダウンロード（SHA-256 `4d8b4a53…84faf`） |
| `silero_vad.onnx` | 2,204,103 B | MIT | `sherpa-onnx` 既存AARで利用可。**Tier 1推奨** |
| `s9_audio_student_improved.pt`（Stage 9既存） | 2,430,794 B | 研究・非商用（ESC-50由来） | 評価のみ。商用前に再学習必須 |
| `tiny_student_int8.onnx`（Stage 11新規・不採用） | 239,841 B | 研究・非商用（ESC-50由来） | 研究成果物。性能不足のため統合しない |
| `sensevoice_model.int8.onnx` + tokens | 239,233,841 B + 315,894 B | FunASR MODEL_LICENSE | 既存のユーザー同意任意DL。同梱しない |
| `AcousticEventStateMachine.java` | ソースのみ（0 Bモデル） | プロジェクト内 | そのままAndroid Javaへ移植可能（依存なし） |

- ホストCPU遅延は端末性能ではない（例: TinyTCN INT8 ONNX CPU 3.92ms/clip、YAMNet 5sあたり14.9ms）。**ARM64実機のレイテンシ・PSS・発熱・電池は未検証**。

## 3. 統合時の制約・注意（必ず守る）
1. **ライセンス境界**: ESC-50 (CC-BY-NC-4.0) 由来で学習したプローブ・student9・TinyTCNを商用/本番APKに同梱しない。再学習はCC0/CC-BY/Apache-2.0/自社許諾音声のみで行う。SenseVoice重みはFunASR MODEL_LICENSEの確認が別途必要。YAMNet(Apache-2.0)・Silero VAD(MIT)・純Javaコードは現行の許容範囲。
2. **既存製品・main変更禁止**: 本Stage 11は研究ブランチのみ。Android実装は別PR・別承認で行う。
3. **音声欠落耐性**: `audio_available=false`／マイク・再生キャプチャ失敗時に音響イベントを絶対に生成せず、視覚系の動作・スコアを変更しない（`AcousticEventStateMachine.applyAudioGate` + `tests/test_state_machine_parity.py` の `--gate-test` で検証済み）。
4. **過剰反応防止**: Phase 8連続試験でも P/R≥.8・FA≤2/min・BGM≤0.5/min は未達（`CONTINUOUS_AUDIO_REPORT.md`）。**音響単独で身体反応・自動発話を実行せず**、abstain/候補提示に留める。特に反復音・低音量・雑音/会話中の誤発火が残る。
5. **DRM/プライバシー**: AudioPlaybackCaptureはDRM保護・キャプチャ拒否アプリでは取得不能。マイク常時ONにしない。生音声は保存・送信しない（特徴量/イベントのみ、既存の同意・プライバシー規定に従う）。
6. **ASR品質**: VADゲートは「全文脈デコード」にのみ使い、区間分割デコードはしない。台湾華語は実話者データで未検証（合成TTS 25クリップのみ）。

## 4. 実機検証チェックリスト（未実施）
- [ ] Motorola edge 40等ARM64実機で Silero VAD + YAMNet + SenseVoice 同時稼働時のRTF・レイテンシ・PSS/VRAM。
- [ ] 60分連続セッションでの発熱・バッテリー消費・サーマルスロットリング。
- [ ] `AudioPlaybackCapture` の実ゲーム/動画アプリ互換性・DRMアプリでの挙動・マイクとの併用。
- [ ] 実ゲーム/実アニメ/実映画音声（権利許諾済み）でのイベントRecall/Precision/誤発火・onset精度。
- [ ] 音声キャプチャ強制停止時の視覚フォールバック・UI挙動。
- [ ] 台湾華語・日本語・英語の実話者発話・BGM混合でのASR CER/WERとターン制御。
- [ ] 商用配布用の再学習（ESC-50除外）とライセンスレビュー完了。
