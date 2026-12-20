"""Generate DATASET_MANIFEST.json and SHA256SUMS.txt for the Stage 10 folder."""
from __future__ import annotations
import hashlib, json, os, time, zipfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
INPUTS = ROOT / "inputs"; FIX = ROOT / "fixtures"


def sha256(path):
    h = hashlib.sha256(); p = Path(path)
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""): h.update(chunk)
    return h.hexdigest()


def main():
    meta = json.loads((INPUTS / "games_s10_meta.json").read_text(encoding="utf-8"))
    z = np.load(INPUTS / "games_s10_frames.npz", allow_pickle=True)
    y = np.array(z["y_proxy"]); offsets = json.loads(str(z["offsets"])); keys = [str(k) for k in z["keys"].tolist()]
    frames_shape = tuple(int(v) for v in z["frames"].shape)
    videos = []
    for v in meta["videos"]:
        o, n = offsets[v["key"]]
        yy = y[o:o + n]
        videos.append({"key": v["key"], "title": v.get("title"), "game": v.get("game"), "genre": v.get("genre"), "license": v.get("license"),
                       "license_verified": v.get("license_verified", "Stage 8 manifest (Wikimedia Commons extmetadata)"),
                       "source": v.get("source"), "video_sha256": v.get("sha256"), "duration_s": v.get("duration_s"), "origin": v.get("origin"),
                       "frames_in_npz": int(n), "frame_offset": int(o), "labeled_frames": int((yy >= 0).sum()),
                       "positive_frames": int((yy > 0).sum()), "labels": "Stage-8 OCR numeric-token-change proxy (y_proxy; NOT human GT)" if (yy >= 0).any() else "unlabeled (-1)"})
    # fixture counts
    fz = np.load(FIX / "stage10_teacher_subset_frames.npz", allow_pickle=True)
    syn_meta = json.loads(str(fz["syn_meta"])); nat_meta = json.loads(str(fz["nat_meta"]))
    from collections import Counter
    ev_counts = Counter(m["event"] for m in syn_meta)
    extra = {}
    ed = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-data\games-extra")
    if ed.exists():
        for p in sorted(ed.glob("*")):
            if p.is_file(): extra[p.name] = {"bytes": p.stat().st_size}
    manifest = {
        "schema": "engawa-stage10-dataset-manifest-v1",
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "branch": "research/stage10-game-understanding",
        "scope": "General game screen understanding (observe/react only; no game control/input)",
        "raw_media_policy": "Raw downloaded videos and teacher model weights are NOT committed to the repo; only compact uint8 frame arrays, manifests, code, own trained weights and results are committed.",
        "label_taxonomy": {
            "real_open_source_games": {
                "label": "y_proxy = OCR numeric-token-change proxy inherited from Stage 8 (automatic, NOT human GT)",
                "labeled_frames": int((y >= 0).sum()), "unlabeled_frames": int((y < 0).sum()),
                "labeled_videos": 13, "labeled_titles": 11, "unlabeled_extra_videos": 3, "unlabeled_extra_titles": 3,
                "note": "Positive when OCR numeric tokens changed vs previous 1 fps frame; captures benign HUD numbers (score/timer/ammo) as well as events. Not an important-event ground truth. No human annotation was performed.",
                "ocr_backend_used_for_stage10_natural_E_features": "winocr (English only) on 160x90 frames; Stage-8 y_proxy labels came from Stage-8 pipeline."
            },
            "synthetic_simulator": {
                "purpose": "Controlled, fully labelled UI/HUD + temporal testbed; held-out templates test known (8) and unknown (12) visual styles; separate from real games.",
                "events_total": 18,
                "events": ["normal_play", "benign_change", "menu", "loading", "hp_low", "heal", "warning", "attack", "enemy_spawn", "boss_spawn", "death", "revive", "victory", "defeat", "comeback", "reward", "mission_progress", "repeated_failure"],
                "important_events": ["hp_low", "heal", "warning", "attack", "enemy_spawn", "boss_spawn", "death", "revive", "victory", "defeat", "comeback", "reward", "mission_progress", "repeated_failure"],
                "non_important_events": ["normal_play", "benign_change", "menu", "loading"],
                "ui_text_languages": ["en", "ja", "zh"],
                "template_split": {"train": 36, "val": 8, "test_known": 8, "test_unknown": 12, "total": 64,
                                   "note": "templates are disjoint by id/visual style across splits; no real-game title is used for training"},
                "clip_protocol": {"fps": 2, "frames": 20, "duration_s": 10.0, "resolution": "160x90 RGB uint8", "event_onset_frame": 8, "post_window_for_clip_scores_frames": [8, 9, 10, 11],
                                  "noise_frames": "random benign background/HUD changes; benign_change/menu/loading are negative (non-important) classes"},
                "clip_counts": {"train": 432, "val": 72, "test_known": 108, "test_unknown": 144, "calib": 72,
                                "note": "train=24 per event on train templates; val=4/event on val templates; test_known=6/event on test_known templates; test_unknown=8/event on test_unknown templates; calib=train templates with seed_offset 5000 (4/event)"},
                "sequence_protocol": {"fps": 2, "frames": 120, "duration_s": 60.0, "frame_labels_total": 10,
                                      "frame_labels": ["advantage", "danger", "healing", "win", "loss", "repeated_failure", "improvement", "sudden_change", "comeback", "calm"],
                                      "scenario_scripts": ["comeback_win", "defeat_repeat", "boss_win", "calm_long", "heal_clutch", "unknown_pattern"],
                                      "splits": {"train": {"templates": 36, "scenarios": ["comeback_win", "defeat_repeat"], "sequences": 72},
                                                 "val": {"templates": 8, "scenarios": ["boss_win", "heal_clutch"], "sequences": 16},
                                                 "test_known": {"templates": 8, "scenarios": ["comeback_win", "defeat_repeat", "boss_win"], "sequences": 24},
                                                 "test_unknown": {"templates": 12, "scenarios": ["comeback_win", "defeat_repeat", "boss_win"], "sequences": 36},
                                                 "ood_unknown_pattern": {"templates": "first 8 of test_unknown", "scenario": "unknown_pattern", "sequences": 8}},
                                      "note": "Frame-state labels are exact simulator outputs from scripted phases; synthetic only, not human labels."}
            }
        },
        "real_game_corpus": {
            "npz": "inputs/games_s10_frames.npz", "npz_sha256": sha256(INPUTS / "games_s10_frames.npz"), "npz_shape": list(frames_shape), "npz_dtype": "uint8", "fps": 1, "resolution": "160x90",
            "meta": "inputs/games_s10_meta.json", "meta_sha256": sha256(INPUTS / "games_s10_meta.json"),
            "n_videos": len(videos), "n_titles": meta.get("n_titles"), "n_titles_labeled": meta.get("n_titles_labeled"),
            "fine_grained_genres": meta.get("genres"), "coarse_genre_groups": meta.get("genre_groups"),
            "video_sha256_note": "For 13 reused videos, sha256 = Stage-8 recorded SHA256 (raw video not re-downloaded in Stage 10); for 3 extra videos, sha256 computed on downloaded raw webm in Stage 10.",
            "videos": videos,
            "extra_videos_ephemeral": extra
        },
        "reused_assets_from_stage9": [
            {"path": "inputs/reused_stage9/s8_vis_cnn.pt", "sha256": sha256(INPUTS / "reused_stage9/s8_vis_cnn.pt"), "source": "research/stage9-integrated-perception @ 5f157e6 (small reusable asset copied unmodified)", "role": "C S8-CNN frozen baseline"},
            {"path": "inputs/reused_stage9/s9_vis_cnn.pt", "sha256": sha256(INPUTS / "reused_stage9/s9_vis_cnn.pt"), "source": "research/stage9-integrated-perception @ 5f157e6", "role": "D S9-CNN frozen baseline (the Stage 9 model that failed real-game transfer; re-measured under Stage 10 protocol)"},
            {"path": "inputs/reused_stage9/games_s9_frames.npz", "sha256": sha256(INPUTS / "reused_stage9/games_s9_frames.npz"), "source": "Stage 8/9 game corpus npz", "role": "frame/label source for 13 videos; compacted into games_s10_frames.npz"},
            {"path": "inputs/reused_stage9/games_meta.json", "sha256": sha256(INPUTS / "reused_stage9/games_meta.json"), "source": "Stage 8/9 metadata", "role": "Wikimedia source URLs/SHA256s for reused videos"},
            {"path": "inputs/reused_stage9/game_proxy_frames.csv", "sha256": sha256(INPUTS / "reused_stage9/game_proxy_frames.csv"), "source": "Stage 8/9 proxy label table", "role": "provenance of Stage 8 proxy labels"},
            {"path": "inputs/reused_stage9/s8_vis_hgb.pkl", "sha256": sha256(INPUTS / "reused_stage9/s8_vis_hgb.pkl"), "source": "Stage 8/9", "role": "reference only (not executed in Stage 10 CPU run)"},
            {"path": "inputs/reused_stage9/s8_vis_hgb.json", "sha256": sha256(INPUTS / "reused_stage9/s8_vis_hgb.json"), "source": "Stage 8/9", "role": "reference only (not executed in Stage 10 CPU run)"}
        ],
        "teacher_fixture": {
            "path": "fixtures/stage10_teacher_subset_frames.npz", "sha256": sha256(FIX / "stage10_teacher_subset_frames.npz"),
            "synthetic_windows": len(syn_meta), "synthetic_frames_per_window": 4, "synthetic_event_counts": dict(sorted(ev_counts.items())),
            "synthetic_frames_sampled_at": [6, 7, 8, 10], "synthetic_templates": "test_unknown (held out)",
            "natural_windows": len(nat_meta), "natural_frames_per_window": 4, "natural_positive_proxy": int(sum(1 for m in nat_meta if m["important"])),
            "natural_negative_proxy": int(sum(1 for m in nat_meta if not m["important"])), "natural_sampling": "4-frame windows ending at the evaluated frame (t-11,t-7,t-3,t) within one video; binary label = OCR numeric-change proxy at end frame (NOT human GT)",
            "note": "No teacher was executed in the recorded local-CPU run (see CU_USAGE.md); this fixture exists so the GPU teacher prompt path is reproducible."
        },
        "splits_and_leakage_controls": {
            "synthetic_visual_split": "templates disjoint across train/val/test_known/test_unknown",
            "real_title_split": {"train_titles": ["Hedgewars", "Minetest/Luanti", "SuperTuxKart", "OpenArena", "Xonotic", "SuperTux"], "test_titles": ["0 A.D.", "Tux Racer", "Red Eclipse", "Anarch", "Gigalomania"],
                                  "unit": "game title (not recording/frame)", "usage": "natural-domain H fusion (11 features) fitted on train-title labeled frames only; held-out-title AUROC reported as natural_proxy_heldout_game_titles; all other methods are zero-shot/fixed on natural games (no title fine-tuning)"},
            "threshold_rule": "All thresholds tuned on synthetic val clips (or synthetic val sequences), never on test clips/titles",
            "future_or_label_leakage_teacher": "Teacher prompt receives only frames 6,7,8,10 of the 20-frame clip (never frames after onset+2, never labels) or natural windows ending at evaluated frame; teacher outputs are pseudo-labels only",
            "cross_title_overlap": "Same game with two recordings (0 A.D., Tux Racer) kept together in same split; never split recordings of one title across train/test",
            "real_game_training": "No real-game frames were used to train GameUI-Net G or S8/S9 teacher-free baselines; natural-title train frames are used only for the natural-domain H logistic regression diagnostic/prototype",
            "unlabeled_extra_videos": "3 extra Commons videos (195 frames) are unlabeled and excluded from all natural proxy metrics; they remain in the corpus for teacher inspection/smoke tests"
        }
    }
    (ROOT / "DATASET_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote DATASET_MANIFEST.json", len(videos), "videos;", "fixture syn", len(syn_meta), "nat", len(nat_meta))
    # SHA256SUMS
    lines = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file(): continue
        rel = p.relative_to(ROOT).as_posix()
        if "__pycache__" in rel or rel.endswith(".pyc") or rel == "SHA256SUMS.txt": continue
        lines.append(f"{sha256(p)}  {rel}")
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote SHA256SUMS.txt", len(lines), "files")


if __name__ == "__main__":
    main()
