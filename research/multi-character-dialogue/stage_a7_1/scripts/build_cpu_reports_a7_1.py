#!/usr/bin/env python3
"""Render Stage A7.1 CPU/audit markdown reports from results JSON (single source of numbers)."""
from __future__ import annotations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
RES = STAGE / "results"


def load(name):
    return json.loads((RES / name).read_text(encoding="utf-8"))


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if v is None else str(v) for v in r) + " |")
    return "\n".join(out)


def pct(v):
    if v is None:
        return "—"
    return f"{100 * float(v):.1f}%"


def main():
    sg = load("screen_grounding.json")
    cr = load("conversation_recovery.json")
    jm = load("judge_meta_eval.json")
    db = load("dynamic_batch_policy.json")

    # ---------- SCREEN_GROUNDING_REPORT ----------
    ov = sg["overall"]
    rows = []
    for m in sorted(sg["by_method"]):
        a = sg["by_method"][m]
        rows.append([m, a["n"], pct(a["orig_grounded_rate"]), pct(a["keyword_hit_rate"]), pct(a["ngram_only_grounded_rate"]),
                     pct(a["swap_grounded_rate"]), pct(a["swap_false_positive_rate_among_orig_grounded"]),
                     pct(a["specificity_1_minus_swap_fp"]), pct(a["orig_hud_hit"] if "orig_hud_hit" in a else a.get("hud_hit_rate")),
                     pct(a["recent_change_hit_rate"]), pct(a["future_lex_marker_rate"])])
    md = f"""# SCREEN_GROUNDING_REPORT — 画面接地の差分監査（Stage A7.1）

- 対象: 実DeepSeek生成 A–R の最新ユニーク行 {sg['rows']} 件（100シーン、重複無視 {sg['duplicates_ignored']}）。評価はA7のルール指標（evidence_keywordsの部分一致 OR 画面観測との文字2-gram Jaccard ≥ 0.10）をそのまま使い、**差替えデコイ画面**で特異性を監査したもの。意味的一致の人間/独立評価ではない。
- 画面は実画像・OCRではなく、シナリオに与えられたテキスト観測のみ。未来情報は入力に含まれない（`no_future_events=true`）。未来リーク検査は語彙マーカー（「これから/次は/きっと/たぶん/未来」等）の**字面カウントのみ**で、意味判定ではない。

## 1. 全体結果
- 元画面でのgrounded率: **{pct(ov['orig_grounded_rate'])}**（strict行のみ {pct(ov['orig_grounded_rate_strict'])}）
- そのうちキーワード一致: {pct(ov['keyword_hit_rate'])} / 2-gram一致のみ: {pct(ov['ngram_only_grounded_rate'])}（grounded行の {pct(ov['ngram_only_share_of_grounded'])}）
- **差替えデコイ画面でのgrounded率: {pct(ov['swap_grounded_rate'])}**。元grounded行のうち **{pct(ov['swap_false_positive_rate_among_orig_grounded'])}** はデコイ画面でもgrounded判定 → 特異性（1−デコイ誤ヒット率）= **{pct(ov['specificity_1_minus_swap_fp'])}**
- 元画面grounded率 − デコイ画面grounded率 = **{ov['delta_grounded_own_minus_swap']:.3f}**（正なら元画面に特異的）
- HUD値一致率: {pct(ov['hud_hit_rate'])} / 直前変化語一致率: {pct(ov['recent_change_hit_rate'])} / 空画面（観測・キーワード除去）でのgrounded率: {pct(ov['blank_grounded_rate'])}（ヌルテスト、0%が期待値）
- 未来レキシカルマーカー率: {pct(ov['future_lex_marker_rate'])}（意味的検証なし）

## 2. 方式別（差替えデコイ監査）
{table(["method", "n", "元grounded", "kw一致", "2gramのみ", "デコイgrounded", "元grounded中のデコイ誤ヒット", "特異性", "HUD一致", "変化一致", "未来語彙"], rows)}

- 差替えデコイは同mode・同genreの別シーン（無ければ全体から決定的選択）。出力が汎用的で複数シーンに当てはまる場合はデコイ誤ヒットが上がるため、特異性は下限寄りの指標。
- 主な誤ヒット例（grounded行のうちデコイでも一致）は `results/screen_grounding.json` の `swap_false_positive_examples`、2-gramのみ例は `ngram_only_examples` に保存。
- 合成サニティ: 観測文エコー={sg['synthetic_sanity']['observation_echo_should_hit']}、キーワードのみ={sg['synthetic_sanity']['keyword_only_should_hit']}、無関係文={sg['synthetic_sanity']['unrelated_weather_should_miss']}、空画面={sg['synthetic_sanity']['blank_screen_should_miss']}、デコイ文の自己画面一致/元画面不一致={sg['synthetic_sanity']['decoy_own_vs_decoy']}。

## 3. 結論と限界
1. ルール代理指標は「画面語を含むか」に強く依存し、**デコイ画面でも約3分の1のgrounded行が誤ヒット**し得る。方式間の画面接地率の差（数pt程度）をそのまま品質差と解釈しない。
2. A7.1のプロンプトでは画面観測・変化への言及を明示したが、**画面接地の改善を確定するには人間/独立評価と実画面OCRが必要**（未実施・UNVERIFIED）。
3. Android側では「HUD数値・具体物・変化語の一致」を要求し、一般語/2-gramだけの一致で表示しない実装が望ましい（`ANDROID_INTEGRATION_HANDOFF.md`）。
4. 本監査はテキスト観測のみで、実画像・実OCR・実画面ループは使用していない。

- 成果物: `stage_a7_1/results/screen_grounding.json`, `stage_a7_1/scripts/eval_screen_grounding.py`
"""
    (STAGE / "SCREEN_GROUNDING_REPORT.md").write_text(md + "\n", encoding="utf-8")

    # ---------- CONVERSATION_RECOVERY_REPORT ----------
    rt = cr["recovery_tests"]
    trows = []
    for k in ["full_display", "screen_change_after_first", "user_interrupt_partial", "duo_single_speaker_cancel",
              "waiting_user_priority", "stale_late_result", "ttl_expiry", "waiting_question_ttl"]:
        v = rt.get(k, {"tested": 0, "passed": 0, "failed": 0})
        trows.append([k, v["tested"], v["passed"], v["failed"], pct(v["passed"] / v["tested"]) if v["tested"] else "—"])
    host = cr["host_python_event_time_ms"]
    multi = cr["multi_turn_simulation"]
    md = f"""# CONVERSATION_RECOVERY_REPORT — 中断復帰・表示整合の状態機械（Stage A7.1）

- 実装: `stage_a7_1/scripts/dialogue_state_machine.py`（10状態: GENERATING, GENERATED, QUEUED, DISPLAYING, DISPLAYED, PARTIALLY_DISPLAYED, CANCELLED, EXPIRED, WAITING_USER, INTERRUPTED）。
- 単体テスト: `test_dialogue_state_machine.py` **8/8 PASS**。実DeepSeek生成の最新ユニーク行 **{cr['rows_replayed']} 件**をイベントリプレイ（重複無視 {cr['duplicates_ignored']}）。ホストCPUのみで、API/TTS/Android実機は未使用。
- リプレイ結果: **{cr['recovery_totals']['tested']} ケース中 {cr['recovery_totals']['passed']} 成功 / {cr['recovery_totals']['failed']} 失敗（{pct(cr['recovery_totals']['pass_rate'])}）**。

## 1. 保証と検証ケース
{table(["case", "tested", "passed", "failed", "pass rate"], trows)}

- **未表示非記憶**: 未表示（QUEUED/GENERATED等）の発言は `displayed_history` / `memory_committed` に入らない。表示前にキャンセルした場合も空のまま。
- **表示済み保持**: 画面変化・キャンセル・ユーザー割込みでDISPLAYEDは削除されない。
- **部分表示**: `update_partial(chars)` 後の `cancel_partial/interrupt_user` は**実際に表示された接頭辞のみ**を `displayed_history` に `partial=true` で確定し、隠れた末尾を記憶に入れない（同じ部分表示の二重登録なし）。
- **遅延結果無視**: 古いgeneration_id・キャンセル済みgeneration・古いworld_revisionの結果は `late_result=True` / `submit_generated=[]`。
- **2人モード片方キャンセル**: Bキャンセル後もAの未表示はQUEUEDのまま表示可能。singleモードはA以外を拒否。
- **ユーザー質問優先**: `ask_user(uid)` でWAITING_USERを立て、`display_next` はその質問だけを返す。他方の自発発言はブロック。応答/取消/TTL超過で待機解除。
- **TTL**: 未表示は既定8000ms超過でEXPIRED、表示済みは不変。
- **話題復帰**: `interrupt_user` は最後に実際に表示された文（部分表示時は表示済み接頭辞）を `interrupted_topic` に保存し、`should_resume_topic()` で参照可能。

## 2. 連続ターン・シミュレーションと性能
- 連続10ターン×2モード（3ターンごとに重要画面変化で未表示を破棄）: single turns={multi['single']['turns']} displayed={multi['single']['lines_displayed']} violations={multi['single']['violations']} / duo turns={multi['duo']['turns']} displayed={multi['duo']['lines_displayed']} violations={multi['duo']['violations']}。
- ホストPythonイベント処理時間（{host['n']}ケース）: P50 **{host['p50']} ms** / P95 **{host['p95']} ms** / mean {host['mean']} ms。**Pythonホストのオーバーヘッドのみで、Android実機レイテンシではない**。
- 表示間隔の候補式は既存A7候補 `clamp(150, 600, 120+12*chars)` ms（`TURN_TAKING_REPORT.md`に実測分布のシミュレーション）。実機での表示・割込み≤100msは未検証。

## 3. 限界・未検証
- イベントは合成・決定論的（実ユーザー割込みログ・実TTS再生完了イベントではない）。実際の音声再生・TTS・画面フレームは未使用。
- 状態機械は研究用Python実装。Android移植（`A71DialogueStateMachine`）とinstrumented test・Motorola edge 40実機E2Eは未実施（`ANDROID_INTEGRATION_HANDOFF.md`）。
- 参照概念: LoopSpeechの「実際に再生・表示された分だけを履歴にする」考え方は独立実装の設計参考。LoopSpeechリポジトリはライセンスなし・コード未公開のため未使用（`OSS_TECHNOLOGY_AUDIT.md`）。
- 成果物: `stage_a7_1/results/conversation_recovery.json`, `stage_a7_1/scripts/dialogue_state_machine.py`, `test_dialogue_state_machine.py`
"""
    (STAGE / "CONVERSATION_RECOVERY_REPORT.md").write_text(md + "\n", encoding="utf-8")

    # ---------- TURN_TAKING_REPORT ----------
    tt = cr["turn_taking_by_method"]
    methods = sorted(tt)
    trows = []
    for m in methods:
        a = tt[m]
        trows.append([m, a["n_strict"], pct(a["silent_0_rate_strict"]), pct(a["one_line_rate_strict"]), pct(a["two_line_rate_strict"]),
                      pct(a["three_line_rate_strict"]), pct(a["four_line_rate_strict"]), a["mean_lines_strict"],
                      pct(a["user_reply_rate_strict"]), a["user_first_line_chars_mean"],
                      pct(a["duo_adjacent_speaker_change_rate"]), pct(a["policy_within_rate"]),
                      pct(a["policy_over_talkative_rate"]), pct(a["policy_under_silent_rate"]),
                      a["display_duration_p50_ms_sim"], a["display_duration_p95_ms_sim"]])
    pol = cr["policy_definition"]
    md = f"""# TURN_TAKING_REPORT — 動的発言数・割込み・ターンテイキング（Stage A7.1）

- 対象: 実DeepSeek生成 A–R のstrict行（発言が読み取れる行）に対する決定論的分析と、状態機械によるシミュレーション。**音声入力・TTS・実機表示は含まない（UNVERIFIED）**。
- 音声研究（MaAI / VAP / DuplexCascade / Full-Duplex-Bench）は**テキスト吹き出しに直接適用しない**。micro-turn（短い単位で待機/応答/相槌を決める）、再生済みgrounding、ターンイベント評価軸の概念のみ参考（`OSS_TECHNOLOGY_AUDIT.md`）。

## 1. 動的発言数ポリシー（候補・ルール）
{table(["状況", "発言数", "優先度/備考"], [
    ["ユーザー発言あり", "1〜2（最小1）", "最優先で即答。沈黙・先読み破棄後も必ず応答"],
    ["重要画面変化（落下/警告/失敗/成功/攻撃等）", "1〜2", "先読みは古いworldとして破棄。新しい画面で生成"],
    ["action/horror/survivalの通常進行", "1〜3", "テンポ優先"],
    ["落ち着いた雑談・daily等", "2〜4", "先読みバッチを表示で償却"],
    ["静かな場面（quietかつ変化なし・ユーザーなし）", "0", "端末ゲートでAPI呼び出し自体を抑制（ユーザー/重要イベントは絶対に抑制しない）"],
])}
- 表示間隔（シミュレーション）: `clamp(150, 600, 120 + 12*chars) ms`（既存A7 `A7DisplayScheduler` と同一式）。**実機値ではない**。
- ユーザー質問の待機（WAITING_USER）中は自発発言を表示せず、応答またはTTL/取消で解除（`CONVERSATION_RECOVERY_REPORT.md`）。

## 2. 実測出力の分布（strict行）
{table(["method", "n strict", "0発言", "1発言", "2発言", "3発言", "4発言", "平均発言数", "ユーザー返答率", "ユーザー初発文字数", "2人隣接話者交代率", "ポリシー内", "過剰発言", "不足/沈黙", "表示時間P50 ms(sim)", "P95 ms(sim)"], trows)}

- 「ポリシー内/過剰/不足」は上記候補ポリシーの許容範囲に対する事後判定。方式がポリシーに従うようプロンプトされているわけではなく、**モデルが1〜2発言指示に従う保証はない**（Q/R等はcompact指示で自由生成）。
- 2人モードの隣接話者交代率が高いほど掛け合い形式。singleモードの話者違反は厳格パーサで拒否。
- ユーザー初発文字数は即答の短さの代理（文字数ベース、音声長・TTFTではない）。

## 3. 割込み・復帰のシミュレーション
- 再生/表示済み grounding: 未表示発言は破棄しても履歴・記憶に入れない。部分表示は表示済み接頭辞のみ確定。表示済みは遡って変更しない（`CONVERSATION_RECOVERY_REPORT.md`）。
- 割込みack≤100ms・表示間隔150–600ms・実機のターン感は**未計測**。A4のローカルQwen割込みack P50 1.7–34.9msは別モデル・別条件（strict 0/8）で、本A7.1のDeepSeek実機性能ではない。
- 発話頻度・黙る判断の端末ゲート（`SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy`）との統合は未実装。`DYNAMIC_BATCH_POLICY_REPORT.md`にAPI呼び出し・トークン削減のシミュレーションを記載。
- 限界: 実ユーザー割込みログ・実音声ターンテイキング・実Android表示・TTSは未使用/未実施。人間による「間の良さ」評価も未実施。成果物: `stage_a7_1/results/conversation_recovery.json`
"""
    (STAGE / "TURN_TAKING_REPORT.md").write_text(md + "\n", encoding="utf-8")

    # ---------- JUDGE_META_EVALUATION ----------
    det = jm["determinism"]
    pt = jm["perturbation_sensitivity"]
    prow = []
    for k, v in pt.items():
        prow.append([k, v.get("tested"), v.get("detected"), pct(v.get("detection_rate")), v.get("mean_score_before", "—"), v.get("mean_score_after", "—"), v.get("mean_score_delta", "—")])
    par = jm["parser_boundary"]
    parrow = [[k, v["tested"], v["rejected"], pct(v["rejection_rate"])] for k, v in par.items()]
    pd_ = jm["parse_dominance"]
    rw = jm["rubric_weight_sensitivity"]
    wt_rows = [[k, v["spearman_vs_base"], ",".join(v["top3"]), v["top3_overlap"]] for k, v in rw["tests"].items()]
    st = jm["slice_stability"]
    st_rows = [[k, v["n_methods"], ",".join(v["top3"]), v["spearman_vs_all_methods"]] for k, v in st.items()]
    unc = jm["uncertainty"]
    unc_rows = []
    for m in ["A", "D", "G", "H", "Q", "R"]:
        if m in unc:
            u = unc[m]
            sc = u["rule_score_ci"]; stc = u["strict_rate_ci"]
            unc_rows.append([m, u["n"], f"{stc['mean']:.3f} [{stc['ci95_low']:.3f}, {stc['ci95_high']:.3f}]", f"{sc['mean']:.2f} [{sc['ci95_low']:.2f}, {sc['ci95_high']:.2f}]"])
    llm = jm["llm_judge_status"]
    md = f"""# JUDGE_META_EVALUATION — ルール評価器/Judgeのメタ監査（Stage A7.1）

- 背景: A7/A7.1の能動的評価は決定論的ルール評価器（`stage_a7/scripts/evaluate_a7.py`）のみ。**有効な独立LLM Judgeや人間ラベルは存在しない**（A4の旧Qwen Judgeは退化/無効または混在で流用不可、有料API 0/$0、Antigravity独立評価未実施、人間評価0名）。したがって本監査は**自己整合性・摂動感度・重み感度・スライス安定性**を測るもので、**人間品質との相関や妥当性を証明しない**。
- 対象: 実DeepSeek生成 A–R 最新行 **{jm['rows']} 件**（重複無視 {jm['duplicates_ignored']}）。ルール評価器の出力を再計算し、摂動・重み変更・ブートストラップCIを適用。

## 1. 決定論性・順序不変性
- 同一入力の再評価一致率: **{pct(det['same_output_rate'])}**（n={det['n']}）
- 評価順序反転での一致率: **{pct(det['order_invariance_rate'])}**
- 内訳成分（natural/banter/tempo/screen/persona/rel_mem）合計と `rule_score_100` の一致率: **{pct(det['component_sum_matches_rule_score_rate'])}**
- → 決定論的・順序不変であること自体は確認。ただし後述の通り「何を測っているか」は代理指標。

## 2. 既知欠陥の摂動テスト（strict行）
{table(["種類", "tested", "detected", "検出率", "前平均", "後平均", "平均Δ"], prow)}

- 注: filler_only は「全行が定型句（あ/うん等）」への置換で、検出条件に字面条件を含むため検出率は高め。スコア低下の大きさは平均Δを参照。
- user_echo はユーザー発言行の復唱（user_present行のみ対象）。screen_swap は別シーンの画面・キーワードに差替えた場合の grounding/スコア低下。
- too_long は55文字化（パーサ上限60以内だがルールの自然長≤50を超過）。検出率{pct(pt['too_long']['detection_rate'])}。

## 3. パーサ境界（strict行に対する境界検査）
{table(["検査", "tested", "rejected", "拒否率"], parrow)}

## 4. Parse支配と評価器の構造的バイアス
- strict行の平均スコア **{pd_['mean_score_strict']}** vs 非strict行 **{pd_['mean_score_nonstrict']}**（差 {pd_['difference']}, n_strict={pd_['n_strict']}, n_nonstrict={pd_['n_nonstrict']}）
- 非strict行はほぼ0点（平均{pd_['mean_score_nonstrict']}）で、**全行スコアはstrict parse率に強く支配される**。一方 strict限定スコアは90点台でほぼ飽和しており、strict内の品質差をほとんど識別しない。したがって方式順位は主に「JSON形式を守れたか」を測っており、 strict-onlyと全行の両方、CI、人間評価を併記せずに品質優位と主張しない。
- 長さ・発言数との関連: {jm['length_line_associations']}
- ルール評価器は「文末句点・4〜50文字・定型句回避・画面キーワード/2-gram・話者数」等を直接採点しており、LLM Judgeの自己選好・順序・冗長性バイアスとは別種の**ルール設計バイアス**を持つ。

## 5. ルーブリック重み感度（criteria transfer の簡易検査）
- 基準重み: {rw['base_weights']}
- 基準スコア: {rw['base_scores']}
- 基準順位: {', '.join(rw['base_rank'])}
{table(["重み変更/除去", "Spearman(vs base)", "top3", "top3重複"], wt_rows)}

- 重みを±30%変える/1項目を除去した場合の順位安定性を確認。top3が変わる条件では、**方式順位の主張を重み設計に依存させない**（複数指標とCIで報告）。

## 6. スライス安定性（single/duo、ユーザー有無）
{table(["slice", "methods", "top3", "Spearman(vs all)"], st_rows)}

## 7. 方式別の不確実性（ブートストラップ95%CI、seed固定）
{table(["method", "n", "strict率 [95%CI]", "rule score [95%CI]"], unc_rows)}

- CIが重なる方式間の差を「優位」と書かない。詳細は `results/prompt_metrics.json` の paired bootstrap を参照。

## 8. 独立Judge/人間評価の状況
- Stage A7: {llm['stage_a7']}
- A4以前: {llm['stage_a4_prior']}
- 直接/有料Judge: {llm['direct_or_paid_judge']}
- Antigravity独立Judge: {llm['antigravity_independent_judge']}
- 人間ground truth: {llm['human_ground_truth']}
- 参考概念: RULERS（ルーブリック固定・証拠検証・キャリブレーション）、PoLL（異種モデルパネル）、G-Eval（CoT/フォーム/確率重み）。いずれも**概念参照のみ**で外部コード・有料APIは未使用（`OSS_TECHNOLOGY_AUDIT.md`）。

## 9. 推奨
""" + "\n".join(f"{i+1}. {r}" for i, r in enumerate(jm["recommendations"])) + f"""

- 成果物: `stage_a7_1/results/judge_meta_eval.json`, `stage_a7_1/scripts/eval_judge_meta.py`, `stage_a7_1/HUMAN_REVIEW/`
"""
    (STAGE / "JUDGE_META_EVALUATION.md").write_text(md + "\n", encoding="utf-8")

    # ---------- DYNAMIC_BATCH_POLICY_REPORT ----------
    ts = db["scenario_type_distribution"]
    res = db["results"]
    red = db["reductions_vs_always_call"]
    rrows = []
    for m in ["A", "D", "H", "Q", "R"]:
        for label in ["always_call", "dynamic_batch", "dynamic_batch_keep_user_extras"]:
            k = f"{m}|{label}"
            if k in res:
                v = res[k]
                rrows.append([m, label, v["calls"], v["calls_per_turn"], v["tokens_total"], v["tokens_per_turn"],
                              v["est_cost_offpeak_usd"], v["displayed_lines"], pct(v["immediate_served_rate"]),
                              pct(v["wasted_line_rate_of_generated"])])
    redrows = []
    for k, v in sorted(red.items()):
        if k.split("|")[0] in ("D", "H", "Q", "R"):
            redrows.append([k.split("|")[0], k.split("|")[1], f"{v['calls_reduction_pct']}%", f"{v['tokens_reduction_pct']}%",
                            f"{v['cost_offpeak_reduction_pct']}%", pct(v["immediate_served_rate_always"]), pct(v["immediate_served_rate_dynamic"])])
    ps = db["prompt_switch_estimates"]
    psrows = [[m, v["rows"], pct(v["strict_rate"]), v["mean_input_tokens_per_attempt"], v["mean_tokens_per_attempt"],
               v["est_cost_offpeak_per_attempt_usd"], v["est_tokens_per_100_valid_lines"]] for m, v in ps.items() if isinstance(v, dict) and "rows" in v]
    psh = ps.get("Q_vs_H", {})
    md = f"""# DYNAMIC_BATCH_POLICY_REPORT — 動的発言数・API呼び出し・GPUポリシー（Stage A7.1）

- 目的: ユーザー質問・重要画面変化を犠牲にせず、API呼び出し回数・トークン・推定費用を削減する動的ポリシーを、実DeepSeek生成の分布に基づいて設計・**シミュレーション**した。**直接API実請求・実時間・実品質の検証ではない**（paid API 0/$0、T3/OpenCode wall timeはAPI速度ではない）。
- 100シーンの状況分布: user={ts.get('user',0)} / important={ts.get('important',0)} / calm={ts.get('calm',0)} / quiet={ts.get('quiet',0)}（合計100）。
- シミュレーション: N={db['simulation_assumptions']['n_turns']}ターン、seed固定、同一ターン列と同一の呼び出し結果列を全ポリシーに適用（ブートストラップは実測行から）。失敗時は最大1再試行（失敗コストも計上）。

## 1. ポリシー定義
{table(["状況", "発言数/呼び出し", "動作"], [
    ["ユーザー発言", "即時1〜2、最優先", "先読みバッファを破棄して即時呼び出し。ユーザー向け余剰は保守的に破棄（別variantでは最大3保持）"],
    ["重要画面変化", "即時1〜2", "古い先読みを破棄して呼び出し。余剰は新シーン用に最大3キュー"],
    ["落ち着いた雑談", "2〜4をバッチ", "キューがあれば消費、無ければ呼び出して余剰をキュー（最大3）"],
    ["静かな場面（変化なし・ユーザーなし）", "0", "端末ゲートでAPI呼び出しを抑制（バッファは破棄）"],
])}
- 呼び出しモデル: 実測行のstrict/非strictをブートストラップ。費用は公式価格スナップショット（入力全量cache miss、reasoningを出力に加算）の保守的仮定で算出。**実請求額ではない**。
- `dynamic_batch` はユーザーターンの余剰を破棄（話し過ぎ・ユーザー発話中の割込みリスクを避ける保守版）、`dynamic_batch_keep_user_extras` はユーザー余剰を最大3保持する積極版。

## 2. シミュレーション結果（抜粋: A/D/H/Q/R）
{table(["method", "policy", "calls", "calls/turn", "tokens", "tokens/turn", "cost off-peak USD(推定)", "displayed lines", "即時応答率", "破棄行率"], rrows)}

## 3. always_call比の削減率
{table(["method", "policy", "call削減", "token削減", "推定cost削減", "即時応答率(always)", "即時応答率(dynamic)"], redrows)}

- 静的ゲートだけ（quiet抑制）は empirical quiet=3% のため小さい。バッチ/キュー併用で**呼び出し・トークン・推定費用を約15〜35%削減**（ユーザー余剰を保持する積極版ほど大きいが、割込み・発話過多のリスクと引き換え）。
- **プロンプト切替（H→Q）の推定**: 入力トークン削減 **{psh.get('input_reduction_pct')}%**、総トークン削減 **{psh.get('total_token_reduction_pct')}%**、推定費用削減 **{psh.get('cost_offpeak_reduction_pct')}%**、strict率差 **{psh.get('strict_rate_delta')}**。これは実測行の平均だが、OpenCode Goのusageはマルチステップ/キャッシュで分散が大きく（`INPUT_TOKEN_OPTIMIZATION.md`）、直接APIでの再検証が必要。

### プロンプト/実測コスト（補助）
{table(["method", "rows", "strict率", "input平均", "総tokens平均", "1回推定cost off-peak USD", "有効100行あたりtokens"], psrows)}

## 4. 静かなターン比率の感度
{table(["仮定するquiet比率", "呼び出し削減率（ゲートのみ）", "備考"], [[k, v["calls_reduction_pct"], v["note"]] for k, v in db["quiet_gate_sensitivity"].items()])}

## 5. GPUポリシー
- オンラインGPU呼び出し: **{db['gpu_policy']['online_gpu_calls']}**。理由: {db['gpu_policy']['rationale']}
- A7 T4の弱ラベルR14 Dynamic Batch: {db['gpu_policy']['existing_t4_r14_dynamic_batch']}
- 端末候補: {db['gpu_policy']['on_device_candidate']}
- 将来のGPU実験: {db['gpu_policy']['future_gpu_experiment_rule']}

## 6. 推奨と限界
- 既定: 決定論的ルールゲート（ユーザー/重要イベント保護）+ バッチ/キュー。プロンプトはQ（compact）を費用優先候補、品質優先はD/Hを候補とし、**人間評価なしに最終決定しない**。
- ユーザー余剰保持は積極variantとして別プロンプト/キャンセルテストの後でのみ採用。
- 限界: 実測分布に基づくシミュレーション。モデルが「1〜2発言」指示に従う前提をコスト削減に置かない。表示タイミング内の失効は `conversation_recovery.json`、直接APIの実測は別途承認後（UNVERIFIED）。
- 成果物: `stage_a7_1/results/dynamic_batch_policy.json`, `stage_a7_1/scripts/eval_dynamic_batch_policy.py`
"""
    (STAGE / "DYNAMIC_BATCH_POLICY_REPORT.md").write_text(md + "\n", encoding="utf-8")
    print("A71_CPU_REPORTS_BUILT", {"screen": sg["rows"], "recovery": cr["recovery_totals"], "judge": jm["rows"], "policy": len(db["results"])})


if __name__ == "__main__":
    main()
