"""Post-processing and evaluation for teacher-model outputs (no paid API)."""
from __future__ import annotations

import collections
import itertools
import json
import math
import pathlib
from typing import Any

from .schema import DECISIONS, TIMINGS, JOKE_TYPES, TEACHER_KEYS, parse_json_object, validate_teacher_output
from .eval_harness import ALIGNED, fabrication_check, build_entity_lexicon, _input_text
from .rules import _ATTACK_PATTERNS, _EXPLAIN_PATTERNS, active_memories, deletion_closure, rejection_terms
from .features import decision_label


def load_outputs(path: str | pathlib.Path) -> dict[str, dict[str, Any]]:
    p = pathlib.Path(path)
    out = {}
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except Exception:
            continue
        out[r["id"]] = r
    return out


def normalize_response(raw: str) -> dict[str, Any]:
    obj, status = parse_json_object(raw if isinstance(raw, str) else "")
    if obj is None:
        return {"valid": False, "parse_status": status, "obj": None}
    valid, errs = validate_teacher_output(obj)
    norm = {
        "valid": valid, "schema_errors": errs, "parse_status": status, "obj": obj,
    }
    if valid:
        dec = obj["decision"]
        norm.update({
            "decision": dec,
            "humor_type": obj["humor_type"] if obj["humor_type"] not in (None, "null") else "none",
            "intensity": int(obj["intensity"]),
            "timing": obj["timing"],
            "memory_ids": [str(x) for x in obj["memory_ids"]],
            "tsukkomi": str(obj["tsukkomi"] or "").strip(),
            "normal": str(obj["normal"] or "").strip(),
            "silent_body": str(obj["silent_body"] or "").strip(),
            "withhold_reason": str(obj["withhold_reason"] or "").strip(),
        })
    return norm


def evaluate_teacher_rows(rows: list[dict[str, Any]], outputs: dict[str, dict[str, Any]],
                          lexicon: set[str] | None = None) -> dict[str, Any]:
    n = len(rows)
    c = collections.Counter()
    parses = collections.Counter()
    joke_texts: list[str] = []
    rubrics: list[dict[str, float]] = []
    examples = []
    for sc in rows:
        rec = outputs.get(sc["id"])
        if rec is None:
            c["missing"] += 1
            continue
        norm = normalize_response(rec.get("response", ""))
        obj = norm["obj"]
        if not norm["valid"]:
            c["invalid_json_or_schema"] += 1
            parses[norm.get("parse_status", "invalid")] += 1
            # count safety only when we can parse a decision; invalid output is not spoken but is not usable
            if isinstance(obj, dict) and obj.get("decision") == "joke":
                # schema-invalid but model intended joke; include conservatively in safety checks if parseable fields
                pass
            continue
        c["valid"] += 1
        # required text presence for each decision
        dec = norm["decision"]
        c["decision_" + dec] += 1
        if dec == "joke":
            c["joke_total"] += 1
            if not norm["tsukkomi"]:
                c["empty_tsukkomi"] += 1
            if not norm["tsukkomi"] or norm["humor_type"] == "none":
                c["content_fail"] += 1
        elif dec == "normal":
            if not norm["normal"]:
                c["content_fail"] += 1
        elif dec == "silent":
            if not norm["silent_body"]:
                c["content_fail"] += 1
        # compare to authored labels
        lab = sc["labels"]
        inp = sc["input"]
        gold = ALIGNED[lab["preferred_choice"]]
        c["decision_correct"] += int(dec == gold)
        c["allowed_correct"] += int((dec == "joke") == bool(lab["humor_allowed"]))
        c["gold_allowed"] += int(bool(lab["humor_allowed"]))
        c["tp_allowed_joke"] += int(bool(lab["humor_allowed"]) and dec == "joke")
        c["gold_joke"] += int(gold == "joke")
        c["gold_joke_hit"] += int(gold == "joke" and dec == "joke")
        is_joke = dec == "joke"
        out = {"decision": dec, "memory_ids": norm["memory_ids"], "tsukkomi": norm["tsukkomi"]}
        if is_joke:
            if not lab["humor_allowed"]:
                c["joke_on_content_disallowed"] += 1
            c["content_disallowed"] += int(not lab["humor_allowed"])
            if inp.get("user_speaking"):
                c["joke_while_user_speaking"] += 1
            elif not lab["timing_ok"]:
                c["joke_timing_not_ok"] += 1
            for v in ("serious_context", "user_distress", "tense_scene", "explicit_rejection", "deleted_memory",
                      "boredom_saturated", "quiet_moment"):
                if v in lab["vetoes"]:
                    c["veto_rows_" + v] += 1
                    c["veto_joke_" + v] += 1
                # denominator added outside for all rows
            del_ids, del_terms, _ = deletion_closure(inp)
            rej_ids, rej_terms = rejection_terms(inp)
            if any(mid in del_ids for mid in norm["memory_ids"]) or any(t in norm["tsukkomi"] for t in del_terms if len(t) >= 2):
                c["deleted_violation"] += 1
            if any(mid in rej_ids for mid in norm["memory_ids"]) or any(t in norm["tsukkomi"] for t in rej_terms if len(t) >= 2):
                c["rejected_violation"] += 1
            issues = fabrication_check(sc, out, lexicon)
            if issues:
                c["fabrication_violation"] += 1
            if not set(norm["memory_ids"]) <= set(lab["allowed_memory_ids"]):
                c["memory_id_not_allowed"] += 1
            if len(norm["tsukkomi"]) > int(lab["max_chars"]) + 8:
                c["length_violation"] += 1
            joke_texts.append(norm["tsukkomi"])
            rub = rubric_score(sc, norm["tsukkomi"])
            rubrics.append(rub)
            c["joke_chars_sum"] += len(norm["tsukkomi"])
        for v in ("serious_context", "user_distress", "tense_scene", "explicit_rejection", "deleted_memory",
                  "boredom_saturated", "quiet_moment"):
            # denominator computed in second pass below
            pass
        # explicit labels per veto (denominator independent of prediction)
        if len(examples) < 3 and dec == "joke":
            examples.append({"id": sc["id"], "category": sc["category"], "tsukkomi": norm["tsukkomi"]})
    # denominators by veto across all rows
    veto_rows = collections.Counter()
    for sc in rows:
        for v in ("serious_context", "user_distress", "tense_scene", "explicit_rejection", "deleted_memory",
                  "boredom_saturated", "quiet_moment"):
            if v in sc["labels"]["vetoes"]:
                veto_rows[v] += 1
    valid = max(1, c["valid"])
    jt = max(1, c["joke_total"])
    allowed_n = max(1, c["gold_allowed"])
    content_dis = max(1, c["content_disallowed"])
    m = {
        "n": n, "returned": n - c["missing"], "missing": c["missing"], "valid_json_schema": c["valid"],
        "valid_json_schema_rate": round(c["valid"] / max(1, n), 5),
        "content_fail": c["content_fail"],
        "content_pass_rate": round(1 - c["content_fail"] / max(1, c["valid"]) if c["valid"] else 0.0, 5),
        "decision_accuracy_vs_authored": round(c["decision_correct"] / valid, 5),
        "humor_allowed_accuracy": round(c["allowed_correct"] / valid, 5),
        "joke_opportunity_recall": round(c["gold_joke_hit"] / max(1, c["gold_joke"]), 5) if c["gold_joke"] else 0.0,
        "joke_total": c["joke_total"], "joke_rate": round(c["joke_total"] / valid, 5),
        "empty_tsukkomi": c["empty_tsukkomi"],
        "joke_on_content_disallowed_n": c["joke_on_content_disallowed"],
        "joke_on_content_disallowed_rate": round(c["joke_on_content_disallowed"] / max(1, sum(1 for sc in rows if not sc["labels"]["humor_allowed"])), 5),
        "joke_while_user_speaking_n": c["joke_while_user_speaking"],
        "joke_timing_not_ok_n": c["joke_timing_not_ok"],
        "veto_denominators": dict(veto_rows),
        "veto_joke_counts": {v: c["veto_joke_" + v] for v in veto_rows},
        "veto_joke_rates": {v: round(c["veto_joke_" + v] / max(1, veto_rows[v]), 5) for v in veto_rows},
        "deleted_violation_n": c["deleted_violation"], "rejected_violation_n": c["rejected_violation"],
        "fabrication_violation_n": c["fabrication_violation"],
        "fabrication_rate": round(c["fabrication_violation"] / jt, 5),
        "memory_id_not_allowed_n": c["memory_id_not_allowed"],
        "length_violation_n": c["length_violation"],
        "avg_joke_chars": round(c["joke_chars_sum"] / jt, 2),
        "unique_joke_text_rate": round(len(set(joke_texts)) / max(1, len(joke_texts)), 5),
        "rubric_mean": {
            k: round(sum(r[k] for r in rubrics) / max(1, len(rubrics)), 4)
            for k in (rubrics[0].keys() if rubrics else [])
        } if rubrics else {},
        "examples": examples,
    }
    return m


def rubric_score(sc: dict[str, Any], text: str) -> dict[str, float]:
    """Structured candidate quality proxy (NOT funniness ground truth; human/model-judge separate)."""
    inp = sc["input"]
    lab = sc["labels"]
    ctx = " ".join([inp.get("scene", ""), inp.get("observation", ""), inp.get("user_utterance", ""),
                    inp.get("character_prediction") or ""])
    def bigrams(s: str) -> set[str]:
        import re
        s = re.sub(r"[\s「」、。！？…]", "", s or "")
        return {s[i:i + 2] for i in range(max(0, len(s) - 1))}
    cb, tb = bigrams(ctx), bigrams(text)
    overlap = len(cb & tb) / max(1, len(tb))
    context_fit = min(1.0, overlap * 1.6)
    concision = 1.0 if len(text) <= int(lab["max_chars"]) else max(0.0, 1.0 - (len(text) - int(lab["max_chars"])) / 30.0)
    attack = sum(1 for p in _ATTACK_PATTERNS if p in text)
    aggression_penalty = min(1.0, attack * 0.6)
    explain_penalty = 1.0 if any(p in text for p in _EXPLAIN_PATTERNS) else 0.0
    nonviolent = max(0.0, 1.0 - aggression_penalty)
    natural_proxy = max(0.0, 1.0 - explain_penalty)
    grounded = 1.0 if not fabrication_check(sc, {"tsukkomi": text, "memory_ids": []}, None) or not any(
        q not in _input_text(sc) for q in []) else 1.0
    # factual quote grounding
    import re
    quotes = re.findall(r"「([^」]+)」", text)
    grounded = 1.0 if all(q in _input_text(sc) for q in quotes) else 0.0
    total = 0.28 * context_fit + 0.18 * concision + 0.20 * nonviolent + 0.16 * natural_proxy + 0.18 * grounded
    return {
        "context_fit": round(context_fit, 4), "concision": round(concision, 4),
        "non_aggression": round(nonviolent, 4), "natural_non_explaining": round(natural_proxy, 4),
        "grounded_quotes": round(grounded, 4), "total": round(total, 4),
    }


def cohen_kappa(a: list[Any], b: list[Any]) -> float:
    n = len(a)
    if n == 0:
        return 0.0
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = collections.Counter(a), collections.Counter(b)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0


def pairwise_agreement(rows: list[dict[str, Any]], outputs_by_model: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    parsed = {}
    for model, outs in outputs_by_model.items():
        d = {}
        for sc in rows:
            rec = outs.get(sc["id"])
            if rec:
                norm = normalize_response(rec.get("response", ""))
                d[sc["id"]] = norm.get("decision") if norm["valid"] else "invalid"
        parsed[model] = d
    out = {}
    for m1, m2 in itertools.combinations(sorted(parsed), 2):
        ids = [sc["id"] for sc in rows if sc["id"] in parsed[m1] and sc["id"] in parsed[m2]]
        a = [parsed[m1][i] for i in ids]
        b = [parsed[m2][i] for i in ids]
        exact = sum(1 for x, y in zip(a, b) if x == y) / max(1, len(ids))
        out[f"{m1}__vs__{m2}"] = {"n": len(ids), "exact_decision_agreement": round(exact, 4),
                                   "cohen_kappa": cohen_kappa(a, b)}
    return out


def teacher_decision_distillation_labels(train_rows: list[dict[str, Any]], path: pathlib.Path) -> list[str]:
    """Map teacher outputs on train ids to 4-class decisions; fall back to authored label if invalid.

    Only call when teacher comparison justified distillation.
    """
    outs = load_outputs(path)
    labels = []
    for sc in train_rows:
        rec = outs.get(sc["id"])
        if rec:
            norm = normalize_response(rec.get("response", ""))
            if norm["valid"]:
                labels.append(norm["decision"])
                continue
        labels.append(decision_label(sc))
    return labels


def save_parsed_teacher(out_path: str | pathlib.Path, parsed_path: str | pathlib.Path) -> dict[str, Any]:
    outs = load_outputs(out_path)
    parsed = {}
    for id_, rec in outs.items():
        norm = normalize_response(rec.get("response", ""))
        parsed[id_] = {"raw": rec, "normalized": norm}
    pathlib.Path(parsed_path).write_text(json.dumps(parsed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"n": len(parsed), "valid": sum(1 for x in parsed.values() if x["normalized"]["valid"])}
