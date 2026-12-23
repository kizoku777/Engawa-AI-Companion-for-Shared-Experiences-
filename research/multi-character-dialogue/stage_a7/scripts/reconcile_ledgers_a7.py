#!/usr/bin/env python3
"""Reconcile Stage A7 generated-token usage into root ledgers/state and update G19.

- Adds ONLY unique A7 generation rows' measured tokens to the pre-A7 token total
  (base 5,732,724 from TOKEN_USAGE_LEDGER history; pilot rows inside raw are not double counted).
- GPU ledger is updated separately from actual Colab balance delta (0.07 CU T4).
- Does not change paid API 0/$0.
"""
from __future__ import annotations
import datetime
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                      # stage_a7
RD = ROOT.parent                        # research/multi-character-dialogue
BASE_PRE_A7_TOKENS = 5732724


def jst_now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def load(p, fb=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {} if fb is None else fb


def write(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    now = jst_now()
    latest = {}
    files = [ROOT / "data" / "deepseek_raw.jsonl", ROOT / "data" / "deepseek_extension.jsonl"]
    rows_by_method = {}
    for fp in files:
        if not fp.exists():
            continue
        for line in fp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("scenario_id") and r.get("method"):
                latest[(r["scenario_id"], r["method"])] = r
    breakdown = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    by_method = {}
    for r in latest.values():
        t = r.get("tokens") or {}
        tot = int(t.get("total_accounted") or 0)
        m = r.get("method") or "?"
        b = by_method.setdefault(m, {"rows": 0, "tokens": 0, "strict_parse": 0, "timed_out": 0})
        b["rows"] += 1; b["tokens"] += tot
        b["strict_parse"] += 1 if r.get("strict_parse") else 0
        b["timed_out"] += 1 if r.get("timed_out") else 0
        for k in breakdown:
            breakdown[k] += int(t.get(k) or 0)
    a7_tokens = sum(v["tokens"] for v in by_method.values())
    token_ledger = load(RD / "TOKEN_USAGE_LEDGER.json")
    total_measured = BASE_PRE_A7_TOKENS + a7_tokens
    token_ledger["updated"] = now
    token_ledger["updated_jst"] = now
    tu = token_ledger.setdefault("usage", {})
    tu["total_measured_tokens"] = total_measured
    tu["remaining_measured_tokens"] = max(0, 1000000000 - total_measured)
    token_ledger["stage_a7_deepseek"] = {
        "model": "opencode-go/deepseek-v4.1-flash",
        "generations_unique_rows": len(latest),
        "tokens_total": a7_tokens,
        "tokens_breakdown": breakdown,
        "by_method": by_method,
        "note": "OpenCode Go step_finish accounted input+output+reasoning over unique scenario/method rows from deepseek_raw.jsonl + deepseek_extension.jsonl; pilot 96 rows are included inside raw and NOT double counted. Base pre-A7 5,732,724 + A7 unique total. Direct paid API 0 calls/$0. Provider cache_read is reported separately, not treated as input.",
        "base_pre_a7_tokens": BASE_PRE_A7_TOKENS,
    }
    pilot = token_ledger.get("stage_a7_deepseek_pilot")
    if isinstance(pilot, dict):
        pilot["note"] = "initial 96 pilot rows; included in stage_a7_deepseek.tokens_total, not double counted."
    write(RD / "TOKEN_USAGE_LEDGER.json", token_ledger)

    gpu_ledger = load(RD / "GPU_RESOURCE_LEDGER.json")
    gpu_used = float(gpu_ledger.get("usage", {}).get("total_used_cu", 30.32))
    gpu_rem = float(gpu_ledger.get("usage", {}).get("remaining_cu", 49.68))
    gpu_bal = float(gpu_ledger.get("current_balance", {}).get("balance_cu", 240.75))

    rs = load(RD / "RESEARCH_STATE.json")
    rs["updated"] = now
    rs["status"] = "stage_a7_deepseek_first_cycle_complete_unverified"
    b = rs.setdefault("budget", {})
    b.update({
        "gpu_cap_total_cu": 80, "gpu_reserve_min_cu": 30,
        "gpu_total_used_cu": gpu_used, "gpu_remaining_cu": gpu_rem, "gpu_balance_cu": gpu_bal,
        "gpu_used_cu_stage_a7": 0.07,
        "token_cap_total": 1000000000,
        "tokens_total_accounted": total_measured,
        "tokens_remaining": max(0, 1000000000 - total_measured),
        "paid_api_calls": 0, "paid_api_usd": 0,
        "reconciled_from_ledgers_at": now,
        "note": "GPU usage from GPU_RESOURCE_LEDGER (cumulative conservative 30.32/80, balance 240.75); token total from TOKEN_USAGE_LEDGER measured 5,732,724 pre-A7 + A7 unique rows; paid API $0; no additional CU purchase.",
    })
    rs["stage_a7"] = {
        "status": "researching_unvalidated",
        "model": "opencode-go/deepseek-v4.1-flash",
        "unique_rows_generated": len(latest),
        "tokens_total": a7_tokens,
        "gpu_training": "Tesla T4, 0.07 CU, 5 compact multi-task models (mlp_h64 recommended 29.82KB)",
        "android_candidate": "pure-Java parser/scheduler; host JVM parity verified; device E2E not run",
        "evaluation": "rule heuristics only; human blind + independent Antigravity judge + direct API + Android device E2E UNVERIFIED",
        "reports_dir": "research/multi-character-dialogue/stage_a7/",
        "updated": now,
    }
    write(RD / "RESEARCH_STATE.json", rs)

    goals = load(RD / "GOAL_REGISTRY.json")
    for g in goals.get("goals", []):
        if g.get("id") == "G19":
            g["current_measurement"] = (f"Stage A7: {len(latest)} unique actual DeepSeek rows (100 scenes x A-H + I-L subset), "
                                        f"tokens={a7_tokens}; rule-only eval (not human/independent), T3 wall not direct API; "
                                        f"GPU T4 weak-label 5 models 0.07 CU; Android host-JVM parser parity; direct API 0/$0 UNVERIFIED.")
            g["next_experiment"] = ("Owner/independent validation: direct API approval for TTFT/full/usage/cache/cost; human blind eval + Antigravity Neon; "
                                    "Android device E2E with T3ExpressionBridge/PSD regression; terms-confirmed DeepSeek-label distillation comparison; "
                                    "strict parse improvements + 100-scene A-L rerun.")
    goals["updated"] = now
    write(RD / "GOAL_REGISTRY.json", goals)

    # Update CURRENT_EXPERIMENT.md (concise, fresh ledgers)
    cur = f"""# CURRENT_EXPERIMENT — Stage A7 DeepSeek-first（{now}）

## 完了した研究
- 実DeepSeek会話生成: `stage_a7/scripts/generate_deepseek.py` が隔離OpenCode Goセッション（clean temp workspace, tools deny, fresh session, agent `engawa-dialogue`）で100シーン×A〜H + 30シーン×I〜Lを生成。ユニーク {len(latest)} 行、計測トークン {a7_tokens}。失敗・再試行も保存。
- 評価・分析: ルール評価（strict JSON/文末/画面接地/ユーザー応答/反復/メタ漏れ/ルールスコア）、自然さ・掛け合い代理、1人/2人共通エンジン、API節約シミュレーション、レイテンシ分離、長時間加速リプレイ（102.67仮想時間）。**人間ブラインド評価・独立Judgeは未実施（UNVERIFIED）**。
- GPU: Tesla T4所有セッション `engawa-a7-gpu-m1m9` で共有MLP 14ヘッド5モデル（linear / h32 / h64 / h128 / h256）を実学習。21.02s、peak 33.11MB、消費0.07 CU、停止確認。mlp_h64=7,633 params / 29.82KB float32。ラベルは合成弱ラベルで、DeepSeek出力・A6データは学習未使用（保留）。
- Android統合候補: `stage_a7/android/` に純Java厳格パーサ・表示スケジューラ・host-JVMテスト。実DeepSeek生成ベクトルと100%一致（host JVMのみ、実機E2EはUNVERIFIED）。
- 自動報告ワークフロー: `~/.t3/workflows/engawa-auto-report.ts` と `engawa-autonomous-research.ts` を修正し、LIVE_STATUS/HEARTBEAT/AUTO_PROGRESS/Issue #31が台帳（GPU_RESOURCE_LEDGER / TOKEN_USAGE_LEDGER）から最新値を再計算。古いcycle/runId/14.19CU/3.97M tokensコピーを廃止。

## 予算（台帳実測）
- GPU累積: **{gpu_used} / 80 CU**（残 {gpu_rem}、予備30以上、balance {gpu_bal} CU）。有料API 0 calls/$0、追加CU購入なし。
- 研究トークン: **{total_measured} / 1,000,000,000**（残 {1000000000 - total_measured}）。A7内訳: {a7_tokens}（pilot含む、二重計上なし）。
- Colab: active 0、sessionsなし（所有T4停止済み）。

## 未検証・遮断
- 直接有料DeepSeek API（TTFT/full/usage/cache/請求/実E2E）: **0 calls / $0 / BLOCKED**（別途実費承認待ち）。
- 人間ブラインド評価・Antigravity Neon独立評価: 未実施（UNVALIDATED）。ルール評価を人間評価として扱わない。
- Android実機/エミュレータE2E・PSD18表情/T3ExpressionBridge回帰: 未実施。
- OpenCode Go/DeepSeek出力の学習利用（蒸留/SFT/DPO）: 契約条件確認まで保留。
- A6人手実況データ: 権利・由来確認まで保留。
- T3/OpenCode wall timeは直接API速度ではない。仮想時間シミュレーション・host JVMは実機/API実測ではない。

## 主要成果物
`research/multi-character-dialogue/stage_a7/`: `A7_RESEARCH_PLAN.md`, `DEEPSEEK_GENERATION_REPORT.md`, `PROMPT_OPTIMIZATION_REPORT.md`, `NATURAL_DIALOGUE_REPORT.md`, `BANTER_EVALUATION_REPORT.md`, `SINGLE_DUO_ENGINE_REPORT.md`, `API_OPTIMIZATION_REPORT.md`, `LATENCY_REPORT.md`, `GPU_TRAINING_REPORT.md`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `LONG_SESSION_REPORT.md`, `FAILURE_CASES.json`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`。
"""
    (RD / "CURRENT_EXPERIMENT.md").write_text(cur, encoding="utf-8")
    print("LEDGERS_RECONCILED", json.dumps({"unique_rows": len(latest), "a7_tokens": a7_tokens,
        "token_total_measured": total_measured, "token_remaining": 1000000000 - total_measured,
        "gpu_used": gpu_used, "gpu_remaining": gpu_rem, "gpu_balance": gpu_bal}, ensure_ascii=False))


if __name__ == "__main__":
    main()
