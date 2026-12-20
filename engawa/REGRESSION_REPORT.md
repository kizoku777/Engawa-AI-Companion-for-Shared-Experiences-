# REGRESSION_REPORT — Phase 17 最終統合・キャラクター体験品質保証（2026-12-20）

- **対象ブランチ:** `integration/unified-engawa-experience`（最新 `origin/main` `2c83d36` マージ済み、`PR #23` 更新候補）
- **マージ基点:** `origin/main` = `2c83d36`（Phase 15.1 品質修復 PR #22 マージ済み）＋ PR #23 `6300176`
- **検証環境:** Windows 11 / JDK 17 / Android SDK 35 / Gradle Wrapper 8.10.2（`--offline --no-daemon --max-workers=2`）、自前専用 Android 15 エミュレーター `EngawaUnifiedQA`（Pixel 6 `1080×2400`, API 35, `default/x86_64`, `emulator-5598`）。他担当エミュレーター（`emulator-5580`, `emulator-5596`）および他 worktree へは一切干渉していない。
- **制約遵守:** GPU 学習なし、有料 API 呼び出し **0 回**、`main` 直接 push なし、force push なし、公開リリースなし、実験フラグ既定 OFF 維持、品質凍結（`QUALITY_FREEZE.md`）未解除、既存原画無変更、既存テスト削除・skip・緩和なし。

---

## 1. Phase 17 サマリー（実測結果）

| 検証項目 | コマンド / 条件 | 結果 | 証跡 |
|---|---|---|---|
| **最新 `origin/main` 統合** | `git merge origin/main` (`2c83d36`) | 競合 5 件解消（`CompanionMemory`, `README.md`, `README.en.md`, `PROGRESS.md`, `RESEARCH_STATE.json`）。Phase 15.1 プライバシー修復＋カード境界再走査修正を完全保持。 | git history |
| **JVM 単体テスト** | `.\gradlew.bat --offline --no-daemon --max-workers=2 :app:testDebugUnitTest` | **142 suites / 763 tests / 0 failures / 0 errors / 0 skipped** | `engawa/quality/phase17/gradle_jvm_lint_release.txt` |
| **Android Lint** | `:app:lintDebug` | **0 errors / 51 warnings** | `engawa/quality/phase17/gradle_jvm_lint_release.txt` |
| **Release Java コンパイル** | `:app:compileReleaseJavaWithJavac` | **BUILD SUCCESSFUL**（リリース署名 APK は未作成） | `engawa/quality/phase17/gradle_jvm_lint_release.txt` |
| **候補 Debug APK** | `:app:assembleDebug` | `engawa-0.6.0-dev-phase17-debug.apk` **115,471,426 bytes**, SHA-256 `302920bec4d5726cb09f23037c98c5947dae2e7006b3813f5e51772d6803b785`（>100 MiB のためローカル保存・gitignore） | `engawa/quality/unified/candidate/SHA256SUMS.txt` |
| **AndroidTest APK** | `:app:assembleDebugAndroidTest` | `engawa-0.6.0-dev-phase17-androidTest.apk` SHA-256 `bb534aff03a399ebf437e7fe79aa02da53184b69683208acd985c58dbb02470d` | `engawa/quality/unified/candidate/SHA256SUMS.txt` |
| **Screen Fixture APK** | `tests/screen-fixture` UTF-8 + API 35 修正ビルド | `MuseFixture-debug.apk` **22,461 bytes**, SHA-256 `c32962fa1d20cb89c595dc2bd9b85314875d91bf25f8ea133bd50bec6f81fbcd` | `engawa/quality/unified/candidate/SHA256SUMS.txt` |
| **失敗回帰の根本修正 (`UNI-OPEN-13`)** | `ScreenObservationTest` (`-e rebindFixtureService true`) | **`OK (4 tests)`**（41.924 s、`oneTapSeesReaderAndConversationOperatesIt` 含む全 4 件成功、テスト本体無変更） | §2 |
| **Android 15 全回帰テスト** | `-e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true` | **`OK (81 tests)`**（409.331 s、**0 failures**、69 passed / 0 failed / 12 既存 opt-in skipped） | `engawa/quality/phase17/android15_full_regression.txt` |
| **実 Android 15 Canvas 検証** | `Phase17AndroidCanvasVerificationDeviceTest` (`-e engawaPhase17Demos true`) | **`OK (3 tests)`**（23.062 s、Android 固有不具合 3 件発見・修正・Before/After 目視確認＋5 場面デモ 450 フレーム） | [ANDROID_CANVAS_VERIFICATION.md](ANDROID_CANVAS_VERIFICATION.md) |
| **UX 再撮影・回帰** | `UxAfterCaptureAndRegressionDeviceTest` | **`OK (1 test)`**（106.38 s、30 画面再撮影・目視確認） | [UX_QUALITY_REPORT.md](UX_QUALITY_REPORT.md) |
| **30 分実時間 Android 15 連続稼働** | `Phase17AndroidCanvasVerificationDeviceTest#soakRealAndroidCanvasStability` | [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) に実測値を記載 | `engawa/quality/phase17/phase17_soak_metrics.json` |
| **Phase 15.1 証跡（保持）** | `engawa/quality/phase15_1/after/` | Privacy probes **12/12**、Fault probes **25/25**、Kill/Restart OK、0.5.1 移行試験鍵経路 OK、31 分連続稼働 OK | `engawa/quality/phase15_1/after/` |

---

## 2. `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt`（`UNI-OPEN-13`）の根本原因と修正

PR #23 で未解決だった `UNI-OPEN-13` を Android 15 エミュレーター（`emulator-5598`）で再現し、`uiautomator dump` および画面キャプチャの実視確認により **2 つの根本原因** を特定・修正しました（`ScreenObservationTest.java` 自体は 1 行も変更していません）。

1. **Windows ビルド時の UTF-8 指定欠落（`engawa/tests/screen-fixture/build.gradle`）:**
   - `engawa/app/build.gradle` は `options.encoding = 'UTF-8'` を設定していたが、`engawa/tests/screen-fixture/build.gradle` に同設定がなく、日本語 Windows 環境（既定 MS932）でビルドした `MuseFixture-debug.apk` の `"ガウスの法則..."` / `"次のページ"` が文字化けしていた。
   - **修正:** `tasks.withType(JavaCompile).configureEach { options.encoding = 'UTF-8' }` および Java 17 互換オプションを追加。
2. **Android 15（API 35）edge-to-edge による教材テキスト・ボタンの ActionBar 裏完全遮蔽（`engawa/tests/screen-fixture/src/main/java/dev/muse/fixture/Reader.java`）:**
   - `Reader.java` の `film=true` 分岐（38 行目）はコミット `53d9054a` で `125 * density` の上余白を入れていたが、`controls=true` 分岐（75–87 行目）は上余白 0・`setFitsSystemWindows(true)` 未設定のままだった。
   - Pixel 6（`density=2.625`, API 35 edge-to-edge）ではステータスバー＋ActionBar が `y=0..275 px` を占めるため、`lesson`（`[0,0][1080,108]`）と `next` ボタン（`[0,108][1080,234]`）が **100% 黒い ActionBar の裏に隠れ**、`AccessibilityNodeInfo.isVisibleToUser() == false` かつ ML Kit OCR でも `"ガウス"` が一切映らない状態になっていた。その結果 `Ai.mock` が `wait`（14 tokens）を返し、以降は `STATIC` 判定のため 35 秒タイムアウトしていた。
   - **修正:** `controls=true` 分岐の `column` に `setFitsSystemWindows(true)` と `topPad = (int)(125 * density)` を設定。
- **修正後の検証:** `ScreenObservationTest` 単独実行 **`OK (4 tests)`**（41.924 s）、全 Android 15 回帰実行 **`OK (81 tests)`**（409.331 s、0 failures）で完全解消を確認。

---

## 3. Android 15 全回帰内訳（`emulator-5598`、`OK (81 tests)`）

`-e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true` 実行ログ（`engawa/quality/phase17/android15_full_regression.txt`）:

- **通過した主要スイート（0 failures）:**
  - `ActivityTest` (2), `AdaptiveTurboDeviceTest` (1), `AiTest` (2), `ApiUsageStoreTest` (7), `AutonomyDeviceParityTest` (1), `CharacterPackTest` (4), `ConsentDeviceTest` (1), `DailyLifeTest` (3), `EmbodiedBodyDeviceTest` (3), `FlashPolicyTest` (1), `LongRunTest` (1: 1,440 steps mean 10.95 ms / p95 21.37 ms / PSS 172.6→173.4 MB), `MoodTest` (1), `NarrativeTest` (4: 5,000-row FTS + 20,000-row long-tail 30/30 found), `OverlayTest` (1), `PerceptionTest` (2), `PerceptionTimingDeviceTest` (1), `Phase9DeviceTest` (1), `Phase10AutonomousDeviceTest` (1), `Phase10LongHorizonDeviceTest` (1), `Phase10MemoryDeviceTest` (3), `Phase10PersonalityDeviceTest` (1), `Phase11MemoryStage2DeviceTest` (4), `Phase12PersonalCompanionDeviceTest` (3), `Phase13CognitiveCompanionDeviceTest` (2), `Phase14DeviceTest` (3), `Phase17AndroidCanvasVerificationDeviceTest` (1 + 2 opt-in 単独実行済み), `PlaybackTest` (1), **`ScreenObservationTest` (4/4)**, `StopGateDeviceTest` (1), `StoreTest` (4), `UnifiedStoreDeviceTest` (3), `UxAfterCaptureAndRegressionDeviceTest` (1).
- **既存 opt-in スキップ（変更なし）:** `AsrRealDecodeDeviceTest`, `CoViewingProductDeviceTest`, `ContinuousSoakTest`, `Phase10EndToEndTrialDeviceTest`, `Phase15DeletionRestartDeviceTest`, `SileroVadDeviceTest`, `WalkTest`, および `Phase17AndroidCanvasVerificationDeviceTest` の opt-in 2 件（単独で実実行済み）。

---

## 4. 旧版（0.5.1）移行・プライバシー・障害耐性の保持確認

- **プライバシー（Phase 15.1 修正保持）:** `PrivacySanitizer.java` は Phase 15.1 の MyNumber 誤検出修正（`QR-01`）と PR #23 の `addCardFindings` 境界再走査修正（`UNI-FIX-02`）を両方保持。`CompanionMemory.java` の UTF-8 日本語定数（`QR-02`）も保持。`Phase15PrivacyIntegrationTest` (6), `Phase15ApiReliabilityContractTest` (4), `UnifiedPerceptionIntegrationTest` (5), `UnifiedMemoryIntegrationTest` (6), `UnifiedStoreDeviceTest` (3), `ConsentDeviceTest` (1), `StoreTest` (4) 全通過。Phase 15.1 独立プローブ 12/12・fault probes 25/25 証跡も `engawa/quality/phase15_1/after/` に維持。
- **0.5.1 からの移行:** スキーマは v5 維持（新規統合データは `narrative` テーブルの JSON のみ）。Phase 15.1 の一時試験鍵による 0.5.1 上書き移行・JSON 6 件移行・別鍵拒否証跡（`engawa/quality/phase15_1/after/upgrade-check.log`）を継承。継続リリース署名鍵での本番更新はオーナーの署名鍵登録待ち（`SIGNING.md`）。

---

## 5. 未検証項目（実測と明確に分離）

1. **物理 Motorola edge 40 実機:** 未接続のため未実施（実 GPU 描画 FPS、発熱、電池消費、実マイク/AEC、実ゲーム/YouTube/DRM/IME 共存）。
2. **実 DeepSeek API:** 制約により 0 回（モック・価格表推定のみ）。
3. **人間による主観評価:** 0 名・未実施。
4. **継続リリース署名 APK・`main` マージ・公開リリース:** オーナー判断および署名 Secrets 登録待ち。
