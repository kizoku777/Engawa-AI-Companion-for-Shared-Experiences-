# Screen Understanding Acceptance — Phase 19 (Issue #26 / Milestone 1 P0)

**2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。


更新: cycle 2 / 統合候補（PR #33 更新、2026-12-21）/ 対象ブランチ `t3/integrate-approved-engawa-work`（基点 main `3a5ba66`）

> **Cycle 1 統合候補（統合担当 `a9bf6034`、2026-12-21、Draft・main 未マージ）**: 最新 `origin/main` `c361391` から新規ブランチ `integration/engawa-auto-a9bf6034-c1` を作成し、承認済み2ブランチ（`t3/sanitize-phone-detection` 6cf96a0、`t3/stage15-temporal-grounding` 28a1086）を統合。Stage15 の時間窓・範囲隔離・grounded point/claim・offline/deviceOnly consult 抑制を Method C/v6 正本へ限定再移植し、注入済み pageTitle/windowTitle と注入 AX/OCR 行を隔離。PrivacySanitizer は非JPローカル電話の代表形状とドット区切り電話を検出。ローカル JDK17/JDK21 全 JVM **154 suites / 864 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` 0 errors / 51 warnings、AndroidTest はコンパイルのみ（計装未実行）。固定プロキシ再測定は同一 fixture で X 0.9429 / YouTube 0.9424 / Web 0.9571（低下なし・プロキシ限定）。duration 範囲隔離は既知メディア長取得元が無く API 限定・製品未接続（durationMs=0）、未ラベルコンパクト非JP 10桁は意図的に未検出。実機・人間評価・実API は未実施で、main マージ・受入完了は主張しない。

> **PR #36 最新 main 同期時点の追記（2026-12-21）**: PR #36 は **OPEN Draft / MERGEABLE / UNSTABLE**（head `63c6e04`、base main 表示 `cf5f455`）、最新 `origin/main` `0c02739`（PR #35 `cf5f455` と PR #37 を含む）を同期ブランチへ `--no-ff` マージ済み。gh 実測の PR 状態は #33/#34/#35/#37 MERGED、#36 OPEN Draft/MERGEABLE/UNSTABLE、#3 OPEN、#30/#25/#23/#32 CLOSED。CI は PR #36 run 50734277569 が failure（`debug-apk`/`upgrade-from-051` success、`android-tests` **106 passed / 1 failed / 21 skipped**、`Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree` の `java.lang.AssertionError: timeout: phase19 on report and canonical memory`、`release-signed-apk` skipped）、main run 50734115746 が failure（`debug-apk`/`release-signed-apk` success、`upgrade-from-051` と `android-tests` は Maven Central HTTP 429 Too Many Requests の依存取得失敗で、コード・テスト起因ではない）。直近の main 成功 run は 50732462153（`c361391`）と 50729300988（`38c044b`）。Android 実機・人間評価の受入は依然未達で、上記のプロキシ数値・ローカル JVM 結果を実機受入の代替にしない。

> **Cycle 2 追記（2026-12-21）**: PR #33 に承認済み3ブランチ（`t3/chatpanel-consent-persistence` a9cca7a、`t3/fix-consent-withdrawal-deletion` ec9e722、`t3/phase18-memory-context` c8b875b）を統合。ローカル JDK21 全 JVM は **153 suites / 849 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` 0 errors / 51 warnings、`compileDebugAndroidTestJavaWithJavac`・`assembleDebug` 成功（コンパイルのみ）。Cycle 2 で追加された AdaptiveProfile の NFKC 正規化削除（disabled/journal/cold-start）と Store.delete/deleteWork・同意撤回回復経路の adaptation purge は JVM 回帰で検証済みだが、Android 計装テスト（`ChatPanelConsentDeviceTest` 4組合せ・`Phase18ConsentWithdrawalDeviceTest`・`Phase19SocialWebDeviceTest`）と `upgrade-from-051` はローカル未実行だったが、以降の CI で確認済み（PR #33 run 50695173604 および PR #36 post-repair runs 50756399997 / 50759799424 / 50783874133 / 50945785951 は success）。以下の Cycle 1 記録は履歴として保持する。



この文書は Issue #26 の 90% 受入契約に対する**現在地を正直に記録**する。プロキシ評価・実機評価・人間評価を混同しない。

## 1. 受入契約（Issue #26 要約）
- 第一段階の完了基準は **YouTube・X・Web の画面内容理解が各 90% 以上**、回答不能の棄権が高く、既存の同意・停止・削除・注入隔離・予算・回帰を維持すること。
- 最終受入はネイティブ Android（Accessibility + ML Kit OCR + 既存音声/ASR）の実画面経路、実データ・人間ラベル、実機での評価を必要とする。合成/プロキシ/研究の数値を製品受入の代替にしない。

## 2. 現在地（サイクル 1 / 担当 2）

| 受入項目 | 状態 | 根拠 / 備考 |
|---|---|---|
| Phase 19 Method C の最新 main 統合 | **実装済み（craft/forward-port）** | PR #30 の `SocialWebScreenEngine` / `Phase19Flags` / `SocialWebExperienceBridge` を main `3a5ba66` へ前方移植。`ScreenAccess` 構造化入力、`UnifiedPerceptionRouter`、`UnifiedExperienceController`、`MuseOverlay`、`AutonomyHost` v3 正本経路へ接続 |
| 既定 LEGACY / release fail-closed | **JVM テストで確認** | `Phase19Flags.resolveMode` / `mode(store)`。release コンパイル成功。既存 Phase 16/18 の既定 OFF/LEGACY 不変（統合候補の全 JVM 回帰 152 suites / 830 tests / 0 failures / 0 errors / 0 skipped） |
| schema v6 正本記憶・同意 | **実装済み（JVM 評価 + コンパイル済み計装テスト、計装未実行）** | `Store.addDetailedAt` 再利用、`source=screen19`、`event_key=shared:<kind>:obs_*`、最大 900 字要約（カテゴリ/言語/欠損/出典/範囲付き）。保存は EXPLICIT_OPT_IN + `observe` + `narrativeMemory` + 許可アプリ + 非重複時のみ。`SharedExperienceMemory.java` / schema は不変、`Store.java` は統合候補で narrative 同意撤回時の画面観測・派生・索引・ミラー・日記/adaptation 出典単位削除を追加 |
| 固定プロキシ評価 3 分野 90% | **プロキシ達成（実機・人間評価ではない）** | X 132/140 = 0.9429、YouTube 131/139 = 0.9424、Web 134/140 = 0.9571。改善前 PR #30 は 0.8357 / 0.8993 / 0.9286 |
| 回答不能 棄権 ≥ 90% | **プロキシ達成** | 3 分野とも 32/32 = 1.0000、誤回答 0 |
| 再訪重複抑制 ≥ 80% | **プロキシ達成** | 84/84 = 1.0000（Phase 16 LEGACY 0/84） |
| key_point 改善 | **プロキシ改善** | X 0.6071→0.8750、YouTube 0.7455→0.8545、Web 0.8214→0.8929。AX 多数時の OCR 切り捨て解消、OCR 重複除去の長さ条件、役割/長さ/ハッシュタグ/重複を考慮した決定的重要行選択 |
| Android 実機 / 専用 AVD 計装実行 | **未実施（ローカルはコンパイルのみ。PR #36 修復後 CI run 50756399997 / 50759799424 / 50783874133 の android-tests は成功）** | サイクル指示によりローカルではエミュレーターを使わず、`compileDebugAndroidTestJavaWithJavac` のみ成功（統合後再検証も成功）。旧 CI run 50734277569（head `63c6e04`、修正前）は 106 passed / 1 failed / 21 skipped、post-push run 50753853721（head `16dc342`、修正前）は 108 passed / 1 failed / 21 skipped で `Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree` が `timeout: phase19 on report and canonical memory` で失敗。Cycle 3 で承認済み `t3/fix-android-tests-timeout-1` 525562c を `16dc342` に `--no-ff` merge commit `3d19e4f` で統合し（525562c/0996d41 の祖先性 exit 0、既存断言維持、Stage15 uncertain 記憶抑止は不変）、修復後 push run `50756399997`（head `5f73dba`）、docs run `50759799424`（head `cd367f2`）、docs head `e05cf68` run `50783874133` はいずれも **success**：`debug-apk`/`upgrade-from-051`/`android-tests` pass、`android-tests` は 130 tests = **109 passed / 0 failed / 21 skipped**（screen fixture/periodic captions pass）、`release-signed-apk`/eval skipped。修正分岐 run 50751146502（head `525562c`）は 110 passed / 0 failed / 18 skipped（128 tests）。実機/専用 AVD 受入・人間評価は未達 |
| 実機 Motorola edge 40 / 人間ラベル / 人間評価 / 実 DeepSeek API | **未実施（0 件）** | プロキシ評価・JVM テストのみ。実 API 請求 0 回、GPU なし |
| Store 同意撤回の直接削除 | **実装済み（計装未実行）** | 統合候補の `Store.applyConsentScope` が `source=screen19` かつ `shared:<kind>:obs_*` の画面観測 entry・派生 closure・検索索引・episodic ミラー・削除対象 entry 由来の日記項目/本文・adaptation を出典単位で削除（手動日記・対象外記憶・履歴会話は保持）。`Phase18ConsentWithdrawalDeviceTest` / `Phase19SocialWebDeviceTest` はコンパイル済みで実機/CI実行待ち。commit 後の adaptation 除去前クラッシュ窓は任意の堅牢化課題 |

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

残作業: (1) 専用 AVD / 実機 / CI での Android 計装テスト実行（`Phase19SocialWebDeviceTest`・`ObservationRetentionDeviceTest`・`Phase18ConsentWithdrawalDeviceTest`・`ChatPanelConsentDeviceTest`）、(2) 同意撤回の削除伝播と日記/adaptation 出典単位削除の実機計装確定（コード統合済み）、(3) 実機 Motorola edge 40 + 実データ + 人間ラベル/評価 + 実 API 請求突合、(4) 実 Accessibility/ML Kit OCR の取得率計測。
