# G1-DIAG-002 Report — A4-E1 pilot における D_A4 後退の診断

- 日付: 2026-12-22 JST
- 対象: 既存 `stage_a4/data/e1_teacher.jsonl`（72行: 8文脈×3手法×3ターン）と `e1_judge.jsonl`（24対話）
- 実行: **CPUのみ・GPU 0 CU・モデル呼び出し0・有料API 0**。成果物: `stage_a4/results/g1_diag_e1.json`（`G1-DIAG-002`）
- 状態: 診断のみ。**`g1_evidence=false`, `achieved_claim=false`, G1 は RESEARCHING**。

## 1. 実測値（raw JSONL から再計算）

| 手法 | strict JSON | raw complete | fragment/ndjson | visible発言 | user明示reply (`reply_to=user`) | Judge overall | Judge user_reply null（user発言あり3件中） | mean input tokens/turn |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C_normal | 24/24 (100%) | 24/24 | 0 | 96 (4.00/turn) | 3/6 = 0.50 | **3.50** | 2/3 | 410.0 |
| D_A3 | 7/24 (29.2%) | 9/24 | 15 | 43 (1.79/turn) | 3/6 = 0.50 | 3.25 | 1/3 | 1425.5 (3.48×) |
| D_A4 | 18/24 (75.0%) | 24/24 | 5 | 46 (1.92/turn) | **1/6 = 0.167** | 3.25 | 2/3 | 1336.1 (3.26×) |

- D_A4 の strict JSON 失敗6件: `fragment_objects` 4（complete raw のまま複数/不規則ルート）、`ndjson/code fence` 1、parse不能1。**raw は24/24閉じており max_new_tokens による途中切断ではない**。
- D_A3 は raw incomplete 15/24 で、長大プロンプト+460トークン予算と8B 4bitのformat追従が相互作用。
- 反復・例文模倣・prompt-meta漏洩・user echo は全手法の visible 発言で **0**（保存すべき良好シグナル）。文末句読点ヒューリスティックは C 5/96、D_A3 2/43、D_A4 12/46 を拾うが、いずれも「……だよ」「……じゃん」等の口語終止で途中切断ではない。
- D_A4 は可視発言が C_normal の約半分（46 vs 96）、平均19.74字（C 22.85字）で、文脈具体性・話題継続の評価材料が減っている。

## 2. 失敗の分類（prompt-schema / model-capability / judging-artifact）

| ID | 事象 | 主分類 | 副分類 | 根拠 |
|---|---|---|---|---|
| F1 | D_A4 user明示reply 1/6 (0.167) vs C/D_A3 3/6 | **prompt_schema** | model_capability | D_A4は `reply_to="user"` 必須指示を長大プロンプト内に埋め、具体例では `"reply_to":null` を示す。5/6のuserターンで明示replyなし・質問にも未回答、唯一の明示replyも「ユーザーは…」と第三者言及。D_A3は同じstate engineで3/6。 |
| F2 | D_A4 strict JSON 18/24、fragment回収5件 | **prompt_schema** | model_capability | D_A4は D_A3より短縮し 18/24 に改善したが、依然 C_normal の3.26倍入力トークン。schema例が `...` プレースホルダ+null例。raw complete 24/24で、失敗は形式逸脱（fragment/ndjson/fence/不整合）。D_A3は15/24 raw incomplete。 |
| F3 | Judge overall D_A4 3.25 vs C 3.50（−0.25） | **judging_artifact** | prompt_schema | n=8、win/loss/tie=1/3/4、paired bootstrap 95% CI **[-0.75, +0.25]** で0を含む。judgeは Qwen2.5-14B-Instruct で teacher Qwen3-8B と**同じQwen系（別系統でない）**、human評価0。一方 `context_specific` は −0.625（CI [-1.25, -0.125]）で、D_A4の短文化・2発言ターンによる実質的低下。 |
| F4 | Judge `user_reply` が user発言あり9件中5件で null | **judging_artifact** | — | rubricは「user発言があれば必ず数値」だが judge が null を返し、手法別の有効 n は C=1, D_A3=2, D_A4=1。D_A4の user_reply 平均3.0は n=1で判定不能。 |
| F5 | D_A4 の発言数半減（46 vs 96）・平均19.74字 | **prompt_schema** | model_capability | 「1発言20〜45字」「最大4発言」+多数の簡潔化/反復禁止指示により1.92発言/turnに縮小。judgeのcontext_specific/topic_continuity低下に寄与。 |
| F6 | 反復・例文模倣・メタ漏洩・echo 0 | none_observed | — | 良好シグナルとして維持すべき項目。 |

## 3. 事前登録: 代替アプローチが必ず直す要因（`alternative_fix_contract`）

`g1_diag_e1.json` の `alternative_fix_contract` に、GPU実行前に事前登録する修正契約を保存（`status=PREREGISTERED_BEFORE_GPU_ALIGNMENT`, `gpu_used=false`）。

1. **reply-first user応答**: C_normalの非汚染プロンプトを使い、user発言のあるターンは**先頭イベントを `reply_to="user"` かつ内容も直接応答**にする。ゲート: 明示reply率 >= C_normal、judge/human reply品質 >= C_normal。
2. **strict JSON**: 単一の `{"events":[...]}` 完全JSONのみを学習/生成。ゲート: **strict JSON >= 99%**、fragment/ndjson回収なし。
3. **文脈具体性・発話密度**: 2発言への過剰圧縮を避け、3–4発言で画面・記憶・personaに即した内容を維持。ゲート: judge overall >= C_normal + 0.25、paired bootstrap 95% CI が0を除外、context_specific/interaction 非劣性。
4. **judge独立性とuser_reply網羅**: 別モデル系統（Qwen以外）judge、temperature 0、user発言あり項目は `user_reply` 数値必須（nullならformat error）、48/48 parse。
5. **人評価ゲート**: 再生成48項目シートで盲検評価者 >=2名、coverage >=90%、キーは採点凍結後まで非公開。judgeとhumanの両方が通るまでG1はRESEARCHING。
6. **回帰安全**: semantic repetition <2%、meta-leak 0%、example mimicry 0%、user echo低率、途中切断なし。

## 4. 限界と結論

- n=8のpilotで、judgeは同一Qwen系・4bit、human 0。D_A4の総合点劣位は統計的に未確定（judging artifact成分大）だが、**user明示reply低率・strict JSON未達・発話数半減・context_specific低下は prompt-schema 起因として明確**であり、次の学習/rerank設計で修正必須。
- 成果物ハッシュ: `results/g1_diag_e1.json` = `7042444933b541adcba2474357d4a885820025c9d558444f1de95de9bb4cd623`
- テスト: `test_g1_diag_data.py` の diag 4テストを含む stage_a4 全48テストが pass。
- G1は **RESEARCHING / passed=false / achieved=false**。GPU未使用。
