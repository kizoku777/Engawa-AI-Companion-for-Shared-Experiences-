# 選択的知識蒸留レポート（Stage 14 Phase 3）

方針: **教師が独立評価で既存手法を上回った課題のみ**蒸留し、10MB 以下の Android 候補を作る。既存ルールより劣るモデルは不採用。

## 1. 蒸留候補課題と判定

| 候補課題 | 教師優位（実測） | 蒸留実施 | 結果・判定 |
|---|---|---|---|
| 記事の見出し認識（Web） | 教師 VLM は OCR ルールを上回る（旧 2B: eval 0.30–0.33 vs OCR 0.08–0.20）。Stage14 新規教師は 未実行 | 実施 | 学生 headline hit（eval）: prior2b_tess(tesseract): rule=0.267 LR=0.000 MLP8=0.200 teacher_ref=0.333 → **不採用（ルールに勝てず）** |
| 字幕と動画タイトルの帰属 | 語彙規則 eval 0.333（9 問）。教師: 未実行 | 実施 | prior2b_tess: student=0.333 rule_max=0.333 teacher=— labels=ground_truth (no teacher labels);  → **不採用/保留** |
| 投稿本文と広告の分離（SNS） | 旧 2B は旧合成で JSON valid 29%、広告 recall .50・FPR 0（弱）。未知レイアウト 20 画面では未計測 | 未実施 | 教師優位が確認できず **蒸留しない** |
| 重要な画面変化の判定 | Stage 13（ゲーム 377 窓）で DINOv2 教師 AUROC .927 vs 小 VLM 2B .544 / 4B .580（prior 1fe6578）。画面変化の蒸留学生は 0.743 で frame-diff と同等のため不採用（Stage 13） | 済（Stage 13） | Stage 14 では再実施しない |
| 重複情報の削減 | DINOv2 埋め込みはテンプレート類似支配で NN recall@1 0.25（`results/dino_s14_eval.json`）、OCR 本文 SimHash は 0.75（prior）。SimHash は既存ルールで採用済み | 不要（ルールで十分） | 教師蒸留不要。本文抽出後 SimHash を推奨 |
| 記憶すべき内容の選択 | 専用ラベルなし。Stage 14 で重要度判断の教師比較は未計測 | 未実施 | 教師優位未確認のため **蒸留しない** |

## 2. 学生モデルの容量・パリティ

- `prior2b_tess` (tesseract): LR JSON 672 B / NPZ 864 B / MLP8 JSON 2017 B（すべて ≤10MB）。パリティ: LR 8/8、MLP 8/8 で numpy 実装と一致。
- `prior2b_tess` attribution scorer: <1KB JSON、features=['ov', 'idf_ov', 'jaccard', 'title_tok', 'title_chars', 'title_in_excerpt_frac', 'rank_ov']、weights=[0.5886, 0.6471, 0.414, -0.2922, 0.1245, 0.2549, -0.162]。

## 3. 採用判定の基準（事前登録）

1. 学生モデルが **同一 OCR エンジンの既存ルール（font-rank ヒューリスティック / 語彙重複）を eval ページ・eval チャンネルで上回る**こと。
2. 上回らない場合・教師が既存ルールを上回らない場合は **不採用** とし、`MODEL_COMPARISON.csv` に理由を記録する。
3. 容量は合計 10MB 以下、純 Java パリティ（最大確率差 < 0.01）を確認する。

## 4. 注意（重複・リーク防止）

- 学習は `train_wiki` 31 ページ（教師が見出しを付けたページのみ）／`train_channel` 9 字幕のみ。評価は host/channel が完全に重複しない `eval_web`・`eval_unknown`・`eval_channel`。
- 教師ラベルは疑似ラベルであり人間 GT ではない。DOM ラベルも弱ラベル。数字は「弱ラベル・教師ラベルとの一致」である。
- 詳細: `results/s14_distill_*.json`、`models/`、`scripts/run_s14_distill.py`。
