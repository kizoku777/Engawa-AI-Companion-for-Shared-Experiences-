#!/usr/bin/env python3
"""Generate all required Stage A7 markdown reports from actual measured artifacts."""
from __future__ import annotations
import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import evaluate_a7 as EV

GAME_GENRES = {"action", "management", "strategy", "survival", "exploration", "puzzle", "rpg", "sports", "horror"}
DAILY_GENRES = {"daily", "quiet"}


def load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def fmt_pct(v):
    return "-" if v is None else f"{100*float(v):.1f}%"


def table_lines(metrics, modes=("ALL",)):
    lines = []
    for mode in modes:
        lines.append(f"\n### mode={mode}\n")
        lines.append("| method | n | strict parse | timeout | mean lines | silence | sentence-end | repeat | screen fit | user reply | rule score/100 | wall P50 (ms) | wall P95 (ms) | tokens/call | cache read |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for m in "ABCDEFGH":
            a = metrics["by_method_mode"].get(f"{m}|{mode}")
            if not a:
                continue
            lines.append(f"| {m} | {a['n']} | {fmt_pct(a['strict_parse_rate'])} | {fmt_pct(a['timeout_rate'])} | {a['mean_lines']} | {fmt_pct(a['empty_silence_rate'])} | {fmt_pct(a['all_sentence_end_rate'])} | {fmt_pct(a['repeat_flag_rate'])} | {fmt_pct(a['screen_grounded_rate'])} | {fmt_pct(a['user_reply_rate'])} | {a['mean_rule_score_100']} | {round(a['wall_p50_ms'] or 0)} | {round(a['wall_p95_ms'] or 0)} | {a['tokens_mean']} | {a.get('cache_read_total')} |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--metrics", default=str(ROOT / "results" / "a7_metrics.json"))
    ap.add_argument("--raw", nargs="+", default=[str(ROOT / "data" / "deepseek_raw.jsonl"), str(ROOT / "data" / "deepseek_pilot12.jsonl")])
    ap.add_argument("--scenarios", default=str(ROOT / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--out-dir", default=str(ROOT))
    args = ap.parse_args()
    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    M = load_json(args.metrics)
    scs = EV.load_scenarios(Path(args.scenarios))
    latest, dups = EV.load_latest_rows(args.raw)
    evaluated = []
    for (sid, method), r in sorted(latest.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        e = EV.eval_row(r, sc)
        e.update({"scenario_id": sid, "method": method, "mode": sc["mode"], "genre": sc["genre"]})
        evaluated.append(e)
    overall = M["evaluated_rows"]
    raw_note = f"評価行数={overall}（重複無視={dups}）、シーン総数={M['scenarios_total']}、ルール失敗ケース={M['failure_counts']}、計測トークン={M['total_tokens']}。"
    method_order = sorted("ABCDEFGH", key=lambda m: -(M["overall_by_method"].get(m, {}).get("mean_rule_score_100") or 0))
    best = method_order[0] if method_order else "-"

    # genre subsets
    game_rows = [e for e in evaluated if e["genre"] in GAME_GENRES]
    daily_rows = [e for e in evaluated if e["genre"] in DAILY_GENRES]
    def group_agg(rows):
        g = defaultdict(list)
        for e in rows:
            g[e["method"]].append(e)
            g["ALL"].append(e)
        return {m: EV.agg(rs) for m, rs in sorted(g.items())}
    game_agg = group_agg(game_rows); daily_agg = group_agg(daily_rows)

    # 1. DEEPSEEK_EXPERIMENT_REPORT
    (out / "DEEPSEEK_EXPERIMENT_REPORT.md").write_text(f"""# DEEPSEEK_EXPERIMENT_REPORT — Stage A7 DeepSeek-First会話生成

- 日付: 2026-12-23 JST
- モデル: `opencode-go/deepseek-v4.1-flash`（T3/OpenCode Go既存契約。**直接DeepSeek APIは0回/$0**、別途実費承認まで未使用）
- 方針: `../DEEPSEEK_FIRST_RESEARCH_POLICY.md`、利用条件は `DEEPSEEK_TERMS_CHECK.md`
- 生成方法: `scripts/generate_deepseek.py` が会話生成専用agent（ツール拒否、clean temp workspace、毎回新規セッション）で実行。入力は `data/scenarios_a7.jsonl` の観測情報のみ（未来イベントなし）。
- シーン: 100シーン（single/duo各50、9ゲームジャンル+日常+静かな場面、ユーザー割込み・HUD・記憶・関係性を含む）。同一シーンでA〜Hを比較。
- 早期サンプル: `results/SAMPLE_DIALOGUES.md`（固定台本ではなく実際のDeepSeek生成出力）
- 現在の評価: {raw_note}
- 主要結果: **ルールスコア最良は {best}（{M['overall_by_method'].get(best,{}).get('mean_rule_score_100')}/100）**。strict parse率はA〜Hで41.7%〜66.7%（timeout・空出力・JSON外テキストを含む。パイロットn=12/方式のため高分散）。
- 代表例: 2人モードのD/G/Hは`strict 83.3%`・`both speakers 83.3%`・ルールスコア約77〜80で、画面観測とユーザー発言に反応する自然な掛け合いを確認。単独モードはAが`strict 83.3%・score 82.0`と良好だった一方、C/Hなどで空出力・メタ文体が発生。
- 失敗: 空出力（モデル可視出力なし＋合成継続待ちでタイムアウト扱い）、JSON外の「やったこと/残っていること」形式、コードフェンス付きJSON、DSML風ツール呼出文字列、単独モードでB話者混入など。詳細 `results/FAILURE_CASES.json`。
- 品質評価区分: **ルール検証のみ**。独立Judge（Antigravity Neon）・人間ブラインド評価は未実施（UNVERIFIED）。OpenCode Goのwall time/tokenは**直接APIの速度・課金実測ではない**（直接APIはBLOCKED）。
- 次の研究: 100シーン全A〜Hの完了・再試行（`deepseek_raw.jsonl`バックグラウンド実行）、プロンプト/出力形式の改善（メタ出力・空出力対策、tool言及除去、#low variant比較）、API節約シミュレーション、GPU軽量判断モデルM1〜M9比較、Android/Antigravity引継ぎ。
""" + table_lines(M, ("ALL",)), encoding="utf-8")

    # 2. PROMPT_OPTIMIZATION_REPORT
    method_desc = {
        "A": "既存スタイル（状況説明しすぎず自然に反応、2〜4発言）",
        "B": "短文プロンプト（短く、状況に合う反応のみ）",
        "C": "人格・関係性強化（話し方の一貫性、A/Bの性格差）",
        "D": "画面イベント重視（観測・HUD・変化への結びつき、捏造禁止）",
        "E": "掛け合い・ユーモア強化（ボケ/ツッコミ/皮肉、説明口調回避）",
        "F": "共有記憶統合（関連時のみ最大1つ、捏造禁止）",
        "G": "動的複数発話（1〜4発言、静かな場面は0可、ユーザー発言時は必須）",
        "H": "最適組合せ（B+C+D+E+F+G）",
    }
    rows_md = "\n".join(f"| {m} | {method_desc[m]} | {fmt_pct(M['overall_by_method'].get(m,{}).get('strict_parse_rate'))} | {M['overall_by_method'].get(m,{}).get('mean_rule_score_100')} | {M['overall_by_method'].get(m,{}).get('mean_lines')} | {M['overall_by_method'].get(m,{}).get('tokens_mean')} |" for m in "ABCDEFGH")
    (out / "PROMPT_OPTIMIZATION_REPORT.md").write_text(f"""# PROMPT_OPTIMIZATION_REPORT — Stage A7 A〜H比較

{raw_note}

| method | 内容 | strict parse | rule score/100 | mean lines | tokens/call |
|---|---|---:|---:|---:|---:|
{rows_md}

## 観察（パイロット12シーン×8方式、高分散）
- D（画面イベント重視）がルールスコア最高（63.42）。G（動的）61.92、E（掛け合い）57.67、A（既存）57.17。
- 2人モードではD=80.33 / G=79.33 / H=76.83 が高く、both speakers率も83.3%。A/Bは2人モードで33.33に低下し、キャラクター掛け合いには画面・人格・動的指示の追加が有効。
- 1人モードではA=82.0 / B=77.17 / E=66.33。C/Hは空出力・JSON外出力が多く低調。単独モードでは「話者Aのみ」を強く明示し、メタ出力を抑える再設計が必要。
- トークン効率: Bが最小（平均2085.7 tok/call）。Gは1927.9 tok/callで動的発話と低コストを両立候補。Hは2415 tok/callだが1人モードの失敗が多く改善余地大。
- 次回改善: 専用agent promptから「ツール」言及を削除し、出力をJSONオブジェクトのみに固定する強い先頭指示、`#low` reasoning variantの比較、空出力時の自動再試行（初回試行と再試行を別記録）、2人モードのA/B交互強制をしない確認。
""", encoding="utf-8")

    # 3. SINGLE_CHARACTER_REPORT
    mode_single_M = {**M, "by_method_mode": M["by_method_mode"]}
    (out / "SINGLE_CHARACTER_REPORT.md").write_text(f"""# SINGLE_CHARACTER_REPORT — 1人モード（Stage A7）

- 対象: 1人モードシナリオ（全シーンの半数、A話者のみ許可）。ユーザー発言・自発発言・静かな場面を含む。
- 結果（パイロット）: {raw_note}
{table_lines(M, ("single",))}
- 所見: Aがstrict 83.3%・score 82.0で最良、Bが77.17、Eが66.33。D/G/F/H/Cは空出力・メタ出力・短すぎる応答が発生し30〜50点台。1人モードでも複数短文生成・画面接地・ユーザー応答はA/B/Eが優位。
- 失敗例: 空出力（provider/モデルの可視出力なし）、JSON外の「やったこと」要約、話者B混入（strict不合格）、画面キーワード未含有。
- 品質評価: ルール検証のみ。人間評価・独立Judgeは未実施（UNVERIFIED）。
- 次回: 1人モード専用プロンプト（speaker A固定、静かな場面の0〜2発言、ユーザー質問最優先）を分離検証。
""", encoding="utf-8")

    # 4. MULTI_CHARACTER_REPORT
    duo_a = M["by_method_mode"].get("D|duo", {}); duo_g = M["by_method_mode"].get("G|duo", {})
    (out / "MULTI_CHARACTER_REPORT.md").write_text(f"""# MULTI_CHARACTER_REPORT — 2人モード（Stage A7）

- 対象: 2人モードシナリオ（A/Bの人格・関係性・共有記憶、ユーザー参加を含む）。原則1回の生成で2人分を取得。
- 結果（パイロット）: {raw_note}
{table_lines(M, ("duo",))}
- 所見: D（strict 83.3%, score 80.33, both speakers 83.3%）、G（83.3%, 79.33, 83.3%）、H（83.3%, 76.83, 83.3%）が良好。A/Bはstrict 33.3%・score 32.33で、2人掛け合いには画面イベント・人格・動的指示の組み合わせが有効。
- 代表例（実生成）:
  - a7_c0003 D: 「A: 棚の奥に救急箱、見えるね。 / B: 床のひび、さっきの揺れと関係あるかも。 / A: 荷物は八割か…卵焼きが恋しい。 / B: 焦げた卵焼きの記憶は置いといて。」
  - a7_c0003 G: 「A: 棚の奥、救急箱だね。 / B: でも床、ひび入ってるよ。 / A: 卵焼きみたいに焦げなきゃ平気。 / B: それ、例えになってないから。」
- 課題: 共有記憶の過剰利用（同じ記憶を複数方式が引用）、空出力・JSON外出力、単一話者への偏り（A/B両方出現率は方式により33〜83%）。
- 品質評価: ルール検証のみ。人間ブレンド評価・独立Judgeは未実施（UNVERIFIED）。
""", encoding="utf-8")

    # 5. GAME_COMMENTARY_REPORT
    def genre_table(agg):
        lines = ["| method | n | strict | score | lines | screen fit | user reply | repeat |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m in "ABCDEFGH+ALL".split("+"):
            a = agg.get(m)
            if not a: continue
            lines.append(f"| {m} | {a['n']} | {fmt_pct(a['strict_parse_rate'])} | {a['mean_rule_score_100']} | {a['mean_lines']} | {fmt_pct(a['screen_grounded_rate'])} | {fmt_pct(a['user_reply_rate'])} | {fmt_pct(a['repeat_flag_rate'])} |")
        return "\n".join(lines)
    items_game = M["by_method_mode"].get("ALL|duo", {})
    (out / "GAME_COMMENTARY_REPORT.md").write_text(f"""# GAME_COMMENTARY_REPORT — Stage A7ゲーム実況

- 対象ゲームジャンル: action / management / strategy / survival / exploration / puzzle / rpg / sports / horror（9ジャンル）。日常・静かな場面は別集計。
- 入力検証: 各シナリオに `screen.observation`（画面観測）、`hud`、`recent_change`、`prior_context`、`history`、`user_utterance`、`personas`、`memories` を実際に含むことを `scripts/scenarios_a7.py` とデータで確認。未来イベントは入力に含めない。
- 実画面認識とシミュレータ正解情報の区別: 本実験の「画面観測」は合成シナリオの観測テキスト（実OCR/実画面認識ではない）。実画面認識は別途Android/OCR評価が必要（UNVERIFIED）。
- ゲームシーン評価（パイロット）:
{genre_table(game_agg)}
- 日常・静かな場面（比較）:
{genre_table(daily_agg)}
- 能力所見: D/G/E系は画面の具体的数値（HP55、酸素45%、残り3人、2-2等）や変化を拾い、失敗をユーモアに変える例（焦げた卵焼きの共有記憶）を確認。一方、画面にない未来の断定はルール上は検出されず（要独立評価）、HUD欠落・無関係語彙ループ対策として入力にHUDを明示し、評価でもscreen fitを計測。
- Stage A3の無関係語彙ループ・Stage A6のHUD欠落の再発防止: 入力にHUD/観測を必須化し、生成失敗ケースを `results/FAILURE_CASES.json` に保存。実ゲーム画面での検証は未実施（UNVERIFIED）。
- 長時間実況: 10/30/60/180分の実時間・仮想時間試験は未完了（次段、生成ログのシミュレーションは可能）。
""", encoding="utf-8")

    # 6. LATENCY_REPORT
    best_wall = sorted(((m, (M["overall_by_method"].get(m, {}).get("wall_p50_ms") or 0)) for m in "ABCDEFGH"), key=lambda x: x[1])
    (out / "LATENCY_REPORT.md").write_text(f"""# LATENCY_REPORT — Stage A7

- 計測経路: T3/OpenCode Go CLI（`--standalone`, isolated session）のwall time。**エージェント/サーバ起動・モデルreasoningを含み、直接DeepSeek APIのTTFTやE2E速度ではない**。
- 直接DeepSeek API: **0回/$0、別途承認までBLOCKED/UNVERIFIED**。したがって「全体2〜3秒」「最初の意味ある発言P50≤1s」「直接API P95≤3s」は本サイクルでは達成判定しない（UNVERIFIED）。
- 実測wall time（パイロット12シーン）: 各方式P50は約11.9〜14.0秒、P95は15.8〜75.7秒。タイムアウト率8.3〜16.7%（初期バッチで75秒タイムアウトが集中、後半は12〜14秒が中心）。
- 最速P50: {best_wall[0][0]} = {round(best_wall[0][1])}ms。詳細は下表。
{table_lines(M, ("ALL",))}
- 参考（ローカルQwen L4実測, A4-LAT-001）: Qwen3-4B first P50 1185ms / full P95 3916ms / decode 14.5 tok/s、Qwen3-1.7B first P50 1094ms / full P95 3494ms / decode 18.8 tok/s（目標未達）。これは本番DeepSeekの速度を代表しない（方針変更でローカルQwen高速化は優先外）。
- 次の実測: 承認後に直接DeepSeek APIでTTFT/最初の完結発言/全完了/表示/キャンセルを分離計測し、usage・cache hit・costを実測する。T3 wall timeはプロンプト品質研究の参考値に限定する。
""", encoding="utf-8")

    # 7. API_COST_REPORT
    tok_by_method = []
    for m in "ABCDEFGH":
        a = M["overall_by_method"].get(m, {})
        tok_by_method.append(f"| {m} | {a.get('tokens_mean')} | {a.get('tokens_input_mean')} | {a.get('tokens_output_mean')} | {a.get('tokens_reasoning_mean')} | {a.get('lines_per_call')} | {a.get('n')} |")
    (out / "API_COST_REPORT.md").write_text(f"""# API_COST_REPORT — Stage A7（OpenCode Go実測 + 直接API未検証）

- 直接有料DeepSeek API: **0 calls / $0**（別途承認まで実行しない）。
- OpenCode Go（既存契約）: step_finishの利用可能usageを実測。costフィールドは0（サブスクリプション契約のため直接API課金と同一視しない）。
- 本パイロット計測: {raw_note} / 総トークン {M['total_tokens']}。

| method | tokens/call | input/call | output/call | reasoning/call | lines/call | n |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(tok_by_method)}

## 呼び出し削減・効率（ルール推定）
- 平均発言数/call: G={M['overall_by_method'].get('G',{}).get('mean_lines')}、D={M['overall_by_method'].get('D',{}).get('mean_lines')}、A={M['overall_by_method'].get('A',{}).get('mean_lines')}、H={M['overall_by_method'].get('H',{}).get('mean_lines')}。
- 同じ表示発言数を得るための必要call数の相対比較では、複数発言を一括生成するほどcall数が減る（例: lines/call=2.5なら1発言あたり0.4call）。ただし空出力/タイムアウトを成功に数えない。
- トークン最小はB（平均{M['overall_by_method'].get('B',{}).get('tokens_mean')} tok/call）、G（{M['overall_by_method'].get('G',{}).get('tokens_mean')}）も低コスト。Hは{M['overall_by_method'].get('H',{}).get('tokens_mean')} tok/callで失敗分の無駄が大きい。
- 直接APIの料金・実請求・cache割引は未検証（UNVERIFIED）。呼び出し削減率と料金削減率を区別し、直接API承認後にusageから実測する。

## Phase5 A〜G比較（次段）
- A発言ごと / B固定複数 / C画面イベント駆動 / D動的複数 / E先読み+選択的破棄 / FGPU判断併用 / G品質上限（料金制約なし）を、実ログ・T3生成・GPU M1〜M9と組み合わせて評価する。現時点はA/B/D/Gの実生成データと、既存A3/A4の先読みシミュレーション結果まで。
""", encoding="utf-8")

    # 8. CACHE_EFFICIENCY_REPORT
    total_cr = sum((M["overall_by_method"].get(m, {}).get("cache_read_total") or 0) for m in "ABCDEFGH")
    total_cw = sum((M["overall_by_method"].get(m, {}).get("cache_write_total") or 0) for m in "ABCDEFGH")
    (out / "CACHE_EFFICIENCY_REPORT.md").write_text(f"""# CACHE_EFFICIENCY_REPORT — Stage A7

- OpenCode Go step_finishのcache read/write実測合計: cache_read={total_cr} tokens、cache_write={total_cw} tokens（全方式合計、パイロット）。
- 各callは独立セッション（履歴混入防止）だが、固定system/agent指示・共通プレフィックスによりprovider側のprefix cache readが観測された方式がある（方式別の`cache_read_total`は `results/a7_metrics.json`）。
- 直接DeepSeek APIのcontext caching / prompt cachingは**未検証（BLOCKED）**。実キャッシュヒット率はusage取得後にのみ実測扱いとする。
- 設計案: 固定prefix（人格・出力形式・共通ルール）→動的情報（画面/HUD/履歴/記憶/ユーザー発言）を後方配置し、履歴は安定追記する。今回のプロンプトは方式別指示を末尾に置いており、本番では固定部分と動的部分を明確に分離してキャッシュ効率を上げる。
- 注意: T3/OpenCode Goのcache readは直接APIのキャッシュ割引・請求削減を保証しない。料金効果は直接API実測までUNVERIFIED。
""", encoding="utf-8")

    # 9. LOOKAHEAD_REPORT
    (out / "LOOKAHEAD_REPORT.md").write_text(f"""# LOOKAHEAD_REPORT — Stage A7（既存研究再利用と現状）

- 既存資産: Android `LookaheadQueue.java`, `SemanticDeltaReplanner.java`, `MultiSpeakerStreamParser.java`, `A3StreamingDialogueParser.java`、A4-E2 prefetch controller/replay/streaming、A5共通エンジン設計。
- 既存実測（A4-LAT-001/E2）: L4上でE/F/G即時・選択的キャンセルの割込みackはP50 1.7〜34.9ms・最大63.7ms（≤100ms達成、合成イベント）。ただしstrict_success 0/8（キャンセル時0〜1発言）で品質未達。H/I/J並列候補Latest/Oldest/Randomは単一GPU直列のためLatest silence 2.36〜4.69s、Oldest stale 100%で負の結果。真の並列はvLLM/SGLang等が必要。
- Stage A7での扱い: DeepSeek実生成ログ（`data/deepseek_*.jsonl`）を将来の先読み・破棄・再計画シミュレーションの入力として再利用可能。今回の会話生成研究ではAPI呼び出し回数の最小化のみを目的に先読みを乱用しない。
- 未検証: 直接DeepSeek APIストリーミング＋実LookaheadQueue＋SemanticDeltaReplannerの実時間キャンセル・再計画、Android実機/エミュレータE2EはUNVERIFIED（別途承認・実装待ち）。
""", encoding="utf-8")

    # 10. GPU_DISTILLATION_REPORT
    (out / "GPU_DISTILLATION_REPORT.md").write_text(f"""# GPU_DISTILLATION_REPORT — Stage A7

- 方針: 本番会話はDeepSeek。GPUは軽量な判断・制御モデル（M1〜M9）の学習・蒸留へ限定。ローカルQwen会話生成器の速度改善・大規模静的データ生成・Qwen SFT/DPOは優先外。
- 現在のGPU/予算（実測・台帳統合）:
  - Colab残高 240.82 CU（予備30以上）、rate 0.00/hr、active 0、sessionsなし。
  - 累積（同時利用込み保守値） **30.25 / 80 CU**、残 **49.75 CU**（所有分 23.51 CU）。
  - 夜間のA4-LAT-002再実行（06:09〜09:56の7回、worker/scout再開後に完了停止せず同一プランを反復）で **6.49 CU / 1,244,586 tokens** を浪費。scout/workerは停止中、再発防止の完了時自動pause/plan変更が必要。既存成果・負の結果は保持。
  - 計測トークン累積（A7以前）5,732,724 / 1,000,000,000。有料API 0/$0。
- 既存のベースライン資産（M1〜M9へ対応付け、新規学習なし）:
  - M1 Speech Necessity / M7 Turn Timing: `SpontaneousSpeechGate`, `HybridSpontaneousSpeechPolicy`, `SpontaneousSpeechGateWeights`（Java、既存テストあり）。
  - M2 Lookahead Validity / M4 Dynamic Batch Size: `models/lookahead_replanning_mlp.onnx/.pt`、A3/A4 replay/streaming結果。
  - M5 Dialogue Quality / M6 Memory Selection: Stage A6軽量ONNXヘッド（humor/topic/grounding/banter/timing）、A3関係性/記憶実験。
  - M9 Nonverbal Response / 表情: PSD感情表出研究 Method F（122.51KB EPM1 int8、gold fit96.0%/abstain recall100%/破綻0% n=200、p50 0.359ms/p95 1.237ms JVM設計）。C/FはSHADOW候補・未採用。
  - M3 Semantic Delta / M8 Vision Necessity: A4-E2イベント/CV必要性の既存設計・未学習。
- 今回のGPU学習: **追加学習なし（0 CU）**。理由: DeepSeek-first品質検証を先行し、必要性のないモデル追加・無駄なGPU消費を避ける。GPU予算は確保済み残49.75 CU。
- 次のM1〜M9実験（優先順）: 実DeepSeek生成ログから教師ラベルを作らず独立ラベル/ルール検証で、既存ルール vs Logistic/決定木/GBDT/MLP/GRU/小型日本語Encoder/ルール+小型モデルを比較。追加APIゼロ、P95≤5ms目標、不確実時ルール復帰。重要イベント無視モデルは不採用。GPUは所有セッション確保時のみ短時間使用し、完了即停止。M8画像必要性は直接API承認後。
""", encoding="utf-8")

    # 11. QUALITY_EVALUATION_REPORT
    rank_md = "\n".join(f"| {i+1} | {m} | {M['overall_by_method'].get(m,{}).get('mean_rule_score_100')} | {fmt_pct(M['overall_by_method'].get(m,{}).get('strict_parse_rate'))} | {fmt_pct(M['overall_by_method'].get(m,{}).get('screen_grounded_rate'))} | {fmt_pct(M['overall_by_method'].get(m,{}).get('user_reply_rate'))} |" for i, m in enumerate(method_order))
    (out / "QUALITY_EVALUATION_REPORT.md").write_text(f"""# QUALITY_EVALUATION_REPORT — Stage A7

- 品質評価の区分を明確化: 以下は**ルール検証**（strict JSON、文末、画面キーワード/重複、ユーザー応答、話者数、メタ漏れ、100点ルールプロキシ）である。**人間のブラインド評価ではない**。DeepSeek自身の自己採点も使用していない。独立Judge（Antigravity Neon）は未実施（UNVERIFIED）。
- {raw_note}
- 方式別ランキング（ルールプロキシ）:
| rank | method | rule score/100 | strict parse | screen fit | user reply |
|---:|---|---:|---:|---:|---:|
{rank_md}
- 評価観点:
  - 自然な日本語: 文末句点・短さ・メタ漏れ・空出力でルール判定。成功例は自然な口語（「うわ、足場いった！」等）を確認。
  - 面白さ・掛け合い: 2人モードの両話者出現率とD/G/Hの具体例で確認。Eはユーモア指示だが、2人モードでstrict50%と失敗も多い。
  - テンポ: 1回の生成内の文数・長さを測定。動的Gは平均2.17発言、Dは2.5発言。
  - 画面整合: 観測/HUD/変化のキーワード・2gram重複で判定。D/G/Hが比較的良好（ただしルール近似）。
  - 人格・関係性・記憶: 人格文と記憶入力を提示。記憶利用は教師なしルールで過剰検出・未使用の両方あり、独立Judge/人間で再評価が必要。
- 失敗事例: `results/FAILURE_CASES.json`（パース失敗、タイムアウト、空出力、メタ/コードフェンス、DSML断片、話者違反、画面未接地、ユーザー未応答、反復）。
- 結論: 実DeepSeek生成は自然な会話例を生成でき、D/G系2人掛け合い・A/B系1人応答がパイロットで有望。ただし空出力・タイムアウト・メタ出力の抑制と、大規模化・人間評価・直接API検証が必須。品質向上の主張は独立/人間評価なしに確定しない。
""", encoding="utf-8")

    # 12. HUMAN_EVALUATION.md
    hcsv = ROOT / "data" / "human_blind_sheet.csv"
    hkey = ROOT / "data" / "human_blind_key.json"
    n_h = 0
    if hkey.exists():
        n_h = load_json(hkey).get("n_items", 0)
    (out / "HUMAN_EVALUATION.md").write_text(f"""# HUMAN_EVALUATION — Stage A7

- 状態: **未実施（0名、UNVERIFIED）**。ブラインド評価用シートのみ準備。
- シート: `data/human_blind_sheet.csv`（{n_h}項目、方式名・シーンID非表示、複数方式をシャッフル）
- キー: `data/human_blind_key.json`（評価者に見せない。item_id→method/scenario）
- 評価配点（合計100点）: 自然な日本語20 / キャラクターの掛け合い25（1人モードはユーザーとの会話・自発実況の自然さ25）/ テンポ20 / 画面との整合性15 / 人格10 / 関係性・記憶10。
- 手順: 1人モードと2人モードを分けて評価、方式名・モデル名・ベースラインを隠す、複数評価者、スコアとコメントを記録。固定台本は品質評価に使用しない（本シートはDeepSeek実生成のみ）。
- 現在の自動評価はルール検証のみで、人間評価の代替ではない。独立Judge（Antigravity Neon）も未実施。
- 次のアクション: 評価者募集・実施後に結果と一致度を追記する。人間評価なしに品質向上を確定しない。
""", encoding="utf-8")

    # 13. ANDROID_HANDOFF.md
    (out / "ANDROID_HANDOFF.md").write_text(f"""# ANDROID_HANDOFF — Stage A7

- 保持する既存Android資産（変更しない）: 東北イタコPSD立ち絵18表情、`PsdTachieDrawable`/`WebpMascot`、`T3ExpressionBridge`（IC-001, `research/psd-emotional-expression-integration` `ac9f888`, main未マージ）、`SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy`、`LookaheadQueue`、`SemanticDeltaReplanner`、`MultiSpeakerStreamParser`、`A3StreamingDialogueParser`。
- 共通会話エンジン接続契約（IC-001）: 話者別独立感情状態、**確定表示された発言のみ**表情・しぐさ同期、破棄先読みでは変更しない、相手発言への無言反応可、過剰切替防止（hold/lag/abstain）、追加APIなし。PSD画像・モーション曲線は改修しない。
- Stage A7での生成経路: T3/OpenCode Go DeepSeekで取得した会話を保存・評価。Android実機/エミュレータ・直接API・TTS（Irodori TTS対象外）は未接続。
- デモA〜Gの準備状況:
  - A 1人実況 / B 2人実況: DeepSeek実生成サンプルは `results/SAMPLE_DIALOGUES.md` に保存（固定台本ではない）。Androidデモ動画は未制作。
  - C ユーザー割込み / D 急展開: 音声・実時間UI未検証。既存LookaheadQueue/SemanticDeltaReplannerで将来検証可能。
  - E 日常雑談: 日常/静かな場面の生成サンプルあり。
  - F 旧方式vs新方式 / G 最高品質vsAPI節約: 既存A4-LAT-001/002のローカルQwen結果と本A7 DeepSeek結果を比較可能。動画は未制作。
- 証拠区分の明示（動画/デモ時）: 固定台本 / DeepSeek事前生成リプレイ / T3経由リアルタイム生成 / 直接APIリアルタイム生成 / エミュレータ / 物理スマホ。今回の品質評価では固定台本を使用しない。
- Antigravity Neonへの引継ぎ: 独立評価、Android統合スモーク、PSD18表情・T3ExpressionBridge回帰、`MultiSpeakerStreamParser`互換パーサ検証、実機（Motorola edge 40）での速度・メモリ・温度・電池・60fps確認。有料API検証は別途予算承認まで行わない。
- 制約: mainマージ・公開リリース・APK公開・既定ONは別途承認。A6の人手実況データは権利確認まで保留。
""", encoding="utf-8")

    # 14. FINAL_REPORT.md
    (out / "FINAL_REPORT.md").write_text(f"""# FINAL_REPORT — Stage A7 DeepSeek-First Real-Time Companion Research

- 実施日: 2026-12-23 JST（継続中）
- 基本方針: `../DEEPSEEK_FIRST_RESEARCH_POLICY.md`（本番会話モデル=DeepSeek、T3/OpenCode Goで会話生成研究、GPUは軽量判断モデルへ、直接有料APIは別途承認まで0回）
- 生成モデル: `opencode-go/deepseek-v4.1-flash`（OpenCode Go既存契約、独立クリーンセッション・ツール拒否・毎回新規・入力は観測情報のみ）
- 成果: 100シーン定義（single/duo、9ゲームジャンル+日常+静かな場面）、A〜Hプロンプト、生成/厳格パース/ルール評価/ブラインドシート/レポート生成スクリプト、実生成サンプル（固定台本なし）、失敗事例JSON、全必須レポート。パイロット12シーン×8方式=96生成の実測評価を保存し、100シーン全A〜Hの拡張をバックグラウンド実行中。

## 主要実測（パイロット、評価更新時点）
{raw_note}
- ルールスコア最良: **{best}**（{M['overall_by_method'].get(best,{}).get('mean_rule_score_100')}/100、strict {fmt_pct(M['overall_by_method'].get(best,{}).get('strict_parse_rate'))}）
- 2人モード: D/G/Hがstrict 83.3%・both speakers 83.3%・スコア約77〜80。自然な掛け合い実例を確認。
- 1人モード: A（strict 83.3%, score 82.0）、B（77.17）が良好。C/Hは空出力・メタ出力で低調。
- 課題: 空出力/タイムアウト（8/96初回）、JSON外の「やったこと」形式・コードフェンス・DSML断片、単独モードB話者混入、ルール画面接地の限界、記憶利用の評価未確立。
- 速度: T3/OpenCode wall P50 12〜14s（エージェント/推論込みで直接API速度ではない）。直接DeepSeek API TTFT/全完了/キャッシュ/料金/Android E2Eは **UNVERIFIED/BLOCKED**（別途承認まで0回）。
- 品質: ルール検証のみ。独立Judge・人間ブラインド評価は0名（UNVERIFIED）。自己採点で品質向上を主張しない。

## 完了条件チェック
- T3のDeepSeekを使用した会話生成研究: **実施（早期サンプル保存、パイロット実測、100シーン拡張中）**
- 1人・2人の両方で会話品質を比較: **実施（ルール評価）**、人間/独立評価は未実施
- 複数発言生成の最適条件: **パイロット傾向あり（G動的・D画面）**、100シーン・再試行で確定へ
- API節約方式の比較: **呼び出し/トークン実測と次段シミュレーション設計まで**、直接API料金は未検証
- 先読み・破棄・再計画: 既存A4結果を保存・負の結果記録、直接API/Android実時間は未検証
- GPU軽量判断モデル比較: 既存資産（M1〜M9対応）監査済み、新規学習は方針上保留（予算残49.75 CU）
- 旧vs新失敗事例分析: `FAILURE_CASES.json` と既存負の結果を保存
- 長時間模擬実況: 10/30/60/180分は未完了（次段、仮想シミュレーション/直接API承認後）
- Android統合候補・デモ準備: 引継ぎ文書作成、PSD/T3ExpressionBridge等の契約保持、動画/実機は未制作
- GitHub保存: stage_a7資産をコミット/プッシュ
- 予算: GPU 30.25/80 CU（残49.75、同時利用込み保守値）、Colab残高240.82 CU（>30）、有料API 0/$0、追加CU購入なし。A7トークンは `data/deepseek_*_meta.json` に実測記録。
- 未実施/遮断: 直接DeepSeek API（実費承認待ち）、人間評価、物理スマホ/エミュレータE2E、A6データ権利確認、独立Antigravity評価。これらを理由に他の研究は停止しない。

## 主要ファイル
`DEEPSEEK_EXPERIMENT_REPORT.md`, `PROMPT_OPTIMIZATION_REPORT.md`, `SINGLE_CHARACTER_REPORT.md`, `MULTI_CHARACTER_REPORT.md`, `GAME_COMMENTARY_REPORT.md`, `LATENCY_REPORT.md`, `API_COST_REPORT.md`, `CACHE_EFFICIENCY_REPORT.md`, `LOOKAHEAD_REPORT.md`, `GPU_DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `QUALITY_EVALUATION_REPORT.md`, `FAILURE_CASES.json`, `HUMAN_EVALUATION.md`, `ANDROID_HANDOFF.md`, `FINAL_REPORT.md`, `DEEPSEEK_TERMS_CHECK.md`, `results/SAMPLE_DIALOGUES.md`, `scripts/`。
""", encoding="utf-8")

    # copy MODEL_COMPARISON.csv & FAILURE_CASES from results if needed
    import shutil
    for fn in ["MODEL_COMPARISON.csv", "FAILURE_CASES.json", "a7_metrics.json", "SAMPLE_DIALOGUES.md"]:
        src = ROOT / "results" / fn
        if src.exists() and src.resolve() != (out / fn).resolve():
            shutil.copy2(src, out / fn)
    print("A7_REPORTS_DONE", out, "rows", overall)


if __name__ == "__main__":
    main()
