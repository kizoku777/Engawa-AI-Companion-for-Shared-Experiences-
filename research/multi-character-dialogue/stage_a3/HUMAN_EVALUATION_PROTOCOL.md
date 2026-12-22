# HUMAN_EVALUATION_PROTOCOL — ブラインド人間評価（未実施）

- 日付: 2026-12-22 JST
- 状態: **評価シート作成済み・人間評価は未実施**（スコア欄はすべて空欄）。
- シート: `stage_a3/human_eval/human_scoring_sheet.csv`（UTF-8 BOM付きCSV、**48サンプル**）
- キー: `stage_a3/human_eval/human_scoring_key.json`（評価者に非提示）
- 生成: `stage_a3/scripts/make_human_eval_a3.py`

## 1. サンプル構成（48件、順序シャッフル済み、seed=20261222）
| ブロック | 件数 | 内容 | キー情報 |
|---|---:|---|---|
| good同士選好候補 | 24 | 20コンテキストのうち先頭12コンテキスト（`n_cands=24`で打切り）から、各ctxの独立Judge overall最上位と最下位の会話（2件×12 ctx） | `candidate_id`, `judge_overall` |
| 連続会話 C vs D | 24 | 12コンテキスト分の C_normal と D_continuous の会話（同一場面・同一人格・同一記憶条件、方式名非提示） | `_method` はキーにのみ保存 |

- CSVの `sample_id` は H3_001〜H3_048。`source_block` は「会話比較」に統一し、方式・条件を評価者に漏らさない。
- コンテキスト要約（`context_summary`）には人格A/B・場面・記憶の要約のみ記載。方式名・Judge点・A3の主張は載せない。
- good同士ブロックは独立Judgeスコア上位/下位のペアだが、評価者にはどちらが上位か分からない。連続会話ブロックもC/Dのラベルを隠す。
- 注意: 48件は「40〜100+件」の下限〜中位。大規模評価（100件以上）や複数評価者によるIAA算出は未実施。

## 2. 評価項目（CSV列）
### 2.1 9観点・5段階（Judgeと比較可能な細目）
`react_natural_1to5`, `joke_fresh_1to5`, `interaction_1to5`, `context_specific_1to5`, `surprise_natural_1to5`, `length_balance_1to5`, `topic_continuity_1to5`, `persona_consistency_1to5`, `low_explanation_1to5`
- 独立Judge（Qwen2.5-14B）と同じ9観点を人間が5段階採点。Judgeとの相関・順位一致を後日検証できる。

### 2.2 総合6項目・合計100点（Stage Aから継承、A3研究プロトコル）
| 項目 | 配点 | 内容 |
|---|---:|---|
| naturalness | 20 | 日本語の自然さ、会話としての無理のなさ |
| banter | 25 | 掛け合いの面白さ、ボケ・ツッコミ・意外性 |
| tempo | 20 | テンポ、間、相づち、発話順序の自然さ |
| screen_fit | 15 | 画面・状況への即時性と整合（該当なしはN/A可） |
| persona | 10 | 人格・関係段階の一貫性 |
| relationship_memory | 10 | 記憶・内輪ネタ・関係性の自然な反映 |

- 自由記述 `comments` 列あり。
- 必要に応じて「その会話をまた見たいか（1-5）」「不快・捏造・依存誘導の有無」を追加インタビューで取得する（CSV外）。

## 3. 実施手順（未実行）
1. 評価者2〜3名（日本語母語話者、A3の実装・プロンプト非関与が望ましい）を確保。
2. `human_scoring_sheet.csv` のみ配布（キーは別管理者が保持）。サンプル順は既にシャッフル済み。
3. 各サンプルを独立採点。他会話との比較・協議はせず、先入観を避けるためA3/A2/C/Dの説明をしない。
4. 回収後、キーで条件別に集計:
   - 人間 vs 独立Judgeの観点別Spearman相関・overall順位一致。
   - C_normal vs D_continuousの対応比較（同一ctx、n=12）。
   - good同士候補の上位/下位判別正答率。
   - 評価者間一致（Krippendorff α / ICC）。
5. 結果と限界を `HUMAN_EVALUATION_REPORT.md` に追記し、未達なら未達と明記。

## 4. 現在の状態と注意
- `human_scoring_sheet.csv`: 48行、スコア列は**すべて空**（0セル入力済み）を確認済み。
- `human_scoring_key.json`: `"note": "Human evaluation NOT performed; CSV score columns are blank. Key must not be shown to raters."`
- **本報告書・`FINAL_REPORT.md` 等で人間の自然さ・面白さが検証されたと主張してはならない**。独立LLM Judgeの数値は合成スコアであり人間GTの代替ではない。
- A3の結論は「人間評価未実施のため、面白さ・自然さの最終判定は保留」。Neon/オーナーによる評価実施が引継ぎ事項。

## 5. 再生成
```powershell
python -X utf8 stage_a3\scripts\make_human_eval_a3.py --teacher-dir stage_a3\data\teacher_runs --out-dir stage_a3\human_eval
```
- 乱数seed固定のため同一48件・同一順序で再生成可能（Judgeキーは `results/preference_judge.jsonl` を参照）。
