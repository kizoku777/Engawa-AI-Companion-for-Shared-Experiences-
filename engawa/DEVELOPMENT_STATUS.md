# Engawa 開発状況（2026-12-21）

[トップ](../README.md) · [技術](TECHNOLOGY.md) · [全ブランチ](REPOSITORY_INDEX.md) · [次の作業](ENGAWA_ROADMAP.md)

> **現在地（2026-12-21）**：main は `38c044baf6055791f667dd92d2d71b284ea43e3b`（PR #33 を 2026-12-21T04:36:37Z にマージ済み、マージ元 head `470708d`。ツリーは `470708d` と同一。PR #33 は Phase 19 Method C・同意ゲート・同意撤回削除・schema v6 正本記憶再利用・C2-F03・Cycle 4 fixture 修正を含む）。main 最新 CI は Engawa APK run `50729300988`（head `38c044b`、conclusion **success**、updated 2026-12-21T04:43:56Z）で `debug-apk` / `upgrade-from-051` / `android-tests` success（Android 15 emulator-5556 で **106 passed / 0 failed / 21 skipped**、screen fixture passed、periodic captions passed）。`release-signed-apk` はジョブ success だが継続署名鍵 Secrets 未登録のため **署名 APK 未生成**。Issue #21 回帰は Phase 15.1（PR #22 `2c83d36`）で修正・main 統合済み。公開リリース凍結は継続し、実機 Motorola edge 40・実画面/OCR・人間ラベル/人間評価・実 DeepSeek API 請求突合・Issue #26 正式受入は未実施（0件）。本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` は未マージ。詳細は [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) と [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md)。

## Cycle 4 統合候補（履歴: PR #33 head `470708d` として main `38c044b` にマージ済み・2026-12-21T04:36:37Z）

- ブランチ: `t3/integrate-approved-engawa-work`（PR #33 head `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`、基点 `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc` を祖先に維持、Cycle 4 前 head `b91fd2818ba57a81005d7251836ad15edf037a50`。2026-12-21T04:36:37Z に main へマージされ merge commit `38c044baf6055791f667dd92d2d71b284ea43e3b` になった）。
- 統合内容: 独立レビュー round 1 承認済みの3ブランチを `--no-ff` で統合、コンフリクトなし（変更ファイル重複なし）。
  - `t3/fix-crash-recovery-generation-fixture`（`8781455`）: `Phase18ConsentWithdrawalDeviceTest.java:533-534` と `:850-851` の `UPDATE deletion_state SET value=? WHERE key='generation'` を `INSERT OR REPLACE INTO deletion_state(key,value) VALUES('generation',?)` へ変更し、新規 DB でも `markerGeneration` を永続化。断言 `:604`/`:645`・skip・製品コード・スキーマは未変更。
  - `t3/update-pr33-ci-evidence`（`dd6c20f`）: run 50690149282 の failure 確定事実（head `b91fd28`、debug-apk/upgrade-from-051 success、release-signed-apk/expression eval skipped、android-tests 127 tests = 105 passed / 1 failed / 21 skipped、line604 expected:<1> but was:<0>、:533/:850 fixture 原因）を文書/JSON/cycle-3 証跡へ反映。
  - `t3/socialweb-consent-context`（`3f090f1`）: C2-F03 の `SocialWebScreenEngine` BOILER から裸の `同意` を除去し、40文字以下の全体一致ラベル（同意/同意する/すべて同意/Cookieに同意/同意して続行/すべて同意する/同意しない/Accept all 等）のみ `CONSENT_UI_LABEL` として chrome(NAV) 判定。同意含有本文・見出しは HEADING/BODY として importantPoints/memorySummary/promptHint に保持。`Phase19SocialWebTest` に双方向 JVM 回帰（suite 15 tests）を追加し、`Phase19SocialWebDeviceTest` の中立語回避 fixture を同意含有本文の保存・検索・撤回削除検証へ更新。新規依存・スキーマ変更なし。
- 検証（ローカル、JDK17 OpenJDK 17.0.20.1 Microsoft、`--offline --no-daemon --rerun-tasks`、有料 API 0・GPU なし・新規依存 0・エミュレーター未使用）:
  - 全 JVM 回帰: **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**（Cycle 3 153/851 から +1、Phase19SocialWebTest 15/15、PersonalAdaptationPhase12Test 13/13、Phase13CognitiveCompanionTest 7/7、Phase18MemoryPersonalityJvmTest 12/12）。
  - `compileDebugAndroidTestJavaWithJavac` 成功（コンパイルのみ）、`assembleDebug` 成功（`app-debug.apk` 113,749,293 bytes、SHA-256 `0A29B48C40C005DB3AE769F600BF525B0631D6B418BCA4AC24D79A0720B1EF47`）、`lintDebug` 成功（0 errors / 51 warnings）。
  - Proxy 評価: 承認ブランチ3証跡の JVM DOM-proxy は X 132/140 = 0.9429、YouTube 131/139 = 0.9424、Web 134/140 = 0.9571、abstain 32/32 each、revisit suppression 84/84 で Cycle 3 baseline と同一（合成 proxy のみ、実画面・人間評価ではない）。
- CI（push 後、Engawa APK）:
  - **main 最新（マージ後）: run 50729300988**（head `38c044baf6055791f667dd92d2d71b284ea43e3b`、status completed、conclusion **success**、updated 2026-12-21T04:43:56Z）: `debug-apk` success（156539250012）、`upgrade-from-051` success（156539249979）、`android-tests` success（156539249745、Android 15 `emulator-5556`、**106 passed / 0 failed / 21 skipped**、screen fixture passed、periodic captions passed、既存 skip 21 不変）、`release-signed-apk` はジョブ conclusion success（156540463641）だがログに継続署名鍵 Secrets 未登録のため作成していないと明記され **署名 APK 未生成**（PR checks rollup では `release-signed-apk` / `eval` は skipped 表示）。
  - **マージ前履歴: run 50695173604**（head `470708d`、conclusion success、updated 2026-12-20T23:39:25Z）: `debug-apk` / `upgrade-from-051` / `android-tests` success（106 passed / 0 failed / 21 skipped）、`release-signed-apk` skipped（156432454944）。別 workflow Engawa expression eval run **50695169754**（同 head）は skipped。前回 run 50694195391（head `17bc98f`）も success。これにより Cycle 3 run 50690149282 の唯一の失敗 line604（fixture 不備）は解消し、0 failed・21 skipped を確認。CI はエミュレーター検証であり実機・人間評価ではない。
  - 本書を含む docs-only 正本化は別ブランチ `t3/pr33-ci-integration-readiness` 上にあり未マージ。PR #33 は既に main マージ済みのため、取り込み先は別PR/直接統合の判断となる。
- 未実施・未達・リスク・承認待ち:
  - 実機 Motorola edge 40 での `connectedDebugAndroidTest`・実画面/OCR/実 DeepSeek API・人間ラベル/人間評価・Issue #26 正式受入・有料サービス・研究 GPU は未実施（0件）。CI の Android 15 エミュレーター検証（106 passed / 0 failed / 21 skipped）と `upgrade-from-051` success は実機評価ではない。`Phase17Coordinator.chatPromptContext` workKey 未使用、Phase18 記憶 context の推定 token 上限は純 JVM 契約のみ。C2-F01 の保持精度は列挙シナリオと CI green の範囲で、全 generic value/domain の網羅保証ではない。C2-F03 の同意UI判定はラベル形状ヒューリスティックで実画面バナー表現の網羅は未検証。
  - 既定フラグは `LEGACY`・Phase 16/18/19 は debug 限定 opt-in のまま（main 統合済み分類 B、既存既定経路は A）。main マージはオーナーにより PR #33 merge commit `38c044b` として実施済み。公開・タグ・リリース・force push は行わずオーナー承認待ち。旧 PR #30/#25/#23 は 2026-12-21T04:45 にクローズ済み（未マージ）、オープン PR は #3/#32/#34 等で、いずれも本作業では変更・クローズ・削除していない。旧 PR の実状態は [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) §6、A–G 分類は [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) R59〜R72。
- 証跡: `quality/autonomous/cycle-4/integration-c4/verification.md`、`quality/autonomous/cycle-4/integration-c4/test-summary.json`、同ディレクトリの Gradle/Java ログ、各承認ブランチの `quality/autonomous/cycle-4/agent-*/`、Cycle 3 証跡への追記。Cycle 3 以前の記録は下記に履歴として保持。

## Cycle 3 統合候補（履歴: その後 PR #33 として main `38c044b` にマージ済み）

- ブランチ: `t3/integrate-approved-engawa-work`（基点 `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc` を祖先に維持）。
- 統合内容: 独立レビュー round 1 承認済みの3ブランチを `--no-ff` で統合、コンフリクトなし。
  - `t3/phase18-deletion-search-contract`（`f3b5087`）: `Phase18ConsentWithdrawalDeviceTest.crashRecoveryMarkerCompletesSameDeletionIdempotently` の削除対象 fixture（obs18/obs19/derObs18/derNarrative）に削除専用マーカー「撤去テスト」を導入し、保持対象と共有する「回復」との語彙衝突を解消。クラッシュ窓で obs18/obs19 がヒットすることを事前確認し、回復後・marker replay 後に削除専用語のヒットが空・obs18/obs19 が削除本文/共有語クエリのヒットに含まれないこと・保持対象 normal/historyObs/derNormal/derHistory/derHistoryJoke が検索/保持されることを明示検証。テスト削除・skip・断言緩和なし。
  - `t3/fix-consent-tombstone-recovery`（`bc3dbff`）: `Store.applyConsentScope` が DDL 定数 `TOMBSTONE_TABLE`（CREATE TABLE 文）を `db.query` のテーブル名に渡していた誤用を修正し、実テーブル名定数 `TOMBSTONE_TABLE_NAME = "deletion_tombstones"` を追加。`TOMBSTONE_TABLE` は `execSQL` 専用のまま維持。entry 行が既に存在しない tombstone のみの回復状態を再現する計装回帰 `StoreTest.tombstoneOnlyConsentRecoveryCleansDiaryAndArchive` を追加し、回復後の該当 entry 由来日記 item/body とアーカイブ項目の削除、手動日記・対象外 entry・履歴会話の保持、tombstone に生本文を入れないハッシュ契約を検証。スキーマ変更なし。
  - `t3/preserve-profile-on-forget`（`57c457e`）: `AdaptiveProfile` の逆包含 `n.contains(c)` を削除本文由来のノート候補と topic 抽出ラベルに限定し、observation の value/domain と explicit/hidden 設定のキー・値は順方向一致（`c.contains(n)`）のみに変更。`forgetText`/`forgetWork` 双方で、汎用語 like/slow/brief を含む無関係な削除本文が別トピックの value=like 観測・explicit conversation_frequency=low / explanation_detail=brief・hidden 状態を保持する JVM 精度回帰2件を `PersonalAdaptationPhase12Test` へ追加。NFKC 正規化・クリップノート・topic・journal 再ハッシュ・rollbackTo 復活防止・disabled purge の既存契約を維持。
- 検証（ローカル、JDK17 OpenJDK 17.0.20.1 Microsoft、`--offline --no-daemon --rerun-tasks`、有料 API 0・GPU なし・新規依存 0）:
  - 全 JVM 回帰: **153 suites / 851 tests / 0 failures / 0 errors / 0 skipped**（Cycle 2 153/849 から +2 = ブランチ3の精度回帰2件、既存テスト削除・skip追加なし）。対象 `PersonalAdaptationPhase12Test` 13/13。
  - `compileDebugAndroidTestJavaWithJavac` 成功（コンパイルのみ）、`assembleDebug` 成功（`app-debug.apk` 113,749,293 bytes、SHA-256 `E04C5CB77D8C923E1DF54CAF05A30B3093D3D0FAF854516CA7A07EA46FEB1BCF`）、`lintDebug` 成功（0 errors / 51 warnings）。
- 未実施・未達・リスク・承認待ち:
  - Android エミュレーター未使用・実機なしのためローカルでは `connectedDebugAndroidTest` 未実行。`Phase18ConsentWithdrawalDeviceTest`・`StoreTest`（新規 tombstone 回復回帰を含む）・`ChatPanelConsentDeviceTest`・`Phase19SocialWebDeviceTest`・`ObservationRetentionDeviceTest` はコンパイルのみ。
  - push 後 CI **run 50690149282**（Engawa APK、head `b91fd2818ba57a81005d7251836ad15edf037a50`、updated 2026-12-20T22:49:52Z）は **failure 確定**。ジョブ別: `debug-apk` success、`upgrade-from-051` success、`release-signed-apk` skipped、`android-tests` failure。別 workflow の Engawa expression eval run 50690146025 は skipped。`android-tests` は 127 tests = **105 passed / 1 failed / 21 skipped**（screen fixture: passed、periodic captions: passed）で、失敗は `Phase18ConsentWithdrawalDeviceTest.crashRecoveryMarkerCompletesSameDeletionIdempotently`、`Phase18ConsentWithdrawalDeviceTest.java:604` の `recovery does not advance generation expected:<1> but was:<0>`。原因は fixture の `:533`/`:850` が `UPDATE deletion_state SET value=? WHERE key='generation'` を、初回削除まで行が作られない `deletion_state` の `generation` 行へ実行して0行にしか作用せず、`markerGeneration` が永続化されない不備。製品コードの削除・回復ロジックの失敗と断定しないが、CI は未 green。
  - 上記 line604 fixture 不具合は Task1（別担当）で修正対応し、Cycle 4 で承認済み修正 `8781455` を統合して新 CI **run 50694195391**（head `17bc98f`）が **success**（android-tests 127 tests = 106 passed / 0 failed / 21 skipped、debug-apk/upgrade-from-051 success）を確認した（詳細は上記 Cycle 4）。
  - 前 cycle の C2-F01（逆包含による汎用短語の過剰削除）はコード修正と JVM 精度回帰2件で対応し、Cycle 4 の CI run 50694195391 で android-tests green を確認したが、全 generic value/domain に対する保持精度の網羅的保証はなく実機確認が必要。`Phase17Coordinator.chatPromptContext` の `workKey` は未使用、Phase18 記憶 context の推定 token 上限は純 JVM 契約のみ、C2-F03 の同意UI判定はラベル形状ヒューリスティックで実画面表現の網羅は未検証。なお Cycle 3 時点の `SocialWebScreenEngine` の `同意` BOILER 判定は Cycle 4 で修正・CI green 済み。
  - 実機 Motorola edge 40・人間評価・実 DeepSeek API・有料サービス・研究 GPU は 0 件。既定フラグは `LEGACY`・Phase 19 は debug 限定 opt-in のまま。その後 PR #33 はオーナーにより main `38c044b` へマージ済み（本docs作業ではない）。公開・タグ・リリース・force push は行わずオーナー承認待ち。旧オープン PR のうち #30/#25/#23 は 2026-12-21T04:45 にクローズ済み（未マージ）、#3/#32/#34 はオープンで、いずれも本作業では変更・クローズ・削除していない。
- 証跡: `quality/autonomous/cycle-3/integration-c3/verification.md`、`quality/autonomous/cycle-3/integration-c3/test-summary.json`、同ディレクトリの Gradle/Java ログ、各承認ブランチの `quality/autonomous/cycle-3/agent-*/`。Cycle 2 以前の記録は下記に履歴として保持。

## Cycle 2 統合候補（履歴: その後 PR #33 として main `38c044b` にマージ済み）

- ブランチ: `t3/integrate-approved-engawa-work`（基点 `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc` を祖先に維持）。
- 統合内容: 独立レビュー round 3 承認済みの3ブランチを `--no-ff` で統合、コンフリクトなし。
  - `t3/chatpanel-consent-persistence`（`a9cca7a`）: `ChatPanel.send` の `AdaptiveProfile.observeUserMessage` を `save.isChecked()` の明示保存ブロック内へ移動し、ローカル保存OFF時は adaptation の root/journal とも書かず、ON時は明示経路で1回だけ観測。`ChatPanelConsentDeviceTest` は4組合せを固有 token/topic で隔離し、OFF時 hit/DB/chat=0、ON/ON=ON/OFF、ON時 adaptation 観測+1 を厳格検証（期待値緩和なし）。
  - `t3/fix-consent-withdrawal-deletion`（`ec9e722`）: `AdaptiveProfile` の照合をパーサと同じ NFKC 正規化に統一し、disabled 時も含む `forgetText`/`forgetWork` で root/journal の削除本文一致観測・topic/domain・派生明示値を消去、`rollbackTo` での旧状態復活を防止。`Store.delete`/`deleteWork` の cold-start でも永続 adaptation を purge し、同意撤回 commit 後回復（`recoverPendingConsentWithdrawals`）でも adaptation 除去を完了。Phase18/19 計装 fixture を修正・回帰追加。
  - `t3/phase18-memory-context`（`c8b875b`）: 未回収の `origin/t3-frontend` `5f173a4` を回収。`SharedExperienceMemory.context` は広め recall から eventKey/正規化本文/citation 重複を除去し `maxItems`/`maxTokens` と先頭超過時の明示省略を維持、`Phase17Coordinator` は `recallSection`/`joinSections` で重複除去・per-item 上限・行途中切断なしの組み立てへ変更、`Phase18MemoryPersonalityJvmTest` 12件を追加。
- 検証（ローカル、JDK21 Temurin 21.0.7、`--offline --no-daemon --rerun-tasks`、有料 API 0・GPU なし・新規依存 0）:
  - 全 JVM 回帰: **153 suites / 849 tests / 0 failures / 0 errors / 0 skipped**（Cycle 1 152/830 から +19 = ブランチ1 +2、ブランチ2 +5、ブランチ3 +12、既存テスト削除・skip追加なし）。
  - 対象クラス: `MemoryConsentRetentionTest` 13/13、`PersonalAdaptationPhase12Test` 11/11、`Phase13CognitiveCompanionTest` 7/7、`Phase18MemoryPersonalityJvmTest` 12/12。
  - `compileDebugAndroidTestJavaWithJavac` 成功（コンパイルのみ）、`assembleDebug` 成功（`app-debug.apk` 113,749,293 bytes、SHA-256 `6F0D40035D738D8D532515A05E54EF39C9CD80D037100A2CD05F83072D0D0A3D`）、`lintDebug` 成功（0 errors / 51 warnings）。
- 未実施・未達・リスク・承認待ち:
  - Android エミュレーター未使用・実機なしのため `connectedDebugAndroidTest` 未実行。`ChatPanelConsentDeviceTest` 4組合せと `Phase18ConsentWithdrawalDeviceTest`・`Phase19SocialWebDeviceTest`・`ObservationRetentionDeviceTest` はコンパイルのみで、push 後 CI `android-tests`（失敗0件・既存 skip 21件不変）の確認待ち。`upgrade-from-051` もローカル未実行で CI 確認待ち。`debug-apk` はローカルビルド成功も CI 未確認。
  - 非ブロッカー残課題: `AdaptiveProfile.textMatches`/`stripSettingsMap` の逆包含 `n.contains(c)` は `like`/`low`/`high`/`brief`/`detailed` 等の汎用短語で無関係な観測・明示設定を過剰削除し得る（`FAILURE_CASES.json` C2-F01、将来の厳密化回帰を推奨）。`SocialWebScreenEngine` の BOILER 判定は `同意` を含む短行を chrome 扱いするため Phase19 fixture は中立語へ変更したが製品側改善は対象外。`Phase17Coordinator.chatPromptContext` の `workKey` は未使用のまま（既存仕様）。
  - Phase18 記憶 context の token 上限は純 JVM・推定 token の契約検証であり、実 API 入力 token 削減額・請求削減は未計測。実機 Motorola edge 40・人間評価・実 DeepSeek API・有料サービス・研究 GPU は 0 件。
  - 既定フラグは `LEGACY`・Phase 19 は debug 限定 opt-in のまま。その後 PR #33 はオーナーにより main `38c044b` へマージ済み（本docs作業ではない）。公開・タグ・リリース・force push は行わずオーナー承認待ち。旧オープン PR のうち #30/#25/#23 は 2026-12-21T04:45 にクローズ済み（未マージ）、#3/#32/#34 はオープンで、いずれも本作業では変更・クローズ・削除していない。
- 証跡: `quality/autonomous/cycle-2/integration-c2/verification.md`、`quality/autonomous/cycle-2/integration-c2/test-summary.json`、同ディレクトリの Gradle/Java ログ、各承認ブランチの `quality/autonomous/cycle-2/agent-*/`。Cycle 1 の記録は下記に履歴として保持。

## Cycle 1 統合候補（履歴: その後 PR #33 として main `38c044b` にマージ済み）

- ブランチ: `t3/integrate-approved-engawa-work`（基点 `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc`）。
- 統合内容: 独立レビュー承認済みの5ブランチを統合。既存の `t3/memory-consent-gate`（`9ed13d5`、ランタイム episodic 記憶書込みを同意フラグでゲート）と `t3/phase19-screen-understanding`（`f769b0f`、Phase 19 Method C 画面理解を最新 main / `AutonomyHost` v3 / schema v6 へ前方移植）に加え、`t3/fix-phase19-ci-regressions`（`a19c841`、CJK cue 境界の JDK17/21 差分修正と Android 計装テスト3件の修正）、`t3/prevent-chat-memory-leaks`（`1050286`、ChatPanel ローカル保存OFF時の `MuseOverlay.userText`→`AutonomyHost` 自動保存停止と保存ON時の明示/自動二重保存防止）、`t3/narrative-diary-consent-cleanup`（`67eddca`、`origin/t3/narrative-consent-screen-memory` の同意撤回時の画面観測・派生・索引・ミラー削除と削除対象 entry 由来の日記項目・本文・adaptation の出典単位削除、手動日記・対象外記憶は保持）を `--no-ff` で統合。マージ時のコンフリクトなし。
- 検証（ローカル、`--offline --no-daemon`、有料 API 0・GPU なし・新規依存 0）:
  - JDK17 対象 JVM: `Phase19SocialWebTest` 14 + `MemoryConsentRetentionTest` 11 = **25 tests / 0 failures / 0 errors / 0 skipped**。
  - JDK21 全 JVM 回帰: **152 suites / 830 tests / 0 failures / 0 errors / 0 skipped**（旧 PR #33 の 827 件 + CJK 回帰 1 件 + ChatPanel 同意契約 2 件、既存テスト削除なし）。
  - `compileDebugAndroidTestJavaWithJavac` 成功（`ObservationRetentionDeviceTest`・`Phase19SocialWebDeviceTest`・`Phase18ConsentWithdrawalDeviceTest`・`ChatPanelConsentDeviceTest` をコンパイルのみ）、`compileReleaseJavaWithJavac` 成功、`assembleDebug` 成功、`lintDebug` 成功（0 errors / 51 warnings）。
- 未実施・未達・承認待ち:
  - Android エミュレーター未使用、`connectedDebugAndroidTest` 未実行。上記4計装テストの実機/CI実行（`android-tests` で修正3件の通過・既存 skip 21件不変・`upgrade-from-051` 維持）は push 後の CI 確認待ち。実機 Motorola edge 40・人間評価・実 DeepSeek API 請求突合は 0 件。
  - Phase 19 の DOM-proxy 評価値（X 0.9429 / YouTube 0.9424 / Web 0.9571、棄権 32/32、再訪抑制 84/84）はプロキシ限定であり Issue #26 受入・公開可を意味しない。
  - `Store.applyConsentScope` の narrative 経路で `source=screen19` / `shared:<kind>:obs_*` 削除と削除 entry 由来の日記・adaptation 削除を実装したが、Android 計装実行は未確認。トランザクション commit 後 adaptation 除去前にプロセスが落ちた場合の回復は entry tombstone による日記のみで adaptation は未 hardening（任意の堅牢化課題）。
  - フラグは `LEGACY` 既定・Phase 19 は debug 限定 opt-in のまま。その後 PR #33 はオーナーにより main `38c044b` へマージ済み。公開・タグ・リリースはオーナー承認待ちで、公開は NO-GO。
  - 当時の他オープン PR（#32, #30, #25, #23, #3 等）およびブランチは本作業では変更・クローズ・削除していない（現在 #30/#25/#23 はクローズ済み、#3/#32/#34 はオープン）。
- 証跡: `quality/autonomous/cycle-1/integration-c1/verification.md`、`quality/autonomous/cycle-1/integration-c1/test-summary.json`、既存の `quality/autonomous/cycle-1/integration-r1/` および各担当の `quality/autonomous/cycle-1/agent-*/`。

## Phase 15.1 品質修復（2026-12-20 当時の記録、PR #22 `2c83d36` として main 統合済み・履歴）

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
- **未完了・保留（当時。その後 PR #22 として main 統合済み）**: 継続署名鍵の Actions Secrets 登録、署名 APK とリリース鍵での同一署名更新、Motorola edge 40 実機 30/60/120 分（[実機チェックリスト](PHASE15_1_REAL_DEVICE_CHECKLIST.md)）、0.6.0-preview の公開・タグ・品質凍結解除は引き続きオーナー判断待ち。当時の main レビュー後マージは PR #22 `2c83d36` で完了し、現在は main `38c044b`（PR #33 統合済み、main CI run `50729300988` success）が現在地。本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` は未マージ。
- 証跡・詳細: [Phase 15.1 品質回復レポート](PHASE15_1_QUALITY_RECOVERY_REPORT.md)、[再現手順](REPRODUCE_PHASE15_1.md)、[失敗事例](FAILURE_CASES_PHASE15_1.json)、[回復マトリクス](QUALITY_RECOVERY_MATRIX.csv)、`quality/phase15_1/`。


## 製品の基準と配布

| 区分 | 固定コミット・状態 |
| --- | --- |
| main 現在地 | Phase 18 canonical memory / schema v6 統合済み [`3a5ba66`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/3a5ba662379c3416055045b61f1ace25aedaa0bc)（PR #29 マージ、Phase 16 PR #24 `11cde2a`・Phase 15.1 PR #22 `2c83d36` を含む） |
| main 現在地 | PR #33 統合済み [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)（merge元 head `470708d`、main CI run `50729300988` success、マージ済み分類 A/B） |
| 履歴: PR #29 main 基点 | [`3a5ba66`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/3a5ba662379c3416055045b61f1ace25aedaa0bc)（Phase 18 canonical memory / schema v6、PR #33 の親） |
| 本docs-only正本化 | `t3/pr33-ci-integration-readiness`（未マージ、レビュー/取り込み判断待ち） |
| 開発版（履歴） | 0.6.0-dev / Phase 15 [a30a2b8](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b) |
| 先行統合（履歴） | Phase 14 [9b9745e](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/9b9745e96f0a9539ba8987e569b0092eb11f888f) |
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
- schema v6 は main（PR #29 `3a5ba66`）で実装・統合済み（`entries` の安定キー、`derived_memories` / `derived_sources` / `deletion_tombstones`、削除世代ガード、検索索引）。PR #33 は schema 変更なしでこの正本記憶を再利用する。将来の安定 work_key/source_ids 移行・追加派生データ削除伝播の詳細は [契約](PHASE15_MEMORY_DELETION_CONTRACT.md) を参照。
- 既定 LEGACY、SHADOW は開発者設定（比較のみ）、DISTILLED 未解禁。研究候補のAPI削減率を現在の請求額に適用しない。
- Stage 8/9 CNN、HGB8、GameUI-Net、Stage12ユーモア候補、階層記憶モデル、Stage4連続メッシュ描画は非同梱/未統合。既存画面変化・OCR・ASR/音響で動く。
- RR-03：DeepSeekContextBridge は実送信未接続。既存 Ai のペルソナprefix、single-flight、予算予約・精算の経路を維持する。
- 月額試算は仮定・既存価格表での参考（Astra独立監査の1日3h/30日：LEGACY 166円、50%キャッシュ102円；Phase15候補144円/88円、あるいはPhase16/18の予算シミュレーション）。実料金、現在の単価・トークン・キャッシュ実測ではなく、実請求額ではない（有料 API 0回）。[API_BUDGET_REPORT.md](API_BUDGET_REPORT.md) を参照。
- 継続署名、実機電力/熱、統合人間評価、ライセンス配布条件、ASR/OCRの多言語実データ検証が公開前の課題。

## 過去版と関連PR

過去の個別PRは当時の差分証拠であり、順に再マージすべき作業リストではない。最新の製品統合に含まれる変更と、まだ別の研究候補を混ぜないこと。古いPR・タグ・研究ブランチを履歴として保持し、[索引](REPOSITORY_INDEX.md)を入口にする。旧mainの詳細なPR依存表は [旧文書](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/4a61653882805e7526fa840fd94554c04d16cf7c/engawa/DEVELOPMENT_STATUS.md) に保存されている。
