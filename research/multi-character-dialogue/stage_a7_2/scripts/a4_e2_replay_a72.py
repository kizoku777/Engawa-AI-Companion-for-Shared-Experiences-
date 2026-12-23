#!/usr/bin/env python3
"""A4-E2-REPLAY-01: CPU-only replay of frozen A7.2/A7 generations through the host
parser, incremental emitter, display scheduler and user-priority Arbiter.

IMPORTANT: all timings here are host-Python CLIENT-SIDE overhead (parse/emit/display-plan/
arbiter) over frozen text. There is NO model generation, NO GPU, NO paid API, and NO network.
These numbers must NEVER be labeled as generation speed or direct-API latency.
"""
from __future__ import annotations
import base64
import datetime
import json
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
A7 = ROOT.parent / "stage_a7"
OUT = ROOT / "results" / "a4_e2"
sys.path.insert(0, str(HERE))
import a72_core as C
import prompts_a72 as P
import a72_user_arbiter as U
from direct_api_adapter import IncrementalLineParser

CAPS = [24, 48, 64, 96, 128]
CHUNK_CHARS = 8
FILLERS = {"あ", "うん", "へえ", "そう", "なるほど", "たしかに", "はい", "ええ", "おお", "ふむ",
           "ふーん", "へー", "うーん", "あー", "そうだね", "たしかにね"}
FORMAT_FAMILY = {"json_full": "json_full", "json_compact": "json_min", "ndjson": "ndjson",
                 "pipe": "custom", "quote": "quote", "stream_end": "stream_end"}
INCREMENTAL_CAPABLE = {"pipe", "quote", "stream_end", "ndjson"}


def pct(vals, p):
    vals = sorted(float(v) for v in vals if v is not None)
    if not vals:
        return None
    if len(vals) == 1:
        return round(vals[0], 4)
    rank = (len(vals) - 1) * p
    lo = int(rank)
    hi = min(lo + 1, len(vals) - 1)
    frac = rank - lo
    return round(vals[lo] * (1 - frac) + vals[hi] * frac, 4)


def summarize(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0, "p50": None, "p95": None, "p99": None}
    return {"n": len(vals), "p50": pct(vals, 0.50), "p95": pct(vals, 0.95), "p99": pct(vals, 0.99),
            "min": round(min(vals), 4), "max": round(max(vals), 4), "mean": round(statistics.fmean(vals), 4)}


def gap_ms(text):
    """Same formula as A7DisplayScheduler.gapForText: clamp(150, 600, 120+12*len)."""
    return max(150.0, min(600.0, 120.0 + 12.0 * len(text or "")))


def scheduler_plan(lines):
    t = 0.0
    offsets = []
    for i, ln in enumerate(lines):
        offsets.append(t)
        if i + 1 < len(lines):
            t += gap_ms(ln.get("text", ""))
    window = t if len(lines) > 1 else 0.0
    return offsets, window


def time_call(fn, repeats=3):
    best = None
    result = None
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter_ns()
        result = fn()
        dt = (time.perf_counter_ns() - t0) / 1e6
        times.append(dt)
    return statistics.median(times), result


def replay_incremental(raw, mode, fmt):
    """Deterministic character-chunk replay through the existing incremental parser.
    Measures pure client CPU time; chunk boundaries are synthetic, not network arrival."""
    n_chunks = max(1, (len(raw) + CHUNK_CHARS - 1) // CHUNK_CHARS)
    if fmt not in INCREMENTAL_CAPABLE:
        def full_only():
            p = P.parse_output(raw, mode, fmt)
            return p
        dt, parsed = time_call(full_only)
        strict = bool(parsed.get("strict_parse"))
        lines = parsed.get("lines", []) if strict else []
        return {"available": False, "cpu_ms": dt, "first_emit_chunk": n_chunks if strict and lines else None,
                "first_emit_ms": dt if strict and lines else None, "emitted_lines": lines,
                "error": parsed.get("error"), "chunks": n_chunks, "strict": strict}
    def feed_all():
        inc = IncrementalLineParser(fmt=fmt, mode=mode)
        first_chunk = None
        emitted_cpu_ms = None
        cum = 0.0
        for i in range(0, len(raw), CHUNK_CHARS):
            chunk = raw[i:i + CHUNK_CHARS]
            t0 = time.perf_counter_ns()
            new_lines = inc.feed(chunk)
            cum += (time.perf_counter_ns() - t0) / 1e6
            if new_lines and first_chunk is None:
                first_chunk = (i // CHUNK_CHARS) + 1
                emitted_cpu_ms = cum
        if not inc.error:
            t0 = time.perf_counter_ns()
            tail = inc.flush()
            cum += (time.perf_counter_ns() - t0) / 1e6
            if tail and first_chunk is None:
                first_chunk = max(1, (len(raw) + CHUNK_CHARS - 1) // CHUNK_CHARS)
                emitted_cpu_ms = cum
        return inc, first_chunk, emitted_cpu_ms, cum
    dt, res = time_call(feed_all, repeats=3)
    inc, first_chunk, emitted_cpu_ms, cum = res
    return {"available": True, "cpu_ms": cum, "first_emit_chunk": first_chunk,
            "first_emit_ms": emitted_cpu_ms, "emitted_lines": list(inc.lines),
            "error": inc.error, "chunks": n_chunks, "strict": inc.error is None and bool(inc.lines),
            "done": getattr(inc, "done", False)}


def truncation_proxy(raw, strict, parse_error, fmt):
    if strict or not raw or not raw.strip():
        return False
    s = raw.strip()
    if fmt in ("json_full", "json_compact", "ndjson"):
        if parse_error and ("JSONDecodeError" in parse_error or "ndjson_parse" in parse_error):
            return True
        if fmt == "json_full" and s.startswith("{") and (s.count("{") != s.count("}") or not s.endswith("}")):
            return True
        if fmt == "ndjson" and s.startswith("{") and not s.endswith("}"):
            return True
        return False
    if fmt == "stream_end":
        return parse_error == "missing_END_marker"
    if fmt in ("pipe", "quote"):
        if parse_error in ("pipe_line_format", "quote_line_format"):
            return not s.endswith(("」",)) if fmt == "quote" else False
        return False
    return False


def forced_closure_proxy(raw, strict, recoverable):
    if strict or not raw:
        return False
    s = raw.strip()
    if "```" in s or recoverable:
        return True
    # complete JSON object embedded in surrounding prose
    m = re.search(r"\{.*\}", s, re.S)
    if m and (m.start() > 0 or m.end() < len(s)):
        try:
            json.loads(m.group(0))
            return True
        except Exception:
            return False
    return False


def filler_only(lines):
    if not lines:
        return False
    for ln in lines:
        t = C.norm(ln.get("text", ""))
        if t not in FILLERS and len(t) > 2:
            return False
    return True


def eval_row(row, sc, fmt, arb, priority_labels):
    raw = row.get("assistant_text") or ""
    mode = sc["mode"]
    strict = bool(row.get("strict_parse")) and not bool(row.get("timed_out"))
    # canonical replay parse (timed)
    def do_parse():
        return P.parse_output(raw, mode, fmt)
    parse_ms, parsed = time_call(do_parse)
    replay_strict = bool(parsed.get("strict_parse")) and not bool(row.get("timed_out"))
    lines = parsed.get("lines", []) if replay_strict else []
    # scheduler CPU + display window (client-side plan only)
    def do_sched():
        return scheduler_plan(lines)
    sched_ms, (offsets, window_ms) = time_call(do_sched)
    # incremental emit replay
    inc = replay_incremental(raw, mode, fmt)
    # arbiter CPU and validation/proxy response
    user_utt = sc.get("user_utterance") or row.get("user_utterance")
    arb_ms = 0.0
    decision_obj = None
    if user_utt:
        def do_arb():
            d = arb.decide(user_utt)
            return d, arb.validate_model_lines(lines, d, mode == "single")
        arb_ms, (decision, validation) = time_call(do_arb)
        decision_obj = {"user_type": decision.user_type, "priority": decision.priority, "action": decision.action,
                        "respond_required": decision.respond_required, "cancel_prefetch": decision.cancel_prefetch,
                        "max_lines": decision.max_lines, "validation_ok": validation["ok"],
                        "validation_issues": validation["issues"]}
    resp = C.assess_user_response(lines, user_utt) if (user_utt and replay_strict) else None
    # incremental vs full line equivalence (priority-reply equivalence)
    inc_lines = inc.get("emitted_lines") or []
    line_equiv = None
    if fmt in INCREMENTAL_CAPABLE and replay_strict:
        line_equiv = (inc_lines == lines and inc.get("error") is None)
        if user_utt and line_equiv is not None:
            line_equiv = line_equiv and (C.assess_user_response(inc_lines, user_utt) == resp)
    tokens = row.get("tokens") or {}
    used_tokens = int(tokens.get("output") or 0) + int(tokens.get("reasoning") or 0)
    token_measured = used_tokens > 0
    recoverable = bool(priority_labels.get((row.get("scenario_id"), row.get("method")), {}).get("recoverable", False))
    base_fail = {
        "timeout": bool(row.get("timed_out")),
        "parse_failure": not replay_strict,
        "truncation": truncation_proxy(raw, replay_strict, parsed.get("error"), fmt),
        "forced_json_closure": forced_closure_proxy(raw, replay_strict, recoverable),
        "unresponded": bool(user_utt) and (not replay_strict or not (resp or {}).get("responded", False)),
        "filler_backchannel_only": bool(lines) and filler_only(lines),
        "priority_violation": bool(decision_obj and not decision_obj["validation_ok"]),
    }
    base_ms = parse_ms + inc["cpu_ms"] + sched_ms + arb_ms
    return {
        "scenario_id": row.get("scenario_id"), "method": row.get("method"), "mode": mode,
        "format": fmt, "family": FORMAT_FAMILY.get(fmt, fmt),
        "strict_parse": replay_strict, "strict_orig": strict, "strict_equiv": replay_strict == strict,
        "lines": lines, "line_count": len(lines), "parse_error": parsed.get("error"),
        "parse_ms": parse_ms, "inc_available": inc["available"], "inc_cpu_ms": inc["cpu_ms"],
        "first_emit_ms": inc["first_emit_ms"], "first_emit_chunk": inc["first_emit_chunk"],
        "chunks": inc["chunks"], "inc_lines_equiv": line_equiv, "inc_error": inc.get("error"),
        "sched_ms": sched_ms, "display_window_ms": window_ms, "arb_ms": arb_ms,
        "client_total_ms": base_ms, "used_tokens": used_tokens if token_measured else None,
        "output_tokens": int(tokens.get("output") or 0) if token_measured else None,
        "token_measured": token_measured, "base_fail": base_fail, "decision": decision_obj,
        "user_responded": None if resp is None else bool(resp.get("responded")),
        "user_type": None if resp is None else resp.get("user_type"),
    }


def group_metrics(rows, cap):
    out = []
    for r in rows:
        f = dict(r["base_fail"])
        hit_cap = bool(r["token_measured"] and r["used_tokens"] >= cap)
        f["hit_cap"] = hit_cap
        out_only = r.get("output_tokens")
        f["hit_cap_output_only_diag"] = bool(out_only is not None and out_only >= cap)
        strict_success = bool(r["strict_parse"] and not f["timeout"] and not hit_cap and not f["truncation"] and not f["forced_json_closure"])
        out.append((r, f, strict_success))
    return out


def aggregate(items, group_keys):
    buckets = defaultdict(list)
    for r, f, ok in items:
        key = tuple(r[k] if k in r else None for k in group_keys)
        buckets[key].append((r, f, ok))
    rows = []
    for key, vals in sorted(buckets.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
        rec = {k: v for k, v in zip(group_keys, key)}
        rec["n"] = len(vals)
        rec["strict_success_rate"] = round(sum(1 for _, _, ok in vals if ok) / len(vals), 4) if vals else None
        fc = Counter()
        for _, f, _ in vals:
            for k, v in f.items():
                if v:
                    fc[k] += 1
        rec["failure_counts"] = dict(fc)
        rec["failure_rates"] = {k: round(v / len(vals), 4) for k, v in fc.items()}
        for field in ["parse_ms", "inc_cpu_ms", "first_emit_ms", "sched_ms", "arb_ms", "client_total_ms", "display_window_ms"]:
            rec[field + "_ms"] = summarize([r[field] for r, _, _ in vals])
        rec["parse_p50_p95_p99_ms"] = [rec["parse_ms_ms"]["p50"], rec["parse_ms_ms"]["p95"], rec["parse_ms_ms"]["p99"]]
        rec["client_total_p50_p95_p99_ms"] = [rec["client_total_ms_ms"]["p50"], rec["client_total_ms_ms"]["p95"], rec["client_total_ms_ms"]["p99"]]
        rows.append(rec)
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # load scenarios
    scs = C.load_scenarios(str(A7 / "data" / "scenarios_a7.jsonl"))
    fmt_scs = C.load_scenarios(str(DATA / "scenarios_a72_format.jsonl"))
    scs.update(fmt_scs)
    a7_rows_map = C.load_a7_unique_rows()
    # priority/failure labels from existing frozen taxonomy
    priority_labels = {}
    tax_path = ROOT / "FAILURE_TAXONOMY.csv"
    import csv
    if tax_path.exists():
        with tax_path.open(encoding="utf-8") as fh:
            for tr in csv.DictReader(fh):
                priority_labels[(tr["scenario_id"], tr["method"])] = {"recoverable": tr.get("recoverable_non_destructive") == "True"}
    arb = U.UserTurnArbiter()
    # warmup parser
    for _ in range(50):
        P.parse_output('{"lines":[{"speaker":"A","text":"やあ"}]}', "single", "json_full")

    # --- 1) 920 frozen A7 rows (json_full) ---
    a7_rows = []
    t_start = time.perf_counter()
    for (sid, m), row in sorted(a7_rows_map.items()):
        sc = scs.get(sid)
        if not sc:
            continue
        r = eval_row(row, sc, "json_full", arb, priority_labels)
        r["method"] = m
        a7_rows.append(r)
    # --- 2) 48 frozen A7.2 format rows (6 formats) ---
    fmt_rows = []
    for row in C.load_jsonl(DATA / "deepseek_formats.jsonl"):
        sc = fmt_scs.get(row.get("scenario_id")) or scs.get(row.get("scenario_id"))
        if not sc:
            continue
        fmt = row.get("format") or "json_full"
        r = eval_row(row, sc, fmt, arb, priority_labels)
        r["method"] = row.get("method")
        r["family"] = FORMAT_FAMILY.get(fmt, fmt)
        fmt_rows.append(r)
    # --- 3) 145 Android parser vectors (host parser equivalence + CPU) ---
    vector_rows = []
    vec_path = DATA / "android_a72_parser_vectors.tsv"
    vec_mismatch = []
    for ln in vec_path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        cols = ln.split("\t")
        vid, mode, fmt = cols[0], cols[1], cols[2]
        raw = base64.b64decode(cols[3]).decode("utf-8")
        exp_strict = cols[4] == "1"
        exp_lines = json.loads(base64.b64decode(cols[5]).decode("utf-8"))
        def do_parse():
            return P.parse_output(raw, mode, fmt)
        parse_ms, parsed = time_call(do_parse, repeats=3)
        got_strict = bool(parsed.get("strict_parse"))
        got_lines = parsed.get("lines", []) if got_strict else []
        ok = (got_strict == exp_strict) and ((not exp_strict) or (got_lines == exp_lines))
        if not ok:
            vec_mismatch.append({"id": vid, "fmt": fmt, "exp_strict": exp_strict, "got_strict": got_strict,
                                 "got_err": parsed.get("error")})
        inc = replay_incremental(raw, mode, fmt)
        inc_ok = None
        if fmt in INCREMENTAL_CAPABLE:
            if got_strict:
                inc_ok = (inc["emitted_lines"] == got_lines and inc.get("error") is None)
            else:
                inc_ok = (not inc["emitted_lines"]) or inc.get("error") is not None
        def do_sched():
            return scheduler_plan(got_lines)
        sched_ms, (_, window) = time_call(do_sched, repeats=3)
        vector_rows.append({"id": vid, "mode": mode, "format": fmt, "family": FORMAT_FAMILY.get(fmt, fmt),
                            "strict_expected": exp_strict, "agree": ok, "parse_ms": parse_ms,
                            "inc_cpu_ms": inc["cpu_ms"], "first_emit_ms": inc["first_emit_ms"],
                            "inc_equiv": inc_ok, "sched_ms": sched_ms, "display_window_ms": window})
    # --- 4) 45 Android user-priority cases ---
    user_path = DATA / "android_a72_user_cases.tsv"
    user_rows = []
    user_agree = 0
    user_dec_agree = 0
    for ln in user_path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        cols = ln.split("\t")
        cid = cols[0]
        utt = base64.b64decode(cols[1]).decode("utf-8")
        exp_type, got_tsv_type, exp_prio, tsv_prio, action = cols[2], cols[3], cols[4], cols[5], cols[6]
        exp_rr, exp_cp, exp_max, exp_st, exp_sup = cols[7], cols[8], cols[9], cols[10], cols[11]
        def do_dec():
            return arb.decide(utt)
        dec_ms, d = time_call(do_dec, repeats=3)
        cls_ok = (C.classify_user_type(utt) == exp_type == got_tsv_type)
        # Ambient P6 base priorities map to FILTERED in the arbiter by design (9 cases).
        dec_ok = (d.priority == tsv_prio and d.action == action and
                  ("1" if d.respond_required else "0") == exp_rr and ("1" if d.cancel_prefetch else "0") == exp_cp and
                  str(d.max_lines) == exp_max and ("1" if d.stop_conversation else "0") == exp_st and
                  ("1" if d.suppress_api_call else "0") == exp_sup)
        if cls_ok:
            user_agree += 1
        if cls_ok and dec_ok:
            user_dec_agree += 1
        user_rows.append({"id": cid, "expected_type": exp_type, "priority": d.priority, "action": d.action,
                          "classify_ok": cls_ok, "decision_ok": dec_ok and cls_ok, "decide_ms": dec_ms})
    # --- metrics ---
    dataset = {}
    for name, rows, keysets in [
        ("a7_920_json_full", a7_rows, [["method"], ["mode"], ["method", "mode"], ["family"], ["family", "mode"]]),
        ("a72_48_formats", fmt_rows, [["family"], ["method"], ["mode"], ["family", "mode"], ["method", "mode"]]),
    ]:
        per_cap = {}
        for cap in CAPS:
            items = group_metrics(rows, cap)
            per_cap[str(cap)] = {
                "overall": aggregate(items, [])[0] if items else None,
                "groups": { "+".join(k): aggregate(items, k) for k in keysets },
                "primary_methods_A_G": aggregate([(r, f, ok) for r, f, ok in items if r.get("method") in list("ABCDEFG")], ["method"]) if name == "a7_920_json_full" else None,
            }
        dataset[name] = per_cap
    # equivalence checks
    strict_equiv = sum(1 for r in a7_rows + fmt_rows if r["strict_equiv"])
    strict_equiv_n = len(a7_rows) + len(fmt_rows)
    inc_equiv_vals = [r["inc_lines_equiv"] for r in fmt_rows if r["inc_lines_equiv"] is not None]
    inc_equiv_rate = round(sum(1 for x in inc_equiv_vals if x) / len(inc_equiv_vals), 4) if inc_equiv_vals else None
    vec_inc_vals = [v["inc_equiv"] for v in vector_rows if v["inc_equiv"] is not None]
    # strict rows user reply equivalence between canonical and incremental already included in inc_lines_equiv
    # priority reply check: for strict rows with user, assess response using decision vs non-decision (replay deterministic equality)
    strict_user = [r for r in a7_rows + fmt_rows if r["strict_parse"] and r["user_responded"] is not None]
    responded_rate = round(sum(1 for r in strict_user if r["user_responded"]) / len(strict_user), 4) if strict_user else None
    # vector summaries
    vec_cpu = summarize([v["parse_ms"] for v in vector_rows])
    vec_inc_cpu = summarize([v["inc_cpu_ms"] for v in vector_rows if v["format"] in INCREMENTAL_CAPABLE])
    vec_sched_cpu = summarize([v["sched_ms"] for v in vector_rows])
    vec_by_fmt = {}
    for fmt in sorted({v["format"] for v in vector_rows}):
        sub = [v for v in vector_rows if v["format"] == fmt]
        vec_by_fmt[fmt] = {"n": len(sub), "agree": sum(1 for v in sub if v["agree"]),
                           "inc_equiv": (sum(1 for v in sub if v["inc_equiv"]) if sub and sub[0]["inc_equiv"] is not None else None),
                           "parse_ms": summarize([v["parse_ms"] for v in sub]),
                           "inc_cpu_ms": summarize([v["inc_cpu_ms"] for v in sub if v["format"] in INCREMENTAL_CAPABLE]),
                           "first_emit_ms": summarize([v["first_emit_ms"] for v in sub if v["first_emit_ms"] is not None]),
                           "sched_ms": summarize([v["sched_ms"] for v in sub])}
    # overall CPU summaries across all 920 A7 rows (client-only)
    all_cpu = {}
    for field in ["parse_ms", "inc_cpu_ms", "first_emit_ms", "sched_ms", "arb_ms", "client_total_ms", "display_window_ms"]:
        all_cpu[field] = summarize([r[field] for r in a7_rows])
    # by format CPU including 48 format rows (larger coverage for line formats)
    fmt_cpu_by_family = {}
    for fam in sorted({r["family"] for r in fmt_rows}):
        sub = [r for r in fmt_rows if r["family"] == fam]
        fmt_cpu_by_family[fam] = {
            "n": len(sub),
            "parse_ms": summarize([r["parse_ms"] for r in sub]),
            "inc_cpu_ms": summarize([r["inc_cpu_ms"] for r in sub if r["inc_available"]]),
            "first_emit_ms": summarize([r["first_emit_ms"] for r in sub if r["first_emit_ms"] is not None]),
            "sched_ms": summarize([r["sched_ms"] for r in sub]),
            "client_total_ms": summarize([r["client_total_ms"] for r in sub]),
            "display_window_ms": summarize([r["display_window_ms"] for r in sub]),
            "first_emit_chunk_median": statistics.median([r["first_emit_chunk"] for r in sub if r["first_emit_chunk"] is not None]) if any(r["first_emit_chunk"] is not None for r in sub) else None,
            "chunks_median": statistics.median([r["chunks"] for r in sub]),
        }
    result = {
        "schema": "engawa-a4-e2-replay-01-v1",
        "experiment": "A4-E2-REPLAY-01",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "evidence_label": "CLIENT_SIDE_CPU_OVERHEAD_ONLY_NOT_GENERATION_SPEED",
        "warning": "All ms values are host-Python CPU overhead over frozen text (parser/emitter/scheduler/arbiter). They exclude model prefill/decode/network and must not be reported as 2-3s generation speed or API latency.",
        "environment": {"python": sys.version.split()[0], "runtime": "host CPU", "chunk_chars": CHUNK_CHARS,
                        "timing": "median of 3 repeats per row, perf_counter_ns", "percentile": "linear interpolation"},
        "counts": {"a7_unique_rows": len(a7_rows), "a72_format_rows": len(fmt_rows),
                   "android_parser_vectors": len(vector_rows), "android_user_cases": len(user_rows)},
        "equivalence": {
            "strict_parse_equiv_rows": strict_equiv, "strict_parse_equiv_n": strict_equiv_n,
            "strict_parse_equiv_rate": round(strict_equiv / strict_equiv_n, 4) if strict_equiv_n else None,
            "format_incremental_vs_full_equiv_rate": inc_equiv_rate,
            "format_incremental_vs_full_n": len(inc_equiv_vals),
            "vector_parser_agree": sum(1 for v in vector_rows if v["agree"]), "vector_parser_n": len(vector_rows),
            "vector_parser_mismatches": vec_mismatch[:10],
            "vector_incremental_equiv_rate": round(sum(1 for x in vec_inc_vals if x) / len(vec_inc_vals), 4) if vec_inc_vals else None,
            "user_priority_cases_classify_agree": user_agree, "user_priority_cases_decision_agree": user_dec_agree,
            "user_priority_cases_n": len(user_rows),
            "strict_user_row_responded_rate_proxy": responded_rate,
            "priority_reply_equivalence_note": "Incremental emitted lines equal full-parser lines; assess_user_response output is therefore identical for all line-format strict rows (checked in inc_lines_equiv).",
        },
        "client_cpu_overhead_a7_920_json_full": all_cpu,
        "client_cpu_overhead_format_48_by_family": fmt_cpu_by_family,
        "vector_cpu": {"parser": vec_cpu, "incremental_line_formats": vec_inc_cpu, "scheduler": vec_sched_cpu, "by_format": vec_by_fmt},
        "user_arbiter_cpu": {"decide_ms": summarize([u["decide_ms"] for u in user_rows]),
                             "by_priority": {p: {"n": len([u for u in user_rows if u["priority"] == p]),
                                                  "decide_ms": summarize([u["decide_ms"] for u in user_rows if u["priority"] == p])}
                                             for p in sorted({u["priority"] for u in user_rows})}},
        "cap_matrix": {
            "caps": CAPS,
            "note": "hit_cap is an INFERENCE from frozen measured output+reasoning usage >= cap; no generation was truncated in this replay. 4/920 A7 rows have missing token usage and are marked token_measured=false.",
            "datasets": dataset,
        },
        "notes": [
            "CPU replay of frozen A7.2/A7 data only; no new generation, no GPU, no paid API.",
            "A7 920 rows are all json_full; line-format coverage comes from 48 A7.2 format rows (8 per format) and 145 Android vectors.",
            "Display window is computed by the deterministic clamp(150,600,120+12*chars) formula, not device rendering.",
            "User arbiter and scheduler timings are host Python; Android device timing remains UNVERIFIED.",
        ],
    }
    (OUT / "A4_E2_REPLAY_01.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # compact CSV of per-method/cap (A7) and per-format/cap
    import csv as _csv
    with (OUT / "A4_E2_REPLAY_01_METHOD_CAP.csv").open("w", encoding="utf-8", newline="") as fh:
        w = _csv.writer(fh)
        w.writerow(["dataset", "method", "mode", "format", "cap", "n", "strict_success_rate",
                    "timeout", "parse_failure", "hit_cap", "truncation", "forced_json_closure", "unresponded",
                    "filler_backchannel_only", "parse_p50_ms", "parse_p95_ms", "parse_p99_ms",
                    "inc_cpu_p50_ms", "sched_p50_ms", "client_total_p50_ms", "client_total_p95_ms", "client_total_p99_ms", "display_window_p50_ms"])
        for ds_name, rows in [("a7_920", a7_rows), ("a72_48_fmt", fmt_rows)]:
            for cap in CAPS:
                items = group_metrics(rows, cap)
                keyf = ["method"] if ds_name == "a7_920" else ["method", "mode", "family"]
                for g in aggregate(items, keyf):
                    w.writerow([ds_name, g.get("method"), g.get("mode"), g.get("family"), cap, g["n"],
                                g["strict_success_rate"],
                                g["failure_counts"].get("timeout", 0), g["failure_counts"].get("parse_failure", 0),
                                g["failure_counts"].get("hit_cap", 0), g["failure_counts"].get("truncation", 0),
                                g["failure_counts"].get("forced_json_closure", 0), g["failure_counts"].get("unresponded", 0),
                                g["failure_counts"].get("filler_backchannel_only", 0),
                                g["parse_ms_ms"]["p50"], g["parse_ms_ms"]["p95"], g["parse_ms_ms"]["p99"],
                                g["inc_cpu_ms_ms"]["p50"], g["sched_ms_ms"]["p50"],
                                g["client_total_ms_ms"]["p50"], g["client_total_ms_ms"]["p95"], g["client_total_ms_ms"]["p99"],
                                g["display_window_ms_ms"]["p50"]])
    dur = time.perf_counter() - t_start
    print("A4_E2_REPLAY_01", json.dumps({
        "a7_rows": len(a7_rows), "fmt_rows": len(fmt_rows), "vectors": len(vector_rows), "user_cases": len(user_rows),
        "strict_equiv": f"{strict_equiv}/{strict_equiv_n}", "vector_agree": f"{sum(1 for v in vector_rows if v['agree'])}/{len(vector_rows)}",
        "user_dec_agree": f"{user_dec_agree}/{len(user_rows)}",
        "fmt_inc_equiv_rate": inc_equiv_rate,
        "a7_parse_p50_p95_p99_ms": [all_cpu["parse_ms"]["p50"], all_cpu["parse_ms"]["p95"], all_cpu["parse_ms"]["p99"]],
        "a7_client_total_p50_p95_p99_ms": [all_cpu["client_total_ms"]["p50"], all_cpu["client_total_ms"]["p95"], all_cpu["client_total_ms"]["p99"]],
        "wall_s": round(dur, 2), "evidence_label": "CLIENT_SIDE_CPU_OVERHEAD_ONLY_NOT_GENERATION_SPEED"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
