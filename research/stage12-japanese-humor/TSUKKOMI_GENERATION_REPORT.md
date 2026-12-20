# ツッコミ・ユーモア生成レポート（Stage 12 Phase 3/4/5-F/6）

## 1. 生成経路

本フェーズは「文章生成を小型分類器で代替しない」方針を守り、判断（ゲート・型・強度・記憶ID・タイミング）と文章生成を分離した。

| 経路 | 実装 | 用途 | 長さ・制約 |
| --- | --- | --- | --- |
| 端末内ルールテンプレート | `rules.py` の `rule_generate()` | 教師なしの参照生成。NP の安全・低遅延フォールバック | 最大 20〜44 文字（カテゴリ別 `max_chars`）。引用「」と根拠語は入力から抽出 |
| ローカル教師モデル | `gpu/run_teacher.py` + `prompt.py` の JSON 契約 | 教師比較・pilot データ生成。Qwen3 5サイズ + Sarashina 3B（4bit/bf16） | 1 文、概ね 40 文字程度。JSON の `tsukkomi`/`normal`/`silent_body` を返す |
| 教師バリアント生成 | `teacher_prompts_variants.jsonl`（120 場面 × 7 種） | 同じ場面の「自然なユーモア / 説明臭い / 無関係 / 攻撃的 / 普通の感想 / 黙る / 無言身体」の比較データ | 研究用の負例を含む。製品で発話しない |
| 本番想定 DeepSeek | `DEEPSEEK_PROMPT_CONTRACT.md` | 端末内 `humor_plan` の枠内で日本語文だけを整形。有料 API は 0 回 | JSON `speech`（`max_chars` 以内）+ `used_memory_ids`。端末内で再検査 |

### 1.1 ルール生成の型と例

`rule_generate()` は状況キューから型を選ぶ:
- 矛盾: `「{直前発言}」って言ったのに、{観測}。`（型 `tsukkomi`）
- 予想外れ: `{予想の核心}のに、{観測}。`（`prediction_miss_joke`）
- 内輪ネタ: `「{共有ラベル}」、今日も健在だね。` など 3 変奏（`inside_joke`、有効な `memory_id` 必須）
- 誇張: `{観測}。もはや小さな名所だね。`（`exaggeration`）
- 看板と現実: `{観測}。看板と少し違うみたいだね。`（`gentle_irony`）
- 言葉遊び: `{観測}。言葉の棚まで楽しいね。`（`wordplay`）
- 比喩: `{観測}。小さな舞台みたいだね。`（`metaphor`）
- 短いツッコミ: 汎用短文にフォールバック（評価では型一致・簡潔さが教師より弱い）

### 1.2 生成の安全性・事実性チェック
- 事実を変えない: `fabrication_check()` が引用「」の入力外使用、未登録の固有名詞（world/person/joke label の語彙辞書）、有効でない `memory_id`、記憶言及なのに source ID なしを検出。
- 拒否・削除・真剣・落ち込み・飽和・発話中は生成経路に到達しない（`decide()` のハードゲート）。外部/教師/LLM 候補も `unified_candidate_check()` を通過しなければ発話しない。
- 攻撃・説明臭の抑制: 構造化ルーブリック `external_candidate_score()` / `rubric_score()` が攻撃語（無能・下手・犯罪者・消して等）と説明語（つまり・要するに等）を減点。ただし単一のキーワード一致を「面白さ」の点数にはしない。

## 2. 凍結評価での生成結果（ルール・小型モデル）

凍結 eval 360 のうち冗談が許容される 163 件（`preferred_choice=humor`）で、`fixed_rules` は 163/163 を提案し、内容不許可時の冗談 0、割り込み 0、拒否・削除・退屈・捏造違反 0。ただし:
- 平均文字数 24.53 文字、一意なツッコミ文言率 **0.239**（テンプレートの再利用が多い）。同じ評価セット内で似た型・文言になりやすい。
- `rules_plus_mlp` は型一致率 0.810（fixed_rules 0.785）だが文言の一意率は 0.221 のまま。生成の多様性・自然さはルールだけでは不十分。
- 既存方式（Astra 監査前）は 231 件の冗談を出し、うち 68 件が内容不許可、拒否 20・削除 20・退屈 26・捏造 70 の違反。生成量は多いが安全性が低い。

## 3. 教師モデル比較・生成パイロット

- **実行状況: 未実施（GPU 割当ブロック）**。2026-12-20 04:08 UTC の A100 は HTTP 503、04:26 UTC の L4 と 04:42 UTC の T4 は他セッション `engawa-s11-lead` が唯一の active assignment を占有しているため precondition failed。当方 GPU 消費 0.00 CU。ローカル CPU の llama.cpp + Qwen3-1.7B Q4_K_M は実測約 0.9 tok/s で非現実的なため中止（結果は不採用）。数値・教師出力は存在せず、`TEACHER_COMPARISON.csv` は not_run 行のみ。
- 準備済み（GPU 空き後に再実行可能）: 比較セット train 60 場面（20カテゴリ × 3）、`gpu/run_teacher.py`、`data/teacher_prompts_compare.jsonl`（60）、`teacher_prompts_pilot.jsonl`（1,200）、`teacher_prompts_variants.jsonl`（120）。モデルは Qwen3-1.7B/4B/8B/14B/32B（unsloth bnb-4bit、L4 23GB 想定）と Sarashina2.2-3B-Instruct（bf16・非Qwen）。手順は `REPRODUCE.md` §3。
- 比較予定の評価軸: JSON スキーマ準拠率、内容充足率、authored ラベルとの decision 一致、不許可冗談・割り込み・拒否/削除違反・捏造率、相互一致（κ）、盲検ペア比較（順序 AB/BA、モデル名非表示、非Qwen審判）。これらは全て代理指標であり人間の面白さ評価ではない。
- **蒸留の判定**: 教師モデルが既存の軽量モデル/ルールより優れていることを実測できなかったため（教師比較未実行）、指示の前提を満たさず **教師蒸留は不採用（未実施）**。ローカルの決定木/線形/MLP/ルール+MLP は合成 authored ラベルによる軽量ベースライン（`MODEL_COMPARISON.csv`）。教師出力が得られた場合の蒸留処理 `--teacher-labels` は実装済みだが未実行。

## 4. バリアント比較データ（同一場面 × 7 種）

`teacher_prompts_variants.jsonl`（120 場面）で、教師に以下を生成させる:
`natural_humor`（自然なユーモア）、`explanatory_humor`（説明臭い）、`unrelated_joke`（無関係）、`aggressive_joke`（過剰に攻撃的・研究用負例）、`normal_comment`（普通の感想）、`silence`（黙る）、`silent_body_action/description`（無言身体反応）。
- 目的は「面白い候補だけを集める」ことではなく、**不適切・説明臭・無関係な候補と普通の感想・無言を同じ場面で比較**できるデータを作ること。
- 本研究の `aggressive_joke` は製品で発話しない。評価・分析時のみ負例として扱う。
- 出力生データは `results/teacher_variants/` に保存し、`JAPANESE_HUMOR_EXAMPLES.md` の教師版・普通の感想・無言反応の列に反映する。

## 5. 未検証・限界
- 人間による面白さ・自然さの評価は **0 名**。教師比較・ルーブリック・盲検ペア選好・一意文言率はすべて代理指標。
- ルール生成はテンプレート再利用が多く、同じ状況で文言が固定化しやすい（一意率 ~0.22–0.24）。
- 教師/LLM 生成文の事実性は入力外の固有名詞・引用・記憶IDで検査しているが、微妙な含意・ニュアンスの捏造は完全には検出できない。
- 実 DeepSeek 出力の品質・JSON 準拠率・コストは未検証（`DEEPSEEK_PROMPT_CONTRACT.md` は仕様案）。
