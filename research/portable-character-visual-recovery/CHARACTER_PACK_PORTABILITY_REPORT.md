# Character Pack Portability Report — 素材交換の完全汎用化（Phase 2）

## 1. ハードコード 39 件＋未検出 18 定数の分類と処置

詳細機械可読表: [`HARDCODE_39_CLASSIFICATION.json`](HARDCODE_39_CLASSIFICATION.json)

| 区分 | 件数 | 処置 |
|---|---:|---|
| `Stage4CharacterRenderer.java` キャラ固有色・512px 顔定数（39 件中 11 件＋追加特定 18 件） | **29 件** | **すべて排除**。`CharacterPack.FaceMetrics`（`eyeSpacing` 比率）・拡張 `colors`・`masks` ポリゴン・`HumorAccentConfig` へ完全移管。 |
| `PortableCharacterController.java` `"itako"` リテラル＋感情ホワイトリスト | **2 件** | **すべて排除**。`assets.list("characters")` 動的探索＋`CharacterPackRegistry.loadFirstAvailable()` および `resolveRigEmotion()` へ移行。 |
| `EngawaCharacterRenderer.java`（旧 V2 互換レンダラー） | **11 件** | 既存 V2 ユニットテスト後方互換のため保持（ポータブル経路では未使用・非推奨）。 |
| アルゴリズム定数（`MotionHash` FNV-1a 定数・`CharacterRigState` 決定的 RNG シード・ARGB マスク） | **15 件** | キャラ非依存の純粋アルゴリズム定数としてエンジン側に維持。 |

---

## 2. CharacterPack スキーマ拡張（`schemaVersion: "1.0"` 後方互換維持）

既存の 712 JVM テストおよび既存 `"1.0"` パックとの後方互換を 100% 維持しつつ、`rig.json` に以下の任意フィールドを追加した（省略時は `eyeSpacing` と基本パレットから安全な既定比率を自動算出）：

- `face.metrics`: `eyeScleraRx`, `eyeHalfHeight`, `irisWidth`, `irisHeight`, `lashOuterX`, `lashInnerX`, `lashWidth`, `lowerLashHalfW`, `gazeMaxX`, `gazeMaxY`, `browOuterX`, `browCtrlX`, `browCtrlY`, `browInnerX`, `browStroke`, `mouthWidthScale`, `mouthMaxOpen`, `mouthStroke`, `drawCheekBlush`, `drawCheekHatch`, `drawDoubleLid`, `drawNose`, `noseX`, `noseY`
- `face.colors` 拡張: `lowerLash`, `eyeHighlight`, `cheekBlush`, `tear`, `lidShadow`, `tongue`, `teeth`
- `masks` 拡張（正規化 0..1 ポリゴン配列）: `faceClearPolys`, `bangsPolys`, `browClipPolys`, `sideGuardPolys`, `earErasePolys`, `headClipPoly`
- `humorAccents`: `sparkAnchor`, `sweatAnchor`, `chuckleAnchor`, `scale`, `sparkColor`, `sweatColor`, `chuckleColor`
- `bubbleTheme`: `bg`, `border`, `text`, `accent`（`itako` の `bubbleAnchor` も額 `(0.58, 0.26)` → 頭上 `(0.56, 0.07)` へ修正）

---

## 3. 共通 Java エンジン変更不要の実証（3 パック検証）

| パック | 解像度・縦横比 | 耳 | 口形 | 描画検証結果 | エンジン変更行数 |
|---|---|---|---|---|---:|
| **`itako`** | 512×512 (1:1) | 2 本（可動＋静止耳非破壊消去） | `curved` | 18 感情・53 動作・瞬き・口パク・傾き・9 ユーモアすべて正常 | 0 行 |
| **`aurora_pixel`** | 256×384 (2:3) | 0 本（安全スキップ） | `round` | 首隙間 0px・顔衝突 0 件・瞬き/発話/怒り/傾き正常（実ピクセル自動テスト固定） | 0 行 |
| **`kuma_tall`**（新規合成テストパック） | 320×480 (2:3) | 0 本 | `round` | JSON＋PNG のみで追加し自動顔クリア＋`regionBitmapMesh` で正常描画（`VisualQualityRecoveryRegressionTest.phase2_thirdCustomPackLoadsAndRendersWithZeroEngineChanges`） | **0 行** |

また、`itako` / `aurora_pixel` とも `manifest.json` の全ファイル SHA-256・バイト長検証に合格し、破損 JSON・欠損テクスチャ時は last-good パック維持または `LEGACY` (`WebpMascot`) へ安全にフォールバックする契約を維持している。
