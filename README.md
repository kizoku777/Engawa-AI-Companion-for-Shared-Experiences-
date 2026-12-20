# Engawa

**日本語** | [English](README.en.md)

**AI Companion for Shared Experiences**

ゲームで逆転した瞬間、一緒に喜ぶ。物語が進んだときに、以前の予想を思い出す。勉強中は静かに寄り添う。

Engawa（縁側）は、スマートフォンで毎日の体験を共有する Android 向け AI コンパニオンです。質問への返答だけでなく、状況に合わせて会話・表情・身振り・静観を選ぶことを目指しています。

> **開発中 / 0.6.0-dev（Phase 15）** · Android 14+ · 非公式・非商用・無料の個人開発  
> 2026-12-20 更新。開発コードの検証済み基点は [`a30a2b8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b)。製品に未統合の研究は以下の表で明示しています。一般利用向け安定版・実機検証済み版ではありません。

> **品質修復ブランチの検証（main 未マージ）:** `fix/phase15-release-reliability`（基点 `147f6db`、修正 `39e8cb0`）で [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) の Android 15 回帰5件を根本修正しました。専用 Android 15 エミュレーター全回帰 **64 passed / 0 failed / 10 skipped（既存スキップ）**、JVM **647/647**、lint **0 errors / 40 warnings**、privacy probes **12/12**、fault probes **25/25**、プロセス kill/再起動成功、31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）（[Phase 15.1 品質回復レポート](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md)）。継続署名鍵は未登録、実機未実施、main へのマージ・RC・公開は未実施のため、**品質凍結と公開保留は継続**しています。

> **品質修復フェーズ（新機能・UI開発凍結）**：[Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) の回帰5件は品質修復ブランチで修正・検証済みですが **main 未マージ**です。品質ゲート通過・オーナーの判断まで、新機能・UI・研究成果の製品統合と公開を停止します。[品質修復・リリースゲート](QUALITY_FREEZE.md)。

## 統合候補ブランチ: `integration/unified-engawa-experience`（2026-12-20）

品質凍結中の基点 `main`（`147f6db`）から独立した統合候補ブランチで、Issue #21 の修正と研究・UX 成果を **オプトイン既定 OFF** で 1 つのコンパニオンにまとめました。`main`・公開 Release・品質凍結には触れていません。

| 項目 | 状態 |
| --- | --- |
| Issue #21（Phase 15 Android 15 回帰5件） | `39e8cb0` を `3af672f` として保持。Phase 15.1 証跡（JVM 647、Android 15 エミュレーター 64 pass / 0 fail / 10 skip、kill/restart、31分連続、12 privacy probes、25 fault probes）を同梱 |
| 統合候補（既定 OFF） | `unifiedMemory` / `unifiedCognition` / `unifiedHumor` / `unifiedPerception` / `unifiedBudgetGuard`。通常設定 UI は追加せず、既定値はすべて `false`。詳細は [有効機能レポート](engawa/ENABLED_FEATURES_REPORT.md) |
| 採用 UX・描画 | `21ebee4`（縁側・時間テーマ・オンボーディング・吹き出し）と `f0780a3`（P0 視覚修復・汎用キャラクターパック仕様・品質改善）を統合。ポータブル描画エンジンは Debug 開発者オプトインのみ、Release は LEGACY 固定 |
| 評価・予算 | 合成 JVM 比較 [EXPERIENCE_EVALUATION.md](engawa/EXPERIENCE_EVALUATION.md)（実 API / 実機 / 人間評価ではない）と 60時間/月・500円推定 [API_BUDGET_REPORT.md](engawa/API_BUDGET_REPORT.md) |
| 検証 | [REGRESSION_REPORT.md](engawa/REGRESSION_REPORT.md)。有料 API 0 回、GPU なし。物理 Motorola edge 40・Android Canvas 実描画・実 DeepSeek・人間評価は未検証 |
| 成果物一覧 | [統合マトリクス](engawa/MASTER_INTEGRATION_MATRIX.csv) · [アーキテクチャ](engawa/UNIFIED_ARCHITECTURE.md) · [失敗事例](engawa/FAILURE_CASES.json) · [ライセンス監査](engawa/LICENSE_AUDIT.md) · [再現手順](engawa/REPRODUCE.md) · [ロードマップ](engawa/ROADMAP.md) |

## どんなアプリ？

| 体験 | 実装されている基盤 |
| --- | --- |
| ゲーム・動画を一緒に楽しむ | 同意した画面・再生音の観察、字幕・音響・画面変化、共同鑑賞イベント |
| キャラクターが自然に反応 | 53 種類の既存動作、口パク、感情・生活行動、発話との調停 |
| 一緒に過ごした日々を覚える | SQLite の会話・記憶、作品別の物語・予想・関係性、日記 |
| 自分から話す・静かにいる | 端末内自律人格 v3、発話ゲート、状況・予算による抑制 |
| 日常に寄り添う | 縁側・思い出・人物・API・設定の5タブ、生活サポート |
| 安価・プライバシー重視 | 軽量な端末内処理、明示同意によるクラウド相談、停止・削除・予算 |

## 最新開発版と研究の違い

| 領域 | 状態 |
| --- | --- |
| Phase 13–15 認知・身体性・安全性 | **製品コードに統合済み**。TruthMaintenanceLayer、NarrativeUnderstanding、OccAppraisal、EmbodiedBody、削除世代ガードと起動時回復 |
| 自発発話の蒸留と Hybrid | **SHADOW/封印候補**。LEGACY 既定、SHADOW はデバッグ限定、DISTILLED は未解禁 |
| Stage 8–10 ゲーム・動画理解 | **研究のみ／一部契約実装**。Stage 9 CNN の制御映像評価は改善、未知ゲームへの転移未達。モデル重み未同梱 |
| Stage 11 環境音理解 | **研究参照＋統合候補（既定 OFF）**。純 Java のイベント状態機械と音声欠落ゲートのみ移植。研究重みは非同梱、実機未検証 |
| Stage 12 日本語ユーモア | **統合候補（既定 OFF）**。360 ケースパリティ、統一安全ガード、永続拒否・クールダウン。合成 authored のみ、人間評価・実 LLM 未検証 |
| 長期共有記憶・忘却・考察・人格進化 | **統合候補（既定 OFF）**。`unifiedMemory` の出典付き派生記憶・tombstone・削除連鎖。実機性能・実データ評価は未実施 |
| 連続アニメーション・素材交換 | **候補同梱（描画エンジンは既定 OFF / Debug 限定）**。Stage 4/V2 と汎用キャラクターパック仕様。Java2D 実ピクセル検証、Android Canvas/実機は未検証 |

詳しい技術と実測値は [技術ガイド](engawa/TECHNOLOGY.md)、[開発状況](engawa/DEVELOPMENT_STATUS.md)、[研究一覧](engawa/REPOSITORY_INDEX.md) へ。

## 検証状況

Phase 15 基点 `a30a2b8` の報告：**JVM 645/645**、lint 0 errors / 40 warnings、独立回帰25/25 fault probes、修正後プライバシープローブ12/12、専用 Android 15 エミュレーターのプロセス終了・再起動回復試験成功。実機の長時間計測・一般利用者による品質評価は未実施です。研究の合成評価値は実利用精度を保証しません。

統合候補ブランチ `integration/unified-engawa-experience`（2026-12-20）の実測：**JVM 142 suites / 763 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` **0 errors / 51 warnings**、`assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac` 成功。自前 Android 15 AVD で `UnifiedStoreDeviceTest` **3/3**、既存回帰（Store / Narrative / Phase 11 Memory / Consent / CharacterPack / Activity / Overlay）**20/20**、UX 撮影・Phase 14 **4/4** を確認。全件実行は **78 件中 67 成功 / 1 失敗 / 10 スキップ**で、既存 `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt` が未解決の失敗として残っています（詳細・未検証項目: 物理 Motorola edge 40、実 DeepSeek API、Android Canvas 実描画、人間評価は [REGRESSION_REPORT.md](engawa/REGRESSION_REPORT.md) を参照）。Phase 15.1 の証跡（JVM 647、Android 15 74 件中 64 pass / 0 fail / 10 skip、kill/restart、31 分連続、12 privacy probes、25/25 fault probes）は `engawa/quality/phase15_1/after/` に同梱しています。

## 試す・開発する

- [公開プレビュー v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview)：**旧版**。Phase 15 の修正は含まれません。最新開発版と混同しないでください。
- [GitHub Actions](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions)：開発版のビルド結果と期間限定 Artifact。公開 Release とは別です。
- [Android 導入・開発ガイド](engawa/README.md) · [署名と移行](engawa/SIGNING.md)
- JDK 21、Android SDK 35、Gradle Wrapper 8.10.2（Java ソース互換17）。
- 旧APKと署名が異なる場合、上書きできません。アンインストール前にバックアップと復元範囲を確認してください。

## 研究・開発資料

| 資料 | 内容 |
| --- | --- |
| [技術ガイド](engawa/TECHNOLOGY.md) | 認識・記憶・発話・描画・安全性・API |
| [リポジトリ索引](engawa/REPOSITORY_INDEX.md) | ブランチと固定コミット、採用・保留・不採用 |
| [開発状況](engawa/DEVELOPMENT_STATUS.md) | 現在の基点、検証、残る不具合、費用 |
| [ロードマップ](engawa/ENGAWA_ROADMAP.md) | 次に統合する領域、UX・素材交換方針 |
| [更新記録](engawa/PROGRESS.md) | Phaseごとの履歴 |
| [Phase 15.1 品質回復レポート](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md) | Issue #21 の原因・修正・検証証跡・残るゲート |
| [Phase 15.1 再現手順](engawa/REPRODUCE_PHASE15_1.md) / [失敗事例](engawa/FAILURE_CASES_PHASE15_1.json) / [回復マトリクス](engawa/QUALITY_RECOVERY_MATRIX.csv) | 専用エミュレーター検証の再現と証跡 |
| [実機評価チェックリスト](engawa/PHASE15_1_REAL_DEVICE_CHECKLIST.md) | Motorola edge 40 向け・未実施 |
| [リポジトリ整理記録](REPOSITORY_MAINTENANCE.md) | main統合、PR・Release整理、CI |
| [権利・配布](RIGHTS_AND_DISTRIBUTION.md) / [素材条件](ASSET_LICENSE.md) | コードとキャラクター素材の条件を分離 |

## 安全性・権利

画面・音声・クラウド送信はそれぞれ許可された範囲に限定します。保存する情報の管理、停止、削除を用意していますが、機密情報検出は完全ではありません。ユーザーが入力した保存データとエクスポートは生の情報を含み得ます。利用者は対象アプリ、送信範囲、API 予算を確認してください。

東北イタコ © 株式会社 SSS LLC。非公式の非商用・無料二次創作です。コードのライセンスはキャラクター素材の再利用許諾ではありません。VOICEVOX等の将来候補、モデル、データ、名称についても採用・配布前に個別条件を確認します。
