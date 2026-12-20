# 画面・Web・SNS 意味理解パイロットレポート

- 実行状況: **NOT EXECUTED — A100 未取得（HTTP 503）**。評価入力・参照・ランナー・評価器は準備完了。
- 対象: YouTube / X・SNS / Web / 未知サイト。ゲーム・アニメは別項・将来課題。

## 1. 既存研究の残存失敗（再利用監査）

- Stage 2 実画面 test 79（human GT 0、DOM 弱参照）:
  - 既存 C（AX+OCR+タイトル規則）: category .9747 / attribution 1.000 / title .8987 / important_coverage .6013 / point_grounded .7061 / unsupported .2542。
  - Qwen3-VL-2B 教師: category .6456 / attribution .6329 / title .5316 / grounded .2500 で既存規則に劣位。蒸留 0 件。
- Phase 19 プロキシ（Issue #26 受入、実機/人間ラベル未実施）:
  - X 0.8357（key_point 0.607）、YouTube 0.8993（key_point 0.745）、Web 0.9286（key_point 0.821）で X/YouTube は 90% 未達。回答不能棄権 1.000、重複観測防止 1.000。
- したがって本研究の主検証は「Glimmer 30B が既存 C を未知レイアウト・多言語画面で上回れるか」「key_point/important coverage を改善できるか」に限定する。既存の OCR 比較・埋め込み reranker は繰り返さない。

## 2. パイロット設計（凍結済み）

- データ: Stage 2 実画面 test 79（x_sns 32 / youtube 19 / web 17 / unknown_site 11; ja 17 / en 35 / zh-Hant 16 / zh-Hans 11）。入力は `data/pilot/glimmer_screen_inputs.jsonl`、参照は `glimmer_screen_references.json` に分離。画像 302 枚は既存一時資産（SHA-256 302/302 一致）、repo には許諾済み Wikipedia 57 枚のみ。
- 入力: 画面画像 1 枚 + AX/OCR 可視行（`dom.lines` 最大 120 行）。ホスト/URL/正解/参照は渡さない。
- 出力: `{category, source, title, important_points[≤4], uncertain}`。
- 評価: `scripts/evaluate_glimmer.py --kind screen` が Stage 2 `evaluate_predictions` を再利用し、凍結 C・Qwen3-VL-2B の per-item と対応比較（bootstrap 差、正確 McNemar）。
- ablation: 画像のみ（`--prompt-mode vision_only`）で可視行の寄与を測定予定。

## 3. 実行結果

**未実行（A100 割当 HTTP 503、H100 entitlement 拒否）。精度・レイテンシ・優位差の数値は存在しない。**

- Glimmer 画面 test 79: 未実行
- vision_only ablation: 未実行
- 採用モデル: なし（教師優位未確認）
- 90% 目標: 未達成を主張しない（製品実機・人間評価も 0）

## 4. 再開時の判定基準

- 既存 C に対して title_accuracy / important_coverage / point_grounded_rate を改善し、unsupported_rate を悪化させない。
- category/attribution を落とさず、unknown_site と zh-Hant/zh-Hans/ja で崩壊しない。
- 差が対応検定で偶然を超え、calib/test 分離（本 pilot は zero-shot test）で再現する場合のみ、蒸留候補を検討する。GPU/デスクトップ数値を Android 性能として報告しない。
