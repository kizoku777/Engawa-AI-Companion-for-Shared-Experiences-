#!/usr/bin/env python3
"""Stage A7 deterministic/rule evaluation for DeepSeek conversation generations.

Outputs: metrics JSON, MODEL_COMPARISON.csv rows, FAILURE_CASES.json, sample markdown.
These are rule heuristics over isolated OpenCode Go generations, NOT human quality
and NOT direct DeepSeek API latency/cost measurements.
"""
from __future__ import annotations
import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def norm(s: str) -> str:
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def ngrams(s: str, n=2):
    t = norm(s)
    return {t[i:i+n] for i in range(max(0, len(t)-n+1))} if len(t) >= n else ({t} if t else set())


def overlap(a: str, b: str) -> float:
    ga, gb = ngrams(a), ngrams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / max(1, len(ga | gb))


def pct(vals, p):
    vals = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals)-1)*(p/100.0)
    lo = int(k); hi = min(lo+1, len(vals)-1)
    return vals[lo] + (vals[hi]-vals[lo])*(k-lo)


def load_scenarios(path: Path):
    return {r["id"]: r for r in (json.loads(l) for l in open(path, encoding="utf-8") if l.strip())}


def load_latest_rows(paths):
    latest = {}
    duplicates = 0
    for p in paths:
        pp = Path(p)
        if not pp.exists():
            continue
        for l in open(pp, encoding="utf-8"):
            if not l.strip():
                continue
            try:
                r = json.loads(l)
            except Exception:
                continue
            k = (r.get("scenario_id"), r.get("method"))
            if k in latest:
                duplicates += 1
            latest[k] = r
    return latest, duplicates


def eval_row(r: dict, sc: dict) -> dict:
    lines = r.get("parsed_lines") or []
    texts = [str(x.get("text", "")).strip() for x in lines if isinstance(x, dict)]
    speakers = [str(x.get("speaker", "")) for x in lines if isinstance(x, dict)]
    user_q = sc.get("user_utterance")
    obs = sc.get("screen", {}).get("observation", "")
    keywords = sc.get("evidence_keywords") or []
    hist = sc.get("history") or []
    memories = sc.get("memories") or []
    strict = bool(r.get("strict_parse")) and not r.get("timed_out")
    meta_leak = any(("JSON" in t or "speaker" in t or "出力" in t or t.startswith("{")) for t in texts)
    incomplete = [t for t in texts if not t.endswith(("。", "！", "？", "!", "?", "…", "」", "』"))]
    lens = [len(t) for t in texts]
    pair_rep = 0.0
    for i in range(len(texts)):
        for j in range(i+1, len(texts)):
            pair_rep = max(pair_rep, overlap(texts[i], texts[j]))
    hist_rep = max([overlap(t, h) for t in texts for h in hist] or [0.0])
    repeat_flag = bool(pair_rep >= 0.70 or hist_rep >= 0.80 or len(set(norm(t) for t in texts)) < len(texts))
    screen_hit = False
    if texts:
        joined = " ".join(texts)
        screen_hit = any(k in joined for k in keywords) or max([overlap(t, obs) for t in texts] or [0.0]) >= 0.10
    user_echo = False
    user_reply = None
    user_reply_strength = None
    if user_q:
        qn = re.sub(r"[。！？!?、,.\s\u3000]", "", norm(user_q))
        if texts:
            tn = re.sub(r"[。！？!?、,.\s\u3000]", "", norm(texts[0]))
            user_echo = bool(qn) and (tn == qn or (overlap(texts[0], user_q) >= 0.85 and len(qn) <= 20))
            stop = set("ってはがをにでとものかねよけどのでからな？?！!。、")
            qc = {c for c in qn if c not in stop}
            tc = {c for c in tn if c not in stop}
            compact = len(qc & tc)/max(1, min(len(qc), len(tc))) if qc and tc else 0.0
            user_reply = bool((not user_echo) and (overlap(texts[0], user_q) >= 0.15 or compact >= 0.4 or "？" in texts[0] or texts[0].startswith(("うん", "いや", "たぶん", "多分", "それは", "今は", "大丈夫", "危ない", "ごめん"))))
            user_reply_strength = round(max(overlap(texts[0], user_q), compact), 3)
        else:
            user_reply = False
    memory_used = False
    if memories and texts:
        joined = " ".join(texts)
        memory_used = any(overlap(t, m.get("text", "")) >= 0.15 for t in texts for m in memories) or any(
            any(tok in joined for tok in re.findall(r"[ぁ-んァ-ヶ一-龠]{3,}", m.get("text", ""))[:3]) for m in memories)
    duo_speakers = len(set(speakers))
    duo_both_speakers = (duo_speakers >= 2) if sc["mode"] == "duo" else None
    meaningful = [t for t in texts if len(norm(t)) >= 3]
    no_meaningless_filler = all(norm(t) not in {"あ", "うん", "へえ", "そう", "なるほど", "たしかに"} for t in texts)
    natural_ok = bool(strict and not meta_leak and not repeat_flag and len(incomplete) == 0 and all(4 <= len(t) <= 50 for t in texts) and no_meaningless_filler) if texts else False
    # rule-based 100-point proxy (NOT human evaluation)
    natural = 20 if natural_ok else (10 if strict and not meta_leak else 0)
    if sc["mode"] == "duo":
        banter = 25 if (duo_speakers >= 2 and not repeat_flag and not meta_leak) else (12 if (duo_speakers >= 1 and strict) else 0)
    else:
        banter = 25 if (natural_ok and (not user_q or user_reply)) else (12 if strict else 0)
    tempo = 20 if (texts and 2 <= len(texts) <= 4 and all(len(t) <= 35 for t in texts)) else (12 if texts and len(texts) <= 4 else 4 if not texts and sc["genre"] == "quiet" else 0)
    screen = 15 if screen_hit else 0
    persona = 10 if (strict and not meta_leak and not repeat_flag) else 0
    rel_mem = 10 if (not memories or memory_used) and strict and not meta_leak else (4 if strict else 0)
    rule_score = natural + banter + tempo + screen + persona + rel_mem
    return {
        "strict_parse": strict, "parse_error": r.get("parse_error"), "timeout": bool(r.get("timed_out")),
        "line_count": len(lines), "empty_silence": len(lines) == 0,
        "mean_chars": round(statistics.mean(lens), 1) if lens else 0.0,
        "all_sentence_end": len(incomplete) == 0 and bool(texts),
        "meta_leak": meta_leak, "repeat_flag": repeat_flag,
        "screen_grounded": bool(screen_hit), "user_present": bool(user_q),
        "user_reply": user_reply, "user_echo": user_echo, "memory_used": bool(memory_used),
        "duo_speakers": duo_speakers, "duo_both_speakers": duo_both_speakers, "rule_score_100": rule_score,
        "wall_ms": r.get("wall_ms"), "tokens": r.get("tokens") or {},
        "assistant_text": r.get("assistant_text", ""), "parsed_lines": lines,
    }


def agg(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    def rate(k):
        vals = [r.get(k) for r in rows if r.get(k) is not None]
        return round(sum(1 for v in vals if v)/max(1, len(vals)), 4)
    wall = [r["wall_ms"] for r in rows if isinstance(r.get("wall_ms"), (int, float))]
    toks = [(r.get("tokens") or {}).get("total_accounted") or 0 for r in rows]
    lines = [r.get("line_count") or 0 for r in rows]
    user_rows = [r for r in rows if r.get("user_present")]
    duo_rows = [r for r in rows if r.get("duo_both_speakers") is not None]
    cache_read = sum(int((r.get("tokens") or {}).get("cache_read") or 0) for r in rows)
    cache_write = sum(int((r.get("tokens") or {}).get("cache_write") or 0) for r in rows)
    return {
        "n": n,
        "strict_parse_rate": rate("strict_parse"),
        "timeout_rate": rate("timeout"),
        "empty_silence_rate": rate("empty_silence"),
        "mean_lines": round(statistics.mean(lines), 2) if lines else 0,
        "all_sentence_end_rate": rate("all_sentence_end"),
        "meta_leak_rate": rate("meta_leak"),
        "repeat_flag_rate": rate("repeat_flag"),
        "screen_grounded_rate": rate("screen_grounded"),
        "duo_both_speakers_rate": round(sum(1 for r in duo_rows if r.get("duo_both_speakers")) / len(duo_rows), 4) if duo_rows else None,
        "cache_read_total": cache_read, "cache_write_total": cache_write,
        "user_reply_rate": round(sum(1 for r in user_rows if r.get("user_reply"))/len(user_rows), 4) if user_rows else None,
        "user_echo_rate": round(sum(1 for r in user_rows if r.get("user_echo"))/len(user_rows), 4) if user_rows else None,
        "memory_used_rate": rate("memory_used"),
        "mean_rule_score_100": round(statistics.mean([r.get("rule_score_100") or 0 for r in rows]), 2),
        "wall_p50_ms": pct(wall, 50), "wall_p95_ms": pct(wall, 95),
        "tokens_total": int(sum(toks)), "tokens_mean": round(statistics.mean(toks), 1) if toks else 0,
        "tokens_input_mean": round(statistics.mean([(r.get("tokens") or {}).get("input") or 0 for r in rows]), 1),
        "tokens_output_mean": round(statistics.mean([(r.get("tokens") or {}).get("output") or 0 for r in rows]), 1),
        "tokens_reasoning_mean": round(statistics.mean([(r.get("tokens") or {}).get("reasoning") or 0 for r in rows]), 1),
        "lines_per_call": round(statistics.mean(lines), 2) if lines else 0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", nargs="+", default=[str(ROOT / "data" / "deepseek_raw.jsonl"), str(ROOT / "data" / "deepseek_extension.jsonl")])
    ap.add_argument("--scenarios", default=str(ROOT / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--out-dir", default=str(ROOT / "results"))
    args = ap.parse_args()
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    scs = load_scenarios(Path(args.scenarios))
    latest, dups = load_latest_rows(args.raw)
    evaluated = []
    failures = []
    for (sid, method), r in sorted(latest.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        e = eval_row(r, sc)
        e.update({"scenario_id": sid, "method": method, "method_name": r.get("method_name") or method,
                  "mode": sc["mode"], "genre": sc["genre"], "model": r.get("model_requested"),
                  "session_ids": r.get("session_ids"), "tool_calls": r.get("tool_calls")})
        evaluated.append(e)
        reasons = []
        if not e["strict_parse"]: reasons.append("strict_parse")
        if e["timeout"]: reasons.append("timeout")
        if e["repeat_flag"]: reasons.append("repetition")
        if e["meta_leak"]: reasons.append("meta_leak")
        if e["user_present"] and not e["user_reply"]: reasons.append("user_reply_miss")
        if not e["screen_grounded"]: reasons.append("screen_grounding_miss")
        if not e["all_sentence_end"]: reasons.append("incomplete_sentence")
        if reasons:
            failures.append({"scenario_id": sid, "method": method, "mode": sc["mode"], "genre": sc["genre"], "reasons": reasons,
                             "user_utterance": sc.get("user_utterance"), "observation": sc.get("screen", {}).get("observation"),
                             "lines": e["parsed_lines"], "raw_text": e["assistant_text"][:1200],
                             "parse_error": e.get("parse_error"), "wall_ms": e.get("wall_ms"), "strict_parse": e["strict_parse"]})
    groups = defaultdict(list)
    for e in evaluated:
        groups[(e["method"], e["mode"])].append(e)
        groups[(e["method"], "ALL")].append(e)
        groups[("ALL", e["mode"])].append(e)
    by_method_agg = {}
    for m in sorted({e["method"] for e in evaluated}):
        by_method_agg[m] = agg([e for e in evaluated if e["method"] == m])
    metrics = {
        "schema": "engawa-a7-deepseek-metrics-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "note": "Metrics are deterministic/rule heuristics over isolated OpenCode Go DeepSeek generations; NOT human evaluation, NOT direct DeepSeek API latency/cost. OpenCode Go usage is existing contract; outputs research-only until training-use terms confirmed.",
        "raw_files": args.raw, "duplicates_ignored": dups,
        "scenarios_total": len(scs), "evaluated_rows": len(evaluated),
        "by_method_mode": {f"{m}|{mode}": agg(rs) for (m, mode), rs in sorted(groups.items())},
        "overall_by_method": by_method_agg,
        "failure_counts": len(failures),
        "total_tokens": sum(int((e.get("tokens") or {}).get("total_accounted") or 0) for e in evaluated),
    }
    (out_dir / "a7_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "FAILURE_CASES.json").write_text(json.dumps({"schema": "engawa-a7-failure-cases-v1", "count": len(failures), "cases": failures}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # CSV
    cols = ["method", "mode", "n", "strict_parse_rate", "timeout_rate", "mean_lines", "empty_silence_rate", "all_sentence_end_rate", "repeat_flag_rate", "screen_grounded_rate", "user_reply_rate", "user_echo_rate", "meta_leak_rate", "mean_rule_score_100", "wall_p50_ms", "wall_p95_ms", "tokens_mean", "tokens_input_mean", "tokens_output_mean", "tokens_reasoning_mean", "lines_per_call"]
    with open(out_dir / "MODEL_COMPARISON.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for (m, mode), rs in sorted(groups.items()):
            a = agg(rs)
            row = {"method": m, "mode": mode}
            for c in cols[2:]:
                row[c] = a.get(c)
            w.writerow(row)
    # sample markdown (actual model outputs, not scripts)
    lines = ["# Stage A7 DeepSeek 実会話サンプル（OpenCode Go生成本文）\n", "- 注意: 下記はDeepSeek（opencode-go/deepseek-v4.1-flash）の実生成出力です。固定台本ではありません。\n- 入力はシナリオの観測情報のみ。未来の画面情報は含めていません。\n"]
    for mode in ["single", "duo"]:
        lines.append(f"\n## {('1人モード' if mode=='single' else '2人モード')}\n")
        for sid in sorted({e["scenario_id"] for e in evaluated if e["mode"] == mode})[:4]:
            sc = scs[sid]
            lines.append(f"### {sid} ({sc['genre']}) — {sc.get('setting')}")
            lines.append(f"- 画面観測: {sc.get('screen',{}).get('observation')}")
            lines.append(f"- 目の前の変化: {sc.get('screen',{}).get('recent_change')}")
            if sc.get("user_utterance"): lines.append(f"- ユーザー発言: {sc.get('user_utterance')}")
            if sc.get("persona_b"): lines.append(f"- 人格: A={sc.get('persona_a')} / B={sc.get('persona_b')}")
            for m in sorted({e["method"] for e in evaluated}, key=lambda x: (len(x), x)):
                rs = [e for e in evaluated if e["scenario_id"] == sid and e["method"] == m]
                if not rs: continue
                e = rs[0]
                if e["parsed_lines"]:
                    out = " / ".join(f"{x['speaker']}: {x['text']}" for x in e["parsed_lines"])
                else:
                    out = f"[解析失敗] {e['assistant_text'][:160]}"
                lines.append(f"- **{m}**: {out}")
            lines.append("")
    (out_dir / "SAMPLE_DIALOGUES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("A7_EVAL_DONE", json.dumps({"rows": len(evaluated), "failures": len(failures), "out": str(out_dir), "by_method": {m: {"n": a["n"], "strict": a["strict_parse_rate"], "score": a["mean_rule_score_100"], "wall_p50": a["wall_p50_ms"], "wall_p95": a["wall_p95_ms"]} for m, a in metrics["overall_by_method"].items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
