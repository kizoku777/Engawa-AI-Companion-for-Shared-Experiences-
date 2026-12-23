#!/usr/bin/env python3
"""G19-R9 verification: rerun adapter/regression suites and measure repair metrics.

Deterministic CPU-only, mock transports/temp ledgers only. No network, no paid API,
no model generation, no GPU. Does not edit canonical ledgers.
"""
from __future__ import annotations
import inspect
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCRIPTS = ROOT / "scripts"
TESTS = ROOT / "tests"
sys.path.insert(0, str(SCRIPTS))
import direct_api_adapter as D
import prompts_a72 as P
import a72_core as C


def run_suite(pattern):
    loader = unittest.TestLoader()
    suite = loader.discover(str(TESTS), pattern=pattern, top_level_dir=str(TESTS))
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    return {"tests_run": result.testsRun, "failures": len(result.failures),
            "errors": len(result.errors), "skipped": len(result.skipped),
            "passed": result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
            "success": result.wasSuccessful()}


def read_ledger(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def fake_sse(chunks, usage=None, finish="stop"):
    lines = []
    for c in chunks:
        lines.append("data: " + json.dumps({"choices": [{"delta": {"content": c}, "finish_reason": None}]}, ensure_ascii=False))
    if usage is not None:
        lines.append("data: " + json.dumps({"choices": [], "usage": usage}))
    if finish is not None:
        lines.append("data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": finish}]}))
    lines.append("data: [DONE]")
    return lines


def main():
    pricing = D.load_pricing()
    all_hit = {"input_tokens": 1_000_000, "cache_hit_input_tokens": 1_000_000,
               "cache_miss_input_tokens": 0, "output_tokens": 0}
    norm = D.normalize_usage({"prompt_tokens": 1_000_000, "prompt_cache_hit_tokens": 1_000_000,
                              "prompt_cache_miss_tokens": 0, "completion_tokens": 0})
    guard_case = {}
    with tempfile.TemporaryDirectory() as td:
        g = D.BudgetGuard(max_calls=5, jpy_allocated=10.0, ledger_path=str(Path(td) / "ledger.jsonl"))
        raised = None
        try:
            g.record(all_hit, peak=False)
        except Exception as e:  # noqa: BLE001
            raised = type(e).__name__
        guard_case = {"jpy_allocated": 10.0, "max_usd": round(g.max_usd, 9),
                      "cost_usd_after_all_hit": round(g.usd_spent_estimate, 9),
                      "raised_exception": raised, "calls": g.calls}

    # R8-F2: max_calls=1 caps 5 attempts for every response kind.
    usage = {"prompt_tokens": 1000, "prompt_cache_hit_tokens": 800,
             "prompt_cache_miss_tokens": 200, "completion_tokens": 30}
    cap_cases = {}
    for kind in ("with_usage", "finish_no_usage", "empty_stream", "api_error", "timeout"):
        transport_calls = {"n": 0}

        def transport(payload, headers, timeout, t0, _kind=kind):
            transport_calls["n"] += 1
            if _kind == "with_usage":
                return fake_sse(["A|やあ\n"], usage)
            if _kind == "finish_no_usage":
                return fake_sse(["A|やあ\n"], None)
            if _kind == "empty_stream":
                return iter([])
            if _kind == "api_error":
                return iter(["data: " + json.dumps({"error": {"message": "rate limited"}})])
            raise TimeoutError("simulated")

        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "ledger.jsonl"
            g = D.BudgetGuard(max_calls=1, jpy_allocated=10.0, ledger_path=str(ledger))
            ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="k", transport=transport,
                                         ledger_path=str(ledger))
            statuses = []
            blocked = 0
            for _ in range(5):
                try:
                    statuses.append(ad.stream_chat("prompt", fmt="pipe").status)
                except D.BudgetExceeded:
                    blocked += 1
            entries = read_ledger(ledger)
            ends = [e for e in entries if e["event"] == "attempt_end"]
            cap_cases[kind] = {
                "transport_calls": transport_calls["n"], "guard_calls": g.calls,
                "statuses": statuses, "blocked_attempts": blocked,
                "attempt_start_entries": len([e for e in entries if e["event"] == "attempt_start"]),
                "attempt_end_entries": len(ends),
                "recorded_outcomes": [e.get("outcome") for e in ends],
            }

    # R8-F3/F4: strict parity on committed format rows + synthetic probes.
    rows = C.load_jsonl(ROOT / "data" / "deepseek_formats.jsonl")
    line_rows = 0
    strict_success = 0
    exact_success = 0
    exact_error = 0
    chunked_exact = 0
    for r in rows:
        fmt = P.FORMAT_PARSE.get(r.get("method"))
        if fmt not in ("ndjson", "pipe", "quote", "stream_end"):
            continue
        line_rows += 1
        text = r.get("assistant_text", "")
        strict = P.parse_output(text, r["mode"], fmt)
        inc = D.IncrementalLineParser(fmt=fmt, mode=r["mode"])
        inc.feed(text); inc.finish()
        if strict["strict_parse"]:
            strict_success += 1
            if strict["lines"] == inc.lines and inc.error is None:
                exact_success += 1
        if strict["error"] == inc.error:
            exact_error += 1
        inc2 = D.IncrementalLineParser(fmt=fmt, mode=r["mode"])
        for i in range(0, len(text), 4):
            inc2.feed(text[i:i + 4])
        inc2.finish()
        if strict["error"] == inc2.error and strict["lines"] == inc2.lines:
            chunked_exact += 1

    eof_cases = {}
    for fmt, text, exp_n in [
        ("pipe", "A|こんにちは\nB|元気？", 2),
        ("quote", "A「やあ」\nB「元気？」", 2),
        ("ndjson", '{"s":"A","t":"やあ"}\n{"s":"B","t":"元気？"}', 2),
        ("stream_end", "A|こんにちは\nB|元気？\nEND", 2),
    ]:
        inc = D.IncrementalLineParser(fmt=fmt, mode="duo")
        inc.feed(text); inc.finish()
        eof_cases[fmt] = {"lines_finalized": len(inc.lines), "expected": exp_n,
                          "error": inc.error, "done": inc.done}

    post_end_variants = []
    text_post = "A|こんにちは\nEND\nB|元気？\n"
    for chunks in ([text_post], ["A|こんにちは\nEND\n", "B|元気？\n"], list(text_post)):
        inc = D.IncrementalLineParser(fmt="stream_end", mode="duo")
        for c in chunks:
            inc.feed(c)
        inc.finish()
        post_end_variants.append({"error": inc.error, "lines": inc.lines, "done": inc.done})

    ndjson_probe = {}
    for text in ('{"s":"A","t":"やあ","extra":1}', '{"s":"A","t":123}'):
        inc = D.IncrementalLineParser(fmt="ndjson", mode="duo")
        inc.feed(text); inc.finish()
        ndjson_probe[text] = {"error": inc.error, "lines": inc.lines,
                              "strict_error": P.parse_output(text, "duo", "ndjson")["error"]}

    # R8-F5: gate/docs agreement + kill-switch semantics.
    params = list(inspect.signature(D.DeepSeekDirectAdapter.__init__).parameters)
    src = Path(D.__file__).read_text(encoding="utf-8")
    plan = (ROOT / "DIRECT_API_APPROVAL_PLAN.md").read_text(encoding="utf-8")
    gate = {
        "constructor_params": params,
        "has_dry_run": "dry_run" in params,
        "has_allow_paid": "allow_paid" in params,
        "allow_paid_in_adapter_source": "allow_paid" in src,
        "allow_paid_in_plan": "allow_paid" in plan,
        "plan_mentions_dry_run_false": "dry_run=False" in plan,
        "plan_mentions_pre_call": "pre-call" in plan,
        "plan_mentions_in_flight": "in-flight" in plan,
    }

    adapter_suite = run_suite("test_a72_direct_api_adapter.py")
    regression_suite = run_suite("test_g19_direct_api_adapter_regression.py")
    arbiter_suite = run_suite("test_a72_user_arbiter.py")
    full_suite = run_suite("test_*.py")

    out = {
        "schema": "engawa-g19-a72-direct-api-adapter-repair-v1",
        "experiments": ["G19-R9-DIRECT-API-ADAPTER-REPAIR-001", "G19-R9-DIRECT-API-REGRESSION-002"],
        "goal_id": "G19",
        "g19_status": "RESEARCHING",
        "achieved_claim": False,
        "model": "opencode-go/deepseek-v4.1-flash",
        "budget_flags": {
            "paid_api_calls": 0, "paid_api_usd": 0.0, "network_calls": 0,
            "model_generations": 0, "gpu_cu": 0.0, "gpu_session": "NONE",
        },
        "test_results": {
            "adapter_existing_suite": adapter_suite,
            "g19_regression_suite": regression_suite,
            "user_arbiter_suite": arbiter_suite,
            "full_stage_a7_2_suite": full_suite,
        },
        "r8_f1_cost": {
            "all_hit_offpeak_usd": D.compute_cost_usd(all_hit, pricing, peak=False),
            "all_hit_peak_usd": D.compute_cost_usd(all_hit, pricing, peak=True),
            "normalized_all_hit_miss_tokens": norm["cache_miss_input_tokens"],
            "normalized_all_hit_offpeak_usd": D.compute_cost_usd(norm, pricing, peak=False),
            "jpy10_guard": guard_case,
        },
        "r8_f2_attempt_cap": cap_cases,
        "r8_f3_f4_incremental_parity": {
            "committed_format_rows": len(rows), "line_format_rows": line_rows,
            "strict_success_line_rows": strict_success,
            "exact_lines_match_strict_success": exact_success,
            "exact_error_match_all_line_rows": exact_error,
            "chunked_4char_exact_match_all_line_rows": chunked_exact,
            "eof_finalization_cases": eof_cases,
            "post_end_chunk_variants": post_end_variants,
            "ndjson_schema_probes": ndjson_probe,
        },
        "r8_f5_gate_docs": gate,
        "note": ("CPU-only mock-transport regression repair of R8-F1..F5; no paid direct API, "
                 "no network, no model generation, no GPU; canonical ledgers untouched."),
    }
    out_path = ROOT / "results" / "g19_direct_api_adapter_repair.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("G19_R9_REPAIR_VERIFY", json.dumps({
        "adapter_suite": adapter_suite["passed"], "regression_suite": regression_suite["passed"],
        "full_suite": full_suite["passed"], "full_tests": full_suite["tests_run"],
        "full_success": full_suite["success"], "line_rows_exact_error": exact_error,
        "line_rows": line_rows, "all_hit_offpeak": out["r8_f1_cost"]["all_hit_offpeak_usd"],
        "paid_api_calls": 0, "gpu_cu": 0.0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
