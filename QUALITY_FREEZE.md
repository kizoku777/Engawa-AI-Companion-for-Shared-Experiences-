# 品質・公開凍結 / Release freeze（2026-12-21 更新、cycle 1 round 2 レビュー反映）

## 現在の状況

- **公開リリース（0.6.0-preview 等）は引き続き凍結中。** オーナーの明示判断まで、公開・タグ作成・継続署名鍵の登録/変更・既定フラグの有効化・公開ビルドでの実験機能 ON を行わない。main への直接 push・force push・破壊的 DB 移行も行わない。
- **main の現在地は `38c044baf6055791f667dd92d2d71b284ea43e3b`（PR #33 を 2026-12-21T04:36:37Z にマージ済み、merge元 head `470708d`）**。親 `3a5ba66` は PR #29 `integration/phase18-canonical-memory` 統合済みで、PR #22 `2c83d36` Phase 15.1、PR #24 `11cde2a` Phase 16、PR #27/#28/#29 Phase 18 を含む。main には Phase 15 の PII サニタイズ、deletion generation、tombstone、起動時回復、停止・同意撤回、旧ゲート既定、schema v6 正本記憶（`entries` / `derived_memories` / `derived_sources` / `deletion_tombstones`）、および PR #33 の Cycle 1〜4 成果が統合済み。
- **PR #33 は main 統合済み（`state=MERGED`、`isDraft=false`、mergedAt `2026-12-21T04:36:37Z`、merge commit `38c044b`）**。旧表記の "Draft / OPEN / main 未マージ / 承認待ち" は履歴である。統合済み成果の分類は、既存既定経路が **A**、Phase 16/18/19 の debug 限定 opt-in / 既定 OFF / `LEGACY` 既定の実験機能が **B**（[MAIN_MERGE_READINESS.md](engawa/MAIN_MERGE_READINESS.md) §5、[MASTER_INTEGRATION_MATRIX.csv](engawa/MASTER_INTEGRATION_MATRIX.csv) R59/R62/R69）。
- **Phase 19 Method C は main 上に統合済み（分類 B）**: `SocialWebScreenEngine` / `SocialWebExperienceBridge` / `Phase19Flags` を main の Phase 18 schema v6 正本記憶・`AutonomyHost` 単一 v3 経路へ接続。既定 `LEGACY`、`SHADOW` は数値/短コード診断のみ、`EXPLICIT_OPT_IN` は debug + 明示同意（`observe` + `narrativeMemory` + 許可アプリ + 非重複）時のみ。release は `LEGACY` へ fail-closed。`source=screen19` / `event_key=shared:<kind>:obs_*` を既存 schema v6 `entries` に保存し、新規テーブル・列・schema 変更なし。
- **同意ゲート・同意撤回削除**: ランタイム episodic 記憶書き込みは同意フラグでゲート。ChatPanel ローカル保存 OFF 時は `AdaptiveProfile` 観測・自動保存を停止。同意撤回時は `Store.applyConsentScope` が `source=screen19` / `shared:<kind>:obs_*` の画面観測・派生・検索索引・ミラー・削除対象 entry 由来の日記/adaptation を出典単位で削除。C2-F03 の同意 UI 判定は 40 文字以下の全体一致ラベル `CONSENT_UI_LABEL` に限定。
- **main 最新 CI（run `50729300988`）**: Engawa APK、head `38c044b`、conclusion **success**、updated 2026-12-21T04:43:56Z。`debug-apk` success（156539250012）、`upgrade-from-051` success（156539249979）、`android-tests` success（156539249745、Android 15 `emulator-5556` で **106 passed / 0 failed / 21 skipped**、screen fixture passed、periodic captions passed）。`release-signed-apk` はジョブ conclusion success（156540463641）だがログに継続署名鍵 Secrets 未登録のため作成していないと明記され、**署名 APK は未生成**（PR checks rollup では `release-signed-apk` / `eval` は skipped 表示）。マージ前履歴: PR #33 head `470708d` の run `50695173604` も success（debug-apk/upgrade-from-051/android-tests、106 passed / 0 failed / 21 skipped、release-signed-apk skipped）、別 workflow eval run `50695169754` skipped。Cycle 3 run `50690149282`（head `b91fd28`）の line604 failure（fixture 不備）は承認済み修正 `8781455` の統合後に解消。
- **ローカル検証（Cycle 4）**: JDK17 OpenJDK 17.0.20.1 Microsoft、`--offline --no-daemon --rerun-tasks` で全 JVM **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` **0 errors / 51 warnings**、`assembleDebug` success（APK 113,749,293 bytes、SHA-256 `0A29B48C40C005DB3AE769F600BF525B0631D6B418BCA4AC24D79A0720B1EF47`）、`compileDebugAndroidTestJavaWithJavac` success（**コンパイルのみ**）。ローカル `connectedDebugAndroidTest`・`upgrade-from-051` は未実行（エミュレーター未使用・実機なし）。
- **プロキシ参考値は実評価ではない**: X `132/140 = 0.9429`、YouTube `131/139 = 0.9424`、Web `134/140 = 0.9571`、回答不能棄権 `32/32` 各、再訪抑制 `84/84` は固定オフライン JVM DOM-proxy fixture 上の値。実画面 Accessibility/ML Kit OCR、実データ・人間ラベル・人間評価、実 DeepSeek API 請求突合、実機 Motorola edge 40、Issue #26 正式受入は **未実施/未達**。
- **本書を含む正本化は docs-only の別ブランチ `t3/pr33-ci-integration-readiness`** 上にあり未マージ。PR #33 は既にマージ済みのため「PR #33 へ取り込む」前提は成立しない。別PRまたは直接統合とするか、取り込み後 head で CI を再確認するかはオーナー/統合担当判断。旧 PR の実状態は [MAIN_MERGE_READINESS.md](engawa/MAIN_MERGE_READINESS.md) §6、A–G 分類は [MASTER_INTEGRATION_MATRIX.csv](engawa/MASTER_INTEGRATION_MATRIX.csv) R59〜R72 を参照。

## 凍結範囲と許可範囲

- **引き続き停止:** main への直接 push、force push、公開リリース・RC・タグ作成、署名鍵の登録/変更、公開ビルドでの実験フラグ既定 ON、破壊的 DB 移行、通常ユーザー向けの新設定追加、新規外部依存/有料 API/GPU（正式許可済み Colab GPU 研究を除く）、既存ブランチ/PR/成果物の削除。
- **許可（PR #33 統合後レビュー・正本化・品質維持の範囲）:** バグ/回帰修正（承認済み範囲）、ドキュメントの実態整合、CI 確認、独立監査・正本化、レビュー対応。本作業は docs-only で、コード・テスト・スキーマ・フラグを変更していない。
- **公開前に必要な別ゲート:** 実機 Motorola edge 40 での人間評価・性能/電力評価、実 DeepSeek API による請求突合（有料 API 0 回）、継続署名鍵の登録と署名 APK・同一鍵更新、公開リリース判断。GPU 研究の製品統合は行わない（Glimmer/Nemotron 研究は A100 HTTP 503 で凍結・CU 0.00・モデル重みなし、分類 E）。
- 共有 worktree・他担当のセッション・他エミュレーター（`emulator-5580` / `emulator-5600` 等）は操作しない。本 docs 作業ではエミュレーターを使用していない。

## 受入条件と検証状況

### main 統合済み PR #33（最新）

- [x] **main 統合**: PR #33 は merge commit `38c044b` として main に統合済み（mergedAt `2026-12-21T04:36:37Z`、マージ元 head `470708d`、親 `3a5ba66`。オーナーが実施）。Cycle 4 の承認済み3ブランチ（`t3/fix-crash-recovery-generation-fixture` `8781455`、`t3/update-pr33-ci-evidence` `dd6c20f`、`t3/socialweb-consent-context` `3f090f1`）を含む。
- [x] **main 最新 CI 緑（run `50729300988`）**: `debug-apk` success、`upgrade-from-051` success、`android-tests` success（106 passed / 0 failed / 21 skipped）、`release-signed-apk` ジョブ success だが鍵未登録で署名 APK 未生成。マージ前 run `50695173604`（head `470708d`）も success。
- [x] **ローカル JVM / build / lint**: JDK17 全 JVM **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**、lint **0 errors / 51 warnings**、`assembleDebug`・`compileDebugAndroidTestJavaWithJavac`（コンパイルのみ）成功。ローカル `connectedDebugAndroidTest`・`upgrade-from-051` は未実行。
- [x] **既定 LEGACY / debug 限定 opt-in**: Phase 16/18/19 の実験機能は debug 限定 opt-in・既定 OFF、`DISTILLED` 封印、release fail-closed。新規通常設定 0、新規依存 0、schema 変更 0、有料 API 0、GPU なし。main 上で既存既定経路は分類 A、実験機能は分類 B。
- [x] **Phase 19 Method C 前方移植（main 上・分類 B）**: `SocialWebScreenEngine` / `SocialWebExperienceBridge` / `Phase19Flags` を schema v6 正本記憶・`AutonomyHost` 単一 v3 経路へ接続。`source=screen19` / `shared:<kind>:obs_*`。同意 OFF は fail-closed。C2-F03 同意 UI ラベル限定を反映。
- [x] **同意撤回削除**: `Store.applyConsentScope` が画面観測・派生・索引・ミラー・日記/adaptation を出典単位で削除。CI `android-tests`（main run `50729300988`、Android 15 エミュレーター）で計装回帰を確認。実機確認は未実施。
- [ ] **MB-P0-06 / Issue #26 正式受入**: Method C は main 上に実装・プロキシ評価済みだが、**実画面・人間ラベル・人間評価・実 API・実機評価は未実施/未達**。プロキシ参考値 X 0.9429 / YouTube 0.9424 / Web 0.9571 は正式受入の代替にならない。公開判定は **NO-GO 継続**。
- [ ] **docs-only 正本化ブランチの取り込み**: `t3/pr33-ci-integration-readiness` は未マージ。別PR/直接統合の判断と取り込み後 CI 再確認はオーナー/統合担当待ち（PR #33 はマージ済みのため PR #33 取り込み前提はない）。
- [ ] **実機 Motorola edge 40 30 分以上**: 発熱・電池、クラッシュ/ANR、画面アクセス・権限拒否/停止、記憶復旧、再起動、プライバシー、旧版移行を実機で評価（[engawa/REAL_DEVICE_CHECKLIST.md](engawa/REAL_DEVICE_CHECKLIST.md) 全項目未チェック）。
- [ ] **有料 API 請求突合**: 承認された少額実 API テストで DeepSeek 実請求と保守的予算ガード（165 円/USD、月 500 円）を突合（本作業・PR #33 では 0 回）。推定 token/予算は実請求ではない（[engawa/API_BUDGET_REPORT.md](engawa/API_BUDGET_REPORT.md)）。
- [ ] **署名鍵**: オーナーが安全に作成・保管し GitHub Actions Secrets に登録。署名 APK の証明書 SHA-256 / APK SHA-256 / 同一鍵上書き更新を検証（[SIGNING.md](engawa/SIGNING.md)）。鍵やパスワードはリポジトリ・ログ・チャットに保存しない。現状 Secrets 未登録で署名 APK 未生成。
- [ ] **公開判断**: 全ゲート成功後にオーナーが 0.6.0-preview 昇格を判断。非商用無料プレビューと商用配布を区別し、権利・配布条件を確認。

### 履歴: PR #29（main `3a5ba66` として統合済み）

- PR #29（`integration/phase18-canonical-memory`）の P0 修正（MB-P0-01〜05, MB-P0-07）と音響ゲート、DUP 整理、`PersonalityEvolution` 保持、PR #23 `PrivacySanitizer` 修正の移植、月 500 円予算既定、schema v6 正本記憶・`AutonomyHost` 単一経路は main に統合済み。
- 当時の検証: ローカル JVM **150 suites / 805 tests / 0 failed / 0 errors / 0 skipped**、lint 0 errors / 51 warnings、専用 Android 15 エミュレーター 114 tests / 93 passed / 0 failed / 21 skipped、PR #29 CI run `50650072881` / `50651086860`（head `b102c7e` / `8e91f74`）で `debug-apk` / `android-tests` / `upgrade-from-051` success。当時の記録は [engawa/CORE_PRODUCT_INTEGRATION_REPORT.md](engawa/CORE_PRODUCT_INTEGRATION_REPORT.md) と `engawa/quality/phase18/p0-repair/` を参照。
- 当時 `release-signed-apk` は署名鍵未登録のため署名 APK 未生成。継続署名鍵・実機・実 API 請求突合・公開は未実施。

現時点で継続署名鍵登録、実機試験、新規 RC、公開は未実施。品質・公開凍結の解除はオーナーの明示判断後のみ。
