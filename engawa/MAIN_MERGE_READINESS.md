# Main 統合準備レポート（PR #33 / Cycle 4 正本）

更新: 2026-12-21 / 担当: cycle 1 独立監査・品質検証（Agent 3）/ モデル: `opencode-go/deepseek-v4.1-flash` 固定
関連: [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) · [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md) · [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) · [QUALITY_FREEZE.md](../QUALITY_FREEZE.md) · [SCREEN_UNDERSTANDING_ACCEPTANCE.md](SCREEN_UNDERSTANDING_ACCEPTANCE.md) · [PHASE19_INTEGRATION_REPORT.md](PHASE19_INTEGRATION_REPORT.md)

> **結論（先に要点）:** PR #33 は **Draft / MERGEABLE / mergeStateStatus CLEAN / main 未マージ** であり、head `470708d` の最新 CI（Engawa APK run `50695173604`）は `debug-apk` / `upgrade-from-051` / `android-tests` が **success**、`release-signed-apk` が skipped、別 workflow の `eval`（run `50695169754`）が skipped。**コード・CI 上は main 統合判断へ進める状態**だが、実機 Motorola edge 40、人間ラベル/人間評価、実 DeepSeek API/請求突合、Issue #26 正式受入、署名鍵・公開リリースは未実施。main へのマージ・公開・タグ・署名鍵・既定 ON・破壊的 DB 移行・既存ブランチ/PR の削除は **すべてオーナー承認待ち**で、本作業では実行していない。

## 1. PR #33 の正本状態（2026-12-21 確認）

| 項目 | 確認値 |
| --- | --- |
| PR | #33 `[Draft] Cycle 3 integration candidate: Phase18 search contract + consent recovery tombstone SQL fix + profile forget precision (PR #33)`（タイトルは Cycle 3 時点のままで古い。ヘッドは Cycle 4 成果を含む） |
| URL | https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33 |
| ブランチ / base | `t3/integrate-approved-engawa-work` → `main` |
| 最新 head | `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`（短縮 `470708d`、`docs: record Cycle 4 integration and green CI run 50694195391`） |
| 状態 | OPEN / **Draft** / `mergeable=MERGEABLE` / `mergeStateStatus=CLEAN` / **main 未マージ** / オーナー承認待ち |
| 基点 main | `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc`（PR #29 Phase 18 canonical memory 統合済み）を祖先に維持 |
| 事前 head（Cycle 3 失敗） | `b91fd2818ba57a81005d7251836ad15edf037a50`（run `50690149282` failure） |
| 事前 head（Cycle 4 初回成功） | `17bc98f3470c05546210eb76db9a4bc4515ff365`（run `50694195391` success） |
| docs-only 後続 | 本書を含む文書更新は `t3/pr33-ci-integration-readiness` 上の別 docs-only コミット。**PR #33 head `470708d` の CI 結果は本 docs コミットを含まない**。統合担当が PR #33 に取り込む場合は取り込み後の CI を再確認する |

## 2. 最新 CI（PR #33 head 470708d）

### 2.1 Engawa APK run `50695173604`

- workflow: `Engawa APK` / run ID `50695173604` / head `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`
- status `completed` / conclusion **success** / updated `2026-12-20T23:39:25Z`

| ジョブ | 結果 | Job ID | 備考 |
| --- | --- | --- | --- |
| `debug-apk` | **success** | `156431191114` | JVM unit tests / lint / assembleDebug |
| `upgrade-from-051` | **success** | `156431191312` | 公開 0.5.1-preview からの更新・再インストール経路を CI エミュレーターで確認 |
| `android-tests` | **success** | `156431191350` | Android 15 `emulator-5556`。`106 passed / 0 failed / 21 skipped`（既存 opt-in skip 21 不変）、`screen fixture: passed`、`periodic captions: passed` |
| `release-signed-apk` | skipped | `156432454944` | 継続署名鍵未登録のため。署名 APK は生成していない |

### 2.2 別 workflow

- `Engawa expression eval` run `50695169754`（同 head `470708d`）: conclusion **skipped**。
- 前回 `Engawa APK` run `50694195391`（head `17bc98f`）も success（`debug-apk` / `upgrade-from-051` / `android-tests` success、`release-signed-apk` skipped）。`android-tests` の詳細は同様に 127 tests 開始・`106 passed / 0 failed / 21 skipped`。
- 旧 failure run `50690149282`（head `b91fd28`）の `android-tests` 失敗（`Phase18ConsentWithdrawalDeviceTest.java:604`、fixture の未作成 generation 行への `UPDATE`）は、承認済み修正 `t3/fix-crash-recovery-generation-fixture`（`8781455`）統合後に解消済み。

## 3. PR #33 に含まれる統合内容（Cycle 1〜4 の承認済み成果）

- **Phase 19 Method C 画面理解の前方移植**（`t3/phase19-screen-understanding` `f769b0f` + `t3/fix-phase19-ci-regressions` `a19c841`）: `SocialWebScreenEngine` / `SocialWebExperienceBridge` / `Phase19Flags` を main の Phase 18 schema v6 正本記憶・`AutonomyHost` 単一 v3 経路へ前方移植。既定 `LEGACY`、`SHADOW` は数値/短コード診断のみ、`EXPLICIT_OPT_IN` は debug + 明示同意（`observe` + `narrativeMemory` + 許可アプリ + 非重複）時のみ。release は `LEGACY` へ fail-closed。`source=screen19` / `event_key=shared:<kind>:obs_*` を既存 schema v6 `entries` に保存し、新規テーブル・列・schema 変更なし。
- **schema v6 正本記憶・同意ゲート**（Cycle 1: `t3/memory-consent-gate` `9ed13d5`、`t3/prevent-chat-memory-leaks` `1050286`、`t3/narrative-diary-consent-cleanup` `67eddca`）: ランタイム episodic 記憶書き込みを同意フラグでゲート。ChatPanel ローカル保存 OFF 時の `AdaptiveProfile` 観測・自動保存を停止。narrativeMemory 同意撤回時に `source=screen19` / `shared:*` 画面観測・派生・索引・ミラー・日記/adaptation を出典単位で削除。
- **同意撤回・プロフィール保持精度**（Cycle 2/3: `t3/chatpanel-consent-persistence` `a9cca7a`、`t3/fix-consent-withdrawal-deletion` `ec9e722`、`t3/phase18-memory-context` `c8b875b` により回収済み `origin/t3-frontend` `5f173a4`、`t3/phase18-deletion-search-contract` `f3b5087`、`t3/fix-consent-tombstone-recovery` `bc3dbff`、`t3/preserve-profile-on-forget` `57c457e`）: NFKC 正規化照合、disabled/journal/cold-start の adaptation purge、`TOMBSTONE_TABLE` / `TOMBSTONE_TABLE_NAME` 分離、逆包含過剰削除の限定、ダミー fixture の語彙衝突解消。
- **Cycle 4**（`t3/fix-crash-recovery-generation-fixture` `8781455`、`t3/update-pr33-ci-evidence` `dd6c20f`、`t3/socialweb-consent-context` `3f090f1`）: 計装 fixture の generation 行を `INSERT OR REPLACE` で永続化。C2-F03 の `同意` BOILER 誤判定を 40 文字以下の全体一致ラベル `CONSENT_UI_LABEL` に限定し、同意含有本文・見出しを content に保持（`Phase19SocialWebTest` 15 tests、`Phase19SocialWebDeviceTest` fixture 更新）。
- **既定値・安全性**: 既定 `LEGACY`、Phase 16/18/19 の実験機能は debug 限定 opt-in・既定 OFF、`DISTILLED` 封印。新規通常設定 0、新規依存 0、新規モデル同梱 0、有料 API 0 回、GPU 使用なし。

## 4. 検証の区別（何が確認済みで、何が未実施か）

| 区分 | 結果 | 出典・限界 |
| --- | --- | --- |
| ローカル JVM（Cycle 4, JDK17 OpenJDK 17.0.20.1 Microsoft, `--offline --no-daemon --rerun-tasks`） | **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped** | `quality/autonomous/cycle-4/integration-c4/verification.md`、同 `gradle-full-jvm-android-build.log`。Cycle 3 153/851 から +1 |
| ローカル build / lint | `assembleDebug` success（113,749,293 bytes、SHA-256 `0A29B48C40C005DB3AE769F600BF525B0631D6B418BCA4AC24D79A0720B1EF47`）、`compileDebugAndroidTestJavaWithJavac` success（**コンパイルのみ**）、`lintDebug` 0 errors / 51 warnings | 同上。ローカル `connectedDebugAndroidTest` は未実行（エミュレーター禁止・実機なし） |
| CI エミュレーター（run `50695173604`） | `android-tests` success（106 passed / 0 failed / 21 skipped）、`upgrade-from-051` success、`debug-apk` success | GitHub Actions の Android 15 エミュレーター検証。**実機評価ではない** |
| 実機 Motorola edge 40 | **未実施** | [REAL_DEVICE_CHECKLIST.md](REAL_DEVICE_CHECKLIST.md) 全項目未チェック |
| 実画面 / 人間ラベル / 人間評価 | **未実施（0件）** | プロキシ評価は `engawa/quality/autonomous/cycle-1/agent-2/phase19/scorecard.json` 等の固定 JVM DOM-proxy fixture のみ |
| 実 DeepSeek API / 請求突合 | **未実施（有料 API 0 回）** | [API_BUDGET_REPORT.md](API_BUDGET_REPORT.md) の token/費用は推定・シミュレーションで実請求ではない |
| Issue #26 正式受入 | **未達・未判定** | [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md) / [SCREEN_UNDERSTANDING_ACCEPTANCE.md](SCREEN_UNDERSTANDING_ACCEPTANCE.md) |
| 署名鍵・release-signed-apk・公開 | **未実施** | `release-signed-apk` は skipped。継続署名鍵は未登録 |

プロキシ参考値（固定オフライン JVM DOM-proxy fixture、**実画面・人間ラベル・実 API・Issue #26 受入ではない**）: X `132/140 = 0.9429`、YouTube `131/139 = 0.9424`、Web `134/140 = 0.9571`、回答不能棄権 `32/32` 各分野、再訪重複抑制 `84/84`。Cycle 4 でも同値で、合成 proxy のみ。

## 5. 統合分類 A–G（MASTER_INTEGRATION_MATRIX.csv R59 以降と対応）

| 分類 | 意味 |
| --- | --- |
| A | main 上で実行可（既定の製品経路・既存機能） |
| B | main 上で既定 OFF（debug 限定 opt-in / LEGACY 既定、フラグ OFF で従来経路） |
| C | PR #33 上（統合候補ブランチに存在し、main 未マージ） |
| D | 他ブランチ（未統合の別ブランチ。参照・監査入力または回収済み元） |
| E | 研究（研究ブランチ・評価資産のみ。製品未統合） |
| F | 不採用（採用しない方針の候補・旧基点の直接マージ等） |
| G | 未接続（コードは存在するが実行経路へ未接続） |

主な分類（詳細は [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) R59〜R71）:
- **A**: main `3a5ba66` の既存製品既定経路（LEGACY、Phase 15 削除回復、schema v6 正本記憶の既定契約、53 動作等）。
- **B**: main 上の Phase 16/18 実験機能（既定 OFF / debug 限定 opt-in、schema v6 テーブルは main 統合済みだが機能フラグは OFF）。
- **C**: PR #33 統合候補（head `470708d`）上の Cycle 1〜4 承認済み成果（Phase 19 Method C、同意ゲート、同意撤回削除、C2-F03 同意 UI ラベル限定、fixture 修正、Cycle 4 証跡）。回収済み `origin/t3-frontend` `5f173a4` は `c8b875b` として PR #33 に回収済み。
- **D**: `origin/engawa/t3-backend` `d9591b3`（Stage 15 cognition 追加・JDK21 cue 修正、tip `1e79e0a`。PR #33 とは実装差分があり as-is マージしない）、`origin/engawa/t3-qa` `bdf18d1`（Phase 20 計画・Agent 3 QA handoff の文書/QA のみ）、PR #30（`6708c25`、OPEN Draft CONFLICTING、旧基点。Method C 資産は別ブランチ経由で PR #33 に前方移植済み）、PR #25（OPEN Draft CONFLICTING、必要資産 `PersonalityEvolution` は PR #29 経由で main 反映済み）、PR #23（OPEN Draft CONFLICTING、`PrivacySanitizer` phone→card 修正は PR #29 経由で main 反映済み）、PR #3（旧 narrative-memory、歴史的オープン PR）、PR #32（docs-only オープン PR）。
- **E**: `research/glimmer-nemotron-cognitive-distillation` `8752da6`（研究凍結。A100 3 回 HTTP 503 により GPU 未取得・CU 0.00・学習/評価未実行・モデル重みなし・製品コード変更なし）。
- **F**: GPU teacher distillation 採用・旧基点 PR #30 の直接マージ・GPU 研究の製品モデル同梱など（不採用）。
- **G**: RR-03 `DeepSeekContextBridge` prefix 統一 / 実行経路接続（未接続、既存 `Ai` 経路維持）。

## 6. 旧 PR の包含関係とクローズ候補（**実際にはクローズしない**）

| PR | 状態 | 現在の関係 | オーナー判断用の整理 |
| --- | --- | --- | --- |
| #22 | MERGED (`2c83d36`) | Phase 15.1 品質修復。main 統合済み | 履歴 |
| #24 | MERGED (`11cde2a`) | Phase 16 統一体験。main 統合済み | 履歴 |
| #27 / #28 / #29 | MERGED (`3a5ba66`) | Phase 18 キャラクターUX / 記憶 / 統合。main 現在の基点 | 履歴 |
| #33 | OPEN Draft/CLEAN | 現在の唯一の統合候補（Cycle 1〜4） | main 統合判断の対象。タイトル更新・Draft解除は統合担当/オーナー |
| #30 | OPEN Draft/CONFLICTING | Phase 19 Method C の元ブランチ（旧基点 `11cde2a`）。資産は PR #33 に前方移植済み | PR #33 統合後にクローズ候補。**現時点でクローズしない** |
| #25 | OPEN Draft/CONFLICTING | Phase 17 共有体験。必要資産 `PersonalityEvolution` は PR #29 経由で main に反映済み | PR #33 統合後にクローズ候補。**現時点でクローズしない** |
| #23 | OPEN Draft/CONFLICTING | Unified Engawa 旧統合。`PrivacySanitizer` 修正は PR #29 経由で反映済み | PR #33 統合後にクローズ候補。**現時点でクローズしない** |
| #3 | OPEN/CLEAN | 旧 narrative-memory（pre-Phase8） | 後続の統合済み物語記憶・Phase 12〜19 に対して歴史的。クローズ候補。**現時点でクローズしない** |
| #32 | OPEN/CLEAN | docs/phase18-main-status-20261221（docs-only） | 本 PR #33 文書正本化と内容が重複。どちらを正本にするかオーナー/統合担当が選択し、不要側をクローズ候補。**現時点でクローズしない** |

## 7. main 統合前チェックリスト（オーナー判断用）

- [x] PR #33 head `470708d` の CI run `50695173604` が success（`debug-apk` / `upgrade-from-051` / `android-tests` success、`release-signed-apk` skipped、別 workflow `eval` run `50695169754` skipped）
- [x] PR #33 が `MERGEABLE` / `CLEAN` / base `main` で main 未マージ
- [x] ローカル JVM 153 suites / 852 tests / 0 failures / 0 errors / 0 skipped、lint 0 errors / 51 warnings、AndroidTest compile 成功
- [x] 既定 `LEGACY`、Phase 16/18/19 は debug 限定 opt-in・既定 OFF、schema 変更なし、新規依存 0、有料 API 0、GPU なし
- [ ] オーナーによる差分レビュー・承認（PR タイトルを Cycle 4 実態へ更新するか、Draft を解除するかの判断を含む）
- [ ] 本 docs-only 正本化（`t3/pr33-ci-integration-readiness`）を PR #33 に取り込むか、別途 docs PR とするかの判断。取り込む場合は取り込み後 head で CI 再確認
- [ ] main マージの実行判断（**本作業では未実行**）
- [ ] 実機 Motorola edge 40・人間ラベル/人間評価・実画面 Accessibility/ML Kit OCR・実 DeepSeek API 請求突合・Issue #26 正式受入（未実施。公開リリース判断の前提）
- [ ] 継続署名鍵登録・署名 APK・同一鍵更新・タグ/公開リリース（未実施。公開凍結継続）

## 8. 本作業で行っていないこと

main へのマージ/push、force push、タグ/リリース、署名鍵の登録/変更、既定フラグ ON、破壊的 DB 移行、既存ブランチ/PR/成果物の削除・変更、コード・テスト・スキーマ・フラグの変更、新規依存/新規外部サービス、有料 Engawa API/有料外部 API、GPU 利用、実機/エミュレーター実行は行っていない。変更は docs-only で、`git diff --check` と文書間の数値・リンク整合を確認した。
