#!/usr/bin/env python3
"""Build Stage A7.1 README / FINAL_REPORT / PROGRESS / RESEARCH_STATE from results + ledgers."""
from __future__ import annotations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
RES = STAGE / "results"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def pct(v):
    return "—" if v is None else f"{100*float(v):.1f}%"


def main():
    pm = load(RES / "prompt_metrics.json")
    sg = load(RES / "screen_grounding.json")
    cr = load(RES / "conversation_recovery.json")
    jm = load(RES / "judge_meta_eval.json")
    db = load(RES / "dynamic_batch_policy.json")
    om = load(RES / "on_device_micro.json")
    tl = load(ROOT / "TOKEN_USAGE_LEDGER.json")
    gl = load(ROOT / "GPU_RESOURCE_LEDGER.json")
    rs_root = load(ROOT / "RESEARCH_STATE.json")
    reg = load(STAGE / "EXPERIMENT_REGISTRY.json")
    by = pm["by_method"]
    methods = pm["methods"]
    newm = [m for m in ("M", "N", "O", "P", "Q", "R") if m in by]
    full_methods = [m for m in methods if by[m]["n"] >= 100]
    best_score = max(full_methods, key=lambda m: by[m]["mean_rule_score_100"])
    best_strict = max(full_methods, key=lambda m: by[m]["strict_parse_rate"])
    best_strict_ne = max(full_methods, key=lambda m: by[m].get("strict_parse_rate_excluding_empty_output") or 0)
    best_new_score = max(newm, key=lambda m: by[m]["mean_rule_score_100"]) if newm else None
    best_new_strict = max(newm, key=lambda m: by[m]["strict_parse_rate"]) if newm else None
    best_new_ne = max(newm, key=lambda m: by[m].get("strict_parse_rate_excluding_empty_output") or 0) if newm else None
    q = by.get("Q", {}); r = by.get("R", {}); h = by.get("H", {}); d = by.get("D", {})
    tokens_total = tl["usage"]["total_measured_tokens"]
    tokens_remaining = tl["usage"]["remaining_measured_tokens"]
    g = gl["usage"]; bal = gl["current_balance"]
    a71 = tl.get("stage_a7_1_deepseek", {})
    a7 = tl.get("stage_a7_deepseek", {})
    drift = round(max(0.0, float(g["total_used_cu"]) - 30.32), 2)
    other_stage_tokens = tokens_total - (
        int(a7.get("base_pre_a7_tokens") or 0) + int(a7.get("tokens_total") or 0)
        + int(a7.get("retry_waste_tokens") or 0) + int(a71.get("tokens_total") or 0)
    )
    concurrent_note = (f"並行Stage A7.2等として台帳に既に計上された分 {other_stage_tokens:,} tokens を含む" if other_stage_tokens else "他stage分なし")
    runnable = sum(1 for e in reg["experiments"].values() if e.get("state") == "PENDING")
    statuses = {
        "実DeepSeek生成(OpenCode Go隔離; 直接有料APIは0/$0)": "performed",
        "ルール評価(A–R)": "performed (heuristic proxy only)",
        "GPU重複防止registry/guard/障害注入テスト": "performed (18 tests PASS)",
        "会話復帰状態機械+実DeepSeek行リプレイ": f"performed (host CPU; {cr['recovery_totals']['passed']}/{cr['recovery_totals']['tested']} pass)",
        "画面接地デコイ差分監査": "performed (heuristic only)",
        "Judgeメタ評価": "performed (self-consistency/perturbation only)",
        "動的バッチ・APIコスト削減": "simulated (not actual billing)",
        "T4 weak-label MLP学習": "inherited from A7 (0.07 CU; synthetic weak labels)",
        "ホストCPU軽量モデル再現": "performed (Windows host CPU, NOT phone)",
        "OSSライセンス監査": "performed (primary sources; some checkpoint/data terms unverified)",
        "人間ブラインド評価": "UNVALIDATED (0 raters/0 scores)",
        "Antigravity独立評価/Judge": "UNVALIDATED (not performed)",
        "直接DeepSeek API TTFT/full/usage/cache/請求": "UNVERIFIED / BLOCKED (0 calls/$0; separate approval required)",
        "Android実機/エミュレータE2E・PSD回帰": "UNVERIFIED (not run)",
        "端末内latency/RAM/発熱/電池": "UNVERIFIED (not measured)",
        "OpenCode Go/DeepSeek学習利用条件": "UNRESOLVED (outputs research-only)",
        "A6人手コメントデータ権利": "UNRESOLVED (held)",
    }
    st_rows = "\n".join(f"| {k} | {v} |" for k, v in statuses.items())

    readme = f"""# Stage A7.1 — DeepSeek-first会話研究の改善・GPU重複防止・復帰/評価/軽量モデル

- 日付: 2026-12-23 JST、ブランチ: `research/multi-character-dialogue`（**main未統合**、製品コード・既定ON・PSD改修・Irodori TTS・公開リリースなし）。
- モデル: 本番会話モデルはDeepSeek。研究生成はT3/OpenCode Go `opencode-go/deepseek-v4.1-flash` を隔離会話専用セッション（clean temp workspace、ツール拒否、fresh session、観測入力のみ）で使用。**直接有料DeepSeek APIは0 calls / $0**（別途承認まで）。OpenCode Go出力は契約上の学習利用条件確認まで研究評価用のみ。
- 目的: Stage A7を継承し、(1) GPU重複実行の恒久防止、(2) 既存研究の重複排除、(3) DeepSeekプロンプトM–R追加と入力/出力/API費用最適化、(4) 動的発言数・GPUポリシー、(5) 中断復帰・状態機械、(6) 評価/Judge監査、(7) オンデバイス軽量モデル比較、(8) 画面接地、(9) GPU推論最適化の非重複検証、(10) Android/Antigravityハンドオフを実施。

## 主要結果（詳細は各レポート）
- **GPU重複防止（Priority 0）**: A4-LAT-002の7回反復（6.49 CU / 1,244,586 tokens浪費）の原因を特定し、`EXPERIMENT_REGISTRY.json` の決定的experiment ID・状態機械・排他ロック・lease/TTL・SHA256検証と、`gpu_execution_guard.py` によるscout/worker事前guardを実装。障害注入 **18 tests PASS**（registry/guard 10 + 状態機械8）。現在runnable experiment **{runnable}**、GPU active 0、Stage A7.1追加GPU消費 **0 CU**。
- **DeepSeekプロンプトM–R（100シーン×6=600行新規実生成）**: 全A–Rで **{pm['evaluated_rows']} ユニーク行 / {pm['total_tokens_evaluated']:,} ユニークtokens**をルール評価。100シーン方式（A–H, M–R）ではルールスコア最良 **{best_score}**（{by[best_score]['mean_rule_score_100']}）、strict最良 **{best_strict}**（{pct(by[best_strict]['strict_parse_rate'])}）、empty_output除外strict最良 **{best_strict_ne}**（{pct(by[best_strict_ne].get('strict_parse_rate_excluding_empty_output'))}）。M–R中はスコア最良 **{best_new_score}**（{by[best_new_score]['mean_rule_score_100'] if best_new_score else '—'}）、strict最良 **{best_new_strict}**（{pct(by[best_new_strict]['strict_parse_rate']) if best_new_strict else '—'}）、empty_output除外strict最良 **{best_new_ne}**（{pct(by[best_new_ne].get('strict_parse_rate_excluding_empty_output')) if best_new_ne else '—'}）。**人間/Antigravity独立評価は未実施**。Q/R/Pはプロンプト文字数・入力トークン・推定費用を抑えるが、D/Gのルールスコアを上回らず、strict率もトレードオフ。OpenCode Goのinputトークンは固定プロンプト・複数ステップ・キャッシュで分散が大きく、平均削減率を過大に主張しない。
- **入力/出力/API費用**: Qはprompt chars平均 {pm['prompt_stats'].get('Q',{}).get('prompt_chars_mean')}（A比 約{100*(1-pm['prompt_stats']['Q']['prompt_chars_mean']/pm['prompt_stats']['A']['prompt_chars_mean']):.0f}%減）、Rは {pm['prompt_stats'].get('R',{}).get('prompt_chars_mean')}。empty_outputは全方式で13–30%程度発生するprovider/ハーネス側空応答で、プロンプトだけでは解消しない。公式価格スナップショットによる推定コストは**参考試算**で実請求$0。動的バッチ/ゲートのシミュレーションはH/Q/Rで呼び出し・トークン・推定費用を約15–35%削減（保守版/積極版）。
- **会話復帰**: 10状態の状態機械を実装し単体テスト **8/8 PASS**、実DeepSeek A–R全行のイベントリプレイ **{cr['recovery_totals']['passed']}/{cr['recovery_totals']['tested']} PASS（{pct(cr['recovery_totals']['pass_rate'])}）**。未表示非記憶・表示済み保持・部分表示接頭辞のみ確定・遅延結果無視・2人片方キャンセル・WAITING_USER優先・TTL・話題復帰を確認（ホストCPU）。
- **画面接地監査**: 元画面grounded {pct(sg['overall']['orig_grounded_rate'])}、差替えデコイ画面でも **{pct(sg['overall']['swap_false_positive_rate_among_orig_grounded'])}** のgrounded行が誤ヒット（特異性 {pct(sg['overall']['specificity_1_minus_swap_fp'])}）。ルール代理指標の限界を明記。実画像/OCRは未検証。
- **Judgeメタ評価**: ルール評価器は決定論性1.0・順序不変性1.0、摂動検出・重み感度・parse支配を監査。**人間ラベルとの相関は未検証**、有効な独立LLM Judgeなし。
- **軽量モデル**: A7 T4 weak-label 5モデルをホストCPUで精度再現（mlp_h64 29.82KB、IID 86.9%/OOD 88.3%、ホストCPU NumPy P50 {om['models']['mlp_h64']['numpy_cpu_b1_p50_ms']}ms）。Gemma-3-270M / Qwen3.5-0.8BはHF APIでパラメータ・ライセンス確認のみ（**未ダウンロード・未実行**）。端末内速度/RAM/発熱/電池はUNVERIFIED。
- **OSS監査**: MaAI, DuplexCascade, LoopSpeech, VAP, Full-Duplex-Bench, RULERS, PoLL, G-Eval, VideoLLM-online, MMDuet, MMDuet2, Proact-VL, LiveCC, Gemma-3-270M, Qwen3.5-0.8Bのコード/重み/データ条件を一次情報で確認し、未確認事項を列挙（`OSS_TECHNOLOGY_AUDIT.md`）。
- **GPU推論最適化**: vLLM/SGLang等のGPU推論高速化は直接DeepSeek API本番の速度と別物で、既存A4調査と重複するためA7.1では新規GPU実行を行っていない（`PRIOR_RESEARCH_CROSSWALK_A7_1.md`）。GPUは軽量判断モデルのみに限定し、A7.1追加GPU消費は0 CU。
- **予算**: 研究トークン **{tokens_total:,} / 1,000,000,000**（残 {tokens_remaining:,}。うちA7.1計上分 {a71.get('tokens_total', 0):,}、{concurrent_note}）。GPU累積 **{g['total_used_cu']} / 80 CU**（残 {g['remaining_cu']}、Colab balance **{bal['balance_cu']} CU**、予備30以上、active 0、sessionsなし、残高変動{drift} CUを保守加算・A7.1所有GPU消費0.00）。有料API **0 calls / $0**、追加CU購入なし。

## 検証区分（正直な記録）
| 項目 | 状態 |
|---|---|
{st_rows}

## ディレクトリ構成
- 主要レポート: `DEEPSEEK_PROMPT_COMPARISON.md`, `INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`, `DYNAMIC_BATCH_POLICY_REPORT.md`, `CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`, `SCREEN_GROUNDING_REPORT.md`, `JUDGE_META_EVALUATION.md`, `ON_DEVICE_MICRO_MODEL_REPORT.md`, `GPU_TRAINING_REPORT.md`, `GPU_DUPLICATION_ROOT_CAUSE.md`, `GPU_EXECUTION_GUARD_REPORT.md`, `PRIOR_RESEARCH_CROSSWALK_A7_1.md`, `OSS_TECHNOLOGY_AUDIT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`
- データ: `data/deepseek_mr_full.jsonl`（100シーン×M–R 600行）, `deepseek_mr_full_meta.json`, `deepseek_mr_pilot_v2.jsonl`（8シーンpilot）, `deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl`（破損pilotの負の結果、保全）
- 結果: `results/prompt_metrics.json`, `prompt_row_metrics.csv`, `prompt_comparison.csv`, `screen_grounding.json`, `conversation_recovery.json`, `judge_meta_eval.json`, `dynamic_batch_policy.json`, `on_device_micro.json`; `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`
- スクリプト: `scripts/experiment_registry.py`, `gpu_execution_guard.py`, `dialogue_state_machine.py`, `test_*.py`, `eval_prompts_a7_1.py`, `eval_screen_grounding.py`, `eval_conversation_recovery.py`, `eval_judge_meta.py`, `eval_dynamic_batch_policy.py`, `eval_on_device_micro.py`, `make_human_review_a7_1.py`, `reconcile_a7_1_ledgers.py`, `build_*_reports_a7_1.py`
- 人間評価パケット: `HUMAN_REVIEW/PROTOCOL.md`, `blind_sheet_A7_1.csv`, `blind_key_A7_1.json`, `STATUS.json`（**未実施・スコア0**）
- 既存資産: `../stage_a7/`（A–L実生成、Android候補、GPUモデル、旧レポート）を保持・変更なし（プロンプトM–R追加と一部ガード/台帳更新を除く）。

## 再現（GPU・APIなし）
```powershell
# 状態機械/registry/guard テスト
python -X utf8 -m unittest test_experiment_registry test_gpu_execution_guard test_dialogue_state_machine   # 18 tests OK
# 評価・監査（既存データのみ、CPU）
python -X utf8 eval_prompts_a7_1.py
python -X utf8 eval_screen_grounding.py
python -X utf8 eval_conversation_recovery.py
python -X utf8 eval_judge_meta.py
python -X utf8 eval_dynamic_batch_policy.py
python -X utf8 eval_on_device_micro.py
python -X utf8 make_human_review_a7_1.py
python -X utf8 reconcile_a7_1_ledgers.py --colab-balance {bal['balance_cu']}
```
- DeepSeek新規生成は `stage_a7/scripts/generate_deepseek.py`（OpenCode Go隔離セッション）で、`--scenarios stage_a7/data/scenarios_a7.jsonl --limit 100 --methods M,N,O,P,Q,R --workers 8 --timeout 120 --out stage_a7_1/data/deepseek_mr_full.jsonl` として実行した（direct APIなし）。**既に完了済みのため自動再実行しない**（再実行は新purpose/IDの研究判断がある場合のみ）。
- 制約: 直接有料APIは別途承認まで0回/$0、GPU新規実験はregistry PENDING登録後、学習利用は規約確認まで保留、A6データは権利確認まで保留。main統合・公開・既定ON・PSD/TTS変更禁止。
"""
    (STAGE / "README.md").write_text(readme, encoding="utf-8")

    final = f"""# FINAL_REPORT — Stage A7.1（DeepSeek-first会話研究の改善・検証）

- 日付: 2026-12-23 JST、ブランチ `research/multi-character-dialogue`（main未統合）。Stage A7の成果と負の結果を保全し、A7.1をその上に追加した。
- 方針: 会話生成は `opencode-go/deepseek-v4.1-flash`（T3/OpenCode Go既存契約・隔離セッション）。**直接有料DeepSeek API 0 calls/$0**。GPUは軽量判断モデルのみ（A7 T4の0.07 CUのみ、A7.1追加GPUなし）。

## 1. 完了内容と主要数値
### 1.1 GPU重複実行の恒久防止（Priority 0）
- A4-LAT-002がworker/scout再開後に7回反復（約20–30分毎、6.49 CU・1,244,586 tokens浪費）した原因を `GPU_DUPLICATION_ROOT_CAUSE.md` に記録。run_id/時刻で毎回別実験扱い・COMPLETED永続状態なし・scoutがrunnable有無を見ず再確保・workerが取得後確認せず起動・完了時自動pauseなしの5点。
- 対策: `experiment_registry.py`（決定的ID、PENDING/CLAIMED/RUNNING/CHECKPOINTED/COMPLETED/FAILED/BLOCKED/CANCELLED、排他ロック+原子JSON、lease/TTL、max_attempts、checkpoint/result SHA256）と `gpu_execution_guard.py`。`a4_gpu_worker.py` は起動前claim失敗/COMPLETED/retry上限で**所有GPUを即停止**、完了時はDONE.json SHA記録によりCOMPLETED。`gpu_scout.py` はrunnable=0なら `SCOUT_NO_PENDING_EXPERIMENTS`。障害注入 **18 tests PASS**。
- 現在 `EXPERIMENT_REGISTRY.json` に履歴 {len(reg['experiments'])} 件（A4-LAT-001/002、A7 DeepSeek pilot/full/extension、A7 T4、A7.1 M–R full/pilot/破損pilot）。runnable=PENDING **{runnable}**、GPU使用 **{g['total_used_cu']}/80 CU**（残 {g['remaining_cu']}、balance {bal['balance_cu']} CU、active 0、sessionsなし）。残高の{drift} CU driftは他会・アカウント全体として保守的に加算し、A7.1所有GPU消費は0.00 CU。

### 1.2 DeepSeekプロンプトM–R（100シーン実生成）とA–R比較
- 生成: M,N,O,P,Q,R ×100シーン=600行（`data/deepseek_mr_full.jsonl`）。A7既存A–H 800行+I–L 120行と合わせ **{pm['evaluated_rows']} ユニーク行**、計測ユニークトークン {pm['total_tokens_evaluated']:,}。破損エンコーディングの初回pilot（負の結果、{a71.get('corrupted_encoding_pilot', {}).get('rows', 0)}/48行）と修正pilot v2（48行）を保全し、トークンは台帳に全試行計上。
- ルール評価（人間/独立評価ではない）: 100シーン方式ではルールスコア最良 **{best_score}**（{by[best_score]['mean_rule_score_100']}）、strict最良 **{best_strict}**（{pct(by[best_strict]['strict_parse_rate'])}）、empty_output除外strict最良 **{best_strict_ne}**（{pct(by[best_strict_ne].get('strict_parse_rate_excluding_empty_output'))}）。M–R中の最良はスコア **{best_new_score}**（{by[best_new_score]['mean_rule_score_100'] if best_new_score else '—'}）、strict **{best_new_strict}**（{pct(by[best_new_strict]['strict_parse_rate']) if best_new_strict else '—'}）。Q/R/Pはプロンプト文字数を削減（Q平均{pm['prompt_stats'].get('Q',{}).get('prompt_chars_mean')} vs A {pm['prompt_stats'].get('A',{}).get('prompt_chars_mean')}）したが、strict率/スコアはempty_output率・ルール評価設計に敏感。M–RのいずれもD/Gのルールスコアを上回らず、RはM–R中で推定コスト最小かつstrict {pct(by['R']['strict_parse_rate'])}、OはM–R中でスコア最良だがreasoning/費用最大。
- 出力形式: 全方式でempty_output（provider/ハーネス空応答）が発生し、json_error（prose/コードフェンス）はM/N/O/Pで多い。Qは話者名「ミナ」誤用、Rは61文字超過が少数。fail-closedパーサは維持し、改善案を `OUTPUT_FORMAT_OPTIMIZATION.md` に記載。
- コスト: 公式価格スナップショットと実測tokensによる**参考試算**のみ（実請求$0）。入力トークンは固定プロンプト・複数ステップ・キャッシュで分散が大きく、平均削減率を過大に主張しない。詳細 `DEEPSEEK_PROMPT_COMPARISON.md`, `INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`。

### 1.3 動的発言数/バッチ/GPUポリシー
- 候補: ユーザー発言・重要画面変化は即時1–2、落ち着いた雑談は2–4をバッチ/キュー、静かな場面は端末ゲートで0（API抑制）。モデルの1–2発言指示遵守は前提にせず、実測分布のブートストラップ・シミュレーション（N=2000）でH/Q/Rのalways_call比 呼び出し・トークン・推定費用を約15〜35%削減（積極版はユーザー余剰保持のためリスク増）。
- GPU: オンラインGPU呼び出し0、ルール優先。A7 T4のR14 Dynamic Batchはrule 68.4% > mlp_h64 65.5%のため学習モデル優位なし。新規GPUはPENDING登録後のみ（`DYNAMIC_BATCH_POLICY_REPORT.md`）。

### 1.4 会話復帰・ターンテイキング
- `dialogue_state_machine.py`（10状態）を実装・単体テスト8/8 PASS。実DeepSeek A–R行のイベントリプレイ **{cr['recovery_totals']['passed']}/{cr['recovery_totals']['tested']} PASS（{pct(cr['recovery_totals']['pass_rate'])}）**。未表示非記憶、表示済み保持、部分表示接頭辞のみ確定、古いgeneration/world無視、2人片方キャンセル、WAITING_USER優先、TTL、話題復帰を確認（ホストCPUのみ、Android実機未検証）。`CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`。

### 1.5 画面接地の差分監査
- 元画面grounded {pct(sg['overall']['orig_grounded_rate'])}、差替えデコイ画面でも元grounded行の **{pct(sg['overall']['swap_false_positive_rate_among_orig_grounded'])}** が誤ヒット（特異性 {pct(sg['overall']['specificity_1_minus_swap_fp'])}）。ルール代理指標は一般語/2-gramで誤ヒットし得るため方式間の数pt差を品質差と解釈しない。実画像OCRは未検証（`SCREEN_GROUNDING_REPORT.md`）。

### 1.6 Judgeメタ評価
- ルール評価器の決定論性1.0・順序不変性1.0・成分一致1.0、摂動検出（重複・文末欠落・メタ漏れ・長文化・画面差替・ユーザー復唱・定型句）、パーサ境界拒否1.0、重み±30%/除去の順位感度、single/duo・ユーザー有無スライス、ブートストラップCIを記録。**非strict行はほぼ0点で、全行順位はstrict率に強く支配され、strict限定スコアは90点台で飽和**。有効な独立LLM Judge・人間ラベルはなく、人間相関は未検証（`JUDGE_META_EVALUATION.md`）。

### 1.7 軽量モデル・GPU学習
- A7 T4 weak-label 5モデル（0.07 CU、合成弱ラベル、DeepSeek出力/A6データ未使用）を継承。A7.1はホストCPUで5モデルすべての報告精度を再現し、NumPy/PyTorch CPU P50を計測（mlp_h64 29.82KB、OOD 88.3%、NumPy P50 {om['models']['mlp_h64']['numpy_cpu_b1_p50_ms']}ms）。**端末実機値ではない**。
- オンデバイス候補比較: ルール（0重み）> mlp_h64（29.82KB）が現実的。Gemma-3-270M（268M params、Gemma custom gated）とQwen3.5-0.8B（873M params、Apache-2.0、BF16約1.63GiB）は仕様・ライセンス確認のみで未取得・未実行。30M/100Mエンコーダはサイズティア見積りのみ（未学習・未検証）。`ON_DEVICE_MICRO_MODEL_REPORT.md`, `GPU_TRAINING_REPORT.md`。

### 1.8 OSS/ライセンス監査
- MaAI（code MIT、モデルはcheckpoint毎）、DuplexCascade（code/model MIT、gated・EU制限）、LoopSpeech（ライセンスなし・コード未公開）、VAP（code MIT、重みは学術目的等）、Full-Duplex-Bench（CC BY-NC 4.0、データ条件に矛盾/ゲート）、RULERS（MIT）、PoLL（公式コードなし・ライセンス不明）、G-Eval（code MIT、論文CC BY-NC-ND）、VideoLLM-online（Apache-2.0、adapter MIT、base Llama-3条件）、MMDuet（MIT、base条件）、MMDuet2（code Apache-2.0、重みQwen Research）、Proact-VL（code MIT、重みCC BY-NC 4.0 学術限定・再配布禁止）、LiveCC（repo licenseなし、重みApache-2.0、データ学術/教育限定）、Gemma-3-270M（Gemma Terms of Use, gated manual）、Qwen3.5-0.8B（Apache-2.0, non-gated）。一次情報と未確認事項は `OSS_TECHNOLOGY_AUDIT.md`。

## 2. 予算・台帳（保全・再計算、リセットなし）
- 研究トークン累計: **{tokens_total:,} / 1,000,000,000**（残 {tokens_remaining:,}）。内訳: A2/A3/A4 base {a7.get('base_pre_a7_tokens', 0):,}、A7 unique {a7.get('tokens_total', 0):,}、A7 retry waste {a7.get('retry_waste_tokens', 0):,}、A7.1累計 {a71.get('tokens_total', 0):,}（破損pilot {a71.get('corrupted_encoding_pilot', {}).get('tokens_total', 0):,} + pilot v2 {a71.get('pilot_v2', {}).get('tokens_total', 0):,} + M–R full {a71.get('full_mr', {}).get('tokens_total', 0):,}）、{concurrent_note}。全測定試行を保守的に計上し、台帳リセットなし。
- GPU累積: **{g['total_used_cu']} / 80 CU**（残 {g['remaining_cu']}）、Colab balance **{bal['balance_cu']} CU**（予備30以上）、rate {bal.get('rate_cu_per_hr', 0)}/hr、active {bal.get('active_assignments', 0)}、sessionsなし。A7.1所有GPU消費0.00 CU（累積には他会・アカウント全体の残高変動{drift} CUを保守加算）。追加CU購入なし。
- 有料API: **0 calls / $0**（別途承認まで）。T3/OpenCode wall timeは直接API速度として扱わない。
- 既存の負の結果・データは削除せず保持: A4-LAT-002反復7回の生データ/台帳、破損pilot、A7の失敗ケース等。

## 3. 未実施・遮断（UNVERIFIED/UNVALIDATED、達成と主張しない）
- 人間ブラインド評価（`HUMAN_REVIEW/` 60サンプル、スコア空欄、評価者0）。
- Antigravity Neon独立評価/独立Judge。
- 直接DeepSeek APIのTTFT/full/usage/cache/コスト/請求/E2E（0 calls/$0）。
- Android（Motorola edge 40等）実機/エミュレータE2E、instrumented test、PSD18表情・`T3ExpressionBridge`回帰、表示/割込み≤100ms、電池/温度/60fps。
- 端末内軽量モデルの実測速度・RAM・発熱・電池（ホストCPU値のみ）。
- OpenCode Go/DeepSeek出力の学習利用（SFT/DPO/蒸留）とA6人手データ（権利未確認）。
- 2〜3秒製品目標・実API費用・実機性能。ルール評価/シミュレーション/host JVM/ホストCPUを実機/APIの実測として記載しない。

## 4. 成果物一覧
- 必須レポート: `README.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `DEEPSEEK_PROMPT_COMPARISON.md`, `INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`, `DYNAMIC_BATCH_POLICY_REPORT.md`, `CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`, `SCREEN_GROUNDING_REPORT.md`, `JUDGE_META_EVALUATION.md`, `ON_DEVICE_MICRO_MODEL_REPORT.md`, `GPU_TRAINING_REPORT.md`, `GPU_DUPLICATION_ROOT_CAUSE.md`, `GPU_EXECUTION_GUARD_REPORT.md`, `PRIOR_RESEARCH_CROSSWALK_A7_1.md`, `OSS_TECHNOLOGY_AUDIT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`, `HUMAN_REVIEW/`。
- データ/結果/スクリプト: `stage_a7_1/data/`, `stage_a7_1/results/`, `stage_a7_1/scripts/`, `EXPERIMENT_REGISTRY.json`。既存A7資産は `stage_a7/` に保持。

## 5. 次の優先
1. 人間ブラインド評価（60件、複数評価者）とAntigravity Neon独立評価/Judge → ルール評価との相関・方式選好を確認。
2. 別途承認後の直接DeepSeek API計測（TTFT/full/usage/cache/課金）と、必要なら構造化出力/JSON mode検証。
3. Android統合（`A71DialogueStateMachine`移植、instrumented test、T3ExpressionBridge/PSD回帰、Motorola edge 40実機E2E）。
4. 学習利用条件・A6権利確認後のみ、実ラベル蒸留/選好学習を新規ID・preregで検討。GPUはPENDING登録なしに起動しない。
"""
    (STAGE / "FINAL_REPORT.md").write_text(final, encoding="utf-8")

    progress = f"""# PROGRESS — Stage A7.1（2026-12-23 JST）

## 完了（証拠あり）
- [x] GPU重複根因分析+registry/guard実装、障害注入18 tests PASS、runnable experiment {runnable}、scout no-pending確認、GPU active 0（`GPU_DUPLICATION_ROOT_CAUSE.md`, `GPU_EXECUTION_GUARD_REPORT.md`, `EXPERIMENT_REGISTRY.json`）
- [x] 既存研究の重複排除クロスウォーク（`PRIOR_RESEARCH_CROSSWALK_A7_1.md`）
- [x] DeepSeekプロンプトM–R追加（`stage_a7/scripts/prompts_a7.py`）と100シーン×6=600行の実生成（`data/deepseek_mr_full.jsonl`、全{pm['evaluated_rows']}ユニーク行A–Rをルール評価）
- [x] 入力/出力/API費用レポート（`INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`, `DEEPSEEK_PROMPT_COMPARISON.md`, `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`）
- [x] 会話復帰状態機械（10状態、単体8/8 PASS、実データリプレイ {cr['recovery_totals']['passed']}/{cr['recovery_totals']['tested']} PASS）とターンテイキング分析（`CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`）
- [x] 画面接地のデコイ差分監査と合成サニティ（`SCREEN_GROUNDING_REPORT.md`, `results/screen_grounding.json`）
- [x] Judgeメタ評価（決定論性/摂動/重み感度/CI、`JUDGE_META_EVALUATION.md`）
- [x] 動的発言数/API呼び出し/GPUポリシーのシミュレーション（`DYNAMIC_BATCH_POLICY_REPORT.md`）
- [x] ホストCPUでの軽量モデル再現（weak-label、`ON_DEVICE_MICRO_MODEL_REPORT.md`, `results/on_device_micro.json`）とGPU_TRAINING_REPORT
- [x] OSS/ライセンス一次情報監査（`OSS_TECHNOLOGY_AUDIT.md`、未確認事項列挙）
- [x] Android/Antigravityハンドオフ（`ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`）と人間評価パケット（`HUMAN_REVIEW/`、スコア空欄）
- [x] 台帳再計算（`TOKEN_USAGE_LEDGER.json` 総計 {tokens_total:,}、`GPU_RESOURCE_LEDGER.json` {g['total_used_cu']}/80 CU/balance {bal['balance_cu']}、`GOAL_REGISTRY.json` G19更新、`EXPERIMENT_LEDGER.json`追加、`RESEARCH_STATE.json`更新）
- [x] 破損pilotの負の結果保全とトークン計上

## 未実施・未検証（正直な状態）
- [ ] 人間ブラインド評価（0名/0スコア、`HUMAN_REVIEW/STATUS.json`）
- [ ] Antigravity Neon独立評価/独立Judge
- [ ] 直接有料DeepSeek API（0 calls/$0、TTFT/full/usage/cache/請求/E2Eは別途承認待ち）
- [ ] Android実機/エミュレータE2E、instrumented test、PSD/T3ExpressionBridge回帰、割込み/表示/電池/温度
- [ ] 端末内軽量モデル（Gemma-3-270M / Qwen3.5-0.8B / encoder tiers）の実機計測・ライセンス追加確認
- [ ] OpenCode Go/DeepSeek学習利用条件の契約確認、A6人手データ権利確認
- [ ] 2〜3秒製品目標・実API費用・実機性能の確定（UNVERIFIEDのまま）

## 次の一手
1. 人間評価パケットを評価者に配布し、非公開キーで集計・評価者一致度を報告。
2. 別途承認後に直接DeepSeek APIのusage/cache/latency/請求を実測。
3. Android担当が状態機械を移植し、ホストJVM→instrumented→Motorola edge 40実機の順で検証。
4. 新規GPU学習はPENDING experiment登録→prereg→scout/worker resume→自動停止の手順でのみ実施。
"""
    (STAGE / "PROGRESS.md").write_text(progress, encoding="utf-8")

    rstate = {
        "schema": "engawa-a7-1-research-state-v1",
        "updated": __import__("datetime").datetime.now(__import__("datetime").timezone(__import__("datetime").timedelta(hours=9))).isoformat(timespec="seconds"),
        "branch": "research/multi-character-dialogue",
        "main_merge": False,
        "default_on": False,
        "public_release": False,
        "status": "stage_a7_1_complete_unvalidated",
        "stage": "A7.1",
        "model_policy": {"production_conversation": "DeepSeek (opencode-go/deepseek-v4.1-flash via isolated OpenCode Go for research)", "direct_paid_api_calls": 0, "direct_paid_api_usd": 0, "outputs_training_use": "held pending terms confirmation"},
        "budget": {
            "research_token_cap": 1000000000, "total_measured_tokens": tokens_total, "remaining_measured_tokens": tokens_remaining,
            "gpu_cap_total_cu": 80, "gpu_total_used_cu": g["total_used_cu"], "gpu_remaining_cu": g["remaining_cu"],
            "colab_balance_cu": bal["balance_cu"], "gpu_reserve_min_cu": 30, "gpu_active_assignments": bal.get("active_assignments", 0),
            "stage_a7_1_owned_gpu_cu": 0.0, "additional_cu_purchase": False, "paid_api_calls": 0, "paid_api_usd": 0,
            "stage_a7_1_measured_tokens": int(a71.get("tokens_total") or 0),
            "other_concurrent_stage_tokens_preserved": int(other_stage_tokens),
            "note": "Ledger total is additive across stages and preserves concurrent Stage A7.2 tokens; no budget reset.",
        },
        "guard": {"registry_path": "research/multi-character-dialogue/stage_a7_1/EXPERIMENT_REGISTRY.json",
                  "runnable_experiments": runnable, "registry_records": len(reg["experiments"]),
                  "tests": "18 PASS (test_experiment_registry 8 + test_gpu_execution_guard 2 + test_dialogue_state_machine 8)",
                  "scout_status": "SCOUT_NO_PENDING_EXPERIMENTS verified; automations paused"},
        "prompt_results": {
            "methods": methods, "evaluated_rows": pm["evaluated_rows"], "unique_evaluated_tokens": pm["total_tokens_evaluated"],
            "new_methods": newm,
            "best_rule_score_full100": {"method": best_score, "score": by[best_score]["mean_rule_score_100"]},
            "best_strict_full100": {"method": best_strict, "rate": by[best_strict]["strict_parse_rate"]},
            "best_strict_excl_empty_output_full100": {"method": best_strict_ne, "rate": by[best_strict_ne].get("strict_parse_rate_excluding_empty_output")},
            "best_new_rule_score": {"method": best_new_score, "score": by[best_new_score]["mean_rule_score_100"]} if best_new_score else None,
            "best_new_strict": {"method": best_new_strict, "rate": by[best_new_strict]["strict_parse_rate"]} if best_new_strict else None,
            "best_new_strict_excl_empty_output": {"method": best_new_ne, "rate": by[best_new_ne].get("strict_parse_rate_excluding_empty_output")} if best_new_ne else None,
            "new_method_summary": {m: {k: by[m].get(k) for k in ("n", "strict_parse_rate", "strict_parse_rate_excluding_empty_output", "empty_output_error_rate", "mean_rule_score_100", "mean_rule_score_strict", "tokens_input_mean", "tokens_input_median", "tokens_output_mean", "tokens_reasoning_mean", "est_cost_conservative_offpeak_total_usd")} for m in newm},
            "pilot_v2": pm.get("pilot", {}).get("rows_in_pilot_file"), "corrupted_pilot": pm.get("corrupted_pilot", {}),
        },
        "cpu_audits": {
            "conversation_recovery": cr["recovery_totals"],
            "screen_grounding": {k: sg["overall"].get(k) for k in ("n", "orig_grounded_rate", "swap_false_positive_rate_among_orig_grounded", "specificity_1_minus_swap_fp")},
            "judge_meta_determinism": jm["determinism"],
            "dynamic_policy_note": "simulated; see results/dynamic_batch_policy.json",
            "on_device_micro": {"host": om["host"], "rule_host_cpu_b1": om["rule_host_cpu_b1"],
                                "mlp_h64": {k: om["models"]["mlp_h64"].get(k) for k in ("size_float32_kb", "iid_mean_accuracy", "ood_mean_accuracy", "pytorch_cpu_b1_p50_ms", "numpy_cpu_b1_p50_ms")},
                                "micro_llm_status": "NOT downloaded / NOT run / phone latency UNVERIFIED"},
        },
        "evidence_status": statuses,
        "preserved_negative_results": ["stage_a7_1/data/deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl", "stage_a4/data/a4_latency_lat_20261223_0*/ (7x duplicate runs)", "stage_a7/FAILURE_CASES.json"],
        "handoffs": {"android": "stage_a7_1/ANDROID_INTEGRATION_HANDOFF.md", "antigravity": "stage_a7_1/ANTIGRAVITY_HANDOFF.md", "human_review": "stage_a7_1/HUMAN_REVIEW/"},
        "reports_dir": "research/multi-character-dialogue/stage_a7_1/",
        "next_priority": rs_root.get("next_priority", []),
    }
    (STAGE / "RESEARCH_STATE.json").write_text(json.dumps(rstate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cur = f"""# CURRENT_EXPERIMENT — Stage A7.1 完了（2026-12-23 JST、研究ブランチ、main未統合）

## 完了した研究（Stage A7.1）
- **GPU重複防止**: `stage_a7_1/scripts/experiment_registry.py` + `gpu_execution_guard.py`、`EXPERIMENT_REGISTRY.json`、worker/scout統合。A4-LAT-002の7回反復（6.49 CU/1,244,586 tokens浪費）の根因を記録し、障害注入18 tests PASS。runnable experiment **{runnable}**、GPU active 0、Stage A7.1所有GPU消費 **0 CU**。
- **DeepSeekプロンプトM–R**: 100シーン×6方式=600行を隔離OpenCode Goセッションで実生成（`stage_a7_1/data/deepseek_mr_full.jsonl`）。A–R合計 {pm['evaluated_rows']} ユニーク行をルール評価。100シーン方式のルールスコア最良 {best_score}（{by[best_score]['mean_rule_score_100']}）、strict最良 {best_strict}（{pct(by[best_strict]['strict_parse_rate'])}）、M–R最良はスコア {best_new_score}（{by[best_new_score]['mean_rule_score_100'] if best_new_score else '—'}）/ strict {best_new_strict}（{pct(by[best_new_strict]['strict_parse_rate']) if best_new_strict else '—'}）。**人間/Antigravity独立評価は未実施**。
- **入力/出力/API費用**: Q/Rでプロンプト文字数を削減（Q {pm['prompt_stats'].get('Q',{}).get('prompt_chars_mean')} vs A {pm['prompt_stats'].get('A',{}).get('prompt_chars_mean')} chars）。OpenCode Go usageは複数ステップ/キャッシュで分散が大きく平均削減率を過大主張しない。公式価格試算のみ（実請求$0）。動的バッチ/ゲートはシミュレーションで約15〜35%削減。
- **会話復帰**: 10状態の状態機械（単体8/8 PASS、実A–R行リプレイ {cr['recovery_totals']['passed']}/{cr['recovery_totals']['tested']} PASS）、部分表示接頭辞・未表示非記憶・遅延無視・2人片方キャンセル・WAITING_USER・TTL・話題復帰。
- **評価監査/接地/軽量モデル**: 画面接地デコイ監査（デコイ誤ヒット {pct(sg['overall']['swap_false_positive_rate_among_orig_grounded'])}）、Judgeメタ評価（決定論性1.0、摂動・重み感度・parse支配）、A7 T4 weak-label MLPをホストCPUで再現（mlp_h64 29.82KB、未ダウンロードのGemma/Qwenとはスペック比較のみ）、OSSライセンス監査（`OSS_TECHNOLOGY_AUDIT.md`）。

## 予算（台帳実測、リセットなし）
- GPU累積: **{g['total_used_cu']} / 80 CU**（残 {g['remaining_cu']}、予備30以上、balance {bal['balance_cu']} CU）。有料API **0 calls/$0**、追加CU購入なし。Colab active 0、sessionsなし。残高drift {drift} CUは他会として保守加算。
- 研究トークン: **{tokens_total:,} / 1,000,000,000**（残 {tokens_remaining:,}）。A7.1分 {a71.get('tokens_total', 0):,} は破損pilot・pilot v2・M–R fullの全測定試行を含み、台帳累計には{concurrent_note}（他担当分を上書きせず加算保全）。

## 未検証・遮断
- 直接有料DeepSeek API（TTFT/full/usage/cache/請求/実E2E）: **0 calls / $0 / BLOCKED**（別途承認待ち）。
- 人間ブラインド評価（`stage_a7_1/HUMAN_REVIEW/`, スコア空欄）・Antigravity Neon独立評価: **未実施（UNVALIDATED）**。
- Android実機/エミュレータE2E・instrumented test・PSD18表情/T3ExpressionBridge回帰: **未実施（UNVERIFIED）**。
- OpenCode Go/DeepSeek学習利用条件・A6データ権利: 未確認のため保留。T3/OpenCode wall time・シミュレーション・host CPU/host JVMを直接API/実機実測として扱わない。

## 主要成果物
`stage_a7_1/`: `FINAL_REPORT.md`, `README.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `DEEPSEEK_PROMPT_COMPARISON.md`, `INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`, `DYNAMIC_BATCH_POLICY_REPORT.md`, `CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`, `SCREEN_GROUNDING_REPORT.md`, `JUDGE_META_EVALUATION.md`, `ON_DEVICE_MICRO_MODEL_REPORT.md`, `GPU_TRAINING_REPORT.md`, `GPU_DUPLICATION_ROOT_CAUSE.md`, `GPU_EXECUTION_GUARD_REPORT.md`, `PRIOR_RESEARCH_CROSSWALK_A7_1.md`, `OSS_TECHNOLOGY_AUDIT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`, `HUMAN_REVIEW/`, `EXPERIMENT_REGISTRY.json`, `results/`, `scripts/`, `data/`。既存 `stage_a7/` は保持。
"""
    (ROOT / "CURRENT_EXPERIMENT.md").write_text(cur, encoding="utf-8")
    print("A71_FINAL_DOCS_BUILT", {"tokens": tokens_total, "gpu": g["total_used_cu"], "balance": bal["balance_cu"], "runnable": runnable})


if __name__ == "__main__":
    main()
