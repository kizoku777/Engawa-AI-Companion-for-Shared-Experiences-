# 日本語ユーモア・身体表現 蒸留判定レポート

- 実行状況: **教師評価未実行（A100 HTTP 503）**。既存 Stage 12 の凍結データ・モデルの CPU 再監査のみ完了。
- 制約: 人間の面白さ評価は 0 件。Stage 12 eval は authored 構造データで、面白さの人間 GT ではない。安全・拒否・削除・割り込み・真剣・落ち込みは決定論的ガードを維持する。

## 1. 既存 Stage 12 ベースライン（凍結 eval 360、CPU 再確認）

- データ: train 1,200 / eval 360（20 カテゴリ×18、構造単位分離）。eval は学習・教師選定に未使用。
- 再計算した per-item 結果（`data/baselines/stage12_eval_per_item.json`）:
  - `existing_rules`: 4 クラス正答 .8028、body top-1 .075
  - `fixed_rules`: 4 クラス正答 .8917、body top-1 .2778
  - `small_mlp` / `decision_tree` / `linear`: 4 クラス正答 1.000（authored 特徴の天井。一般化の証拠ではない）
  - `rules_plus_mlp`: 4 クラス正答 .8917、body top-1 .3333
- 既存研究の安全指標（Stage 12 `eval_methods_authored.csv`）: fixed_rules は content_disallowed 0、interruption 0、serious/distress 0、削除/拒否違反 0、fabrication 0。silent_valid_body_rate 1.000。
- 既存 Stage 12 GPU 教師比較は A100 503 / L4 precondition で未実行だったため、本研究の Nemotron pilot が初の選択肢確率教師比較候補となる（実行できた場合）。

## 2. 本研究の教師 pilot 設計

- Nemotron `humor_reaction`:
  - 6 選択肢: `humor / normal / support / silent_body / wait / abstain`（Stage 12 labels と 1:1）。
  - Stage 12 eval 360 をカテゴリ別事前ハッシュで calib 120 / test 240 に固定。zero-shot。
  - 4 クラス派生（joke/normal/silent/refrain）で既存メトリクスと比較。カテゴリ別・確率校正（ECE/Brier/logloss）、abstain、安全違反 raw vs ガード強制を評価。
- Nemotron `body_animation`:
  - Stage 12 eval から各カテゴリ 3 件（calib 20 / test 40）で 13 body ID からトップ 1 選択。
  - 既存 fixed_rules の body top-1 と対応比較（同一 item）。silent/body の決定論的ガードは置換しない。
- 感情 7 値・アニメーション対応は authored probe 12 件でプロトコル検証（自然データ性能ではない）。
- Glimmer は画像/動画文脈でのユーモア候補認識を将来拡張するが、本 pilot はテキスト選択肢中心の Nemotron を先行。

## 3. 蒸留基準（事前登録）

1. 教師が calib と test の両方で既存の fixed_rules と small_mlp を共に +2pp 以上上回る（かつ対応検定で支持）。
2. ガード違反を学習モデルで許容しない（明示拒否・削除・割り込み・真剣・落ち込み・飽和は強制）。
3. 上回らない場合は **蒸留しない**。既存 small_mlp が authored eval 1.000 のため、通常は基準未達が想定される。

## 4. 実行結果

**未実行（A100 HTTP 503）。教師精度・校正・蒸留可否は未判定。**

- 採用モデル: 0 件（0 bytes 追加）。
- 参考: 既存 Stage 12 小型モデルは重み 1.9–7.5KB だが、authored eval の水準であり実会話での面白さ/安全性の人間評価は未検証。
- 将来必要: 実ユーザーではなく公開/同意済み自然日本語会話での human-labelled 評価、文脈依存の皮肉/内輪ネタ/不快回避の安全性検証。
