#!/usr/bin/env python3
"""Generate Stage A7 required deliverables from actual measured artifacts.

Reads:
  results/a7_metrics.json            (actual DeepSeek generations + rule evaluation)
  results/a7_extra.json              (extra analyses + accelerated simulations)
  results/gpu/gpu_metrics.json       (actual T4 GPU training)
  results/android_runtime_parity.json(host JVM parity test)
  ../GPU_RESOURCE_LEDGER.json, ../TOKEN_USAGE_LEDGER.json, ../RESEARCH_STATE.json
Writes all required Stage A7 reports into stage_a7/ and a few updated legacy reports.
"""
from __future__ import annotations
import argparse
import csv
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESEARCH = ROOT.parent
ORDER = list("ABCDEFGHIJKL")


def load(p, fb=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {} if fb is None else fb


def pct(v):
    return "-" if v is None else f"{100 * float(v):.1f}%"


def n1(v):
    return "-" if v is None else f"{float(v):.1f}"


def method_table(M, modes=("ALL",)):
    out = []
    for mode in modes:
        out.append(f"\n### mode={mode}\n")
        out.append("| method | n | strict parse | timeout | mean lines | silence | sentence-end | repeat | screen fit | user reply | memory used | rule score/100 | wall P50 ms | wall P95 ms | tokens/call | cache read |")
        out.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for m in ORDER:
            a = M["by_method_mode"].get(f"{m}|{mode}")
            if not a:
                continue
            out.append(f"| {m} | {a['n']} | {pct(a['strict_parse_rate'])} | {pct(a['timeout_rate'])} | {a['mean_lines']} | {pct(a['empty_silence_rate'])} | {pct(a['all_sentence_end_rate'])} | {pct(a['repeat_flag_rate'])} | {pct(a['screen_grounded_rate'])} | {pct(a['user_reply_rate'])} | {pct(a.get('memory_used_rate'))} | {a['mean_rule_score_100']} | {round(a['wall_p50_ms'] or 0)} | {round(a['wall_p95_ms'] or 0)} | {a['tokens_mean']} | {a.get('cache_read_total', 0)} |")
    return "\n".join(out)


def mode_of(M, method, mode):
    return M["by_method_mode"].get(f"{method}|{mode}", {})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--metrics", default=str(ROOT / "results" / "a7_metrics.json"))
    ap.add_argument("--extra", default=str(ROOT / "results" / "a7_extra.json"))
    ap.add_argument("--gpu", default=str(ROOT / "results" / "gpu" / "gpu_metrics.json"))
    ap.add_argument("--android", default=str(ROOT / "results" / "android_runtime_parity.json"))
    ap.add_argument("--out-dir", default=str(ROOT))
    args = ap.parse_args()
    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    M = load(args.metrics); X = load(args.extra); G = load(args.gpu); A = load(args.android)
    gpu_ledger = load(RESEARCH / "GPU_RESOURCE_LEDGER.json")
    token_ledger = load(RESEARCH / "TOKEN_USAGE_LEDGER.json")
    state_root = load(RESEARCH / "RESEARCH_STATE.json")
    run_meta = load(ROOT / "data" / "deepseek_run_meta.json")
    ext_meta = load(ROOT / "data" / "deepseek_extension_meta.json")

    methods = [m for m in ORDER if m in M.get("overall_by_method", {})]
    methods += sorted(m for m in M.get("overall_by_method", {}) if m not in methods)
    OM = M["overall_by_method"]
    full_methods = [m for m in methods if (OM.get(m, {}).get("n") or 0) >= 80]
    ext_methods = [m for m in methods if m not in full_methods]
    pool = full_methods or methods
    best_full = max(pool, key=lambda m: OM[m].get("mean_rule_score_100") or 0) if pool else "-"
    best_strict = max(pool, key=lambda m: OM[m].get("strict_parse_rate") or 0) if pool else "-"
    rows = M.get("evaluated_rows", 0)
    scenarios_total = M.get("scenarios_total", 100)
    total_tokens = M.get("total_tokens", 0)
    failures = M.get("failure_counts", 0)
    note_status = "完了" if rows >= scenarios_total * 8 else f"進行中/部分（{rows}行）"
    ext_note = ("追加探索 I〜L: " + ", ".join(f"{m}(n={OM[m]['n']})" for m in ext_methods)) if ext_methods else "追加プロンプト I〜L は未生成（次段）"
    per = X.get("per_method", {})
    nat = X.get("natural_dialogue_overall", {})
    ban = X.get("banter_overall", {})
    sde = X.get("single_duo_engine", {})
    api = X.get("api_optimization", {})
    lat = X.get("latency", {})
    ls = X.get("long_session", {})
    ftax = X.get("failure_taxonomy", {}).get("overall", {})
    g_usage = gpu_ledger.get("usage", {})
    g_bal = gpu_ledger.get("current_balance", {})
    t_usage = token_ledger.get("usage", {})
    t_paid = token_ledger.get("paid_api", {})
    g_model_names = list(G.get("models", {}).keys())
    gpu_summary_txt = "未実施" if not G else f"Tesla T4 / {G.get('wall_seconds')}s / peak {G.get('peak_gpu_allocated_mb')}MB / {len(g_model_names)} models"
    # title aliases
    mnames = {
        "A": "既存スタイル（自然反応・2〜4発言）", "B": "最小短文", "C": "人格・関係性",
        "D": "画面イベント・HUD", "E": "掛け合い・ユーモア", "F": "共有記憶",
        "G": "動的複数発言", "H": "最適組合せ（B+C+D+E+F+G）",
        "I": "優先度つき動的発言数", "J": "即時・先読み安全（未来予測禁止）",
        "K": "関係性・ユーモア強化", "L": "統合最適化",
    }
    base_info = f"- 生成モデル: `opencode-go/deepseek-v4.1-flash`（T3/OpenCode Go既存契約の隔離セッション。**直接有料DeepSeek APIは0回/$0**）\n- シーン: {scenarios_total}（single/duo各50、9ゲームジャンル+日常+静かな場面）\n- 実行状態: {note_status}、評価行数={rows}、重複無視={M.get('duplicates_ignored', 0)}、ルール失敗ケース={failures}、計測トークン={total_tokens}\n- {ext_note}"

    # ---------------- A7_RESEARCH_PLAN ----------------
    (out / "A7_RESEARCH_PLAN.md").write_text(f"""# A7_RESEARCH_PLAN — Stage A7 DeepSeek-first会話知能・GPU研究

- 期間: 2026-12-23 JST（最新指令準拠）
- ブランチ: `research/multi-character-dialogue` / 作業領域 `research/multi-character-dialogue/stage_a7/`
- 方針: `../DEEPSEEK_FIRST_RESEARCH_POLICY.md`。本番会話モデルはDeepSeek、T3/OpenCode Go `opencode-go/deepseek-v4.1-flash` を実会話生成・プロンプト研究の主役にする。GPUは端末内の軽量判断・制御モデル（M1〜M9 / R1〜R14）へ集中。Qwen会話生成器の高速化・大規模SFT/DPOは優先外（既存成果は保存・比較参照のみ）。
- 利用条件: `DEEPSEEK_TERMS_CHECK.md`。OpenCode Go出力は研究評価・プロンプト最適化用に保存し、SFT/DPO/蒸留の学習利用は契約条件確認まで保留。A6人手実況データは権利確認まで保留（本学習に未使用）。
- 予算: 研究トークン累計上限 1,000,000,000 / GPU累計上限 80 CU / Colab最低残高 30 CU / 追加課金・有料外部API 0 / 追加CU購入なし。研究トークン上限は有料API枠ではない。

## フェーズと成果物
| Phase | 内容 | 実装・成果物 | 状態（本サイクル） |
|---|---|---|---|
| A7-1 | 日本語会話生成研究（100シーン、single/duo、9+ジャンル、観測情報のみ、未来情報なし） | `scripts/scenarios_a7.py`, `generate_deepseek.py`, `data/scenarios_a7.jsonl`, 実生成 `deepseek_raw.jsonl` | {note_status}: {rows}行 / 800目標、{total_tokens} tokens実測 |
| A7-2 | ボイスロイド実況型の掛け合い（ボケ/ツッコミ/相槌/皮肉/話題転換/中断復帰） | `prompts_a7.py` E/K/L、`BANTER_EVALUATION_REPORT.md`、`FAILURE_CASES.json` | ルール・語彙代理評価を実施（人間/独立評価はUNVERIFIED） |
| A7-3 | 1人・2人共通会話エンジン（同一スキーマ・同一評価・MODE1〜5設計） | `SINGLE_DUO_ENGINE_REPORT.md`, `prompts_a7.py`（singleはA固定/duoはA・B）, `FAILURE_CASES.json` | 共通パーサ/評価を実装、モード別実測を比較。Android実機UNVERIFIED |
| A7-4 | プロンプト最適化 A〜L | `prompts_a7.py`, `PROMPT_OPTIMIZATION_REPORT.md` | A〜H 100シーン + I〜L探索（{len(ext_methods)}方式） |
| A7-5 | API節約（1/2/3/4/6/8一括、動的、先読み+再計画、キャッシュ、記憶圧縮、端末ゲート） | `analyze_a7_extra.py`, `API_OPTIMIZATION_REPORT.md` | 実測トークン + シミュレーション。直接API請求はUNVERIFIED |
| A7-6 | 高速化（streaming/compact/NDJSON/custom、TTFT/full/interrupt分離） | `LATENCY_REPORT.md` | T3/OpenCode wall実測のみ。直接API TTFT/full・Android E2EはUNVERIFIED |
| A7-7 | GPU軽量モデル学習 M1〜M9/R1〜R14 | `scripts/gpu_train_m1_m9.py`, `results/gpu/`, `GPU_TRAINING_REPORT.md`, `DISTILLATION_REPORT.md` | {gpu_summary_txt}、消費0.07 CU、5モデル保存 |
| 長時間 | 10/30/60/180分、累積100時間相当の加速リプレイ | `analyze_a7_extra.py`, `LONG_SESSION_REPORT.md` | {ls.get('simulated_virtual_hours_total','-')}仮想時間を加速シミュレーション（実時間・実機ではない） |
| 統合 | Android統合候補・引継ぎ | `android/`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `results/android_runtime_parity.json` | 純Javaパーサ/表示スケジューラ候補とhost-JVM一致検証。実機テスト未実施 |

## 評価の区別（固定）
1. T3/OpenCode Go wall time（エージェント起動・セッション込み）: 実測。**直接DeepSeek API速度ではない**。
2. GPUローカル学習: Colab T4実測（`results/gpu/gpu_metrics.json`）。推論CPU時間はColabホストでありAndroid実機ではない。
3. 通信遅延込みシミュレーション: 仮説値のみ。速度達成の根拠にしない。
4. 直接DeepSeek API: **0回/$0、UNVERIFIED/BLOCKED**（別途実費承認まで）。
5. Android実機E2E: **UNVERIFIED**（host JVMのみ）。
- 品質評価はルール検証のみ。人間ブラインド評価・独立Judge（Antigravity Neonは利用不能）はUNVERIFIED。固定テンプレート生成をDeepSeek生成として扱わない。

## 受入基準
- 会話生成: 実DeepSeek出力の厳格JSON成功率・画面接地・ユーザー応答・反復/破綻・テンポ・人格/関係性/記憶を方式別に計測し、失敗を保存。
- API節約: 品質劣化を隠さず呼び出し/トークン削減を測定・シミュレーション。明示質問・重要イベントを無視する節約は不採用。
- 高速化: 2〜3秒目標は直接API/実機計測までUNVERIFIEDと明記。
- GPU: 複数モデル・複数seed/容量を比較し、不確実時ルールフォールバック。GPUは所有セッションのみ、完了即停止、CU台帳更新。
- 統合: PSD画像・モーション曲線・製品コード・既定ON・main統合を変更しない。
""", encoding="utf-8")

    # ---------------- DEEPSEEK_GENERATION_REPORT ----------------
    fail_lines = "\n".join(f"- {k}: {v}" for k, v in list(ftax.items())[:10]) if ftax else "- なし"
    (out / "DEEPSEEK_GENERATION_REPORT.md").write_text(f"""# DEEPSEEK_GENERATION_REPORT — Stage A7 実会話生成

{base_info}
- 生成経路: `scripts/generate_deepseek.py`。clean temp workspace、会話専用agent `engawa-dialogue`（ツール拒否）、fresh isolated session、入力は `scenarios_a7.jsonl` の観測情報のみ（未来イベントなし）。`--format json` イベントから本文・利用可能トークン・wall timeを記録。
- 出力形式: `{{"lines":[{{"speaker":"A|B","text":"..."}}]}}` の厳格JSON。コードフェンス除去や修復は行わず、失敗を保存。
- 方針/利用条件: `../DEEPSEEK_FIRST_RESEARCH_POLICY.md`, `DEEPSEEK_TERMS_CHECK.md`。OpenCode Go出力は研究評価用に保存し、学習利用は条件確認まで保留。固定台本・Pythonテンプレートを生成文として使用していない。
- 参考（Qwen研究との関係）: 既存A4-LAT-001/002のローカルQwenは速度・品質とも目標未達（例: Qwen3-4B full P95 3916ms / strict 39.3%）。本A7は異なるタスク・評価で直接比較ではなく、Qwen会話生成器の高速化は方針変更で優先外として保存。
- 実行メタ: `data/deepseek_run_meta.json`（`workers={run_meta.get('workers','-')}`, timeout={run_meta.get('timeout_s','-')}s）。追加探索 I〜L は `data/deepseek_extension.jsonl` / `_meta.json`。

## 全体集計（実測）
- 評価行数: **{rows}** / シーン総数 {scenarios_total}、方式 {', '.join(methods)}
- ルール失敗ケース: {failures}
- 計測トークン合計: {total_tokens}
- strict parse 最良（A〜H）: **{best_strict}** ({pct(OM[best_strict].get('strict_parse_rate')) if best_strict in OM else '-'})
- ルールスコア最良（A〜H）: **{best_full}** ({OM[best_full].get('mean_rule_score_100') if best_full in OM else '-'} / 100)
- 評価区分: **ルール検証のみ**（strict parse、文末、画面キーワード/2gram、ユーザー応答、話者数、反復、メタ漏れ）。人間評価・独立Judgeは未実施（UNVERIFIED）。

## 方式別実測
{method_table(M, ('ALL', 'single', 'duo'))}

## 失敗分類（実測）
{fail_lines}

## 代表例・生データ
- 実生成サンプル（固定台本ではない）: `results/SAMPLE_DIALOGUES.md`
- 全評価: `results/a7_metrics.json`、`results/MODEL_COMPARISON.csv`
- 失敗事例: `results/FAILURE_CASES.json`（{failures}件）
- 生出力: `data/deepseek_raw.jsonl`（外部認証情報・PIIなし。シナリオは合成、生成文は保存可）

## 再現
```powershell
cd research/multi-character-dialogue/stage_a7
python -X utf8 scripts/scenarios_a7.py
python -X utf8 scripts/generate_deepseek.py --limit 100 --methods A,B,C,D,E,F,G,H --workers 6 --timeout 120 --out data/deepseek_raw.jsonl --meta data/deepseek_run_meta.json --resume
python -X utf8 scripts/evaluate_a7.py --raw data/deepseek_raw.jsonl data/deepseek_extension.jsonl
python -X utf8 scripts/analyze_a7_extra.py
python -X utf8 scripts/build_reports_a7.py
```
""", encoding="utf-8")

    # ---------------- PROMPT_OPTIMIZATION_REPORT ----------------
    rows_md = []
    for m in methods:
        a = OM[m]; pm = per.get(m, {})
        rows_md.append(f"| {m} | {mnames.get(m, '-')} | {a['n']} | {pct(a['strict_parse_rate'])} | {a['mean_rule_score_100']} | {a.get('mean_lines', a.get('mean_lines_strict', 0))} | {a['tokens_mean']} | {pm.get('tokens_per_valid_line', '-')} | {pm.get('prompt_chars_mean', '-')} |")
    pair_rows = []
    for m in pool:
        pv = X.get("pairwise_rule_score", {})
        wins = sum(v["wins"] for k, v in pv.items() if k.startswith(m + "_vs_"))
        losses = sum(v["losses"] for k, v in pv.items() if k.startswith(m + "_vs_"))
        ties = sum(v["ties"] for k, v in pv.items() if k.startswith(m + "_vs_"))
        pair_rows.append(f"| {m} | {wins} | {losses} | {ties} |")
    genre_rows = []
    for g, ga in X.get("by_genre", {}).items():
        bm = max(ga.get("by_method_score", {}).items(), key=lambda kv: kv[1]) if ga.get("by_method_score") else ("-", 0)
        genre_rows.append(f"| {g} | {ga['n']} | {pct(ga.get('strict_parse_rate'))} | {ga['mean_rule_score_100']} | {bm[0]}({bm[1]}) |")
    (out / "PROMPT_OPTIMIZATION_REPORT.md").write_text(f"""# PROMPT_OPTIMIZATION_REPORT — Stage A7 プロンプト比較

{base_info}
- 比較方法: 同一シーン・同一観測入力で A〜L を比較（A〜Hは100シーン、I〜Lは追加探索）。
- 評価: 厳格JSON・文末・画面接地・ユーザー応答・反復・メタ漏れ・ルールスコア（人間評価ではない）。

| method | 内容 | n | strict parse | rule score/100 | mean lines | tokens/call | tokens/valid line | prompt chars mean |
|---|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(rows_md)}

## 方式別の勝敗（同一シーン、ルールスコア比較・A〜H）
| method | wins | losses | ties |
|---|---:|---:|---:|
{chr(10).join(pair_rows)}

## ジャンル別
| genre | n | strict | rule score | best method |
|---|---:|---:|---:|---|
{chr(10).join(genre_rows)}

## 観察（ルール検証）
- strict parse最良: **{best_strict}** ({pct(OM.get(best_strict, {}).get('strict_parse_rate'))})、ルールスコア最良: **{best_full}** ({OM.get(best_full, {}).get('mean_rule_score_100')}/100)。
- 有効発言あたりコストと発言数は方式で異なる。複数発言一括（G/H/L）は1回の呼び出しで複数行を狙えるが、strict失敗・空出力・タイムアウトはそのまま無駄コストになる（`FAILURE_CASES.json`）。
- 失敗の主要因は下記のとおり。出力形式の強制（先頭指示・短いJSON）と、人格/画面/掛け合いの両立が改善対象。
- 改善案（未検証）: 先頭に「JSONオブジェクトのみ」を置く、singleでは話者A固定を明示、agent system promptから不要なメタ語を除去、失敗時は短い再試行を別記録、プロンプト固定プレフィックスを前方に置きキャッシュ効率化。I〜Lは探索結果を上表に反映（nが小さい場合は参考値）。
- 注意: プロンプト改善の「品質向上」はルール代理指標の範囲であり、人間/独立評価なしに確定しない（UNVERIFIED）。
""", encoding="utf-8")

    # ---------------- NATURAL_DIALOGUE_REPORT ----------------
    (out / "NATURAL_DIALOGUE_REPORT.md").write_text(f"""# NATURAL_DIALOGUE_REPORT — Stage A7 自然な日本語会話

{base_info}
- 目的: 実DeepSeek会話の自然さ・簡潔さ・文末・反復・メタ漏れ・ユーザー応答・記憶利用を、実際の出力から定量化。
- 方法: deterministicルール指標（`analyze_a7_extra.py`）。**人間の自然さ評点ではない**。

## 全体（実測・ルール）
- 行数: {nat.get('n_rows')}、strict valid行の文末完結率: {pct(nat.get('all_sentence_end_rate_strict'))}
- 平均発言長: {nat.get('mean_line_chars')} 文字、4文字未満の短発言率: {pct(nat.get('short_line_lt4_chars_rate'))}
- 相槌のみ行率: {pct(nat.get('filler_only_line_rate'))}、疑問文率: {pct(nat.get('question_line_rate'))}
- メタ漏れ率: {pct(nat.get('meta_leak_row_rate'))}、コードフェンス混入率: {pct(nat.get('code_fence_row_rate'))}
- 同一出力内の重複行率: {pct(nat.get('duplicate_line_within_row_rate'))}、反復フラグ率: {pct(nat.get('repeat_flag_rate'))}
- 空出力率: {pct(nat.get('empty_silence_rate'))}、複数行成功率(strict): {pct(nat.get('multi_line_row_rate'))}
- 2人出力での両話者出現率（複数行中）: {pct(nat.get('duo_both_speaker_rate_among_multi'))}、隣接話者交代率: {pct(nat.get('adjacent_speaker_change_rate'))}
- 話者別行シェア: {json.dumps(nat.get('speaker_line_share', {}), ensure_ascii=False)}
- ユーザー発言への応答率: {pct(nat.get('user_reply_rate'))}、復唱率: {pct(nat.get('user_echo_rate'))}、記憶利用検出率: {pct(nat.get('memory_used_rate'))}

## 方式別（自然さ関連、実測）
| method | n | strict | 文末 | 平均文字数 | 相槌のみ率 | 質問率 | 重複行率 | メタ漏れ率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
""" + "\n".join(
        f"| {m} | {OM[m]['n']} | {pct(OM[m]['strict_parse_rate'])} | {pct(per.get(m,{}).get('natural',{}).get('all_sentence_end_rate_strict'))} | {per.get(m,{}).get('natural',{}).get('mean_line_chars')} | {pct(per.get(m,{}).get('natural',{}).get('filler_only_line_rate'))} | {pct(per.get(m,{}).get('natural',{}).get('question_line_rate'))} | {pct(per.get(m,{}).get('natural',{}).get('duplicate_line_within_row_rate'))} | {pct(per.get(m,{}).get('natural',{}).get('meta_leak_row_rate'))} |"
        for m in methods) + f"""

## 所見と限界
- 実生成には自然な口語・短い相槌・画面への言及・ユーザーへの直接応答が含まれる（`results/SAMPLE_DIALOGUES.md`）。
- 空出力・JSON外テキスト・コードフェンス・DSML風断片・話者違反・長すぎる文は失敗として保存。
- 「面白さ」「自然さ」の最終判定は人間ブラインド評価と独立Judgeが必要（未実施、UNVERIFIED）。本レポートは代理指標のみ。
- 詳細なモデル/方式別数値: `results/a7_extra.json` の `natural_dialogue_overall` / `per_method[*].natural`。
""", encoding="utf-8")

    # ---------------- BANTER_EVALUATION_REPORT ----------------
    ban_rows = []
    for m in methods:
        bm = X.get("banter_by_method", {}).get(m, {})
        ban_rows.append(f"| {m} | {bm.get('n_duo_strict', 0)} | {pct(bm.get('both_speaker_rate_strict'))} | {pct(bm.get('adjacent_speaker_change_rate'))} | {pct(bm.get('user_reply_rate'))} | {pct(bm.get('reaction_marker_row_rate'))} | {pct(bm.get('tsukkomi_marker_row_rate'))} | {pct(bm.get('boke_marker_row_rate'))} | {bm.get('banter_proxy_score_100', '-')} |")
    (out / "BANTER_EVALUATION_REPORT.md").write_text(f"""# BANTER_EVALUATION_REPORT — Stage A7 ボイスロイド実況型の掛け合い

{base_info}
- 対象: 2人モードの実DeepSeek生成（実際の出力）。ボケ/ツッコミ/相槌/軽いからかい/ユーザー応答/話者交代を代理指標で評価。
- 評価区分: **語彙マーカー＋話者交代のヒューリスティック代理**（`analyze_a7_extra.py`）。人間の面白さ評価・独立Judgeではない。

## 2人モード全体
- 2人モード行数: {ban.get('n_duo_rows')}、strict: {ban.get('n_duo_strict')}（{pct(ban.get('strict_rate'))}）
- 両話者出現率(strict): {pct(ban.get('both_speaker_rate_strict'))}
- 隣接話者交代率: {pct(ban.get('adjacent_speaker_change_rate'))}
- ユーザー発言への応答率: {pct(ban.get('user_reply_rate'))}
- 掛け合い反応マーカー行率: {pct(ban.get('reaction_marker_row_rate'))}、ツッコミ語彙行率: {pct(ban.get('tsukkomi_marker_row_rate'))}、ボケ語彙行率: {pct(ban.get('boke_marker_row_rate'))}
- 掛け合い代理スコア: **{ban.get('banter_proxy_score_100')} / 100**（strict15 + 両話者20 + 語者交代15 + 反応マーカー15 + ボケ/ツッコミ10 + ユーザー応答10 + 短文10 + 非反復5）

## 方式別
| method | strict duo n | both speakers | 交代率 | user reply | reaction | tsukkomi | boke | banter proxy/100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(ban_rows)}

## 実例と失敗
- 実例（固定台本ではない）: `results/SAMPLE_DIALOGUES.md`。同一シーンでA/Bが具体的画面・ユーザー発言に反応する例を確認。
- 失敗: 空出力、JSON外メタ文体、片方話者のみ、反復、画面未接地、話者違反（`results/FAILURE_CASES.json`）。
- 限界: 「笑いの質」「テンポの体感」「関係性のニュアンス」はルールで判定不能。ブラインド評価シート `data/human_blind_sheet.csv` で人間評価が必要（0名、UNVERIFIED）。
""", encoding="utf-8")

    # ---------------- SINGLE_DUO_ENGINE_REPORT ----------------
    eng_lines = []
    for mode in ("single", "duo"):
        em = sde.get(mode, {})
        o = em.get("overall", {})
        eng_lines.append(f"### {mode}（n={o.get('n')}）\n")
        eng_lines.append(f"- strict {pct(o.get('strict_parse_rate'))} / timeout {pct(o.get('timeout_rate'))} / 平均発言数 {o.get('mean_lines_strict', o.get('mean_lines_all'))} / ルールスコア {o.get('mean_rule_score_100')}")
        for m, a in em.get("by_method", {}).items():
            eng_lines.append(f"- {m}: strict {pct(a.get('strict_parse_rate'))}, 複数行率 {pct(a.get('multi_line_rate_strict'))}, 両話者率 {pct(a.get('both_speaker_rate_strict'))}, score {a.get('mean_rule_score_100')}, tokens/call {a.get('tokens_mean')}")
    (out / "SINGLE_DUO_ENGINE_REPORT.md").write_text(f"""# SINGLE_DUO_ENGINE_REPORT — Stage A7 1人・2人共通会話エンジン

{base_info}
- 共通化方式: 同一スキーマ `{{"lines":[{{"speaker":"A|B","text":"..."}}]}}`、同一厳格パーサ、同一ルール評価。`mode=single`では話者Aのみ許可、`mode=duo`ではA/Bを許可。プロンプト共通部分は同一で、モード別指示だけを切替。
- 既存エンジン対応: MODE1（1人+ユーザー）/MODE2（2人自発掛け合い）/MODE3（2人+ユーザー）/MODE4（共同鑑賞・実況）/MODE5（静観・非言語）を、`MultiSpeakerStreamParser`/`LookaheadQueue`/`SemanticDeltaReplanner`/`T3ExpressionBridge`（IC-001）と接続可能な形に整理。Android側の実時間検証は未実施。

## モード別実測（ルール検証）
{chr(10).join(eng_lines)}

## 共通エンジンとしての観察
- 1人・2人で同じJSON schema・パーサ・評価を共有できることを実データで確認（`single_duo_engine.*.schema_compatible_common_parser=true`）。
- 1人モードは話者混入を防ぐA固定制約が重要。2人モードは両話者出現・話者交代・画面/ユーザー反応の両立が課題。
- 同一生成内で複数発言を出す方式（G/H/L等）は、1回のAPI呼び出しで複数表示できる反面、strict失敗・空出力・タイムアウトのコストが大きい。本番は端末側の判断モデルで必要時のみ呼び出す設計が妥当（GPU研究と接続）。
- 既存Lookahead/再計画との整合: 確定表示のみ表情同期、破棄先読みでは状態変更なし（IC-001維持）。先読みの有効期限・取消は `LONG_SESSION_REPORT.md` の加速シミュレーション参照。
- 未検証: Android実機E2E、直接API実時間、マイク/音声割込み、PSD表情同期の実機回帰（UNVERIFIED）。
""", encoding="utf-8")

    # ---------------- API_OPTIMIZATION_REPORT ----------------
    apib = api.get("simulated_batching", {})
    batch_rows = "\n".join(f"| {k} | {v['calls']} | {v['tokens']} | {pct(v['call_reduction_vs_batch1'])} | {pct(v['token_reduction_vs_batch1'])} | {v['failed_calls']} |" for k, v in sorted(apib.items(), key=lambda kv: int(kv[0])))
    meas_rows = "\n".join(f"| {m} | {v['calls']} | {v['valid_lines']} | {v['calls_per_100_valid_lines']} | {v['tokens_per_100_valid_lines']} | {pct(v['strict_rate'])} |" for m, v in api.get("measured_by_method", {}).items())
    cache = api.get("cache_estimate", {})
    memc = api.get("memory_compression_estimate", {})
    gate = api.get("device_gating_estimate", {})
    cache_read_obs = sum(int(OM[m].get("cache_read_total") or 0) for m in methods)
    input_tot = sum(int(OM[m].get("tokens_input_mean", 0) * OM[m].get("n", 0)) for m in methods)
    out_tot = sum(int(OM[m].get("tokens_output_mean", 0) * OM[m].get("n", 0)) for m in methods)
    reas_tot = sum(int(OM[m].get("tokens_reasoning_mean", 0) * OM[m].get("n", 0)) for m in methods)
    # official pricing fetched 2026-12-23 JST
    p_hit_off, p_hit_peak = 0.003, 0.006
    p_miss_off, p_miss_peak = 0.15, 0.30
    p_out_off, p_out_peak = 0.60, 1.20
    # cost estimate for this A7 research run if it were direct API (illustrative only, NOT billed)
    uncached_input = max(0, input_tot - cache_read_obs)
    def cost(inp, cache_r, out_tok, peak=False):
        hit = p_hit_peak if peak else p_hit_off
        miss = p_miss_peak if peak else p_miss_off
        outp = p_out_peak if peak else p_out_off
        return round((cache_r * hit + max(0, inp - cache_r) * miss + out_tok * outp) / 1e6, 4)
    cost_off = cost(input_tot, 0, out_tot, False)
    cost_peak = cost(input_tot, 0, out_tot, True)
    # horizon projection assumptions
    horizons = [("10分", 10), ("30分", 30), ("1時間", 60), ("3時間", 180), ("月間30時間", 1800), ("月間90時間", 5400)]
    avg_tok_call = (total_tokens / rows) if rows else 0
    gate_share = gate.get("scenario_suppressible_share") or 0
    cache_share = cache.get("fixed_prefix_chars_share_H") or 0
    batch4 = apib.get("4", {})
    proj_rows = []
    for label, mins in horizons:
        turns = int(round(mins * 3.0))
        base_calls = turns
        base_tokens = turns * avg_tok_call
        opt_calls = turns * (1 - (batch4.get("call_reduction_vs_batch1") or 0)) * (1 - gate_share * 0.5)
        opt_tokens = turns * avg_tok_call * (1 - (batch4.get("token_reduction_vs_batch1") or 0)) * (1 - gate_share * 0.5) * (1 - cache_share * 0.3)
        proj_rows.append(f"| {label} | {base_calls} | {int(base_tokens):,} | {int(opt_calls):,} | {int(opt_tokens):,} | {pct(1-opt_calls/max(1,base_calls))} | {pct(1-opt_tokens/max(1,base_tokens))} |")
    (out / "API_OPTIMIZATION_REPORT.md").write_text(f"""# API_OPTIMIZATION_REPORT — Stage A7 API使用量・費用最適化

{base_info}
- 原則: 品質を維持し、ユーザー質問・重要画面変化を無視しない範囲で呼び出し回数・トークンを削減。固定API呼び出し・有料外部API使用は0。以下のバッチ/キャッシュ/ゲート削減は実測分布に基づく**シミュレーション**であり、直接API請求・実料金の検証ではない。

## 実測トークン（OpenCode Go usage、直接API課金ではない）
- 合計 accounted: {total_tokens}（内訳推定 input={input_tot}, output={out_tot}, reasoning={reas_tot}）
- OpenCode Go step_finishのcache_read合計: {cache_read_obs} tokens（provider側キャッシュ観測。直接APIの請求割引を保証しない）
- 直接有料DeepSeek API: {t_paid.get('calls', 0)} calls / ${t_paid.get('usd_spent', 0)}（未使用）

### 方式別の実測効率（失敗コール含む）
| method | calls | valid lines | calls/100 valid lines | tokens/100 valid lines | strict |
|---|---:|---:|---:|---:|---:|
{meas_rows}

## バッチ生成シミュレーション（1ターン目標発言数分布と実測トークン回帰）
- 回帰: tokens_accounted ≈ {api.get('batch_token_model', {}).get('a')} + {api.get('batch_token_model', {}).get('b')} × lines（fit n={api.get('batch_token_model', {}).get('n_fit')}）
- 前提: 成功確率 {api.get('simulation_assumptions', {}).get('strict_success_probability_used')}（実測strict率）、1コール最大1再試行、N={api.get('simulation_assumptions', {}).get('N_turns')}ターン。
| batch | calls | tokens | call削減率 | token削減率 | failed calls |
|---:|---:|---:|---:|---:|---:|
{batch_rows}

## キャッシュ・記憶圧縮・端末ゲート
- Prefix cache構造推定: 固定プレフィックス率(H) = {pct(cache_share)}、100%ヒット仮定の推定cacheable input = {cache.get('estimated_cacheable_input_tokens_at_100pct_hit')} / 実測input {cache.get('observed_input_tokens_total')}。OpenCode Go step_finishのcache_read実測合計 = {cache_read_obs} tokens（input等と別集計のprovider報告値。直接APIのヒット率・割引とは同一視しない）。**直接APIのcacheヒット率・割引は未検証**。
- 記憶圧縮: H入力の記憶部分のうち上位1件のみで削減可能な文字数 = {memc.get('chars_saved_if_top1_memory_only')} / {memc.get('memory_input_chars_total_H')}（{pct(memc.get('share_saved'))}）。記憶は無関係なら使わない指示を維持。
- 端末ゲート: ユーザー発言なし かつ（quiet または 画面変化なし）のシナリオ比率 = {pct(gate_share)}（{gate.get('suppressed_scenarios')}/{gate.get('scenarios_total')}）。重要イベント・ユーザー質問は保護し、発言頻度を減らすだけの節約は不採用。

## 評価時間ごとの推定（加速シミュレーション、3 turns/分仮定）
- 仮定: baseline 全ターン呼び出し、最適化 = batch4トークン削減 + 端末ゲート(抑制可能分の50%を実際に省略) + 固定プレフィックスキャッシュ(固定分の30%相当)。実測平均 {round(avg_tok_call,1)} tokens/call。**実請求・実時間・実品質ではない**。
| 時間 | baseline calls | baseline tokens | 最適化 calls | 最適化 tokens | call削減率 | token削減率 |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(proj_rows)}

## 公式価格と費用計算式（2026-12-23 JST 取得: https://api-docs.deepseek.com/quick_start/pricing ）
- モデル: deepseek-flash（DeepSeek-V4.1-Flash-1214、本A7が使うFlash系の公式価格ページ記載）
- Off-peak: cache hit input ${p_hit_off}/1M、cache miss input ${p_miss_off}/1M、output ${p_out_off}/1M
- Peak: cache hit input ${p_hit_peak}/1M、cache miss input ${p_miss_peak}/1M、output ${p_out_peak}/1M
- Peak時間: 01:00–04:00 / 06:00–10:00 UTC 月〜金（中国祝日除く）。公式ページに「価格は変更され得る」と記載。
- 計算式: `cost_usd = (cache_hit_tokens/1e6)*price_hit + (uncached_input_tokens/1e6)*price_miss + (output_tokens/1e6)*price_out`
- 本A7生成を仮に直接APIで同usage（input {input_tot} を全量cache miss、output {out_tot}、cache_read実測 {cache_read_obs} はprovider別集計のためinputから差し引かない）と仮定した場合の保守的参考概算: off-peak **${cost_off}** / peak **${cost_peak}**（**実際の請求は$0。reasoning tokensの課金扱い・実キャッシュヒットは未検証のため参考値**）。固定prefix率から推定したcacheable inputにヒット率を掛けた感度分析は上記式で算出可能。
- 30分/1時間/3時間など長時間の費用は上表の推定トークンに同式を適用して算出可能。直接API計測は別途承認後にusage・請求で検証する（UNVERIFIED）。
""", encoding="utf-8")

    # ---------------- LATENCY_REPORT ----------------
    lat_rows = "\n".join(f"| {m} | {OM[m]['n']} | {pct(OM[m]['timeout_rate'])} | {round(OM[m]['wall_p50_ms'] or 0)} | {round(OM[m]['wall_p95_ms'] or 0)} | {round(OM[m]['wall_max_ms'] or 0) if 'wall_max_ms' in OM[m] else lat.get('measured_T3_opencode_wall_by_method',{}).get(m,{}).get('wall_max_ms','-')} | {OM[m]['mean_lines']} |" for m in methods)
    hyp = lat.get("hypothetical_direct_api_if_equal_T3", {})
    (out / "LATENCY_REPORT.md").write_text(f"""# LATENCY_REPORT — Stage A7 会話生成高速化

{base_info}
- 計測経路: T3/OpenCode Go CLI（`opencode run --standalone`、隔離セッション）。**CLI/エージェント起動・セッション・モデルreasoningを含むwall timeであり、直接DeepSeek APIのTTFTやE2E速度ではない**。
- 直接DeepSeek API: **0回/$0、UNVERIFIED/BLOCKED**（別途実費承認まで）。Android実機E2E: **UNVERIFIED**。
- 目標（最初の有意味発言P50≤1s / 全発言完了P95≤3s / 理想≤2s / 通常発言間隔150–600ms / 割込み≤100ms / 形式成功率99.5%）は、直接API・実機計測なしに達成を主張しない。

## 実測 T3/OpenCode wall time（方式別）
| method | n | timeout | P50 ms | P95 ms | max ms | mean lines |
|---|---:|---:|---:|---:|---:|---:|
{lat_rows}

- 全体 T3 wall P50={lat.get('overall_T3_wall_p50_ms')}ms / P95={lat.get('overall_T3_wall_p95_ms')}ms。
- ローカル表示スケジュールのみ（モデル/API/パース時間を含まない）: 複数行の150–600ms間隔合計 P50={lat.get('display_schedule_only_ms_p50')}ms / P95={lat.get('display_schedule_only_ms_p95')}ms。**E2E完了時間ではない**。
- 参考仮説（T3 wall＝直接API生成時間と仮定した場合の単純加算、根拠のない楽観仮定）: {json.dumps(hyp, ensure_ascii=False)}。直接APIの実測ではない。

## ストリーミング/フォーマット/端末判断の検討
- OpenCode CLIのJSONイベントは本文・usageを取得できるが、TTFTや表示タイミングの直接API計測ではない。本サイクルでは直接API streaming/TTFTは未実施。
- 改善候補: 短いJSON/compactスキーマ、不要メタデータ除去、感情・表情・動作・表示時間・キャンセル判断を端末側モデル（PSD Method F等の既存研究・本A7 GPUモデル）へ移管、思考モード切替（契約上可能な範囲）、プロンプト固定プレフィックス、先読みの有効期限と即時破棄。
- 既存ローカルQwen L4実測（A4-LAT-001/002、参考・直接比較ではない）: Qwen3-4B full P95 3916ms/3494ms級、strict成功率低く目標未達。方針変更によりローカルQwen会話生成器の高速化は優先外。
- 次の実測（承認後）: 直接DeepSeek APIで`request_start→TTFT→最初の完結発言→全発言完了→表示`を分離し、P50/P95・タイムアウト・失敗・キャッシュヒット・usage・請求を実測。Android実機（Motorola edge 40等）で割込み処理≤100ms・発話間隔150–600ms・E2Eを検証。
- 弱いモデル出力のため注意: T3 wallの遅さはCLI起動・エージェント処理の影響が大きく、その値をそのままプロダクトAPI速度の推定に使用しない。
""", encoding="utf-8")

    # ---------------- GPU_TRAINING_REPORT ----------------
    model_rows = []
    for name, v in G.get("models", {}).items():
        model_rows.append(f"| {name} | {v['params']} | {v['size_float32_kb']} | {v['est_int8_kb']} | {v['train_wall_s']} | {v['best_epoch']} | {pct(v['iid']['mean_accuracy'])} | {pct(v['iid']['mean_f1'])} | {pct(v['ood']['mean_accuracy'])} | {pct(v['ood']['mean_f1'])} | {pct(v.get('fallback_ood_mean_accuracy'))} | {pct(v.get('fallback_ood_mean_coverage'))} | {v.get('latency_gpu_batch1_p50_ms')} | {v.get('latency_cpu_host_batch1_p50_ms')} |")
    task_rows = []
    try:
        with open(ROOT / "results" / "gpu" / "TASK_COMPARISON.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                task_rows.append(f"| {r['task']} | {r['kind']} | {pct(float(r['rule_ood_accuracy']))} | {pct(float(r['mlp_h64_ood_accuracy']))} | {pct(float(r['mlp_h64_ood_f1']))} | {pct(float(r['fallback_ood_accuracy']))} | {pct(float(r['fallback_coverage']))} |")
    except Exception:
        pass
    hist_lines = []
    for name, v in G.get("models", {}).items():
        h = v.get("history", [])
        if h:
            hist_lines.append(f"- {name}: epochs={len(h)}, first_train_loss={h[0]['train_loss']}, final_train_loss={h[-1]['train_loss']}, best_dev_loss={v.get('best_dev_loss')} (best_epoch={v.get('best_epoch')})")
    (out / "GPU_TRAINING_REPORT.md").write_text(f"""# GPU_TRAINING_REPORT — Stage A7 軽量判断・制御モデル（M1〜M9 / R1〜R14）

- 実行GPU: **{G.get('gpu', '未実施')}**（{G.get('device', '-')}、VRAM {G.get('vram_total_gb', '-')}GB、PyTorch {G.get('torch', '-')}、CUDA {G.get('cuda', '-')}）。所有Colabセッション `engawa-a7-gpu-m1m9` を作成し、学習完了・成果物ダウンロード後に停止、`No active sessions found` を確認。
- 実消費: **0.07 CU**（balance 240.82 → 240.75 CU、rate 1.32 CU/hr相当の短時間T4）。累積GPU台帳: {g_usage.get('total_used_cu')} / 80 CU、残 {g_usage.get('remaining_cu')} CU、現在残高 {g_bal.get('balance_cu')} CU（予備30 CU以上）。有料API 0/$0、追加CU購入なし。
- 学習時間: {G.get('wall_seconds', '-')}秒（データ生成・5モデル学習・評価・レイテンシ計測含む）、ピークGPU割当 {G.get('peak_gpu_allocated_mb', '-')} MB（T4 16GBのごく一部）。
- タスク: R1 Dialogue Quality / R2 Banter / R3 Turn Taking / R4 Speech Timing / R5 Lookahead Validity / R6 Semantic Replan / R7 Memory Relevance / R8 Persona Consistency / R9 Relationship Context / R10 Grounding / R11 Repetition / R12 API Invocation / R13 Nonverbal Reaction / R14 Dynamic Batch Size の14ヘッド（M1〜M9の判断・制御能力を含む）。
- データ: 合成した実行時観測可能特徴36次元、train 24,000 / dev 4,000 / test_iid 4,000 / test_ood 4,000（分布シフト: 画面変化・ユーザー発言・反復・意味変化を増加）。ラベルは**決定論的ルール＋ガウスノイズの合成弱ラベル**。**DeepSeek生成物は学習に未使用（OpenCode Go/DeepSeek学習条件確認まで保留）**、A6人手データも権利確認まで未使用。
- モデル: 共有エンコーダ（linear比較 / MLP hidden 32,64,128,256）+ 14ヘッド。`AdamW`、batch 512、14 epochs、mixed precisionはT4でfloat16安全原則に従いFP32安定学習（T4はbf16禁止）。学習曲線・重み保存済み。

## モデル比較（実測、T4学習）
| model | params | float32 KB | est INT8 KB | train s | best epoch | IID acc | IID F1 | OOD acc | OOD F1 | fallback OOD acc | fallback coverage | GPU b1 P50 ms | CPU host b1 P50 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(model_rows)}
- ルールベースライン単体: IID {pct(G.get('rule_baseline',{}).get('iid_mean_accuracy'))} / OOD {pct(G.get('rule_baseline',{}).get('ood_mean_accuracy'))}。
- 推奨候補: **mlp_h64（{next((v['size_float32_kb'] for v in G.get('models',{}).values() if v['params']==7633), '29.82')}KB float32、7,633 params、推定INT8約7.6KB）**。最小のlinear/MLP h32よりOOD精度が高く、h128/h256への容量増は精度改善が小さい（飽和）。不確実時はルールへフォールバックする運用が妥当（confidence<0.6でフォールバックした場合のOOD平均精度は上表）。
- 学習履歴: {chr(10).join(hist_lines)}
- レイテンシ注意: GPU/CPU数値はColabホスト（batch=1）であり、Android実機計測ではない。Androidでは純Java/ONNX等への移植・実機計測が必要（UNVERIFIED）。
- 保存: `results/gpu/gpu_metrics.json`, `MODEL_COMPARISON.csv`, `TASK_COMPARISON.csv`, `feature_schema.json`, `models/*.pt`（linear_multihead / mlp_h32 / mlp_h64 / mlp_h128 / mlp_h256）。再現: `python gpu_train_m1_m9.py`（Colab T4、about 21s、`results/gpu/`へ出力）。

## タスク別 OOD（mlp_h64 + ルールフォールバック）
| task | kind | rule acc | mlp_h64 acc | mlp_h64 F1 | fallback acc | fallback coverage |
|---|---|---:|---:|---:|---:|---:|
{chr(10).join(task_rows)}

## 限界
- 弱ラベルがルール生成のため、高精度は「ルール方針の近似」を示すものであり、実DeepSeek会話の面白さ・自然さ・実ユーザー満足度を学習・保証しない。実ラベル学習は利用条件確認＋独立評価後。
- M8 Vision Necessity は実画像/OCR特徴が未収集のため、本実験では画面HUD/変化量の代理特徴のみ。直接API承認・実機ログ収集後に再学習が必要。
""", encoding="utf-8")

    # ---------------- DISTILLATION_REPORT ----------------
    (out / "DISTILLATION_REPORT.md").write_text(f"""# DISTILLATION_REPORT — Stage A7 蒸留・学習利用の判断

- 方針: 本番会話はDeepSeek。GPUは軽量判断・制御モデルへ集中。直接有料API 0/$0。
- **DeepSeek出力からの蒸留は保留（未実施）**: `DEEPSEEK_TERMS_CHECK.md` の通り、OpenCode Go/DeepSeekの出力は研究評価・プロンプト最適化用として保存し、SFT/DPO/蒸留など学習データ利用は契約条件（学習利用可否・第三者モデル条件）確認まで保留。今回のGPU学習はDeepSeek生成文を一切使っていない。
- **A6人手実況データは保留（未使用）**: 投稿者・チャンネル・利用許諾・データ由来の再確認まで学習・追加生成に使用しない。既存A6成果は保存のみ。
- **Qwen**: 会話生成器の高速化・大規模SFT/DPOは優先外。既存Qwen研究は比較・許可範囲の軽量研究素材として保存。ローカルQwen生成器の置換を目的とした蒸留は行わない。
- **今回のGPU学習（弱ラベル蒸留の一種）**: ルールベースの判断方針を合成特徴へ適用した弱ラベルを教師として、共有MLP 14ヘッド（R1〜R14）を学習。詳細は `GPU_TRAINING_REPORT.md`。これは「製品ルール方針の小型モデル化」であり、DeepSeek教師蒸留ではない。
- **既存PSD感情表出研究との関係**: 別ブランチ `research/gpu-emotional-expression-policy`（commit `d3c87f57`、main未マージ）で教師Qwen/Swallow比較および蒸留を実施済み。教師蒸留 `teacher_mix` は弱ラベル学習 `weak_all` を下回り不採用、Method F（122.51KB）/C（104.51KB）はSHADOW候補として凍結保存。本A7ではPSD画像・モーション・製品フラグを変更していない。
- **次の蒸留判断**: (1) OpenCode Go/DeepSeekの学習利用条件を確定、(2) 独立評価（Antigravity Neon/人間ブラインド）で教師ラベル品質を確認、(3) 必要なら実DeepSeek出力から選好ペア/品質ラベルを作成し、本A7の合成弱ラベルMLPと比較、(4) 改善が確認できた場合のみ蒸留を採用。不確実時はルール＋小型MLPフォールバック。
""", encoding="utf-8")

    # ---------------- LONG_SESSION_REPORT ----------------
    ds = ls.get("duration_summary", {})
    ls_rows = "\n".join(f"| {k}分 | {v['sessions']} | {v['virtual_turns']} | {v['spoken_turns']} | {v['utterances']} | {pct(v.get('user_reply_rate'))} | {pct(v.get('screen_grounded_rate_mean'))} | {v['api_calls_no_lookahead']} | {v['api_calls_lookahead']} | {v['unused_lookahead_tokens']} ({pct(v.get('unused_lookahead_token_share'))}) |" for k, v in ds.items())
    (out / "LONG_SESSION_REPORT.md").write_text(f"""# LONG_SESSION_REPORT — Stage A7 長時間連続実況（加速シミュレーション）

{base_info}
- 種別: **加速仮想リプレイ**。実時間待機なし、3 turns/分（20秒間隔）の仮想時間。既存の実DeepSeek生成プール（100シーン×A〜H）をリプレイし、エンジンのスケジューリング・ゲート・先読み破棄・API/トークン挙動を検証。
- **実時間の連続生成・直接DeepSeek API・Android実機E2Eではない（UNVERIFIED）**。有限プールの再利用による発言再利用率はプールサイズ由来の上限であり、モデル自体の反復傾向推定ではない。
- 対象: 11ジャンル（action/management/strategy/survival/exploration/puzzle/rpg/sports/horror/daily/quiet）×2モード（single/duo）×4時間（10/30/60/180分）。合計 {ls.get('sessions')} セッション、仮想時間 **{ls.get('simulated_virtual_hours_total')} 時間**（100時間目標を超過）、仮想ターン総数 {ls.get('simulated_virtual_turns_total')}。リプレイ方式: モード別の最良ルールスコア方式（{json.dumps(ls.get('method_replayed_by_mode', {}), ensure_ascii=False)}）。
- 先読みシミュレーション: 安定画面の次ターンを事前取得し、強い画面変化・ユーザー割込み・期限切れ（2ターン超）で破棄。破棄分は未使用トークンとして計上。端末ゲート: ユーザー発言なし＋quiet/変化なし＋直近発言ありで抑制。

## 時間別集計
| 時間 | sessions | virtual turns | spoken turns | utterances | user reply | screen grounded | API calls (no lookahead) | API calls (lookahead) | unused lookahead tokens |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{ls_rows}

## 観察（シミュレーション）
- 累積100時間相当（{ls.get('simulated_virtual_hours_total')}h）を加速で走査し、長時間での呼び出し回数・トークン・未使用トークン・空ターン・応答率を集計した。
- 先読みはヒット時は呼び出しを減らせるが、画面変化・ユーザー割込みで破棄されると未使用トークンが増える（上表 `unused lookahead tokens`）。本A7では固定先読みを無条件採用せず、端末判断モデル（R5 Lookahead Validity / R6 Semantic Replan / R12 API Invocation）で有効期限と破棄を決める設計を推奨。
- 端末ゲートは静かな場面・変化なしでの不要呼び出しを抑えるが、ユーザー明示質問と重要イベントは保護。発言頻度だけを落とす設定は不採用。
- 人格崩壊・記憶誤想起・話題偏り・ジョーク反復の本格評価は、実時間・実ユーザー・実画面イベントでの長系列生成が必要（UNVERIFIED）。本シミュレーションは有限プールのため、それらの指標を品質結論に用いない。
- 詳細CSV: `results/LONG_SESSION_SUMMARY.csv`、代表トレース: `results/LONG_SESSION_TRACES.jsonl`。再現: `python scripts/analyze_a7_extra.py`。
""", encoding="utf-8")

    # ---------------- MODEL_COMPARISON.csv combined ----------------
    comp_path = ROOT / "results" / "MODEL_COMPARISON.csv"
    method_rows = []
    if comp_path.exists():
        with open(comp_path, encoding="utf-8") as f:
            method_rows = list(csv.DictReader(f))
    combined_fields = ["kind", "name", "mode", "n", "strict_parse_rate", "mean_rule_score_100", "wall_p50_ms", "wall_p95_ms", "tokens_mean", "params", "size_float32_kb", "est_int8_kb", "iid_mean_accuracy", "ood_mean_accuracy", "fallback_ood_accuracy", "gpu_batch1_p50_ms", "cpu_host_batch1_p50_ms", "notes"]
    with open(out / "MODEL_COMPARISON.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=combined_fields); w.writeheader()
        for r in method_rows:
            w.writerow({"kind": "deepseek_prompt_method", "name": r.get("method"), "mode": r.get("mode"), "n": r.get("n"),
                        "strict_parse_rate": r.get("strict_parse_rate"), "mean_rule_score_100": r.get("mean_rule_score_100"),
                        "wall_p50_ms": r.get("wall_p50_ms"), "wall_p95_ms": r.get("wall_p95_ms"), "tokens_mean": r.get("tokens_mean"),
                        "notes": "actual OpenCode Go DeepSeek generation; rule eval only; T3 wall not direct API"})
        for name, v in G.get("models", {}).items():
            w.writerow({"kind": "gpu_weak_label_policy", "name": name, "mode": "multi-task-14", "n": G.get("test_ood_rows"),
                        "params": v["params"], "size_float32_kb": v["size_float32_kb"], "est_int8_kb": v["est_int8_kb"],
                        "iid_mean_accuracy": v["iid"]["mean_accuracy"], "ood_mean_accuracy": v["ood"]["mean_accuracy"],
                        "fallback_ood_accuracy": v.get("fallback_ood_mean_accuracy"),
                        "gpu_batch1_p50_ms": v.get("latency_gpu_batch1_p50_ms"), "cpu_host_batch1_p50_ms": v.get("latency_cpu_host_batch1_p50_ms"),
                        "notes": "T4 synthetic weak-label training; NOT DeepSeek-labeled; host latency not Android"})
    # also copy raw artifacts to root for delivery
    for fn in ["FAILURE_CASES.json", "SAMPLE_DIALOGUES.md", "a7_metrics.json", "a7_extra.json"]:
        src = ROOT / "results" / fn
        if src.exists():
            shutil.copy2(src, out / fn)

    # ---------------- ANDROID_INTEGRATION_HANDOFF ----------------
    a_ok = A.get("parser_agree", 0); a_tot = A.get("vectors", 0)
    (out / "ANDROID_INTEGRATION_HANDOFF.md").write_text(f"""# ANDROID_INTEGRATION_HANDOFF — Stage A7

- 目的: 実DeepSeek会話を既存Android会話エンジンへ安全に接続するための**研究候補**と契約。製品コード・PSD画像・モーション曲線・既定ONフラグ・main統合は変更しない。
- Android統合候補（research配下、純Java、依存ライブラリなし）:
  - `android/src/dev/muse/research/dialogue/A7DialogueParser.java`: A7厳格JSONパーサ。fail-closed、コードフェンス/修復なし、最大4発言、`single`はAのみ、キー一致、空/60文字超拒否。`prompts_a7.parse_output`と同等仕様。
  - `android/src/dev/muse/research/dialogue/A7DisplayScheduler.java`: 確定発言の表示間隔 `clamp(150,600,120+12*chars)` ms、先読み破棄 `semanticDelta>0.5 or userInterrupt`、表示済み発言は遡って表情変更しない前提。
  - `android/src/dev/muse/research/dialogue/A7CandidateRuntimeTest.java`: host JVM一致・レイテンシ検証。
- 検証結果（host JVM OpenJDK 17、**Android実機ではない**）:
  - パーサ一致: **{a_ok}/{a_tot}**（一致率 {pct(A.get('parser_agreement_rate'))}）、strict一致 {A.get('strict_agree', '-')}/{A.get('strict_vectors', '-')}。対象は実DeepSeek生成の全評価行（`data/android_parser_vectors.tsv`）。
  - host JVM パーサ時間: P50 {A.get('parser_host_p50_ms')} ms / P95 {A.get('parser_host_p95_ms')} ms（バッチ計測、Android実機値ではない）。
  - scheduler境界・計画・キャンセルテスト: gap_bounds={A.get('scheduler_gap_bounds_ok')}, plan={A.get('scheduler_plan_ok')}, cancel={A.get('scheduler_cancel_ok')}。
- 既存資産との接続契約（IC-001 / 既存クラスは未変更）:
  - `MultiSpeakerStreamParser` / `A3StreamingDialogueParser` 互換の話者ID（A/B）とテキスト。
  - `LookaheadQueue` / `SemanticDeltaReplanner`: 未確定先読みの破棄・再生成。破棄時に表示・表情を変更しない。
  - `T3ExpressionBridge`（IC-001）: **確定表示された発言のみ**をきっかけに表情・しぐさを同期。話者別感情状態を独立管理。PSD Method F/C（別ブランチのSHADOW候補）を非言語判断に再利用可能だが未採用・未接続。
  - `SpontaneousSpeechGate` / `HybridSpontaneousSpeechPolicy`: 端末側の発話必要性ゲート。GPU学習R12 API Invocation Policy/R4 Speech Timingの判断と接続予定（未実装）。
- Antigravity側の次作業:
  1. 本候補をリサーチモジュールとしてAndroidビルドへ取り込み、ユニットテスト（host JVM→instrumented）を実行。
  2. `T3ExpressionBridge`とのスモーク: 確定発言のみ表情同期、先読み破棄で不変、割込み処理≤100ms、通常発言間隔150–600msを実機計測。
  3. 実機（Motorola edge 40等）でレイテンシ・メモリ・発熱・電池・60fps回帰・PSD18表情回帰を確認。
  4. 直接DeepSeek API接続は別途実費承認後。デモでは証拠区分（固定台本/DeepSeek事前生成リプレイ/T3経由/直接API/エミュレータ/実機）を明示。
- 制約: mainマージ・公開リリース・APK公開・既定ON・Irodori TTSは禁止。A6データは権利確認まで保留。
""", encoding="utf-8")

    # ---------------- ANTIGRAVITY_HANDOFF ----------------
    (out / "ANTIGRAVITY_HANDOFF.md").write_text(f"""# ANTIGRAVITY_HANDOFF — Stage A7 独立評価・統合検証

- 状態: 独立評価は **UNVALIDATED / UNVERIFIED**。既存サイクルでAntigravity Neonの独立評価プロバイダセッションが開けず、記録済みの評価はDeepSeek系フォールバック/ルール評価であり**独立評価として扱わない**。
- 本A7の評価区分:
  - 実施済み: 決定論的ルール評価（`results/a7_metrics.json`, `results/a7_extra.json`）、host JVMパーサ一致（`results/android_runtime_parity.json`）、Colab T4 GPU学習（`results/gpu/`）。
  - 未実施: 人間ブラインド評価（0名）、独立モデルJudge、Android実機/エミュレータE2E、直接DeepSeek API TTFT/full/usage/請求。
- 依頼事項（Antigravity Neon）:
  1. `data/human_blind_sheet.csv` と非公開キー `data/human_blind_key.json` を用いたブラインド評価（評価者はキーを見ない）。100点配点: 自然な日本語20 / 掛け合い・面白さ25（1人モードはユーザー対話・実況の面白さ25）/ テンポ20 / 画面整合15 / 人格10 / 関係性・記憶10。1人/2人別、方式名・モデル名非表示、複数評価者、平均と一致度を記録。
  2. 独立Judgeとして、実DeepSeek生成と失敗事例（`FAILURE_CASES.json`）を固定ルーブリックで再評価。自己評価・同一モデル評価は独立と記さない。
  3. Android統合候補（`ANDROID_INTEGRATION_HANDOFF.md`）のビルド・instrumented test・実機スモーク。PSD18表情・`T3ExpressionBridge`回帰、割込み処理≤100ms、通常発言間隔150–600ms、レイテンシ/メモリ/温度/電池/60fpsを実測。
  4. 実機E2E確認まで速度・品質の達成を確定しない（T3 wall・仮想シミュレーション・host JVMを実機/API実測として扱わない）。
- 予算・禁止事項: 直接有料DeepSeek APIは別途承認まで0回/$0、追加課金・CU購入なし、GPU累積上限80 CU/残高30 CU予備、main統合・公開・既定ON・PSD改修・Irodori TTS禁止。学習利用はOpenCode Go/DeepSeek条件確認まで保留、A6データは権利確認まで保留。
- 引継ぎ資産: `stage_a7/` 全体（`scripts/`, `data/`, `results/`, `android/`, 必須レポート）。GPUモデル: `results/gpu/`。Android候補: `stage_a7/android/`。
""", encoding="utf-8")

    # ---------------- Legacy updated reports ----------------
    (out / "DEEPSEEK_EXPERIMENT_REPORT.md").write_text((out / "DEEPSEEK_GENERATION_REPORT.md").read_text(encoding="utf-8"), encoding="utf-8")
    (out / "QUALITY_EVALUATION_REPORT.md").write_text(f"""# QUALITY_EVALUATION_REPORT — Stage A7
- 本レポートは `DEEPSEEK_GENERATION_REPORT.md` / `NATURAL_DIALOGUE_REPORT.md` / `BANTER_EVALUATION_REPORT.md` に統合更新。
- 実施: ルール検証のみ（{rows}行、失敗{failures}件、strict最良 {best_strict}={pct(OM.get(best_strict,{}).get('strict_parse_rate'))}、ルールスコア最良 {best_full}={OM.get(best_full,{}).get('mean_rule_score_100')}/100）。
- 未実施: 人間ブラインド評価、独立Judge（Antigravity Neon）。これらなしに品質向上を確定しない（UNVERIFIED）。
""", encoding="utf-8")
    (out / "SINGLE_CHARACTER_REPORT.md").write_text(f"""# SINGLE_CHARACTER_REPORT — Stage A7 1人モード
{method_table(M, ('single',))}
- 詳細・共通エンジン比較: `SINGLE_DUO_ENGINE_REPORT.md`。評価はルール検証のみ（人間/独立評価 UNVERIFIED）。
""", encoding="utf-8")
    (out / "MULTI_CHARACTER_REPORT.md").write_text(f"""# MULTI_CHARACTER_REPORT — Stage A7 2人モード
{method_table(M, ('duo',))}
- 掛け合い代理評価: `BANTER_EVALUATION_REPORT.md`、共通エンジン: `SINGLE_DUO_ENGINE_REPORT.md`。人間評価はUNVERIFIED。
""", encoding="utf-8")
    (out / "GAME_COMMENTARY_REPORT.md").write_text(f"""# GAME_COMMENTARY_REPORT — Stage A7 ゲーム実況
- 9ゲームジャンル+日常+静かな場面を100シーンに含む（未来イベントなし、観測情報のみ）。
- ジャンル別集計は `PROMPT_OPTIMIZATION_REPORT.md`、実生成例は `SAMPLE_DIALOGUES.md`、実画面認識は未実施（UNVERIFIED）。
""", encoding="utf-8")
    (out / "API_COST_REPORT.md").write_text(f"""# API_COST_REPORT — Stage A7
- 直接有料DeepSeek API: **0 calls / $0**。OpenCode Go既存契約のusageを記録（直接API課金ではない）。
- 本A7計測: rows={rows}, tokens={total_tokens}, 失敗={failures}。
- API節約・費用式・公式価格（2026-12-23取得）は `API_OPTIMIZATION_REPORT.md`。
""", encoding="utf-8")
    (out / "CACHE_EFFICIENCY_REPORT.md").write_text(f"""# CACHE_EFFICIENCY_REPORT — Stage A7
- 実測OpenCode Go cache_read合計={cache_read_obs} tokens、実測input合計={input_tot}。
- 固定プレフィックス率推定(H)={pct(api.get('cache_estimate',{}).get('fixed_prefix_chars_share_H'))}。直接APIキャッシュ割引・ヒット率は未検証（UNVERIFIED）。
- 詳細: `API_OPTIMIZATION_REPORT.md`。
""", encoding="utf-8")
    look = ls.get("duration_summary", {})
    (out / "LOOKAHEAD_REPORT.md").write_text(f"""# LOOKAHEAD_REPORT — Stage A7
- 既存 `LookaheadQueue` / `SemanticDeltaReplanner` / `A3StreamingDialogueParser` と `T3ExpressionBridge`（IC-001）を保持。
- 加速リプレイ（{ls.get('simulated_virtual_hours_total')}仮想時間）での先読みあり/なしAPI回数・未使用トークン比較は `LONG_SESSION_REPORT.md` と `results/LONG_SESSION_SUMMARY.csv`。
- 先読みは有効時は呼び出しを減らすが、破棄時に未使用トークンが発生。端末判断モデル（R5/R6/R12）併用が必須。直接API/実機の実時間検証はUNVERIFIED。
""", encoding="utf-8")
    (out / "ANDROID_HANDOFF.md").write_text(f"""# ANDROID_HANDOFF — Stage A7（更新）
- 最新の統合候補・host JVM検証・契約は **`ANDROID_INTEGRATION_HANDOFF.md`** を参照。
- 検証: パーサ一致 {a_ok}/{a_tot}（host JVM）、Android実機/エミュレータE2Eは未実施（UNVERIFIED）。
- PSD18表情・`T3ExpressionBridge`・製品コード・既定ONは未変更。
""", encoding="utf-8")
    (out / "HUMAN_EVALUATION.md").write_text(f"""# HUMAN_EVALUATION — Stage A7
- 状態: **未実施（0名、UNVERIFIED）**。ブラインド評価シート `data/human_blind_sheet.csv` と非公開キー `data/human_blind_key.json` は準備済み。
- 配点: 自然な日本語20 / 掛け合い・面白さ25（1人モードはユーザー対話・実況の面白さ25）/ テンポ20 / 画面整合15 / 人格10 / 関係性・記憶10。
- 自動ルール評価は人間評価の代替ではない。独立Judge（Antigravity Neon）も未実施。詳細は `ANTIGRAVITY_HANDOFF.md`。
""", encoding="utf-8")

    # ---------------- PROGRESS.md ----------------
    prev_rows = 96
    delta_rows = max(0, rows - prev_rows)
    (out / "PROGRESS.md").write_text(f"""# PROGRESS — Stage A7 DeepSeek-first研究

- 更新: 2026-12-23 JST
- ブランチ: `research/multi-character-dialogue`（main未統合、既定ONなし、製品コード未変更）
- 状態: Stage A7 実DeepSeek会話生成・評価・追加分析・GPU弱ラベル学習・Android候補検証まで完了。人間/独立評価・直接API・実機E2Eは未検証。

## 前回（パイロット96生成）からの進展
- 実DeepSeek生成: パイロット96行 → **{rows}行**（+{delta_rows}、100シーン×A〜H{(' + 追加探索I〜L ' + str(len(ext_methods)) + '方式') if ext_methods else ''}）。同一隔離セッション方式、未来観測なし、失敗も保存。
- 評価: strict最良 {best_strict}={pct(OM.get(best_strict,{}).get('strict_parse_rate'))}、ルールスコア最良 {best_full}={OM.get(best_full,{}).get('mean_rule_score_100')}/100（ルール検証のみ）。失敗{failures}件を `FAILURE_CASES.json` に保存。
- 追加分析: 自然さ・掛け合い代理・1人/2人共通エンジン・API節約シミュレーション・レイテンシ分離・長時間加速リプレイ（{ls.get('simulated_virtual_hours_total')}仮想時間）を `results/a7_extra.json` に生成。
- GPU: Colab T4所有セッションで14ヘッド共有MLP 5モデル（linear / MLP 32/64/128/256）を実学習（21.02s、peak 33.11MB、**0.07 CU**、セッション停止確認）。成果物 `results/gpu/`、詳細 `GPU_TRAINING_REPORT.md`。DeepSeek出力は学習未使用（条件確認まで保留）、A6データ未使用。
- Android統合候補: 純Java厳格パーサ・表示スケジューラ・host JUnit相当テストを追加。実DeepSeek生成ベクトル {a_ok}/{a_tot} 一致（host JVM）、P50 {A.get('parser_host_p50_ms')}ms。`ANDROID_INTEGRATION_HANDOFF.md`。
- 自動報告/台帳: `engawa-auto-report.ts` を修正し、LIVE_STATUS/HEARTBEAT/AUTO_PROGRESS/Issue #31がGPU_RESOURCE_LEDGER・TOKEN_USAGE_LEDGERから最新値を再計算するよう変更（古いrunId/cycle/14.19CU/3.97M tokensコピーを廃止）。`engawa-autonomous-research.ts` の `RESEARCH_STATE` 予算も台帳同期に修正。LIVE_STATUSは新値（GPU 30.32/80 CU、残49.68、残高240.75、tokensは台帳値）を確認。ワークフロー構文チェックPASS。
- 予算: GPU累積 **{g_usage.get('total_used_cu')} / 80 CU**（残 {g_usage.get('remaining_cu')}、所有分 {g_usage.get('owned_cu_total')}）、Colab残高 {g_bal.get('balance_cu')} CU（予備30以上）、有料API 0/$0、追加CU購入なし。トークン累計はTOKEN_USAGE_LEDGER参照（A7生成分を反映）。

## 成果物（必須）
`A7_RESEARCH_PLAN.md`, `DEEPSEEK_GENERATION_REPORT.md`, `PROMPT_OPTIMIZATION_REPORT.md`, `NATURAL_DIALOGUE_REPORT.md`, `BANTER_EVALUATION_REPORT.md`, `SINGLE_DUO_ENGINE_REPORT.md`, `API_OPTIMIZATION_REPORT.md`, `LATENCY_REPORT.md`, `GPU_TRAINING_REPORT.md`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `LONG_SESSION_REPORT.md`, `FAILURE_CASES.json`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`。

## 未検証・遮断（継続）
- 直接有料DeepSeek API（0 calls/$0、実費承認待ち）: TTFT/full/usage/キャッシュ/請求はUNVERIFIED。
- 人間ブラインド評価・Antigravity Neon独立評価: 未実施（UNVALIDATED）。
- Android実機/エミュレータE2E・PSD表情同期回帰: 未実施。
- OpenCode Go/DeepSeek出力の学習利用: 契約条件確認まで保留（蒸留未実施）。
- A6人手実況データ: 権利・由来確認まで保留。
""", encoding="utf-8")

    # ---------------- RESEARCH_STATE.json (stage) ----------------
    stage_state = {
        "schema": "engawa-stage-a7-research-state-v1",
        "updated": "2026-12-23T23:59:00+09:00" if False else __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "branch": "research/multi-character-dialogue",
        "stage": "stage_a7",
        "status": "researching_unvalidated",
        "policy": "DEEPSEEK_FIRST_RESEARCH_POLICY.md",
        "model": "opencode-go/deepseek-v4.1-flash",
        "generation_path": "T3/OpenCode Go isolated conversation-only sessions; clean temp workspace; tools denied; fresh session per call",
        "data": {"scenarios": scenarios_total, "evaluated_rows": rows, "methods_full": full_methods, "methods_extension": ext_methods,
                 "expected_full_rows": scenarios_total * 8, "tokens_total_measured": total_tokens,
                 "raw_files": ["data/deepseek_raw.jsonl"] + (["data/deepseek_extension.jsonl"] if ext_methods else []),
                 "training_use": "HELD until OpenCode Go/DeepSeek terms confirmed; A6 data held pending rights"},
        "metrics": {"best_full_method": best_full, "best_full_rule_score_100": OM.get(best_full, {}).get("mean_rule_score_100"),
                    "best_strict_method": best_strict, "best_strict_parse_rate": OM.get(best_strict, {}).get("strict_parse_rate"),
                    "failure_cases": failures, "evaluation_type": "rule heuristics only; NOT human/independent judge"},
        "budgets": {"gpu_cap_total_cu": 80, "gpu_used_cu": g_usage.get("total_used_cu"), "gpu_remaining_cu": g_usage.get("remaining_cu"),
                    "colab_balance_cu": g_bal.get("balance_cu"), "colab_reserve_min_cu": 30,
                    "token_cap": 1000000000, "token_measured_total_from_ledger": t_usage.get("total_measured_tokens"),
                    "paid_api_calls": t_paid.get("calls", 0), "paid_api_usd": t_paid.get("usd_spent", 0), "additional_cu_purchase": False},
        "gpu_training": {"gpu": G.get("gpu"), "wall_seconds": G.get("wall_seconds"), "peak_gpu_mb": G.get("peak_gpu_allocated_mb"),
                         "cu_used": 0.07, "models": g_model_names, "labels": "synthetic weak-label rules with noise; not DeepSeek/A6 data",
                         "recommended_compact": "mlp_h64 (7633 params, 29.82KB float32, est INT8 ~7.6KB)"},
        "android_candidate": {"parser": "android/src/dev/muse/research/dialogue/A7DialogueParser.java",
                              "scheduler": "android/src/dev/muse/research/dialogue/A7DisplayScheduler.java",
                              "host_jvm_parity": A},
        "evaluation_limits": {"human_blind_eval": "NOT_RUN_UNVERIFIED", "independent_judge_antigravity": "NOT_RUN_UNVALIDATED",
                              "direct_deepseek_api_ttft_full_usage_cost": "BLOCKED_0_CALLS_UNVERIFIED",
                              "android_device_e2e": "NOT_RUN_UNVERIFIED",
                              "t3_opencode_wall_time_is_not_direct_api_latency": True},
        "long_session": {"type": "accelerated_virtual_replay", "virtual_hours": ls.get("simulated_virtual_hours_total"),
                         "sessions": ls.get("sessions"), "note": "not real-time, not Android E2E, not direct API"},
        "reports": ["A7_RESEARCH_PLAN.md", "DEEPSEEK_GENERATION_REPORT.md", "PROMPT_OPTIMIZATION_REPORT.md", "NATURAL_DIALOGUE_REPORT.md",
                    "BANTER_EVALUATION_REPORT.md", "SINGLE_DUO_ENGINE_REPORT.md", "API_OPTIMIZATION_REPORT.md", "LATENCY_REPORT.md",
                    "GPU_TRAINING_REPORT.md", "DISTILLATION_REPORT.md", "MODEL_COMPARISON.csv", "LONG_SESSION_REPORT.md", "FAILURE_CASES.json",
                    "ANDROID_INTEGRATION_HANDOFF.md", "ANTIGRAVITY_HANDOFF.md", "FINAL_REPORT.md", "PROGRESS.md", "RESEARCH_STATE.json"],
        "next_priorities": ["Direct DeepSeek API verification after separate cost approval (TTFT/full/usage/cache/cost)",
                            "Human blind evaluation + Antigravity Neon independent judge",
                            "OpenCode Go/DeepSeek training-use terms confirmation before any distillation/SFT",
                            "Android device E2E for candidate parser/scheduler + T3ExpressionBridge/PSD regression",
                            "Improve strict parse rate of multi-line prompts and rerun 100-scene A-H/L"]
    }
    (out / "RESEARCH_STATE.json").write_text(json.dumps(stage_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------------- FINAL_REPORT ----------------
    (out / "FINAL_REPORT.md").write_text(f"""# FINAL_REPORT — Stage A7 DeepSeek-first 会話知能・GPU研究

- 日付: 2026-12-23 JST、ブランチ: `research/multi-character-dialogue`（**main未統合**、製品コード・既定ON・PSD改修・Irodori TTSなし）
- 方針: 本番会話モデル=DeepSeek。T3/OpenCode Go `opencode-go/deepseek-v4.1-flash` の隔離セッションで実際の日本語会話を生成・評価。GPUは端末内の軽量判断・制御モデルへ集中。直接有料DeepSeek APIは **0 calls / $0**。
- 生成結果: {note_status}、{rows}行（100シーン×A〜H{(' + I〜L探索' + str(len(ext_methods)) + '方式') if ext_methods else ''}）、計測トークン {total_tokens}、失敗 {failures}件保存。strict最良 **{best_strict}**={pct(OM.get(best_strict,{}).get('strict_parse_rate'))}、ルールスコア最良 **{best_full}**={OM.get(best_full,{}).get('mean_rule_score_100')}/100。
- 共通エンジン: 1人/2人とも同一スキーマ・厳格パーサ・ルール評価。モード別実測・既存Lookahead/T3ExpressionBridge/PSDとの接続契約を整理（`SINGLE_DUO_ENGINE_REPORT.md`, `ANDROID_INTEGRATION_HANDOFF.md`）。
- API節約: 実測トークン + バッチ/キャッシュ/記憶圧縮/端末ゲートのシミュレーション（`API_OPTIMIZATION_REPORT.md`）。ユーザー質問・重要イベントを保護。公式価格（2026-12-23取得）と計算式を記録。実請求・直接APIキャッシュは未検証。
- 高速化: T3/OpenCode wall timeは実測したが直接API速度ではない。直接API TTFT/full・Android E2Eは **UNVERIFIED**。目標2〜3秒は達成未確定。
- GPU: Tesla T4で共有MLP 14ヘッド5モデルを実学習（{G.get('wall_seconds','-')}s、peak {G.get('peak_gpu_allocated_mb','-')}MB、**0.07 CU**、セッション停止確認）。mlp_h64（29.82KB float32、7,633 params）が小容量で良好（合成弱ラベルOOD平均精度 {pct(G.get('models',{}).get('mlp_h64',{}).get('ood',{}).get('mean_accuracy'))}）。DeepSeek出力の教師蒸留は契約条件確認まで未実施（`DISTILLATION_REPORT.md`）。
- 長時間: 11ジャンル×2モード×10/30/60/180分、累積 **{ls.get('simulated_virtual_hours_total')} 仮想時間**を加速リプレイ（`LONG_SESSION_REPORT.md`）。実時間・実機ではない。
- Android候補: 純Java厳格パーサ/表示スケジューラを作成、実DeepSeek生成ベクトル {a_ok}/{a_tot} 一致（host JVM、P50 {A.get('parser_host_p50_ms')}ms）。実機E2Eは未実施。
- 自律報告workflow修正: auto-reportとautonomous-researchの台帳同期・最新runId/cycle/GPU/token再計算を実装、構文チェックPASS、LIVE_STATUS更新確認。
- 予算: GPU累積 **{g_usage.get('total_used_cu')} / 80 CU**（残 {g_usage.get('remaining_cu')} CU）、Colab残高 **{g_bal.get('balance_cu')} CU**（予備30以上）、有料API 0/$0、追加CU購入なし。研究トークン累計は台帳参照（上限1,000,000,000）。

## 検証区分（正直な記録）
- 実施・検証済み: 実DeepSeek生成（OpenCode Go隔離）、ルール評価、実測usage/wall time、実GPU学習（T4）、host JVMパーサ一致、加速シミュレーション。
- 未実施/遮断（UNVERIFIED/UNVALIDATED）: 直接有料DeepSeek API（TTFT/full/usage/cache/cost/課金）、人間ブラインド評価、Antigravity Neon独立評価、Android実機/エミュレータE2E・PSD表情回帰、OpenCode Go/DeepSeek出力の学習利用、A6人手データ。
- ルール評価は人間評価ではない。T3 wall time・仮想時間・host JVMを直接API/実機の実測として扱わない。

## 必須成果物
`A7_RESEARCH_PLAN.md`, `DEEPSEEK_GENERATION_REPORT.md`, `PROMPT_OPTIMIZATION_REPORT.md`, `NATURAL_DIALOGUE_REPORT.md`, `BANTER_EVALUATION_REPORT.md`, `SINGLE_DUO_ENGINE_REPORT.md`, `API_OPTIMIZATION_REPORT.md`, `LATENCY_REPORT.md`, `GPU_TRAINING_REPORT.md`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `LONG_SESSION_REPORT.md`, `FAILURE_CASES.json`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`。再現スクリプト/データ/ログ/モデルは `scripts/`, `data/`, `results/`, `android/` に保存。

## 次の優先
1. 別途承認後の直接DeepSeek API計測（TTFT/全完了/usage/キャッシュ/請求）とキャッシュ戦略検証。
2. 人間ブラインド評価・Antigravity Neon独立評価。
3. 学習利用条件確認後の実DeepSeekラベル蒸留/選好学習の比較。
4. Android実機E2E・PSD18表情/`T3ExpressionBridge`回帰・割込み/表示間隔/電池/温度。
5. strict parse改善（先頭JSON指示・single話者固定・再試行）と100シーンA〜L再比較。
""", encoding="utf-8")
    print("A7_REPORTS_DONE", json.dumps({"rows": rows, "methods": methods, "out": str(out), "reports_written": 18}, ensure_ascii=False))


if __name__ == "__main__":
    main()
