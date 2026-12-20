# 不具合一覧・必要追加原画・品質凍結解除後の改善実装計画

- **基準文書**: `QUALITY_FREEZE.md`（`origin/main` `147f6db`）
- **厳守事項**: 本計画は **品質凍結解除後（Issue #21 の 5 件の Android 15 回帰修正完了後）** に着工するための技術設計であり、品質凍結期間中は製品コード・UI・原画を一切変更しない。
- **機械可読データ**: [`DEFECTS_PRIORITY.json`](DEFECTS_PRIORITY.json)

---

## 1. 不具合一覧と優先順位（全 20 件：P0 6 件 / P1 9 件 / P2 5 件）

### P0（製品統合ブロッカー：実描画破綻・キャラクター交換破綻・状態リセット）

| ID | 領域 | 概要 | 該当箇所 | 視覚証拠 |
|---|---|---|---|---|
| **QA-P0-01** | Phase 1 描画 | **二重目・二重眉・二重口・瞬き貫通**（原画の目口を消さず白目＋極小虹彩＋眉口を上書き） | `Stage4CharacterRenderer.java:50,116,296-405` | `01`, `02`, `06` |
| **QA-P0-02** | Phase 1 描画 | **`drawOrder` 逆転で眉・目が前髪の上に浮く** | `itako/rig.json:122-130`, `aurora_pixel/rig.json:91-98` | `02`, `06` |
| **QA-P0-03** | Phase 1 描画 | **左右まつげ非反転**（`angry`/`sad` で両目とも同方向に傾く） | `Stage4CharacterRenderer.java:337` | `01`, `02` |
| **QA-P0-04** | Phase 1 描画 | **頭部回転時の斜め首クリップ切断（横髪・紅飾り断裁）＋二重狐耳** | `Stage4CharacterRenderer.java:104-118` | `02`, `06` |
| **QA-P0-05** | Phase 2 交換 | **`aurora_pixel` (256×384) で 512px 固定顔定数が衝突（ゴーグル目＋浮遊口）＋首〜胴 19px 空白分断** | `Stage4CharacterRenderer.java:326-402`, `aurora_pixel/rig.json:17,30` | `03`, `04` |
| **QA-P0-06** | Phase 2 制御 | **`PortableCharacterController` が 8 種以上の感情を `idle` に丸め、毎フレーム `rig.setEmotion()` でダイナミクスを初期化** | `PortableCharacterController.java:118,137-148` | `CHARACTER_PACK_COMPATIBILITY_REPORT.md` |

### P1（体験品質の大幅低下：ユーモア・性能・UX 整合性）

| ID | 領域 | 概要 | 該当箇所 |
|---|---|---|---|
| **QA-P1-01** | Phase 3 ユーモア | 手続き的ユーモア記号（汗・呆れ線）が茶色の「頬のほくろ／引っかき傷」に見える | `Stage4CharacterRenderer.java:425-435` |
| **QA-P1-02** | Phase 2 交換 | 共通エンジン内のキャラ固有ハードコード 39 件（色・座標・`"itako"` 既定値）＋`itako` `bubbleAnchor` が額 (`y=0.26`) を指す | `Stage4CharacterRenderer.java`, `PortableCharacterController.java:58`, `itako/rig.json:35` |
| **QA-P1-03** | Phase 5 性能 | 1 フレーム 32〜48 回超の `clipPath + Matrix.setPolyToPoly`（Java2D 実描画 `p95=43.2ms`）。実装済み `drawBitmapMesh` 未使用 | `AndroidCharacterCanvas.java:130-165` |
| **QA-P1-04** | Phase 1/5 描画 | `AlphaDefringe` が既定表情 1 枚にしか適用されず、UI スレッド同期で 1MB 一時配列を確保 | `AndroidCharacterCanvas.java:65-92` |
| **QA-P1-05** | Phase 4 吹き出し | ツッコミ／驚き吹き出し表示時にキャラ表情が平穏 `idle` のまま（感情不整合）＋左上 `(55,75)` 白点ノイズ | `feature/immersive-veranda-ux` (`after_09_bubble_*`) |
| **QA-P1-06** | Phase 4 吹き出し | 折りたたみ内的考察吹き出しが画面幅 ~82%×高さ ~25% を占有（ゲーム・動画常駐時の遮蔽過大） | `feature/immersive-veranda-ux` (`after_09_bubble_insight_collapsed`) |
| **QA-P1-07** | Phase 4 縁側 | 縁側画面でキャラが座布団の上の飛び石に浮遊・昼背景で白着物コントラスト低下・夜背景で右狐耳白縁 | `feature/immersive-veranda-ux` (`after_03`, `after_05`) |
| **QA-P1-08** | Phase 4 初回起動 | Step 3・Step 5 下部操作が固定フッターで切れスクロール手がかり無し／Step 4 `100`/`1000` の単位・日次/月次ラベル不明瞭／Step 5 改行 `使いま\nす。` | `feature/immersive-veranda-ux` (`after_08_onboard_step3/4/5`) |
| **QA-P1-09** | Phase 3 ユーモア | 全上半身原画で両手が湯呑み・袖前に固定され、9 場面中 6 場面で身振り・ツッコミ・笑い堪えの判別力が不足 | 原画構成・`NONVERBAL_HUMOR_REVIEW.md` |

### P2（継続品質・回帰防止・未検証解消）

| ID | 領域 | 概要 |
|---|---|---|
| **QA-P2-01** | 自動 QA | モック `Canvas` 以外の実ピクセル回帰テスト（ゴールデン画像比較）が CI に存在しない |
| **QA-P2-02** | 性能 | `AndroidCharacterCanvas` の 16MB 固定 LRU キャッシュが将来 1024px パックでスラッシングする懸念 |
| **QA-P2-03** | 初回起動 | 権限／API キー未許可時の利用可能機能まとめが Step 3〜5 内で一望できない |
| **QA-P2-04** | 実機検証 | 専用 Android エミュレーターおよび Motorola edge 40 実機での実 `Canvas`・PSS・GC・30 分連続稼働が未検証 |
| **QA-P2-05** | 人間評価 | 人間評価者 0 名のため、主観品質（可愛さ・自然さ・煩わしさ）が未証明 |

---

## 2. 必要な追加原画・派生素材の一覧

※既存原画の破壊的改変は禁止。以下はすべてキャラクターパック（`characters/<id>/`）内の追加レイヤー／派生素材として整備する（キャラクター交換可能構造を維持）。

| 優先度 | 素材種別 | 内容・用途 | 解消する課題 |
|---|---|---|---|
| **必須 (P0)** | **パーツ分離ベース素材（`face_blank` / `ears_separate` / `back_hair_separate`）** | 目・眉・口・狐耳を除去した頭部ベース＋独立した左右耳・前髪・横髪レイヤー | 二重目・瞬き貫通・二重狐耳・斜め首切断 (`QA-P0-01/02/04`) |
| **必須 (P0)** | **パック共通仕様の目・口スプライトまたはマスク定義** | `rig.json` から比率参照できる開眼/半目/閉眼/笑顔目・口形セット（`itako` / `aurora_pixel` 双方） | 解像度非依存の表情描画と自然な瞬き (`QA-P0-01/05`) |
| **推奨 (P1)** | **手なしニュートラル胴体ベース（1 枚）** | 湯呑みを持たない標準の上半身ベース | 身振り差し替えの土台 (`QA-P1-09`) |
| **推奨 (P1)** | **汎用ジェスチャー手腕パーツ（5〜6 枚）** | ①ツッコミ指差し／手刀、②口元を押さえる（笑い堪え・照れ）、③ガッツポーズ（大逆転）、④顎に手（考察・静観）、⑤額に手（同じ失敗・呆れ） | 非言語ユーモア 9 場面の視覚伝達力を劇的に向上 (`QA-P1-09`) |
| **推奨 (P1)** | **透過コミック記号スプライト（4〜5 枚）** | 水色汗滴、頬紅グラデーション、キラキラ、青筋/驚嘆符、疑問符（パックごとの頭頂/こめかみアンカー配置） | 頬ほくろ/傷に見える手続き描画の置換 (`QA-P1-01`) |
| **任意 (P2)** | **縁側着座ポーズ差分（1 枚）** | 座布団に自然に座る縁側ホーム専用下半身差分 | 縁側浮遊感の解消 (`QA-P1-07`) |

---

## 3. 品質凍結解除後の改善実装計画（3 フェーズ構成）

`QUALITY_FREEZE.md` 解除（Issue #21 完了）後に、既存設計方針（`feature/immersive-veranda-ux` の縁側 UX 契約・`feature/portable-character-animation` のキャラクター交換構造・既存 53 動作互換・通常設定項目の不増・`LEGACY` ロールバック可能性）を厳守して段階実施する。

### Phase A：描画エンジン・キャラクター交換 P0 修正（最優先・1〜2 スプリント）

1. **`Stage4CharacterRenderer.java` の描画パイプライン是正** (`QA-P0-01/02/03/04/05`, `QA-P1-01/02`)
   - `drawOrder` を `backHair -> torso -> ears -> head -> eyes -> brows -> mouth -> bangs -> accents` へ是正。
   - 「原画保持モード（表情テクスチャ切替＋瞬き/口パク局所パッチ）」と「パーツ分離モード（`face_blank`＋データ駆動目口）」を明確分離し、二重描画を構造的に不可能にする。
   - まつげ X 座標を左右符号 `d` で正しくミラー反転。
   - 全顔面寸法・色・アンカーを `rig.json` の正規化パラメータ（`faceWidth` / `eyeDistance` 基準）へ完全移管し、共通エンジン内の 39 件のキャラ固有ハードコードを 0 件にする。
   - 頭部〜首のクリッピングをフェザー境界／輪郭ポリゴン化し、斜め切断を除去。
2. **`PortableCharacterController.java` とパック定義修正** (`QA-P0-05/06`, `QA-P1-02`)
   - `styleFor()` のホワイトリスト丸めを廃止し、`PortableActionResolver` / パック定義駆動へ統一。
   - `update()` 内の毎フレーム `rig.setEmotion()` 呼び出しを「変化時のみ呼ぶ」よう修正し、`EmotionDynamics` の 6 段階時間モデルと余韻を回復。
   - `aurora_pixel/rig.json` の `torsoYs[0]` を `neckPivot.y` と重複させ 19px 首隙間を解消。`itako/rig.json` の `bubbleAnchor` を `(0.50, 0.08)` 付近へ補正。
3. **CI 実ピクセル回帰テスト追加** (`QA-P2-01`)
   - 本 QA で作成した `Java2dVisualQaRunner` 相当のヘッドレス実描画スナップショット検証を JVM テストへ組み込み、`itako` と `aurora_pixel` の 5 代表状態（`idle` / `blink=1.0` / `angry` / `speak` / `tilt`）の目口二重化・首分離・白縁を自動検知できるようにする。

### Phase B：描画最適化・既存 UX 方針に沿った仕上げ（1 スプリント）

1. **Android `Canvas` 描画・デフリンジ最適化** (`QA-P1-03/04`, `QA-P2-02`)
   - 胴体・髪・耳グリッド描画を `drawTexturedTriangle` 反復から `Canvas.drawBitmapMesh` へ移行し、実機フレーム時間を計測比較。
   - `AlphaDefringe` をオフライン前処理またはバックグラウンド読み込みスレッドへ移動し、全表情テクスチャへ統一適用。
2. **縁側・吹き出し・初回起動の既存 UI 微調整** (`QA-P1-05/06/07/08`, `QA-P2-03`)
   - 既存の縁側デザイン方針（和紙・墨・朱・余白）は一切置き換えず、キャラ接地アンカー＋微細接地影、昼背景コントラスト微調整のみ実施。
   - 吹き出しトーンと表情/動作の原子的同期を強制し、常駐オーバーレイ用のコンパクト内的考察サイズ上限を適用、左上 `(55,75)` 白点ノイズを除去。
   - 初回起動 Step 3/5 にスクロール余白・フェード表示、Step 4 に「1日上限 / 月間上限」日本語ラベル、Step 5 改行調整を追加（ステップ数は増やさない）。

### Phase C：専用 Android 実証・追加原画反映・人間 A/B 評価（1 スプリント）

1. **専用 Android エミュレーター & Motorola edge 40 実機検証** (`QA-P2-04`)
   - DeepSeek 担当とは独立した AVD および実機で 30/60FPS 実 `Canvas` 描画、PSS、GC、口パク維持、停止/再起動/権限撤回、30 分連続稼働を実測し、Phase 12 `WebpMascot` 基準以内であることを確認。
2. **追加原画（手なし胴体＋汎用ジェスチャー 5〜6 種＋コミック記号）のパック導入** (`QA-P1-09`)
   - パック互換スキーマのまま非言語ユーモア 9 場面を再撮影・再検証。
3. **ブラインド人間 A/B 評価の実施** (`QA-P2-05`)
   - Stage 4 の既存評価ツール [`research/character-visual-consistency-stage4/HUMAN_AB_EVALUATION.html`](../character-visual-consistency-stage4/HUMAN_AB_EVALUATION.html) を再利用し、旧版（`LEGACY` / `5b66cfe`）と修正版をランダム順で人間評価し、主観品質（自然さ・可愛さ・一貫性・感情理解・煩わしさ・ユーモア）の合格を確認したうえで既定フラグ切替を判断する。
