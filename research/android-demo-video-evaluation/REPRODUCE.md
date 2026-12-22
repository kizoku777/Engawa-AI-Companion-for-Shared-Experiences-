# 再現手順（Reproduce Guide）

T3 CodeのGPU研究成果（A4-E2以降）が更新された際に、**同一シナリオ A〜I を再撮影・比較評価**するための手順です。

## 1. 前提環境

- Android 15 (API 35) `x86_64` エミュレーター `EngawaP17`（`1080×2400`, density `420`, `-gpu swiftshader_indirect`）
- `ANDROID_HOME=C:\Users\junca\AppData\Local\Android\Sdk`
- ローカル素材（Git非同梱・再配布不可）: `東北イタコ立ち素材.zip`
- Python 3 + `imageio_ffmpeg`

## 2. ビルドと単体テスト

```powershell
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
cd engawa
.\gradlew.bat --offline testDebugUnitTest `
  --tests "dev.muse.plus.PsdTachieTest" `
  --tests "dev.muse.plus.PsdEmotionExpressionAdapterTest" `
  --tests "dev.muse.plus.DemoVideoHarnessTest" `
  assembleDebug
```

## 3. T3 GPUリプレイデータの差し替え（再撮影時）

`engawa/app/src/main/assets/demo_scenarios/a4_e1_gpu_replay_sample.json` と同じスキーマで、最新のGPU生成済み発話JSON（`gpu_seconds`, `gpu_tokens_out`, `speaker`, `text`, `emotion_raw`, `event`）を差し替えます。
※ このファイルには著作権制限のある画像素材を含めないでください。

## 4. 録画方式の注意点（重要）

Android 15 SwiftShader環境ではゲスト内 `adb shell screenrecord` が約 `0.38 fps` に破綻するため、**ホスト側 `adb emu screenrecord start/stop`**（`1080×2400`, `24 fps` VP9 WebM）を使用します。

- フルスクリーン確認ダイアログ抑止:
  `adb shell settings put secure immersive_mode_confirmations confirmed`
- ANRバックグラウンドダイアログ抑止:
  `adb shell settings put global anr_show_background 0`
- `FLAG_SECURE` 解除は `DemoVideoStageActivity`（`BuildConfig.DEBUG` のみ有効・リリースビルドでは即終了）に限定されています。
- PSD素材は `/sdcard/Download/` ではなく `run-as dev.muse.plus` で `files/itako_test.zip` に配置し、撮影後に削除します。

## 5. 各シナリオの起動コマンド

```powershell
adb shell am force-stop dev.muse.plus
adb shell am start -n dev.muse.plus/.DemoVideoStageActivity --es scenario <A..I> --ei startSec <0|150>
```

| クリップ | scenario | startSec | 秒数 |
|---|---|---:|---:|
| A | `A` | 0 | 182 |
| B part1 | `B` | 0 | 152 |
| B part2 | `B` | 150 | 152 |
| C | `C` | 0 | 182 |
| D | `D` | 0 | 122 |
| E | `E` | 0 | 182 |
| F | `F` | 0 | 122 |
| G | `G` | 0 | 62 |
| H | `H` | 0 | 62 |
| I | `I` | 0 | 122 |

※ 各シナリオのログは `files/demo_logs/scenario_<X>[_p2].jsonl` に出力されます。

## 6. MP4変換・動画B結合・指標集計

```powershell
python -B research\android-demo-video-evaluation\scripts\transcode_and_concat.py
python -B research\android-demo-video-evaluation\scripts\analyze_demo_logs.py
```

出力先（動画・ログ・画像はすべてGit外ディレクトリ）:
`C:\Users\junca\.gemini\antigravity\scratch\engawa-android-demo-videos\{raw,edited,screenshots,logs}`
