#!/usr/bin/env python3
"""Reconcile Stage A7.2 measured tokens and GPU consumption into root ledgers/state.

- Adds actual A7.2 OpenCode Go generation token usage (all rows including retries) to
  TOKEN_USAGE_LEDGER; stream_probe tokens are unmeasured and explicitly excluded.
- Adds actual T4 GPU session consumption (balance 240.75 -> 240.67 = 0.08 CU) to
  GPU_RESOURCE_LEDGER; idempotent if rerun.
- Does NOT count other agents' A7.1 in-progress generation; paid direct API remains 0/$0.
"""
from __future__ import annotations
import datetime
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RD = ROOT.parent


def now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def load(p, fb=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {} if fb is None else fb


def write(p, o):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sum_jsonl(path):
    p = Path(path)
    if not p.exists():
        return {"file": p.name, "rows_in_file": 0, "unique_keys": 0, "tokens_total": 0, "breakdown": {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}, "missing": True}
    latest = {}; n = 0; breakdown = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    tokens_all = 0
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        n += 1
        k = (r.get("scenario_id"), r.get("method"))
        latest[k] = r
        t = r.get("tokens") or {}
        # count every actual generation attempt (including retry attempts)
        tokens_all += int(t.get("total_accounted") or 0)
        for kk in breakdown:
            breakdown[kk] += int(t.get(kk) or 0)
    return {"file": p.name, "rows_in_file": n, "unique_keys": len(latest), "tokens_total": tokens_all, "breakdown": breakdown, "missing": False}


def main():
    ts = now()
    experiments = ["deepseek_user_priority.jsonl", "deepseek_formats.jsonl", "deepseek_single.jsonl", "deepseek_banter.jsonl", "deepseek_retry_h.jsonl"]
    exp_stats = {fn: sum_jsonl(ROOT / "data" / fn) for fn in experiments}
    a72_rows = sum(v["rows_in_file"] for v in exp_stats.values())
    a72_tokens = sum(v["tokens_total"] for v in exp_stats.values())
    a72_breakdown = {k: sum(v["breakdown"][k] for v in exp_stats.values()) for k in ["input", "output", "reasoning", "cache_read", "cache_write"]}
    token_ledger = load(RD / "TOKEN_USAGE_LEDGER.json")
    prev_entry = token_ledger.get("stage_a7_2_deepseek") or {}
    # Robust against concurrent stale overwrite of usage.total: reconstruct explicitly from known ledger history + A7 + A7.2 entries.
    BASE_PRE_A7_TOKENS = 5732724
    a7_tokens = int(token_ledger.get("stage_a7_deepseek", {}).get("tokens_total") or 0)
    a7_1_tokens = int(token_ledger.get("stage_a7_1_deepseek", {}).get("tokens_total") or 0)
    base = BASE_PRE_A7_TOKENS + a7_tokens + a7_1_tokens
    # Preserve any conservative carry already in the shared ledger (concurrent agents), never reduce it.
    current_total = int(token_ledger.get("usage", {}).get("total_measured_tokens") or 0)
    new_total = max(base + a72_tokens, current_total)
    token_ledger["updated"] = ts
    token_ledger["updated_jst"] = ts
    tu = token_ledger.setdefault("usage", {})
    tu["total_measured_tokens"] = new_total
    tu["remaining_measured_tokens"] = max(0, 1_000_000_000 - new_total)
    token_ledger["stage_a7_2_deepseek"] = {
        "model": "opencode-go/deepseek-v4.1-flash", "generation_rows_including_retries": a72_rows,
        "unique_keys": sum(v["unique_keys"] for v in exp_stats.values()),
        "tokens_total": a72_tokens, "tokens_breakdown": a72_breakdown,
        "base_pre_a72_tokens": base, "experiments": exp_stats,
        "stream_probe_tokens_unmeasured": True,
        "note": "A7.2 actual OpenCode Go generations (user priority 61, formats 48, single 12, banter 24, retry_H 16) all counted including retry attempts. Stream probe 4 calls token usage not instrumented -> excluded, not fabricated. Direct paid API 0 calls/$0. Does not include concurrent A7.1 agent generation.",
    }
    write(RD / "TOKEN_USAGE_LEDGER.json", token_ledger)

    # GPU ledger (session actual delta)
    gpu_ledger = load(RD / "GPU_RESOURCE_LEDGER.json")
    prev_g = gpu_ledger.get("stage_a7_2_gpu")
    gu = gpu_ledger.setdefault("usage", {})
    base_g = float(prev_g.get("base_pre_a72_used_cu")) if prev_g else float(gu.get("total_used_cu", 30.32))
    base_owned = float(prev_g.get("base_pre_a72_owned_cu")) if prev_g else float(gu.get("owned_cu_total", 23.58))
    delta = 0.08
    used = round(base_g + delta, 2)
    rem = round(80.0 - used, 2)
    gu["total_used_cu"] = used; gu["remaining_cu"] = rem
    gu["owned_cu_total"] = round(base_owned + delta, 2)
    gu["stage_a7_2_gpu_cu"] = delta
    gu["stage_a7_2_gpu_note"] = "T4 16GB owned session engawa-a72-gpu: A7.2 model-improvement study; balance 240.75->240.67 (0.08 CU); session stopped, no active sessions; no paid API."
    gpu_ledger["current_balance"] = {"balance_cu": 240.67, "rate_cu_per_hr": 0.0, "active_assignments": 0, "sessions": [], "reserve_ok": True, "verified_at_jst": ts}
    gpu_ledger["updated"] = ts
    gpu_ledger["stage_a7_2_gpu"] = {"session": "engawa-a72-gpu", "gpu": "Tesla T4 (16GB, 14.56GB reported)", "cu_used": delta,
                                     "balance_before": 240.75, "balance_after": 240.67, "status": "completed_and_stopped",
                                     "base_pre_a72_used_cu": base_g, "base_pre_a72_owned_cu": base_owned,
                                     "script": "stage_a7_2/scripts/gpu_improve_models_a72.py",
                                     "outcome": "shared_mlp_h64_50k OOD83.09%; adapter83.48%; per-task83.41%; on-device subset83.03%; GRU temporal84.16% vs MLP-last82.33%; T4 wall65.43s peak85.45MB; 4 models saved; GBDT CPU baseline OOD83.29% (10k subset)."}
    write(RD / "GPU_RESOURCE_LEDGER.json", gpu_ledger)
    write(ROOT / "GPU_RESOURCE_LEDGER.json", gpu_ledger)

    # root state + goals
    rs = load(RD / "RESEARCH_STATE.json")
    rs["updated"] = ts
    rs["status"] = "stage_a7_2_researching_unvalidated"
    b = rs.setdefault("budget", {})
    b.update({"gpu_cap_total_cu": 80, "gpu_reserve_min_cu": 30, "gpu_total_used_cu": used, "gpu_remaining_cu": rem,
              "gpu_balance_cu": 240.67, "gpu_used_cu_stage_a7_2": delta,
              "token_cap_total": 1_000_000_000, "tokens_total_accounted": new_total,
              "tokens_remaining": max(0, 1_000_000_000 - new_total),
              "tokens_stage_a7_2": a72_tokens, "paid_api_calls": 0, "paid_api_usd": 0,
              "reconciled_from_ledgers_at": ts})
    rs["stage_a7_2"] = {
        "status": "researching_unvalidated",
        "reports_dir": "research/multi-character-dialogue/stage_a7_2/",
        "deepseek_experiments": {"user_priority": 61, "formats": 48, "single": 12, "banter": 24, "retry_H": 16, "rows_total": a72_rows, "tokens_total": a72_tokens},
        "gpu_general": {"gpu": "Tesla T4", "cu_used": delta, "wall_s": 65.43, "models_saved": 4, "gbdt_cpu": True},
        "android_candidate": "A72FormatParser/A72IncrementalParser/A72UserArbiter host-JVM parity; device E2E NOT run",
        "direct_api": "0 paid calls; adapter/plan ready, DP budget guard dry-run by default",
        "human_eval": "UI + blind pairs prepared; human ratings pending (UNVALIDATED)",
        "limits": ["rule/heuristic proxies only; no human/independent judge", "T3/OpenCode wall/stream events are NOT direct API latency", "long-session is accelerated replay", "no paid API, no main merge, no default-on"],
    }
    write(RD / "RESEARCH_STATE.json", rs)

    goals = load(RD / "GOAL_REGISTRY.json")
    arr = goals.setdefault("goals", [])
    g20 = next((g for g in arr if g.get("id") == "G20"), None)
    if g20 is None:
        g20 = {"id": "G20", "title": "Stage A7.2: DeepSeek conversation UX quality/format stabilization/user response/single+banter, GPU control-model improvements, realistic API cost, latency optimization, direct-API preparation, Android candidate", "status": "RESEARCHING", "created": ts}
        arr.append(g20)
    g20["status"] = "RESEARCHING"
    g20["current_measurement"] = (f"Stage A7.2 completed actual DeepSeek experiments (user 61, formats 48, single 12, banter 24, retry 16 = {a72_rows} rows/{a72_tokens} tokens), "
                                  f"failure root-cause taxonomy (A7 920 rows), GPU T4 improvement study (0.08 CU), realistic API cost/long-session simulation, Android host-JVM candidate, human-eval UI, direct-API dry-run adapter. "
                                  f"Human/independent/direct-API/device E2E UNVERIFIED; paid API 0/$0.")
    g20["next_experiment"] = "Owner-approved direct API pilot (<=10 JPY first) using adapter; human blind ratings; Android device E2E; retry/prompt iteration for >=99.5% format and >=98% explicit-question response; terms-confirmed real-label distillation."
    goals["updated"] = ts
    write(RD / "GOAL_REGISTRY.json", goals)

    # CURRENT_EXPERIMENT summary
    cur = f"""# CURRENT_EXPERIMENT — Stage A7.2 DeepSeek会話品質改善・高速化・実用化（{ts}）

## 実施した研究（実測 / シミュレーション分離）
- A7 920行のルール失敗450件をF01〜F17に多ラベル分類: strict 644/920 (70.0%)、parse失敗276（空156/F02埋込JSON80/F05メタ26等）、非破壊正規化で80件復元可能、F16評価誤判定候補162件。旧「ユーザー応答55.9%」は**duoかつstrict限定**の分母であったことを確認（全体legacy 43.8%、strict限定legacy 60.9%、refined strict限定96.8%）。
- 追加実DeepSeek生成（OpenCode Go隔離、有料API 0/$0）: ユーザー優先U 61行（新規critical 9種含む）、形式比較6形式×8シーン=48行、1人S1 12行、2人T1/T2 24行、失敗再試行H 16行。計{a72_rows}行・{a72_tokens} tokens。
  - 形式: 全形式raw strict 62.5〜75.0%（99.5%目標は未達）。line形式は出力トークン/有効行が少ない（quote 20.0、ndjson 18.5、pipe 25.6 vs JSON full 67.6）。非破壊正規化はJSON full 75%→87.5%（1件）。
  - ユーザー優先: U strict 60.7%中のrefined応答97.3%（strict内）; ただし形式失敗で全行応答は59.0%。停止要求2/2了解、呼びかけ応答、critical 9件のarbiter制御テスト45/45。
  - 1人/掛け合い: S1はstrict50%・proxy95 vs 既存97.2（改善未確認）、T2 proxy72.5 vs 既存69.7（小幅）、T1 70.2。人間評価未実施。
  - 再試行: 失敗16件中 success {load(ROOT/'results'/'retry_analysis.json').get('success_count','?')}件（詳細 `results/retry_analysis.json`）。
- GPU（Tesla T4所有セッション、0.08 CU、65.43s、peak85.45MB、停止確認）: 合成潜在弱ラベル50kでshared MLP h64 OOD83.09%、per-task83.41%、adapter83.48%、on-device feature subset83.03%、GRU時系列84.16%（MLP-last82.33%）、GBDT(10k)83.29%。scaling 5k→100k。モデル保存 `stage_a7_2/results/gpu/models/`。DeepSeek/A6データは学習未使用。
- API費用・長時間: 25,000行? ではなく実測分布+公式価格(2026-12-23取得)で10/30/60/90/150h単・2人をシミュレーション（30h/cache50%でbatch系 cost削減約67-69%、先読み込み約55-60%、J約40%、端末ゲート単独は小さい）。102.67仮想時間・18,480ターンの加速リプレイ（実時間/実機/APIではない）。
- 人間評価UI: `HUMAN_BLIND_EVALUATION/index.html`（匿名A/B、吹き出し再生、優先選択、6観点任意評価、自由記述、localStorage中断再開、JSON/CSV出力）。ペア数は `results/human_eval_manifest.json`。評価者未実施。
- 直接API: `scripts/direct_api_adapter.py`（dry-run既定、budget guard/kill switch、SSE streaming、TTFT/first-utterance/full、usage/cache/cost、テストPASS）。`DIRECT_API_APPROVAL_PLAN.md` にPilot1≤10円/Pilot2≤30円/Pilot3≤100円を準備。有料API 0/$0。
- Android統合候補: 純Java形式パーサ/増分パーサ/ユーザー優先Arbiter/表示スケジューラとhost-JVM検証（`results/android_a72_runtime_parity.json`）。実機E2E未実施。

## 予算（台帳実測）
- GPU累積: **{used} / 80 CU**（残 {rem}、予備30以上、balance 240.67 CU、active 0、sessionsなし）。有料API 0/$0、追加CU購入なし。
- 研究トークン: **{new_total} / 1,000,000,000**（A7.2追加 {a72_tokens}、残 {1_000_000_000-new_total}）。stream probe 4 callsは未計測のため除外。

## 未検証・保留
- 直接DeepSeek API実測（TTFT/full/usage/cache/請求）、人間評価、独立Judge（Antigravity Neon）、Android実機E2E、DeepSeek出力の学習利用（規約確認まで保留）、A6データ（権利確認まで保留）。
- 99.5%形式成功率・98%明示質問応答率は**未達**（現状raw形式62.5-75%、U strict内97.3%）。次段は形式+再試行+プロンプト改善の反復と人間/独立評価。
"""
    (RD / "CURRENT_EXPERIMENT.md").write_text(cur, encoding="utf-8")
    print("A72_LEDGERS_RECONCILED", json.dumps({"a72_rows": a72_rows, "a72_tokens": a72_tokens, "token_total": new_total,
        "token_remaining": 1_000_000_000 - new_total, "gpu_used": used, "gpu_remaining": rem, "gpu_balance": 240.67,
        "experiments": {k: {"rows": v["rows_in_file"], "tokens": v["tokens_total"], "missing": v["missing"]} for k, v in exp_stats.items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
