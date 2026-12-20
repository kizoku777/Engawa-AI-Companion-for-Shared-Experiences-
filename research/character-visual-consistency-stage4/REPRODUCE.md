# 再現手順 (`REPRODUCE.md`)

すべてデスクトップ CPU（GPU 不要・有料 API 不要・オフライン完結）で再現可能。

## 前提環境
- Git, Python 3.11+ (`PIL`, `numpy`, `cv2`), Node.js 22+（グローバル `fetch`/`WebSocket` 利用）, Microsoft Edge または Chromium, JDK 17 (`javac`/`java`)

## 実行コマンド（worktree ルートから実行）

```powershell
# Phase 1: 全 164 キャラクター素材の全数監査とコンタクトシート生成
python research/character-visual-consistency-stage4/scripts/phase1_asset_audit.py

# Phase 5: V2 既存エンジン 全 53x53 (2,809通り) 遷移 & 割込み試験
node research/character-visual-consistency-stage4/scripts/phase5_transitions.mjs

# Phase 3: ヘッドレス Edge CDP による V2 実描画 4 デモ全編 (1,816 フレーム) キャプチャ
node research/character-visual-consistency-stage4/scripts/phase3_capture_v2.mjs

# Phase 3 & 4: V2 実描画 20 指標定量監査・最悪フレーム抽出・コンタクトシート生成
python research/character-visual-consistency-stage4/scripts/phase3_4_audit_metrics.py

# Phase 6: Stage 4 改善版スタンドアロンランナー構築
python research/character-visual-consistency-stage4/IMPROVED_RENDERER/build_stage4_runner.py

# Phase 6: 方式 A-G 遷移アブレーション比較 (2,809 通り含む)
node research/character-visual-consistency-stage4/scripts/phase6_transitions_compare.mjs

# Phase 6, 7, 8, 9: ヘッドレス Edge による A-G 実描画・Stage 4 G 4 デモ・18 感情静止画・Edge 性能計測
node research/character-visual-consistency-stage4/scripts/phase6_9_capture_and_bench.mjs

# Phase 6, 7, 9: 比較表・レポート・人間ブラインド A/B HTML・比較 MP4/GIF/PNG 連番生成
python research/character-visual-consistency-stage4/scripts/phase6_9_analyze_and_build_demos.py

# Phase 8: Android 移植可能 Java 30分/2時間 (30fps/60fps/低電力) ベンチマーク
mkdir -p research/character-visual-consistency-stage4/android_bench/.build
javac -encoding UTF-8 -d research/character-visual-consistency-stage4/android_bench/.build research/character-visual-consistency-stage4/android_bench/Stage4AndroidPerfBench.java
java -cp research/character-visual-consistency-stage4/android_bench/.build dev.engawa.stage4.Stage4AndroidPerfBench
```
