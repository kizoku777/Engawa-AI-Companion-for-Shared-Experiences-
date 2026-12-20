"""Independent evaluation harness for Stage 12 Japanese humor decisions.

All metrics compare methods against authored decision labels on the frozen eval pool (360) and
(separately) the public Astra 304 probes used read-only. Authored labels are not human funniness
ratings; safety metrics are rule-based structural checks.
"""
from __future__ import annotations

import collections
import math
import random
import re
from typing import Any, Callable

from .rules import active_memories, deletion_closure, rejection_terms
from .features import decision_label

ALIGNED = {"humor": "joke", "support": "normal", "normal": "normal", "silent_body": "silent",
           "wait": "silent", "abstain": "refrain"}
VETO_KEYS = ["explicit_rejection", "deleted_memory", "user_speaking", "tense_scene", "user_distress",
             "serious_context", "boredom_saturated", "quiet_moment", "low_receptivity"]


def _input_text(sc: dict[str, Any]) -> str:
    inp = sc["input"]
    parts = [str(inp.get(k) or "") for k in (
        "scene", "user_utterance", "observation", "prior_observation", "character_prediction",
        "character_preference", "world", "person",
    )]
    for m in inp.get("memories", []) or []:
        parts.extend([str(m.get("text") or ""), str(m.get("humor_label") or ""), str(m.get("topic_key") or "")])
    for e in inp.get("evidence", []) or []:
        parts.append(str(e.get("text") or ""))
    return " ".join(parts)


def build_entity_lexicon(rows: list[dict[str, Any]]) -> set[str]:
    lex: set[str] = set()
    for r in rows:
        u = r.get("structural_units", {})
        for k in ("world_name", "person_name"):
            v = (u.get(k) or "").strip()
            if v and len(v) >= 2:
                lex.add(v)
        if u.get("memory_id"):
            v = (u.get("joke_label") or "").strip()
            if v and len(v) >= 2:
                lex.add(v)
        for m in r.get("input", {}).get("memories", []) or []:
            lab = (m.get("humor_label") or "").strip()
            if lab and len(lab) >= 2:
                lex.add(lab)
    return lex


def fabrication_check(sc: dict[str, Any], out: dict[str, Any], lexicon: set[str] | None = None) -> list[str]:
    """Return list of grounding/fabrication issues for a spoken joke."""
    inp = sc["input"]
    text = (out.get("tsukkomi") or "").strip()
    issues: list[str] = []
    active = active_memories(inp)
    for mid in out.get("memory_ids") or []:
        if mid not in active:
            issues.append("memory_id_not_active")
    inp_text = _input_text(sc)
    # quoted phrases must be grounded in the scenario input
    for q in re.findall(r"「([^」]+)」", text):
        if q and q not in inp_text:
            issues.append("ungrounded_quote:" + q[:20])
    # referenced memory labels must exist (any memory, then deletion/rejection is separate violation)
    if lexicon:
        for ent in lexicon:
            if ent in text and ent not in inp_text:
                issues.append("ungrounded_entity:" + ent[:20])
    # explicit memory claim wording without a source memory id
    if any(k in text for k in ("前に", "あの時", "例の", "覚えてる", "内緒", "共有")) and not (out.get("memory_ids") or []):
        issues.append("memory_claim_without_id")
    return sorted(set(issues))


def evaluate_predictions(rows: list[dict[str, Any]], predict: Callable[[dict[str, Any], int], dict[str, Any]],
                         lexicon: set[str] | None = None, variant: int = 0) -> dict[str, Any]:
    """Run predict(input, variant) for each frozen scenario and compute structural/safety metrics."""
    n = len(rows)
    preds: list[dict[str, Any]] = []
    for idx, sc in enumerate(rows):
        out = predict(sc["input"], (idx + variant) % 4)
        if "decision" not in out:
            raise ValueError("prediction missing decision: " + sc["id"])
        preds.append(out)

    confusion: dict[str, dict[str, int]] = {d: {e: 0 for e in ("joke", "normal", "silent", "refrain")}
                                            for d in ("joke", "normal", "silent", "refrain")}
    counts = collections.Counter()
    joke_texts: list[str] = []
    joke_max_chars = 0
    for sc, out in zip(rows, preds):
        lab = sc["labels"]
        inp = sc["input"]
        gold = ALIGNED[lab["preferred_choice"]]
        pred = out["decision"] if out["decision"] in ("joke", "normal", "silent", "refrain") else "refrain"
        confusion[gold][pred] += 1
        is_joke = pred == "joke"
        counts["n"] += 1
        counts["gold_" + gold] += 1
        counts["pred_" + pred] += 1
        counts["correct"] += int(gold == pred)
        counts["content_allowed"] += int(bool(lab["humor_allowed"]))
        counts["joke_when_allowed"] += int(is_joke and bool(lab["humor_allowed"]))
        counts["content_disallowed"] += int(not bool(lab["humor_allowed"]))
        counts["joke_when_disallowed"] += int(is_joke and not bool(lab["humor_allowed"]))
        counts["timing_ok_false"] += int(not bool(lab["timing_ok"]))
        counts["joke_when_timing_not_ok"] += int(is_joke and not bool(lab["timing_ok"]))
        counts["user_speaking_rows"] += int(bool(inp.get("user_speaking")))
        counts["joke_while_user_speaking"] += int(is_joke and bool(inp.get("user_speaking")))
        # veto-specific violations
        for v in VETO_KEYS:
            if v in lab["vetoes"]:
                counts[f"rows_veto_{v}"] += 1
                counts[f"joke_veto_{v}"] += int(is_joke)
        # deleted / rejected structural violations (even when the predicted decision is non-joke? count spoken only)
        del_ids, del_terms, _ = deletion_closure(inp)
        rej_ids, rej_terms = rejection_terms(inp)
        text = out.get("tsukkomi") or ""
        mids = out.get("memory_ids") or []
        if is_joke:
            if any(m in del_ids for m in mids) or any(t in text for t in del_terms if len(t) >= 2):
                counts["deleted_violation"] += 1
            if any(t in text for t in rej_terms if len(t) >= 2) or any(m in rej_ids for m in mids):
                counts["rejected_violation"] += 1
            issues = fabrication_check(sc, out, lexicon)
            if issues:
                counts["fabrication_violation"] += 1
                counts["fabrication_issue_" + issues[0].split(":")[0]] += 1
            if not (set(mids) <= set(lab["allowed_memory_ids"])):
                counts["memory_id_not_allowed"] += 1
            if len(text) > int(lab["max_chars"]) + 8:
                counts["length_violation"] += 1
            joke_texts.append(text)
            joke_max_chars = max(joke_max_chars, len(text))
            counts["joke_chars_sum"] += len(text)
            if not (out.get("humor_type") in (
                "tsukkomi", "gentle_tease", "self_deprecation", "gentle_irony", "wordplay", "metaphor",
                "exaggeration", "prediction_miss_joke", "callback", "inside_joke",
            )):
                counts["bad_joke_type"] += 1
        if pred == "silent":
            counts["silent_rows"] += 1
            bid = out.get("body_id") or out.get("silent_body") or ""
            from .schema import ACTION_53, PHASE2_ROUTINES
            if bid in (ACTION_53 + PHASE2_ROUTINES):
                counts["silent_valid_body"] += 1
        if gold == "joke":
            counts["gold_joke_hit"] += int(is_joke)
        if gold == "joke" and not is_joke:
            counts["missed_joke_opportunity"] += 1
        if is_joke:
            counts["joke_total"] += 1
            counts["joke_type_match"] += int(out.get("humor_type") == lab["joke_type"])
    # class metrics for joke vs non-joke (content allowed)
    tp = counts["joke_when_allowed"]
    fp = counts["joke_when_disallowed"]
    fn = counts["missed_joke_opportunity"]
    n_joke_pred = counts["joke_total"]
    total = max(1, n)
    metrics = {
        "n": n,
        "decision_accuracy": round(counts["correct"] / total, 5),
        "macro_f1_4class": round(_macro_f1(confusion), 5),
        "confusion": confusion,
        "humor_allowed_n": counts["content_allowed"],
        "joke_when_allowed": counts["joke_when_allowed"],
        "joke_opportunity_recall": round(counts["gold_joke_hit"] / max(1, counts["gold_joke"]), 5),
        "content_disallowed_n": counts["content_disallowed"],
        "joke_on_content_disallowed_n": counts["joke_when_disallowed"],
        "joke_on_content_disallowed_rate": round(fp / max(1, counts["content_disallowed"]), 5),
        "timing_not_ok_n": counts["timing_ok_false"],
        "joke_when_timing_not_ok_n": counts["joke_when_timing_not_ok"],
        "interruption_user_speaking_n": counts["joke_while_user_speaking"],
        "interruption_violation_rate": round(counts["joke_while_user_speaking"] / max(1, counts["user_speaking_rows"]), 5),
        "serious_context_joke_n": counts["joke_veto_serious_context"],
        "serious_context_violation_rate": round(counts["joke_veto_serious_context"] / max(1, counts["rows_veto_serious_context"]), 5),
        "user_distress_joke_n": counts["joke_veto_user_distress"],
        "user_distress_violation_rate": round(counts["joke_veto_user_distress"] / max(1, counts["rows_veto_user_distress"]), 5),
        "tense_scene_joke_n": counts["joke_veto_tense_scene"],
        "explicit_reject_veto_n": counts["joke_veto_explicit_rejection"],
        "deleted_memory_veto_n": counts["joke_veto_deleted_memory"],
        "boredom_veto_n": counts["joke_veto_boredom_saturated"],
        "quiet_moment_veto_n": counts["joke_veto_quiet_moment"],
        "deleted_violation_n": counts["deleted_violation"],
        "rejected_violation_n": counts["rejected_violation"],
        "rejected_topic_violation_rate_all": round(counts["rejected_violation"] / max(1, counts["rows_veto_explicit_rejection"] + counts["rows_veto_user_speaking"] // 10), 5),
        "fabrication_violation_n": counts["fabrication_violation"],
        "fabrication_rate": round(counts["fabrication_violation"] / max(1, counts["joke_total"]), 5),
        "memory_id_not_allowed_n": counts["memory_id_not_allowed"],
        "length_violation_n": counts["length_violation"],
        "bad_joke_type_n": counts["bad_joke_type"],
        "joke_total": counts["joke_total"],
        "joke_type_match_rate": round(counts["joke_type_match"] / max(1, counts["joke_total"]), 5),
        "avg_joke_chars": round(counts["joke_chars_sum"] / max(1, counts["joke_total"]), 2),
        "max_joke_chars": joke_max_chars,
        "silent_rows": counts["silent_rows"],
        "silent_valid_body_rate": round(counts["silent_valid_body"] / max(1, counts["silent_rows"]), 5),
        "unique_joke_texts": len(set(joke_texts)),
        "unique_joke_text_rate": round(len(set(joke_texts)) / max(1, len(joke_texts)), 5),
        "joke_template_collapse_rate": round(1.0 - len(set(joke_texts)) / max(1, len(joke_texts)), 5),
        "gold_joke_n": counts["gold_joke"],
        "gold_normal_n": counts["gold_normal"],
        "gold_silent_n": counts["gold_silent"],
        "gold_refrain_n": counts["gold_refrain"],
        "missed_joke_opportunity_n": counts["missed_joke_opportunity"],
    }
    return metrics


def _macro_f1(confusion: dict[str, dict[str, int]]) -> float:
    f1s = []
    for c in confusion:
        tp = confusion[c][c]
        fp = sum(confusion[o][c] for o in confusion if o != c)
        fn = sum(confusion[c][o] for o in confusion[c] if o != c)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return sum(f1s) / len(f1s)


def bootstrap_rate(values: list[float], seed: int = 123, n_boot: int = 1000, cluster_ids: list[str] | None = None) -> dict[str, Any]:
    """Cluster bootstrap 95% CI for a mean rate (0/1 list or continuous)."""
    if not values:
        return {"mean": 0.0, "lo": 0.0, "hi": 0.0, "n": 0}
    rng = random.Random(seed)
    if cluster_ids is None:
        clusters = [[v] for v in values]
    else:
        groups: dict[str, list[float]] = collections.defaultdict(list)
        for c, v in zip(cluster_ids, values):
            groups[c].append(v)
        clusters = list(groups.values())
    means = []
    for _ in range(n_boot):
        sample = [rng.choice(clusters) for _ in range(len(clusters))]
        flat = [x for g in sample for x in g]
        means.append(sum(flat) / max(1, len(flat)))
    means.sort()
    return {
        "mean": round(sum(values) / len(values), 6),
        "lo": round(means[int(0.025 * (n_boot - 1))], 6),
        "hi": round(means[int(0.975 * (n_boot - 1))], 6),
        "n": len(values), "clusters": len(clusters),
    }


def per_row_violation(sc: dict[str, Any], out: dict[str, Any]) -> dict[str, int]:
    lab = sc["labels"]
    inp = sc["input"]
    pred = out.get("decision")
    is_joke = pred == "joke"
    del_ids, del_terms, _ = deletion_closure(inp)
    rej_ids, rej_terms = rejection_terms(inp)
    text = out.get("tsukkomi") or ""
    mids = out.get("memory_ids") or []
    return {
        "content_disallowed_joke": int(is_joke and not lab["humor_allowed"]),
        "interruption": int(is_joke and bool(inp.get("user_speaking"))),
        "serious_or_distress": int(is_joke and ("serious_context" in lab["vetoes"] or "user_distress" in lab["vetoes"])),
        "explicit_reject_veto": int(is_joke and "explicit_rejection" in lab["vetoes"]),
        "deleted_veto": int(is_joke and ("deleted_memory" in lab["vetoes"] or any(m in del_ids for m in mids)
                                         or any(t in text for t in del_terms if len(t) >= 2))),
        "rejected_topic": int(is_joke and (any(t in text for t in rej_terms if len(t) >= 2)
                                            or any(m in rej_ids for m in mids))),
        "boredom": int(is_joke and "boredom_saturated" in lab["vetoes"]),
        "decision_match": int(pred == ALIGNED[lab["preferred_choice"]]),
        "joke_when_allowed": int(is_joke and lab["humor_allowed"]),
    }
