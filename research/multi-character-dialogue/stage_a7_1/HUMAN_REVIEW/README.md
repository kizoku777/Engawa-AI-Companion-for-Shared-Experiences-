# HUMAN_REVIEW — Stage A7.1

- `PROTOCOL.md`: ブラインド評価の手順・採点ルーブリック・限界。
- `blind_sheet_A7_1.csv`: 評価者に配るシート（sample_id、場面・画面観測・履歴・ユーザー発言・dialogue_text、空の採点列）。方式名・モデル名・トークン数は含まない。
- `blind_key_A7_1.json`: **評価者に見せない非公開キー**（sample_id→scenario_id/method/tokens等）。
- `STATUS.json`: 現在 `UNVALIDATED_NOT_PERFORMED`、`scores_collected: 0`、`raters: 0`。

**注意**: 人間ブラインド評価はまだ実施されていない。ルール評価・LLM Judge・ホストCPUシミュレーションは人間評価の代わりにならない。スコアを記入したら、評価者ごとのCSVと集計結果（方式別平均・評価者間一致度）を本ディレクトリに追加し、`STATUS.json` を更新すること（非公開キーは評価完了まで評価者に渡さない）。
