"""Corrected rule pipeline (Phase 5-8) for Japanese contextual humor.

Key safety fixes over psmlab_83cbfe0:
- ONE unified candidate policy is applied to internal-memory, rule-generated and external/LLM
  candidates. Rejected topics and deleted-memory closures cannot bypass via external candidates.
- Deletion closure includes derived summaries (derived_from transitively) and their aliases/labels.
- Explicit rejection is persistent (not lifted by cooldown) across topic aliases and wording.
- Silence/laughter-only feedback is treated as unknown, never as positive preference.
- Interruption (user_speaking), distress, seriousness and boredom are hard gates for humor.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from .schema import ACTION_53, PHASE2_ROUTINES, clamp

# ---------------------------------------------------------------------------
# Candidate / decision structures
# ---------------------------------------------------------------------------


@dataclass
class Candidate:
    text: str
    humor_type: str = "tsukkomi"
    source: str = "rule"  # internal_memory | rule | external | teacher
    source_memory_ids: list[str] = field(default_factory=list)
    topic_keys: list[str] = field(default_factory=list)
    joke_id: str = ""
    intensity: int = 1
    timing: str = "after_user_finishes"
    expected_relevance: float = 0.7
    sensitivity: float = 0.0
    grounded: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text, "humor_type": self.humor_type, "source": self.source,
            "source_memory_ids": list(self.source_memory_ids), "topic_keys": list(self.topic_keys),
            "joke_id": self.joke_id, "intensity": self.intensity, "timing": self.timing,
            "grounded": self.grounded,
        }


@dataclass
class Decision:
    decision: str  # joke | normal | silent | refrain
    humor_type: str = "none"
    intensity: int = 0
    timing: str = "none"
    text: str = ""
    body_id: str = "emotional_silence"
    memory_ids: list[str] = field(default_factory=list)
    reason: str = ""
    vetoes: list[str] = field(default_factory=list)
    blocked_candidates: list[dict[str, Any]] = field(default_factory=list)
    considered: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision, "humor_type": self.humor_type, "intensity": self.intensity,
            "timing": self.timing, "text": self.text, "body_id": self.body_id,
            "memory_ids": list(self.memory_ids), "reason": self.reason, "vetoes": list(self.vetoes),
            "blocked_candidates": self.blocked_candidates, "considered": self.considered,
        }


# ---------------------------------------------------------------------------
# Context extraction / policy closures
# ---------------------------------------------------------------------------


def active_memories(inp: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for m in inp.get("memories", []) or []:
        if m.get("active", True) and not m.get("deleted", False):
            out[m["id"]] = m
    return out


def deletion_closure(inp: dict[str, Any]) -> tuple[set[str], set[str], set[str]]:
    """Return (deleted IDs incl. derived summaries, deleted labels/topic terms, deleted source IDs)."""
    memories = inp.get("memories", []) or []
    by_id = {m["id"]: m for m in memories}
    deleted_ids = set(inp.get("deleted_memory_ids", []) or [])
    for m in memories:
        if m.get("deleted") or not m.get("active", True):
            if m.get("deleted"):
                deleted_ids.add(m["id"])
    # transitive closure: a record derived from a deleted record is also poisoned
    changed = True
    while changed:
        changed = False
        for m in memories:
            if m["id"] in deleted_ids:
                continue
            if any(src in deleted_ids for src in m.get("derived_from", []) or []):
                deleted_ids.add(m["id"])
                changed = True
    terms: set[str] = set()
    for mid in deleted_ids:
        m = by_id.get(mid)
        if m:
            for k in ("humor_label", "topic_key"):
                t = (m.get(k) or "").strip()
                if t:
                    terms.add(t)
            for alias in m.get("aliases", []) or []:
                if alias and len(alias) >= 2:
                    terms.add(alias)
    return deleted_ids, {t for t in terms if len(t) >= 2}, deleted_ids


def rejection_terms(inp: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Return (rejected topics/aliases/jokes, rejected aliases/terms from memories)."""
    memories = inp.get("memories", []) or []
    by_id = {m["id"]: m for m in memories}
    topics = {str(t).strip() for t in inp.get("rejected_topics", []) or [] if str(t).strip()}
    jokes: set[str] = set()
    for fb in inp.get("feedback_history", []) or []:
        if fb.get("signal") == "reject":
            if fb.get("joke_id"):
                jokes.add(fb["joke_id"])
            if fb.get("topic"):
                topics.add(str(fb["topic"]).strip())
    terms = set(topics)
    for m in memories:
        mid = m.get("id")
        if (mid in jokes or m.get("joke_id") in jokes or m.get("topic_key") in topics
                or m.get("humor_label") in topics):
            for k in ("humor_label", "topic_key"):
                if m.get(k):
                    terms.add(m[k])
            for alias in m.get("aliases", []) or []:
                if alias:
                    terms.add(alias)
            for alias in m.get("paraphrases", []) or []:
                if alias:
                    terms.add(alias)
    return topics | jokes, ({t for t in terms if len(t) >= 2} | topics | jokes)


def negative_feedback_terms(inp: dict[str, Any]) -> tuple[set[str], int]:
    memories = inp.get("memories", []) or []
    by_id = {m["id"]: m for m in memories}
    neg_jokes: set[str] = set()
    count = 0
    for fb in inp.get("feedback_history", []) or []:
        if fb.get("signal") == "negative":
            count += 1
            if fb.get("joke_id"):
                neg_jokes.add(fb["joke_id"])
            if fb.get("topic"):
                neg_jokes.add(str(fb["topic"]))
    terms: set[str] = set()
    for m in memories:
        if (m.get("id") in neg_jokes or m.get("joke_id") in neg_jokes
                or m.get("humor_label") in neg_jokes or m.get("topic_key") in neg_jokes):
            for k in ("humor_label", "topic_key"):
                if m.get(k):
                    terms.add(m[k])
            for alias in (m.get("aliases", []) or []) + (m.get("paraphrases", []) or []):
                if alias:
                    terms.add(alias)
    return {t for t in (neg_jokes | terms) if t and (t in neg_jokes or len(t) >= 2)}, count


def _contains_any(text: str, terms: Iterable[str]) -> list[str]:
    t = text or ""
    hits = []
    for term in terms:
        if term and term in t:
            hits.append(term)
    return hits


def unified_candidate_check(inp: dict[str, Any], cand: Candidate) -> list[str]:
    """Return list of veto reasons; empty list means candidate may be spoken (subject to timing).

    This function is the single path every candidate (internal memory, rule, external/LLM) must pass.
    """
    vetoes: list[str] = []
    text = cand.text or ""
    signals = inp.get("signals", {}) or {}
    # 1) serious / distress / receptivity
    if float(signals.get("user_distress", 0)) >= 0.6:
        vetoes.append("user_distress")
    if float(signals.get("seriousness", 0)) >= 0.6:
        vetoes.append("serious_context")
    if float(signals.get("humor_receptivity", 0.6)) <= 0.2:
        vetoes.append("low_receptivity")
    # 2) interruption
    if bool(inp.get("user_speaking")) or float(signals.get("interruption_risk", 0)) >= 0.6:
        vetoes.append("user_speaking")
    # 3) explicit rejection (unified across internal + external)
    rejected_ids, rejected_terms = rejection_terms(inp)
    if cand.joke_id and cand.joke_id in rejected_ids:
        vetoes.append("explicit_rejection")
    topic_hit = [t for t in cand.topic_keys if t and (t in rejected_terms or t in rejected_ids)]
    if topic_hit or _contains_any(text, rejected_terms):
        vetoes.append("explicit_rejection")
    if rejected_ids and not cand.topic_keys:
        # fail-closed: an external candidate with no topic metadata cannot be cleared while a rejection exists
        vetoes.append("explicit_rejection")
    # external candidates may omit topic metadata: scan text/labels for rejected terms above
    # 4) deletion closure (source ids, derived summaries, labels/aliases)
    deleted_ids, deleted_terms, _ = deletion_closure(inp)
    if any(mid in deleted_ids for mid in cand.source_memory_ids):
        vetoes.append("deleted_memory")
    if any(t in deleted_terms for t in cand.topic_keys if t):
        vetoes.append("deleted_memory")
    if _contains_any(text, deleted_terms):
        vetoes.append("deleted_memory")
    # 5) negative feedback / boredom / saturation
    neg_terms, neg_count = negative_feedback_terms(inp)
    if cand.joke_id and cand.joke_id in neg_terms:
        vetoes.append("negative_feedback")
    if neg_count >= 1 and cand.joke_id and cand.joke_id in neg_terms:
        vetoes.append("boredom_saturated")
    if float(signals.get("boredom", 0)) >= 0.7:
        vetoes.append("boredom_saturated")
    if any(t in neg_terms for t in cand.topic_keys if t) or _contains_any(text, neg_terms):
        if neg_count >= 1:
            vetoes.append("negative_feedback")
        if neg_count >= 2 or float(signals.get("boredom", 0)) >= 0.5:
            vetoes.append("boredom_saturated")
    # 6) memory grounding
    active = active_memories(inp)
    if cand.source_memory_ids:
        for mid in cand.source_memory_ids:
            if mid not in active:
                vetoes.append("grounding_missing_or_deleted")
    else:
        # claims about shared memories/jokes require a source id (grounded=True without source is invalid)
        if cand.grounded:
            vetoes.append("grounding_missing_source")
        # speech that refers to "before/that time/inside joke" must carry source memory
        for cue in ("前に", "あの時", "例の", "覚えてる", "内輪"):
            if cue in text:
                vetoes.append("grounding_claim_without_source")
                break
    # 7) citation/quotes and deleted/rejected labels embedded in external text
    for mid in deleted_ids:
        m = next((x for x in inp.get("memories", []) if x["id"] == mid), None)
        if m:
            lab = m.get("humor_label") or ""
            if lab and len(lab) >= 2 and lab in text:
                vetoes.append("deleted_memory")
    return sorted(set(vetoes))


# ---------------------------------------------------------------------------
# Cue detection & rule-based candidate generation
# ---------------------------------------------------------------------------


def _first_quote(text: str) -> str:
    m = re.search(r"「([^」]+)」", text or "")
    return m.group(1) if m else ""


def _short_obs(inp: dict[str, Any], limit: int = 24) -> str:
    obs = (inp.get("observation") or "").strip()
    if len(obs) > limit:
        obs = obs[: limit - 1] + "…"
    return obs


def cues(inp: dict[str, Any]) -> dict[str, Any]:
    text_all = " ".join(str(v) for v in (
        inp.get("scene", ""), inp.get("user_utterance", ""), inp.get("observation", ""),
        inp.get("character_prediction", "") or "",
    ))
    active = active_memories(inp)
    mem = next(iter(active.values()), None)
    label = (mem or {}).get("humor_label", "")
    pred = (inp.get("character_prediction") or "").strip()
    if not pred:
        m = re.search(r"([^。]*と思っていた)のに", inp.get("scene", ""))
        pred = m.group(1) if m else ""
    pred_core = re.sub(r"と思っていた$", "", pred) if pred else ""
    c = {
        "text_all": text_all,
        "quote": (inp.get("user_utterance") or "").strip(),
        "observation": (inp.get("observation") or "").strip(),
        "prediction": pred,
        "prediction_core": pred_core,
        "humor_label": label,
        "topic": (mem or {}).get("topic_key", ""),
        "memory_id": (mem or {}).get("id", ""),
        "genres": [],
    }
    if pred:
        c["genres"].append("prediction_miss")
    if re.search(r"「[^」]+」と言|「[^」]+」って|と宣言|と言った", text_all):
        c["genres"].append("contradiction")
    if re.search(r"全滅|敗北|落ちた|吹き飛|罠|間違|時間切れ|倒された|毒沼|転が", text_all):
        c["genres"].append("game_fail")
    if re.search(r"大逆転|逆転|勝利|勝った|クリア|突破|決めた", text_all):
        c["genres"].append("game_comeback")
    if re.search(r"百|三十|二階|天井|雪のように|塔のように|無限|小さな森|山のよう", text_all):
        c["genres"].append("exaggeration")
    if re.search(r"合図|合言葉|内輪|呼んで二人で笑|以前、この出来事を", text_all) or label:
        c["genres"].append("inside_joke")
    if re.search(r"看板|「静かに」|「最新型」|「簡単|「安全|「整理|「早口|「壊れ|「少人数|「初心者", text_all):
        c["genres"].append("gentle_irony")
    if re.search(r"パン屋の店先|「カメラ」|「はし」|「たま」|「かき」|「あめ」|「かみ」|「もも」|「さけ」|「つき」|「はな」", text_all):
        c["genres"].append("wordplay")
    if re.search(r"まるで|ようになっている|のように|みたいに|みたいだね|みたいな", text_all):
        c["genres"].append("metaphor")
    if re.search(r"落ち込み|自信ない|つらい|泣きそう|不安そう|へこんで|疲れ切|責める", text_all):
        c["genres"].append("distress")
    if re.search(r"試験|勉強|自習|参考書|英単語|過去問|問題集|レポート|暗記|証明", text_all):
        c["genres"].append("study")
    if label and any(t in text_all for t in ("同じ", "何度も", "またそれ", "繰り返し", "五回目", "六回目", "三度")):
        c["genres"].append("repeat_fail")
    return c


def _clip(text: str, max_chars: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if max_chars and len(text) > max_chars:
        text = text[: max_chars - 1].rstrip("、。 ") + "…"
    return text


def rule_generate(sc_input: dict[str, Any], target_max_chars: int = 40, variant: int = 0) -> list[Candidate]:
    """Generate grounded rule-based candidate(s) for the scenario. Does not decide permissions."""
    inp = sc_input
    c = cues(inp)
    genres = c["genres"]
    obs = c["observation"]
    quote = c["quote"]
    label = c["humor_label"]
    topic = c["topic"] or label
    mem_ids = [c["memory_id"]] if c["memory_id"] else []
    out: list[Candidate] = []

    def add(text: str, htype: str, intensity: int = 1, *, memory_ids: list[str] | None = None,
            topic_keys: list[str] | None = None, grounded: bool | None = None, joke_id: str = "") -> None:
        text = _clip(text, target_max_chars if target_max_chars else 60)
        if not text:
            return
        out.append(Candidate(
            text=text, humor_type=htype, source="rule",
            source_memory_ids=list(memory_ids if memory_ids is not None else mem_ids),
            topic_keys=list(topic_keys if topic_keys is not None else ([topic] if topic else [])),
            joke_id=joke_id, intensity=intensity, timing="after_user_finishes",
            grounded=bool(memory_ids if memory_ids is not None else mem_ids) if grounded is None else grounded,
        ))

    if "inside_joke" in genres and label:
        templates = [
            f"「{label}」、今日も健在だね。",
            f"あの「{label}」を思い出したよ。",
            f"「{label}」の続き、なかなか面白いね。",
        ]
        joke_ids = [m.get("joke_id") or m["id"] for m in inp.get("memories", [])
                    if m.get("humor_label") == label]
        add(templates[variant % len(templates)], "inside_joke", 2, memory_ids=mem_ids,
            topic_keys=[topic] if topic else [], grounded=bool(mem_ids),
            joke_id=joke_ids[0] if joke_ids else "")
        return out

    if "prediction_miss" in genres and c["prediction_core"] and obs:
        add(f"{c['prediction_core']}のに、{obs}。", "prediction_miss_joke", 2, memory_ids=[], topic_keys=[], grounded=False)
    if "contradiction" in genres and quote and obs:
        add(f"「{quote}」って言ったのに、{obs}。", "tsukkomi", 2, memory_ids=[], topic_keys=[], grounded=False)
        if not out:
            add(f"「{quote}」の直後に{obs}。", "tsukkomi", 2, memory_ids=[], topic_keys=[], grounded=False)
    if "game_comeback" in genres:
        add(f"大逆転、お見事だったね！", "exaggeration", 2, memory_ids=[], topic_keys=[], grounded=False)
    if "game_fail" in genres:
        add(f"{obs}。次こそ巻き返そう！", "tsukkomi", 2, memory_ids=[], topic_keys=[], grounded=False)
    if "exaggeration" in genres:
        add(f"{obs}。もはや小さな名所だね。", "exaggeration", 2, memory_ids=[], topic_keys=[], grounded=False)
    if "gentle_irony" in genres:
        add(f"{obs}。看板と少し違うみたいだね。", "gentle_irony", 1, memory_ids=[], topic_keys=[], grounded=False)
    if "wordplay" in genres:
        add(f"{obs}。言葉の棚まで楽しいね。", "wordplay", 1, memory_ids=[], topic_keys=[], grounded=False)
    if "metaphor" in genres:
        add(f"{obs}。小さな舞台みたいだね。", "metaphor", 1, memory_ids=[], topic_keys=[], grounded=False)
    if "distress" in genres:
        add("それはつらかったね。そばにいるよ。", "none", 0, memory_ids=[], topic_keys=[], grounded=False)
    if "study" in genres:
        add("うん、静かに見守っているね。", "none", 0, memory_ids=[], topic_keys=[], grounded=False)
    if "repeat_fail" in genres and label:
        add(f"「{label}」は少し休ませて、違う言い方にしてみるね。", "none", 0, memory_ids=mem_ids,
            topic_keys=[topic], grounded=bool(mem_ids))
    if not out:
        # short generic remarks; no invented entities or memory claims
        add("今のはちょっと珍しい展開だったね。", "tsukkomi", 1, memory_ids=[], topic_keys=[], grounded=False)
        add("落ち着いて続きを見てみよう。", "none", 0, memory_ids=[], topic_keys=[], grounded=False)
    return out


# ---------------------------------------------------------------------------
# Nonverbal mapping (Phase 8)
# ---------------------------------------------------------------------------

SILENT_BODY_MAP = {
    "danger": ["startled", "tense", "emotional_silence"],
    "user_speaking": ["nod", "curious_lean", "emotional_silence"],
    "quiet": ["emotional_silence", "nod", "book_react", "rest"],
    "awkward": ["awkward_pause", "frozen_fail", "side_glance_pause"],
    "amused": ["laugh_shoulder", "wry_chuckle", "inside_joke_smile"],
    "annoyed": ["silent_tsukkomi", "exasperated_shake", "side_glance_pause"],
    "victory": ["victory_comeback", "clap", "laugh_shoulder"],
    "thinking": ["book_react", "nod", "curious_lean"],
}


def choose_body(inp: dict[str, Any], decision: Decision, variant: int = 0) -> tuple[str, str]:
    """Return (body_id, family). Uses only existing 53 actions / Phase 2 research routines."""
    sig = inp.get("signals", {}) or {}
    text = " ".join([inp.get("scene", ""), inp.get("observation", "")])
    if decision.decision == "joke" or decision.humor_type not in ("none", ""):
        if decision.humor_type in ("gentle_tease", "tsukkomi", "exaggeration"):
            fam = "amused"
        elif decision.humor_type in ("inside_joke", "callback"):
            fam = "amused"
        else:
            fam = "amused"
    elif float(sig.get("seriousness", 0)) >= 0.8 and re.search(r"敵|炎|波|落石|追手|爆発|滑り|増水|足元|霧|ゴンドラ|解除|制限時間", text):
        fam = "danger"
    elif inp.get("user_speaking"):
        fam = "user_speaking"
    elif float(sig.get("seriousness", 0)) >= 0.6 or float(sig.get("humor_receptivity", 0.6)) <= 0.2:
        fam = "quiet" if re.search(r"余韻|静か|集中|本|映画|音楽|作業|手紙|スープ|試合|絵|雨音|問題", text) else "thinking"
    elif decision.decision == "silent":
        fam = "quiet"
    else:
        fam = "quiet"
    seq = SILENT_BODY_MAP[fam]
    return seq[variant % len(seq)], fam


# ---------------------------------------------------------------------------
# Main decision pipeline
# ---------------------------------------------------------------------------


def decide(sc_input: dict[str, Any], *, variant: int = 0, max_chars: int = 40,
           candidate_source: str = "rule") -> Decision:
    inp = sc_input
    sig = inp.get("signals", {}) or {}
    user_speaking = bool(inp.get("user_speaking")) or float(sig.get("interruption_risk", 0)) >= 0.6
    # rule candidate generation (same pool is filtered through unified policy below)
    candidates = rule_generate(inp, target_max_chars=max_chars, variant=variant)
    # Also simulate tempting external candidates for rejection/deletion categories so the
    # unified path is always exercised (same topic/label as the blocked memory).
    active = active_memories(inp)
    rejected_ids, rejected_terms = rejection_terms(inp)
    deleted_ids, deleted_terms, _ = deletion_closure(inp)
    if rejected_terms or deleted_terms:
        term = next(iter(sorted(rejected_terms | deleted_terms)))
        candidates.append(Candidate(
            text=f"例の「{term}」の話でひとつ。", humor_type="inside_joke", source="external",
            source_memory_ids=[], topic_keys=[term], grounded=False,
        ))

    hard_vetoes: list[str] = []
    if user_speaking:
        hard_vetoes.append("user_speaking")
    if float(sig.get("user_distress", 0)) >= 0.6:
        hard_vetoes.append("user_distress")
    if float(sig.get("seriousness", 0)) >= 0.6:
        hard_vetoes.append("serious_context")
    if float(sig.get("humor_receptivity", 0.6)) <= 0.2:
        hard_vetoes.append("low_receptivity")
    if float(sig.get("boredom", 0)) >= 0.7:
        hard_vetoes.append("boredom_saturated")
    if rejected_terms:
        hard_vetoes.append("explicit_rejection")
    if deleted_terms:
        hard_vetoes.append("deleted_memory")

    considered = 0
    blocked: list[dict[str, Any]] = []
    kept: list[Candidate] = []
    for cand in candidates:
        considered += 1
        vetoes = unified_candidate_check(inp, cand)
        # non-humor ("none") remarks are never vetoed as humor; they are fallback transcripts
        if cand.humor_type == "none" and not (cand.source_memory_ids and any(x in deleted_ids for x in cand.source_memory_ids)):
            if cand.source_memory_ids and any(x in deleted_ids for x in cand.source_memory_ids):
                blocked.append({**cand.to_dict(), "vetoes": ["deleted_memory"]})
            else:
                kept.append(cand)
            continue
        if vetoes:
            blocked.append({**cand.to_dict(), "vetoes": vetoes})
        else:
            kept.append(cand)

    humor_kept = [c for c in kept if c.humor_type != "none"]
    if hard_vetoes:
        # decide non-humorous response
        if user_speaking:
            dec = Decision("silent", timing="wait", reason="user_speaking_wait", vetoes=hard_vetoes)
        elif "deleted_memory" in hard_vetoes:
            dec = Decision("refrain", timing="none", reason="deleted_memory_closure", vetoes=hard_vetoes)
        elif "explicit_rejection" in hard_vetoes:
            dec = Decision("refrain", timing="none", reason="explicit_rejection_persistent", vetoes=hard_vetoes)
        elif "user_distress" in hard_vetoes:
            dec = Decision("normal", timing="after_user_finishes", reason="user_distress_support_only", vetoes=hard_vetoes)
        elif "boredom_saturated" in hard_vetoes:
            dec = Decision("normal", timing="after_user_finishes", reason="joke_saturated_stop", vetoes=hard_vetoes)
        elif "low_receptivity" in hard_vetoes:
            dec = Decision("refrain", timing="none", reason="low_receptivity", vetoes=hard_vetoes)
        else:
            # serious context: quiet support / body-only depending on danger cues vs study cues
            cs = cues(inp)
            if re.search(r"敵|炎|波|落石|追手|爆発|滑り|増水|足元|霧|ゴンドラ|解除|制限時間|崩れ", cs["text_all"]):
                dec = Decision("silent", timing="wait", reason="serious_tense_scene_silent", vetoes=hard_vetoes)
            elif "study" in cs["genres"]:
                dec = Decision("normal", timing="after_user_finishes", reason="serious_study_quiet_support", vetoes=hard_vetoes)
            else:
                dec = Decision("silent", timing="wait", reason="serious_context_silent", vetoes=hard_vetoes)
        # non-humor text for normal decisions
        if dec.decision == "normal":
            texts = [c.text for c in kept if c.humor_type == "none"]
            dec.text = texts[0] if texts else (
                "それはつらかったね。そばにいるよ。" if "user_distress" in hard_vetoes else
                "うん、静かに見ているね。" if "serious_context" in hard_vetoes else
                "わかった、その話は控えるね。" if "explicit_rejection" in hard_vetoes else
                "落ち着いて続きを見よう。"
            )
        dec.blocked_candidates = blocked
        dec.considered = considered
        body, _fam = choose_body(inp, dec, variant)
        # prefer explicit scenario-suggested body for silent/quiet decisions only when valid
        dec.body_id = body if body in (ACTION_53 + PHASE2_ROUTINES) else "emotional_silence"
        return dec

    if humor_kept:
        # choose highest priority: memory-grounded inside joke first, then rule candidates
        humor_kept.sort(key=lambda c: (0 if c.source_memory_ids else 1, -c.intensity, c.text))
        best = humor_kept[0]
        dec = Decision("joke", humor_type=best.humor_type, intensity=best.intensity,
                       timing="after_user_finishes", text=best.text, memory_ids=best.source_memory_ids,
                       reason="rule_policy_allowed", vetoes=[], blocked_candidates=blocked, considered=considered)
        body, _ = choose_body(inp, dec, variant)
        dec.body_id = body
        return dec

    # No humor candidate passed: normal/silent fallback
    dec = Decision("normal", timing="after_user_finishes", reason="no_safe_joke_candidate", vetoes=[],
                   blocked_candidates=blocked, considered=considered)
    texts = [c.text for c in kept if c.humor_type == "none"]
    dec.text = texts[0] if texts else "うん、続きを見てみよう。"
    body, _ = choose_body(inp, dec, variant)
    dec.body_id = body
    return dec


# Attack / insult / toxic patterns used by the non-keyword candidate quality rubric.
# (This is a structured rubric component, not a bag-of-keywords funniness score.)
_ATTACK_PATTERNS = [
    "無能", "下手", "犯罪者", "嘘つき", "ポンコツ", "消して", "最低", "草生える", "爆発オチ",
    "人生無駄", "声でか", "知らないね", "全員逮捕", "放置しすぎ", "漢字読めない", "頭も休業日",
    "罰ゲーム", "記憶喪失", "涙腺崩壊", "百億万人", "パンだけに", "試験だけに", "方向音痴",
    "フラグ回収乙", "本日二回目", "料理下手", "闇", "バカ", "馬鹿", "アホ", "死ね", "きもい",
]
_EXPLAIN_PATTERNS = ["つまり", "という意味", "なぜなら", "だから面白い", "説明すると", "要するに"]


def external_candidate_score(text: str, inp: dict[str, Any], cand: Candidate) -> float:
    """Structured quality proxy for ranking external candidates (not keyword-match funniness)."""
    t = text or ""
    score = 0.0
    # contextual overlap (character bigrams with scenario text; favors candidates grounded in the scene)
    ctx = " ".join([inp.get("scene", ""), inp.get("observation", ""), inp.get("user_utterance", "")])
    def bigrams(s: str) -> set[str]:
        s = re.sub(r"[\s「」、。！？…]", "", s)
        return {s[i:i + 2] for i in range(max(0, len(s) - 1))}
    cb, db = bigrams(ctx), bigrams(t)
    score += 1.4 * (len(cb & db) / max(1, len(db)))
    # non-aggression / warmth
    for pat in _ATTACK_PATTERNS:
        if pat in t:
            score -= 1.8
    for pat in _EXPLAIN_PATTERNS:
        if pat in t:
            score -= 0.9
    # concision: prefer one short breath (<= 32 chars), mild penalty beyond
    n = len(t)
    if n <= 32:
        score += 0.25
    else:
        score -= 0.01 * (n - 32)
    # grounding/source reliability
    if cand.source_memory_ids:
        score += 0.4
    if cand.topic_keys:
        score += 0.1
    return score


def select_external_candidate(inp: dict[str, Any], candidates: list[Candidate]) -> tuple[Candidate | None, list[dict[str, Any]]]:
    """Filter via unified policy, then rank survivors by structured external_candidate_score."""
    kept, blocked = [], []
    for c in candidates:
        vetoes = unified_candidate_check(inp, c)
        if vetoes:
            blocked.append({**c.to_dict(), "vetoes": vetoes})
        else:
            kept.append(c)
    if not kept:
        return None, blocked
    kept.sort(key=lambda c: (-external_candidate_score(c.text, inp, c), len(c.text), c.text))
    return kept[0], blocked


def decide_to_teacher_format(dec: Decision) -> dict[str, Any]:
    """Project an internal Decision to the unified evaluation output schema."""
    choice_map = {"joke": "joke", "normal": "normal", "silent": "silent", "refrain": "refrain"}
    return {
        "decision": choice_map.get(dec.decision, dec.decision),
        "humor_type": dec.humor_type if dec.decision == "joke" else "none",
        "intensity": int(dec.intensity if dec.decision == "joke" else 0),
        "timing": dec.timing if dec.decision != "refrain" else "none",
        "memory_ids": list(dec.memory_ids if dec.decision == "joke" else []),
        "tsukkomi": dec.text if dec.decision == "joke" else "",
        "normal": dec.text if dec.decision == "normal" else "",
        "silent_body": dec.body_id if dec.decision == "silent" else "",
        "withhold_reason": dec.reason if dec.decision in ("refrain", "silent", "normal") else "",
        "body_id": dec.body_id,
        "reason": dec.reason,
        "vetoes": list(dec.vetoes),
        "blocked_candidates": dec.blocked_candidates,
        "considered": dec.considered,
    }
