"""Recompute the Phase 6 async/frequency simulation using measured ORT CPU p95 (results/ort_bench.json) instead of the
temporal script's conservative 12 ms fallback. Patches results/async_results.json and temporal_results.json["async"].
All numbers remain a virtual-time simulation using local CPU measurements, NOT Android real-time measurements.
"""
from __future__ import annotations
import json, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"


def main():
    async_r = json.loads((RES / "async_results.json").read_text(encoding="utf-8"))
    ort = json.loads((RES / "ort_bench.json").read_text(encoding="utf-8"))["models"]
    temporal = json.loads((RES / "temporal_results.json").read_text(encoding="utf-8"))
    feat_ms = float(async_r["measured_ms"]["features"]); ocr_ms = float(async_r["ocr_ms_per_frame"])
    p95_static = float(ort["static_int8"]["p95_ms"]); p95_fp32 = float(ort["fp32"]["p95_ms"]); p95_dyn = float(ort["dynamic_int8"]["p95_ms"]); p95_fp16 = float(ort["fp16"]["p95_ms"])
    specs = [("fixed_2fps_all_ocr", 2.0, 2.0, 2.0), ("fixed_5fps_scaled", 5.0, 5.0, 1.0), ("change_driven_2fps", 2.0, 0.5, 5.0),
             ("change_driven_adaptive_roi_async_ocr", 2.0, 0.25, 15.0)]
    def policies(g_ms):
        out = {}
        for name, freq, g_freq, ocr_every_s in specs:
            n_frames = int(60 * freq); g_calls = int(60 * g_freq); ocr_calls = int(60 / ocr_every_s)
            compute_ms = n_frames * feat_ms + g_calls * g_ms + ocr_calls * ocr_ms
            out[name] = {"frames_per_s": freq, "gameui_calls_per_s": g_freq, "ocr_calls_per_min": ocr_calls,
                         "compute_ms_per_60s": round(compute_ms, 1), "compute_fraction_of_wall": round(compute_ms / 60000.0, 4),
                         "gameui_cpu_p95_ms_used": round(g_ms, 3)}
        return out
    async_r["measured_ms"] = {"features_cpu_ms_per_frame": feat_ms, "ocr_winocr_ms_per_frame": ocr_ms,
                              "gameui_net_ort_cpu_p95_fp32": p95_fp32, "gameui_net_ort_cpu_p95_fp16": p95_fp16,
                              "gameui_net_ort_cpu_p95_dynamic_int8": p95_dyn, "gameui_net_ort_cpu_p95_static_int8": p95_static,
                              "note": "ORT = onnxruntime 1.32.0 CPUExecutionProvider on WSL2 x86_64, 1 thread; not Android; OCR = winocr English on synthetic frames; features = A/B/F numpy on real frames"}
    async_r["policies_per_60s_static_int8"] = policies(p95_static)
    async_r["policies_per_60s_fp32"] = policies(p95_fp32)
    async_r["policies_per_60s"] = async_r["policies_per_60s_static_int8"]  # recommended device candidate
    async_r["interpretation"] = ("Using measured local CPU proxies (NOT Android real-time): change-driven/adaptive ROI/async OCR cuts simulated compute from "
                                 f"{async_r['policies_per_60s_static_int8']['fixed_2fps_all_ocr']['compute_ms_per_60s']} ms/min (fixed 2 fps all-OCR) to "
                                 f"{async_r['policies_per_60s_static_int8']['change_driven_adaptive_roi_async_ocr']['compute_ms_per_60s']} ms/min. Product must use ONE OCR engine (existing ML Kit or an Apache-2.0 engine), never both at constant cadence.")
    (RES / "async_results.json").write_text(json.dumps(async_r, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal["async"] = async_r
    temporal["async_summary"] = {"static_int8_policies": async_r["policies_per_60s_static_int8"]}
    (RES / "temporal_results.json").write_text(json.dumps(temporal, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(async_r["policies_per_60s_static_int8"], indent=1))


if __name__ == "__main__":
    main()
