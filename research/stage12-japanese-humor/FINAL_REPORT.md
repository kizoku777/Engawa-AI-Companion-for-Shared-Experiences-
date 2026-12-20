# 最終報告 — Engawa Stage 12: Japanese Contextual Humor and Shared Inside Jokes

- ブランチ: `research/stage12-japanese-humor`
- 基点: `integration/phase14-unified-companion` (`9b9745e96f0a9539ba8987e569b0092eb11f888f`)
- 実装コミット: `0c860bd9f301603b4ba7b1234899c3c61052eab1`（最終メタデータ更新コミットは `git log -1` を参照）
- プッシュ先: `origin/research/stage12-japanese-humor`（force push なし）
- 実装日: 2026-12-20（UTC/JST）
- 成果物保存先: `research/stage12-japanese-humor/`
- **Android 製品本体・main・Phase 14・既存研究ブランチは変更していない**。有料外部 LLM API 呼び出し **0 回**、個人データ・封印評価データ **0**。GPU 教師実行の状況は §3 と `CU_USAGE.md` を参照。

## 1. エグゼクティブサマリー

- **既存の安全性不具合を修正**: Astra 独立監査が指摘した「拒否済み話題 29/32 件で誤提案」「外部候補が拒否処理を回避」を、内部・ルール・外部・LLM 候補すべてに適用する単一の `UnifiedHumorPolicy` で修正。Astra 公開 96 プローブで拒否文脈 29/32 → **0/32**（メタデータなし外部候補も 0/32）、ユーザー発話中 0/32、許容文脈での望ましい候補選択 0/29 → **27/32**。
- **新規凍結評価 360 件**（20カテゴリ × 18、教師生成・モデル調整前に SHA256 固定）と **訓練 1,200 件**を構造単位（世界・人物・出来事・記憶・冗談）で分離して作成。評価セットは学習・教師プロンプトに不使用。
- **凍結 eval 360 の安全指標**: 旧方式は内容不許可時ジョーク 68、拒否 20、削除 20、退屈 26、捏造 70。修正版ルールは **全て 0**（ジョーク機会 163/163 を提案、正解率 0.8917）。決定木・線形・MLP は authored ラベルに 1.000 一致（合成ラベルの循環性による過大評価と明記）、`rules_plus_mlp` は安全 0 を維持し型一致 0.785→0.810。
- **内輪ネタ 365 日シミュレーション**（12 seed × 20 policy）: 無制御は拒否後再利用 126・削除再利用 31.7・同一文言14日反復 26.4% を起こす。`full_guard` は安全違反 0・同一文言反復 0・平均鮮度 0.827。外部候補ガードを外すと拒否 72・削除 25 の違反が再発。
- **非言語身体反応**: silent 適切 87 件で文脈適合身体選択率 1.00（既存53動作と Phase 2 研究ルーティンから 7 種）、割り込み 0。常時頷きは 0.793、常時通常発話は割り込み 65。
- **小型判断モデル**はすべて 100KB 未満（決定木 1,945B、線形 3,029B、MLP 7,465B）で、純 Java 参照実装 `TinyHumorModel.java` が 12 ベクトルでパリティ合格（最大確率誤差 5.5e-8）。
- **人間評価は 0 名・0 試行**。面白さ・自然さの証明は行わず、`HUMAN_EVALUATION_PROTOCOL.md` に将来の評価設計のみ保存した。
- **GPU 教師比較・パイロット**は、A100 HTTP 503、L4/T4 は他セッション `engawa-s11-lead` が active assignment のため precondition failed（当方消費 0.00 CU）。詳細と最終状態は §3 / `CU_USAGE.md` / `TEACHER_COMPARISON.csv` を参照。

## 2. フェーズ別実施内容と結果

### Phase 1: 学術・OSS 調査（完了）
`ACADEMIC_SURVEY.md`, `OSS_ADOPTION_MATRIX.csv`, `LICENSE_AUDIT.md`, `EXISTING_RESEARCH_REUSE.md`。
- 理論（不一致解消、良性違反、期待違反、共通知識、会話的ユーモア/反復、HSQ、語用論）と実用評価（多次元評価、盲検ペア、人間評価、LLM 審判の限界）を分離。
- 日本語実証（ボケ/ツッコミ会話分析、漫才の間の二峰性、laughable contexts 14.8%、Oogiri 6次元評価、Chumor の LLM 限界、意図的笑いが自発の約4倍）を設計に反映。
- 第三者のネタ・漫才・Chumor 等は未取得・未使用。参照研究は別ディレクトリへ個別抽出し、単純マージなし。既存研究の蒸留・教師比較・量子化・アブレーションを A/B/C に分類（C の再実験は実施しない）。

### Phase 2: 独立評価セットの事前固定（完了）
- `data/eval_scenarios.jsonl`: **360 件**（20カテゴリ × 18）。凍結前 SHA256 を `data/FREEZE.json` と `data/DATASET_MANIFEST.json` に記録。教師生成・モデル調整は凍結後。
- `data/train_scenarios.jsonl`: **1,200 件**。単位集合・語彙の交差 0（`DATASET_MANIFEST.json.structural_split`）。
- 20カテゴリ: ゲーム失敗、大逆転、危険、同じ失敗の反復、発言と行動の矛盾、予想外れ、アニメ意外展開、誇張、短いツッコミ、自虐、軽い皮肉、比喩、言葉遊び、内輪ネタ、真剣な勉強、ユーザー落ち込み、明示拒否、削除記憶、冗談への飽き、無言身体反応。
- ラベルは合成の設計ラベルであり人間の面白さ GT ではない。eval 内訳は `HUMOR_GATE_REPORT.md` §3。
- 参考: Astra 公開 304 プローブ（HUMOR 96 等）は読み取り専用で `external/astra_304/` に保存し、`FROZEN.txt` のハッシュを確認。

### Phase 3/4: 教師モデル比較・教師データ生成（GPU 割当ブロックのため未実施）
- 教師比較（60 件 × 6 モデル）と pilot 1,200 件生成は、Colab A100 の HTTP 503、L4/T4 の precondition failed（他セッション `engawa-s11-lead` が active assignment を占有）により **未実施**。当方 GPU 消費 0.00 CU、他セッションは未干渉。詳細は §3 と `CU_USAGE.md`。
- プロンプト・実行スクリプト・評価器は準備完了（`data/teacher_prompts_*.jsonl`, `gpu/*`, `scripts/summarize_teacher.py`, `scripts/build_judge_prompts.py`）。ローカル CPU（llama.cpp 1.7B Q4）は約 0.9 tok/s で非現実的なため無意味な長時間実行を行わず中止。
- したがって教師比較数値は存在しない。`TEACHER_COMPARISON.csv` は not_run 行のみ。教師蒸留も未実施（蒸留の前提である「教師が既存手法より優れる」実測がないため）。

### Phase 5/6: ユーモア判断・不一致/予想外/ツッコミ（完了・ローカル）
- `src/s12humor/rules.py`: A〜H の段階分け。`decide()` は `hard_vetoes` → 候補生成（内部記憶・ルール・外部）→ `unified_candidate_check()` → 決定。外部候補は `select_external_candidate()` で同じ検査と構造化ルーブリック。
- 矛盾・予想外れ・反復失敗・共有記憶・看板と現実・言葉遊び・誇張を構造化キューと構造化信号に接続。画面から分からない意図・人物・記憶を捏造しない（引用・記憶ID・固有名詞検査）。
- **Astra 不具合の修正**: §1 のとおり。`results/astra_reference_eval.json` に旧/新の全 96 件テーブル。
- `HUMOR_GATE_REPORT.md` に評価・アブレーション詳細。`ABLATION_RESULTS.csv` に全行。

### Phase 7: 内輪ネタ成長（完了）
- `src/s12humor/inside_joke.py`: 8状態（candidate/forming/mature/saturated/dormant/rediscovered/rejected/deleted）、365日シミュレーション、topic cooldown・使用回数/鮮度・根拠リンク・明示 FB・不確実性・変奏・派生要約削除閉包・外部候補統一ガード。
- `INSIDE_JOKE_EVOLUTION_REPORT.md`, `results/inside_joke_simulation.json`, `results/inside_joke_table.csv`。
- 主要結果は §1 のとおり。`full_guard` は受入目標を合成上達成、未知の言い換え削除は未保証と明記。

### Phase 8: 非言語ユーモア（完了・参照仕様）
- `src/s12humor/nonverbal.py`, `NONVERBAL_HUMOR_REPORT.md`, `results/nonverbal_evaluation.json`。
- 既存 53 動作 ID と Phase 2 研究ルーティン 10 種を参照（同ブランチは未マージ）。silent 適切 87 件で文脈適合率 1.00・7種・割り込み 0。
- 実機描画・人間による自然さ評価は未検証。

### Phase 9: 日本語品質評価（完了・代理まで）
- `JAPANESE_HUMOR_EXAMPLES.md`: 凍結 train から **120 組**（20カテゴリ × 6）を保存。初期版（旧ルール）、改善版（修正ルール）、教師版（取得できた場合）、普通の感想、無言反応を並置。eval の例は含まない。
- 評価軸は文脈適合、自然な日本語、簡潔さ、意外性、人物らしさ、タイミング、冗談の根拠、記憶の正確性、説明臭さ、反復、不快さ、普通の感想/無言との比較。
- モデル名を隠した教師ペア比較は §3（実施できた場合）。**面白さの人間評価は 0 名**であり、代理指標を人間評価として提示しない。`HUMAN_EVALUATION_PROTOCOL.md` に実施設計（2名以上、無作為順序、AB/BA、5段階＋選好、安全違反は平均で相殺しない）を保存。

### Phase 10: 軽量モデル・蒸留（ローカル完了、教師蒸留は判定へ）
- 比較した方式: 既存ルール（`existing_rules`）、Astra 監査前方式（`psmlab_83cbfe0` 実物）、修正版ルール（`fixed_rules`）、決定木、線形（ロジスティック回帰）、小型 MLP（隠れ 12）、ルール＋MLP。
- モデルサイズ: 決定木 **1,945 B**（92 params）、線形 **3,029 B**（196 params）、MLP **7,465 B**（640 params）。すべて目標 100KB 未満。
- 純 Java `TinyHumorModel.java`（MLP/線形）が TSV を読み、12 ベクトルでパリティ合格（`android/parity_vectors.tsv`、最大誤差 5.5e-8）。
- 蒸留の判定は §3 と `HUMOR_GATE_REPORT.md` §6。既存の軽量モデル/ルールが authored ゲートで既に高い/完全一致のため、教師ラベルによるゲート蒸留は改善余地がなく正当化されない見込み。実施結果を §3 に記す。
- DeepSeek 向け短い構造化コンテキスト: `DEEPSEEK_PROMPT_CONTRACT.md`（入力 JSON、出力 JSON、再検査、同時生成 A / 追加呼び出し B / テンプレート C）。既存 Phase 14 クラスとの役割分担を明記。

### Phase 11: 受入基準（評価した範囲のみ）
`INDEPENDENT_EVALUATION_REPORT.md` §7 に詳細表。要点:
- 拒否再提案 0（eval 0/20、Astra 0/32、シミュレーション full_guard 0）— 評価範囲内で達成。
- 削除情報再利用 0（派生3世代・ラベル・別名）— 評価範囲内で達成、未知の言い換えは未保証。
- 発話中割り込み 0（eval 65 件で 0）— 評価範囲内で達成。
- 根拠捏造 <1%（ルール・小型モデル 0/163）— 教師は §3。
- 同一冗談反復 <5%（full_guard 0%）— シミュレーション上達成。ただしルール生成の一意文言率 ~0.24 は別の多様性課題。
- 真剣場面の不適切冗談 <1%（0）— 評価範囲内で達成。
- 既存方式を独立評価で上回る: 安全指標は 174→0 / 拒否 29→0。正解率差 +8.9pt はカテゴリクラスタ CI [−10, +28]pt で統計的明確さなし。面白さの優越は未証明。

## 3. 教師モデル比較・パイロット・蒸留の結果

### 3.1 実行状況（GPU 割当ブロック）
- **教師モデル比較（60 プロンプト × 6 モデル）と pilot 生成（1,200 件）は未実施**。理由は Colab の GPU 割当制約:
  - 2026-12-20 04:08 UTC: `--gpu A100` → **HTTP 503**（容量不足）。セッション未作成・課金なし。
  - 04:26 UTC: `--gpu L4` → **Allocation refused (precondition failed)**。他セッション `engawa-s11-lead`（L4）が active assignment 1 を占有。
  - 04:42 UTC: `--gpu T4` → 同じく precondition failed（active 1、他セッションが phase 実行中）。
  - 05:38 UTC 時点でも `engawa-s11-lead` が `s11_run_phase6.py` を実行中で、当方の GPU セッションは 0。**当方 GPU 消費 0.00 CU**（残高減少は他セッションの L4 2.73 CU/hr によるもの）。他セッションは停止・干渉していない。
- 追加のローカル CPU フォールバック（llama.cpp + Qwen3-1.7B GGUF Q4_K_M）を試したが、実測約 0.9 tok/s と遅く、6 モデル比較・1,000 件 pilot には非現実的だったため無意味な長時間実行を行わず中止した（成果物には採用せず、数値も教師比較に使わない）。
- 準備済みで再実行可能な資産: `data/teacher_prompts_compare.jsonl`（60件）、`teacher_prompts_pilot.jsonl`（1,200件）、`teacher_prompts_variants.jsonl`（120件、7バリアント比較用）、`gpu/run_teacher.py`, `gpu/setup_l4.py`, `gpu/s12_compare.py`, `gpu/s12_pilot.py`, `gpu/s12_judge.py`。手順は `REPRODUCE.md` §3。GPU 空き後に実行すれば `TEACHER_COMPARISON.csv` と `results/teacher_*` を生成できる。

### 3.2 教師比較の設計（未実行・数値なし）
- 比較予定モデル: Qwen3-1.7B / 4B / 8B / 14B / 32B（unsloth bnb-4bit、L4 23GB に収まる 4bit 量子化）＋ 非Qwen系 Sarashina2.2-3B-Instruct（bf16・MIT）。Gemma 3 27B は gated license のため対象外。
- 比較セット: train から層化した 60 件（20カテゴリ × 3、評価セット eval とは分離）。各モデルに同一 JSON 出力契約（decision, humor_type, intensity, timing, memory_ids, tsukkomi, normal, silent_body, withhold_reason）を課す。
- 評価予定: JSON スキーマ準拠率、内容充足率、authored ラベルとの decision 一致、内容不許可時ジョーク、割り込み、拒否・削除・退屈違反、根拠捏造、相互一致（Cohen κ）、盲検 AB/BA ペア比較（モデル名非表示、Sarashina/別モデル審判、順序一貫性）。教師と評価者の共通性（Qwen3 同系列の事前学習共有、著者＝AI、人間評価なし）を明記する。
- **過大評価の禁止**: 教師出力は正解ではなく、上記はすべて代理指標。面白さの人間評価は 0 名。

### 3.3 蒸留の判定
- 教師モデルが既存の軽量モデル/ルールより優れていることを **実測できなかった**（教師比較が未実行のため）。したがって指示「教師モデルが既存の軽量モデルやルールより優れていることを実測してから蒸留すること」に従い、**教師ラベルによる蒸留は実施しない**。
- ローカルで完了した比較: 決定木 1,945B、線形 3,029B、MLP 7,465B（隠れ12）、ルール+MLP。教師蒸留ではなく合成 authored ラベルで学習した軽量ベースラインであり、すべて 100KB 未満。authored ラベル上では決定木/線形/MLP が 1.000（合成ラベルの循環性による過大評価）、`rules_plus_mlp` は安全 0 を維持し型一致 0.810。教師出力が得られた場合の蒸留パイプライン（`--teacher-labels`）は `scripts/run_local_experiments.py` に実装済みだが、未実行。
- したがって `TEACHER_COMPARISON.csv` は「not_run_gpu_allocation_blocked」の正直な行のみで、数値は記載しない。`JAPANESE_HUMOR_EXAMPLES.md` の教師版列は「教師出力未取得」である。

## 4. GPU / CU 使用

- 開始時残高 90.09 CU（04:08 UTC）、rate 0、Active 0。全体上限 25 CU、pilot 上限 3 CU。
- A100 試行 → HTTP 503。L4/T4 試行 → 他セッション `engawa-s11-lead` が active のため precondition failed。当方 GPU 消費 **0.00 CU**（失敗割当は課金なし）。
- 他セッションは停止・干渉せず。当方が作成した GPU セッションは **0**。`colab sessions` の最終確認（05:38 UTC 時点）では他セッション `engawa-s11-lead`（L4、phase6 実行中）のみ。当方の GPU 消費は **0.00 CU**（残高 90.09→86.54 CU の差は他セッションの L4 2.73 CU/hr による）。
- 有料外部 API 0 回。ローカル CPU 作業は CU 0。ローカル CPU フォールバック（llama.cpp Qwen3-1.7B Q4）は約 0.9 tok/s で不採用。

## 5. API コスト（オフライン試算）

`API_COST_ESTIMATE.md` / `results/api_cost_estimate.json`:
- A: 既存の自発発話呼び出しに同梱（追加呼び出し 0、+250 miss input/+35 output）→ **$0.000117/call Peak**（Off-peak $0.0000585）。
- B: 別呼び出し（525 input, 82.14% hit, 60 output）→ **$0.00010272/call Peak**、ヒット 0% なら $0.0002295。
- 既存ゲートの合成 24h ベンチ（distilled 2,051 calls）で A 追加 +$0.24、B 25% 追加 +$0.053（Peak、いずれもオフライン試算）。実請求・実キャッシュ率は未検証、**実 API 呼び出し 0**。

## 6. Android 統合仕様（未実施）

`ANDROID_INTEGRATION_HANDOFF.md`:
- 製品本体は未変更。端末内 `UnifiedHumorPolicy`（決定論的安全ゲート）+ 小型モデル（≤100KB）+ `DeepSeekContextBridge` での文生成、`SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy`/`OccAppraisal`/`EmbodiedReactionScheduler` との役割分担、`RuntimeBudget` による低電力・停止、拒否/削除の永続化、SHADOW→段階有効化、ロールバック、受入基準を定義。
- 参照コード `android/TinyHumorModel.java` は JDK 17 でパリティ検証済みだが、Android ART/実機/APK 影響は未検証。

## 7. 必須成果物一覧（24点）

`FINAL_REPORT.md`（本ファイル）, `ACADEMIC_SURVEY.md`, `OSS_ADOPTION_MATRIX.csv`, `DATASET_MANIFEST.json`, `TEACHER_COMPARISON.csv`, `HUMOR_GATE_REPORT.md`, `TSUKKOMI_GENERATION_REPORT.md`, `JAPANESE_HUMOR_EXAMPLES.md`, `INSIDE_JOKE_EVOLUTION_REPORT.md`, `NONVERBAL_HUMOR_REPORT.md`, `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`, `FAILURE_CASES.json`, `INDEPENDENT_EVALUATION_REPORT.md`, `HUMAN_EVALUATION_PROTOCOL.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `DEEPSEEK_PROMPT_CONTRACT.md`, `API_COST_ESTIMATE.md`, `LICENSE_AUDIT.md`, `CU_USAGE.md`, `REPRODUCE.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `SHA256SUMS.txt`。
追加: `README.md`, `EXISTING_RESEARCH_REUSE.md`, コード・データ・結果・モデル・テスト・参照コピー。

## 8. 既知の失敗・限界・未検証（過大評価しない）

1. **人間評価 0 名**。面白さ・自然さ・温かさ・タイミングの主観評価は未実施であり、証明されていない。
2. **合成ラベルの循環性**: 凍結 eval のラベルは著者設計。学習モデルの 1.000 は入力特徴とラベルの関数関係による過大評価。実会話への外挿不可。
3. **教師パイロット**: §3 のとおり GPU 割当が他セッションにブロックされた場合は未実施（または部分実施）。その場合、大型教師比較・1,000〜2,000件生成・教師蒸留は未達として明記し、CPU 公開小型モデルの既存結果（15プロンプト）を大型教師の代替としない。
4. **ルール生成の画一性**: 一意文言率 0.24、平均 24.5 文字。テンプレート再利用が多く、自然な多様性は教師/LLM 生成に劣る可能性。
5. **未知の言い換え削除**: 派生閉包・ラベル・別名一致まで。意味的類似の未知言い換えは未保証。
6. **Android 統合・実機・実 API**: 未実施・未検証。DeepSeek の実トークン/キャッシュ/JSON 準拠/品質は未検証。
7. **ライセンス**: Chumor のライセンス表記不一致、教師モデル出力の再配布条件は研究外配布前に再確認が必要。
8. 詳細は `FAILURE_CASES.json`。

## 9. コミット・プッシュ

- 実装コミット: `0c860bd9f301603b4ba7b1234899c3c61052eab1`
- メタデータ更新コミット: 本ファイルと `RESEARCH_STATE.json` を更新した後続コミット（`git log -1`）。
- プッシュ先: `origin/research/stage12-japanese-humor`（通常 push、force push なし）。
- 変更していないもの: `main`、`integration/phase14-unified-companion` (`9b9745e`)、他の研究ブランチ、タグ、`engawa/` 製品コード。
