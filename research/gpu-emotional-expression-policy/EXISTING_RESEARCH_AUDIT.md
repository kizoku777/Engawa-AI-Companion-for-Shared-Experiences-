# 既存感情・認知・身体表現・PSD研究の監査（EXISTING_RESEARCH_AUDIT.md）

- 調査基準: `main` / `origin/main` = `0c02739`（`v0.6.0-preview` 系）、ローカル未コミットPSD実装（`feature/real-device-ux-turbo-anim`）、Antigravity `research/psd-emotional-expression-integration`（同一HEAD、未コミット研究物）。
- 本ブランチ: `research/gpu-emotional-expression-policy`（`origin/main` から独立、`main` 未統合）。
- 参照スナップショット: [`reference_snapshot/REFERENCE_MANIFEST.json`](reference_snapshot/REFERENCE_MANIFEST.json)（SHA-256付き）。Antigravity作業領域・ローカル製品コードは**読み取り専用**で、変更していない。
- 方針: 名称・設計書だけで判断せず、ソース、既定値、呼び出し経路、テスト、Antigravity監査を突き合わせた。推測で存在しない実装を補っていない。

> 注: Antigravityの`EXISTING_EMOTION_SYSTEM_AUDIT.md`（基準`0c02739`）を一次資料として参照し、本研究ブランチで`CognitiveCompanionFlags`・`Phase16Flags`・`Phase17Flags`・`AutonomyConfig`の既定値を再確認した。Antigravity側の成果物は本研究開始後に`EVALUATION_DATASET_INDEPENDENT_V2.jsonl`等が追加されていたため、その時点のスナップショットを凍結保存した。

## 1. 分類一覧（正式採用 / 実験・オプトイン / 研究 / 未統合 / 既定OFF / 休眠）

| モジュール | 分類 | 既定値・有効化条件 | 主な出力 | PSD立ち絵との関係 | 本研究での扱い |
|---|---|---|---|---|---|
| `Appraisal.java` | **正式採用（常時）** | `NarrativeMemory`経路から利用 | `Feeling(event,label,intensity,target,reason)`、valence/arousal | **未接続**（Mood経由で文字列化され原因・対象が落ちる） | 学習特徴の「既存の知覚シグナル」として参照。ただし本研究データでは既存出力の代替としてruntimeの`occ_*`/`mood_*`を入力に持つ |
| `Mood.java` / `MiruEmotionDynamics.java` | **正式採用（常時）** | 常時 | 10次元mood、慣性つきvalence/arousal、`expression()` | **部分的接続**（単一文字列のみ） | runtimeの`mood_valence/arousal/energy/sleepiness`として利用 |
| `EmotionContinuity.java` | **正式採用（常時）** | `Mood`/`EmbodiedBody`内部 | 10次元感情、半減期、`afterglow` | **未接続** | `continuity_afterglow`・temporal特徴として利用 |
| `SpeechBubbleStyle.java` | **正式採用（常時）** | 常時 | 11種`Emotion`・body cue | **未接続**、否定/引用/第三者の保護なし | **そのまま採用しない**。Antigravityの整合性ガードで補完 |
| `ExpressionPaceGuard.java` | **正式採用（ローカル実装）** | 常時 | ヒステリシス・crossfade | **一部接続**（`smoothRenderIntervalMs`等） | 既存の描画タイミング境界として保持。曲線は変更しない |
| `SpeechExpressionDirector.java` | **正式採用（常時）** | `MuseOverlay`の`uxDirector` | 二段階onset・afterglow・generation cancel | **未接続** | タイミング設計（lag/hold）の参照のみ |
| `BodyMotion.java` | **正式採用（常時）** | WebPマスコット経路 | 53種clip、loss→win上書き防止 | **未接続**（PSDは`PsdTachieDrawable`のスプリング） | 既存18モーションを変更しない。`BodyEvidenceGate`のみ再利用 |
| `BodyEvidenceGate.java` | **実験・オプトイン（内部利用）** | `EmbodiedBody`/SpontaneousRouter内部 | 30s TTL・上限64の重複判定 | **未接続** → Antigravityアダプターで再利用 | `TemporalExpressionController`で再利用済み。本研究でもduplicate抑制として評価 |
| `NarrativeMemory.java` | **正式採用（常時）** | 常時 | 体験記憶、人物、感情、印象 | **未接続** | 記憶特徴（`shared_history_valence`・`familiarity`・`shared_history_note`）の供給元として想定。新規記憶DBは作らない |
| `WorldModelSession.java` | **正式採用（一部オプトイン）** | `cognitiveCompanion`配下で接続 | Highlight/Reflection | **未接続** | 直接変更しない |
| `OccAppraisal.java` | **実験・オプトイン** | マスター`cognitiveCompanion`既定`false`、配下`cognitiveAppraisal`既定`true`（マスターON時） | 17種OCC感情、dominant/intensity/confidence/surprise | **未接続**（`SpeechBubbleStyle.fromOcc`はあるがPSD未到達） | runtimeの`occ_*`特徴として利用。既定OFFのため、テキストのみでも動く小型モデル・ルールfallbackを必ず併記 |
| `TruthMaintenanceLayer.java` | **実験・オプトイン** | `cognitiveCompanion` + `cognitiveTruth`（マスターON時既定`true`） | 根拠状態・`contested`・confidence | **未接続** | runtimeの`contested`/`confidence`特徴。学習モデルで置き換えず、不確実時の安全fallback条件として保持 |
| `CognitiveCompanion.java` | **実験・オプトイン** | `cognitiveCompanion`既定`false` | Reaction/evidence | **未接続** | 変更しない |
| `ReflectionIntegration.java` | **実験・オプトイン** | `phase16Reflection`（DEBUG限定、既定`false`） | 振り返り・発話適格 | **未接続** | 変更しない（本研究のsilence/nonverbal判断の参考） |
| `JapaneseHumor.java` | **実験・オプトイン** | `phase16Humor`/`phase17Mode`（DEBUG限定既定LEGACY） | joke/silent/refrain等 | **未接続** | 冗談/本気の区別をルール・教師・特徴量で評価。既存モジュールは改変しない |
| `AdaptiveProfile.java` | **実験・オプトイン** | `adaptationEnabled`既定`false` | 会話頻度・説明詳細・topic好み | **未接続** | 人格・関係性特徴（`persona_expressiveness`）の供給元として参照 |
| `AutonomyEmotion.java` | **実験・オプトイン（自律エンジン設定）** | `AutonomyConfig.enable_emotion_dynamics`はクラス既定`true`だが、自律エンジン全体の有効化・設定に依存 | fast affect/slow mood/circadian/drives | **未接続** | 変更しない。runtime mood特徴の由来として整理するが、既定OFFの機能と混同しない |
| `EmbodiedBody.java` | **実験・オプトイン** | `bodyArbitration`/`bodyHybrid`（既定OFF） | 53種clip、residual、stats | **未接続**（WebP専用） | 変更しない。PSDの既存18モーションに置換しない |
| `SpontaneousSpeechIntegration.java` | **実験・オプトイン** | `spontaneousSpeechGateMode`既定`legacy`、DEBUGのみ`shadow` | 22特徴・診断カウンタ | **未接続** | 発話/表情のみ/静観の非言語判断研究の既存基盤として言及。本研究では新しい別モデルを製品経路に接続しない |
| `SpontaneousEmbodiedRouter.java` | **実験・オプトイン** | `phase16EmbodiedRouterMode`、`phase16EmbodiedRouter`（DEBUG限定） | `SPEAK/SILENT_EMBODIED/IGNORE` | **未接続** | 非言語3値（speak/face_only/observe）の比較対象として概念借用。コード改変なし |
| `UnifiedExperienceController.java` | **実験・オプトイン** | `phase16Experience`（DEBUG限定既定`false`） | 統合`Decision` | **未接続** | 変更しない |
| `Commentary.java` | **正式採用（常時）** | 常時 | 発話品質・口癖抑制・stance | **未接続** | 変更しない |
| `PsdTachieMapping.java` / `itako_layer_mapping.json` | **ローカルPSDベースライン（未コミット）** | ローカル`usePsdTachie`（既定`false`） | 18プリセットキー・レイヤー番号 | **接続済み（単純）** | **18プリセットを唯一の出力語彙として凍結**。本研究では変更しない |
| `PsdLayerPack.java` | **ローカルPSDベースライン（未コミット）** | `usePsdTachie` | ユーザーPSD/ZIP解析、ローカルWebP、meta | **接続済み** | 変更しない |
| `PsdTachieDrawable.java` | **ローカルPSDベースライン（未コミット）** | `usePsdTachie` | 60fps足元固定・既存18モーション・スプリング | **接続済み（変更禁止）** | 曲線・描画に一切触れない |
| Antigravity `SpeechGestureConsistencyGuard.java` | **研究段階（Antigravity未コミット）** | `psdEmotionIntegration`既定`false` | 12種の語用論的整合性ガード | アダプター経由 | **Method Aのベースライン**として参照・移植。安全ガードとして維持 |
| Antigravity `TemporalExpressionController.java` | **研究段階（Antigravity未コミット）** | 同上 | 重複抑止・topic reset・soft landing・反復疲れ | アダプター経由 | **Method Aのベースライン**として参照 |
| Antigravity `PsdEmotionExpressionAdapter.java` | **研究段階（Antigravity未コミット）** | `psdEmotionIntegration`既定`false` | 意味ロール→既存プリセット/モーション、lag/hold | 既存描画への入力側のみ | **既存ルール方式の比較対象**。本研究はこのアダプターを製品へ組み込まない |
| Antigravity `PsdEmotionExpressionAdapterTest.java` | **研究段階（テスト）** | JVMテスト | 360/320場面の自動評価・レイテンシ | — | 参考値として引用。独立評価には使用しない |
| `research/psd-emotional-expression-integration/EVALUATION_DATASET*.jsonl` | **研究段階（合成データ）** | — | 360/320場面 | — | **独立評価には使わない**。Antigravityの合成自動評価の限界確認用 |
| 旧WebP/53アニメ・画像生成・Live2D系研究 | **休眠/方針変更** | — | — | PSD方針では不使用 | 成果物は保存するが、本研究では画像生成・描画品質・リギングを扱わない |
| 過去の`research/glimmer-nemotron-cognitive-distillation` | **別研究・完了済み** | — | 認知蒸留の別成果 | — | 本研究の予算・セッションを流用しない |
| `research/multi-character-dialogue` | **別研究（進行中）** | — | 会話研究 | — | 本研究では変更・干渉しない |

## 2. 既定値の再確認（ソース直接確認）

- `CognitiveCompanionFlags.enabled()`: `cognitiveCompanion`既定`false`。`flag()`はマスターON時のみ配下キーを参照（`CognitiveCompanionFlags.java:14-20`）。
- `Phase16Flags`: 全キー既定`false`、`BuildConfig.DEBUG`でのみ有効（`Phase16Flags.java:3-15,30-40`）。
- `Phase17Flags`: 既定`LEGACY`、`SHADOW`はDEBUG限定、書込みを伴う`EXPLICIT_OPT_IN`は`phase17Mode=on`かつ`phase17ExplicitOptIn=true`かつDEBUGのみ（`Phase17Flags.java:6-13,35-52`）。
- `AutonomyConfig`: `enable_emotion_dynamics = true`がクラス既定だが、`AutonomyEmotion`は`AutonomyConfig`を受け取る自律エンジン経路でのみ動作する。**正式採用の常時経路ではない**ため「実験・オプトイン」に分類した。
- ローカルPSD実装（`PsdTachieMapping`等）とAntigravityの新規Javaは、`main`（`0c02739`）には存在しない。`C:\Users\junca\engawa-dev`およびAntigravity worktreeの未コミット変更としてのみ存在することを確認した。

## 3. 特定したギャップ（研究課題との対応）

1. **表情出力語彙の制約**: 既存パックは18プリセットのみ。深い悲しみ専用・涙・怒り叫び追加等は存在しない。研究出力も18プリセット/18モーションに限定する（`PSD_RUNTIME_INTERFACE.md`）。
2. **情報欠落**: `MuseOverlay`は`mood.expression()`の単一文字列しか下流へ渡しておらず、Appraisalの原因・対象、OCCの17感情、連続性afterglow、TruthMaintenanceのcontestedが落ちる。本研究はこれらをruntime特徴として受け取れるが、**既定OFFの機能に依存しすぎない**モデル（テキスト+標準mood+previous preset等）も比較する。
3. **否定・引用・第三者・皮肉**: `SpeechBubbleStyle`の部分一致はこれらを扱えない。Antigravityガード＋教師＋小型モデルで評価する（`SPEECH_GESTURE_CONSISTENCY_REPORT.md`）。
4. **時間・重複**: `BodyEvidenceGate`と`TemporalExpressionController`の重複抑制・soft landing・反復疲れはPSD経路で未接続。既存ルールと学習モデルの両方で時間的整合性を評価する（`TEMPORAL_EXPRESSION_REPORT.md`）。
5. **非言語**: 発話しない時間の`face_only`/`observe`判断は既存`SpontaneousSpeechIntegration`等と未接続。本研究では出力に`mode`を追加して独立評価する（`NONVERBAL_COMMUNICATION_REPORT.md`）。
6. **記憶・人格**: E_lite/E_fullが合成評価で同点になった原因（合成データのラベル構造・ルールの直接分岐）を、教師データ・ペア評価・特徴量アブレーションで検証する（`PERSONALITY_MEMORY_ABLATION.md`）。
7. **Antigravity評価の限界**: 360場面（dev 200/eval 160）および追加V2 320場面は決定論的合成テンプレートであり、E_full 100% / V2 88.44%は未知の自然言語・実機・人間評価を保証しない。本研究は新規の手書きOOD 200場面と別テンプレート生成6,025場面、複数教師、教師コンセンサス、独立評価を追加する。

## 4. 再利用するもの / 再利用しないもの

**再利用（凍結参照・比較対象）**
- 18プリセット→意味ロール→モーションの対応（`itako_layer_mapping.json`、`PSD_EXPRESSION_MAPPING.json`）。
- `SpeechGestureConsistencyGuard`の語用論パターン（否定・二重否定・引用・第三者・皮肉・困窮共感・勉強静観・不確実fallback）。
- `TemporalExpressionController`の重複抑止・soft landing・topic reset・反復疲れ・lag/hold。
- OCC→ロール、Mood→強度、Memory/Personaの安全な修飾の考え方。
- `PsdEmotionExpressionAdapter`のテスト/評価構成（ただし独立評価には新規データを使用）。

**再利用しない（研究の独立性・安全のため）**
- 単一教師出力を正解として扱うこと。
- 既存の合成360/320場面を主要な独立評価指標にすること（外部比較の参考値としてのみ使用）。
- 画像生成・描画品質・Live2D・Heliumモーション曲線の変更。
- 学習モデルによるプライバシー・同意・削除・拒否・予算ガードの置換（これらは決定論的ガードのまま）。

## 5. 本研究ブランチの成果物

- 監査・インターフェース: 本ファイル、[`PSD_RUNTIME_INTERFACE.md`](PSD_RUNTIME_INTERFACE.md)
- データ・教師: [`DATASET_MANIFEST.json`](DATASET_MANIFEST.json)、[`TEACHER_MODEL_COMPARISON.md`](TEACHER_MODEL_COMPARISON.md)、[`TEACHER_QUALITY_REPORT.md`](TEACHER_QUALITY_REPORT.md)
- 実験・評価: [`SPEECH_GESTURE_CONSISTENCY_REPORT.md`](SPEECH_GESTURE_CONSISTENCY_REPORT.md)、[`PERSONALITY_MEMORY_ABLATION.md`](PERSONALITY_MEMORY_ABLATION.md)、[`TEMPORAL_EXPRESSION_REPORT.md`](TEMPORAL_EXPRESSION_REPORT.md)、[`NONVERBAL_COMMUNICATION_REPORT.md`](NONVERBAL_COMMUNICATION_REPORT.md)、[`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md)、[`INDEPENDENT_EVALUATION.md`](INDEPENDENT_EVALUATION.md)、[`MODEL_COMPARISON.csv`](MODEL_COMPARISON.csv)、[`FAILURE_CASES.json`](FAILURE_CASES.json)
- Android/引継ぎ: [`ANDROID_RUNTIME_REPORT.md`](ANDROID_RUNTIME_REPORT.md)、[`ANTIGRAVITY_INTEGRATION_HANDOFF.md`](ANTIGRAVITY_INTEGRATION_HANDOFF.md)、[`android/`](android/)
- 再現性: [`notebooks/engawa_psd_emotion_policy_colab.ipynb`](notebooks/engawa_psd_emotion_policy_colab.ipynb)、[`scripts/`](scripts/)、[`CU_USAGE.md`](CU_USAGE.md)、[`RESEARCH_STATE.json`](RESEARCH_STATE.json)、[`PROGRESS.md`](PROGRESS.md)
