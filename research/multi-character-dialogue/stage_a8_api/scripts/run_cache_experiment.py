#!/usr/bin/env python3
"""Stage A8-API prefix-cache experiment: stable system prefix vs changing prefix (actual usage only)."""
from __future__ import annotations
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
sys.path.insert(0, str(HERE))
import budget_guard as BG  # noqa: E402
import direct_api_a8 as D  # noqa: E402
import prompts_a8 as PR  # noqa: E402

TURNS = [
    ("静かな森の入口に到着した。天気は晴れ。", "森の入口に着いた", "calm", None),
    ("森の奥で小川を見つけた。水がきれいだ。", "小川が見えてきた", "curious", None),
    ("木の上に鳥の巣がある。卵が3つ見える。", "鳥の巣を見つけた", "happy", None),
    ("遠くで鐘の音が聞こえる。空が少し曇ってきた。", "遠くで鐘が鳴った", "curious", None),
    ("古い看板に『この先、洞窟』と書いてある。", "古い看板を見つけた", "surprised", None),
    ("洞窟の入り口に小さな明かりが見える。", "洞窟の入り口に明かりがともった", "tense", None),
]

PERSONA_POOL = [
    {"persona_a": "ミナ: 明るく口が早い。驚いたらすぐ声に出すが、押しつけがましくはない。",
     "persona_b": "ユウ: 落ち着いたツッコミ役。危険な場面では少し皮肉っぽくなる。",
     "relationship": {"a_b": "友人同士。軽口を叩き合うが相手を気遣う。", "user_a": "同い年の友人"}},
    {"persona_a": "ハル: 慎重で観察好き。小さな変化を拾って淡々と話す。",
     "persona_b": "トワ: ホラー展開でも妙に落ち着いている。間延びした喋り方。",
     "relationship": {"a_b": "観察好きの二人。静かに情報を補い合う。", "user_a": "同い年の友人"}},
    {"persona_a": "リク: ボケ担当。自信満々に変な例え話をする。",
     "persona_b": "エマ: 丁寧なツッコミ。小さな違和感を見逃さない。",
     "relationship": {"a_b": "ボケとツッコミ。相手の失敗を笑い合える。", "user_a": "同い年の友人"}},
    {"persona_a": "ナギ: のんびり屋で食べ物の話にすぐ脱線する。",
     "persona_b": "ソラ: しっかり者の整理役。脱線をやさしく戻す。",
     "relationship": {"a_b": "のんびり屋と整理役。長く一緒に遊んでいる。", "user_a": "同い年の友人"}},
    {"persona_a": "ユキ: 負けず嫌いで声が大きい。成功すると素直に喜ぶ。",
     "persona_b": "レン: 無口だが要点だけ短く話す。たまに鋭い一言。",
     "relationship": {"a_b": "正反対の性格だが息が合う。", "user_a": "同い年の友人"}},
    {"persona_a": "アキ: 好奇心旺盛で質問が多い。画面の細部まで見ようとする。",
     "persona_b": "マコト: 落ち着いた解説役。危険な時は短く警告する。",
     "relationship": {"a_b": "好奇心と冷静さの組み合わせ。", "user_a": "同い年の友人"}},
]


def main():
    p = STAGE / "data" / "scenarios_a8.jsonl"
    scs = {r["id"]: r for r in (json.loads(l) for l in open(p, encoding="utf-8") if l.strip())}
    base = copy.deepcopy(scs["a8_calm_exploration_duo"])
    rawp = STAGE / "data" / "raw_calls.jsonl"
    existing = {json.loads(l).get("request_id") for l in open(rawp, encoding="utf-8") if l.strip()} if rawp.exists() else set()
    guard = BG.BudgetGuard(); client = D.DirectDeepSeekClient(guard)
    results = []
    for cond in ("stable", "changed"):
        for i, (obs, change, emo, user) in enumerate(TURNS):
            req_id = f"cache_{cond}_{i:02d}"
            if req_id in existing:
                continue
            turn_sc = copy.deepcopy(base)
            turn_sc["screen"]["observation"] = obs
            turn_sc["screen"]["recent_change"] = change
            turn_sc["screen"]["hud"] = {"turn": i + 1}
            turn_sc["emotion_a"] = emo
            turn_sc["history"] = [f"A: 前の場面だね。", f"B: 次はどうなるかな。"] if i else ["A: のんびり行こうか。"]
            turn_sc["user_utterance"] = user
            msgs = PR.build_cache_messages(turn_sc, stable=(cond == "stable"), turn_index=i, personas_pool=PERSONA_POOL)
            rec = client.call(req_id, messages=msgs, experiment="cache", method=f"CACHE_{cond.upper()}",
                              scenario_id=base["id"], mode=base["mode"], output_format="pipe", stream=True,
                              max_tokens=180, timeout_s=25.0, purpose="Stage A8 cache experiment",
                              extra_meta={"condition": cond, "turn_index": i})
            u = rec.get("usage") or {}
            hit = int(u.get("cache_hit_input_tokens") or 0); miss = int(u.get("cache_miss_input_tokens") or 0)
            results.append({"request_id": req_id, "condition": cond, "turn_index": i, "status": rec["status"],
                            "prompt_tokens": int(u.get("input_tokens") or 0), "cache_hit_input_tokens": hit,
                            "cache_miss_input_tokens": miss, "cache_hit_rate": round(hit / (hit + miss), 4) if hit + miss else None,
                            "ttft_ms": rec["ttft_ms"], "full_ms": rec["full_ms"],
                            "raw_parse": rec["raw_parse_success"], "cost_jpy": rec["cost_jpy_accounting"]})
            if rec["status"] == "budget_stopped":
                break
        if results and results[-1]["status"] == "budget_stopped":
            break
    out = {"schema": "engawa-a8-cache-run-v1", "generated_at_jst": BG.iso_jst(), "results": results,
           "guard_snapshot": guard.snapshot(),
           "note": "Cache hit/miss taken only from API usage prompt_cache_hit_tokens/prompt_cache_miss_tokens; no imputation."}
    (STAGE / "results" / "cache_run.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    g = guard.snapshot()
    print("A8_CACHE_DONE", json.dumps({"new_calls": len(results), "committed_jpy": g["committed_jpy_accounting"],
                                       "remaining_usable_jpy": g["remaining_usable_jpy"], "auto_stopped": g["auto_stopped"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
