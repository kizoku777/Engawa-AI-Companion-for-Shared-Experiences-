#!/usr/bin/env python3
"""Generate all Stage A7.2 required deliverables from measured artifacts/simulations."""
from __future__ import annotations
import csv
import json
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RD = ROOT.parent
import a72_core as C

OUT = ROOT
RES = ROOT / "results"


def load(p, fb=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {} if fb is None else fb


def pct(v, digits=1):
    return "-" if v is None else f"{100*float(v):.{digits}f}%"


def fmt(v, digits=2):
    return "-" if v is None else f"{float(v):.{digits}f}"


def fmt_(v, digits=2):
    return "-" if v is None else f"{float(v):.{digits}f}"


def sgn(v, digits=2):
    return "-" if v is None else f"{float(v):+.{digits}f}"


def row_table(headers, rows):
    s = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        s.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(s)


def main():
    F = load(RES / "failure_analysis.json")
    FX = load(RES / "failure_examples.json")
    U = load(RES / "user_response_analysis.json")
    FM = load(RES / "format_analysis.json")
    BS = load(RES / "banter_single_analysis.json")
    RT = load(RES / "retry_analysis.json")
    API = load(RES / "api_cost_simulation.json")
    LS = load(RES / "long_session_a72.json")
    G = load(RES / "gpu" / "gpu_metrics.json")
    GBDT = load(RES / "gpu" / "gbdt_metrics.json")
    AND = load(RES / "android_a72_runtime_parity.json")
    SP = load(RES / "latency_stream_probe.json")
    HM = load(RES / "human_eval_manifest.json")
    gled = load(RD / "GPU_RESOURCE_LEDGER.json")
    tled = load(RD / "TOKEN_USAGE_LEDGER.json")
    rs_root = load(RD / "RESEARCH_STATE.json")
    PRICE = load(ROOT / "data" / "official_pricing_20261223.json")
    user_types_csv = RES / "user_response_by_type.csv"
    a7_tokens = tled.get("stage_a7_deepseek", {}).get("tokens_total", 1653888)
    a72_tokens = tled.get("stage_a7_2_deepseek", {}).get("tokens_total", 389326)
    total_tokens = tled.get("usage", {}).get("total_measured_tokens")
    gpu_used = gled.get("usage", {}).get("total_used_cu")
    gpu_rem = gled.get("usage", {}).get("remaining_cu")
    gpu_bal = gled.get("current_balance", {}).get("balance_cu")
    a72_exp = tled.get("stage_a7_2_deepseek", {})
    labels = F.get("label_counts", {})
    fnames = F.get("label_names", {})

    # ---------- FAILURE_ROOT_CAUSE_REPORT.md ----------
    lab_rows = [[k, fnames.get(k, ""), v, pct(v / max(1, F.get("total_rows", 1)))] for k, v in labels.items()]
    by_mode_fail = []
    for m, d in F.get("label_counts_by_mode", {}).items():
        top = sorted([(k, v["count"]) for k, v in d.items() if k != "n"], key=lambda x: -x[1])[:5]
        by_mode_fail.append([m, d["n"], ", ".join(f"{k}:{c}" for k, c in top)])
    by_method_fail = []
    for m, d in F.get("label_counts_by_method", {}).items():
        top = sorted([(k, v["count"]) for k, v in d.items() if k != "n"], key=lambda x: -x[1])[:4]
        by_method_fail.append([m, d["n"], ", ".join(f"{k}:{c}" for k, c in top)])
    tok = F.get("token_relations", {})
    tok_rows = [[k, v.get("n"), v.get("tokens_total_mean"), v.get("input_mean"), v.get("output_mean"), v.get("reasoning_mean"), v.get("wall_ms_mean")] for k, v in tok.items()]
    retry_pilot = F.get("retry_improvement_pilot_duplicates", {})
    ex_lines = []
    for f, exs in list(FX.items())[:9]:
        for ex in exs[:1]:
            ex_lines.append(f"- {f}（{ex['scenario_id']} {ex['method']} {ex['mode']}）: error=`{ex.get('parse_error')}` / raw=`{str(ex.get('raw_text',''))[:100].replace(chr(10),' ')}` / reasons={ex.get('legacy_reasons')}")
    (OUT / "FAILURE_ROOT_CAUSE_REPORT.md").write_text(f"""# FAILURE_ROOT_CAUSE_REPORT — Stage A7 / A7.2 Phase 1

- 対象: Stage A7実生成920行（100シーン×A〜H=800 + 30シーン×I〜L=120、実DeepSeek OpenCode Go隔離、未来情報なし）。
- 手法: 正規化なしの完全独立再パース（snapshot parser）＋レガシー評価理由の再計算＋F01〜F17多ラベル分類。**形式失敗と会話品質を分離**し、評価ヒューリスティックの誤判定候補F16を別立て。
- 成果物: `FAILURE_TAXONOMY.csv`（920行×F01-F17）、`RECOVERABLE_FAILURES.csv`、`results/failure_analysis.json`、`results/failure_examples.json`。
- 元のstrict集計: {F.get('strict_parse_rows')}/{F.get('total_rows')} = **{pct(F.get('strict_parse_rate'))}**。parse/format失敗 {F.get('parse_failure_rows')}行、strict行のうち品質系フラグあり {F.get('quality_flagged_rows_strict_only')}行、両方 {F.get('parse_and_quality_both_flagged')}行。評価器の記録はルール検証のみ（人間/独立Judgeではない）。

## 1. 多ラベル原因分類（F01〜F17）
{row_table(["code", "原因", "件数", "全行比"], lab_rows)}

### 原因レイヤーの分離（6区分）
1. **OpenCode Go/エージェント実行環境**: 空出力156（F03）＋タイムアウト5（F04、最終unique；生rawのパイロット再試行前は12）＋harness/メタ残渣26（F05）＋スキーマ外1（F17）。プロンプト・モデル能力と別に、CLI/セッション/負荷起因を含む。実行中に並行エージェント負荷で空出力が増えたことはA7.2の実測でも観測（U 61行でstrict 60.7%、format 48行でraw strict 62.5〜75.0%）。**形式成功率を会話品質低下として一括解釈しない**。
2. **モデル出力構造/形式**: JSON外テキスト・コードフェンス80（F02：完全な正しいJSONオブジェクトが埋め込まれていたもの）、JSON構文/スキーマ不一致37（F01）、話者ID誤り1（F06）、発言数不正1（F07）、その他スキーマ1（F17）。F02の80件は**非破壊的な外側JSON抽出**で復元可能と判定（raw strictには加算せず別集計）。
3. **プロンプト**: ユーザー応答漏れ270（F08）・不適切な優先/割込み25（F14）・画面不一致340（F09）・反復0（F11）・AI口調0（F12）等。ただしF08/F09は評価器側の分母・keyword過敏の影響が大きく、F16候補162行。プロンプト単独原因と断定しない。
4. **評価ルール側**: F16候補 **{F.get('f16_strict_rows')} strict行**（ユーザー判定誤差124、画面判定誤差62、句読点誤差0）。F09の340件中62件はrefined groundingで接地と判定。詳細は `EVALUATOR_FALSE_POSITIVE_REPORT.md`。
5. **会話品質（ヒューリスティック）**: 記憶捏造疑い76（F10：過去発言claimがmemory/historyと不一致、ルール代理）、論理不整合疑い1（F13：未来断定語/役割漏れ）、反復0、人格崩壊0。F10はルール検出能が低く、人間/LLM Judgeで再確認が必要。
6. **パーサ**: 本A7パーサはfail-closedで、コードフェンス除去・修復をしていない。A7.2 Android候補で曖昧な自動修復を排除し、非破壊抽出を別指標化した。パーサ自体のバグによる偽失敗はsnapshot再計算との不一致0で確認（`stored_strict_vs_canonical_mismatches={F.get('stored_strict_vs_canonical_mismatches')}`）。

## 2. 方式別・モード別の分布（上位ラベル）
{row_table(["mode", "n", "top labels"], by_mode_fail)}
{row_table(["method", "n", "top labels"], by_method_fail)}

## 3. トークン・時間との関係（実測）
{row_table(["group", "n", "tokens_total_mean", "input_mean", "output_mean", "reasoning_mean", "wall_mean_ms"], tok_rows)}
- 空出力/JSON失敗でも入出力トークンは消費される（無駄コスト）。形式・再試行の削減はAPI節約研究の主要因。
- タイムアウトだけでなく「出力なし終了」が最多で、CLI/エージェント実行の安定性が形式成功率の上限を押し下げている。

## 4. 再試行による改善（実測）
- **A7パイロット内の重複再試行**: 生raw 841行−unique800=41行の重複（同一scenario/method）。うち failure→success **{retry_pilot.get('converted_fail_to_success')}件**、success→failure {retry_pilot.get('converted_success_to_fail')}件、不変 {retry_pilot.get('unchanged')}件、再試行消費 {retry_pilot.get('retry_tokens_spent')} tokens。**1回再試行で約63%の失敗が成功へ転換**（主にempty/json_errorの揺らぎ）。
- **A7.2 再試行実験**: 失敗H 16件を同一プロンプトで再実行 → 成功 **{RT.get('success_count')}/16 ({pct(RT.get('success_rate'))})**、空出力{RT.get('empty_outputs')}、timeout {RT.get('timeouts')}、消費 {RT.get('tokens_spent_on_retry')} tokens。成功転換 {len(RT.get('converted_rows', []))}件（{', '.join(RT.get('converted_rows', []))}）。
- 再試行は有効だが成功率100%ではない。形式を安定化した上で「失敗時のみ最大1回再試行」が現実的。空出力は再試行でも残るため、まず実行環境/入力長/負荷対策と形式変更が必要。

## 5. 回復可能失敗（非破壊のみ）
- 埋め込み完全JSON抽出可能: **{F.get('recoverable_non_destructive_count')}/{F.get('parse_failure_rows')} parse失敗 ({pct(F.get('recoverable_non_destructive_rate_of_parse_failures'))})**。raw strictは70.0%のまま、正規化後strict（別枠）は+{F.get('recoverable_non_destructive_count')}行相当。壊れたJSON・途中打ち切りは修復せず再試行対象。詳細 `RECOVERABLE_FAILURES.csv`。
- 回復手法は「コードフェンス/前置き/後置きを外し、完全なJSONオブジェクト1つが厳格スキーマを満たす場合のみ」。誤修復0（仕様上、修復した文を表示しない）。

## 6. 代表例（raw抜粋）
{chr(10).join(ex_lines)}

## 7. 結論と次の改善
- 450件の「失敗」は会話の質だけの問題ではない。**形式/環境/評価器/品質を分離**すると、主因は (a) 空出力・CLI/セッション不安定、(b) JSON外テキスト・形式、(c) ユーザー応答・画面接地の評価ヒューリスティック過敏とプロンプト、である。
- 形式成功率を99.5%へ上げるには、形式変更（行形式・出力トークン削減、非破壊抽出、Android増分パーサ）と「失敗時1回再試行」の併用、可能なら直接APIでのstreaming/usage実測が必要（未承認のため未実施）。92〜95%程度までは組み合わせで狙えるが、現時点の実測rawは最大75%で目標未達を明記。
- 会話品質はF16を除いた独立Judge/人間評価で再測定する。F10（記憶捏造疑い）はルールでは76件と過剰検出気味で、プロンプトでの記憶ID明示やLLM Judge導入が次の課題。
""", encoding="utf-8")

    # ---------- EVALUATOR_FALSE_POSITIVE_REPORT.md ----------
    fp = F.get("f16_fp_breakdown", {})
    (OUT / "EVALUATOR_FALSE_POSITIVE_REPORT.md").write_text(f"""# EVALUATOR_FALSE_POSITIVE_REPORT — Stage A7 / A7.2

- 目的: Stage A7ルール評価の分母・分子・判定方法を再監査し、形式失敗と評価器誤判定候補を切り分ける。
- 監査結果: 旧レポートの「ユーザー応答率55.9%」は**duoモードかつstrict成功行のみ**の数値であった。全user発言行480行では旧ルール **{pct(U.get('a7_existing_all', {}).get('legacy_reply_rate'))}**、strict成功行のみ**{pct(U.get('a7_existing_all', {}).get('legacy_reply_rate_strict_only'))}**、refined判定strictのみ**{pct(U.get('a7_existing_all', {}).get('refined_reply_rate_strict_only'))}**。分母の混同が「55.9%問題」の一因。
- 旧ルールの構造: 1行目の2gram重複>=0.15 または stop文字除外compact>=0.4 または「？」を含む または 固定7語で始まる、を応答とみなす。分母はuser_present全行（発言種別・strict/form/空出力を区別しない）。ユーザー発言種別15種を区別していない。
- refined判定（`scripts/a72_core.py`）: 15種（P0停止/P1明示質問・呼びかけ・訂正/P2感想・驚き・不満・相槌・笑い・意図/P5誤認識/P6 ambient）に分類し、P0/P1は1文目/先頭2文の直接応答形状、P2は反応/継続、ambientは応答を強制しない。それでも決定論的ヒューリスティックであり人間/LLM Judgeの代替ではない。

## 誤判定候補（F16）集計
- strict行のF16候補: **{F.get('f16_strict_rows')}** 行（全920中の候補、重複あり）
- 内訳: ユーザー応答の旧miss→refined hit **{fp.get('user_reply_fp_suspect')}**、画面接地の旧miss→refined hit **{fp.get('screen_fp_suspect')}**、文末句読点のみ誤判定 **{fp.get('punctuation_fp_suspect')}**。
- 旧ユーザー判定（user行のみ）: 480行中 legacy hit {pct(U.get('a7_existing_all', {}).get('legacy_reply_rate'))} → refined hit {pct(U.get('a7_existing_all', {}).get('refined_reply_rate'))}（strict内 60.9%→96.8%）。legacy miss→refined hit {U.get('a7_existing_all', {}).get('legacy_miss_refined_hit')}行（{pct(U.get('a7_existing_all', {}).get('legacy_miss_refined_hit_rate'))}）。例: 省略後の応答が内容一致していても2gramしきい値に届かない、相槌/感想に語彙一致がない等。
- 旧画面判定: F09 340件のうち62件は observation/recent_change/HUD/history の内容文字2gram以上で接地と判定可能（ただし「接地」の真の意味的妥当性は未検証）。
- 文末判定: 短い相槌・感嘆（「えっ」「うん」等）を句点なしで失敗にしないようrefinedは自然終尾/4文字以下を許容。strict行での誤判定候補は0（旧評価のincompleteは主にparse失敗行に付随）。

## 旧ルールの具体例（legacy miss → refined hit）
""" + "\n".join(f"- {e['scenario_id']} {e['method']} {e['mode']} user=`{e['user_utterance']}` → {' / '.join(e['texts'][:2])}" for e in U.get("examples_legacy_miss_refined_hit", [])[:8]) + f"""

## 旧ルールのP1取りこぼし例（refinedでも1文目未応答）
""" + "\n".join(f"- {e['scenario_id']} {e['method']} {e['mode']} [{e.get('question_subtype')}] user=`{e['user_utterance']}` → {' / '.join(e['texts'][:2])}" for e in U.get("examples_p1_misses", [])[:6]) + f"""

## 注意と推奨
- **F16は「ルール誤判定の疑い」であり真の正解ではない**。F08/F09の数値をそのまま会話品質KPIに使わない。
- 今後の評価は (1) 分母（全行 vs strict vs 種別）、(2) 形式成功率、(3) P0/P1応答、(4) P2自然会話、(5) 人手ブレンド評価を分離して報告する。
- refined判定はA7.2の `USER_RESPONSE_REPORT.md` と `NATURAL_DIALOGUE`/`BANTER_QUALITY_REPORT.md` で使用。人間/独立Judgeの結果が出たら本レポートの誤判定候補を照合する。
""", encoding="utf-8")

    # ---------- USER_RESPONSE_REPORT.md ----------
    a7all = U.get("a7_existing_all", {}); p1 = U.get("a7_existing_p1_direct", {})
    uall = U.get("new_u_overall", {}); uex = U.get("new_u_existing52", {}); ucrit = U.get("new_u_critical9", {})
    up1 = U.get("new_u_existing52_p1", {}); up2 = U.get("new_u_existing52_p2", {})
    type_rows = []
    for t, s in sorted(U.get("a7_existing_by_type", {}).items()):
        type_rows.append([t, C.PRIORITY_BY_TYPE.get(t, ""), s["n"], pct(s["legacy_reply_rate"]), pct(s["refined_reply_rate"]), pct(s["strict_parse_rate"]), pct(s["refined_reply_rate_strict_only"])])
    u_type_rows = []
    for t, s in sorted(U.get("new_u_by_type", {}).items()):
        u_type_rows.append([t, C.PRIORITY_BY_TYPE.get(t, ""), s["n"], pct(s["strict_parse_rate"]), pct(s["refined_reply_rate"]), pct(s["refined_reply_rate_strict_only"])])
    arb = U.get("arbiter_controlled_cases", {})
    crit_rows = []
    for x in U.get("new_u_critical_details", []):
        crit_rows.append([x["scenario_id"], x["user_type"], x["priority"], pct(1 if x["strict_parse"] else 0), x["line_count"], " / ".join(x["texts"])[:80] or "(parse fail)"])
    (OUT / "USER_RESPONSE_REPORT.md").write_text(f"""# USER_RESPONSE_REPORT — Stage A7.2 Phase 2

## 1. 分母・分子・判定方法の再確認（A7実測480 user行）
- 旧レポート55.9%の正体: **duoモード×strict成功行のみ**のlegacy buyer rate（分母177行）。全user発言行（480行）のlegacy rateは **{pct(a7all.get('legacy_reply_rate'))}**、strict成功行のみlegacy **{pct(a7all.get('legacy_reply_rate_strict_only'))}**（n={a7all.get('strict_n')}）。
- refined（15種別・優先度対応の決定論的検証）: 全行 **{pct(a7all.get('refined_reply_rate'))}**、strictのみ **{pct(a7all.get('refined_reply_rate_strict_only'))}**、duo strict **{pct(a7all.get('duo_strict_refined_reply_rate'))}**。旧miss→refined hit {a7all.get('legacy_miss_refined_hit')}行（{pct(a7all.get('legacy_miss_refined_hit_rate'))}）。**分母と種別を区別しないと応答率は誤って低く/高く見える**。
- P1明示質問・呼びかけ・訂正（320行）: legacy全行 {pct(p1.get('legacy_reply_rate'))} / strictのみlegacy {pct(p1.get('legacy_reply_rate_strict_only'))} / strictのみrefined **{pct(p1.get('refined_reply_rate_strict_only'))}** / 全行refined {pct(p1.get('refined_reply_rate'))}。形式失敗が全体応答率を押し下げている。
- ユーザー発言15種のうちA7既存シナリオは direct_question / call / correction / topic_change / impression / surprise / dissatisfaction / short_backchannel / laugh / user_intent 等を含むが、**停止要求・他人会話・ゲーム音声・動画台詞・誤認識は含まれない**（新規critical 9件で補完）。

### A7既存 user行: 種別別
{row_table(["user_type", "priority", "n", "legacy全部", "refined全部", "strict率", "refined strict内"], type_rows)}

## 2. 優先度ポリシー（実装候補）
- P0 停止・取消・拒否: prefetch即キャンセル、1文了解、会話停止（deadline 100ms）。
- P1 明示的質問・呼びかけ・訂正: prefetchキャンセル、1文目で直接応答、最大2文、キャラ掛け合いを回答より先に置かない（deadline 100ms）。
- P2 ユーザー参加（感想・驚き・不満・相槌・笑い・意図・話題変更）: 会話の中心へ移動、自然反応（強制回答しない）、最大2文。
- P3 重要な画面変化 / P4 キャラ同士の掛け合い / P5 通常自発 / P6 軽い相槌・非言語。
- ambient（他人会話・ゲーム内音声・動画台詞）は**ユーザーターンとして扱わず応答しない**。誤認識はclarifyのみで捏造回答しない。
- 実装: `scripts/a72_user_arbiter.py`（Python候補）、`android/src/dev/muse/research/dialogue/A72UserArbiter.java`（Android候補）。ユニットテスト10/10 PASS、制御ケース45件で分類45/45・決定45/45一致（host検証、実機未実施）。

## 3. A7.2 実DeepSeek生成 U_user_priority（61行: 既存52 user + 新規critical 9）
- 入力: 全52既存userシーンに、停止2・訂正1・呼びかけ1・他人会話1・ゲーム音声1・動画台詞1・誤認識1・笑い1の9ケースを追加。隔離OpenCode Go実生成、61行・{a72_exp.get('experiments', {}).get('deepseek_user_priority.jsonl', {}).get('tokens_total', '-')} tokens。
- 実測: strict parse **{pct(uall.get('strict_parse_rate'))}**、refined応答（strict内） **{pct(uall.get('refined_reply_rate_strict_only'))}**（duo strict {pct(uall.get('duo_strict_refined_reply_rate'))}）、全行refined {pct(uall.get('refined_reply_rate'))}（parse失敗24件が低下要因）。
- 既存52シーン: strict {pct(uex.get('strict_parse_rate'))} / strict内refined {pct(uex.get('refined_reply_rate_strict_only'))} / 全行refined {pct(uex.get('refined_reply_rate'))}。P1明示質問: strict内refined **{pct(up1.get('refined_reply_rate_strict_only'))}**（全行 {pct(up1.get('refined_reply_rate'))}）、P2参加: strict内refined {pct(up2.get('refined_reply_rate_strict_only'))}。
- 新規critical 9: strict {pct(ucrit.get('strict_parse_rate'))} / strict内refined {pct(ucrit.get('refined_reply_rate_strict_only'))}。停止要求は **{U.get('new_u_stop_ack_count')}/{U.get('new_u_stop_n')}** で了解応答（strict内）。呼びかけ応答あり。ambient 3件はアービターが生成前抑制する設計（生成した場合の出力は評価対象外だが、誤ってユーザー扱いしないことを優先度テストで確認）。
- 既存A7の同一52シーン（全方式A-H）: strict率 {pct(U.get('a7_existing_all', {}).get('strict_parse_rate'))}、refined strict内 {pct(a7all.get('refined_reply_rate_strict_only'))}。Uプロンプト単独では形式失敗のため全行応答率が伸びず、**strict内応答は97%前後でほぼ同等〜僅増**。目標「明示質問応答98%以上」は**全行では未達**、strict内P1 95〜97%で未達。
- 次の改善仮説: Uプロンプト × 行形式（pipe/stream_end/ndjson）＋失敗時1回再試行＋単一話者/短答ガードで、形式失敗と応答漏れを同時に減らす。停止要求は現状2/2成功を維持。ambientは端末ArbiterでAPI呼び出し自体を抑制。

### 新U 種別別
{row_table(["user_type", "priority", "n", "strict率", "refined全部", "refined strict内"], u_type_rows)}

### 新規critical 9件の出力
{row_table(["id", "type", "priority", "strict", "lines", "text (抜粋)"], crit_rows)}

## 4. 限界
- refined応答判定は決定論的ヒューリスティックで、人間の意図理解・文脈判断の正解ではない。人間/独立Judgeは未実施（UNVALIDATED）。
- 「応答率」を報告する際は必ず分母（全行/strict/対象種別）を明記する。旧55.9%をそのまま全体応答率として引用しない。
""", encoding="utf-8")

    # ---------- OUTPUT_STABILITY_REPORT.md ----------
    frows = []
    for fmt, a in FM.get("formats", {}).items():
        frows.append([fmt, a["n"], pct(a["raw_strict_rate"]), pct(a["normalized_strict_rate"]), fmt_(a["normalization_gain"]), fmt_(a["mean_lines_raw"]), fmt_(a["tokens_output_mean"], 1), fmt_(a["output_tokens_per_valid_line_raw"], 1), pct(a["timeout_rate"]), pct(a["empty_output_rate"]), str(a["parse_error_counts"])[:100]])
    stream_rows = []
    for r in SP.get("rows", []):
        stream_rows.append([r["scenario_id"], r["method"], r["format"], r["wall_ms"], r["first_json_event_ms"], r["first_text_event_ms"], r["last_event_ms"], r["event_count"]])
    target_best = max(FM.get("formats", {}).items(), key=lambda kv: kv[1]["raw_strict_rate"]) if FM.get("formats") else ("-", {})
    (OUT / "OUTPUT_STABILITY_REPORT.md").write_text(f"""# OUTPUT_STABILITY_REPORT — Stage A7.2 Phase 3

- 目的: 実DeepSeek出力形式の生成功率・非破壊正規化後成功率・有効発言取得・出力トークン・途中到着時の利用可能性を比較。対象は8シーン（single4/duo4、ジャンル・ユーザー有無を分散）×6形式=48実生成（OpenCode Go隔離、同一ベースG指示、形式のみ変更）。A7 920行のJSON full（70.0% strict）も参考値。
- 注意: 形式成功率と日本語の自然さ・会話品質は別評価。短い相槌に句点がないことを形式失敗にしない。**99.5%目標は今回のraw実測では未達**。固定台本・直接APIは使用していない。

## 形式別 実測
{row_table(["format", "n", "raw strict", "normalized", "正規化gain", "mean valid lines", "output tok平均", "output tok/有効行", "timeout", "空出力", "parse error内訳"], frows)}

- raw strict 最大: **{target_best[0]} = {pct(target_best[1].get('raw_strict_rate'))}**（8件中6件）。全形式で空出力または形式逸脱が発生し、99.5%には遠い。
- 2回試行の独立仮定推定 `1-(1-p)^2`: {', '.join(f"{fmt}={pct(a['estimated_2try_success_if_independent'])}" for fmt, a in FM.get('formats', {}).items())}。最大でも約94%で、確率推定にすぎないが**1回再試行だけでは99.5%に届かない**。空出力の根本原因（CLI/エージェント/負荷）対策と形式+リトライ+場合により3回上限が必要。
- **非破壊正規化**: JSON fullのみ1件回復（75%→87.5%）。行形式は正常出力なら既にstrict、失敗は空出力/行形式違反で正規化対象外。壊れたJSON・途中出力の強制修復は行わず、誤修復0。
- **出力トークン削減効果（実測）**: 有効発言あたりoutput tokensは JSON full {fmt_(FM.get('formats', {}).get('json_full', {}).get('output_tokens_per_valid_line_raw'), 1)} に対し、quote {fmt_(FM.get('formats', {}).get('quote', {}).get('output_tokens_per_valid_line_raw'), 1)}、ndjson {fmt_(FM.get('formats', {}).get('ndjson', {}).get('output_tokens_per_valid_line_raw'), 1)}、stream_end {fmt_(FM.get('formats', {}).get('stream_end', {}).get('output_tokens_per_valid_line_raw'), 1)}、pipe {fmt_(FM.get('formats', {}).get('pipe', {}).get('output_tokens_per_valid_line_raw'), 1)}、json_compact {fmt_(FM.get('formats', {}).get('json_compact', {}).get('output_tokens_per_valid_line_raw'), 1)}。メタ・括弧・キー反復の削減が効く。発言の自然さは別途人間評価が必要。
- **途中到着**: 行形式（ndjson/pipe/quote/stream_end）は改行単位で完全発言のみを順次パース可能（増分パーサでpartial未表示をテスト、Android候補 `A72IncrementalParser` も45/45制御ケース・増分テストPASS）。JSON full/compactの素朴パーサは全体到着まで1発言も確定できない。ただしOpenCode CLIのイベント到着実測（下記）ではテキストが終盤にまとめて来ており、真のTTFT/部分到着は**直接API Streamingでしか検証できない（未承認）**。
- `results/format_analysis.json`, `format_by_format.csv` に全数値。

## CLIイベント到着プローブ（参考・T3/OpenCode、直接API TTFTではない）
- 4コール（2シーン×pipe/json_full）をstdout行で時刻計測。OpenCode CLI `--format json` のテキストイベントは最初のJSONイベント到着より遅く、pipeで約15.7〜16.3秒、json_fullで約30.3秒またはnull（イベント構造差）。wall 18.6〜32.0秒。
{row_table(["scenario", "method", "format", "wall ms", "first JSON event ms", "first text event ms", "last event ms", "events"], stream_rows)}
- この結果はCLI起動・エージェント実行・セッションを含み、モデルのtoken stream速度ではない。直接APIのTTFT/first-utterance/fullは adapter で計測準備済みだが**0 calls/$0でUNVERIFIED**。

## 推奨と次の実験
- 候補形式: `pipe`/`quote`/`ndjson`系は出力トークンが少なくAndroid増分表示と相性が良いが、raw strictは75%前後。まず **jsonフル/行形式のどちらでも「空出力対策のプロンプト先頭固定＋失敗1回再試行＋CLI負荷低減」** を反復し、形式成功率と発言あたりトークンの両方を再測定する。
- 形式パターンごとに出力品質（自然さ）が変わらないか人間評価UI/独立Judgeで確認し、見た目が変わらないpipe/quoteを第一候補にする。JSON fullは互換性が高いがトークンが約2.5〜3.5倍。
""", encoding="utf-8")

    # ---------- BANTER_QUALITY_REPORT.md ----------
    a7b = BS.get("a7_duo_by_method", {})
    b_rows = [[m, s.get("n"), f"{pct(s.get('strict_rate'))} ({s.get('strict_n')}/{s.get('n')})", f"{fmt_(s.get('banter_chemistry_proxy_100'), 1)} [{s.get('banter_proxy_n')}/{s.get('duo_strict_n')}]", pct(s.get("both_speaker_rate_duo")), fmt_(s.get("lexical_cue_or_overlap_rate"), 3), fmt_(s.get("cue_only_rate"), 3), fmt_(s.get("overlap_only_rate"), 3), fmt_(s.get("agreement_or_paraphrase_rate"), 3), pct(s.get("humor_marker_rate")), pct(s.get("tease_marker_rate")), pct(s.get("disagree_marker_rate")), pct(s.get("assistant_or_explain_rate"))] for m, s in a7b.items()]
    nb = BS.get("new_banter_T1_T2", {})
    nbb_rows = [[m, s.get("n"), f"{pct(s.get('strict_rate'))} ({s.get('strict_n')}/{s.get('n')})", f"{fmt_(s.get('banter_chemistry_proxy_100'), 1)} [{s.get('banter_proxy_n')}/{s.get('duo_strict_n')}]", fmt_(s.get("lexical_cue_or_overlap_rate"), 3), fmt_(s.get("cue_only_rate"), 3), fmt_(s.get("overlap_only_rate"), 3), fmt_(s.get("agreement_or_paraphrase_rate"), 3), pct(s.get("humor_marker_rate")), pct(s.get("tease_marker_rate"))] for m, s in nb.items()]
    base_b = BS.get("a7_banter_subset_A_H_methods", {})
    base_b12 = BS.get("a7_banter_subset_all12_methods_explicit", {})
    bd = BS.get("new_vs_A_H_baseline", {})
    decomp = BS.get("lexical_cue_and_speaker_decomposition_all_a7_duo_strict", {})
    ex_b = []
    for e in BS.get("new_banter_examples", [])[:6]:
        ex_b.append(f"- {e['scenario_id']} {e['method']} [{e['genre']}] user={e.get('user_utterance') or 'なし'}: {' / '.join(e['lines'])}")
    (OUT / "BANTER_QUALITY_REPORT.md").write_text(f"""# BANTER_QUALITY_REPORT — Stage A7.2 Phase 4

- 評価対象: A7実920行のduo部分（参考、全列duo-only分母）＋A7.2新プロンプトT1/T2（12 duoシーン×2方式=24実DeepSeek生成）。
- **評価は決定論的ヒューリスティック代理**（語彙手がかり/文字bigram重複・同意/言い換え率・ユーモア/からかい/不同意語彙・話者交代・簡潔さ・AI説明口調）。人間の面白さ・掛け合いの質の評価ではなく（未実施）、**意味的反応の判定でもない**。
- 修正注記（G19 scope-3監査F1-F5反映）: (1) ベースライン`A7_A-H`は厳密に方式A-Hのみ（n=96）。全12方式は`A7_all12_I-L_included`として別掲（n={base_b12.get('n')}）。(2) 本表の全列はduo strict行のみの分母。strictは全試行分母（strict_n/n）を併記。(3) 旧「前発言への反応率」は語彙手がかり+重複の表層指標へ改名・分解（意味的反応ではない）。(4) `adjacent_change_rate`は真の話者交代のみを数える。(5) `banter_chemistry_proxy_100`はstrict-conditionalで、両話者存在による25点固定フロアを含む（可変域0-75）。

## A7方式別（duo-only strictベース、proxy/100）
{row_table(["method", "n", "strict all (n/N)", "banter proxy [proxy n/strict]", "both speakers", "lex cue/overlap", "cue-only", "overlap-only", "agree/paraphrase", "humor", "tease", "disagree", "assistant/explain"], b_rows)}
- A7最良proxy: **K = {fmt_(a7b.get('K', {}).get('banter_chemistry_proxy_100'), 1)}**（続いて {', '.join(f"{m}={fmt_(a7b[m].get('banter_chemistry_proxy_100'),1)}" for m in sorted(a7b, key=lambda m: -(a7b[m].get('banter_chemistry_proxy_100') or 0))[:4])}）。D/G/E等はstricterだが、同意・言い換え・説明口調の率はリサーチ課題として残る。
- 指標の解釈注意: 高proxyでも「面白い」保証はない。語彙手がかり・重複は表層代理で、文脈のユーモア・伏線回収・関係性は捉えきれない。全A7 duo-strict {decomp.get('duo_strict_rows')}行・{decomp.get('total_transitions')}隣接遷移の内訳は cue-only {decomp.get('cue_only')} / overlap-only {decomp.get('overlap_only')} / both {decomp.get('both')} / neither {decomp.get('neither')}。lexical cue-involved {decomp.get('lexical_cue_involved')}、overlap-involved {decomp.get('overlap_involved')}であり、旧「反応率」はほぼ語彙部分一致である。真の話者交代は {decomp.get('speaker_changes')}/{decomp.get('total_transitions')}（{pct(decomp.get('speaker_change_rate'))}、同一話者隣接{decomp.get('same_speaker_adjacent')}件）。

## A7.2 新プロンプト（12 duoシーン、同一シーン比較）
{row_table(["method", "n", "strict all (n/N)", "banter proxy [proxy n/strict]", "lex cue/overlap", "cue-only", "overlap-only", "agree/paraphrase", "humor", "tease"], nbb_rows)}
- 同一12シーンのA7既存ベースライン（**A-Hのみ、n={base_b.get('n')}**、strict {pct(base_b.get('strict_rate'))} ({base_b.get('strict_n')}/{base_b.get('n')})）: proxy {fmt_(base_b.get('banter_chemistry_proxy_100'), 2)}、lexical cue/overlap {fmt_(base_b.get('lexical_cue_or_overlap_rate'), 3)}、agree/paraphrase {fmt_(base_b.get('agreement_or_paraphrase_rate'), 3)}。参考・全12方式明示（n={base_b12.get('n')}）proxy {fmt_(base_b12.get('banter_chemistry_proxy_100'), 2)}。
- T2（長時間バラエティ）proxy {fmt_(nb.get('T2_long_session_variety', {}).get('banter_chemistry_proxy_100'), 1)} はA-Hベースライン比 **{sgn(bd.get('T2_long_session_variety', {}).get('proxy_delta_vs_A_H'))}**、T1 {fmt_(nb.get('T1_banter_chemistry', {}).get('banter_chemistry_proxy_100'), 1)} は **{sgn(bd.get('T1_banter_chemistry', {}).get('proxy_delta_vs_A_H'))}**。**小規模n=12（proxy分母はstrict {nb.get('T1_banter_chemistry', {}).get('banter_proxy_n', '-')}/{nb.get('T1_banter_chemistry', {}).get('n')}・{nb.get('T2_long_session_variety', {}).get('banter_proxy_n', '-')}/{nb.get('T2_long_session_variety', {}).get('n')}）・ヒューリスティックのため改善確定ではない**。全試行strict率は両方{pct(nb.get('T1_banter_chemistry', {}).get('strict_rate'))}（10/12、空出力/形式失敗4件）で、A7平均と同程度。
- 実例（T1/T2 actual outputs）:
{chr(10).join(ex_b) if ex_b else '- （新生成なし）'}
- 観察: 新プロンプトは同意/言い換えを減らし、表層の語彙手がかり/重複（意味的反応ではない）を増やす方向に働いたが、proxy差は小さく、strict失敗（4/12）と空出力が残る。**面白さ・自然さの向上を主張しない**。人間評価UI（60ペア中30 duo）で選好・自由記述を収集してから採否を判断する。
- 次の候補: (a) T2の反復回避+ユーザー優先を統合した行形式プロンプト、(b) ペア発話の典型（ボケ→ツッコミ→短い余韻）を明示しつつ毎回パターン化しない制約、(c) 画面変化と関係性記憶の参照を1回に最大1つ、(d) 失敗時再試行と空出力対策。既存A-L・T1/T2との重複を避け、新規仮説のみ追加検証する。
""", encoding="utf-8")

    # ---------- SINGLE_CHARACTER_REPORT.md ----------
    a7s = BS.get("a7_single_by_method", {})
    single_rows = [[m, s.get("n"), f"{pct(s.get('strict_rate'))} ({s.get('strict_n')}/{s.get('n')})", f"{fmt_(s.get('single_companion_proxy_100'), 1)} [{s.get('single_proxy_n')}/{s.get('strict_n')}]", fmt_(s.get("single_companion_proxy_core_75"), 1), pct(s.get("all_A_rate_single")), pct(s.get("multi_line_rate")), fmt_(s.get("question_end_rate"), 3), pct(s.get("assistant_or_explain_rate")), fmt_(s.get("mean_chars"), 1)] for m, s in a7s.items()]
    ns = BS.get("new_single_S1", {})
    base_s = BS.get("a7_single_subset_A_H_methods", {})
    base_s12 = BS.get("a7_single_subset_all12_methods_explicit", {})
    sd = BS.get("new_vs_A_H_baseline", {})
    so = BS.get("a7_single_overall_all_methods", {})
    s_ex = []
    for e in BS.get("new_single_examples", [])[:6]:
        s_ex.append(f"- {e['scenario_id']} {e['method']} [{e['genre']}] user={e.get('user_utterance') or 'なし'}: {' / '.join(e['lines'])}")
    (OUT / "SINGLE_CHARACTER_REPORT.md").write_text(f"""# SINGLE_CHARACTER_REPORT — Stage A7.2 Phase 5

- 対象: 1人モード（話者Aのみ、架空B禁止）。A7実920行のsingle部分 + A7.2新プロンプトS1（12 singleシーン×1方式=12実生成）。
- 指標は決定論的代理（Aのみ、複数行、ユーザーへの呼びかけ/反応、AI説明口調なし、短文、質問偏り回避、単独発話らしさ）。**人間評価・独立Judgeではなく、自然さの尺度ではない**。
- 修正注記（G19 scope-3監査F2/F5反映）: 本表の全列は **single-only strict行の分母**（n=全試行数、strict=strict_n/n）。`single_companion_proxy_100`は**strict-conditionalな形式/パース/呼びかけproxy**であり、全試行strict率を必ず併記する。単一モードではパーサが話者Aのみを許すため`all_A`は25点固定（パーサ保証、全A7 single strict {so.get('all_A_count')}/{so.get('strict_n')}）で、これを除いた`core_75`（0-75）も併記する。A7全体のsingle strict proxyはmedian {fmt_(so.get('single_proxy_median_100'), 1)} / mean {fmt_(so.get('single_proxy_mean_100'), 2)}（n={so.get('single_proxy_n')}）。

## A7方式別（single-only strictベース、proxy/100）
{row_table(["method", "n", "strict all (n/N)", "single proxy [proxy n/strict]", "core 75", "all_A (parser-guaranteed)", "multi-line", "question-end", "assistant/explain", "mean chars"], single_rows)}
- A7最良single proxy: **B = {fmt_(a7s.get('B', {}).get('single_companion_proxy_100'), 1)}**（参考: 既存Bは短文指示）。ただしproxyは単純な短文・A固定（all_A 25点パーサ保証）で高く出やすく、面白さ・自然さの尺度ではない。
- S1新プロンプト（12シーン）:
{row_table(["method", "n", "strict all (n/N)", "single proxy [proxy n/strict]", "core 75", "all_A", "multi-line", "question-end", "assistant/explain"], [[m, s.get("n"), f"{pct(s.get('strict_rate'))} ({s.get('strict_n')}/{s.get('n')})", f"{fmt_(s.get('single_companion_proxy_100'), 1)} [{s.get('single_proxy_n')}/{s.get('strict_n')}]", fmt_(s.get("single_companion_proxy_core_75"), 1), pct(s.get("all_A_rate_single")), pct(s.get("multi_line_rate")), fmt_(s.get("question_end_rate"), 3), pct(s.get("assistant_or_explain_rate"))] for m, s in ns.items()])}
- 同一12シーンのA7既存ベースライン（**`A7_A-H`、A-Hのみ、n={base_s.get('n')}**、strict {pct(base_s.get('strict_rate'))} ({base_s.get('strict_n')}/{base_s.get('n')})）: strict-conditional proxy {fmt_(base_s.get('single_companion_proxy_100'), 2)}（proxy分母 strict {base_s.get('single_proxy_n')}）、core75 {fmt_(base_s.get('single_companion_proxy_core_75'), 2)}。参考・全12方式明示（n={base_s12.get('n')}）proxy {fmt_(base_s12.get('single_companion_proxy_100'), 2)}。
- 結果: S1は**全試行strict {pct(ns.get('S1_single_natural', {}).get('strict_rate'))}（{ns.get('S1_single_natural', {}).get('strict_n')}/{ns.get('S1_single_natural', {}).get('n')}のみ成功）**、strict-conditional proxy {fmt_(ns.get('S1_single_natural', {}).get('single_companion_proxy_100'), 1)}（strict {ns.get('S1_single_natural', {}).get('single_proxy_n')}行のみ、core75 {fmt_(ns.get('S1_single_natural', {}).get('single_companion_proxy_core_75'), 1)}、A-Hベースライン比 **{sgn(sd.get('S1_single_natural', {}).get('proxy_delta_vs_A_H'))}**）、AI/説明口調検出 {pct(ns.get('S1_single_natural', {}).get('assistant_or_explain_rate'))}。**明確な改善は確認できなかった**（全試行strictもA-H 69.8%に対し50%）。S1プロンプトは複数行・呼びかけを促すが、空出力/形式失敗とメタ文体の抑制が課題。
- 実例（S1 actual outputs）:
{chr(10).join(s_ex) if s_ex else '- （新生成なし）'}
- 1人モードの要件（独り言、ユーザーへの話しかけ、画面反応、共有記憶、励まし、自然な質問、返答待ち、余韻、静かな共同鑑賞、会話復帰）のうち、ルールでは「複数行/呼びかけ/短文/A固定」は計測できるが、**間・余韻・返答待ちの自然さ、面白さ、関係性**は人間評価/実機が必要。
- 次の改善: S1を「1人専用短答1〜2行 + 先頭JSON/行形式 + 失敗再試行」に変え、余計なメタ（ツール/説明）を消す。UIのsingle30ペアで比較評価。既存のSpontaneousSpeechGate/T3ExpressionBridgeと接続し、1人でも複数短文を段階表示できることをAndroid実機で検証する。
""", encoding="utf-8")

    # ---------- MULTI_CHARACTER_REPORT.md ----------
    duo_rows = [[m, s.get("n"), f"{pct(s.get('strict_rate'))} ({s.get('strict_n')}/{s.get('n')})", pct(s.get("both_speaker_rate_duo")), f"{fmt_(s.get('banter_chemistry_proxy_100'), 1)} [{s.get('banter_proxy_n')}/{s.get('duo_strict_n')}]", fmt_(s.get("lexical_cue_or_overlap_rate"), 3), fmt_(s.get("cue_only_rate"), 3), fmt_(s.get("overlap_only_rate"), 3), fmt_(s.get("agreement_or_paraphrase_rate"), 3), pct(s.get("assistant_or_explain_rate"))] for m, s in a7b.items()]
    nbb_rows_m = [[m, s.get("n"), f"{pct(s.get('strict_rate'))} ({s.get('strict_n')}/{s.get('n')})", f"{fmt_(s.get('banter_chemistry_proxy_100'), 1)} [{s.get('banter_proxy_n')}/{s.get('duo_strict_n')}]", fmt_(s.get("lexical_cue_or_overlap_rate"), 3), fmt_(s.get("overlap_only_rate"), 3), fmt_(s.get("agreement_or_paraphrase_rate"), 3)] for m, s in nb.items()]
    (OUT / "MULTI_CHARACTER_REPORT.md").write_text(f"""# MULTI_CHARACTER_REPORT — Stage A7.2 2人モード

- 対象: A7 2人モード実920行のduo部分（A〜L）＋A7.2 T1/T2（12 duoシーン×2=24実生成）。1人・2人共通スキーマ/パーサ/評価を用い、会話品質基準はduo用掛け合い指標で評価。
- 分母注記（G19 scope-3監査F2-F4反映）: 下表はすべて **duo-only strict行**の分母で、strictは全試行分母（strict_n/n）を併記。proxyはstrict-conditional（proxy分母 strict nを併記）で、両話者存在による25点固定フロアを含む（可変域0-75）。旧「前発言への反応率」は意味的反応ではなく**語彙手がかり/重複**の表層指標へ改名し、cue-only/overlap-onlyへ分解した。`adjacent_change_rate`は真の話者交代のみ（A7全体で{decomp.get('speaker_changes')}/{decomp.get('total_transitions')}、同一話者隣接{decomp.get('same_speaker_adjacent')}件）。詳細 `BANTER_QUALITY_REPORT.md`、`results/banter_single_analysis.json`。
{row_table(["method", "n", "strict all (n/N)", "both speakers", "banter proxy [proxy n/strict]", "lex cue/overlap", "cue-only", "overlap-only", "agree/paraphrase", "assistant/explain"], duo_rows)}
- A7.2 新プロンプト（同一12 duoシーン）:
{row_table(["method", "n", "strict all (n/N)", "banter proxy [proxy n/strict]", "lex cue/overlap", "overlap-only", "agree/paraphrase"], nbb_rows_m)}
- 同一12シーンA7ベースライン（**`A7_A-H`、A-Hのみ、n={base_b.get('n')}**、strict {pct(base_b.get('strict_rate'))} ({base_b.get('strict_n')}/{base_b.get('n')})）: proxy {fmt_(base_b.get('banter_chemistry_proxy_100'), 2)}。T1/T2はproxy {sgn(bd.get('T1_banter_chemistry', {}).get('proxy_delta_vs_A_H'))}/{sgn(bd.get('T2_long_session_variety', {}).get('proxy_delta_vs_A_H'))}（A-Hベースライン比、小規模n=12・proxy分母10）で、同意・言い換え率0、表層のlexical cue/overlap {fmt_(nb.get('T1_banter_chemistry', {}).get('lexical_cue_or_overlap_rate'), 2)}/{fmt_(nb.get('T2_long_session_variety', {}).get('lexical_cue_or_overlap_rate'), 2)}（意味的反応ではない）を記録。但し全試行strictは83.3%（10/12）で形式失敗・空出力が残る。
- **共通エンジン**: 同一スキーマ・厳格パーサ・ユーザー優先Arbiterを1人/2人で共有し、モード別に話者制約（single=Aのみ）と評価指標だけを切り替える。Android候補 `A72FormatParser`/`A72IncrementalParser`/`A72UserArbiter`/`A7DisplayScheduler` で両モード対応を検証。
- 人格・関係性・記憶: 2人の独立感情・人格・関係性を保持する設計は既存 `T3ExpressionBridge`/IC-001 と整合。生成出力から感情・表情・モーションを毎回出さず、端末側判断へ移管する方針を維持。
- 未検証: 長時間での関係性変化、話題偏り、ジョーク反復、ユーザーを含む3者会話の自然さ、実機E2Eは人間/実機/直接APIの検証待ち（UNVALIDATED）。UI 60ペアのうちduo30ペアで盲比較を実施可能。
""", encoding="utf-8")

    # ---------- GPU_MODEL_IMPROVEMENT_REPORT.md ----------
    gm = G.get("models", {}) if False else None
    scaling_rows = [[k, v["n_train"], v["train_s"], v["best_epoch"], fmt_(v["best_dev_loss"], 4), pct(v["iid_mean_accuracy"]), fmt_(v["iid_mean_f1"], 4), pct(v["ood_mean_accuracy"]), fmt_(v["ood_mean_f1"], 4)] for k, v in G.get("scaling_shared_mlp_h64", {}).items()]
    mrows = []
    for r in G.get("models_summary_rows", []):
        mrows.append([r["model"], r["params"], r.get("size_float32_kb"), pct(r["iid_mean_accuracy"]), fmt_(r.get("iid_mean_f1"), 4), pct(r["ood_mean_accuracy"]), fmt_(r.get("ood_mean_f1"), 4), r["train_s"], r.get("note")])
    mrows.append(["gbdt_per_task_hist_gbdt (CPU,10k subset)", "trees", f"{GBDT.get('serialized_mb_total')}MB", pct(GBDT.get("iid_mean_accuracy")), "-", pct(GBDT.get("ood_mean_accuracy")), fmt_(GBDT.get("ood_mean_f1"), 4), GBDT.get("train_wall_s"), "HistGradientBoosting 10k subset; non-compact pickle size; fallback OOD " + pct(GBDT.get("fallback_ood_mean_accuracy"))])
    (OUT / "GPU_MODEL_IMPROVEMENT_REPORT.md").write_text(f"""# GPU_MODEL_IMPROVEMENT_REPORT — Stage A7.2 Phase 6

- 参照: Stage A7 `mlp_h64`（7,633 params、29.82KB float32、合成弱ラベルOOD 88.3%、前回T4学習0.07 CU）。
- 本A7.2 GPU実行: 所有Colab T4セッション `engawa-a72-gpu`、**0.08 CU**（balance 240.75→240.67 CU）、wall **{G.get('gpu',{}).get('wall_seconds')}s**、peak **{G.get('gpu',{}).get('peak_gpu_allocated_mb')}MB**、PyTorch {G.get('gpu',{}).get('torch')}、停止確認・active 0。累積GPU台帳 **{gpu_used}/80 CU**（残{gpu_rem}）、有料API 0/$0。

## 1. A7モデルの監査（問題点）
- 教師と評価の循環: A7ラベルは特徴量に直接依存する決定論的ルールで、モデルはほぼ同じ特徴からルールを再現できた。88.3%は「ルール近似精度」であり会話品質予測ではない。
- テンプレート/ラベルリーク: 直接式に入る特徴（例: repetition_similarity→R11）で過学習しやすい。A7.2は**潜在変数→ノイズ付き観測特徴→非線形ラベル+ノイズ**に変更し、全特徴がラベルの直接コピーにならないようにした。
- 実端末特徴: `comm_delay_norm`, `ocr_new_token_ratio`, `prefetch_lines_norm`, `recent_context_tokens_norm` はAndroidで常時取得可能とは限らない → on-device feature subsetで除去比較。
- 時系列・クラス不均衡・確信度未較正・重大判断ミス未計測・タスク干渉未計測 → GRU比較、ECE/温度校正、フォールバック、critical FN率、per-task MLP比較を追加。
- データ: 合成潜在弱ラベル（50,000 train、dev 5,000、iid 5,000、OOD 5,000を固定seedで凍結）。**DeepSeek出力・A6人手データは学習に未使用**（利用条件/権利確認まで保留）。実会話品質ラベルではない。

## 2. スケーリング（shared MLP h64、train 5k→100k）
{row_table(["n_train", "n", "train_s", "best epoch", "dev loss", "IID acc", "IID F1", "OOD acc", "OOD F1"], scaling_rows)}
- 20k→50kでOOD +0.4pp、50k→100kで+0.02ppと飽和。**50kで十分**（件数だけ増やす意味は小さい）。ラベル品質/特徴改善の方が優先。

## 3. モデル比較（50k train、T4学習、OOD固定）
{row_table(["model", "params", "float32 KB", "IID acc", "IID F1", "OOD acc", "OOD F1", "train s", "note"], mrows)}
- 共有MLP h64 50k: params {G.get('models_summary_rows', [{}])[0].get('params') if G.get('models_summary_rows') else '-'}、OOD {pct(next((r['ood_mean_accuracy'] for r in G.get('models_summary_rows', []) if r['model']=='shared_mlp_h64_50k'), None))}。
- per-task / adapter は共有MLP比 +0.3〜0.4ppだがパラメータ/サイズが3〜7.5倍。**mlp_h64 (約31KB) が容量・精度バランスの最良候補**。
- on-device feature subset（36特徴、4除去）: OOD {pct(next((r['ood_mean_accuracy'] for r in G.get('models_summary_rows', []) if r['model']=='on_device_subset_mlp_h64'), None))} でフル比 -0.06pp。**除去4特徴は落としてもほぼ影響なし**。
- GRU時系列（7タスク、T=4合成系列、20k train、52.5KB）: OOD平均 {pct(G.get('gru_temporal_sequence', {}).get('ood', {}).get('mean_accuracy_7tasks'))} vs 最終時刻のみMLP {pct(G.get('gru_temporal_sequence', {}).get('mlp_last_timestep_baseline', {}).get('ood', {}).get('mean_accuracy_7tasks'))}（+{(G.get('gru_temporal_sequence', {}).get('ood', {}).get('mean_accuracy_7tasks') or 0)*100 - (G.get('gru_temporal_sequence', {}).get('mlp_last_timestep_baseline', {}).get('ood', {}).get('mean_accuracy_7tasks') or 0)*100:.2f}pp）。R5 lookahead/R4 timing/R12 API判断は時系列文脈が有効。AndroidではGRUを別途量子化/移植するか、MLPに履歴集約特徴を入れる折衷を検討。
- GBDT（CPU、10kサブセット）：OOD {pct(GBDT.get('ood_mean_accuracy'))} は同じ10kでのMLP（5k/20kの間）より高いが、14タスク合計 pickle {GBDT.get('serialized_mb_total')}MB でAndroid向けには大きすぎる。圧縮・量子化・蒸留なしでは不採用。
- 事前学習小型日本語Encoder（BERT/Ruri等）は**ライセンス・取得条件・実機容量・時系列ラベル整備の確認前に学習しない方針**とし、本サイクルでは未実行（UNVERIFIED、次段の承認後比較）。代わりにGRU/簡易系列とon-device特徴を検証した。

## 4. 校正・フォールバック・重大ミス
- 温度スケーリング: ECE（binary平均OOD） raw {G.get('shared_mlp_h64_50k', {}).get('calibration_ece_binary_mean_ood_raw')} → calibrated {G.get('shared_mlp_h64_50k', {}).get('calibration_ece_binary_mean_ood_calibrated')}。既に小さく改善は限定的。global T median {G.get('shared_mlp_h64_50k', {}).get('temperature_scaling', {}).get('global_T_median')}。
- confidence<0.65で単純ルールへフォールバック: OOD平均精度 {pct(G.get('shared_mlp_h64_50k', {}).get('fallback_ood_mean_accuracy'))}（モデル単体 {pct(next((r['ood_mean_accuracy'] for r in G.get('models_summary_rows', []) if r['model']=='shared_mlp_h64_50k'), None))} より低下）。**単純ルールは弱く、一律フォールバックは逆効果**。タスク別に校正済み閾値/ルール改善をしてから限定フォールバックするか、低確信度はAPI呼び出し回避ではなく短い再評価に回す。
- タスク別詳細は `results/gpu/gpu_metrics.json`（R12 false negative、R5/R6/R13 recall等を含む）。全タスクで弱ラベル近似であり、実会話の重大ミス率の保証ではない。

## 5. 推奨と保存物
- 候補: **shared_mlp_h64（50k、on-device 36特徴、約31KB float32 / 推定INT8約8KB）** をベースライン更新候補とする。時系列が必要なR3/R4/R5/R6/R12/R13/R14のみGRU（52.5KB）を比較候補にする。GBDT/大規模adapterは容量過大で保留。
- 保存: `results/gpu/models/shared_mlp_h64_50k.pt`, `per_task_mlp.pt`, `shared_adapter.pt`, `gru_temporal.pt`, `feature_schema.json`, `gpu_metrics.json`, `MODEL_COMPARISON.csv`, `gbdt_metrics.json`, `gbdt_dataset.npz`。
- 次の検証: (1) 利用条件確認後の実DeepSeek/人手ラベルでの再学習・独立評価、(2) Android純Java/ONNX等への移植と実機レイテンシ・メモリ計測（現状Colab CPUホストのみ）、(3) 事前学習小型日本語Encoderのライセンス確認と比較、(4) ルール+MLPのタスク別ハイブリッド閾値設計。
""", encoding="utf-8")

    # ---------- API_COST_REALISTIC_REPORT.md ----------
    sav = API.get("savings_30h_cache50_offpeak_vs_A", {})
    sav_rows = [[k.split("|")[0], k.split("|")[1], pct(v["call_reduction_vs_A"]), pct(v["token_reduction_vs_A"]), pct(v["cost_reduction_vs_A_off_peak"])] for k, v in sav.items()]
    # horizon table 30h cache50 offpeak & peak subset
    hrows = []
    for r in API.get("horizon_rows", []) if "horizon_rows" in API else []:
        pass
    try:
        with open(RES / "api_cost_horizons.csv", encoding="utf-8") as f:
            hdata = list(csv.DictReader(f))
    except Exception:
        hdata = []
    hrows = []
    for r in hdata:
        if r["monthly_hours"] in ("10", "30", "60", "90", "150") and r["cache_hit_rate"] == "0.5" and r["strategy"] in ("A_batch1", "D_batch4", "G_dynamic_observed", "H_dynamic_lookahead", "I_dynamic_gate", "J_quality_first"):
            hrows.append([r["mode"], r["monthly_hours"], r["strategy"], r["calls"], r["valid_lines"], r["tokens_input"], r["tokens_output_total"], f"${float(r['cost_usd_off_peak']):.2f}", f"${float(r['cost_usd_peak']):.2f}", f"¥{float(r['cost_jpy_off_peak']):.0f}"])
    meas = API.get("measured_a7_stats", {})
    (OUT / "API_COST_REALISTIC_REPORT.md").write_text(f"""# API_COST_REALISTIC_REPORT — Stage A7.2 Phase 7

- 種別: **シミュレーション**（実測A7 token分布・strict成功率・失敗/再試行・先読み破棄・キャッシュ感度・履歴成長仮定に基づく）。直接APIの実請求・実際のキャッシュヒット・実usageは未検証（0 calls/$0）。T3/OpenCode Goの計測は直接API課金ではない。
- 公式価格（取得 2026-12-23 JST、{PRICE.get('source_url')}、モデル {PRICE.get('model')}）:
  - Off-peak: cache hit input ${PRICE['off_peak']['cache_hit_input']}/1M、cache miss input ${PRICE['off_peak']['cache_miss_input']}/1M、output ${PRICE['off_peak']['output']}/1M。
  - Peak: cache hit ${PRICE['peak']['cache_hit_input']}/1M、miss ${PRICE['peak']['cache_miss_input']}/1M、output ${PRICE['peak']['output']}/1M。Peak=01:00-04:00/06:00-10:00 UTC 月〜金（中国祝日除く）。価格は変動し得る。
  - 費用式: `cost_usd = (hit_input/1e6)*price_hit + (miss_input/1e6)*price_miss + (output_tokens/1e6)*price_out`（reasoningはoutputとして課金と仮定）。
  - JPY換算は計画用仮定 **1 USD = {API.get('jpy_per_usd_assumption')} JPY**（公式レートではない）。
- 実測ベース: A7 920行 single n={meas.get('single',{}).get('n')} strict {pct(meas.get('single',{}).get('strict_rate'))}, duo n={meas.get('duo',{}).get('n')} strict {pct(meas.get('duo',{}).get('strict_rate'))}。回帰は実測有効発言行数1〜4から fit。A7 920行の実測平均は入力/出力/推論を分離（詳細 `results/api_cost_simulation.json`）。

## 比較条件（A〜J）
- A: 毎発言1回（batch1） / B: 2発言 / C: 3発言 / D: 4発言 / E: 6発言 / F: 8発言 / G: 動的発言数（実測分布ベース、batch上限4） / H: G+先読み（安定時先読み、強い画面変化・ユーザー割込・ambientで破棄） / I: G+軽量ゲート（A7シナリオのquiet・変化なし・userなしのみ抑制） / J: 品質最優先（2発言batch・失敗2回再試行・キャッシュ/ゲートなし）
- 含むコスト: 未使用先読み破棄、キャンセル、形式エラー/タイムアウト、再試行、記憶/システムプロンプト（実測inputに込み）、入力キャッシュ（固定prefix {pct(API.get('fixed_prefix_share_assumption'))}、hit 0/50/85%）、推論トークン、履歴成長仮定（**+0.15%/時、上限1.6倍**）。
- 含まない/未計測: 画像入力・OCR API（A7はテキスト専用のため0。vision有効時の実測ではない）、TTS/ASR（Irodori TTS対象外）、Android端末負荷、直接APIの実キャッシュ/実請求。

## 30時間/月・cache50%・off-peakでのA比削減
{row_table(["mode", "strategy", "call削減率", "token削減率", "cost削減率"], sav_rows)}
- 旧A7の「呼び出し約70%減・トークン約71%減」は、batch4・失敗/キャンセル/履歴成長/キャッシュを単純化した数値だった。現実的再計算では **batch系D/G: cost約67〜69%減（単・2人）**、**先読みH: cost約55〜57%減**（破棄分の未使用トークンが上乗せ）、**品質優先J: 約40〜41%減**、**端末ゲートI単独の追加効果は小さい**（A7合成シナリオにquiet/変化なしが少ないため）。呼び出し/トークン削減率と費用削減率はキャッシュ価格・peak/off-peakで変わる。
- 端末ゲートは「頻度を減らすだけの節約」ではなく、P0/P1ユーザー発言と重要画面変化を保護した上で、quiet/no-change/no-userのみ抑える設計。A7シナリオ分布では抑制可能率が低いため、実運用の静穏時間帯・アプリ利用パターンで再測定が必要。

## 月間時間別（cache hit 50%、off-peak/peak両方、抜粋）
{row_table(["mode", "hours/月", "strategy", "calls", "valid lines", "input tok", "output tok", "cost off-peak", "cost peak", "off-peak JPY目安"], hrows)}

## 解釈と次の検証
- 品質を維持した現実的節約は「4発言一括＋失敗時再試行＋固定prefixキャッシュ」で概ね**費用45〜70%削減の範囲**（ピーク/オフピーク、キャッシュヒット、履歴成長、先読み破棄率に依存）。これは推定であり実請求ではない。
- 既存の「70%削減」を製品保証に使わない。直接API承認後、Pilotで実usage・cache_hit_tokens・請求額を測り、本シミュレーションのキャッシュ率/失敗率/履歴成長を置換する。
- データ: `results/api_cost_simulation.json`, `results/api_cost_horizons.csv`, `data/official_pricing_20261223.json`。
""", encoding="utf-8")

    # ---------- LATENCY_OPTIMIZATION_REPORT.md ----------
    sp_rows = []
    for r in SP.get("rows", []):
        sp_rows.append([r["scenario_id"], r["method"], r["format"], r["wall_ms"], r["first_json_event_ms"], r["first_text_event_ms"], r["last_event_ms"]])
    # A7.2 wall stats from datasets
    wall_rows = []
    for fn, label in [("deepseek_user_priority.jsonl", "U_user_priority (61)"), ("deepseek_formats.jsonl", "formats all (48)"), ("deepseek_single.jsonl", "S1 single (12)"), ("deepseek_banter.jsonl", "T1/T2 banter (24)"), ("deepseek_retry_h.jsonl", "retry H (16)")]:
        rows = C.load_jsonl(ROOT / "data" / fn)
        w = sorted([r.get("wall_ms") for r in rows if isinstance(r.get("wall_ms"), (int, float))])
        if w:
            p50 = w[len(w)//2]; p95 = w[min(len(w)-1, int(len(w)*0.95))]; mx = w[-1]; mn = w[0]
            wall_rows.append([label, len(w), round(min(w), 0), round(p50, 0), round(p95, 0), round(w[-1], 0)])
    (OUT / "LATENCY_OPTIMIZATION_REPORT.md").write_text(f"""# LATENCY_OPTIMIZATION_REPORT — Stage A7.2 Phase 8

- 大原則: **T3/OpenCode Go wall・GPUローカル・通信シミュレーション・直接DeepSeek API・Android実機E2Eを混同しない**。本レポートはT3/OpenCode実測とローカル/シミュレーションを分離し、直接API/AndroidはUNVERIFIEDと明記する。
- 目標: T0→T6 P50≤1s / T3→T7 P95≤3s / T0→T7 P95≤3s / 通常発言間隔150〜600ms / 割込み処理≤100ms。**本サイクルでは直接API/実機がないため達成判定しない**。

## 1. 実測 T3/OpenCode wall（A7.2新生成、参考）
{row_table(["dataset", "n", "min ms", "P50 ms", "P95 ms", "max ms"], wall_rows)}
- A7既存920行のT3 wallはP50/P95とも約14秒/24秒前後（A7レポート）。これらはCLI起動・エージェント処理・reasoning込みで、**直接DeepSeek APIのTTFTでも全生成時間でもない**。
- A7.2 U/formatはA7.1並行実行の負荷によりwallが長くなった（20〜47秒）。CPU/CLI競合の影響を分離するには直接APIまたは単独実行が必要。

## 2. CLIイベント到着プローブ（4実コール、T3/OpenCode）
{row_table(["scenario", "method", "format", "wall ms", "first JSON event ms", "first text event ms", "last event ms"], sp_rows)}
- OpenCode CLIの`--format json`はテキストイベントが終盤にまとまって到着し、token単位の逐次到着を観測できなかった（pipeでfirst text ~16s、json_full ~30s、1件はtextイベントなし扱い）。**直接APIのTTFT/streaming検証とは別物**。この経路で「最初の1文が完成したら残りを待たず表示」を実証することはできない。

## 3. ローカル構成要素の実測（ホスト）
- Android候補パーサ（host JVM OpenJDK17、Android実機ではない）: 上記形式を含む{AND.get('vectors','-')}ベクトルで一致率{AND.get('parser_agreement_rate','-')}、P50 {AND.get('parser_host_p50_ms','-')}ms / P95 {AND.get('parser_host_p95_ms','-')}ms（`results/android_a72_runtime_parity.json`）。
- 増分パーサ: pipe/quote/ndjson/stream_endで**改行単位の完全発言のみ即時emit**、部分文字列はバッファ（テストPASS）。単一モードB話者拒否、ENDマーカー待ちも検証。
- 表示スケジューラ: 発言間隔 `clamp(150, 600, 120 + 12*chars)` ms（例: 20文字=360ms、100文字=600ms、空=150ms）。A7の複数行出力で表示窓P50 828ms/P95 1032ms（**表示のみ、生成/API時間を含まない**）。
- 割込み処理: ユーザー優先ArbiterはP0/P1でprefetchキャンセル判断をO(1)（Python/Javaテスト）。Android実機での割込み≤100msは未計測。

## 4. T0〜T7タイムライン（現時点の測定可否）
| 段階 | 内容 | A7.2での状態 |
|---|---|---|
| T0 | 画面変化/ユーザー入力 | シミュレーションのみ（シナリオイベント） |
| T1 | 発話必要性判断完了 | 端末Arbiter/ルールはhostテスト済み。実機処理時間は未計測 |
| T2 | 入力コンテキスト構築 | スクリプトで構築可能。実機/API実測なし |
| T3 | 生成要求開始 | OpenCode実測のwallに含まれる。直接APIは未実行 |
| T4 | 最初のトークン | 直接APIはUNVERIFIED（adapterでSSE TTFT計測可能、テストのみ） |
| T5 | 最初の有意味発言完成 | 行形式の増分パーサで理論上可能。API実測なし |
| T6 | 画面表示 | hostスケジューラで計算可能。Android実機未計測 |
| T7 | 全発言生成完了 | T3/OpenCode wall実測。直接API/Android E2E未計測 |
- したがって「2〜3秒以内」「最初の有意味発言P50≤1s」は**未達成判定（UNVERIFIED）**。T3 wallが15秒台であることは直接APIの遅さを意味しないが、直接APIが速い証明にもならない。

## 5. 実装済みの高速化候補（一部実証）
- 出力形式: 行形式(pipe/quote/ndjson/stream_end)はJSON比でoutput tokens/有効行を約2.5〜3.5分の1に削減（実測、形式成功率は別途課題）。
- 増分パーサ＋逐次表示: 完全発言単位で表示可能（hostテスト）。部分文は表示しない安全設計。
- 端末側判断: 感情・表情・モーション・表示間隔を生成出力から削減し、Arbiter/PSD既存判断へ移管（設計・候補実装、実機未検証）。
- 先読み/キャッシュ: API費用研究で破棄コストを含め試算。実APIキャッシュ/TTFTは次の承認後Pilotで測定。
- 直接API検証準備: `scripts/direct_api_adapter.py`（SSE、TTFT/first_utterance/full、usage/cache/cost、budget guard、kill switch、dry-run既定、単体テスト10/10 PASS）。有料APIは**0 calls/$0**。

## 6. 次の実験
1. 承認後Pilot1（≤10円）で直接DeepSeek API streamingのTTFT/first-utterance/full/usage/cacheを実測し、T3 wall・simulatedと分離記録。
2. Android実機（Motorola edge 40等）でArbiter/パーサ/表示スケジューラ/T3ExpressionBridgeを計測（割込み≤100ms、発言間隔150〜600ms、メモリ/電池/温度）。
3. 行形式+失敗再試行+プロンプト先頭固定で形式成功率とトークン効率を再測定し、得られた実測でT0〜T7を再構成する。
""", encoding="utf-8")

    # ---------- LONG_SESSION_REPORT.md ----------
    ds = LS.get("duration_summary", {})
    ls_rows = [[k, v["sessions"], v["virtual_turns"], v["spoken_turns"], v["empty_turns"], v["utterances"], pct(v.get("user_reply_rate_mean")), pct(v.get("screen_grounded_rate_mean")), v["api_calls"], v["tokens"], v["gate_suppressed_turns"], v["unused_prefetch_tokens"], pct(v.get("unused_prefetch_token_share"))] for k, v in ds.items()]
    (OUT / "LONG_SESSION_REPORT.md").write_text(f"""# LONG_SESSION_REPORT — Stage A7.2 長時間連続会話（加速仮想リプレイ）

- 種別: **加速仮想リプレイ**（実時間待機なし、3 turns/分の仮想時間）。A7実DeepSeek生成920行の有限プールをリプレイし、ユーザー優先Arbiter・ゲート・先読み破棄・API呼び出し/トークンを評価。
- 規模: 11ジャンル×2モード×{', '.join(ds.keys())}分 = {LS.get('sessions')}セッション、**{LS.get('simulated_virtual_hours')}仮想時間**、{LS.get('virtual_turns_total')}ターン。リプレイ方式はモード別（single=G, duo=D）。
- これは**実時間の連続生成・直接DeepSeek API・Android実機ではない**。有限プールのため発言再利用率はプールサイクル由来の上限であり、モデル自体の反復傾向とは解釈しない。ユーザー優先のP0/P1イベントはA7合成プールにほとんど無く、critical入力は別途 `USER_RESPONSE_REPORT.md` の9ケース/45Arbiterケースで検証した。

## 時間別集計
{row_table(["duration", "sessions", "virtual turns", "spoken", "empty", "utterances", "user reply", "screen grounded", "API calls", "tokens", "gate suppressed", "unused prefetch tokens", "unused share"], ls_rows)}

## 観察
- 仮想102.67時間（10/30/60/180分の累積）を通じ、ユーザー発言へのrefined応答率は約97〜98%で安定（A7 strict出力プール）。これは**strict成功出力のみをリプレイしている**ため、形式失敗を含むエンドツーエンド応答率ではない（U生成実測の全行refinedは59%）。
- 先読みは安定画面で発行し、次のユーザー発言・強い画面変化・ambientで破棄。未使用トークンは全体の約6〜8%と試算され、先読みを無条件に使うとコスト増（`API_COST_REALISTIC_REPORT.md`のH参照）。
- 端末ゲート（quiet/no-change/userなし）は合成シナリオに静穏場面が少なく抑制ターンはわずか。ユーザー優先のP0/P1はゲートで抑制されないことをArbiterテストで確認。
- 長時間での人格崩壊・記憶誤想起・話題偏り・ジョーク反復・ユーザーを含む3者会話の自然さは、有限プールでは評価できない（**UNVALIDATED**）。実ユーザー/実画面/長時間の実生成ログが必要。
- 成果物: `results/long_session_a72.json`, `results/long_session_summary.csv`, `results/LONG_SESSION_TRACES.jsonl`。
""", encoding="utf-8")

    # ---------- DIRECT_API_APPROVAL_PLAN.md ----------
    # measured A7 average per-call tokens from metrics
    a7m = load(RD / "stage_a7" / "results" / "a7_metrics.json")
    overall_avg = a7m.get("overall_by_method", {})
    tot_n = sum(v.get("n", 0) for v in overall_avg.values())
    def avg_k(key):
        return sum((v.get(key) or 0) * v.get("n", 0) for v in overall_avg.values()) / max(1, tot_n)
    in_avg = avg_k("tokens_input_mean"); out_avg = avg_k("tokens_output_mean"); rea_avg = avg_k("tokens_reasoning_mean")
    # cost per call under scenarios
    def per_call_cost(cache_hit_rate, peak):
        hit = in_avg * API.get("fixed_prefix_share_assumption", 0.491) * cache_hit_rate
        miss = in_avg - hit
        out = out_avg + rea_avg
        p = PRICE["peak"] if peak else PRICE["off_peak"]
        return (hit * p["cache_hit_input"] + miss * p["cache_miss_input"] + out * p["output"]) / 1e6
    pilot_rows = []
    for jpy in (10, 30, 100):
        cap_usd = jpy / API.get("jpy_per_usd_assumption", 150.0)
        for label, chr_, peak in [("off-peak/cache0", 0.0, False), ("off-peak/cache50", 0.5, False), ("peak/cache0", 0.0, True), ("peak/cache50", 0.5, True)]:
            cpc = per_call_cost(chr_, peak)
            max_calls = int(cap_usd // cpc) if cpc else 0
            pilot_rows.append([jpy, label, f"{cpc*1e3:.4f}", max_calls, int(max_calls * 0.8), f"{max_calls*in_avg/1e6:.2f}M", f"{max_calls*(out_avg+rea_avg)/1e6:.2f}M"])
    stre = " | ".join(f"{r['method']}={r['first_text_event_ms']}" for r in SP.get("rows", []) if r.get("first_text_event_ms") is not None)
    (OUT / "DIRECT_API_APPROVAL_PLAN.md").write_text(f"""# DIRECT_API_APPROVAL_PLAN — Stage A7.2 Phase 10（実行準備完了 / 有料API未実行）

- 状態: **直接有料DeepSeek APIは0 calls / $0**。オーナーの明示承認と実費枠設定まで、いかなる従量課金APIも呼び出さない。本計画は準備・計算・ドライラン検証のみ。
- アダプター候補: `scripts/direct_api_adapter.py`（dry-run既定、`allow_paid=True`と環境変数キーが必要）。実装機能: OpenAI互換SSE streaming、TTFT/first-complete-utterance/full計測、usage（cache hit/miss/output/reasoning）取得、公式価格計算、call上限・USD/JPY上限・kill-switchファイル・タイムアウト/APIエラー安全復帰、キー非ログ出力。モックテスト **10/10 PASS**（`tests/test_a72_direct_api_adapter.py`）。実ネットワーク/実キーは未使用。
- 公式価格（2026-12-23取得、{PRICE.get('source_url')}、deepseek-flash / DeepSeek-V4.1-Flash-1214）: off-peak hit ${PRICE['off_peak']['cache_hit_input']}/1M・miss ${PRICE['off_peak']['cache_miss_input']}/1M・output ${PRICE['off_peak']['output']}/1M、peak hit ${PRICE['peak']['cache_hit_input']}/1M・miss ${PRICE['peak']['cache_miss_input']}/1M・output ${PRICE['peak']['output']}/1M。Peak=01:00-04:00/06:00-10:00 UTC 月〜金（中国祝日除く）。価格改定あり得るため実行時に再取得。
- 換算仮定: 1 USD = {API.get('jpy_per_usd_assumption')} JPY（計画用仮定、実際の請求はUSD）。A7実測1コール平均: input {in_avg:.1f}、output {out_avg:.1f}、reasoning {rea_avg:.1f} tokens（reasoningをoutput課金と保守仮定）。固定prefix率 {pct(API.get('fixed_prefix_share_assumption'))}、cache hit率50%を仮定ケースとして提示。

## パイロット別 理論最大コール数と推奨上限（80%）
{row_table(["予算上限", "条件", "推定$/call", "理論最大calls", "推奨call上限(80%)", "想定input tokens", "想定output tokens"], pilot_rows)}
- **Pilot 1（≤10円）**: 例) off-peak/cache0で理論約{int((10/150)/per_call_cost(0,False))} calls、推奨80%上限 {int(int((10/150)//per_call_cost(0,False))*0.8)} calls。内容: 形式比較(pipe/ndjson/json_full)の実API TTFT/first-utterance/full/usage/cache実測、同一8シーン程度、ストリーミング安全表示、リトライ1回、請求/usage照合。成功率・品質の確定は行わない探索。
- **Pilot 2（≤30円）**: 例) 理論約{int((30/150)/per_call_cost(0.5,False))} calls（off-peak/cache50）、推奨 {int(int((30/150)//per_call_cost(0.5,False))*0.8)} calls。内容: U/S1/T1/T2プロンプトの直接API検証、ユーザー優先/掛け合い/1人の小規模比較、キャッシュヒット実測、API節約方式の実測置換。
- **Pilot 3（≤100円）**: 例) 理論約{int((100/150)/per_call_cost(0.5,False))} calls（off-peak/cache50）、推奨 {int(int((100/150)//per_call_cost(0.5,False))*0.8)} calls。内容: 100シーンA〜L再比較または最終候補の反復評価、usage/cache/請求の再現性確認、独立/人間評価用サンプル。
- 上記は**理論最大値**で、実モデルのinput長・reasoning量・失敗再試行・peak時間・キャッシュヒットで変動する。必ず予算上限をadapterの`BudgetGuard(jpy_allocated=...)`に設定し、80%推奨上限とkill-switchで停止する。1 callあたり最大出力トークン上限（例220）も設定。

## 承認チェックリスト（オーナー）
1. 実費上限（Pilot 1: 10円 / Pilot 2: 30円 / Pilot 3: 100円）と、どのPilotから実施するか。
2. 使用モデル名・エンドポイント・APIキーの安全な注入方法（リポジトリに書かない）。
3. 実行時刻（peak/off-peak）、最大コール数、最大出力トークン、kill-switch手順、ログ保存先。
4. 出力の研究利用範囲（評価・学習利用条件）とキャッシュ利用の確認。
- 承認後も有料APIは自動で呼ばない。明示承認されたPilotのみ、adapterのdry_run=False + 環境変数で実行し、usage/請求を`results/`へ実測保存する。緊急停止はkill-switchファイル作成で即時BudgetExceeded。タイムアウト30秒・APIエラー時は安全に戻り再試行上限を設ける。

## 事前準備の検証結果
- ストリーミングSSEパーサ: chunk単位で完全発言だけをemit、部分文非表示、usage/cache計上、TTFT/first-utterance/fullを記録。ユニットテストPASS。
- CLI到着プローブ（参考、直接APIではない）: first text event ms = {stre or 'n/a'}。CLI経由ではtoken-level streamingが観測できず、直接APIでのTTFT検証が必要であることを確認。
- 本計画は**有料APIを一切実行していない**（tx ledger paid_api.calls=0, usd_spent=0）。
""", encoding="utf-8")

    # ---------- ANDROID_INTEGRATION_HANDOFF.md ----------
    (OUT / "ANDROID_INTEGRATION_HANDOFF.md").write_text(f"""# ANDROID_INTEGRATION_HANDOFF — Stage A7.2

- 役割分担: T3 Code側=会話エンジン/発話判断/先読み/パーサ/状態管理/軽量モデル/API最適化/評価基盤。Antigravity側=Androidアプリ接続/PSD立ち絵/T3ExpressionBridge/吹き出し/エミュレータ/APKビルド/動画/実機評価。**PSD画像・モーション曲線・製品コード・既定ON・main統合は変更していない**。
- 既存保持資産: 東北イタコPSD立ち絵18表情、`PsdTachieDrawable`/`WebpMascot`、`T3ExpressionBridge`（IC-001、`research/psd-emotional-expression-integration` `ac9f888`）、`LookaheadQueue`、`SemanticDeltaReplanner`、`MultiSpeakerStreamParser`、`A3StreamingDialogueParser`、`SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy`、PSD感情研究Method F（122.51KB、SHADOW候補・未採用）。

## 本サイクルのAndroid統合候補（research配下・純Java）
- `android/src/dev/muse/research/dialogue/A7DialogueParser.java`: A7 JSON完全パーサ（fail-closed、元コード再利用）
- `android/src/dev/muse/research/dialogue/A72FormatParser.java` + `MiniJson.java`: json_full / json_compact / ndjson / pipe / quote / stream_end の厳格パーサ（最大4発言、singleはAのみ、trim後空/60文字超拒否）
- `android/src/dev/muse/research/dialogue/A72IncrementalParser.java`: 行形式の増分パーサ。改行で**完全発言のみ**を即emit、部分文字はバッファし非表示。ENDマーカー/単一B拒否/NDJSON対応。
- `android/src/dev/muse/research/dialogue/A72UserArbiter.java`: ユーザー発言15種→P0〜P6優先度・action・prefetch cancel・最大文数・停止要求ack・ambient ignore（他人会話/ゲーム音声/動画台詞は応答しない、誤認識はclarifyのみ）。
- `android/src/dev/muse/research/dialogue/A7DisplayScheduler.java`: 確定発言の表示間隔 `clamp(150,600,120+12*chars)` ms、先読み破棄（semanticDelta>0.5 or userInterrupt）、表示済み発言の表情遡及変更なし。
- `android/src/dev/muse/research/dialogue/A72CandidateRuntimeTest.java`: host-JVM検証・ベンチマーク。

## 検証結果（host JVM OpenJDK17、**Android実機ではない**）
- パーサ一致: **{AND.get('parser_agree')}/{AND.get('vectors')}**（一致率 {pct(AND.get('parser_agreement_rate'))}）、strict {AND.get('strict_agree')}/{AND.get('strict_vectors')}、形式別 {json.dumps(AND.get('by_format', {}), ensure_ascii=False)}。
- host-JVM パーサ時間: P50 {AND.get('parser_host_p50_ms')} ms / P95 {AND.get('parser_host_p95_ms')} ms（batch計測、実機/フレーム時間ではない）。
- 増分ストリーミング: partial buffered={AND.get('incremental_partial_buffered')}, first complete={AND.get('incremental_first_complete_ok')}, single B reject={AND.get('incremental_single_rejects_B')}, END marker={AND.get('incremental_end_marker_ok')}。
- ユーザーArbiter: 45制御ケースで分類 **{AND.get('user_classify_agree')}/45**、決定 **{AND.get('user_decision_agree')}/45**。停止P0 2/2 ack（実DeepSeek U生成でもstrict内2/2了解）。ambient 3件は生成前抑制。
- スケジューラ: gap_bounds={AND.get('scheduler_gap_bounds_ok')}, plan={AND.get('scheduler_plan_ok')}, cancel={AND.get('scheduler_cancel_ok')}。
- 成果物: `results/android_a72_runtime_parity.json`, `data/android_a72_parser_vectors.tsv`（実生成145ベクトル）, `data/android_a72_user_cases.tsv`。

## 統合契約（既存クラス未変更）
1. 入力は `MultiSpeakerStreamParser` と互換の話者A/B・テキスト。singleはAのみ。ユーザー発言は**生成モデルに代弁させず**、入力イベントとしてArbiterへ渡す。
2. ArbiterがP0/P1を検出したら `LookaheadQueue` の未確定先読みをキャンセルし、最初の確定発言でユーザーへ直接応答（停止は1文ack）。ambientはAPI呼び出し自体を抑制。`SemanticDeltaReplanner` は強い画面変化/ユーザー割込みで破棄・再計画。
3. 確定表示された発言のみ `T3ExpressionBridge`（IC-001）へ渡して表情・しぐさを同期。話者別に独立感情・人格状態。破棄先読みでは表情・状態を変更しない。生成出力から感情/表情/モーション/間隔を毎回生成しない（端末判断へ移管）。
4. 端末側判断モデル: A7/A7.2 MLP候補（`stage_a7_2/results/gpu/models/shared_mlp_h64_50k.pt` 約31KB float32、on-device 36特徴でOOD83%前後）は研究候補。Androidでは純Java/ONNX等へ移植し、実機でレイテンシ/メモリ/電池/温度を測るまで採用しない。GRU時系列（52.5KB）は比較候補。PSD Method F（122.51KB）は非言語判断のSHADOW候補維持。
5. `SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy` は端末発話必要性ゲートとして残し、R12 API Invocation/R4 Speech Timingと接続予定（未実装）。

## Antigravity側の次作業・実機試験項目
- 候補クラスをAndroidリサーチモジュールとしてビルド・instrumented testへ移植（依存追加なし、純Java）。
- デモ/動画（証拠区分を明示）: 1人ゲーム実況10分 / 2人ゲーム実況10分 / ユーザー割込み5分 / 記憶・人格雑談5分 / 画面急変反応5分 / API節約方式比較5分。固定台本・事前生成・T3経由リアルタイム・直接API・エミュレータ・実機を区別。現時点では撮影なし。
- 実機（Motorola edge 40等）計測: 割込み処理≤100ms、通常発言間隔150〜600ms、T0→T6/T7、パーサ/Arbiter CPU、メモリ、発熱、電池、60fps、PSD18表情回帰、`T3ExpressionBridge`回帰、先読み破棄時の表情不変。
- 制約: 有料APIは別途承認まで0/$0、追加CU購入・main統合・公開リリース・既定ON・PSD改修・Irodori TTSなし。DeepSeek出力の学習利用は規約確認まで保留、A6データは権利確認まで保留。
""", encoding="utf-8")

    # ---------- ANTIGRAVITY_HANDOFF.md ----------
    (OUT / "ANTIGRAVITY_HANDOFF.md").write_text(f"""# ANTIGRAVITY_HANDOFF — Stage A7.2 独立評価・Android統合検証

- 独立評価の現状: **UNVALIDATED**。Antigravity Neonの独立Judge/評価プロバイダは前サイクルで利用不能、今回も独立評価は未実施。ルール・ヒューリスティック・合成弱ラベルは独立評価として扱わない。
- 評価対象成果物: A7実920行、A7.2追加実生成{API and a72_exp.get('generation_rows_including_retries', '-')}行（user 61/formats 48/single 12/banter 24/retry 16）、A7失敗分類、GPUモデル（合成弱ラベル）、API節約・長時間シミュレーション、Android host-JVM検証。
- 依頼作業:
  1. **人間ブレンド評価**: `HUMAN_BLIND_EVALUATION/index.html`（`pairs.js`同梱）をローカルブラウザで開き、60ペア（single30/duo30）を評価。方式名は非表示、`blind_key.json`は評価完了まで見ない。好み（A/B/同等/両方悪い）＋任意6観点（自然さ20/掛け合い・面白さ25/テンポ20/画面整合15/人格10/関係性・記憶10）＋自由記述。localStorageで中断再開、JSON/CSV出力。評価結果は別ファイルとして保存し、`blind_key.json`と結合して集計。現時点で**人間評価0名**であり、品質向上は未確定。
  2. **独立LLM Judge（Antigravity Neon優先）**: 同一ペア/絶対評価で自然さ・面白さ・テンポ・画面整合・人格・関係性を評価。複数モデル合議、自己評価/同族モデルを独立と記さない。ルール評価の分母・ヒューリスティック限界（`EVALUATOR_FALSE_POSITIVE_REPORT.md`）を考慮。
  3. **直接API検証は別途オーナー承認後のみ**: `DIRECT_API_APPROVAL_PLAN.md`参照。Antigravityは承認なしに有料APIを呼ばない。
  4. **Android統合**: `ANDROID_INTEGRATION_HANDOFF.md`に従い、候補クラスのビルド・instrumented test・実機E2E・PSD/T3ExpressionBridge回帰・6デモ撮影（証拠区分明示）を実施。host JVMの一致結果（{AND.get('parser_agree')}/{AND.get('vectors')}、Arbiter {AND.get('user_classify_agree')}/45）を実機結果と混同しない。
- 制約・予算: GPU累積{gpu_used}/80 CU（残{gpu_rem}）、Colab残高{gpu_bal} CU（予備30以上）、研究トークン{total_tokens}/1B、有料API 0/$0、追加CU購入なし。main統合・公開・既定ON・PSD画像/モーション曲線改修・Irodori TTS禁止。DeepSeek/A6データの学習利用は保留。
- 引継ぎファイル: `stage_a7_2/` 全体（reports, scripts, data, results, android, HUMAN_BLIND_EVALUATION）。ルート台帳 `research/multi-character-dialogue/GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `RESEARCH_STATE.json`, `GOAL_REGISTRY.json`, `CURRENT_EXPERIMENT.md`。
""", encoding="utf-8")

    # ---------- HUMAN_BLIND_EVALUATION/README.md ----------
    (OUT / "HUMAN_BLIND_EVALUATION" / "README.md").write_text(f"""# HUMAN_BLIND_EVALUATION — Stage A7.2

- 目的: 実DeepSeek生成（固定台本なし）の匿名A/B会話を、オーナー/評価者が短時間で直感比較するローカルUI。
- ファイル: `index.html`（UI本体）、`pairs.js`/`pairs.json`（匿名ペア、方式名なし）、`blind_key.json`（方法名キー。**評価者に見せない**）。
- ペア数: **{HM.get('pairs_total', 60)}**（single {HM.get('single_pairs', 30)} / duo {HM.get('duo_pairs', 30)}、{len(HM.get('genres', []))}ジャンル）。A7方式A-L＋A7.2 U/S1/T1/T2の実生成から同一シーン比較を構築。A/B順はランダム、方式名・由来は非表示。
- 使い方: `HUMAN_BLIND_EVALUATION/index.html` をブラウザで開くだけ（サーバ不要、`pairs.js`同梱）。モード切替（すべて/1人/2人/未評価のみ）、▶再生で吹き出しを150〜600ms間隔で順次表示、全文ボタン、Aが良い/Bが良い/同等/両方悪い、任意で6観点×5段階（自然さ20/掛け合い・面白さ25/テンポ20/画面整合15/人格10/関係性・記憶10）と自由記述。localStorageに自動保存（中断・再開）、JSON/CSV出力、リセット。
- 注意: 表示間隔は推定150〜600msで直接API速度ではない。方式名を表示しない。評価後に`blind_key.json`で方法別集計を行う。**人間評価は現在0名（UNVERIFIED）**。結果が出るまで品質改善を確定しない。
- 集計メモ: 好み率＝A/B/同等/両方悪い、観点別平均は1-5を重み付け（natural*20/5 + fun*25/5 + tempo*20/5 + screen*15/5 + persona*10/5 + memory*10/5）で0-100換算可能。盲検キー結合時のみ方法名を出力する。
""", encoding="utf-8")

    # ---------- MODEL_COMPARISON.csv ----------
    comp_rows = []
    # Prompt/format methods actual
    a7m = load(RD / "stage_a7" / "results" / "a7_metrics.json")
    for m, v in a7m.get("overall_by_method", {}).items():
        comp_rows.append({"kind": "deepseek_prompt_method_A7", "name": m, "mode": "ALL", "n": v.get("n"), "strict_parse_rate": v.get("strict_parse_rate"),
                          "quality_proxy": v.get("mean_rule_score_100"), "notes": "A7 actual DeepSeek, rule proxy, T3 wall"})
    # A7.2 new generations
    def add_new(name, file, mode, strict_fn, quality_fn, note):
        rows_f = C.load_jsonl(ROOT / "data" / file)
        if not rows_f: return
        n = len(rows_f)
        st = sum(1 for r in rows_f if strict_fn(r)); q = quality_fn(rows_f)
        comp_rows.append({"kind": "deepseek_prompt_format_A7.2", "name": name, "mode": mode, "n": n, "strict_parse_rate": round(st / n, 4), "quality_proxy": q, "notes": note})
    import prompts_a72 as P
    scs_all = C.load_scenarios(); scs_fmt = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_format.jsonl")); scs_user = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_user.jsonl"))
    # user U
    urows = C.load_jsonl(ROOT / "data" / "deepseek_user_priority.jsonl")
    scs_u = {**scs_all, **scs_user}
    add_new("U_user_priority", "deepseek_user_priority.jsonl", "user61",
            lambda r: bool(P.parse_output(r.get("assistant_text") or "", scs_u[r["scenario_id"]]["mode"], "json_full").get("strict_parse")) and not r.get("timed_out"),
            lambda rs: round(100 * sum(1 for r in rs if C.canonical_parse(r, scs_u[r["scenario_id"]]["mode"])["strict_parse"] and C.assess_user_response(C.canonical_parse(r, scs_u[r["scenario_id"]]["mode"])["lines"], scs_u[r["scenario_id"]].get("user_utterance"))["responded"]) / max(1, len(rs)), 2),
            "actual U generation; quality_proxy=refined user response % all rows")
    # formats
    frows = C.load_jsonl(ROOT / "data" / "deepseek_formats.jsonl")
    for m, fmt in P.FORMAT_PARSE.items():
        sub = [r for r in frows if r.get("method") == m]
        if not sub: continue
        ok = sum(1 for r in sub if not r.get("timed_out") and P.parse_output(r.get("assistant_text") or "", scs_fmt[r["scenario_id"]]["mode"], fmt).get("strict_parse"))
        comp_rows.append({"kind": "deepseek_format_A7.2", "name": fmt, "mode": "8scenes", "n": len(sub), "strict_parse_rate": round(ok / len(sub), 4),
                          "quality_proxy": None, "notes": "format-only actual DeepSeek; output tokens/line see OUTPUT_STABILITY_REPORT"})
    # single/banter
    bs = BS
    for m, s in bs.get("new_single_S1", {}).items():
        comp_rows.append({"kind": "deepseek_prompt_method_A7.2", "name": m, "mode": "single12", "n": s.get("n"), "strict_parse_rate": s.get("strict_rate"), "quality_proxy": s.get("single_companion_proxy_100"), "notes": f"strict-conditional single format/parse/address proxy (not human); all_A parser-guaranteed={s.get('all_A_count')}/{s.get('single_strict_n')}; core75={s.get('single_companion_proxy_core_75')}; all-attempt strict={s.get('strict_n')}/{s.get('n')}"})
    for m, s in bs.get("new_banter_T1_T2", {}).items():
        comp_rows.append({"kind": "deepseek_prompt_method_A7.2", "name": m, "mode": "duo12", "n": s.get("n"), "strict_parse_rate": s.get("strict_rate"), "quality_proxy": s.get("banter_chemistry_proxy_100"), "notes": f"strict-conditional lexical/structural banter heuristic (not human/semantic); 25 fixed floor; all-attempt strict={s.get('strict_n')}/{s.get('n')}"})
    # GPU models
    for r in G.get("models_summary_rows", []):
        comp_rows.append({"kind": "gpu_control_model_A7.2", "name": r["model"], "mode": "14tasks", "n": 5000, "strict_parse_rate": None, "quality_proxy": r.get("ood_mean_accuracy"),
                          "notes": f"params={r.get('params')} size_f32_kb={r.get('size_float32_kb')} synthetic_o iid={r.get('iid_mean_accuracy')} ood={r.get('ood_mean_accuracy')} fallback={r.get('fallback_ood_mean_accuracy')}"})
    comp_rows.append({"kind": "gpu_control_model_CPU_A7.2", "name": "gbdt_per_task_hist_gbdt_10k", "mode": "14tasks", "n": 5000, "strict_parse_rate": None,
                      "quality_proxy": GBDT.get("ood_mean_accuracy"), "notes": f"CPU GBDT 10k subset, pickle size {GBDT.get('serialized_mb_total')}MB, iid={GBDT.get('iid_mean_accuracy')}, fallback OOD={GBDT.get('fallback_ood_mean_accuracy')}"})
    fields = ["kind", "name", "mode", "n", "strict_parse_rate", "quality_proxy", "notes"]
    with open(OUT / "MODEL_COMPARISON.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for r in comp_rows:
            w.writerow(r)
    # also copy key CSVs
    for fn in ["FAILURE_TAXONOMY.csv", "RECOVERABLE_FAILURES.csv"]:
        pass
    print("A72_REPORTS_PART1_DONE", len(comp_rows))

    # ---------- README.md, RESEARCH_STATE.json, PROGRESS.md, FINAL_REPORT.md ----------
    (OUT / "README.md").write_text(f"""# Stage A7.2 — DeepSeek会話品質改善・高速化・実用化研究

- 位置づけ: Stage A7（commit `17709756`）の実DeepSeek920行・GPU弱ラベルMLP・Android候補を引き継ぎ、A7.1（`stage_a7_1/`, M-R実験・GPU重複防止ガード）とは重複せず別ディレクトリで実施。A7.1の作業・ファイルは停止/変更していない。
- 追加実DeepSeek生成（OpenCode Go既存契約・隔離セッション・有料API 0/$0）: **{a72_exp.get('generation_rows_including_retries', 161)}行 / {a72_tokens} tokens**
  - U_user_priority: 61（既存52 user + 停止/訂正/呼びかけ/ambient/誤認識/笑いの新critical9）
  - 形式比較: 6形式×8シーン=48
  - S1 single natural: 12
  - T1/T2 duo banter/variety: 24
  - 失敗再試行H: 16
- GPU: Tesla T4所有セッション、**0.08 CU**（balance 240.75→240.67）、65.43s、peak85.45MB、停止確認。合成潜在弱ラベル50kでモデル比較・学習曲線・GRU時系列・on-device特徴・校正/フォールバック・CPU GBDT。DeepSeek/A6データは学習未使用。
- 主な成果物:
  - 失敗分析: `FAILURE_ROOT_CAUSE_REPORT.md`, `FAILURE_TAXONOMY.csv`, `RECOVERABLE_FAILURES.csv`, `EVALUATOR_FALSE_POSITIVE_REPORT.md`
  - 会話改善: `USER_RESPONSE_REPORT.md`, `OUTPUT_STABILITY_REPORT.md`, `BANTER_QUALITY_REPORT.md`, `SINGLE_CHARACTER_REPORT.md`, `MULTI_CHARACTER_REPORT.md`（G19 scope-3監査F1-F5の修正反映: A-H n=96、mode別分母、語彙手がかり分解、真の話者交代794/804、strict-conditional proxy明記）
  - GPU: `GPU_MODEL_IMPROVEMENT_REPORT.md`, `results/gpu/`（モデル保存）
  - API/速度/長時間: `API_COST_REALISTIC_REPORT.md`, `LATENCY_OPTIMIZATION_REPORT.md`, `LONG_SESSION_REPORT.md`
  - 人間評価: `HUMAN_BLIND_EVALUATION/`（index.html + 60匿名ペア + blind_key）
  - 直接API準備: `DIRECT_API_APPROVAL_PLAN.md`, `scripts/direct_api_adapter.py`, `tests/test_a72_direct_api_adapter.py`
  - Android/Antigravity: `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `android/`
  - 総括: `MODEL_COMPARISON.csv`, `RESEARCH_STATE.json`, `PROGRESS.md`, `FINAL_REPORT.md`
- 主要な実測結果:
  - A7失敗450件は形式/環境/評価器/品質を分離。strict 644/920 (70.0%)、parse失敗276（空156、埋込JSON80、JSON構文37、メタ26等）。非破壊抽出80件。F16誤判定候補162 strict行。旧ユーザー応答55.9%はduo strict限定の分母と確認。
  - 形式比較: raw strict 62.5〜75.0%（99.5%未達）、行形式はoutput token/有効行を約1/2.5〜1/3.5に削減。非破壊正規化JSON full 75→87.5%。再試行16件中7件成功（43.8%）。
  - U: strict60.7%、strict内refined応答97.3%、停止要求2/2了解。全行応答はparse失敗で59% → 形式+再試行+プロンプトの統合が必要。目標98%は未達。
  - GPU: shared MLP h64 OOD83.1%、adapter83.5%、per-task83.4%、on-device 83.0%、GRU 84.2% vs MLP-last82.3%、GBDT(10k)83.3%。mlp_h64（約31KB）が最良容量候補。
  - API費用シミュレーション: 30h/cache50% off-peakでbatch4系 cost削減約67-69%、lookahead H 約55-60%、J約40%。端末ゲート単独は小さい。実請求・実キャッシュは未検証。
  - 長時間: 102.67仮想時間・18,480ターン（加速リプレイ、実時間ではない）。
  - 掛け合い/1人proxy修正（G19 scope-3 F1-F5、CPU再計算のみ）: A-Hベースライン single n=96 proxy 96.76、banter n=96 proxy 69.60。S1 delta -1.76、T1/T2 delta +0.57/+2.90。反応は語彙手がかり/重複の表層分解（cue-only 334 / overlap-only 4 / both 5 / neither 461）、真の話者交代 794/804、single all_A 325/325（パーサ保証）・strict proxy median 100 / mean 96.09。既存データの再計算のみで新規生成0。
- 検証区分:
  - **実測**: DeepSeek生成（OpenCode Go隔離）、ルール/refined評価、GPU T4学習、host-JVMパーサ/Arbiter検証、形式/再試行。
  - **シミュレーション**: API費用/時間別、長時間リプレイ、一部レイテンシ。
  - **UNVERIFIED/UNVALIDATED**: 直接DeepSeek API（0 calls/$0）、人間評価（0名）、Antigravity Neon独立Judge、Android実機E2E、DeepSeek/A6学習利用、事前学習小型日本語Encoder比較。
- 予算: GPU累積 **{gpu_used}/80 CU**（残{gpu_rem}）、Colab残高 **{gpu_bal} CU**（予備30以上）、研究トークン累計 **{total_tokens}/1,000,000,000**、有料API 0/$0、追加CU購入なし。
- 再現: `scripts/` の各スクリプト（`analyze_failures_a72.py`, `analyze_user_response_a72.py`, `analyze_formats_a72.py`, `analyze_banter_single_a72.py`, `analyze_retry_a72.py`, `simulate_cost_long_session_a72.py`, `gpu_improve_models_a72.py`, `gpu_gbdt_a72.py`, `export_android_a72_vectors.py`, `build_human_eval_a72.py`, `reconcile_ledgers_a72.py`, `build_reports_a72.py`）。テストは `tests/` と `android/`。banter/single修正の回帰テストは `tests/test_a72_banter_single_correction.py`、入力来歴は `results/banter_single_provenance_manifest.json`。
""", encoding="utf-8")

    # Stage RESEARCH_STATE
    stage_state = {
        "schema": "engawa-stage-a7_2-research-state-v1",
        "updated": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "stage": "stage_a7_2", "branch": "research/multi-character-dialogue", "status": "researching_unvalidated",
        "base_commit": "17709756", "a7_1_coordination": "A7.1 stage_a7_1 (M-R full run) active concurrently; not stopped/modified/duplicated; A7.2 uses separate directory/files and frozen A7 prompts snapshot.",
        "model": "opencode-go/deepseek-v4.1-flash (OpenCode Go isolated; paid direct API 0/$0)",
        "new_deepseek_experiments": a72_exp,
        "key_results": {
            "a7_failure_taxonomy": {"rows": F.get("total_rows"), "strict_rate": F.get("strict_parse_rate"), "parse_failures": F.get("parse_failure_rows"),
                                     "recoverable_non_destructive": F.get("recoverable_non_destructive_count"), "f16_suspects": F.get("f16_strict_rows")},
            "user_response": {"old_55_9_denominator": "duo strict only", "a7_all_legacy": U.get("a7_existing_all", {}).get("legacy_reply_rate"),
                              "a7_strict_refined": U.get("a7_existing_all", {}).get("refined_reply_rate_strict_only"), "u_strict": U.get("new_u_overall", {}).get("strict_parse_rate"),
                              "u_refined_strict_only": U.get("new_u_overall", {}).get("refined_reply_rate_strict_only"), "stop_ack": f"{U.get('new_u_stop_ack_count')}/{U.get('new_u_stop_n')}",
                              "target_98pct_met_overall": False},
            "formats": {"raw_strict_range": [min(v["raw_strict_rate"] for v in FM.get("formats", {}).values()), max(v["raw_strict_rate"] for v in FM.get("formats", {}).values())],
                        "json_full_normalized": FM.get("formats", {}).get("json_full", {}).get("normalized_strict_rate"), "target_99_5_met_raw": False},
            "retry": {"success": f"{RT.get('success_count')}/{RT.get('n_targets')}", "converted_rows": RT.get("converted_rows")},
            "gpu": {"t4_cu": 0.08, "wall_s": G.get("gpu", {}).get("wall_seconds"), "peak_mb": G.get("gpu", {}).get("peak_gpu_allocated_mb"),
                     "shared_h64_ood": next((r["ood_mean_accuracy"] for r in G.get("models_summary_rows", []) if r["model"] == "shared_mlp_h64_50k"), None),
                     "gru_temporal_ood": G.get("gru_temporal_sequence", {}).get("ood", {}).get("mean_accuracy_7tasks"), "gbdt_10k_ood": GBDT.get("ood_mean_accuracy")},
            "api_savings_30h_cache50_offpeak": sav,
            "long_session": {"virtual_hours": LS.get("simulated_virtual_hours"), "turns": LS.get("virtual_turns_total")},
            "android_host_jvm": {"parser_agree": AND.get("parser_agree"), "vectors": AND.get("vectors"), "user_cases_agree": AND.get("user_decision_agree")},
            "banter_single_corrected": {
                "source": "post-audit F1-F5 correction of analyze_banter_single_a72.py (v2-corrected)",
                "baseline_A_H_single": {"n": base_s.get("n"), "strict_n": base_s.get("strict_n"), "strict_rate": base_s.get("strict_rate"), "single_companion_proxy_100": base_s.get("single_companion_proxy_100")},
                "baseline_A_H_banter": {"n": base_b.get("n"), "strict_n": base_b.get("strict_n"), "strict_rate": base_b.get("strict_rate"), "banter_chemistry_proxy_100": base_b.get("banter_chemistry_proxy_100")},
                "baseline_all12_explicit": {"single_n": BS.get("a7_single_subset_all12_methods_explicit", {}).get("n"), "banter_n": BS.get("a7_banter_subset_all12_methods_explicit", {}).get("n")},
                "deltas_vs_A_H": {k: v.get("proxy_delta_vs_A_H") for k, v in BS.get("new_vs_A_H_baseline", {}).items() if isinstance(v, dict)},
                "all_attempt_strict": {"S1": f"{ns.get('S1_single_natural', {}).get('strict_n')}/{ns.get('S1_single_natural', {}).get('n')}", "T1": f"{nb.get('T1_banter_chemistry', {}).get('strict_n')}/{nb.get('T1_banter_chemistry', {}).get('n')}", "T2": f"{nb.get('T2_long_session_variety', {}).get('strict_n')}/{nb.get('T2_long_session_variety', {}).get('n')}"},
                "lexical_cue_speaker_decomposition_all_a7_duo_strict": {k: decomp.get(k) for k in ["total_transitions", "cue_only", "overlap_only", "both", "neither", "speaker_changes", "speaker_change_rate"]},
                "single_all_A": f"{so.get('all_A_count')}/{so.get('strict_n')} (parser-guaranteed)",
                "single_strict_proxy_median_mean": [so.get("single_proxy_median_100"), so.get("single_proxy_mean_100")],
                "note": "Deterministic surface proxies only; strict-conditional proxies shown beside all-attempt strict rates; not human/semantic validation.",
            },
            "human_eval": {"pairs": HM.get("pairs_total"), "rated": 0, "status": "UNVALIDATED"},
        },
        "budgets": {"gpu_cap": 80, "gpu_used_cu": gpu_used, "gpu_remaining_cu": gpu_rem, "colab_balance_cu": gpu_bal, "colab_reserve_min_cu": 30,
                    "token_cap": 1_000_000_000, "token_measured_total": total_tokens, "token_remaining": 1_000_000_000 - int(total_tokens or 0),
                    "a72_tokens": a72_tokens, "paid_api_calls": 0, "paid_api_usd": 0, "additional_cu_purchase": False},
        "artifacts": ["README.md", "FAILURE_ROOT_CAUSE_REPORT.md", "FAILURE_TAXONOMY.csv", "RECOVERABLE_FAILURES.csv", "EVALUATOR_FALSE_POSITIVE_REPORT.md",
                      "USER_RESPONSE_REPORT.md", "OUTPUT_STABILITY_REPORT.md", "BANTER_QUALITY_REPORT.md", "SINGLE_CHARACTER_REPORT.md",
                      "MULTI_CHARACTER_REPORT.md", "GPU_MODEL_IMPROVEMENT_REPORT.md", "API_COST_REALISTIC_REPORT.md", "LATENCY_OPTIMIZATION_REPORT.md",
                      "HUMAN_BLIND_EVALUATION/", "MODEL_COMPARISON.csv", "LONG_SESSION_REPORT.md", "DIRECT_API_APPROVAL_PLAN.md",
                      "ANDROID_INTEGRATION_HANDOFF.md", "ANTIGRAVITY_HANDOFF.md", "GPU_RESOURCE_LEDGER.json", "RESEARCH_STATE.json",
                      "PROGRESS.md", "FINAL_REPORT.md", "results/", "scripts/", "android/", "tests/",
                      "results/banter_single_provenance_manifest.json"],
        "unverified": ["direct DeepSeek API TTFT/full/usage/cache/billing (0 paid calls; adapter dry-run tested)",
                       "human blind evaluation (UI+60 pairs ready; 0 raters)", "Antigravity Neon independent judge (unavailable)",
                       "Android device/emulator E2E", "pretrained small Japanese encoder comparison (license/download unconfirmed)",
                       "DeepSeek output training/distillation (terms hold)", "A6 human commentary data (rights hold)"],
        "next_priorities": ["Combine U/user-priority + line format + one retry + prompt head fix to approach format 99.5% and P1 response 98%",
                             "Owner approval for direct API Pilot1<=10JPY using adapter; measure real TTFT/usage/cache/billing",
                             "Human evaluation of 60 blind pairs + Antigravity Neon independent judge",
                             "Android device integration/E2E + PSD regression + 6 demos (evidence labels)",
                             "After terms confirmation: real DeepSeek/human labels for GPU distillation; compare pretrained tiny Japanese encoder"],
    }
    (OUT / "RESEARCH_STATE.json").write_text(json.dumps(stage_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # PROGRESS
    (OUT / "PROGRESS.md").write_text(f"""# PROGRESS — Stage A7.2

- 更新: 2026-12-23 JST、ブランチ `research/multi-character-dialogue`、ベース `17709756`。A7.1は別ディレクトリで継続中（停止・改変・重複なし）。
- 今回の新規成果（前サイクルA7からの差分）:
  1. A7失敗450件の原因をF01〜F17へ多ラベル分類し、形式/環境/評価器/品質を分離（`FAILURE_ROOT_CAUSE_REPORT.md`, `FAILURE_TAXONOMY.csv`, `RECOVERABLE_FAILURES.csv`, `EVALUATOR_FALSE_POSITIVE_REPORT.md`）。非破壊抽出80件、評価器誤判定候補162 strict行、旧55.9%の分母混同を確認。
  2. 実DeepSeek追加生成 {a72_exp.get('generation_rows_including_retries', 161)}行（U 61、形式48、S1 12、T1/T2 24、再試行16）、計 {a72_tokens} tokens。ユーザー優先strict内refined応答97.3%・停止2/2、形式raw strict 62.5〜75.0%（99.5%未達）、出力トークン/行を最大約3.5分の1に削減、再試行16→7成功、S1/T1/T2は小規模で明確な改善は未確認。
  3. GPU T4所有セッション（0.08 CU、65.43s、停止確認）で弱ラベル改善研究: 50k scaling、shared h64/par-task/adapter/on-device subset、GRU時系列（84.2% vs MLP 82.3%）、GBDT(10k)83.3%、校正ECE・フォールバック検証。mlp_h64約31KBが容量最良候補、単純ルールフォールバックは逆効果、on-device 36特徴で精度ほぼ維持。
  4. API費用現実的シミュレーション（A7実測分布+2026-12-23公式価格、10/30/60/90/150h単・2人、失敗/再試行/キャッシュ/先読み破棄/履歴成長含む）：30h/cache50/off-peakでbatch4系cost削減約67〜69%、先読みH約55〜60%、J約40%。旧「約70%」をそのまま使わない。102.67仮想時間・18,480ターン長時間リプレイ。
  5. オーナー用ブラインド評価UI（`HUMAN_BLIND_EVALUATION/index.html`、60匿名ペア single30/duo30、吹き出し再生、localStorage中断再開、JSON/CSV出力）。評価者0名（未実施）。
  6. 直接API準備: `direct_api_adapter.py`（dry-run既定、budget guard/kill switch、SSE streaming/TTFT/first-utterance/full/usage/cache/cost）テスト10/10 PASS、`DIRECT_API_APPROVAL_PLAN.md`（Pilot1≤10円/2≤30円/3≤100円の理論callsと推奨上限）。有料APIは0/$0。
  7. Android統合候補: 純Java形式/増分パーサ・ユーザーArbiter・表示スケジューラ。host JVMでパーサ{AND.get('parser_agree')}/{AND.get('vectors')}一致、Arbiter分類/決定{AND.get('user_decision_agree')}/45、増分・スケジューラPASS。実機未実施。
  8. 自律workflow更新: `engawa-autonomous-research.ts` にStage A7.2優先事項・`stage_a7_2`状態読み込み・A7.1非干渉を追記、構文チェックPASS。既存auto-reportの台帳再計算は継続。
  9. G19 scope-3監査F1-F5修正（CPU再計算のみ、新規生成/GPU/有料API 0）: `analyze_banter_single_a72.py`をv2-corrected化。A7_A-Hは方式A-Hのみ（single/banter n=96/96、proxy 96.76/69.60、S1/T1/T2 delta -1.76/+0.57/+2.90）、single/duo表はmode別strict分母、旧reactionは語彙手がかり/重複分解（cue-only 334/overlap-only 4/both 5/neither 461）で意味的反応としない、adjacent_change_rateは真の話者交代（794/804）、single proxyはstrict-conditional形式/パース/呼びかけ代理としてall_A 325/325とcore75を分離。回帰テストとprovenance manifestを追加。
- 実測と推定の区別: 実DeepSeek生成/ルール・refined評価/GPU/host JVM/再試行は実測。API費用・時間別・長時間・一部レイテンシはシミュレーション。直接API/人間/独立Judge/Android実機/学習利用はUNVERIFIED/保留。
- 予算: GPU {gpu_used}/80 CU（残{gpu_rem}）、Colab残高{gpu_bal} CU（予備30以上）、研究トークン{total_tokens}/1B、有料API 0/$0、追加CU購入なし。所有Colabセッション停止確認。
- 次: 形式+再試行+プロンプトの反復（99.5%/98%目標）、直接API承認後Pilot、人間評価60ペア、Android実機、利用条件確認後の蒸留/実ラベル学習。
""", encoding="utf-8")

    # FINAL
    (OUT / "FINAL_REPORT.md").write_text(f"""# FINAL_REPORT — Stage A7.2 DeepSeek会話品質改善・高速化・実用化

- 日付: 2026-12-23 JST、ブランチ `research/multi-character-dialogue`（ベースコミット `17709756`、**main未統合**、製品コード/PSD/既定ON/Irodori TTS変更なし）。A7.1作業とは非競合（別ディレクトリ、停止/初期化なし）。
- 方針: 実DeepSeek会話生成・評価・改善を中心に、GPUを軽量判断モデルへ、直接有料APIは0 calls/$0のまま準備のみ。

## 実施結果（要点）
| 領域 | 実測結果 | 状態 |
|---|---|---|
| 失敗原因分析 | A7 920行: strict 644/920(70.0%)、parse失敗276（空156/埋込JSON80/JSON構文37/メタ26等）、非破壊抽出80、F16誤判定候補162 strict行、旧55.9%はduo strict限定 | 完了（ルール/ヒューリスティック） |
| ユーザー応答 | 旧55.9%の分母混同を特定。A7全行legacy43.8%/strict内legacy60.9%/strict内refined96.8%。U実生成61行: strict60.7%、strict内refined97.3%、停止2/2了解、P1 strict内95-97%。全行はparse失敗で59%。目標98%は未達 | 実測（形式失敗が律速） |
| 出力形式安定化 | 6形式×8シーン=48実生成: raw strict 62.5〜75.0%（99.5%未達）、非破壊正規化json_full 75→87.5%、行形式はoutput/有効行を約1/2.5〜1/3.5に削減。再試行16→7成功(43.8%) | 実測・改善余地大 |
| 掛け合い/1人 | A7 duo-only proxy: banter最良K74.2、single-only最良B99.1（表層ヒューリスティック）。A-Hベースライン（n=96/96）: banter 69.60、single 96.76。T1/T2 proxy70.2/72.5 = **+0.57/+2.90**（小規模・proxy分母10）、S1 全試行strict50%（6/12）・strict-conditional proxy95 = **-1.76**（core75 70.0）。語彙手がかり/重複は意味的反応ではなくcue-only334/overlap-only4/both5/neither461、真の話者交代794/804、single all_A325/325パーサ保証・proxy median100/mean96.09 | 実測・ヒューリスティック修正済み・人間評価待ち |
| GPU | T4 0.08 CU/65.43s/peak85.45MB/停止確認。shared h64 OOD83.1%、adapter83.5%、per-task83.4%、on-device83.0%、GRU時系列84.2% vs MLP-last82.3%、GBDT(10k)83.3%。model保存。合成弱ラベルのみ | 実測（合成弱ラベル） |
| API費用 | 公式価格(2026-12-23)＋A7実測分布で30h/cache50/off-peak: batch4系cost削減約67-69%、先読みH約55-60%、J約40%。10/30/60/90/150h×単/2人。実請求は未検証 | シミュレーション |
| 長時間 | 11ジャンル×2モード×10/30/60/180分、102.67仮想時間・18,480ターン加速リプレイ。ユーザー応答97-98%・先読み未使用6-8% | 加速シミュレーション |
| 人間評価UI | 匿名60ペア(single30/duo30)、吹き出し再生/150-600ms/比較ボタン/6観点/自由記述/localStorage/JSON・CSV | 準備完了・評価者0名(未実施) |
| 直接API | dry-run adapter（SSE/TTFT/first-utterance/full/usage/cache/cost/budget guard/kill switch）テスト10/10、Pilot≤10/30/100円計画 | 準備完了・0 calls/$0 |
| Android候補 | 純Java形式/増分パーサ、ユーザーArbiter、表示スケジューラ。host JVMパーサ145ベクトル一致、Arbiter45/45、増分/スケジューラPASS | host JVMのみ・実機未実施 |
| 自律workflow | autonomous-researchにA7.2優先・stage_a7_2状態・A7.1非干渉を統合、構文PASS。auto-report台帳再計算継続 | 更新済み |

## 実測 / シミュレーション / 未検証の分離
- **実測**: OpenCode Go隔離セッションのDeepSeek生成（A7 920 + A7.2 {a72_exp.get('generation_rows_including_retries', 161)}行、追加{a72_tokens} tokens）、ルール/refined評価、再試行、GPU T4学習、host-JVM Android候補検証。
- **シミュレーション**: API費用/月間時間別、長時間リプレイ、一部レイテンシ・表示間隔。
- **未検証/保留（UNVERIFIED/UNVALIDATED）**: 直接DeepSeek APIのTTFT/full/usage/cache/請求（0 calls/$0）、人間評価（0名）、Antigravity Neon独立Judge、Android実機/エミュレータE2E・PSD回帰、DeepSeek/A6データの学習利用、事前学習小型日本語Encoder比較。ルール評価・合成弱ラベル・T3 wall・host JVMを実機/API/人間の結果として扱わない。

## 予算
- GPU累積 **{gpu_used}/80 CU**（残{gpu_rem}、予備30以上、balance {gpu_bal} CU、active 0、所有セッション停止済み）。有料API 0/$0。追加CU購入なし。
- 研究トークン **{total_tokens}/1,000,000,000**（A7.2追加{a72_tokens}、残{1_000_000_000 - int(total_tokens or 0)}）。stream probe 4 callsのtokensは未計測として除外（捏造しない）。

## 必須成果物（すべて保存）
`README.md`, `FAILURE_ROOT_CAUSE_REPORT.md`, `FAILURE_TAXONOMY.csv`, `RECOVERABLE_FAILURES.csv`, `EVALUATOR_FALSE_POSITIVE_REPORT.md`, `USER_RESPONSE_REPORT.md`, `OUTPUT_STABILITY_REPORT.md`, `BANTER_QUALITY_REPORT.md`, `SINGLE_CHARACTER_REPORT.md`, `MULTI_CHARACTER_REPORT.md`, `GPU_MODEL_IMPROVEMENT_REPORT.md`, `API_COST_REALISTIC_REPORT.md`, `LATENCY_OPTIMIZATION_REPORT.md`, `HUMAN_BLIND_EVALUATION/`, `MODEL_COMPARISON.csv`, `LONG_SESSION_REPORT.md`, `DIRECT_API_APPROVAL_PLAN.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `GPU_RESOURCE_LEDGER.json`, `RESEARCH_STATE.json`, `PROGRESS.md`, `FINAL_REPORT.md`。再現スクリプト・設定・データ・ログ・モデル・テストは `scripts/`, `data/`, `results/`, `android/`, `tests/`。

## 次の優先順位
1. **Uプロンプト×行形式×失敗1回再試行×先頭固定**の統合反復で形式成功率・P1応答率を引き上げ、99.5%/98%目標を再測（現状未達）。
2. オーナー承認後の直接API Pilot1（≤10円）で、adapterを使い実TTFT/first-utterance/full/usage/cache/請求を実測し、T3 wall・シミュレーション・本番速度を分離更新。
3. 人間ブラインド評価60ペア・Antigravity Neon独立Judgeを実施し、ルール代理ではなく満足度で採否。
4. Android実機E2E（Arbiter/増分パーサ/表示スケジューラ/T3ExpressionBridge/PSD18表情回帰、割込み≤100ms・間隔150-600ms・電池/温度、6デモ証拠区分明示）。
5. 利用条件確認後の実会話ラベル蒸留・小型日本語Encoder比較、GPUモデルのAndroid移植（候補: shared_mlp_h64 約31KB / GRU52.5KB、GBDTは容量過大で保留）。
""", encoding="utf-8")

    print("A72_REPORTS_DONE", json.dumps({"out": str(OUT), "files": sorted(p.name for p in OUT.glob("*.md"))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
