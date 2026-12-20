# CHARACTER_PACK_COMPATIBILITY_REPORT — Phase 17 キャラクター素材交換・汎用化検証（2026-12-20）

## 1. 結論

Engawa のポータブルキャラクター基盤（`dev.engawa.anim.CharacterPack` / `CharacterPackLoader` / `Stage4CharacterRenderer` / `AndroidCharacterCanvas` / `PortableCharacterController`）は、**共通エンジンおよび認知・記憶・会話システムの Java ソースを一切変更せずに**、異なる解像度・頭身・パーツ構成（狐耳あり/なし、口形・色・吹き出し位置）のキャラクターへ安全に交換できることを **JVM テストと Android 15 実 Canvas 描画の両方で実証** しました。

- **既存原画の変更:** **0 件**（`assets/engawa/*.webp` および `assets/characters/itako/textures/*.webp` 103 件は完全無変更・権利条件維持）。
- **新規キャラクター作成ガイド:** [CHARACTER_PACK_AUTHORING_GUIDE.md](CHARACTER_PACK_AUTHORING_GUIDE.md) を新設し、フォルダ構成・JSON 契約・`rehash_pack.py` / `validate_pack.py`・`editor.html` 手順を文書化済み。

---

## 2. 2 キャラクターパック比較（実 Android 15 Canvas 検証）

| 比較項目 | `itako`（内蔵標準パック） | `aurora_pixel`（互換実証用・別キャラクター） | エンジン変更要否 |
|---|---|---|---|
| 解像度 / 縦横比 | `512 × 512` (1:1) | `256 × 384` (2:3 縦長) | 不要（`rig.json` の `baseResolution` から自動スケーリング） |
| 頭身・顔配置 | 2.5 頭身・中央やや右寄り（`eyeLeft/Right`, `mouth` 正規化座標） | 別体型・丸頭・高位置の目（`eyeLeft/Right`, `mouth` 正規化座標） | 不要（すべて正規化 `[0..1]` 座標契約） |
| 耳パーツ | 2 枚の可動狐耳メッシュ（`ears[]` 2 件 + `earErasePolys` 2 件） | **耳なし**（`ears: []`、耳描画・消去パスを自動スキップ） | 不要 |
| 口形・配色・顔装飾 | `mouthStyle: "curved"`、頬赤み・二重瞼・鼻線 ON、独自パレット 13 色 | `mouthStyle: "round"`、頬ハッチ OFF、青紺パレット | 不要 |
| 描画順序（`drawOrder`） | `["torso","ears","head","eyes","bangs","brows","mouth"]` | `["torso","head","eyes","bangs","brows","mouth"]` | 不要（パックの `drawOrder` が正本） |
| 吹き出し位置・配色 | `bubbleAnchor: (0.56, 0.07)` + 和紙パレット | `bubbleAnchor: (0.50, 0.05)` + 独自パレット | 不要 |
| 収録表情 / 動作 | 27 表情 / 53 既存動作（全直接一致） | 4 表情 / 10 直接動作 + 43 フォールバック動作（未解決 0） | 不要 |
| Android 15 実 Canvas 結果 | 18 感情 + 53 動作すべて反転 0・口パク欠落 0・閉眼貫通 0% | 7 ポーズすべて反転 0・首透明ギャップ **0 px**・読込失敗 0 | — |

---

## 3. 共通エンジンのハードコード監査

Phase 17 時点の `Stage4CharacterRenderer.java` / `AndroidCharacterCanvas.java` / `PortableCharacterController.java` におけるキャラクター固有ハードコード監査結果:

- **512px 固定の目・眉・口・耳・首・胴体座標:** **0 件**（全座標は `CharacterPack.Rig` の `[0..1]` 正規化値 × `baseWidth`/`baseHeight` および `eyeSpacing()` 相対比率で計算）。
- **キャラクター固有の色定数:** **0 件**（肌・影・白目・まつげ・眉・口・頬・涙・吹き出し色はすべて `rig.json` の `face.colors` / `bubbleTheme` / `humorAccents` から取得）。
- **認知・記憶・会話との分離:** `PortableCharacterController` は描画レイヤーのみを差し替え、`CompanionMemory` / `NarrativeMemory` / `TruthMaintenanceLayer` / `OccAppraisal` / `Store` / `Ai` の状態・SQLite スキーマには一切触れない（`CharacterPackLoaderTest` / `CharacterPackTest` / 30 分連続稼働中の動的パック切替で検証）。
- **破損・不足素材への fail-closed 保護:**
  - `CharacterPackLoader` が全ファイルの SHA-256 とバイト長を検証（実際に Phase 17 中、`rig.json` 更新直後に `manifest.json` 未同期状態で `CharacterPackException: byte size mismatch for rig.json` が即座に検知され、検証機構の有効性も実地確認済み）。
  - 欠損テクスチャ・破損 JSON・パス越境・サイズ超過時は直前の正常パックまたは `LEGACY` (`WebpMascot`) へ自動ロールバックし、クラッシュしない。

---

## 4. 新規キャラクター追加の作業量と手順

1. 基準立ち絵（透過 PNG/WebP、推奨 512×512 以上）とライセンス文書（`LICENSE.md`）を `engawa/app/src/main/assets/characters/<id>/` に配置。
2. `manifest.json` / `rig.json` / `expressions.json` / `motions.json` を作成（既存 `aurora_pixel` または `itako` をテンプレート複製、`tools/character_pack/editor.html` でランドマークをドラッグ調整可能）。
3. `python engawa/tools/character_pack/rehash_pack.py <dir>` と `python engawa/tools/character_pack/validate_pack.py <dir>` で整合性検証。
4. **Java コード変更量: 0 行**（`CharacterPackRegistry` の資産一覧からロード可能）。

詳細は [CHARACTER_PACK_AUTHORING_GUIDE.md](CHARACTER_PACK_AUTHORING_GUIDE.md) および `engawa/quality/phase17/boards/board_android15_packs_and_legacy.png` を参照してください。
