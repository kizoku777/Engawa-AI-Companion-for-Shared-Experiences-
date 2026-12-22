> **SUPERSEDED / HISTORICAL SNAPSHOT (2026-12-22, G1-EVAL-FIX-002):** 本レポートは旧 `offset=400` 循環文脈・旧監査・旧シート時点の記録です。現在の評価基盤は `G1_EVAL_FIX_002_REPORT.md`、明示16文脈 `g1_c001`–`g1_c016`、再生成シート `fd475540...`、修正済み `g1_failure_audit.json` を参照してください。以下の旧offset=400・旧ハッシュ・旧テスト数は現行値ではありません。

# G1-EVAL-PREP / G1-FAILURE-AUDIT Report (自然な日本語会話)

- 日付: 2026-12-22 JST
- Goal: **G1 自然な日本語会話**
- 状態: **RESEARCHING / passed=false / achieved=false** (`achievedClaim=false`)
- ブランチ: `t3/g1-natural-japanese-eval-prep`
- リソース: GPU 0 CU・GPU使用なし、有料API 0回/$0、モデル呼び出し0回、ネットワークなし。既存の正規台帳 (`GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`, `RESEARCH_STATE.json`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`) と `stage_a3/` は未変更。成果物は `stage_a4/` の新規ファイルのみ。
- 重要な除外: **G10 の SchemaFsm / 制約付きデコード / 一回複数発言 (one-shot multi-event) 出力・strict_schema・natural_completion は G1 の証拠として一切使用しない。**

## 1. 今回の結論

1. **G1-A4-E1 は BLOCKED_GPU**: 認可済み L4/T4 float16 GPU 実行環境と人的評価者が現在利用できないため、品質比較は未実行。代替として 0.5B CPU のプロンプト/予算スイープを **行わない**（事前登録の停止規則に従う）。
2. **G1-EVAL-PREP 完了**:
   - 固定の独立評価者用ルビリック (`results/g1_judge_rubric.json`) を確定: `naturalness_jp`, `coherence`, `repetition`, `example_mimicry`, `user_reply_quality` 他、二値フラグ、プレースホルダ理由禁止、独立モデル必須、条件ブラインド。
   - 事前登録 (`results/g1_preregistration.json`) を確定: 新規保持文脈 **offset=400 (`a3_c00400`–`a3_c00415`, 16文脈 × 3条件 = 48対話)**。A3 の使用済み offset (0/40/80/100/300)・失敗した A4-E1 試行の offset=200・G10 文脈 (`g10_h*`) のいずれとも重複しない。標準単一発言生成 (`events_per_call=1`, `no_schema_fsm=true`, `no_multi_event_oneshot=true`) で C_normal / D_A3 / D_A4 を比較する。
   - ブラインド人評価シート (`human_eval/g1_human_rating_sheet.csv`, 48行) と隠蔽キー (`human_eval/g1_human_scoring_key.json`) を確定。シード `20261222` で Fisher–Yates シャッフル、手法名・条件ID・文脈IDはシートに非表示、**評価欄はすべて空欄**、対話文も G1-A4-E1 未実行のため空欄（`BLOCKED_GPU_NO_G1_SINGLE_EVENT_OUTPUTS`）。G1-A4-E1 の単一発言出力が得られたら `g1_eval_prep.py --teacher <jsonl>` で同一スロット順のまま対話文のみを決定論的に充填できる（テストで検証済み）。
3. **G1-FAILURE-AUDIT 完了** (診断・スクリーニング専用、達成主張不可):
   - 監査前に固定した拒否分類 (`results/g1_rejection_taxonomy.json`): `example_mimicry`, `semantic_repetition`, `user_echo`, `mid_utterance_truncation`, `prompt_meta_leakage`。いずれも決定論的ヒューリスティックで、独立評価者・人評価の代替ではない。
   - 既存 A3 baseline/候補出力、A2 旧baseline、A4 の部分出力、および完了済み A4-G10-REPAIR-001 出力（git commit `d8390a2` から読み取り専用）を監査。 **全コーパスで `g1_evidence=false`**。

4. **G1-DECISION-GATE**: 独立評価者ゲート・ブラインド人評価ゲートとも未通過 (`judge_gate_passed=false`, `human_gate_passed=false`)。G1 は **RESEARCHING のまま**、`passed=false`, `achieved=false` を維持する。G10 の構造化結果は G1 に算入しない。

## 2. G1-FAILURE-AUDIT 実測値（全件 `achieved_claim=false` / スクリーニングのみ）

| コーパス | 役割 | 発話数 | 意味的反復 event率 | 隣接高重複pair率 | user_echo率 (分母) | 記録truncation率 | 発話tail truncation率 | prompt-meta漏洩率 | example mimicry率 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A3 continuous (`a3_continuous`) | 履歴baseline+候補 | 259 | 0.00% | 0.00% | 0.00% (66) | 77.08% (74/96) | 1.93% | 0.00% | 0.00% |
| A3 realtime (`a3_realtime`) | 履歴候補 | 81 | 9.88% | 5.00% | 0.00% (47) | 44.19% (19/43 calls) | 0.00% | 0.00% | 0.00% |
| A2 realtime (`a2_realtime_baseline`) | 旧baseline参照 | 642 | 0.00% | 0.00% | n/a (0) | n/a | 0.00% | 0.00% | **32.09%** (206/642) |
| A4-E1 partial (`a4_e1_partial`) | 中断GPU試行の部分出力 | 32 | 0.00% | 0.00% | n/a (0) | 0.00% (0/8) | 0.00% | 0.00% | 0.00% |
| A4-G10-REPAIR-001 全体 (`a4_g10_repair_001`) | **G1除外の診断のみ** | 40 | 45.00% | 25.00% | 9.52% (21) | 62.50% (30/48) | 45.00% | 15.00% | 0.00% |
| └ constrained SchemaFsm (24 calls) | **G1除外の診断のみ** | 40 | 45.00% | 25.00% | 9.52% (21) | 70.83% (17/24) | 45.00% | 15.00% | 0.00% |
| └ compact-schema baseline (24 calls) | **G1除外の診断のみ** | 0 | n/a | n/a | n/a | 54.17% (13/24) | n/a | n/a | n/a |

補足:
- A3 continuous の `record_truncation` は raw JSON が閉じていない記録の割合 (74/96)。うち最後の文字列内部で切れている疑いのある末尾発話が 5/259 (1.93%)。この指標は「最後の発話が文末で切れた」ことの証明ではなくスクリーニング。
- A3 continuous の条件別: `C_normal` (165発話) は反復0%、`D_continuous` (94発話) は反復2.13%（隣接高重複1ペア/78: 「ああ、あのときはレーザーが爆発してたから、今回は反射でよかったな。」→「あのときは爆発してたから、今回は反射でよかったな。」Jaccard 0.697）、記録truncation 97.92%（raw JSON 不完全）。
- A3 realtime の反復例は「靴下の中に鍵が隠されてるって、それって誰が履くの？」→「鍵が靴下の中に隠されてるって、それって誰が履くの？」(Jaccard 0.84) など、既報の言い換え反復・話題ループと整合。ゲーム実況42発話でも反復スクリーニング9.52%。`user_echo` 0/47。断片復旧 (`fragment_objects`/`ndjson`) を truncation スクリーニングとして 19/43 calls (44.19%)。
- A2 baseline の example mimicry 32.09% は既知例文12件全体に対する一致率。従来の `A3_BASELINE_FAILURES.json` の 23.99% は上位2例文（「え、今の見た？」「見た見た、すごいな。」）のみの割合であり、定義母集団の違いによる。
- A4-G10-REPAIR-001 は G1 証拠から除外するが、診断としては constrained 出力に**意味的反復 45.0%**（同一内容の連鎖含む）、**user_echo 9.52%**、**記録truncation 70.83%**、**発話tail truncation 45.0%**、**prompt-meta漏洩 15.0%**（例: `（Aが100秒後にBが120秒後に話しています）`, `(A)の時刻`, `B: 「…」`, `A: ...`）が観測され、厳密スキーマ遵守が自然会話を意味しないことを裏付けた。**これは診断であり G1 の品質結果ではない。**
- A4-E1 partial は T4 試行で残った `C_normal` turn 0 の8行（32発話）のみ。完了実験ではなく G1 証拠ではない。

## 3. G1 判定ゲート（事前登録）

- **Judge gate**: 独立評価者（生成器と別モデル系統、temperature=0、条件ブラインド、全48件採点）で D_A4 の `naturalness_jp` と `overall_g1` が C_normal に対して非劣性（平均 >= C_normal かつ paired bootstrap 95% CI 下限 >= -0.25）、example mimicry <= 2%、incoherence/meta/repetition/truncation/user_echo の各スクリーニング率が閾値内かつ C_normal より悪化しないこと。
- **Human gate**: 条件ブラインドの評価者 >=2名、カバレッジ >=90%、全48件の `naturalness_jp`, `coherence`, `repetition`, `example_mimicry`, `user_reply_quality`, `overall_g1` を収集。D_A4 の人評価 naturalness が C_normal に非劣性、majority rejection が10%以下、欠損・プレースホルダなし。
- **現状**: 両ゲート未達（GPU未実行・人評価者不在）。G1 は RESEARCHING、`passed=false`, `achieved=false`。G10 の strict_schema/natural_completion 等は算入しない。

## 4. 次アクション（GPU/評価者解放後）

1. 認可済み **L4 または T4 float16**（bfloat16 禁止、pilot batch 1–2、max_new_tokens から調整）で G1-A4-E1 を実行: offset=400, 16文脈 × 3ターン × 3条件 = 144単一発言生成。GPU が利用不可なら再び `BLOCKED_GPU` を記録し、0.5B CPU 代替は行わない。
2. `python stage_a4/scripts/g1_eval_prep.py --teacher <G1-A4-E1 teacher jsonl>` で同じ48スロットのままブラインド人評価シートに対話文を充填。
3. 独立評価者（別モデル系統）で `g1_judge_rubric.json` を実行し、paired bootstrap CI を算出。人評価者はキー非開示で採点し、採点凍結後にキーを開いて集計。
4. 両ゲート通過時のみ G1 の達成を検討する。

## 5. 成果物と検証

- 新規ファイル:
  - `stage_a4/scripts/g1_eval_prep.py`
  - `stage_a4/scripts/g1_failure_audit.py`
  - `stage_a4/scripts/test_g1_eval_prep.py`
  - `stage_a4/results/g1_preregistration.json`
  - `stage_a4/results/g1_judge_rubric.json`
  - `stage_a4/results/g1_rejection_taxonomy.json`
  - `stage_a4/results/g1_failure_audit.json`
  - `stage_a4/human_eval/g1_human_rating_sheet.csv`
  - `stage_a4/human_eval/g1_human_scoring_key.json`
  - `stage_a4/G1_EVAL_PREP_REPORT.md`
- 検証: `python stage_a4/scripts/test_g1_eval_prep.py` → **7/7 tests OK**（事前登録/ルビリック/分類の契約、シート48行・手法名/文脈ID非漏洩・全評価欄空欄・シード再現、offset=400 の既存データ非重複、将来の対話充填の決定論性、分類器の検出/非誤検出、監査出力の再計算一致）。
- 主要ハッシュ:
  - `g1_preregistration.json`: `da4ef814e4756857ba97de64d94c8f87d55cc1a797d3a94dcf7e8044e9b0f6e6`
  - `g1_judge_rubric.json`: `bf9ef2262b83b9f2168e654caa053d0d228462ad0cfd37f325e74c6ec4ebfb92`
  - `g1_rejection_taxonomy.json`: `9e5d78c7bcb61093db75b48a97208682731da91f6c0f6b81ad1d15eb30c11b3c`
  - `g1_human_rating_sheet.csv`: `180a831a1c5412e49b9f80e1ecf025706eaf774552b5ec719b173d0dae086e8b`
  - `g1_failure_audit.json`: 再実行のたびに `generated_jst` のみ更新、数値・ソースハッシュ・分類ハッシュは再現一致をテストで確認。

## 6. 限界

- 今回の数値はすべて既存ログに対する CPU 決定論的スクリーニングであり、独立LLM評価者や人間評価者による品質評価ではない。
- 人評価シートは **BLOCKED_GPU のため対話文が空欄** の事前登録スロットである。G1-A4-E1 実行後にのみ採点可能となる。
- 分類器閾値（bigram Jaccard 等）は日本語自然会話向けの保守的ヒューリスティックであり、短い相づちや意図的な繰り返しを過大/過小評価しうる。達成主張には使用しない。
- GPU 使用なし・有料APIなし・モデル呼び出しなし。
