#!/usr/bin/env python3
"""A4-E2-MOCK-02: exercise direct_api_adapter.py against a LOCAL mock SSE server only.

All outputs are MOCK_ONLY_NOT_LIVE_EVIDENCE. No external network, no real DeepSeek API,
no paid calls. Validates request-start, TTFT, first-complete-utterance, full-generation,
usage/cache/cost accounting, timeout, kill-switch and budget guards.
"""
from __future__ import annotations
import datetime
import http.server
import json
import socketserver
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "results" / "a4_e2"
sys.path.insert(0, str(HERE))
import direct_api_adapter as D

USAGE_NORMAL = {"prompt_tokens": 1200, "prompt_cache_hit_tokens": 800, "prompt_cache_miss_tokens": 400,
                "completion_tokens": 30, "completion_tokens_details": {"reasoning_tokens": 10}}
USAGE_HUGE = {"prompt_tokens": 1000, "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 1000,
              "completion_tokens": 10000000}


class MockState:
    def __init__(self):
        self.scenario = "normal_pipe"
        self.requests = []
        self.lock = threading.Lock()


class MockHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    state: MockState = None

    def log_message(self, fmt, *args):
        pass

    def _sse(self, obj):
        return ("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8")

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            payload = {}
        arrival = time.time() * 1000.0
        with self.state.lock:
            sc = self.state.scenario
            self.state.requests.append({"arrival_epoch_ms": round(arrival, 3), "path": self.path,
                                        "model": payload.get("model"), "stream": payload.get("stream"),
                                        "max_tokens": payload.get("max_tokens")})
        if sc == "api_error":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(self._sse({"error": {"message": "mock rate limited"}}))
            self.wfile.flush()
            self.close_connection = True
            return
        if sc == "http_500":
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "16")
            self.end_headers()
            self.wfile.write(b'{"error":"mock"}')
            self.close_connection = True
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.flush()
        if sc == "normal_pipe":
            chunks = ["A|やあ\n", "B|どう", "も\n"]
            delay = 0.02
            usage = USAGE_NORMAL
        elif sc == "normal_ndjson":
            chunks = ['{"s":"A","t":"やあ"}\n', '{"s":"B","t":"どうも"}\n']
            delay = 0.02
            usage = USAGE_NORMAL
        elif sc == "slow_timeout":
            chunks = ["A|やあ\n", "B|どうも\n"]
            delay = 0.6
            usage = USAGE_NORMAL
        elif sc == "slow_after_first":
            chunks = ["A|やあ\n", "B|どうも\n"]
            delay = 0.02
            usage = USAGE_NORMAL
        elif sc == "budget_huge":
            chunks = ["A|やあ\n"]
            delay = 0.01
            usage = USAGE_HUGE
        else:
            chunks = ["A|やあ\n"]
            delay = 0.01
            usage = USAGE_NORMAL
        try:
            for i, c in enumerate(chunks):
                if sc == "slow_after_first" and i == 1:
                    time.sleep(0.6)
                else:
                    time.sleep(delay)
                ev = {"choices": [{"delta": {"content": c}, "finish_reason": None}]}
                self.wfile.write(self._sse(ev))
                self.wfile.flush()
            time.sleep(0.005)
            self.wfile.write(self._sse({"choices": [{"delta": {}, "finish_reason": "stop"}]}))
            self.wfile.write(self._sse({"choices": [], "usage": usage}))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except Exception:
            pass
        self.close_connection = True


class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_mock_server():
    state = MockState()
    handler = type("BoundMockHandler", (MockHandler,), {"state": state})
    srv = ThreadedServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, state, f"http://127.0.0.1:{port}"


def run_all():
    OUT.mkdir(parents=True, exist_ok=True)
    srv, state, base_url = start_mock_server()
    cases = []
    paid_calls = 0
    try:
        with tempfile.TemporaryDirectory() as td:
            # 1) normal pipe
            state.scenario = "normal_pipe"
            g = D.BudgetGuard(max_calls=5, jpy_allocated=10.0, ledger_path=str(Path(td) / "ledger_pipe.jsonl"))
            ad = D.DeepSeekDirectAdapter(g, dry_run=False, api_key="mock-key", base_url=base_url, ledger_path=str(Path(td) / "ledger_pipe.jsonl"))
            n_before = len(state.requests)
            res = ad.stream_chat("prompt mock pipe", fmt="pipe", timeout_s=2.0)
            req = state.requests[-1] if len(state.requests) > n_before else None
            expected_cost = D.compute_cost_usd(D.normalize_usage(USAGE_NORMAL), g.pricing, peak=False)
            checks = {
                "status_ok": res.status == "ok",
                "lines": [(x["speaker"], x["text"]) for x in res.utterance_lines] == [("A", "やあ"), ("B", "どうも")],
                "ttft_lt_first_utt": res.ttft_ms is not None and res.first_complete_utterance_ms is not None and res.ttft_ms <= res.first_complete_utterance_ms,
                "first_utt_lt_full": res.first_complete_utterance_ms is not None and res.full_ms is not None and res.first_complete_utterance_ms <= res.full_ms,
                "timings_positive": all(x is not None and x >= 0 for x in [res.ttft_ms, res.first_complete_utterance_ms, res.full_ms, res.response_headers_ms]),
                "request_start_before_server_arrival": bool(req and res.request_start_epoch_ms is not None and req["arrival_epoch_ms"] + 1.0 >= res.request_start_epoch_ms),
                "request_start_to_server_ms_plausible": bool(req and 0 <= (req["arrival_epoch_ms"] - res.request_start_epoch_ms) < 1000),
                "usage_cache": res.usage.get("cache_hit_input_tokens") == 800 and res.usage.get("cache_miss_input_tokens") == 400 and res.usage.get("output_tokens") == 20 and res.usage.get("reasoning_tokens") == 10,
                "guard_recorded": g.calls == 1 and abs(g.usd_spent_estimate - expected_cost) < 1e-12,
                "ledger_written": (Path(td) / "ledger_pipe.jsonl").exists(),
                "request_start_utc": bool(res.request_start_utc),
            }
            cases.append({"case": "normal_pipe", "scenario": state.scenario, "checks": checks, "all_ok": all(checks.values()),
                          "result": {"status": res.status, "ttft_ms": res.ttft_ms, "first_complete_utterance_ms": res.first_complete_utterance_ms,
                                     "full_ms": res.full_ms, "response_headers_ms": res.response_headers_ms,
                                     "request_start_epoch_ms": res.request_start_epoch_ms,
                                     "server_arrival_epoch_ms": req["arrival_epoch_ms"] if req else None,
                                     "request_start_to_server_ms": round(req["arrival_epoch_ms"] - res.request_start_epoch_ms, 3) if req else None,
                                     "utterance_lines": res.utterance_lines,
                                     "usage": {k: v for k, v in res.usage.items() if k != "raw"},
                                     "cost_usd_estimate": round(g.usd_spent_estimate, 10),
                                     "cost_jpy_estimate_at_150": round(g.usd_spent_estimate * 150.0, 6),
                                     "guard_calls": g.calls},
                          "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 2) normal ndjson
            state.scenario = "normal_ndjson"
            g2 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
            ad2 = D.DeepSeekDirectAdapter(g2, dry_run=False, api_key="mock-key", base_url=base_url)
            res2 = ad2.stream_chat("prompt mock ndjson", fmt="ndjson", timeout_s=2.0)
            checks2 = {"status_ok": res2.status == "ok",
                       "lines": [(x["speaker"], x["text"]) for x in res2.utterance_lines] == [("A", "やあ"), ("B", "どうも")],
                       "ttft_le_utt_le_full": res2.ttft_ms <= res2.first_complete_utterance_ms <= res2.full_ms,
                       "guard_calls": g2.calls == 1}
            cases.append({"case": "normal_ndjson", "checks": checks2, "all_ok": all(checks2.values()),
                          "result": {"status": res2.status, "ttft_ms": res2.ttft_ms, "first_complete_utterance_ms": res2.first_complete_utterance_ms,
                                     "full_ms": res2.full_ms, "utterance_lines": res2.utterance_lines},
                          "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 3) slow timeout before first token (headers wait)
            state.scenario = "slow_timeout"
            g3 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
            ad3 = D.DeepSeekDirectAdapter(g3, dry_run=False, api_key="mock-key", base_url=base_url)
            res3 = ad3.stream_chat("prompt mock timeout", fmt="pipe", timeout_s=0.15)
            checks3 = {"status_timeout": res3.status == "timeout", "error_timeout": res3.error == "timeout",
                       "within_deadline_grace": res3.full_ms is not None and res3.full_ms < 2000,
                       "no_usage_recorded": g3.calls == 0}
            cases.append({"case": "slow_timeout", "checks": checks3, "all_ok": all(checks3.values()),
                          "result": {"status": res3.status, "error": res3.error, "full_ms": res3.full_ms, "guard_calls": g3.calls},
                          "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 4) slow timeout after first utterance (overall deadline)
            state.scenario = "slow_after_first"
            g4 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
            ad4 = D.DeepSeekDirectAdapter(g4, dry_run=False, api_key="mock-key", base_url=base_url)
            res4 = ad4.stream_chat("prompt mock timeout after first", fmt="pipe", timeout_s=0.2)
            checks4 = {"status_timeout": res4.status == "timeout", "error_timeout": res4.error == "timeout",
                       "first_utt_observed": res4.first_complete_utterance_ms is not None,
                       "within_deadline_grace": res4.full_ms is not None and res4.full_ms < 3000,
                       "no_usage_recorded": g4.calls == 0}
            cases.append({"case": "slow_after_first", "checks": checks4, "all_ok": all(checks4.values()),
                          "result": {"status": res4.status, "error": res4.error, "ttft_ms": res4.ttft_ms,
                                     "first_complete_utterance_ms": res4.first_complete_utterance_ms,
                                     "full_ms": res4.full_ms, "utterance_lines": res4.utterance_lines, "guard_calls": g4.calls},
                          "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 5) api_error SSE
            state.scenario = "api_error"
            g5 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
            ad5 = D.DeepSeekDirectAdapter(g5, dry_run=False, api_key="mock-key", base_url=base_url)
            res5 = ad5.stream_chat("prompt mock api error", fmt="pipe", timeout_s=2.0)
            checks5 = {"status_api_error": res5.status == "api_error", "error_present": bool(res5.error), "guard_calls_0": g5.calls == 0}
            cases.append({"case": "api_error_sse", "checks": checks5, "all_ok": all(checks5.values()),
                          "result": {"status": res5.status, "error": res5.error, "full_ms": res5.full_ms}, "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 6) http_500
            state.scenario = "http_500"
            g6 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
            ad6 = D.DeepSeekDirectAdapter(g6, dry_run=False, api_key="mock-key", base_url=base_url)
            res6 = ad6.stream_chat("prompt mock http 500", fmt="pipe", timeout_s=2.0)
            checks6 = {"status_api_error": res6.status == "api_error", "http_500_in_error": "http_error:500" in (res6.error or ""), "guard_calls_0": g6.calls == 0}
            cases.append({"case": "http_500", "checks": checks6, "all_ok": all(checks6.values()),
                          "result": {"status": res6.status, "error": res6.error, "full_ms": res6.full_ms}, "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 7) kill switch before network
            kill = Path(td) / "STOP"
            kill.write_text("stop", encoding="utf-8")
            state.scenario = "normal_pipe"
            g7 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0, kill_switch_path=str(kill))
            ad7 = D.DeepSeekDirectAdapter(g7, dry_run=False, api_key="mock-key", base_url=base_url)
            n_before = len(state.requests)
            killed = False
            try:
                ad7.stream_chat("prompt kill", fmt="pipe", timeout_s=2.0)
            except D.BudgetExceeded as e:
                killed = "kill_switch" in str(e)
            checks7 = {"raised_budget_exceeded": killed, "no_network_request": len(state.requests) == n_before, "guard_calls_0": g7.calls == 0}
            cases.append({"case": "kill_switch", "checks": checks7, "all_ok": all(checks7.values()),
                          "result": {"killed": killed, "requests_added": len(state.requests) - n_before, "guard_calls": g7.calls},
                          "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 8) budget guard exceeded after a call (huge usage)
            state.scenario = "budget_huge"
            g8 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0, ledger_path=str(Path(td) / "ledger_huge.jsonl"))
            ad8 = D.DeepSeekDirectAdapter(g8, dry_run=False, api_key="mock-key", base_url=base_url, ledger_path=str(Path(td) / "ledger_huge.jsonl"))
            raised8 = None
            try:
                ad8.stream_chat("prompt budget huge", fmt="pipe", timeout_s=2.0)
            except D.BudgetExceeded as e:
                raised8 = str(e)
            blocked_next = False
            try:
                ad8.stream_chat("prompt second", fmt="pipe", timeout_s=2.0)
            except D.BudgetExceeded as e:
                blocked_next = True
            checks8 = {"raised_budget_after_call": bool(raised8 and "budget_exceeded_after_call" in raised8),
                       "guard_calls_1": g8.calls == 1,
                       "next_call_blocked": blocked_next,
                       "ledger_written": (Path(td) / "ledger_huge.jsonl").exists(),
                       "jpy_over_cap_flagged": g8.usd_spent_estimate > g8.max_usd}
            cases.append({"case": "budget_exceeded", "checks": checks8, "all_ok": all(checks8.values()),
                          "result": {"error": raised8, "guard_calls": g8.calls, "usd_spent_estimate": round(g8.usd_spent_estimate, 6),
                                     "max_usd": g8.max_usd, "next_call_blocked": blocked_next}, "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 9) max_calls guard
            state.scenario = "normal_pipe"
            g9 = D.BudgetGuard(max_calls=1, jpy_allocated=10.0)
            ad9 = D.DeepSeekDirectAdapter(g9, dry_run=False, api_key="mock-key", base_url=base_url)
            r9a = ad9.stream_chat("first", fmt="pipe", timeout_s=2.0)
            blocked9 = False
            try:
                ad9.stream_chat("second", fmt="pipe", timeout_s=2.0)
            except D.BudgetExceeded:
                blocked9 = True
            checks9 = {"first_ok": r9a.status == "ok", "second_blocked": blocked9, "guard_calls_1": g9.calls == 1}
            cases.append({"case": "max_calls_guard", "checks": checks9, "all_ok": all(checks9.values()),
                          "result": {"first_status": r9a.status, "second_blocked": blocked9, "guard_calls": g9.calls},
                          "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 10) dry-run blocks without any request
            state.scenario = "normal_pipe"
            g10 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
            ad10 = D.DeepSeekDirectAdapter(g10, dry_run=True, api_key="mock-key", base_url=base_url)
            n_before = len(state.requests)
            dry_blocked = False
            try:
                ad10.stream_chat("dry run", fmt="pipe")
            except D.PaidApiDisabled:
                dry_blocked = True
            checks10 = {"paid_api_disabled": dry_blocked, "no_network_request": len(state.requests) == n_before, "guard_calls_0": g10.calls == 0}
            cases.append({"case": "dry_run_default_block", "checks": checks10, "all_ok": all(checks10.values()),
                          "result": {"blocked": dry_blocked, "requests_added": len(state.requests) - n_before}, "label": "MOCK_ONLY_NOT_LIVE_EVIDENCE"})

            # 11) no trailing newline flush on pipe (last line must be emitted)
            state.scenario = "normal_pipe"
            g11 = D.BudgetGuard(max_calls=5, jpy_allocated=10.0)
            # mock server sends both lines with newline; use parse_sse_lines direct check separately
            inc = D.IncrementalLineParser(fmt="pipe", mode="duo")
            inc.feed("A|いち\nB|に")
            flushed = inc.flush()
            checks11 = {"partial_held": flushed == [{"speaker": "B", "text": "に"}] and len(inc.lines) == 2}
            cases.append({"case": "eof_flush_no_trailing_newline", "checks": checks11, "all_ok": all(checks11.values()),
                          "result": {"lines": inc.lines}, "label": "UNIT_CHECK_NO_NETWORK"})
            ledger_exists = all((Path(td) / f).exists() for f in ["ledger_pipe.jsonl", "ledger_huge.jsonl"])
    finally:
        srv.shutdown()
        srv.server_close()

    result = {
        "schema": "engawa-a4-e2-mock-02-v1",
        "experiment": "A4-E2-MOCK-02",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "evidence_label": "MOCK_ONLY_NOT_LIVE_EVIDENCE",
        "warning": "Local 127.0.0.1 mock SSE server only. NO live DeepSeek API call, NO external network, NO paid usage. Timings are loopback mock timings, not live TTFT or generation speed.",
        "server": {"bind": "127.0.0.1", "transport": "HTTP SSE OpenAI-compatible mock", "requests_received": len(state.requests),
                   "paid_api_calls": 0, "paid_api_usd": 0.0},
        "cases": cases,
        "cases_total": len(cases),
        "cases_passed": sum(1 for c in cases if c["all_ok"]),
        "all_passed": all(c["all_ok"] for c in cases),
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "live_evidence": False,
    }
    (OUT / "A4_E2_MOCK_02.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    r = run_all()
    print("A4_E2_MOCK_02", json.dumps({"cases_passed": r["cases_passed"], "cases_total": r["cases_total"],
                                       "all_passed": r["all_passed"], "mock_requests": r["server"]["requests_received"],
                                       "paid_api_calls": 0, "evidence_label": r["evidence_label"]}, ensure_ascii=False))
    if not r["all_passed"]:
        for c in r["cases"]:
            if not c["all_ok"]:
                print("FAILED", c["case"], json.dumps(c["checks"], ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
