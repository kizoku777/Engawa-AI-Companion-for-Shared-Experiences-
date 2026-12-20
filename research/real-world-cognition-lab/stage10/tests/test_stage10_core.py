"""Local CPU tests for Stage 10 data spec, simulator, metrics, ScreenChangeAnalyzer port and Phase 14 adapter."""
import sys, unittest
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_common as C
from simulator import generate_templates, make_clip, make_sequence
from importance import score_event, baseline_fixed_prior
import phase14_adapter as A14

class Stage10CoreTest(unittest.TestCase):
    def test_template_split_is_disjoint_and_deterministic(self):
        a = generate_templates(); b = generate_templates()
        self.assertEqual({k: len(v) for k, v in a.items()}, {"train": 36, "val": 8, "test_known": 8, "test_unknown": 12})
        self.assertEqual(a, b)
        ids = [t["id"] for v in a.values() for t in v]
        self.assertEqual(len(ids), len(set(ids)))

    def test_clip_taxonomy_shapes_and_evidence(self):
        T = generate_templates()
        for ev in C.EVENTS:
            arr, meta = make_clip(T["test_unknown"][0], ev, 1234)
            self.assertEqual(arr.shape, (C.CLIP_LEN, C.H, C.W, 3))
            self.assertEqual(arr.dtype, np.uint8)
            self.assertEqual(meta["event"], ev)
            self.assertEqual(meta["onset_frame"], C.ONSET)
            self.assertTrue(meta["evidence"])
            self.assertIn("observed", meta); self.assertIn("inferred", meta)
            self.assertEqual(meta["important"], int(ev in C.IMPORTANT_EVENTS))
        # deterministic
        x1, m1 = make_clip(T["train"][0], "boss_spawn", 99)
        x2, m2 = make_clip(T["train"][0], "boss_spawn", 99)
        self.assertTrue(np.array_equal(x1, x2)); self.assertEqual(m1, m2)
        # benign/normal have no event overlay: pre vs post difference should be modest vs boss/victory
        norm, _ = make_clip(T["train"][0], "normal_play", 7)
        boss, _ = make_clip(T["train"][0], "boss_spawn", 7)
        d_norm = np.abs(norm[C.ONSET].astype(float) - norm[C.ONSET - 1].astype(float)).mean()
        d_boss = np.abs(boss[C.ONSET].astype(float) - boss[C.ONSET - 1].astype(float)).mean()
        self.assertLess(d_norm, d_boss)

    def test_sequence_labels_and_events(self):
        T = generate_templates()
        seq, labels, events, meta = make_sequence(T["test_known"][0], "comeback_win", 5, n_frames=120)
        self.assertEqual(seq.shape, (120, 90, 160, 3))
        self.assertEqual(set(labels), set(C.FRAME_LABELS))
        for k, v in labels.items(): self.assertEqual(len(v), 120)
        self.assertTrue(labels["win"].sum() > 0)
        self.assertTrue(labels["comeback"].sum() > 0)
        self.assertTrue(labels["danger"].sum() > 0)
        names = [e["event"] for e in events]
        self.assertIn("victory", names); self.assertIn("comeback", names)
        for e in events: self.assertTrue(0 <= e["t"] < 120); self.assertEqual(e["time_s"], round(e["t"] / C.FPS, 2))

    def test_metrics(self):
        y = [0, 0, 1, 1]; s = [0.1, 0.2, 0.8, 0.9]
        self.assertEqual(C.auroc(y, s), 1.0)
        self.assertAlmostEqual(C.average_precision(y, s), 1.0, places=6)
        self.assertEqual(C.auroc([1, 1], [0.2, 0.3]), None)
        bm = C.binary_metrics([1, 1, 0, 0], [1, 0, 0, 0])
        self.assertEqual((bm["tp"], bm["fn"], bm["tn"], bm["fp"]), (1, 1, 2, 0))
        lo, hi = C.wilson_ci(8, 10); self.assertTrue(0 <= lo < 0.8 < hi <= 1)
        self.assertEqual(C.episode_count([0, 1, 1, 0, 0, 1], min_gap=2), 2)
        self.assertEqual(C.episode_count([0, 1, 1, 0, 1, 0], min_gap=2), 1)

    def test_screen_change_analyzer_port_matches_contract(self):
        W, H = 32, 18
        def grid_const(v): return np.full((H, W), float(v), np.float32)
        base = np.full((H, W), 40.0, np.float32)
        sub = base.copy(); sub[13:, :] = 220
        r = C.screen_change_analyze(base, sub); self.assertEqual(r["kind"], "SUBTITLE"); self.assertFalse(r["important"])
        hud = base.copy(); hud[:4, :] = 230
        r = C.screen_change_analyze(base, hud); self.assertEqual(r["kind"], "HUD"); self.assertTrue(r["important"])
        r = C.screen_change_analyze(grid_const(10), grid_const(240)); self.assertEqual(r["kind"], "SCENE_CUT"); self.assertTrue(r["important"])
        r = C.screen_change_analyze(base, base.copy()); self.assertEqual(r["kind"], "STATIC"); self.assertFalse(r["important"])

    def test_importance_context_and_adapter(self):
        base_state = {"event_known": True, "hp_before": 82, "hp_after": 70, "confidence": 0.9}
        low_state = {"event_known": True, "hp_before": 22, "hp_after": 10, "confidence": 0.9}
        boss_state = {"event_known": True, "hp_before": 70, "hp_after": 58, "boss": True, "confidence": 0.9}
        n = score_event("attack", base_state)["importance"]
        l = score_event("attack", low_state)["importance"]
        b = score_event("attack", boss_state)["importance"]
        self.assertGreater(l, n); self.assertGreater(b, n)
        self.assertEqual(baseline_fixed_prior("attack")["importance"], baseline_fixed_prior("attack")["importance"])
        u = score_event("not_an_event", {"event_known": False})
        self.assertTrue(u["unknown"]); self.assertEqual(u["importance"], 0.0); self.assertEqual(u["success"], 0.0)
        cb = score_event("comeback", {"event_known": True, "confidence": 0.9}, {"comeback_evidence": 0.1})
        self.assertEqual(cb["comeback"], 0.0); self.assertEqual(cb["success"], 0.0)
        for sc in (u, cb, score_event("attack", boss_state)):
            ad = A14.adapt(sc); self.assertEqual(len(ad["gate_features"]), 22)
            self.assertTrue(all(np.isfinite(v) for v in ad["gate_features"]))
            self.assertIn(ad["embodied"]["hint"], {"NONE", "ATTENTIVE_TENSE", "NOD_LISTENING", "QUIET_EMPATHY", "SURPRISE_GLANCE", "COOLDOWN_PRESENCE"})

if __name__ == "__main__":
    unittest.main()
