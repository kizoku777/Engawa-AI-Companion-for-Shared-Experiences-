#!/usr/bin/env python3
"""A4-E2 additional candidate: real constrained-decoding packages on Colab GPU.

Compares actual xgrammar / llguidance packages (when importable; optional pip
install attempt) against an unconstrained compact-JSON prompt baseline on the
same minimal custom schema and the same real OSS model. Self-made SchemaFsm
prior evidence (A4-G10-REPAIR-001) is referenced separately in reports, not
re-run here. Measures parse-failure rate, strict success, token counts, mask
overhead, first-meaningful and full-generation P50/P95. No paid API.

Minimal custom schema: {"e":[{"s": enum(A,[B]), "t": 1..30 chars}]}, 2..4 items,
no extra keys. No forced JSON repair; timeouts/cap truncations are failures.
"""
from __future__ import annotations
import argparse
import copy
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C
from run_a4_latency_bench import HFStreamEngine, append_jsonl, now_iso, parse_int_list, parse_str_list

PKG = {"xgrammar": "xgrammar", "llguidance": "llguidance"}


def minimal_schema(mode: str) -> dict:
    speakers = ["A"] if mode == "single" else ["A", "B"]
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["e"],
        "properties": {
            "e": {
                "type": "array",
                "minItems": 2,
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["s", "t"],
                    "properties": {
                        "s": {"type": "string", "enum": speakers},
                        "t": {"type": "string", "minLength": 1, "maxLength": 30},
                    },
                },
            }
        },
    }


def constrained_prompt(scenario: dict, mode: str) -> tuple[str, str]:
    sc = C.scenario_for_mode(scenario, mode)
    sys_text, user_text = C.build_prompt(sc, "json_min")
    extra = (
        "【厳密スキーマ】JSONオブジェクトのみ。トップはe配列（2〜4要素）、"
        f"各要素はs({'A' if mode == 'single' else 'A/B'})とt（1〜30文字の日本語発言）だけ。"
        "余分なキー・コードフェンス・説明・空要素は禁止。同じ表現の繰り返しを避ける。"
    )
    return sys_text, user_text + "\n" + extra


def probe_packages(try_install: bool = False) -> dict:
    out = {}
    for name, pip_name in PKG.items():
        rec = {"installed": False, "version": None, "install_attempted": False, "error": None}
        try:
            mod = __import__(name)
            rec["installed"] = True
            rec["version"] = getattr(mod, "__version__", "unknown")
        except Exception as e:
            rec["error"] = f"{type(e).__name__}:{e}"
            if try_install:
                rec["install_attempted"] = True
                try:
                    p = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", pip_name],
                                       capture_output=True, text=True, timeout=300)
                    rec["install_rc"] = p.returncode
                    rec["install_tail"] = ((p.stdout or "") + "\n" + (p.stderr or ""))[-400:]
                    mod = __import__(name)
                    rec["installed"] = True
                    rec["version"] = getattr(mod, "__version__", "unknown")
                    rec["error"] = None
                except Exception as e2:
                    rec["error"] = f"install_or_import_failed:{type(e2).__name__}:{e2}"
        out[name] = rec
    return out


class UnconstrainedPrepared:
    backend = "unconstrained"

    def __init__(self, engine, schema, stop_ids, mode):
        self.prepare_ms = 0.0

    def new(self):
        return UnconstrainedMatcher()


class UnconstrainedMatcher:
    def apply(self, logits):
        return logits, 0.0

    def accept(self, token_id: int) -> bool:
        return True

    def is_completed(self) -> bool:
        return False

    @property
    def error(self):
        return None


class XGrammarPrepared:
    backend = "xgrammar"

    def __init__(self, engine, schema: dict, stop_ids: list[int], mode: str, vocab_size: int):
        import xgrammar as xgr
        self.xgr = xgr
        self.engine = engine
        t0 = time.perf_counter()
        self.tokenizer_info = xgr.TokenizerInfo.from_huggingface(engine.tok, vocab_size=vocab_size)
        self.compiler = xgr.GrammarCompiler(self.tokenizer_info)
        self.compiled = self.compiler.compile_json_schema(json.dumps(schema, ensure_ascii=False))
        self.stop_ids = list(stop_ids)
        self.vocab_size = vocab_size
        self.prepare_ms = round((time.perf_counter() - t0) * 1000, 2)

    def new(self):
        return XGrammarMatcher(self)


class XGrammarMatcher:
    def __init__(self, prepared: XGrammarPrepared):
        xgr = prepared.xgr
        self.xgr = xgr
        self.engine = prepared.engine
        self.vocab_size = prepared.vocab_size
        t0 = time.perf_counter()
        try:
            self.matcher = xgr.GrammarMatcher(prepared.compiled, override_stop_tokens=prepared.stop_ids)
        except TypeError:
            self.matcher = xgr.GrammarMatcher(prepared.compiled)
        self.bitmask = xgr.allocate_token_bitmask(1, self.vocab_size)
        self.init_ms = round((time.perf_counter() - t0) * 1000, 2)
        self.error = None
        self.apply_backend = "auto"

    def apply(self, logits):
        t0 = time.perf_counter()
        self.matcher.fill_next_token_bitmask(self.bitmask, 0)
        mask = self.bitmask.to(logits.device)
        l2 = logits.unsqueeze(0).clone()
        attempts = [
            lambda l: self.xgr.apply_token_bitmask_inplace(l, mask, vocab_size=self.vocab_size, backend=self.apply_backend),
            lambda l: self.xgr.apply_token_bitmask_inplace(l, mask, vocab_size=self.vocab_size, backend="torch_native"),
            lambda l: self.xgr.apply_token_bitmask_inplace(l, mask),
        ]
        last_err = None
        for idx_attempt, fn in enumerate(attempts):
            l2 = logits.unsqueeze(0).clone()
            try:
                fn(l2)
                if idx_attempt > 0:
                    self.apply_backend = "torch_native"
                last_err = None
                break
            except TypeError as e:
                last_err = e
                continue
            except Exception as e:
                last_err = e
                continue
        if last_err is not None:
            self.error = f"apply_mask_failed:{type(last_err).__name__}:{last_err}"
            raise last_err
        return l2[0], round((time.perf_counter() - t0) * 1000, 3)

    def accept(self, token_id: int) -> bool:
        ok = bool(self.matcher.accept_token(int(token_id)))
        if not ok:
            self.error = f"xgrammar_reject_token:{token_id}"
        return ok

    def is_completed(self) -> bool:
        try:
            return bool(self.matcher.is_completed())
        except Exception:
            return False


class LLGuidancePrepared:
    backend = "llguidance"

    def __init__(self, engine, schema: dict, stop_ids: list[int], mode: str, vocab_size: int):
        from llguidance import LLMatcher
        from llguidance.hf import from_tokenizer
        t0 = time.perf_counter()
        self.lltok = from_tokenizer(engine.tok, n_vocab=vocab_size, eos_token=list(stop_ids))
        self.grammar = LLMatcher.grammar_from_json_schema(schema)
        try:
            validation = LLMatcher.validate_grammar(self.grammar, self.lltok)
        except TypeError:
            validation = LLMatcher.validate_grammar(self.grammar)
        if validation and not str(validation).startswith("WARNING"):
            raise RuntimeError(f"llguidance grammar validation failed: {validation}")
        self.stop_ids = list(stop_ids)
        self.vocab_size = vocab_size
        self.prepare_ms = round((time.perf_counter() - t0) * 1000, 2)
        self.LLMatcher = LLMatcher
        self.from_torch = None
        try:
            from llguidance import torch as llg_torch
            self.from_torch = llg_torch
        except Exception:
            pass

    def new(self):
        return LLGuidanceMatcher(self)


class LLGuidanceMatcher:
    def __init__(self, prepared: LLGuidancePrepared):
        from llguidance.torch import allocate_token_bitmask
        self.prepared = prepared
        t0 = time.perf_counter()
        self.matcher = prepared.LLMatcher(prepared.lltok, prepared.grammar)
        if self.matcher.is_error():
            raise RuntimeError(f"llguidance matcher error: {self.matcher.get_error()}")
        self.bitmask = allocate_token_bitmask(1, prepared.vocab_size)
        self.init_ms = round((time.perf_counter() - t0) * 1000, 2)
        self.error = None

    def apply(self, logits):
        import torch
        from llguidance.torch import fill_next_token_bitmask, apply_token_bitmask_inplace
        t0 = time.perf_counter()
        fill_next_token_bitmask(self.matcher, self.bitmask, 0)
        mask = self.bitmask.to(logits.device)
        l2 = logits.unsqueeze(0).clone()
        try:
            apply_token_bitmask_inplace(l2, mask)
        except Exception as e:
            # Fallback manual unpack if compiled kernel unavailable.
            self.error = f"torch_mask_fallback:{type(e).__name__}"
            m = mask.to(torch.int32)
            if m.dim() == 2:
                m = m[0]
            bits = []
            for word in m.tolist():
                u = int(word) & 0xFFFFFFFF
                bits.extend(bool((u >> b) & 1) for b in range(32))
            allowed = bits[: self.prepared.vocab_size]
            allowed_t = torch.tensor(allowed, dtype=torch.bool, device=logits.device)
            l2 = torch.where(allowed_t.unsqueeze(0), l2, torch.full_like(l2, float("-inf")))
        return l2[0], round((time.perf_counter() - t0) * 1000, 3)

    def accept(self, token_id: int) -> bool:
        ok = bool(self.matcher.consume_token(int(token_id)))
        if not ok or self.matcher.is_error():
            self.error = f"llguidance_error:{self.matcher.get_error()}"
            return False
        return True

    def is_completed(self) -> bool:
        try:
            return bool(self.matcher.is_stopped()) or bool(self.matcher.is_accepting())
        except Exception:
            return False


def make_prepared(engine, backend: str, schema: dict, stop_ids: list[int], mode: str, vocab_size: int):
    if backend == "unconstrained":
        return UnconstrainedPrepared(engine, schema, stop_ids, mode)
    if backend == "xgrammar":
        return XGrammarPrepared(engine, schema, stop_ids, mode, vocab_size)
    if backend == "llguidance":
        return LLGuidancePrepared(engine, schema, stop_ids, mode, vocab_size)
    raise ValueError(f"unknown backend {backend}")


def generate_constrained_request(engine, prepared, backend: str, scenario: dict, mode: str, cap: int, seed: int,
                                 timeout_s: float, temperature: float, top_p: float, request_key: str,
                                 stop_after_utterances: int = 4) -> dict:
    torch = engine.torch
    t_req = time.perf_counter()
    sc = C.scenario_for_mode(scenario, mode)
    sys_text, user_text = constrained_prompt(sc, mode)
    try:
        ids, prefix_entry, meta_input = engine._prepare_inputs(sys_text, user_text)
    except Exception as e:
        return {"schema": "engawa-a4-constrained-v1", "backend": backend, "request_key": request_key,
                "scenario_id": scenario.get("id"), "mode": mode, "cap": cap, "seed": seed, "failure": True,
                "error": f"prepare_error:{type(e).__name__}:{e}", "strict_parse_valid": False, "strict_success": False,
                "failure_reasons": ["prepare_error"], "timestamp_jst": now_iso()}
    preprocess_ms = round((time.perf_counter() - t_req) * 1000, 2)
    torch.manual_seed(int(seed))
    if engine.cuda:
        torch.cuda.manual_seed_all(int(seed))
    parser = C.make_parser("json_min", mode=mode)
    mask_ms = accept_ms = detok_ms = sample_ms = parse_ms = decode_compute_ms = 0.0
    new_ids: list[int] = []
    arrivals: list[float] = []
    prev_text = ""
    first_meaningful_ms = None
    t_first_token = t_last_token = None
    prefill_ms = 0.0
    timeout = hit_cap = eos_hit = early_stop = False
    error = None
    constraint_error = None
    steps = 0
    try:
        cache_arg = engine._clone_cache_arg(prefix_entry)
        t0 = time.perf_counter()
        out = engine._forward(ids, cache_arg)
        engine._sync()
        prefill_ms = round((time.perf_counter() - t0) * 1000, 2)
        t_first_token = time.perf_counter()
        logits = out.logits[0, -1, :]
        past = out.past_key_values if hasattr(out, "past_key_values") else getattr(out, "cache", None)
        t_init = time.perf_counter()
        matcher = prepared.new()
        matcher_init_ms = round((time.perf_counter() - t_init) * 1000, 2)
    except Exception as e:
        return {"schema": "engawa-a4-constrained-v1", "backend": backend, "request_key": request_key,
                "scenario_id": scenario.get("id"), "mode": mode, "cap": cap, "seed": seed, "failure": True,
                "error": f"prefill_or_matcher_error:{type(e).__name__}:{e}", "strict_parse_valid": False,
                "strict_success": False, "failure_reasons": ["prefill_or_matcher_error"], "timestamp_jst": now_iso()}
    if (time.perf_counter() - t_req) > timeout_s:
        timeout = True
    while steps < cap and not timeout:
        steps += 1
        try:
            tm = time.perf_counter()
            masked_logits, m_ms = matcher.apply(logits)
            mask_ms += float(m_ms)
        except Exception as e:
            error = f"mask_error:{type(e).__name__}:{e}"
            constraint_error = getattr(matcher, "error", None)
            break
        ts = time.perf_counter()
        token = engine._sample(masked_logits, temperature, top_p)
        sample_ms += (time.perf_counter() - ts) * 1000
        if token in engine.stop_ids:
            eos_hit = True
            break
        new_ids.append(token)
        td = time.perf_counter()
        cur_text = engine.tok.decode(new_ids, skip_special_tokens=True)
        if cur_text.startswith(prev_text):
            chunk = cur_text[len(prev_text):]
        else:
            lcp = 0
            m = min(len(prev_text), len(cur_text))
            while lcp < m and prev_text[lcp] == cur_text[lcp]:
                lcp += 1
            chunk = cur_text[lcp:]
        detok_ms += (time.perf_counter() - td) * 1000
        tp = time.perf_counter()
        new_events = parser.feed(chunk) if chunk else []
        parse_ms += (time.perf_counter() - tp) * 1000
        now_rel_ms = (time.perf_counter() - t_req) * 1000
        for ev in new_events:
            arrivals.append(round(now_rel_ms, 2))
            if ev.get("meaningful") and ev.get("complete") and first_meaningful_ms is None:
                first_meaningful_ms = round(now_rel_ms, 2)
        prev_text = cur_text
        ta = time.perf_counter()
        ok = matcher.accept(token)
        accept_ms += (time.perf_counter() - ta) * 1000
        if not ok:
            constraint_error = getattr(matcher, "error", "accept_failed")
            error = f"constraint_reject:{constraint_error}"
            break
        rel_ms = (time.perf_counter() - t_req) * 1000
        if rel_ms > timeout_s * 1000:
            timeout = True
            break
        if len(parser.events) >= stop_after_utterances and parser.events[-1].get("complete") and prev_text.rstrip().endswith("]}"):
            early_stop = True
            t_last_token = time.perf_counter()
            break
        if steps >= cap:
            hit_cap = True
            t_last_token = time.perf_counter()
            break
        try:
            token_tensor = torch.tensor([[token]], dtype=torch.long, device=engine.device)
            t0 = time.perf_counter()
            out = engine._forward(token_tensor, past)
            engine._sync()
            decode_compute_ms += (time.perf_counter() - t0) * 1000
            logits = out.logits[0, -1, :]
            past = out.past_key_values if hasattr(out, "past_key_values") else getattr(out, "cache", None)
            t_last_token = time.perf_counter()
        except Exception as e:
            error = f"decode_error:{type(e).__name__}:{e}"
            break
    if t_last_token is None:
        t_last_token = time.perf_counter()
    if parser.buffer.strip() != prev_text.strip():
        fresh = C.make_parser("json_min", mode=mode)
        if prev_text:
            fresh.feed(prev_text)
        old_by_text = {(e.get("speaker"), e.get("text")): arrivals[i] for i, e in enumerate(parser.events) if i < len(arrivals)}
        parser = fresh
        arrivals = [old_by_text.get((e.get("speaker"), e.get("text")), round((t_last_token - t_req) * 1000, 2)) for e in parser.events]
    tp = time.perf_counter()
    result = parser.finalize(hit_cap=hit_cap, early_stop=early_stop)
    parse_ms += (time.perf_counter() - tp) * 1000
    full_generation_ms = round((time.perf_counter() - t_req) * 1000, 2)
    if timeout:
        error = error or f"timeout>{timeout_s}s"
    last_word_ms = round((t_last_token - t_req) * 1000, 2) if t_last_token else full_generation_ms
    event_arrivals = [arrivals[i] if i < len(arrivals) else last_word_ms for i in range(len(result["events"]))]
    sched = C.schedule_display(result["events"], event_arrivals, sc.get("screen", {}), sc.get("history", []))
    quality = C.quality_heuristics(result, sc)
    tokens_out = len(new_ids)
    parse_failure = not bool(result.get("strict_parse_valid"))
    failure_reasons = []
    if timeout: failure_reasons.append("timeout")
    if error: failure_reasons.append(error[:160])
    if parse_failure: failure_reasons.append("parse_failure")
    if result.get("truncated"): failure_reasons.append("truncated")
    if result.get("meaningful_count", 0) < 2: failure_reasons.append("lt2_meaningful")
    if not result.get("all_events_meaningful"): failure_reasons.append("meaningless_or_empty")
    if not result.get("last_utterance_complete"): failure_reasons.append("last_incomplete")
    failure = timeout or bool(error) or not result.get("strict_success", False)
    if failure and not failure_reasons:
        failure_reasons.append("strict_success_false")
    other_ms = round(max(0.0, full_generation_ms - preprocess_ms - prefill_ms - decode_compute_ms - mask_ms - parse_ms - detok_ms - sample_ms - accept_ms), 2)
    rec = {
        "schema": "engawa-a4-constrained-v1",
        "request_key": request_key,
        "timestamp_jst": now_iso(),
        "backend": backend,
        "model": engine.model_name,
        "gpu": engine.gpu_name,
        "dtype": str(engine.compute_dtype),
        "scenario_id": scenario.get("id"),
        "mode": mode,
        "cap": cap,
        "seed": seed,
        "prompt_tokens_total": meta_input.get("prompt_tokens_total"),
        "tokens_out": tokens_out,
        "steps": steps,
        "eos_hit": eos_hit,
        "hit_cap": hit_cap,
        "early_stop": early_stop,
        "timeout": timeout,
        "error": error,
        "constraint_error": constraint_error,
        "constraint_prepare_ms": prepared.prepare_ms,
        "matcher_init_ms": matcher_init_ms,
        "mask_ms": round(mask_ms, 2),
        "accept_ms": round(accept_ms, 2),
        "raw": result.get("raw", prev_text),
        "events": result.get("events", []),
        "strict_parse_valid": result.get("strict_parse_valid"),
        "parse_failure": parse_failure,
        "strict_error": result.get("strict_error"),
        "parse_errors": result.get("parse_errors"),
        "strict_success": result.get("strict_success"),
        "truncated": result.get("truncated"),
        "meaningful_count": result.get("meaningful_count"),
        "failure": failure,
        "failure_reasons": failure_reasons,
        "ttft_ms": round((t_first_token - t_req) * 1000, 2) if t_first_token else None,
        "preprocess_ms": preprocess_ms,
        "prefill_ms": prefill_ms,
        "decode_compute_ms": round(decode_compute_ms, 2),
        "parse_ms": round(parse_ms, 2),
        "other_ms": other_ms,
        "first_meaningful_ms": first_meaningful_ms,
        "full_generation_ms": full_generation_ms,
        "display_times_ms": sched["display_times_ms"],
        "display_gaps_actual_ms": sched["display_gaps_actual_ms"],
        "gap_within_target_rate": sched["gap_within_target_rate"],
        "display_schedule_ms": round(max(0.0, (sched["last_display_start_ms"] or 0.0) - max(event_arrivals or [0.0])), 2) if event_arrivals else 0.0,
        "quality": quality,
        "screen_grounded_heuristic": quality.get("screen_grounded_heuristic"),
        "repetition_flag": quality.get("repetition_flag"),
        "user_question_present": bool(sc.get("user_question")),
        "user_reply_heuristic": quality.get("user_reply_heuristic"),
        "mean_chars": quality.get("mean_chars"),
    }
    return rec


def summarize(rows: list[dict]) -> dict:
    def agg(rs: list[dict]) -> dict:
        def pct(key, p):
            vals = [r.get(key) for r in rs if isinstance(r.get(key), (int, float))]
            return C.percentile(vals, p)
        def ms(key, p):
            return pct(key, p)
        return {
            "n": len(rs),
            "parse_failure_rate": round(sum(1 for r in rs if r.get("parse_failure")) / max(1, len(rs)), 4),
            "strict_success_rate": round(sum(1 for r in rs if r.get("strict_success")) / max(1, len(rs)), 4),
            "failure_rate": round(sum(1 for r in rs if r.get("failure")) / max(1, len(rs)), 4),
            "timeout_rate": round(sum(1 for r in rs if r.get("timeout")) / max(1, len(rs)), 4),
            "hit_cap_rate": round(sum(1 for r in rs if r.get("hit_cap")) / max(1, len(rs)), 4),
            "eos_rate": round(sum(1 for r in rs if r.get("eos_hit")) / max(1, len(rs)), 4),
            "tokens_out_mean": round(sum((r.get("tokens_out") or 0) for r in rs) / max(1, len(rs)), 2),
            "first_meaningful_p50_ms": ms("first_meaningful_ms", 50),
            "first_meaningful_p95_ms": ms("first_meaningful_ms", 95),
            "full_generation_p50_ms": ms("full_generation_ms", 50),
            "full_generation_p95_ms": ms("full_generation_ms", 95),
            "prefill_p50_ms": ms("prefill_ms", 50),
            "decode_compute_p50_ms": ms("decode_compute_ms", 50),
            "mask_p50_ms": ms("mask_ms", 50),
            "parse_p50_ms": ms("parse_ms", 50),
            "screen_grounded_rate": round(sum(1 for r in rs if r.get("screen_grounded_heuristic")) / max(1, len(rs)), 4),
            "repetition_flag_rate": round(sum(1 for r in rs if r.get("repetition_flag")) / max(1, len(rs)), 4),
        }
    groups = defaultdict(list)
    for r in rows:
        groups[f"{r.get('backend')}|cap{r.get('cap')}|{r.get('mode')}"].append(r)
    by_backend = defaultdict(list)
    for r in rows:
        by_backend[str(r.get("backend"))].append(r)
    return {"overall": agg(rows), "by_backend": {k: agg(v) for k, v in sorted(by_backend.items())},
            "by_config": {k: agg(v) for k, v in sorted(groups.items())},
            "targets": {"parse_failure_rate": 0.0, "first_meaningful_p50_ms": 1000, "full_generation_p95_ms": 3000},
            "reference_schema_fsm_prior": {"experiment": "A4-G10-REPAIR-001", "model": "Qwen2.5-0.5B-Instruct CPU", "schema": "six-field G10 schema", "strict_schema_rate": 1.0, "natural_completion_rate": 0.2917, "note": "different model/schema/CPU; not directly paired with this GPU minimal-schema run"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-1.7B")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--dtype", default="auto", choices=["auto", "float16", "bfloat16", "float32"])
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--backends", default="unconstrained,xgrammar,llguidance")
    ap.add_argument("--caps", default="48,64,96")
    ap.add_argument("--modes", default="single,duo")
    ap.add_argument("--scenario-ids", default="lat_001,lat_002,lat_009")
    ap.add_argument("--timeout-s", type=float, default=8.0)
    ap.add_argument("--temperature", type=float, default=0.75)
    ap.add_argument("--top-p", type=float, default=0.9)
    ap.add_argument("--seed-base", type=int, default=20261222)
    ap.add_argument("--max-total-seconds", type=float, default=360.0)
    ap.add_argument("--stop-after-utterances", type=int, default=4)
    ap.add_argument("--try-install", action="store_true")
    ap.add_argument("--probe-only", action="store_true")
    ap.add_argument("--no-warmup", dest="warmup", action="store_false")
    ap.set_defaults(warmup=True)
    ap.add_argument("--allow-cpu", action="store_true")
    args = ap.parse_args()
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    progress_path = out_dir / "progress.log"; results_path = out_dir / "results.jsonl"; summary_path = out_dir / "summary.json"; meta_path = out_dir / "meta.json"

    def log(msg):
        line = f"{now_iso()} {msg}"
        print(line, flush=True)
        with open(progress_path, "a", encoding="utf-8") as f:
            f.write(line + "\n"); f.flush()

    probe = probe_packages(try_install=args.try_install)
    log(f"A4_CONSTRAINED_PROBE {json.dumps(probe, ensure_ascii=False)}")
    if args.probe_only:
        meta_path.write_text(json.dumps({"schema": "engawa-a4-constrained-probe-v1", "at": now_iso(), "probe": probe}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("A4_CONSTRAINED_PROBE_DONE", flush=True)
        return
    backends = [b for b in parse_str_list(args.backends) if b == "unconstrained" or probe.get(b, {}).get("installed")]
    skipped = [b for b in parse_str_list(args.backends) if b not in backends]
    caps = parse_int_list(args.caps); modes = parse_str_list(args.modes)
    wanted = set(parse_str_list(args.scenario_ids))
    scenarios = [s for s in C.SCENARIOS if s.get("id") in wanted] or C.SCENARIOS[:3]
    t_all = time.perf_counter()
    engine = HFStreamEngine(args.model, load_4bit=args.load_4bit, use_prefix_cache=False, dtype=args.dtype, allow_cpu=args.allow_cpu)
    log(f"A4_CONSTRAINED_MODEL_READY load_s={engine.load_seconds} gpu={engine.gpu_name} dtype={engine.compute_dtype} backends={backends} skipped={skipped}")
    vocab_size = int(getattr(engine.model.config, "vocab_size", 0) or engine.tok.vocab_size)
    stop_ids = sorted(engine.stop_ids)
    prepared = {}
    prepare_errors = {}
    for mode in modes:
        schema = minimal_schema(mode)
        for b in backends:
            try:
                prepared[(b, mode)] = make_prepared(engine, b, schema, stop_ids, mode, vocab_size)
                log(f"A4_CONSTRAINED_PREPARED backend={b} mode={mode} prepare_ms={prepared[(b, mode)].prepare_ms}")
            except Exception as e:
                prepare_errors[f"{b}|{mode}"] = f"{type(e).__name__}:{e}"
                log(f"A4_CONSTRAINED_PREPARE_ERROR backend={b} mode={mode} error={prepare_errors[f'{b}|{mode}']}")
    if results_path.exists():
        results_path.unlink()
    warmup_records = []
    if getattr(args, "warmup", True):
        for b in backends:
            if b == "unconstrained":
                continue
            for mode in modes:
                if (b, mode) not in prepared:
                    continue
                try:
                    wrec = generate_constrained_request(
                        engine, prepared[(b, mode)], b, scenarios[0], mode, 8, args.seed_base,
                        timeout_s=args.timeout_s, temperature=0.0, top_p=1.0,
                        request_key=f"warmup|{b}|{mode}", stop_after_utterances=4,
                    )
                    warmup_records.append({k: wrec.get(k) for k in ["backend", "mode", "mask_ms", "full_generation_ms", "constraint_prepare_ms", "tokens_out", "error", "constraint_error"]})
                    log(f"A4_CONSTRAINED_WARMUP backend={b} mode={mode} mask_ms={wrec.get('mask_ms')} full_ms={wrec.get('full_generation_ms')}")
                except Exception as e:
                    warmup_records.append({"backend": b, "mode": mode, "error": f"{type(e).__name__}:{e}"})
    meta = {"schema": "engawa-a4-constrained-meta-v1", "started_jst": now_iso(), "model": args.model, "gpu": engine.gpu_name,
            "dtype": str(engine.compute_dtype), "torch": engine.torch.__version__, "transformers": engine.transformers_version,
            "load_seconds": engine.load_seconds, "probe": probe, "backends_requested": parse_str_list(args.backends),
            "backends_run": backends, "backends_skipped": skipped, "prepare_errors": prepare_errors,
            "vocab_size": vocab_size, "stop_ids": stop_ids, "caps": caps, "modes": modes, "scenario_ids": [s["id"] for s in scenarios],
            "minimal_schema": minimal_schema("duo"), "warmup": warmup_records, "note": "Real constrained-decoding package comparison; existing self-made SchemaFsm prior evidence A4-G10-REPAIR-001 referenced separately. No forced JSON repair; cap truncation/timeout failures counted."}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    done = 0; guard_stopped = False
    for b in backends:
        for mode in modes:
            if (b, mode) not in prepared:
                continue
            for cap in caps:
                for si, sc in enumerate(scenarios):
                    if (time.perf_counter() - t_all) > args.max_total_seconds:
                        guard_stopped = True; break
                    seed = args.seed_base + si + cap * 100 + (0 if mode == "duo" else 7)
                    key = f"{b}|{sc['id']}|{mode}|cap{cap}|seed{seed}"
                    rec = generate_constrained_request(
                        engine, prepared[(b, mode)], b, sc, mode, cap, seed,
                        timeout_s=args.timeout_s, temperature=args.temperature, top_p=args.top_p,
                        request_key=key, stop_after_utterances=args.stop_after_utterances,
                    )
                    append_jsonl(results_path, rec); done += 1
                    log(f"A4_CONSTRAINED_PROGRESS n={done} backend={b} mode={mode} cap={cap} sc={sc['id']} parse_ok={not rec.get('parse_failure', True)} strict_ok={rec.get('strict_success')} full={rec.get('full_generation_ms')} first={rec.get('first_meaningful_ms')} tok={rec.get('tokens_out')} mask={rec.get('mask_ms')} fail={rec.get('failure')} reason={','.join(rec.get('failure_reasons') or [])[:100]}")
                if guard_stopped: break
            if guard_stopped: break
        if guard_stopped: break
    rows = []
    if results_path.exists():
        with open(results_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try: rows.append(json.loads(line))
                    except Exception: pass
    summary = summarize(rows)
    meta.update({"finished_jst": now_iso(), "wall_seconds": round(time.perf_counter() - t_all, 2), "completed": not guard_stopped,
                 "guard_stopped": guard_stopped, "requests": len(rows)})
    summary["meta"] = meta
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"A4_CONSTRAINED_DONE rows={len(rows)} completed={not guard_stopped} by_backend={json.dumps({k: {'n': v['n'], 'parse_failure_rate': v['parse_failure_rate'], 'strict_success_rate': v['strict_success_rate'], 'full_p95': v['full_generation_p95_ms'], 'tokens_out_mean': v['tokens_out_mean']} for k, v in summary['by_backend'].items()}, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
