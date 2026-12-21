# Screen Understanding Acceptance — Phase 19 (Issue #26 / Milestone 1 P0)

更新: cycle 4 / PR #33 として main 統合済み（merge commit `38c044baf6055791f667dd92d2d71b284ea43e3b`、マージ元 head `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`、2026-12-21T04:36:37Z。main 最新 CI run `50729300988`、2026-12-21）/ 親 main 基点 `3a5ba66`

> **最新状態（2026-12-21、round 2 レビュー反映）**: PR #33 は main へ **MERGED**（merge commit `38c044b`、merge元 head `470708d`）。main 最新 CI は **Engawa APK run 50729300988**（head `38c044b`、conclusion success、updated 2026-12-21T04:43:56Z）で `debug-apk` / `upgrade-from-051` / `android-tests` success（Android 15 emulator-5556、**106 passed / 0 failed / 21 skipped**、screen fixture passed、periodic captions passed）。`release-signed-apk` はジョブ success だが継続署名鍵 Secrets 未登録のため署名 APK 未生成（PR checks rollup では skipped 表示）。マージ前履歴: PR #33 head `470708d` の run `50695173604` は `debug-apk` / `upgrade-from-051` / `android-tests` success、`release-signed-apk` skipped、別 workflow `eval` run `50695169754` skipped。Cycle 4 の承認済み3ブランチ（`t3/fix-crash-recovery-generation-fixture` 8781455、`t3/update-pr33-ci-evidence` dd6c20f、`t3/socialweb-consent-context` 3f090f1）を含む。C2-F03 は `同意` BOILER 誤判定を 40 文字以下の全体一致ラベル `CONSENT_UI_LABEL` に限定し、同意含有本文・見出しを content として保持（`Phase19SocialWebTest` 15 tests、`Phase19SocialWebDeviceTest` fixture 更新）。ローカル JDK17 全 JVM は **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` 0 errors / 51 warnings、`compileDebugAndroidTestJavaWithJavac`・`assembleDebug` 成功（ローカル計装はコンパイルのみ・未実行）。**CI はエミュレーター検証であり、実機 Motorola edge 40・実画面 Accessibility/ML Kit OCR・実データ・人間ラベル/人間評価・実 DeepSeek API・Issue #26 正式受入は未実施（0件）**。本文書ではプロキシ参考値を実データ 90% 達成や受入完了と扱わない。本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` は未マージ。
>
> **履歴**: Cycle 1 で Method C を main `3a5ba66` へ前方移植し同意ゲート/撤回削除を追加、Cycle 2 で AdaptiveProfile NFKC 削除・同意撤回 adaptation purge・Phase18 memory context 回収、Cycle 3 で fixture/検索契約/TOMBSTONE 修正/逆包含精度修正を統合した。各詳細は `quality/autonomous/cycle-{1,2,3,4}/integration-c*/verification.md` を参照。

この文書は Issue #26 の 90% 受入契約に対する**現在地を正直に記録**する。プロキシ評価・実機評価・人間評価・実 API を混同しない。

## 1. 受入契約（Issue #26 要約）
- 第一段階の完了基準は **YouTube・X・Web の画面内容理解が各 90% 以上**、回答不能の棄権が高く、既存の同意・停止・削除・注入隔離・予算・回帰を維持すること。
- 最終受入はネイティブ Android（Accessibility + ML Kit OCR + 既存音声/ASR）の実画面経路、実データ・人間ラベル、実機での評価を必要とする。合成/プロキシ/研究の数値を製品受入の代替にしない。

## 2. 現在地（Cycle 4 / PR #33 main 統合済み `38c044b`）

| 受入項目 | 状態 | 根拠 / 備考 |
|---|---|---|
| Phase 19 Method C の main 統合 | **main 統合済み（PR #33 `38c044b`、分類 B: debug限定opt-in/LEGACY既定）** | PR #30 の `SocialWebScreenEngine` / `Phase19Flags` / `SocialWebExperienceBridge` を main `3a5ba66` へ前方移植し PR #33 として main 統合（`t3/phase19-screen-understanding` `f769b0f` + `t3/fix-phase19-ci-regressions` `a19c841`）。`ScreenAccess` 構造化入力、`UnifiedPerceptionRouter`、`UnifiedExperienceController`、`MuseOverlay`、`AutonomyHost` v3 正本経路へ接続。release は `LEGACY` fail-closed |
| 既定 LEGACY / release fail-closed | **JVM テストで確認** | `Phase19Flags.resolveMode` / `mode(store)`。既定 `LEGACY`、`SHADOW` は数値/短コード診断のみ、`EXPLICIT_OPT_IN` は debug + 明示同意時のみ。ローカル全 JVM 153 suites / 852 tests / 0 failures / 0 errors / 0 skipped |
| schema v6 正本記憶・同意 | **実装済み（JVM + CI エミュレーター計装で確認、実機未実施）** | main `3a5ba66` の schema v6 正本記憶を再利用。`Store.addDetailedAt` 再利用、`source=screen19`、`event_key=shared:<kind>:obs_*`、最大 900 字程度の要約（カテゴリ/言語/欠損/出典/範囲付き）。保存は EXPLICIT_OPT_IN + `observe` + `narrativeMemory` + 許可アプリ + 非重複時のみ。`SharedExperienceMemory.java` / schema は不変。schema 変更なし |
| 固定プロキシ評価 3 分野 90% | **プロキシ達成（参考値・実機/人間評価ではない）** | X 132/140 = **0.9429**、YouTube 131/139 = **0.9424**、Web 134/140 = **0.9571**。改善前 PR #30 は 0.8357 / 0.8993 / 0.9286。固定オフライン JVM DOM-proxy fixture のみ |
| 回答不能 棄権 ≥ 90% | **プロキシ達成（参考値）** | 3 分野とも 32/32 = 1.0000、誤回答 0 |
| 再訪重複抑制 ≥ 80% | **プロキシ達成（参考値）** | 84/84 = 1.0000（Phase 16 LEGACY 0/84） |
| key_point 改善 | **プロキシ改善** | X 0.6071→0.8750、YouTube 0.7455→0.8545、Web 0.8214→0.8929。AX 多数時の OCR 切り捨て解消、OCR 重複除去の長さ条件、役割/長さ/ハッシュタグ/重複を考慮した決定的重要行選択 |
| C2-F03 同意 UI 判定 | **PR #33 で修正・CI 確認（実画面バナー網羅は未検証）** | `同意` BOILER 誤判定を廃止し、40 文字以下の全体一致ラベル `CONSENT_UI_LABEL` のみ chrome(NAV) 判定。同意含有本文・見出しは content として保持（`Phase19SocialWebTest` 15 tests、`Phase19SocialWebDeviceTest` fixture 更新） |
| Android 実機 / ローカル AVD 計装 | **未実施** | ローカルは `compileDebugAndroidTestJavaWithJavac` のみ成功（エミュレーター未使用・実機なし）。main CI run `50729300988`（およびマージ前 run `50695173604`）の `android-tests` は Android 15 エミュレーターで success（106 passed / 0 failed / 21 skipped）だが、**実機評価ではない** |
| 実機 Motorola edge 40 / 実画面 / 人間ラベル / 人間評価 / 実 DeepSeek API | **未実施（0件）** | プロキシ評価・JVM テスト・CI エミュレーターのみ。実 API 請求 0 回、GPU なし。Issue #26 正式受入は未達/未判定 |
| Store 同意撤回の直接削除 | **実装済み（CI エミュレーター計装で確認、実機未実施）** | `Store.applyConsentScope` が `source=screen19` かつ `shared:<kind>:obs_*` の画面観測 entry・派生 closure・検索索引・episodic ミラー・削除対象 entry 由来の日記項目/本文・adaptation を出典単位で削除（手動日記・対象外記憶・履歴会話は保持）。`Phase18ConsentWithdrawalDeviceTest` / `Phase19SocialWebDeviceTest` は main CI run `50729300988`（マージ前 run `50695173604`）の android-tests で成功。commit 後の adaptation 除去前クラッシュ窓は任意の堅牢化課題 |

## 3. プロキシ評価の内訳（`SCORECARD.csv` / `quality/autonomous/cycle-1/agent-2/phase19/scorecard.json` / `quality/autonomous/cycle-4/agent-3/proxy-scorecard-after.json`）

| 分野 | 回答可能 正解/全体 | 正答率 | 回答不能 棄権 | key_point 改善前 → 後 | LEGACY 正答率 |
|---|---:|---:|---:|---:|---:|
| X / SNS | 132 / 140 | 0.9429 | 32/32 = 1.0000 | 0.6071 → 0.8750 | 0.4429 |
| YouTube | 131 / 139 | 0.9424 | 32/32 = 1.0000 | 0.7455 → 0.8545 | 0.4820 |
| Web | 134 / 140 | 0.9571 | 32/32 = 1.0000 | 0.8214 → 0.8929 | 0.4357 |

- 評価種別: **JVM 製品エンジンを研究用 DOM-proxy fixture に適用したプロキシ評価**。ネイティブ Android の Accessibility/ML Kit 実測ではなく、人間 GT でもなく、実 API でもない。Cycle 4 でも同値（合成 proxy のみ）。
- 言語別・type 別の全数値と失敗例 22 件は `scorecard.json` に保持。残存失敗は weak-reference ノイズ（X タイムスタンプ、Mastodon の会話未追加行、YouTube 視聴回数/生 handle 参照、破損 OCR 参照）が中心で、捏造で補完せず失敗例として残した。
- **round 1 修正:** タイトル経路の PII/注入隔離（pageTitle/windowTitle の sanitize/redact/handle 匿名化・注入フラグ反映・発話前 redact）と、observe 同意 OFF の fail-closed（エンジン/ルーター/ブリッジ/コントローラで画面理解・発話・API・記憶を発生させない）を実装し JVM テストで確認済み。プロキシスコアは修正前後で不変（X 0.9429 / YouTube 0.9424 / Web 0.9571）。
- **Cycle 4 C2-F03 修正:** `同意` を含む短い UI ラベルのみ chrome 判定とし、同意語を含む本文・見出しは content として importantPoints/memorySummary/promptHint に保持。実画面バナー表現の網羅は未検証。

## 4. 90% を主張しないための明記
本統合済み成果（PR #33 `38c044b`）は **Issue #26 の 90% 目標に対する実装・プロキシ評価基盤を前進させたが、実画面・実データ・人間ラベル・人間評価・実 API・実機検証は未実施であり、受入完了や公開可とは主張しない**。`all_domains_90pct_each=true` はプロキシ評価に対する値であり、`scorecard.json` の `target_90pct_note` と `evaluation_kind` にプロキシ限定であることを明記している。数値（X 132/140=0.9429、YouTube 131/139=0.9424、Web 134/140=0.9571、棄権 32/32 各、再訪 84/84）は実データ 90% 達成・実機評価・人間評価・Issue #26 正式受入の代替ではない。

残作業: (1) オーナー/統合担当による本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` のレビュー・取り込み判断（PR #33 は main `38c044b` にマージ済みのため別PR/直接統合を選択し、取り込み後headでCI再確認）、(2) 実機 Motorola edge 40 での `connectedDebugAndroidTest`・実画面 Accessibility/ML Kit OCR・同意撤回削除・再起動/移行の評価、(3) 実データ + 人間ラベル/人間評価による X / YouTube / Web 各 90% の再測定、(4) 実 DeepSeek API 請求突合（有料 API 0 回のため未実施）、(5) 継続署名鍵・署名 APK・公開判断（公開凍結継続、NO-GO）。詳細は [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md) と [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md)。
