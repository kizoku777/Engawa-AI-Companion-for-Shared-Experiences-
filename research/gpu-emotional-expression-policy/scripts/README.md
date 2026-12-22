# scripts/ 一覧と実行順

すべてのスクリプトは追加API・有料サービスを呼び出しません。Colab GPU実行用のスクリプトも含みます。

| 順 | スクリプト | 実行場所 | 役割 |
|---|---|---|---|
| 1 | `scenario_schema.py` | 共通 | 18プリセット・motion・内部感情ラベル・教師入力ビュー・ラベル補助 |
| 2 | `build_dataset.py` | ローカル | 20カテゴリ×15 familyの生成コーパス5,825場面（train 4,200 / dev 707 / test_id 707 / test_ood_extra 211） |
| 3 | `build_gold_eval.py` | ローカル | 手書き独立OOD 200場面（`test_ood`、`author_gold`） |
| 4 | `prepare_splits.py` | ローカル | 統合`scenarios_all.jsonl`、pilot 420、ラベル除去済み教師入力、分割統計 |
| 5 | `prepare_extra_teacher_inputs.py` | ローカル | 蒸留用の追加train 600（および300）選定、ラベル除去入力 |
| 6 | `teacher_prompt.py` | 共通 | 教師への日本語プロンプト、JSON抽出・語彙正規化（18プリセット以外を拒否/記録） |
| 7 | `run_teachers_colab.py` | Colab GPU | Qwen2.5-7B / Swallow-8B / Sarashina2.2-3B を4bitで実行、追記・再開可能 |
| 8 | `build_teacher_labels.py` | ローカル | 教師品質、教師間一致、ルール/参照ラベル一致、コンセンサス、人間確認キュー |
| 9 | `features.py` | 共通 | Android取得可能な151次元特徴＋FNV-1a hashed char n-gram（ラベル不使用） |
| 10 | `train_mlp_gbdt_colab.py` | Colab GPU/CPU | Method C MLP（EPM1 int8、100KB/1MB/5MB/10MB）と Method B GBDT |
| 11 | `train_gru_colab.py` | Colab GPU | Method D EmbeddingBag+GRU（100KB/1MB/5MB/10MB） |
| 12 | `train_bert_colab.py` | Colab GPU | Method E `bert-tiny-japanese-char` fine-tune（int8/fp16保存） |
| 13 | `mlp_runtime.py` | ローカル | EPM1 int8モデルのPython参照推論（Javaと同一計算） |
| 14 | `rules_baseline.py` | ローカル | Method A: Antigravity既存ルールの凍結移植（OCC/Mood/Guard/Temporal） |
| 15 | `hybrid_policy.py` | ローカル | Method F: 安全時ルールfallback＋小型モデル、dev閾値チューニング |
| 16 | `metrics.py` | ローカル | 適合率・破綻率・対象誤認・時系列・非言語・多様性・pair感度・レイテンシ |
| 17 | `evaluate_all.py` | ローカル | A–G・neutral比較、`MODEL_COMPARISON.csv`、`FAILURE_CASES.json`、カテゴリ別 |
| 18 | `run_analysis.py` | ローカル | 時系列・非言語・語用論サブセット分析JSON |
| 19 | `ablation_runtime.py` | ローカル | ルール/学習モデルの記憶・人格・疲労の特徴量ablation |
| 20 | `generate_java_constants.py` | ローカル | `FeatureConstants.java` を `features.py` から生成（Java/Python特徴量の一致保証） |
| 21 | `verify_java_parity.py` | ローカル | EPM1モデルのPython↔Java一致率、JVMホスト遅延p50/p95/p99 |
| 22 | `run_local_baselines.py` | ローカル | ルール/neutral単体の簡易評価 |
| 23 | `build_notebook.py` | ローカル | Colab再現ノートブック生成 |
| 24 | `build_manifest.py` | ローカル | `DATASET_MANIFEST.json`（ハッシュ、分割、教師ラベル数、リーク検査） |

## 再現上の注意

- `data/` の生成物は乱数固定（`build_dataset.py` seed 20261222、runtime hashは安定）。`build_dataset.py`→`build_gold_eval.py`→`prepare_splits.py` の順で実行。
- Colabでは `/content` にアップロードした `scenario_schema.py` / `teacher_prompt.py` / `run_teachers_colab.py` が `sys.path` 先頭 `/content` を参照する。リポジトリ構成のまま実行する場合は `PYTHONPATH` を調整する。
- 学習スクリプトの `teacher_labels` は `data/teacher_consensus.jsonl` を指す。`scenario_id` が一致するtrain行だけを教師ラベルとして使い、dev/test/goldの教師ラベルは学習に使わない。
- 評価の主指標は `test_ood`（著者参照ラベル200）。`test_id` / `test_ood_extra` は弱テンプレートラベルの補助評価であり、独立した人間評価ではない。
- ローカル評価はWindows/Python 3.15で実行したが、必要パッケージは `numpy`, `scikit-learn`, `scipy`, `torch`（CPUで可）、`transformers`（BERT学習時のみ）。Java検証にはJDK 17。
- モデル成果物のうち大きなものは再現スクリプトで再生成可能。Gitには利用条件上再配布可能なモデル（自作Apache-2.0研究成果、およびApache-2.0ベースの`bert-tiny-japanese-char`由来のfine-tune）を保存する。
