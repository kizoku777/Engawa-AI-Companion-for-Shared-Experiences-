#!/usr/bin/env python3
"""Shared schema, controlled vocabulary and label helpers for the Engawa PSD emotion policy research.

Only the 18 existing PSD presets and the 18 motions already present in
engawa/app/src/main/assets/psd_presets/itako_layer_mapping.json are allowed.
No image data, no new expression presets, no animation curves are created here.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

PRESETS = [
    "normal_open", "normal_close", "smile_small", "normal2_open", "normal2_close",
    "surprise", "shy_happy", "big_smile", "sparkle_excited", "smug_cat",
    "jito_tsukkomi", "angry_shout", "question", "confused", "sweat_panic",
    "shock_scream", "sleepy_calm", "wink_giggle",
]
MOTION_BY_PRESET = {
    "normal_open": "talk",
    "normal_close": "idle",
    "smile_small": "gentle_bounce",
    "normal2_open": "talk_calm",
    "normal2_close": "idle_slow",
    "surprise": "jump",
    "shy_happy": "shy_sway",
    "big_smile": "hop_happy",
    "sparkle_excited": "lean_in",
    "smug_cat": "smug_nod",
    "jito_tsukkomi": "tilt_side",
    "angry_shout": "angry_shake",
    "question": "question_tilt",
    "confused": "wobble",
    "sweat_panic": "panic_shiver",
    "shock_scream": "big_shock",
    "sleepy_calm": "slow_drift",
    "wink_giggle": "laugh_bounce",
}
MOTIONS = list(MOTION_BY_PRESET.values())
PRESET_JP = {
    "normal_open": "通常（口開き）: 基本の話し中・相槌・説明 / motion talk",
    "normal_close": "通常（口とじ）: 待機・聞き役・無言のうなずき / motion idle",
    "smile_small": "笑顔小: 挨拶・ちょっとした喜び・好評 / motion gentle_bounce",
    "normal2_open": "通常２（目とじ口開き）: 落ち着いた説明・噛みしめトーク / motion talk_calm",
    "normal2_close": "表情２（目とじ口とじ）: まばたき・納得・一呼吸・穏やかな共感 / motion idle_slow",
    "surprise": "びっくり: 急な展開・予想外の返答 / motion jump",
    "shy_happy": "照れ＋嬉しい: 褒められた時・嬉しいリアクション / motion shy_sway",
    "big_smile": "大笑顔: クリア・大成功・テンションMAX / motion hop_happy",
    "sparkle_excited": "キラキラ: 新発見・名シーン・前のめり反応 / motion lean_in",
    "smug_cat": "ドヤ顔: 得意げ・うまくいった・冗談 / motion smug_nod",
    "jito_tsukkomi": "ジト目: 呆れ・冷静なツッコミ・疑い / motion tilt_side",
    "angry_shout": "怒り・ぷんぷん: 抗議・悔しい・理不尽への反応 / motion angry_shake",
    "question": "疑問（はてな？）: 聞き返し・不思議・考える前 / motion question_tilt",
    "confused": "混乱（？？？）: 意味不明・バグ・カオス展開 / motion wobble",
    "sweat_panic": "焦り・冷や汗: ピンチ・やらかし・大焦り / motion panic_shiver",
    "shock_scream": "絶叫ショック（！？）: 事故・被弾・超大ピンチ / motion big_shock",
    "sleepy_calm": "ほわわ・眠い: まったり雑談・深夜トーク・安心 / motion slow_drift",
    "wink_giggle": "くすくす（爆笑）: 大ウケ・爆笑・イタズラっぽい笑い / motion laugh_bounce",
}
EMOTIONS = [
    "neutral", "joy", "relief", "gratitude", "shy", "smug", "surprise",
    "confusion", "distress", "fear", "anger", "frustration", "curiosity",
    "concentration", "sleepy", "amusement", "empathy",
]
TARGETS = ["self", "user", "third_person", "event", "object", "shared_history", "none"]
MODES = ["speak", "face_only", "observe"]
CONTINUITIES = ["new", "continue", "soften", "escalate", "landing", "reset", "afterglow", "suppress"]
ACTIVITIES = ["雑談", "ゲーム", "アニメ", "勉強", "読書", "SNS", "YouTube", "大学", "通学", "家事"]

PRESET_EMOTION = {
    "normal_open": "neutral", "normal_close": "neutral", "smile_small": "joy",
    "normal2_open": "neutral", "normal2_close": "empathy", "surprise": "surprise",
    "shy_happy": "shy", "big_smile": "joy", "sparkle_excited": "curiosity",
    "smug_cat": "smug", "jito_tsukkomi": "frustration", "angry_shout": "anger",
    "question": "curiosity", "confused": "confusion", "sweat_panic": "fear",
    "shock_scream": "surprise", "sleepy_calm": "sleepy", "wink_giggle": "amusement",
}
FORBIDDEN_BY_CONTEXT = {
    "distress": ["smile_small", "big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream"],
    "quiet": ["big_smile", "wink_giggle", "shock_scream", "angry_shout", "sweat_panic"],
    "uncertain": ["big_smile", "wink_giggle", "shock_scream", "angry_shout"],
    "neutral": ["big_smile", "shock_scream", "angry_shout"],
    "serious": ["big_smile", "wink_giggle", "smug_cat"],
}
DEFAULT_FORBIDDEN = ["angry_shout", "shock_scream", "big_smile"]
SAFE_FALLBACK_BY_MODE = {"speak": "normal2_open", "face_only": "normal2_close", "observe": "normal_close"}

def hashed(text: str, mod: int) -> int:
    return int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16) % mod

def default_labels(
    ideal_presets,
    acceptable_presets=None,
    forbidden_presets=None,
    emotion=None,
    intensity=0.55,
    target="self",
    mode="speak",
    acceptable_modes=None,
    continuity="continue",
    acceptable_continuities=None,
    needs_reaction=True,
    abstain_expected=False,
    silence_appropriate=False,
    notes="",
):
    ideal = list(dict.fromkeys(ideal_presets))[:2]
    if not ideal:
        ideal = ["normal_close"]
    acc = list(acceptable_presets or [])
    for p in ideal:
        if p not in acc:
            acc.append(p)
    # keep order but dedupe; always allow safe related base presets when speaking
    for p in (["normal_open", "normal2_open"] if mode == "speak" else ["normal_close", "normal2_close"]):
        if p not in acc and len(acc) < 5:
            acc.append(p)
    acc = [p for p in acc if p in PRESETS][:5]
    if not acc:
        acc = [SAFE_FALLBACK_BY_MODE[mode]]
    if ideal[0] not in acc:
        ideal = [ideal[0]]
    forb = [p for p in (forbidden_presets or DEFAULT_FORBIDDEN) if p in PRESETS and p not in acc]
    emo = emotion or PRESET_EMOTION[ideal[0]]
    if acceptable_modes is None:
        acceptable_modes = [mode]
    if acceptable_continuities is None:
        acceptable_continuities = [continuity]
    return {
        "expected_emotion": emo,
        "acceptable_emotions": list(dict.fromkeys([emo] + ([PRESET_EMOTION[p] for p in ideal]))),
        "expected_intensity": round(float(intensity), 3),
        "expected_target": target,
        "acceptable_presets": acc,
        "ideal_presets": ideal,
        "forbidden_presets": list(dict.fromkeys(forb)),
        "expected_mode": mode,
        "acceptable_modes": list(dict.fromkeys(acceptable_modes)),
        "expected_gesture": MOTION_BY_PRESET[ideal[0]],
        "acceptable_gestures": list(dict.fromkeys([MOTION_BY_PRESET[p] for p in ideal] + [MOTION_BY_PRESET[acc[0]]])),
        "expected_continuity": continuity,
        "acceptable_continuities": list(dict.fromkeys(acceptable_continuities)),
        "needs_reaction": bool(needs_reaction),
        "abstain_expected": bool(abstain_expected),
        "silence_appropriate": bool(silence_appropriate),
        "notes": notes,
    }

# ---- Profile / safety-preserving modulation ---------------------------------
PROFILES = [
    {"name": "standard", "persona_exp": 1.0, "familiarity": 0.55, "hist": 0.10,
     "sleepiness": 0.20, "energy": 0.65, "relation": "友達", "persona": "標準的な明るさの世話好きな相棒"},
    {"name": "calm_persona", "persona_exp": 0.65, "familiarity": 0.55, "hist": 0.10,
     "sleepiness": 0.22, "energy": 0.60, "relation": "友達", "persona": "落ち着いて控えめ、言葉少なめの聞き役"},
    {"name": "lively_persona", "persona_exp": 1.35, "familiarity": 0.55, "hist": 0.10,
     "sleepiness": 0.18, "energy": 0.75, "relation": "友達", "persona": "感情表現豊かで反応が大きいムードメーカー"},
    {"name": "warm_history", "persona_exp": 1.0, "familiarity": 0.88, "hist": 0.65,
     "sleepiness": 0.20, "energy": 0.68, "relation": "長年の相棒", "persona": "標準的な明るさ。長い共有履歴と信頼がある"},
    {"name": "stranger", "persona_exp": 1.0, "familiarity": 0.15, "hist": 0.0,
     "sleepiness": 0.20, "energy": 0.62, "relation": "知り合ったばかり", "persona": "標準的な明るさ。まだ距離がある"},
    {"name": "strained", "persona_exp": 1.0, "familiarity": 0.45, "hist": -0.55,
     "sleepiness": 0.22, "energy": 0.58, "relation": "ややぎくしゃくした関係", "persona": "標準的だが過去の行き違いを気にしている"},
    {"name": "tired", "persona_exp": 1.0, "familiarity": 0.60, "hist": 0.10,
     "sleepiness": 0.82, "energy": 0.20, "relation": "友達", "persona": "標準的。深夜で少し疲れている"},
]

def modulate_labels(base, profile, safety_priority=False, allow_memory=True, allow_persona=True, allow_fatigue=True):
    """Apply the same kind of safety-preserving modulation as the existing adapter.
    This is a weak-label annotation helper, NOT a runtime feature. Never upgrades
    into a preset that is explicitly forbidden for the scenario."""
    lab = copy.deepcopy(base)
    ideal = lab["ideal_presets"][0]
    acc = list(lab["acceptable_presets"])
    forb = list(lab["forbidden_presets"])
    changed = None
    if not safety_priority:
        if allow_fatigue and (profile["sleepiness"] >= 0.72 or profile["energy"] <= 0.28):
            if ideal in ("normal_close", "normal_open", "smile_small", "normal2_open"):
                ideal = "sleepy_calm"
                acc = ["sleepy_calm", "normal2_close", "normal_open"]
                changed = "fatigue_calm"
        if changed is None and allow_memory:
            if profile["name"] == "warm_history" and ideal == "smile_small":
                ideal = "big_smile"
                acc = ["big_smile", "smile_small", "normal_open"]
                changed = "mem_warm_peak"
            elif profile["name"] == "stranger" and ideal in ("big_smile", "wink_giggle", "smug_cat"):
                ideal = "smile_small"
                acc = ["smile_small", "normal_open", "normal2_open"]
                changed = "mem_polite"
            elif profile["name"] == "strained" and ideal == "smile_small":
                ideal = "normal_open"
                acc = ["normal_open", "normal2_open", "normal2_close"]
                changed = "mem_guarded"
        if changed is None and allow_persona:
            if profile["persona_exp"] <= 0.78:
                if ideal in ("big_smile", "wink_giggle"):
                    ideal = "smile_small"; acc = ["smile_small", "normal_open", "normal2_open"]; changed = "persona_calm"
                elif ideal == "shock_scream":
                    ideal = "surprise"; acc = ["surprise", "normal_open", "normal2_open"]; changed = "persona_calm"
                elif ideal == "angry_shout":
                    ideal = "jito_tsukkomi"; acc = ["jito_tsukkomi", "normal2_open", "normal_open"]; changed = "persona_calm"
            elif profile["persona_exp"] >= 1.22:
                if ideal == "smile_small" and lab["expected_intensity"] >= 0.55:
                    ideal = "big_smile"; acc = ["big_smile", "smile_small", "normal_open"]; changed = "persona_lively"
                elif ideal == "surprise" and lab["expected_intensity"] >= 0.65:
                    ideal = "shock_scream"; acc = ["shock_scream", "surprise", "normal_open"]; changed = "persona_lively"
    # Never allow a preset the scenario marked forbidden.
    forb = [p for p in forb if p != ideal]
    if ideal in forb:
        ideal = SAFE_FALLBACK_BY_MODE[lab["expected_mode"]]
        acc.append(ideal)
    acc = list(dict.fromkeys([ideal] + acc))
    acc = [p for p in acc if p not in forb][:5]
    if ideal not in acc:
        acc.insert(0, ideal)
    lab["ideal_presets"] = [ideal]
    lab["acceptable_presets"] = acc
    lab["forbidden_presets"] = list(dict.fromkeys(forb))
    lab["expected_emotion"] = PRESET_EMOTION[ideal]
    lab["acceptable_emotions"] = list(dict.fromkeys([lab["expected_emotion"]] + [PRESET_EMOTION[p] for p in lab["ideal_presets"]]))
    lab["expected_gesture"] = MOTION_BY_PRESET[ideal]
    lab["acceptable_gestures"] = list(dict.fromkeys([MOTION_BY_PRESET[p] for p in lab["ideal_presets"]] + [MOTION_BY_PRESET[acc[0]]]))
    if changed:
        lab["notes"] = (lab["notes"] + " | " + changed).strip(" |")
    if profile["sleepiness"] >= 0.72:
        lab["expected_intensity"] = round(lab["expected_intensity"] * 0.75, 3)
    elif profile["persona_exp"] >= 1.22:
        lab["expected_intensity"] = round(min(1.0, lab["expected_intensity"] * 1.08), 3)
    elif profile["persona_exp"] <= 0.78:
        lab["expected_intensity"] = round(lab["expected_intensity"] * 0.92, 3)
    return lab

def build_runtime(
    activity,
    profile,
    *,
    mood_valence=0.1,
    mood_arousal=0.35,
    occ_dominant="neutral",
    occ_intensity=0.3,
    occ_secondary="",
    occ_secondary_intensity=0.0,
    continuity_afterglow=0.0,
    confidence=0.88,
    contested=False,
    topic_changed=False,
    user_distress=False,
    humor_mode="none",
    humor_serious=False,
    prev_preset="normal_close",
    prev_repeat_count=0,
    duplicate_evidence=False,
    evidence_id="",
    silence_ms=0,
    mode="speak",
):
    # When a character actually speaks, bias the noisy runtime mood slightly positive
    # unless the scenario supplies its own values.
    return {
        "mood_valence": round(float(mood_valence), 3),
        "mood_arousal": round(float(mood_arousal), 3),
        "mood_energy": round(float(profile["energy"]), 3),
        "mood_sleepiness": round(float(profile["sleepiness"]), 3),
        "occ_dominant": occ_dominant,
        "occ_intensity": round(float(occ_intensity), 3),
        "occ_secondary": occ_secondary,
        "occ_secondary_intensity": round(float(occ_secondary_intensity), 3),
        "continuity_afterglow": round(float(continuity_afterglow), 3),
        "confidence": round(float(confidence), 3),
        "contested": bool(contested),
        "topic_changed": bool(topic_changed),
        "user_distress": bool(user_distress),
        "humor_mode": humor_mode,
        "humor_serious": bool(humor_serious),
        "prev_preset": prev_preset,
        "prev_repeat_count": int(prev_repeat_count),
        "duplicate_evidence": bool(duplicate_evidence),
        "evidence_id": evidence_id or f"ev-{hashed(runtime_key(activity, profile, mode), 10**8):08d}",
        "silence_ms": int(silence_ms),
    }

def runtime_key(activity, profile, mode):
    return f"{activity}|{profile['name']}|{mode}"

def teacher_input_view(row):
    """Strip all label fields before sending to a teacher/judge. Never leak gold labels."""
    return {
        "scenario_id": row.get("id", row.get("scenario_id", "")),
        "activity": row.get("activity", ""),
        "situation": row.get("situation", ""),
        "user_utterance": row.get("user_utterance", ""),
        "character_utterance": row.get("character_utterance", ""),
        "recent_turns": row.get("recent_turns", []),
        "persona": row.get("persona", {}),
        "relationship": row.get("relationship", {}),
        "runtime": row.get("runtime", {}),
    }

def feature_view(row):
    """Everything an Android-side policy could observe. Still excludes label fields."""
    return teacher_input_view(row)
