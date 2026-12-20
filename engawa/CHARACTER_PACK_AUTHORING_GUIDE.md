# Engawa キャラクターパック新規追加手順（Character Pack Authoring Guide）

Engawa のポータブル描画エンジン（`Stage4CharacterRenderer` + `CharacterPackLoader` + `CharacterPackRegistry`）は、**共通 Java エンジンや認知・記憶・会話システムのソースコードを 1 行も変更せず** に新しいキャラクター（解像度・頭身・顔比率・耳の有無・口形・吹き出し位置/色・動作対応範囲が異なる別イラスト）を追加・交換できる設計になっている。

---

## 1. ディレクトリ構成

アプリのアセット `engawa/app/src/main/assets/characters/<character_id>/` に以下を配置する（`<character_id>` は `[a-z0-9_]+`）：

```text
characters/<character_id>/
  manifest.json      # パック情報・対応動作/表情・テクスチャ一覧・全ファイル SHA-256
  rig.json           # 解像度・アンカー・胴体メッシュ・耳（任意）・顔比率・マスク・吹き出し・ユーモア記号
  expressions.json   # 表情スタイル→テクスチャ対応・alias・default・fallback
  motions.json       # 53 動作 ID の一部または全部・不足動作の fallback 連鎖
  LICENSE.md         # 素材ライセンス表記
  textures/
    idle.png (または .webp)
    ...
```

---

## 2. 必須設計契約（ハードコードゼロ・安全フォールバック）

1. **解像度・縦横比**: `rig.json` の `baseResolution`（`16..1024px`、例: `512x512`, `256x384`, `320x480`）を正本とし、すべての座標は `0.0..1.0` の正規化値で記述する。
2. **首と胴体の連続接続契約**:
   - `torsoMesh.ys[0] <= neckPivot.y + 0.01` となるよう胴体上端を首ピボット以上に重ね、頭部傾き時の隙間を防ぐ。
   - `masks.headClipPoly` で顎〜横髪の輪郭ポリゴンを指定すると、頭部回転時の横髪・装飾品の斜め切断を防げる。
3. **耳のないキャラクター対応**:
   - `ears` を空配列 `[]`、`limits.ear` を `0.0` とするだけで、共通エンジンは耳メッシュおよび静止耳消去を安全にスキップする（狐耳の前提なし）。
   - 可動耳を使う場合のみ `ears` 配列と `masks.earErasePolys`（頭部レイヤー側の静止耳を `clipOutPolygon` で非破壊消去）を併記する。
4. **目・眉・口の比率と二重顔防止**:
   - `face.metrics` の寸法はすべて両目間隔 `eyeSpacing` に対する比率。省略時は安全既定比率が自動計算される。
   - 既存静止画（目口入り）を使う場合は `masks.faceClearPolys` に正規化顔ポリゴンを指定し、`colors.skin` / `colors.skinShadow` を合わせる（フラット塗りキャラは両方を同一色にする）。省略時もランドマークから自動八角形クリアが生成される。
   - `drawOrder` は `["torso", ("ears"), "head", "eyes", "bangs", "brows", "mouth"]` の順で指定し、前髪が目・眉の上に自然に乗るようにする。
5. **吹き出し・ユーモア記号の個別定義**:
   - `bubbleAnchor` は頭上（例 `y: 0.06..0.10`）、`bubbleTheme` に `bg` / `border` / `text` / `accent` を設定可能。
   - `humorAccents` に `sparkAnchor` / `sweatAnchor` / `chuckleAnchor` と各色を指定する（顔内側ではなく頭上・こめかみ外側に配置）。
6. **不足動作・不足表情の安全な fallback**:
   - 53 動作すべてを収録する必要はない（最小 1 動作 `idle_alive` と 1 表情 `idle` で起動可能）。
   - `motions.json` の `fallbacks` と `manifest.json` の `fallbacks.default` により、未収録 ID は例外を投げず安全にフォールバックする。
7. **認知・記憶・会話システムとの完全分離**:
   - キャラクター交換は `PortableCharacterController.switchPack(packId)` 経由で描画リグ・テクスチャキャッシュのみ差し替える。`Store`・`CompanionMemory`・`NarrativeMemory`・`EmbodiedBody`・`AutonomyHost` への変更は不要であり、パック破損時は last-good パック維持または `LEGACY`（`WebpMascot`）へフェイルクローズする。

---

## 3. 追加後の検証コマンド

1. 全ファイルの SHA-256 とバイト数を `manifest.json` の `files` テーブルへ反映（`CharacterPackLoader` が起動時に全件検証する）。
2. JVM 回帰テストを実行し、共通エンジン無改変でロード・描画・フォールバック・メッシュ反転 0 を確認：
   ```powershell
   $env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
   cd engawa
   .\gradlew.bat :app:testDebugUnitTest --tests dev.engawa.anim.VisualQualityRecoveryRegressionTest --no-daemon
   ```
3. 実描画（Android 15 `Phase17AndroidCanvasVerificationDeviceTest` または Java2D ハーネス）で `idle`・`blink=1.0`・`angry`・`speak`・`tilt` の 5 状態を必ず**目視確認**すること。
