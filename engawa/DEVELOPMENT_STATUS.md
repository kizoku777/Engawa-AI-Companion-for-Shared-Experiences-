# Engawa 開発状況（2026-12-21）

[トップ](../README.md) · [技術](TECHNOLOGY.md) · [全ブランチ](REPOSITORY_INDEX.md) · [次の作業](ENGAWA_ROADMAP.md)

> **品質修復フェーズ**：Issue #21 の全回帰5件は PR #22 / #24 で main にマージ済み。公開リリース・署名鍵・既定フラグ・研究の無審査統合は引き続き凍結中。[品質ゲート](../QUALITY_FREEZE.md)。

## Phase 18/19・Phase 20 統合準備（2026-12-21）

- **main の現在地:** PR #29（`integration/phase18-canonical-memory`、head `8e91f74`）が `3a5ba662379c3416055045b61f1ace25aedaa0bc` として main にマージ済み（2026-12-20T16:42:42Z）。main のツリーは `8e91f74` と同一。schema v6・Phase 18 長期共有記憶・P0 修正・キャラクター UX は main に含まれる（すべてデバッグ限定オプトイン、既定 OFF）。
- **PR #30（Phase 19 Social & Web 画面理解）:** `integration/phase19-social-web-understanding` head `6708c25`。OPEN の Draft、main と **CONFLICTING**（`merge-tree` で 9 ファイル競合）。CI run `50649858489` は `android-tests` / `upgrade-from-051` pass、**`debug-apk` fail**（`Phase19SocialWebTest` 2 件）。原因は JDK 21 と JDK 17 の日本語直後 `\b` 境界差。旧基点 `11cde2a` のため、そのままマージすると PR #29 の v6 Store・`AutonomyHost` 単一経路・共有音響ゲート・テスト専用ソース分離が後退する。
- **Phase 20:** ブランチ・PR は未作成。PR #30 を最新 main へ選択的に再適用し、JDK 21 修正・重複記憶経路整理・競合解消を行う計画を [T3 並行開発・統合計画](T3_PARALLEL_DEVELOPMENT.md) に記録。監査・QA は [Agent 3 handoff](quality/t3-parallel/AGENT3_INTEGRATION_QA_HANDOFF.md)。
- **Agent 3 ローカル QA（オフライン、main 相当の `8e91f74`、専用隔離 Android 15 AVD）:** JVM **150 suites / 805 tests / 0 failures / 0 errors / 0 skipped**、lint **0 errors / 51 warnings**、`assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac` 成功。Android 15 計装テスト結果は handoff に記載。有料 API 0 回、GPU なし、main へ未 push。
- **予算契約:** `UsageBudget.DEFAULT_MONTHLY_BUDGET_CENTS=303`（303 cents × 165 JPY/USD = ¥499.95 ≤ ¥500）、`UnifiedBudgetGuard.MONTHLY_CAP_MICRO_YEN=500×10^6`、`Ai.online` の DeepSeek ガード常時 ON、`remainingFraction` は実残高（保留・未申告を含む）を参照。月60時間（2h/日×30日）は計画上の仮定で、実行時の時間上限ではない。実 API 請求突合は未実施。
- **未実施:** 物理 Motorola edge 40 実機評価、有料 API による実請求突合、人間評価、GPU 研究、リリース署名鍵登録・RC・公開。品質凍結と公開保留は継続。

## Phase 15.1 品質修復（2026-12-20、main マージ済み PR #22）

- ブランチ: `fix/phase15-release-reliability`（基点 `origin/main` = `147f6db`、修正コミット `39e8cb0`）。
- 原因: **QR-01** `PrivacySanitizer` の 12 桁 MyNumber 検出が、日本語語に連結した通常の 12 桁 ID（起動直後のエミュレーターでは `System.nanoTime()` が 12 桁）を誤爆し、AI 記憶の保存拒否・インポート本文の伏字化を起こした。**QR-02** Phase 15 の編集で `CompanionMemory.java` の棄権文・legacy ラベルが `?` に文字化けした。
- 修正: `PrivacySanitizer.addMyNumberFindings` に Unicode 語境界＋MyNumber ラベル文脈ルールを追加（単独/区切り/明示ラベル付き 12 桁は引き続き検出）。`CompanionMemory` の日本語文字列を定数として復元。回帰テスト 2 件追加（既存テストの削除・skip・期待値緩和なし）。
- 検証（ローカル / 専用 Android 15 エミュレーター `Phase15QA` = `emulator-5580`）:
  - Issue #21 の5件すべて成功（個別実行: NarrativeTest 1/1、Phase11MemoryStage2DeviceTest 1/1、StoreTest 4/4）。
  - 全 Android 15 回帰 **74 tests / 64 passed / 0 failed / 10 skipped（既存のオプトイン試験スキップ）**、`Time: 255.017`、`OK (74 tests)`。CI の 59 passed / 5 failed / 10 skipped から失敗5件を解消。
  - JVM **123 suites / 647 tests / 0 failures / 0 errors / 0 skipped**（既存645 + 新規2）。`lintDebug` **0 errors / 40 warnings**。`assembleDebug`・`assembleDebugAndroidTest`・`compileReleaseJavaWithJavac` 成功。debug APK 108,903,301 bytes、SHA-256 `086cd46b2e720b9da4f7dc66a263f5ca94426a2621a01e73c719584a1e7b8ea4`。
  - 独立プライバシープローブ **12/12**、runtime replay **28/28**・fault プローブ **25/25**（MEM-02/03 PASS）・24h/72h 仮想時間違反 0・有料/外部 API 0。
  - `Phase15DeletionRestartDeviceTest`: phase1 `Process crashed.`（pid 消滅）、phase2 再起動後 `OK (1 test)`。
  - 31分連続稼働（`CoViewingProductDeviceTest`、31分設定・オフライン計数モデル）: 実時間 1,860.529 秒、620 frames / decisions、engineMeanMs 3.737、modelRequests 44、actualApiCalls 0、PSS 35,539→37,342 kB、Java 2,776→3,720 kB、native 6,213→6,751 kB、`OK (1 test)`（`quality/phase15_1/after/soak-coving-31min-*`）。
  - 0.5.1-preview 移行・同一鍵更新経路（一時試験鍵、`ci/prepare-upgrade.sh` 相当）: 公開 v0.5.1-preview APK（SHA-256 一致）を一時試験鍵で `SeedFrom051` により実行し旧データ6件を JSON 書き出し、別鍵 0.6 の上書き拒否、同一試験鍵での上書き更新・初回起動移行（`updatedOver051` OK）、強制停止後の再起動（`restartedAfterForceStop` OK）、新規インストール + 0.5.1 JSON インポート（6件復元・重複なし、`reinstalledAndImported051Export` OK）を確認（`quality/phase15_1/after/upgrade-check.log`, `upgrade-051-seed/`）。試験鍵は一時ディレクトリのみで使用・削除。継続署名鍵は未登録のため、リリース署名 APK・リリース鍵での上書き更新は未実施。
  - APK 監査: `research` / `portable` / `character-animation` / `stage4` / `fixture` / `androidTest` / `qwen` / `llama` / `gguf` / `yamnet` / `pcm` 等の不要・研究物エントリは 0。新規アセット・テスト APK・証跡は非同梱。
- **未完了・保留**: 継続署名鍵の Actions Secrets 登録、署名 APK とリリース鍵での同一署名更新、main へのレビュー後マージ、main のみからの RC、Motorola edge 40 実機 30/60/120 分（[実機チェックリスト](PHASE15_1_REAL_DEVICE_CHECKLIST.md)）、0.6.0-preview の公開・タグ・品質凍結解除。すべてオーナー判断待ち。
- 証跡・詳細: [Phase 15.1 品質回復レポート](PHASE15_1_QUALITY_RECOVERY_REPORT.md)、[再現手順](REPRODUCE_PHASE15_1.md)、[失敗事例](FAILURE_CASES_PHASE15_1.json)、[回復マトリクス](QUALITY_RECOVERY_MATRIX.csv)、`quality/phase15_1/`。


## 製品の基準と配布

| 区分 | 固定コミット・状態 |
| --- | --- |
| 開発版 | 0.6.0-dev / Phase 15 [a30a2b8](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b) |
| 先行統合 | Phase 14 [9b9745e](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/9b9745e96f0a9539ba8987e569b0092eb11f888f) |
| 旧公開版 | [v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview)（1bf2881、Phase 15 ではない） |
| 旧 main 文書の履歴 | [4a61653](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/4a61653882805e7526fa840fd94554c04d16cf7c) |
| 配布 | 開発APKはActions Artifact。安定リリース、継続署名鍵の登録・実機移行成功は未確認 |

## 検証の区別

| 対象 | 基点の報告結果 |
| --- | --- |
| JVM | 123クラス、645/645、失敗・エラー・スキップ0（Phase 14の623を維持＋22） |
| lint / build | 0 errors、40 warnings。debug/AndroidTest assemble・release Java compile 成功 |
| APK | debug 110,671,858 B、SHA256 `1df94a257639bcddae92eb374dc5d49ce152adf0e663fc19205e54373b961f3d`（基点のローカル成果。現行コミットの再生成物ではない） |
| 再現プローブ | 12/12プライバシー、25/25 fault probes、28/28評価テスト |
| エミュレーター | 専用 Android15 で kill/restart 回復1件・Phase14回帰3件成功。旧Phase14の24件は別基点 |
| 仮想時間 | 24h 17,280イベント・72h 51,840イベント、違反0の契約試験。実時間ではない |
| 実機 | Motorola edge 40 の30/60/120分、発熱・電池・FPS・PSS・音声・人間評価は未実施 |

根拠：[プライバシー](PRIVACY_HARDENING_REPORT.md)、[永続化](PERSISTENCE_RECOVERY_REPORT.md)、[回帰表](PRIVACY_REGRESSION_MATRIX.csv)、[再現手順](REPRODUCE_PRIVACY_FIX.md)、[Phase14統合](PHASE14_INTEGRATION_REPORT.md)。本整理では既存製品コードを変更せず、上記基点の報告と追加の GitHub CI を区別する。

## main統合後の CI（同日追記）

[run 50588679530](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50588679530)：debug APK（JVM/lint含む）、0.5.1からの移行ジョブ成功。継続署名ジョブは鍵未登録で署名APK生成なし。Android 15 全端末回帰 59 passed / 5 failed / 10 skipped。NarrativeTest 1件、Phase11MemoryStage2DeviceTest 1件、StoreTest 3件に失敗。原因は未確定で [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) に記録。製品コードは Phase15 基点と同一で、最新mainの全回帰は未達。0.6公開は保留。

## 重要事項

- PS-01/02/03：代表的なPII検出、削除マーカーの永続化と世代ガードで独立プローブの残存不具合を修正。PS-05/06ほかにも対処。ただし非JPローカル電話形式・曖昧な数字・画像等の取りこぼし、ユーザー入力の生保存/エクスポート、フラッシュの完全消去は保証しない。
- schema v6 は PR #29 で main に統合済み（stable work_key/source_ids、派生記憶・削除トゥームストーン）。`SharedExperienceMemory` 系はデバッグ限定オプトイン既定 OFF。Phase 19 の `screen19` 記憶は PR #30 側の未統合実装で、`UnifiedMemoryLedger` と v6 `derived_memories` の重複整理は Phase 20 の課題。
- 既定 LEGACY、SHADOW は開発者設定（比較のみ）、DISTILLED 未解禁。研究候補のAPI削減率を現在の請求額に適用しない。
- Stage 8/9 CNN、HGB8、GameUI-Net、Stage12ユーモア候補、階層記憶モデル、Stage4連続メッシュ描画は非同梱/未統合。既存画面変化・OCR・ASR/音響で動く。
- RR-03：DeepSeekContextBridge は実送信未接続。既存 Ai のペルソナprefix、single-flight、予算予約・精算の経路を維持する。
- 月額試算は仮定・既存価格表での参考（Astra独立監査の1日3h/30日：LEGACY 166円、50%キャッシュ102円；Phase15候補144円/88円）。実料金、現在の単価・トークン・キャッシュ実測ではない。
- 継続署名、実機電力/熱、統合人間評価、ライセンス配布条件、ASR/OCRの多言語実データ検証が公開前の課題。

## 過去版と関連PR

過去の個別PRは当時の差分証拠であり、順に再マージすべき作業リストではない。最新の製品統合に含まれる変更と、まだ別の研究候補を混ぜないこと。古いPR・タグ・研究ブランチを履歴として保持し、[索引](REPOSITORY_INDEX.md)を入口にする。旧mainの詳細なPR依存表は [旧文書](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/4a61653882805e7526fa840fd94554c04d16cf7c/engawa/DEVELOPMENT_STATUS.md) に保存されている。
