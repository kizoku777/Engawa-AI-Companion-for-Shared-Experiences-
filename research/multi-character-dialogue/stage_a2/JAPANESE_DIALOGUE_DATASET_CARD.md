# JAPANESE_DIALOGUE_DATASET_CARD — Stage A2 Teacher-Generated Dialogue

- 作成日: 2026-12-22 JST
- データセット名: `engawa-stage-a2-teacher-dialogue`
- 生成教師: `Qwen/Qwen3-8B` (Apache-2.0), 4bit nf4, Colab L4 22.03GiB
- 生成スクリプト: `stage_a2/scripts/generate_dialogues.py`（チェックポイント追記・再開可能）
- 生データ: `stage_a2/data/teacher_gen.jsonl`（4,032行）、`teacher_gen.state.json`、`teacher_gen.metrics.jsonl`
- 前処理済み: `stage_a2/data/a2_dataset/{train,dev,test}.jsonl`, `parse_failures.jsonl`, `stats.json`
- 注意: 本データは**教師LMの生成出力**であり、人間が作成・評価した会話GTではない。Stage A の authored oracle データセットとは別物。

## 1. 規模・実行状況（正直な記録）

| 項目 | 値 |
|---|---:|
| 生成目標候補 | Pilot 10,000会話 / 本実験 50,000 / 拡張 100,000〜300,000 |
| **今回生成した会話** | **4,032**（時間枠による途中終了。10k/50k/拡張は未完了） |
| JSONパース成功 | 3,895（96.6%） |
| パース失敗（失敗分析用に隔離） | 137（3.4%） |
| 完全重複除去 | 1 |
| 近似重複除去（同条件内） | 2 |
| cross-condition near-dupes (>=0.95) | 0 |
| 最終ユニーク会話 | **3,892** |
| train / dev / test | **3,134 / 388 / 370** |
| グループ重複 (train-dev / train-test / dev-test) | 0 / 0 / 0 |
| 各splitのシナリオ数・ペア数 | 20 / 10（全split共通） |
| 対話長 (文字) mean / p50 / p95 | 141.9 / 131.5 / 248.0 |
| 生成教師 入力トークン / 出力トークン | 1,650,408 / 458,804 |
| unique 入力トークンID / 出力トークンID（state集計） | 1,084 / 3,434 |
| 生成処理時間 | 2,734.8 秒（実測、L4） |

### 条件バランス（意図的に good と bad を含む）
- 生成条件: `good_balanced` 1,344 / `good_creative` 1,344 / `bad` 1,344（raw）
- パース成功後: good 系 2,160（train）/ 268（dev）/ 254（test）、bad 974 / 120 / 116。
- bad スタイル（8種を均等割当、パース成功数）: `bad_unnatural` 179, `bad_parrot` 169, `bad_verbose` 167, `bad_offtopic` 162, `bad_flat` 158, `bad_repetitive` 141, `bad_mechanical` 121, `bad_unfunny` 114。
- 重要: good/bad ラベルは「教師への生成指示条件」に基づく合成ラベルである。bad は意図的に不自然/冗長/鸚鵡返し/機械的交互/面白くない/場面無関係/反復/平板を生成させたもの。**人間の面白さ・自然さの正解ではない。**

### 付随データ（同一教師 Qwen3-8B）
| ファイル | 内容 | 件数・パース成功 | トークン(in/out) |
|---|---|---:|---:|
| `stage_a2/data/gen_unseen.jsonl` | 未見 persona pair/genre の heldout 候補（persona pair 10-13、4 game genres） | 360 / 352 | 142,775 / 42,254 |
| `stage_a2/data/gen_turntaking.jsonl` | DialogLab 用ターン制御（非交互・相づち・割込・沈黙・timing_ms）。初回は truncation で全滅→max_new_tokens 420 で再生成 | 96 / 65（68%パース成功） | 38,325 / 31,946 |
| `stage_a2/data/gen_nopersona.jsonl` | TalkMatrix 比較用 no-persona ベースライン | 32 / 32 | 5,288 / 1,846 |
| `stage_a2/data/gen_replan_labels.jsonl` | 先読み再計画の教師ラベル（16特徴量＋prev/new状態、アクション: REGENERATE_NOW 326 / PARTIAL_DISCARD 185 / KEEP_ALL 65 / WAIT 0） | 576 / 576 | 教師入力/出力は生成ログ参照（`generate_replan_labels.py` 実行ログ） |
| `stage_a2/results/judge_scores.jsonl` | 独立 Judge Qwen2.5-14B-Instruct による合成採点（train 120 + dev 60） | 180 / 180 | judge入力出力は結果/ログ参照 |

## 2. 会話内容・設計

- 20シナリオ: 日常雑談、game_action / game_strategy / game_exploration / game_puzzle / game_narrative / game_unpredictable / game_commentary_live、ボケ・ツッコミ、相づち・割り込み、意見対立、内輪ネタ、話題転換、長時間話題、三者会話（ユーザー発言）、過去の思い出参照、沈黙と会話終了、誤解と訂正、関係性の違い、記憶の削除。
- 10ペア（20人格記述から対照的な組み合わせ）: 穏やか×活発、慎重×大胆、理論派×感情派、楽観×悲観、冗談好き×真面目、世話好き×自由奔放、直感×分析、聞き上手×無口、冗談好き×評論家、負けず嫌い×包容力。
- 関係性4段階: 初対面 / 顔見知り / 親しい友人 / 長年の相棒。
- 仮想日数 1〜180日、記憶 days_ago 2/3/5/7/14/30/60日、共有記憶、ユーザー発言、話し方の傾向をコンテキストに含む。
- 各コンテキスト（`context_id`）につき 3 variant: good_balanced (temp内部0.85), good_creative, bad（badスタイルはcontext hashで割当）。プロンプトは strict JSON `{"lines":[["A","..."],["B","..."],...]}` を要求。
- 各会話の context には `persona_a`, `persona_b`, `pair_id`, `relationship`, `day`, `world`, `event`, `screen_state`, `memory{id,days_ago,text}`, `deleted_memory_ids`, `user_line`, `speaking_approach` を保持。

## 3. 品質・既知の欠陥（失敗分析）

- パース失敗 137件（3.4%）: 主に未閉じJSON・行形式崩れ・長すぎる行。`parse_failures.jsonl` に raw/error を保持。
- 教師生成には人称揺れ（俺/私）、事実矛盾、テンプレ的反復、意図せず不適切な内容（例: 冗談のつもりが性的・攻撃的に読める表現）が含まれる。bad条件だけではなく good 条件にも混入。安全性フィルタ・人間レビューは未実施。
- 「削除記憶」シナリオはプロンプト上で削除済み話題に触れない指示を与えたが、明示的な削除対象事実文をコンテキストから除去した形での因果検証は行っていない（削除伝播の実際の検証は A2-4 の `SharedDialogueMemory` と Stage A Java テストで実施）。
- ゲーム場面はテキスト記述であり、実レンダリング画面・OCR・リアルタイム性は A2-5 (`game_env.py` / `commentary_engine.py`) で別途実験。
- 生成規模は目標候補 10,000 に達していない（4,032で終了）。拡張（5万/10万〜30万）は有用性・時間・CUの観点から未実施。研究の主目的は件数ではなく、実会話文に基づく品質モデル・再蒸留・独立評価・OSS再現であり、これらは実施したが、データ規模の不足は明確な制約である。

## 4. ライセンス・来歴・プライバシー

- 教師モデル Qwen3-8B は Apache-2.0（HF API確認）。プロンプト・ペルソナ・場面・記憶はすべて自作で、既存作品・実在人物・個人データ・有料API出力を含まない。
- 生成データは教師出力の合成データ。再配布・蒸留利用の最終法的確認はオーナー承認事項。
- データ中に人物名・連絡先等のPIIは意図的に含めていない（キャラクターは A/B と性格記述のみ）。

## 5. 推奨利用・禁止される主張

- 利用可: 品質ランカーの学習・評価、先読み/再計画の研究、OSS (TalkMatrix/DialogLab/Sotopia適応) 比較、軽量学生への蒸留、失敗分析。
- 禁止: 「人間が面白いと確認したデータ」「実ゲームの実況品質」と主張すること。test split は最終評価まで封印し、`quality_models.py`/`redistill_a2.py` の `--evaluate-test` でのみ1回評価。
- 人間評価用サンプル: `stage_a2/human_eval/human_scoring_sheet.csv`（40件、採点欄は空欄、keyは別ファイル）。人間採点は未実施。
