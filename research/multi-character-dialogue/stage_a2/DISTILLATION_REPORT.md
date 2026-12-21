# DISTILLATION_REPORT — A2-6 教師生成データによる再蒸留

- 日付: 2026-12-22 JST
- データ: `stage_a2/data/a2_dataset/`（train 3,134 / dev 388 / test 370、context_idグループ交差0）、`data/gen_replan_labels.jsonl`（576）、`data/gen_turntaking.jsonl`（有効65）、`data/gen_unseen.jsonl`（有効352）。
- スクリプト: `redistill_a2.py`, `quality_models.py`, `quality_dense_student.py`, `teacher_distill.py`, `auto_iterate.py`, `generate_android_quality_student.py`
- 出力: `models/a2_redistill/`, `models/a2_quality/`, `results/quality_full/`, `results/judge_distill.json`, `results/auto_iterate/`
- **test set は各最終評価で1回のみ (`--evaluate-test`)**。Stage A の authored oracle 数値と A2 の実テキスト数値はデータ・タスク定義が異なるため、直接の優劣比較ではなく別々に報告する。

## 1. 4中核モデルの再蒸留結果

### (1) 発話ターン制御（A2 text）
- 入力: 会話prefix本文（TF-IDF char1-4 / SVD48+手作り特徴）+ 文脈テキスト。ラベル: 教師生成の次話者 A/B/END。
- 結果: train 10,516 / dev 1,285 / test 1,226 prefix 例。
  - 単純交互ルール（非ENDほぼ交互）: dev acc 0.9977 / test **0.9984**
  - TF-IDF + logistic: dev 0.9798 / test 0.9804
  - dense MLP (SVD text): dev 0.9977 / test **0.9984**（ONNX `a2_turn_control_mlp.onnx` 41,917 bytes）
  - END クラスはほぼ出現せず per-class は評価不能（データ設計上、終了予測は別タスク）。
- **重要な否定的結果**: 本データの通常対話は教師がほとんど交互発話を生成するため、ターン制御タスクは交互ルールでほぼ飽和。非交互の困難さを測れていない。A2-5/DialogLab の非交互データ（`gen_turntaking.jsonl`、65会話）では、次話者予測 TF-IDF logistic は dev 0.7143 / test 0.6875 で交互ルール（dev 0.7619 / test 0.8047）を下回った。→ **ターン制御の蒸留改善は確認できず、Stage A の数値を置き換える根拠なし。** より難しい非交互・割込・タイミングデータでの再設計が必要。

### (2) 掛け合い品質ランカー（A2 text-native）
- 詳細: `DIALOGUE_EVALUATION_REPORT.md`。主要結果（sealed test n=370）:
  - rule 0.8405 acc / pairwise 0.7888 / AUC 0.7900
  - TF-IDF logistic 0.8811 / 0.9310 / 0.9116
  - 21表面特徴 logistic 0.9486 / 0.9828 / 0.9789（ONNX MLP 10,138 bytes, max diff 1.19e-7）
  - e5-small embedding MLP 0.8865 / 0.9655 / 0.9539
  - ruri30m fine-tune 0.9703 / 0.9914 / 0.9890
  - pairwise RankNet (ruri+e5+features) **0.9676 / 0.9957 / 0.9938**
  - Cross-encoder zero-shot 0.6541 / 0.4440 / 0.4540（不採用）
- 採用: 研究用ランカーは pairwise RankNet / ruri fine-tune、端末参照用軽量学生は 21特徴ロジスティック＋ONNX MLP。ただしラベルは教師条件 good/bad であり、bad条件検出に強く依存。人間の面白さ評価は未実施。
- 独立Judge蒸留（Qwen2.5-14B judge 180件のうち train120→dev60）: 21特徴 Spearman 0.467 / ペア一致 0.738、e5 0.447 / 0.727、ruri 0.258 / 0.628。サンプル少なく限定的。

### (3) 先読み再計画モデル（A2、教師ラベル）
- 教師 Qwen3-8B が576遷移（6ジャンル×8seed×12遷移）にアクションを付与: REGENERATE_NOW 326 / PARTIAL_DISCARD 185 / KEEP_ALL 65 / WAIT 0。
- グループ分割（7:1.5:1.5、episode group）: train 432 / dev 72 / test 72。
- 結果（dev / sealed test acc、test macro F1）:
  - 決定論的ルール: 0.4861 / 0.3889（macro F1 0.2246）
  - logistic: 0.7917 / 0.7361（macro F1 0.7184）
  - HistGradientBoosting: 0.8194 / 0.7361（macro F1 0.6709）
  - **dense MLP (16特徴): dev 0.8472 / test 0.8194（macro F1 0.8054）**、ONNX `a2_replan_mlp.onnx` 検証済み
- 採用: dense MLP を A2-5 の「先読み＋蒸留replan」方式Eに使用（`replan_student.json` は軽量logistic係数、コメント生成ではEのWAIT抑制・先読みキャッシュhit判定に利用）。安全性ガード（uInterrupt/削除/矛盾）は既存Java `SemanticDeltaReplanner` が別途決定論的に上書きする設計を維持。
- 注意: WAIT が教師ラベルに1件もなく4クラス問題としては不均衡。テスト72件と小規模。実況性能への寄与は `MULTI_CHARACTER_COMMENTARY_REPORT.md` 参照。

### (4) 人格・関係性・記憶選択モデル（A2 text）
- 記憶選択（場面文→6候補、dev 134 / test 127クエリ）:
  - rule char-overlap: dev recall@1 0.4328
  - logistic: dev 0.4925 / test 0.4882、recall@4 0.5906
  - torch MLP ranker: dev 0.6493 / **test recall@1 0.6063 / MRR 0.6972 / recall@4 0.7795**（ONNX 2,019 bytes）
- 発話者A/B識別: test acc 0.7336（語尾等マスク後 0.7319）。ペア識別: test acc 0.5757（chance 0.10）。関係性4段階: test acc 0.3919（chance 0.25）。
- 既存 `SharedDialogueMemory` の削除・同意・tombstone・lookahead破棄は再検証済み（`SOTOPIA_EXPERIMENTS.md`）。
- Stage A の emotion/stance A/B 識別（0.86〜0.91）は authored oracle ラベルに対するもので、A2 では教師生成の emotion/stance 正解ラベルを用意していないため再蒸留未実施。

## 2. Stage A / 既存 Engawa / 新方式の比較（正確な位置づけ）
| 対象 | Stage A (authored oracle, 2400件) | A2 (teacher実会話4,032→有効3,892) | 備考 |
|---|---:|---:|---|
| Turn control | MLP 0.917 / 簡易rule 0.659（test 554） | 交互rule 0.998 / MLP 0.998（飽和、test 1226） | タスク難度・ラベルが別物。A2で改善証明ならず。 |
| Quality ranker | Ridge top1 0.962 / MLP 0.856 / rule 0.659（oracle特徴） | pairwise RankNet acc 0.968 / pairwise 0.996 / AUC 0.994（本文、test 370） | 入力が本文のみ。bad条件検出寄り。 |
| Replan | MLP 0.940 / rule 0.614 (p=7.57e-44、件数向き訂正済) | MLP acc 0.819 / rule 0.389（test 72） | 実画面・教師ラベル。小規模。 |
| Memory recall | MLP F1 0.891 / Ridge 0.987 / rule 0.773 | MLP recall@1 0.606 / recall@4 0.780 | タスク形式が異なる（分類 vs 6択ランキング）。 |
| 実 Engawa `SpontaneousSpeechGate` | 22特徴・3クラス・MLP+guard（Stage Aルールとは別物） | 本研究で実装移植・再学習はせず参照のみ | A2-0監査の指摘どおり混同しない。 |

## 3. 追加研究項目の実施状況
- **ハードネガティブ**: 意図的bad 8スタイル + 同一context内pairwise RankNet loss（softplus(good-bad)）で実施。
- **アクティブラーニング/自動反復**: `auto_iterate.py`（dev_iterで失敗・不確実例を選び重み2で追加、fresh_devで検証）。3サイクルで dev_iter acc 0.969→0.992→0.996、fresh_dev acc 0.946→0.9538→0.9538で飽和停止（`PROGRESS.md`/`A2_7_AUTO_ITERATION.md`）。
- **選好学習**: pairwise RankNet 実施。DPO/TRL の本番学習は未実施（trl は導入・import 確認のみ）。
- **マルチタスク学習**: 未実施（4ヘッドを別々に学習）。Neon引継ぎ候補。
- **時系列モデル**: 未実施（turn/replan は独立サンプル学習）。Neon引継ぎ候補。
- **量子化**: ONNX ReferenceEvaluator 検証済み。torch dynamic INT8 / onnxruntime quantization は A2 では再実行せず（Python3.15ローカルに onnxruntime wheel なし）、A2-8実機計測も未実施。
- **未知ペルソナ/ゲーム/話題への汎化**: heldout `gen_unseen.jsonl`（352有効）を生成したが、分類器のunseenクラス評価は別設計が必要で未完了。`redistill_a2.py` はunseenファイルの存在を検出して記録するが、ターン/品質の未知ペルソナ精度は未算出。Neon引継ぎ。

## 4. 蒸留中止/採用判断
- **採用**: quality ranker（軽量21特徴学生をdebug Android参照へ、研究用pairwise RankNet/fine-tuned ruri）、replan dense MLP（A2-5方式Eの制御に使用）、memory MLP ranker（研究成果）。
- **不採用/保留**: turn control の A2再蒸留（交互飽和で改善示せず）、Cross-encoder zero-shot、独立Judge蒸留の本採用（サンプル少）、大規模Transformerの端末搭載（容量・未計測）。
- 「教師が学生を上回らない場合は蒸留を中止」の原則に従い、turn control は Stage A 超えを主張しない。全体としても人間評価・実機評価なしに製品採用とはしない（`handoff_required=true`）。
