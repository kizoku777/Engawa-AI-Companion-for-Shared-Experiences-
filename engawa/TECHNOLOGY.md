# 技術構成 — Engawa 0.6.0-dev（Phase 19 統合後）

**2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

[トップ](../README.md) · [状態と検証](DEVELOPMENT_STATUS.md) · [研究索引](REPOSITORY_INDEX.md)

## 研究ブランチの実行経路（2026-12-22、main 未統合）

- [PSD連携](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ANDROID_INTEGRATION_HANDOFF.md) では MuseOverlay の発話と感情信号を PsdEmotionExpressionAdapter に渡す。SpeechGestureConsistencyGuard が否定・引用などを扱い、TemporalExpressionController が重複反応を抑える。画像素材は利用者が端末内で指定する。
- [掛け合い](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/FINAL_REPORT.md) では話者、話題、直近の会話、共有記憶を保持し、台詞の生成と表示時刻の決定を分ける。GPU上で使ったQwenは実験用。製品のAPI接続先は変更していない。

## データの流れ

```mermaid
flowchart TD
    A[許可された画面・再生音・利用者入力] --> B[権限 / PrivacySanitizer / 観察制限]
    B --> C[Accessibility / OCR / ASR / YAMNet / VAD]
    C --> D[ScreenChangeAnalyzer / ContextEngine / 世界・物語モデル]
    D --> E[TruthMaintenanceLayer / OccAppraisal / 記憶検索]
    E --> F[自律人格 v3 / CompanionPolicy]
    F --> G[EmbodiedBody / WebpMascot / TTS]
    F --> H[既存 Ai / DeepSeekProtocol]
    H --> I[予算 / 同意 / 単一実行 / 使用量]
    E --> J[(SQLite / episodic memory)]
    J --> E
    K[削除世代 / tombstone / 起動整合] --> J
    F -. debug SHADOW 数値だけ .-> L[SpontaneousSpeechGate]
```

図は機能境界の概念図。実コードの呼出順やすべての権限チェックの位置を厳密に描写するものではない。

## 現行製品の主な技術

Phase 19 は既存 AX/OCR/タイトル/URL から SocialWebScreenEngine と既存統一ルーターへ接続。詳細は [実行経路](ACTIVE_EXECUTION_PATHS.md)・[Phase19](PHASE19_INTEGRATION_REPORT.md)。新規VLM重みなし。

| 技術 | 役割・実装 | 制約 |
| --- | --- | --- |
| Android / Java 17 | Android 14以上、SDK35、Gradle 8.10.2/AGP8.8.2、Foreground Service と標準UI/Canvas | JDK21でCI、実機負荷未測定 |
| Accessibility / ScreenAccess | 同意・除外範囲、ウィンドウ撮影、文字・画面変化 | DRM、撮影不可、秘密画面・誤認に配慮 |
| Google ML Kit OCR | 日本語・中国語の認識SDK、字幕・UI文字 | Latin文字も扱う構成だが、英語・中国語・日本語の実ゲームOCR精度を個別に実証していない。Stage 10の英語専用winocr代替と区別 |
| ScreenChangeAnalyzer | フレーム変化・シーン切替 fallback | 意味理解やゲーム勝敗の確定ではない |
| sherpa-onnx 1.12.14 / SenseVoiceSmall | 端末内再生音ASR。取得した録音の書き起こし | 再生音のキャプチャ許可、DRM、話者、ノイズ、台湾華語・実機未検証 |
| YAMNet / TFLite 2.16.1 / Silero VAD | 環境音・発話区間の証拠 | 単一音から心情や会話意味を断定しない |
| WorldModelSession / NarrativeUnderstanding / TruthMaintenanceLayer | 作品別事件・予測・根拠と反証・未視聴情報制限 | 複雑な因果・意味理解は未検証 |
| OCC Appraisal / AdaptiveProfile | 感情評価・時間変化・可逆な個人適応 | 人格変化・ユーモア接続は実験フラグで統合。人間評価未実施 |
| SQLite / Store / CompanionMemory / NarrativeMemory | エピソード、会話、作品別記憶、日記、検索 | schema v6・永続BM25索引・source_ids/tombstoneを統合。実機長期負荷は未検証 |
| v3 自律人格 / CompanionPolicy | 注意・関心・発話と静観・身体動作・生活スケジューリング | 合成評価と自然な実利用は別 |
| EmbodiedBody / BodyEvidenceGate / WebpMascot | 53動作、口形優先、調停、余韻、有界キュー | bodyArbitration/bodyHybridは既定OFF、旧表現有効 |
| DeepSeek / Ai / DeepSeekProtocol | 必要な言語推論、構造化応答、既存prefix、予算・使用量 | 実API費用・キャッシュ、モデルの現行仕様は別途確認 |
| Android Keystore / PrivacySanitizer / deletion_state | キー保護、代表PIIマスク、同期削除マーカーと世代フェンス、再起動回復 | 生入力・export等の範囲、完全消去でない |
| ShadowEvaluationLog / RuntimeBudget | デバッグ限定の数値比較（同意・保持上限）、負荷に応じた停止/縮退 | 実運用の端末指標未計測 |

## 研究成果と採用条件

| 技術 | 研究結果 | 採用判断 |
| --- | --- | --- |
| SpontaneousSpeechGate 22特徴・627パラメータ（約2.5KB） | 合成24hで呼出候補83.2%削減、独立合成F1 .8325 | SHADOWのみ。Phase14 Hybrid独立final F1 .8741、quiet FP 0/720、重要見逃し0/420。自然さ未評価 |
| Stage8 S8-CNN / HGB8 | 制御視覚検知・映画シーン候補。統合音響 precision/recall に重大未達 | 非同梱、HGB8特徴器未移植 |
| Stage9 S9-CNN / INT8 | 制御 held-out R .9583/P .9684、静的INT8約534KB、ホストproxy | 動画用途条件付き候補。実ゲーム転移失敗、Android未計測 |
| Stage10 GameUI-Net / 時系列状態機械 | 未知タイトル AUROC .6846 frame-diff > 新fusion .6390、深層モデルは勝てず | 単純baselineを維持、独立実イベントラベル必要 |
| Stage11音響 | 音響ゲートの接続を統合 | 実環境・連続音認識は未検証 |
| Stage12ユーモア | 拒否済み話題の外部提案29/32→0/32（合成）、候補ガード | 安全ガード・一部小型判定の統合、実験既定OFF。人間評価未実施 |
| 階層記憶・忘却・検索・考察 | 重要Recall@10 .9977（合成CPU）、別監査で旧検索501件目以降脱落、要約からの復活、reranker parity問題 | SQLite v6・source_ids・長尾検索・削除ガード統合。追加研究モデルは別 |
| Character Animation V2 / Stage4 | ブラウザ実描画、足元最大20→1px、高jerk2173/2809→0、Java計算ベンチ | Android Canvas・素材パック統合、実験既定OFF、実機・人間評価前 |

### OSS・外部技術の扱い

既存ランタイム（sherpa-onnx、TFLite、ML Kit）を再利用し、追加の重いランタイムや大型常駐LLMは原則保留。既存研究の MemoryBank、A-MEM、RAPTOR、Generative Agents 等は設計参考であり、そのままライブラリ同梱したものではない。大規模教師Qwen等の学習・蒸留には未達実験もある。ESC-50/LoCoMo等の研究データや重みは個別利用条件があり、再配布を自動許可しない。

[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)、[OSS_DEPENDENCIES.md](OSS_DEPENDENCIES.md)、[素材条件](../ASSET_LICENSE.md) を確認すること。
