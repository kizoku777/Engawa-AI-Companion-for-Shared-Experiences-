# Performance Report — 描画性能の修復と比較（Phase 4）

- **重要原則**: **モック計算時間（JVM）**・**PC Java2D 実ピクセル描画時間**・**Android 実機／エミュレーター性能** を厳格に区別して報告する。

---

## 1. AndroidCharacterCanvas の改善内容

参照: [`AndroidCharacterCanvas.java`](../../engawa/app/src/main/java/dev/engawa/anim/AndroidCharacterCanvas.java)

1. **`Canvas.drawBitmapMesh()` + 領域ビットマップキャッシュ (`drawRegionBitmapMesh`)**:
   - 胴体（4×4 = 32 三角形）および左右耳（各 2×2 = 8 三角形）の静止元領域を `regionCache`（8 MB LRU）に 1 回だけ切り出し、フレーム毎の描画を **合計 3 回の `Canvas.drawBitmapMesh()`** へ統合。
   - これにより `Stage4CharacterRenderer` の 1 フレームあたり `clipPath` 呼び出し回数を **61 回 → 13 回（-78.7%）** へ削減（48 回の三角形 `clipPath + Matrix.setPolyToPoly` 反復を撤廃）。
2. **`AlphaDefringe` の全表情統一適用＋バッファ再利用**:
   - 従来の「既定表情 1 枚だけデフリンジ」バグを修正し、全表情テクスチャへ統一適用。さらに `int[] defringeScratch` を再利用して初回デコード時の 1 MB 配列 GC 負荷を抑制。
3. **ランタイム計測カウンタとキャッシュ解放**:
   - `clipPathCalls()`, `bitmapMeshCalls()`, `regionCacheHits()`, `regionCacheMisses()` を実装し、`PortableCharacterController.release()` / パック切替時の `clearCache()` で確実に解放。

---

## 2. 計測結果比較（モック演算 vs 実ピクセル描画）

### 2.1 PC Java2D 実ピクセル描画（512×512 ARGB、180 フレーム実測・warmup 20 後）

| 方式 | `clipPath` / frame | `bitmapMesh` / frame | p50 (ms) | p95 (ms) | p99 (ms) | 60fps 予算 (16.67ms) | 30fps 予算 (33.33ms) |
|---|---:|---:|---:|---:|---:|---|---|
| **修正前 (`5b66cfe` 現行 `clipPath`)** | 61+ | 0 | 14.707 | 43.185 | 54.168 | 超過 (p95/p99) | 超過 (p95/p99) |
| **修正後 `clipPath` モード** | 61 | 0 | **8.716** | **11.214** | **13.667** | **以内** | **以内** |
| **修正後 `regionBitmapMesh` モード**（Android 採用候補） | **13** | **3** | **8.940** | **11.908** | **12.685** | **以内** | **以内** |
| **修正後 Low-Power モード** | **13** | **3** | **8.564** | **10.480** | **11.831** | **以内** | **以内** |
| **静止レイヤーキャッシュ Blit（変更なし時）** | **0** | **0** | **0.684** | **0.877** | **1.446** | **大幅余裕** | **大幅余裕** |

- `regionCache`: **1,080 hits / 3 misses**（キャッシュヒット率 **99.72%**）。
- 注: Java2D にはネイティブ `drawBitmapMesh` が無いため、`Java2dRecoveryRunner` 上の `regionBitmapMesh` はサブ画像三角形転送で近似しているため Java2D 時間は `clipPath` と同等になっている。Android HWUI (Skia) では `Canvas.drawBitmapMesh()` が単一ドローコール化されるため、さらなる GPU 負荷削減が期待される（ただし実測は未検証）。

### 2.2 JVM 30 分連続シミュレーション（モック `CanvasAdapter`・状態更新＋描画コマンド生成）

| 条件 | フレーム数 | p50 (µs) | p95 (µs) | p99 (µs) | メッシュ反転 | 口パク欠落 |
|---|---:|---:|---:|---:|---:|---:|
| `itako` 60fps (30 分) | 108,000 | 6.40 | 25.80 | 60.70 | **0** | **0** |
| `aurora_pixel` 60fps (30 分) | 108,000 | 4.40 | 7.40 | 29.70 | **0** | **0** |
| `itako` Low-Power 30fps (30 分) | 54,000 | 4.90 | 7.10 | 24.00 | **0** | **0** |

---

## 3. 未検証項目の明記（Android 実 `Canvas` / 実機）

- **Android エミュレーター実 `Canvas`（30/60fps・PSS・GC・30 分連続稼働・停止/再起動/権限撤回）**: **未検証 (UNVERIFIED)** — 稼働中の `emulator-5554` は他セッション（DeepSeek 担当）の共有環境であるため、制約に従い一切干渉していません。
- **Motorola edge 40 実機評価**: **未検証 (UNVERIFIED)** — 実機未接続のため未実施。
- 品質凍結解除後、専用 AVD および Motorola edge 40 実機にて `AndroidCharacterCanvas` の `clipPath` vs `drawBitmapMesh` 実測比較と 30 分 PSS/GC トライアルを実施してください。
