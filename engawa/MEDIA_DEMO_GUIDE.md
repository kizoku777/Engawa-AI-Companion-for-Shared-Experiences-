# Engawa Phase 10: メディア・スクリーンショット・比較動画ガイド

## 1. 成果物一覧と区分（実機能 vs 研究/模擬・広報可否）

> **権利・広報区分に関する重要注意**:
> キャラクター「東北イタコ」は © 株式会社 SSS LLC による公式ガイドライン（非商用・無料二次創作）の下で利用しています。すべての画面キャプチャは `ASSET_LICENSE.md` および `RIGHTS_AND_DISTRIBUTION.md` の制約を受けます。

| パス | 内容 | 撮影区分 | 広報利用可否 |
| --- | --- | --- | --- |
| `BEFORE_SCREENSHOTS/before_01〜11_*.png` | 改善前（`a30a2b8`）の Android 15 実描画 11 枚 | Android 15 エミュレーター実アプリ描画（モック/時刻オーバーライド） | **内部研究・比較用**（改善前記録） |
| `AFTER_SCREENSHOTS/after_01〜05*.png` | 朝・昼空・昼桜・夕暮れ・夜の縁側および夜間 4 タブ・昼空設定 | Android 15 エミュレーター実アプリ描画（時刻プレビュー指定） | 非商用・公式ガイドライン準拠の開発進捗紹介候補 |
| `AFTER_SCREENSHOTS/after_06〜07_*.png` | 雨の日および春夏秋冬 4 季節の縁側 | Android 15 エミュレーター実アプリ描画（季節/天候プレビュー指定） | 同上 |
| `AFTER_SCREENSHOTS/after_08_onboard_step1〜6.png` | 初回起動 6 段階オンボーディング全画面 | Android 15 エミュレーター実アプリ描画 | 同上 |
| `AFTER_SCREENSHOTS/after_09_bubble_*.png` | 感情別吹き出し 6 種（喜び/驚き/ツッコミ/考察折畳・展開/悲しみ/急ぎ） | Android 15 エミュレーター実アプリ描画（プレビュー文言注入） | **内部検証・機能説明用**（実 LLM 応答ではなく固定デモ文） |
| `AFTER_SCREENSHOTS/after_10_veranda_composer.png` | タップ会話 Composer 表示状態 | Android 15 エミュレーター実アプリ描画 | 開発進捗紹介候補 |
| `DEMO_MEDIA/before_after_comparison_sheet.png` | 改善前後 4 ペア比較コンタクトシート | 実キャプチャから Pillow 合成 | **内部監査・レビュー用** |
| `DEMO_MEDIA/video1_veranda_environment.gif` | 比較動画 1: 縁側の環境変化（朝→昼空→昼桜→夕→夜→雨→雨上がり、10 フレーム） | 実アプリ描画フレームから GIF 合成 | 開発進捗デモ候補（実時間録画ではない旨を明記） |
| `DEMO_MEDIA/video2_onboarding_flow.gif` | 比較動画 2: 初回起動 6 段階→縁側移行（7 フレーム） | 実アプリ描画フレームから GIF 合成 | 同上 |
| `DEMO_MEDIA/video3_emotion_bubbles.gif` | 比較動画 3: 感情別吹き出しと長文展開（7 フレーム） | 実アプリ描画フレームから GIF 合成 | **内部検証用**（固定デモ文） |

## 2. 再生成手順
1. Android 15 エミュレーターを `wm size 1080x2400` / `wm density 420` で起動する。
2. `./gradlew :app:assembleDebug :app:assembleDebugAndroidTest` 後、両 APK をインストールする。
3. `adb shell am instrument -w -e class dev.muse.plus.UxAfterCaptureAndRegressionDeviceTest dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner` を実行し、`/sdcard/Android/data/dev.muse.plus/files/ux_*` を `adb pull` する。
4. Pillow で各フレーム群から `DEMO_MEDIA/video{1,2,3}_*.gif` と `before_after_comparison_sheet.png` を生成する（詳細は `REPRODUCE.md` 参照）。
