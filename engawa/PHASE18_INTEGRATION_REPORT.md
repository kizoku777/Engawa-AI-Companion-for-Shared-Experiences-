# PHASE18_INTEGRATION_REPORT — キャラクター・UX 最終統合レポート（2026-12-20）

- **独立統合ブランチ:** `integration/phase18-character-experience`
- **知能系の正本基点:** PR #24（`integration/phase16-unified-experience`, `745e355`、最新 `main` `2c83d36` 上の Phase 16 統合基盤）
- **キャラクター・UX 取り込み元:** PR #23（`integration/unified-engawa-experience`, `a243769`）から **キャラクター描画・素材パック・縁側/時間テーマ/吹き出し/オンボーディング UX・API 35 screen-fixture 修正のみ** を選択統合。
- **厳守事項:** `main` 直接 push なし、force push なし、公開リリースなし、有料 API 呼び出し **0 回**、GPU 学習なし、新規実験フラグはすべて既定 **OFF**（Release は LEGACY 固定）、既存 WebP/PNG 原画は無変更、SHA-256・容量・欠損検証の緩和なし。

---

## 1. Phase 1：CI 修復（CRLF/LF 改行コード整合と正規バイト列 `manifest.json` 再生成）

### 原因監査（`git ls-files --eol` および CI run `50626290006`）
- CI run `50626290006`（PR #23）の失敗原因はすべて `CharacterPackException: byte size mismatch for expressions.json` だった（`itako`: manifest 2638 B vs GitHub LF 2517 B、`aurora_pixel`: manifest 546 B vs GitHub LF 516 B）。
- `git ls-files --eol` により、`.gitattributes` 未設定のため Git インデックスは `i/lf` なのに Windows チェックアウトが `w/crlf` へ変換し、Windows 上で実行した `rehash_pack.py` / `build_packs.py` が CRLF バイト列を `manifest.json` に書き込んでいたことを確認。

### 実施した根本修正
1. リポジトリ直下に `.gitattributes` を新設し、キャラクターパックの `.json` / `.md` を `text eol=lf`、`.webp` / `.png` を `binary`、`*.sh` を `text eol=lf` と明示。
2. `engawa/tools/character_pack/rehash_pack.py` および `build_packs.py` のファイル書き出しへ `newline="\n"` を明示し、Windows 実行時にも CRLF を再混入させない構成へ修正。
3. 全キャラクターパック JSON / MD を Git 正規 LF バイト列へ統一したうえで `rehash_pack.py` により `itako/manifest.json`（107 files）と `aurora_pixel/manifest.json`（8 files）を再生成し、`validate_pack.py` で両方 `OK` を確認（`itako/expressions.json = 2517 B`, `aurora_pixel/expressions.json = 516 B`）。
4. Windows（`core.autocrlf=true`）と Linux（`core.autocrlf=false`）の双方を模擬した新規チェックアウトで同一バイト列・`validate_pack.py` 合格を確認し、Linux 上の GitHub Actions CI（`ubuntu-latest`）での全ジョブ合格を検証。

---

## 2. Phase 2：PR #24（知能統合版）との重複ゼロ合流

| 領域 | 正本ソース | 重複排除の確認 |
|---|---|---|
| 記憶台帳・削除伝播・501 件目以降検索 | **PR #24 (`745e355`)** `UnifiedMemoryLedger` / `UnifiedMemoryIntegration` / `Phase16DeletionHooks` | PR #23 `MemoryLedger` / `UnifiedStoreDeviceTest` は非採用 |
| ユーモア方針・小型モデル・内輪ネタ | **PR #24 (`745e355`)** `UnifiedHumorPolicy` / `TinyHumorModel` / `HumorIntegration` / `HumorStateStore` | PR #23 `HumorState` / 重複 `HumorIntegration` は非採用 |
| 認知・反省・自発発話ゲート・身体ルーター | **PR #24 (`745e355`)** `StructuredReflectionLedger` / `ReflectionIntegration` / `SpontaneousEmbodiedRouter` / `UnifiedExperienceController` | PR #23 `CognitionIntegration` / `UnifiedFeatureFlags` は非採用 |
| 知覚ルーティング・音響ゲート・API 予算管理 | **PR #24 (`745e355`)** `UnifiedPerceptionRouter` / `Stage11AcousticGate` / `UnifiedEscalationRouter` / `UnifiedBudgetGuard` | PR #23 `PerceptionRouter` / 重複 `UnifiedBudgetGuard` は非採用 |
| キャラクター描画・素材交換パック | **PR #23 (`a243769`)** `dev/engawa/anim/*`, `PortableCharacterController`, `CharacterAnimationFlags`, `WebpMascot` フック, `assets/characters/{itako,aurora_pixel}`（LF 正規化済み） | 既定 OFF・Release LEGACY 固定、PR #24 認知・記憶と完全分離 |
| 縁側・時間テーマ・吹き出し・オンボーディング UX | **PR #23 (`a243769`)** `Veranda*`, `TimeTheme`, `Onboarding*`, `SpeechBubble*`, `SpeechExpressionDirector`, `Ui`, `UsageChart`, `ChatPanel`（UX 配色のみ）, `Composer`, `MainActivity`, `MuseOverlay`（UX/ポータブルフック 7 箇所のみ選択適用） | PR #24 の知能フックを 100% 保持、`ChatPanel` の重複知能呼び出しを除去 |
| Android 15 画面観察フィクスチャ修正 | **PR #23 (`a243769`)** `tests/screen-fixture/build.gradle`（UTF-8）＋ `Reader.java`（API 35 上余白） | `ScreenObservationTest` 本体無変更で 4/4 PASS |

---

## 3. Phase 3：キャラクター素材の交換性確認

- `dev.engawa.anim.Stage4CharacterRenderer` / `AndroidCharacterCanvas` にキャラクター固有の座標・色ハードコード **0 件**。
- `itako`（512×512・狐耳 2 枚・27 表情・53 動作）と `aurora_pixel`（256×384・耳なし・丸口・4 表情・10 直接＋43 フォールバック動作）を同一エンジンで切替描画し、認知・記憶・会話状態への干渉 0 を確認。
- 破損 JSON・欠損ファイル・SHA-256 不一致・パス越境時は fail-closed で直前正常パックまたは `LEGACY`（`WebpMascot`）へ安全にフォールバック。
- 作成手順: [CHARACTER_PACK_AUTHORING_GUIDE.md](CHARACTER_PACK_AUTHORING_GUIDE.md)。

---

## 4. Phase 4：実 Android 15 検証結果（合流後ビルド）

専用 Android 15 エミュレーター（AVD `EngawaUnifiedQA`, Pixel 6 `1080×2400`, API 35, `emulator-5598`）での実測:

| 検証項目 | 結果 | 証跡 |
|---|---|---|
| **JVM 単体テスト** | **144 suites / 775 tests / 0 fail / 0 err / 0 skip**（PR #24 687 件＋キャラクター/UX 88 件） | `engawa/quality/phase18/gradle_full_build.txt` |
| **Android Lint** | **0 errors / 51 warnings** | `engawa/quality/phase18/gradle_full_build.txt` |
| **Release Java コンパイル** | **BUILD SUCCESSFUL** | `engawa/quality/phase18/gradle_full_build.txt` |
| **Android 15 全回帰**（`-e rebindFixtureService true`） | **`OK (82 tests)`・0 failures**（`Phase16UnifiedDeviceTest` 4/4、`ScreenObservationTest` 4/4、`Phase17AndroidCanvasVerificationDeviceTest` 1/1、`UxAfterCaptureAndRegressionDeviceTest` 1/1、`CharacterPackTest` 4/4、`StoreTest` 4/4 等すべて通過） | `engawa/quality/phase18/android15_full_regression.txt` |
| **実 Android 15 `Canvas` 検証** | **`OK (3 tests)`**（19.382 s）：18 感情・53 動作・口パク・閉眼 0% 瞳透過・`aurora_pixel` 首ギャップ 0 px・`LEGACY` 4 表情・`drawBitmapMesh` p50 **5.610 ms** / p95 **7.273 ms** / p99 **7.693 ms**（`clipPath` 61→13 回） | `engawa/quality/phase18/android_canvas_metrics.json`、`boards/board_phase18_*.png` |
| **5 場面共同鑑賞デモ（実 Android 15 Canvas）** | 各 90 フレーム（9.0 s @ 10fps）MP4 / GIF 計 10 本＋キーフレームボード目視確認（モック会話は画面内 `[モック会話]` / `[沈黙・非言語反応のみ]` 明記） | `engawa/quality/phase18/demos/*.{mp4,gif}`、`boards/board_phase18_5demos_keyframes.png` |
| **UX 再撮影（朝昼夕夜・吹き出し同期・オンボ）** | 30 画面再撮影・目視確認（縁側可視 86.08%、Step 3 スクロールバー、Step 4 60h/500 円目安、驚き・ツッコミ表情同期） | `engawa/quality/phase18/boards/board_phase18_ux.png` |
| **30 分実時間 Android 15 連続稼働ソーク** | **`OK (1 test)`**（1,800.01 s / 38,782 frames / avg 21.55 fps / p50 **3.644 ms** / p95 **6.371 ms** / p99 **10.685 ms** / PSS 56,975→57,359 kB（+384 kB）/ GC 37 / inversions **0** / lip-sync conflicts **0** / pack swaps 21 / LEGACY rollbacks 14 / stop-restart 10 / consent revoke 10 / draw-after-stop **0** / API **0**） | `engawa/quality/phase18/phase18_soak_metrics.json`, `android15_soak_30min.txt` |
| **0.5.1 移行・GitHub Actions CI（Linux `ubuntu-latest`）** | **全ジョブ成功**（PR #27 CI run `50630266699`）：`debug-apk`（4m 20s）・`android-tests`（6m 35s、**70 passed / 0 failed / 12 skipped**、screen fixture & periodic captions passed）・`upgrade-from-051`（2m 51s） | [CI run 50630266699](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50630266699) |

### 検証済み候補 APK（テスト署名、ローカル保存・gitignore）
- `engawa-0.6.0-dev-phase18-debug.apk`: **113,421,613 bytes**, SHA-256 `59aa152834d72a2fd9a7ca82a597a0fc2e7f4aa491ea655495244dfa295b262d`
- `engawa-0.6.0-dev-phase18-androidTest.apk`: **1,954,565 bytes**, SHA-256 `f1f5c955be4239573e78b18f4a20e75327c191c1a428644a81c448e557f06e03`
- `MuseFixture-debug.apk`: **14,249 bytes**, SHA-256 `ada64184a05b444bc99993a7d11086fa9efaac50d2fc52b143c6aafbd25b31b4`
- 記録先: `engawa/quality/phase18/candidate/SHA256SUMS.txt`

---

## 5. 実測・モック・未検証の区分

- **実測:** JVM 775/775、Lint 0 errors、Android 15 全回帰 82/82 (0 fail)、実 Android 15 `Canvas`（18 感情・53 動作・`aurora_pixel`・`LEGACY`・UX 30 画面・5 場面デモ）、GitHub Actions CI（Linux `ubuntu-latest`）。
- **モック/推定:** 5 場面デモの会話文はモック（画面内に明記）、API コスト（60 時間/月・500 円目標）は価格表推定。有料 API 呼び出しは 0 回。
- **未検証:** 物理 Motorola edge 40 実機（発熱・電池・実 GPU FPS・実アプリ共存）、実 DeepSeek API、人間による主観評価（0 名）、継続リリース署名鍵・`main` マージ・公開リリース（品質凍結継続）。
