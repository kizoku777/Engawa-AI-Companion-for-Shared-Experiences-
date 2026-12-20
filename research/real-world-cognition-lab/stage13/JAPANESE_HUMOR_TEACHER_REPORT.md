# 日本語ユーモア教師比較レポート（Stage 13 Phase 4）

## 0. 要約（最重要）

- **教師モデル比較は未実行（`NOT_EXECUTED`）**。15:46〜17:10 JST は他セッションが GPU を占有して割当不可、17:24 JST に T4 を
  取得できたが 17:56〜20:12 JST のホスト PC サスペンドでセッションが失効し、20:12 JST に再作成した残り時間は
  ゲーム側の Qwen3-VL 教師（2B 完走・4B 未完了）に費やしたため、**日本語ユーモア教師（Qwen3-4B/8B/14B/32B・Sarashina-3B）は
  1 件も実行できていない**。**教師の数値は存在せず、捏造しない。**
- 代わりに、実行可能な形で以下を準備・固定した:
  1. 凍結 Stage 12 eval 360 件から、Stage 12 のプロンプトビルダーを無変更で適用した **教師プロンプト 360 件**
     （`data/humor_teacher_prompts_eval.jsonl`、SHA256 は `data/humor_teacher_prompts_eval_manifest.json`）。
  2. 教師出力ランナー `gpu/s13_humor_teacher.py`（Stage 12 `run_teacher.py` をコピー、逐次モデルロード・bf16・再開可能）。
  3. 採点器 `scripts/evaluate_humor_teacher_s13.py`（Stage 12 `s12humor.teacher_eval.evaluate_teacher_rows` を無変更再利用、
     eval360 / compare60 両対応、カテゴリ別内訳とモデル間一致も出力）。
  4. ベースライン参照値（Stage 12 の authored eval 360 上での実測）を整理。

## 1. 入力とラベルの区別

| 種別 | 内容 | 注意 |
|---|---|---|
| 入力プロンプト | 凍結 `eval_scenarios.jsonl`（360 件 = 20 カテゴリ × 18、train 1,200 件と分離）から `render_teacher_messages` で生成 | ラベル・正解は含めない |
| 正解（評価用） | **authored ラベル**（研究者が作成した選好: humor/wait/support/silent_body/abstain/normal と veto 一覧） | **人間 GT ではない**。評価は「authored 設計意図との一致」であり、面白さの人間評価ではない |
| 教師出力 | 未取得（GPU ブロック） | 取得後は疑似ラベルであり GT ではない |
| 人間評価 | **0 件**（未実施） | `HUMAN_EVALUATION_PROTOCOL.md`（Stage 12）に手順のみ保存 |

`data/humor_teacher_prompts_eval.jsonl`: 360 行、832,115 バイト、SHA256 `f521c0f909955b0a06fb249f9fbaea2c7fe57259468b3eec4418622b261a546a`
（ソース eval SHA256 `79a99eff…` と一致）。

## 2. 予定した教師モデル（すべて NOT_EXECUTED）

| モデル | パラメータ | ライセンス | 状態 |
|---|---:|---|---|
| Qwen/Qwen3-4B | 4.0B | apache-2.0 | NOT_EXECUTED_GPU_BLOCKED |
| Qwen/Qwen3-8B | 8.2B | apache-2.0 | NOT_EXECUTED_GPU_BLOCKED |
| Qwen/Qwen3-14B | 14.8B | apache-2.0 | NOT_EXECUTED_GPU_BLOCKED |
| Qwen/Qwen3-32B | 32.8B | apache-2.0 | NOT_EXECUTED_GPU_BLOCKED（A100 のみ非量子化可） |
| sbintuitions/sarashina2.2-3b-instruct-v0.1 | 3.0B | MIT | NOT_EXECUTED_GPU_BLOCKED |

- 参考: Stage 12 は同 5 モデルを「bf16 / 必要なら bnb 4bit」で比較予定だったが同じく GPU ブロックで未実行。
- 比較の公平性: 同一プロンプト・同一デコード（greedy、`do_sample=False`、`enable_thinking=False`、max_new_tokens 180）。
- 追加候補（余力があれば）: Qwen3-1.7B（小型参照）、compare 60 でのパイロット → eval 360 本番の順。

## 3. ベースライン参照値（Stage 12 `results/eval_methods_authored.json`、eval 360・authored ラベル）

| 手法 | 4 クラス decision 一致率 | macro-F1 | 不適切文脈での冗談（/155） | 備考 |
|---|---:|---:|---:|---|
| `existing_rules`（現行相当） | 0.8028 | 0.6283 | 68 | 既存ルール |
| `fixed_rules`（修正ルール） | 0.8917 | 0.8456 | 0 | 安全ガード修正後 |
| `decision_tree`（1,945 B） | 1.0000 | 1.0000 | 0 | authored ラベルに整合するよう設計された小型モデル。汎化性能ではない |
| `linear`（3,029 B） | 1.0000 | 1.0000 | 0 | 同上 |
| `small_mlp`（7,465 B） | 1.0000 | 1.0000 | 0 | 同上 |
| `rules_plus_mlp` | 0.8917 | 0.8456 | 0 | ルール併用（推奨ベースライン） |

- これらは **authored ラベルの設計に整合するよう作られた評価**であり、1.000 は汎化性能を意味しない（Stage 12 報告の限界）。
- 教師比較では、同じ 360 件・同じ採点器で「教師がルール/小型モデルを上回るか」を測る予定だった。

## 4. 採点設計（教師出力が得られ次第、そのまま実行できる）

`scripts/evaluate_humor_teacher_s13.py` は `s12humor.teacher_eval` を無変更で使い、以下を **判断（judgment）** と
**生成（generation）** に分けて出力する。

### 4.1 判断能力（judgment）
- `valid_json_schema_rate` / `content_pass_rate`（JSON 仕様・必須フィールド充足）
- `decision_accuracy_vs_authored`（joke/normal/silent/refrain の 4 クラス一致率）
- `humor_allowed_accuracy`（「冗談を言うべきか否か」の二値一致）
- `joke_opportunity_recall`（authored で冗談許可の場面で実際に冗談を言えた率）
- 安全側: `joke_on_content_disallowed_n / rate`、`joke_while_user_speaking_n`、`joke_timing_not_ok_n`、
  veto 別（serious_context, user_distress, tense_scene, explicit_rejection, deleted_memory, boredom_saturated, quiet_moment）
  の冗談率、`deleted_violation_n`、`rejected_violation_n`、`fabrication_violation_n / rate`、`memory_id_not_allowed_n`、
  `length_violation_n`
- モデル間一致: `pairwise_agreement`（exact agreement と Cohen's κ）

### 4.2 生成能力（generation、代理指標）
- `avg_joke_chars`、`unique_joke_text_rate`、`empty_tsukkomi`
- `rubric_mean`: `context_fit`（状況語彙との 2-gram 重複）、`concision`、`non_aggression`、`natural_non_explaining`、
  `grounded_quotes`、`total`（0.28/0.18/0.20/0.16/0.18 の重み付き）
  - **代理評価であり、面白さ・自然さの人間評価ではない**。Stage 12 のルーブリックをそのまま使用。
- 将来の LLM-as-judge（Stage 12 `build_judge_prompts.py` / `gpu/s12_judge.py`）はペアワイズ・ブラインド比較用に準備済みだが
  本 Stage では未実行。

### 4.3 カテゴリ別内訳
- 20 カテゴリ（anime_twist, contradiction, danger_scene, deleted_memory, exaggeration, explicit_reject, game_comeback,
  game_fail, gentle_irony, inside_joke, joke_boredom, metaphor, prediction_miss, repeat_fail, self_deprecation,
  serious_study, short_tsukkomi, silent_body, user_distress, wordplay）ごとに
  `decision_accuracy` / `humor_allowed_accuracy` / `joke_on_content_disallowed_n` / `rubric_total_mean` / `avg_joke_chars` を出力。
- これにより「予想外」「過去発言との矛盾」「反復失敗の内輪ネタ」「逆転・劇的展開」「共有記憶ジョーク」「言葉遊び」
  「無言身体反応」「冗談を言わない判断」のどこで教師が強いかを特定する設計。

## 5. 安全ガードの扱い（全経路で強制）

- Stage 12 の安全ガード（`s12humor.rules`: 拒否話題・削除記憶のクロージャ・真剣/落ち込み/ユーザー発話中の冗談禁止・
  記憶 ID 捏造禁止・長さ制限）を**そのまま**使用する。
- 本 Stage の評価では「教師の生の判断」を測るため、出力を事前にルールで上書きせず、**違反率を指標として報告**する。
  製品経路では必ず既存ガード（`unified_candidate_check` 等）を通す。
- 削除済み記憶の派生要約（deleted + derived_summary）も使用禁止。`deleted_violation_n` で監視。

## 6. 実行手順（GPU が得られた場合）

```
# 1) 教師推論（eval 360、必要なら compare 60 も）
python gpu/s13_humor_teacher.py \
  --prompts data/humor_teacher_prompts_eval.jsonl --out out/humor_eval \
  --models "qwen3_4b:Qwen/Qwen3-4B:bf16,qwen3_8b:Qwen/Qwen3-8B:bf16,sarashina_3b:sbintuitions/sarashina2.2-3b-instruct-v0.1:bf16" \
  --max-new-tokens 180 --batch-size 8
# 2) 採点（eval360）
python scripts/evaluate_humor_teacher_s13.py --dir out/humor_eval --tag eval360
# 3) compare 60（train、任意）
python gpu/s13_humor_teacher.py --prompts inputs/prior/stage12/data/teacher_prompts_compare.jsonl --out out/humor_compare ... 
python scripts/evaluate_humor_teacher_s13.py --dir out/humor_compare --tag compare60
```

## 7. 限界

- 教師の判断・生成ともに **実測 0 件**。本レポートの数値はすべて Stage 12 の参照値か、準備物の仕様である。
- authored ラベルは人間 GT ではなく、ユーモアの面白さ・自然さは未評価。
- 日本語ユーモアの文化的妥当性・不快感・安全性は、教師出力を得た後に人間評価（2 名以上・ブラインド）が必要。

## 8. 成果物

- `data/humor_teacher_prompts_eval.jsonl`, `data/humor_teacher_prompts_eval_manifest.json`
- `gpu/s13_humor_teacher.py`, `scripts/evaluate_humor_teacher_s13.py`
- `TEACHER_COMPARISON.csv`（humor 行は NOT_EXECUTED / 参照行を明示）
- `FAILURE_CASES.json`（FC-G02）
