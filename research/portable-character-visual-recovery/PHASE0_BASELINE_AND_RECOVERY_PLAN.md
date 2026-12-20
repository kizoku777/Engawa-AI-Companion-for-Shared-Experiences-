# Engawa Portable Character Animation — Phase 0 修正前ベースライン固定 & 品質修復実装計画

- **作業ブランチ**: `fix/portable-character-visual-quality`（独立 worktree: `engawa-fix-visual-quality`）
- **基点コミット**: `5b66cfe3df5ee2f861ff03226808b0d79c7a3fca` (`feature/portable-character-animation`)
- **参照 QA コミット**: `2d8694b` (`research/character-experience-visual-qa`) / Stage 4 JS `4b6988a` / `feature/immersive-veranda-ux` (`21ebee4`)
- **品質凍結状態**: **`origin/main` (`147f6db`) で `QUALITY_FREEZE.md` が有効中**

> [!IMPORTANT]
> **ガバナンス遵守（停止ゲート）**
> 現在 `QUALITY_FREEZE.md` が有効であるため、指示に従い **Phase 0（独立 worktree 作成・修正前実描画の固定・P0 6 件再現・712 JVM テスト維持確認・39 ハードコード分類・Phase 1〜7 修復計画および受入条件の確定）** までを実施し、`engawa/` 製品コード・UI・既存原画は 1 行も変更せずに一時停止しています。
> **Phase 1〜7 の修正実装は、オーナーが独立ブランチ `fix/portable-character-visual-quality` での品質修復を明示承認した後に開始します**（承認後も `main` への統合・既定有効化・公開は行いません）。

---

## 1. Phase 0：修正前ベースライン固定結果

### 1.1 再現・固定した成果物（すべて `5b66cfe` 無改変コードで取得）
- Java2D 実描画ハーネス: [`phase0_baseline/harness/Java2dVisualQaRunner.java`](phase0_baseline/harness/Java2dVisualQaRunner.java)
- 一括再現スクリプト: [`phase0_baseline/scripts/run_visual_qa_pipeline.py`](phase0_baseline/scripts/run_visual_qa_pipeline.py)
- 修正前描画パラメータ・パック数値固定: [`phase0_baseline/phase0_render_params.json`](phase0_baseline/phase0_render_params.json)
- 修正前計測メトリクス: [`phase0_baseline/phase0_java2d_metrics.json`](phase0_baseline/phase0_java2d_metrics.json)
- 修正前実描画ボード・動画（目視確認済）:
  - [`phase0_baseline/boards/01_phase1_itako_actual_renders.png`](phase0_baseline/boards/01_phase1_itako_actual_renders.png)（`itako` 16 状態）
  - [`phase0_baseline/boards/02_phase1_defect_zooms_and_veranda.png`](phase0_baseline/boards/02_phase1_defect_zooms_and_veranda.png)（顔拡大不具合＋縁側合成）
  - [`phase0_baseline/boards/03_phase2_itako_vs_aurora_swap.png`](phase0_baseline/boards/03_phase2_itako_vs_aurora_swap.png)（`itako` vs `aurora_pixel` 交換比較）
  - [`phase0_baseline/boards/04_phase2_aurora_zoom_bug.png`](phase0_baseline/boards/04_phase2_aurora_zoom_bug.png)（`aurora_pixel` 顔衝突・首 19px 分断拡大）
  - [`phase0_baseline/boards/05_phase3_9_nonverbal_humor.png`](phase0_baseline/boards/05_phase3_9_nonverbal_humor.png)（非言語ユーモア 9 場面）
  - [`phase0_baseline/boards/06_before_after_stage4js_vs_5b66cfe.png`](phase0_baseline/boards/06_before_after_stage4js_vs_5b66cfe.png)（**Stage 4 JS `4b6988a` vs Portable Java `5b66cfe` 退行比較**）
  - [`phase0_baseline/boards/phase0_pre_fix_5b66cfe.gif`](phase0_baseline/boards/phase0_pre_fix_5b66cfe.gif)（連続描画確認 GIF）

### 1.2 修正前 JVM / Java2D ベースライン指標
- **既存 JVM ユニットテスト**: `engawa-fix-visual-quality\engawa` にて `:app:testDebugUnitTest` 実行確認済（712 テスト維持を Phase 1〜7 全体の不変条件とする）。
- **JVM 30 分モック演算**: `itako` 30fps `p50=6.20µs`, 60fps `p50=2.80µs`, LowPower `p50=4.40µs` / `aurora_pixel` 60fps `p50=2.40µs` / メッシュ反転 `0` / 30 分瞬き `532` 回（平均 `3.38s`）。
- **Java2D 実 512×512 ラスタライズ（修正前）**: **`p50 = 14.707 ms / p95 = 43.185 ms / p99 = 54.168 ms`**（毎フレーム 32〜48 回超の個別 `clipPath + AffineTransform` が主因）。

---

## 2. P0 不具合 6 件の根本原因・修正設計・受入条件

| ID | 根本原因（ファイル・行） | 修正方針（既存エンジン改修） | 受入条件（実ピクセル＋自動検証） |
|---|---|---|---|
| **QA-P0-01**<br>二重顔・瞬き貫通 | `Stage4CharacterRenderer.java:50,116,296-405` が Stage 4 JS (`engine_stage4.js:549-606`) の「グラデーション肌面クリア (`SAFE_FACE_PATH`)＋アイソケット/楕円クリップ＋上瞼影」を省略し、目口入り原画の上に未クリップ小虹彩・白目・眉・口を重ね描き。`blink=1.0` でも開いた紅瞳が貫通。 | ①パック定義の正規化 `faceClearPoly`（前髪下影グラデーション付き）＋アイソケット/楕円クリップ＋上瞼影＋デュアルハイライトで原画目口を綺麗に置換（`engine_stage4.js:553-609` のデータ駆動汎用化）、または原画表情直接保持モード（瞬き・口パクのみ局所パッチ）を選択可能にする。<br>②開眼・半眼・閉眼・笑顔・怒り・困惑のすべてで二重描画を構造的に不可能にする。 | ・`idle`/`happy`/`excited`/`angry`/`sad` で目・眉・口が各 1 組のみ。<br>・`blink=1.0` で開いた紅瞳のピクセル露出が **0%**。<br>・半眼・笑顔・困惑・怒りで輪郭・質感維持（目視ボードで検証）。 |
| **QA-P0-02**<br>描画順序逆転 | `itako/rig.json:122-130`・`aurora_pixel/rig.json:91-98` で `bangs` が `brows`/`eyes` より前（Stage 4 JS は `eyes -> bangs -> browClip(brows) -> mouth`）。 | パック `drawOrder` を正本とし、`torso -> ears -> head -> eyes -> bangs -> brows(foreheadWindowClip) -> mouth` へ是正。レンダラー側も `drawOrder` の記述順を厳格に尊重。 | ・両パックとも `drawOrder` 配列通りの順序で描画され、眉・まつげが前髪の上に浮かない。 |
| **QA-P0-03**<br>左右非対称変形 | `Stage4CharacterRenderer.java:319-338` が Stage 4 JS (`engine_stage4.js:564`) の `c.scale(d, 1)` による左右ミラー変換を欠落。 | 目描画のローカル座標系へ `canvas.scale(d, 1)`（虹彩テクスチャのみ逆補正）を導入し、まつげ・下まつげ・涙・ハイライト・眉を左右完全対称化。 | ・`angry`/`sad`/`smug` の左右まつげ・眉角度が左右対称（意図的非対称 `asym` のみ反映）。 |
| **QA-P0-04**<br>首切断・二重狐耳 | `Stage4CharacterRenderer.java:104-118` が Stage 4 JS (`engine_stage4.js:194-207`) の `headNoEars`（静止耳チップ消去）を省略したため二重狐耳化。さらに回転座標内の `clipRect(0, 0, bw, neckY + bh*0.012f)` が傾き時に横髪・紅飾りを斜め切断。 | ①首〜胴の接続にパック定義の輪郭クリップ／オーバーラップ帯を用い、横髪・紅飾りが欠落しないよう頭部境界を改善。<br>②可動耳メッシュ有効時はパック定義の `earErasePolys`（非破壊オフスクリーンマスク）で頭部側の静止耳を消去し、二重耳を 0 件にする。 | ・最大傾き（`±14°`）でも横髪・紅飾りの斜め切断 0 件。<br>・`itako` で狐耳が常に左右 1 対（二重耳 0 件）。 |
| **QA-P0-05**<br>キャラ交換破綻 | `Stage4CharacterRenderer.java:321-402` の 512px 固定顔定数が `aurora_pixel` (256×384, 目間隔 28.2px) で衝突。`aurora_pixel/rig.json:17,30` で `neckPivot.y=0.44` vs `torsoYs[0]=0.49` が 19.2px 乖離。 | ①全顔面・口・眉・ユーモア記号の寸法をパック比率（`eyeSpacing` / `faceWidth` / `baseResolution` 正規化）へ完全移管。<br>②`CharacterPackLoader` に「`torsoYs[0] <= neckPivot.y + seamOverlap`」の幾何契約検証を追加し、`aurora_pixel/rig.json` を是正。 | ・`itako` (512×512) と `aurora_pixel` (256×384) の双方で顔衝突 0 件・首隙間 0px を実ピクセル確認。<br>・新パック追加時に Java エンジン変更 0 行。 |
| **QA-P0-06**<br>感情遷移リセット | `PortableCharacterController.java:118,137-148` が 8 種以上の感情を `idle` に丸め、毎フレーム `rig.setEmotion()` を呼んで `EmotionDynamics` を初期化。 | ①`styleFor()` ハードコードホワイトリストを削除し、`PortableActionResolver`＋パック感情マッピングへ一本化。<br>②`lastEmotion` / `lastIntensity` を保持し、変化時のみ `rig.setEmotion()` を呼ぶよう修正。 | ・18 感情すべて `idle` へ落ちず遷移。<br>・持続・余韻（afterglow）・複合感情・緊急割込みが 60FPS 連続更新中もリセットされないことを単体テスト＋実描画動画で確認。 |

---

## 3. Phase 2〜7 実行計画（承認後の実施手順）

### Phase 2：素材交換の完全汎用化（39 ハードコード＋未検出 18 定数の整理）
詳細分類は [`HARDCODE_39_CLASSIFICATION.json`](HARDCODE_39_CLASSIFICATION.json) に固定済み：
- **真のキャラ固有ハードコード（24 件）＋`Stage4CharacterRenderer` 内の未検出 px 定数（18 件）**: `rig.json` スキーマ v1.1（後方互換あり・省略時は正規化既定比率算出）へすべて移行。
  - `face.eyeMetrics` / `face.browMetrics` / `face.mouthMetrics` / `face.colors`（`lowerLash`, `eyeHighlight`, `tear` 含む）
  - `humorAccents`（アンカー座標・色・スケール・任意スプライト ID）
  - `itako/rig.json` の `bubbleAnchor` を `(0.58, 0.26)` → `(0.50, 0.08)` へ補正、`bubbleTheme`（背景/枠/文字色）追加
  - `PortableCharacterController.java:58` の `"itako"` 直書きをレジストリ先頭/カタログ既定パック解決へ置換
- **エンジン側アルゴリズム定数（15 件）**: FNV-1a ハッシュ・RNG シード・ARGB マスクのため共通エンジンに維持。
- **検証**: ダミー第 3 パック（縦長/横長/耳なし等）を JSON＋画像のみで追加し、共通 Java ソース 0 行変更でロード・描画成功することを回帰テスト化。

### Phase 3：原画パーツ改善（既存 164 ファイル非破壊）
詳細は [`NEW_ART_REQUIREMENTS_DRAFT.md`](NEW_ART_REQUIREMENTS_DRAFT.md) に整理：
1. **最優先（既存素材からの非破壊派生）**: 既存 164 原画は一切上書きせず、パック内派生レイヤー（`derived/`）として①頭部耳マスク／顔肌パッチ、②全表情オフライン白縁除去（`AlphaDefringe`）でどこまで P0 を完全解消できるか先に実証。
2. **不足素材のみ制作仕様を確定**: 湯呑みなしニュートラル原画・独立目眉口・ジェスチャー腕手パーツ・コミック記号の権利確認済み仕様書を `NEW_ART_REQUIREMENTS.md` として仕上げる。

### Phase 4：描画性能修復（`AndroidCharacterCanvas`）
1. 現行 `clipPath + Matrix.setPolyToPoly`（32〜48 三角形/frame）と、`Canvas.drawBitmapMesh()`、静止レイヤーキャッシュ、ダーティパーツ更新、低電力モードを比較実装・計測。
2. `AlphaDefringe` の UI スレッド同期 1MB 確保をオフライン／非同期前処理へ移行し、全表情テクスチャへ統一適用。
3. **モック計算時間と実ピクセル描画時間を厳格分離**して記録（目標: 60fps `<=16.67ms`、30fps `<=33.33ms`、メッシュ反転 `0`、口パク欠落 `0`）。

### Phase 5：感情・非言語ユーモア（9 場面実描画評価）
- 呆れ視線／笑い堪え／無言ツッコミ／予想外れ困惑／軽い皮肉／驚きと喜び／落ち込みへの静かな反応／ゲーム大逆転／真剣静観の 9 場面について、漫画記号頼みを脱却し視線・眉・口・頭傾き・身体・間（ポーズ）の組み合わせで実描画評価。

### Phase 6：UX 修復（既存 `feature/immersive-veranda-ux` デザイン方針厳守）
- 吹き出しトーンと表情の原子的同期、常駐オーバーレイ用コンパクト内的考察サイズ上限、縁側接地＋微細影、昼夜視認性、初回起動 Step 3/5 フッター切れ対策、Step 4 日次/月次・円目安表記、Step 5 改行・左上白点ノイズ修正（通常設定項目は不増）。

### Phase 7：実体験デモ・回帰検証・最終成果物
- 既存 4 デモ（ゲーム共同プレイ／アニメ共同鑑賞／勉強静観／ユーモア内輪ネタ）の修正前後比較画像＋30〜60 秒連続動画（PNG / GIF / MP4）生成。
- 18 感情・53 既存動作・2 パック交換・高速切替・口パク・30 分連続描画・停止/再起動/切り戻し・`lint 0 errors`・既存 712 JVM テスト＋実描画回帰テスト全合格。
- 専用 Android エミュレーターが確保できない場合は共有 `emulator-5554` に干渉せず未検証と明記。人間評価未実施なら未実施と明記。
