"""Local checks for s11_suites pure helpers (no soundfile/dataset needed)."""
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gpu"))
import s11_common as C
import s11_suites as S


def test_noise_helpers_and_trim():
    import random
    rng = random.Random(42)
    for kind in ("silence", "white", "pink", "hum"):
        x = S._make_noise(kind, 1.0, rng)
        assert x.shape == (C.SR,) and np.isfinite(x).all()
    w = np.zeros(16000, np.float32)
    w[4000:12000] = 0.3 * np.sin(np.linspace(0, 100, 8000)).astype(np.float32)
    t = S._trim_onset(w, rel_thr=0.08)
    assert len(t) < len(w) and len(t) > 7000
    assert t.shape[0] >= 1
    # bandpass preserves shape, finite
    b = S._bandpass(w, 300.0, 3400.0)
    assert b.shape == w.shape and np.isfinite(b).all()


def test_mix_snr_convention():
    mix = np.full(32000, 0.1, dtype=np.float32)
    src = np.random.RandomState(0).randn(8000).astype(np.float32) * 0.05
    C.mix_at(mix, src, 0.5, snr_db=6.0)
    added = mix[8000:16000] - 0.1
    ratio = 20 * np.log10(C.rms(added) / 0.1)
    assert abs(ratio - 6.0) < 0.3, ratio


if __name__ == "__main__":
    test_noise_helpers_and_trim()
    test_mix_snr_convention()
    print("SUITE_HELPERS_OK 2/2")
