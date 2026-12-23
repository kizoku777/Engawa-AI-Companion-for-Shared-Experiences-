#!/usr/bin/env python3
"""Stage A7.2 Phase 1: root-cause failure analysis over actual A7 920 rows.

Separates parse/format/harness failures from semantic quality and evaluator false
positives. Writes FAILURE_TAXONOMY.csv, RECOVERABLE_FAILURES.csv and results JSON.
All semantic flags are deterministic heuristic proxies, NOT human/LLM-judge truth.
"""
from __future__ import annotations
import csv
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import a72_core as C

OUT = ROOT / "results"
OUT.mkdir(parents=True, exist_ok=True)

F_LABELS = {
    "F01": "JSON構文/スキーマ不一致", "F02": "JSON外の説明文・コードフェンス", "F03": "空出力",
    "F04": "タイムアウト", "F05": "コーディングエージェント由来のメタ発言", "F06": "話者IDの誤り",
    "F07": "不正な発言数", "F08": "ユーザーへの応答漏れ", "F09": "画面との不一致",
    "F10": "記憶の捏造（疑い）", "F11": "同一表現の反復", "F12": "人格崩壊（AI口調）",
    "F13": "会話の論理的不整合（疑い）", "F14": "不適切な割込み/優先順位違反",
    "F15": "生成途中の打ち切り", "F16": "評価ルール側の誤判定候補", "F17": "その他",
}


def try_extract_schema_object(raw, mode):
    """Non-destructive wrapper extraction: search any complete JSON object in raw
    and validate it with the exact A7 schema. No repair of malformed/truncated JSON."""
    dec = json.JSONDecoder()
    found = []
    for m in re.finditer(r"\{", raw or ""):
        try:
            obj, end = dec.raw_decode(raw[m.start():])
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        # validate via snapshot parser by re-encoding: parser takes text
        txt = json.dumps(obj, ensure_ascii=False)
        p = C.A7P.parse_output(txt, mode)
        if p.get("strict_parse"):
            found.append({"lines": p["lines"], "json_span": [m.start(), m.start() + end]})
            break
    return found[0] if found else None


def token_means(rows):
    def ss(rs, key):
        vals = [int((r.get("tokens") or {}).get(key) or 0) for r in rs]
        return round(statistics.mean(vals), 1) if vals else None
    return {
        "n": len(rows),
        "tokens_total_mean": ss(rows, "total_accounted"), "input_mean": ss(rows, "input"),
        "output_mean": ss(rows, "output"), "reasoning_mean": ss(rows, "reasoning"),
        "wall_ms_mean": round(statistics.mean([r["wall_ms"] for r in rows if isinstance(r.get("wall_ms"), (int, float))]), 1) if any(isinstance(r.get("wall_ms"), (int, float)) for r in rows) else None,
    }


def main():
    scs = C.load_scenarios()
    rows_map = C.load_a7_unique_rows()
    records = []
    for (sid, method), r in sorted(rows_map.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        pars = C.canonical_parse(r, sc["mode"])
        elem = C.legacy_eval_row(r, sc)
        ref = C.refined_quality(r, sc)
        ua = C.assess_user_response(pars["lines"], sc.get("user_utterance")) if sc.get("user_utterance") else None
        rec = {"scenario_id": sid, "method": method, "mode": sc["mode"], "genre": sc["genre"],
               "row": r, "scenario": sc, "parse": pars, "legacy": elem, "refined": ref, "user": ua}
        records.append(rec)

    labels_by_id = {}
    for rec in records:
        r = rec["row"]; pars = rec["parse"]; elem = rec["legacy"]; ref = rec["refined"]; ua = rec["user"]; sc = rec["scenario"]
        labels = set(); detail = {}
        raw = r.get("assistant_text") or ""
        raw_strip = raw.strip()
        timed_out = bool(r.get("timed_out"))
        parse_error = r.get("parse_error") or pars.get("error")
        strict_stored = bool(r.get("strict_parse"))
        if timed_out:
            labels.add("F04")
        if not raw_strip:
            labels.add("F03")
        # embedded valid schema object even if wrapper text/code fence broke strict parse
        embedded = None
        if not pars["strict_parse"] and raw_strip:
            embedded = try_extract_schema_object(raw, sc["mode"])
        if not pars["strict_parse"] and not timed_out and raw_strip:
            detail["parse_error"] = parse_error
            # metadata / coding-agent residue
            if any(m in raw for m in ["やったこと", "残っていること", "DSML", "tool_use", "tool_call", "アシスタントとして", "承知しました", "ご質問ありがとう", "<|"]):
                labels.add("F05")
            if embedded:
                labels.add("F02")
                # JSON itself valid; the surrounding text or fence is the format issue
            else:
                if parse_error and str(parse_error).startswith("json_error"):
                    labels.add("F01")
                    # truncated/unbalanced JSON fragment
                    if (raw.count("{") > raw.count("}")) or (raw.rstrip().endswith((",", ":", "\"", "["))):
                        labels.add("F15")
                elif parse_error and str(parse_error).startswith("top_keys_mismatch"):
                    labels.add("F17")
                elif parse_error and ("invalid_speaker" in str(parse_error)):
                    labels.add("F06")
                elif parse_error and ("too_many_lines" in str(parse_error) or "lines_not_list" in str(parse_error)):
                    labels.add("F07")
                elif parse_error and ("keys_mismatch" in str(parse_error)):
                    labels.add("F17")
                elif parse_error and ("empty_text" in str(parse_error) or "too_long" in str(parse_error) or "not_object" in str(parse_error)):
                    labels.add("F17")
                elif parse_error and str(parse_error).startswith("harness_error"):
                    labels.add("F17")
                elif parse_error:
                    labels.add("F01")
                else:
                    labels.add("F17")
            if "```" in raw or (embedded and raw_strip != json.dumps(embedded["lines"])):
                # raw contains extra wrapper; only mark F02 when not pure F01-only malformed
                if embedded:
                    labels.add("F02")
        elif not pars["strict_parse"] and timed_out:
            # timeout with non-empty partial text
            if raw_strip and raw.count("{") > raw.count("}"):
                labels.add("F15")
        # timeout with complete valid JSON? still timeout outcome
        if strict_stored != pars["strict_parse"]:
            detail["strict_mismatch_vs_stored"] = {"stored": strict_stored, "canonical": pars["strict_parse"]}
        # semantic / quality labels (evaluated on all rows for cross-analysis; explicit flags)
        if sc.get("user_utterance"):
            if not elem.get("user_reply"):
                labels.add("F08")
            if ua and ua["reply_any"] and not elem.get("user_reply"):
                labels.add("F16"); detail["user_reply_fp_suspect"] = {"legacy": False, "refined": True, "type": ua["user_type"], "priority": ua["priority"]}
            if ua and ua["echo"]:
                detail["user_echo"] = True
            if ua and ua["priority"] in ("P0", "P1") and pars["strict_parse"] and not ua["reply_first_line"]:
                labels.add("F14")
            if ua and ua["priority"] in ("P0", "P1") and pars["strict_parse"] and pars["line_count"] >= 3 and not ua["reply_first_line"]:
                labels.add("F14")
        if not elem.get("screen_hit"):
            labels.add("F09")
            if ref["screen_hit_refined"]:
                labels.add("F16"); detail["screen_fp_suspect"] = True
        if ref.get("memory_claim_without_memory_suspect"):
            labels.add("F10")
        if elem.get("repeat_flag"):
            labels.add("F11")
        if ref.get("assistant_phrases"):
            labels.add("F12")
        # F13 proxy: absolute future/prediction certainty in a no-future-events setting, or role leak
        joined = " ".join(x["text"] for x in pars["lines"]) if pars["lines"] else ""
        certainty = [m for m in ["絶対", "100%", "必ず", "間違いなく", "確実に"] if m in joined]
        if pars["strict_parse"] and (certainty or any(m in joined for m in ["ユーザー:", "ユーザー「"])):
            labels.add("F13"); detail["certainty_markers"] = certainty
        if elem.get("meta_leak"):
            labels.add("F05")
        if not pars["strict_parse"]:
            # incomplete sentence flag on broken output is secondary, not a separate semantic label
            pass
        if elem.get("incomplete") and pars["strict_parse"]:
            # natural short backchannels/endings are not failures per A7.2 directive
            if ref["all_sentence_end_natural"]:
                labels.add("F16"); detail["punctuation_fp_suspect"] = {"lines": ref["texts"], "flagged_incomplete": elem["incomplete"]}
        # F17 misc if strict but parser-like metadata/extra quirks: none beyond above
        if pars["strict_parse"] and not labels:
            pass
        labels_by_id[(rec["scenario_id"], rec["method"])] = {"labels": sorted(labels), "detail": detail, "embedded": bool(embedded)}
        rec["labels"] = sorted(labels); rec["embedded"] = embedded; rec["detail"] = detail

    # ---------- aggregate tables ----------
    total = len(records)
    parse_fail = [rec for rec in records if not rec["parse"]["strict_parse"]]
    strict_rows = [rec for rec in records if rec["parse"]["strict_parse"]]
    quality_fail_strict = [rec for rec in records if rec["parse"]["strict_parse"] and ({"F08", "F09", "F10", "F11", "F12", "F13", "F14", "F16"} & set(rec["labels"]))]
    parse_or_timeout = parse_fail
    any_label = [rec for rec in records if rec["labels"]]
    both = [rec for rec in records if not rec["parse"]["strict_parse"] and ({"F08", "F09", "F11", "F12", "F14", "F16"} & set(rec["labels"]))]

    def rate(n, d):
        return round(n / d, 4) if d else None

    summary = {
        "schema": "engawa-a72-failure-analysis-v1",
        "total_rows": total,
        "strict_parse_rows": len(strict_rows),
        "strict_parse_rate": rate(len(strict_rows), total),
        "parse_failure_rows": len(parse_fail),
        "parse_failure_rate": rate(len(parse_fail), total),
        "rows_with_any_label": len(any_label),
        "parse_and_quality_both_flagged": len(both),
        "quality_flagged_rows_strict_only": len(quality_fail_strict),
        "stored_strict_vs_canonical_mismatches": sum(1 for rec in records if "strict_mismatch_vs_stored" in rec["detail"]),
        "label_counts": {f: sum(1 for rec in records if f in rec["labels"]) for f in F_LABELS},
        "label_names": F_LABELS,
        "label_counts_by_method": {},
        "label_counts_by_mode": {},
        "label_counts_by_genre": {},
        "token_relations": {
            "strict_success": token_means([rec["row"] for rec in strict_rows]),
            "parse_failure": token_means([rec["row"] for rec in parse_fail]),
            "timeout": token_means([rec["row"] for rec in records if rec["row"].get("timed_out")]),
            "empty_output": token_means([rec["row"] for rec in records if "F03" in rec["labels"]]),
            "JSON_error": token_means([rec["row"] for rec in records if "F01" in rec["labels"]]),
            "quality_flagged_strict": token_means([rec["row"] for rec in quality_fail_strict]),
        },
        "timeout_count": sum(1 for rec in records if rec["row"].get("timed_out")),
        "recoverable_non_destructive_count": sum(1 for rec in records if rec["embedded"] is not None),
        "recoverable_non_destructive_rate_of_parse_failures": rate(sum(1 for rec in records if rec["embedded"] is not None), len(parse_fail)),
        "f16_strict_rows": sum(1 for rec in records if rec["parse"]["strict_parse"] and "F16" in rec["labels"]),
        "f16_fp_breakdown": {
            "user_reply_fp_suspect": sum(1 for rec in records if "user_reply_fp_suspect" in rec["detail"]),
            "screen_fp_suspect": sum(1 for rec in records if rec["detail"].get("screen_fp_suspect")),
            "punctuation_fp_suspect": sum(1 for rec in records if "punctuation_fp_suspect" in rec["detail"]),
        },
        "note": "Rules/heuristics only; labels F08-F14/F16 are deterministic proxies, not human/LLM-judge ground truth. Format failures are separated from conversation-quality failures.",
    }
    for key, field in [("label_counts_by_method", "method"), ("label_counts_by_mode", "mode"), ("label_counts_by_genre", "genre")]:
        agg = defaultdict(Counter)
        denom = defaultdict(int)
        for rec in records:
            denom[rec[field]] += 1
            for f in rec["labels"]:
                agg[rec[field]][f] += 1
        summary[key] = {k: {"n": denom[k], **{f: {"count": agg[k][f], "rate": rate(agg[k][f], denom[k])} for f in F_LABELS if agg[k][f]}} for k in sorted(denom)}

    # retry improvement from duplicate raw rows (pilot retry-errors)
    raw_rows = C.load_jsonl(C.A7 / "data" / "deepseek_raw.jsonl")
    first_seen = {}; duplicates = []
    for idx, r in enumerate(raw_rows):
        k = (r.get("scenario_id"), r.get("method"))
        if not k[0] or not k[1]:
            continue
        sc = scs.get(k[0])
        if not sc:
            continue
        strict = C.canonical_parse(r, sc["mode"])["strict_parse"]
        if k not in first_seen:
            first_seen[k] = {"row": r, "strict": strict, "idx": idx}
        else:
            prev = first_seen[k]
            duplicates.append({"key": f"{k[0]}|{k[1]}", "first_strict": prev["strict"], "later_strict": strict,
                               "converted_fail_to_success": (not prev["strict"]) and strict,
                               "converted_success_to_fail": prev["strict"] and (not strict),
                               "tokens_first": int((prev["row"].get("tokens") or {}).get("total_accounted") or 0),
                               "tokens_later": int((r.get("tokens") or {}).get("total_accounted") or 0)})
            first_seen[k] = {"row": r, "strict": strict, "idx": idx}
    retry_summary = {
        "duplicate_rows_in_raw": len(raw_rows) - len(first_seen),
        "duplicate_keys": len(duplicates),
        "converted_fail_to_success": sum(1 for d in duplicates if d["converted_fail_to_success"]),
        "converted_success_to_fail": sum(1 for d in duplicates if d["converted_success_to_fail"]),
        "unchanged": sum(1 for d in duplicates if d["first_strict"] == d["later_strict"]),
        "retry_tokens_spent": sum(d["tokens_later"] for d in duplicates),
        "note": "Duplicates are actual pilot retries preserved in deepseek_raw.jsonl; latest row per key is used in evaluation.",
    }
    summary["retry_improvement_pilot_duplicates"] = retry_summary

    # ---------- CSV outputs ----------
    # FAILURE_TAXONOMY.csv: one row per unique (scenario, method) with booleans F01-F17 + tokens + errors
    cols = ["scenario_id", "method", "mode", "genre", "strict_parse", "timed_out", "parse_error", "labels",
            "legacy_reasons", "recoverable_non_destructive", "recommended_action", "tokens_input", "tokens_output",
            "tokens_reasoning", "tokens_total", "wall_ms", "line_count", "user_utterance", "user_type", "priority",
            "legacy_user_reply", "refined_user_reply", "legacy_screen_hit", "refined_screen_hit", "meta_leak",
            "repeat_flag"] + list(F_LABELS.keys())
    tax_rows = []
    rec_rows = []
    for rec in records:
        r = rec["row"]; sc = rec["scenario"]; pars = rec["parse"]; elem = rec["legacy"]; ref = rec["refined"]; ua = rec["user"]
        labels = rec["labels"]
        legacy_reasons = []
        if not pars["strict_parse"]:
            legacy_reasons.append("strict_parse")
        if r.get("timed_out"):
            legacy_reasons.append("timeout")
        if elem.get("repeat_flag"):
            legacy_reasons.append("repetition")
        if elem.get("meta_leak"):
            legacy_reasons.append("meta_leak")
        if sc.get("user_utterance") and not elem.get("user_reply"):
            legacy_reasons.append("user_reply_miss")
        if not elem.get("screen_hit"):
            legacy_reasons.append("screen_grounding_miss")
        if elem.get("incomplete"):
            legacy_reasons.append("incomplete_sentence")
        rec["legacy_reasons"] = legacy_reasons
        # recommendation for failed rows
        action = ""
        if not pars["strict_parse"]:
            if rec["embedded"] is not None:
                action = "client_format_normalize (non-destructive wrapper extraction; report normalized separately from raw strict)"
            elif r.get("timed_out"):
                action = "retry_with_budget_and_compact_format"
            elif "F03" in labels:
                action = "retry_with_leading_schema_and_single_speaker_constraint"
            elif "F05" in labels:
                action = "strip_agent_meta_guards_isolate_agent_prompt"
            elif "F01" in labels or "F15" in labels:
                action = "retry_with_stability_format (NDJSON/pipe) and timeout guard"
            else:
                action = "retry_or_prompt_fix"
        elif any(f in labels for f in ["F08", "F14"]):
            action = "user_priority_arbiter + response prompt retry"
        elif "F09" in labels or "F10" in labels or "F11" in labels or "F12" in labels or "F13" in labels:
            action = "prompt_guard_and_evaluator_review"
        elif "F16" in labels:
            action = "evaluator_review (heuristic false positive suspected; not auto-fixed)"
        if labels or legacy_reasons:
            rec_rows.append({
                "scenario_id": rec["scenario_id"], "method": rec["method"], "mode": rec["mode"], "genre": rec["genre"],
                "labels": "|".join(labels), "parse_error": r.get("parse_error") or "", "timed_out": bool(r.get("timed_out")),
                "recoverable_non_destructive": bool(rec["embedded"] is not None),
                "normalized_success": bool(rec["embedded"] is not None),
                "recommended_action": action or "review",
                "legacy_reasons": "|".join(legacy_reasons),
                "tokens_total": int((r.get("tokens") or {}).get("total_accounted") or 0),
                "wall_ms": r.get("wall_ms"), "note": "heuristic labels; F16 means suspected evaluator false positive, not truth",
            })
        row = {
            "scenario_id": rec["scenario_id"], "method": rec["method"], "mode": rec["mode"], "genre": rec["genre"],
            "strict_parse": pars["strict_parse"], "timed_out": bool(r.get("timed_out")),
            "parse_error": r.get("parse_error") or "", "labels": "|".join(labels),
            "legacy_reasons": "|".join(legacy_reasons), "recoverable_non_destructive": bool(rec["embedded"] is not None),
            "recommended_action": action, "tokens_input": (r.get("tokens") or {}).get("input", 0),
            "tokens_output": (r.get("tokens") or {}).get("output", 0),
            "tokens_reasoning": (r.get("tokens") or {}).get("reasoning", 0),
            "tokens_total": (r.get("tokens") or {}).get("total_accounted", 0),
            "wall_ms": r.get("wall_ms"), "line_count": pars["line_count"],
            "user_utterance": sc.get("user_utterance") or "", "user_type": ua["user_type"] if ua else "",
            "priority": ua["priority"] if ua else "",
            "legacy_user_reply": elem.get("user_reply") if sc.get("user_utterance") else "",
            "refined_user_reply": ua["reply_any"] if ua else "",
            "legacy_screen_hit": elem.get("screen_hit"), "refined_screen_hit": ref["screen_hit_refined"],
            "meta_leak": elem.get("meta_leak"), "repeat_flag": elem.get("repeat_flag"),
        }
        for f in F_LABELS:
            row[f] = f in labels
        tax_rows.append(row)
    with open(ROOT / "FAILURE_TAXONOMY.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(tax_rows)
    rec_cols = ["scenario_id", "method", "mode", "genre", "labels", "parse_error", "timed_out", "recoverable_non_destructive",
                "normalized_success", "recommended_action", "legacy_reasons", "tokens_total", "wall_ms", "note"]
    with open(ROOT / "RECOVERABLE_FAILURES.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rec_cols); w.writeheader(); w.writerows(rec_rows)

    # save detailed JSON without huge raw text
    (OUT / "failure_analysis.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # save example records for report (a few per category)
    examples = {}
    for f in F_LABELS:
        ex = [rec for rec in records if f in rec["labels"]][:3]
        examples[f] = [{"scenario_id": rec["scenario_id"], "method": rec["method"], "mode": rec["mode"],
                        "genre": rec["genre"], "parse_error": rec["row"].get("parse_error"),
                        "raw_text": (rec["row"].get("assistant_text") or "")[:260],
                        "legacy_reasons": rec["legacy_reasons"], "detail": rec["detail"],
                        "user_utterance": rec["scenario"].get("user_utterance")} for rec in ex]
    (OUT / "failure_examples.json").write_text(json.dumps(examples, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A72_FAILURE_ANALYSIS_DONE", json.dumps({"total": total, "strict": len(strict_rows), "strict_rate": summary["strict_parse_rate"],
        "parse_fail": len(parse_fail), "quality_flagged_strict": len(quality_fail_strict),
        "label_counts": summary["label_counts"], "recoverable": summary["recoverable_non_destructive_count"],
        "f16_strict": summary["f16_strict_rows"], "retry": retry_summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
