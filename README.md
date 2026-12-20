# Engawa

**日本語** | [English](README.en.md)

**AI Companion for Shared Experiences**

ゲームで逆転した瞬間、一緒に喜ぶ。物語が進んだときに、以前の予想を思い出す。勉強中は静かに寄り添う。

Engawa（縁側）は、スマートフォンで毎日の体験を共有する Android 向け AI コンパニオンです。質問への返答だけでなく、状況に合わせて会話・表情・身振り・静観を選ぶことを目指しています。

> **開発中 / 0.6.0-dev（Phase 15）** · Android 14+ · 非公式・非商用・無料の個人開発  
> 2026-12-20 更新。開発コードの検証済み基点は [`a30a2b8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b)。製品に未統合の研究は以下の表で明示しています。一般利用向け安定版・実機検証済み版ではありません。

> **品質修復（Phase 15.1、PR #22 として main にマージ済み `2c83d36`）:** `fix/phase15-release-reliability`（基点 `147f6db`、修正 `39e8cb0`）で [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) の Android 15 回帰5件を根本修正しました。専用 Android 15 エミュレーター全回帰 **64 passed / 0 failed / 10 skipped（既存スキップ）**、JVM **647/647**、lint **0 errors / 40 warnings**、privacy probes **12/12**、fault probes **25/25**、プロセス kill/再起動成功、31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）（[Phase 15.1 品質回復レポート](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md)）。継続署名鍵は未登録、実機未実施、main へのマージ・RC・公開は未実施のため、**品質凍結と公開保留は継続**しています。

> **品質修復フェーズ（新機能・UI開発凍結）**：[Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) の回帰5件は品質修復ブランチで修正・検証済みですが **main 未マージ**です。品質ゲート通過・オーナーの判断まで、新機能・UI・研究成果の製品統合と公開を停止します。[品質修復・リリースゲート](QUALITY_FREEZE.md)。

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
| Stage 11 環境音理解 | **研究中**。最終成果未確認 |
| Stage 12 日本語ユーモア | **研究のみ**。合成評価、拒否・反復管理の候補。人間評価なし |
| 長期共有記憶・忘却・考察・人格進化 | **研究のみ／一部既存認知基盤**。将来の派生データ削除契約あり、全面統合は未実施 |
| 連続アニメーション・素材交換 | **研究・設計段階（凍結保持）**。Stage 4 のメッシュ描画改善・V2・パック化は未統合ブランチ `feature/portable-character-animation`（`5b66cfe`）に保存し、製品には未統合 |

詳しい技術と実測値は [技術ガイド](engawa/TECHNOLOGY.md)、[開発状況](engawa/DEVELOPMENT_STATUS.md)、[研究一覧](engawa/REPOSITORY_INDEX.md) へ。

## 検証状況

Phase 15 基点 `a30a2b8` の報告：**JVM 645/645**、lint 0 errors / 40 warnings、独立回帰25/25 fault probes、修正後プライバシープローブ12/12、専用 Android 15 エミュレーターのプロセス終了・再起動回復試験成功。実機の長時間計測・一般利用者による品質評価は未実施です。研究の合成評価値は実利用精度を保証しません。

品質修復ブランチ `fix/phase15-release-reliability`（main 未マージ）の実測：**JVM 647/647**（既存645 + 新規回帰2）、lint **0 errors / 40 warnings**、専用 Android 15 エミュレーター（AVD `Phase15QA` / `emulator-5580`）全回帰 **74 tests / 64 passed / 0 failed / 10 skipped（既存スキップ）**、privacy probes **12/12**、fault probes **25/25**、kill/再起動成功、31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）、0.5.1移行・同一試験鍵更新経路は成功（リリース署名鍵は未登録）。継続署名鍵未登録・実機未実施のため公開ゲートは未完了です。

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

## Phase 17（Shared Experience & Personality Integration）— main 統合基盤上の未マージ開発ブランチ

- **ブランチ:** `integration/phase17-shared-experience`（`main` 未変更・未公開・リリース保留継続）。最新 `main` `11cde2a`（Phase 16 統合基盤 PR #24）をマージし、Phase 17 の共有体験・人格・オプトイン統合を単一基盤上に再構成しました。
- **既定は LEGACY のまま:** Phase 17 の新機能は通常ユーザー向けに有効化していません。debug ビルドの `phase17Mode=shadow`（数値診断のみ・書込なし）または `phase17Mode=on` + `phase17ExplicitOptIn=true`（明示検証オプトイン）でのみ動作し、release ビルドは常に LEGACY に解決されます。新規の通常ユーザー設定は追加していません。
- **重複排除と統一:** Phase 17 独自の重複実装（`JapaneseHumor`, `InsideJokeStateMachine`, `StructuredReflection`, `SpeechArbitration`, `Phase17Budget`, `TinyHumorJudge`）を削除し、`Phase17Coordinator` が PR #24 の正規コンポーネントを調停します。共有体験は Phase 16 SQLite schema v6 `Store`（`entries` / 検索索引 / `derived_memories` / `deletion_tombstones`）を使用し、`UnifiedMemoryLedger` と `StructuredReflectionLedger` は実 `Store` では schema v6 SQLite に保存します。反省は `ReflectionIntegration`、ユーモア/内輪ネタは `UnifiedHumorPolicy` + `HumorIntegration` + `HumorStateStore` + `TinyHumorModel`、発話/身体は `UnifiedExperienceController` + `SpontaneousEmbodiedRouter`、予算は `UnifiedBudgetGuard` / `UnifiedEscalationRouter` を使用します。
- **実装:** 8 型共有体験記憶（閲覧≠同意・関連時のみ想起・未知語棄権・新規 DB なし）、構造化反省（TruthMaintenanceLayer / NarrativeUnderstanding / WorldModelSession / OccAppraisal / ReflectionTiming、未来記録の不可視、筋書き復唱/一般感想/未来リーク拒否）、キャラクター自身の人格進化（有界・可逆・反迎合・不在で劣化なし・削除で基準復帰、`character_event` 派生）、日本語ユーモア/内輪ネタ（統一安全ガード、明示拒否永久、削除復活なし、既存 Stage 12 小型判定モデル）、発話/身体アービトレーション（`SPEAK | SILENT_EMBODIED | IGNORE` を既存 53 アニメ ID と既存 Decision へ写像、動画解説/利用者発話/集中/緊迫/深刻で抑制）、DeepSeek 月 500 円予算計画（60h、worst 0.47196 円/回、17 回/時=1020 回/月=481.40 円、最大 1059 回）。
- **実製品経路:** `AutonomyHost.step` → `Phase17Coordinator.process`（opt-in のみ）、`AutonomyHost.model().think` と `ChatPanel` の既存コンテキスト末尾に参考追記（追加 API なし）、`MuseOverlay.worldModelForPhase17()`、削除フック。LEGACY は副作用ゼロ、SHADOW は数値診断のみ。
- **CI 回帰修正（既定保持）:** `ScreenObservationTest.autonomousEngineReactsOnTheDeviceWithoutAModel` の `default retention keeps no screen text` 失敗は、`Phase17DeviceTest` / `Phase17SoakDeviceTest` がグローバル SharedPreferences に `narrativeMemory` / `history` を残していたことが原因でした。両テストを隔離 SharedPreferences サンドボックス化し、既定保持の回帰テストを追加しました。本番既定（同意なしに画面本文を保存しない）は変更していません。
- **検証（統合コミット `ec4b3ee`、専用 AVD `EngawaP17` / `emulator-5596`）:** JVM **135 classes / 704 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` **0 errors / 40 warnings**、APK ビルド成功（Debug 111,542,191 B / SHA-256 `0be197f3c21225c223f5722fb0d134e686bfb5a03a749a9754df461f81bfef77`、Test 2,405,039 B / SHA-256 `f188ed85f2c89bb2c720ad15a6ff5a1eee167d3cfd67b3c95450885508bea16a`）。専用 AVD `EngawaP17` / `emulator-5596`: 修正後ターゲット実行 **OK (20 tests)**（`Phase17DeviceTest` 7/7、`Phase16UnifiedDeviceTest` 4/4、`StoreTest` 4/4、`NarrativeTest` 4/4、`ScreenObservationTest.autonomousEngineReactsOnTheDeviceWithoutAModel` fixture 使用 PASS）、Phase16 schema **8/8**、Phase17/Phase16 kill/restart **Phase 2 OK**、privacy probes **12/12**、runtime **28 tests / 25/25 fault probes**（`ec4b3ee`）。ローカル全端末スイートは 115 tests / 14 skipped / 3 timing-sensitive failures（低速エミュレーターの AdaptiveTurbo 間隔・ScreenObservation の periodicViewing/oneTap。対象テストと Phase17 テストは PASS）。31 分 soak: **OK (1 test)**、31 分実時間（1862.1 秒、587 ticks、利用者ターン 83、明示削除 25 回）、entries=9（上限 400）・derived=83（上限 250）・DB=160 KB（上限 32 MB）・PSS warm 38016 KB → final 39003 KB・unknownHits=0（棄権）・recorded=587、reflection=11/3、jokes=1、inside=0（`phase17_evidence/phase17_soak.log` / `soak_summary.json`）。
- **経験比較:** 9 シナリオ × 7 = **63 組**の旧 vs 改善ペア（改善非空 52・意図的沈黙 11、A〜E モード比較）。**すべて決定論的モック/ルール出力で実 LLM 出力ではなく、有料 API 0 回・人間評価 0 名・面白さ/自然さの主張なし。**
- **制約:** CPU のみ（GPU 0）、有料 API 0 回、個人/Astra 封印データ 0。Colab Social & Web Understanding と Antigravity アニメーション/UX 修正は未統合。実機・実 DeepSeek 品質評価・人間評価は未実施。
- **詳細:** [Phase 17 統合レポート](engawa/PHASE17_INTEGRATION_REPORT.md) / [実行経路](engawa/ACTIVE_EXECUTION_PATHS.md) / [統合マトリクス](engawa/MASTER_INTEGRATION_MATRIX.csv) / [経験比較](engawa/EXPERIENCE_COMPARISON.md) / [日本語会話例](engawa/JAPANESE_CONVERSATION_EXAMPLES.md) / [回帰レポート](engawa/REGRESSION_REPORT.md) / [再現手順](engawa/REPRODUCE.md) / [API 予算](engawa/API_BUDGET_REPORT.md) / [失敗ケース](engawa/FAILURE_CASES.json)。
