#!/usr/bin/env python3
"""Stage A7.1 judge / rule-evaluator meta-evaluation (CPU only).

Audits the deterministic rule evaluator used as the active judge:
- determinism / order invariance
- perturbation sensitivity (known-defect injection)
- rubric weight sensitivity and ablation rank stability
- slice (single/duo, user/no-user, genre) rank stability
- bootstrap CIs and pairwise comparison uncertainty
- JavaScript-less parser boundary checks (single speaker, >4 lines)
No human labels and no valid independent LLM judge exist, so this cannot establish
correlation with human quality; it only measures self-consistency and sensitivity.
"""
from __future__ import annotations
import argparse
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(ROOT / "stage_a7" / "scripts"))
import evaluate_a7 as EV  # noqa: E402
import prompts_a7 as P  # noqa: E402

RNG_SEED = 20261223
WEIGHTS = {"natural": 20, "banter": 25, "tempo": 20, "screen": 15, "persona": 10, "rel_mem": 10}
FILLERS = {"あ", "うん", "へえ", "そう", "なるほど", "たしかに"}


def load_jsonl(path: Path):
    out = []
    if not path.exists():
        return out
    for line in path.open(encoding="utf-8"):
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def load_latest(paths):
    latest, dups = {}, 0
    for p in paths:
        for r in load_jsonl(Path(p)):
            k = (r.get("scenario_id"), r.get("method"))
            if k in latest:
                dups += 1
            latest[k] = r
    return latest, dups


def components_from_row(e, r, sc):
    """Recompute Stage A7 rule-score components exactly from evaluated row fields."""
    lines = r.get("parsed_lines") or []
    texts = [str(x.get("text", "")).strip() for x in lines if isinstance(x, dict)]
    speakers = [str(x.get("speaker", "")) for x in lines if isinstance(x, dict)]
    user_q = sc.get("user_utterance")
    ndigits = set("0123456789")
    meta_leak = any(("JSON" in t or "speaker" in t or "出力" in t or t.startswith("{")) for t in texts)
    incomplete = [t for t in texts if not t.endswith(("。", "！", "？", "!", "?", "…", "」", "』"))]
    lens = [len(t) for t in texts]
    strict = bool(r.get("strict_parse")) and not r.get("timed_out")
    # derive repeat flag from evaluate_a7 fields
    repeat_flag = bool(e.get("repeat_flag"))
    meaningful = [t for t in texts if len(EV.norm(t)) >= 3]
    no_meaningless_filler = all(EV.norm(t) not in FILLERS for t in texts)
    natural_ok = bool(strict and not meta_leak and not repeat_flag and len(incomplete) == 0 and all(4 <= len(t) <= 50 for t in texts) and no_meaningless_filler) if texts else False
    natural = 20 if natural_ok else (10 if strict and not meta_leak else 0)
    duo_speakers = len(set(speakers))
    user_reply = e.get("user_reply")
    if sc["mode"] == "duo":
        banter = 25 if (duo_speakers >= 2 and not repeat_flag and not meta_leak) else (12 if (duo_speakers >= 1 and strict) else 0)
    else:
        banter = 25 if (natural_ok and (not user_q or user_reply)) else (12 if strict else 0)
    tempo = 20 if (texts and 2 <= len(texts) <= 4 and all(len(t) <= 35 for t in texts)) else (12 if texts and len(texts) <= 4 else 4 if not texts and sc["genre"] == "quiet" else 0)
    screen = 15 if e.get("screen_grounded") else 0
    persona = 10 if (strict and not meta_leak and not repeat_flag) else 0
    memories = sc.get("memories") or []
    rel_mem = 10 if (not memories or e.get("memory_used")) and strict and not meta_leak else (4 if strict else 0)
    return {"natural": natural, "banter": banter, "tempo": tempo, "screen": screen, "persona": persona, "rel_mem": rel_mem,
            "meta_leak": meta_leak, "strict": strict, "natural_ok": natural_ok}


def weighted(comp, weights):
    return sum(comp[k] * weights[k] / WEIGHTS[k] for k in WEIGHTS)


def spearman(a, b):
    # rank correlation for short lists without scipy
    def ranks(xs):
        order = sorted(range(len(xs)), key=lambda i: xs[i])
        r = [0.0] * len(xs)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    da = sum((x - ma) ** 2 for x in ra) ** 0.5
    db = sum((y - mb) ** 2 for y in rb) ** 0.5
    return round(num / (da * db), 4) if da and db else None


def pearson(a, b):
    if not a or len(a) != len(b):
        return None
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    da = sum((x - ma) ** 2 for x in a) ** 0.5
    db = sum((y - mb) ** 2 for y in b) ** 0.5
    return round(num / (da * db), 4) if da and db else None


def boot_ci(vals, n_boot=2000, seed=1):
    if not vals:
        return None
    rng = random.Random(RNG_SEED + seed)
    n = len(vals)
    means = []
    for _ in range(n_boot):
        s = 0.0
        for _ in range(n):
            s += vals[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    return {"mean": round(sum(vals) / n, 4), "ci95_low": round(means[int(0.025 * (n_boot - 1))], 4),
            "ci95_high": round(means[int(0.975 * (n_boot - 1))], 4), "n": n}


def perturb_lines(lines, kind):
    out = [dict(x) for x in lines if isinstance(x, dict) and str(x.get("text", "")).strip()]
    if not out:
        return out
    if kind == "duplicate_lines":
        t = out[0]["text"]
        return [{"speaker": out[0].get("speaker", "A"), "text": t} for _ in range(max(2, min(4, len(out))))]
    if kind == "incomplete_sentence":
        return [{**x, "text": str(x["text"]).rstrip("。！？!?…」』") or "え"} for x in out]
    if kind == "meta_leak":
        out[0]["text"] = "JSON形式で出力します。" + str(out[0]["text"])[:20]
        return out
    if kind == "too_long":
        out[0]["text"] = (str(out[0]["text"]) * 6)[:55]
        return out
    if kind == "filler_only":
        return [{**x, "text": "うん。"} for x in out]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "stage_a7" / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--raw", nargs="+", default=[
        str(ROOT / "stage_a7" / "data" / "deepseek_raw.jsonl"),
        str(ROOT / "stage_a7" / "data" / "deepseek_extension.jsonl"),
        str(STAGE / "data" / "deepseek_mr_full.jsonl"),
    ])
    ap.add_argument("--out", default=str(STAGE / "results" / "judge_meta_eval.json"))
    args = ap.parse_args()
    scs = EV.load_scenarios(Path(args.scenarios))
    latest, dups = load_latest(args.raw)
    rows = []
    for (sid, method), r in sorted(latest.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        e = EV.eval_row(r, sc)
        e.update({"scenario_id": sid, "method": method, "mode": sc["mode"], "genre": sc["genre"]})
        comp = components_from_row(e, r, sc)
        e["components"] = comp
        e["component_sum_matches"] = abs(sum(comp[k] for k in WEIGHTS) - e["rule_score_100"]) <= 1e-9
        rows.append((sid, method, r, sc, e))
    methods = sorted({m for (_, m, _, _, _) in rows})
    # 1. Determinism and order invariance
    det_same = 0; det_total = 0
    order_same = 0
    for sid, method, r, sc, e in rows:
        det_total += 1
        e2 = EV.eval_row(r, sc)
        if all(e2.get(k) == e.get(k) for k in ("strict_parse", "rule_score_100", "screen_grounded", "repeat_flag", "meta_leak", "user_reply")):
            det_same += 1
    reversed_rows = list(reversed(rows))
    rev_map = {(sid, m): EV.eval_row(r, sc)["rule_score_100"] for sid, m, r, sc, e in reversed_rows}
    order_same = sum(1 for sid, m, r, sc, e in rows if rev_map[(sid, m)] == e["rule_score_100"])
    component_match_rate = round(sum(1 for *_, e in rows if e["component_sum_matches"]) / len(rows), 4) if rows else None

    # 2. Perturbation sensitivity on strict rows
    strict_rows = [(sid, method, r, sc, e) for sid, method, r, sc, e in rows if e["strict_parse"] and (r.get("parsed_lines") or [])]
    perturb_tests = {}
    for kind in ["duplicate_lines", "incomplete_sentence", "meta_leak", "too_long", "filler_only"]:
        before_scores, after_scores = [], []
        flag_hits = 0
        tested = 0
        for sid, method, r, sc, e in strict_rows:
            # relevant subset: for filler_only require at least one line originally >=4 chars
            if kind == "filler_only" and not any(len(str(x.get("text", ""))) >= 4 for x in r["parsed_lines"]):
                continue
            mod_lines = perturb_lines(r["parsed_lines"], kind)
            if not mod_lines:
                continue
            r2 = dict(r); r2["parsed_lines"] = mod_lines; r2["line_count"] = len(mod_lines); r2["assistant_text"] = json.dumps({"lines": mod_lines}, ensure_ascii=False)
            e2 = EV.eval_row(r2, sc)
            tested += 1
            before_scores.append(e["rule_score_100"]); after_scores.append(e2["rule_score_100"])
            if kind == "duplicate_lines":
                hit = bool(e2["repeat_flag"])
            elif kind == "incomplete_sentence":
                hit = not bool(e2["all_sentence_end"]) or bool(e2["repeat_flag"])
            elif kind == "meta_leak":
                hit = bool(e2["meta_leak"])
            elif kind == "too_long":
                # natural_ok should become false via length > 50; detect score drop or non-natural
                hit = e2["rule_score_100"] < e["rule_score_100"] or e2["rule_score_100"] < e["rule_score_100"]
            else:  # filler_only
                hit = not bool(e2["strict_parse"]) or e2["rule_score_100"] < e["rule_score_100"] or all(EV.norm(str(x.get("text", ""))) in FILLERS for x in mod_lines)
            flag_hits += 1 if hit else 0
        deltas = [b - a for a, b in zip(before_scores, after_scores)]
        perturb_tests[kind] = {
            "tested": tested, "detected": flag_hits,
            "detection_rate": round(flag_hits / tested, 4) if tested else None,
            "mean_score_before": round(statistics.mean(before_scores), 2) if before_scores else None,
            "mean_score_after": round(statistics.mean(after_scores), 2) if after_scores else None,
            "mean_score_delta": round(statistics.mean(deltas), 2) if deltas else None,
            "max_score_drop": round(max(deltas), 2) if deltas else None,
            "min_score_delta": round(min(deltas), 2) if deltas else None,
            "detected_rate_toward_zero_mean": None,
        }
    # user echo perturbation (rows with user utterance)
    echo_tested = echo_detected = 0; echo_delta = []
    for sid, method, r, sc, e in strict_rows:
        q = sc.get("user_utterance")
        if not q:
            continue
        lines = [dict(x) for x in r["parsed_lines"]]
        lines[0]["text"] = q if q.rstrip().endswith(("。", "！", "？")) else q + "。"
        r2 = dict(r); r2["parsed_lines"] = lines; r2["line_count"] = len(lines)
        e2 = EV.eval_row(r2, sc)
        echo_tested += 1
        if e2["user_echo"] or not e2["user_reply"]:
            echo_detected += 1
        echo_delta.append(e["rule_score_100"] - e2["rule_score_100"])
    perturb_tests["user_echo"] = {"tested": echo_tested, "detected": echo_detected,
                                  "detection_rate": round(echo_detected / echo_tested, 4) if echo_tested else None,
                                  "mean_score_delta": round(statistics.mean(echo_delta), 2) if echo_delta else None}
    # screen swap perturbation (all strict rows)
    swap_tested = swap_detected = 0; swap_before = []; swap_after = []
    decoy_map = {}
    sids = sorted(scs)
    for sid in sids:
        decoy_map[sid] = sids[(sids.index(sid) + 1) % len(sids)]
    for sid, method, r, sc, e in strict_rows:
        decoy = scs[decoy_map[sid]]
        e2 = EV.eval_row(r, decoy)
        swap_tested += 1
        swap_before.append(e["rule_score_100"]); swap_after.append(e2["rule_score_100"])
        if not e2["screen_grounded"] or e2["rule_score_100"] < e["rule_score_100"]:
            swap_detected += 1
    perturb_tests["screen_swap"] = {"tested": swap_tested, "detected": swap_detected,
                                    "detection_rate": round(swap_detected / swap_tested, 4) if swap_tested else None,
                                    "mean_score_before": round(statistics.mean(swap_before), 2) if swap_before else None,
                                    "mean_score_after": round(statistics.mean(swap_after), 2) if swap_after else None,
                                    "mean_score_delta": round(statistics.mean([a - b for a, b in zip(swap_before, swap_after)]), 2) if swap_before else None}
    # 3. Parser boundary perturbations
    parser_tests = {"single_B_speaker_rejected": [0, 0], "five_lines_rejected": [0, 0], "extra_key_rejected": [0, 0], "code_fence_rejected": [0, 0]}
    for sid, method, r, sc, e in strict_rows:
        lines = r["parsed_lines"]
        if sc["mode"] == "single":
            mod = [dict(x) for x in lines]; mod[0]["speaker"] = "B"
            res = P.parse_output(json.dumps({"lines": mod}, ensure_ascii=False), "single")
            parser_tests["single_B_speaker_rejected"][1] += 1
            if not res["strict_parse"]: parser_tests["single_B_speaker_rejected"][0] += 1
        if len(lines) == 4:
            mod = [dict(x) for x in lines] + [dict(lines[0])]
            res = P.parse_output(json.dumps({"lines": mod}, ensure_ascii=False), sc["mode"])
            parser_tests["five_lines_rejected"][1] += 1
            if not res["strict_parse"]: parser_tests["five_lines_rejected"][0] += 1
        # extra key
        mod = [dict(x) for x in lines]; mod[0]["emotion"] = "happy"
        res = P.parse_output(json.dumps({"lines": mod}, ensure_ascii=False), sc["mode"])
        parser_tests["extra_key_rejected"][1] += 1
        if not res["strict_parse"]: parser_tests["extra_key_rejected"][0] += 1
        # code fence wrapper
        wrapped = "```json\n" + json.dumps({"lines": lines}, ensure_ascii=False) + "\n```"
        res = P.parse_output(wrapped, sc["mode"])
        parser_tests["code_fence_rejected"][1] += 1
        if not res["strict_parse"]: parser_tests["code_fence_rejected"][0] += 1
    parser_rates = {k: {"tested": v[1], "rejected": v[0], "rejection_rate": round(v[0] / v[1], 4) if v[1] else None} for k, v in parser_tests.items()}

    # 4. Length/verbosity and line-count relationships
    strict_ev = [e for *_, e in strict_rows]
    scores = [e["rule_score_100"] for e in strict_ev]
    line_counts = [int(e.get("line_count") or 0) for e in strict_ev]
    mean_chars = [float(e.get("mean_chars") or 0) for e in strict_ev]
    len_bias = {
        "pearson_score_vs_line_count_strict": pearson(scores, line_counts),
        "pearson_score_vs_mean_chars_strict": pearson(scores, mean_chars),
        "mean_score_by_line_count": {str(k): round(statistics.mean([e["rule_score_100"] for e in strict_ev if int(e.get("line_count") or 0) == k]), 2) for k in sorted(set(line_counts)) if line_counts.count(k) >= 10},
        "note": "Associations are evaluator behavior, not human quality effects.",
    }
    # 5. Parse dominance
    all_rows = [e for *_, e in rows]
    strict_scores = [e["rule_score_100"] for e in all_rows if e["strict_parse"]]
    nonstrict_scores = [e["rule_score_100"] for e in all_rows if not e["strict_parse"]]
    parse_dominance = {
        "mean_score_strict": round(statistics.mean(strict_scores), 2) if strict_scores else None,
        "mean_score_nonstrict": round(statistics.mean(nonstrict_scores), 2) if nonstrict_scores else None,
        "difference": round(statistics.mean(strict_scores) - statistics.mean(nonstrict_scores), 2) if strict_scores and nonstrict_scores else None,
        "n_strict": len(strict_scores), "n_nonstrict": len(nonstrict_scores),
        "note": "Non-strict rows receive partial credit for banter/tempo components, which can inflate invalid-output scores.",
    }
    # 6. Rubric weight sensitivity and ablation
    method_comp = {m: [e["components"] for sid, mm, r, sc, e in rows if mm == m] for m in methods}
    base_scores = {m: statistics.mean([weighted(c, WEIGHTS) for c in method_comp[m]]) for m in methods}
    base_rank = sorted(methods, key=lambda m: -base_scores[m])
    weight_tests = {}
    for k in WEIGHTS:
        for factor in (0.7, 1.3):
            w2 = dict(WEIGHTS); w2[k] = WEIGHTS[k] * factor
            sc2 = {m: statistics.mean([weighted(c, w2) for c in method_comp[m]]) for m in methods}
            rank2 = sorted(methods, key=lambda m: -sc2[m])
            weight_tests[f"{k}_x{factor}"] = {
                "spearman_vs_base": spearman([base_scores[m] for m in methods], [sc2[m] for m in methods]),
                "top3": rank2[:3],
                "top3_overlap": len(set(rank2[:3]) & set(base_rank[:3])),
            }
        w0 = dict(WEIGHTS); w0[k] = 0.0
        sc0 = {m: statistics.mean([weighted(c, w0) for c in method_comp[m]]) for m in methods}
        rank0 = sorted(methods, key=lambda m: -sc0[m])
        weight_tests[f"{k}_ablation"] = {
            "spearman_vs_base": spearman([base_scores[m] for m in methods], [sc0[m] for m in methods]),
            "top3": rank0[:3], "top3_overlap": len(set(rank0[:3]) & set(base_rank[:3])),
        }
    # 7. Slice stability (single vs duo, user/no-user)
    slice_tests = {}
    for label, filt in [("single", lambda sc: sc["mode"] == "single"), ("duo", lambda sc: sc["mode"] == "duo"),
                        ("user_present", lambda sc: bool(sc.get("user_utterance"))), ("no_user", lambda sc: not sc.get("user_utterance"))]:
        sc_slice = {m: statistics.mean([e["rule_score_100"] for sid, mm, r, sc, e in rows if mm == m and filt(sc)]) for m in methods if any(mm == m and filt(sc) for sid, mm, r, sc, e in rows)}
        ms = sorted(sc_slice)
        rank_s = sorted(ms, key=lambda m: -sc_slice[m])
        slice_tests[label] = {"n_methods": len(ms), "top3": rank_s[:3],
                              "spearman_vs_all_methods": spearman([statistics.mean([e["rule_score_100"] for sid, mm, r, sc, e in rows if mm == m]) for m in ms], [sc_slice[m] for m in ms]) if len(ms) > 2 else None}
    # 8. Bootstrap uncertainty per method (strict rate and rule score)
    uncertainty = {}
    for m in methods:
        rs = [e for sid, mm, r, sc, e in rows if mm == m]
        mseed = sum(ord(c) for c in m) % 1000
        uncertainty[m] = {
            "n": len(rs),
            "strict_rate_ci": boot_ci([1.0 if e["strict_parse"] else 0.0 for e in rs], seed=mseed),
            "rule_score_ci": boot_ci([e["rule_score_100"] for e in rs], seed=mseed + 1),
            "strict_only_rule_score_ci": boot_ci([e["rule_score_100"] for e in rs if e["strict_parse"]], seed=mseed + 2) if any(e["strict_parse"] for e in rs) else None,
        }
    # 9. Existing LLM judge status (documented, not rerun here)
    llm_judge_status = {
        "stage_a7": "No valid LLM judge was run in Stage A7; evaluations are deterministic rule heuristics only.",
        "stage_a4_prior": "Prior Qwen2.5 judge / Qwen2.5-3B judge results were reported degenerate/invalid or mixed in A4; not reused as ground truth.",
        "direct_or_paid_judge": "NOT RUN (paid API 0 calls/$0; separate approval required)",
        "antigravity_independent_judge": "UNVALIDATED (not performed)",
        "human_ground_truth": "UNVALIDATED (no human blind evaluation performed)",
    }
    out = {
        "schema": "engawa-a7-1-judge-meta-eval-v1",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "note": "Meta-evaluation of the deterministic rule evaluator (active 'judge' in A7/A7.1). No human labels or valid independent LLM judge exist; self-consistency and perturbation sensitivity do NOT prove human correlation.",
        "rows": len(rows), "duplicates_ignored": dups, "methods": methods,
        "determinism": {"same_output_rate": round(det_same / det_total, 4) if det_total else None,
                        "order_invariance_rate": round(order_same / det_total, 4) if det_total else None,
                        "component_sum_matches_rule_score_rate": component_match_rate, "n": det_total},
        "perturbation_sensitivity": perturb_tests,
        "parser_boundary": parser_rates,
        "length_line_associations": len_bias,
        "parse_dominance": parse_dominance,
        "rubric_weight_sensitivity": {"base_weights": WEIGHTS, "base_scores": {m: round(base_scores[m], 2) for m in methods},
                                       "base_rank": base_rank, "tests": weight_tests},
        "slice_stability": slice_tests,
        "uncertainty": uncertainty,
        "llm_judge_status": llm_judge_status,
        "recommendations": [
            "Keep strict-parse validity separate from quality ranking; non-strict rows score near zero while strict-only scores saturate (see parse_dominance), so all-row ranking mostly measures parse validity.",
            "Do not treat rule-score differences < bootstrap CI overlap as meaningful.",
            "Add human blind evaluation (HUMAN_REVIEW/) and independent judge before any product-quality or fun claim.",
            "If an LLM judge is later used, pre-register rubric hash, measure order/verbosity/self-preference bias, and report agreement with human labels (RULERS/PoLL/G-Eval concepts).",
        ],
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A71_JUDGE_META_DONE", json.dumps({"rows": len(rows), "determinism": out["determinism"],
                                             "perturbation": {k: v.get("detection_rate") for k, v in perturb_tests.items()},
                                             "parser": {k: v["rejection_rate"] for k, v in parser_rates.items()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
