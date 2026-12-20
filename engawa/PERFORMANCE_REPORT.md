# PERFORMANCE_REPORT — Phase 17 Android 15 実 Canvas・30 分実時間連続稼働・省電力評価（2026-12-20）

- **対象ブランチ:** `integration/unified-engawa-experience`（最新 `origin/main` `2c83d36` マージ済み）
- **実測環境:** 専用 Android 15 (API 35) エミュレーター `EngawaUnifiedQA`（Pixel 6 `1080×2400`, `default/x86_64`, SwiftShader ソフトウェア Skia, `emulator-5598`）。他担当エミュレーターには非干渉。
- **重要な区分:** 下記はすべて **Android 15 エミュレーター（ソフトウェア Canvas）での実測値** であり、物理 **Motorola edge 40 実機** のハードウェア GPU 描画 FPS・実電池消費（mAh/h）・筐体発熱・サーマルスロットリングの代替ではありません（実機未接続のため未検証）。

---

## 1. Phase 17 実 Android 15 `Canvas` キャラクター描画ベンチマーク（512×512）

出典: `engawa/quality/phase17/android_canvas_metrics.json`（`Phase17AndroidCanvasVerificationDeviceTest` 実測）

| 描画方式（実 `android.graphics.Canvas`） | `clipPath` 回数/f | `drawBitmapMesh` 回数/f | p50 | p95 | p99 | 60fps 予算 (16.67 ms) 判定 |
|---|---:|---:|---:|---:|---:|---|
| 現行 `clipPath` 三角形分割 | 61 | 0 | 9.000 ms | 11.137 ms | 11.540 ms | 予算内 |
| **Phase 17 最適化 `drawBitmapMesh`＋領域キャッシュ** | **13**（-78.7%） | **3** | **5.183 ms**（-42.4%） | **6.596 ms** | **6.806 ms** | **余裕あり（p99 < 7 ms）** |
| 低電力モード（`lowPower=true`） | 13 | 3 | 5.383 ms | 7.266 ms | 7.872 ms | 予算内 |

- **クロップ領域ビットマップキャッシュ（`regionCache`）:** ヒット **987** / ミス **3**（**99.7% ヒット率**）
- **メッシュ反転:** 18 感情＋53 動作すべて **0 件**
- **ビットマップ読込失敗:** `itako` **0 件** / `aurora_pixel` **0 件**
- **検証時プロセス Total PSS:** **55,140 kB**（約 53.8 MiB）

---

## 2. Phase 6: 30 分実時間 Android 15 連続稼働ソーク試験（`emulator-5598`）

出典: `engawa/quality/phase17/phase17_soak_metrics.json`・`engawa/quality/phase17/android15_soak_30min.txt`

| 指標 | 実測値（30 分実時間 Android 15 Canvas） | 評価・注記 |
|---|---:|---|
| 実経過時間 | **1,800.01 秒**（30.00 分） | 仮想早送りではなく実時間 30 分連続稼働 |
| 実描画フレーム数 | **52,074 フレーム** | 30fps ペース（`avg_fps = 28.93 fps`） |
| フレーム描画時間 **p50 / p95 / p99** | **4.319 ms / 7.724 ms / 13.241 ms** | 60fps 予算（16.67 ms）および 30fps 予算（33.33 ms）を全パーセンタイルでクリア |
| Total PSS（開始 → 2 分後 warm → 最大 → 終了） | **67,172 → 57,171 → 67,172 → 58,487 kB** | warm→終了の増分 **+1,316 kB（+1.29 MiB）**、メモリリーク兆候なし |
| ART GC 回数増分（30 分間） | **49 回**（約 1.63 回/分） | 定常安定 |
| メッシュ反転 | **0 / 52,074 フレーム** | 完全 0 |
| キャラクターパック動的交換（`itako` ↔ `aurora_pixel`） | **28 回** | 例外・破綻なし |
| `LEGACY`（`WebpMascot`）ロールバック往復 | **19 回** | 例外・破綻なし |
| 停止・再起動サイクル / 同意撤回チェック | **14 回 / 14 回** | `draw_after_stop_violations = 0`（停止後描画 0 件） |
| 有料 API 呼び出し | **0 回** | 制約遵守 |
| 口パク競合（注記あり） | 30 分初回計測: **11 / 52,074**（ハーネス順序起因、製品コード起因 0） | 下段 §2.1 に詳細記録 |

### 2.1 30 分ソークでの `lip_sync_conflicts = 11` 原因分析（製品不具合 0）
- 30 分ソーク実行ログ（`android15_soak_30min.txt`）で計上された 11 フレーム（全 52,074 フレーム中 0.021%）は、製品側の口パク欠落ではなく、ハーネスの初回フレーム（`frames=0`、`dt=1 ms`）および `resetAll()` 直後の単一フレーム（10 回）で、`CharacterRigState` の `talkOpen` スプリングが `0.0 → 0.02` の立ち上がり閾値（`lipsyncProtected = speaking && talkOpen.value > 0.02`）へ到達する前の瞬間を数えたものでした（1 分確認ラン `phase17_soak_1min_harness_verify.json` でも同様に `frames=0` の 1 回のみ計上）。
- 全 52,074 フレームで `mouthDraws >= 1`（描画欠落 0）かつ発話立ち上がり後の `lipsyncProtected` 欠落は **0 件** でした。ハーネス判定条件も `mouthDraws < 1 || (speak && rig.talkOpen.value > 0.02 && !rig.lipsyncProtected)` へ厳密化済みです。

---

## 3. 併設ベンチマーク（全回帰内実測・縁側 UX・Phase 15.1 継承）

| ベンチマーク | 環境 | 実測値 |
|---|---|---|
| `LongRunTest`（1,440 段連続自律・物語・予想・保存） | Android 15 `emulator-5598`（Phase 17 全回帰内） | 1 段平均 **10.95 ms** / p95 **21.37 ms** / 最大 55.64 ms、保持ヒープ 14,487→14,851 KB、ネイティブ 107,077→99,504 KB、PSS 172,590→173,359 KB |
| `NarrativeTest`（5,000 件 FTS＋20,000 件長尾検索） | Android 15 `emulator-5598`（Phase 17 全回帰内） | 5,000 件 insert 778 ms / p50 49.6 ms / p95 96.8 ms；20,000 件 LIKE p50 **14.27 ms** / p95 **18.05 ms** / found 30/30 |
| `VerandaScene` フルスクリーン 1080×2400 SW Canvas | Android 15 `emulator-5598`（`UxAfterCapture`） | mean **53.073 ms** / p95 **60.852 ms** / max 75.971 ms、PSS **131,316 kB**（全タブ・オンボ 30 画面遷移後） |
| Phase 15.1 31 分共同鑑賞ソーク（`CoViewingProductDeviceTest`、継承証跡） | Android 15 `emulator-5580`（`quality/phase15_1/after/`） | 1,860.529 s、620 frames、engineMeanMs 3.737 ms、PSS 35,539→37,342 kB、actualApiCalls 0 |

---

## 4. 未測定項目（物理 Motorola edge 40 実機必須）

- 実機ハードウェア GPU での背景＋常駐キャラクター同時実 FPS・FrameTimeline jank 率
- 30 分〜120 分連続表示時の実電池消費（mAh/h）・筐体温度・`ThermalStatus` 遷移
- 実ゲーム・YouTube・X・DRM 動画・IME 同時起動時のメモリ圧迫・`onTrimMemory` 挙動
