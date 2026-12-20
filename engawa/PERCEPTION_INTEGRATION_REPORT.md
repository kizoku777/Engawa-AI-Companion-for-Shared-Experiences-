# Perception Integration Report — Phase 5（Unified Engawa Experience）

対象: `integration/unified-engawa-experience` / 基点 `147f6db` + Phase 1 fix `3af672f` + 採用 UX/描画統合
既定: **`unifiedPerception` は OFF**。追加の有料 API 呼び出し・新規モデル重み・新規 Gradle 依存はない。新規の音声/画像処理は既存の `MuseOverlay` 観測経路と既存の同意・プライバシー・予算・熱ゲートの内側でのみ動く。

## 1. 参照研究と採否

| ソース | 固定コミット | 確認した資料 | 採否 |
|---|---|---|---|
| Stage 11 Robust Acoustic Event Understanding | `research/stage11-acoustic-understanding` = `1982e06` | `research/real-world-cognition-lab/stage11/{FINAL_REPORT,ANDROID_INTEGRATION_HANDOFF,LICENSE_AUDIT}.md` | **純 Java のロジックのみ採用**: `AcousticEventStateMachine`（ヒステリシス・最短継続・ギャップ統合・不応期・音声欠落ゲート）と `audio_available < 0.5 → 音響寄与 0` の考え方。研究見出し: 音響イベント検出は全モデルで目標未達（P/R≥.80, FA≤2/min 等）、音響単独で身体反応・自動発話をトリガーせず候補/保留/棄権に限定すべき。重み（student9 / TinyTCN / CLAP / AST）は**非同梱** |
| Stage 13 GPU Teacher Distillation & Semantic Experience Understanding | `research/stage13-teacher-distillation`（レビュー時 `6520386`、最新 `added38`） | `research/real-world-cognition-lab/stage13/{FINAL_REPORT,ANDROID_INTEGRATION_HANDOFF,LICENSE_AUDIT}.md` | **不採用**。GPU セッション取得不可で VLM 教師比較・ユーモア蒸留は未実行。CPU 実測の DINOv2-small 教師は held-out AUROC 0.9269 だが約 88MB で ≤10MB 予算超過。蒸留小型線形学生は AUROC 0.7433 で既存 frame-diff 0.7429 と同等以下のため不採用。既存 `ScreenChangeAnalyzer` / frame-diff / OCR を維持 |
| Social & Web Understanding | `research/social-web-understanding-indep`（レビュー時 `dc00c07`、最新 `e58f1fa` は CU ログ/チェックサム更新） | `research/social-web-understanding/{FINAL_REPORT,ANDROID_INTEGRATION_HANDOFF,PRIVACY_AND_LICENSE_AUDIT}.md` | **モデル不採用・知見参照のみ**。GPU 教師は割当ブロックで未実行、実 X 画面 0、弱教師あり小型見出しモデルはルールに敗北（top-1 0.214 vs 0.571）し不採用、tesseract.js は研究専用、ML Kit OCR は再評価されていない。`PerceptionRouter` は本研究の提案と既存 Android シグナルを突き合わせて本ブランチで新規に書いた**純 Java の振り分けガード**であり、研究モデルの移植ではない |
| Astra Phase 15 Independent Review | `research/astra-phase15-independent-review` = `96346db` | `ADOPTION_MATRIX.csv` 等 | 知覚/予算/安全境界の設計参照。追加の知覚モデルは不採用 |

## 2. 実装内容（すべて `unifiedPerception` 有効時のみ、既定 OFF）

### 2.1 `PerceptionRouter`（新規、純 Java）

5 体験ドメイン `X_SNS` / `YOUTUBE` / `WEB_BROWSING` / `ANIME` / `STUDY_READING`（+ `OTHER`）を、パッケージ名・アプリラベル・画面テキスト・既存アクティビティ種別から決定的に分類する。新しい分類モデル・埋め込み・OCR エンジンは持たない。

| 入力条件 | 結果（fail-closed） | reason code 例 |
|---|---|---|
| input なし | `LOCAL_ONLY`（クラウド呼び出しなし） | `no_input` |
| オフライン / deviceOnly | `LOCAL_ONLY` | `offline_local_only` / `device_only_local_only` |
| コンテキスト共有不同意 (`shareContext=false`) | `LOCAL_ONLY` | `share_context_not_consented` |
| 画面消灯 (`!interactive`) | `LOCAL_ONLY` | `screen_off_local_only` |
| 熱/ランタイム `SEVERE` | `LOCAL_ONLY` | `thermal_severe_local_only` |
| X / YouTube / アニメ / Web | 既定は `TEXT_ONLY`。画像は「画像同意 + 観察同意 + 画像あり + 熱 FULL/LIGHT」かつ「ユーザー明示質問または重要イベント」（Web はユーザー質問のみ）のときだけ `IMAGE_AND_TEXT` | `sns_text_first`, `sns_explicit_or_important_image`, `youtube_text_context`, `web_text_first`, ... |
| 勉強・読書 | **常にローカル OCR 優先** (`localOcrFirst=true`)。ユーザー質問時のみ `IMAGE_AND_TEXT`、重要イベント/ユーザー質問時は `TEXT_ONLY`、それ以外は `LOCAL_ONLY`（クラウド呼び出ししない） | `study_focus_local_first`, `study_cloud_text_with_consent`, `study_explicit_question_image` |

- **画面テキスト上限:** X 1200 / YouTube 1200 / アニメ 1200 / Web 1600 / 勉強・読書 1000 / その他 1200 文字。`toAiRequest` はこの上限で切り詰め、画像を送らない plan では image を空にする。`LOCAL_ONLY` では `null` を返し、既存 `Ai` 呼び出しを発生させない。
- **音響ゲート:** `audioAvailable && shareAudioContext` のときだけ `Stage11AcousticGate.audioCue(audioConfidence, 1f)` を計算し、0 以下（`audio_available < 0.5`）なら音響文脈を落とす。Stage 11 の知見どおり、音響単独で発話・身体反応を起動しない。
- **プロンプトヒント:** `[知覚ルーティング] domain=… / mode=… / audio=… / 画面から確認できない意図・人物・記憶は補わない。` を既存プロンプト文脈へ短く追記（追加 API 呼び出しなし）。

### 2.2 `AcousticEventStateMachine` / `Stage11AcousticGate`

- `AcousticEventStateMachine` は Stage 11 の純 Java 状態機械（ヒステリシス、最短継続、ギャップ統合、不応期、`applyAudioGate`、`combineWithVisual`）を移植。**学習重み・推論エンジンは含まない**。
- `Stage11AcousticGate` は既存 YAMNet のヒット列をイベント単位に統合/重複排除し、音声利用不可時はイベントを出さない製品アダプタ。`MuseOverlay.acoustic` の末尾で `unifiedPerception` 有効時のみ適用。`reset` でリセット。

### 2.3 実製品経路への接続（`unifiedPerception` 有効時のみ）

- `MuseOverlay.evaluate`: 既存の画面観察フレームから `PerceptionRouter.plan(...)` を呼び、クラウド送信の可否・画像送信の可否・上限文字数・音響利用を決定。`LOCAL_ONLY` の場合は既存の画像送信/AI 呼び出しを行わない。
- `MuseOverlay.acoustic`: 既存 YAMNet ヒットを `Stage11AcousticGate.accept(at, hits)` で後処理。
- 既存の `ScreenAccess`（ML Kit OCR）、Accessibility、`SenseVoice`、`Silero VAD`、`YAMNet`、`ScreenChangeAnalyzer`、`ApiCostGate`/`UsageBudget`/`RuntimeBudget`、`CloudConsent`、`Prompts` の注入対策は変更しない。オフライン・同意・画面消灯・熱制限はルーターより先に既存ゲートでも拒否される。

### 2.4 サニタイザの回帰修正（既定経路の安全側修正）

`PrivacySanitizer.addCardFindings` で、拒否されたカード候補が実カード番号の先頭を飲み込んで `Matcher.find()` が後続へ進んでしまう問題を修正。拒否時は `m.start()+1` から再走査する。これにより「電話番号の直後にラベルなしで続くカード番号」も検出しつつ、「カード番号の後に続く年号（例: `4111 1111 1111 1111 2026年`）」は保持される。`CARD_CANDIDATE` 正規表現自体は変更していない。

## 3. 検証結果（JVM）

`UnifiedPerceptionIntegrationTest`（5 テスト）:
- 5 ドメイン分類（X / YouTube / Web / アニメ / 勉強・読書）。
- 同意撤回・オフライン・deviceOnly・画面消灯・熱 SEVERE の fail-closed、画像同意/観察同意/熱の条件、勉強・読書のローカル優先。
- `toAiRequest` の null / 画像除去 / 文字数上限 / `LOCAL_ONLY` で null。
- 音響状態機械の音声欠落ゲート、`Stage11AcousticGate` の重複統合と拒否。
- 既存 `DeepSeekContextBridge` の安定プレフィックス/プライバシー境界、カード→電話・電話→カード・カード→年号のサニタイズ回帰。

追加で Phase 15 の `Phase15PrivacyIntegrationTest` / `Phase15ApiReliabilityContractTest` / `Phase15*` を含む全 JVM テストを実行（詳細は `REGRESSION_REPORT.md`）。

## 4. 未検証・残存課題

1. **Android 実機・実アプリ:** X/YouTube/Web/アニメ/勉強アプリでの実際のオーバーレイ、ML Kit OCR の言語別精度、Accessibility のイベント差、描画/電池/熱は未検証。実 X 画面 0、実アプリでの評価 0。
2. **研究数値の限界:** Stage 11 の数値は合成混合・ホスト CPU（一部 Colab GPU）であり、実ゲーム/実アニメ音声・DRM キャプチャは未検証。音響イベント検出は目標未達のため、自動発話・身体反応の唯一の根拠にしない設計を維持。
3. **画像送信ポリシー:** 画像を送るのは明示質問/重要イベント時のみで、実際の API 費用・レイテンシ・モデル品質は未検証（有料 API 0 回）。
4. **モデル非搭載:** Stage 11 student9/TinyTCN/CLAP/AST、Stage 13 DINOv2/蒸留学生、Social/Web の埋め込み/見出しモデルは同梱していない。将来採用する場合はライセンス・容量・CPU/電池・パリティの再検証が必要。
5. **`PerceptionRouter` の分類はヒューリスティック:** パッケージ名・キーワードによる決定論的分類であり、未知アプリや日本語以外の UI では `OTHER` に落ちる。ユーザーによる設定上書き UI は追加していない。

---

# 付録（参考）: 既存 Perception Lab 統合レポート（基点 main 由来）

以下は本ブランチの変更前から存在する Phase 8 期の Perception Lab 統合レポートです。既存ベースラインの理解のためにそのまま保持しています。

- **ブランチ:** `feature/perception-integration`（`feature/phase8-memory` `7b798e6` + `research/perception-lab` `3058970` を起点。`main` へのマージなし）
- **対象:** Android 内部機能と技術基盤のみ。UI デザイン・背景演出・スプライト・初回起動演出は Astra の担当として未変更。
- **追加した実行時依存:** なし（新しい AAR / ネイティブライブラリ / 端末内 LLM / クラウド API なし）。
- **禁制品の遵守:** Phase 5 の蒸留 `.tflite` / `.pt` / ゲート重み（ESC-50 CC-BY-NC-3.0 由来）は Git・APK に含めない。YOLO11（AGPL-3.0）・Demucs・Qwen/MiniCPM 再導入なし。毎観察の DeepSeek 呼び出しなし。

## Phase 0：既存実装の監査

- 監査対象系列: `feature/phase8-memory`（PR #19, `7b798e6`）→ `feature/phase8-integration`（#17）→ `feature/phase8-autonomous-engine`（#16）→ `main`。`main`（監査時 `448f320`）には `Autonomy*` v3 エンジンが未統合であり、Android 開発系列は PR #19 系列。
- 既存資産を再利用: `Cognition` / `AutonomyPerception` / `AutonomyBridge` / `AutonomyHost` / `AutonomyEngine`（v3, 1,676 tick パリティ）/ `PlaybackService` / `PlaybackWords` / `SoundModel` / `PhraseBuffer` / `YamNet` / `ScreenAccess` / `NarrativeLink` / `NarrativeMemory` / `Predictions` / `CompanionData` / `ASTRA_INTERFACE.md`。
- 依存: `sherpa-onnx-1.12.14.aar`（ONNX Runtime 1.17.1 同梱、`Vad`/`SileroVadModelConfig` あり）、`tensorflow-lite 2.16.1`、ML Kit text-recognition。Gradle 8.10.2 / AGP 8.8.2 / JDK 17 / compileSdk 35（platform-35、build-tools 35.0.0）。
- 研究成果物は `research/perception-lab/` の 36 公開ファイルのみ（Drive 由来の制限物 15 件は未コミット）。必須資料 `reports/ANDROID_PERCEPTION_HANDOFF.md`、`configs/PERCEPTION_PACKET_SCHEMA.json` 等を参照。
- 環境上の注意: 接続実機なし・AVD / system-image なし（`adb devices` 空、エミュレータ未インストール）。Windows の `core.autocrlf=true` では `tools/eval/phase8*/*.json` が CRLF になり `Phase8EvalTest` の凍結 SHA が 2 件不一致になる（既存問題）。LF 正規化した作業ツリーで凍結 SHA と一致し全 JVM テストが通ることを確認した。この正規化は作業ツリーのみで、コミット内容は変更しない。

## Phase 1：聴覚認識の強化

| 項目 | 実装 |
|---|---|
| Silero VAD v5 | `SileroVadGate`（純 Java の 512 サンプル窓・閾値 0.45・最小発話 250 ms・句クローズ 500 ms・話者ターンギャップ 350 ms の状態機械）+ `SileroVad`（既存 sherpa-onnx AAR の `Vad`/`SileroVadModelConfig` を利用）。モデル `silero_vad.onnx` は `SoundModel.install` / `installVad` がサイズ 643,854 bytes・SHA-256 `9e2449e1…1fd6` を検証して任意取得（APK/Git 非同梱）。 |
| フォールバック | モデル未取得・破損・例外・OOM では `State.unavailable()` を返し、従来の `SoundWindow`（-49 dB）ゲートに透過的に戻る。 |
| SenseVoice 多言語 | `PlaybackWords` の言語を `"ja"` → `"auto"`（`PlaybackWords.language/validLanguage`、設定 `asrLanguage` で検証、不正値は auto）。研究値: JA CER 0.103→0.104、EN/ZH が追加設定なしで認識。 |
| 感情の扱い | `PlaybackWords` は `out.getEmotion()` を一切使わない（コメントで明示）。`PerceptionPacket` でも感情は常に `is_uncertain_hypothesis=true`。研究値: SenseVoice 感情タグ RAVDESS OOD Macro-F1 0.078。 |
| 分離・並列化 | `PlaybackService` を `AudioFanout`（有界キュー: YAMNet 2 秒=8 ブロック、ASR 2 フレーズ、古いものから破棄・ドロップ数記録）で分離。VAD は取り込みスレッドで 512 窓ごとに実行、YAMNet は単一ワーカーへブロック供給、SenseVoice は `PlaybackWords` の専用ワーカー＋`AudioBacklog`（上限 4 / 8.5 秒）。UI 通知は未処理 8 件超でスキップ。 |
| 誤認識抑制 | ASR は VAD が発話と判定した区間（短いポーズは橋渡し）のみ。無音・BGM・環境音は発話区間を開かない。フォールバック時のみエネルギーゲート。 |
| ライセンス | `assets/notices/Silero-VAD-MIT.txt`、`THIRD_PARTY_NOTICES.md`、`OSS_DEPENDENCIES.md` を更新。 |

## Phase 2：視覚認識の強化

| 項目 | 実装 |
|---|---|
| 画面差分・動き・イベント | `VisualStats`（純 Java、64×36 サンプルで border red ratio / center gold ratio / Laplacian motion variance / brightness / motionScore を約 1 ms・追加モデル 0 MB で算出）。`ScreenAccess.Frame` が `VisualStats.Stats` を保持。 |
| 互換性 | `Frame` の旧コンストラクタ（5/6 引数）維持。`AutonomyBridge.Observation` は `withPacket` 追加のみで旧 16 引数コンストラクタ維持。 |
| dHash 誤検出抑制 | `Cognition.HARD_CUT=20` / `SOFT_CUT=8`。`Cognition.screen(..., stats)` は 20 bit 以上を硬カット、8–19 bit は赤枠・顕著音・直近 3.5 秒の顕著音声など裏付けがある場合のみカット（研究: `dHash>=8` 精度 0.225 → `>=20` 0.486）。`AutonomyPerception` も Android フラグ有効時のみ 20 bit / 裏付きソフトカットに変更。 |
| OCR 依存の硬直判定 | `PerceptionRules`（NFKC・記号空白除去・部分一致と語境界を併用）で `K.O. WINNER` / `STAGE CLEAR` / `LOW HP!` / `WARNING:BOSS` / 敗北系を検出。`AutonomyPerception` は `perception_hygiene=true` のとき拡張マーカーを cue/outcome に反映。 |
| 視覚・聴覚の矛盾 | `PerceptionRules.audioConflict`（勝利表示＋泣き声で歓声なし／敗北表示＋歓声・拍手／同画面に勝敗両マーカー）。`AutonomyPerception` は有効時 outcome を無効化し cue を `tense` に。`PerceptionPacket` は `abstain_due_to_conflict=true`、`event_type=av_contradiction`。 |
| `frame.motionScore` | Phase 8 で 0.0 固定だった値を `PerceptionPacket.visual.laplacianMotionVar` から供給（`AutonomyBridge.tick`）。 |
| パリティ維持 | 新ルールは `AutonomyConfig.perception_hygiene`（既定 `false`）。研究フィクスチャ（`AutonomyParityTest` 1,676 tick）は既定値のまま bit 同一。Android の `AutonomyHost.config()` が `v3_optimized_config.json` を読み込んだ後に `perception_hygiene` を `Store` 設定 `perceptionHygiene`（既定 true）で有効化。アセット JSON は不変。 |

## Phase 3：Adaptive Turbo

- `AdaptiveTurbo`（純 Java）: 通常 3,000 ms、音声・視覚・重要イベントで 1,200 ms（研究の 1.1–1.5 秒）を 5 秒保持（4–6 秒）、変化なし 3 フレームで 10 秒、6 フレームで 20 秒の減速、省電力・電池 ≤20%・熱警告（MODERATE 以上）・フレーム滞留（`AutonomyHost.busy()` / `observationJob`）で 20 秒の強制減速。ユーザー設定が 3 秒未満なら 1,100 ms まで尊重、長い設定は 3 秒に上限。
- `MuseOverlay` の `observeScreen` / 再スケジュール / `scheduleReplay` に配線。`Store` 設定 `adaptiveTurbo`（未設定時は有効、`false` で従来の `Cognition.interval` 経路に戻る）。`Cognition.interval()` 自体は既存テスト互換のため変更なし。
- 頻度の独立: 観察頻度は Turbo、思考・クラウド呼び出しは `AutonomyEngine` の閾値と `CallBudget`（`observeCallsPerHour`）・`conserveObservationPower()`、発話は `speakThreshold` / 会話の間合い / `speakProactive`、身体反応は `Mood` / ジェスチャー冷却。**観察のたびに DeepSeek API を呼ばない**（`AutonomyHost.observe` は同時 1 件のみ、モデル呼び出しは `engine.step` 内で許可時のみ）。

## Phase 4：人格・共同記憶との統合（PerceptionPacket v1）

- `PerceptionPacket`（`configs/PERCEPTION_PACKET_SCHEMA.json` 準拠、`toJson()` で全必須項目・enum を出力）: `observed_facts`（`OCR:'…'`、`字幕:'…'`、`YAMNet:拍手(0.82)`、`VAD:speech(0.91)`、`VAD:turn_gap`、`画面差分:12bit` など事実のみ）、`visual_evidence`、`audio_evidence`、`detected_entities`、`speech_text`（VAD 通過フレーズ）、`emotion_estimate`（常に `is_uncertain_hypothesis: true`、確信度 ≤0.3）、`confidence` / `uncertainty` / `abstain_due_to_conflict` / `importance` / `novelty`。
- `MuseOverlay` がフレームごとにパケットを生成し `AutonomyBridge.Observation.withPacket` で渡す。`AutonomyBridge.tick` はフレームの `motionScore` にパケットを利用。観測事実・推測・感情推定・予想は別チャネルに分離（感情推定はエンジンの事実にならず、予想は `NarrativeLink`/`PredictionJudge` が画面から確定）。
- `PerceptionIntegration` + `AutonomyHost.step` + `MuseOverlay.rememberFrame` の矛盾時処理（`av_contradiction`）:
  1. `NarrativeLink.frame` を飛ばし、予想の確定（`reactToPredictions` / `NarrativeMemory.apply`）を保留。
  2. `AutonomyHost` は `engine.step` を呼ばず（記憶ノードを作らず、モデル呼び出しもせず、予想・意見・状態を更新しない）、中立の `BODY_GESTURE`（`curious_lean`、`PERCEPTION_CONFLICT_ABSTAIN`）だけを返す。
  3. 発話・音声・記憶ID・委譲はすべて空。
  4. 低確信度フレーム（`confidence < 0.25`）は `PerceptionIntegration.allowsMemory=false` として扱い、観測事実として記憶へ入れない。
- 誤認識による記憶汚染防止: 矛盾フレームはエンジンに渡さない／`NarrativeLink` を更新しない。`AutonomyState.VERSION` は 1 のまま（保存形式の互換性維持）。
- 次回 GPU 研究の「継続的状況理解エンジン」接続点は `PerceptionBackend` インターフェース（既定は `NOT_IMPLEMENTED` の No-op）として用意し、**未完成機能は実装済みとして扱わない**（`available()==false` のまま。ローカル `PerceptionPacket` 経路のみが動作）。

## Phase 5：Astra との連携基盤

- 公開状態・イベント（`ASTRA_INTERFACE.md` に追記、`AstraPerceptionInterfaceTest` で文書とコードの一致を検証）:
  - `CompanionData.perception(context)` → `PerceptionFeed.View`: `recognition`（認識状態: 観測中/音声のみ/画面のみ/保留/停止）、`observationMode`（通常観察/重要場面/静止/減速）、`emotion` + `emotionIntensity` + `emotionConfidence`（推定）、`bodyRequest`（身体反応の要求クリップID）、`speechState` / `thoughtState` / `silenceState`、`apiState`（`CallBudget.summary`、画面文・キーなし）、`memoryUpdate`（共同体験の記憶更新の短い説明）、`abstaining`、`eventType`、`confidence`、`updated`、`seq`。
  - `CompanionData.perceptionEvents(context, sinceSeq)` → `PerceptionFeed.Event`（`packet` / `decision` / `memory`、直近 32 件のリング、画面文・認識テキストなし）。
- 既存 `CompanionData` の他メソッド・`LifeView`・`PredictionView` 等は不変。UI の大規模変更は行っていない（データ接続のみ）。

## Phase 6：最適化と検証

### 実行した検証（この環境）

- `./gradlew --offline :app:testDebugUnitTest`（JVM 単体テスト、JDK 17、Windows）
  - 結果: **330 tests, 0 failures, 0 errors, 0 skipped（既存 275 + 新規 55）。`BUILD SUCCESSFUL`（EXIT=0）**
  - 既存の必須ゲート: `AutonomyParityTest`（1,676 tick、4 データセット×2 応答源）合格、`Phase8EvalTest`（凍結データ SHA・独立セット）合格、`AutonomyCostTest` 合格、`ApiUsageTest` / `UsageBudgetTest` / `DeviceOnlyPolicyTest` 合格。
  - 新規テスト: `SileroVadGateTest`（無音・白色雑音・短いブリップ・BGM 下のターンギャップ・モデル欠如/例外のフォールバック・512 窓再構成）、`AudioFanoutTest`（上限制御・ドロップ最古・並行性・長時間有界性）、`VisualStatsTest`、`PerceptionRulesTest`、`CognitionVisualHygieneTest`、`PerceptionHygieneTest`（K.O. WINNER 等・矛盾時 cue、dHash 20/12 bit）、`AdaptiveTurboIntervalTest`（3 秒→1.2 秒バースト→10/20 秒減速→低電池/省電力/熱/滞留で減速）、`PerceptionPacketTest` / `PerceptionPacketEventTest`（スキーマ必須項目・enum・事実/推定分離）、`PerceptionConflictAbstentionTest`（勝利＋泣き声→保留・発言抑止・予想未確定・中立身体反応）、`PerceptionLongRunTest`（2 時間相当の Turbo 制御、有界キュー 20 万ブロック、Astra フィード 5 万イベント、画像統計 1,000 フレームの有限性と時間）、`AstraPerceptionInterfaceTest`。
- `./gradlew --offline :app:assembleDebug`（APK ビルド）: 成功。`app/build/outputs/apk/debug/app-debug.apk`、108,645,185 bytes（約 103.6 MiB）、SHA-256 `74adec41d8e1857956ab2b90ff52f0010c7f27b620fadd03732e62f42aa3a333`。署名は既存の debug 署名のまま（リリース署名手順 `SIGNING.md`、`versionCode 6 / versionName 0.6.0-dev`、`applicationId dev.muse.plus` は未変更）。
- `./gradlew --offline :app:compileDebugAndroidTestJavaWithJavac`: 成功（Android テストのコンパイル互換性を確認）。
- 既存の署名・データ移行: `applicationId` / `namespace` / `versionCode` / `versionName` / `AutonomyState.VERSION=1` / `Store` の既存キー / マニフェスト権限・コンポーネントは未変更。`SettingsMigration` / `UpgradeFrom051Test` / `StoreTest` の対象コードは変更なし。新設定キーは `perceptionHygiene`（既定 true）、`adaptiveTurbo`（未設定＝有効）、`asrLanguage`（既定 auto）で、いずれも既存データ移行に影響しない。
- 観察同意・除外アプリ・クラウド送信許可・即時停止: 既存の `Store.permitted` / `Rules.permittedPackage` / `ScreenAccess.target()`（IME・キーガード・許可外アプリで停止）/ `AutonomyHost.cloudAllowed` / `PlaybackService.allowed()` / `MuseOverlay` の `observe` 停止経路は変更していない。新規コードは既存の同意フラグと `allowed()`・世代トークンを維持し、Silero VAD はモデル未取得なら従来経路、クラウド呼び出しは従来の `CallBudget`・`Stage.mayCall()`・`observeVision`・`shareContext` に従う。これらを端末上で実機再検証していないため、以下は未検証。

### 未検証（実機・エミュレーターが必要）

- **実機（Motorola edge 40 等）での Silero VAD v5 ONNX 推論**: 本環境は Windows であり Android ネイティブ `.so` を実行できないため、`SileroVad.probability` の実推論は未実行。`sherpa-onnx` の `Vad`/`SileroVadModelConfig` の JNI 呼び出しとモデルのロードは Android 実機でのみ確認できる。
- **Android 15 エミュレーター回帰テスト 40 件**（`connectedDebugAndroidTest`: `ScreenObservationTest`, `PlaybackTest`, `AutonomyDeviceParityTest`, `UpgradeFrom051Test` 等）: AVD / system-image / エミュレーターが無い環境のため未実行。`compileDebugAndroidTestJavaWithJavac` のみ通過。
- 60 分連続 Turbo 共同鑑賞の `dumpsys meminfo` / `thermalservice` / `battery` / `gfxinfo`、CPU/GPU 使用率、PSS、`AudioPlaybackCapture` の実遅延、実ゲーム・動画アプリでの BGM 下 VAD/ASR 精度、DeepSeek API 時間単価・キャッシュヒット率。
- `PlaybackService` の新 `AudioFanout` 経路（実機での長時間リーク・スレッド競合・ドロップ率の実測）。
- 実機での UI/UX 挙動（Astra 側の UI 変更がないため、`CompanionData.perception` の新フィールドを表示する画面は未実装）。
- 日本語会話音声・アニメ声の感情プロソディ（RAVDESS は英語）。

### 残る課題

- Phase 5 蒸留ゲート（15.6 KB INT8 TFLite）は ESC-50 CC-BY-NC 由来のため組み込まず、多ジャンル実データでの再学習待ち（Tier 2）。
- MobileNetV3 系の端末内埋め込み、Multi-frame VLM プロンプト、話者ダイアライゼーション、軽量物体検出（RT-DETR 等）は未導入（Tier 2 以降）。
- 実機での Silero VAD + YAMNet + SenseVoice + ML Kit 同時実行のメモリ・発熱・電池・遅延の測定と、その結果に基づく閾値（0.45、1,200 ms 等）の再調整。
- Windows の `core.autocrlf=true` による凍結データ SHA 不一致（作業ツリーの LF 正規化で回避。`Phase8EvalTest` は変更していない。恒久対策は `.gitattributes` または CI 側の LF チェックアウト）。
- `EventDetector`（旧来の Stage 1 経路）の旧い `dHash >= 8` 部分変化閾値は、既存テスト・既存パイプライン互換のため変更していない（v3 経路は `Cognition` と `AutonomyPerception` で新ルールを使用）。

## 設定とロールバック

| キー | 既定 | 効果 |
|---|---|---|
| `perceptionHygiene` | `true` | `AutonomyConfig.perception_hygiene` を有効化（拡張勝敗マーカー、dHash 20/裏付き 8–19、矛盾時 cue 中立化）。`false` で Phase 8 の v3 知覚挙動に戻る。 |
| `adaptiveTurbo` | 未設定＝有効 | `false` で従来の `Cognition.interval` / `samplePeriod` 経路に戻る。 |
| `asrLanguage` | `auto` | SenseVoice 言語（`auto` / `ja` / `en` / `zh` / `ko` / `yue`）。 |
| Silero VAD モデル | 未取得 | `SoundModel.install` または `installVad` で任意取得。未取得・失敗時は従来の -49 dB ゲート。 |

## 関連ファイル（新規・変更）

- 新規: `SileroVadGate.java`, `SileroVad.java`, `AudioFanout.java`, `VisualStats.java`, `PerceptionRules.java`, `AdaptiveTurbo.java`, `PerceptionPacket.java`, `PerceptionIntegration.java`, `PerceptionFeed.java`, `PerceptionBackend.java`, `assets/notices/Silero-VAD-MIT.txt`
- 変更: `SoundModel.java`, `PlaybackService.java`, `PlaybackWords.java`, `ScreenAccess.java`, `Cognition.java`, `AutonomyBridge.java`, `AutonomyConfig.java`, `AutonomyPerception.java`, `AutonomyHost.java`, `MuseOverlay.java`, `CompanionData.java`, `ASTRA_INTERFACE.md`, `THIRD_PARTY_NOTICES.md`, `OSS_DEPENDENCIES.md`
- テスト（新規）: `SileroVadGateTest`, `AudioFanoutTest`, `VisualStatsTest`, `PerceptionRulesTest`, `CognitionVisualHygieneTest`, `PerceptionHygieneTest`, `AdaptiveTurboIntervalTest`, `PerceptionPacketTest`, `PerceptionPacketEventTest`, `PerceptionConflictAbstentionTest`, `PerceptionLongRunTest`, `AstraPerceptionInterfaceTest`
- 参照（既存の研究成果物、未変更）: `research/perception-lab/**`（36 ファイル、SHA-256 検証済み）

## Phase コミットについて

各 Phase は論理的なチェックポイントとしてコミットを分けている。複数 Phase にまたがる `MuseOverlay` / `AutonomyBridge` などの共有配線を含むため、中間コミット単体でのビルドは保証せず、**ブランチ先端（Phase 6 完了時点）が上記の検証済み状態**である。
