# Visual Fix Report — P0 不具合 6 件の根本修復と実ピクセル検証

- **作業ブランチ**: `fix/portable-character-visual-quality`（基点 `5b66cfe`）
- **修復方針**: 新規エンジン開発禁止・既存 `Stage4CharacterRenderer` / `CharacterPack` / `CharacterPackLoader` / `AndroidCharacterCanvas` / `PortableCharacterController` の根本修復。既存原画 164 ファイルは 1 バイトも上書きせず維持。

---

## 1. P0 不具合 6 件の修復内容と実ピクセル確認結果

| ID | 修正前の症状 (`5b66cfe`) | 根本修復（変更ファイル） | 実ピクセル目視確認結果 |
|---|---|---|---|
| **QA-P0-01**<br>二重顔・瞬き貫通 | 原画の目口を消さず白目＋極小虹彩＋眉口を上書き。`blink=1.0` でも閉眼線奥から開いた紅瞳が貫通。 | `CanvasAdapter` / `AndroidCharacterCanvas` に `fillPolygonVerticalGradient`・`fillEyeSocket`・`clipEyeSocket`・`clipOval`・`drawVerticalGradientRect`・`drawRadialGlow`・`drawClosedPolygon` を追加。`Stage4CharacterRenderer.drawHeadLayer()` でパック定義 `faceClearPolys`（前髪下影グラデーション）で焼き込み顔を消去し、クリップ済み虹彩＋上瞼影＋デュアルハイライトを描画。`blink=1.0` 時はソケット・虹彩を完全スキップ。さらに `faceClearPolys` 有効時は基準ニュートラル原画 (`defaultExpression`) をベースに固定し、`sleep` 等の顎ズレも解消。 | **解消確認済**<br>[`01_before_after_p0_itako.png`](VISUAL_RECOVERY_BOARDS/01_before_after_p0_itako.png)<br>[`02_after_18_emotions_itako.png`](VISUAL_RECOVERY_BOARDS/02_after_18_emotions_itako.png) |
| **QA-P0-02**<br>描画順序逆転 | `drawOrder` が `bangs` を `brows`/`eyes` より先に描画し、眉・まつげが前髪の上に浮遊。 | `itako/rig.json`・`aurora_pixel/rig.json` の `drawOrder` を `torso -> (ears) -> head -> eyes -> bangs -> brows -> mouth` へ修正。`Stage4CharacterRenderer` はパック `drawOrder` を正本とし、`bangsPolys`（前髪ポリゴン）と `browClipPolys`（前髪の隙間窓クリップ）で前後関係を完全再現。 | **解消確認済**<br>[`01_before_after_p0_itako.png`](VISUAL_RECOVERY_BOARDS/01_before_after_p0_itako.png) |
| **QA-P0-03**<br>左右非対称変形 | `strokeQuad(-18.5f, ...)` が左右符号 `d` で X 反転されず、`angry`/`sad` で両目が同方向に傾く。 | `Stage4CharacterRenderer.drawEyes()` でローカル目座標系に `canvas.scale(d, 1f)` を適用（虹彩テクスチャ描画時のみ逆補正）。まつげ・ウィング・下まつげ・涙を完全左右対称化。 | **解消確認済**<br>[`01_before_after_p0_itako.png`](VISUAL_RECOVERY_BOARDS/01_before_after_p0_itako.png)（`angry` 段） |
| **QA-P0-04**<br>首切断・二重狐耳 | 回転座標内 `clipRect` が傾き時に横髪・紅飾りを斜め切断。頭部静止耳＋可動耳メッシュで二重狐耳。 | ①胴体上端の回転係数 (`0.50`) と頭部回転 (`0.64`) を滑らかに連動させ、パック定義 `headClipPoly`（顎〜横髪輪郭）で斜め切断を除去。<br>②可動耳有効時は `clipOutPolygon(earErasePolys)` で頭部側の静止耳を非破壊消去し二重耳 0 件化。 | **解消確認済**<br>[`01_before_after_p0_itako.png`](VISUAL_RECOVERY_BOARDS/01_before_after_p0_itako.png)（`Tilt +14°` 段） |
| **QA-P0-05**<br>キャラ交換破綻 | 512px 固定顔定数が `aurora_pixel` (256×384, 目間隔 28px) で衝突しゴーグル目化。`neckPivot.y=0.44` vs `torsoYs[0]=0.49` で 19px 首隙間。 | ①`Stage4CharacterRenderer` の全顔・口・眉・視線・ユーモア寸法を `eyeSpacing` / `faceMetrics` 比率へ完全移管。<br>②`aurora_pixel/rig.json` の `neckPivot.y` を実顎位置 `0.50` へ補正し、`faceClearPolys`・`bangsPolys`・フラット `skinShadow` を設定。 | **解消確認済**<br>[`03_before_after_p0_05_aurora_swap.png`](VISUAL_RECOVERY_BOARDS/03_before_after_p0_05_aurora_swap.png)（首透過 0px を自動テストでも固定） |
| **QA-P0-06**<br>感情遷移リセット | `PortableCharacterController.styleFor()` が 8 種以上の感情を `idle` に丸め、`update()` が毎フレーム `rig.setEmotion()` を呼んで `EmotionDynamics` を初期化。 | `styleFor()` ハードコードホワイトリストを削除し、`resolveRigEmotion()` で全 27 スタイルを保持。`lastAppliedEmotion`/`lastAppliedIntensity` を記録し、変化時のみ `rig.setEmotion()` を呼ぶよう修正。 | **解消確認済**<br>`PortableControllerRecoveryTest` で 16 感情保持を固定 |

---

## 2. 実ピクセル目視監査の過程で追加捕捉・修正した不具合

モック `Canvas` テストでは一切検出されず、実ピクセルボードの目視確認によってのみ発見・即時修正した 3 件：

1. **開口ポリゴン末尾ゼロ座標線 (`lipScratch` 配列長ミス)**: 初回修正後の `02_after_18_emotions_itako.png` 目視確認で、開いた口から左上 `(0, 0)` へ細い黒線が走る不具合を発見。`lipScratch` 配列サイズを `68*2` → `66*2`（`buildLipPoly` の実頂点数 66 に一致）へ修正し、`VisualQualityRecoveryRegressionTest` に `(0, 0)` 頂点禁止アサーションを追加。
2. **`sleep` 表情時の顎下わずかなズレ**: `faceClearPolys` は基準 `idle` 原画にキャリブレーションされているため、別表情テクスチャのわずかな頭位差で顎下に微細ズレが発生していた。複合顔クリア有効時は基準ニュートラル原画をベースに統一することで全 18 感情の輪郭・顎ラインを完全一致させた。
3. **`aurora_pixel` 顔クリアの六角グラデーション段差**: フラット塗りキャラの `skinShadow` を `#D9B79E` → `#F2D6BE`（`skin` と同一）へ揃えることで、顔クリア境界を完全に不可視化。
