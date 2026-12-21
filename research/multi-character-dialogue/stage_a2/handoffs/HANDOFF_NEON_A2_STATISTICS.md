# HANDOFF_NEON_A2_STATISTICS — 統計・GPU/CU・トークン監査

- `handoff_required = true`（Neon 未実施）
- 本体: `stage_a2/handoffs/HANDOFF_NEON_A2.md`

## 引継ぎ対象
1. `DIALOGUE_EVALUATION_REPORT.md` の結果は good/bad 生成条件ラベルに対する分類・pairwise 性能。good同士の面白さ選好ではないことの再確認、ラベル交絡・多重比較・ブートストラップCI・McNemarの再計算。
2. test set 使用は `quality_models.py --evaluate-test`、`quality_dense_student.py --evaluate-test`、`redistill_a2.py --evaluate-test`、`dialoglab_experiment.py` の test 分割で1回ずつ。split漏洩・group分割・heldout未使用の確認。
3. `auto_iterate.py` は dev を dev_iter/fresh_dev に分け test 非使用。hard example追加による fresh_dev 飽和の解釈監査。
4. `GPU_RESOURCE_LEDGER.json` / `TOKEN_USAGE_LEDGER.json` / `logs/cu_usage_log.jsonl`: 残高差分・L4 2.73CU/hr・トークン区分（教師入力/生成、学習、評価、unique vs epoch）の整合性。
5. 50CU上限・30CU予備維持・最終 active 0 / rate 0.00/hr の確認。
6. 信頼区間・有意差・サンプルサイズ（test 370、replan test 72、judge 180/60）の不足と、独立再現の必要性。
