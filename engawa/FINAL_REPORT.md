# FINAL_REPORT — Engawa Phase 17 最終統合・キャラクター体験品質保証（2026-12-20）

- **対象ブランチ / PR:** `integration/unified-engawa-experience`（PR #23、最新 `origin/main` `2c83d36` マージ済み）
- **目的:** PR #23 を `main` へ安全に統合可能な品質へ仕上げるため、最新 `main` 競合解消、未解決回帰 `ScreenObservationTest`（`UNI-OPEN-13`）の根本修正、**実 Android 15 `Canvas` でのキャラクター描画検証**、キャラクター素材交換の汎用化、UX 最終調整、5 場面共同鑑賞デモ動画、30 分実時間 Android 15 連続稼働試験を完遂する。
- **厳守事項:** GPU 学習 0、有料 API 呼び出し **0 回**、`main` 直接 push なし、force push なし、公開リリースなし、実験フラグの既定有効化なし、`QUALITY_FREEZE.md` 解除なし、既存原画無変更、既存テスト削除・skip・緩和なし、他担当 worktree・エミュレーター（`emulator-5580`, `emulator-5596`）への干渉なし。

---

## 1. Phase 0–7 完了サマリー

| Phase | 実施内容 | 結果・実測証跡 |
|---|---|---|
| **Phase 0（現状確認）** | 独立 worktree `engawa-phase17-worktree` を作成し、`origin/main` (`2c83d36`)・PR #23 (`6300176`)・`QUALITY_FREEZE.md`・既存レポートを監査。専用 Android 15 AVD `EngawaUnifiedQA` (`emulator-5598`) を単独起動。 | 完了 |
| **Phase 1（統合候補の回帰修復）** | `origin/main` (`2c83d36`, Phase 15.1 PR #22) をマージし 5 件の競合を解消（プライバシー修正＋カード境界再走査を完全保持）。`ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt` の 2 原因（`screen-fixture/build.gradle` UTF-8 欠落＋`Reader.java` `controls=true` の Android 15 ActionBar 裏完全遮蔽）を特定・修正（テスト本体無変更）。 | `ScreenObservationTest` **4/4 PASS**、Android 15 全回帰 **`OK (81 tests)`・0 failures**、JVM **142 suites / 763 tests / 0 fail** |
| **Phase 2（Android 実 Canvas 描画検証）** | `Phase17AndroidCanvasVerificationDeviceTest` を新設し、Android 15 実 `Canvas` で `itako`（18 感情＋53 動作＋口パク）・`aurora_pixel`（7 ポーズ・首ギャップ 0 px）・`LEGACY`（4 表情）を描画・目視確認。初回実描画の目視検査で **Java2D では出なかった Android 固有不具合 3 件**（閉眼時 `Paint.setShader` アルファ透過貫通・`drawBitmapMesh` 非均等 UV・耳消去スリット）を発見・修正し Before/After を目視実証。 | `Phase17AndroidCanvasVerificationDeviceTest` **`OK (3 tests)`**、P0 6 件すべて実 Android 15 Canvas 解消、p50 **5.183 ms** / p99 **6.806 ms**（[ANDROID_CANVAS_VERIFICATION.md](ANDROID_CANVAS_VERIFICATION.md)） |
| **Phase 3（キャラクター素材交換の汎用化）** | 共通エンジンに座標・色ハードコード 0 件、認知・記憶・会話と完全分離、`itako`（512×512 狐耳あり）↔ `aurora_pixel`（256×384 耳なし）の交換＋SHA-256 整合性検証・自動フォールバックを実証。新規キャラクター追加ガイドを作成。 | [CHARACTER_PACK_COMPATIBILITY_REPORT.md](CHARACTER_PACK_COMPATIBILITY_REPORT.md) / [CHARACTER_PACK_AUTHORING_GUIDE.md](CHARACTER_PACK_AUTHORING_GUIDE.md) |
| **Phase 4（UX 最終調整）** | 既存縁側デザインを維持しつつ、初回起動 Step 3/5 スクロールバー＋下余白＋改行調整、Step 4 日次/月次ラベル＋「月 60 時間・500 円/月目標」換算目安、`Veranda` の驚き・ツッコミ吹き出しと表情の同期を実装し Android 15 で 30 画面再撮影・目視確認。通常設定項目増減 0。 | `UxAfterCaptureAndRegressionDeviceTest` **`OK (1 test)`**（[UX_QUALITY_REPORT.md](UX_QUALITY_REPORT.md)） |
| **Phase 5（共同体験デモ 5 場面）** | ゲーム逆転勝利とツッコミ、アニメ・YouTube 共同鑑賞、X 面白い投稿反応、ネットサーフィン考察・関連記憶、勉強中の静かな見守り（100% 無言）を実 Android 15 Canvas で各 90 フレーム（9.0 秒）描画し、MP4 / GIF とキーフレームボードを作成・目視確認。モック会話は画面内に `[モック会話]` / `[沈黙・非言語反応のみ]` を明記。 | `engawa/quality/phase17/demos/*.{mp4,gif}`（計 10 ファイル）＋`board_android15_5demos_keyframes.png` |
| **Phase 6（性能・30 分安定性）** | 専用 Android 15 エミュレーター `emulator-5598` で **30 分実時間（1,800.01 s / 52,074 フレーム）** 連続 Canvas 稼働を実施。`avg_fps=28.93`, p50 **4.319 ms** / p95 **7.724 ms** / p99 **13.241 ms**, PSS **57.2→58.5 MiB**, GC 49 回, メッシュ反転 **0**, パック交換 28 回, LEGACY 往復 19 回, 停止/同意撤回/再起動 14 回（停止後描画 **0**）。初回フレーム/`resetAll` 直後の 1 ms スプリング立上り計測 11 件を分析・記録し、発話描画欠落 0 を確認。 | [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) / `engawa/quality/phase17/phase17_soak_metrics.json` |
| **Phase 7（統合準備・APK・文書）** | 全 JVM 763/763、Android 15 全回帰 81/81 (0 fail)、`lintDebug` 0 errors / 51 warnings、`assembleDebug`・`assembleDebugAndroidTest`・`compileReleaseJavaWithJavac` 成功。候補 Debug APK の SHA-256 を記録し全必須報告書および `README.md` / `README.en.md` を更新。 | [REGRESSION_REPORT.md](REGRESSION_REPORT.md) / [FAILURE_CASES.json](FAILURE_CASES.json) / [REPRODUCE.md](REPRODUCE.md) |

---

## 2. 候補 APK・成果物・ハッシュ

> Debug APK（115.5 MiB）は GitHub の 100 MiB 上限を超えるため gitignore されたローカルディレクトリ `engawa/quality/unified/candidate/` に保存し、SHA-256 を `engawa/quality/unified/candidate/SHA256SUMS.txt` に記録しています（テスト署名であり公開用リリース APK ではありません）。

- `engawa-0.6.0-dev-phase17-debug.apk`: **115,471,426 bytes**, SHA-256 `302920bec4d5726cb09f23037c98c5947dae2e7006b3813f5e51772d6803b785`
- `engawa-0.6.0-dev-phase17-androidTest.apk`: テストハーネス順序修正後の最終 SHA-256 を `SHA256SUMS.txt` に記録
- `MuseFixture-debug.apk`: **22,461 bytes**, SHA-256 `c32962fa1d20cb89c595dc2bd9b85314875d91bf25f8ea133bd50bec6f81fbcd`

### コミット済みビジュアル証跡（すべて `read_file` で目視確認済み）
- `engawa/quality/phase17/boards/board_android15_before_after_p0.png`（実 Android 15 Canvas 修正前後 Before/After）
- `engawa/quality/phase17/boards/board_android15_emotions18.png`（`itako` 18 感情 実 Android 15 Canvas）
- `engawa/quality/phase17/boards/board_android15_packs_and_legacy.png`（`itako` / `LEGACY` / `aurora_pixel` 交換比較）
- `engawa/quality/phase17/boards/board_android15_ux_verification.png`（UX Before/After 16 画面比較）
- `engawa/quality/phase17/boards/board_android15_5demos_keyframes.png`（5 場面共同鑑賞デモキーフレーム）
- `engawa/quality/phase17/demos/01_game_comeback_tsukkomi.{mp4,gif}` 〜 `05_study_quiet_watch.{mp4,gif}`

---

## 3. 実測・推定・未検証の明確な区分

| 区分 | 内容 |
|---|---|
| **実測済み（Android 15 エミュレーター & JVM）** | JVM 142 suites / 763 tests (0 fail)、Android 15 全回帰 `OK (81 tests)` (0 fail、`ScreenObservationTest` 4/4 含む)、`lintDebug` 0 errors / 51 warnings、実 Android 15 `Canvas` 描画（P0 6 件・18 感情・53 動作・`aurora_pixel`・`LEGACY`・5 場面デモ・30 分実時間 52,074 フレームソーク）、Android 15 UX 30 画面再撮影、Phase 15.1 継承証跡（privacy probes 12/12・fault probes 25/25・0.5.1 試験鍵移行）。 |
| **推定（合成・価格表計算）** | DeepSeek API 月額コスト（月 60 時間で 136–243 円/月、75% キャッシュ時 154 円/月 — `API_BUDGET_REPORT.md`）、合成 5 活動評価（`EXPERIENCE_EVALUATION.md`）。 |
| **未検証（オーナー実機・リリース工程待ち）** | **物理 Motorola edge 40 実機**（実 GPU FPS・発熱・電池・実マイク/AEC・実ゲーム/YouTube/X/DRM/IME 共存）、**実 DeepSeek API 呼び出し**（制約により 0 回）、**人間評価者による主観品質評価**（0 名）、**継続リリース署名鍵の登録・リリース署名 APK・`main` マージ・品質凍結解除・公開リリース**。 |

---

## 4. `main` 統合に向けた準備判定

PR #23（`integration/unified-engawa-experience`）は、最新 `origin/main`（`2c83d36`）と競合ゼロで統合され、前回の唯一の残存ブロッカーだった `ScreenObservationTest`（`UNI-OPEN-13`）および実 Android 15 `Canvas` 固有不具合 3 件を解消しました。全実験フラグは既定 OFF のままであり、`QUALITY_FREEZE.md` のルールに従ったオーナーレビュー後の `main` マージが可能な状態です。
