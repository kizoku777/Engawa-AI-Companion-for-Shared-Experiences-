"""Local unit tests for Stage-11 shared taxonomy / event decoding / metrics (numpy only)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gpu"))
import s11_common as C


def test_taxonomy_mappings_complete():
    assert len(C.ESC_CLASSES) == 50 and len(set(C.ESC_CLASSES)) == 50
    assert set(C.ESC_TO_TAX) == set(C.ESC_CLASSES)
    assert len(C.FSD200) == 200 and len(set(C.FSD200)) == 200
    assert set(C.FSD_TO_TAX) == set(C.FSD200)
    # all taxonomy values valid
    assert all(v in C.TAXONOMY for v in C.ESC_TO_TAX.values())
    assert all(v in C.TAXONOMY for v in C.FSD_TO_TAX.values())
    # important groups nonempty
    assert len(C.IMPORTANT_IDX) == 6 and len(C.URGENT_IDX) == 4
    # prob_to_tax shape & max aggregation
    p = np.zeros((2, 50), dtype=np.float32)
    p[0, C.ESC2I["siren"]] = 0.9
    p[1, C.ESC2I["laughing"]] = 0.8
    t = C.prob_to_tax(p)
    assert t.shape == (2, len(C.TAXONOMY))
    assert abs(t[0, C.TAX2I["alarm_warning"]] - 0.9) < 1e-6
    assert abs(t[1, C.TAX2I["laughter"]] - 0.8) < 1e-6


def test_decode_hysteresis_smoothing_merge():
    T, Cc = 40, 2
    tr = np.zeros((T, Cc), np.float32)
    tr[5, 0] = 0.7   # crosses high
    tr[6, 0] = 0.3   # above low 0.25 -> stays active
    tr[7, 0] = 0.1   # drops below low -> event [5,6] min_dur 2 frames ok
    tr[20, 0] = 0.6
    tr[21, 0] = 0.6
    tr[22, 0] = 0.1
    tr[24, 1] = 0.9
    tr[25, 1] = 0.9
    ev = C.decode_trace(tr, {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.0}, fps=10.0)
    assert 0 in ev and len(ev[0]) == 2
    assert abs(ev[0][0][0] - 0.5) < 1e-6 and abs(ev[0][0][1] - 0.6) < 1e-6
    # merge gap 1.4s merges class-0 events [0.5,0.6] and [2.0,2.1] (1.3s gap between frames)
    ev2 = C.decode_trace(tr, {"high": 0.5, "low": 0.25, "min_dur": 0.1, "merge_gap": 1.4}, fps=10.0)
    assert len(ev2[0]) == 1
    # smoothing delays onset on a longer pulse (0.8 at frames 10..14)
    trs = np.zeros((30, 1), np.float32)
    trs[10:15, 0] = 0.8
    ev4_raw = C.decode_trace(trs, {"high": 0.5, "low": 0.25, "min_dur": 0.1, "smooth": 1}, fps=10.0)
    ev4 = C.decode_trace(trs, {"high": 0.5, "low": 0.25, "min_dur": 0.1, "smooth": 3}, fps=10.0)
    assert 0 in ev4 and ev4[0][0][0] > ev4_raw[0][0][0]
    # background subtraction reduces steadily high background but keeps spike
    tr_bg = np.full((60, 1), 0.6, np.float32)
    tr_bg[30:35, 0] = 0.9
    ev5 = C.decode_trace(tr_bg, {"high": 0.45, "low": 0.25, "min_dur": 0.2, "bg_win": 2.0, "bg_beta": 0.5}, fps=10.0)
    assert 0 in ev5 and len(ev5[0]) == 1 and 2.9 <= ev5[0][0][0] <= 3.2
    # no background subtraction -> whole 6s active from first frame
    ev6 = C.decode_trace(tr_bg, {"high": 0.45, "low": 0.25, "min_dur": 0.2}, fps=10.0)
    assert len(ev6[0]) == 1 and ev6[0][0][0] <= 0.01


def test_match_events_one_to_one_and_duplicates():
    gt = [{"cls": 0, "onset": 1.0, "offset": 6.0}]
    # two overlapping predictions for same GT -> 1 hit + 1 duplicate; one unrelated -> false alarm
    preds = {0: [(1.2, 5.8, 0.9), (2.0, 4.0, 0.8)], 1: [(8.0, 9.0, 0.7)]}
    r = C.match_events(preds, gt, duration_s=60.0, iou_min=0.1)
    assert r["hits"] == 1 and r["duplicates"] == 1 and r["false_alarms"] == 1
    assert abs(r["event_precision"] - 1/3) < 1e-3 and r["event_recall"] == 1.0
    assert abs(r["onset_mae_s"] - 0.2) < 1e-6
    assert r["duplicate_rate"] == 0.5
    # class mismatch is not a hit
    r2 = C.match_events({1: [(1.0, 6.0, 0.9)]}, gt, duration_s=60.0)
    assert r2["hits"] == 0 and r2["event_recall"] == 0.0 and r2["false_alarms"] == 1
    # all-quiet reference: zero predictions
    r3 = C.match_events({}, gt, duration_s=60.0)
    assert r3["hits"] == 0 and r3["event_precision"] == 0.0 and r3["event_recall"] == 0.0
    # aggregate durations
    agg = C.aggregate_matches([r, r3])
    assert agg["hits"] == 1 and agg["gt_events"] == 2 and abs(agg["duration_s"] - 120.0) < 1e-6
    assert abs(agg["fa_per_min"] - 0.5) < 1e-3


def test_metrics_and_degradation_helpers():
    y = np.array([0, 1, 2, 3])
    p = np.eye(4, 5)[:, :4].astype(np.float32) * 0.8 + 0.05
    m = C.top1_ece(p, y)
    assert m["top1"] == 1.0 and m["ece_top1"] >= 0.0
    yb = np.array([[1, 0], [0, 1], [1, 1]])
    sb = np.array([[0.9, 0.1], [0.2, 0.9], [0.6, 0.6]])
    f = C.multilabel_f1(yb, sb, thr=0.5)
    assert 0.0 <= f["macro_f1"] <= 1.0
    assert C.ece_score(np.array([1, 0]), np.array([0.91, 0.09])) <= 0.1
    assert C.auroc(np.array([0, 0, 1, 1]), np.array([0.1, 0.2, 0.8, 0.9])) == 1.0
    # mu-law / downsample shapes & finite
    x = (0.5 * np.sin(np.linspace(0, 40, 16000))).astype(np.float32)
    y1 = C.mu_law(x)
    assert y1.shape == x.shape and np.isfinite(y1).all() and np.max(np.abs(y1)) <= 1.0
    y2 = C.downsample_roundtrip(x, 2)
    assert y2.shape == x.shape and np.isfinite(y2).all()
    # mix_at conventional SNR: source 10 dB above 0.1 RMS reference -> RMS ~0.316
    mix = np.full(16000, 0.1, dtype=np.float32)
    src = np.sin(np.linspace(0, 2 * np.pi * 100, 8000)).astype(np.float32) * 0.05
    C.mix_at(mix, src, 0.1, snr_db=10.0)
    added = mix[1600:9600] - 0.1
    ratio_db = 20 * np.log10(C.rms(added) / 0.1)
    assert abs(ratio_db - 10.0) < 0.2, ratio_db


if __name__ == "__main__":
    test_taxonomy_mappings_complete()
    test_decode_hysteresis_smoothing_merge()
    test_match_events_one_to_one_and_duplicates()
    test_metrics_and_degradation_helpers()
    print("LOCAL_TESTS_OK 4/4")
