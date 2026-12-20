"""Stage-11 common utilities: taxonomy, mixing, metrics, event decoding (numpy only).

Used by Colab GPU scripts and local unit tests. All synthetic timeline labels are
controlled/synthetic (not human annotations of natural continuous audio).
"""
from __future__ import annotations

import csv
import json
import math
import os
import random
import time
from pathlib import Path

import numpy as np

SR = 16000
GRID_FPS = 10.0  # common 10 Hz evaluation grid for event traces

WORK = Path(os.environ.get("S11_WORK", "/content/s11_work"))
AUDIO = WORK / "audio"
MODELS = WORK / "models"
INPUTS = Path(os.environ.get("S11_INPUTS", "/content/s11_inputs"))
OUT = Path(os.environ.get("S11_OUT", "/content/s11_outputs"))


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _default(o):
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return str(o)
    return str(o)


def sj(path, obj) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=_default), encoding="utf-8")


def lj(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def seed_all(seed: int = 1111) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Taxonomy (50 ESC-50 classes -> 14 acoustic groups -> importance)
# ---------------------------------------------------------------------------
ESC_CLASSES = [
    "airplane", "breathing", "brushing_teeth", "can_opening", "car_horn", "cat",
    "chainsaw", "chirping_birds", "church_bells", "clapping", "clock_alarm",
    "clock_tick", "coughing", "cow", "crackling_fire", "crickets", "crow",
    "crying_baby", "dog", "door_wood_creaks", "door_wood_knock",
    "drinking_sipping", "engine", "fireworks", "footsteps", "frog",
    "glass_breaking", "hand_saw", "helicopter", "hen", "insects",
    "keyboard_typing", "laughing", "mouse_click", "pig", "pouring_water", "rain",
    "rooster", "sea_waves", "sheep", "siren", "sneezing", "snoring",
    "thunderstorm", "toilet_flush", "train", "vacuum_cleaner",
    "washing_machine", "water_drops", "wind",
]

TAXONOMY = [
    "alarm_warning", "danger_impact", "crying_baby", "screaming", "laughter",
    "applause_cheering", "footsteps", "speech", "music", "animal",
    "nature_weather", "human_activity", "vehicle_machine", "other",
]
TAX2I = {t: i for i, t in enumerate(TAXONOMY)}

ESC_TO_TAX = {
    "clock_alarm": "alarm_warning", "car_horn": "alarm_warning", "siren": "alarm_warning",
    "glass_breaking": "danger_impact", "fireworks": "danger_impact",
    "chainsaw": "danger_impact", "hand_saw": "danger_impact",
    "crying_baby": "crying_baby",
    "laughing": "laughter", "clapping": "applause_cheering", "footsteps": "footsteps",
    "dog": "animal", "cat": "animal", "frog": "animal", "cow": "animal",
    "rooster": "animal", "pig": "animal", "crow": "animal", "sheep": "animal",
    "hen": "animal", "insects": "animal", "chirping_birds": "animal", "crickets": "animal",
    "rain": "nature_weather", "sea_waves": "nature_weather", "wind": "nature_weather",
    "thunderstorm": "nature_weather", "water_drops": "nature_weather",
    "crackling_fire": "nature_weather",
    "breathing": "human_activity", "coughing": "human_activity", "sneezing": "human_activity",
    "snoring": "human_activity", "drinking_sipping": "human_activity",
    "brushing_teeth": "human_activity", "keyboard_typing": "human_activity",
    "mouse_click": "human_activity", "door_wood_creaks": "human_activity",
    "door_wood_knock": "human_activity", "clock_tick": "human_activity",
    "church_bells": "human_activity", "can_opening": "human_activity",
    "pouring_water": "human_activity", "toilet_flush": "human_activity",
    "vacuum_cleaner": "human_activity", "washing_machine": "human_activity",
    "airplane": "vehicle_machine", "engine": "vehicle_machine",
    "train": "vehicle_machine", "helicopter": "vehicle_machine",
}
assert len(ESC_CLASSES) == 50 and set(ESC_TO_TAX) == set(ESC_CLASSES), "ESC taxonomy mapping mismatch"
ESC2I = {c: i for i, c in enumerate(ESC_CLASSES)}
ESC_TO_TAX_IDX = [TAX2I[ESC_TO_TAX[c]] for c in ESC_CLASSES]

# FSD50K 200 classes -> taxonomy (explicit; all 200 must be assigned)
FSD200 = [
    "Accelerating_and_revving_and_vroom", "Accordion", "Acoustic_guitar", "Aircraft", "Alarm",
    "Animal", "Applause", "Bark", "Bass_drum", "Bass_guitar", "Bathtub_(filling_or_washing)",
    "Bell", "Bicycle", "Bicycle_bell", "Bird", "Bird_vocalization_and_bird_call_and_bird_song",
    "Boat_and_Water_vehicle", "Boiling", "Boom", "Bowed_string_instrument", "Brass_instrument",
    "Breathing", "Burping_and_eructation", "Bus", "Buzz", "Camera", "Car", "Car_passing_by",
    "Cat", "Chatter", "Cheering", "Chewing_and_mastication", "Chicken_and_rooster",
    "Child_speech_and_kid_speaking", "Chime", "Chink_and_clink", "Chirp_and_tweet",
    "Chuckle_and_chortle", "Church_bell", "Clapping", "Clock", "Coin_(dropping)",
    "Computer_keyboard", "Conversation", "Cough", "Cowbell", "Crack", "Crackle", "Crash_cymbal",
    "Cricket", "Crow", "Crowd", "Crumpling_and_crinkling", "Crushing",
    "Crying_and_sobbing", "Cupboard_open_or_close", "Cutlery_and_silverware", "Cymbal",
    "Dishes_and_pots_and_pans", "Dog", "Domestic_animals_and_pets",
    "Domestic_sounds_and_home_sounds", "Door", "Doorbell", "Drawer_open_or_close", "Drill",
    "Drip", "Drum", "Drum_kit", "Electric_guitar", "Engine", "Engine_starting", "Explosion",
    "Fart", "Female_singing", "Female_speech_and_woman_speaking", "Fill_(with_liquid)",
    "Finger_snapping", "Fire", "Fireworks", "Fixed-wing_aircraft_and_airplane", "Fowl", "Frog",
    "Frying_(food)", "Gasp", "Giggle", "Glass", "Glockenspiel", "Gong", "Growling", "Guitar",
    "Gull_and_seagull", "Gunshot_and_gunfire", "Gurgling", "Hammer", "Hands", "Harmonica",
    "Harp", "Hi-hat", "Hiss", "Human_group_actions", "Human_voice", "Idling", "Insect",
    "Keyboard_(musical)", "Keys_jangling", "Knock", "Laughter", "Liquid",
    "Livestock_and_farm_animals_and_working_animals", "Male_singing",
    "Male_speech_and_man_speaking", "Mallet_percussion", "Marimba_and_xylophone",
    "Mechanical_fan", "Mechanisms", "Meow", "Microwave_oven", "Motor_vehicle_(road)",
    "Motorcycle", "Music", "Musical_instrument", "Ocean", "Organ", "Packing_tape_and_duct_tape",
    "Percussion", "Piano", "Plucked_string_instrument", "Pour", "Power_tool", "Printer", "Purr",
    "Race_car_and_auto_racing", "Rail_transport", "Rain", "Raindrop", "Ratchet_and_pawl",
    "Rattle", "Rattle_(instrument)", "Respiratory_sounds", "Ringtone", "Run", "Sawing",
    "Scissors", "Scratching_(performance_technique)", "Screaming", "Screech", "Shatter",
    "Shout", "Sigh", "Singing", "Sink_(filling_or_washing)", "Siren", "Skateboard", "Slam",
    "Sliding_door", "Snare_drum", "Sneeze", "Speech", "Speech_synthesizer", "Splash_and_splatter",
    "Squeak", "Stream", "Strum", "Subway_and_metro_and_underground", "Tabla", "Tambourine", "Tap",
    "Tearing", "Telephone", "Thump_and_thud", "Thunder", "Thunderstorm", "Tick", "Tick-tock",
    "Toilet_flush", "Tools", "Traffic_noise_and_roadway_noise", "Train", "Trickle_and_dribble",
    "Truck", "Trumpet", "Typewriter", "Typing", "Vehicle", "Vehicle_horn_and_car_horn_and_honking",
    "Walk_and_footsteps", "Water", "Water_tap_and_faucet", "Waves_and_surf", "Whispering",
    "Whoosh_and_swoosh_and_swish", "Wild_animals", "Wind", "Wind_chime",
    "Wind_instrument_and_woodwind_instrument", "Wood", "Writing", "Yell", "Zipper_(clothing)",
]
assert len(FSD200) == 200

_FSD_GROUPS = {
    "speech": [
        "Speech", "Conversation", "Male_speech_and_man_speaking",
        "Female_speech_and_woman_speaking", "Child_speech_and_kid_speaking", "Whispering",
        "Chatter", "Human_voice", "Speech_synthesizer", "Crowd", "Human_group_actions",
    ],
    "screaming": ["Screaming", "Shout", "Yell"],
    "alarm_warning": [
        "Alarm", "Siren", "Vehicle_horn_and_car_horn_and_honking", "Ringtone", "Bicycle_bell",
    ],
    "danger_impact": [
        "Explosion", "Gunshot_and_gunfire", "Boom", "Glass", "Shatter", "Fireworks", "Slam",
        "Thump_and_thud", "Crack", "Screech", "Crushing", "Crash_cymbal",
    ],
    "crying_baby": ["Crying_and_sobbing"],
    "laughter": ["Laughter", "Giggle", "Chuckle_and_chortle"],
    "applause_cheering": ["Applause", "Cheering", "Clapping", "Finger_snapping"],
    "footsteps": ["Walk_and_footsteps", "Run"],
    "music": [
        "Music", "Musical_instrument", "Accordion", "Acoustic_guitar", "Bass_drum", "Bass_guitar",
        "Bowed_string_instrument", "Brass_instrument", "Chime", "Cowbell", "Cymbal", "Drum",
        "Drum_kit", "Electric_guitar", "Female_singing", "Glockenspiel", "Gong", "Guitar",
        "Harmonica", "Harp", "Hi-hat", "Keyboard_(musical)", "Male_singing", "Mallet_percussion",
        "Marimba_and_xylophone", "Organ", "Percussion", "Piano", "Plucked_string_instrument",
        "Rattle_(instrument)", "Singing", "Snare_drum", "Strum", "Tabla", "Tambourine", "Trumpet",
        "Wind_chime", "Wind_instrument_and_woodwind_instrument",
    ],
    "animal": [
        "Animal", "Bark", "Bird", "Bird_vocalization_and_bird_call_and_bird_song", "Cat",
        "Chicken_and_rooster", "Chirp_and_tweet", "Cricket", "Crow", "Domestic_animals_and_pets",
        "Fowl", "Frog", "Growling", "Gull_and_seagull", "Insect",
        "Livestock_and_farm_animals_and_working_animals", "Meow", "Purr", "Wild_animals",
    ],
    "nature_weather": [
        "Rain", "Raindrop", "Thunder", "Thunderstorm", "Ocean", "Wind", "Waves_and_surf", "Stream",
        "Water", "Drip", "Trickle_and_dribble", "Splash_and_splatter", "Gurgling", "Fire",
        "Crackle", "Whoosh_and_swoosh_and_swish", "Liquid",
    ],
    "human_activity": [
        "Bathtub_(filling_or_washing)", "Sink_(filling_or_washing)", "Toilet_flush",
        "Water_tap_and_faucet", "Fill_(with_liquid)", "Pour", "Boiling", "Frying_(food)",
        "Chewing_and_mastication", "Burping_and_eructation", "Breathing", "Cough", "Sneeze",
        "Sigh", "Gasp", "Respiratory_sounds", "Typing", "Typewriter", "Computer_keyboard",
        "Writing", "Scissors", "Tearing", "Crumpling_and_crinkling", "Dishes_and_pots_and_pans",
        "Cutlery_and_silverware", "Door", "Doorbell", "Drawer_open_or_close",
        "Cupboard_open_or_close", "Sliding_door", "Knock", "Tap", "Keys_jangling",
        "Coin_(dropping)", "Camera", "Printer", "Zipper_(clothing)",
        "Packing_tape_and_duct_tape", "Domestic_sounds_and_home_sounds", "Hands", "Clock", "Tick",
        "Tick-tock", "Telephone", "Church_bell", "Bell", "Buzz", "Hiss", "Squeak",
        "Mechanical_fan", "Microwave_oven", "Drill", "Sawing", "Hammer", "Ratchet_and_pawl",
        "Tools", "Power_tool", "Scratching_(performance_technique)", "Fart", "Chink_and_clink",
        "Crushing", "Skateboard", "Wood", "Mechanisms",
    ],
    "vehicle_machine": [
        "Accelerating_and_revving_and_vroom", "Aircraft", "Boat_and_Water_vehicle", "Bus", "Car",
        "Car_passing_by", "Engine", "Engine_starting", "Fixed-wing_aircraft_and_airplane",
        "Idling", "Motor_vehicle_(road)", "Motorcycle", "Race_car_and_auto_racing",
        "Rail_transport", "Subway_and_metro_and_underground", "Traffic_noise_and_roadway_noise",
        "Train", "Truck", "Vehicle", "Bicycle",
    ],
}
FSD_TO_TAX = {}
for t, names in _FSD_GROUPS.items():
    for n in names:
        assert n in FSD200, f"unknown FSD class {n}"
        FSD_TO_TAX[n] = t
for n in FSD200:
    FSD_TO_TAX.setdefault(n, "other")
FSD_TO_TAX_IDX = [TAX2I[FSD_TO_TAX[c]] for c in FSD200]

URGENT_GROUPS = ["alarm_warning", "danger_impact", "crying_baby", "screaming"]
POSITIVE_GROUPS = ["laughter", "applause_cheering"]
IMPORTANT_GROUPS = URGENT_GROUPS + POSITIVE_GROUPS
URGENT_IDX = [TAX2I[t] for t in URGENT_GROUPS]
IMPORTANT_IDX = [TAX2I[t] for t in IMPORTANT_GROUPS]
TAX_IMPORTANCE = {
    "alarm_warning": "critical", "danger_impact": "critical", "crying_baby": "critical",
    "screaming": "critical", "laughter": "positive", "applause_cheering": "positive",
    "footsteps": "neutral", "speech": "communication", "music": "background",
    "animal": "neutral", "nature_weather": "background", "human_activity": "neutral",
    "vehicle_machine": "neutral", "other": "unknown",
}


def prob_to_tax(p50: np.ndarray) -> np.ndarray:
    """Aggregate 50 ESC-class probabilities (...,50) -> taxonomy probs (...,14) by max."""
    p = np.asarray(p50, dtype=np.float32)
    shape = p.shape[:-1]
    flat = p.reshape(-1, 50)
    out = np.zeros((flat.shape[0], len(TAXONOMY)), dtype=np.float32)
    for t in range(len(TAXONOMY)):
        idx = [i for i, ti in enumerate(ESC_TO_TAX_IDX) if ti == t]
        if idx:
            out[:, t] = flat[:, idx].max(axis=1)
    return out.reshape(*shape, len(TAXONOMY))


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------
def rms(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=np.float64)
    return float(np.sqrt(np.mean(x * x) + 1e-12))


def mix_at(mix: np.ndarray, src: np.ndarray, onset_s: float, snr_db: float | None = None,
           peak: float | None = None) -> np.ndarray:
    """Add src into mix at onset_s (seconds), scaling relative to local mix RMS (SNR) or peak."""
    s = np.asarray(src, dtype=np.float32)
    st = int(round(onset_s * SR))
    en = min(len(mix), st + len(s))
    if en <= st:
        return mix
    seg = s[: en - st].copy()
    if snr_db is not None:
        r_ref = rms(mix[max(0, st - SR // 4): min(len(mix), en + SR // 4)])
        # conventional SNR: source RMS = reference RMS * 10^(snr_db/20)
        g = (r_ref / (rms(seg) + 1e-9)) * (10.0 ** (snr_db / 20.0))
        seg = seg * g
    if peak is not None:
        mx = float(np.max(np.abs(seg)) + 1e-9)
        seg = seg * (peak / mx)
    mix[st:en] += seg
    return mix


def safe_clip(mix: np.ndarray, max_abs: float = 0.98) -> np.ndarray:
    mx = float(np.max(np.abs(mix))) if len(mix) else 0.0
    if mx > max_abs:
        mix = mix * (max_abs / mx)
    return mix.astype(np.float32)


def frame_rms_db(x: np.ndarray, win_s: float = 0.05) -> np.ndarray:
    n = max(1, int(win_s * SR))
    m = len(x) // n
    if m == 0:
        return np.array([-90.0])
    a = x[: m * n].reshape(m, n).astype(np.float64)
    ms = np.mean(a * a, axis=1)
    return 10.0 * np.log10(np.maximum(ms, 1e-10) + 1e-10)


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def topk_acc(probs: np.ndarray, y: np.ndarray, k: int = 1) -> float:
    p = np.asarray(probs)
    y = np.asarray(y)
    top = np.argsort(-p, axis=1)[:, :k]
    return float(np.mean([y[i] in top[i] for i in range(len(y))]))


def multilabel_f1(y: np.ndarray, s: np.ndarray, thr=0.5, per_class_thr=None) -> dict:
    y = np.asarray(y).astype(int)
    s = np.asarray(s)
    C = y.shape[1]
    if per_class_thr is None:
        pred = (s >= thr).astype(int)
    else:
        pred = (s >= np.asarray(per_class_thr)[None, :]).astype(int)
    f1s, ps, rs = [], [], []
    for c in range(C):
        tp = int(((pred[:, c] == 1) & (y[:, c] == 1)).sum())
        fp = int(((pred[:, c] == 1) & (y[:, c] == 0)).sum())
        fn = int(((pred[:, c] == 0) & (y[:, c] == 1)).sum())
        if y[:, c].sum() + pred[:, c].sum() > 0:
            p = tp / max(1, tp + fp)
            r = tp / max(1, tp + fn)
            f1s.append(2 * p * r / max(1e-9, p + r))
            ps.append(p)
            rs.append(r)
    return {
        "macro_f1": round(float(np.mean(f1s)), 4) if f1s else 0.0,
        "macro_precision": round(float(np.mean(ps)), 4) if ps else 0.0,
        "macro_recall": round(float(np.mean(rs)), 4) if rs else 0.0,
        "n_classes_eval": len(f1s),
    }


def ece_score(y: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> float:
    """Binary/multilabel ECE: mean |confidence - accuracy| over valid edges."""
    p = np.asarray(probs, dtype=np.float64).reshape(-1)
    t = np.asarray(y, dtype=np.float64).reshape(-1)
    if len(p) == 0:
        return 0.0
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for b in range(n_bins):
        if b < n_bins - 1:
            m = (p >= bins[b]) & (p < bins[b + 1])
        else:
            m = (p >= bins[b]) & (p <= bins[b + 1])
        if m.sum() == 0:
            continue
        ece += (m.sum() / len(p)) * abs(float(p[m].mean()) - float(t[m].mean()))
    return round(float(ece), 4)


def top1_ece(probs: np.ndarray, y: np.ndarray) -> dict:
    probs = np.asarray(probs)
    y = np.asarray(y)
    pred = probs.argmax(1)
    correct = (pred == y).astype(np.float64)
    conf = probs.max(1)
    return {"top1": round(float(correct.mean()), 4), "ece_top1": ece_score(correct, conf),
            "mean_conf": round(float(conf.mean()), 4), "n": int(len(y))}


def auroc(y: np.ndarray, s: np.ndarray):
    y = np.asarray(y).astype(int)
    s = np.asarray(s, dtype=np.float64)
    if len(np.unique(y)) < 2:
        return None
    order = np.argsort(s)
    ranks = np.empty(len(s), dtype=np.float64)
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[order[j + 1]] == s[order[i]]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    n1 = int(y.sum())
    n0 = len(y) - n1
    return round(float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0)), 4)


def entropy_norm(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-9, 1.0)
    return -(p * np.log(p)).sum(-1) / np.log(p.shape[-1])


# ---------------------------------------------------------------------------
# Event decoding (A-J components implemented as configurable pipeline)
# ---------------------------------------------------------------------------
def _smooth_causal(x: np.ndarray, k: int) -> np.ndarray:
    if k <= 1:
        return x
    ker = np.ones(k, dtype=np.float32) / float(k)
    return np.convolve(x, ker, mode="full")[: len(x)]


def _bg_subtract(v: np.ndarray, fps: float, win_s: float = 1.0, beta: float = 0.5,
                 cap: float = 0.5) -> np.ndarray:
    """Adaptive background subtraction: v - beta * trailing median (causal, vectorized)."""
    k = max(1, int(round(win_s * fps)))
    if k <= 1:
        return np.clip(v - beta * v, 0.0, cap)
    pad = np.pad(v, (k - 1, 0), mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(pad, k)
    med = np.median(win, axis=1)
    return np.clip(v - beta * med, 0.0, cap)


def decode_trace(trace: np.ndarray, cfg: dict, fps: float = GRID_FPS,
                 thresholds=None) -> dict:
    """Decode frame-level class probabilities (T,C) into events {class_idx: [(start_s,end_s,peak)]}.

    cfg keys (all optional):
      smooth: int (causal moving average length in frames)
      high, low: float global hysteresis thresholds, or per-class thresholds passed as `thresholds`
      min_dur: float seconds (default 0.1)
      merge_gap: float seconds (merge same-class events separated by <= gap)
      refractory: float seconds (after an event closes, ignore same class for this long)
      bg_win, bg_beta: background adaptive subtraction (0 disables)
      adapt_gain: float (threshold multiplier from local energy factor; 0 disables)
      energy: np.ndarray optional (T,) normalised 0..1 local energy per frame (0=quiet,1=loud)
      adapt_lo, adapt_hi: threshold multiplier bounds for quiet/loud
    """
    tr = np.asarray(trace, dtype=np.float32)
    if tr.ndim != 2:
        raise ValueError("trace must be (T,C)")
    T, C = tr.shape
    smooth = int(cfg.get("smooth", 1))
    min_dur = float(cfg.get("min_dur", 0.1))
    merge_gap = float(cfg.get("merge_gap", 0.0))
    refractory = float(cfg.get("refractory", 0.0))
    bg_win = float(cfg.get("bg_win", 0.0))
    bg_beta = float(cfg.get("bg_beta", 0.0))
    adapt_gain = float(cfg.get("adapt_gain", 0.0))
    energy = cfg.get("energy", None)
    high_default = float(cfg.get("high", 0.5))
    low_default = float(cfg.get("low", 0.2))
    min_frames = max(1, int(round(min_dur * fps)))
    refr_frames = refractory * fps
    merge_frames = merge_gap * fps
    if adapt_gain > 0 and energy is not None:
        e = np.asarray(energy, dtype=np.float32)[:T]
        if len(e) < T:
            e = np.pad(e, (0, T - len(e)), mode="edge")
    else:
        e = None
    out = {}
    for c in range(C):
        v = tr[:, c]
        if smooth > 1:
            v = _smooth_causal(v, smooth)
        if bg_win > 0 and bg_beta > 0:
            v = _bg_subtract(v, fps, bg_win, bg_beta)
        hi = float(thresholds[c]) if thresholds is not None else high_default
        lo = float(cfg.get("low", hi * (low_default / max(1e-6, high_default))))
        if e is not None:
            lo_mul = np.maximum(0.5, 1.0 - adapt_gain * (1.0 - e))
            hi_mul = np.maximum(0.6, 1.0 + adapt_gain * (e - 0.5))
            hi_list = (hi * hi_mul).tolist()
            lo_list = (lo * lo_mul).tolist()
        else:
            hi_list = None
            lo_list = None
        vl = v.tolist()
        segs = []
        active = False
        s = 0
        peak = 0.0
        last_off = -10**9
        for i in range(T):
            if not active:
                hi_i = hi_list[i] if hi_list is not None else hi
                if vl[i] >= hi_i and (i - last_off) > refr_frames:
                    s = i
                    active = True
                    peak = vl[i]
            else:
                vi = vl[i]
                if vi > peak:
                    peak = vi
                lo_i = lo_list[i] if lo_list is not None else lo
                if vi < lo_i:
                    if i - s >= min_frames:
                        segs.append([s, i - 1, peak])
                    active = False
                    last_off = i
        if active and T - s >= min_frames:
            segs.append([s, T - 1, peak])
        if merge_gap > 0 and len(segs) > 1:
            merged = [segs[0]]
            for a, b, p in segs[1:]:
                pa, pb, pp = merged[-1]
                if (a - pb - 1) <= merge_frames:
                    merged[-1] = [pa, b, pp if pp >= p else p]
                else:
                    merged.append([a, b, p])
            segs = merged
        if segs:
            out[c] = [(a / fps, b / fps, float(p)) for a, b, p in segs]
    return out


def match_events(pred_by_class: dict, gt_events: list, duration_s: float,
                 iou_min: float = 0.1, classes_alias: dict | None = None) -> dict:
    """One-to-one event matching per class.

    gt_events: list of dicts {cls:int, onset:s, offset:s}
    pred_by_class: {cls:int: [(onset, offset, score), ...]}
    Matching: per class, greedily match each GT to the unmatched prediction with highest IoU
    (IoU >= iou_min). Remaining predictions that overlap an already-matched GT (any IoU > 0)
    are counted as duplicates; others as false alarms.
    """
    total_gt = len(gt_events)
    preds = []
    for c, evs in pred_by_class.items():
        for (a, b, s) in evs:
            preds.append({"cls": int(c), "on": float(a), "off": float(b), "score": float(s), "matched": False, "dup": False})
    by_cls_pred = {}
    for p in preds:
        by_cls_pred.setdefault(p["cls"], []).append(p)
    hits = 0
    onset_errs = []
    for g in gt_events:
        c = int(g["cls"])
        g0, g1 = float(g["onset"]), float(g["offset"])
        cands = by_cls_pred.get(c, [])
        best, best_iou = None, 0.0
        for p in cands:
            if p["matched"]:
                continue
            inter = max(0.0, min(g1, p["off"]) - max(g0, p["on"]))
            union = max(g1, p["off"]) - min(g0, p["on"])
            iou = inter / max(1e-9, union)
            if iou > best_iou:
                best_iou, best = iou, p
        if best is not None and best_iou >= iou_min:
            best["matched"] = True
            hits += 1
            onset_errs.append(abs(best["on"] - g0))
    dup = 0
    fa = 0
    for p in preds:
        if p["matched"]:
            continue
        dup_flag = False
        for g in gt_events:
            if int(g["cls"]) != p["cls"]:
                continue
            inter = max(0.0, min(float(g["offset"]), p["off"]) - max(float(g["onset"]), p["on"]))
            if inter > 0:
                dup_flag = True
                break
        if dup_flag:
            p["dup"] = True
            dup += 1
        else:
            fa += 1
    n_pred = len(preds)
    prec = hits / max(1, hits + fa + dup)
    rec = hits / max(1, total_gt)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    return {
        "gt_events": int(total_gt), "pred_events": int(n_pred), "hits": int(hits),
        "misses": int(total_gt - hits), "duplicates": int(dup), "false_alarms": int(fa),
        "event_precision": round(float(prec), 4), "event_recall": round(float(rec), 4),
        "event_f1": round(float(f1), 4),
        "onset_mae_s": round(float(np.mean(onset_errs)), 3) if onset_errs else None,
        "onset_err_sum": float(sum(onset_errs)), "onset_n": len(onset_errs),
        "duplicate_rate": round(float(dup / max(1, hits + dup)), 4),
        "fa_per_min": round(float(fa / max(1e-9, duration_s / 60.0)), 3),
        "pred_per_min": round(float(n_pred / max(1e-9, duration_s / 60.0)), 3),
        "duration_s": float(duration_s),
    }


def aggregate_matches(rows: list) -> dict:
    """Aggregate match_events results across clips/suites with duration weighting."""
    if not rows:
        return {}
    keys = ["gt_events", "pred_events", "hits", "misses", "duplicates", "false_alarms"]
    agg = {k: int(sum(r.get(k, 0) for r in rows)) for k in keys}
    dur = float(sum(r.get("duration_s", 0.0) for r in rows))
    err_sum = float(sum(r.get("onset_err_sum", 0.0) for r in rows))
    err_n = int(sum(r.get("onset_n", 0) for r in rows))
    prec = agg["hits"] / max(1, agg["hits"] + agg["false_alarms"] + agg["duplicates"])
    rec = agg["hits"] / max(1, agg["gt_events"])
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    return {
        **agg,
        "duration_s": round(dur, 2),
        "event_precision": round(float(prec), 4),
        "event_recall": round(float(rec), 4),
        "event_f1": round(float(f1), 4),
        "onset_mae_s": round(err_sum / err_n, 3) if err_n else None,
        "duplicate_rate": round(float(agg["duplicates"] / max(1, agg["hits"] + agg["duplicates"])), 4),
        "fa_per_min": round(float(agg["false_alarms"] / max(1e-9, dur / 60.0)), 3),
        "pred_per_min": round(float(agg["pred_events"] / max(1e-9, dur / 60.0)), 3),
    }


def merge_metrics(rows: list) -> dict:
    """Aggregate multiple match_events dicts (sum counts; recompute ratios)."""
    if not rows:
        return {}
    keys = ["gt_events", "pred_events", "hits", "misses", "duplicates", "false_alarms"]
    agg = {k: int(sum(r.get(k, 0) for r in rows)) for k in keys}
    dur_min = sum((r.get("pred_events", 0) and 0) for r in rows)  # not used
    prec = agg["hits"] / max(1, agg["hits"] + agg["false_alarms"] + agg["duplicates"])
    rec = agg["hits"] / max(1, agg["gt_events"])
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    on = [r["onset_mae_s"] for r in rows if r.get("onset_mae_s") is not None]
    # weighted onset mae approximated by equal clip weights when aggregated: report mean
    out = {
        **agg,
        "event_precision": round(float(prec), 4), "event_recall": round(float(rec), 4),
        "event_f1": round(float(f1), 4),
        "onset_mae_s": round(float(np.mean(on)), 3) if on else None,
        "duplicate_rate": round(float(agg["duplicates"] / max(1, agg["hits"] + agg["duplicates"])), 4),
    }
    return out


# ---------------------------------------------------------------------------
# Optional: frequency-domain degradation helpers (numpy only)
# ---------------------------------------------------------------------------
def mu_law(x: np.ndarray, mu: float = 255.0, bits: int = 8) -> np.ndarray:
    x = np.clip(x, -1.0, 1.0)
    y = np.sign(x) * np.log1p(mu * np.abs(x)) / np.log1p(mu)
    q = 2 ** (bits - 1)
    yq = np.round(y * q) / q
    return (np.sign(yq) * ((1 + mu) ** np.abs(yq) - 1) / mu).astype(np.float32)


def downsample_roundtrip(x: np.ndarray, factor: int = 2) -> np.ndarray:
    """Crude band-limit + downsample/upsample (16k -> 16k/factor -> 16k) without scipy."""
    n = len(x)
    # box low-pass + decimate + linear interpolate
    dec = x[::factor].astype(np.float32)
    idx = np.linspace(0, len(dec) - 1, n)
    lo = np.floor(idx).astype(int)
    hi = np.minimum(lo + 1, len(dec) - 1)
    frac = (idx - lo).astype(np.float32)
    return (dec[lo] * (1 - frac) + dec[hi] * frac).astype(np.float32)
