# PREFERENCE_LEARNING_REPORT — 良質会話同士の選好学習（合成Judgeラベル）

- 日付: 2026-12-22 JST
- 目的: 良い会話 vs 悪い会話の分類（Stage A2）を越え、**good同士の会話**から面白さ・掛け合いの質を学べるか検証する。
- 候補データ: `stage_a3/data/teacher_runs/preference_candidates.jsonl`（20コンテキスト×6候補=120生成、教師 Qwen3-8B 4bit、温度差で多様化）
- 独立ラベル: `stage_a3/results/preference_judge.jsonl`（`data/judge_runs/preference_judge.jsonl` と同一。Qwen2.5-14B-Instruct 4bit、9観点+overall+user_replyを5段階）
- 実装: `stage_a3/scripts/train_preference_a3.py`、分析: `stage_a3/scripts/analyze_a3.py`
- 出力: `stage_a3/results/preference_metrics.json`, `preference_tfidf_pairwise.pkl`, `preference_e5_pairwise.json`

## 1. データ・分割・ラベル分布
- 20コンテキスト×6候補=120件、全件パース成功、独立Judge採点成功120/120。
- コンテキストIDのSHA-256によるグループ分割: **train 12 ctx / 72候補、dev 1 ctx / 6候補、sealed test 7 ctx / 42候補**。候補ペアは同一コンテキスト内のみ。
- Judge `overall` 分布: 4点70件、3点48件、2点2件（平均3.567）。**4点が58.3%を占め、分散が小さく天井効果が強い**。2点はわずか2件。
- 観点別平均: persona_consistency 4.775, length_balance 4.242, topic_continuity 4.175, context_specific 4.058, react_natural 3.817, interaction 3.717, surprise_natural 2.725, joke_fresh **2.270**。冗談の新鮮さ・驚きが低く、会話の面白さ評価として課題。
- 評価可能ペア（同一ctx内でjudge overallが異なる候補対）: train 57ペア、dev 5ペア、test 34ペア。listwise top-1は最大スコアが同点でないコンテキストのみ: train 2ctx、dev/testは0ctx（すべて同点最大を含むため算出不能）。

## 2. 学習・比較した方式
1. `heuristic_surface`: 文字数・発言数・emotion/kindの多様性など表面ヒューリスティック。
2. `tfidf_ridge`: 文脈+会話テキストのchar n-gram TF-IDF → Ridge回帰でJudge overallを予測。
3. `tfidf_pairwise_logistic`: 同一ctx内のgood対 (a,b) の差分特徴 `x_a - x_b` とその負例 `x_b - x_a` を2クラスlogistic回帰で学習（学習時はペアのみ、点数回帰なし）。初期実装の片側1クラス学習バグ・タプル受け渡しバグを修正し再実行。
4. `e5_ridge`: `intfloat/multilingual-e5-small` (MIT) 埋め込み（ローカルキャッシュ、CPU）→ Ridge回帰。
5. `e5_pairwise_logistic`: e5埋め込みのペア差分 → 2クラスlogistic回帰。

## 3. 結果（held-out context、合成Judgeラベルに対する順位一致）
| 方式 | dev pairwise acc (n=5) | dev Spearman | **sealed test pairwise acc (n=34)** | test Spearman |
|---|---:|---:|---:|---:|
| heuristic_surface | 0.800 | 0.417 | 0.529 | -0.103 |
| tfidf_ridge | 0.000 | -0.655 | 0.559 | 0.083 |
| tfidf_pairwise_logistic | 0.600 | 0.131 | 0.588 | 0.135 |
| e5_ridge | 0.200 | -0.393 | 0.559 | 0.061 |
| **e5_pairwise_logistic** | 0.200 | -0.393 | **0.706** | **0.323** |

- 学習データ（train）ではpairwise系が1.000（57ペア）と過学習。devは1コンテキスト5ペアのみで不安定（0.0〜0.8）。
- sealed testでは **e5_pairwise_logistic が pairwise acc 0.7059 / Spearman 0.3227** で最良。A3プロトコルの目標「held-out pairwise acc ≥0.60」を合成Judgeラベルに対しては満たした。
- ただし**この数値を「面白さを学べた」と解釈してはならない**:
  1. ラベルは独立LLM Judge（Qwen2.5-14B）の合成スコアであり、人間の楽しさGTではない。
  2. testは34ペア・7コンテキストのみ。1ペアの正誤でaccが約3ポイント動く。
  3. ラベル分布が4点70/3点48/2点2に偏り、実質「4 vs 3」の判定が多い。
  4. devが1ctxしかなく、モデル選択・ハイパラ調整は実質train基準。test結果は単発で、再現性・頑健性未確認。
  5. Judgeの `reason` のうち **preference 96/120件、continuous 21/32件が文字列「短い理由」**（JudgeプロンプトのJSONスキーマ例をそのまま複写）。数値スコアは変動しているが、理由文の質的根拠は使えず、Judgeの指示追従性に懸念が残る。
- 保存モデル: `preference_tfidf_pairwise.pkl`（TF-IDF vectorizer + logistic、252,789 bytes）と `preference_e5_pairwise.json`（e5-small [CLS]埋め込みの係数384次元+切片、8,520 bytes）。e5埋め込み自体は端末非同梱で、端末へ載せる場合は量子化・蒸留が必要。

## 4. TalkMatrix構造指標との分離
- Stage A2のTalkMatrix上流実験（`stage_a2/TALKMATRIX_EXPERIMENTS.md`）では、上流4目的（多様性・一貫性）の最大化はsum 0.6736→0.7848（+16.5%）だが品質logitは0.8337→0.8165へわずかに低下。構造指標と品質・面白さは別物であることを示した。
- A3ではTalkMatrixの構造指標（多様性・一貫性）と、本選好モデルのJudgeスコア・人間の楽しさを混同しない。選好モデルは「構造が整っているか」ではなく「同じ条件の候補間でJudgeがどちらを好むか」を学ぶ。両者の相関分析は未実施。

## 5. 再現
```powershell
python -X utf8 stage_a3\scripts\analyze_a3.py --teacher-dir stage_a3\data\teacher_runs --out-dir stage_a3\results
$env:HF_HUB_OFFLINE="1"
python -X utf8 stage_a3\scripts\train_preference_a3.py --teacher-dir stage_a3\data\teacher_runs --out-dir stage_a3\results
```
- `preference_judge.jsonl` は `data/judge_runs/` からも読込。`e5-small` はローカルHFキャッシュ（`intfloat/multilingual-e5-small`）を使用。`quality_models.Embedder` は `stage_a2/scripts` からimport。

## 6. 未実施・限界
- 人間によるブラインド選好評価は未実施（`human_eval/human_scoring_sheet.csv` の48サンプルは空欄）。
- 実DeepSeek API運用モデルでの選好ランカー性能、レイテンシ、コストは未検証。
- Judgeプロンプトの理由プレースホルダ問題を修正した再評価は未実施（数値・理由の両面で再取得が必要）。
- データ規模が小さく（120候補）、A3指示の選好データ拡張（より大規模なgood同士比較）はPhase 0-3検証前のため見送り。
- ONNX化・Android組込み・端末推論速度/電力は未検証。
