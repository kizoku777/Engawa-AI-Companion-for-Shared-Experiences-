#!/usr/bin/env python3
"""G1-RERANK-ALT-001: training-free inference-time candidate reranking policy.

This is a separate, preregistered alternative baseline from G1-A4-E1. It uses a
concise C_normal-style single-utterance prompt (no JSON events wrapper and no
grammar/schema constrained decoding), a hard reply-first postcondition on
user-present turns, and K sampled candidates per turn reranked by a
deterministic screening score rejecting:
- near-duplicate repetition (bigram Jaccard/containment >= 0.80 guard),
- known example mimicry,
- prompt/meta leakage,
- user echo,
- fragmented endings, and
- on user-present turns, candidates with no explicit reply signal.

Pure policy helpers are CPU-only; model execution is a separate authorized step.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A4 = HERE.parent
RESEARCH_DIR = STAGE_A4.parent
REPO_ROOT = RESEARCH_DIR.parents[1]
for _p in (HERE, RESEARCH_DIR / "stage_a3" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import g1_failure_audit as audit  # noqa: E402

DEFAULT_TAXONOMY = STAGE_A4 / "results" / "g1_rejection_taxonomy.json"
PREREG_PATH = STAGE_A4 / "results" / "g1_rerank_alt_preregistration.json"

K_CANDIDATES = 4
DECODING = {
    "temperature": 0.85,
    "top_p": 0.95,
    "max_new_tokens": 160,
    "repetition_penalty": 1.07,
    "do_sample": True,
}
SEEDS = [20261222, 20261223, 20261224, 20261225]
NEAR_DUPLICATE_GUARD = 0.80
NEAR_DUPLICATE_CONTAINMENT_GUARD = 0.90
MIN_CHARS = 4
MAX_CHARS = 120
_REPLY_CUE_MARKERS = ("。", "！", "？", "ね", "よ", "よ。", "かな", "だよ", "です", "ます", "ね。", "よ。")


def load_taxonomy(path: Path = DEFAULT_TAXONOMY) -> tuple[dict, list]:
    taxonomy = json.loads(path.read_text(encoding="utf-8"))
    return taxonomy, audit.compile_meta_patterns(taxonomy)


def build_rerank_prompt(ctx: dict, event: dict, user_text: str | None) -> str:
    """Concise C_normal-style single-utterance prompt: no JSON events wrapper."""
    lines = [
        f"キャラクターA: {ctx['persona_a']}",
        f"キャラクターB: {ctx['persona_b']}",
        f"場面: {ctx['scene']['world']}",
        f"現在の画面: {event.get('description', '')}",
        f"ユーザーの最新発言: {user_text if user_text else 'なし'}",
        "この場面での短い自然な発言を、次の一言として一つだけ生成してください。",
        "未来の出来事は捏造しない。説明・メタ発言・JSON・スキーマ名・話者ラベルは出力しない。",
    ]
    if user_text:
        lines.append("ユーザーの問いには、この一文で直接答えてください（オウム返しは禁止）。")
    return "\n".join(lines)


def _content_chars(text: str) -> set[str]:
    return {ch for ch in audit.norm_text(text) if ch not in "、。！？!?「」『』（）()・…ー〜~"}


def explicit_reply_signal(text: str, user_text: str | None, thresholds: dict) -> bool:
    """Deterministic signal that a candidate contains reply content rather than a non-answer/echo."""
    if not user_text:
        return False
    if audit.user_echo_hit(text, user_text, thresholds):
        return False
    if not audit.ends_sentence_final(text):
        return False
    overlap = _content_chars(text) & _content_chars(user_text)
    if overlap:
        return True
    # Natural answers often open with affirmation or end in a response predicate.
    if text.startswith(("はい", "いいえ", "うん", "そう", "大丈夫", "もちろん", "まだ", "もう", "無理", "できます", "できない")):
        return True
    if text.endswith(("だよ。", "なんだよ。", "かな。", "でしょう。", "ない。", "ある。")):
        return True
    return False


def screen_candidate(
    text: str,
    *,
    prior_texts: list[str] | None = None,
    user_text: str | None = None,
    taxonomy: dict | None = None,
    compiled: list | None = None,
    context_text: str = "",
    require_explicit_reply: bool | None = None,
) -> dict:
    """Score one candidate and report hard rejection reasons."""
    if taxonomy is None or compiled is None:
        taxonomy, compiled = load_taxonomy()
    th = taxonomy["thresholds"]
    prior_texts = list(prior_texts or [])
    t = str(text or "").strip().strip('"').strip("「」").strip()
    violations: list[str] = []
    if not t:
        violations.append("empty")
    if len(t) < MIN_CHARS or len(t) > MAX_CHARS:
        violations.append("length_out_of_range")
    if t and not audit.ends_sentence_final(t):
        violations.append("fragmented_ending")
    mimic = audit.example_mimicry_kind(t, taxonomy) if t else None
    if mimic:
        violations.append("example_mimicry")
    if t and audit.meta_leakage_matches(t, compiled):
        violations.append("prompt_meta_leakage")
    if t and user_text and audit.user_echo_hit(t, user_text, th):
        violations.append("user_echo")
    near_dup = False
    for p in prior_texts:
        jac = audit.jaccard(t, p)
        cont = audit.containment(t, p)
        if jac >= NEAR_DUPLICATE_GUARD or cont >= NEAR_DUPLICATE_CONTAINMENT_GUARD:
            near_dup = True
            break
    if near_dup:
        violations.append("near_duplicate_0.80_guard")

    reply_signal = explicit_reply_signal(t, user_text, th) if user_text else False
    if require_explicit_reply is None:
        require_explicit_reply = bool(user_text)
    if require_explicit_reply and user_text and not reply_signal:
        violations.append("no_explicit_reply_signal")

    # Deterministic additive score: reward explicit reply + context grounding, penalize verbosity/echo-ish overlap.
    score = 0.0
    if t:
        score += 1.0
        if 8 <= len(t) <= 45:
            score += 0.8
        if audit.ends_sentence_final(t):
            score += 0.6
        if not audit.intra_repetition(t, th):
            score += 0.4
        if context_text:
            jac_ctx = audit.jaccard(t, context_text)
            if 0.02 <= jac_ctx <= 0.45:
                score += 0.7
            elif jac_ctx > 0.60:
                score -= 0.5
        if user_text:
            if reply_signal:
                score += 2.0
            jac_u = audit.jaccard(t, user_text)
            if 0.05 <= jac_u < th["user_echo_jaccard"]:
                score += 0.8
            if jac_u >= th["user_echo_jaccard"]:
                score -= 1.5
    for i, v in enumerate(sorted(violations)):
        score -= 10.0 + i
    return {
        "text": t,
        "score": round(score, 4),
        "accepted": not violations,
        "violations": sorted(violations),
        "signals": {
            "explicit_reply_signal": reply_signal,
            "requires_explicit_reply": bool(require_explicit_reply),
            "ends_sentence_final": bool(t) and audit.ends_sentence_final(t),
        },
    }


def rerank_candidates(
    candidates: list[str],
    *,
    user_text: str | None = None,
    prior_texts: list[str] | None = None,
    context_text: str = "",
    taxonomy: dict | None = None,
    compiled: list | None = None,
    k_select: int = 1,
) -> dict:
    """Deterministically screen and rank candidates; first selected must pass reply-first postcondition."""
    if taxonomy is None or compiled is None:
        taxonomy, compiled = load_taxonomy()
    prior = list(prior_texts or [])
    screened = []
    for cand in candidates:
        res = screen_candidate(
            cand,
            prior_texts=prior,
            user_text=user_text,
            taxonomy=taxonomy,
            compiled=compiled,
            context_text=context_text,
            require_explicit_reply=bool(user_text),
        )
        screened.append(res)
    ranked = sorted(screened, key=lambda r: (r["accepted"], r["score"], -len(r["text"]), r["text"]), reverse=True)
    selected: list[dict] = []
    for r in ranked:
        if len(selected) >= int(k_select):
            break
        if not r["accepted"]:
            continue
        if any(
            audit.jaccard(r["text"], s["text"]) >= NEAR_DUPLICATE_GUARD
            or audit.containment(r["text"], s["text"]) >= NEAR_DUPLICATE_CONTAINMENT_GUARD
            for s in selected
        ):
            continue
        selected.append(r)
    fallback_used = not selected and bool(ranked)
    if fallback_used:
        selected = [ranked[0]]
    return {
        "user_text": user_text,
        "k_candidates": len(candidates),
        "candidates": ranked,
        "selected": selected,
        "hard_reply_first_postcondition_satisfied": (
            all(r["signals"]["explicit_reply_signal"] for r in selected) if user_text else True
        ),
        "fallback_used": fallback_used,
        "near_duplicate_guard": NEAR_DUPLICATE_GUARD,
    }


def validate_rerank_prereg(path: Path = PREREG_PATH) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["schema"] == "engawa-g1-rerank-alt-preregistration-v1"
    assert d["experiment_id"] == "G1-RERANK-ALT-001"
    assert d["goal_status"] == "RESEARCHING"
    assert d["passed"] is False and d["achieved"] is False and d["achieved_claim"] is False
    assert d["separate_from_g1_a4_e1"] is True
    c = d["policy"]
    assert c["K_candidates"] == K_CANDIDATES
    assert c["near_duplicate_guard"] == NEAR_DUPLICATE_GUARD
    assert c["hard_reply_first_postcondition_on_user_turns"] is True
    assert c["no_json_events_wrapper"] is True
    assert c["no_schema_fsm"] is True
    assert c["decoding"] == DECODING
    assert c["seeds"] == SEEDS
    assert len(d["held_out_contexts"]["context_ids"]) == 16
    return d


__all__ = [
    "DECODING",
    "K_CANDIDATES",
    "NEAR_DUPLICATE_GUARD",
    "SEEDS",
    "build_rerank_prompt",
    "explicit_reply_signal",
    "load_taxonomy",
    "rerank_candidates",
    "screen_candidate",
    "validate_rerank_prereg",
]
