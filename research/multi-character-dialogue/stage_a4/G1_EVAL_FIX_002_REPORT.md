# G1-EVAL-FIX-002 / G1-AUDIT-002 (CPU self-audit prep) Report

- 日付: 2026-12-22 JST
- Goal: **G1 自然な日本語会話**
- 状態: **RESEARCHING / passed=false / achieved=false / achievedClaim=false / g1_evidence=false**
- ブランチ: `t3/g1-eval-fix-002` (`t3/g1-natural-japanese-eval-prep` 起点 + A4-E1完了データ取込み)
- リソース: **GPU 0 CU・GPU使用なし、有料API 0回/$0、モデル呼び出し0回**。正規台帳 (`GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`, `RESEARCH_STATE.json`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `LIVE_STATUS.json`, `GPU_LIVE_STATUS.json`) は**未編集**（ルール通りworkflow所有）。成果物は `stage_a4/` のみ。
- 注意: 本監査は**自己監査 (SELF_AUDIT_NOT_INDEPENDENT)** であり、GPU実行前に必要な独立 `G1-AUDIT-002` の代替ではない。独立監査が通るまで GPU 使用は認可しない。

## 1. 実装した修正（G1-EVAL-FIX-002）

1. **16本の明示的・非循環な保持文脈**
   - 新規 `stage_a4/scripts/g1_authored_contexts.py` に `G1_SCENARIO_TABLE` 16行を明示（`g1_c001`–`g1_c016`）。各行が persona A/B、relationship_stage、relationship_init、scene、共有記憶2件、3画面イベントを個別に持つ。
   - 旧 `make_contexts(offset=400)` の `lcm(6,12,4)=12` による modulo 循環を廃止。`PERSONA_PAIRS` / `SCENES` / `rel_stage` の modulo index は不使用。
   - **16/16 一意**（context_id、scenario、persona pair、world、memory set、scenario fingerprint、rater-visible summary がすべて16種）。
   - legacy `make_contexts` の **offset 0 / 200 / 400** と context_id・persona・world・memory・event description・scenario fingerprint の**重複0**を assert（回帰テストで検証）。
   - `g1_eval_prep.py` は `make_g1_contexts()` を使用し、`--offset` を撤去。

2. **ロック済みブラインド人評価シート/キーの再生成**
   - `stage_a4/human_eval/g1_human_rating_sheet.csv`（48行、`G1H_001`–`G1H_048`、score欄すべて空欄、対話文はGPU未実行のため空欄）
   - `stage_a4/human_eval/g1_human_scoring_key.json`
   - 決定論的 Fisher–Yates（`random.Random(20261222)`、16文脈×3条件=48スロット）。
   - シート内の **手法名リーク0**（`C_normal`, `D_A3`, `D_A4` なし）、**context_idリーク0**（`g1_c001`–`g1_c016` なし）。
   - キーの `fresh_contexts.generator` は `g1_authored_contexts.py:make_g1_contexts`、`pairwise_distinct=true`、`zero_overlap_with_legacy_offsets_0_200_400=true`。
   - キー状態: `BLOCKED_GPU_NO_G1_SINGLE_EVENT_OUTPUTS` / `g1_a4_e1_status=BLOCKED_GPU`（人評価未実施、達成主張なし）。

3. **`g1_eval_prep.py --teacher` の状態修正**
   - `--teacher` 指定時は `g1_a4_e1_status` / `teacher_dialogue_status` に実際の状態（`POPULATED_FROM_G1_SINGLE_EVENT_OUTPUTS` または `INCOMPLETE_TEACHER_OUTPUTS`）を設定。`BLOCKED_GPU` 固定を廃止。
   - 3ターン未満の文脈×手法も incomplete として欠落検出するよう強化。

4. **`g1_failure_audit.py` の a3_continuous キー修正**
   - `conversation_id` を `cid` 単独から **`<method>:<cid>`** に変更。C_normal と D_continuous が隣接ペア反復判定で混ざる問題を解消。
   - 再計算結果:
     - top-level `a3_continuous`: 259発話、隣接ペア 227、高重複 1、反復イベント 2、**0.7722%**（修正前 headline は 0.0% で隠れていた）
     - `D_continuous`: 94発話、隣接ペア 78、高重複 1、反復イベント 2、**2.1277%**（隣接ペア率 1/78 = 1.2821%）
     - `C_normal`: 165発話、隣接ペア 149、高重複 0、反復イベント 0
     - 反復例の `conversation_id` は `D_continuous:a3_c00005`。
   - 取込み済み A4-E1 72行を `a4_e1_teacher` として正しく監査（185 visible発話、record truncation 22.22%、反復/メタ/例文模倣 0）。旧 `a4_e1_partial` の誤ラベルを解消。

5. **meta-leakage regex の修正**
   - `g1_rejection_taxonomy.json` から裸の `"イベント"` を削除。
   - 代わりに prompt/internal/schema 文脈を要求するパターンを追加:
     - `(?:プロンプト|内部|システム|メタ|指示|条件|出力形式|スキーマ)[^。！？!?\\n]{0,12}イベント`
     - `イベント(?:一覧|番号|スキーマ|フィールド|配列|を出力|を生成|のJSON|をJSON)`
     - `(?i)event[_ ]?(?:id|json|list|schema)`
   - 回帰テスト: 「次のイベントが楽しみだね。」「夏のイベントに一緒に行こう。」は非検出、「プロンプトのイベントを確認します。」「イベント一覧を出力します。」「event_jsonを埋めてください。」は検出。

6. **事前登録の更新**
   - `g1_preregistration.json` の fresh contexts を明示16行 generator / `g1_c001`–`g1_c016` / `disjointness_verified=true` に更新。`goal_status=RESEARCHING`、`passed=false`、`achieved=false`、resource gate `BLOCKED_GPU` は維持。

## 2. 台帳ロールアップの再計算（読み取り専用・正規台帳は未編集）

`stage_a4/results/g1_ledger_reconciliation.json` に全ソース値・不一致・workflow向け推奨更新を記録。

- **GPU CU**: A2 start 271.07 → current 256.88 の差 **14.19 CU** が正規 `GPU_RESOURCE_LEDGER.usage.total_used_cu=14.19` と一致。残り **65.81 CU**、残高 **256.88 CU**（予備30以上）。明示内訳 A2 7.89 + A3 4.21 + A4 pre-E1 0.36 + A4-E1 1.29 = **13.75** で、**0.44 CU の差**は pre-E1 の balance 258.97→258.17 = 0.80 に対し明示 0.36（258.97→258.61）と記録されている差（258.61 vs 258.17 の 0.44 が ledger 記録差）。A4合計は balance基準で **2.09 CU**（0.80 + 1.29）。
  - 古い/stale: `RESEARCH_STATE.budget` は total 12.10 / remaining 67.54 / balance 258.97 / stage_a4 0.36（平衡258.61）、`GPU_RESOURCE_LEDGER.stage_a4.outcome` は pre-E1 の `A4-E1_GPU_BLOCKED_NO_RESULT` のまま。
- **Tokens**: JSONL実測 teacher 76,119+23,364=99,483、judge 22,815+2,100=24,915、A4-E1計 **124,398**。累積 **3,414,744 + 560,405 + 124,398 = 4,099,547**、残り **995,900,453 / 1B**。`TOKEN_USAGE_LEDGER.usage.total_measured_tokens=4,099,547` と残りは一致するが、内訳 `usage.stage_a4_measured_tokens=0`、`stage_a4.measured_tokens=0`、note が stale。`RESEARCH_STATE` は 3,975,149 / 996,024,851、`LIVE_STATUS.tokens` も 3,975,149 / 996,024,851 で A4-E1分を未反映。
- 正規台帳のworktree変更は **0**。推奨更新は workflow が適用する（実験ブランチからは編集しない）。

## 3. 検証（CPUのみ）

- `python -B -m unittest discover -s research/multi-character-dialogue/stage_a4/scripts -p "test_*.py"` → **48/48 tests OK**（既存 `test_a4_prefetch` 6、`test_a4_rt` 18、G1 eval prep/audit 10、diag/data 9、reconcile/self-audit 5）。
- 回帰テスト追加:
  - 16/16 unique + 非循環（modulo不使用）
  - legacy offsets 0/200/400 との重複0
  - シート48行・手法名/context_id非漏洩・空欄・seed順序再現・summary16種
  - `--teacher` 完全/不完全で実status設定
  - bare `イベント` 非検出 / prompt文脈検出
  - a3_continuous の method×context キーと 2.13% 再現、監査出力の完全再計算一致
  - diag の bootstrap CI・分類・再計算一致
  - dataset の license/hash/filter/leak/再ビルド一致
  - 台帳再計算・正規台帳未変更
- 自己監査 `stage_a4/results/g1_self_audit.json`: **32/32 checks passed**、failed_checks=[]。ただし `audit_role=SELF_AUDIT_NOT_INDEPENDENT`、`independent_audit_completed=false`、`gpu_spend_authorized=false`。

## 4. 主要ハッシュ（SHA-256）

| artifact | sha256 |
|---|---|
| `results/g1_preregistration.json` | `091e44dd7c4f7bb3ea439830f7ff5750857796a325927f8ea7c417ab0dadc6df` |
| `results/g1_judge_rubric.json` | `bf9ef2262b83b9f2168e654caa053d0d228462ad0cfd37f325e74c6ec4ebfb92` |
| `results/g1_rejection_taxonomy.json` | `ec43509bb3a305159e60a4205f91026be445694f7377470c3a65b03c206bb3cf` |
| `human_eval/g1_human_rating_sheet.csv` | `fd4755400d753aa12b54c833de4d3426496eef1f06de2b0cc2a87be6f4b601c2` |
| `results/g1_failure_audit.json` | `e0b9ca012392bf9ddbbf7747324f4081bde9e064db241735df061bf8e8817e1c` |
| `results/g1_ledger_reconciliation.json` | `cffae33da94d063f91a2adc47f0dc32dddc98399e4b0be9ea7dc361f813cca04` |

## 5. ゲート判定と次アクション

- **Eval substrate (CPU self-audit)**: 16/16 unique、legacy offsets重複0、シート手法/contextリーク0、監査再計算一致、stage_a4テスト48/48 pass。**自己監査は通過**。
- **独立 G1-AUDIT-002**: **未完了**。独立レビュー担当が本ブランチの全ハッシュ・監査・データを再計算するまで GPU 使用不可。
- **Judge gate / Human gate**: 未達（新16文脈の対話出力なし、human ratings 0）。G1 は **RESEARCHING / passed=false / achieved=false** を維持。
- 次: (1) 独立 read-only 監査、(2) 通れば G1-DATA-001 の独立人レビュー完了後に予算内 LoRA SFT pilot または rerank fallback を事前登録ゲートで実施、(3) 必ず別モデル系統 judge + 盲検人評価 >=2名で判定。0.5B CPUプロンプトスイープは禁止継続。
