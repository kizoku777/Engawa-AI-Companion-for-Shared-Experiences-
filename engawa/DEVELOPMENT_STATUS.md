# Engawa 開発状況（2026-12-21 JST）

- **2026-12-21 最新:** main は `0c02739`（PR #34/#35/#37 統合済み）。Draft PR #36（`integration/engawa-auto-a9bf6034-c1`、docs head `e05cf68`、修復 merge `3d19e4f`・空白除去 `5f73dba`・docs `cd367f2` を含む）の CI run `50783874133` は `debug-apk` / `android-tests` / `upgrade-from-051` すべて success（android-tests 130 tests = 109 passed / 0 failed / 21 skipped、`eval` / `release-signed-apk` skipped）。コード修復検証 run `50756399997`（head `5f73dba`）と `cd367f2` run `50759799424` も success。`e05cf68` の3新規docs末尾空白除去と最終記録のフォローアップコミットを後続。main 統合はオーナー承認待ち。詳細は [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md)・[FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md)・[UNINTEGRATED_AND_RISK_REGISTER.md](UNINTEGRATED_AND_RISK_REGISTER.md)。
- **2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

## 統合済み
- #22/#24：品質・プライバシー・認知基盤。
- #29：SQLite v6 の単一正本、人格・反省・ユーモア、身体・素材パック・UX、実行経路と予算の P0 修復。
- #33：Phase 19 の X/YouTube/Web 内容理解、同意付き保存・日記出典削除・tombstone 回復・コンテキスト上限の修復。
- #34/#35/#37：文書整理・Kiro 仕様廃止と `research/` 整理・README 更新（製品コード変更なし）。

## 検証
- [PR #33 CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604)：debug-apk / android-tests / upgrade-from-051 成功、Android 106 passed / 0 failed / 21 既存条件付き skip（統合時点の履歴）。
- [main 成功 CI run 50732462153](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50732462153)（head `c361391`、PR #34 merge）success、[run 50729300988](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50729300988)（head `38c044b`、PR #33 merge）success。
- [main CI run 50734115746](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50734115746)（head `cf5f455`、PR #35 merge）：conclusion **failure**。`debug-apk` / `release-signed-apk` success、`upgrade-from-051` と `android-tests` は Maven Central の HTTP 429 Too Many Requests（依存取得）で失敗。外部の一時的失敗でありコード・テスト起因ではない。
- [PR #36 CI run 50734277569](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50734277569)（head `63c6e04`、Engawa APK）：conclusion **failure**。`debug-apk` success、`upgrade-from-051` success、`android-tests` failure（**106 passed / 1 failed / 21 skipped**、`Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree` の `java.lang.AssertionError: timeout: phase19 on report and canonical memory`）、`release-signed-apk` skipped。Engawa expression eval run 50734231402 は skipped。 直後の post-push run 50753853721（head `16dc342`）も `android-tests` failure（108 passed / 1 failed / 21 skipped、同 timeout）で、Cycle 2 統合不備の修復対象だった。
- Cycle 2 統合候補ローカル検証（PR #36 ブランチ、2026-12-21）: Cycle 2 時点の JDK17 全 JVM 154 suites / 868 tests / 0 failures / 0 errors / 0 skipped + `compileDebugAndroidTestJavaWithJavac` 成功、JDK21 対象 5 suites / 71 tests / 0 failures + 同コンパイル成功、`lintDebug` 0 errors / 51 warnings。統合不備修復後の再検証（`5f73dba`、`quality/autonomous/cycle-3/agent-3-integration-pr36/`）も JDK17 154 suites / 868 tests / 0 failures / 0 errors / 0 skipped + AndroidTest コンパイル成功、JDK21 対象 5 suites / 71 tests / 0 failures + コンパイル成功、screen-fixture `assembleDebug` 成功、`git diff --check` clean。ローカル Android 計装はコンパイルのみ。
- 固定代理評価：X 94.29%、YouTube 94.24%、Web 95.71%。根拠・棄権・要点の詳細は [受入報告](SCREEN_UNDERSTANDING_ACCEPTANCE.md)。
- 予算ガードは500円/月、保守為替165円/USD。実請求・実機・人間評価は未実施。
- 未マージ統合候補: PR #36（Draft、ブランチ `integration/engawa-auto-a9bf6034-c1`）。Cycle 1 の承認済み `t3/sanitize-phone-detection`・`t3/stage15-temporal-grounding` と Cycle 2 の `t3/sync-pr36-latest-main` fc81097・`t3/workkey-scoped-memory-recall` 5032306 を保持しつつ、Cycle 3 独立監査で判明した統合不備（`16dc342` は承認済み `t3/fix-android-tests-timeout-1` 0996d41/525562c の子孫ではなく、文書が誤って統合済み・diff-check clean・CI pending と記載）を修復した。既存 head `16dc342` を書き換えず `--no-ff` merge commit `3d19e4f` で 525562c を統合し、`5f73dba` で cycle-2 の3ログと `agent-3-android-tests/fixture-assemble.log` の末尾空白を除去。`git merge-base --is-ancestor 525562c HEAD` exit 0、`git diff --check origin/main..HEAD` exit 0、JSON 妥当・CSV 64行×8列。ローカル検証は上記のとおりで JDK17 154 suites / 868 tests / 0 failures、JDK21 対象 5 suites / 71 tests / 0 failures、AndroidTest はコンパイルのみ。旧 CI run 50734277569（head `63c6e04`、106/1/21）と run 50753853721（head `16dc342`、108 passed / 1 failed / 21 skipped、修正前の履歴）に対し、修復後 push CI run `50756399997`（head `5f73dba`）は **success**：`debug-apk` pass、`upgrade-from-051` pass、`android-tests` pass（130 tests = 109 passed / 0 failed / 21 skipped、screen fixture・periodic captions pass）、`release-signed-apk` と eval は skipped（pull_request）。実機・人間評価・実 API・main マージは未実施でオーナー承認待ち。詳細は [PROGRESS.md](PROGRESS.md)。

## 第一段階の残作業
1. Motorola edge 40 で各分野100以上の実場面、回答不能30以上を固定、評価者採点で毎分野90%以上を確認（[#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)）。
2. 30/60/120分の実機稼働、画面/再生音/描画/電池/発熱/停止/削除/再起動。
3. 承認された少額実APIと請求突合、継続署名・移行・権利・公開判断。

## 継続研究・計画
ゲームの未知タイトル認識、自然な動画/環境音理解、主観的ユーモア品質は未確立。Glimmer/Nemotron 教師研究は別ブランチで管理し、成果が検証されるまで搭載しない。生活・学習管理のカスタム指示は [#5](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/5) の次期UX要件（第一段階完了条件には含めない）。

[現在の索引](REPOSITORY_INDEX.md) · [ロードマップ](ENGAWA_ROADMAP.md) · [自律開発台帳](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) · [詳細な履歴](PROGRESS.md) · [整理前の状態記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/engawa/DEVELOPMENT_STATUS.md)
