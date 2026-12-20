# Engawa

**日本語** | [English](README.en.md)

**AI Companion for Shared Experiences**

ゲームで逆転した瞬間、一緒に喜ぶ。物語が進んだときに、以前の予想を思い出す。勉強中は静かに寄り添う。

Engawa（縁側）は、スマートフォンで毎日の体験を共有する Android 向け AI コンパニオンです。質問への返答だけでなく、状況に合わせて会話・表情・身振り・静観を選ぶことを目指しています。

> **開発中 / 0.6.0-dev（Phase 15）** · Android 14+ · 非公式・非商用・無料の個人開発  
> 2026-12-20 更新。開発コードの検証済み基点は [`a30a2b8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b)。製品に未統合の研究は以下の表で明示しています。一般利用向け安定版・実機検証済み版ではありません。

> **Phase 20 統合準備（2026-12-21、Agent 3 独立QA）:** PR #29 は main にマージ済み（`3a5ba662379c3416055045b61f1ace25aedaa0bc`）。PR #30（Phase 19 Social & Web 画面理解）は未マージの Draft（`6708c25`）で、main とコンフリクトし `debug-apk` CI が失敗中（原因は CI の JDK 21 とローカル JDK 17 での日本語直後 `\b` 境界差）。Phase 20 の単一統合計画は [T3並行開発・統合計画](engawa/T3_PARALLEL_DEVELOPMENT.md)、監査・QA証跡は [Agent 3 handoff](engawa/quality/t3-parallel/AGENT3_INTEGRATION_QA_HANDOFF.md) を参照。公開リリース・署名鍵・既定フラグは引き続き凍結/未変更です。

> **品質修復（Phase 15.1、PR #22 として main にマージ済み `2c83d36`）:** `fix/phase15-release-reliability`（基点 `147f6db`、修正 `39e8cb0`）で [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) の Android 15 回帰5件を根本修正しました。専用 Android 15 エミュレーター全回帰 **64 passed / 0 failed / 10 skipped（既存スキップ）**、JVM **647/647**、lint **0 errors / 40 warnings**、privacy probes **12/12**、fault probes **25/25**、プロセス kill/再起動成功、31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）（[Phase 15.1 品質回復レポート](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md)）。継続署名鍵は未登録、実機未実施、RC・公開は未実施のため、**品質凍結と公開保留は継続**しています。

> **品質修復フェーズ（新機能・UI開発凍結）:** [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) の回帰5件は PR #22 / #24 で main にマージ済みです。ただし公開リリース・署名鍵・既定フラグの解除はオーナー判断まで停止し、Phase 20 統合は main への直接 push を行わずレビュー用ブランチで準備します。[品質修復・リリースゲート](QUALITY_FREEZE.md)。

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
| 長期共有記憶・忘却・考察・人格進化 | **Phase 18 長期共有記憶は PR #29 として main に統合済み**（schema v6、デバッグ限定オプトイン・既定 OFF）。Phase 19 の SNS/Web 画面理解は PR #30（Draft、未統合・CI失敗・競合あり） |
| 連続アニメーション・素材交換 | **研究・設計段階（凍結保持）**。Stage 4 のメッシュ描画改善・V2・パック化は未統合ブランチ `feature/portable-character-animation`（`5b66cfe`）に保存し、製品には未統合 |

詳しい技術と実測値は [技術ガイド](engawa/TECHNOLOGY.md)、[開発状況](engawa/DEVELOPMENT_STATUS.md)、[研究一覧](engawa/REPOSITORY_INDEX.md) へ。

## 検証状況

Phase 15 基点 `a30a2b8` の報告：**JVM 645/645**、lint 0 errors / 40 warnings、独立回帰25/25 fault probes、修正後プライバシープローブ12/12、専用 Android 15 エミュレーターのプロセス終了・再起動回復試験成功。実機の長時間計測・一般利用者による品質評価は未実施です。研究の合成評価値は実利用精度を保証しません。

品質修復ブランチ `fix/phase15-release-reliability`（PR #22 として main にマージ済み `2c83d36`）の実測：**JVM 647/647**（既存645 + 新規回帰2）、lint **0 errors / 40 warnings**、専用 Android 15 エミュレーター（AVD `Phase15QA` / `emulator-5580`）全回帰 **74 tests / 64 passed / 0 failed / 10 skipped（既存スキップ）**、privacy probes **12/12**、fault probes **25/25**、kill/再起動成功、31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）、0.5.1移行・同一試験鍵更新経路は成功（リリース署名鍵は未登録）。継続署名鍵未登録・実機未実施のため公開ゲートは未完了です。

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


## Phase 16 統合状況（2026-12-20、ブランチ `integration/phase16-unified-experience`、main 未マージ）

Phase 16 は検証済み研究と既存製品モジュールを接続し、既存の記憶・認知・発話・身体・画面音声・DeepSeek調整・予算経路に統合しました。**すべての新機能はデバッグ限定・既定 OFF**で、LEGACY・既存53動作・既存の同意/削除/予算契約を維持します。有料API呼び出し・GPU・新規研究・新規DB/スキーマ・新規モデル同梱はありません。

- 基点: `650a21b`（`fix/phase15-release-reliability`。Phase 15.1 の PR #22 は検証中に `main` へ `2c83d36` としてマージ済みのため、本ブランチの PR は `main` に対して Phase 16 差分のみです）。本ブランチの main へのマージ、リリース署名鍵登録、公開・タグ作成は行っていません。
- 実装: 501件目以降の記憶検索修正、出典 `source_ids` と削除 tombstone/派生伝播、要約の出典欠落防止、保存ベクトル整合性ガード、構造化反省（TruthMaintenance/NarrativeUnderstanding/WorldModel/OCC/AdaptiveProfile/ReflectionTiming 接続）、Stage 12 統一ユーモア方針＋小型モデル2種（3,229B/8,975B）＋内輪ネタ状態＋既存53動作への無言身体マッピング、統一 `SPEAK | SILENT_EMBODIED | IGNORE` ルーター、X/YouTube/Web/読書・勉強/アニメ向け画面・音響ルーター＋Stage 11 純Java音響ゲート、5段階 DeepSeek エスカレーション、¥500/月バケット予算ガード。
- 保留: キャラクター/UX（`fix/portable-character-visual-quality`、`feature/immersive-veranda-ux` 等）は実機実画素・人間評価未検証かつ他作業と競合するため統合せず、既存の吹き出し・ベランダ・オンボーディング・53動作を変更していません。Social/Web Understanding は研究が `in_progress` のため入力契約のみ（研究モデル未導入）。
- 検証: JVM **131 suites / 687 tests / 0 failed / 0 skipped**、lint **0 errors / 40 warnings**、release Java コンパイル成功、専用 Android 15 エミュレーター（API35 x86_64、port 5580）全回帰 **78 tests / 68 passed / 0 failed / 10 skipped（既存オプトイン）**、privacy probes **12/12**、runtime replay **28/28**（fault injection 25/25）、0.5.1 移行・kill/再起動・31分連続稼働（結果は `engawa/REGRESSION_REPORT.md`）、APK サイズ/SHA-256 は `quality/phase16/after/` に記録。
- 合成比較: X/YouTube/Web/アニメ/読書勉強 各15分・合計 **40 before/after pairs** を合成オフライン再生で保存（`engawa/quality/phase16/experience_comparison.csv`）。LEGACY 40発話/40 API 相当 → 統合 14ローカル発話/0 API/20無言身体/6沈黙、ユーザー発話中割込み0、緊張場面発話0。**合成データであり人間評価・実機評価ではありません。**
- 未実施: 物理 Motorola edge 40 実機、人間による面白さ・自然さ評価、実 DeepSeek 課金検証、リリース署名・公開。品質凍結は継続します。
- 詳細: `engawa/INTEGRATED_FEATURES_REPORT.md`、`engawa/UNIFIED_ARCHITECTURE.md`、`engawa/ACTIVE_EXECUTION_PATHS.md`、`engawa/MASTER_INTEGRATION_MATRIX.csv`、`engawa/REGRESSION_REPORT.md`、`engawa/REAL_DEVICE_CHECKLIST.md`。


## Phase 18 — Long-Term Shared Memory Integration (review branch, debug flags OFF)

Branch: `integration/phase18-memory-intelligence` (base `integration/phase16-unified-experience` `745e355`).
Main is untouched; this is a review branch only. All new Phase 18 flags are debug-only and OFF by default;
no paid API, GPU, release, signing-key or other-team character/UX change was made.

- **One canonical memory ledger:** schema v6 (`derived_memories` / `derived_sources` /
  `deletion_tombstones` + `entries.work_key` / `event_key` / `source_ids` / `pinned` / `archived` /
  retrieval counters) replaces the parallel Phase 16 narrative ledger. `UnifiedMemoryLedger` now delegates
  to schema v6 for real `Store` handles; the legacy `phase16:memory:ledger` JSON is migrated once and
  removed. Deleted text hashes block backup-import resurrection; stale writers are rejected by the
  deletion-generation guard.
- **Durable search:** SQLite postings index + exact BM25 + lightweight reranker over `muse.db`; benchmarked
  at 1k / 10k / 100k / 300k synthetic memories; independent natural-Japanese-question evaluation
  (orthographic variants, work-title omission/paraphrase, old-vs-recent/importance, unknown abstention).
- **Structured shared experiences:** `SharedExperienceMemory` stores watched videos/anime, web/X findings,
  game success/failure/comeback, predictions/results, shared jokes and character opinions/changes with
  stable keys, citations, explicit uncertainty, soft adaptive forgetting and deletion propagation.
- **Memory-grounded reflection/humor:** `MemoryCognitionBridge` reuses `ReflectionIntegration`,
  `UnifiedHumorPolicy` and `SpontaneousEmbodiedRouter` (yesterday's video, prediction correction,
  days-ago game moments, no rejected-joke reuse, cooldown, no interruption), plus opt-in cited memory
  context (≤3 items / 240 estimated tokens) in `CompanionMemory.promptContext`.
- **Synthetic evaluation only (not human or LLM-judge):** 120 Japanese shared-experience conversation
  comparisons across virtual 30/90/365/1095-day checkpoints, reflection evidence audit, humor safety audit,
  prompt token and ¥500/month budget simulation. See [SHARED_EXPERIENCE_MEMORY_REPORT.md](engawa/SHARED_EXPERIENCE_MEMORY_REPORT.md),
  [SCHEMA_MIGRATION_REPORT.md](engawa/SCHEMA_MIGRATION_REPORT.md), [REFLECTION_AND_HUMOR_COMPARISON.md](engawa/REFLECTION_AND_HUMOR_COMPARISON.md),
  [MEMORY_INTEGRATION_REPORT.md](engawa/MEMORY_INTEGRATION_REPORT.md), [API_BUDGET_REPORT.md](engawa/API_BUDGET_REPORT.md),
  [MEMORY_SEARCH_BENCHMARK.csv](engawa/MEMORY_SEARCH_BENCHMARK.csv), [REGRESSION_REPORT.md](engawa/REGRESSION_REPORT.md),
  [FAILURE_CASES.json](engawa/FAILURE_CASES.json), [REPRODUCE.md](engawa/REPRODUCE.md), and `engawa/quality/phase18/`.
- **Quality freeze continues:** no physical-device validation, no release/RC, no main merge until owner
  review and real-device/human evaluation.

## Phase 18 キャラクター・UX 最終統合（2026-12-20、ブランチ `integration/phase18-character-experience`、main 未マージ）

PR #24（`745e355`、`integration/phase16-unified-experience`）を知能系の正本とし、Phase 17 のキャラクター描画・素材交換パック・縁側/時間テーマ/吹き出し/オンボーディング UX のみを重複ゼロで選択統合しました。**新規実験フラグはすべて既定 OFF**、既存 WebP/PNG 原画無変更、有料 API 0 回・GPU なし・品質凍結継続です。

- **Phase 1（CI 修復）:** `.gitattributes` でキャラクターパックの `.json`/`.md` を `text eol=lf`・画像を `binary` と明示し、`rehash_pack.py`/`build_packs.py` も LF 出力へ修正。Git 正規 LF バイト列から `itako/manifest.json`（`expressions.json` 2517 B）・`aurora_pixel/manifest.json`（`expressions.json` 516 B）を再生成し、Windows/Linux 新規チェックアウト一致および GitHub CI 合格を検証。
- **Phase 2–3（重複ゼロ合流・素材交換性）:** PR #24 の記憶台帳・削除伝播・構造化反省・UnifiedHumorPolicy/TinyHumorModel・自発発話ゲート・知覚/音響/予算管理を 100% 保持したまま、共通エンジン座標/色ハードコード 0 件の `Stage4CharacterRenderer` + `AndroidCharacterCanvas`（Android 固有不具合 3 件修正済み）・`itako`/`aurora_pixel` パック交換・縁側 UX を統合。作成手順: [CHARACTER_PACK_AUTHORING_GUIDE.md](engawa/CHARACTER_PACK_AUTHORING_GUIDE.md)。
- **Phase 4（検証）:** JVM **144 suites / 775 tests / 0 failures**、lint **0 errors / 51 warnings**、release Java コンパイル成功、専用 Android 15 エミュレーター（API 35, `emulator-5598`）全回帰 **`OK (82 tests)`・0 failures**（`Phase16UnifiedDeviceTest` 4/4、`ScreenObservationTest` 4/4、`Phase17AndroidCanvasVerificationDeviceTest` 3/3、`UxAfterCaptureAndRegressionDeviceTest` 1/1）、30 分実時間 Android 15 Canvas ソーク **`OK (1 test)`**（1,800.01 s / 38,782 frames / p50 3.644 ms / p99 10.685 ms / PSS 56,975→57,359 kB / inversions 0 / lip-sync conflicts 0 / draw-after-stop 0）、**GitHub Actions CI（PR #27 run `50630266699`）全 3 ジョブ合格**（`debug-apk`・`android-tests` 70 passed / 0 failed / 12 skipped・`upgrade-from-051`）、5 場面共同鑑賞デモ動画（MP4/GIF、モック会話明記）、検証済み Debug APK SHA-256 `59aa152834d72a2fd9a7ca82a597a0fc2e7f4aa491ea655495244dfa295b262d`。
- **未実施:** 物理 Motorola edge 40 実機、人間による主観評価、実 DeepSeek API 検証、継続リリース署名・公開。詳細: [PHASE18_INTEGRATION_REPORT.md](engawa/PHASE18_INTEGRATION_REPORT.md)。
