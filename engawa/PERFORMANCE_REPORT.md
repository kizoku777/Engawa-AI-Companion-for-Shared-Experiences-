# Engawa Phase 9: 描画・性能・省電力評価レポート

- **想定ターゲット実機**: Motorola edge 40（Android 15, arm64）
- **実測環境**: Android 15 (API 35) 専用エミュレーター `emulator-5584`（`MuseCI10`, 1080×2400 / 420dpi, SwiftShader ソフトウェア描画）
- **重要な区分**: 以下は Android 15 エミュレーターの**ソフトウェア Canvas 実測値**であり、Motorola edge 40 実機のハードウェア GPU 描画・電池消費・発熱・30 分以上連続表示の代替ではない。実機測定は未実施。

## 1. 実測ベンチマーク比較（Before vs After）

| 指標 | Before (`a30a2b8`) | After (`feature/immersive-veranda-ux`) | 備考・評価 |
| --- | --- | --- | --- |
| ビューポート | 1080×1920 | 1080×1920 | 同一条件 |
| `VerandaScene.draw` 平均時間 (60f, SW Canvas) | 32.866 ms | **41.810 ms**（初期 54.357 ms → 単一パス最適化で -12.5 ms 改善） | 雲・季節色調・日差し/月星・草木揺れ・軒下水滴を追加した分の CPU SW 増分（+8.9 ms）。GPU 環境では数 ms 未満の見込みだが実機未測定 |
| `VerandaScene.draw` p95 (SW Canvas) | 36.986 ms | 48.731 ms | 通常目標周期 50 ms (20 fps) 以内に収束 |
| `VerandaScene.draw` 最大値 (SW Canvas) | 78.395 ms | 116.577 ms | 初回シェーダ/GC スパイクあり |
| プロセス実使用メモリ (PSS) | （Phase 12 参考: 75–103 MB） | **112.0 MB** (`112,011 KB`, 全タブ・オンボ遷移後) | `VerandaScene` ビットマップキャッシュ上限 3 枚（RGB_565、約 2 MB/枚）・`onTrimMemory` 解放を維持 |
| Debug APK 容量 | 110,671,858 bytes (Phase 15 基準) | **110,780,322 bytes** (**+108,464 bytes / +0.10%**) | 新規外部ライブラリ 0 件・新規画像/動画アセット 0 件 |
| 背景演出のための API 呼出 | 0 回 | **0 回** | 端末内完結 |

## 2. 省電力・RuntimeBudget・非表示時停止設計
- **フレーム周期 (`VerandaEnvironment.frameIntervalMs`)**:
  - `RuntimeBudget.Tier.FULL`: `50 ms`（20 fps、Issue #5 §10.2 候補 15–30 fps の中央）
  - `RuntimeBudget.Tier.LIGHT`: `66 ms`（15 fps）
  - `RuntimeBudget.Tier.MODERATE`: `120 ms`（8 fps）＋草木揺れ/パーティクル半減
  - `RuntimeBudget.Tier.SEVERE` / `PowerManager.isPowerSaveMode()`: `333 ms`（3 fps）＋軽量エフェクト
  - OS アニメーション軽減 (`ANIMATOR_DURATION_SCALE == 0`): `0 ms`（静止画同期）
- **非表示・画面消灯・停止時**: `Veranda.running(false)` / `!isShown()` / `!power.isInteractive()` で `postInvalidateDelayed` を即時停止し、背景・キャラ双方のタイマーが完全休止する。復帰時に `syncClock()` で現在時刻と環境へ再同期。
- **GC / 割当抑制**: `VerandaScene` の夜間障子グロー `RadialGradient`・日差し `LinearGradient`・`Veranda` の接地影 `RadialGradient` をサイズ/状態キャッシュし、毎フレームのシェーダ再割当を排除。
- **観察・OCR・ASR・発話判断への非干渉**: 背景描画はメインスレッドの 20 fps 軽量 Canvas のみで、`ScreenAccess`・`PlaybackService`・`Ai`・`CompanionPolicy` のワーカースレッドをブロックしない。

## 3. 未測定項目（実機 Motorola edge 40 必須）
- 実機ハードウェア GPU での背景/キャラ同時実 FPS・FrameTimeline jank 率
- 30 分〜120 分連続表示時の実電池消費（mAh/h）・筐体温度・`ThermalStatus` 遷移
- 実際のゲーム/動画アプリ前面稼働中のメモリ圧迫・`onTrimMemory` 挙動
