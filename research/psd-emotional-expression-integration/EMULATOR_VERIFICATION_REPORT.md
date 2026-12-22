# Android 15 エミュレーター最終検証レポート

- 実行日: 2026-12-22
- 対象ブランチ: `research/psd-emotional-expression-integration`
- 対象APK: `engawa/app/build/outputs/apk/debug/app-debug.apk`
- AVD: `EngawaP17`（`Android SDK built for x86_64`, **Android 15 / API 35**, headless `-gpu swiftshader_indirect`）
- 使用実素材（一時配置のみ・Git/APK非収録・検証後削除済み）: `東北イタコ立ち素材.zip`（`23,068,775 bytes`）

## 1. 機能検証（`PsdEmotionEmulatorVerificationTest` Tests 1–3）

実行結果: **`OK (4 tests)` (`20.866 s`) / `AndroidRuntime:E`: NONE**

| テスト | 結果 | 実測ログ・数値 |
|---|---|---|
| `realZipImportAndAll18PresetsRender` | **PASS** | `importMs=5258`（約5.3秒）、`presets=18`、`size=520x640`、`pivot=(277.08655, 620.60004)`（Python計測と一致）、全18 WebP復号OK、`DRAWABLE_RENDER_OK opaqueSamples=204` |
| `emotionSpeechBubbleAndGestureSyncOnAndroid` | **PASS** | `SYNC_TEST_OK`（喜び→`big_smile`/`JOY`/`hop_happy`、否定文で笑顔/JOY抑止、冗談怒り→`jito_tsukkomi`/`TSUKKOMI`、本気怒り`許せません`→`angry_shout`、重複抑止、診断ログPII非保存・消去確認） |
| `psdAndWebpMascotSwitchingVerification` | **PASS** | `SWITCH_TEST_OK cycles=20`（PSD⇄`WebpMascot` 20往復切替＋`clear()` 後の安全フォールバック確認） |

### 検証中に確認・対処した環境問題
- 初回実行時、Android 15 スコープドストレージにより `/sdcard/Download/itako_test.zip` の直接読込が `EACCES` となった。アプリ自身のプライベート領域（`files/`）へ `run-as` で一時配置して検証することで解消（製品アプリは `ACTION_OPEN_DOCUMENT` の `content://` URI を使うため影響なし）。
- 製品コード（`PsdLayerPack` / `PsdTachieDrawable` / `T3ExpressionBridge` / `MuseOverlay` / `MainActivity`）には**クラッシュや不具合は検出されなかった**。

## 2. 実時間31分間連続動作耐久試験（`continuousEnduranceSoakTest`, `soakMinutes=31`）

実行結果: **`OK (1 test)` (`Time: 1,869.076 s` = 31分09秒) / `INSTRUMENT_EXIT=0` / `AndroidRuntime:E`: NONE**

- 総判定回数: **`7,035`**
- 総描画フレーム数: **`7,035`**
- PSD⇄`WebpMascot` 切替回数: **`58`**
- 整合性矛盾発生数: **`0`**

| 経過時間 | 判定数 | 切替数 | 矛盾数 | Java Heap | Native Heap |
|---|---:|---:|---:|---:|---:|
| 開始直後（インポートGC前） | 0 | 0 | 0 | 149.2 MB | 20.0 MB |
| 1分 | 228 | 1 | 0 | 2.8 MB | 26.4 MB |
| 5分 | 1,136 | 9 | 0 | 3.4 MB | 26.5 MB |
| 10分 | 2,271 | 18 | 0 | 2.7 MB | 26.4 MB |
| 15分 | 3,405 | 28 | 0 | 2.3 MB | 26.4 MB |
| 20分 | 4,540 | 37 | 0 | 3.9 MB | 26.5 MB |
| 25分 | 5,674 | 47 | 0 | 3.9 MB | 26.6 MB |
| 30分 | 6,809 | 56 | 0 | 3.6 MB | 26.5 MB |
| **終了（31分）** | **7,035** | **58** | **0** | **2.5 MB** | **26.4 MB** |

→ 30分以上にわたり、**Javaヒープ（`2.3–4.3 MB`）・ネイティブヒープ（`26.4–26.6 MB`）ともに完全横ばいでメモリリーク・クラッシュゼロ**。

## 3. 未実施項目の明記

| 項目 | 状態 |
|---|---|
| 物理Android実機での長時間発熱・バッテリー消費評価 | **未実施** |
| 人間による主観的自然さ・人格表現・テンポ評価 | **未実施** |
| エミュレーター内での `ACTION_OPEN_DOCUMENT` ファイルピッカー手動タップ操作 | **未実施**（同経路の `PsdLayerPack.importFromUri()` は実ZIPで直接検証済み） |
