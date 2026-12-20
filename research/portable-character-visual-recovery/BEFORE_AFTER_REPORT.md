# Before / After Report — 修正前後 (`5b66cfe` vs `fix/portable-character-visual-quality`) 実描画比較

## 1. 視覚証拠一覧（すべて無改変 API の実ピクセル描画・目視確認済）

| 比較項目 | 修正前ベースライン (`5b66cfe`) | 修正後 (`fix/portable-character-visual-quality`) | 改善要点 |
|---|---|---|---|
| **P0 6 件（Itako 顔・瞬き・怒り・傾き）** | [`phase0_baseline/boards/01_phase1_itako_actual_renders.png`](phase0_baseline/boards/01_phase1_itako_actual_renders.png)<br>[`phase0_baseline/boards/02_phase1_defect_zooms_and_veranda.png`](phase0_baseline/boards/02_phase1_defect_zooms_and_veranda.png) | [`VISUAL_RECOVERY_BOARDS/01_before_after_p0_itako.png`](VISUAL_RECOVERY_BOARDS/01_before_after_p0_itako.png) | 二重目/眉/口 0 件、瞬き貫通 0%、左右まつげ完全対称、傾き `+14°` で斜め首切断 0 件・二重狐耳 0 件 |
| **Itako 18 感情一覧** | [`phase0_baseline/boards/06_before_after_stage4js_vs_5b66cfe.png`](phase0_baseline/boards/06_before_after_stage4js_vs_5b66cfe.png) | [`VISUAL_RECOVERY_BOARDS/02_after_18_emotions_itako.png`](VISUAL_RECOVERY_BOARDS/02_after_18_emotions_itako.png) | Stage 4 JS (`4b6988a`) 同等以上の単一顔・前髪重なり・艶のある瞳・波打つ感情口形を全 18 感情で達成 |
| **Aurora Pixel (256×384) 交換** | [`phase0_baseline/boards/03_phase2_itako_vs_aurora_swap.png`](phase0_baseline/boards/03_phase2_itako_vs_aurora_swap.png)<br>[`phase0_baseline/boards/04_phase2_aurora_zoom_bug.png`](phase0_baseline/boards/04_phase2_aurora_zoom_bug.png) | [`VISUAL_RECOVERY_BOARDS/03_before_after_p0_05_aurora_swap.png`](VISUAL_RECOVERY_BOARDS/03_before_after_p0_05_aurora_swap.png) | 19.2px 首隙間 → **0px**、512px 固定ゴーグル目衝突 → パック正規化目口、瞬き・発話・怒り・傾き全正常 |
| **非言語ユーモア 9 場面** | [`phase0_baseline/boards/05_phase3_9_nonverbal_humor.png`](phase0_baseline/boards/05_phase3_9_nonverbal_humor.png) | [`VISUAL_RECOVERY_BOARDS/04_phase5_9_nonverbal_humor_after.png`](VISUAL_RECOVERY_BOARDS/04_phase5_9_nonverbal_humor_after.png) | 茶色の頬ほくろ／傷 → こめかみ水色汗滴・頭上金色スパーク・髪外ピンク強調線へ刷新、視線・眉・傾きの伝達力大幅向上 |
| **4 共同鑑賞デモ（36 秒連続動画）** | [`phase0_baseline/boards/phase0_pre_fix_5b66cfe.gif`](phase0_baseline/boards/phase0_pre_fix_5b66cfe.gif) | [`VISUAL_RECOVERY_BOARDS/05_phase7_4_demos_keyframes.png`](VISUAL_RECOVERY_BOARDS/05_phase7_4_demos_keyframes.png)<br>[`VISUAL_RECOVERY_BOARDS/demo_4scenarios_36s_after.gif`](VISUAL_RECOVERY_BOARDS/demo_4scenarios_36s_after.gif)<br>[`VISUAL_RECOVERY_BOARDS/demo_4scenarios_36s_after.mp4`](VISUAL_RECOVERY_BOARDS/demo_4scenarios_36s_after.mp4) | ゲーム共同プレイ／アニメ共同鑑賞／勉強静観／ユーモア内輪ネタを 36 秒連続描画（口パク・感情遷移・余韻・瞬き維持） |

---

## 2. 定量 Before / After サマリー

| 指標 | Before (`5b66cfe`) | After (`fix/portable-character-visual-quality`) | 変化 |
|---|---:|---:|---|
| P0 視覚／交換／制御不具合件数 | 6 件 | **0 件** | **全件解消** |
| `aurora_pixel` 首〜胴 透過隙間 | 19.2 px | **0 px** | **完全解消** |
| `Stage4CharacterRenderer` キャラ固有 512px 固定顔定数 | 30 件超 | **0 件** | **全件パック比率化** |
| `AndroidCharacterCanvas` / Java2D 1 フレームあたり `clipPath` 回数 | 61 回 | **13 回** (`bitmapMesh` モード) | **-78.7% 削減** |
| Java2D 512×512 実ピクセル描画時間 (p50 / p95 / p99) | 14.71 / 43.19 / 54.17 ms | **8.72 / 11.21 / 13.67 ms** | **p95 -74.0%（60FPS 予算 16.67ms 以内）** |
| 静止キャッシュ Blit 実描画時間 (p50 / p95) | 未実装 | **0.684 / 0.877 ms** | 静止待機時の極低負荷化 |
| 30 分連続シミュレーション メッシュ反転数 | 0 | **0** | 維持 |
| 発話中口パク欠落数（53 動作全数） | 0 | **0** | 維持 |
| 既存 164 原画ファイル変更数 | 0 | **0** | 非破壊原則厳守 |
