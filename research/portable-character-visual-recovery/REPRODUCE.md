# 再現手順（Visual Quality Recovery 全フェーズ）

- **対象ブランチ**: `fix/portable-character-visual-quality`
- **基点コミット**: `5b66cfe3df5ee2f861ff03226808b0d79c7a3fca`
- **必要環境**: JDK 17 / Android SDK (`ANDROID_HOME`) / Python 3 + Pillow (`PIL`)（任意: `ffmpeg` または `imageio_ffmpeg` で MP4 出力。有料 API・Colab GPU 不要）

---

## 1. JVM 全ユニットテスト（既存 712 + 新規回帰テスト）＋ Android Lint

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
Set-Location C:\Users\junca\.gemini\antigravity\scratch\engawa-fix-visual-quality\engawa
.\gradlew.bat :app:testDebugUnitTest :app:lintDebug --no-daemon
```

期待結果:
- 既存 712 テスト＋新規実描画／制御回帰テスト **全件成功（failures=0, errors=0, skipped=0）**
- `:app:lintDebug` **0 errors**

---

## 2. 実ピクセル描画・Before/After ボード・36 秒デモ GIF/MP4・性能計測の一括再現

```powershell
Set-Location C:\Users\junca\.gemini\antigravity\scratch\engawa-fix-visual-quality
python research\portable-character-visual-recovery\scripts\run_recovery_pipeline.py
```

出力先:
- `research/portable-character-visual-recovery/VISUAL_RECOVERY_BOARDS/01_before_after_p0_itako.png`
- `research/portable-character-visual-recovery/VISUAL_RECOVERY_BOARDS/02_after_18_emotions_itako.png`
- `research/portable-character-visual-recovery/VISUAL_RECOVERY_BOARDS/03_before_after_p0_05_aurora_swap.png`
- `research/portable-character-visual-recovery/VISUAL_RECOVERY_BOARDS/04_phase5_9_nonverbal_humor_after.png`
- `research/portable-character-visual-recovery/VISUAL_RECOVERY_BOARDS/05_phase7_4_demos_keyframes.png`
- `research/portable-character-visual-recovery/VISUAL_RECOVERY_BOARDS/demo_4scenarios_36s_after.gif`
- `research/portable-character-visual-recovery/VISUAL_RECOVERY_BOARDS/demo_4scenarios_36s_after.mp4`
- `research/portable-character-visual-recovery/.cache/renders_after/recovery_metrics.json`

---

## 3. 既存 164 原画の非破壊確認

```powershell
git diff --name-only 5b66cfe..HEAD -- engawa/app/src/main/assets/engawa/ engawa/app/src/main/assets/characters/*/textures/
```

期待結果: **出力 0 行（既存原画ファイル変更なし）**。
