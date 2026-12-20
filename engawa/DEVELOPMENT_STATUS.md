# Engawa 開発状況

**0.6.0-dev · Android 14+ · 2026-12-21**  
[PR #29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29) を [main `3a5ba66`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/3a5ba662379c3416055045b61f1ace25aedaa0bc) に統合しました。公開版は引き続き **v0.5.1-preview** です。0.6 の公開は[凍結中](../QUALITY_FREEZE.md)です。

## 今できることと検証中の機能

| 領域 | main の状態 |
|---|---|
| 画面と再生音 | 許可された画面の文字・字幕・画面変化を観察。再生音の取得可否と発話区間を Stage 11 の音響判定に反映 |
| 共有記憶 | SQLite v6 に保存先を統一。BM25 検索、出典の追跡、元の記憶から派生したデータの削除に対応 |
| 会話と身体反応 | AutonomyHost で発話・無言の反応・静観を調停。既定は LEGACY。振り返り、人格変化、内輪ネタなどの実験機能はデバッグ限定・既定 OFF |
| 見た目 | 53 動作に加え、交換式キャラクターパック、Canvas 描画、縁側、初回案内の変更を統合。実機での見え方は評価待ち |
| DeepSeek | 送信前に費用を予約し、応答後に精算。既定月額上限は 3.03 USD（165 円/USD 換算で約 500 円）。実請求との照合は未実施 |

## 次の目標

[PR #30](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/30) の画面理解は main 未統合です。[第一段階の目標](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)は YouTube・X・Web の内容理解を**各分野で 90% 以上**にすることです。実機と人手による評価は残っています。

## 検証結果

PR #29 の JVM テストは 805 件成功。Android 15 エミュレーターは 93 件成功・失敗 0 件・既存の任意試験 21 件スキップ。lint はエラー 0 件・警告 51 件です。

[統合報告](CORE_PRODUCT_INTEGRATION_REPORT.md) · [実行経路](ACTIVE_EXECUTION_PATHS.md) · [予算](API_BUDGET_REPORT.md) · [統合後の CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50651939410)

### Phase 19 の比較用データ

[初回提出版の集計](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/6708c257b6cf87ab6c0b1a36514e1d9e3122b54c/engawa/SCORECARD.csv) で、回答可能な設問に対する正答率を比較しました。

| 分野 | 正答 | 正答率 | 同じ設問数で 90% に必要な追加正答 |
|---|---:|---:|---:|
| X / SNS | 117/140 | 83.57% | 9 |
| YouTube | 125/139 | 89.93% | 1 |
| Web | 130/140 | 92.86% | 0 |

この集計は固定した代理データでの結果です。重要な情報をどれだけ拾えたか、根拠なく断定していないか、回答不能な場合に保留できるかも別々に確認します。

[ロードマップ](ENGAWA_ROADMAP.md) · [検証記録](REGRESSION_REPORT.md) · [旧版からの移行](SIGNING.md)

<details><summary>Phase 15〜15.1 当時の記録（以下の状態・課題は当時のもの）</summary>

## Phase 15.1 品質修復（2026-12-20、レビュー待ち・main 未マージ）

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
- schema v5。将来の安定 work_key/source_ids、派生記憶・内輪ネタ・埋め込み・嗜好への削除伝播は [契約](PHASE15_MEMORY_DELETION_CONTRACT.md) の段階。schema v6 未実装。
- 既定 LEGACY、SHADOW は開発者設定（比較のみ）、DISTILLED 未解禁。研究候補のAPI削減率を現在の請求額に適用しない。
- Stage 8/9 CNN、HGB8、GameUI-Net、Stage12ユーモア候補、階層記憶モデル、Stage4連続メッシュ描画は非同梱/未統合。既存画面変化・OCR・ASR/音響で動く。
- RR-03：DeepSeekContextBridge は実送信未接続。既存 Ai のペルソナprefix、single-flight、予算予約・精算の経路を維持する。
- 月額試算は仮定・既存価格表での参考（Astra独立監査の1日3h/30日：LEGACY 166円、50%キャッシュ102円；Phase15候補144円/88円）。実料金、現在の単価・トークン・キャッシュ実測ではない。
- 継続署名、実機電力/熱、統合人間評価、ライセンス配布条件、ASR/OCRの多言語実データ検証が公開前の課題。

## 過去版と関連PR

過去の個別PRは当時の差分証拠であり、順に再マージすべき作業リストではない。最新の製品統合に含まれる変更と、まだ別の研究候補を混ぜないこと。古いPR・タグ・研究ブランチを履歴として保持し、[索引](REPOSITORY_INDEX.md)を入口にする。旧mainの詳細なPR依存表は [旧文書](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/4a61653882805e7526fa840fd94554c04d16cf7c/engawa/DEVELOPMENT_STATUS.md) に保存されている。

</details>
