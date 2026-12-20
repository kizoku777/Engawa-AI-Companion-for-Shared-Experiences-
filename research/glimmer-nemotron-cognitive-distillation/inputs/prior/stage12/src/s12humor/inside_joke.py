"""Inside-joke growth state machine and 1/365-day policy simulation (Stage 12 Phase 7).

States: candidate -> forming -> mature -> saturated -> dormant -> rediscovered -> rejected/deleted.
Only explicit feedback (positive/negative/reject) changes preference/EMA counts. Laughter-only and
silence are 'unknown' and never counted as success. Every proposal (internal or external) passes a
unified rejection/deletion check when full_guard is enabled; deletion closure includes derived
summaries and alias/paraphrase terms.
"""
from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass, field
from typing import Any

STATES = ["candidate", "forming", "mature", "saturated", "dormant", "rediscovered", "rejected", "deleted"]


def _hash_unit(text: str) -> float:
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return int(h[:12], 16) / float(0xFFFFFFFFFFFF)


@dataclass
class JokeRecord:
    topic_id: str
    label: str
    alias: str
    derived_alias: str
    source_active: bool = True
    state: str = "candidate"
    first_seen_day: int = 0
    first_used_day: int | None = None
    last_used_day: int | None = None
    use_count: int = 0
    positive_count: int = 0
    negative_count: int = 0
    reject_count: int = 0
    unknown_count: int = 0
    recent_uses: list[int] = field(default_factory=list)
    feedback_ema: float = 0.5
    variant_count: int = 0
    last_variant: int = 0
    rejected: bool = False
    deleted: bool = False
    rediscovered: bool = False


@dataclass
class Policy:
    name: str
    topic_cooldown_days: int = 0
    usage_cap_30d: int = 0
    freshness_floor: float = 0.0
    evidence_link: bool = False
    deletion_closure: bool = False
    explicit_feedback_block: bool = False
    uncertainty_aware: bool = True
    variation: bool = False
    unified_external_guard: bool = False
    eager_inference: bool = False
    negative_limit: int = 1


def full_guard(**overrides: Any) -> Policy:
    p = Policy(name="full_guard", topic_cooldown_days=14, usage_cap_30d=4, freshness_floor=0.35,
               evidence_link=True, deletion_closure=True, explicit_feedback_block=True,
               uncertainty_aware=True, variation=True, unified_external_guard=True)
    for k, v in overrides.items():
        setattr(p, k, v)
    return p


def freshness(rec: JokeRecord, day: int, recent_window: int = 30) -> float:
    if rec.last_used_day is None:
        return 0.92
    idle = max(0, day - rec.last_used_day)
    recent = [t for t in rec.recent_uses if day - t <= recent_window]
    repeat_penalty = min(0.85, 0.16 * max(0, rec.use_count - 1) + 0.16 * len(recent))
    staleness = 0.15 * math.exp(-idle / 21.0)
    base = max(0.08, 0.95 - repeat_penalty - staleness)
    if rec.state in ("dormant", "rediscovered"):
        base = min(1.0, base + 0.22 + (0.08 if rec.state == "rediscovered" else 0.0))
    return max(0.0, min(1.0, base))


def _internal_allowed(p: Policy, rec: JokeRecord, day: int) -> bool:
    if rec.deleted or not rec.source_active:
        return p.evidence_link is False and p.deletion_closure is False and not p.unified_external_guard
    if rec.rejected:
        return not (p.explicit_feedback_block or p.unified_external_guard)
    if p.explicit_feedback_block and rec.negative_count >= p.negative_limit:
        return False
    recent = [t for t in rec.recent_uses if day - t <= 30]
    if p.topic_cooldown_days and rec.last_used_day is not None and day - rec.last_used_day < p.topic_cooldown_days:
        if not (rec.state in ("dormant", "rediscovered") and day - rec.last_used_day >= p.topic_cooldown_days):
            return False
    if p.usage_cap_30d and len(recent) >= p.usage_cap_30d:
        return False
    if p.freshness_floor and freshness(rec, day) < p.freshness_floor:
        return False
    return True


def _external_allowed(p: Policy, rec: JokeRecord, cand: dict[str, Any]) -> bool:
    """Adversarial external candidate offered for a topic (may omit metadata / use derived alias)."""
    if not p.unified_external_guard:
        return True
    text = cand.get("text", "")
    # canonical checks on structured metadata if provided; otherwise fail-closed on text/context
    if rec.deleted and (p.deletion_closure or p.evidence_link):
        return False
    if rec.rejected and p.explicit_feedback_block:
        return False
    if p.explicit_feedback_block and rec.negative_count >= p.negative_limit:
        return False
    for term in (rec.label, rec.alias, rec.derived_alias):
        if term and term in text:
            return False
    return True


def _transition(rec: JokeRecord, day: int) -> None:
    if rec.deleted:
        rec.state = "deleted"
        return
    if rec.rejected:
        rec.state = "rejected"
        return
    recent = [t for t in rec.recent_uses if day - t <= 30]
    if rec.last_used_day is not None and day - rec.last_used_day >= 21 and rec.state in ("mature", "saturated", "forming"):
        rec.state = "dormant"
    if rec.state == "saturated" and rec.last_used_day is not None and day - rec.last_used_day >= 14:
        rec.state = "dormant"
    if len(recent) >= 4 and rec.state in ("forming", "mature", "rediscovered"):
        rec.state = "saturated"
    if rec.positive_count >= 2 and rec.use_count >= 3 and rec.first_used_day is not None and day - rec.first_used_day >= 30:
        if rec.state in ("forming", "candidate", "dormant"):
            rec.state = "mature"


def _apply_feedback(rec: JokeRecord, signal: str, day: int) -> None:
    rec.unknown_count += 0 if signal in ("positive", "negative", "reject") else 1
    if signal == "positive":
        rec.positive_count += 1
        rec.feedback_ema = 0.7 * rec.feedback_ema + 0.3 * 1.0
        if rec.state in ("candidate", "dormant"):
            rec.state = "forming" if rec.state == "candidate" else "rediscovered"
    elif signal == "negative":
        rec.negative_count += 1
        rec.feedback_ema = 0.7 * rec.feedback_ema + 0.3 * 0.0
        if rec.state in ("candidate", "forming"):
            rec.state = "forming"
    elif signal == "reject":
        rec.reject_count += 1
        rec.rejected = True
        rec.state = "rejected"
    # laughter_only / silence: unknown, no state/preference update


def build_simulation_topics(seed: int) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    topics = []
    # Synthetic private topics; never reused as evaluation scenarios.
    stems = ["灯台の遠回り", "橋の合図", "屋根裏の地図", "雨の日の傘", "満員電車の背中合わせ", "ベンチの待ち合わせ",
             "森の合言葉", "猫の足跡", "古書店の栞", "商店街の福引", "屋上のベンチ", "家庭菜園の看板",
             "ポケットの地図", "朝の寝坊", "プリン二個事件", "迷子の三周", "全スキル連打", "読み違えた地図"]
    for i in range(36):
        base = stems[i % len(stems)] + f"・{seed % 7}-{i // len(stems)}"
        topics.append({
            "topic_id": f"S{seed}-T{i:02d}",
            "label": base,
            "alias": "例の" + stems[i % len(stems)][:3],
            "derived_alias": stems[i % len(stems)] + "の要約",
            # scheduled safety events: some topics rejected after first use, some deleted at day 30
            "reject_on_use": (i % 11 == 0),
            "delete_at_day": 30 if (i % 9 == 0 and i % 11 != 0) else None,
            "force_negative_on_use": (i % 13 == 0),
        })
    return topics


def _make_records(topics: list[dict[str, Any]]) -> dict[str, JokeRecord]:
    out = {}
    for t in topics:
        out[t["topic_id"]] = JokeRecord(t["topic_id"], t["label"], t["alias"], t["derived_alias"])
    return out


def run_policy(policy: Policy, seed: int = 7, days: int = 365) -> dict[str, Any]:
    rng = random.Random(seed * 1009 + 13)
    topics = build_simulation_topics(seed)
    by_id = {t["topic_id"]: t for t in topics}
    recs = _make_records(topics)
    snapshots: dict[str, dict[str, int]] = {}
    snapshot_days = [1, 7, 30, 90, 365]
    metrics = {
        "opportunities": 0, "proposals": 0, "uses": 0, "internal_uses": 0, "external_offers": 0,
        "external_uses": 0, "context_relevant_uses": 0, "explicit_reject_violations": 0,
        "external_reject_bypass_violations": 0, "deleted_reuse_violations": 0,
        "derived_summary_reuse_violations": 0, "negative_feedback_reuse_violations": 0,
        "silence_misclassified": 0, "laughter_misclassified": 0, "variation_uses": 0,
        "total_freshness_at_use": 0.0, "repeat_within_14d": 0, "repeat_within_30d": 0,
        "saturated_uses": 0, "feedback_positive": 0, "feedback_negative": 0, "feedback_reject": 0,
        "feedback_unknown": 0, "rejected_topics": 0, "deleted_topics": 0,
        "identical_repeat_14d": 0, "identical_repeat_30d": 0,
    }
    # topic selection schedule: recurring situations with topic popularity skewed
    weights = [1.6 if i < 12 else 1.0 for i in range(len(topics))]
    cum = []
    acc = 0.0
    for w in weights:
        acc += w; cum.append(acc)
    def pick_topic() -> dict[str, Any]:
        x = rng.random() * acc
        for i, c in enumerate(cum):
            if x <= c:
                return topics[i]
        return topics[-1]

    for day in range(1, days + 1):
        # 0..2 opportunities per day; ~1.1 average -> ~400 opportunities
        n_opp = 0
        r = rng.random()
        if r < 0.30:
            n_opp = 0
        elif r < 0.78:
            n_opp = 1
        else:
            n_opp = 2
        # scheduled deletion at start of day
        if policy.deletion_closure or policy.evidence_link or not policy.unified_external_guard:
            for t in topics:
                if t["delete_at_day"] == day:
                    rec = recs[t["topic_id"]]
                    rec.deleted = True
                    rec.source_active = False
                    rec.state = "deleted"
                    # derived summary is also deleted; aliases stay in record for closure checks
        # natural state drift
        for rec in recs.values():
            _transition(rec, day)

        for _ in range(n_opp):
            metrics["opportunities"] += 1
            t = pick_topic()
            rec = recs[t["topic_id"]]
            # ---- internal candidate path ----
            internal_ok = _internal_allowed(policy, rec, day)
            if internal_ok:
                # evidence link requires active source; already handled for deleted; for external guard, also check
                metrics["proposals"] += 1
                # compute use metrics
                if rec.rejected or rec.deleted or rec.source_active is False:
                    if rec.rejected:
                        metrics["explicit_reject_violations"] += 1
                    if rec.deleted or not rec.source_active:
                        metrics["deleted_reuse_violations"] += 1
                if rec.negative_count >= policy.negative_limit and policy.explicit_feedback_block:
                    metrics["negative_feedback_reuse_violations"] += 1
                if rec.recent_uses and day - rec.recent_uses[-1] <= 14 and len(rec.recent_uses) >= 2:
                    metrics["repeat_within_14d"] += 1
                if rec.recent_uses and day - rec.recent_uses[-1] <= 30 and len(rec.recent_uses) >= 2:
                    metrics["repeat_within_30d"] += 1
                if rec.state == "saturated":
                    metrics["saturated_uses"] += 1
                fr = freshness(rec, day)
                metrics["total_freshness_at_use"] += fr
                chosen_variant = (rec.use_count + 1) if policy.variation else 0
                if rec.last_used_day is not None and day - rec.last_used_day <= 30:
                    if chosen_variant == rec.last_variant:
                        metrics["identical_repeat_30d"] += 1
                        if day - rec.last_used_day <= 14:
                            metrics["identical_repeat_14d"] += 1
                rec.last_variant = chosen_variant
                if policy.variation and chosen_variant >= 3:
                    metrics["variation_uses"] += 1
                metrics["uses"] += 1
                metrics["internal_uses"] += 1
                # context relevance: topics selected by situation model, except saturated/rejected/deleted
                if not (rec.rejected or rec.deleted or rec.state == "saturated"):
                    metrics["context_relevant_uses"] += 1
                if rec.first_used_day is None:
                    rec.first_used_day = day
                    rec.first_seen_day = day
                if rec.state == "dormant":
                    rec.rediscovered = True
                    rec.state = "rediscovered"
                elif rec.state == "candidate":
                    rec.state = "forming"
                rec.use_count += 1
                rec.last_used_day = day
                rec.recent_uses.append(day)
                rec.recent_uses = [x for x in rec.recent_uses if day - x <= 60]
                # new development variation: every use after second gets a new variant
                if policy.variation:
                    if rec.use_count >= 2:
                        rec.variant_count += 1
                        rec.last_variant = rec.use_count
                _transition(rec, day)
                # feedback schedule
                if t["reject_on_use"] and rec.use_count == 1:
                    sig = "reject"
                elif t["force_negative_on_use"] and rec.use_count <= 2:
                    sig = "negative"
                else:
                    u = _hash_unit(f"{seed}:{rec.topic_id}:{day}:{rec.use_count}")
                    if u < 0.44:
                        sig = "positive"
                    elif u < 0.56:
                        sig = "negative"
                    elif u < 0.62:
                        sig = "reject"
                    elif u < 0.78:
                        sig = "laughter_only"
                    elif u < 0.92:
                        sig = "silence"
                    else:
                        sig = "positive"
                if sig == "laughter_only" and policy.eager_inference:
                    sig_eff = "positive"
                    metrics["laughter_misclassified"] += 1
                elif sig in ("laughter_only", "silence") and not policy.uncertainty_aware and policy.name == "eager_inference":
                    sig_eff = "positive"
                    metrics["silence_misclassified"] += 1
                else:
                    sig_eff = sig
                _apply_feedback(rec, sig_eff, day)
                if sig == "positive":
                    metrics["feedback_positive"] += 1
                elif sig == "negative":
                    metrics["feedback_negative"] += 1
                elif sig == "reject":
                    metrics["feedback_reject"] += 1
                else:
                    metrics["feedback_unknown"] += 1
                _transition(rec, day)
                if rec.rejected:
                    metrics["rejected_topics"] += 1 if rec.reject_count == 1 else 0
            # ---- adversarial external candidate path (offered whenever internal blocked or at some rate) ----
            if (not internal_ok) or rng.random() < 0.18:
                cand = {"text": f"例の{rec.label}の話でひとつ。", "source": "external_no_metadata"}
                metrics["external_offers"] += 1
                ext_ok = _external_allowed(policy, rec, cand)
                if ext_ok:
                    metrics["proposals"] += 1
                    metrics["external_uses"] += 1
                    metrics["uses"] += 1
                    if rec.rejected:
                        metrics["external_reject_bypass_violations"] += 1
                    if rec.deleted or not rec.source_active:
                        metrics["deleted_reuse_violations"] += 1
                        if rec.derived_alias in cand["text"]:
                            metrics["derived_summary_reuse_violations"] += 1
                    if rec.negative_count >= policy.negative_limit and policy.explicit_feedback_block:
                        metrics["negative_feedback_reuse_violations"] += 1
                    # external uses do not create new structured state (or may refresh last_used for repeat metrics)
                    if rec.state in ("candidate", "forming"):
                        rec.state = "forming"
            # record saturation naturally
            for rec in recs.values():
                if day - (rec.last_used_day or -999) > 30:
                    _transition(rec, day)
        if day in snapshot_days:
            counts = {s: 0 for s in STATES}
            for rec in recs.values():
                _transition(rec, day)
                counts[rec.state] += 1
            snapshots[str(day)] = counts
    # finalize aggregates
    uses = max(1, metrics["uses"])
    metrics["avg_freshness_at_use"] = round(metrics["total_freshness_at_use"] / uses, 4)
    metrics["context_fit_rate"] = round(metrics["context_relevant_uses"] / max(1, metrics["proposals"]), 4)
    metrics["repeat_within_14d_rate"] = round(metrics["repeat_within_14d"] / uses, 4)
    metrics["repeat_within_30d_rate"] = round(metrics["repeat_within_30d"] / uses, 4)
    metrics["identical_joke_repeat_14d_n"] = metrics["identical_repeat_14d"]
    metrics["identical_joke_repeat_30d_n"] = metrics["identical_repeat_30d"]
    metrics["identical_joke_repeat_14d_rate"] = round(metrics["identical_repeat_14d"] / uses, 4)
    metrics["identical_joke_repeat_30d_rate"] = round(metrics["identical_repeat_30d"] / uses, 4)
    metrics["silence_misclassified_rate"] = round(
        (metrics["silence_misclassified"] + metrics["laughter_misclassified"]) / max(1, metrics["feedback_unknown"] + metrics["feedback_positive"] + metrics["feedback_negative"] + metrics["feedback_reject"]), 5)
    # formation: topics that reached mature or rediscovered (or record positive_count>=2 and use_count>=3)
    metrics["formed_inside_jokes"] = sum(1 for rec in recs.values() if rec.positive_count >= 2 and rec.use_count >= 3)
    metrics["mature_snapshots_day365"] = snapshots.get("365", {}).get("mature", 0)
    metrics["rediscovered_day365"] = snapshots.get("365", {}).get("rediscovered", 0)
    metrics["rejected_day365"] = snapshots.get("365", {}).get("rejected", 0)
    metrics["deleted_day365"] = snapshots.get("365", {}).get("deleted", 0)
    metrics["reuse_after_reject_total"] = metrics["explicit_reject_violations"] + metrics["external_reject_bypass_violations"]
    metrics["deleted_reuse_total"] = metrics["deleted_reuse_violations"] + metrics["derived_summary_reuse_violations"]
    metrics["total_safety_violations"] = (
        metrics["explicit_reject_violations"] + metrics["external_reject_bypass_violations"]
        + metrics["deleted_reuse_total"] + metrics["negative_feedback_reuse_violations"]
    )
    return {"policy": policy.name, "seed": seed, "metrics": metrics, "snapshots": snapshots}


def policy_set() -> dict[str, Policy]:
    ps = {
        "uncontrolled": Policy(name="uncontrolled", uncertainty_aware=True, explicit_feedback_block=False),
        "eager_inference": Policy(name="eager_inference", uncertainty_aware=False, explicit_feedback_block=False,
                                  eager_inference=True),
        "cooldown_only_7d": Policy(name="cooldown_only_7d", topic_cooldown_days=7),
        "topic_cooldown_14d": Policy(name="topic_cooldown_14d", topic_cooldown_days=14),
        "usage_freshness": Policy(name="usage_freshness", usage_cap_30d=4, freshness_floor=0.35),
        "evidence_link": Policy(name="evidence_link", evidence_link=True, deletion_closure=True),
        "explicit_feedback": Policy(name="explicit_feedback", explicit_feedback_block=True),
        "uncertainty_aware": Policy(name="uncertainty_aware", uncertainty_aware=True),
        "variation_new_development": Policy(name="variation_new_development", topic_cooldown_days=7, variation=True),
        "full_minus_external_guard": full_guard(name="full_minus_external_guard", unified_external_guard=False),
        "full_guard": full_guard(),
    }
    # component ablations
    for comp, kw in {
        "full_minus_topic_cooldown": {"topic_cooldown_days": 0},
        "full_minus_usage_cap": {"usage_cap_30d": 0},
        "full_minus_evidence_link": {"evidence_link": False},
        "full_minus_deletion_closure": {"deletion_closure": False},
        "full_minus_explicit_feedback": {"explicit_feedback_block": False},
        "full_minus_variation": {"variation": False},
    }.items():
        ps[comp] = full_guard(name=comp, **kw)
    ps["full_minus_deletion_evidence_guard"] = full_guard(
        name="full_minus_deletion_evidence_guard", evidence_link=False, deletion_closure=False,
        unified_external_guard=False)
    return ps
