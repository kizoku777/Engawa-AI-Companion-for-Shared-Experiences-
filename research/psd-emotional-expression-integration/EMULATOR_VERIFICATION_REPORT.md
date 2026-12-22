# Android エミュレーター検証レポート

- 実行日: 2026-12-22
- 対象ブランチ: `research/psd-emotional-expression-integration`
- 対象APK: `engawa/app/build/outputs/apk/debug/app-debug.apk`（ビルド成功、`assembleDebug`）
- AVD: `EngawaP17`（`Android SDK built for x86_64`, **Android 15 / API 35**, headless `-gpu swiftshader_indirect`）

## 1. 実測結果

| 項目 | 結果 | 詳細 |
|---|---|---|
| エミュレーター起動 | **PASS** | `sys.boot_completed=1`（4秒） |
| APKインストール (`adb install -r`) | **PASS** | `Success` (`INSTALL_EXIT=0`) |
| `MainActivity` 起動 (`am start -W`) | **PASS** | `Status: ok`, `LaunchState: WARM`, `TotalTime: 4998 ms`, `APP_PID=2160` |
| 起動後5秒生存・クラッシュ確認 | **PASS** | `logcat -s AndroidRuntime:E`: **NONE**（クラッシュゼロ） |
| `Engawa` エラーログ | **PASS** | **NONE** |
| エミュレーター終了 | **PASS** | `adb emu kill` 正常終了 |

## 2. 評価種別・未実施項目の明記

| 項目 | 状態 |
|---|---|
| JVM単体・統合・既存回帰テスト（7クラス） | **実施済み・全PASS** |
| Android 15 エミュレーター インストール＆起動スモーク | **実施済み・PASS** |
| エミュレーター内での実PSDファイル選択UI＋60fps描画目視 | **未実施**（著作権素材をリポジトリに同梱しないため） |
| 物理Android実機での長時間会話・発熱・バッテリー計測 | **未実施** |
| 人間による主観的自然さ・人格表現評価 | **未実施** |
