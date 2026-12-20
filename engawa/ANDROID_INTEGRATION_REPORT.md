# Android Integration Report — Phase 19 Social & Web Screen Understanding

対象ブランチ: `integration/phase19-social-web-understanding`（基点 `11cde2a`）。詳細は `PHASE19_INTEGRATION_REPORT.md` / `SCREEN_UNDERSTANDING_REPORT.md` / `REGRESSION_REPORT.md`。

## 1. 変更ファイル（製品コード）

| ファイル | 変更 |
|---|---|
| `app/src/main/java/dev/muse/plus/Phase19Flags.java`（新規） | デバッグ限定 `LEGACY`（既定）/ `SHADOW` / `EXPLICIT_OPT_IN`、数値のみの shadow カウンタ |
| `app/src/main/java/dev/muse/plus/SocialWebScreenEngine.java`（新規） | Stage 2 C 構成 + Stage 14 ルールの純 Java 画面理解。AX/OCR/タイトル/URL/レイアウト/言語/役割/主張根拠/読了・視聴範囲/スレッド/重複/相談/欠損/注入/PII 匿名化 |
| `app/src/main/java/dev/muse/plus/SocialWebExperienceBridge.java`（新規） | `ScreenAccess.Frame`→入力変換、プロンプトヒント、根拠付きローカル発話、記憶要約、既存 Store v5 + `UnifiedMemoryLedger` 保存 |
| `app/src/main/java/dev/muse/plus/ScreenAccess.java` | `AxNode`/`OcrLine`/`Layout` を追加。既存 `Frame` コンストラクタ互換。既存可視ノード + 既存 ML Kit OCR から構造化情報を追加取得（新規 OCR/ASR なし、パスワード/フォーカス編集欄 fail-closed、URL 候補は address-bar 状の非パスワードノードのみ・query 除去・redact） |
| `app/src/main/java/dev/muse/plus/UnifiedPerceptionRouter.java` | `Input.phase19(mode, structured)`、`Role` 追加値、`Plan` に `phase19Mode`/`socialWeb`/`socialWebActive` 追加。LEGACY は従来と同一、SHADOW は診断のみ、ON はエンジン結果を反映し相談ポリシーで cloud flags を制限 |
| `app/src/main/java/dev/muse/plus/UnifiedExperienceController.java` | Phase19 ON のローカル根拠付き発話（`screen_understanding`）、DEVICE_ONLY/SILENT の API 呼び出し禁止、重複時は SILENT_EMBODIED も抑制 |
| `app/src/main/java/dev/muse/plus/MuseOverlay.java` | レガシー/モック経路の `unifiedExperienceStep` 接続 + `phase19AfterDecision`（記憶保存・trace）、SHADOW プローブ、自律 v3 経路 `rememberFrame` のヒント追記・記憶保存、`debugReport` の `画面理解19` 行、`resetScene` リセット |
| `app/src/main/java/dev/muse/plus/Store.java` | `withdrawNarrativeConsent` の narrativeMemory スコープに、`source=screen19` の画面観察記憶の削除と既存 `UnifiedMemoryLedger` / `Phase16DeletionHooks` への tombstone 伝播を追加（schema v5 不変、他 source の記憶・narrative 挙動は不変） |

- 新規 Gradle 依存: **なし**。新規 DB テーブル/schema 変更: **なし**（Store v5 のまま）。新規通常設定 UI: **なし**。
- Phase 17（schema v6 / 共有体験記憶 / 人格）と Phase 18（描画/UX）のファイルは未変更。

## 2. 実行経路（実製品コード）

1. `MuseOverlay.observeScreen` → `ScreenAccess.capture`（既存 AX + 既存 ML Kit OCR → `Frame.layout`）
2. `MuseOverlay.evaluate`（レガシー/モック）または `rememberFrame`（自律 v3）
3. ON（debug 明示オプトイン）: `UnifiedPerceptionRouter.plan` → `SocialWebScreenEngine.observe` → `UnifiedExperienceController.step`
   - `SpontaneousEmbodiedRouter`（既存 `SpontaneousSpeechGate` + `EmbodiedBody`）→ SPEAK / SILENT_EMBODIED / IGNORE
   - SPEAK かつローカル根拠発話あり → `screen_understanding` として `MuseOverlay.sayFromMemory` で表示
   - DEVICE_ONLY/SILENT → `UnifiedEscalationRouter` が API 可でも抑止。TEXT_ONLY/ONE_IMAGE のみ既存 consent/budget/tier ゲート内で相談可
   - `SocialWebExperienceBridge.remember` → 既存 `entries(kind=memory, source=screen19)` + `UnifiedMemoryLedger` 派生（`source_ids=[entry:<id>]`）
   - `Store.delete` / `deleteWorkEntries` / `clearAll` / `withdrawNarrativeConsent` で既存削除連鎖
4. SHADOW: `phase19ShadowProbe`（レガシー経路）/ `phase19AutonomousObservation`（自律経路）が `UnifiedPerceptionRouter` を SHADOW で呼び、数値カウンタのみ更新。記憶・表示・決定・API は不変。
5. LEGACY（既定）: フラグ未設定で即 return。既存 Phase 16/15 経路と同一。

## 3. テスト・証跡

- JVM: **132 suites / 697 tests / 0 failures / 0 errors / 0 skipped**（`Phase19SocialWebTest` 10/10 を含む、既存テスト削除・緩和なし）。lint **0 errors / 40 warnings**、`assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac` 成功。
- debug APK: **111,204,811 bytes**, SHA-256 `28a66b4fc8b0b3e2f236c3adc1f9dd59404fd79ca874cdaf18b87eaee196f95e`（debug/test 署名候補、リリース署名ではない）。APK 706 entries、禁止研究/テストエントリ 0、新規モデル/OCR/ASR なし。
- Android 15 専用 AVD（`EngawaP19`、generic profile 320x640 mdpi、`emulator-5598`）: 全回帰 **80 tests / 70 passed / 0 failed / 10 skipped**（既存オプトイン、222.7 秒）。`Phase19SocialWebDeviceTest` **2/2 pass**（実 Store v5 永続化/重複/削除/同意撤回/全消去、実 `MuseOverlay` モック経路の ON 保存/表示経路・trace と SHADOW 書込みゼロ）+ 既存端末回帰。
- 0.5.1 移行（`tools/phase19/run_upgrade_check.ps1`、使い捨て鍵）: **UPGRADE_CHECK_PASS**（別鍵拒否・同一鍵上書き `updatedOver051`・強制停止後 `restartedAfterForceStop`・新規インストール + JSON インポート `reinstalledAndImported051Export`）。kill/再起動: phase1 急断 → phase2 `OK (1 test)`。30 分連続稼働: **OK (1 test)**（内部 31.0 分・620 frames・620 decisions・actualApiCalls=0・engineMeanMs=2.3758・PSS 35,988→37,601 kB、証跡 `quality/phase19/after/soak-*`）。
- 評価: `engawa/quality/phase19/`（`SCORECARD.csv`, `scorecard.json`, `legacy_vs_phase19.json`, `DATASET_MANIFEST.json`, `EXPERIENCE_COMPARISON.generated.json`）と `engawa/quality/phase19/after/`（全検証ログ）。
- 再現: `REPRODUCE.md` の Phase 19 節、`engawa/tools/phase19/build_screen_eval_fixture.py`、`engawa/tools/phase19/run_upgrade_check.ps1`。

## 4. 未検証・ゲート

物理 Motorola edge 40 実機、ネイティブ X/YouTube アプリ画面、実 ML Kit OCR 行の精度、実 ASR/再生音、人間評価、実 DeepSeek API、90% 受入（X 83.57% / YouTube 89.93% のプロキシ結果が未達）、Phase 17/18 合流後の再配線、署名・main 統合・公開・既定 ON は未実施またはオーナー判断待ち。
