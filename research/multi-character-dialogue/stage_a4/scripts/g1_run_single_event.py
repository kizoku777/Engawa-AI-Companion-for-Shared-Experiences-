#!/usr/bin/env python3
"""G1-A4-E1 dedicated single-event runner (protocol-conformance patched).

This script is the G1-A4-E1 execution path. It:
- loads the 16 explicitly authored held-out contexts via
  g1_authored_contexts.make_g1_contexts() (g1_c001..g1_c016), never the legacy
  a3_contexts cycling grid;
- generates ONE unconstrained utterance per call (events_per_call=1, no
  multi-event one-shot generation, no schema/grammar constrained decoding);
- uses float16 compute only on T4/L4 (any non-float16 request is rejected);
- renders C_normal WITHOUT relationship/shared-memory/history scaffolding,
  while D_A3 and D_A4 are stateful and receive accumulated prior-turn dialogue
  history across turns 0 -> 1 -> 2;
- enforces D_A4's preregistered near-duplicate 0.80 guard (Jaccard >= 0.80 or
  containment >= 0.90) with bounded rejection sampling and fail-closed hiding
  when all retries still violate the guard;
- hashes g1_preregistration.json before model loading and records it in the
  output summary; and
- renders dialogues with method names hidden for judge/human consumption.

Running this script performs model inference and requires explicit GPU
authorization. Importing it and calling its pure helpers is CPU-only.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]
for _p in (HERE, RESEARCH_DIR / "stage_a3" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_failure_audit as audit  # noqa: E402
from g1_authored_contexts import make_g1_contexts  # noqa: E402
from g1_visibility import visible_events_for_row  # noqa: E402

PREREG_PATH = STAGE_A4 / "results" / "g1_preregistration.json"
METHODS = ("C_normal", "D_A3", "D_A4")
STATEFUL_METHODS = ("D_A3", "D_A4")
MAX_NEW_TOKENS_LIMIT = 160
EVENTS_PER_CALL = 1
USER_TEXTS_CYCLE = ("それ、今どういうこと？", "今のキャラ誰？", "次はどうするの？")
NEAR_DUPLICATE_GUARD = 0.80
NEAR_DUPLICATE_CONTAINMENT_GUARD = 0.90
MAX_NEAR_DUPLICATE_RETRIES = 2
_JSON_OBJ_RE = re.compile(r"\{.*\}", re.S)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hash_prereg(prereg_path: Path = PREREG_PATH) -> dict:
    data = json.loads(prereg_path.read_text(encoding="utf-8"))
    return {
        "path": prereg_path.relative_to(REPO_ROOT).as_posix() if prereg_path.is_relative_to(REPO_ROOT) else str(prereg_path),
        "sha256": sha256_file(prereg_path),
        "goal_id": data.get("goal_id"),
        "goal_status": data.get("goal_status"),
        "events_per_call": data.get("experiment", {}).get("generation_protocol", {}).get("events_per_call"),
    }


def validate_protocol(prereg: dict) -> dict:
    proto = prereg.get("experiment", {}).get("generation_protocol", {})
    if proto.get("events_per_call") != EVENTS_PER_CALL:
        raise AssertionError("prereg events_per_call must be 1")
    if proto.get("no_schema_fsm") is not True:
        raise AssertionError("prereg must forbid schema/FSM constrained decoding")
    if proto.get("no_multi_event_oneshot") is not True:
        raise AssertionError("prereg must forbid multi-event one-shot generation")
    if proto.get("max_new_tokens_max") != MAX_NEW_TOKENS_LIMIT:
        raise AssertionError("prereg max_new_tokens_max must be 160")
    fresh = prereg.get("experiment", {}).get("fresh_held_out_contexts", {})
    expected_ids = [f"g1_c{i:03d}" for i in range(1, 17)]
    if fresh.get("n_contexts") != 16 or fresh.get("context_ids") != expected_ids:
        raise AssertionError("prereg must name the 16 fresh g1_c001..g1_c016 contexts")
    return proto


def load_contexts(n_ctx: int = 16) -> list[dict]:
    contexts = make_g1_contexts()
    ids = [c["context_id"] for c in contexts]
    if ids != [f"g1_c{i:03d}" for i in range(1, 17)]:
        raise AssertionError(f"unexpected G1 context ids: {ids}")
    if not (1 <= int(n_ctx) <= len(contexts)):
        raise ValueError(f"n_ctx must be 1..{len(contexts)}; got {n_ctx}")
    return contexts[: int(n_ctx)]


def resolve_compute_dtype(torch_module, requested: str = "float16"):
    """Force float16 compute. Reject any non-float16 (including low-precision bf16)."""
    name = str(requested).strip().lower().replace("torch.", "")
    if name not in ("float16", "fp16", "half"):
        raise ValueError(f"G1 protocol forces float16 compute; rejected dtype={requested!r}")
    dtype = getattr(torch_module, "float16", None)
    if dtype is None:
        raise ValueError("torch.float16 unavailable")
    return dtype


def new_conversation_state() -> dict:
    """Fresh state for one (method, context) dialogue across turns 0->1->2."""
    return {"history": []}


def initial_run_state(contexts: list[dict], methods: tuple[str, ...] = METHODS) -> dict:
    return {m: {c["context_id"]: new_conversation_state() for c in contexts} for m in methods}


def history_utterance_texts(state_ctx: dict | None) -> list[str]:
    texts: list[str] = []
    for entry in (state_ctx or {}).get("history", []):
        for ev in entry.get("parsed") or []:
            if isinstance(ev, dict) and str(ev.get("text") or "").strip():
                texts.append(str(ev["text"]).strip())
    return texts


def format_history_lines(history: list[dict] | None) -> list[str]:
    lines: list[str] = []
    for entry in history or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("user_text"):
            lines.append(f"ユーザー: {entry['user_text']}")
        for ev in entry.get("parsed") or []:
            if isinstance(ev, dict) and str(ev.get("text") or "").strip():
                lines.append(f"{ev.get('speaker', 'A')}: {str(ev['text']).strip()}")
    return lines


def record_turn(
    state_ctx: dict,
    method: str,
    turn: int,
    user_text: str | None,
    parsed: list[dict] | None,
) -> None:
    """Append a completed turn to D_A3/D_A4 state history. C_normal is stateless."""
    if method not in STATEFUL_METHODS:
        return
    state_ctx.setdefault("history", []).append(
        {
            "turn": int(turn),
            "user_text": user_text,
            "parsed": copy.deepcopy(parsed or []),
        }
    )


def near_duplicate_violation(
    text: str,
    prior_texts: list[str] | None,
    *,
    jaccard_threshold: float = NEAR_DUPLICATE_GUARD,
    containment_threshold: float = NEAR_DUPLICATE_CONTAINMENT_GUARD,
) -> bool:
    """True when text is a near-duplicate of any prior utterance under the 0.80 guard."""
    if not str(text or "").strip():
        return False
    for prior in prior_texts or []:
        if audit.jaccard(text, prior) >= jaccard_threshold:
            return True
        if audit.containment(text, prior) >= containment_threshold:
            return True
    return False


def build_single_event_prompt(
    ctx: dict,
    event: dict,
    user_text: str | None,
    method: str,
    history: list[dict] | None = None,
) -> str:
    """Condition-faithful single-utterance prompt.

    C_normal: baseline prompt with NO relationship, shared-memory or history
    scaffolding. D_A3/D_A4: state-engine prompts carrying relationship,
    shared memories and accumulated prior-turn dialogue history.
    D_A4 additionally instructs anti-repetition under the 0.80 guard.
    """
    if method not in METHODS:
        raise ValueError(f"unknown method: {method}")
    lines = [
        f"キャラクターA: {ctx['persona_a']}",
        f"キャラクターB: {ctx['persona_b']}",
    ]
    if method in STATEFUL_METHODS:
        lines.extend(
            [
                f"関係: {ctx['relationship_stage']}",
                f"場面: {ctx['scene']['world']}",
                f"現在の画面: {event.get('description', '')}",
                f"共有記憶: {' / '.join(m.get('text', '') for m in ctx.get('memories', []))}",
            ]
        )
        hist_lines = format_history_lines(history)
        if hist_lines:
            lines.append("これまでの会話:")
            lines.extend(hist_lines)
        else:
            lines.append("これまでの会話: なし")
    else:
        # C_normal: deliberately no relationship, no shared memory, no history.
        lines.extend(
            [
                f"場面: {ctx['scene']['world']}",
                f"現在の画面: {event.get('description', '')}",
            ]
        )
    lines.append(f"ユーザーの最新発言: {user_text if user_text else 'なし'}")
    if user_text:
        lines.append("ユーザーの最新発言に、最初の発言として直接答えてください。")
    else:
        lines.append("画面の出来事への短い反応を一つだけ返してください。")
    if method == "C_normal":
        lines.append("自然な短い掛け合いの次の一言を一つだけ生成してください。")
    elif method == "D_A3":
        lines.append("共有記憶と関係性を踏まえ、自然な短い次の一言を一つだけ生成してください。")
    else:
        lines.append(
            "簡潔で自然な掛け合いを保ち、直前までの発言の反復（類似度0.80以上）を避けて次の一言を一つだけ生成してください。"
        )
    lines.append("未来の出来事は捏造しない。説明・メタ発言・JSON・スキーマ名・話者ラベルは出力しない。")
    lines.append("発言本文のみを1行で出力（話者ラベル・引用符・コードフェンス禁止）。")
    return "\n".join(lines)


def default_user_text(turn: int, context_index: int) -> str | None:
    """Preregistered user-turn schedule: one user utterance on turn 1/2 every third context."""
    return USER_TEXTS_CYCLE[turn % 3] if (turn > 0 and context_index % 3 == 0) else None


def simulate_prompt_state_snapshots(
    contexts: list[dict],
    method: str,
    *,
    turns: int = 3,
    canned_texts: list[str] | None = None,
) -> list[dict]:
    """Deterministic CPU snapshot of prompts/state across turns 0->1->2 (no model)."""
    if method not in METHODS:
        raise ValueError(f"unknown method: {method}")
    state = initial_run_state(contexts, (method,))
    snapshots: list[dict] = []
    seq = 0
    for turn in range(int(turns)):
        for i, ctx in enumerate(contexts):
            ev = ctx["events"][turn]
            user_text = default_user_text(turn, i)
            st = state[method][ctx["context_id"]]
            history = st["history"] if method in STATEFUL_METHODS else []
            prompt = build_single_event_prompt(ctx, ev, user_text, method, history=history)
            snapshots.append(
                {
                    "context_id": ctx["context_id"],
                    "method": method,
                    "turn": turn,
                    "user_text": user_text,
                    "history_len_before": len(history),
                    "history_utterances_before": history_utterance_texts(st),
                    "prompt": prompt,
                }
            )
            if canned_texts:
                text = canned_texts[seq % len(canned_texts)]
            else:
                text = f"場面に合わせた自然な一言{seq + 1}ですよ。"
            seq += 1
            parsed = [
                {
                    "speaker": "A" if turn % 2 == 0 else "B",
                    "kind": "dialogue",
                    "text": text,
                    "reply_to": "user" if user_text else None,
                }
            ]
            record_turn(st, method, turn, user_text, parsed)
    return snapshots


def parse_single_utterance(raw: str, fallback_speaker: str = "A") -> list[dict]:
    """Parse one generated utterance into the single-event record shape."""
    text = str(raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    speaker = fallback_speaker
    m = re.match(r"^\s*([AB])\s*[:：]\s*(.+)$", text, flags=re.S)
    if m:
        speaker, text = m.group(1), m.group(2).strip()
    text = text.strip().strip('"').strip("「」").strip()
    if not text:
        return []
    return [
        {
            "speaker": speaker if speaker in ("A", "B") else "A",
            "kind": "dialogue",
            "text": text.splitlines()[0].strip()[:200],
            "reply_to": None,
        }
    ]


def render_blinded_dialogue(rows: list[dict]) -> str:
    """Render only visible spoken utterances; hide method names and parse metadata."""
    lines: list[str] = []
    for row in sorted(rows, key=lambda r: int(r.get("turn", 0))):
        if row.get("user_text"):
            lines.append(f"ユーザー: {row['user_text']}")
        for ev in visible_events_for_row(row):
            if ev.get("text"):
                lines.append(f"{ev.get('speaker', 'A')}: {ev['text']}")
    return "\n".join(lines)


def _load_teacher(model_name: str, load_4bit: bool):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    dtype = resolve_compute_dtype(torch, "float16")
    tok = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    tok.padding_side = "left"
    kw = {"device_map": "auto", "trust_remote_code": True, "torch_dtype": dtype}
    if load_4bit:
        from transformers import BitsAndBytesConfig

        kw["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_compute_dtype=dtype,
            bnb_4bit_quant_type="nf4",
        )
    model = AutoModelForCausalLM.from_pretrained(model_name, **kw)
    model.eval()
    return tok, model, dtype


def _generate_batch(tok, model, prompts: list[str], max_new_tokens: int, temperature: float, top_p: float):
    import torch

    chats = []
    for p in prompts:
        msgs = [{"role": "user", "content": p}]
        try:
            chats.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False))
        except TypeError:
            chats.append(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True))
    inp = tok(chats, return_tensors="pt", padding=True, truncation=True, max_length=1024).to(model.device)
    t0 = time.time()
    with torch.no_grad():
        gen = model.generate(
            **inp,
            max_new_tokens=max_new_tokens,
            do_sample=True,
            temperature=temperature,
            top_p=top_p,
            repetition_penalty=1.07,
            pad_token_id=tok.pad_token_id,
            eos_token_id=tok.eos_token_id,
        )
    dt = time.time() - t0
    new = gen[:, inp["input_ids"].shape[1]:]
    texts = tok.batch_decode(new, skip_special_tokens=True)
    out = []
    for k, raw in enumerate(texts):
        tin = int((inp["input_ids"][k] != tok.pad_token_id).sum().item())
        tout = int((new[k] != tok.pad_token_id).sum().item())
        out.append({"raw": raw, "tokens_in": tin, "tokens_out": tout, "seconds": round(dt / len(prompts), 3)})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--n-ctx", type=int, default=16)
    ap.add_argument("--max-new-tokens", type=int, default=160)
    ap.add_argument("--temperature", type=float, default=0.85)
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--batch-size", type=int, default=1)
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--prereg", default=str(PREREG_PATH))
    ap.add_argument("--expected-prereg-sha256", default=None)
    args = ap.parse_args()

    if not (1 <= args.max_new_tokens <= MAX_NEW_TOKENS_LIMIT):
        raise ValueError(f"max_new_tokens must be 1..{MAX_NEW_TOKENS_LIMIT}")
    if not (1 <= args.batch_size <= 2):
        raise ValueError("pilot batch_size must be 1 or 2")
    prereg_path = Path(args.prereg)
    prereg_hash = hash_prereg(prereg_path)
    if args.expected_prereg_sha256 and args.expected_prereg_sha256 != prereg_hash["sha256"]:
        raise SystemExit("prereg SHA-256 mismatch; refusing to run")
    prereg = json.loads(prereg_path.read_text(encoding="utf-8"))
    validate_protocol(prereg)
    contexts = load_contexts(args.n_ctx)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    tok, model, dtype = _load_teacher(args.model, args.load_4bit)
    rows_written = 0
    guard_rejections = 0
    guard_unresolved = 0
    state = initial_run_state(contexts)
    t0 = time.time()
    for method in METHODS:
        for turn in range(3):
            prompts, meta = [], []
            for i, ctx in enumerate(contexts):
                ev = ctx["events"][turn]
                user_text = default_user_text(turn, i)
                st = state[method][ctx["context_id"]]
                history = st["history"] if method in STATEFUL_METHODS else []
                prompts.append(build_single_event_prompt(ctx, ev, user_text, method, history=history))
                meta.append((ctx, ev, user_text, len(history)))
            for bi in range(0, len(prompts), args.batch_size):
                batch_prompts = prompts[bi:bi + args.batch_size]
                batch_meta = meta[bi:bi + args.batch_size]
                gens = _generate_batch(tok, model, batch_prompts, args.max_new_tokens, args.temperature, args.top_p)
                for (ctx, ev, user_text, history_len_before), g in zip(batch_meta, gens):
                    parsed = parse_single_utterance(g["raw"], fallback_speaker="A" if turn % 2 == 0 else "B")
                    if parsed and user_text:
                        parsed[0]["reply_to"] = "user"
                    guard_info = None
                    displayed = parsed
                    if method == "D_A4":
                        st = state[method][ctx["context_id"]]
                        prior_texts = history_utterance_texts(st)
                        retries = 0
                        while (
                            parsed
                            and near_duplicate_violation(parsed[0].get("text", ""), prior_texts)
                            and retries < MAX_NEAR_DUPLICATE_RETRIES
                        ):
                            guard_rejections += 1
                            retries += 1
                            retry_prompt = (
                                build_single_event_prompt(ctx, ev, user_text, method, history=st["history"])
                                + "\n直前までの発言と似た言い回しは使わず、別の内容で一文だけ返してください。"
                            )
                            g = _generate_batch(
                                tok, model, [retry_prompt], args.max_new_tokens, args.temperature, args.top_p
                            )[0]
                            parsed = parse_single_utterance(g["raw"], fallback_speaker="A" if turn % 2 == 0 else "B")
                            if parsed and user_text:
                                parsed[0]["reply_to"] = "user"
                        violated = bool(
                            parsed and near_duplicate_violation(parsed[0].get("text", ""), prior_texts)
                        )
                        if violated:
                            guard_unresolved += 1
                            displayed = []
                        guard_info = {
                            "threshold": NEAR_DUPLICATE_GUARD,
                            "containment_threshold": NEAR_DUPLICATE_CONTAINMENT_GUARD,
                            "prior_utterances": len(prior_texts),
                            "retries": retries,
                            "violation_unresolved": violated,
                            "passed": not violated,
                        }
                    rec = {
                        "context_id": ctx["context_id"],
                        "context_split": None,
                        "method": method,
                        "turn": turn,
                        "user_text": user_text,
                        "event": ev,
                        "raw": g["raw"][:2000],
                        "parsed": parsed,
                        "displayed_this_turn": displayed,
                        "history_scaffold_enabled": method in STATEFUL_METHODS,
                        "history_len_before": history_len_before,
                        "near_duplicate_guard": guard_info,
                        "tokens_in": g["tokens_in"],
                        "tokens_out": g["tokens_out"],
                        "seconds": g["seconds"],
                        "events_per_call": EVENTS_PER_CALL,
                        "compute_dtype": "float16",
                    }
                    with open(out, "a", encoding="utf-8", newline="\n") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    rows_written += 1
                    record_turn(state[method][ctx["context_id"]], method, turn, user_text, displayed)
            print("G1_SINGLE_EVENT", method, "turn", turn, "rows", rows_written, flush=True)

    summary = {
        "schema": "engawa-g1-single-event-run-v1",
        "experiment_id": "G1-A4-E1",
        "status": "COMPLETED_SINGLE_EVENT_OUTPUTS_NOT_YET_EVALUATED",
        "goal_status": "RESEARCHING",
        "passed": False,
        "achieved": False,
        "achieved_claim": False,
        "g1_evidence": False,
        "gpu_used": True,
        "events_per_call": EVENTS_PER_CALL,
        "schema_fsm_used": False,
        "g10_coupled": False,
        "compute_dtype": "float16",
        "max_new_tokens": args.max_new_tokens,
        "temperature": args.temperature,
        "top_p": args.top_p,
        "batch_size": args.batch_size,
        "model": args.model,
        "n_contexts": len(contexts),
        "context_ids": [c["context_id"] for c in contexts],
        "records": rows_written,
        "stateful_methods": list(STATEFUL_METHODS),
        "stateless_methods": ["C_normal"],
        "near_duplicate_guard": {
            "threshold": NEAR_DUPLICATE_GUARD,
            "containment_threshold": NEAR_DUPLICATE_CONTAINMENT_GUARD,
            "max_retries": MAX_NEAR_DUPLICATE_RETRIES,
            "rejections": guard_rejections,
            "unresolved": guard_unresolved,
        },
        "prereg_sha256": prereg_hash["sha256"],
        "load_and_run_seconds": round(time.time() - t0, 1),
    }
    Path(str(out).replace(".jsonl", ".summary.json")).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print("G1_SINGLE_EVENT_DONE", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
