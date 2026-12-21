# Engawa 開発状況（2026-12-21 JST）

**2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

## 統合済み
- #22/#24：品質・プライバシー・認知基盤。
- #29：SQLite v6 の単一正本、人格・反省・ユーモア、身体・素材パック・UX、実行経路と予算の P0 修復。
- #33：Phase 19 の X/YouTube/Web 内容理解、同意付き保存・日記出典削除・tombstone 回復・コンテキスト上限の修復。
- #34/#35/#37：文書整理・Kiro 仕様廃止と `research/` 整理・README 更新（製品コード変更なし）。

## 検証
- [PR #33 CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604)：debug-apk / android-tests / upgrade-from-051 成功、Android 106 passed / 0 failed / 21 既存条件付き skip（統合時点の履歴）。
- [main 成功 CI run 50732462153](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50732462153)（head `c361391`、PR #34 merge）success、[run 50729300988](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50729300988)（head `38c044b`、PR #33 merge）success。
- [main CI run 50734115746](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50734115746)（head `cf5f455`、PR #35 merge）：conclusion **failure**。`debug-apk` / `release-signed-apk` success、`upgrade-from-051` と `android-tests` は Maven Central の HTTP 429 Too Many Requests（依存取得）で失敗。外部の一時的失敗でありコード・テスト起因ではない。
- [PR #36 CI run 50734277569](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50734277569)（head `63c6e04`、Engawa APK）：conclusion **failure**。`debug-apk` success、`upgrade-from-051` success、`android-tests` failure（**106 passed / 1 failed / 21 skipped**、`Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree` の `java.lang.AssertionError: timeout: phase19 on report and canonical memory`）、`release-signed-apk` skipped。Engawa expression eval run 50734231402 は skipped。
- Cycle 2 統合候補ローカル検証（PR #36 ブランチ、2026-12-21）: JDK17 全 JVM 154 suites / 868 tests / 0 failures / 0 errors / 0 skipped + `compileDebugAndroidTestJavaWithJavac` 成功、JDK21 対象 5 suites / 71 tests / 0 failures + 同コンパイル成功、`lintDebug` 0 errors / 51 warnings。push 後 CI は未確認（確認待ち）。
- 固定代理評価：X 94.29%、YouTube 94.24%、Web 95.71%。根拠・棄権・要点の詳細は [受入報告](SCREEN_UNDERSTANDING_ACCEPTANCE.md)。
- 予算ガードは500円/月、保守為替165円/USD。実請求・実機・人間評価は未実施。
- 未マージ統合候補: PR #36（Draft、ブランチ `integration/engawa-auto-a9bf6034-c1`）。Cycle 1 の承認済み `t3/sanitize-phone-detection`・`t3/stage15-temporal-grounding` に加え、Cycle 2 で承認済み `t3/fix-android-tests-timeout-1` 525562c（mockOverlay v3 fixture 非 uncertain 化）、`t3/sync-pr36-latest-main` fc81097（最新 `origin/main` `0c02739` 同期・文書/CSV/空白正本化）、`t3/workkey-scoped-memory-recall` 5032306（chatPromptContext workKey 作品スコープ想起）を同一ブランチへ統合し fast-forward push。ローカル JDK17 全 JVM 154 suites / 868 tests / 0 failures、JDK21 対象 5 suites / 71 tests / 0 failures、lint 0 errors / 51 warnings、AndroidTest はコンパイルのみ。旧 PR #36 CI run 50734277569 の android-tests 1 失敗は修正前 head の履歴で、修正分岐の workflow_dispatch run 50751146502 は全ジョブ success（android-tests 110 passed / 0 failed / 18 skipped）。PR #36 の push 後 CI は未確認・確認待ち。実機・人間評価・実 API・main マージは未実施でオーナー承認待ち。詳細は [PROGRESS.md](PROGRESS.md)。

## 第一段階の残作業
1. Motorola edge 40 で各分野100以上の実場面、回答不能30以上を固定、評価者採点で毎分野90%以上を確認（[#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)）。
2. 30/60/120分の実機稼働、画面/再生音/描画/電池/発熱/停止/削除/再起動。
3. 承認された少額実APIと請求突合、継続署名・移行・権利・公開判断。

## 継続研究・計画
ゲームの未知タイトル認識、自然な動画/環境音理解、主観的ユーモア品質は未確立。Glimmer/Nemotron 教師研究は別ブランチで管理し、成果が検証されるまで搭載しない。生活・学習管理のカスタム指示は [#5](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/5) の次期UX要件（第一段階完了条件には含めない）。

[現在の索引](REPOSITORY_INDEX.md) · [ロードマップ](ENGAWA_ROADMAP.md) · [自律開発台帳](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) · [詳細な履歴](PROGRESS.md) · [整理前の状態記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/engawa/DEVELOPMENT_STATUS.md)
