# T3 並行開発・Phase 20 統合計画（2026-12-21）

本書は T3 Code 並行開発（Agent 1: バックエンド / Agent 2: フロントエンド / Agent 3: 統合・QA）における
現状の正本と、Phase 20「単一統合候補」の進め方を定める。実装の詳細監査と QA 証跡は
[quality/t3-parallel/AGENT3_INTEGRATION_QA_HANDOFF.md](quality/t3-parallel/AGENT3_INTEGRATION_QA_HANDOFF.md)
を参照する。

## 1. 基準点（2026-12-21 時点）

| 項目 | SHA / 状態 |
| --- | --- |
| `origin/main` | `3a5ba662379c3416055045b61f1ace25aedaa0bc`（PR #29 `Merge pull request #29`、2026-12-20T16:42:42Z） |
| PR #29 | **MERGED**。head `8e91f740b222adb25b561f1c641f361881f0f099`（`integration/phase18-canonical-memory`）。main のツリーは `8e91f74` と同一（差分なし） |
| PR #30 | **OPEN / Draft / CONFLICTING**。head `6708c257b6cf87ab6c0b1a36514e1d9e3122b54c`（`integration/phase19-social-web-understanding`、base `main`） |
| Phase 20 | ブランチ・PR・Issue は未作成 |
| Agent 3 作業ブランチ | `engawa/t3-qa`（基点 `8e91f74`）。本ブランチから main へは push / merge しない |

### PR #29 / PR #30 の CI

- PR #29（run `50651086860`）: `debug-apk` pass、`android-tests` pass、`upgrade-from-051` pass、`eval` skipping、`release-signed-apk` skipping。マージコミット `3a5ba66`。
- PR #30（run `50649858489`, head `6708c25`）: **`debug-apk` fail**、`android-tests` pass、`upgrade-from-051` pass、`eval` skipping、`release-signed-apk` skipping。
  - `debug-apk` 失敗は `Phase19SocialWebTest` の 2 件（`xDistinguishesAuthorQuoteReplyAdThreadContextAndDuplicates` line 131、`webDistinguishesHeadingBodyAdRelatedClaimsEvidenceAndReadRange` line 190）。
  - 根本原因: CI の JDK 21 とローカル JDK 17 で、日本語文字直後の `\b` を含む正規表現の一致結果が異なること（詳細は handoff 参照）。テストコードのロジック不良ではなく、`SocialWebScreenEngine` の `RELATED_HEADER` / `RELATED_LINE` / `REPLY_CUE` / `QUOTE_CUE` の境界表現が JDK 依存。
  - PR #30 は Draft であり、PR 説明上も内容理解 90% 目標・proxy 評価は未達。

### 統合上の重要事実

- PR #30 は **PR #29 を含まない旧基点 `11cde2a` から分岐**している。main（`3a5ba66`）に対して単純比較すると 42 個の main Java ファイルが削除扱いになる（例: `MemorySearchIndex`、`SharedExperienceMemory`、テスト専用へ移したクラス群、PR #29 のキャラクター/UX 系）。
- `git merge-tree --write-tree 8e91f74 6708c25` の競合は 9 ファイル:
  `README.en.md`, `README.md`, `engawa/ACTIVE_EXECUTION_PATHS.md`, `engawa/FAILURE_CASES.json`,
  `engawa/MASTER_INTEGRATION_MATRIX.csv`, `engawa/PROGRESS.md`,
  `engawa/app/src/main/java/dev/muse/plus/MuseOverlay.java`, `Store.java`, `UnifiedPerceptionRouter.java`。
- PR #30 をそのままマージすると、PR #29 の P0 修正が巻き戻る箇所がある:
  - `Store.java`: schema v6・`MemorySearchIndex`・派生記憶/トゥームストーンが v5 相当へ後退。
  - `MuseOverlay.java`: `UnifiedExperienceController` と `unifiedExperienceStep` が再導入され、`AutonomyHost` 単一所有（MB-P0-01）と二重化。
  - `UnifiedPerceptionRouter.java`: 共有 `Stage11AcousticGate` コンストラクタが消え、独自インスタンス化へ後退（音響ゲート共有の P0 修正が巻き戻る）。
  - テスト専用クラス（`AcousticEventStateMachine`, `NarrativeEventProfile`, `PerceptionModelAcceptance`, `Stage7ModelPolicy`, `InMemoryStore`）が main ソースへ再混入する。

## 2. Phase 20 の目的とスコープ

**目的:** 最新 main（PR #29 統合済み `3a5ba66`）を正本とし、PR #30（Phase 19 Social & Web 画面理解）の差分と Agent 1 / Agent 2 の成果を、重複・回帰・競合を解消した**単一統合候補**へまとめる。

**スコープ内:**
- PR #30 の Phase 19 資産（`SocialWebScreenEngine`, `SocialWebExperienceBridge`, `Phase19Flags`, `ScreenAccess` のレイアウト/URL 取得拡張、`Phase19*Test`、評価データ/レポート）の取込み。
- PR #30 に起因する JDK 21 回帰の修正と CI 緑化。
- PR #29 P0 修正（schema v6、`AutonomyHost` 単一経路、共有音響ゲート、予算契約、テスト専用ソース分離）の保持。
- 重複記憶経路の整理方針決定と、削除・同意撤回・予算ゲートの接続確認。
- ドキュメント・マトリクスの単一正本への統合。

**スコープ外（別ゲート / 禁止）:**
- main への直接 push / merge、force push、タグ・RC・公開、署名鍵の登録/変更。
- 既定フラグの ON（Phase 16 / 18 / 19 はすべてデバッグ限定・既定 OFF を維持）。
- 実機 Motorola edge 40 評価、実 API 課金突合（0 回）、GPU 研究・新規モデル DL。
- 他担当 worktree / 他セッション / 既存エミュレーター（`emulator-5580` 等）の操作。

## 3. ファイル所有権と競合管理

### 担当別の所有権（編集は原則として単一書き手）

| 担当 | 主な所有範囲 | 備考 |
| --- | --- | --- |
| Agent 1（バックエンド） | `SocialWebScreenEngine.java`, `SocialWebExperienceBridge.java`, `Phase19Flags.java`, `Phase19*Test.java`, `ScreenAccess` の Phase 19 拡張、Phase 19 評価資産 | 現行 PR #30 の作者。Phase 20 では main への再適用差分を提示 |
| Agent 2（フロントエンド） | 既存の統合済み main 側コア（`Store.java`, `MuseOverlay.java`, `UnifiedExperienceController.java`, `UnifiedPerceptionRouter.java` 等） | PR #29 の著者。Phase 20 では正本側の P0 修正を保持するレビュー責任 |
| Agent 3（統合・QA） | `QUALITY_FREEZE.md`, `README*`, `PROGRESS.md`, `DEVELOPMENT_STATUS.md`, `API_BUDGET_REPORT.md`, `MASTER_INTEGRATION_MATRIX.csv`, `RESEARCH_STATE.json`, `T3_PARALLEL_DEVELOPMENT.md`, `quality/t3-parallel/**`, `tools/t3_qa/**` | アプリ本体 Java は原則編集しない。共通インターフェース変更が必要な場合は理由・影響を handoff に記録 |

### 同一ファイル同時編集の禁止

- 特に次の 4 Java ファイルは PR #29 と PR #30 の双方が触っており、**同時編集禁止**。編集前に handoff の所有権表で単一書き手を決める:
  `MuseOverlay.java`, `Store.java`, `UnifiedExperienceController.java`, `UnifiedPerceptionRouter.java`。
- ドキュメント 10 ファイル（`README.md`, `README.en.md`, `engawa/ACTIVE_EXECUTION_PATHS.md`, `API_BUDGET_REPORT.md`, `FAILURE_CASES.json`, `MASTER_INTEGRATION_MATRIX.csv`, `PROGRESS.md`, `engawa/README.md`, `REGRESSION_REPORT.md`, `REPRODUCE.md`）も双方が変更している。Phase 20 ではドキュメントを一括で再生成・統合し、断片 cherry-pick しない。
- 共通インターフェース（`SharedExperienceMemory`, `UnifiedMemoryLedger`, `Store` のスキーマ/削除フック、`UnifiedPerceptionRouter.Plan`、`Phase19Flags`）を変更する場合は、追加的なオーバーロード/新規メソッドを優先し、既存呼び出しのシグネチャ変更は事前に handoff へ影響範囲を記載する。
- 他担当の worktree・ブランチ・エミュレーターに触れない。QA は隔離 `ANDROID_AVD_HOME` と専用 AVD / 未使用ポートを使い、自分が起動したものだけ停止する。

## 4. 統合順序（推奨）

1. **監査・方針確定（Agent 3）:** 本 handoff と品質証跡を確定。PR #30 の失敗原因と回帰箇所を Agent 1 / 2 へ共有。
2. **Phase 20 ブランチ作成（オーナー承認後）:** `integration/phase20-unified` を `origin/main`（`3a5ba66`）から作成。PR #29 を再適用しない（既に main）。
3. **PR #30 の再適用（Agent 1 主導、Agent 2 立会い）:** `integration/phase19-social-web-understanding`（`6708c25`）を main へ rebase または cherry-pick。旧基点の merge は行わない。
4. **競合解消の優先順位:**
   - `Store.java`: main の v6 スキーマ・検索インデックス・削除フックを保持し、Phase 19 の `screen19` 同意撤回フックだけを追加。
   - `MuseOverlay.java`: main の `AutonomyHost` 単一経路を保持し、`UnifiedExperienceController` / `unifiedExperienceStep` を再導入しない。Phase 19 の観測・記憶フックは `AutonomyHost` 経路へ接続。
   - `UnifiedPerceptionRouter.java`: main の共有 `Stage11AcousticGate` を維持し、`Plan` への Phase 19 フィールド追加は互換的に行う。
   - テスト専用クラス（`AcousticEventStateMachine` ほか）を main ソースへ戻さない。
   - ドキュメントは main の最新記述を土台に統合し、古い PR #30 側の記述で上書きしない。
5. **JDK 21 回帰修正（Agent 1）:** `SocialWebScreenEngine` の日本語直後 `\b` を JDK 非依存の境界へ修正。JDK 21 と JDK 17 の双方で `Phase19SocialWebTest` を実行。
6. **重複記憶経路の整理（Agent 1 / 2 + Agent 3 確認）:** `screen19` 記録を `SharedExperienceMemory`（v6 正本）へ寄せるか、Phase 16 台帳ブリッジとして明示的に位置づけるかを決定し、削除・同意撤回・検索の一貫性をテストで固定。
7. **Agent 3 統合 QA:** JVM / lint / build、Android 15 隔離エミュレーター全体、Phase 16/17/18/19 の記憶スキーマ・削除・再起動・予算テスト、CI 3 ジョブ（debug-apk / android-tests / upgrade-from-051）を確認。
8. **レビュー・オーナー判断:** すべてのゲート通過後にオーナーがマージ・公開を判断。エージェントから main へは push / merge しない。

## 5. テスト計画（Phase 20 受入）

- **JVM（オフライン、JDK 17 と CI 相当 JDK 21 の両方）:** `:app:testDebugUnitTest` 全件、特に `CoreProductP0RepairTest`, `Phase16EscalationBudgetTest`, `UsageBudgetTest`, `ApiCostGateTest`, `Phase19SocialWebTest`, `Phase18CanonicalRuntimeDeviceTest` 相当の JVM 契約。
- **lint / build:** `:app:lintDebug`（0 errors 維持）、`:app:assembleDebug`, `:app:assembleDebugAndroidTest`, `:app:compileReleaseJavaWithJavac`。
- **Android 15（隔離 AVD、API 35、x86_64、未使用ポート）:** full instrumentation（`-e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true`）、`Phase16MemorySchemaDeviceTest`, `Phase16DeletionRestartDeviceTest`, `Phase17DeletionRestartDeviceTest`, `Phase18*DeviceTest`, `Phase19SocialWebDeviceTest`, `ScreenObservationTest`。終了時に自前エミュレーターのみ停止。
- **CI:** PR #30 / Phase 20 PR で `debug-apk`, `android-tests`, `upgrade-from-051` が success。`release-signed-apk` は pull_request では skipped のまま（署名鍵未登録）。
- **未実施として明記:** 物理 Motorola edge 40、実 API 請求突合、人間評価、GPU 研究。

## 6. 完了条件（Definition of Done）

- [ ] Phase 19 差分が最新 main 上で単一ブランチに統合され、コンフリクトが解消されている。
- [ ] PR #29 の P0 修正（v6、単一実行経路、共有音響ゲート、予算契約、テスト専用ソース分離）が回帰していない。
- [ ] JDK 21 / 17 の双方で Phase 19 テストが成功し、CI `debug-apk` が緑。
- [ ] 重複記憶経路の位置づけが決まり、同意撤回・削除・再起動テストが成功。
- [ ] JVM / lint / build / Android 15 full suite の証跡が `quality/t3-parallel/agent3/` に保存されている。
- [ ] 公開リリース凍結、既定フラグ OFF、main へ未 push、実機・実 API 未実施がドキュメントに明記されている。
