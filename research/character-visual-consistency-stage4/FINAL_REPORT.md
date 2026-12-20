# Engawa Character Visual Consistency Stage 4 — 最終研究報告書 (`FINAL_REPORT.md`)

- **研究ブランチ**: `research/character-visual-consistency-stage4`
- **基点コミット**: `90c312c0817293c8639f3531fbe79bbc617097be` (`feature/character-animation-engine-v2`)
- **必須参照固定点**: Stage 1 (`ea30874`), Stage 2 (`0e66a13`), Stage 3 (`c68478f`), Engine V1 (`6cfc0c4`), Engine V2 (`90c312c`), Phase 14 (`9b9745e`), Embodied Lab (`d186021`) — いずれも未変更維持
- **制約遵守**: Colab GPU 未使用 / 有料 API 0 回 / 新規有料素材 0 / `main`・既存タグ・既存ブランチ未変更 / 既存原画 164 ファイル無改変 / 個人データ未使用 / 実描画フレームを直接目視確認

---

## 1. 原画の確認件数（Phase 1）
- `engawa/app/src/main/assets/` 配下の **全 164 画像ファイル** を全数監査（ユニーク SHA-256 **142 種**、重複グループ **19 組**）。
- A〜E 分類: **A: 58 / B: 68 / C: 10 / D: 4 / E: 24**（`ASSET_INVENTORY.csv`, `ASSET_QUALITY_MATRIX.csv`, `VISUAL_DEFECTS.json`, `CHARACTER_REFERENCE.md`）。
- 5 枚のコンタクトシート（`ASSET_CONTACT_SHEETS/01〜05`）を生成し、基準原画 `idle.webp`・正面 27 表情・拡張 47 ポーズ・欠陥拡大図を目視確認した。

## 2. 視覚的に確認したフレーム数（Phase 3, 6, 7, 9）
- **実ブラウザ（ヘッドレス Microsoft Edge 159 CDP）キャプチャ総数**:
  - V2 Baseline 4 デモ全編: **1,816 フレーム**（RGBA PNG）
  - Stage 4 改善版 (Method G) 4 デモ全編: **1,816 フレーム**（RGBA PNG）
  - Phase 6 A〜G 7 方式アブレーション: **840 フレーム**（120 フレーム × 7 方式）
  - Phase 7 18 感情・非言語ユーモア A/B 静止画: **36 フレーム**
  - **合計 4,508 実ブラウザ描画フレームを自動計測**し、うちコンタクトシート・最悪フレームボード・Before/After 拡大比較・18 感情ブラインド/字幕ありボードに含まれる **計 96 枚以上の実描画パネルを直接目視確認**した。

## 3. 発見した不具合（V2 実描画・遷移監査で確定した 7 件）
1. **`HAIR_MASK_PATH` 3 重描画による前髪ゴースト**（`engine.js:1425-1438, 1523`）
2. **狐耳の誤座標回転 `(228/374, 178)`**（実際の狐耳 `y=56..162` ではなく側頭髪に円形切り欠きを生成）
3. **足元支点の 53px ズレ `(256,460)` vs 実足元 `(309,487)`**（4 デモ最大足元ズレ **14.0〜20.0 px**、全身一枚板回転）
4. **頭部と胴体の関節分離欠如**（首ピボット `(307,274)` 不在）
5. **53×53（2,809 通り）遷移の高 jerk スパイク**（60FPS 中央値 jerk **61,165**、高 jerk >45,000 が **2,173 / 2,809 = 77.4%**）
6. **平坦 `#fee8dd` 肌塗潰し・均一まつげ・半眼横線スリット・白丸涙・白縁・`emotionPower<=1.5` はみ出し・固定眉マスク衝突**
7. **ループ境界 `resetForDemo()` による状態リセット跳び**

## 4. 修正した不具合（Stage 4 統合版 Method G）
- 上記 **7 件すべてを `IMPROVED_RENDERER/engine_stage4.js` で修正・実証**（`FAILURE_CASES.json` の `S4-FIX-01〜07`）。
- 動作振幅を縮めるごまかしは行わず、接地 4×4 胴体メッシュ＋真の狐耳 `(242,134)/(354,132)` 2×2 メッシュ＋加速度/jerk 制約付き臨界減衰スプリング＋額影保持顔合成＋ユーモア視認性強化を統合した。

## 5. 改善前後の定量比較（V2 vs Stage 4 Method G）

| 指標 | V2 Baseline | Stage 4 Integrated (G) | 改善効果 |
|---|---:|---:|---|
| 最大足元ドリフト (`game`/`anime`/`study`/`humor`) | 20.0 / 19.0 / 14.0 / 20.0 px | **1.0 / 1.0 / 1.0 / 1.0 px** | **−92.9%〜−95.0%** |
| 顔フレーム間 SSIM 平均（4 デモ） | 0.9530〜0.9606 | **0.9674〜0.9750** | 全4デモで向上 |
| 切替最大ちらつき `1-SSIM` (`study` / `humor`) | 0.0904 / 0.1970 | **0.0266 / 0.1051** | **−70.6% / −46.6%** |
| 53×53 (2,809通り) 60fps 遷移 jerk 中央値 | 61,165 | **27,727** | **−54.7%** |
| 53×53 高 jerk (>45,000) 件数 | 2,173 / 2,809 (77.4%) | **0 / 2,809 (0.0%)** | **−100% 根絶** |
| 53×53 平均動作振幅（豊かさ維持確認） | 7.58 | **6.51** | 振幅を保ちつつ滑らか化 |
| 発話口パク欠落（全 945 発話フレーム） | 0 | **0** | 保護完全維持 |
| メッシュ三角形反転（Edge + Java 2h 計 2,073万三角形） | N/A | **0** (`J ∈ [0.881, 1.113]`) | 破綻ゼロ保証 |
| Edge 60fps ソフトウェア描画 p50 / p95 / 16.67ms超 | 1.1ms / 1.4ms / 0 | **1.5ms / 1.9–2.0ms / 0** | +0.44ms（60fps予算の9.4%） |
| Java 2時間 60fps 頂点＋物理 p99 / GC | 0.20µs / 0 | **2.30µs / 1** | 60fps予算の 0.014% |

## 6. 改善前後の画像・動画の保存場所
- **すべて `research/character-visual-consistency-stage4/DEMOS/` に保存し、全ハッシュを `DEMOS/MEDIA_INVENTORY.json` および `SHA256SUMS.txt` に記録**:
  - 40秒 Before/After 品質ショーケース動画: `DEMOS/stage4_quality_showcase_40s.mp4`, `DEMOS/stage4_quality_showcase_40s.gif`
  - 4デモ別 Before/After 並置比較動画（各 ~4.5 MB）: `DEMOS/{game_coplay,anime_coview,study_focus,humor_inside_joke}_before_after_{compare.mp4,preview.gif}`
  - 最悪フレーム拡大 Before/After 比較: `DEMOS/worst_frames_before_after.png`
  - 18 感情・ユーモア比較ボード（ブラインド＆字幕あり）: `DEMOS/emotion_18_compare_blinded.png`, `DEMOS/emotion_18_compare_subtitled.png`
  - 透過 PNG 連番キーフレーム（12枚）: `DEMOS/transparent_seq/*.png`
  - 人間ブラインド A/B 評価 HTML: `HUMAN_AB_EVALUATION.html`
- **ローカル中間フレーム（`.gitignore` 除外、GitHub 非コミット）**:
  - `.cache/v2_real_frames/`, `.cache/stage4_real_frames/`, `.cache/ablation_frames/`, `.cache/emotion_humor_stills/`（`REPRODUCE.md` のスクリプトで完全再生成可能）。

## 7. 未解決の視覚的問題（誠実な残存課題）
1. **`y=280` 付近の左後ろ髪水平シーム (`S4-RES-01`)**: `worst_frames_before_after.png` の拡大目視で確認。首ピボット頭部クリップ（`y<=280`）が長く垂れた左後ろ髪を横切るため、大きな首傾げ時に左髪にわずかな水平段差が見える。Phase 15 では後ろ髪を胴体背後の独立メッシュへ分離するかソフトフェザーマスク化する。
2. **元原画 `idle.webp` 自体の縦スジと湯呑み保持 (`S4-RES-02`)**: 原画由来のためコードのみでは解消不能。
3. **静止画単体での `緊張(#05)` vs `疑い(#08)` の近接 (`S4-RES-03`)**: 動画の視線保持・呼吸の間と合わせて人間評価で検証要。

## 8. 新規原画が必要な箇所
1. **湯呑みを持たない手フリー版ニュートラル上半身原画**（最優先）
2. **腕・手ジェスチャーパーツ**（手刀ツッコミ、腰に手、指差し、口元隠し、ガッツポーズ）
3. **未収録の漫画記号**（電球、「…」沈黙マーク、ため息）

## 9. Android 統合方法（Phase 15 引き継ぎ）
- `ANDROID_INTEGRATION_HANDOFF.md` および `PHASE15_ANIMATION_ADOPTION.md` に詳細記載。
- 既存 53 動作（正面 41 連続リグ＋遮蔽/横顔/端 13 `PASSTHROUGH_ORIGINAL`）と 10 モジュール（`EmbodiedBody`, `EmbodiedReactionScheduler`, `SpontaneousEmbodiedBridge`, `EmotionDynamics`, `CharacterAnimationPhase14Adapter`, `OccAppraisal`, `Voice`, `RuntimeBudget`, `MuseOverlay`, `WebpMascot`）を維持し、`Canvas.drawBitmapMesh()` へ追加依存 0 bytes で移植。通常設定は不増、即時 `LEGACY` ロールバック可能。

## 10. 人間評価が必要な箇所
- 現時点の人間評価は **0 名**。`HUMAN_AB_EVALUATION.html` を用いて、自然さ・可愛らしさ・原画一貫性・感情判別性・滑らかさ・豊かさ・煩わしさ・ユーモアの 8 項目（5 段階、左右ランダム化、ローカル CSV 出力）を最低 3 名以上で実施する必要がある。加えて **Motorola edge 40 実機**での GPU/Skia 描画時間・電池・発熱・AEC 評価が必須。

## 11. commit・push 先
- ブランチ: `origin/research/character-visual-consistency-stage4`（通常 push、force push なし、`main`・既存タグ・他ブランチ未変更）。
