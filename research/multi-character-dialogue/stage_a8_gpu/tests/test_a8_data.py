#!/usr/bin/env python3
"""Deterministic dataset checks for Stage A8-GPU (no GPU/API)."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import a8_data as D


class TestA8Data(unittest.TestCase):
    def test_deterministic(self):
        a = D.gen_states(5, 123, "train")
        b = D.gen_states(5, 123, "train")
        self.assertEqual(a, b)
        p1 = D.gen_preference_pairs(4, 55, "train")
        p2 = D.gen_preference_pairs(4, 55, "train")
        self.assertEqual(p1, p2)

    def test_all_tasks_and_labels(self):
        states = D.gen_states(30, 88001, "train")
        for s in states:
            self.assertEqual(set(s["labels"].keys()), set(D.TASK_NAMES))
            for t, lab in s["labels"].items():
                self.assertIn(lab, D.LABELS_BY_TASK[t], (t, lab))
            self.assertEqual(len(s["features"]), 24)

    def test_ood_split_genres_and_ids_disjoint(self):
        tr = D.gen_states(100, 88001, "train")
        iid = D.gen_states(100, 88002, "iid")
        ood = D.gen_states(100, 88003, "ood")
        self.assertEqual(set(s["genre"] for s in tr), set(D.IID_GENRES))
        self.assertEqual(set(s["genre"] for s in iid), set(D.IID_GENRES))
        self.assertEqual(set(s["genre"] for s in ood), set(D.OOD_GENRES))
        ids = [set(s["state_id"] for s in g) for g in (tr, iid, ood)]
        self.assertEqual(len(ids[0] & ids[1]), 0)
        self.assertEqual(len(ids[0] & ids[2]), 0)
        self.assertEqual(len(ids[1] & ids[2]), 0)

    def test_task_input_contains_task_and_no_control_answer_field(self):
        s = D.gen_states(1, 1, "train")[0]
        txt = D.task_input(s, "T10_api_call_needed")
        self.assertIn("DeepSeek API", txt)
        self.assertEqual(D.INSTRUCTION_BY_TASK["T10_api_call_needed"], "今、DeepSeek APIの新規呼び出しが必要か？ CALL か NO_CALL。")
        # state block before task instruction should not include control labels
        self.assertNotIn("CALL_API", s["state_text"])

    def test_preference_hard_negatives_and_balance(self):
        pairs = D.gen_preference_pairs(200, 88102, "test_iid")
        types = set(p["negative_type"] for p in pairs)
        self.assertEqual(types, set(D.NEG_TYPES))
        better_a = sum(1 for p in pairs if p["better"] == "A")
        self.assertTrue(100 <= better_a <= 100 or 50 <= better_a <= 150)

    def test_saved_files_valid(self):
        d = HERE.parent / "data"
        for fn, n in [("a8_pilot_2000.jsonl", 2000), ("a8_test_iid_2000.jsonl", 2000), ("a8_test_ood_2000.jsonl", 2000), ("a8_fewshot_20.jsonl", 20)]:
            rows = [json.loads(l) for l in (d / fn).read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertEqual(len(rows), n, fn)
        man = json.loads((HERE.parent / "DATASET_MANIFEST.json").read_text(encoding="utf-8"))
        self.assertEqual(man["num_tasks"], 20)
        self.assertEqual(man["staged_counts"]["Stage4"], 300000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
