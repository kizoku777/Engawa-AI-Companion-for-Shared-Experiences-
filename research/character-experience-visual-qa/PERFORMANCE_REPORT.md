# Phase 5: Performance & Android Verification Report

- **対象ブランチ**: `feature/portable-character-animation` (`5b66cfe`)
- **比較参照**: Stage 4 (`4b6988a`), Phase 12 Embodied (`d186021` / `b7cb0f6`), Stage 12 (`481528d`)
- **検証方針**: `QUALITY_FREEZE.md` 遵守（製品コード・UI・原画不変）。DeepSeek 担当の共有エミュレーターには一切干渉しない。

---

## 1. 検証環境と未検証項目の明示

| 検証項目 | 実施状態 | 結果・理由 |
|---|---|---|
| JVM ユニットテスト (`:app:testDebugUnitTest`) | **実施済** | **133 クラス / 712 テスト成功**（失敗 0・エラー 0・スキップ 0） |
| JVM 30 分相当ステート計算＋モック描画ベンチ (`itako` / `aurora_pixel`, 30/60FPS, LowPower) | **実施済** | 全条件で有限値維持、メッシュ反転 0 件、`p50 = 2.4〜6.2 µs` |
| Java2D 実ピクセル・ラスタライズ計測（`Stage4CharacterRenderer` 本体を 512×512 に実描画） | **実施済** | **`p50 = 14.707 ms / p95 = 43.185 ms / p99 = 54.168 ms`**（後述の重大警告あり） |
| Android エミュレーター実 `Canvas` 描画（30/60fps, PSS, GC, 口パク, 停止/再起動/権限撤回, 30分稼働） | **未検証 (UNVERIFIED)** | `adb devices` 確認の結果 `emulator-5554` が稼働中だったが、DeepSeek 担当の共有エミュレーターであるため制約に従い一切干渉せず未実施とした |
| Motorola edge 40 実機評価（電池・発熱・実ディスプレイ FPS・PSS・GC） | **未検証 (UNVERIFIED)** | 実機未接続のため未実施 |

> [!IMPORTANT]
> 本レポートの JVM 数値および PC 上の Java2D 数値は、**Android 実機・Android エミュレーター性能の代替ではない**。Android 上の実 `Canvas` 描画時間・PSS・GC・30 分連続稼働・停止/再起動/権限撤回は**すべて未検証**として扱う。

---

## 2. JVM 712 テスト結果（`5b66cfe` 再現確認）

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat :app:testDebugUnitTest --no-daemon
```

- **実行結果**: `BUILD SUCCESSFUL`
- **JUnit XML 集計**: `133` テストクラス / **`712` テスト** / `0` failures / `0` errors / `0` skipped
- **注意点**: `Stage4CharacterRenderer` / `PortableCharacterController` 関連のテストはすべてモック `CanvasAdapter`（描画コマンドの記録と座標計算の検証）を使用しており、実際のピクセル合成結果・ラスタライズ時間・Android `Bitmap`/`Canvas` メモリ挙動は検証していない。

---

## 3. JVM 30 分相当シミュレーション計測（モック `CanvasAdapter`）

ハーネス: [`harness/Java2dVisualQaRunner.java`](harness/Java2dVisualQaRunner.java)
出力ログ: `.cache/java2d_renders/qa_runner_metrics.json`

### 3.1 30 分連続稼働（`itako` / `aurora_pixel`、30FPS / 60FPS / LowPower）

| 条件 | フレーム数 | フレーム時間 p50 (µs) | p95 (µs) | p99 (µs) | メッシュ反転 | 状態破綻 (NaN/Inf) |
|---|---:|---:|---:|---:|---:|---:|
| `itako` 30 FPS (30 分相当) | 54,000 | 6.20 | 10.30 | 64.50 | 0 | 0 |
| `itako` 60 FPS (30 分相当) | 108,000 | 2.80 | 3.60 | 31.30 | 0 | 0 |
| `aurora_pixel` 60 FPS (30 分相当) | 108,000 | 2.40 | 3.70 | 24.30 | 0 | 0 |
| `itako` 30 FPS Low-Power (30 分相当) | 54,000 | 4.40 | 6.80 | 60.20 | 0 | 0 |

### 3.2 30 分待機ループの自然さ・ドリフト検証

- **総フレーム**: 54,000 フレーム（30 FPS × 1,800 秒）
- **数値安定性**: `finite = true`（位置・角度・スプリング・表情ウェイトのすべてで NaN/Inf なし、発散なし）
- **瞬き分布**: **532 回 / 30 分**、平均間隔 **3.38 秒**（人間の自然瞬き帯域 3〜4 秒に整合）
- **ロバスト性**:
  - 破損 JSON 拒否: `corruptRejected = true`
  - パック切替後の残留状態なし: `residualClean = true`
  - 欠損テクスチャ時の無クラッシュ動作: `missingTexSafe = true`
  - `itako` / `aurora_pixel` デコード失敗数: `0 / 0`

---

## 4. 実ピクセル描画コストと Android `Canvas` 構造監査

### 4.1 Java2D 実ピクセル・ラスタライズ計測（参考値・PC CPU）

`Stage4CharacterRenderer.java` を 512×512 ARGB 画像へ実描画（`Graphics2D` で `clipPath` + `AffineTransform` 三角形テクスチャ転送を実行）した際のフレーム時間：

| 指標 | 実測値 (ms / frame) | 60 FPS 予算 (16.67 ms) 比 | 30 FPS 予算 (33.33 ms) 比 |
|---|---:|---:|---:|
| **p50** | **14.707 ms** | 88.2% | 44.1% |
| **p95** | **43.185 ms** | **259.1%（予算超過）** | **129.6%（予算超過）** |
| **p99** | **54.168 ms** | **325.0%（予算超過）** | **162.5%（予算超過）** |

Java2D（CPU ソフトウェア描画）と Android HWUI（Skia / GPU 支援描画）はアーキテクチャが異なるため直接換算はできないが、**1 フレームあたりの描画コマンド構造に明確なボトルネックが存在する**ことをコードレベルで特定した。

### 4.2 `AndroidCharacterCanvas.java` 静的コード監査で見つかった性能・メモリ上の課題

参照: [`AndroidCharacterCanvas.java`](../../engawa/app/src/main/java/dev/engawa/anim/AndroidCharacterCanvas.java)

1. **`drawTexturedTriangle` の高コスト反復 (`AndroidCharacterCanvas.java:130-154`) — 優先度 P1**
   - 1 フレームあたり胴体・髪・耳など **32〜48 三角形以上** に対して、三角形ごとに `canvas.save()` → `canvas.clipPath(triPath)` → `canvas.concat(matrix)` (`Matrix.setPolyToPoly`) → `canvas.drawBitmap(bmp, 0, 0, paint)` → `canvas.restoreToCount(save)` を反復実行している。
   - Android HWUI / Skia では非矩形 `clipPath` の高頻度切替がステンシルバッファ／ソフトフォールバックを誘発しやすく、特に `TYPE_APPLICATION_OVERLAY`（常駐オーバーレイ）の 60FPS 描画ではドロップフレーム・消費電力増加のリスクが高い。
   - 一方で同クラス L159-165 には `drawBitmapMesh(...)` が既に実装されているにもかかわらず、`Stage4CharacterRenderer` からは一切呼ばれていない。
2. **`defringeSafely()` の UI スレッド同期処理と 1MB 一時配列確保 (`AndroidCharacterCanvas.java:65-92`) — 優先度 P1**
   - 初回テクスチャ読み込み時に UI/描画スレッド上で `src.copy(ARGB_8888, true)` + `new int[w * h]`（512×512 で 1 MB 配列）を同期確保して全画素走査する。
   - さらに L66 の条件 `textureId.equals(defaultTex)` により **既定表情 1 枚しかデフリンジされず**、他の表情画像では白縁除去が効かない。
3. **LRU キャッシュ上限 (`AndroidCharacterCanvas.java:24`) — 優先度 P2**
   - `LruCache<String, Bitmap>(16 * 1024)`（16 MB 上限）は妥当だが、512×512 ARGB_8888 は 1 枚あたり 1 MB 消費する。`itako` の 103 枚を頻繁に跨ぐと LRU 追い出し→再デコード→GC スパイクが発生し得る（`itako` の実使用テクスチャは主に 12〜16 枚だが、将来パックや 1024px テクスチャ（1 枚 4 MB）では 4 枚でキャッシュ溢れが起きる）。
4. **口パク保護・停止・権限撤回に関する静的確認 (`PortableCharacterController.java`) — 優先度 P0/P1**
   - `PortableCharacterController.java:118` が毎フレーム `rig.setEmotion()` を呼ぶため `rig.dynamics` が毎フレームリセットされる不具合がある（[CHARACTER_PACK_COMPATIBILITY_REPORT.md](CHARACTER_PACK_COMPATIBILITY_REPORT.md) 参照）。
   - `setSpeaking(boolean, float)` による口パク経路自体は `CharacterRigState` 内で独立チャンネルとして存在するが、実エミュレーター／実機上の `MuseOverlay` 連携（停止・再起動・権限撤回時の `clearCache()` 呼び出し・Bitmap 解放・リーク有無）は**未検証**。

### 4.3 素材・モデル容量フットプリント（実測）

| パック | JSON ファイル数 / 行数 | テクスチャ枚数 | テクスチャ総容量 | 追加 ML モデル容量 |
|---|---:|---:|---:|---:|
| `itako` | 4 / 1,956 行 | 103 枚 | 4,036,737 B (3.85 MB) | 0 B |
| `aurora_pixel` | 4 / 404 行 | 4 枚 | 20,022 B (19.6 KB) | 0 B |

---

## 5. 品質凍結解除後に実施すべき Android 検証プロトコル

専用 Android エミュレーター（DeepSeek 担当 `emulator-5554` 以外の独立 AVD）および Motorola edge 40 実機で、以下を必須検証項目とする：

1. **実 `Canvas` 描画ベンチ**: 30FPS / 60FPS / LowPower での `drawFrame` 時間 `p50 / p95 / p99`、および `drawTexturedTriangle` vs `Canvas.drawBitmapMesh` の実測比較。
2. **メモリ・GC 計測**: 30 分連続稼働中の `dumpsys meminfo` PSS（起動直後・warm 5 分・終了 30 分）、`dalvik.vm` GC 回数、および `itako ↔ aurora_pixel ↔ LEGACY` 連続 20 回切替時の Bitmap リーク有無。
3. **口パク・割込み・安全停止**: 発話中口パクフレーム欠落 0 件、`MuseOverlay` 停止→再起動→オーバーレイ権限撤回時の描画完全停止（`attemptsAfterStop == 0`）と `clearCache()` 解放確認。
4. **ベースライン比較**: Phase 12 既存 `WebpMascot` 30 分トライアル実績（エミュレーター PSS `75.2〜103.3 MB`、`drawMean = 6.99 ms`）を超過しないことをリリース基準とする。
