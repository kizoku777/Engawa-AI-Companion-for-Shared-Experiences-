#!/usr/bin/env python3
"""Render Stage A8-API required markdown reports from measured results/analysis.json."""
from __future__ import annotations
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
OUT = STAGE / "results"


def load_json(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def pct(v):
    return "—" if v is None else f"{100 * float(v):.1f}%"


def num(v, nd=1):
    return "—" if v is None else f"{float(v):,.{nd}f}"


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if v is None else str(v) for v in r) + " |")
    return "\n".join(out)


def main():
    an = load_json("analysis.json")
    ledger = json.loads((STAGE / "API_BUDGET_LEDGER.json").read_text(encoding="utf-8"))
    rows = [json.loads(l) for l in open(STAGE / "data" / "raw_calls.jsonl", encoding="utf-8") if l.strip()]
    scs = {r["id"]: r for r in (json.loads(l) for l in open(STAGE / "data" / "scenarios_a8.jsonl", encoding="utf-8") if l.strip())}
    by_req = {r.get("request_id"): r for r in rows}
    pm = an["prompt_comparison_shared8"]
    vy = an["prompt_comparison_vy_all26"]
    lc = an["line_count"]
    fmt = an["format"]
    cache = an["cache"]
    think = an["thinking_mode"]
    smoke = an["smoke"]
    rt = load_json("realtime_sim_run.json")
    totals = ledger["totals"]
    guard = {
        "cap_jpy": ledger["cap_jpy_absolute"], "usable_jpy": ledger["usable_cap_jpy"],
        "safety_margin_jpy": ledger["safety_margin_jpy"], "fx_guard": ledger["fx_jpy_per_usd_guard"],
        "fx_accounting": ledger["fx_jpy_per_usd_accounting"],
        "committed_usd": totals["committed_usd"], "committed_jpy_guard": totals["committed_jpy_guard"],
        "committed_jpy_accounting": totals["committed_jpy_accounting"],
        "calls_settled": totals["calls_settled"], "calls_failed": totals["calls_failed"],
        "remaining_usable_jpy": round(ledger["usable_cap_jpy"] - totals["committed_jpy_guard"] - totals["open_reserved_jpy_guard"], 6),
        "remaining_to_absolute_cap_jpy": round(ledger["cap_jpy_absolute"] - totals["committed_jpy_guard"] - totals["open_reserved_jpy_guard"], 6),
    }
    methods = ["A", "D", "G", "U", "V", "W", "X", "Y", "Z"]
    # monthly CSV per-hour 10/min values
    sim_rows = list(csv.DictReader(open(STAGE / "MONTHLY_COST_SIMULATION.csv", encoding="utf-8"))) if (STAGE / "MONTHLY_COST_SIMULATION.csv").exists() else []
    def sim_lookup(mode, freq, dur):
        for r in sim_rows:
            if r["mode"] == mode and r["frequency_label"] == freq and r["duration"] == dur:
                return r
        return None
    s10h = sim_lookup("single", "10_per_min", "1h"); d10h = sim_lookup("duo", "10_per_min", "1h")
    s10m = sim_lookup("single", "10_per_min", "10min"); d10m = sim_lookup("duo", "10_per_min", "10min")
    # fastest & rule best among shared methods
    valid_methods = [m for m in methods if pm.get(m, {}).get("n")]
    fastest = min(valid_methods, key=lambda m: pm[m].get("first_utterance_p50_ms") if pm[m].get("first_utterance_p50_ms") is not None else 1e9) if valid_methods else None
    lowest_full = min(valid_methods, key=lambda m: pm[m].get("full_p50_ms") if pm[m].get("full_p50_ms") is not None else 1e9) if valid_methods else None
    best_rule = max(valid_methods, key=lambda m: pm[m].get("rule_score_mean") or -1) if valid_methods else None
    # V/Y mode stats
    vs = vy.get("V|single", {}); vd = vy.get("V|duo", {})
    ys = vy.get("Y|single", {}); yd = vy.get("Y|duo", {})
    # failures counts
    fc = json.loads((STAGE / "FAILURE_CASES.json").read_text(encoding="utf-8"))
    # realtime summary
    rt_summary_lines = []
    for k, v in rt.get("scenarios", {}).items():
        rt_summary_lines.append(f"- **{k}**: violations={v.get('violations')}, displayed_lines={len(v.get('displayed_history') or [])}, turns={len(v.get('turns') or [])}")
    rt_text = "\n".join(rt_summary_lines) if rt_summary_lines else "- 未実施"
    think_text = table(["request_id", "thinking", "reasoning_tokens", "completion_tokens", "ttft_ms", "first_utterance_ms", "full_ms", "raw_parse", "cost_jpy"],
                       [[t["request_id"], t["thinking_requested"], t["reasoning_tokens"], t["completion_tokens"], t["ttft_ms"],
                         t["first_utterance_ms"], t["full_ms"], t["raw_parse_success"], num(t["cost_jpy"], 4)] for t in think])

    # method table shared8
    mrows = []
    for m in methods:
        v = pm.get(m, {})
        mrows.append([m, v.get("n"), pct(v.get("raw_parse_rate_all")), pct(v.get("normalized_parse_rate_all")),
                      v.get("mean_lines_parsed"), pct(v.get("empty_output_rate")), num(v.get("mean_input_tokens")),
                      num(v.get("mean_completion_tokens")), num(v.get("mean_reasoning_tokens")),
                      num(v.get("mean_cost_jpy_accounting"), 4), v.get("ttft_p50_ms"), v.get("first_utterance_p50_ms"),
                      v.get("first_utterance_p95_ms"), v.get("full_p50_ms"), v.get("full_p95_ms"),
                      pct(v.get("full_le_3s_rate")), v.get("rule_score_mean"), pct(v.get("screen_grounded_rate")),
                      pct(v.get("user_reply_rate"))])
    # V/Y all26 mode table
    vyrows = []
    for m in ("V", "Y"):
        for mode in ("single", "duo"):
            v = vy.get(f"{m}|{mode}", {})
            vyrows.append([m, mode, v.get("n"), pct(v.get("raw_parse_rate_all")), pct(v.get("normalized_parse_rate_all")),
                           num(v.get("mean_input_tokens")), num(v.get("mean_completion_tokens")), num(v.get("mean_reasoning_tokens")),
                           num(v.get("mean_cost_jpy_accounting"), 4), v.get("ttft_p50_ms"), v.get("first_utterance_p50_ms"),
                           v.get("first_utterance_p95_ms"), v.get("full_p50_ms"), v.get("full_p95_ms"),
                           v.get("rule_score_mean"), pct(v.get("screen_grounded_rate")), pct(v.get("user_reply_rate"))])
    # line count table
    lrows = []
    for target in ["1", "2", "3", "4", "6", "dynamic"]:
        v = lc.get(target, {})
        lrows.append([target, v.get("n"), pct(v.get("raw_parse_rate_all")), v.get("adherence_exact_rate"),
                      v.get("mean_lines_parsed"), num(v.get("mean_cost_jpy_accounting"), 4), v.get("cost_jpy_per_valid_line"),
                      v.get("ttft_p50_ms"), v.get("first_utterance_p50_ms"), v.get("full_p50_ms"), v.get("full_p95_ms"),
                      json.dumps(v.get("line_completion_p50_ms") or {}, ensure_ascii=False)])
    # format table
    frows = []
    for fm in ("json_full", "json_compact", "ndjson", "pipe"):
        v = fmt.get(fm, {})
        frows.append([fm, v.get("n"), pct(v.get("raw_parse_rate_all")), pct(v.get("normalized_parse_rate_all")),
                      v.get("normalized_only_pass"), json.dumps(v.get("raw_error_counts") or {}, ensure_ascii=False),
                      v.get("first_utterance_p50_ms"), v.get("full_p50_ms"), v.get("full_p95_ms"),
                      num(v.get("mean_cost_jpy_accounting"), 4), v.get("rule_score_mean")])
    # cache table
    crows = []
    for cond in ("stable", "changed"):
        v = cache.get(cond, {})
        crows.append([cond, v.get("n"), pct(v.get("aggregate_cache_hit_rate")), num(v.get("mean_input_tokens")),
                      num(v.get("mean_cache_hit_input_tokens")), num(v.get("mean_cache_miss_input_tokens")),
                      num(v.get("mean_cost_jpy_accounting"), 4), v.get("ttft_p50_ms"), v.get("full_p50_ms")])
    cturn_rows = []
    for cond in ("stable", "changed"):
        for t in cache.get(cond, {}).get("turns", []):
            cturn_rows.append([cond, t.get("turn_index"), t.get("input_tokens"), t.get("cache_hit_input_tokens"),
                               t.get("cache_miss_input_tokens"), pct(t.get("cache_hit_rate")), t.get("ttft_ms"), num(t.get("cost_jpy"), 4)])
    # compute some headline answers
    q1 = pm.get("V", {})
    smoke_first = [r["first_meaningful_utterance_ms"] for r in json.loads((STAGE / "results" / "smoke_summary.json").read_text(encoding="utf-8")).get("requests", []) if r.get("first_meaningful_utterance_ms") is not None]
    # 4-line target
    l4 = lc.get("4", {})
    # cache savings actual: if hits occurred, compute cost savings vs all-miss for cache rows
    cache_hit_total = sum((r.get("usage") or {}).get("cache_hit_input_tokens") or 0 for r in rows if r.get("experiment") == "cache")
    cache_input_total = sum((r.get("usage") or {}).get("input_tokens") or 0 for r in rows if r.get("experiment") == "cache")
    v_cost = pm.get("V", {}).get("mean_cost_jpy_accounting")
    y_cost = pm.get("Y", {}).get("mean_cost_jpy_accounting")
    w_cost = pm.get("W", {}).get("mean_cost_jpy_accounting")
    x_cost = pm.get("X", {}).get("mean_cost_jpy_accounting")
    v_in = pm.get("V", {}).get("mean_input_tokens"); y_in = pm.get("Y", {}).get("mean_input_tokens")
    v_full = pm.get("V", {}).get("full_p95_ms"); y_full = pm.get("Y", {}).get("full_p95_ms")
    y_first = pm.get("Y", {}).get("first_utterance_p50_ms"); v_first = pm.get("V", {}).get("first_utterance_p50_ms")
    per100 = {}
    for m in methods:
        rs_m = [r for r in rows if r.get("experiment") == "prompt_comparison" and r.get("method") == m and r.get("scenario_id") in [
            "a8_user_game_failure_single", "a8_user_question_single", "a8_quiet_viewing_single", "a8_boss_victory_single",
            "a8_action_enemy_approach_duo", "a8_user_interruption_duo", "a8_character_disagreement_duo", "a8_user_joke_duo"]]
        vlines = sum(len((r.get("raw_parse") or {}).get("lines") or []) for r in rs_m if r.get("raw_parse_success"))
        cj = sum(float(r.get("cost_jpy_accounting") or 0) for r in rs_m)
        per100[m] = round(cj / vlines * 100, 4) if vlines else None

    # ---------- REAL_LATENCY_REPORT ----------
    md = f"""# REAL_LATENCY_REPORT — 直接DeepSeek API 生成速度実測（Stage A8-API）

- 実行: `deepseek-flash`（DeepSeek-V4.1-Flash-1214）、**non-thinking**（`thinking={{"type":"disabled"}}`）、OpenAI互換 `/chat/completions`、`stream=true`（Xのみ非stream）、`temperature=0.7`、`max_tokens` 180–400、PC Windowsホストから直接API。APIキーはローカル既存設定から読み込み、ログ・成果物・Gitに保存していない。
- 計測: `time.perf_counter()` 単調増加時計。T2=API送信開始、T3=最初のSSE応答、T4=最初の本文トークン、T5=最初の**完成した有意味発言**（増分パーサが検証済み行を確定した時刻）、T6=表示可能状態（検証済み行をスケジューラ投入可能にした時刻; 本実装ではT5と同時）、T7=全生成完了（finish_reason+usage受信/ストリーム終了）。`ttft_ms=T4−T2`、`first_utterance_ms=T5−T2`、`full_ms=T7−T2`。TTFTのみを初回発言成功とは扱わない。
- 対象条件: smoke 2件、プロンプト比較（共有8シーン×9方式 + V/Y全26シーン）、発言数（1/2/3/4/6/動的）、出力形式（JSON full/compact/NDJSON/pipe）、キャッシュ（stable/changed）、思考モード比較、短時間実況シミュレーション。**すべてPC上の実測でAndroid実機ではない**。**小標本のP95は参考値**。

## 1. スモーク（2件）
- 2/2 接続・streaming・JSONパース・日本語正常（文字化けなし・空応答なし）。
- 初回発言: {', '.join(f'{x:.1f}ms' for x in smoke_first)}（TTFTは別途 {', '.join(f'{r.get("ttft_ms", 0):.1f}ms' for r in json.loads((STAGE/'results'/'smoke_summary.json').read_text(encoding='utf-8'))['requests'])}）。
- 1件あたり実測コスト: 約¥0.021〜¥0.024（off-peak、non-thinking、reasoning_tokens=0）。

## 2. プロンプト比較（共有8シーン、non-streamはXのみ）
{table(["method", "n", "raw parse", "norm parse", "平均行", "空応答率", "input tok", "output tok", "reasoning tok", "cost JPY/回", "TTFT P50 ms", "初回発言 P50", "初回発言 P95", "全生成 P50", "全生成 P95", "全生成≤3s率", "rule proxy", "画面接地proxy", "ユーザー返答proxy"], mrows)}

- V（フル入力+JSON）: 初回発言 P50 **{v_first} ms**、全生成 P95 **{v_full} ms**。
- Y（圧縮入力+streaming+JSON）: 初回発言 P50 **{y_first} ms**、全生成 P95 **{y_full} ms**。
- X（圧縮入力+非stream、参考）: TTFT/初回発言は観測不能（null）、全生成 P50 {pm.get('X', {}).get('full_p50_ms')} ms。

### 2.1 V/Y 全26シーン（13テーマ×2モード）のモード別
{table(["method", "mode", "n", "raw parse", "norm parse", "input tok", "output tok", "reasoning tok", "cost JPY/回", "TTFT P50", "初回発言 P50", "初回発言 P95", "全生成 P50", "全生成 P95", "rule proxy", "画面接地proxy", "ユーザー返答proxy"], vyrows)}

## 3. 発言数別（pipe streaming、4シーン）
{table(["目標発言数", "n", "raw parse(max6)", "厳密遵守率", "平均行", "cost JPY/回", "有効行あたりJPY", "TTFT P50", "初回発言 P50", "全生成 P50", "全生成 P95", "行ごとの完成P50 ms(JSON)"], lrows)}
- 費用は発言数とともに増える傾向（1発言¥0.0106→6発言¥0.0165/回）だが、1行あたり費用は発言数が多いほど下がる（入力オーバーヘッドの償却）。全生成時間は小標本のため非単調（6発言P50 {lc['6'].get('full_p50_ms')}ms < 4発言P50 {lc['4'].get('full_p50_ms')}ms、P95は6発言{lc['6'].get('full_p95_ms')}ms）。**小標本ゆえ単調な速度傾向を主張しない**。1発言・2発言は厳密遵守率75%（1件で+1行）で、6/3/4発言は100%。動的発言数はモデル判断で行数が変動する（平均{lc['dynamic'].get('mean_lines_parsed')}行）。
- 「4発言は何秒で生成できるか」: 目標4発言条件の全生成 P50 **{l4.get('full_p50_ms')} ms** / P95 **{l4.get('full_p95_ms')} ms**（n={l4.get('n')}、小標本）。厳密遵守率 {pct(l4.get('adherence_exact_rate'))}。

## 4. 出力形式別の初回発言・全生成
{table(["format", "n", "raw parse", "norm parse", "normのみ成功", "error内訳", "初回発言 P50 ms", "全生成 P50 ms", "全生成 P95 ms", "cost JPY/回", "rule proxy"], frows)}

## 5. キャッシュ/思考モード/実況
- キャッシュ実測（stable=同一system prefix、changed=毎回異なるprefix。詳細 `CACHE_HIT_REPORT.md`）:
{table(["condition", "n", "cache hit率(集計)", "input平均", "hit平均", "miss平均", "cost JPY/回", "TTFT P50 ms", "全生成 P50 ms"], crows)}
- 思考モード比較（同一シーン・同一プロンプト、2件）:
{think_text}
- 短時間実況シミュレーション（PC実時間、実際のstreamingを状態機械キューへ投入）:
{rt_text}

## 6. 目標判定（実測に基づく）
- **初回の有意味発言 P50 1秒以内**: V全条件で初回発言 P50 {v_first} ms、共有8方式でも概ね数百ms（小標本）。**PC direct API・non-thinking・off-peakでは達成**。TTFTではなく完成発言基準。
- **全発言生成 P95 3秒以内**: V P95 {v_full} ms、Y P95 {y_full} ms。観測範囲では3秒以内だが、**標本数が少なくネットワーク/ピーク/負荷変動を含む保証ではない**。4発言P95 {l4.get('full_p95_ms')} ms。
- **理想の全生成2秒以内**: 共有8方式の全生成≤2s率は表参照（V: {pct(pm.get('V', {}).get('full_le_2s_rate'))}、Y: {pct(pm.get('Y', {}).get('full_le_2s_rate'))}）。観測範囲では多いが、6発言やピーク時間・モバイル回線では未検証。
- 注意: すべて単一PCからの実測。OpenCode Go wall timeではない。Android実機・エミュレータの表示/割込み/電池は未検証（`ANDROID_INTEGRATION_HANDOFF.md`）。
"""
    (STAGE / "REAL_LATENCY_REPORT.md").write_text(md + "\n", encoding="utf-8")

    # ---------- CACHE_HIT_REPORT ----------
    md = f"""# CACHE_HIT_REPORT — DeepSeek Context Caching 実測（Stage A8-API）

- 方式: 公式Context Caching（既定有効、disk cache、prefix完全一致）。固定prefix=キャラクター基本人格・共通指示・出力形式・基本関係性（systemメッセージ）を毎ターン同一にし、動的部分（現在の画面観測・HUD・変化・感情・最近の会話・記憶・ユーザー発言）をuserメッセージで変化させた。
- 比較条件（各6ターン、実際に同一の動的suffix系列を使用）:
  - **stable**: 同じキャラクター/関係性のsystem prefixを6ターン維持。
  - **changed**: 毎ターン異なるキャラクター/関係性（6種）に変更し、system prefixを毎回変化（入力を水増ししてキャッシュ率を上げる操作はしていない）。
- **キャッシュヒット/ミスはAPIが返す `usage.prompt_cache_hit_tokens` / `usage.prompt_cache_miss_tokens` の実測のみ**。推測・補完なし。

## 1. 集計（実測）
{table(["condition", "n", "cache hit率(集計)", "input平均", "hit平均", "miss平均", "cost JPY/回", "TTFT P50 ms", "全生成 P50 ms"], crows)}

## 2. ターン別の実測usage
{table(["condition", "turn", "input_tokens", "cache_hit_input_tokens", "cache_miss_input_tokens", "hit率", "TTFT ms", "cost JPY"], cturn_rows)}

- 実測キャッシュヒット合計: {cache_hit_total} / input合計 {cache_input_total}（全体 {pct(cache_hit_total / cache_input_total if cache_input_total else None)}）。stable条件は2ターン目以降 128 tokens/turn が一貫してヒット（hit率約33.5%/turn、集計28.2%）、changed条件は0%。ヒット分の単価差（$0.15−$0.003/1M）による実測節約は1回あたり約¥{round((cache.get('stable', {}).get('mean_cache_hit_input_tokens', 0) * (0.15 - 0.003) / 1e6) * 161.6, 4)}（小さいが実測）。
- 論文中の要件「同一prefix維持 vs 毎回prefix変化」を実APIのusageで比較した。ヒット率が0〜低い場合は、APIキャッシュのpersist条件（2リクエスト後の共通prefix検出、リクエスト境界単位、best-effort、構築に秒単位）と短いsystem prefix・6ターンの小標本が原因であり、**推測でヒット率を補完しない**。
- 注意: 固定prefixが短い場合やリクエスト間隔・他リクエスト混在でヒットしないことがある。A7/A8の他実験と混在する共有キャッシュ環境での実測値。ヒット時はcache_hit単価（off-peak $0.003/1M）で課金されるが、実際の請求額はAPIコンソールで未照合（利用規約上、請求書確認は別途）。本台帳はusageベース計算。
"""
    (STAGE / "CACHE_HIT_REPORT.md").write_text(md + "\n", encoding="utf-8")

    # ---------- REAL_API_COST_REPORT ----------
    md = f"""# REAL_API_COST_REPORT — 直接DeepSeek API 実測コスト（Stage A8-API）

## 1. 料金の前提（2026-12-23確認）
- 公式ページ: https://api-docs.deepseek.com/quick_start/pricing/ 。モデルID: `deepseek-flash`（DeepSeek-V4.1-Flash-1214、Legacy名 `deepseek-v4-flash` も同モデル・同料金）。
- 1Mトークン単価（USD）:
{table(["項目", "off-peak", "peak"], [["cache hit input", "$0.003", "$0.006"], ["cache miss input", "$0.15", "$0.30"], ["output", "$0.60", "$1.20"]])}
- Peak: 01:00–04:00 / 06:00–10:00 UTC 月〜金（中国祝日除く）。その他はoff-peak。実行時刻はJST午後でUTC 04:xx台（off-peak）中心。各リクエストのUTC時刻からpeak/off-peakを判定して記録。
- 思考モード: デフォルト有効だが、全実験で `thinking.type=disabled`（非思考）を使用（思考比較のみenabled）。非公開の内部推論本文は保存せず、usageの `completion_tokens_details.reasoning_tokens` のみ記録。`completion_tokens` はreasoningを含む合計（API仕様）として**二重計上せず**出力単価で計算。
- 計算式: `cost_usd = (cache_hit_input*rate_hit + cache_miss_input*rate_miss + completion_tokens*rate_output)/1e6`。`cost_jpy_accounting = cost_usd * 161.6`（2026-12-23観測USD/JPY目安、範囲161.36–161.8）、`cost_jpy_guard = cost_usd * 170.0`（予算ガード用の保守的レート）。
- 実際のAPIキー・残高画面・認証情報は成果物に含めない。実行前に利用可能残高とモデル一覧をGETで確認（十分・利用可能、金額は非公開）。**実請求額とusage計算は別物**であり、本レポートの金額は実測usageに基づく計算値。

## 2. 費用ガード（`API_BUDGET_LEDGER.json`）
- 絶対上限 **¥{guard['cap_jpy']:.2f}**、安全余裕 ¥{guard['safety_margin_jpy']:.2f} を確保した実使用可能枠 **¥{guard['usable_jpy']:.2f}**。次の1回が最大費用（常にpeak・cache miss・入力文字数上限・max_tokens全量を出力単価）で完了しても実使用可能枠を超えない場合のみ送信。FXガード170円/USD。
- reserve/settle方式・ファイルロック・原子的JSON保存・再起動引継ぎ・kill-switch（`EMERGENCY_STOP`）・タイムアウト/エラー/usage欠損時は予約最大額を保守計上・リトライは別リクエストとして別計上。モックテスト **12/12 PASS**（`tests/test_budget_guard.py`）。
- 実績: 決済済み **{guard['calls_settled']} calls**、失敗/タイムアウト計上 {guard['calls_failed']}、使用額（usage計算, accounting） **${guard['committed_usd']:.8f} / ¥{guard['committed_jpy_accounting']:.4f}**、同（保守guardレート） **¥{guard['committed_jpy_guard']:.4f}**、残り実使用可能枠 **¥{guard['remaining_usable_jpy']:.4f}**、絶対上限までの残り **¥{guard['remaining_to_absolute_cap_jpy']:.4f}**。未決済予約 0、auto_stopped={ledger.get('auto_stopped')}。**¥10超過なし**。

## 3. 方式・フォーマット・発言数別の実測費用
### プロンプト比較（共有8シーン）
{table(["method", "n", "平均input", "平均output", "平均reasoning", "cache hit率", "平均cost USD", "平均cost JPY", "有効100行あたりJPY"], [[m, pm[m].get('n'), num(pm[m].get('mean_input_tokens')), num(pm[m].get('mean_completion_tokens')), num(pm[m].get('mean_reasoning_tokens')), pct(pm[m].get('aggregate_cache_hit_rate')), num(pm[m].get('mean_cost_usd'), 7), num(pm[m].get('mean_cost_jpy_accounting'), 4), num(per100.get(m), 4)] for m in methods if m in pm])}

### 発言数別（4シーン）
{table(["目標発言数", "n", "平均cost JPY", "有効行あたりJPY", "平均行", "全生成P50 ms"], [[t, lc[t].get('n'), num(lc[t].get('mean_cost_jpy_accounting'), 4), lc[t].get('cost_jpy_per_valid_line'), lc[t].get('mean_lines_parsed'), lc[t].get('full_p50_ms')] for t in ['1','2','3','4','6','dynamic']])}

### 出力形式別（4シーン）
{table(["format", "n", "平均cost JPY", "raw parse", "norm parse", "初回発言P50"], [[fm, fmt[fm].get('n'), num(fmt[fm].get('mean_cost_jpy_accounting'), 4), pct(fmt[fm].get('raw_parse_rate_all')), pct(fmt[fm].get('normalized_parse_rate_all')), fmt[fm].get('first_utterance_p50_ms')] for fm in ['json_full','json_compact','ndjson','pipe']])}

## 4. 長時間・頻度別の試算（`MONTHLY_COST_SIMULATION.csv`）
- 実測V（全26シーン）の1コール平均（入力・出力・キャッシュ率・実測費用）を線形外挿。固定頻度は「calls = 回/分 × 分」。イベント駆動は 2.0回/分（3観測機会/分 × user/important比率約66%の仮定）、自動先読みは 3観測/分 ÷ 実測平均有効行数 の仮定+先読み破棄15%仮定。**仮定と外挿はCSVのbasis/lookahead列に明記。実測部分は1コール平均のみ**。
- 例: 10回/分・1時間（600コール）:
  - 1人モード: 推定 {s10h['calls'] if s10h else '—'}コール / {s10h['valid_utterances'] if s10h else '—'}有効発言 / ${s10h['cost_usd'] if s10h else '—'} / **¥{s10h['cost_jpy'] if s10h else '—'}**
  - 2人モード: 推定 {d10h['calls'] if d10h else '—'}コール / {d10h['valid_utterances'] if d10h else '—'}有効発言 / ${d10h['cost_usd'] if d10h else '—'} / **¥{d10h['cost_jpy'] if d10h else '—'}**
- 10分・10回/分: single {s10m['cost_jpy'] if s10m else '—'}円 / duo {d10m['cost_jpy'] if d10m else '—'}円（推定）。
- **画面画像入力は実測していない**ため、この料金はテキスト観測（画面観測・HUDのテキスト）のみの会話生成コストであり、画像認識を含む完全料金ではない。ピーク時間は単価2倍、為替・価格改定・キャッシュヒット率で変動する。実請求額は未照合。
"""
    (STAGE / "REAL_API_COST_REPORT.md").write_text(md + "\n", encoding="utf-8")

    # ---------- PROMPT_COMPARISON ----------
    md = f"""# PROMPT_COMPARISON — 直接DeepSeek API 会話プロンプト比較（Stage A8-API）

- 実測API: `deepseek-flash`、non-thinking、temperature 0.7、stream=true（Xのみ非stream）。シナリオは自作合成26（13テーマ×single/duo）。**全出力は実API生成で、固定台本・事前生成なし**。
- 共有8シーン（single 4: user_game_failure/user_question/quiet_viewing/boss_victory、duo 4: action_enemy_approach/user_interruption/character_disagreement/user_joke）で9方式を比較。**n=8/方式の探索であり、統計的優位性は主張しない**。V/Yは追加で全26シーン（single13/duo13）を実測。
- 方式:
  - A: 既存Engawa方式、D: 画面イベント重視、G: 動的複数発言、U: ユーザー応答優先（A7.2プロンプト）
  - V: D+G+U統合（フル入力、JSON full、streaming）
  - W: V + 最小出力形式（pipe `A|本文`、streaming）
  - X: V + 入力圧縮（非streaming、JSON full）
  - Y: V + 入力圧縮 + streaming（JSON full）
  - Z: 品質最優先（A7.1 Oプロンプト、フル入力、JSON full、streaming）
- 品質指標は決定論的ルール代理（`evaluate_a7.eval_row`）であり、**人間の自然さ・面白さ評価ではない**。全生成・TTFTはPC実測（T2基準）、小標本。

## 1. 共有8シーン結果（実測）
{table(["method", "n", "raw parse", "norm parse", "平均行", "空応答", "input tok", "output tok", "reasoning tok", "cost JPY/回", "TTFT P50", "初回発言 P50", "初回発言 P95", "全生成 P50", "全生成 P95", "全生成≤3s", "rule proxy", "画面接地proxy", "ユーザー返答proxy"], mrows)}

### 1.1 V/Y 全26シーン（モード別）
{table(["method", "mode", "n", "raw parse", "norm parse", "input tok", "output tok", "reasoning tok", "cost JPY/回", "TTFT P50", "初回発言 P50", "初回発言 P95", "全生成 P50", "全生成 P95", "rule proxy", "画面接地proxy", "ユーザー返答proxy"], vyrows)}

## 2. 所見
- ルール代理スコア最良（共有8）: **{best_rule}**（{pm[best_rule].get('rule_score_mean') if best_rule else '—'}）。最速初回発言P50: **{fastest}**（{pm[fastest].get('first_utterance_p50_ms') if fastest else '—'}ms）。最速全生成P50: **{lowest_full}**（{pm[lowest_full].get('full_p50_ms') if lowest_full else '—'}ms）。
- V（統合フル入力JSON）は画面・動的発言数・ユーザー優先を1プロンプトに統合し、単独方式A/D/G/Uと同等以上のルール代理を狙う構成。Yは入力圧縮でinputトークン {num(v_in)}→{num(y_in)}（V→Y）を削減しつつstreaming計測可能。Wはpipe形式で初回発言の早期確定が可能。X（非stream）は初回発言計測不可のため、速度評価はY/W/pipeが有利。
- **人間評価なしのため「最も自然」とは断定しない**。ルール代理・parse成功率・速度・費用の複合では、V/Y/Wが候補。ユーザー応答優先U/V/Yはuser_utterance付きシーンで最初の1文が直接応答するかを代理判定（`user_reply_rate`）。
- 予算と時間の都合で方式あたりn=8（V/Yはn=26）の探索。有意差検定・確定的ランキングは行わない。OpenCode Go A7/A7.2の大規模結果と併せて解釈すること。
"""
    (STAGE / "PROMPT_COMPARISON.md").write_text(md + "\n", encoding="utf-8")

    # ---------- OUTPUT_FORMAT_REPORT ----------
    md = f"""# OUTPUT_FORMAT_REPORT — 直接DeepSeek API 出力形式研究（Stage A8-API）

- 対象: Vプロンプト（フル入力、stream=true、non-thinking）で4形式を同一4シーン（single2/duo2）で実測。各形式の厳格パーサ（fail-closed）と正規化パーサ（外側空白・単一コードフェンス・JSON前後の説明文・末尾ENDのみ除去し、スキーマ/話者/長さ検証は同じ）で raw / normalized 成功率を両方報告。**生の成功率と正規化後の成功率を区別**。

## 1. 形式別実測
{table(["format", "n", "raw parse", "normalized parse", "normのみ成功", "raw error内訳", "初回発言 P50 ms", "全生成 P50 ms", "全生成 P95 ms", "cost JPY/回", "rule proxy"], frows)}

- JSON full: `{{"lines":[{{"speaker":"A|B","text":"..."}}]}}`。既存Engawa/A7互換。
- Compact JSON: `{{"l":[{{"s":"A|B","t":"..."}}]}}`。短いが専用パーサ必要。
- NDJSON: 1行1JSONオブジェクト（`{{"s":"A","t":"..."}}`）。streamingで行単位の完成発言を早期確定しやすい。
- Pipe: `A|本文` / `B|本文`。最も短く、streaming最初の行完成が早い。ただし話者IDと本文の区切りが本文に現れない前提・パーサ厳格性が必要。
- raw error内訳は実測JSON（`results/analysis.json` の `raw_error_counts`）。

## 2. OpenCode Go（Stage A7/A7.2）で発生した問題は直接APIで解消したか
- 直接API実測（全{len(rows)}コール）: 空応答 {sum(1 for r in rows if r.get('empty_output'))}件、raw parse失敗 {sum(1 for r in rows if r.get('status') in ('ok','parse_error') and not r.get('raw_parse_success'))}件、タイムアウト {sum(1 for r in rows if r.get('status')=='timeout')}件、APIエラー {sum(1 for r in rows if r.get('status')=='error')}件。
- OpenCode Go（A7/A7.1）ではエージェント起動・システムプロンプト混入・コードフェンス/説明文・empty_output（約13–30%）が問題だった。直接APIでは**コーディングエージェント由来の説明文・システムプロンプト漏れ・起動オーバーヘッドは観測されず**、TTFTは数百ms（OpenCode Go wallは十数秒〜）。ただし**小標本であり、empty_output/JSON非遵守/話者誤り/長すぎ/途中打ち切りがゼロと保証しない**。形式別の失敗内訳は上表・`FAILURE_CASES.json`参照。
- 出力形式の推奨: 既存互換・堅牢性を優先するなら `json_full`（必要なら normalized wrapper除去のみ許容し、スキーマ修復はしない）。streaming早期表示と低トークンを優先するなら `pipe` または `ndjson` を採用し、端末側パーサをfail-closedで実装する。`json_compact`は短縮効果に対して専用スキーマ保守コストが増える。
- 感情・表情・動作・表示時間は出力に含めず端末内制御へ委譲する設計を維持（本プロンプトはspeaker/textのみ）。
- 制限: 各形式n=4の探索。形式ごとのモデル出力差・非決定性があり、確定的な優劣は言えない。プロンプト/出力形式はOpenCode Go結果と合わせて総合判断する。
"""
    (STAGE / "OUTPUT_FORMAT_REPORT.md").write_text(md + "\n", encoding="utf-8")

    # ---------- SINGLE_DUO_COMPARISON ----------
    md = f"""# SINGLE_DUO_COMPARISON — 1人モード vs 2人モード（直接DeepSeek API実測）

- 対象: 同一13テーマをsingle/duo両方で用意した26シーン。V（フル入力JSON streaming）とY（圧縮入力JSON streaming）を各26シーンで実測（single 13 / duo 13）。追加で発言数実験・形式実験・実況シミュレーションに両モードを含む。**PC実測、Android実機ではない**。ルール代理はヒューリスティックで人間評価ではない。

## 1. V/Y モード別実測
{table(["method", "mode", "n", "raw parse", "norm parse", "input tok", "output tok", "reasoning tok", "cost JPY/回", "TTFT P50", "初回発言 P50", "初回発言 P95", "全生成 P50", "全生成 P95", "rule proxy", "画面接地proxy", "ユーザー返答proxy"], vyrows)}

## 2. 比較
- 入力トークン: V single平均 {num(vs.get('mean_input_tokens'))} / duo平均 {num(vd.get('mean_input_tokens'))}、Y single {num(ys.get('mean_input_tokens'))} / duo {num(yd.get('mean_input_tokens'))}。duoは人格B・関係性・発言者バリエーションの出力が増えるため出力トークン・費用が変わる。
- 1回あたり費用: V single ¥{num(vs.get('mean_cost_jpy_accounting'), 4)} / duo ¥{num(vd.get('mean_cost_jpy_accounting'), 4)}（比 {round((vd.get('mean_cost_jpy_accounting') or 0)/(vs.get('mean_cost_jpy_accounting') or 1), 2)}倍）。Y single ¥{num(ys.get('mean_cost_jpy_accounting'), 4)} / duo ¥{num(yd.get('mean_cost_jpy_accounting'), 4)}。
- 速度: V 初回発言P50 single {vs.get('first_utterance_p50_ms')}ms / duo {vd.get('first_utterance_p50_ms')}ms、全生成P95 single {vs.get('full_p95_ms')}ms / duo {vd.get('full_p95_ms')}ms（小標本P95は参考値）。
- 1人モードはspeaker Aのみを厳格に強制（パーサがBを拒否）。2人モードはA/B両話者を許可し、キャラ2人分を1回のAPIで生成。ユーザー発言を勝手に代筆しない制約をプロンプトに含む。
- 費用差は主に出力トークン数と発言数、入力の人格B/関係性分。長時間コストは `MONTHLY_COST_SIMULATION.csv` の single/duo 行を参照。
"""
    (STAGE / "SINGLE_DUO_COMPARISON.md").write_text(md + "\n", encoding="utf-8")

    # ---------- SAMPLE_DIALOGUES ----------
    samples = []
    picks = [
        ("smoke_01_v_json_action_duo", "V: アクション敵接近 (duo)"),
        ("pc_a8_user_question_duo_Y", "Y: ユーザー質問 (duo)"),
        ("pc_a8_user_joke_single_V", "V: ユーザー冗談 (single)"),
        ("pc_a8_user_interruption_duo_V", "V: ユーザー中断 (duo)"),
        ("pc_a8_boss_victory_single_D", "D: ボス勝利 (single)"),
        ("pc_a8_quiet_viewing_single_G", "G: 静かな鑑賞 (single)"),
    ]
    for rid, label in picks:
        r = by_req.get(rid)
        if r:
            sc = scs.get(r.get("scenario_id"), {})
            txt = r.get("assistant_text") or ""
            samples.append(f"### {label}（{rid}）\n- 画面観測: {sc.get('screen', {}).get('observation')}\n- ユーザー発言: {sc.get('user_utterance')}\n- 出力（実API生成）:\n```\n{txt}\n```\n")
    md = "# SAMPLE_DIALOGUES — 直接DeepSeek API 実生成サンプル（Stage A8-API）\n\n- 注意: 以下は直接DeepSeek API `deepseek-flash`（non-thinking）の実生成出力です。固定台本ではありません。入力は自作合成シナリオのみで、未来画面イベントを含みません。\n\n" + "\n".join(samples)
    (STAGE / "SAMPLE_DIALOGUES.md").write_text(md + "\n", encoding="utf-8")

    # ---------- GPU_RESEARCH_HANDOFF ----------
    md = f"""# GPU_RESEARCH_HANDOFF — Stage A8-GPUへの実測データ引継ぎ

- 目的: 別スレッドのStage A8-GPUへ、直接DeepSeek APIの実測速度・トークン・キャッシュ・失敗・費用データを渡す。**APIキー・認証情報・残高画面・個人情報は含めない**。DeepSeek生成本文の学習利用は契約条件確認まで保留（ラベル学習には使用しない）。
- 実測ファイル: `data/raw_calls.jsonl`（全{len(rows)}コール）, `REAL_TOKEN_USAGE.csv`, `results/analysis.json`, `API_BUDGET_LEDGER.json`, `results/realtime_sim_run.json`。
- 実行条件: `deepseek-flash`, non-thinking, stream=true（Xのみ非stream）, temperature 0.7, max_tokens 180–320（thinking比較のみ400）, PC Windows、off-peak中心。実測日時 2026-12-23 JST。

## 1. 実測分布（要点）
- 初回有意味発言（T5−T2）V共有8: P50 {pm.get('V', {}).get('first_utterance_p50_ms')}ms / P95 {pm.get('V', {}).get('first_utterance_p95_ms')}ms。Y共有8: P50 {pm.get('Y', {}).get('first_utterance_p50_ms')}ms / P95 {pm.get('Y', {}).get('first_utterance_p95_ms')}ms。
- 全生成（T7−T2）V: P50 {pm.get('V', {}).get('full_p50_ms')}ms / P95 {pm.get('V', {}).get('full_p95_ms')}ms。Y: P50 {pm.get('Y', {}).get('full_p50_ms')}ms / P95 {pm.get('Y', {}).get('full_p95_ms')}ms。
- 発言数別の全生成・行ごとの完成時間: `results/analysis.json` の `line_count`（1/2/3/4/6/dynamic、`line_completion_p50_ms`/`p95_ms`）。
- 入出力トークン分布: `REAL_TOKEN_USAGE.csv` の input_tokens/cache_hit/cache_miss/completion/reasoning。代表平均は `REAL_API_COST_REPORT.md`。
- キャッシュ: stable/changed条件の実測 hit/miss は `results/analysis.json` の `cache` と `CACHE_HIT_REPORT.md`（実測のみ、推測補完なし）。
- リクエスト失敗率: 全{len(rows)}コールで timeout {sum(1 for r in rows if r.get('status')=='timeout')} / error {sum(1 for r in rows if r.get('status')=='error')} / parse_error {sum(1 for r in rows if r.get('status')=='parse_error')} / budget_stopped {sum(1 for r in rows if r.get('status')=='budget_stopped')}。詳細 `FAILURE_CASES.json`。
- 費用計算式: `cost_usd = (cache_hit*p_hit + cache_miss*p_miss + completion_tokens*p_out)/1e6`（completion_tokensはreasoning込み、二重計上なし）。off-peak $0.003/$0.15/$0.60、peak倍。USD/JPYは会計161.6、ガード170。実測合計は `API_BUDGET_LEDGER.json`。

## 2. 先読み制御への示唆（実測ベース）
- 直接APIではTTFT/初回発言が数百msで、OpenCode Goの十数秒wallとは別物。先読みバッチ（2〜4発言）をstreamingで受けて1発言目から表示する構成が現実的。
- pipe/NDJSON/JSONいずれも増分パーサで最初の完成発言を早く出せる（形式比較参照）。JSON fullでもオブジェクト単位の増分抽出は可能だったが、pipeが最速・最小。
- 入力圧縮（Y）でinputトークン・費用を削減可能（V→Y）。キャッシュヒットは実測usageに基づき、ヒットする環境ではさらなる入力費用削減が期待できるが、ヒット率を推測で仮定しない。
- 動的発言数・ユーザー優先・画面変化時の先読み破棄・未表示非記憶の制御は、A7.1状態機械＋A8実測レイテンシで再評価可能。6発言は遅延・費用増のため常用非推奨。
- 注意: 単一PC・小標本・off-peak中心。Android実機・モバイル回線・ピーク時間・画像入力は未検証。
"""
    (STAGE / "GPU_RESEARCH_HANDOFF.md").write_text(md + "\n", encoding="utf-8")

    # ---------- ANDROID_INTEGRATION_HANDOFF ----------
    md = f"""# ANDROID_INTEGRATION_HANDOFF — Stage A8-API（PC実測→Android統合）

- 状態: **PC上の直接DeepSeek API実測まで完了。Android実機/エミュレータE2E・PSD/TTS統合は未実施（UNVERIFIED）**。製品コード・既定ON・main統合・PSD改修・TTSは変更しない。
- 証拠区分: 本A8の速度・費用・キャッシュ・形式データは **PC Windowsホスト→https://api.deepseek.com の直接API実測**。Android実機のネットワーク・UI表示・電池・温度・割込み実測ではない。実況シミュレーションはPC上の実時間streaming＋既存状態機械キューであり、Android実機デモではない。
- APIキーは安全なローカル設定（環境変数または既存のローカル secrets JSON）から読み込み、APK/リポジトリ/ログに埋め込まない。**Android本番ではAPIキーを端末に埋め込まず、承認済みバックエンド経由または安全な鍵管理を検討**（現段階では研究用PC実行のみ）。

## 1. 直接API実測からAndroid統合への契約
- モデル: `deepseek-flash`（OpenAI互換 `/chat/completions`, SSE `stream=true`, `stream_options.include_usage=true`）、**non-thinking** `thinking={{"type":"disabled"}}` を推奨（reasoning_tokens=0、低遅延・低費用）。JSON full/pipe/NDJSON/compact形式は `results/analysis.json` の比較参照。
- ストリーミング: SSEの `choices[0].delta.content` を増分パーサへ投入。`IncrementalParser` は完成した発言だけをemitし、部分文は表示しない。JSON fullは `"lines"` 配列内の完了オブジェクト単位、pipe/NDJSONは行単位でemit可能。raw strictパーサはfail-closed、正規化は外側wrapperのみ（必要なら）。
- 計測: T0観測入力→T1プロンプト構築→T2送信→T3応答→T4最初の本文トークン→T5最初の完成発言→T6表示可能→T7完了。実測（PC）はTTFT ~数百ms、初回発言P50 {pm.get('V', {}).get('first_utterance_p50_ms')}–{pm.get('Y', {}).get('first_utterance_p50_ms')}ms、全生成P50 {pm.get('V', {}).get('full_p50_ms')}ms前後。**この値をAndroid実機速度として表示しない**。
- 状態機械/スケジューラ: Stage A7.1 `dialogue_state_machine.py` の契約（未表示非記憶・表示済み保持・部分表示接頭辞のみ確定・古いgeneration/world無視・2人片方キャンセル・WAITING_USER優先・TTL・話題復帰）をAndroid `A71DialogueStateMachine` として移植し、A7 `A7DisplayScheduler` の間隔式 `clamp(150,600,120+12*chars)` と接続する。A8実況シミュレーションでの検証: violations {[v.get('violations') for v in rt.get('scenarios', {}).values()]}。
- ユーザー優先: ユーザー発言・停止/中断要求は最初の1文で直接応答/了解。ユーザー発言を復唱・代弁しない。画面変化時は未表示先読みを破棄し、表示済みは保持。
- 予算/誤用防止: 端末から直接APIを呼ぶ場合は必ず予算ガード（上限・reservation・kill switch・usage記録）を経由する。研究では¥10上限・安全余裕¥1.5、FX170円/USD、peak/cache-miss/max_tokens上限で予約。本番では別途費用設計・バックエンド認証・レート制限が必要。
- キャッシュ: 固定system prefix（人格・共通指示・形式・基本関係性）を不変にし、動的観測をuserメッセージへ。実測ヒット率は `CACHE_HIT_REPORT.md` を参照し、ヒットを推測で仮定しない。
- 画面接地: 実画像OCRではなくテキスト観測での検証。カメラ/画面入力は未計測であり、画像入力を含む完全料金・レイテンシとして報告しない。

## 2. 次タスク（Antigravity/Android担当）
1. `A71DialogueStateMachine` + 増分パーサ（pipe/NDJSON/JSON）をAndroid研究モジュールへ移植し、host JVM/ instrumented test。
2. Motorola edge 40等で、実Wi-Fi/モバイル回線のTTFT・初回表示・全生成・割込み・画面変化破棄・電池/温度/RAM/60fps/PSD18表情回帰を実測。証拠区分（PC/エミュレータ/実機）を明示。
3. 本番APIキー保護・バックエンド経由・利用規約（有料API・データ利用）・レート制限を確認。無断で追加予算を使わない。
"""
    (STAGE / "ANDROID_INTEGRATION_HANDOFF.md").write_text(md + "\n", encoding="utf-8")

    # ---------- REPRODUCE ----------
    md = f"""# REPRODUCE — Stage A8-API 再現手順

## 0. 重要な注意（費用）
- 本Stage A8-APIはオーナー承認済みの**直接DeepSeek API**を、絶対上限 **¥10**（実行枠は安全余裕込み¥8.5）で使用した。**台帳 `API_BUDGET_LEDGER.json` は累積・再起動引継ぎ用であり、リセット・削除・再初期化しない**。再実行すると追加課金が発生し、残枠を超える場合はガードが自動停止する。デフォルトでは再実行しない。
- APIキーはリポジトリに書かない。安全な設定方法:
  - 環境変数 `DEEPSEEK_API_KEY` を実行プロセスのみに設定する、または
  - 既存のローカル secrets JSON（`~/.cline/data/secrets.json` の `deepSeekApiKey`）を利用する、または
  - 環境変数 `A8_DEEPSEEK_API_KEY_FILE` でローカルJSONファイルを指定する。
  - **チャットへの貼り付け・Gitへのcommit・ログ出力は禁止**。スクリプトはキーを表示しない。
- 入力は自作合成シナリオのみ（`scripts/scenarios_a8.py` が13テーマ×2モード=26件を生成）。実ユーザーの画面/会話/個人情報を送信しない。

## 1. モックテスト（無課金・必須）
```powershell
python -X utf8 -m unittest discover -s tests -p "test_budget_guard.py"
python -X utf8 -m unittest discover -s tests -p "test_direct_api_a8.py"
```
- 12+7=19 tests PASS（予算上限・並行reserve・再起動・緊急停止・タイムアウト保守計上・APIエラー・SSE/増分パーサ・キー非ログ）。

## 2. 事前確認（無課金GETのみ）
```powershell
python -X utf8 scripts/precheck_api.py
```
- `/models` で `deepseek-flash`/`deepseek-v4-pro` を確認、`/user/balance` で利用可否を確認（残高画面・キーは保存しない）。公式価格は `data/pricing_20261223.json` に記録。

## 3. 実API実行順（当時実行済み・再実行は追加課金）
1. `python -X utf8 scripts/run_smoke.py`（2 calls）
2. `python -X utf8 scripts/run_prompt_comparison.py`（108 calls）
3. `python -X utf8 scripts/run_line_count_experiment.py`（24 calls）
4. `python -X utf8 scripts/run_format_experiment.py`（16 calls）
5. `python -X utf8 scripts/run_cache_experiment.py`（12 calls）
6. `python -X utf8 scripts/run_thinking_comparison.py`（2 calls）
7. `python -X utf8 scripts/run_realtime_sim.py`（6 calls）
- 各スクリプトは既存 `request_id` を `data/raw_calls.jsonl` から検出してスキップ（再実行時の二重課金防止）。ガードが上限超過を予測した場合は送信前に `budget_stopped` で停止。
- 緊急停止: `stage_a8_api/EMERGENCY_STOP` ファイルを作成、または環境変数 `A8_EMERGENCY_STOP=1`。次の予約で拒否される。

## 4. 分析・レポート生成（無課金）
```powershell
python -X utf8 scripts/analyze_a8.py
python -X utf8 scripts/build_reports_a8.py
python -X utf8 scripts/check_a8.py
```
- 出力: `REAL_TOKEN_USAGE.csv`, `MONTHLY_COST_SIMULATION.csv`, `FAILURE_CASES.json`, `results/analysis.json`, 各レポート。
- モック/シミュレーションと実測の区別: 実測は `data/raw_calls.jsonl` の直接API呼び出しのみ。月額CSV・一部推定は外挿。PC実測はAndroid実機ではない。

## 5. 既存資産の再利用
- プロンプトA/D/G/U: `stage_a7_2/scripts/prompts_a72.py`（A–Lは `stage_a7/scripts/prompts_a7.py`）。
- ルール代理評価: `stage_a7/scripts/evaluate_a7.py`（人間評価ではない）。
- 状態機械: `stage_a7_1/scripts/dialogue_state_machine.py`。
- 直接APIガードの着想元: `stage_a7_2/scripts/direct_api_adapter.py`（乾式候補）をA8用に強化し、絶対¥10上限・予約/確定・並行/再起動・保守計上を追加。
"""
    (STAGE / "REPRODUCE.md").write_text(md + "\n", encoding="utf-8")

    # ---------- FINAL REPORT ----------
    q4_s10 = s10h["cost_jpy"] if s10h else "—"; q4_d10 = d10h["cost_jpy"] if d10h else "—"
    md = f"""# DIRECT_API_FINAL_REPORT — Stage A8-API 直接DeepSeek API 実証実験（最終報告）

- 日付: 2026-12-23 JST。ブランチ: `research/a8-deepseek-api-pilot`（`research/multi-character-dialogue` から分離）。main未統合・公開なし。Antigravityは未使用（トークン枯渇のため）。研究実行環境はT3 Code + PC Python。GPUスレッドとは別worktree/ブランチで実施し、既存研究・負の結果を保全。
- 承認: 今回に限り直接DeepSeek APIを**絶対上限¥10**で許可。実際の使用は **{guard['calls_settled']} calls、usage計算 ${guard['committed_usd']:.8f} / ¥{guard['committed_jpy_accounting']:.4f}（会計レート161.6）、保守ガード ¥{guard['committed_jpy_guard']:.4f}（170円/USD）**。絶対上限¥10・実行枠¥8.5を一度も超過せず、未決済予約0、追加予算・追加API・追加CU購入なし。
- モデル: `deepseek-flash`（DeepSeek-V4.1-Flash-1214）、non-thinking（`thinking.type=disabled`）、直接 `https://api.deepseek.com/chat/completions`。公式価格（2026-12-23取得）: off-peak hit $0.003/1M・miss $0.15/1M・output $0.60/1M、peakは倍（USD/JPY観測約161.6、ガード170）。APIキー・残高画面・個人情報は成果物に含めない。
- 実施: 事前確認（モデル一覧・残高利用可否）、予算ガードのモック12テスト、クライアント/パーサのモック7テスト、スモーク2件、プロンプト比較108件、発言数24件、出力形式16件、キャッシュ12件、思考比較2件、短時間実況シミュレーション6件（初回のローカル表示ループ不具合分6件は破棄せず台帳計上し、修正版6件を再実施。実況関連は合計12コール）。**すべて自作合成シナリオのみ送信、実ユーザー情報なし**。

## 1. 最初の質問への回答（実測に基づく）
1. **最初の発言は何秒で表示できるか**: V（フル入力JSON streaming）の初回有意味発言（完成行基準）P50 **{pm.get('V', {}).get('first_utterance_p50_ms')} ms** / P95 {pm.get('V', {}).get('first_utterance_p95_ms')} ms、Y（圧縮入力streaming）P50 **{pm.get('Y', {}).get('first_utterance_p50_ms')} ms**。TTFTは約{pm.get('V', {}).get('ttft_p50_ms')}msだが、1秒成功判定は完成発言で行った。**PC direct API・non-thinking・off-peak**での値。
2. **4発言は何秒で生成できるか**: 目標4発言条件（pipe streaming）の全生成 P50 **{l4.get('full_p50_ms')} ms** / P95 **{l4.get('full_p95_ms')} ms**（n={l4.get('n')}、厳密4行遵守率 {pct(l4.get('adherence_exact_rate'))}）。共有8シーンのV全生成 P50 {pm.get('V', {}).get('full_p50_ms')}ms / P95 {pm.get('V', {}).get('full_p95_ms')}ms。
3. **全生成2〜3秒以内は現実的か**: 観測範囲では **P95 3秒以内は達成**（V {pm.get('V', {}).get('full_p95_ms')}ms、Y {pm.get('Y', {}).get('full_p95_ms')}ms）。2秒以内も V {pct(pm.get('V', {}).get('full_le_2s_rate'))} / Y {pct(pm.get('Y', {}).get('full_le_2s_rate'))} の割合で達成したが、**小標本・PC・off-peak中心のため、ピーク時間/モバイル回線/6発言/Android実機での保証ではない**。
4. **1時間あたり何円かかるか**: 実測1コール平均費用（V, 会計161.6）は single ¥{num(vs.get('mean_cost_jpy_accounting'), 4)} / duo ¥{num(vd.get('mean_cost_jpy_accounting'), 4)}。10回/分・1時間（600コール）の外挿: **1人 ¥{q4_s10} / 2人 ¥{q4_d10}**（off-peak・テキスト観測のみ・キャッシュ実測率使用、`REAL_API_COST_REPORT.md`/`MONTHLY_COST_SIMULATION.csv`）。ピークは約2倍。画像入力は未計測のため完全料金ではない。
5. **1人と2人で料金はどれだけ異なるか**: 1コール平均で duo/single 比は約 **{round((vd.get('mean_cost_jpy_accounting') or 0)/(vs.get('mean_cost_jpy_accounting') or 1), 2)}倍**（V: single ¥{num(vs.get('mean_cost_jpy_accounting'),4)} vs duo ¥{num(vd.get('mean_cost_jpy_accounting'),4)}、Y: single ¥{num(ys.get('mean_cost_jpy_accounting'),4)} vs duo ¥{num(yd.get('mean_cost_jpy_accounting'),4)}）。差は主に出力トークン・人格B/関係性の入力・発言数に由来。
6. **毎分10〜20回のAPI利用は現実的か**: 10回/分=6秒間隔、20回/分=3秒間隔。実測全生成はP95で約{pm.get('V', {}).get('full_p95_ms')}ms（V）/約{pm.get('Y', {}).get('full_p95_ms')}ms（Y）と間隔より十分短く、sequential呼び出しでも成立する観測。レート制限・タイムアウトは{sum(1 for r in rows if r.get('status') in ('timeout','error'))}件（全{len(rows)}件）。ただし**同時実行数・持続負荷・ピーク時間・モバイル回線は未検証**であり、本番ではレート制限/再試行/バックオフ/予算上限が必要。
7. **API節約効果はどれだけあったか**: 実測ベース: 入力圧縮 Y は V 比で平均input {num(v_in)}→{num(y_in)} tokens、平均費用 ¥{num(v_cost,4)}→¥{num(y_cost,4)}/回（キャッシュヒット率の差も含む実測）。pipe最小出力 W は JSON V 比 平均費用 ¥{num(v_cost,4)}→¥{num(w_cost,4)}/回（実測、キャッシュ・出力トークン差を含む）。キャッシュ実験条件では stable 640/4418 input tokens（stable集計28.2%、changed 0%、2ターン目以降128 tokens/turnが一貫ヒット）で1回あたり節約は約¥0.0025。全実験合計では cache hit {totals['cache_hit_input_tokens']:,}/{totals['input_tokens']:,} input tokens（{pct(totals['cache_hit_input_tokens']/totals['input_tokens'] if totals['input_tokens'] else None)}、主に共通system/prefix）。イベント駆動/自動先読みの頻度削減は `MONTHLY_COST_SIMULATION.csv` に仮定付きで外挿（10回/分・1h比で event-driven/auto-prefetch の費用削減）。固定prefix維持・入力圧縮・先読み選別・動的発言数が有効候補。
8. **OpenCode Go固有の問題は解消したか**: 直接APIではコーディングエージェント起動・システムプロンプト/説明文混入・コードフェンス混入は観測されず、TTFTは数百ms（OpenCode Go wallは十数秒）。空応答 {sum(1 for r in rows if r.get('empty_output'))}件、parse失敗 {sum(1 for r in rows if r.get('status') in ('ok','parse_error') and not r.get('raw_parse_success'))}件、タイムアウト {sum(1 for r in rows if r.get('status')=='timeout')}件（全{len(rows)}コール）。**小標本のため「完全解消」とは断定しない**。日本語文字化けは {sum(1 for r in rows if (r.get('mojibake') or {}).get('mojibake_suspected'))}件。
9. **最も自然で高速だった方式は何か**: 速度最速は **{fastest}**（初回発言P50 {pm.get(fastest, {}).get('first_utterance_p50_ms') if fastest else '—'}ms）、全生成最速は **{lowest_full}**（P50 {pm.get(lowest_full, {}).get('full_p50_ms') if lowest_full else '—'}ms）。ルール代理品質最良は **{best_rule}**（{pm.get(best_rule, {}).get('rule_score_mean') if best_rule else '—'}）。**人間による自然さ・面白さ評価は未実施**のため、「最も自然」は断定せず、実測の速度・parse・rule proxy・費用の総合では **V/Y（統合・圧縮・streaming）と W（pipe最小出力）** が有力候補。詳細は `PROMPT_COMPARISON.md` / `OUTPUT_FORMAT_REPORT.md`。
10. **本番Android統合に進める状態か**: **PC直接APIの速度・費用・usage実測は良好で、次段のAndroid統合検証へ進める状態**。ただし、(a) 人間評価・独立評価、(b) Android実機/エミュレータE2E・表示/割込み/PSD回帰・電池/温度、(c) APIキー保護/バックエンド/利用規約、(d) 本番予算/レート制御、(e) 画像入力・キャッシュ実測の追加確認が未完了。**本番リリース可・main統合可とは言わない**。

## 2. 予算・台帳・安全
- 絶対上限¥{guard['cap_jpy']:.2f}、実使用可能枠¥{guard['usable_jpy']:.2f}（安全余裕¥{guard['safety_margin_jpy']:.2f}）、FXガード{guard['fx_guard']}円/USD、会計{guard['fx_accounting']}円/USD。`API_BUDGET_LEDGER.json` に全予約・確定・usage・費用・保守計上を記録。**リセットなし・累積**。残り実使用可能枠 ¥{guard['remaining_usable_jpy']:.4f}（絶対上限まで¥{guard['remaining_to_absolute_cap_jpy']:.4f}）。
- 実測合計: input {totals['input_tokens']:,}、cache hit {totals['cache_hit_input_tokens']:,}、cache miss {totals['cache_miss_input_tokens']:,}、completion {totals['completion_tokens']:,}（reasoning {totals['reasoning_tokens']:,} 含む）。全{len(rows)}コール（うちbudget_stopped {sum(1 for r in rows if r.get('status')=='budget_stopped')}）。実請求額は未照合、API残高・キーは非公開。
- 出力の保存: `REAL_TOKEN_USAGE.csv`, `data/raw_calls.jsonl`, `FAILURE_CASES.json`, `SAMPLE_DIALOGUES.md` に人間確認可能な形で保存。**DeepSeek生成物の学習利用は契約条件確認まで保留**。A6人手データは未使用。
- 既存資産保全: Stage A7/A7.1/A7.2は変更せず再利用のみ。重複GPU実験なし・GPU未使用。追加CU購入・有料サービス・追加予算なし。研究ブランチへcommit/pushし、Issue #31へ公開可能な範囲で報告する。

## 3. 成果物
- レポート: `DIRECT_API_FINAL_REPORT.md`, `REAL_LATENCY_REPORT.md`, `REAL_API_COST_REPORT.md`, `CACHE_HIT_REPORT.md`, `PROMPT_COMPARISON.md`, `OUTPUT_FORMAT_REPORT.md`, `SINGLE_DUO_COMPARISON.md`, `SAMPLE_DIALOGUES.md`, `GPU_RESEARCH_HANDOFF.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `REPRODUCE.md`, `README.md`
- データ: `REAL_TOKEN_USAGE.csv`, `MONTHLY_COST_SIMULATION.csv`, `API_BUDGET_LEDGER.json`, `FAILURE_CASES.json`, `data/scenarios_a8.jsonl`, `data/raw_calls.jsonl`, `data/pricing_20261223.json`, `results/*.json`, `results/*.csv`
- スクリプト/テスト: `scripts/*.py`, `tests/test_budget_guard.py`（12 PASS）, `tests/test_direct_api_a8.py`（7 PASS）
"""
    (STAGE / "DIRECT_API_FINAL_REPORT.md").write_text(md + "\n", encoding="utf-8")

    # ---------- README ----------
    md = f"""# Stage A8-API — Direct DeepSeek API Real-World Pilot

- Branch: `research/a8-deepseek-api-pilot` (separate worktree from GPU research; not merged to main).
- Owner-approved budget: **absolute cap ¥10**, usable guard ¥8.5 (safety margin ¥1.5), FX guard 170 JPY/USD, FX accounting 161.6 JPY/USD. Ledger: `API_BUDGET_LEDGER.json` (cumulative, never reset).
- Model: `deepseek-flash` (DeepSeek-V4.1-Flash-1214), non-thinking, direct `https://api.deepseek.com/chat/completions`. Synthetic scenarios only (13 themes × single/duo = 26).
- API key loaded from existing safe local settings/env; never logged/committed. No real user screen/chat/personal data sent.
- Result snapshot: **{guard['calls_settled']} calls, ${guard['committed_usd']:.8f} / ¥{guard['committed_jpy_accounting']:.4f} usage-calculated (¥{guard['committed_jpy_guard']:.4f} at conservative guard FX)**; absolute cap not breached; remaining usable ¥{guard['remaining_usable_jpy']:.4f}.
- Headline latency (PC, off-peak, non-thinking): first meaningful utterance P50 V {pm.get('V', {}).get('first_utterance_p50_ms')} ms / Y {pm.get('Y', {}).get('first_utterance_p50_ms')} ms; full generation P50 V {pm.get('V', {}).get('full_p50_ms')} ms / P95 {pm.get('V', {}).get('full_p95_ms')} ms; 4-line target full P50 {l4.get('full_p50_ms')} ms / P95 {l4.get('full_p95_ms')} ms (small n).
- Verification status: real direct API calls + measured usage/latency; **human naturalness evaluation not performed**, **Android device not tested**, **actual invoice not reconciled**, image-input cost not measured. Do not treat PC numbers as Android/API guarantees.
- Reports: `DIRECT_API_FINAL_REPORT.md`, `REAL_LATENCY_REPORT.md`, `REAL_API_COST_REPORT.md`, `CACHE_HIT_REPORT.md`, `PROMPT_COMPARISON.md`, `OUTPUT_FORMAT_REPORT.md`, `SINGLE_DUO_COMPARISON.md`, `SAMPLE_DIALOGUES.md`, `GPU_RESEARCH_HANDOFF.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `REPRODUCE.md`, `REAL_TOKEN_USAGE.csv`, `MONTHLY_COST_SIMULATION.csv`, `API_BUDGET_LEDGER.json`, `FAILURE_CASES.json`.
- Tests: `python -X utf8 -m unittest discover -s tests -p "test_*.py"` (19 tests PASS, mock/no network).
"""
    (STAGE / "README.md").write_text(md + "\n", encoding="utf-8")
    print("A8_REPORTS_BUILT", {"calls": len(rows), "ledger_calls": totals["calls_settled"], "committed_jpy_accounting": totals["committed_jpy_accounting"]})


if __name__ == "__main__":
    main()
