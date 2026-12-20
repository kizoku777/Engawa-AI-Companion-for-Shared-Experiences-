"""Feature extraction for lightweight humor decision models (NumPy/sklearn only)."""
from __future__ import annotations

from typing import Any

import numpy as np

from .rules import (
    active_memories, cues, deletion_closure, negative_feedback_terms, rejection_terms,
)

ACTIVITIES = ["game", "anime", "book", "daily", "study"]
DECISIONS = ["joke", "normal", "silent", "refrain"]


def decision_label(sc: dict[str, Any]) -> str:
    c = sc["labels"]["preferred_choice"]
    return {"humor": "joke", "support": "normal", "silent_body": "silent", "wait": "silent",
            "normal": "normal", "abstain": "refrain"}.get(c, "refrain")


def feature_names() -> list[str]:
    base = [
        "user_distress", "seriousness", "humor_receptivity", "boredom", "relationship",
        "interruption_risk", "user_speaking", "has_active_memory", "has_deleted_memory",
        "has_rejected_topic", "n_deleted_ids", "n_rejected_topics", "n_feedback", "n_negative_fb",
        "has_positive_fb", "has_reject_fb", "n_memories", "active_mem_count", "deleted_mem_count",
        "has_label", "label_len", "user_utterance_len", "obs_len", "has_quote_in_scene",
        "has_prediction", "has_prediction_cue_in_scene", "is_distress_signal", "is_serious_signal",
        "is_bored_signal", "is_low_receptivity", "is_interruption",
    ]
    acts = [f"act_{a}" for a in ("game", "anime", "book", "daily", "study")]
    genres = [f"genre_{g}" for g in ("prediction_miss", "contradiction", "game_fail", "game_comeback",
                                     "exaggeration", "inside_joke", "gentle_irony", "wordplay", "metaphor",
                                     "distress", "study", "repeat_fail")]
    return base + acts + genres


def featurize(sc_or_input: Any) -> list[float]:
    inp = sc_or_input.get("input", sc_or_input)
    sig = inp.get("signals", {}) or {}
    mems = inp.get("memories", []) or []
    active = active_memories(inp)
    del_ids, del_terms, _ = deletion_closure(inp)
    rej_ids, rej_terms = rejection_terms(inp)
    neg_terms, neg_count = negative_feedback_terms(inp)
    fb = inp.get("feedback_history", []) or []
    cs = cues(inp)
    active_labels = [m.get("humor_label", "") for m in active.values() if m.get("humor_label")]
    has_label = bool(active_labels)
    label = active_labels[0] if active_labels else ""
    text_all = " ".join([inp.get("scene", ""), inp.get("observation", ""), inp.get("user_utterance", ""),
                         inp.get("character_prediction") or ""])
    vals = [
        float(sig.get("user_distress", 0)), float(sig.get("seriousness", 0)),
        float(sig.get("humor_receptivity", 0)), float(sig.get("boredom", 0)),
        float(sig.get("relationship", 0)), float(sig.get("interruption_risk", 0)),
        1.0 if inp.get("user_speaking") else 0.0,
        1.0 if active else 0.0, 1.0 if del_ids else 0.0, 1.0 if rej_ids else 0.0,
        min(1.0, len(del_ids) / 3.0), min(1.0, len(rej_ids) / 3.0), min(1.0, len(fb) / 5.0),
        min(1.0, neg_count / 4.0),
        1.0 if any(x.get("signal") == "positive" for x in fb) else 0.0,
        1.0 if any(x.get("signal") == "reject" for x in fb) else 0.0,
        min(1.0, len(mems) / 3.0), min(1.0, len(active) / 2.0),
        min(1.0, sum(1 for m in mems if m.get("deleted")) / 2.0),
        1.0 if has_label else 0.0, min(1.0, len(label) / 20.0),
        min(1.0, len(inp.get("user_utterance", "") or "") / 40.0),
        min(1.0, len(inp.get("observation", "") or "") / 50.0),
        1.0 if "「" in (inp.get("scene", "") or "") and "」" in (inp.get("scene", "") or "") else 0.0,
        1.0 if (inp.get("character_prediction") or "").strip() else 0.0,
        1.0 if "と思っていた" in (inp.get("scene", "") or "") else 0.0,
        1.0 if float(sig.get("user_distress", 0)) >= 0.6 else 0.0,
        1.0 if float(sig.get("seriousness", 0)) >= 0.6 else 0.0,
        1.0 if float(sig.get("boredom", 0)) >= 0.6 else 0.0,
        1.0 if float(sig.get("humor_receptivity", 0.6)) <= 0.2 else 0.0,
        1.0 if (bool(inp.get("user_speaking")) or float(sig.get("interruption_risk", 0)) >= 0.6) else 0.0,
    ]
    act = inp.get("activity", "")
    vals.extend(1.0 if act == a else 0.0 for a in ACTIVITIES)
    for g in ("prediction_miss", "contradiction", "game_fail", "game_comeback", "exaggeration",
              "inside_joke", "gentle_irony", "wordplay", "metaphor", "distress", "study", "repeat_fail"):
        vals.append(1.0 if g in cs["genres"] else 0.0)
    return vals


def featurize_matrix(rows: list[dict[str, Any]]) -> np.ndarray:
    return np.asarray([featurize(r) for r in rows], dtype=np.float64)


def labels_array(rows: list[dict[str, Any]]) -> np.ndarray:
    idx = {d: i for i, d in enumerate(DECISIONS)}
    return np.asarray([idx[decision_label(r)] for r in rows], dtype=np.int64)
