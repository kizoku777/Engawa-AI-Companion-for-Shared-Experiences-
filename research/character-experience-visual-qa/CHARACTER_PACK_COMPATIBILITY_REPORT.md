# Phase 2: キャラクター交換・互換性検証レポート (`CHARACTER_PACK_COMPATIBILITY_REPORT.md`)

- **比較対象**: `characters/itako`（512×512 WebP, 103 テクスチャ, 狐耳あり） vs `characters/aurora_pixel`（256×384 PNG, 4 テクスチャ, 耳なし, 2:3 縦長）
- **実描画証跡**: `VISUAL_QA_BOARDS/03_phase2_itako_vs_aurora_swap.png`, `VISUAL_QA_BOARDS/04_phase2_aurora_zoom_bug.png`
- **ハードコード自動監査**: `.cache/hardcode_and_effort_audit.json`（対象: `dev/engawa/anim/*.java` 全 17 ファイル + `PortableCharacterController.java`）

---

## 1. キャラクター交換テスト結果（itako vs aurora_pixel）

| 検証項目 | 判定 | 検証結果の詳細 |
|---|---|---|
| **解像度・縦横比変更 (512×512 → 256×384)** | **FAIL (P0)** | コンテナ収容 (`Math.min(width/bw, height/bh)`) は動作するが、**目・眉・口の描画寸法が 512px 固定値（後述）のため、`aurora_pixel`（幅 256px）上で白目・まつげが左右衝突して巨大なゴーグル状に破綻**（`04_phase2_aurora_zoom_bug.png` 中央） |
| **顔・関節・視線位置変更** | **FAIL (P0)** | `aurora_pixel/rig.json` は `neckPivot.y = 0.44`、`torsoYs[0] = 0.49` を指定。`Stage4CharacterRenderer` が頭部を `0..neckY+0.012` (`0..0.452`) で切り、胴体を `0.49..0.955` で描くため、**首の位置に約 15〜19px の真っ黒な隙間（首の断裂）が発生**（`04_phase2_aurora_zoom_bug.png` 中央・右） |
| **耳の有無 (`ears: []`)** | **PASS** | `aurora_pixel` の空配列 `ears: []` を安全にスキップし、クラッシュ・誤描画なし（`earMeshes=0`）。一方 `itako` は静的耳未消去のため二重耳問題あり |
| **口形の違い (`curved` vs `round`)** | **FAIL (P1)** | `aurora_pixel` の `mouthStyle: "round"` 分岐は動作するが、元の笑顔テクスチャを消さずに 512px スケールの口を上描きするため、発話時に**元の笑顔の上に紫色の丸口が鼻ひげのように二重表示**される（`04` 右） |
| **未収録動作・表情の fallback** | **PASS (契約)** / **PARTIAL (表現)** | `angry`/`curious`/`pout`/`smug` は `aurora_pixel` で例外なくフォールバック解決（`PortableActionResolver`）。ただし `aurora_pixel` は 4 テクスチャ（`idle`/`happy`/`surprise`/`sleep`）のみのため、怒り・呆れ・照れ・困惑の視覚的差異がほぼ失われる |
| **吹き出しアンカー位置 (`bubbleAnchor`)** | **FAIL (P1)** | `aurora_pixel` `(0.50, 0.085)` は頭頂直上で妥当。一方 **`itako` `(0.58, 0.26)` は 512px 座標で `y=133px`（額・前髪のど真ん中！）を指しており、顔・頭頂 (`y=56`) を大きく遮蔽する誤値**（`03_phase2_itako_vs_aurora_swap.png` 黄丸参照）。また `MuseOverlay` の実吹き出し配置へはまだ未接続 |
| **破損 JSON・欠損テクスチャ耐性** | **PASS** | 破損 JSON (`{corrupt json`) は `CharacterPackLoader` が例外で確実に拒否し、既存パック維持または `LEGACY` へ安全退避。欠損テクスチャも `bitmapFailures++` でクラッシュ 0 |
| **LEGACY への切り戻し** | **PASS** | `CharacterAnimationFlags` は debug 限定・release 強制 `LEGACY`、`portablePack=false` で `WebpMascot` が 100% 従来経路で動作 |
| **パック切替後の残存状態** | **PASS** | `switchPack()` 時の `rig.resetAll()` + `applyPackSpringConfig()` により、前のパックの傾き・耳値・感情が残存しないことを実測確認（`residualClean=true`） |

---

## 2. 共通エンジンへのキャラクター固有ハードコード監査結果（全 39 ヒット）

「Java にキャラ固有座標や色は直接埋め込まれていない」と文書には記載されていたが、**実コード監査で重大なハードコード残存を検出した**：

1. **`Stage4CharacterRenderer.java`（最重要・P0）**:
   - **512px 固定の目・眉・口・ユーモア装飾ピクセル定数**（`bw/bh` でスケーリングされていない！）:
     - `fillOval(0, ..., 15.5f, ...)` (L326)、`irW = 24.0 * size * 0.52` (L327)、`irH = 25.0 * size * 0.5` (L328)、`strokeQuad(-18.5f, ..., 17.5f, ...)` (L337)、`strokeQuad(-8.5f, ..., 8.5f, ...)` (L340)、`fillOval(-8f, 9.5f, 5.2f, 2.6f, ...)` (L346)、`brow` 幅 `18f`/`15f` (L367)、`speech * 9.5` (L382)、`drawHumorAccent` オフセット `+30f/+16f/+42f/-34f/+22f` (L411-434)。
   - **イタコ固有色のハードコード**:
     - 下まつげ色 `0x887E3948` (L341)、興奮ハイライト `0xCCFFFDF8` (L333)、涙色 `0xBFE8F5` (L346)。
2. **`PortableCharacterController.java`（P0）**:
   - `switchPack` フォールバックに `"itako"` リテラル直書き (L58)。
   - `styleFor(String expr)` (L137-148) が 10 種以外の表情（`angry`, `pout`, `smug`, `confused`, `excited`, `laugh_big`, `shy`, `surprise_mild`）をすべて `"idle"` に強制変換。
3. **`EngawaCharacterRenderer.java`（旧 V2 レンダラー残存）**:
   - `256f/-460f`, `277f/343f`, `228f/374f`, `330,210`, `0xFF300E20` などイタコ専用 512px 定数がそのまま残存（V2 互換用途のみに隔離されているか再確認要）。

---

## 3. 新規キャラクター追加時の作業量実測

| パック | JSON ファイル数 | JSON 総行数 | テクスチャ数 | 合計容量 | 推定制作工数（コード変更 0 の前提） |
|---|---:|---:|---:|---:|---|
| **`aurora_pixel`**（最小互換パック） | 4 (`manifest`/`rig`/`expressions`/`motions`) | **404 行** | **4 枚** (PNG) | **20.0 KB** | 原画 4 枚＋JSON 座標計測・検証で約 **0.5〜1.5 時間** |
| **`itako`**（フル表現・53 動作パック） | 4 | **1,956 行** | **103 枚** (WebP) | **4.04 MB** | 原画制作を除き、JSON 定義・ランドマーク登録・検証で約 **4〜8 時間**（原画一式の新規制作を含めると数日〜数週間） |

**改善提言（品質凍結解除後）**: `Stage4CharacterRenderer` の目・眉・口サイズをすべて **`bw` 比率（または `rig.json` の `eyeRadius`/`mouthScale`）** へ相対化し、パーツ分離（顔消去マスクまたは顔空白ベーステクスチャ）をパック仕様に追加すれば、256×384 や 1024×1024 の任意キャラでも破綻ゼロで交換可能になる。
