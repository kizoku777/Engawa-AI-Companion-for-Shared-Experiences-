#!/usr/bin/env python3
"""Stage A4 real-model latency benchmark (2-3s whole-generation target).

Runs an OSS causal LM (default Qwen3 4-bit) on GPU with token-by-token manual
decoding so prefill/decode/parse/first-utterance/full-completion are measured
separately. Compares output caps 24/48/64/96/128, json_min/ndjson/custom formats,
single/duo modes, optional prefix KV cache. No paid API, no fake JSON closure,
no TTFT-only claim, timeouts/truncations/meaningless fillers count as failures.

Example (Colab T4/L4/A100):
  python run_a4_latency_bench.py --model Qwen/Qwen3-1.7B --load-4bit \
    --out-dir /content/a4_latency --caps 24,48,64,96,128 \
    --formats json_min,ndjson,custom --modes single,duo --n-scenarios 6 \
    --timeout-s 8 --max-total-seconds 1500
"""
from __future__ import annotations
import argparse
import copy
import datetime
import inspect
import json
import os
import platform
import re
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a4_latency_core as C


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def append_jsonl(path: Path, rec: dict) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def load_existing_keys(path: Path) -> set[str]:
    keys: set[str] = set()
    if not path.exists():
        return keys
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            keys.add(str(r.get("request_key")))
    return keys


def make_request_key(model: str, scenario_id: str, mode: str, fmt: str, cap: int, seed: int, temp: float, prefix: bool) -> str:
    return f"{model}|{scenario_id}|{mode}|{fmt}|cap{cap}|seed{seed}|t{temp}|prefix{int(prefix)}"


def chat_template(tok, msgs, add_generation_prompt: bool, enable_thinking: bool = False) -> str:
    try:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=add_generation_prompt, enable_thinking=enable_thinking)
    except TypeError:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=add_generation_prompt)


class HFStreamEngine:
    def __init__(self, model_name: str, load_4bit: bool = True, use_prefix_cache: bool = False, dtype: str = "auto", allow_cpu: bool = False):
        import torch
        import transformers
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.transformers_version = transformers.__version__
        self.model_name = model_name
        self.use_prefix_cache = bool(use_prefix_cache)
        self.load_4bit = bool(load_4bit)
        self.tok = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        self.tok.padding_side = "left"
        self.cuda = torch.cuda.is_available()
        if not self.cuda and not allow_cpu:
            raise RuntimeError("CUDA not available; refusing CPU run for GPU experiment (use --allow-cpu only for local smoke tests).")
        self.gpu_name = torch.cuda.get_device_name(0) if self.cuda else "CPU"
        self.capability = torch.cuda.get_device_capability(0) if self.cuda else None
        if dtype == "auto":
            self.compute_dtype = (torch.bfloat16 if (self.capability and self.capability[0] >= 8) else torch.float16) if self.cuda else torch.float32
        elif dtype == "float16":
            self.compute_dtype = torch.float16
        elif dtype == "bfloat16":
            self.compute_dtype = torch.bfloat16
        else:
            self.compute_dtype = torch.float32
        if self.compute_dtype == torch.bfloat16 and self.capability is not None and self.capability[0] < 8:
            raise RuntimeError("bf16 requested on pre-Ampere GPU (e.g. T4): use float16 per policy")
        kwargs = {"trust_remote_code": True}
        if self.cuda:
            kwargs["device_map"] = "auto"
        try:
            tf_major = int(str(transformers.__version__).split(".")[0])
        except Exception:
            tf_major = 4
        dtype_key = "dtype" if tf_major >= 5 else "torch_dtype"
        if load_4bit and self.cuda:
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=self.compute_dtype,
                bnb_4bit_quant_type="nf4",
            )
        else:
            kwargs[dtype_key] = self.compute_dtype
        t0 = time.perf_counter()
        self.model = AutoModelForCausalLM.from_pretrained(model_name, **kwargs)
        self.model.eval()
        if not self.cuda:
            self.model.to("cpu")
        self.load_seconds = round(time.perf_counter() - t0, 2)
        try:
            self.device = next(self.model.parameters()).device
        except Exception:
            self.device = torch.device("cuda" if self.cuda else "cpu")
        self.stop_ids: set[int] = set()
        if self.tok.eos_token_id is not None:
            self.stop_ids.add(int(self.tok.eos_token_id))
        for tok_s in ("<|im_end|>", "<|endoftext|>"):
            try:
                tid = self.tok.convert_tokens_to_ids(tok_s)
                if tid is not None and tid >= 0 and tid != getattr(self.tok, "unk_token_id", -999):
                    self.stop_ids.add(int(tid))
            except Exception:
                pass
        self.prefix_cache: dict[str, dict] = {}
        self.prefix_failures: dict[str, str] = {}
        try:
            self._forward_params = set(inspect.signature(self.model.forward).parameters.keys())
        except Exception:
            self._forward_params = set()
        self._use_cache_kw = "cache" in self._forward_params

    def _sync(self):
        if self.cuda:
            self.torch.cuda.synchronize()

    def _extract_legacy(self, cache):
        """Return tuple[(k,v)] if possible, else None."""
        if hasattr(cache, "to_legacy_cache"):
            try:
                return tuple((k, v) for k, v in cache.to_legacy_cache())
            except Exception:
                pass
        if hasattr(cache, "layers"):
            try:
                return tuple((layer.keys, layer.values) for layer in cache.layers)
            except Exception:
                return None
        if isinstance(cache, (tuple, list)):
            try:
                return tuple((k, v) for k, v in cache)
            except Exception:
                return None
        return None

    def _build_prefix(self, sys_text: str, prefix_ids: list[int]):
        if sys_text in self.prefix_cache:
            return self.prefix_cache[sys_text]
        torch = self.torch
        ids = torch.tensor([prefix_ids], dtype=torch.long, device=self.device)
        t0 = time.perf_counter()
        with torch.inference_mode():
            out = self.model(input_ids=ids, use_cache=True, return_dict=True)
        self._sync()
        dt = round((time.perf_counter() - t0) * 1000, 2)
        cache = out.past_key_values if hasattr(out, "past_key_values") else getattr(out, "cache", None)
        if cache is None:
            raise RuntimeError("model returned no cache")
        can_from_legacy = False
        try:
            from transformers.cache_utils import DynamicCache
            can_from_legacy = hasattr(DynamicCache, "from_legacy_cache")
        except Exception:
            pass
        legacy = self._extract_legacy(cache) if can_from_legacy else None
        if legacy is not None:
            stored = {"kind": "legacy", "legacy": tuple((k.detach(), v.detach()) for k, v in legacy)}
        else:
            # transformers 5.x DynamicCache has no from_legacy_cache; reuse a deep copy.
            stored = {"kind": "object", "cache": copy.deepcopy(cache)}
        entry = {"prefix_len": len(prefix_ids), "stored": stored, "build_ms": dt}
        self.prefix_cache[sys_text] = entry
        return entry

    def _prepare_inputs(self, sys_text: str, user_text: str):
        """Return (input_ids, prefix_entry_or_None, meta)."""
        torch = self.torch
        full_str = chat_template(self.tok, [{"role": "system", "content": sys_text}, {"role": "user", "content": user_text}], True)
        meta = {"prefix_cache_hit": False, "prompt_tokens_total": None, "prefill_tokens": None}
        if not self.use_prefix_cache:
            ids = self.tok(full_str, return_tensors="pt", add_special_tokens=False).input_ids.to(self.device)
            meta["prompt_tokens_total"] = int(ids.shape[1])
            meta["prefill_tokens"] = int(ids.shape[1])
            return ids, None, meta
        prefix_str = chat_template(self.tok, [{"role": "system", "content": sys_text}], False)
        if not full_str.startswith(prefix_str):
            meta["prefix_fallback"] = "chat_prefix_not_string_prefix"
            ids = self.tok(full_str, return_tensors="pt", add_special_tokens=False).input_ids.to(self.device)
            meta["prompt_tokens_total"] = int(ids.shape[1])
            meta["prefill_tokens"] = int(ids.shape[1])
            return ids, None, meta
        prefix_ids = self.tok(prefix_str, add_special_tokens=False).input_ids
        full_ids = self.tok(full_str, add_special_tokens=False).input_ids
        if full_ids[:len(prefix_ids)] != prefix_ids:
            meta["prefix_fallback"] = "token_prefix_mismatch"
            ids = torch.tensor([full_ids], dtype=torch.long, device=self.device)
            meta["prompt_tokens_total"] = len(full_ids)
            meta["prefill_tokens"] = len(full_ids)
            return ids, None, meta
        if sys_text in self.prefix_failures:
            meta["prefix_fallback"] = self.prefix_failures[sys_text]
            ids = torch.tensor([full_ids], dtype=torch.long, device=self.device)
            meta["prompt_tokens_total"] = len(full_ids)
            meta["prefill_tokens"] = len(full_ids)
            return ids, None, meta
        try:
            entry = self._build_prefix(sys_text, prefix_ids)
        except Exception as e:
            self.prefix_failures[sys_text] = f"prefix_build_error:{type(e).__name__}:{e}"
            meta["prefix_fallback"] = self.prefix_failures[sys_text]
            ids = torch.tensor([full_ids], dtype=torch.long, device=self.device)
            meta["prompt_tokens_total"] = len(full_ids)
            meta["prefill_tokens"] = len(full_ids)
            return ids, None, meta
        suffix_ids = full_ids[len(prefix_ids):]
        meta["prefix_cache_hit"] = True
        meta["prompt_tokens_total"] = len(full_ids)
        meta["prefill_tokens"] = len(suffix_ids)
        meta["prefix_build_ms"] = entry["build_ms"]
        meta["prefix_tokens"] = entry["prefix_len"]
        ids = torch.tensor([suffix_ids], dtype=torch.long, device=self.device)
        return ids, entry, meta

    def _clone_cache_arg(self, entry: dict | None):
        if entry is None:
            return None
        stored = entry.get("stored", {})
        if stored.get("kind") == "legacy":
            legacy = tuple((k.clone(), v.clone()) for k, v in stored["legacy"])
            try:
                from transformers.cache_utils import DynamicCache
                if hasattr(DynamicCache, "from_legacy_cache"):
                    return DynamicCache.from_legacy_cache(legacy)
            except Exception:
                pass
            raise RuntimeError("legacy cache cannot be converted in this transformers version")
        if stored.get("kind") == "object":
            return copy.deepcopy(stored["cache"])
        # Back-compat for older entries
        legacy = tuple((k.clone(), v.clone()) for k, v in entry.get("legacy", []))
        return legacy

    def _forward(self, input_ids, past_key_values):
        torch = self.torch
        kwargs = dict(input_ids=input_ids, use_cache=True, return_dict=True)
        if past_key_values is not None:
            if self._use_cache_kw:
                kwargs["cache"] = past_key_values
            else:
                kwargs["past_key_values"] = past_key_values
        with torch.inference_mode():
            return self.model(**kwargs)

    def _sample(self, logits, temperature: float, top_p: float) -> int:
        torch = self.torch
        if temperature is None or temperature <= 0:
            return int(torch.argmax(logits, dim=-1).item())
        x = logits.float() / float(temperature)
        probs = torch.softmax(x, dim=-1)
        if top_p is not None and 0 < top_p < 1.0:
            sorted_probs, sorted_idx = torch.sort(probs, descending=True)
            cum = torch.cumsum(sorted_probs, dim=-1)
            keep = (cum - sorted_probs) < float(top_p)
            keep[0] = True
            filtered = torch.full_like(probs, 0.0)
            filtered.scatter_(0, sorted_idx[keep], sorted_probs[keep])
            s = filtered.sum()
            if float(s) > 0:
                probs = filtered / s
        probs = probs / probs.sum()
        return int(torch.multinomial(probs, num_samples=1).item())

    def generate_request(self, scenario: dict, fmt: str, cap: int, mode: str, seed: int,
                         timeout_s: float = 8.0, temperature: float = 0.75, top_p: float = 0.9,
                         stop_after_utterances: int = 4, request_key: str = "",
                         event: dict | None = None, n_utterances: int = 3) -> dict:
        torch = self.torch
        t_req = time.perf_counter()
        sc = C.scenario_for_mode(scenario, mode)
        sys_text, user_text = C.build_prompt(sc, fmt, n_utterances=n_utterances)
        meta_input = {}
        try:
            ids, prefix_entry, meta_input = self._prepare_inputs(sys_text, user_text)
        except Exception as e:
            return self._error_record(request_key, scenario, mode, fmt, cap, seed, f"prepare_error:{type(e).__name__}:{e}", t_req, {})
        preprocess_ms = round((time.perf_counter() - t_req) * 1000, 2)
        torch.manual_seed(int(seed))
        if self.cuda:
            torch.cuda.manual_seed_all(int(seed))
        hit_cap = False
        eos_hit = False
        early_stop = False
        timeout = False
        error = None
        new_ids: list[int] = []
        arrivals: list[float] = []
        parser = C.make_parser(fmt, mode=mode)
        parse_ms = 0.0
        detok_ms = 0.0
        sample_ms = 0.0
        decode_compute_ms = 0.0
        prev_text = ""
        first_meaningful_ms = None
        first_utterance_ms = None
        t_first_token = None
        t_last_token = None
        prefill_ms = 0.0
        steps = 0
        event_fired = False
        event_ack_ms = None
        event_ack_step = None
        cancelled = False
        cancel_mode = None
        event_time_ms = float(event.get("time_ms")) if event and event.get("time_ms") is not None else None
        event_type = event.get("type") if event else None
        event_cancel_mode = (event.get("cancel_mode") if event else None) or "immediate"

        # Prefill
        try:
            t0 = time.perf_counter()
            cache_arg = self._clone_cache_arg(prefix_entry)
            out = self._forward(ids, cache_arg)
            self._sync()
            prefill_ms = round((time.perf_counter() - t0) * 1000, 2)
            t_prefill_end = time.perf_counter()
            t_first_token = t_prefill_end
            logits = out.logits[0, -1, :]
            past = out.past_key_values if hasattr(out, "past_key_values") else getattr(out, "cache", None)
        except Exception as e:
            return self._error_record(request_key, scenario, mode, fmt, cap, seed, f"prefill_error:{type(e).__name__}:{e}", t_req, meta_input)

        if (time.perf_counter() - t_req) > timeout_s:
            timeout = True
        # Dynamic event that arrives during prefill: acknowledge at first safe point.
        if event_time_ms is not None and not event_fired and (time.perf_counter() - t_req) * 1000 >= event_time_ms:
            event_fired = True
            event_ack_ms = round((time.perf_counter() - t_req) * 1000, 2)
            event_ack_step = 0
            cancelled = True
            cancel_mode = event_cancel_mode
        prev_text = ""
        while steps < cap and not timeout and not cancelled:
            steps += 1
            ts = time.perf_counter()
            token = self._sample(logits, temperature, top_p)
            sample_ms += (time.perf_counter() - ts) * 1000
            if token in self.stop_ids:
                eos_hit = True
                break
            new_ids.append(token)
            td = time.perf_counter()
            cur_text = self.tok.decode(new_ids, skip_special_tokens=True)
            if cur_text.startswith(prev_text):
                chunk = cur_text[len(prev_text):]
            else:
                # incremental decode changed earlier chars (rare); feed the delta from common prefix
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
                if ev.get("meaningful") and first_utterance_ms is None:
                    first_utterance_ms = round(now_rel_ms, 2)
                if ev.get("meaningful") and ev.get("complete") and first_meaningful_ms is None:
                    first_meaningful_ms = round(now_rel_ms, 2)
            prev_text = cur_text
            rel_ms = (time.perf_counter() - t_req) * 1000
            if event_time_ms is not None and not event_fired and rel_ms >= event_time_ms:
                event_fired = True
                event_ack_ms = round((time.perf_counter() - t_req) * 1000, 2)
                event_ack_step = steps
                cancelled = True
                cancel_mode = event_cancel_mode
                break
            if rel_ms > timeout_s * 1000:
                timeout = True
                break
            # Early stop only when the requested 2-4 utterance budget is fulfilled cleanly.
            if len(parser.events) >= stop_after_utterances and parser.events[-1].get("complete"):
                if fmt in ("ndjson", "custom"):
                    early_stop = True
                    t_last_token = time.perf_counter()
                    break
                if fmt == "json_min" and prev_text.rstrip().endswith("]}"):
                    early_stop = True
                    t_last_token = time.perf_counter()
                    break
            if steps >= cap:
                hit_cap = True
                t_last_token = time.perf_counter()
                break
            # Next-token forward
            try:
                token_tensor = torch.tensor([[token]], dtype=torch.long, device=self.device)
                t0 = time.perf_counter()
                out = self._forward(token_tensor, past)
                self._sync()
                decode_compute_ms += (time.perf_counter() - t0) * 1000
                logits = out.logits[0, -1, :]
                past = out.past_key_values if hasattr(out, "past_key_values") else getattr(out, "cache", None)
                t_last_token = time.perf_counter()
            except Exception as e:
                error = f"decode_error:{type(e).__name__}:{e}"
                break

        if t_last_token is None:
            t_last_token = time.perf_counter()
        if eos_hit and not new_ids:
            t_last_token = time.perf_counter()
        # Reconcile parser buffer with full decode if incremental decoding diverged.
        if parser.buffer.strip() != prev_text.strip():
            fresh = C.make_parser(fmt, mode=mode)
            if prev_text:
                fresh.feed(prev_text)
            old_by_text = {(e.get("speaker"), e.get("text")): arrivals[i] for i, e in enumerate(parser.events) if i < len(arrivals)}
            parser = fresh
            new_arrivals = []
            for e in parser.events:
                new_arrivals.append(old_by_text.get((e.get("speaker"), e.get("text")), round((t_last_token - t_req) * 1000, 2)))
            arrivals = new_arrivals
        last_word_ms = round((t_last_token - t_req) * 1000, 2) if t_last_token else round((time.perf_counter() - t_req) * 1000, 2)
        pre_finalize_event_count = len(parser.events)
        tp = time.perf_counter()
        result = parser.finalize(hit_cap=hit_cap, early_stop=early_stop)
        parse_ms += (time.perf_counter() - tp) * 1000
        raw_text = result.get("raw", prev_text)
        thinking_leak = bool(re.search(r"</?think>", str(raw_text), re.IGNORECASE))

        full_generation_ms = round((time.perf_counter() - t_req) * 1000, 2)
        if timeout:
            error = error or f"timeout>{timeout_s}s"
        # Align arrival times with the finalized event list. NDJSON/custom can
        # emit an unterminated final line only during finalize(); its completion
        # time is the last decoded token time, and it must still be able to set
        # first_utterance_ms / first_meaningful_ms (e.g. the r05 defect).
        if len(arrivals) < len(result["events"]):
            arrivals.extend([last_word_ms] * (len(result["events"]) - len(arrivals)))
        elif len(arrivals) > len(result["events"]):
            arrivals = arrivals[:len(result["events"])]
        for i in range(pre_finalize_event_count, len(result["events"])):
            ev = result["events"][i]
            arrival_ms = round(float(arrivals[i]), 2)
            if ev.get("meaningful") and first_utterance_ms is None:
                first_utterance_ms = arrival_ms
            if ev.get("meaningful") and ev.get("complete") and first_meaningful_ms is None:
                first_meaningful_ms = arrival_ms
        # Map arrivals to final events; extend with last-token time if needed.
        event_arrivals = []
        for i, ev in enumerate(result["events"]):
            event_arrivals.append(arrivals[i] if i < len(arrivals) else last_word_ms)
        screen = sc.get("screen", {})
        history = sc.get("history", [])
        sched = C.schedule_display(result["events"], event_arrivals, screen, history)
        quality = C.quality_heuristics(result, sc)
        first_display = sched["first_display_ms"]
        full_display_start = sched["last_display_start_ms"]
        if full_display_start is not None and sched["events"]:
            full_display_finish = round(full_display_start + sched["events"][-1]["local"]["display_ms"], 2)
        else:
            full_display_finish = None
        display_schedule_ms = 0.0
        if event_arrivals and full_display_start is not None:
            display_schedule_ms = round(max(0.0, full_display_start - max(event_arrivals)), 2)
        tokens_out = len(new_ids)
        decode_ms = round((t_last_token - t_prefill_end) * 1000, 2) if t_last_token and t_prefill_end else 0.0
        # Decode speed excludes the first token (computed by prefill forward).
        tok_per_sec = round((tokens_out - 1) / (decode_compute_ms / 1000.0), 2) if decode_compute_ms > 0 and tokens_out > 1 else None
        ttft_ms = round((t_first_token - t_req) * 1000, 2) if t_first_token else None
        other_overhead_ms = round(max(0.0, full_generation_ms - preprocess_ms - prefill_ms - decode_compute_ms - parse_ms - detok_ms - sample_ms), 2)
        disallowed_speakers = result.get("disallowed_speakers") or []
        failure_reasons = []
        if timeout:
            failure_reasons.append("timeout")
        if error:
            failure_reasons.append(error[:120])
        if result.get("truncated"):
            failure_reasons.append("truncated")
        if not result.get("strict_parse_valid"):
            failure_reasons.append("strict_parse_invalid")
        if disallowed_speakers:
            label = "disallowed_speaker_in_single_mode" if mode == "single" else "disallowed_speaker"
            failure_reasons.append(f"{label}:" + ",".join(str(s) for s in disallowed_speakers))
        if result.get("meaningful_count", 0) < 2:
            failure_reasons.append("lt2_meaningful_utterances")
        if not result.get("all_events_meaningful"):
            failure_reasons.append("meaningless_filler_or_empty")
        if not result.get("last_utterance_complete"):
            failure_reasons.append("last_utterance_incomplete")
        if thinking_leak:
            failure_reasons.append("thinking_leak")
        failure = timeout or bool(error) or not result.get("strict_success", False) or thinking_leak
        if cancelled and not timeout and not error:
            # Intentional cancellation is a controller action, not a timeout; quality is
            # reported separately and committed/discarded utterances are counted.
            failure_reasons = [r for r in failure_reasons if r not in ("strict_parse_invalid",)] + ["cancelled_by_event"]
            failure = True
        if failure and not failure_reasons:
            failure_reasons.append("strict_success_false")
        # Cancel/stale accounting: utterance is committed only if scheduled to display
        # no later than the event ack time; later-ready lookahead is discarded.
        committed_events = []
        discarded_events = []
        if event_fired and event_ack_ms is not None:
            for ev, disp in zip(sched["events"], sched["display_times_ms"]):
                if disp <= event_ack_ms:
                    committed_events.append(ev)
                else:
                    discarded_events.append(ev)
        wasted_tokens_after_event = max(0, tokens_out - (event_ack_step or 0)) if event_fired else 0
        rec = {
            "schema": "engawa-a4-latency-v1",
            "run_id": os.environ.get("A4_LATENCY_RUN_ID") or "local",
            "request_key": request_key,
            "timestamp_jst": now_iso(),
            "model": self.model_name,
            "backend": "transformers_manual_stream",
            "quantization": "4bit_nf4" if self.load_4bit else "none",
            "dtype": str(self.compute_dtype),
            "transformers": self.transformers_version,
            "gpu": self.gpu_name,
            "scenario_id": scenario.get("id"),
            "scenario_mode_original": scenario.get("mode"),
            "mode": mode,
            "format": fmt,
            "cap": cap,
            "seed": seed,
            "temperature": temperature,
            "top_p": top_p,
            "timeout_s": timeout_s,
            "user_question_present": bool(sc.get("user_question")),
            "user_question": sc.get("user_question"),
            "screen": screen,
            "history": history,
            "prompt_tokens_total": meta_input.get("prompt_tokens_total"),
            "prefill_tokens": meta_input.get("prefill_tokens"),
            "prefix_cache_hit": meta_input.get("prefix_cache_hit", False),
            "prefix_build_ms": meta_input.get("prefix_build_ms"),
            "prefix_fallback": meta_input.get("prefix_fallback"),
            "tokens_out": tokens_out,
            "steps": steps,
            "eos_hit": eos_hit,
            "hit_cap": hit_cap,
            "early_stop": early_stop,
            "timeout": timeout,
            "error": error,
            "raw": raw_text,
            "thinking_leak": thinking_leak,
            "non_thinking": True,
            "events": result.get("events", []),
            "strict_parse_valid": result.get("strict_parse_valid"),
            "strict_error": result.get("strict_error"),
            "parse_errors": result.get("parse_errors"),
            "disallowed_speakers": disallowed_speakers,
            "strict_success": result.get("strict_success"),
            "truncated": result.get("truncated"),
            "meaningful_count": result.get("meaningful_count"),
            "complete_count": result.get("complete_count"),
            "all_events_meaningful": result.get("all_events_meaningful"),
            # Timing split (all ms from request start unless noted)
            "ttft_ms": ttft_ms,
            "preprocess_ms": preprocess_ms,
            "comms_ms": 0.0,
            "queue_wait_ms": 0.0,
            "prefill_ms": prefill_ms,
            "decode_ms": decode_ms,
            "decode_compute_ms": round(decode_compute_ms, 2),
            "sample_ms": round(sample_ms, 2),
            "detok_ms": round(detok_ms, 2),
            "parse_ms": round(parse_ms, 2),
            "other_overhead_ms": other_overhead_ms,
            "first_utterance_ms": first_utterance_ms,
            "first_meaningful_ms": first_meaningful_ms,
            "full_generation_ms": full_generation_ms,
            "display_schedule_ms": display_schedule_ms,
            "event_arrivals_ms": event_arrivals,
            "display_times_ms": sched["display_times_ms"],
            "display_gaps_actual_ms": sched["display_gaps_actual_ms"],
            "display_gaps_target_ms": sched["display_gaps_target_ms"],
            "gap_within_target_rate": sched["gap_within_target_rate"],
            "first_display_ms": first_display,
            "full_display_start_ms": full_display_start,
            "full_display_finish_estimate_ms": full_display_finish,
            "decode_tok_per_sec": tok_per_sec,
            "quality": quality,
            "screen_grounded_heuristic": quality.get("screen_grounded_heuristic"),
            "repetition_flag": quality.get("repetition_flag"),
            "user_reply_heuristic": quality.get("user_reply_heuristic"),
            "user_question_echo": quality.get("user_question_echo"),
            "single_mode_speaker_violation": quality.get("single_mode_speaker_violation"),
            "mean_chars": quality.get("mean_chars"),
            "failure": failure,
            "failure_reasons": failure_reasons,
            "event": event,
            "event_fired": event_fired,
            "event_type": event_type,
            "event_time_ms": event_time_ms,
            "event_ack_ms": event_ack_ms,
            "event_ack_step": event_ack_step,
            "interrupt_processing_ms": round(max(0.0, event_ack_ms - event_time_ms), 2) if event_ack_ms is not None and event_time_ms is not None else None,
            "event_not_triggered": bool(event_time_ms is not None and not event_fired),
            "cancelled": cancelled,
            "cancel_mode": cancel_mode,
            "committed_events_at_event": committed_events,
            "discarded_events_at_event": discarded_events,
            "discarded_count": len(discarded_events),
            "committed_count": len(committed_events),
            "stale_discard_rate": round(len(discarded_events) / max(1, len(discarded_events) + len(committed_events)), 4) if event_fired else None,
            "wasted_tokens_after_event": wasted_tokens_after_event,
        }
        return rec

    def _error_record(self, request_key, scenario, mode, fmt, cap, seed, error, t_req, meta_input):
        return {
            "schema": "engawa-a4-latency-v1",
            "request_key": request_key,
            "timestamp_jst": now_iso(),
            "model": self.model_name,
            "backend": "transformers_manual_stream",
            "gpu": self.gpu_name,
            "scenario_id": scenario.get("id"),
            "scenario_mode_original": scenario.get("mode"),
            "mode": mode,
            "format": fmt,
            "cap": cap,
            "seed": seed,
            "user_question_present": bool(scenario.get("user_question")),
            "screen": scenario.get("screen"),
            "history": scenario.get("history"),
            "raw": "",
            "thinking_leak": False,
            "events": [],
            "strict_success": False,
            "failure": True,
            "timeout": False,
            "error": error,
            "failure_reasons": [error[:200]],
            "full_generation_ms": round((time.perf_counter() - t_req) * 1000, 2),
            "tokens_out": 0,
            "prefix_cache_hit": bool(meta_input.get("prefix_cache_hit", False)),
            "prefix_fallback": meta_input.get("prefix_fallback"),
            "quality": {},
        }


def parse_int_list(s: str) -> list[int]:
    return [int(x.strip()) for x in s.split(",") if x.strip()]


def parse_str_list(s: str) -> list[str]:
    return [x.strip() for x in s.split(",") if x.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-1.7B")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--dtype", default="auto", choices=["auto", "float16", "bfloat16", "float32"])
    ap.add_argument("--use-prefix-cache", action="store_true")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--caps", default="24,48,64,96,128")
    ap.add_argument("--formats", default="json_min,ndjson,custom")
    ap.add_argument("--modes", default="single,duo")
    ap.add_argument("--scenario-ids", default="")
    ap.add_argument("--n-scenarios", type=int, default=0, help="limit scenarios from SCENARIOS (0=all)")
    ap.add_argument("--timeout-s", type=float, default=8.0)
    ap.add_argument("--temperature", type=float, default=0.75)
    ap.add_argument("--top-p", type=float, default=0.9)
    ap.add_argument("--seed-base", type=int, default=20261222)
    ap.add_argument("--seeds", default="", help="comma-separated exact seeds repeated per request; empty=legacy per-scenario seed")
    ap.add_argument("--stop-after-utterances", type=int, default=4)
    ap.add_argument("--max-requests", type=int, default=0)
    ap.add_argument("--max-total-seconds", type=float, default=0.0)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--allow-cpu", action="store_true", help="local smoke test only; do not use for research results")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.jsonl"
    summary_path = out_dir / "summary.json"
    meta_path = out_dir / "meta.json"
    progress_path = out_dir / "progress.log"
    if results_path.exists() and not args.resume:
        if args.overwrite:
            results_path.unlink()
        else:
            raise SystemExit(f"refusing to overwrite existing {results_path}; use --resume or --overwrite")
    existing_keys = load_existing_keys(results_path) if args.resume else set()

    scenarios = C.SCENARIOS
    if args.scenario_ids:
        wanted = set(parse_str_list(args.scenario_ids))
        scenarios = [s for s in scenarios if s["id"] in wanted]
    if args.n_scenarios and args.n_scenarios > 0:
        scenarios = scenarios[:args.n_scenarios]
    caps = parse_int_list(args.caps)
    formats = parse_str_list(args.formats)
    modes = parse_str_list(args.modes)
    exact_seeds = parse_int_list(args.seeds) if args.seeds else []

    def log(msg: str):
        line = f"{now_iso()} {msg}"
        print(line, flush=True)
        with open(progress_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()

    log(f"A4_LATENCY_START model={args.model} load4bit={args.load_4bit} prefix_cache={args.use_prefix_cache} gpu_check")
    t_all = time.perf_counter()
    engine = HFStreamEngine(args.model, load_4bit=args.load_4bit, use_prefix_cache=args.use_prefix_cache, dtype=args.dtype, allow_cpu=args.allow_cpu)
    meta = {
        "schema": "engawa-a4-latency-meta-v1",
        "started_jst": now_iso(),
        "model": args.model,
        "load_4bit": args.load_4bit,
        "dtype": str(engine.compute_dtype),
        "gpu": engine.gpu_name,
        "cuda_capability": list(engine.capability) if engine.capability else None,
        "torch": engine.torch.__version__,
        "transformers": engine.transformers_version,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "load_seconds": engine.load_seconds,
        "use_prefix_cache": args.use_prefix_cache,
        "timeout_s": args.timeout_s,
        "temperature": args.temperature,
        "top_p": args.top_p,
        "seed_base": args.seed_base,
        "seeds": exact_seeds or "legacy_per_request",
        "non_thinking": True,
        "caps": caps,
        "formats": formats,
        "modes": modes,
        "scenario_ids": [s["id"] for s in scenarios],
        "stop_after_utterances": args.stop_after_utterances,
        "note": "Local GPU run (comms_ms=0 by construction). Do not confuse with real paid API latency. Display schedule is rule-based simulation; no TTS/Android measurement.",
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Warm prefix KV caches once per format so measured prefix-cache requests reflect
    # steady-state reuse; cold build times are recorded separately in meta.
    if args.use_prefix_cache:
        warm = {}
        for fmt in formats:
            try:
                sys_text, user_text = C.build_prompt(C.SCENARIOS[0], fmt)
                engine._prepare_inputs(sys_text, user_text)
                entry = engine.prefix_cache.get(sys_text)
                warm[fmt] = {"prefix_build_ms": entry["build_ms"] if entry else None, "prefix_tokens": entry["prefix_len"] if entry else None}
            except Exception as e:
                warm[fmt] = {"error": f"{type(e).__name__}:{e}"}
        meta["prefix_warmup"] = warm
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log(f"A4_LATENCY_PREFIX_WARMUP {json.dumps(warm, ensure_ascii=False)}")
    log(f"A4_LATENCY_MODEL_READY load_s={engine.load_seconds} gpu={engine.gpu_name} dtype={engine.compute_dtype} quant={'4bit' if args.load_4bit else 'none'}")

    done = 0
    stopped_by_guard = False
    errors = 0
    plan = []
    for fmt in formats:
        for mode in modes:
            for cap in caps:
                for si, scenario in enumerate(scenarios):
                    seeds_for_request = exact_seeds or [args.seed_base + si + cap * 100]
                    for seed in seeds_for_request:
                        plan.append((fmt, mode, cap, si, scenario, seed))
    for fmt, mode, cap, si, scenario, seed in plan:
        if args.max_requests and done >= args.max_requests:
            stopped_by_guard = True
            break
        if args.max_total_seconds and (time.perf_counter() - t_all) > args.max_total_seconds:
            stopped_by_guard = True
            break
        key = make_request_key(args.model, scenario["id"], mode, fmt, cap, seed, args.temperature, args.use_prefix_cache)
        if key in existing_keys:
            continue
        try:
            rec = engine.generate_request(
                scenario, fmt, cap, mode, seed,
                timeout_s=args.timeout_s, temperature=args.temperature, top_p=args.top_p,
                stop_after_utterances=args.stop_after_utterances, request_key=key,
            )
        except Exception as e:
            errors += 1
            rec = {
                "schema": "engawa-a4-latency-v1", "request_key": key, "timestamp_jst": now_iso(),
                "model": args.model, "gpu": engine.gpu_name, "scenario_id": scenario["id"], "mode": mode,
                "format": fmt, "cap": cap, "seed": seed, "failure": True, "timeout": False,
                "error": f"unhandled:{type(e).__name__}:{e}", "failure_reasons": [f"unhandled:{type(e).__name__}:{e}"],
                "strict_success": False, "events": [], "raw": "", "traceback": traceback.format_exc()[-1200:],
                "user_question_present": bool(scenario.get("user_question")),
                "quality": {},
            }
        append_jsonl(results_path, rec)
        existing_keys.add(key)
        done += 1
        log(
            "A4_LATENCY_PROGRESS "
            f"n={done} fmt={fmt} mode={mode} cap={cap} sc={scenario['id']} "
            f"first={rec.get('first_meaningful_ms')} full={rec.get('full_generation_ms')} "
            f"prefill={rec.get('prefill_ms')} decode={rec.get('decode_compute_ms')} parse={rec.get('parse_ms')} "
            f"tok={rec.get('tokens_out')} ok={rec.get('strict_success')} fail={rec.get('failure')} "
            f"reason={','.join(rec.get('failure_reasons') or [])[:120]}"
        )
    wall = round(time.perf_counter() - t_all, 2)
    # Reload all rows (including resumed rows) and aggregate.
    rows = []
    if results_path.exists():
        with open(results_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
    summary = C.summarize(rows)
    summary["meta"] = {
        "model": args.model, "gpu": engine.gpu_name, "dtype": str(engine.compute_dtype),
        "load_4bit": args.load_4bit, "use_prefix_cache": args.use_prefix_cache,
        "wall_seconds": wall, "completed": not stopped_by_guard,
        "stopped_by_guard": stopped_by_guard, "new_requests": done, "unhandled_errors": errors,
        "finished_jst": now_iso(),
        "prefix_cache_entries": {k[:40]: v["build_ms"] for k, v in engine.prefix_cache.items()},
        "prefix_failures": engine.prefix_failures,
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"A4_LATENCY_DONE wall_s={wall} rows={len(rows)} completed={not stopped_by_guard} strict_success={summary['overall']['strict_success_rate']} first_p50={summary['overall']['first_meaningful_ms']['p50']} full_p95={summary['overall']['full_generation_ms']['p95']} failures={summary['overall']['failures']}")


if __name__ == "__main__":
    main()
