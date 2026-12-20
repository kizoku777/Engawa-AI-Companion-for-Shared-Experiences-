# Phase 16 Android 回帰 5 件 修正レポート（Issue #21 / CI run 50588679530）

- **ブランチ:** `feature/phase16-memory-reliability`
- **基点:** `main` @ `0aef4e9a86efe85d05f08396be54f376dc359e9d`（独立 worktree。`main` は未変更）
- **対象 CI:** GitHub Issue #21 / Engawa APK run `50588679530`（Android 15 全端末試験 59 passed / 5 failed / 10 skipped）
- **再現端末:** 専用 AVD `EngawaP7`（Android 15 / API 35、`emulator-5554`）。他担当のエミュレーターは使用・停止していない。
- **証拠:** 旧 Phase 17 ブランチの `phase16_evidence/regression_before.log` / `regression_after.log`（本統合ブランチには旧証跡ディレクトリを含めていません。正本記憶基盤での再計測は未実施）

## 1. 結果

| テスト | 修正前 | 修正後 |
| --- | --- | --- |
| `NarrativeTest.deletingAWorkRemovesDerivedRecordsAndTaggedMemories` | FAIL `expected:<1> but was:<0>` | PASS |
| `Phase11MemoryStage2DeviceTest.companionMemoryGroundingAbstentionAndShadowMetrics` | FAIL `abstention is stated without fabrication` | PASS |
| `StoreTest.savesMergesSearchesEditsExportsImportsAndDeletes` | FAIL `NoSuchElementException: No value present` | PASS |
| `StoreTest.sharedExperienceFromSameAppRanksFirst` | FAIL `AssertionError` | PASS |
| `StoreTest.disabledAndInferredMemoriesSurviveReopeningTheDatabase` | FAIL `NoSuchElementException: No value present` | PASS |
| 対象 3 クラス合計 | **7 passed / 5 failed（12 tests）** | **12 passed / 0 failed** |

- テストの削除・スキップ・期待値変更は一切していない。修正前後のログを生のまま保存した。
- 回帰修正の JVM 回帰テストを `Phase16MemoryFoundationTest` に追加（12 桁タイムスタンプ境界、abstention 文字列、保持スコア境界）。
- Phase 15 のプライバシー保護は維持: 適応監査プローブ **12/12 PASS**（旧 `phase16_evidence/privacy_probes_summary.json`）、`PrivacySanitizerTest` の合成ベクターは陽性 46/46・陰性 0 false positive（陰性ベクターは 28→30 件へ追加）。

## 2. 根本原因

### 2.1 Phase 15 コミットで日本語文字列が `?` に化けていた（1 件）

Phase 15 の `CompanionMemory.java` で、以下 2 箇所の日本語がリテラルの `?` に置換されていた（コミット `2dc02ad`、文字コード更新時の破損）:

- `promptContext` の棄権文: 正 `関連する記憶は見つからなかった（推測で補わない）` → 誤 `"????????????????????????"`
- `legacyPrompt` のラベル: 正 `利用者の記憶` / `Engawaの推測（未確認）` → 誤 `??????` / `Engawa????????`

`Phase11MemoryStage2DeviceTest` は棄権時に `見つからなかった` を含むことを検査するため失敗した。

**修正:** 上記 2 箇所を正しい日本語へ復元。`Phase16MemoryFoundationTest.abstentionStringsInCompanionMemoryAreNotCorrupted` でソース文字列を固定し再発を防止。

### 2.2 12 桁のタイムスタンプ風数字を My Number と誤検出（4 件）

Phase 15 の `PrivacySanitizer.MYNUMBER_CANDIDATE` は

```
(?<![0-9A-Za-z])(?<!\d[ \-])\d(?:[ \-]?\d){11}(?![0-9A-Za-z])(?![ \-]\d)
```

で、**日本語文字の直後に連結した 12 桁数字**（例: `再起動確認270289131307`）も My Number と判定していた。端末テストのマーカーは `System.nanoTime()` を日本語へ連結しており、エミュレーター起動後 100〜999 秒の区間では `nanoTime()` がちょうど 12 桁になる。このため:

- `Store.write` は `source != "user"` の行に `Rules.confidential` を適用するため、`source="ai"` のテスト行（`NarrativeTest` の `作品指定「…」` 行、`StoreTest.sharedExperience...` の 2 行、`StoreTest.disabledAndInferred...` の推測行）が **保存されず `-1`** になった。結果として `deleteWorkEntries` は 0 件、`related` は空、`rows` に推測行が無く `orElseThrow` になった。
- `Store.importMemories` は全 source を `Rules.redact` するため、エクスポートしたユーザー記憶の 12 桁マーカーが `[REDACTED_ID]` に置換され、再検索 `body.equals(marker + " ベクトル")` が一致せず `NoSuchElementException` になった。

**修正:** `MYNUMBER_CANDIDATE` の前後に Unicode の文字・数字・アンダースコア境界を追加し、単独トークンとしての 12 桁だけを My Number とする。

```
(?<![\p{L}\p{N}_])(?<![0-9A-Za-z])(?<!\d[ \-])\d(?:[ \-]?\d){11}(?![\p{L}\p{N}_])(?![0-9A-Za-z])(?![ \-]\d)
```

- `"123456789012"`、`"1234 5678 9012"`、全角 `１２３４－５６７８－９０１２` は引き続き検出する。
- `"再起動確認123456789012 勝利画面が出た"`、`"思い出123456789012 / com.fixture.game / 一緒に挑戦"` は安全（非検出・無変更）。
- カード・電話・メール・OTP・API キー・秘密割当の検出は変更していない。合成陰性ベクターに上記 2 件を追加し 30 件 0 false positive。

## 3. 変更ファイル

| ファイル | 変更 |
| --- | --- |
| `engawa/app/src/main/java/dev/muse/plus/CompanionMemory.java` | 破損した棄権文・ラベル 2 箇所を復元 |
| `engawa/app/src/main/java/dev/engawa/policy/PrivacySanitizer.java` | My Number 候補の Unicode トークン境界 |
| `engawa/app/src/test/resources/privacy/synthetic_vectors.json` | 日本語+12 桁の陰性ベクター 2 件追加 |
| `engawa/app/src/test/java/dev/muse/plus/Phase16MemoryFoundationTest.java` | 回帰防止 JVM テスト追加 |

## 4. 再現手順

```powershell
# 専用エミュレーターを起動した上で
cmd /c "gradlew.bat --offline --no-daemon --console=plain :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=dev.muse.plus.StoreTest,dev.muse.plus.NarrativeTest,dev.muse.plus.Phase11MemoryStage2DeviceTest"
```

詳細は `REPRODUCE.md`。修正前ログは 7 passed / 5 failed、修正後ログは 12 passed / 0 failed。
