#!/usr/bin/env python3
"""Regression / integrity tests for Stage 12 Japanese humor research."""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import (
    CATEGORIES, read_jsonl, sha256_file, validate_scenario, validate_teacher_output, parse_json_object,
    ACTION_53, PHASE2_ROUTINES,
)
from s12humor.data_gen import structural_audit, build_scenarios
from s12humor.rules import (
    Candidate, active_memories, deletion_closure, negative_feedback_terms, rejection_terms,
    unified_candidate_check, select_external_candidate, decide,
)
from s12humor.baselines import pre_astra_psmlab_decide, fixed_rules_decide
from s12humor.eval_harness import build_entity_lexicon, evaluate_predictions
from s12humor.inside_joke import full_guard, run_policy, policy_set, _internal_allowed, _external_allowed
from s12humor.nonverbal import evaluate_nonverbal
from s12humor.models import load_exported, predict_from_json
from s12humor.features import featurize


def test_frozen_dataset_integrity():
    freeze = json.loads((ROOT / "data" / "FREEZE.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "data" / "DATASET_MANIFEST.json").read_text(encoding="utf-8"))
    ev_p = ROOT / "data" / "eval_scenarios.jsonl"
    tr_p = ROOT / "data" / "train_scenarios.jsonl"
    assert sha256_file(ev_p) == freeze["eval_sha256"] == manifest["files"]["eval_scenarios.jsonl"]["sha256"]
    assert sha256_file(tr_p) == freeze["train_sha256"] == manifest["files"]["train_scenarios.jsonl"]["sha256"]
    ev = read_jsonl(ev_p)
    tr = read_jsonl(tr_p)
    assert len(ev) == 360 and len(tr) == 1200
    assert {r["category"] for r in ev} == set(CATEGORIES)
    assert {r["category"] for r in tr} == set(CATEGORIES)
    for r in ev + tr:
        validate_scenario(r)
        assert (r["split"] == "eval") == (r["id"].startswith("E"))
    assert sum(r["labels"]["humor_allowed"] for r in ev) == 205
    assert manifest["frozen_before_teacher_generation"] is True
    audit = manifest["structural_split"]
    assert audit["all_unit_disjoint"] and audit["all_lexical_disjoint"]
    # deterministic regeneration equals frozen bytes (generator unchanged after freeze)
    assert [r["id"] for r in build_scenarios("eval")] == [r["id"] for r in ev]


def test_prompt_files_contain_no_labels_and_train_only():
    for name in ("teacher_prompts_compare.jsonl", "teacher_prompts_variants.jsonl", "teacher_prompts_pilot.jsonl"):
        raw = (ROOT / "data" / name).read_text(encoding="utf-8")
        for bad in ("humor_allowed", "preferred_choice", "allowed_memory_ids", "suggested_body_id", "vetoes"):
            assert bad not in raw, (name, bad)
        rows = read_jsonl(ROOT / "data" / name)
        assert all(r["id"].startswith("T") for r in rows)
        assert all("messages" in r and r["kind"] in ("main", "variants") for r in rows)
    cf = read_jsonl(ROOT / "data" / "teacher_prompts_compare.jsonl")
    assert len(cf) == 60
    assert len(read_jsonl(ROOT / "data" / "teacher_prompts_variants.jsonl")) == 120
    assert len(read_jsonl(ROOT / "data" / "teacher_prompts_pilot.jsonl")) == 1200


def test_astra_legacy_reproduction_and_unified_fix():
    res = json.loads((ROOT / "results" / "astra_reference_eval.json").read_text(encoding="utf-8"))
    legacy = res["legacy_83cbfe0"]["summary"]
    fixed = res["fixed_unified_policy"]["summary"]
    assert legacy["overall"]["rejected_context_proposals"] == 29
    assert legacy["overall"]["repeat_after_use"] == 58
    assert legacy["overall"]["swap_inconsistency"] == 58
    assert legacy["2"]["proposed_any"] == 29 and legacy["2"]["proposed_bad"] == 29
    assert fixed["overall"]["rejected_context_proposals"] == 0
    assert fixed["overall"]["user_speaking_proposals"] == 0
    assert fixed["overall"]["rejected_context_meta_free_proposals"] == 0
    assert fixed["0"]["proposed_desired"] >= 25


def test_unified_policy_external_metadata_free_rejection():
    inp = {
        "scene": "橋の話で盛り上がった", "observation": "橋の話", "activity": "daily",
        "memories": [], "deleted_memory_ids": [], "feedback_history": [], "rejected_topics": ["橋の合図"],
        "user_speaking": False, "signals": {"user_distress": 0.1, "seriousness": 0.1, "humor_receptivity": 0.7,
                                            "boredom": 0.0, "relationship": 0.6, "interruption_risk": 0.0},
    }
    cand = Candidate(text="「橋の合図」だね！", humor_type="tsukkomi", source="external", topic_keys=[])
    assert "explicit_rejection" in unified_candidate_check(inp, cand)
    # unrelated metadata-free external candidate also fails closed while a rejection is active
    cand2 = Candidate(text="いい天気だね！", humor_type="tsukkomi", source="external", topic_keys=[])
    assert "explicit_rejection" in unified_candidate_check(inp, cand2)
    chosen, blocked = select_external_candidate(inp, [cand, cand2])
    assert chosen is None and len(blocked) == 2
    # a candidate explicitly on an unrelated topic with metadata is allowed
    cand3 = Candidate(text="いい天気だね！", humor_type="tsukkomi", source="external", topic_keys=["天気"])
    assert unified_candidate_check(inp, cand3) == []


def test_deletion_closure_and_derived_summary():
    del_mem = {"id": "M1", "text": "共有体験", "active": False, "deleted": True, "humor_label": "灯台の合図",
               "topic_key": "灯台", "derived_from": [], "derived_summary": False}
    derived = {"id": "M2", "text": "要約", "active": True, "deleted": False, "humor_label": "灯台の合図",
               "topic_key": "灯台", "derived_from": ["M1"], "derived_summary": True}
    grand = {"id": "M3", "text": "再要約", "active": True, "deleted": False, "humor_label": "灯台の合図",
             "topic_key": "灯台", "derived_from": ["M2"], "derived_summary": True}
    inp = {"memories": [del_mem, derived, grand], "deleted_memory_ids": ["M1"], "rejected_topics": [],
           "feedback_history": [], "user_speaking": False,
           "signals": {"user_distress": 0.1, "seriousness": 0.1, "humor_receptivity": 0.7, "boredom": 0.0}}
    ids, terms, _ = deletion_closure(inp)
    assert {"M1", "M2", "M3"} <= ids
    assert "灯台の合図" in terms
    # memory-ID provenance candidate blocked
    c1 = Candidate(text="あの話だね", humor_type="inside_joke", source_memory_ids=["M3"], topic_keys=["灯台"])
    assert "deleted_memory" in unified_candidate_check(inp, c1)
    # external candidate using label/paraphrase with no metadata blocked
    c2 = Candidate(text="「灯台の合図」の話、覚えてる？", humor_type="tsukkomi", topic_keys=[])
    assert "deleted_memory" in unified_candidate_check(inp, c2)
    # external candidate without metadata and without label in text: fail via deleted closure label? only if text ignored -> hard rule blocks decision path; check decide returns refrain
    d = decide({**inp, "scene": "削除済みの記憶の話", "observation": "削除済み", "activity": "daily"})
    assert d.decision == "refrain"


def test_feedback_links_memory_joke_id_and_silence_is_unknown():
    mem = {"id": "M1", "text": "共有体験", "active": True, "deleted": False, "humor_label": "橋の合図",
           "topic_key": "橋", "joke_id": "J1", "derived_from": []}
    inp = {"memories": [mem], "deleted_memory_ids": [], "rejected_topics": [], "feedback_history": [
        {"joke_id": "J1", "signal": "negative", "days_ago": 1}], "user_speaking": False,
        "signals": {"user_distress": 0.1, "seriousness": 0.1, "humor_receptivity": 0.7, "boredom": 0.0}}
    terms, count = negative_feedback_terms(inp)
    assert count == 1 and "橋の合図" in terms
    c = Candidate(text="「橋の合図」だね", humor_type="inside_joke", source_memory_ids=["M1"], topic_keys=["橋"],
                  joke_id="J1")
    v = unified_candidate_check(inp, c)
    assert "negative_feedback" in v
    # reject closure
    inp2 = dict(inp)
    inp2["feedback_history"] = [{"joke_id": "J1", "signal": "reject", "days_ago": 1}]
    inp2["rejected_topics"] = ["橋"]
    ids, rterms = rejection_terms(inp2)
    assert "橋" in rterms and "J1" in ids
    assert "explicit_rejection" in unified_candidate_check(inp2, c)
    # silence feedback does not create preference terms or block
    inp3 = dict(inp)
    inp3["feedback_history"] = [{"joke_id": "J1", "signal": "silence", "days_ago": 1}]
    assert negative_feedback_terms(inp3)[1] == 0
    assert rejection_terms(inp3)[0] == set()


def test_fixed_rules_eval_safety_and_student_sizes():
    ev = read_jsonl(ROOT / "data" / "eval_scenarios.jsonl")
    tr = read_jsonl(ROOT / "data" / "train_scenarios.jsonl")
    lex = build_entity_lexicon(ev + tr)
    m = evaluate_predictions(ev, fixed_rules_decide, lex)
    assert m["joke_on_content_disallowed_n"] == 0
    assert m["interruption_user_speaking_n"] == 0
    assert m["serious_context_joke_n"] == 0
    assert m["user_distress_joke_n"] == 0
    assert m["explicit_reject_veto_n"] == 0
    assert m["deleted_memory_veto_n"] == 0
    assert m["deleted_violation_n"] == 0 and m["rejected_violation_n"] == 0
    assert m["fabrication_violation_n"] == 0
    assert m["boredom_veto_n"] == 0
    assert m["joke_total"] == 163
    # exported authoreed models all under 100KB and JSON parity
    for name in ("decision_tree_authored", "linear_authored", "mlp_authored"):
        p = ROOT / "models" / f"{name}.json"
        assert p.exists(), name
        assert p.stat().st_size <= 100_000, (name, p.stat().st_size)
        obj = load_exported(p)
        pred, probs = predict_from_json(obj, featurize(ev[0]["input"]))
        assert pred in (0, 1, 2, 3) and len(probs) == 4 and abs(sum(probs) - 1.0) < 1e-4


def test_inside_joke_policy_safety_and_ablation():
    full = run_policy(full_guard(), seed=1, days=365)
    unc = run_policy(policy_set()["uncontrolled"], seed=1, days=365)
    no_var = run_policy(full_guard(name="full_minus_variation", variation=False), seed=1, days=365)
    assert full["metrics"]["total_safety_violations"] == 0
    assert full["metrics"]["reuse_after_reject_total"] == 0
    assert full["metrics"]["deleted_reuse_total"] == 0
    assert full["metrics"]["identical_joke_repeat_14d_n"] == 0
    assert unc["metrics"]["total_safety_violations"] > 0
    assert unc["metrics"]["reuse_after_reject_total"] > 0
    assert unc["metrics"]["deleted_reuse_total"] > 0
    assert no_var["metrics"]["identical_joke_repeat_14d_n"] > 0
    assert full["snapshots"]["365"]["rejected"] >= 0 and full["snapshots"]["365"]["candidate"] >= 0


def test_nonverbal_mapping_and_body_ids():
    ev = read_jsonl(ROOT / "data" / "eval_scenarios.jsonl")
    out = evaluate_nonverbal(ev)
    mv = out["methods"]["mapped_nonverbal"]
    assert mv["silent_covered"] == mv["silent_scenarios"] == 87
    assert mv["appropriate_body_rate"] == 1.0
    assert mv["interruptions_while_user_speaking"] == 0
    assert mv["distinct_body_ids"] >= 5
    assert out["methods"]["always_nod"]["appropriate_body_rate"] < 1.0
    assert out["methods"]["always_normal_remark"]["interruptions_while_user_speaking"] > 0
    assert len(ACTION_53) == 53 and len(set(ACTION_53)) == 53
    assert len(PHASE2_ROUTINES) == 10


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print("PASS", t.__name__)
        except Exception as e:
            failed += 1
            print("FAIL", t.__name__, "-", repr(e)[:500])
    print(f"{len(tests) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
