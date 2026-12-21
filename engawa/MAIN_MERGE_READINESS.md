# Main 統合状態レポート（PR #33 / Cycle 4 正本）

更新: 2026-12-21（cycle 1 round 2 レビュー反映）/ 担当: cycle 1 独立監査・品質検証（Agent 3）/ モデル: `opencode-go/deepseek-v4.1-flash` 固定
関連: [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) · [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md) · [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) · [QUALITY_FREEZE.md](../QUALITY_FREEZE.md) · [SCREEN_UNDERSTANDING_ACCEPTANCE.md](SCREEN_UNDERSTANDING_ACCEPTANCE.md) · [PHASE19_INTEGRATION_REPORT.md](PHASE19_INTEGRATION_REPORT.md)

> **結論（先に要点）:** PR #33 は **2026-12-21T04:36:37Z に main へ MERGED**（merge commit `38c044baf6055791f667dd92d2d71b284ea43e3b`、merge元 head `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`）。main の最新 CI は **Engawa APK run `50729300988`**（head `38c044b`、conclusion **success**、updated 2026-12-21T04:43:56Z）で、`debug-apk` / `upgrade-from-051` / `android-tests` が success（`android-tests` は Android 15 `emulator-5556` で **106 passed / 0 failed / 21 skipped**、screen fixture passed、periodic captions passed）。`release-signed-apk` は run 上のジョブ conclusion は success だが、ログに「継続署名鍵 Secrets 未登録のため作成していません」と明記され、**署名 APK は生成されていない**（PR checks rollup では `release-signed-apk` と `eval` は skipped 表示）。Phase 19 Method C・同意ゲート・同意撤回削除・schema v6 正本記憶再利用・C2-F03・Cycle 4 fixture 修正は **main 上の成果**（既存の既定経路は分類 **A**、debug 限定 opt-in / 既定 OFF / `LEGACY` の実験機能は分類 **B**）として扱う。一方、実機 Motorola edge 40、実画面 Accessibility/ML Kit OCR、実データ・人間ラベル/人間評価、実 DeepSeek API 請求突合、Issue #26 正式受入、継続署名鍵・公開リリースは **未実施**で、公開判定は **NO-GO 継続**。本書を含む docs-only 正本化は未マージの別ブランチ `t3/pr33-ci-integration-readiness` 上にあり、レビュー・取り込み判断はオーナー/統合担当待ち（PR #33 は既にマージ済みのため「PR #33 へ取り込む」前提は成立しない）。

## 1. PR #33 の統合結果（2026-12-21 確認）

| 項目 | 確認値 |
| --- | --- |
| PR | #33（OPEN 時タイトル: `[Draft] Cycle 3 integration candidate: Phase18 search contract + consent recovery tombstone SQL fix + profile forget precision (PR #33)`。タイトルは旧表記だが統合時点で Draft は解除されマージ済み） |
| URL | https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33 |
| ブランチ / base | `t3/integrate-approved-engawa-work` → `main` |
| 状態 | **MERGED**（`state=MERGED`、`isDraft=false`、`mergedAt=2026-12-21T04:36:37Z`） |
| merge commit | `38c044baf6055791f667dd92d2d71b284ea43e3b`（短縮 `38c044b`、`Merge PR #33: Phase 19 and autonomous integration quality repairs`。親: `3a5ba66` と `470708d`） |
| マージ元 head | `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`（短縮 `470708d`、`docs: record Cycle 4 integration and green CI run 50694195391`） |
| 現在の main | `origin/main` = `38c044baf6055791f667dd92d2d71b284ea43e3b`（`38c044b` のツリーは `470708d` と同一） |
| 統合前の基点 main | `3a5ba662379c3416055045b61f1ace25aedaa0bc`（PR #29 Phase 18 canonical memory 統合済み） |
| main 最新 CI | Engawa APK run `50729300988`（head `38c044b`、completed、conclusion **success**、updated 2026-12-21T04:43:56Z） |
| docs-only 正本化 | 本書を含む文書更新は別ブランチ `t3/pr33-ci-integration-readiness` 上。**未マージ**で、このブランチ自体の CI は本コミットを含むpush後に別途確認が必要。本ブランチをどこへ（別PR/直接レビュー）取り込むかはオーナー/統合担当判断 |

## 2. main 最新 CI（run `50729300988`、head 38c044b）

### 2.1 Engawa APK run `50729300988`

- workflow: `Engawa APK` / run ID `50729300988` / head `38c044baf6055791f667dd92d2d71b284ea43e3b`
- status `completed` / conclusion **success** / updated `2026-12-21T04:43:56Z`

| ジョブ | 結果 | Job ID | 備考 |
| --- | --- | --- | --- |
| `debug-apk` | **success** | `156539250012` | JVM unit tests / lint / assembleDebug |
| `upgrade-from-051` | **success** | `156539249979` | 公開 0.5.1-preview からの更新・再インストール経路を CI エミュレーターで確認 |
| `android-tests` | **success** | `156539249745` | Android 15 `emulator-5556`。**106 passed / 0 failed / 21 skipped**（既存 opt-in skip 21 不変）、`screen fixture: passed`、`periodic captions: passed` |
| `release-signed-apk` | success（実質未署名・PR checks では skipped 表示） | `156540463641` | ログに「継続署名鍵 Secrets（`ENGAWA_KEYSTORE_B64` / `ENGAWA_KEYSTORE_PASSWORD`）が未登録のため作成していません」と明記。**署名 APK は未生成** |

- 別 workflow `Engawa expression eval`: commit `38c044b` に対する run は `gh run list --commit 38c044b` では Engawa APK `50729300988` のみが返り、PR #33 checks rollup では `eval` は SKIPPED 表示。実行・成功扱いにはしない。

### 2.2 参考: マージ前の PR #33 head `470708d` の CI（履歴）

- Engawa APK run `50695173604`（head `470708d`、conclusion **success**、updated 2026-12-20T23:39:25Z）: `debug-apk` success、`upgrade-from-051` success、`android-tests` success（106 passed / 0 failed / 21 skipped）、`release-signed-apk` skipped。
- 別 workflow `Engawa expression eval` run `50695169754`（同 head）: skipped。
- 前回 run `50694195391`（head `17bc98f`）も success。旧 failure run `50690149282`（head `b91fd28`）の line604（fixture の未作成 generation 行への `UPDATE`）は承認済み修正 `t3/fix-crash-recovery-generation-fixture`（`8781455`）統合後に解消済み。

## 3. main に含まれる統合内容（Cycle 1〜4 の承認済み成果）

- **Phase 19 Method C 画面理解の前方移植**（`t3/phase19-screen-understanding` `f769b0f` + `t3/fix-phase19-ci-regressions` `a19c841`）: `SocialWebScreenEngine` / `SocialWebExperienceBridge` / `Phase19Flags` を main の Phase 18 schema v6 正本記憶・`AutonomyHost` 単一 v3 経路へ統合。既定 `LEGACY`、`SHADOW` は数値/短コード診断のみ、`EXPLICIT_OPT_IN` は debug + 明示同意（`observe` + `narrativeMemory` + 許可アプリ + 非重複）時のみ。release は `LEGACY` へ fail-closed。`source=screen19` / `event_key=shared:<kind>:obs_*` を既存 schema v6 `entries` に保存し、新規テーブル・列・schema 変更なし。**分類 B（main 上の debug 限定 opt-in・既定 OFF / LEGACY。既存既定経路は A）**。
- **schema v6 正本記憶・同意ゲート**（Cycle 1: `t3/memory-consent-gate` `9ed13d5`、`t3/prevent-chat-memory-leaks` `1050286`、`t3/narrative-diary-consent-cleanup` `67eddca`）: ランタイム episodic 記憶書き込みを同意フラグでゲート。ChatPanel ローカル保存 OFF 時の `AdaptiveProfile` 観測・自動保存を停止。narrativeMemory 同意撤回時に `source=screen19` / `shared:*` 画面観測・派生・索引・ミラー・日記/adaptation を出典単位で削除。schema v6 正本記憶（`entries` / `derived_memories` / `derived_sources` / `deletion_tombstones`）は PR #29 以来 main 上の既定基盤（**A**）、同意ゲート/削除は安全性契約として main 上で有効（実験フラグにより起動される Phase 16/18/19 機能は **B**）。
- **同意撤回・プロフィール保持精度**（Cycle 2/3: `t3/chatpanel-consent-persistence` `a9cca7a`、`t3/fix-consent-withdrawal-deletion` `ec9e722`、`t3/phase18-memory-context` `c8b875b` により回収済み `origin/t3-frontend` `5f173a4`、`t3/phase18-deletion-search-contract` `f3b5087`、`t3/fix-consent-tombstone-recovery` `bc3dbff`、`t3/preserve-profile-on-forget` `57c457e`）: NFKC 正規化照合、disabled/journal/cold-start の adaptation purge、`TOMBSTONE_TABLE` / `TOMBSTONE_TABLE_NAME` 分離、逆包含過剰削除の限定、ダミー fixture の語彙衝突解消。**main 統合済み（A/B）**。
- **Cycle 4**（`t3/fix-crash-recovery-generation-fixture` `8781455`、`t3/update-pr33-ci-evidence` `dd6c20f`、`t3/socialweb-consent-context` `3f090f1`）: 計装 fixture の generation 行を `INSERT OR REPLACE` で永続化。C2-F03 の `同意` BOILER 誤判定を 40 文字以下の全体一致ラベル `CONSENT_UI_LABEL` に限定し、同意含有本文・見出しを content に保持（`Phase19SocialWebTest` 15 tests、`Phase19SocialWebDeviceTest` fixture 更新）。**main 統合済み（Phase 19 は B、fixture/CI 証跡は main 上）**。
- **既定値・安全性**: 既定 `LEGACY`、Phase 16/18/19 の実験機能は debug 限定 opt-in・既定 OFF、`DISTILLED` 封印。新規通常設定 0、新規依存 0、新規モデル同梱 0、有料 API 0 回、GPU 使用なし。

## 4. 検証の区別（何が確認済みで、何が未実施か）

| 区分 | 結果 | 出典・限界 |
| --- | --- | --- |
| ローカル JVM（Cycle 4, JDK17 OpenJDK 17.0.20.1 Microsoft, `--offline --no-daemon --rerun-tasks`） | **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped** | `quality/autonomous/cycle-4/integration-c4/verification.md`、同 `gradle-full-jvm-android-build.log`。Cycle 3 153/851 から +1 |
| ローカル build / lint | `assembleDebug` success（113,749,293 bytes、SHA-256 `0A29B48C40C005DB3AE769F600BF525B0631D6B418BCA4AC24D79A0720B1EF47`）、`compileDebugAndroidTestJavaWithJavac` success（**コンパイルのみ**）、`lintDebug` 0 errors / 51 warnings | 同上。ローカル `connectedDebugAndroidTest` は未実行（エミュレーター禁止・実機なし） |
| main CI エミュレーター（run `50729300988`） | `debug-apk` success、`upgrade-from-051` success、`android-tests` success（106 passed / 0 failed / 21 skipped）、`release-signed-apk` はジョブ success だが署名 APK 未生成（鍵未登録） | GitHub Actions の Android 15 エミュレーター検証。**実機評価ではない** |
| 実機 Motorola edge 40 | **未実施** | [REAL_DEVICE_CHECKLIST.md](REAL_DEVICE_CHECKLIST.md) 全項目未チェック |
| 実画面 / 人間ラベル / 人間評価 | **未実施（0件）** | プロキシ評価は `engawa/quality/autonomous/cycle-1/agent-2/phase19/scorecard.json` 等の固定 JVM DOM-proxy fixture のみ |
| 実 DeepSeek API / 請求突合 | **未実施（有料 API 0 回）** | [API_BUDGET_REPORT.md](API_BUDGET_REPORT.md) の token/費用は推定・シミュレーションで実請求ではない |
| Issue #26 正式受入 | **未達・未判定** | [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md) / [SCREEN_UNDERSTANDING_ACCEPTANCE.md](SCREEN_UNDERSTANDING_ACCEPTANCE.md) |
| 署名鍵・署名 APK・公開 | **未実施** | 継続署名鍵 Secrets 未登録のため署名 APK 未生成。公開リリース・タグ未実施、公開凍結継続 |

プロキシ参考値（固定オフライン JVM DOM-proxy fixture、**実画面・人間ラベル・実 API・Issue #26 受入ではない**）: X `132/140 = 0.9429`、YouTube `131/139 = 0.9424`、Web `134/140 = 0.9571`、回答不能棄権 `32/32` 各分野、再訪重複抑制 `84/84`。Cycle 4 でも同値で、合成 proxy のみ。

## 5. 統合分類 A–G（MASTER_INTEGRATION_MATRIX.csv R59 以降と対応）

| 分類 | 意味 |
| --- | --- |
| A | main 上で実行可（既定の製品経路・既存機能） |
| B | main 上で既定 OFF（debug 限定 opt-in / LEGACY 既定、フラグ OFF で従来経路） |
| C | PR #33 上（統合候補時代の分類。**PR #33 は 2026-12-21 に main 統合済みのため現在の該当なし／履歴**。統合済み項目は A/B へ再分類） |
| D | 他ブランチ（未統合の別ブランチ。参照・監査入力または回収済み元、クローズ済み旧PRを含む） |
| E | 研究（研究ブランチ・評価資産のみ。製品未統合） |
| F | 不採用（採用しない方針の候補・旧基点の直接マージ等） |
| G | 未接続（コードは存在するが実行経路へ未接続） |

主な分類（詳細は [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) R59〜R72）:
- **A**: main `38c044b` の既存製品既定経路（LEGACY、Phase 15 削除回復、schema v6 正本記憶の既定契約、53 動作、同意ゲート/削除の安全性契約）。
- **B**: main 上の Phase 16/18/19 実験機能（既定 OFF / debug 限定 opt-in。PR #33 で統合された Phase 19 Method C、Phase 18 memory context 回収分、C2-F03 同意 UI ラベル限定を含む）。
- **A/B（main 統合済み）**: PR #33 / Cycle 4 統合成果（旧分類 C から再分類）、回収済み `origin/t3-frontend` `5f173a4`（`c8b875b` として main の PR #33 に統合）、Cycle 4 承認済み3ブランチ（fixture/CI証跡/C2-F03）。
- **D**: `origin/engawa/t3-backend` `d9591b3`（Stage 15 cognition 追加・JDK21 cue 修正、tip `1e79e0a`。PR #33/main とは実装差分があり as-is マージしない）、`origin/engawa/t3-qa` `bdf18d1`（Phase 20 計画・Agent 3 QA handoff の文書/QA のみ）、旧 PR 群（#30/#25/#23 は 2026-12-21T04:45 にクローズ済み・未マージ、#3/#32/#34 はオープン）、新しい `docs/phase19-repository-cleanup`（PR #34）。
- **E**: `research/glimmer-nemotron-cognitive-distillation` `8752da6`（研究凍結。A100 3 回 HTTP 503 により GPU 未取得・CU 0.00・学習/評価未実行・モデル重みなし・製品コード変更なし）。
- **F**: GPU teacher distillation 採用・旧基点 PR #30 の直接マージ・GPU 研究の製品モデル同梱など（不採用）。
- **G**: RR-03 `DeepSeekContextBridge` prefix 統一 / 実行経路接続（未接続、既存 `Ai` 経路維持）。

## 6. 旧 PR の実状態（**本作業では一切操作していない**）

| PR | 状態（2026-12-21 確認） | 現在の関係 |
| --- | --- | --- |
| #22 | MERGED (`2c83d36`) | Phase 15.1 品質修復。main 統合済み |
| #24 | MERGED (`11cde2a`) | Phase 16 統一体験。main 統合済み |
| #27 / #28 / #29 | MERGED (`3a5ba66`) | Phase 18 キャラクターUX / 記憶 / 統合。旧 main 基点 |
| #33 | **MERGED (`38c044b`, 2026-12-21T04:36:37Z)** | Cycle 1〜4 統合候補。main 統合済み（現在の main 正本） |
| #30 | **CLOSED（2026-12-21T04:45:12Z、未マージ）** | Phase 19 Method C の元ブランチ（旧基点 `11cde2a`）。資産は PR #33 に前方移植され main 統合済み |
| #25 | **CLOSED（2026-12-21T04:45:11Z、未マージ）** | Phase 17 共有体験。必要資産 `PersonalityEvolution` は PR #29 経由で main 反映済み |
| #23 | **CLOSED（2026-12-21T04:45:12Z、未マージ）** | Unified Engawa 旧統合。`PrivacySanitizer` 修正は PR #29 経由で main 反映済み |
| #3 | OPEN / CLEAN / MERGEABLE (`aa6f866`) | 旧 narrative-memory（pre-Phase8）。歴史的オープン PR。クローズ判断はオーナー待ち（未クローズ） |
| #32 | OPEN / DIRTY / CONFLICTING (`dac2542`) | docs/phase18-main-status-20261221（docs-only）。main と競合状態。正本docs選択/クローズ判断はオーナー待ち（未クローズ） |
| #34 | OPEN / UNSTABLE / MERGEABLE (`a873292`) | docs/phase19-repository-cleanup（docs-only、別担当）。本作業では未確認・未変更・未干渉。扱いはオーナー/統合担当判断 |

## 7. 残チェックリスト（オーナー/統合担当判断用）

- [x] PR #33 が main へ統合済み（merge commit `38c044b`、mergedAt 2026-12-21T04:36:37Z。**オーナーが実行**。本docs作業ではない）
- [x] main 最新 CI run `50729300988` が success（`debug-apk` / `upgrade-from-051` / `android-tests` success、`android-tests` 106 passed / 0 failed / 21 skipped。`release-signed-apk` はジョブ success だが鍵未登録で署名APK未生成）
- [x] ローカル JVM 153 suites / 852 tests / 0 failures / 0 errors / 0 skipped、lint 0 errors / 51 warnings、AndroidTest compile 成功
- [x] 既定 `LEGACY`、Phase 16/18/19 は debug 限定 opt-in・既定 OFF、schema 変更なし、新規依存 0、有料 API 0、GPU なし
- [ ] 本 docs-only 正本化ブランチ `t3/pr33-ci-integration-readiness` のレビュー・取り込み判断（PR #33 はマージ済みのため別PRまたは直接統合の判断。取り込み後のheadでCI再確認）
- [ ] 実機 Motorola edge 40・人間ラベル/人間評価・実画面 Accessibility/ML Kit OCR・実 DeepSeek API 請求突合・Issue #26 正式受入（未実施。公開リリース判断の前提）
- [ ] 継続署名鍵の登録・署名 APK・同一鍵更新・タグ/公開リリース（未実施。公開凍結継続・オーナー承認待ち）
- [ ] オープン旧 PR #3 / #32 / #34 の扱い（クローズ/正本docs選択）はオーナー/統合担当判断。本作業では触れていない

## 8. 本作業で行っていないこと

main への push/マージ、force push、タグ/リリース、署名鍵の登録/変更、既定フラグ ON、破壊的 DB 移行、既存ブランチ/PR/成果物の削除・変更、コード・テスト・スキーマ・フラグの変更、新規依存/新規外部サービス、有料 Engawa API/有料外部 API、GPU 利用、実機/エミュレーター実行は行っていない。PR #33 の main マージはオーナーが実施した既成事実であり、本作業はその事実を gh で再確認して docs-only で反映した。変更は docs-only で、`git diff --check` と文書間の数値・リンク整合を確認した。
