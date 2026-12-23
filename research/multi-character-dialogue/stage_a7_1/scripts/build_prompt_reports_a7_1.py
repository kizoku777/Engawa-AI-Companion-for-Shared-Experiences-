#!/usr/bin/env python3
"""Render Stage A7.1 prompt/token/output/API-cost reports from prompt_metrics.json + row CSV."""
from __future__ import annotations
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
RES = STAGE / "results"


def pct(v):
    if v is None:
        return "—"
    return f"{100 * float(v):.1f}%"


def num(v, nd=1):
    if v is None:
        return "—"
    return f"{float(v):,.{nd}f}"


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if v is None else str(v) for v in r) + " |")
    return "\n".join(out)


DESC = {
    "A": "既存スタイル（2〜4発言、画面・変化・履歴に自然に反応）",
    "B": "短く（最小指示）",
    "C": "人格・関係性重視",
    "D": "画面イベント重視（観測/ HUD/変化に具体的）",
    "E": "掛け合い・ユーモア重視",
    "F": "共有記憶（関係ある時のみ最大1）",
    "G": "動的発言数（状況で1〜4/0、ユーザー時1以上）",
    "H": "統合（短く自然+人格+画面+ユーモア+記憶+動的）",
    "I": "優先度付き動的発言数（ユーザー即答/大変化1〜2/静か0可）",
    "J": "即時lookahead-safe（現在観測のみ、未来予測禁止、1〜2優先）",
    "K": "関係性+軽いユーモア（2〜4）",
    "L": "統合最適化（短句・人格・画面・ユーモア・記憶・動的）",
    "M": "画面イベント重視+動的発言数+lookahead-safe（未表示破棄前提、1〜3、1発言目短く）",
    "N": "画面イベント+動的+自然なユーモア（ボケ/ツッコミ/皮肉、同一冗談禁止）",
    "O": "品質最優先（費用/トークン制約を評価から除外、観測/HUD/履歴/記憶/人格/関係を最大活用、2〜4）",
    "P": "最適統合（短く自然・観測/HUD/変化具体・必要な時だけ軽い掛け合い/ユーモア、記憶最大1、動的1〜4/0可、指示詰め込み回避）",
    "Q": "最小プロンプト+compact入力（短規則、人格40字・観測120字、HUD/記憶省略、履歴1件、2〜4）",
    "R": "動的プロンプト+準compact入力（短規則、HUD・履歴2件・記憶最大1を含む、状況別1〜3/2〜4/0可）",
}


def main():
    pm = json.loads((RES / "prompt_metrics.json").read_text(encoding="utf-8"))
    rows = list(csv.DictReader((RES / "prompt_row_metrics.csv").open(encoding="utf-8")))
    by = pm["by_method"]
    methods = [m for m in pm["methods"] if m in by]
    ps = pm["prompt_stats"]
    pch = pm["paired_bootstrap"]
    newm = [m for m in ("M", "N", "O", "P", "Q", "R") if m in methods]
    # error taxonomy from row CSV
    err = defaultdict(Counter)
    for r in rows:
        if r["strict_parse"] == "True":
            err[r["method"]]["(strict成功)"] += 1
            continue
        e = r.get("parse_error") or "none"
        if e == "empty_output":
            k = "empty_output"
        elif e.startswith("json_error"):
            k = "json_error"
        elif e.startswith("line_") and "invalid_speaker" in e:
            k = "invalid_speaker"
        elif e.startswith("line_") and "text_too_long" in e:
            k = "text_too_long"
        elif e.startswith("line_") and "text_too_long" in e:
            k = "text_too_long"
        elif e.startswith("too_many_lines"):
            k = "too_many_lines"
        elif e.startswith("line_") and "keys_mismatch" in e:
            k = "extra_or_missing_keys"
        elif e.startswith("line_") and "empty_text" in e:
            k = "empty_text"
        elif e.startswith("harness_error"):
            k = "harness_error"
        else:
            k = e.split(":")[0][:24]
        err[r["method"]][k] += 1
    def err_counts(m, key):
        c = err[m]
        return c.get(key, 0)
    # tables
    qrows = []
    for m in methods:
        a = by[m]
        qrows.append([m, a["n"], pct(a["strict_parse_rate"]), pct(a.get("strict_parse_rate_excluding_empty_output")),
                      pct(a.get("empty_output_error_rate")), pct(a["timeout_rate"]), a["mean_lines_strict"],
                      pct(a["all_sentence_end_rate"]), pct(a["repeat_flag_rate"]), pct(a["screen_grounded_rate"]),
                      pct(a["user_reply_rate"]), pct(a["memory_used_rate"]), pct(a["meta_leak_rate"]),
                      a["mean_rule_score_100"], a["mean_rule_score_strict"], a["wall_p50_ms"], a["wall_p95_ms"]])
    trows = []
    for m in methods:
        a = by[m]
        trows.append([m, a["prompt_chars_mean"], num(a["tokens_input_mean"]), num(a["tokens_input_median"]),
                      num(a["tokens_output_mean"]), num(a["tokens_output_median"]), num(a["tokens_reasoning_mean"]),
                      num(a["tokens_mean"]), num(a["est_cost_conservative_offpeak_total_usd"], 6),
                      num(a["est_cost_conservative_peak_total_usd"], 6),
                      num(a["est_cost_conservative_offpeak_per_100_valid_lines_usd"], 6),
                      a["valid_lines_total"], a["calls_per_100_valid_lines"]])
    moderator = []
    for m in newm:
        for mode in ("single", "duo"):
            a = pm.get("new_by_mode", {}).get(f"{m}|{mode}")
            if a:
                moderator.append([m, mode, a["n"], pct(a["strict_parse_rate"]), a["mean_rule_score_100"], a["mean_lines"],
                                  pct(a["screen_grounded_rate"]), pct(a["user_reply_rate"]), pct(a["repeat_flag_rate"]),
                                  a["tokens_input_mean"], a["tokens_output_mean"], a["tokens_reasoning_mean"], a["wall_p50_ms"]])
    erows = []
    for m in methods:
        c = err[m]
        n = by[m]["n"]
        erows.append([m, n, c.get("empty_output", 0), pct(c.get("empty_output", 0) / n),
                      c.get("json_error", 0), pct(c.get("json_error", 0) / n),
                      c.get("invalid_speaker", 0), c.get("text_too_long", 0), c.get("too_many_lines", 0),
                      c.get("extra_or_missing_keys", 0), c.get("(strict成功)", 0)])
    # paired comparison highlights
    pairows = []
    for k, v in pch.items():
        if not k.split("_vs_")[0] in newm and not k.startswith(("Q_vs_", "R_vs_")):
            continue
        a, b = k.split("_vs_")
        sd, scd = v["strict_parse_diff"], v["rule_score_diff"]
        pairows.append([k, v["n_scenes"],
                        f"{sd['mean_diff']:+.3f} [{sd['ci95_low']:+.3f},{sd['ci95_high']:+.3f}]",
                        f"{scd['mean_diff']:+.2f} [{scd['ci95_low']:+.2f},{scd['ci95_high']:+.2f}]",
                        v["input_tokens_ratio_mean"], v["input_tokens_mean_a"], v["input_tokens_mean_b"],
                        v["output_tokens_mean_a"], v["output_tokens_mean_b"],
                        v["reasoning_tokens_mean_a"], v["reasoning_tokens_mean_b"]])
    # concise helpers for conclusions: headline over full-100-scene methods to avoid small-n (I-L n=30) bias
    full_methods = [m for m in methods if by[m]["n"] >= 100]
    best_score = max(full_methods, key=lambda m: by[m]["mean_rule_score_100"])
    best_strict = max(full_methods, key=lambda m: by[m]["strict_parse_rate"])
    best_strict_ne = max(full_methods, key=lambda m: by[m].get("strict_parse_rate_excluding_empty_output") or 0)
    small_strict = [m for m in methods if by[m]["n"] < 100]
    best_small_strict = max(small_strict, key=lambda m: by[m]["strict_parse_rate"]) if small_strict else None
    best_small_ne = max(small_strict, key=lambda m: by[m].get("strict_parse_rate_excluding_empty_output") or 0) if small_strict else None
    best_new_score = max(newm, key=lambda m: by[m]["mean_rule_score_100"]) if newm else None
    best_new_strict = max(newm, key=lambda m: by[m]["strict_parse_rate"]) if newm else None
    best_new_ne = max(newm, key=lambda m: by[m].get("strict_parse_rate_excluding_empty_output") or 0) if newm else None
    # input reduction prompt chars (Q/R vs A/H/D)
    pchg = []
    for m in newm:
        for b in ("A", "H", "D"):
            if m in ps and b in ps:
                r = 1 - ps[m]["prompt_chars_mean"] / ps[b]["prompt_chars_mean"]
                pchg.append([m, b, ps[m]["prompt_chars_mean"], ps[b]["prompt_chars_mean"], f"{100*r:.1f}%"])
    pilot = pm.get("pilot", {})
    corrupt = pm.get("corrupted_pilot", {})

    # ---------- DEEPSEEK_PROMPT_COMPARISON ----------
    md = f"""# DEEPSEEK_PROMPT_COMPARISON — DeepSeek会話プロンプト方式 A–R 比較（Stage A7.1）

- モデル: `opencode-go/deepseek-v4.1-flash`（OpenCode Go既存契約・隔離セッション: clean temp workspace, ツール拒否, fresh session, 入力はシナリオ観測のみ）。**直接有料DeepSeek APIは0 calls/$0**（別途承認まで）。OpenCode Go出力は学習利用条件確認まで**研究評価用のみ**で、SFT/DPO/蒸留に未使用。
- 評価データ: 100シーン共有（single/duo各50、9ゲームジャンル+日常+静かな場面、未来情報なし）。A–Hは100シーン、I–Lは30シーン（A7既存）、**M–Rは100シーン×6方式=600行を新規実生成**。合計ユニーク評価行 **{pm['evaluated_rows']} 行**（重複無視 {pm['duplicates_ignored']}、元ファイル試行 {pm['attempt_rows_loaded']} 行）、計測トークン（ユニーク） {pm['total_tokens_evaluated']:,}。
- **証拠区分**: 決定論的ルール評価のみ。人間ブラインド評価・Antigravity Neon独立評価は未実施（UNVALIDATED）。T3/OpenCode wall timeは直接DeepSeek APIのレイテンシではない（直接API TTFT/full/usage/cache/請求はUNVERIFIED）。ルールスコアは人間の「自然さ・面白さ」の代理ではない。**wall timeの注意**: M–R実行は他会・別研究セッションと並行しており、OpenCodeバックエンドの負荷・時刻でwall timeが変動した。方式間のwall差をプロンプト性能や直接API速度の差として解釈しない。

## 1. 方式定義
{table(["method", "内容"], [[m, DESC.get(m, "")] for m in methods])}
- 入力方式: A–Lは共通ルール+フル入力（モード/ジャンル/場面/人格/感情/関係/画面観測/HUD/変化/以前の画面/履歴/記憶/ユーザー発言）。**Q**は短規則+compact入力（人格は最初の文≤40字、観測≤120字、HUD/記憶/以前の画面/ジャンル等を省略、履歴1件）。**R**は短規則+準compact入力（HUDと履歴2件、記憶最大1を含む）。
- M–RのうちOは「品質最優先（API費用・トークン数は評価目的から除外）」、Pは「最適統合」、M/Nは画面イベント+lookahead-safe/ユーモア、Q/Rは入力圧縮重視。

## 2. 品質・形式（ルール評価、全行）
{table(["method", "n", "strict", "strict(excl empty)", "empty_output", "timeout", "平均行(strict)", "文末OK", "反復flag", "画面接地", "ユーザー返答", "記憶使用", "メタ漏れ", "rule score", "score(strict)", "T3壁P50 ms", "P95 ms"], qrows)}

- **注意**: strict限定のルールスコアは90点台でほぼ飽和しており、方式間順位は主にstrict parse率（+empty_output率）で決まる。strict限定スコアの小さな差を品質差と過大解釈せず、`JUDGE_META_EVALUATION.md` のparse支配・重み感度・CIを参照。全行スコアは非strict行の部分点の影響も受ける。

### 2.1 M–Rのモード別
{table(["method", "mode", "n", "strict", "rule score", "平均行", "画面接地", "ユーザー返答", "反復flag", "input平均", "output平均", "reasoning平均", "T3壁P50 ms"], moderator)}

### 2.2 ペア比較（同一100シーン、ペア・ブートストラップ95%CI、seed固定）
{table(["比較", "n", "strict差 [CI]", "rule score差 [CI]", "input比", "input平均(A)", "input平均(B)", "output平均(A)", "output平均(B)", "reasoning平均(A)", "reasoning平均(B)"], pairows)}
- 注: strict差・score差のCIが0を跨ぐ場合は「差がある」と主張しない。input比は平均比だが外れ値に弱い（中央値・prompt_chars比較も参照）。

## 3. 入力トークン・プロンプト長
{table(["method", "prompt chars平均", "input平均", "input中央値", "output平均", "output中央値", "reasoning平均", "total平均", "推定cost offpeak USD(全行)", "推定cost peak USD(全行)", "推定cost/有効100行 offpeak", "有効行数", "calls/有効100行"], trows)}

- prompt chars削減（Q/RはA/H/Dより明確に短い）:
{table(["method", "vs", "prompt chars", "基準chars", "削減率"], pchg)}
- **注意（測定ノイズ）**: OpenCode Goの`step_finish` input token数は、エージェント固定プロンプト・キャッシュ（cache_readは別集計）・複数ステップ実行の影響で、プロンプト文字数との相関が弱い（方式内相関はおおむね -0.2〜+0.27）。またempty_output行は複数ステップでinputを消費し、0-token行も少数ある。**prompt_charsの削減率をそのままAPI入力トークン削減率と書かない**。中央値ではQ/Rが小さい傾向があるが、平均では外れ値の影響が大きい。詳細は `INPUT_TOKEN_OPTIMIZATION.md`。

## 4. 出力形式・失敗分析（行CSV集計）
{table(["method", "n", "empty_output", "率", "json_error", "率", "invalid_speaker", "text_too_long", "too_many_lines", "keys不一致", "strict成功"], erows)}

- 主な失敗型: (a) **empty_output**（OpenCode/provider側の空応答、複数ステップ後rc=1）は全方式で一定率発生し、プロンプトだけでは防げない。(b) **json_error**（JSONの代わりに思考/説明文/コードフェンスを返す）はM/N/O/Pで目立つ。(c) **invalid_speaker**（Qのcompact入力で人格名「ミナ」をspeakerに使う例）。(d) text_too_long（61文字、Rで{err['R'].get('text_too_long', 0)}件）。
- 代表例は `results/prompt_row_metrics.csv`（parse_error）と `FAILURE_CASES.json`（ルール失敗理由）。プロンプト改善案は `OUTPUT_FORMAT_OPTIMIZATION.md`。

## 5. 8シーンpilotと破損pilot（負の結果）
- 修正後pilot v2: `{pilot.get('rows_in_pilot_file', 0)}`行、`{pilot.get('tokens_total_in_pilot_file', 0):,}`トークン（48 calls）。スコアはfull実行に置換され比較の主対象外だが、トークンは台帳に計上。
- 破損pilot（初回）: 最初のM–R pilotはPowerShellのhere-string経由編集で日本語プロンプトが `?` に化けた状態で{corrupt.get('rows', 0)}/48行生成された。検査で検出し中断、**negative resultとして保存**（`data/deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl`、{corrupt.get('rows', 0)}行/{corrupt.get('tokens_total', 0):,}トークン）。プロンプト比較には使用せず、トークンは台帳に計上。以降はedit/writeツールでUTF-8を保持して生成。

## 6. 結論（現時点・ルール評価のみ）
- **100シーン方式（A–H, M–R）**中のルールスコア最良: **{best_score}**（{by[best_score]['mean_rule_score_100']}）、strict率最良: **{best_strict}**（{pct(by[best_strict]['strict_parse_rate'])}）、empty_output除外strict最良: **{best_strict_ne}**（{pct(by[best_strict_ne].get('strict_parse_rate_excluding_empty_output'))}）。
- 参考（n=30のI–L探索）: strict最良 {best_small_strict}（{pct(by[best_small_strict]['strict_parse_rate']) if best_small_strict else '—'}）、empty_output除外strict最良 {best_small_ne}（{pct(by[best_small_ne].get('strict_parse_rate_excluding_empty_output')) if best_small_ne else '—'}）。サンプル数が異なるため100シーン方式と直接順位比較しない。
- **M–R中**: ルールスコア最良 **{best_new_score}**（{by[best_new_score]['mean_rule_score_100'] if best_new_score else '—'}）、strict最良 **{best_new_strict}**（{pct(by[best_new_strict]['strict_parse_rate']) if best_new_strict else '—'}）、empty_output除外strict最良 **{best_new_ne}**（{pct(by[best_new_ne].get('strict_parse_rate_excluding_empty_output')) if best_new_ne else '—'}）。M–Rのいずれも100シーン方式のD/Gのルールスコア（D {by['D']['mean_rule_score_100']} / G {by['G']['mean_rule_score_100']}）を上回らなかった。
- Q/R/Pはプロンプト長・入力トークン（平均/中央値）・推定コストを抑える一方、strict率・ルールスコアとのトレードオフがある。QはM–R中でinput平均最小だがstrict率最低（{pct(by['Q']['strict_parse_rate'])}）でestimated costは最安ではない。RはM–R中で推定コスト最小（{by['R']['est_cost_conservative_offpeak_total_usd']} USD）かつstrict {pct(by['R']['strict_parse_rate'])}・発言数少なめ（{by['R']['mean_lines_strict']}行）。Pはempty_output除外strict {pct(by['P'].get('strict_parse_rate_excluding_empty_output'))}・input中央値 {by['P']['tokens_input_median']} と形式/入力は良好だがstrict全体は{pct(by['P']['strict_parse_rate'])}。OはM–R中で品質スコア最良だがreasoning/費用最大。**どの方式が「面白い・自然」かは人間ブラインド評価なしに結論できない**（`HUMAN_REVIEW/`, `ANTIGRAVITY_HANDOFF.md`）。ルール評価の順位も重み・パース支配に敏感（`JUDGE_META_EVALUATION.md`）。
- 次: 人間評価（single/duo 60件）、独立Judge、直接DeepSeek API承認後のTTFT/full/usage/cache/請求実測。それまで2〜3秒目標・API費用・実機速度はUNVERIFIED。
"""
    (STAGE / "DEEPSEEK_PROMPT_COMPARISON.md").write_text(md + "\n", encoding="utf-8")

    # ---------- INPUT_TOKEN_OPTIMIZATION ----------
    # correlation prompt chars vs input computed from rows CSV
    from statistics import mean, median
    corr_by = {}
    for m in methods:
        rs = [r for r in rows if r["method"] == m]
        pcs = [float(r["prompt_chars"] or 0) for r in rs]
        ins = [float(r["tokens_input"] or 0) for r in rs]
        nz = [(p, i) for p, i in zip(pcs, ins) if i > 0]
        if len(nz) > 2:
            x = [p for p, _ in nz]; y = [i for _, i in nz]
            mx, my = mean(x), mean(y)
            den = (sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y)) ** 0.5
            corr_by[m] = round(sum((a - mx) * (b - my) for a, b in zip(x, y)) / den, 2) if den else None
    corr_rows = [[m, ps[m]["prompt_chars_mean"], num(by[m]["tokens_input_mean"]), num(by[m]["tokens_input_median"]),
                  num(by[m]["tokens_reasoning_median"]), corr_by.get(m)] for m in methods]
    # paired Q/R vs A/H/D prompt chars & input medians where available
    pr = []
    for k, v in pch.items():
        if k.startswith(("Q_vs_", "R_vs_")):
            pr.append([k, v["n_scenes"], v["input_tokens_ratio_mean"], v["input_tokens_mean_a"], v["input_tokens_mean_b"]])
    md = f"""# INPUT_TOKEN_OPTIMIZATION — 入力トークン・プロンプト圧縮（Stage A7.1）

- 目的: 品質（画面観測・ユーザー応答・人格・記憶）を維持しつつ、DeepSeek APIの入力トークン/プロンプト長を削減する方法を、実測A–Rとプロンプト設計から整理する。直接API費用・実キャッシュは未検証（0 calls/$0）。
- 原則: **観測（現在の画面・HUD・直前の変化）・ユーザー発言・直近履歴は落とさない**。落とすのは「今の判断に不要な修飾情報」（以前の画面の詳細、無関係な記憶、重複したジャンル/設定説明、長い人格説明、長い履歴）に限定する。

## 1. 実装した入力圧縮（Q/R、A7.1新規）
- 共通ルールを短文化（`日本語の自然な短い会話を生成する。入力の観測だけを使い…` の1文）。
- **Q (minimal)**:
  - 人格A/Bは最初の文のみ40文字以内（`persona.split("。")[0][:40]`）。
  - 画面観測は120文字に切詰め。HUD・以前の画面・ジャンル・場面・感情・関係性・記憶・ユーザー補足行を省略。
  - 履歴は最新1件のみ。出力指示も最小（2〜4発言、ユーザー時は即反応、句点終了）。
- **R (dynamic compact)**:
  - 人格フル、画面観測フル、HUDあり、変化（「画面の変化なし」以外）、履歴最新2件、記憶は最大1件（入力にある場合）を含む。
  - 状況依存の指示（画面反応1〜3、ユーザー即答、記憶は関連時のみ最大1、静かなら0可）。
- 両者とも新規の `METHODS` 定義（`stage_a7/scripts/prompts_a7.py`）で実生成。プロンプト文字数は下表。

## 2. 実測: プロンプト長と入力トークン
{table(["method", "prompt chars平均", "input平均", "input中央値", "reasoning中央値", "相関(prompt_chars, input)"], corr_rows)}
- プロンプト文字数削減: QはA比 約{100*(1-ps['Q']['prompt_chars_mean']/ps['A']['prompt_chars_mean']):.0f}%、H比 約{100*(1-ps['Q']['prompt_chars_mean']/ps['H']['prompt_chars_mean']):.0f}%、D比 約{100*(1-ps['Q']['prompt_chars_mean']/ps['D']['prompt_chars_mean']):.0f}%。RはA比 約{100*(1-ps['R']['prompt_chars_mean']/ps['A']['prompt_chars_mean']):.0f}%。
- 同一シーン・ペアのinput token比（左=比較対象A、右=比較対象B。比はシーン毎比率の平均なので外れ値に弱く、平均値の比とは一致しない）:
{table(["比較", "n", "シーン毎input比の平均(左/右)", "左平均(共有シーン)", "右平均(共有シーン)"], pr)}
- **結論（正直な測定）**: プロンプト文字数は明確に削減できたが、OpenCode Goの`input`トークンは固定エージェントプロンプト・複数ステップ・キャッシュ読み（cache_readは別集計）・0-token行のため分散が非常に大きく、相関は弱い。**中央値ではQ/Rが小さい傾向（Q: A比 約{100*(1-by['Q']['tokens_input_median']/by['A']['tokens_input_median']):.0f}%減、R: A比 約{100*(1-by['R']['tokens_input_median']/by['A']['tokens_input_median']):.0f}%減）だが、平均削減率を過大に主張しない**。直接DeepSeek API承認後に実usage/cache hitで検証する（UNVERIFIED）。

## 3. 品質への影響（ルール評価）
- Q/RはM–R中最も短いプロンプトだが、strict率・ルールスコアはD/Gなどフル入力方式に劣る可能性がある（`DEEPSEEK_PROMPT_COMPARISON.md`）。ただしempty_output（provider空応答）を除いたstrict率やstrict限定スコアでは差が縮む場合がある。**入力圧縮が画面接地・ユーザー応答を落としていないかは、human評価と画面差異テストで確認が必要**。
- 画面観測を120文字に切るQは、長い観測の後半にあるHUD/警告語を落とすリスクがある（HUDは別フィールドなので実際は併用可だが、QはHUD自体も省略している）。重要イベント時はD/H/R等のフル/準フル入力に動的に切り替える案が安全（未実施）。

## 4. 未実施の最適化案（次に検証）
1. **静的部分のprefix cache固定**: 共通ルール・出力スキーマ・人格説明を先頭に固定し、動的観測（画面/履歴/ユーザー）を末尾へ。直接APIのprefix cachingが使えれば入力費用を下げられる可能性（実測未検証）。
2. **動的入力選択**: 興奮・重要変化・ユーザー発言時はR/D/H（HUD・フル観測・記憶）、静かな雑談時はQ/R。シーン種別で入力を切替える（`DYNAMIC_BATCH_POLICY_REPORT.md`のポリシー候補）。
3. **履歴・記憶の圧縮**: 直近2件+要約1行、記憶は関連度Top1のみ。既存A7の記憶圧縮見積りではH入力の記憶削減余地は2.1%と小さいため、主効果は前段のプロンプト/固定文短縮とキャッシュ。
4. **HUDの数値キー圧縮**: `{{"hp":55,"score":1200,"warning":true}}` 等は短く保ち、自然言語説明を重ねない。
5. **personaラベル修正**: compact入力の `【A】ミナ: ...` が話者名「ミナ」誤用を誘発した例があるため、`【Aの人格(話者IDはA)】...` のように明示（Q2案、未生成・未検証）。
6. **実測**: 直接API承認後、同一プロンプトでinput/cache_hit/tokens実測。OpenCode Goのwall/tokensを直接API値として流用しない。

## 5. 限界
- OpenCode Goのusageはエージェント実行全体（複数ステップ・再試行を含む）の値で、直接APIのリクエスト単位usageではない。cache_readは別集計で、直接APIの割引・ヒット率を保証しない。0-token行は過小計上リスク。
- 本研究のシナリオは合成テキスト観測であり、実画像OCR特徴の圧縮は未検証。実OCR・HUD抽出の圧縮は別途必要。
- 成果物: `stage_a7/results` のA–L、`stage_a7_1/data/deepseek_mr_full.jsonl`, `stage_a7_1/results/prompt_metrics.json`, `results/prompt_row_metrics.csv`
"""
    (STAGE / "INPUT_TOKEN_OPTIMIZATION.md").write_text(md + "\n", encoding="utf-8")

    # ---------- OUTPUT_FORMAT_OPTIMIZATION ----------
    strict_s = {m: by[m]["strict_parse_rate_excluding_empty_output"] for m in methods}
    full_m = [m for m in methods if by[m]["n"] >= 100]
    best_fmt = max(full_m, key=lambda m: strict_s.get(m) or 0)
    best_fmt_small = max([m for m in methods if by[m]["n"] < 100], key=lambda m: strict_s.get(m) or 0)
    md = f"""# OUTPUT_FORMAT_OPTIMIZATION — 出力形式・厳格パース・失敗削減（Stage A7.1）

- 採用中の契約: 出力は **JSONオブジェクトのみ** `{{"lines":[{{"speaker":"A|B","text":"日本語の発言"}}]}}`。コードフェンス・説明・メタ発言なし、最大4発言、singleはAのみ、duoはA/B、キーはspeaker/textのみ、textは空不可・60文字以内。`prompts_a7.parse_output` は**fail-closed**（修復・フェンス剥がしなし）。
- このスキーマはA7/A7.1の全実生成とAndroid候補 `A7DialogueParser` で共通（host JVM一致920/920、A7.1追加行は未移植）。

## 1. 実測結果（方式別）
{table(["method", "n", "strict", "strict(excl empty_output)", "empty_output率", "json_error率", "invalid_speaker", "text_too_long", "too_many_lines", "keys不一致"], [[m, by[m]["n"], pct(by[m]["strict_parse_rate"]), pct(by[m].get("strict_parse_rate_excluding_empty_output")), pct(by[m].get("empty_output_error_rate")), pct(err[m].get("json_error", 0)/by[m]["n"]), err[m].get("invalid_speaker", 0), err[m].get("text_too_long", 0), err[m].get("too_many_lines", 0), err[m].get("extra_or_missing_keys", 0)] for m in methods])}

- **empty_output除外strict率の最良（100シーン方式）**: {best_fmt}（{pct(strict_s[best_fmt])}）。参考としてn=30の{best_fmt_small}は{pct(strict_s[best_fmt_small])}だが小標本。empty_outputは全方式で発生するprovider/ハーネス側の空応答（複数ステップ後returncode=1、イベントerror）で、プロンプト形式だけでは解消しない。
- **json_error**: モデルがJSONの代わりに思考・説明・コードフェンスを返すケース。M/N/O/Pで比較的多い（詳細は結果CSV）。Q/Rは短い指示でも比較的抑えられているが、Qではinvalid_speaker（人格名「ミナ」をspeakerに使用）が発生した。
- **too_many_lines / text_too_long**: 最大4行・60文字上限超過。ルール評価はさらに50文字超・文末句点なしを自然さで減点（パーサは通るが品質が落ちる）。
- 文末OK率・反復flag率・メタ漏れ率は `DEEPSEEK_PROMPT_COMPARISON.md` の品質表を参照。single/duoの話者制約はstrict内では維持（duo両話者率は結果JSONの`duo_both_speakers_rate`）。

## 2. 出力形式の改善案（プロンプト設計）
1. **スキーマと話者IDの明示を入力の先頭と末尾の両方に置く**（長い指示の途中で埋もれさせない）。speakerは人格名ではなく**リテラル `A` / `B`** と明記（Qの「ミナ」誤用対策）。
2. **「JSONオブジェクトのみ。最初の文字は `{{`、最後の文字は `}}`。コードフェンス・説明・前置き禁止」**を明示。M/N/O/Pのprose漏れ対策。
3. **発言数上限と長さ**: 最大4、各50文字以内目安・60文字超禁止、文末は句点/！/？。ユーザー時は1〜2で即答。
4. **singleモードは `speaker` を `A` 固定**、duoは必要な時だけ両話者。パーサの仕様とプロンプトを一致させる。
5. **empty_output対策はプロンプトではなくハーネス側**: 空応答/rc≠0/イベントerrorのみを対象にした限定再試行（コストと遅延は計上）。json_error（モデル非遵守）の無制限再試行はstrict率を不当に上げるため、評価では初回試行を主指標とし、再試行は別集計。直接APIではJSON mode/構造化出力の利用可否を承認後に検証（未検証）。
6. **コードフェンスを許容するパーサ緩和はしない**（A7/A7.1はfail-closedを維持）。緩和する場合は別バージョンとして精度・攻撃耐性を比較。

## 3. 出力トークン・推論トークン
- output平均/中央値・reasoning平均/中央値は `DEEPSEEK_PROMPT_COMPARISON.md` のトークン表を参照。OpenCode Goはreasoning tokensを別フィールドで報告し、outputと合わせて消費される（請求上の扱いは直接APIで未検証）。
- 短い発言（各20〜25文字）はoutput tokensを抑えるが、reasoning tokensがoutputの数倍になる場合があり、**出力形式の短文化だけでは総トークンは比例削減しない**。O（品質最優先）は出力・reasoningとも増える傾向。Q/Rは指示が短くoutputも小さめだが、reasoning/empty再試行の分散が大きい。
- 数値の詳細は `API_COST_OPTIMIZATION.md`。

## 4. 限界・未検証
- ルール評価のstrict/形式指標は実測だが、実際のJSON mode・構造化出力・ストリーミング形式（NDJSON/部分JSON）は未検証。A4のJSON/NDJSON比較は別モデル・別条件の負の結果であり、DeepSeekで再実行していない。
- 失敗分類はOpenCodeイベントのparse_errorに基づく。実providerエラーコード・レート制限・課金の内訳は取得していない（0 calls/$0）。
- 成果物: `stage_a7_1/results/prompt_metrics.json`, `results/prompt_row_metrics.csv`, `stage_a7_1/FAILURE_CASES.json`, `stage_a7/scripts/prompts_a7.py`
"""
    (STAGE / "OUTPUT_FORMAT_OPTIMIZATION.md").write_text(md + "\n", encoding="utf-8")

    # ---------- API_COST_OPTIMIZATION ----------
    # aggregate tokens by method from rows CSV
    crows = []
    for m in methods:
        a = by[m]
        n = a["n"]
        cost_off = a["est_cost_conservative_offpeak_total_usd"]
        cost_peak = a["est_cost_conservative_peak_total_usd"]
        low_off = a["est_cost_low_offpeak_total_usd"]
        crows.append([m, n, a["tokens_input_mean"] * n, a["tokens_output_mean"] * n, a["tokens_reasoning_mean"] * n,
                      a["tokens_total"], num(cost_off, 6), num(cost_peak, 6), num(low_off, 6),
                      num(a["est_cost_conservative_offpeak_per_100_valid_lines_usd"], 6), a["calls_per_100_valid_lines"]])
    # Selected best-quality baseline & cheapest candidates
    # hypothetical monthly/long-session using measured mean tokens per call
    hyp = []
    for label, m in [("品質重視baseline", "D"), ("統合baseline", "H"), ("compact Q", "Q"), ("dynamic R", "R")]:
        if m not in by:
            continue
        a = by[m]
        tok = a["tokens_mean"]
        off = (a["tokens_input_mean"] * 0.15 + (a["tokens_output_mean"] + a["tokens_reasoning_mean"]) * 0.6) / 1e6
        for turns in (30, 180, 540, 5400, 16200):
            hyp.append([label, m, turns, int(tok * turns), num(off * turns, 4)])
    # kind of combined with dynamic policy if available
    pol_p = RES / "dynamic_batch_policy.json"
    pol_line = ""
    if pol_p.exists():
        pj = json.loads(pol_p.read_text(encoding="utf-8"))
        red = pj.get("reductions_vs_always_call", {})
        vals = [f"{k}: calls -{v['calls_reduction_pct']}% / tokens -{v['tokens_reduction_pct']}% / est cost -{v['cost_offpeak_reduction_pct']}%"
                for k, v in red.items() if k.startswith(("H|", "Q|", "R|", "D|")) and "keep_user_extras" not in k]
        pol_line = "\n".join("- " + x for x in vals)
        ps = pj.get("prompt_switch_estimates", {})
        qh = ps.get("Q_vs_H", {})
        pol_line += f"\n- H→Q推定（実測平均）: input {qh.get('input_reduction_pct')}% / total {qh.get('total_token_reduction_pct')}% / 推定cost {qh.get('cost_offpeak_reduction_pct')}% / strict差 {qh.get('strict_rate_delta')}"
    md = f"""# API_COST_OPTIMIZATION — DeepSeek APIコスト最適化（Stage A7.1、推定のみ・実請求$0）

- **実際の有料DeepSeek APIは0 calls / $0**（別途承認まで）。OpenCode Goは既存契約の研究用途で、以下のUSDは公式価格スナップショットに実測トークンを当てた**参考試算**であり、請求額ではない。T3/OpenCode wall timeはAPI速度・課金の実測ではない。
- 価格スナップショット（`stage_a7/API_OPTIMIZATION_REPORT.md`に記録、2026-12-23 JST取得、https://api-docs.deepseek.com/quick_start/pricing）:
  - Off-peak: cache-hit input $0.003/1M、cache-miss input $0.15/1M、output $0.6/1M
  - Peak: cache-hit input $0.006/1M、cache-miss input $0.30/1M、output $1.2/1M
  - 計算式（保守的）: `cost = input*miss + (output+reasoning)*out`（入力全量cache miss、reasoningをoutput扱い）。低め試算はoutputのみで計算。実際のreasoning課金・cache hit率は未検証。
- 計測トークンはOpenCode Go `step_finish`（input+output+reasoning）を全試行（失敗・再試行含む）で集計。cache_readは別集計で費用式に含めない（直接APIのキャッシュ割引を保証しない）。0-token行・複数ステップで過小/過大の両方向の誤差があり得る。

## 1. 方式別の推定コスト（全評価行）
{table(["method", "n", "input合計", "output合計", "reasoning合計", "総tokens(実測)", "cost off-peak USD(保守)", "cost peak USD(保守)", "cost off-peak USD(低め)", "cost/有効100行 off-peak", "calls/有効100行"], crows)}

- 合計（ユニーク評価行）: 実測 {pm['total_tokens_evaluated']:,} tokens。M–Rの追加600行分は台帳の`stage_a7_1_deepseek.full_mr`を参照。pilot/破損pilotのトークンも実測として台帳に計上。
- 補足: ユニーク行は重複を除いた評価用集計。台帳の総計はA7の再試行重複、pilot、破損pilotを含む**全試行**を保守的に計上。

## 2. 長時間セッションの参考試算（3 turns/分仮定、対話生成のみ、シミュレーション）
{table(["区分", "method", "想定コール数", "推定tokens", "推定cost off-peak USD(保守)"], hyp)}
- 時間例: 10分=30コール、1時間=180、3時間=540、月30時間=5400、月90時間=16200。**実時間・実課金・品質は未検証**。
- 品質/費用のトレードオフ: D/H等のフル入力はルールスコアが高いが入力・reasoningが大きい。Q/Rはプロンプト長が短く推定費用は下がるが、strict率・スコア・（未検証の）人間品質を確認せずに単純採用しない。

## 3. 併用できる削減（シミュレーション）
- 動的バッチ/端末ゲート/キュー（`DYNAMIC_BATCH_POLICY_REPORT.md`、実測分布ブートストラップ、N=2000）:
{pol_line if pol_line else "- 詳細は results/dynamic_batch_policy.json"}
- 注意: これらはシミュレーション。特に「1〜2発言指示へのモデル遵守」を費用削減の前提にしていない（プロンプト遵守は実測されていない）。ユーザー余剰保持variantは発話過多・割込みリスクと引き換え。

## 4. コスト設計上の推奨
1. **直接API承認後**に、実usage・cache_hit/miss・reasoning課金・請求で本試算を検証する（現状UNVERIFIED）。それまで$0のまま。
2. 費用優先の候補は **compact入力（Q/R）＋ユーザー/重要イベント優先の動的ゲート/キュー**。ただし人間評価で品質非劣性が確認されるまで製品判断に使わない。
3. 価格は予告なく変更され得る。予算計上は2倍の安全率を確保し、月間コール上限・キャッシュ前提・reasoning上限を別途設定。
4. 品質優先/重要場面はD/H/R、静かな雑談はQ、ユーザー即答は短い入力で即時、の動的切替を候補（要検証）。
5. 計測の穴（0-token行、複数ステップ、cache_read別集計）を埋めるため、直接APIではリクエスト単位のusageを記録する。

## 5. 限界
- 推定は公式価格スナップショット（2026-12-23）とOpenCode Go用量に依存。実請求・実キャッシュヒット・レート制限・reasoningの課金扱いは未検証。
- ルール評価とトークン効率は別軸。安いが品質が低い方式を推奨しない。人間ブラインド評価、独立Judge、Android実機E2Eは未実施（`HUMAN_REVIEW/`, `ANTIGRAVITY_HANDOFF.md`）。
- 成果物: `stage_a7_1/results/prompt_metrics.json`, `results/prompt_row_metrics.csv`, `results/dynamic_batch_policy.json`, `TOKEN_USAGE_LEDGER.json`
"""
    (STAGE / "API_COST_OPTIMIZATION.md").write_text(md + "\n", encoding="utf-8")
    print("A71_PROMPT_REPORTS_BUILT", {"methods": len(methods), "be st": [best_score, best_strict], "new": [best_new_score, best_new_strict]})


if __name__ == "__main__":
    main()
