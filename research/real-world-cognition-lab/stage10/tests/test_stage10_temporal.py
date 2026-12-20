"""CPU unit tests for Stage 10 temporal models, HMM helper, importance ordering and Phase 14 adapter fields."""
import sys, unittest
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_common as C
from importance import score_event
import phase14_adapter as A14


class Stage10TemporalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import stage10_gpu_temporal as T
        cls.T = T

    def test_rolling_features_stats(self):
        T = self.T
        F = np.arange(12, dtype=np.float32).reshape(6, 2)
        R = T.rolling_features(F, 3)
        self.assertEqual(R.shape, (6, 8))
        # t=2 window rows 0,1,2
        np.testing.assert_allclose(R[2, 2:4], F[0:3].mean(0), rtol=1e-5)
        np.testing.assert_allclose(R[2, 4:6], F[0:3].max(0), rtol=1e-5)
        np.testing.assert_allclose(R[2, 6:8], F[0:3].std(0), rtol=1e-4)
        np.testing.assert_allclose(R[0, 2:4], F[0], rtol=1e-5)

    def test_tcn_gru_forward_shapes(self):
        import torch
        T = self.T
        x = torch.randn(2, 24, 7)
        tcn = T.TemporalTCN(7, out_dim=len(C.FRAME_LABELS), ch=8).eval()
        gru = T.TemporalGRU(7, out_dim=len(C.FRAME_LABELS), hidden=4).eval()
        self.assertEqual(tuple(tcn(x).shape), (2, 24, len(C.FRAME_LABELS)))
        self.assertEqual(tuple(gru(x).shape), (2, 24, len(C.FRAME_LABELS)))

    def test_gaussian_hmm_posteriors_normalized(self):
        T = self.T
        rng = np.random.RandomState(0)
        seqs = [rng.randn(15, 5).astype(np.float32) + (i % 2) * 3 for i in range(3)]
        hmm = T.fit_gaussian_hmm(seqs, n_states=2, iters=2, seed=1)
        g = T.hmm_posteriors(hmm, seqs[:1])[0]
        self.assertEqual(g.shape, (15, 2))
        np.testing.assert_allclose(g.sum(1), np.ones(15), atol=1e-6)
        self.assertTrue(np.isfinite(g).all())

    def test_importance_same_attack_context_order(self):
        normal = score_event("attack", {"hp_before": 82, "hp_after": 70, "confidence": 0.9})
        boss = score_event("attack", {"hp_before": 70, "hp_after": 58, "boss": True, "confidence": 0.9})
        low = score_event("attack", {"hp_before": 22, "hp_after": 10, "confidence": 0.9})
        near = score_event("attack", {"hp_before": 14, "hp_after": 5, "boss": True, "near_victory": True, "confidence": 0.9})
        self.assertLess(normal["importance"], boss["importance"])
        self.assertLess(boss["importance"], low["importance"])
        self.assertLess(low["importance"], near["importance"])
        # evidence-gated outcome claims
        no_cb = score_event("comeback", {"confidence": 0.8}, {"comeback_evidence": 0.1})
        self.assertEqual((no_cb["comeback"], no_cb["success"]), (0.0, 0.0))
        unk = score_event("portal_glitch", {"event_known": False})
        self.assertTrue(unk["unknown"]); self.assertEqual(unk["importance"], 0.0)
        # uncertainty damping
        lo = score_event("boss_spawn", {"confidence": 0.95}); hi = score_event("boss_spawn", {"confidence": 0.2})
        self.assertLess(hi["importance"], lo["importance"])
        # all nine required output keys
        for k in ["importance", "novelty", "urgency", "surprise", "uncertainty", "success", "failure", "comeback", "repeated_attempt"]:
            self.assertIn(k, near); self.assertGreaterEqual(near[k], 0.0); self.assertLessEqual(near[k], 1.0)

    def test_phase14_adapter_semantics(self):
        win = score_event("victory", {"confidence": 0.95, "near_victory": True})
        loss = score_event("defeat", {"confidence": 0.95})
        unk = score_event("mystery", {"event_known": False})
        aw, al, au = A14.adapt(win), A14.adapt(loss), A14.adapt(unk)
        self.assertEqual(len(aw["gate_features"]), 22)
        self.assertGreater(aw["occ"]["desirability"], 0); self.assertLess(al["occ"]["desirability"], 0)
        self.assertFalse(au["occ"]["outcome_known"])
        self.assertEqual(au["embodied"]["hint"], "NONE")
        self.assertNotEqual(A14.to_embodied_hint(loss)["hint"], "NONE")
        self.assertTrue(all(0.0 <= v <= 1.0 for v in aw["gate_features"]))


if __name__ == "__main__":
    unittest.main()
