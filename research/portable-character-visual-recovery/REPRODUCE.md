# 再現手順（Phase 0 修正前ベースライン）

- **対象ブランチ**: `fix/portable-character-visual-quality`
- **基点コミット**: `5b66cfe3df5ee2f861ff03226808b0d79c7a3fca`
- **必要環境**: JDK 17 / Android SDK (`ANDROID_HOME`) / Python 3 + Pillow (`PIL`)（有料 API・Colab GPU 不要）

---

## 1. 既存 712 JVM ユニットテストの実行

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
Set-Location C:\Users\junca\.gemini\antigravity\scratch\engawa-fix-visual-quality\engawa
.\gradlew.bat :app:testDebugUnitTest --no-daemon
```

期待結果: `133 classes / 712 tests / 0 failures / 0 errors / 0 skipped`。

---

## 2. Java2D 実ピクセル描画による P0 6 件再現

```powershell
Set-Location C:\Users\junca\.gemini\antigravity\scratch\engawa-fix-visual-quality
python research\portable-character-visual-recovery\phase0_baseline\scripts\run_visual_qa_pipeline.py
```

または固定済みの修正前ボード・パラメータを直接参照:
- `research/portable-character-visual-recovery/phase0_baseline/boards/01_phase1_itako_actual_renders.png` 〜 `06_before_after_stage4js_vs_5b66cfe.png`
- `research/portable-character-visual-recovery/phase0_baseline/boards/phase0_pre_fix_5b66cfe.gif`
- `research/portable-character-visual-recovery/phase0_baseline/phase0_render_params.json`
- `research/portable-character-visual-recovery/phase0_baseline/phase0_java2d_metrics.json`
