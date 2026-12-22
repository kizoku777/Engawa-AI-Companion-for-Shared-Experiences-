# G1 Eval-First CPU Baseline Report (G1-PROTOCOL-FIX-001 / G1-DATA-002 / G1-RERANK-ALT-001 / G1-EVAL-INDEP-003 / G1-HYGIENE-TEST-001)

- 日付: 2026-12-22 JST
- Goal: **G1 自然な日本語会話**
- 状態: **RESEARCHING / passed=false / achieved=false / achievedClaim=false / g1_evidence=false**
- リソース: **CPUのみ・GPU 0 CU・有料API 0回/$0・モデル呼び出し0回・judge 0件・人評価 0件**
- 正規台帳 (`GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`, `RESEARCH_STATE.json`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `LIVE_STATUS.json`, `GPU_LIVE_STATUS.json`) は**未編集**（workflow所有）。本ブランチの変更は `stage_a4/` のみ。

## 1. 実施内容

### G1-LEDGER-RECONCILE-APPLY-001（workflow所有・読み取り専用）
- `g1_reconcile_ledgers.py` の読み取り専用再計算を再実行し、正規台帳の変更0・dirty 0を確認。
- 再計算値: GPU累計 **14.19 CU** / 残り **65.81 CU** / 残高 **256.88 CU**、stage_a4合計 **2.09 CU**（pre-E1 0.80 = 258.97→258.17、明示0.36は258.97→258.61、0.44は258.61 vs 258.17 の記録差、E1 1.29）。Tokens累計 **4,099,547** / 残り **995,900,453**、A4-E1分 **124,398**（teacher 99,483 + judge 24,915）。
- 正規台帳への反映は workflow が行う。本ブランチからは編集していない。stale rollup 6件を `results/g1_ledger_reconciliation.json` に記録。

### G1-PROTOCOL-FIX-001（CPUのみ）
- `results/g1_preregistration.json` に `protocol_reconciliation` を追加:
  - **G1-A4-E1** は `events_per_call=1`、`no_multi_event_oneshot=true`、`no_schema_fsm=true`、`max_new_tokens<=160`、float16固定の通常単一発話サンプリング経路を維持。
  - 4-event reply-first JSON objective (`C_normal_reply_first_json_events_v1`) は **G1-RERANK-ALT-001** として別ファイルに事前登録し、G1-A4-E1 から切り離した。
- 専用ランナー `scripts/g1_run_single_event.py` を新規作成:
  - `g1_authored_contexts.make_g1_contexts()`（`g1_c001`–`g1_c016`）を使用し、legacy `make_contexts` を import しない。
  - float16 computeのみ許可（非float16要求は拒否、T4/L4で低精度bfloat16経路なし）。
  - 実行前に事前登録をSHA-256ハッシュし、`--expected-prereg-sha256` 不一致で停止。
  - 1呼び出し1発話、JSON events wrapperなし、schema/FSM拘束デコードなし、G10 couplingなし。
  - ブラインド描画（手法名・parse metadata非表示）を保持。
- 回帰テスト: protocol fields、context IDs、dtype選択、legacy make_contexts不使用、SchemaFsm/G10非結合、prereg hash、単一発話promptを検証。

### G1-DATA-002（CPU改訂・独立人レビュー待ちでSFT park）
- `data/g1_alignment_seed_source.json` を改訂:
  - `g1d_ctx01`: 抹茶プリン「一本」→「一個」、user発言「それ、もう食べたことある？」整合化、エコバッグ/リュック矛盾解消、`created_jst` を `2026-12-22T13:00:00+09:00` に修正。
  - 初発話話者バイアス解消: **A-first 16 / B-first 16**（ctx05–08でpersonaと話者ラベルを整合的に入替）。
  - イベント数分布: **2発言 8 / 3発言 8 / 4発言 16**（固定4を解消）。
  - `kind` 5種、`timing_ms` 240–1410（33種）、`memory_ids` 付与35発話、`validity_condition` 4種（always/screen_event_visible/memory_available/user_present）に多様化。
  - 採用32件（104発話、平均27.9字、18–37字、全発話ユニーク）、却下hard negative 10件、全5カテゴリ検出。保持文脈・既存出力との完全一致0・8-gram共有0、最大bigram Jaccard 0.2381。
- Builder hygiene:
  - `displayed_this_turn` の二重計上を削除し、existing output文字列を **1,491**（e1_teacher分は **413**、旧502ではない）として報告。
  - リーク検査の完全一致比較で話者プレフィックスを除去。
  - provenanceパスをPOSIX相対パスに統一（Windows `\` 排除）。
  - `g10_contexts.py` の `exec()` をAST literal parsing (`parse_g10_contexts_source`) に置換（`g1_build_dataset.py`, `g1_failure_audit.py`）。
- 独立人間レビューは本次ターンでは入手不能なため、データセットを **`PARKED_FOR_SFT_PENDING_INDEPENDENT_HUMAN_REVIEW` / `sft_blocked=true`** に明示し、GPU SFT/DPOを禁止。

### G1-RERANK-ALT-001（CPU実装・テストのみ、未実行）
- `results/g1_rerank_alt_preregistration.json` を新規事前登録: 16文脈 `g1_c001`–`g1_c016`、C_normal/D_A3/D_A4/D_RERANK_ALT、K=4、temperature 0.85、top_p 0.95、max_new_tokens 160、seeds 20261222–20261225、near-duplicate guard 0.80、user-present時のhard reply-first postcondition、no JSON events wrapper、no SchemaFsm、GPU CU cap 5.0、pilot 1–2 context。
- `scripts/g1_rerank_policy.py` を新規作成: 簡潔C_normal型single-utterance prompt、候補スクリーニング（near-duplicate 0.80、example mimicry、meta leakage、user echo、fragmented ending、explicit reply signal欠如）、決定論的rerank。
- **モデル呼び出し・GPU実行は0**。ユニットテストのみ実施。

### G1-EVAL-INDEP-003（CPU契約検証、独立評価は未実施）
- `scripts/g1_eval_indep.py` と `results/g1_eval_indep_status.json` を新規作成。
- F4 nullバグ修正: user-present項目で `user_reply_quality` が null の場合 `USER_REPLY_NULL_ON_USER_PRESENT` でhard fail。異系統judgeとして非Qwen（`qwen` を含むmodel idを拒否）を強制。
- 48項目（16文脈×3条件）、`g1_judge_rubric.json` v1.0.0、temperature 0想定、primary endpoint `naturalness_jp`、paired bootstrap B=10000 seed 20261222、J1–J5 / H1–H3ゲート、盲検人評価>=2名・coverage>=90%・unblind前freezeを実装。
- 現状は `BLOCKED_NO_INDEPENDENT_JUDGE_OR_HUMAN_RATINGS`、judge 0件・human 0件、passed/achieved=false。

### G1-HYGIENE-TEST-001（CPUのみ）
- `g1_reconcile_ledgers.py` と `G1_EVAL_FIX_002_REPORT.md` の 258.97→258.61 を0.80とする誤記を修正（正: 258.97→258.17=0.80、258.97→258.61=0.36、差0.44は258.61 vs 258.17）。
- `g1_diagnose_e1.py` F1のプロンプト長比を **3.26x** に修正（6x表記を撤去）。F6を **24/24** fence-stripped raw-complete と **1/24** no-fence-strip flag（D_A4、旧1/72表記）に修正し、`raw_complete_no_fence_strip_records` を追加。
- `g1_diag_e1.json` の `alternative_fix_contract` に `protocol_routing` を追加。
- テスト: **63/63 tests OK**（CPU、`PYTHONDONTWRITEBYTECODE=1`、新規15テスト含む）。自己監査 `g1_self_audit.json`: **40/40 checks passed**、failed_checks=[]。正規台帳 dirty 0。

## 2. 主要SHA-256

| artifact | sha256 |
|---|---|
| `results/g1_preregistration.json` | `c013dd23250f1157111fdc67ec66eb2fe82ee9b11be75da30b5eac58c172752b` |
| `results/g1_rerank_alt_preregistration.json` | `bf688af602ffcd6b380a45f2a0173469141379087ef337ea8720f3c2c11203c1` |
| `results/g1_eval_indep_status.json` | `c1abdcf5f01197407d7dbc518c53aeb4c711a0063b7e2353ee2a770eaef59ddf` |
| `results/g1_self_audit.json` | `6b982002a675cc0138451d53bde444307ec52d5e85f72e39fa51b79fcab73b31` |
| `results/g1_dataset_provenance.json` | `aecd1b5b097fa1f37f39849a13c46afdf871771e955ac9aec46cbc623929e80b` |
| `data/g1_alignment_seed_source.json` | `573eacb3291a1b9ed33056079e5cb1fd4d8ab97ba53b70396a9c0148ab8e6ae9` |
| `data/g1_alignment_seeds.jsonl` | `74ffaef9a338dd6c5bc5f6cec9eccfbeec6361468a75143c29f869da72341b93` |
| `human_eval/g1_human_rating_sheet.csv` | `fd4755400d753aa12b54c833de4d3426496eef1f06de2b0cc2a87be6f4b601c2` |
| `scripts/g1_run_single_event.py` | `78e92ab2e3d9b38ba94ca15a110fc5352bf52ff8a31123700572ba6fa5ff348a` |
| `scripts/g1_rerank_policy.py` | `4c7ae7226c9736803d0cd56a72ce38d4373c5b3970c61c05383c2a3a39496d81` |
| `scripts/g1_eval_indep.py` | `6061ad7ccd37892ddd2f21d3446e70bdb40dbf87444073741b508c9a4404b21c` |

## 3. 未解決・次アクション
- **独立人間レビュー/edit**（G1-DATA-002）: 未完了。データセットはSFT用にpark中。SFT/LoRAは禁止継続。
- **独立G1-AUDIT-002**: 未完了。GPU実行は引き続き未認可。
- **G1-A4-E1 再実行**: 専用単一発話ランナーで16新文脈×3条件×3ターン=144呼び出しを、認可済みfloat16 GPU・pilot batch1–2で実施する必要。
- **G1-RERANK-ALT-001**: 実装・事前登録のみ。実行には認可GPUと独立監査が必要。
- **G1-EVAL-INDEP-003**: 別系統非Qwen judge 48件と盲検人評価>=2名の収集が必要。現状0件。
- G1は **RESEARCHING / passed=false / achieved=false** を維持する。
