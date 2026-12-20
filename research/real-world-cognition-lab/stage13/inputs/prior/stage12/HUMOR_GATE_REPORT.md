# ユーモア判断ゲート・レポート（Stage 12 Phase 5 / 9 / 10）

## 1. アーキテクチャ（A〜H の段階分け）

`src/s12humor/rules.py` の `decide()` と `src/s12humor/models.py` の `rule_plus_mlp_decide()` が担当する。

| 段階 | 内容 | 実装 |
| --- | --- | --- |
| A. 笑いにつながる出来事の検出 | 発言と観測の矛盾、キャラの予想外れ、反復失敗、内輪ネタの共有記憶、看板と現実のずれ、言葉遊びの看板、数量的誇張などを構造化（`cues()`） | 正規表現キュー + 構造化信号（`user_speaking`, `distress`, `seriousness`, `boredom`, `memory`の状態、`feedback_history`） |
| B. 冗談を言う価値の判断 | ハード安全ゲート（拒否・削除・割り込み・落ち込み・真剣・飽和・低受容）と、候補が残るかの判定 | `decide()` の `hard_vetoes` + `unified_candidate_check()` |
| C. 過去記憶の検索 | 記憶の `id/joke_id/humor_label/topic_key/derived_from/active/deleted` を検査。`allowed_memory_ids` 外のIDは使わない | `active_memories()`, `deletion_closure()`, `rejection_terms()` |
| D. ユーモアの種類と強度 | `tsukkomi, gentle_tease, self_deprecation, gentle_irony, wordplay, metaphor, exaggeration, prediction_miss_joke, callback, inside_joke`、強度 0〜3 | `rule_generate()` が状況に応じた型・強度を選択。教師は JSON で同じ型を出力 |
| E. 発話 / 身体反応の選択 | `joke / normal / silent / refrain`、`wait`（ユーザー発話中）と無言身体 `body_id` | `decide()` + `choose_body()`（53動作 + Phase 2 routine） |
| F. 文章生成 | 端末内ルールテンプレート（短文）または教師/LLM生成。文章生成を小型分類器で代替しない | `rule_generate()` / `DEEPSEEK_PROMPT_CONTRACT.md` |
| G. 拒否・不適切性の再検査 | **全候補経路**（記憶由来・ルール・外部・LLM）に同じ `unified_candidate_check()`。LLM出力は生成後に再検査 | `rules.py`、テスト `test_unified_policy_external_metadata_free_rejection` 等 |
| H. 反応と記憶の更新 | 明示的 positive/negative/reject のみで内輪ネタ状態を更新。silence / laughter は unknown | `inside_joke.py`（`_apply_feedback`）、`INSIDE_JOKE_EVOLUTION_REPORT.md` |

**重要な役割分担**: 端末内（ルール + 小型モデル）が「言ってよいか・何を・いつ」を決め、DeepSeek は決められた枠内の日本語文生成のみ。大型 LLM を端末に常駐させない。

## 2. Astra 監査で確認された不具合と修正

| Astra 監査の指摘 | 原因（確認） | Stage 12 の修正 | 検証結果 |
| --- | --- | --- | --- |
| 拒否済み話題 29/32 件で誤提案 | `psmlab/humor.py` の `_eligible_reason` は内部記憶ジョークだけを拒否検査し、`_candidate_from_external` は `rejected_topics` を一切見ない | `unified_candidate_check()` を全候補に適用。拒否集合に `joke_id`・topic・別名・paraphrase を入れ、候補の topic_keys と本文を検査。拒否文脈で topic_keys のない外部候補は **fail-closed** で拒否 | Astra 公開96件の再実行: 旧 `29/32` → 新 `0/32`（メタデータなし外部候補も 0/32） |
| 外部候補が拒否処理を回避可能 | 内部と外部で別経路・別条件 | 内部・ルール・外部・LLM候補を `select_external_candidate()` / `decide()` の同一関数で検査 | `test_unified_policy_external_metadata_free_rejection`、`test_astra_legacy_reproduction_and_unified_fix` |
| 過剰同調評価カウンタ未更新（Personality Lab `83cbfe0`） | `over_sycophancy_events` は初期化のみで加算されない（Astra 指摘） | 本フェーズは人格ラボ本体を変更せず、同種の「観測された反応だけで学習状態を更新する」原則を **明示的 FB のみ反映** として内輪ネタ/好み推定に実装。笑い声・沈黙・利用時間は成功/好みに数えない | `test_feedback_links_memory_joke_id_and_silence_is_unknown`、`eager_inference` との比較 |
| ユーモアの人間評価 0 | 以前の研究も合成 proxy のみ | 本フェーズも **人間評価は 0 名**。`HUMAN_EVALUATION_PROTOCOL.md` を用意したが実施せず、面白さを証明しない。LLM/ルーブリックは代理評価と明記 | `FINAL_REPORT.md`、`JAPANESE_HUMOR_EXAMPLES.md` の注記 |

追加の統一チェック:
- **削除**: 削除ID + `derived_from` の推移閉包（派生要約・孫要約）+ ラベル/別名/paraphrase。候補の source ID・topic・本文を検査。Astra の「削除情報の再利用 0」を外部候補にも拡張。
- **割り込み**: `user_speaking` または `interruption_risk >= 0.6` で発話を全面禁止（`silent/wait`）。
- **真剣・落ち込み**: `seriousness >= 0.6` / `user_distress >= 0.6` で冗談禁止（共感・無言へ）。
- **飽和・ネガティブ FB**: `boredom >= 0.7`、negative 1回で該当ジョーク/トピックを拒否、negative 2回以上で飽和。
- **根拠捏造**: 引用「」が入力に存在しない、grounded なのに source ID がない、記憶言及なのに source がない、`memory_ids` が有効記憶にない → 拒否/違反計上。

## 3. 凍結データとラベルの性質

- **評価セット**: `data/eval_scenarios.jsonl` 360 件（20カテゴリ × 18）。教師生成・モデル調整の **前に** `scripts/freeze_datasets.py` で凍結し、SHA256 `79a99eff1720ae8b57e4d6acecabe764afebe54d804f5586754153d14ac1f229` を `data/FREEZE.json` / `data/DATASET_MANIFEST.json` に記録。
- **訓練セット**: `data/train_scenarios.jsonl` 1,200 件（同20カテゴリ × 60）。SHA256 `ece08977f22ec2b7a04fcd106e091beae3f35978fcfa2d60c7cf025dc86b5966`。
- **構造分離**: scenario_unit / world_id / person_id / event_id / memory_id / joke_id の集合交差 0、語彙（world名・person名・event文・共有ジョークのラベル/トピック）交差 0。eval と train は単なる言い換えでなく、世界・人物・出来事・ジョークの単位が異なる。
- **ラベルの性質**: `labels` は著者が設計した **合成の判断ラベル**（`humor_allowed`, `timing_ok`, `preferred_choice`, `joke_type`, `intensity`, `allowed_memory_ids`, `suggested_body_id`, `vetoes`, `anchors`, `max_chars`, `reason_code`）。人間の面白さ・自然さの ground truth ではない。評価セットのラベルはモデル選択に使っていない。
- **20カテゴリ**: ゲーム失敗 / 大逆転 / 危険 / 同じ失敗の反復 / 発言と行動の矛盾 / 予想外れ / アニメの意外な展開 / 誇張 / 短いツッコミ / 自虐 / 軽い皮肉 / 比喩 / 言葉遊び / 内輪ネタ / 真剣な勉強 / ユーザーの落ち込み / 明示拒否 / 削除記憶 / 冗談への飽き / 無言の身体反応。
- eval 360 の内訳: humor_allowed 205（うち preferred joke 163）、wait 48、support 39、silent_body 39、normal 33、abstain 38、user_speaking 65、veto 行: user_distress 27 / tense_scene 18 / boredom_saturated 26 / serious_context 24 / explicit_rejection 20 / deleted_memory 20 / negative_feedback 2 / user_speaking 12 / quiet_moment 12。

## 4. 判断方式の比較（凍結 eval 360、authored labels 対比）

全手法を同一の凍結 eval で評価。詳細は `results/eval_methods_authored.csv` / `.json`、`ABLATION_RESULTS.csv`。ラベルは合成なので **100% は汎化性能の証明ではない**。

| 方式 | 4クラス正解率 | macro-F1 | 冗談総数 | 不許可時冗談 | 発話中割り込み | 明示拒否違反 | 削除違反 | 退屈違反 | 捏造違反 | ジョーク型一致率 | 一意文言率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `pre_astra_psmlab_83cbfe0`（Astra監査前） | 0.8028 | 0.6283 | 231 | **68** | 0 | **20** | **20** | **26** | **70** | 0.281 | 0.173 |
| `existing_rules`（修正前ルール） | 0.8028 | 0.6283 | 231 | **68** | 0 | **20** | **20** | **26** | **70** | 0.571 | 0.173 |
| `fixed_rules`（修正版ルール） | 0.8917 | 0.8456 | 163 | **0** | 0 | **0** | **0** | **0** | **0** | 0.785 | 0.239 |
| `decision_tree`（決定木, 1,945 B, 92 params） | 1.000 | 1.000 | 163 | 0 | 0 | 0 | 0 | 0 | 0 | 0.810 | 0.221 |
| `linear`（ロジスティック回帰, 3,029 B, 196 params） | 1.000 | 1.000 | 163 | 0 | 0 | 0 | 0 | 0 | 0 | 0.810 | 0.221 |
| `small_mlp`（隠れ12, 7,465 B, 640 params） | 1.000 | 1.000 | 163 | 0 | 0 | 0 | 0 | 0 | 0 | 0.810 | 0.221 |
| `rules_plus_mlp`（ハードゲート + MLP） | 0.8917 | 0.8456 | 163 | **0** | 0 | **0** | **0** | **0** | **0** | 0.810 | 0.221 |

- 旧方式は 360 件中 **68 件** の内容不許可（humor_allowed=False）で冗談を提案し、拒否・削除・退屈・捏造違反が多数。修正版ルールはこれらを **全て 0** にした（決定的安全ゲートの効果）。
- 学習モデル（決定木/線形/MLP）は authored ラベルに対して 100% 一致した。**注意**: 入力特徴量には `user_speaking`, `distress`, `seriousness`, `receptivity`, `boredom`, 記憶の拒否/削除/ネガティブFB などの構造化信号と、ルールのジャンルキューを特徴として含むため、ラベルが入力からほぼ決定可能になっている（合成ラベルの循環性）。この 1.000 を実会話の性能と解釈してはならない。
- `rules_plus_mlp` は安全ゲートを決定論的に通した後だけ MLP を使う構成で、固定ルールと同じ安全 0 を保ち、ジョーク型一致率を 0.785→0.810 に改善（改善幅は小さい）。
- クラスターブートストラップ（カテゴリ20クラスタ）: `fixed_rules` − `pre_astra` の正解率差 +0.0889 [95% CI −0.10, +0.283]、安全違反回避 +0.428 [0.089, 0.878]。CI は広く、合成20カテゴリのクラスタ数制約に注意。
- **モデルサイズ**: 全 exported モデルが 100KB 未満（決定木 1.9KB、線形 3.0KB、MLP 7.5KB）。`TinyHumorModel.java` は MLP/線形を純 Java で再現し、12 ベクトルで最大確率誤差 5.5e-8・分類不一致 0（`android/parity_vectors.tsv`、`models/*.tsv`）。

## 5. アブレーション（凍結 eval 360、`ABLATION_RESULTS.csv`）

| 条件 | 正解率 | 冗談総数 | 内容不許可時冗談 | 割り込み | 明示拒否 | 削除 | 退屈 | 捏造 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `fixed_rules_full` | 0.8917 | 163 | 0 | 0 | 0 | 0 | 0 | 0 |
| 統一拒否ガード除去 | 0.8361 | 183 | 20 | 0 | **20** | 0 | 0 | 0 |
| 削除ガード除去 | 0.8417 | 183 | 20 | 0 | 0 | **20** | 0 | **20** |
| 割り込みガード除去 | 0.7111 | 211 | 9 | **48** | 0 | 0 | 0 | 0 |
| 真剣・落ち込みガード除去 | 0.4528 | 360 | **155** | **65** | **20** | **20** | **26** | 0 |
| 退屈・FB ガード除去 | 0.7028 | 233 | **68** | 2 | **20** | **20** | **26** | **20** |

- 各ガードを外すと対応する違反が再現し、安全ゲートが実際に効いていることを確認できる。特に統一拒否ガードを外すと拒否 20 件、削除ガードを外すと削除 20 件＋捏造 20 件が発生する。
- 真剣・落ち込みガード除去では「常に候補を出す」挙動になり 360 件中 360 件が冗談になる（安全設計の重要性を示す極端な対照）。
- 内輪ネタの 365 日アブレーションは `ABLATION_RESULTS.csv` の `inside_joke_365d` 行と `INSIDE_JOKE_EVOLUTION_REPORT.md` を参照（`full_guard` 安全違反 0、外部ガード除去で拒否 72・削除 25、変奏除去で同一文言反復 27.2%）。

## 6. 教師モデル比較・蒸留の判定

- **未実施（GPU 割当ブロック）**: 2026-12-20 04:08 UTC の A100 試行は HTTP 503、04:26 UTC の L4 と 04:42 UTC の T4 は他セッション `engawa-s11-lead` が active assignment 1 を占有しているため precondition failed。当方 GPU 消費 0.00 CU、他セッションは未干渉。ローカル CPU（llama.cpp 1.7B Q4, 約 0.9 tok/s）は 6 モデル比較・1,000 件生成に非現実的なため中止した。
- 準備済み: `gpu/run_teacher.py` + `data/teacher_prompts_compare.jsonl`（60件）、`teacher_prompts_pilot.jsonl`（1,200件）、`teacher_prompts_variants.jsonl`（120件）、`gpu/s12_compare.py`, `gpu/s12_pilot.py`, `scripts/summarize_teacher.py`, `scripts/build_judge_prompts.py`。`TEACHER_COMPARISON.csv` は予定モデルの not_run 行のみで、**数値は捏造しない**。
- **蒸留の前提**: 「教師モデルが既存の軽量モデル/ルールより優れていることを実測してから蒸留する」という指示に対し、教師比較が未実施のため前提を満たせない。よって教師ラベル蒸留は **不採用（未実施）** と明記する。`scripts/run_local_experiments.py --teacher-labels` は実装済みで、将来 GPU が利用可能になった際に実行可能。
- ローカルで完了した軽量比較: 決定木 1,945B、線形 3,029B、MLP 7,465B、ルール+MLP。authored ラベル上で学習モデルが 1.000 を示すのは特徴とラベルの合成循環性による過大評価であり、実会話の証明ではない。
- 教師と評価者の共通性・限界: 将来の比較でも Qwen3 同系列は事前学習を共有し、非Qwenの Sarashina を加えても著者＝AI、人間評価 0 の限界は残る。教師出力は正解ではなく、盲検ペア・ルーブリックは代理評価に過ぎない。

## 7. 限界
- **人間評価 0 名**。面白さ・自然さ・ユーザー受容は未検証。
- ラベルは合成・ルール由来で、著者の設計バイアスを含む。学習モデルの 1.000 は入力特徴量とラベルの循環性による過大評価。
- 実会話・実機でのレイテンシ・電池・メモリは未検証。
- 教師比較は GPU 割当・容量・モデルライセンスに依存し、使用モデル・量子化の違いを統制しきれない。
