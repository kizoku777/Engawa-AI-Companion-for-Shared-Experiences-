#!/usr/bin/env python3
"""A4-G3-CPU-REAL-001: bounded real CPU streaming/cancel/user-protection trial for G3.

Unlike the virtual-time trace replay, this script executes a real local small instruct
model on CPU (Qwen2.5-0.5B-Instruct, float32, greedy), with real wall-clock timestamps,
real token streaming through TextIteratorStreamer, and real cooperative in-flight
cancellation through a transformers StoppingCriteria. No GPU, no paid API, no network
(weights must already be in the local Hugging Face cache), no assumed TTFT, no assumed
cancel-ack latency and no synthetic reply overlay.

All results are a small 0.5B CPU smoke trial. They cannot mark G3 achieved.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import queue
import statistics
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path

# CPU-only guard before importing torch/transformers.
os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

try:
    import psutil  # type: ignore
except Exception:  # pragma: no cover
    psutil = None

try:
    import torch
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        StoppingCriteria,
        StoppingCriteriaList,
        TextIteratorStreamer,
    )
except Exception as _IMPORT_EXC:  # tests that only exercise pure classes can still import
    torch = None  # type: ignore
    AutoModelForCausalLM = AutoTokenizer = StoppingCriteria = TextIteratorStreamer = None  # type: ignore
    StoppingCriteriaList = None  # type: ignore
    _IMPORT_EXC_MSG = repr(_IMPORT_EXC)
else:
    _IMPORT_EXC_MSG = None

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
MCD = STAGE.parent
MCD_ROOT = MCD.parent
RESULTS = STAGE / "results"
PREREG_PATH = RESULTS / "a4_g3_cpu_real_prereg.json"
RESULTS_PATH = RESULTS / "a4_g3_cpu_real_results.json"
RAW_TRACE_PATH = RESULTS / "a4_g3_cpu_real_trace.jsonl"

MODEL_ID = "Qwen/Qwen2.5-0.5B-Instruct"
MODEL_REVISION = "7ae557604adf67be50417f59c2c2f167def9a775"
MODEL_LICENSE = "apache-2.0"
DEFAULT_MODEL_DIR = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B-Instruct/snapshots" / MODEL_REVISION

POLICIES = ["A3_BLOCKING", "A4_PREFETCH", "A4_STREAM_CANCEL_REPLAN"]
MAX_NEW_TOKENS = 72
TORCH_THREADS = 4
HORIZON_S = 28.0
DRAIN_S = 12.0
PACING_MIN_MS = 250.0
PACING_MAX_MS = 3200.0
PACING_STEP_S = 0.700
TICK_S = 0.020

SYSTEM_PROMPT = (
    "You are Engawa, a cheerful co-viewing commentator. You write short, natural dialogue in Japanese. "
    'Always respond with a single valid JSON object and nothing else. Example format: '
    '{"events":[{"speaker":"A","kind":"observation","text":"宝箱だ！","reply_to":null},'
    '{"speaker":"B","kind":"tsukkomi","text":"本当に開けるの？","reply_to":null}]}'
)

SCHEDULE = [
    {"t": 0.0, "kind": "screen", "text": "cozy game opens; a raccoon approaches a treasure chest"},
    {"t": 5.0, "kind": "user", "text": "Is that really a treasure chest?"},
    {"t": 9.0, "kind": "screen", "text": "the chest creaks open and golden light spills out"},
    {"t": 13.0, "kind": "screen", "text": "a tiny slime hops out of the chest"},
    {"t": 17.0, "kind": "user", "text": "Wait, is that slime the boss?"},
    {"t": 21.0, "kind": "screen", "text": "the slime puffs up and blocks the doorway"},
    {"t": 25.0, "kind": "user", "text": "What should we do now?"},
]

ALLOWED_KINDS = {"observation", "boke", "tsukkomi", "question", "joke_react", "reply"}
ALLOWED_SPEAKERS = {"A", "B"}


def now_jst() -> str:
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def percentile_nearest_rank(values, pct: float):
    """Nearest-rank percentile with rank = ceil(pct/100 * n).

    Unlike int(pct/100 * (n - 1)) indexing, this is monotone for all pct and
    guarantees p95 >= median >= min and p99 >= p95 for any non-empty sample.
    """
    if not values:
        return None
    xs = sorted(float(v) for v in values)
    if pct <= 0:
        return round(xs[0], 2)
    if pct >= 100:
        return round(xs[-1], 2)
    rank = math.ceil((pct / 100.0) * len(xs))
    idx = min(max(rank - 1, 0), len(xs) - 1)
    return round(xs[idx], 2)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Pure incremental parser (unit-tested without model)
# ---------------------------------------------------------------------------
class IncrementalJsonEventParser:
    """Emit only complete JSON event objects from a streaming `{"events":[...]}` reply.

    Fail-closed: malformed JSON, non-object array entries, missing events array and
    truncated final objects are never emitted as events. Valid earlier complete objects
    may already have been emitted before a later object truncates; that job is still
    marked parse_failed at finish().
    """

    def __init__(self):
        self.buf = ""
        self.pos = 0
        self.in_events = False
        self.array_closed = False
        self.failed = False
        self.error = None
        self.objects_complete = 0
        self.objects_emitted = 0
        self.invalid_objects = 0
        self.strict_valid = 0

    def _fail(self, msg: str):
        self.failed = True
        self.error = msg
        self.buf = ""
        self.pos = 0
        return []

    def _scan_object(self, start: int):
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(self.buf)):
            c = self.buf[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
        return None

    def feed_text(self, text: str) -> list[dict]:
        if self.failed or not text:
            return []
        self.buf += text
        out = []
        if not self.in_events:
            # Find "events": [ allowing arbitrary whitespace.
            key = '"events"'
            idx = self.buf.find(key)
            if idx < 0:
                if len(self.buf) > 200000:
                    return self._fail("prefix_too_long_no_events_key")
                return out
            j = idx + len(key)
            while j < len(self.buf) and self.buf[j] in " \t\r\n":
                j += 1
            if j >= len(self.buf):
                return out
            if self.buf[j] != ":":
                return self._fail("expected_colon_after_events")
            j += 1
            while j < len(self.buf) and self.buf[j] in " \t\r\n":
                j += 1
            if j >= len(self.buf):
                return out
            if self.buf[j] != "[":
                return self._fail("events_not_array")
            self.in_events = True
            self.pos = j + 1
        while True:
            while self.pos < len(self.buf) and self.buf[self.pos] in " \t\r\n,":
                self.pos += 1
            if self.pos >= len(self.buf):
                break
            c = self.buf[self.pos]
            if c == "]":
                self.array_closed = True
                break
            if c != "{":
                return out + self._fail(f"unexpected_char:{c!r}")
            end = self._scan_object(self.pos)
            if end is None:
                break
            frag = self.buf[self.pos:end]
            try:
                obj = json.loads(frag)
            except Exception as exc:
                return out + self._fail(f"invalid_event_json:{str(exc)[:100]}")
            if not isinstance(obj, dict):
                return out + self._fail("event_not_object")
            self.objects_complete += 1
            if schema_valid(obj):
                self.objects_emitted += 1
                if strict_valid(obj):
                    self.strict_valid += 1
                out.append(obj)
            else:
                self.invalid_objects += 1
            self.pos = end
        if self.pos > 4096:
            self.buf = self.buf[self.pos:]
            self.pos = 0
        return out

    def finish(self) -> list[dict]:
        if self.failed:
            return []
        rest = self.buf[self.pos:].strip()
        if not self.in_events:
            if self.buf.strip():
                self._fail("missing_events_array")
            else:
                self._fail("empty_output")
            return []
        if not self.array_closed and rest:
            # Complete objects already emitted; leftover partial/truncated object fails closed.
            self._fail("truncated_incomplete_event")
            return []
        if not self.array_closed:
            self._fail("truncated_before_array_close")
            return []
        return []


def schema_valid(obj: dict) -> bool:
    return (
        isinstance(obj, dict)
        and isinstance(obj.get("speaker"), str) and obj["speaker"].strip() != ""
        and isinstance(obj.get("kind"), str) and obj["kind"].strip() != ""
        and isinstance(obj.get("text"), str) and obj["text"].strip() != ""
        and (obj.get("reply_to") is None or isinstance(obj.get("reply_to"), str))
    )


def strict_valid(obj: dict) -> bool:
    return (
        schema_valid(obj)
        and obj.get("speaker") in ALLOWED_SPEAKERS
        and obj.get("kind") in ALLOWED_KINDS
        and obj.get("reply_to") in (None, "user")
    )


# ---------------------------------------------------------------------------
# Real model wrapper
# ---------------------------------------------------------------------------
if StoppingCriteria is not None:
    class CancelFlagCriteria(StoppingCriteria):
        """Real cooperative cancellation: checked by generate() at every decode step."""

        def __init__(self, cancel_event: threading.Event):
            super().__init__()
            self.cancel_event = cancel_event
            self.calls = 0
            self.ack_t = None

        def __call__(self, input_ids, scores, **kwargs):
            self.calls += 1
            if self.cancel_event.is_set():
                if self.ack_t is None:
                    self.ack_t = time.perf_counter()
                return True
            return False
else:  # pragma: no cover
    CancelFlagCriteria = None  # type: ignore


@dataclass
class Job:
    job_id: int
    policy: str
    purpose: str                 # "user_reply" or "screen_commentary"
    prompt_kind: str             # "user" or "screen"
    screen_text: str
    user_text: str | None
    user_epoch: int
    screen_epoch: int
    trigger_event_index: int
    screen_exempt: bool = False
    created_t: float = 0.0
    start_t: float | None = None
    end_t: float | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    cancel_request_t: float | None = None
    cancel_reason: str | None = None
    cancel_requested: bool = False
    cancel_ack_t: float | None = None
    cleanup_cancel: bool = False

    def prompt_messages(self):
        if self.prompt_kind == "user":
            user = (
                f'Game screen: {self.screen_text}. Viewer asks: "{self.user_text}" '
                'Output JSON with 2 events in Japanese. The first event must answer the viewer '
                'and have "reply_to":"user".'
            )
        else:
            user = (
                f"Game screen: {self.screen_text}. The viewer has not asked a question. "
                "Output JSON with 2 short Japanese events: one observation and one reaction."
            )
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ]


class LocalCpuModel:
    def __init__(self, model_dir: Path, threads: int = TORCH_THREADS, max_new_tokens: int = MAX_NEW_TOKENS):
        if torch is None:
            raise RuntimeError(f"torch/transformers unavailable: {_IMPORT_EXC_MSG}")
        self.model_dir = Path(model_dir)
        self.threads = threads
        self.max_new_tokens = max_new_tokens
        torch.set_num_threads(threads)
        self.tok = AutoTokenizer.from_pretrained(str(self.model_dir), local_files_only=True)
        self.model = AutoModelForCausalLM.from_pretrained(
            str(self.model_dir), local_files_only=True, dtype=torch.float32
        )
        self.model.eval()

    def generate_job(self, job: Job, out_q: "queue.Queue", stream_mode: bool, jobs: dict):
        """Worker-thread entry point: runs one real generation and posts events/done."""
        job.start_t = time.perf_counter()
        messages = job.prompt_messages()
        prompt = self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        enc = self.tok([prompt], return_tensors="pt")
        prompt_tokens = int(enc["input_ids"].shape[1])
        streamer = TextIteratorStreamer(self.tok, skip_prompt=True, skip_special_tokens=True)
        criteria = CancelFlagCriteria(job.cancel_event)
        gen_kwargs = dict(
            **enc,
            max_new_tokens=self.max_new_tokens,
            do_sample=False,
            streamer=streamer,
            stopping_criteria=StoppingCriteriaList([criteria]),
        )
        parser = IncrementalJsonEventParser()
        box = {}
        gen_start = time.perf_counter()
        job.start_t = gen_start

        def _inner():
            try:
                box["out"] = self.model.generate(**gen_kwargs)
            except Exception as exc:  # pragma: no cover
                box["error"] = repr(exc)

        th = threading.Thread(target=_inner, daemon=True)
        th.start()
        chunks = []
        first_token_t = None
        first_event_t = None
        emitted_events = 0
        try:
            for chunk in streamer:
                t_chunk = time.perf_counter()
                if first_token_t is None:
                    first_token_t = t_chunk
                chunks.append(chunk)
                if stream_mode:
                    evs = parser.feed_text(chunk)
                    for obj in evs:
                        if first_event_t is None:
                            first_event_t = time.perf_counter()
                        emitted_events += 1
                        out_q.put(("event", job.job_id, obj, time.perf_counter(), strict_valid(obj)))
        finally:
            th.join()
        end_t = time.perf_counter()
        raw = "".join(chunks)
        if not stream_mode:
            evs = parser.feed_text(raw)
            for obj in evs:
                emitted_events += 1
                out_q.put(("event", job.job_id, obj, end_t, strict_valid(obj)))
            parser.finish()
            if first_event_t is None and evs:
                first_event_t = end_t
        else:
            parser.finish()
        if criteria.ack_t is not None:
            job.cancel_ack_t = criteria.ack_t
        out = box.get("out")
        out_tokens = None
        if out is not None:
            try:
                out_tokens = int(out["sequences"].shape[1]) - prompt_tokens if hasattr(out, "__getitem__") and "sequences" in out else int(out.shape[1]) - prompt_tokens
            except Exception:
                try:
                    out_tokens = int(out.shape[1]) - prompt_tokens
                except Exception:
                    out_tokens = None
        summary = {
            "job_id": job.job_id,
            "policy": job.policy,
            "purpose": job.purpose,
            "prompt_kind": job.prompt_kind,
            "user_epoch": job.user_epoch,
            "screen_epoch": job.screen_epoch,
            "screen_exempt": job.screen_exempt,
            "trigger_event_index": job.trigger_event_index,
            "start_t": gen_start,
            "end_t": end_t,
            "duration_ms": round((end_t - gen_start) * 1000.0, 2),
            "first_token_ms": round((first_token_t - gen_start) * 1000.0, 2) if first_token_t else None,
            "first_complete_event_ms": round((first_event_t - gen_start) * 1000.0, 2) if first_event_t else None,
            "prompt_tokens": prompt_tokens,
            "output_tokens": out_tokens,
            "events_emitted": emitted_events,
            "objects_complete": parser.objects_complete,
            "invalid_objects": parser.invalid_objects,
            "strict_valid_events": parser.strict_valid,
            "parse_failed": bool(parser.failed),
            "parse_error": parser.error,
            "array_closed": parser.array_closed,
            "cancel_requested": job.cancel_requested,
            "cleanup_cancel": job.cleanup_cancel,
            "cancel_reason": job.cancel_reason,
            "cancel_request_t": job.cancel_request_t,
            "cancel_ack_t": job.cancel_ack_t,
            "cancel_ack_ms": round((job.cancel_ack_t - job.cancel_request_t) * 1000.0, 2)
            if (job.cancel_ack_t is not None and job.cancel_request_t is not None) else None,
            "criteria_calls": criteria.calls,
            "stream_mode": stream_mode,
            "gen_error": box.get("error"),
            "raw_text": raw,
        }
        out_q.put(("done", job.job_id, summary))


# ---------------------------------------------------------------------------
# Real-time policy harness (wall clock; no virtual time)
# ---------------------------------------------------------------------------
class PolicyRun:
    def __init__(self, policy: str, model: LocalCpuModel, schedule=None, horizon_s=HORIZON_S, drain_s=DRAIN_S):
        self.policy = policy
        self.model = model
        self.schedule = list(SCHEDULE if schedule is None else schedule)
        self.horizon_s = horizon_s
        self.drain_s = drain_s
        self.stream_mode = policy == "A4_STREAM_CANCEL_REPLAN"
        self.t0 = 0.0
        self.out_q: "queue.Queue" = queue.Queue()
        self.jobs: dict[int, Job] = {}
        self.job_summaries: list[dict] = []
        self.cancel_events: list[dict] = []
        self.user_events: list[dict] = []
        self.screen_events: list[dict] = []
        self.displayed: list[dict] = []
        self.discarded_events: list[dict] = []
        self.display_queue = deque()
        self.next_display_t = 0.0
        self.next_job_id = 1
        self.active: Job | None = None
        self.worker: threading.Thread | None = None
        self.desired: Job | None = None
        self.fifo = deque()
        self.user_epoch = 0
        self.screen_epoch = 0
        self.current_screen = ""
        self.screen_protected_inflight = 0
        self.screen_cancelled_inflight_user_reply = 0
        self.malformed_emitted_events = 0
        self.malformed_displayed_events = 0
        self.malformed_emitted_samples = []
        self.malformed_displayed_samples = []
        self.pending_user_overwrite_blocked_count = 0
        self.queued_dropped = 0
        self.dropped_pending_at_horizon = 0
        self.schedule_index = 0
        self.horizon_hit = False
        self.trace_rows = []

    # -- job/event helpers -------------------------------------------------
    def _new_job(self, kind: str, text: str, event_index: int, now: float) -> Job:
        if kind == "user":
            self.user_epoch += 1
            purpose, prompt_kind, user_text = "user_reply", "user", text
        else:
            self.screen_epoch += 1
            self.current_screen = text
            purpose, prompt_kind, user_text = "screen_commentary", "screen", None
        # Only the streaming policy protects user-reply generations from screen cancellation.
        screen_exempt = bool(self.stream_mode and purpose == "user_reply")
        job = Job(
            job_id=self.next_job_id, policy=self.policy, purpose=purpose, prompt_kind=prompt_kind,
            screen_text=self.current_screen, user_text=user_text, user_epoch=self.user_epoch,
            screen_epoch=self.screen_epoch, trigger_event_index=event_index,
            screen_exempt=screen_exempt, created_t=now,
        )
        self.jobs[job.job_id] = job
        self.next_job_id += 1
        return job

    def _is_stale(self, line: dict, now_epochs=True) -> tuple[bool, bool]:
        stale_user = line["user_epoch"] < self.user_epoch
        stale_screen = (line["screen_epoch"] < self.screen_epoch) and not line["screen_exempt"]
        return stale_user, stale_screen

    def _drop_stale_queued(self):
        if not self.display_queue:
            return
        kept = deque()
        while self.display_queue:
            line = self.display_queue.popleft()
            stale_user, stale_screen = self._is_stale(line)
            if stale_user or stale_screen:
                self.queued_dropped += 1
            else:
                kept.append(line)
        self.display_queue = kept

    def _request_cancel(self, reason: str, now: float):
        job = self.active
        if job is None or job.cancel_requested:
            return
        job.cancel_requested = True
        job.cancel_reason = reason
        job.cancel_request_t = now
        job.cancel_event.set()
        rec = {"t": round(now - self.t0, 4), "job_id": job.job_id, "reason": reason,
               "purpose": job.purpose, "user_epoch": job.user_epoch, "screen_epoch": job.screen_epoch,
               "request_t": now}
        self.cancel_events.append(rec)

    def _start_job(self, job: Job, now: float):
        if self.active is not None:
            raise RuntimeError("attempt to start a second concurrent generation")
        self.active = job
        self.worker = threading.Thread(
            target=self.model.generate_job,
            args=(job, self.out_q, self.stream_mode, self.jobs),
            daemon=True,
        )
        self.worker.start()

    def _set_desired(self, job: Job) -> bool:
        """Install `job` as the single pending job without losing a pending user reply.

        A pending user_reply for the current user epoch has higher priority than
        screen_commentary. This applies to both A4_PREFETCH and
        A4_STREAM_CANCEL_REPLAN, including the cancel-ack window where `active`
        is still finishing after a user interrupt.
        """
        cur = self.desired
        if (
            cur is not None
            and job.purpose == "screen_commentary"
            and cur.purpose == "user_reply"
            and cur.user_epoch >= self.user_epoch
        ):
            self.pending_user_overwrite_blocked_count += 1
            return False
        self.desired = job
        return True

    def _start_desired_if_idle(self, now: float):
        if self.active is None and self.desired is not None and now - self.t0 < self.horizon_s:
            nxt = self.desired
            self.desired = None
            self._start_job(nxt, now)

    # -- schedule handling -------------------------------------------------
    def on_event(self, kind: str, text: str, event_index: int, now: float):
        if self.policy == "A3_BLOCKING":
            job = self._new_job(kind, text, event_index, now)
            job.screen_exempt = False
            if kind == "user":
                self.user_events.append({
                    "index": event_index, "t": round(now - self.t0, 4), "t_abs": now,
                    "epoch": self.user_epoch, "text": text, "job_id": job.job_id,
                })
            else:
                self.screen_events.append({
                    "index": event_index, "t": round(now - self.t0, 4), "t_abs": now,
                    "epoch": self.screen_epoch, "text": text, "job_id": job.job_id,
                })
            self.fifo.append(job)
            if self.active is None and now - self.t0 < self.horizon_s:
                self._start_job(self.fifo.popleft(), now)
            return
        job = self._new_job(kind, text, event_index, now)
        if kind == "user":
            self.user_events.append({
                "index": event_index, "t": round(now - self.t0, 4), "t_abs": now, "epoch": self.user_epoch,
                "text": text, "job_id": job.job_id,
            })
            # Any queued line from an older user epoch is stale (including protected replies to older users).
            self._drop_stale_queued()
            if self.policy == "A4_STREAM_CANCEL_REPLAN" and self.active is not None:
                self._request_cancel("user_interrupt", now)
        else:
            self.screen_events.append({
                "index": event_index, "t": round(now - self.t0, 4), "t_abs": now, "epoch": self.screen_epoch,
                "text": text, "job_id": job.job_id,
            })
            if self.policy == "A4_STREAM_CANCEL_REPLAN" and self.active is not None and not self.active.cancel_requested:
                if self.active.purpose == "user_reply" and self.active.user_epoch == self.user_epoch:
                    self.screen_protected_inflight += 1
                else:
                    self._request_cancel("screen_change", now)
            elif self.policy == "A4_STREAM_CANCEL_REPLAN" and self.active is not None:
                # Already cancel-requested: no extra ack event.
                pass
            if self.policy == "A4_STREAM_CANCEL_REPLAN" and self.active is not None and self.active.cancel_requested:
                if self.active.purpose == "user_reply" and self.active.user_epoch == self.user_epoch and self.active.cancel_reason == "screen_change":
                    self.screen_cancelled_inflight_user_reply += 1
            self._drop_stale_queued()
        self._set_desired(job)
        self._start_desired_if_idle(now)

    def _process_queue(self, now: float):
        while True:
            try:
                item = self.out_q.get_nowait()
            except queue.Empty:
                break
            typ = item[0]
            if typ == "event":
                _, job_id, obj, emit_t, strict_ok = item
                job = self.jobs[job_id]
                if not schema_valid(obj):
                    self.malformed_emitted_events += 1
                    if len(self.malformed_emitted_samples) < 10:
                        self.malformed_emitted_samples.append({"job_id": job_id, "obj": obj, "t": round(emit_t - self.t0, 4)})
                    continue
                line = {
                    "job_id": job_id,
                    "purpose": job.purpose,
                    "prompt_kind": job.prompt_kind,
                    "speaker": obj.get("speaker"),
                    "kind": obj.get("kind"),
                    "text": obj.get("text"),
                    "reply_to": obj.get("reply_to"),
                    "strict_valid": bool(strict_ok),
                    "user_epoch": job.user_epoch,
                    "screen_epoch": job.screen_epoch,
                    "screen_exempt": job.screen_exempt,
                    "emitted_t": emit_t,
                    "emitted_rel": round(emit_t - self.t0, 4),
                    "enqueued_t": now,
                }
                if self.policy != "A3_BLOCKING":
                    su, ss = self._is_stale(line)
                    if su or ss:
                        self.discarded_events.append({**line, "stale_user": su, "stale_screen": ss})
                        continue
                self.display_queue.append(line)
                self.trace_rows.append({"policy": self.policy, "type": "event_emitted", "t": round(emit_t - self.t0, 4),
                                        "job_id": job_id, "purpose": job.purpose, "text": obj.get("text")})
            elif typ == "done":
                _, job_id, summary = item
                job = self.jobs[job_id]
                job.end_t = summary["end_t"]
                self.job_summaries.append(summary)
                if self.worker is not None:
                    self.worker.join(timeout=2.0)
                self.worker = None
                self.active = None
                if job.cancel_requested and summary.get("cancel_ack_ms") is not None:
                    for rec in self.cancel_events:
                        if rec["job_id"] == job_id and "ack_ms" not in rec:
                            rec["ack_ms"] = summary["cancel_ack_ms"]
                            rec["ack_t"] = summary.get("cancel_ack_t")
                self.trace_rows.append({"policy": self.policy, "type": "job_done", "t": round(summary["end_t"] - self.t0, 4),
                                        "job_id": job_id, "duration_ms": summary["duration_ms"],
                                        "cancel_ack_ms": summary.get("cancel_ack_ms"), "parse_failed": summary["parse_failed"]})
                if self.policy == "A3_BLOCKING":
                    if self.fifo and (time.perf_counter() - self.t0) < self.horizon_s:
                        self._start_job(self.fifo.popleft(), time.perf_counter())
                else:
                    if self.desired is not None and (time.perf_counter() - self.t0) < self.horizon_s:
                        nxt = self.desired
                        self.desired = None
                        # If desired was superseded/invalidated by a later event, drop it.
                        su = nxt.user_epoch < self.user_epoch
                        ss = (nxt.screen_epoch < self.screen_epoch) and not nxt.screen_exempt
                        if su or ss:
                            self.dropped_pending_at_horizon += 1
                        else:
                            self._start_job(nxt, time.perf_counter())

    def _display_tick(self, now: float):
        if now < self.next_display_t:
            return
        while self.display_queue:
            line = self.display_queue.popleft()
            su, ss = self._is_stale(line)
            if self.policy != "A3_BLOCKING" and (su or ss):
                self.queued_dropped += 1
                continue
            if not schema_valid(line):
                self.malformed_displayed_events += 1
                if len(self.malformed_displayed_samples) < 10:
                    self.malformed_displayed_samples.append({"job_id": line.get("job_id"), "line": line, "t": round(now - self.t0, 4)})
                continue
            display_t = time.perf_counter()
            rec = dict(line)
            rec["displayed_t"] = display_t
            rec["displayed_rel"] = round(display_t - self.t0, 4)
            rec["stale_user"] = su
            rec["stale_screen"] = ss
            rec["job_start_rel"] = round(self.jobs[line["job_id"]].start_t - self.t0, 4) if self.jobs[line["job_id"]].start_t else None
            self.displayed.append(rec)
            self.trace_rows.append({"policy": self.policy, "type": "displayed", "t": rec["displayed_rel"],
                                    "job_id": line["job_id"], "stale_user": su, "stale_screen": ss,
                                    "reply_to": line.get("reply_to"), "text": line.get("text")})
            self.next_display_t = display_t + PACING_STEP_S
            break

    # -- main run ----------------------------------------------------------
    def run(self) -> dict:
        self.t0 = time.perf_counter()
        while True:
            now = time.perf_counter()
            elapsed = now - self.t0
            # fire due events up to horizon
            while self.schedule_index < len(self.schedule):
                ev = self.schedule[self.schedule_index]
                if elapsed < float(ev["t"]):
                    break
                if elapsed >= self.horizon_s:
                    break
                self.on_event(ev["kind"], ev["text"], self.schedule_index, now)
                self.trace_rows.append({"policy": self.policy, "type": ev["kind"] + "_event", "t": round(now - self.t0, 4),
                                        "text": ev["text"]})
                self.schedule_index += 1
            if elapsed >= self.horizon_s and not self.horizon_hit:
                self.horizon_hit = True
                if self.policy == "A3_BLOCKING":
                    self.dropped_pending_at_horizon += len(self.fifo)
                    self.fifo.clear()
                else:
                    if self.desired is not None:
                        self.dropped_pending_at_horizon += 1
                        self.desired = None
            self._process_queue(now)
            self._display_tick(time.perf_counter())
            if self.horizon_hit and self.active is None and not self.display_queue:
                # For blocking also ensure FIFO is empty (it is cleared at horizon).
                if self.policy != "A3_BLOCKING" or not self.fifo:
                    break
            if elapsed >= self.horizon_s + self.drain_s:
                break
            time.sleep(TICK_S)
        # Bounded cleanup: if a generation somehow still runs, cancel it (not counted as policy cancel).
        if self.active is not None:
            now = time.perf_counter()
            self.active.cleanup_cancel = True
            self.active.cancel_requested = True
            self.active.cancel_reason = "cleanup_timeout"
            self.active.cancel_request_t = now
            self.active.cancel_event.set()
            if self.worker is not None:
                self.worker.join(timeout=5.0)
            self._process_queue(time.perf_counter())
        else:
            time.sleep(0.02)
            self._process_queue(time.perf_counter())
            self._display_tick(time.perf_counter())
        return self.summarize()

    def summarize(self) -> dict:
        active_jobs = [j for j in self.job_summaries if not j.get("cleanup_cancel")]
        durations = [j["duration_ms"] for j in active_jobs if j.get("duration_ms") is not None]
        ttft_events = [j["first_complete_event_ms"] for j in active_jobs if j.get("first_complete_event_ms") is not None]
        ttft_tokens = [j["first_token_ms"] for j in active_jobs if j.get("first_token_ms") is not None]
        cancel_acks = [rec["ack_ms"] for rec in self.cancel_events if rec.get("ack_ms") is not None]
        # User replies: first displayed line from a user_reply job of that user epoch.
        user_results = []
        for u in self.user_events:
            match = next((d for d in self.displayed if d["purpose"] == "user_reply" and d["user_epoch"] == u["epoch"]), None)
            latency_ms = round((match["displayed_t"] - u["t_abs"]) * 1000.0, 2) if match else None
            reply_to_user_tag = bool(match and match.get("reply_to") == "user")
            user_results.append({
                "epoch": u["epoch"], "user_t": u["t"], "job_id": u["job_id"],
                "replied": match is not None, "reply_latency_ms": latency_ms,
                "first_displayed_job_id": match["job_id"] if match else None,
                "first_displayed_t": match["displayed_rel"] if match else None,
                "first_displayed_stale_user": match["stale_user"] if match else None,
                "reply_to_user_tag": reply_to_user_tag,
                "first_displayed_text": match["text"] if match else None,
            })
        reply_lats = [r["reply_latency_ms"] for r in user_results if r["reply_latency_ms"] is not None]
        # Display gaps.
        disp_times = [d["displayed_t"] for d in self.displayed]
        gaps_ms = [round((disp_times[i] - disp_times[i - 1]) * 1000.0, 2) for i in range(1, len(disp_times))]
        gap_min = min(gaps_ms) if gaps_ms else None
        gap_p50 = round(statistics.median(gaps_ms), 2) if gaps_ms else None
        gap_p95 = percentile_nearest_rank(gaps_ms, 95)
        gap_p99 = percentile_nearest_rank(gaps_ms, 99)
        gap_max = max(gaps_ms) if gaps_ms else None
        stale_user_lines = [d for d in self.displayed if d["stale_user"]]
        stale_screen_lines = [d for d in self.displayed if d["stale_screen"]]
        # Consecutive stale-user run.
        run = max_run = 0
        for d in self.displayed:
            if d["stale_user"]:
                run += 1
                max_run = max(max_run, run)
            else:
                run = 0
        # Per-job parse/token metrics.
        parse_failures = sum(1 for j in active_jobs if j["parse_failed"])
        non_cancel_parse_failures = sum(1 for j in active_jobs if j["parse_failed"] and not j.get("cancel_requested"))
        cancel_truncated = sum(1 for j in active_jobs if j.get("cancel_requested") and j["parse_failed"])
        jobs_with_events = sum(1 for j in active_jobs if j["events_emitted"] > 0)
        strict_valid_events = sum(j["strict_valid_events"] for j in active_jobs)
        events_emitted = sum(j["events_emitted"] for j in active_jobs)
        gen_errors = [j for j in active_jobs if j.get("gen_error")]
        display_durations_s = round((max(disp_times) - self.t0) if disp_times else 0.0, 3)
        summary = {
            "policy": self.policy,
            "job_count": len(active_jobs),
            "jobs": active_jobs,
            "cancel_requests": self.cancel_events,
            "cancel_acks_measured_ms": cancel_acks,
            "cancel_ack_count": len(cancel_acks),
            "cancel_ack_median_ms": round(statistics.median(cancel_acks), 2) if cancel_acks else None,
            "cancel_ack_max_ms": max(cancel_acks) if cancel_acks else None,
            "user_events": self.user_events,
            "screen_events": self.screen_events,
            "user_results": user_results,
            "replied_user_count": len(reply_lats),
            "unreplied_user_count": len(user_results) - len(reply_lats),
            "user_reply_latency_ms": reply_lats,
            "user_reply_p50_ms": round(statistics.median(reply_lats), 2) if reply_lats else None,
            "user_reply_p95_ms": percentile_nearest_rank(reply_lats, 95),
            "user_reply_p99_ms": percentile_nearest_rank(reply_lats, 99),
            "user_reply_max_ms": max(reply_lats) if reply_lats else None,
            "generation_duration_ms": durations,
            "generation_duration_median_ms": round(statistics.median(durations), 2) if durations else None,
            "generation_duration_mean_ms": round(statistics.mean(durations), 2) if durations else None,
            "ttft_first_complete_event_ms": ttft_events,
            "ttft_event_median_ms": round(statistics.median(ttft_events), 2) if ttft_events else None,
            "ttft_first_token_ms": ttft_tokens,
            "ttft_token_median_ms": round(statistics.median(ttft_tokens), 2) if ttft_tokens else None,
            "displayed_count": len(self.displayed),
            "displayed": self.displayed,
            "discarded_stale_events": len(self.discarded_events),
            "discarded_stale_event_samples": self.discarded_events[:20],
            "queued_dropped": self.queued_dropped,
            "dropped_pending_at_horizon": self.dropped_pending_at_horizon,
            "stale_user_displayed_count": len(stale_user_lines),
            "stale_screen_displayed_count": len(stale_screen_lines),
            "stale_total_displayed_count": sum(1 for d in self.displayed if d["stale_user"] or d["stale_screen"]),
            "max_consecutive_stale_user": max_run,
            "display_gap_count": len(gaps_ms),
            "display_gaps_ms": gaps_ms,
            "display_gap_min_ms": gap_min,
            "display_gap_p50_ms": gap_p50,
            "display_gap_p95_ms": gap_p95,
            "display_gap_p99_ms": gap_p99,
            "display_gap_max_ms": gap_max,
            "display_gaps_under_250ms": sum(1 for g in gaps_ms if g < 250.0),
            "display_stalls_over_3200ms": sum(1 for g in gaps_ms if g > PACING_MAX_MS),
            "display_duration_after_start_s": display_durations_s,
            "events_emitted_total": events_emitted,
            "strict_valid_events": strict_valid_events,
            "strict_schema_rate": round(strict_valid_events / events_emitted, 4) if events_emitted else None,
            "jobs_with_events": jobs_with_events,
            "parse_failures": parse_failures,
            "non_cancel_parse_failures": non_cancel_parse_failures,
            "cancel_truncated": cancel_truncated,
            "generation_errors": len(gen_errors),
            "malformed_emitted_events": self.malformed_emitted_events,
            "malformed_displayed_events": self.malformed_displayed_events,
            "malformed_emitted_samples": self.malformed_emitted_samples,
            "malformed_displayed_samples": self.malformed_displayed_samples,
            "pending_user_overwrite_blocked_count": self.pending_user_overwrite_blocked_count,
            "screen_protected_inflight_count": self.screen_protected_inflight,
            "screen_cancelled_inflight_user_reply_count": self.screen_cancelled_inflight_user_reply,
            "trace_rows": self.trace_rows,
        }
        return summary


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
def evaluate_gates(per_policy: dict) -> dict:
    a3 = per_policy["A3_BLOCKING"]
    pref = per_policy["A4_PREFETCH"]
    stream = per_policy["A4_STREAM_CANCEL_REPLAN"]

    g1 = (stream["stale_user_displayed_count"] == 0 and
          stream["stale_user_displayed_count"] < a3["stale_user_displayed_count"] and
          a3["stale_user_displayed_count"] > 0)
    # G2 needs a real answered stream reply and lower median than baselines when defined.
    pref_ok = True if pref["user_reply_p50_ms"] is None else (
        stream["user_reply_p50_ms"] is not None and stream["user_reply_p50_ms"] < pref["user_reply_p50_ms"])
    g2 = (stream["replied_user_count"] >= 1
          and stream["unreplied_user_count"] < a3["unreplied_user_count"]
          and stream["user_reply_p50_ms"] is not None
          and a3["user_reply_p50_ms"] is not None
          and stream["user_reply_p50_ms"] < a3["user_reply_p50_ms"]
          and pref_ok)
    ack = stream["cancel_ack_median_ms"]
    g3 = (ack is not None and stream["cancel_ack_count"] >= 1 and ack <= 1000.0)
    g4 = (stream["screen_cancelled_inflight_user_reply_count"] == 0 and
          stream["screen_protected_inflight_count"] >= 1)
    g5 = all(
        p.get("malformed_emitted_events", 0) == 0 and p.get("malformed_displayed_events", 0) == 0
        for p in per_policy.values()
    )
    g6 = all(p["display_gaps_under_250ms"] == 0 for p in per_policy.values())
    gates = {
        "G1_zero_stale_user": {"passed": bool(g1), "stream_stale_user": stream["stale_user_displayed_count"],
                               "blocking_stale_user": a3["stale_user_displayed_count"]},
        "G2_user_reply_latency": {"passed": bool(g2), "stream_p50_ms": stream["user_reply_p50_ms"],
                                  "blocking_p50_ms": a3["user_reply_p50_ms"], "prefetch_p50_ms": pref["user_reply_p50_ms"],
                                  "stream_unreplied": stream["unreplied_user_count"], "blocking_unreplied": a3["unreplied_user_count"]},
        "G3_real_cancel_ack": {"passed": bool(g3), "median_ack_ms": ack, "max_ack_ms": stream["cancel_ack_max_ms"],
                               "count": stream["cancel_ack_count"], "threshold_ms": 1000.0},
        "G4_user_reply_protection": {"passed": bool(g4),
                                     "protected_screen_inflight_count": stream["screen_protected_inflight_count"],
                                     "screen_cancelled_inflight_user_reply": stream["screen_cancelled_inflight_user_reply_count"]},
        "G5_fail_closed_parse": {"passed": bool(g5),
                                 "malformed_emitted_events": sum(p.get("malformed_emitted_events", 0) for p in per_policy.values()),
                                 "malformed_displayed_events": sum(p.get("malformed_displayed_events", 0) for p in per_policy.values()),
                                 "stream_parse_failures": stream["parse_failures"],
                                 "stream_non_cancel_parse_failures": stream["non_cancel_parse_failures"],
                                 "stream_cancel_truncated": stream["cancel_truncated"]},
        "G6_display_pacing": {"passed": bool(g6), "gaps_under_250ms": {k: v["display_gaps_under_250ms"] for k, v in per_policy.items()},
                              "stalls_over_3200ms": {k: v["display_stalls_over_3200ms"] for k, v in per_policy.items()}},
    }
    return {"gates": gates, "all_controller_gates_passed": all(g["passed"] for g in gates.values())}


def build_environment(model_dir: Path) -> tuple[dict, dict]:
    env = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "torch": getattr(torch, "__version__", None) if torch else None,
        "cuda_available": bool(torch.cuda.is_available()) if torch else None,
        "torch_threads": TORCH_THREADS,
        "gpu_used": False,
        "paid_api_calls": 0,
        "paid_api_usd": 0,
        "model_download_network": "weights fetched once into local HuggingFace cache before trial; trial runs offline",
        "ram_total_gb": round(psutil.virtual_memory().total / 1e9, 2) if psutil else None,
        "ram_available_gb_pre_run": round(psutil.virtual_memory().available / 1e9, 2) if psutil else None,
        "run_started_jst": now_jst(),
    }
    try:
        import transformers
        env["transformers"] = getattr(transformers, "__version__", None)
    except Exception:
        env["transformers"] = None
    weights = model_dir / "model.safetensors"
    model = {
        "repo_id": MODEL_ID,
        "revision": MODEL_REVISION,
        "license": MODEL_LICENSE,
        "local_dir": str(model_dir),
        "weights_file": weights.name,
        "weights_sha256": sha256_file(weights) if weights.exists() else None,
        "weights_bytes": weights.stat().st_size if weights.exists() else None,
        "dtype": "float32",
        "device": "cpu",
        "decoding": "greedy (do_sample=false)",
        "max_new_tokens": MAX_NEW_TOKENS,
        "weights_already_cached": True,
    }
    return env, model


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR))
    ap.add_argument("--out", default=str(RESULTS_PATH))
    ap.add_argument("--trace", default=str(RAW_TRACE_PATH))
    ap.add_argument("--threads", type=int, default=TORCH_THREADS)
    args = ap.parse_args()
    model_dir = Path(args.model_dir)
    if not (model_dir / "model.safetensors").exists():
        raise SystemExit(f"Model weights missing at {model_dir}; cannot substitute simulation")
    if not PREREG_PATH.exists():
        raise SystemExit(f"Pre-registration missing: {PREREG_PATH}")

    env, model_meta = build_environment(model_dir)
    print(f"[A4-G3-CPU-REAL] loading {MODEL_ID}@{MODEL_REVISION[:12]} on CPU threads={args.threads}", flush=True)
    model = LocalCpuModel(model_dir, threads=args.threads, max_new_tokens=MAX_NEW_TOKENS)
    print("[A4-G3-CPU-REAL] model loaded; starting policies", flush=True)

    per_policy = {}
    all_trace = []
    for policy in POLICIES:
        print(f"[A4-G3-CPU-REAL] running {policy}", flush=True)
        run = PolicyRun(policy, model)
        summary = run.run()
        per_policy[policy] = summary
        all_trace.extend(summary.pop("trace_rows", []))
        print(f"[A4-G3-CPU-REAL] {policy} done: jobs={summary['job_count']} displayed={summary['displayed_count']} "
              f"user_replied={summary['replied_user_count']}/{len(summary['user_results'])} "
              f"stale_user={summary['stale_user_displayed_count']} "
              f"ttft_med={summary['ttft_event_median_ms']} reply_p50={summary['user_reply_p50_ms']} "
              f"cancel_med={summary['cancel_ack_median_ms']}", flush=True)

    gate_eval = evaluate_gates(per_policy)
    env["run_finished_jst"] = now_jst()
    env["ram_available_gb_post_run"] = round(psutil.virtual_memory().available / 1e9, 2) if psutil else None
    result = {
        "schema": "engawa-a4-g3-cpu-real-results-v1",
        "experiment_id": "A4-G3-CPU-REAL-001",
        "goal_id": "G3",
        "generated_jst": now_jst(),
        "evidence_label": "REAL local CPU execution of a small 0.5B instruct model; bounded smoke trial; NOT representative of Qwen3-8B/L4 or device; G3 NOT ACHIEVED",
        "failure_record": {
            "primary_agent_failure": "Primary research-4 agent's turn was stopped: it was not done after 1h 30m (cycle 4, thread workflow:9f83c8307e359d346dc3389da82958c3c5592bf638815bd57d168f917e635331; result=null; no experiment output).",
            "retry_scope": "Smaller bounded CPU-only retry: 3 policies x 1 run x 7 scheduled events (3 user, 4 screen) with a real local 0.5B CPU model; no GPU, no paid API, no virtual clock, no assumed TTFT/cancel latency.",
            "alternative_method": "Replaced further virtual-time trace replay with a real local Qwen2.5-0.5B-Instruct CPU runtime: real token streaming (TextIteratorStreamer), real cooperative in-flight cancellation (StoppingCriteria + threading.Event), real display pacing, and explicit screen-stale vs user-stale epoch tags. User-reply generations are protected from screen-change cancellation.",
        },
        "preregistration": {"path": str(PREREG_PATH.relative_to(MCD_ROOT)).replace("\\", "/"), "exists": True},
        "environment": env,
        "model": model_meta,
        "schedule": SCHEDULE,
        "horizon_seconds": HORIZON_S,
        "drain_seconds": DRAIN_S,
        "display_pacing": {"min_ms": PACING_MIN_MS, "stall_over_ms": PACING_MAX_MS, "step_ms": PACING_STEP_S * 1000, "tick_ms": TICK_S * 1000},
        "policies": per_policy,
        "gate_evaluation": gate_eval,
        "achieved_claim": False,
        "achieved_reason": "A 0.5B CPU smoke trial with 3 user messages and 4 screen changes per policy cannot prove G3 across representative models/devices, naturalness or screen-fit. G3 remains RESEARCHING; real Qwen3-8B/L4 or device validation is still required.",
        "gpu_used": False,
        "gpu_session": "none",
        "paid_api_usd": 0,
    }
    write_json(Path(args.out), result)
    with open(args.trace, "w", encoding="utf-8") as f:
        for row in all_trace:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("[A4-G3-CPU-REAL] gates:", json.dumps({k: v["passed"] for k, v in gate_eval["gates"].items()},
                                                ensure_ascii=False), "all=", gate_eval["all_controller_gates_passed"], flush=True)
    print(f"[A4-G3-CPU-REAL] wrote {args.out}", flush=True)


if __name__ == "__main__":
    main()
