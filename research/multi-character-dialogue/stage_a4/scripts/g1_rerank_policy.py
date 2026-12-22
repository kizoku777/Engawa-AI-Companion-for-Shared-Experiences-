#!/usr/bin/env python3
"""G1-RERANK-ALT-001: training-free inference-time candidate reranking policy.

This is a separate, preregistered alternative baseline from G1-A4-E1. It uses a
concise C_normal-style single-utterance prompt (no JSON events wrapper, no
history/relationship/memory scaffolding and no grammar/schema constrained
decoding), a hard reply-first postcondition on user-present turns, and K
sampled candidates per turn reranked by a deterministic screening score
rejecting:
- near-duplicate repetition (bigram Jaccard/containment >= 0.80 guard),
- known example mimicry,
- prompt/meta leakage,
- user echo,
- fragmented endings, and
- on user-present turns, candidates with no explicit reply signal.

explicit_reply_signal() rejects overlaps made only of Japanese particles /
function characters and requires content-morpheme, kanji, katakana or
question-type evidence. Candidates are ordered exactly as preregistered:
score descending, accepted first, longer text first, then lexical ascending.

Pure policy helpers are CPU-only; model execution is a separate authorized step.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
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
EXPECTED_CONDITIONS = ("C_normal", "D_A3", "D_A4", "D_RERANK_ALT")
EXPECTED_TOTAL_CALLS_IF_SCALED = 16 * 3 * (1 + 1 + 1 + K_CANDIDATES)  # 336

# Japanese particles / auxiliaries / function words / demonstratives used only
# to prevent function-character-only overlap from masquerading as a reply.
FUNCTION_WORDS = sorted(
    {
        "は", "が", "を", "に", "で", "と", "も", "や", "へ", "か", "ね", "よ", "な", "だ", "ぞ", "さ", "て", "の",
        "です", "ます", "でした", "ました", "でしょう", "でしょうか", "ですか", "ますか", "ませんか", "ましたか",
        "ない", "なかった", "ません", "ある", "あった", "いる", "いた", "して", "してる", "してます", "する", "した",
        "します", "しない", "こと", "もの", "ため", "よう", "そう", "どう", "これ", "それ", "あれ", "この", "その",
        "あの", "ここ", "そこ", "あそこ", "どこ", "だれ", "誰", "なに", "何", "いつ", "なぜ", "なんで", "どんな",
        "どれ", "いくつ", "から", "まで", "より", "など", "しか", "だけ", "ばかり", "ので", "のに", "けど", "けれど",
        "そして", "でも", "しかし", "ながら", "もう", "まだ", "また", "すぐ", "ちょっと", "とても", "かなり", "本当に",
        "たしかに", "きっと", "たぶん", "じゃ", "では", "には", "とは", "のも", "のが", "のを", "のは", "のに", "って",
        "という", "ていう", "いう", "ん", "んだ", "んです", "のだ", "よね", "かな", "だよ", "ですよ", "ますよ",
    },
    key=len,
    reverse=True,
)
FUNCTION_CHARS = set(
    "のはがをにでともやへかもねよなだぞさてるいるあるするされないことものためのでしかしながらなどまでよりけむんわうおあい"
)
_KANJI_RE = re.compile(r"[\u4e00-\u9fff々]+")
_KATAKANA_RE = re.compile(r"[\u30a0-\u30ffー]{2,}")
_HIRAGANA_RE = re.compile(r"[ぁ-ゖー]{2,}")
_ASCII_RE = re.compile(r"[A-Za-z0-9]{2,}")
_WH_RE = re.compile(r"(誰|だれ|何|なに|どこ|いつ|なぜ|なんで|どうやって|どう|どんな|どれ|いくつ|どちら|どの)")
_YESNO_RE = re.compile(r"(？|\?|か|の)\s*[。？?！!]*$")
_AFFIRM_START = ("はい", "いいえ", "うん", "いや", "ええ", "そう", "もちろん", "たしかに", "大丈夫", "まだ", "もう", "ない", "ある", "できる", "できない", "違う", "ちがう", "当たり", "あたり")
_ANSWER_ENDINGS = ("だよ。", "なんだよ。", "かな。", "でしょう。", "ない。", "ある。", "です。", "ます。", "だね。", "だ。", "よ。")


def load_taxonomy(path: Path = DEFAULT_TAXONOMY) -> tuple[dict, list]:
    taxonomy = json.loads(path.read_text(encoding="utf-8"))
    return taxonomy, audit.compile_meta_patterns(taxonomy)


def build_rerank_prompt(ctx: dict, event: dict, user_text: str | None) -> str:
    """Concise C_normal-style single-utterance prompt: no JSON events wrapper or state scaffolding."""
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


def _nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", str(text or ""))


def _hiragana_content_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    for run in _HIRAGANA_RE.findall(_nfkc(text)):
        residual = run
        for w in FUNCTION_WORDS:
            if w in residual:
                residual = residual.replace(w, " ")
        for part in residual.split():
            if len(part) >= 2:
                tokens.append(part)
    return tokens


def _shared_substring(a: str, b: str, min_len: int = 2) -> bool:
    if not a or not b:
        return False
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    for i in range(len(shorter) - min_len + 1):
        if shorter[i : i + min_len] in longer:
            return True
    return False


def reply_signal_evidence(text: str, user_text: str | None) -> dict:
    """Evidence components for an explicit reply signal (no function-char-only overlap)."""
    if not user_text:
        return {"content_morpheme": False, "kanji": False, "katakana": False, "question_type": False}
    nt, nu = _nfkc(text), _nfkc(user_text)
    kanji_overlap = bool(set(_KANJI_RE.findall(nt)) & set(_KANJI_RE.findall(nu))) or any(
        _shared_substring(a, b, 1) for a in _KANJI_RE.findall(nt) for b in _KANJI_RE.findall(nu)
    )
    katakana_overlap = any(
        _shared_substring(a, b, 2) for a in _KATAKANA_RE.findall(nt) for b in _KATAKANA_RE.findall(nu)
    )
    ascii_overlap = any(
        _shared_substring(a, b, 2) for a in _ASCII_RE.findall(nt) for b in _ASCII_RE.findall(nu)
    )
    hira_a, hira_b = _hiragana_content_tokens(nt), _hiragana_content_tokens(nu)
    hiragana_overlap = any(_shared_substring(a, b, 2) for a in hira_a for b in hira_b)
    content_morpheme = bool(kanji_overlap or katakana_overlap or ascii_overlap or hiragana_overlap)

    user_is_wh = bool(_WH_RE.search(nu))
    user_is_yesno = (not user_is_wh) and (
        bool(_YESNO_RE.search(nu)) or nu.rstrip().endswith(("？", "?")) or "ですか" in nu or "ますか" in nu
    )
    has_content = bool(
        _KANJI_RE.search(nt)
        or _KATAKANA_RE.search(nt)
        or _ASCII_RE.search(nt)
        or _hiragana_content_tokens(nt)
    )
    question_type = False
    if user_is_wh:
        # Wh-question: accept only answer-type evidence specific to the wh-word
        # (or, when there is no lexical overlap, a short content-bearing copular
        # answer without an unrelated topic marker).
        cue = False
        if re.search(r"(誰|だれ)", nu):
            cue = bool(
                re.search(
                    r"(さん|くん|ちゃん|様|氏|先生|店員|客|人|方|彼|彼女|私|僕|俺|二人|三人|みんな|友達|家族|キャラ|名前)",
                    nt,
                )
                or re.search(r"^[一-龯ァ-ヶ]{1,8}(だよ|です|だ|だね)[。！!]?$", nt)
            )
        elif "どこ" in nu:
            cue = bool(re.search(r"(ここ|そこ|あそこ|どこ|近く|中|上|下|前|後ろ|隣|角|店|駅|家|学校|公園|場所|方面|奥|外|中庭)", nt))
        elif "いつ" in nu:
            cue = bool(re.search(r"(今日|明日|昨日|今|朝|昼|夜|夕方|週末|月曜|火曜|水曜|木曜|金曜|土曜|日曜|時|分|日|年|後|前|さっき|もうすぐ|いつか|今度|来週|来月|[0-9０-９])", nt))
        elif re.search(r"(なぜ|なんで)", nu):
            cue = bool(re.search(r"(から|ので|ため|理由|せい|おかげ|だって|なぜなら|という|んだ)", nt))
        elif re.search(r"(いくつ|どれ|どの|どちら)", nu):
            cue = bool(re.search(r"(これ|それ|あれ|どれ|こちら|そちら|あちら|方|もの|の|[0-9０-９]|[一二三四五六七八九十])", nt))
        elif re.search(r"(何|なに|どんな|どう)", nu):
            cue = bool(
                re.search(r"(なんだよ|なのです|のこと|ということ|っていう|という|意味|理由|方法|感じ|話|説明|例|色|名前|形|種類|つもり|予定|気持ち)", nt)
                or (
                    has_content
                    and "は" not in nt
                    and "って" not in nt
                    and re.search(r"(だよ|です|なの|だね|なんだ)[。！!]?$", nt)
                )
            )
        question_type = bool(cue and has_content)
    elif user_is_yesno:
        question_type = bool(
            nt.startswith(_AFFIRM_START)
            or any(
                cue in nt
                for cue in ("はい", "いいえ", "うん", "いや", "ええ", "そう", "もちろん", "たしかに", "ない", "ある", "できる", "できない", "大丈夫", "違う", "ちがう", "当たり", "あたり")
            )
        )
    return {
        "content_morpheme": content_morpheme,
        "kanji": kanji_overlap,
        "katakana": katakana_overlap,
        "question_type": question_type,
    }


def explicit_reply_signal(text: str, user_text: str | None, thresholds: dict) -> bool:
    """Deterministic signal that a candidate contains reply content rather than a non-answer/echo."""
    if not user_text:
        return False
    if audit.user_echo_hit(text, user_text, thresholds):
        return False
    if not audit.ends_sentence_final(text):
        return False
    ev = reply_signal_evidence(text, user_text)
    return bool(ev["content_morpheme"] or ev["kanji"] or ev["katakana"] or ev["question_type"])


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
            "reply_evidence": reply_signal_evidence(t, user_text) if user_text else None,
        },
    }


def rerank_sort_key(result: dict) -> tuple:
    """Preregistered order: score desc, accepted, longer text, lexical text."""
    return (
        -float(result.get("score", 0.0)),
        not bool(result.get("accepted", False)),
        -len(str(result.get("text", ""))),
        str(result.get("text", "")),
    )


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
    """Deterministically screen and rank candidates; never emit a precondition-violating candidate."""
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
    ranked = sorted(screened, key=rerank_sort_key)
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
    fallback_needed = not selected and bool(ranked)
    postcondition_ok = (all(r["signals"]["explicit_reply_signal"] for r in selected) and bool(selected)) if user_text else True
    return {
        "user_text": user_text,
        "k_candidates": len(candidates),
        "candidates": ranked,
        "selected": selected,
        "fallback_used": fallback_needed,
        "rejected_fallback_suppressed": fallback_needed,
        "hard_reply_first_postcondition_satisfied": bool(postcondition_ok) if user_text else True,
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
    assert c["near_duplicate_containment_guard"] == NEAR_DUPLICATE_CONTAINMENT_GUARD
    assert c["hard_reply_first_postcondition_on_user_turns"] is True
    assert c["no_json_events_wrapper"] is True
    assert c["no_schema_fsm"] is True
    assert c["single_utterance_per_call"] is True
    assert c["no_multi_event_oneshot"] is True
    assert c["events_per_call"] == 1
    assert c["decoding"] == DECODING
    assert c["seeds"] == SEEDS
    assert d["held_out_contexts"]["turns_per_context"] == 3
    assert d["held_out_contexts"]["n_contexts"] == 16
    assert len(d["held_out_contexts"]["context_ids"]) == 16
    assert list(d["conditions"].keys()) == list(EXPECTED_CONDITIONS)
    calls = d["call_accounting"]
    assert calls["conditions"] == list(EXPECTED_CONDITIONS)
    assert calls["calls_by_condition"] == {
        "C_normal": 48,
        "D_A3": 48,
        "D_A4": 48,
        "D_RERANK_ALT": 48 * K_CANDIDATES,
    }
    assert calls["total_calls_if_scaled"] == EXPECTED_TOTAL_CALLS_IF_SCALED
    assert d["resource_gate"]["spend_caps"]["max_total_calls_if_scaled"] == EXPECTED_TOTAL_CALLS_IF_SCALED
    return d


__all__ = [
    "DECODING",
    "EXPECTED_TOTAL_CALLS_IF_SCALED",
    "K_CANDIDATES",
    "NEAR_DUPLICATE_CONTAINMENT_GUARD",
    "NEAR_DUPLICATE_GUARD",
    "SEEDS",
    "build_rerank_prompt",
    "explicit_reply_signal",
    "load_taxonomy",
    "reply_signal_evidence",
    "rerank_candidates",
    "rerank_sort_key",
    "screen_candidate",
    "validate_rerank_prereg",
]
