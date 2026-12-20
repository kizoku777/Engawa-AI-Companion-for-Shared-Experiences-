# Agent 3 統合・QA Handoff（Phase 0 再確認 / Phase 20 統合準備）

- 作成: 2026-12-21
- 使用モデル（開始・終了）: `opencode-go/deepseek-v4.1-flash`（DeepSeek V4.1 Flash 1214 / OpenCode Go 契約内利用枠）
- 作業ブランチ: `engawa/t3-qa`（基点 `8e91f740b222adb25b561f1c641f361881f0f099`、開始・終了 SHA は最終報告参照）
- 関連計画: [T3_PARALLEL_DEVELOPMENT.md](../../T3_PARALLEL_DEVELOPMENT.md)

## 1. Phase 0 独立再確認結果

| 項目 | 確認結果 |
| --- | --- |
| `origin/main` | `3a5ba662379c3416055045b61f1ace25aedaa0bc`（PR #29 `Merge pull request #29`、2026-12-20T16:42:42Z、mergedBy kizoku777） |
| PR #29 | **MERGED**。head `8e91f740b222adb25b561f1c641f361881f0f099`、base `main`。main のツリーは `8e91f74` と同一 |
| PR #29 CI（run `50651086860`） | `debug-apk` pass、`android-tests` pass、`upgrade-from-051` pass、`eval` skipping、`release-signed-apk` skipping |
| PR #30 | **OPEN / Draft / CONFLICTING**。head `6708c257b6cf87ab6c0b1a36514e1d9e3122b54c`（`integration/phase19-social-web-understanding`、base `main`）、`mergeStateStatus=DIRTY` |
| PR #30 CI（run `50649858489`） | **`debug-apk` fail**（697 tests completed, 2 failed）、`android-tests` pass、`upgrade-from-051` pass、`eval` skipping、`release-signed-apk` skipping |
| Phase 20 | ブランチ・PR・Issue は未作成 |
| 他担当 | Agent 1 `engawa/t3-backend` = `6708c25`（PR #30 head）、Agent 2 `engawa/t3-frontend` = `8e91f74`（PR #29 head）。追加コミットなし |

### PR #30 CI 失敗の根本原因（実証済み）

- CI（`.github/workflows/engawa-android.yml`）は **Temurin JDK 21**、ローカルは **Microsoft JDK 17.0.20.1**。
- 同一コミット `6708c25` の `Phase19SocialWebTest` をローカル JDK 17 で実行すると **BUILD SUCCESSFUL**（56s）。JDK 21（`C:\Users\junca\.gradle\jdks\eclipse_adoptium-21-amd64-windows.2`、21.0.7）では日本語直後の `\b` を含む正規表現が不一致になる。
- 対象は `engawa/app/src/main/java/dev/muse/plus/SocialWebScreenEngine.java`（PR #30 の `6708c25`）:
  - line 159 `TIME_AMPM`（ASCII のみなので影響なし）
  - line 162 `RELATED_HEADER`
  - line 163 `RELATED_LINE`
  - line 166 `REPLY_CUE`
  - line 167 `QUOTE_CUE`
- 最小プローブ実測（`^\\s*(?:引用元|quote)\\b.*` 等）: JDK 17 `quoteCue=true / relatedHeader=true`、JDK 21 `quoteCue=false / relatedHeader=false`。
- CI 失敗テストは `xDistinguishesAuthorQuoteReplyAdThreadContextAndDuplicates`（line 131）と `webDistinguishesHeadingBodyAdRelatedClaimsEvidenceAndReadRange`（line 190）。QUOTE / RELATED ロールが付かず BODY へフォールバックするため。
- **修正提案（Agent 1 担当ファイルのため未編集）:** 日本語選択肢と ASCII 選択肢を分ける、または日本語の後は `\b` を使わず `(?![A-Za-z0-9_])` など JDK 非依存の境界にする。例: `(?:関連記事|...|related(?:\\s+...)?|read\\s+more|...)(?![A-Za-z0-9_])`。修正後は **JDK 21 と JDK 17 の両方**で `Phase19SocialWebTest` を実行する。CI とローカルの JDK 差（21 vs 17）も開発手順として明記する。

## 2. ファイル所有権・競合マトリクス

`git merge-tree --write-tree 8e91f74 6708c25` の結果: tree `a0fa1f39e4c0b7d122dd0f2e4895e6dd578db7e0`、競合 **9 ファイル**:

| ファイル | 種別 | PR #29（main）側の正本 | PR #30 側の扱い | Phase 20 の解消方針 |
| --- | --- | --- | --- | --- |
| `engawa/app/src/main/java/dev/muse/plus/Store.java` | Java | schema v6、`MemorySearchIndex`、v6 派生記憶/トゥームストーン | v5 相当へ後退、`screen19` 同意撤回フック追加 | main の v6 を保持し、`screen19` 削除フックのみ追加 |
| `engawa/app/src/main/java/dev/muse/plus/MuseOverlay.java` | Java | `AutonomyHost` が単一 `UnifiedExperienceController` を所有 | `unifiedExperience` フィールドと `unifiedExperienceStep` を再導入 | main を保持し、Phase 19 フックは `AutonomyHost` 経路へ |
| `engawa/app/src/main/java/dev/muse/plus/UnifiedPerceptionRouter.java` | Java | `Stage11AcousticGate` を共有するコンストラクタ | 共有コンストラクタを削除し独自インスタンス化 | main の共有ゲートを維持し `Plan` 拡張のみ取込 |
| `README.md`, `README.en.md` | Docs | 最新の統合状況 | 旧状態の記述 | 一括再生成（断片マージしない） |
| `engawa/ACTIVE_EXECUTION_PATHS.md`, `FAILURE_CASES.json`, `MASTER_INTEGRATION_MATRIX.csv`, `PROGRESS.md` | Docs | 最新の統合状況 | 旧状態の記述 | 一括再生成・照合 |
| `UnifiedExperienceController.java`（重複変更・非競合） | Java | Phase 16/18 経路 | `humorResult` 経路の削除等 | main の `humorResult` を保持しつつ Phase 19 分岐を追加 |

- **同時編集禁止の 4 Java ファイル:** `MuseOverlay.java`, `Store.java`, `UnifiedExperienceController.java`, `UnifiedPerceptionRouter.java`。
- **共通インターフェース管理:** シグネチャ変更より追加的メソッドを優先。変更時は本 handoff の所有権表と影響テストを更新する。Agent 3 はアプリ本体 Java を編集しない（本 QA では未編集）。

## 3. 監査結果（重大度付き）

### Critical

1. **PR #30 は旧基点 `11cde2a` のままで、単純マージすると PR #29 の P0 修正が広範囲に後退する**
   - main 比較で PR #30 は 42 個の main Java ファイルを削除扱い（`SharedExperienceMemory`, `MemorySearchIndex`, キャラクター/UX 系、テスト専用へ移したクラス群など）。差分統計: `8e91f74..6708c25` は 497 files changed / +10176 / -42869。
   - `Store.VERSION`: main = 6、PR #30 = 5（`Store.java` line 121 vs PR #30）。
   - `MuseOverlay.java`: main に `unifiedExperienceStep` / `private final UnifiedExperienceController` は無い。PR #30 は `MuseOverlay.java` line 309 と line 2978 で再導入し、`AutonomyHost` 単一経路（MB-P0-01）と二重化。
   - `UnifiedPerceptionRouter.java`: main は `UnifiedPerceptionRouter(Stage11AcousticGate)` を共有するが、PR #30 は削除して `new Stage11AcousticGate()` を独自生成（音響ゲート共有の P0 修正が後退）。
   - PR #30 ではテスト専用クラス `AcousticEventStateMachine`, `NarrativeEventProfile`, `PerceptionModelAcceptance`, `Stage7ModelPolicy` が `app/src/main/java/dev/muse/plus/`、`InMemoryStore` が `app/src/main/java/dev/engawa/episodic/` に存在（main ではすべて test ソース）。再混入する。
2. **PR #30 が main と 9 ファイルで競合（CONFLICTING / DIRTY）**
   - 上記マトリクスの通り。CI の `android-tests` / `upgrade-from-051` が pass でも、main とのマージ可否とは別。Phase 20 で rebase/cherry-pick し、main 側の正本を保持して解消する。
3. **PR #30 の `debug-apk` 失敗（`Phase19SocialWebTest` 2 件）**
   - 原因は JDK 21 の `\b` 挙動差。CI 赤のため PR #30 はマージ不可。§1 の修正が必要。

### High

4. **Phase 19 の `screen19` 記憶が既存の正本記憶経路と分離している**
   - `SocialWebExperienceBridge.remember`（PR #30 版 line 193–197）は `store.add("memory", summary, "screen19", ...)` で旧 entries 経路へ書き、`UnifiedMemoryLedger.putDerived(... "screen_understanding", ...)` を呼ぶ。
   - main の正本は `SharedExperienceMemory`（schema v6 の `entries` / `derived_memories`）で、`Screen19` は `SharedExperienceMemory.record` を通らない。Phase 20 では `SharedExperienceMemory` へ寄せるか、明示的な互換ブリッジとして deletion/provenance/search の整合をテストで固定する必要がある。
5. **PR #30 は `UnifiedExperienceController.StepInput.humorResult`（main の事前計算結果経路）を削除している**
   - main → PR #30 の diff で `humorResult` フィールドと利用分岐が削除。Phase 16/18 のユーモア統合と不整合を起こすため、取込み時に main 側を保持する。

### Medium

6. **PR #30 `SocialWebScreenEngine.isContentRole` が QUOTE / REPLY を含む（コメントと不一致）**
   - PR #30 版 line 193–197 は `QUOTE` / `REPLY` を content role とする一方、line 554–555 のコメントは「Quoted/reply text is tracked separately」。line 559 の `body` 集計（および line 709 の `compactLen` による long-text 判定）に QUOTE/REPLY が混入する。重要行・hashBody は別途除外しているが、consult 判定へ影響し得る。Severity: Medium（契約/コメント不一致・consult 閾値の変動）。
7. **同一概念の派生記憶/削除台帳が複数実装のまま**
   - main には `UnifiedMemoryLedger`（`narrative` の JSON 台帳、`KEY = phase16:memory:ledger`）と、schema v6 の `derived_memories` / `derived_sources` / `deletion_tombstones` テーブル（`Store`、旧 Phase 16 台帳の移行 `migrateLegacyPhase16Ledger`）が併存する。Phase 19 がさらに `UnifiedMemoryLedger.putDerived` を呼ぶため、削除・参照整合の責務が分散する。Phase 20 で正本を一本化するか、互換レイヤーの責務とテストを明記する。
8. **`Store.applyConsentScope`（PR #30 版 line 529–549）の削除処理が例外を握りつぶす**
   - `UnifiedMemoryLedger.onEntryDeleted` / `Phase16DeletionHooks.onEntryDeleted` / `db.delete("entries", "source=?", {"screen19"})` が `catch (RuntimeException ignored)` で継続する。SQLite 障害時に `screen19` エントリや派生行が残る fail-open の余地。既存コードの慣例ではあるが、同意撤回の削除契約としては Medium の残余リスク。Phase 20 で v6 の削除フック経由へ統合し、失敗時の再試行/検証をテストする。
9. **PR #30 `UnifiedPerceptionRouter.Plan` のレコード拡張が呼び出し側・テストへ波及**
   - Phase 19 フィールド追加により `Plan` のコンストラクタ呼び出しが変わる。main の `Plan` 利用箇所とテストを全件確認し、互換オーバーロードまたは全呼び出し更新が必要。

### Low / Info

10. **PR #30 の `MAX_CONSULTS_PER_HOUR = 120` は実 API 呼び出し上限ではない**
    - `SocialWebScreenEngine` line 153、line 702–729。`Session.consultTimes` のメモリ内リングで、`TEXT_ONLY` / `ONE_IMAGE_PLUS_TEXT` / `MULTI_IMAGE_PLUS_TEXT` の相談判定のみを 120 回/時に制限し、超過時は `SILENT` にする。プロセス再起動・別インスタンスでリセットされ、実 API 呼び出し回数や予算ガードとは別物。ドキュメント上は「エンジン内相談回数上限」と明記する。
11. **未使用・孤立クラス（main）**
    - `engawa/app/src/main/java/dev/engawa/anim/ConstrainedSpring.java`: main Java 内から参照なし。
    - `engawa/app/src/main/java/dev/muse/plus/AudioVideoClock.java`: 本体から参照なし（`AudioVideoClockTest` のみ参照）。
    - 削除は今回の QA 範囲外（本体 Java 非編集）。Phase 20 以降のクリーンアップ候補。
12. **`SocialWebExperienceBridge.localReaction` / `promptHint` の安全境界**
    - 確認した範囲では `Rules.redact`、ハンドルの匿名化（`@[user]` / `@u-` ハッシュ）、広告・コメント・ナビの除外、`duplicateSuppressed` 時の記憶・発話抑制、`Phase19Flags` の release fail-closed（`BuildConfig.DEBUG` 必須）が実装されている。ただし PR #30 は main 未統合のため実機・統合テストは Phase 20 で再実施。

## 4. ローカル QA 結果（main 相当 `8e91f74`、オフライン）

### JVM / lint / build

実行コマンド（`engawa/`、JDK 17.0.20.1、`--offline --no-daemon`）:

```
.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac
```

- 結果: **BUILD SUCCESSFUL**（93 tasks executed、4m30s）
- JVM: **150 suites / 805 tests / 0 failures / 0 errors / 0 skipped**
- lint: **0 errors / 51 warnings**（UseSwitchCompatOrMaterialCode=15, DefaultLocale=13, SetTextI18n=12, ClickableViewAccessibility=5, ViewConstructor=4, RtlHardcoded=1, UseCompatLoadingForDrawables=1）
- `assembleDebug`: 成功（`app-debug.apk` 113,634,605 bytes）
- `assembleDebugAndroidTest`: 成功（`app-debug-androidTest.apk` 2,144,363 bytes）
- `compileReleaseJavaWithJavac`: 成功
- 予算対象の追加実行: `CoreProductP0RepairTest`, `Phase16EscalationBudgetTest`, `UsageBudgetTest`, `ApiCostGateTest` → **BUILD SUCCESSFUL**（20s）
- 注意: `testDebugUnitTest` 実行の副産物として `engawa/quality/phase16/` の 4 ファイル（evaluation_summary.json / experience_comparison.csv / experience_comparison.json / experience_summary.json）がテストにより書き換えられた。既存証跡を守るため HEAD から復元済み（コミット対象外）。
- 証跡: `quality/t3-parallel/agent3/logs/full-qa.log`、`logs/budget-tests.log`、`logs/fixture-build.log`、`jvm-summary.json`、`lint-summary.txt`、`build-summary.txt`。

### Android 15 隔離エミュレーター

`ANDROID_AVD_HOME=C:\Users\junca\AppData\Local\Temp\opencode\avd-t3qa`、専用 AVD `t3qa_api35`（API 35 / Android 15 / x86_64 / 320x640 / density 160 / RAM 2560MB）、ポート **5600**（既存 `emulator-5580` には未接触）。起動後にテスト完了時点で自前エミュレーターのみ停止。

- **フル計装（`-e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true`）:** **OK (114 tests) / Time: 345.016**、ユニーク **114 tests / 93 passed / 0 failed / 21 skipped**（`-4` は既存の opt-in soak/benchmark/eval・削除再起動テスト）。`Phase16MemorySchemaDeviceTest` **8/8**、`Phase16UnifiedDeviceTest` **4/4**、`Phase17DeviceTest` **6/6**、`Phase18CanonicalRuntimeDeviceTest` **3/3**、`Phase18SharedMemoryDeviceTest` **6/6**、`ScreenObservationTest` **4/4**、`StoreTest` **4/4**、`ApiUsageStoreTest` **7/7** 成功。
- **削除・再起動ペア（opt-in 引数でメソッド単位に個別実行）:** `Phase16DeletionRestartDeviceTest`（`phase16Kill=1`）phase1 `Process crashed`（期待どおりの halt）→ phase2 **OK (1 test)**（0.475s）、`Phase15DeletionRestartDeviceTest`（`phase15Kill=1`）phase1 crash → phase2 **OK (1 test)**（0.772s）、`Phase17DeletionRestartDeviceTest`（`phase17Kill=1`）phase1 crash → phase2 **OK (1 test)**（0.673s）。クラス一括実行では phase2 が同一プロセスで走り失敗するため、phase1 と phase2 は必ず別実行にする。
- 証跡: `logs/android-full-suite.log`、`logs/deletion-restart.log`、`android-summary.txt`。既存 `emulator-5580` は未操作、自前 `emulator-5600` は QA 後に停止済み。
- 未実施: 物理 Motorola edge 40、有料 API 実呼び出し（0 回）、`UpgradeFrom051Test` のローカル実行（CI `upgrade-from-051` で pass）。

### 予算契約の確認

- main のコード契約: `UsageBudget.DEFAULT_MONTHLY_BUDGET_CENTS=303`（165 JPY/USD で ¥499.95）、`UnifiedBudgetGuard.MONTHLY_CAP_MICRO_YEN=500×10^6`、`Ai.online` の `guardOn=deepseek` 常時 ON、`remainingFraction` が保留・未申告・前月繰越を正しく扱うことをコードと JVM テストで確認。
- 月 60 時間（2h/日×30日）は計画上の前提で、ガードは円建て予算のみを強制する。実 API 呼び出しは 0 回、実請求突合は未実施。
- Phase 19 の 120 回/時上限は PR #30 側のセッション内カウンタで、実 API 呼び出し回数ではない（main には未統合）。

## 5. Phase 20 統合計画（要約）

詳細は [T3_PARALLEL_DEVELOPMENT.md](../../T3_PARALLEL_DEVELOPMENT.md)。要点:

1. main `3a5ba66` から `integration/phase20-unified` を作成（オーナー承認後）。
2. PR #30 `6708c25` を rebase / cherry-pick で再適用。旧基点の merge はしない。
3. 9 競合は main の正本（v6 Store、`AutonomyHost` 単一経路、共有音響ゲート、テスト専用ソース分離）を優先して手動解消。
4. JDK 21 の `\b` 回帰を修正し、JDK 17 / 21 双方で `Phase19SocialWebTest` を確認。
5. `screen19` 記憶を `SharedExperienceMemory` 正本へ寄せるか互換レイヤーとして明示し、削除・同意撤回・検索をテスト。
6. Agent 3 が JVM / lint / build / Android 15 full suite / CI 3 ジョブを再検証。main へは push / merge しない。

## 6. 未解決事項

- [ ] PR #30 の JDK 21 修正と JDK 17/21 両方での再テスト（Agent 1）。
- [ ] Phase 20 ブランチ作成・9 競合の解消・PR #30 再適用（オーナー承認後）。
- [ ] `screen19` と v6 `SharedExperienceMemory` の記憶経路統一方針。
- [ ] `UnifiedMemoryLedger` と v6 `derived_memories` の重複整理方針。
- [ ] `Store.applyConsentScope` の削除失敗時挙動と再テスト。
- [ ] Phase 19 の 120 回/時上限を「実 API 上限」と誤記しないドキュメント整備。
- [ ] 物理 Motorola edge 40 実機 30 分以上、実 API 請求突合、人間評価、署名鍵登録・RC・公開（すべてオーナー判断待ち、未実施）。
