# Screen Understanding Acceptance — Phase 19 (Issue #26 / Milestone 1 P0)

更新: cycle 1 / 担当 2 / 対象ブランチ `t3/phase19-screen-understanding`（基点 main `3a5ba66`）

この文書は Issue #26 の 90% 受入契約に対する**現在地を正直に記録**する。プロキシ評価・実機評価・人間評価を混同しない。

## 1. 受入契約（Issue #26 要約）
- 第一段階の完了基準は **YouTube・X・Web の画面内容理解が各 90% 以上**、回答不能の棄権が高く、既存の同意・停止・削除・注入隔離・予算・回帰を維持すること。
- 最終受入はネイティブ Android（Accessibility + ML Kit OCR + 既存音声/ASR）の実画面経路、実データ・人間ラベル、実機での評価を必要とする。合成/プロキシ/研究の数値を製品受入の代替にしない。

## 2. 現在地（サイクル 1 / 担当 2）

| 受入項目 | 状態 | 根拠 / 備考 |
|---|---|---|
| Phase 19 Method C の最新 main 統合 | **実装済み（craft/forward-port）** | PR #30 の `SocialWebScreenEngine` / `Phase19Flags` / `SocialWebExperienceBridge` を main `3a5ba66` へ前方移植。`ScreenAccess` 構造化入力、`UnifiedPerceptionRouter`、`UnifiedExperienceController`、`MuseOverlay`、`AutonomyHost` v3 正本経路へ接続 |
| 既定 LEGACY / release fail-closed | **JVM テストで確認** | `Phase19Flags.resolveMode` / `mode(store)`。release コンパイル成功。既存 Phase 16/18 の既定 OFF/LEGACY 不変（全 JVM 回帰 151 suites / 816 tests / 0 failures） |
| schema v6 正本記憶・同意 | **実装済み（JVM 評価 + コンパイル済み計装テスト）** | `Store.addDetailedAt` 再利用、`source=screen19`、`event_key=shared:<kind>:obs_*`、最大 900 字要約（カテゴリ/言語/欠損/出典/範囲付き）。保存は EXPLICIT_OPT_IN + `observe` + `narrativeMemory` + 許可アプリ + 非重複時のみ。`Store.java` / `SharedExperienceMemory.java` / schema は不変 |
| 固定プロキシ評価 3 分野 90% | **プロキシ達成（実機・人間評価ではない）** | X 132/140 = 0.9429、YouTube 131/139 = 0.9424、Web 134/140 = 0.9571。改善前 PR #30 は 0.8357 / 0.8993 / 0.9286 |
| 回答不能 棄権 ≥ 90% | **プロキシ達成** | 3 分野とも 32/32 = 1.0000、誤回答 0 |
| 再訪重複抑制 ≥ 80% | **プロキシ達成** | 84/84 = 1.0000（Phase 16 LEGACY 0/84） |
| key_point 改善 | **プロキシ改善** | X 0.6071→0.8750、YouTube 0.7455→0.8545、Web 0.8214→0.8929。AX 多数時の OCR 切り捨て解消、OCR 重複除去の長さ条件、役割/長さ/ハッシュタグ/重複を考慮した決定的重要行選択 |
| Android 実機 / 専用 AVD 計装実行 | **未実施** | サイクル指示によりエミュレーターは使わず、`compileDebugAndroidTestJavaWithJavac` のみ成功。`Phase19SocialWebDeviceTest` は実行待ち |
| 実機 Motorola edge 40 / 人間ラベル / 人間評価 / 実 DeepSeek API | **未実施（0 件）** | プロキシ評価・JVM テストのみ。実 API 請求 0 回、GPU なし |
| Store 同意撤回の直接削除 | **一部未解決** | Phase 19 行は `source=screen19` かつ `shared:<kind>:obs_*` で他タスク契約に整合。`MuseOverlay.clearNarrativeConsent()` 経由の削除は実装済みだが、`Store.withdrawNarrativeConsent()` 本体の `shared:*` 削除は `Store.java`（並行担当）待ち |

## 3. プロキシ評価の内訳（`SCORECARD.csv` / `quality/autonomous/cycle-1/agent-2/phase19/scorecard.json`）

| 分野 | 回答可能 正解/全体 | 正答率 | 回答不能 棄権 | key_point 改善前 → 後 | LEGACY 正答率 |
|---|---:|---:|---:|---:|---:|
| X / SNS | 132 / 140 | 0.9429 | 32/32 = 1.0000 | 0.6071 → 0.8750 | 0.4429 |
| YouTube | 131 / 139 | 0.9424 | 32/32 = 1.0000 | 0.7455 → 0.8545 | 0.4820 |
| Web | 134 / 140 | 0.9571 | 32/32 = 1.0000 | 0.8214 → 0.8929 | 0.4357 |

- 評価種別: **JVM 製品エンジンを研究用 DOM-proxy fixture に適用したプロキシ評価**。ネイティブ Android の Accessibility/ML Kit 実測ではなく、人間 GT でもなく、実 API でもない。
- 言語別・type 別の全数値と失敗例 22 件は `scorecard.json` に保持。残存失敗は weak-reference ノイズ（X タイムスタンプ、Mastodon の会話未追加行、YouTube 視聴回数/生 handle 参照、破損 OCR 参照）が中心で、捏造で補完せず失敗例として残した。
- **round 1 修正:** タイトル経路の PII/注入隔離（pageTitle/windowTitle の sanitize/redact/handle 匿名化・注入フラグ反映・発話前 redact）と、observe 同意 OFF の fail-closed（エンジン/ルーター/ブリッジ/コントローラで画面理解・発話・API・記憶を発生させない）を実装し JVM テストで確認済み。プロキシスコアは修正前後で不変（X 0.9429 / YouTube 0.9424 / Web 0.9571）。

## 4. 90% を主張しないための明記
本ブランチは **Issue #26 の 90% 目標に対する実装・プロキシ評価基盤を前進させたが、実機・人間評価・実 API 検証は未実施であり、受入完了や公開可とは主張しない**。`all_domains_90pct_each=true` はプロキシ評価に対する値であり、`scorecard.json` の `target_90pct_note` と `evaluation_kind` にプロキシ限定であることを明記している。

残作業: (1) 専用 AVD / 実機での Android 計装テスト実行、(2) 並行 Store 担当の `shared:*` 同意撤回削除契約統合、(3) 実機 Motorola edge 40 + 実データ + 人間ラベル/評価 + 実 API 請求突合、(4) 実 Accessibility/ML Kit OCR の取得率計測。
