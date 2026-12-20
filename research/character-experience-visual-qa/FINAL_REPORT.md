# Engawa Character & Experience Quality Review — 最終報告書

- **作業ブランチ**: `research/character-experience-visual-qa`
- **検証基準コミット**:
  - `feature/portable-character-animation`: `5b66cfe`
  - `research/character-visual-consistency-stage4`: `4b6988a`
  - `feature/character-animation-engine-v2`: `90c312c`
  - `Phase 15`: `a30a2b8`
  - `Stage 12`: `481528d`
  - 採用済み UI/UX 設計参照 (`feature/immersive-veranda-ux`): `21ebee4`
  - `QUALITY_FREEZE.md` (`origin/main`): `147f6db`
- **品質凍結の遵守状況**: **完全遵守**（`main`・`engawa/` 製品コード・既存 UI・既存原画・他ブランチ・他 worktree・共有エミュレーター `emulator-5554` は一切変更・干渉していない）

---

## 1. エグゼクティブサマリー（総合判定）

**総合判定: `5b66cfe`（Portable Character Animation）は JVM ユニットテスト 712/712 件に合格しているものの、実ピクセル描画およびキャラクター交換に 6 件の P0（重大）不具合が存在するため、現状態での製品統合・既定有効化は不可（NO-GO）。**

712 件のユニットテストはすべてモック `CanvasAdapter` 上の呼び出し回数・座標有限性を検査しており、**実際のピクセル合成結果を 1 枚も目視検証していなかった**。今回、`AndroidCharacterCanvas` と同一契約の Java2D 実ピクセル描画ハーネス（[`harness/Java2dVisualQaRunner.java`](harness/Java2dVisualQaRunner.java)）で無改変の `Stage4CharacterRenderer.java` を実行し、全 6 枚の視覚検証ボードと実描画 GIF を生成・目視監査した結果、**Stage 4 JS (`4b6988a`) からの Java 移植時に深刻な視覚退行が混入していること**を明確に特定した（比較証拠: [`VISUAL_QA_BOARDS/06_before_after_stage4js_vs_5b66cfe.png`](VISUAL_QA_BOARDS/06_before_after_stage4js_vs_5b66cfe.png)）。

一方で、**キャラクター交換可能なパック基盤アーキテクチャ・破損 JSON 拒否・欠損テクスチャ耐性・30 分連続演算の数値安定性（メッシュ反転 0）・採用済み縁側 UX 設計の方向性**は健全であり、品質凍結解除後に P0 6 件＋主要 P1 を計画通り修正すれば、大幅な体験品質向上が見込める。

---

## 2. フェーズ別の主要結果

### Phase 1：実描画品質（[`VISUAL_QUALITY_REPORT.md`](VISUAL_QUALITY_REPORT.md)）
- **712 テスト再実行**: `:app:testDebugUnitTest` 実行確認済 — **133 クラス / 712 テスト成功（失敗 0・エラー 0・スキップ 0）**。
- **実ピクセル目視監査で発見した P0 不具合（4 件）**:
  1. **二重目・二重眉・二重口・瞬き貫通 (`QA-P0-01`)**: `Stage4CharacterRenderer.java:50,116,296-405` が原画の目口を消去せず手続き白目＋極小未クリップ虹彩・眉・口を重ね描きするため、`blink=1.0` でも閉じた瞼線の奥から開いた紅瞳が貫通する。
  2. **`drawOrder` 逆転 (`QA-P0-02`)**: `itako/rig.json:122-130`・`aurora_pixel/rig.json:91-98` で `bangs` が `brows`/`eyes` より先に描画され、眉・まつげが前髪の上に浮く。
  3. **左右まつげ非反転 (`QA-P0-03`)**: `Stage4CharacterRenderer.java:337` が X 座標を左右反転せず、`angry`/`sad` で両目が同方向に傾く。
  4. **斜め首クリップ断裁＋二重狐耳 (`QA-P0-04`)**: `Stage4CharacterRenderer.java:104-118` の回転座標内矩形クリップが傾き時に横髪と紅飾りを斜めに切断し（Stage 4 残存課題 `S4-RES-01` より悪化）、頭部静止耳＋可動耳メッシュで狐耳が二重化。

### Phase 2：キャラクター交換の検証（[`CHARACTER_PACK_COMPATIBILITY_REPORT.md`](CHARACTER_PACK_COMPATIBILITY_REPORT.md)）
- **`itako` (512×512) vs `aurora_pixel` (256×384) 実描画比較で発見した P0 不具合（2 件）**:
  5. **`aurora_pixel` 顔崩壊＋首 19px 分断 (`QA-P0-05`)**: `Stage4CharacterRenderer.java:326-402` の 512px 固定顔定数が `aurora_pixel` の目間隔 28px 内で衝突し巨大ゴーグル目＋浮遊口化。さらに `aurora_pixel/rig.json:17,30` で `neckPivot.y=0.44` と `torsoYs[0]=0.49` が噛み合わず約 19px の水平な首の隙間が発生。
  6. **感情丸め＋毎フレーム初期化 (`QA-P0-06`)**: `PortableCharacterController.java:118,137-148` が 8 種以上の感情を `idle` に丸め、毎フレーム `rig.setEmotion()` を呼ぶため `EmotionDynamics` の 6 段階遷移・余韻がリセットされる。
- **ロバスト性（合格）**: 破損 JSON 拒否・欠損テクスチャ無クラッシュ・パック切替後残留状態クリア・`LEGACY` 切り戻し設計は正常動作を確認。
- **ハードコード監査**: 共通エンジン側にキャラ固有の座標・色・ID ハードコード **39 件**（`itako/rig.json:35` の `bubbleAnchor=(0.58,0.26)` が額直撃の問題含む）。
- **新規パック作成作業量（実測基準）**: 最小構成（`aurora_pixel` 相当）JSON 4 本・404 行・テクスチャ 4 枚 (19.6 KB)、フル構成（`itako` 相当）JSON 4 本・1,956 行・テクスチャ 103 枚 (3.85 MB)。

### Phase 3：非言語ユーモアの品質（[`NONVERBAL_HUMOR_REVIEW.md`](NONVERBAL_HUMOR_REVIEW.md)）
- 指定 9 場面を実描画し目視検証（[`VISUAL_QA_BOARDS/05_phase3_9_nonverbal_humor.png`](VISUAL_QA_BOARDS/05_phase3_9_nonverbal_humor.png)）。
- **判定**: 視覚的伝達力「良〜中」は 3 場面のみ（大逆転・意外な展開・真剣静観）。残り 6 場面（同じ失敗・予想外れ・内輪ネタ・一瞬呆れ・笑い堪え・無言ツッコミ）は、①P0 二重顔ノイズ、②`Stage4CharacterRenderer.java:425-435` の手続きユーモア記号が茶色の頬ほくろ／傷に見える問題 (`QA-P1-01`)、③全原画で両手が湯呑み前に固定されジェスチャー表現できない構造制約 (`QA-P1-09`) により伝達力が弱い。
- 必要追加原画（手なし胴体ベース・汎用ジェスチャー手腕 5〜6 種・透過コミック記号・パーツ分離頭部）を [`DEFECTS_AND_POST_FREEZE_PLAN.md`](DEFECTS_AND_POST_FREEZE_PLAN.md) に一覧化。

### Phase 4：UI/UX の品質監査（採用済み `feature/immersive-veranda-ux` 方針を尊重）
- **縁側・長期利用**（[`UX_AUDIT_REPORT.md`](UX_AUDIT_REPORT.md)）: 和紙・墨・朱の落ち着いた世界観と昼/夕/夜の季節・時間演出、常設ボトムバー廃止による低ノイズ設計は優秀。要改善点は①飛び石上へのキャラ浮遊（座布団未接地）、②昼背景での白着物コントラスト低下、③夜背景での右狐耳白縁。
- **吹き出し**（[`BUBBLE_DESIGN_REVIEW.md`](BUBBLE_DESIGN_REVIEW.md)）: 4 種トーンの色・形差別化と 2 段階展開は好設計だが、①ツッコミ／驚き吹き出しと `idle` 表情の感情不整合、②折りたたみ内的考察の幅 ~82%×高さ ~25% 占有（ゲーム・動画常駐時の遮蔽過大リスク）、③左上 `(55,75)` 白点ノイズを要修正。
- **初回起動**（[`ONBOARDING_REVIEW.md`](ONBOARDING_REVIEW.md)）: プライバシー先行・透明な同意導線は優秀だが、①Step 3・Step 5 下部が固定フッターで切れスクロール手がかり無し、②Step 4 の予算 `100`/`1000` の日次/月次・通貨単位が不明瞭、③Step 5 の不自然な改行 `使いま\nす。`、④未許可時利用可能範囲の一覧提示不足を要改善。

### Phase 5：性能・Android 検証（[`PERFORMANCE_REPORT.md`](PERFORMANCE_REPORT.md)）
- **JVM 30 分シミュレーション**: `itako` (30/60FPS/LowPower)・`aurora_pixel` (60FPS) すべて有限値維持・メッシュ反転 0・30 分待機瞬き 532 回（平均 3.38 秒間隔）、モック計算 `p50 = 2.4〜6.2 µs`。
- **実ラスタライズ構造警告 (`QA-P1-03/04`)**: Java2D 実 512px 描画は `p50 = 14.707 ms / p95 = 43.185 ms / p99 = 54.168 ms`。`AndroidCharacterCanvas.java:130-165` は 1 フレーム 32〜48 回超の `clipPath + Matrix.setPolyToPoly` を呼ぶ一方、実装済みの `drawBitmapMesh` を未使用。また `defringeSafely()` は UI スレッド同期で 1MB 確保しつつ既定表情 1 枚しか処理しない。
- **未検証項目（明記）**:
  - **Android エミュレーター実 `Canvas`・PSS・GC・口パク・停止/再起動/権限撤回・30 分連続稼働**: **未検証 (UNVERIFIED)**（稼働中だった `emulator-5554` は DeepSeek 担当の共有環境のため制約に従い一切未使用）。
  - **Motorola edge 40 実機評価**: **未検証 (UNVERIFIED)**（未接続）。

---

## 3. 人間評価・主観品質の扱い

- **人間評価ツール**: 既存の Stage 4 ブラインド A/B 評価ページ [`research/character-visual-consistency-stage4/HUMAN_AB_EVALUATION.html`](../character-visual-consistency-stage4/HUMAN_AB_EVALUATION.html)（コミット `4b6988a`）を再利用対象として指定（重複ページは新設しない）。
- **実施人数**: **人間評価者 0 名**。
- **判定の留保**: 本報告における視覚品質・可愛さ・自然さ・ユーモア伝達力・煩わしさの所見は、すべて**自動計測および AI による目視技術監査**に基づくものであり、**人間による主観品質を証明済みとはしない**。品質凍結解除後の Phase A 修正完了後に人間 A/B 評価を実施すること。

---

## 4. 成果物一覧

### レポート・構造化データ
- [`FINAL_REPORT.md`](FINAL_REPORT.md) — 本書（総括報告書）
- [`VISUAL_QUALITY_REPORT.md`](VISUAL_QUALITY_REPORT.md) — Phase 1 実描画品質監査
- [`CHARACTER_PACK_COMPATIBILITY_REPORT.md`](CHARACTER_PACK_COMPATIBILITY_REPORT.md) — Phase 2 キャラクター交換・ハードコード・作業量監査
- [`NONVERBAL_HUMOR_REVIEW.md`](NONVERBAL_HUMOR_REVIEW.md) — Phase 3 非言語ユーモア 9 場面監査
- [`UX_AUDIT_REPORT.md`](UX_AUDIT_REPORT.md) — Phase 4 縁側・長期利用 UX 監査
- [`BUBBLE_DESIGN_REVIEW.md`](BUBBLE_DESIGN_REVIEW.md) — Phase 4 吹き出し設計監査
- [`ONBOARDING_REVIEW.md`](ONBOARDING_REVIEW.md) — Phase 4 初回起動フロー監査
- [`PERFORMANCE_REPORT.md`](PERFORMANCE_REPORT.md) — Phase 5 性能・Android 検証報告（未検証明記）
- [`DEFECTS_AND_POST_FREEZE_PLAN.md`](DEFECTS_AND_POST_FREEZE_PLAN.md) — 不具合優先度表・必要追加原画・品質凍結解除後計画
- [`DEFECTS_PRIORITY.json`](DEFECTS_PRIORITY.json) — 全 20 件（P0:6 / P1:9 / P2:5）の機械可読不具合一覧
- [`SHA256SUMS.txt`](SHA256SUMS.txt) — 追跡成果物の SHA-256 ハッシュ一覧

### 実描画比較画像・確認用動画（すべて目視確認済）
- [`VISUAL_QA_BOARDS/01_phase1_itako_actual_renders.png`](VISUAL_QA_BOARDS/01_phase1_itako_actual_renders.png) — `itako` 実描画 16 状態一覧
- [`VISUAL_QA_BOARDS/02_phase1_defect_zooms_and_veranda.png`](VISUAL_QA_BOARDS/02_phase1_defect_zooms_and_veranda.png) — 顔拡大不具合（二重目・瞬き貫通・首切断）＋縁側背景合成確認
- [`VISUAL_QA_BOARDS/03_phase2_itako_vs_aurora_swap.png`](VISUAL_QA_BOARDS/03_phase2_itako_vs_aurora_swap.png) — `itako` vs `aurora_pixel` 交換比較
- [`VISUAL_QA_BOARDS/04_phase2_aurora_zoom_bug.png`](VISUAL_QA_BOARDS/04_phase2_aurora_zoom_bug.png) — `aurora_pixel` 顔定数衝突・首 19px 隙間拡大
- [`VISUAL_QA_BOARDS/05_phase3_9_nonverbal_humor.png`](VISUAL_QA_BOARDS/05_phase3_9_nonverbal_humor.png) — 非言語ユーモア 9 場面実描画ボード
- [`VISUAL_QA_BOARDS/06_before_after_stage4js_vs_5b66cfe.png`](VISUAL_QA_BOARDS/06_before_after_stage4js_vs_5b66cfe.png) — **Before (Stage 4 JS `4b6988a`) vs After-Port (Portable Java `5b66cfe`) 実ピクセル左右比較**
- [`VISUAL_QA_BOARDS/phase1_2_5b66cfe_actual_qa.gif`](VISUAL_QA_BOARDS/phase1_2_5b66cfe_actual_qa.gif) — `5b66cfe` 実描画連続確認 GIF

### 再現ハーネス・スクリプト
- [`harness/Java2dVisualQaRunner.java`](harness/Java2dVisualQaRunner.java) — 無改変 `Stage4CharacterRenderer` を Java2D で実描画・計測するハーネス
- [`scripts/run_visual_qa_pipeline.py`](scripts/run_visual_qa_pipeline.py) — 検証ボード・GIF・ハードコード監査の一括再現スクリプト
