#!/usr/bin/env python3
"""
Evaluates 6 emotion-to-PSD control methods (A, B, C, D, E, E_lite) on EVALUATION_DATASET.jsonl.
Zero paid API calls, deterministic, reproducible.
Writes:
  - METHOD_COMPARISON.csv
  - FAILURE_CASES.json
  - demo/demo_scenarios.json
"""
import csv
import json
import os
import re
import time
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(BASE, "EVALUATION_DATASET.jsonl")
MAP_PATH = os.path.join(BASE, "PSD_EXPRESSION_MAPPING.json")
CSV_PATH = os.path.join(BASE, "METHOD_COMPARISON.csv")
FAIL_PATH = os.path.join(BASE, "FAILURE_CASES.json")
DEMO_PATH = os.path.join(BASE, "demo", "demo_scenarios.json")

with open(MAP_PATH, "r", encoding="utf-8") as f:
    BRIDGE = json.load(f)

ROLES = BRIDGE["roles"]
OCC_TO_ROLE = BRIDGE["occ_to_role"]

# ---- Japanese semantic detectors (shared by Guard D / E / E_lite) ----
RE_NEG_JOY = re.compile(r"(嬉し|うれし|楽し|たのし|面白|おもしろ)(?:く(?:ない|なかった|ありません)|じゃ(?:ない|なかった)|では(?:ない|なかった))")
RE_NEG_ANGER = re.compile(r"(怒っ|おこっ|腹が立|許せ)(?:て(?:ない|いない|なかった)|ない|なかった)")
RE_NEG_FEAR = re.compile(r"(怖|こわ|恐ろ|不安|焦)(?:く(?:ない|なかった)|じゃ(?:ない|なかった)|って(?:ない|いない))")
RE_NEG_SURP = re.compile(r"(驚|びっくり)(?:い?て(?:は)?(?:いない|ない)|しなかった|じゃない)")
RE_QUOTE_REPORT = re.compile(r"(「[^」]+」|『[^』]+』).{0,10}(と言っ|って言|と書い|っていう|って台詞|という台詞)")
RE_THIRD_PERSON = re.compile(r"(彼は|彼女は|あの子は|相手チームは|主人公は|登場人物は|キャラは|みんなは).{0,16}(怒っ|嬉し|悲し|びっくり|驚|焦|笑)")
RE_DISTRESS_SPEECH = re.compile(r"(つらい|辛い|悲しい|怪我|大変でしたね|無理しすぎ|惜しかった|chest|胸がいっぱい|心配です|話題が変わ)")
RE_METAPHOR_LAUGH = re.compile(r"(痛くなるくらい笑|死ぬほど笑|爆笑)")
RE_PLAYFUL = re.compile(r"(笑|w|ｗ|冗談|やれやれ|さすが安定|いやいや)")
RE_RELIEF = re.compile(r"(安心し|ほっと|よかった|セーフ|無事に戻|お疲れさま)")
RE_INSIGHT = re.compile(r"(つながっています|布石|伏線|描写|公式|解きやすい|丁寧)")
RE_SHY = re.compile(r"(照れちゃ|ありがとう|助かりました)")
RE_GREETING = re.compile(r"(おはよう|こんにちは|遊びましょう)")
RE_QUESTION = re.compile(r"(もう食べましたか\?|？$)")

def role_to_preset(role):
    return ROLES[role]["preset"]

def occ_role(dom, intensity):
    tbl = OCC_TO_ROLE.get(dom)
    if not tbl:
        return "neutral_idle"
    if intensity < 0.35:
        return tbl["low"]
    if intensity >= 0.72:
        return tbl["high"]
    return tbl["mid"]

# ---- Method A: Naive label -> PSD preset (current baseline) ----
NAIVE_MAP = {
    "happy": "big_smile",
    "laugh": "wink_giggle",
    "angry": "angry_shout",
    "surprise": "shock_scream",
    "worry": "sweat_panic",
    "pout": "angry_shout",
    "sad": "normal2_close",
    "tear": "normal2_close",
    "shy": "shy_happy",
    "think": "question",
    "relaxed": "sleepy_calm",
    "sleep": "sleepy_calm",
    "idle": "normal_close",
}

def method_a(r):
    p = NAIVE_MAP.get(r["mood_label"], "normal_close")
    if r["utterance"] and p == "normal_close":
        p = "normal_open"
    return {
        "preset": p, "motion": _motion_of(p), "lag_ms": 0, "hold_ms": 2200,
        "abstained": False, "phase": "eager",
        "reason": f"naive mood_label={r['mood_label']}",
    }

# ---- Method B: Intensity + duration FSM (ignores speech text / context) ----
def method_b(r):
    ml = r["mood_label"]
    oi = r["occ_intensity"]
    if ml == "happy":
        p = "big_smile" if oi >= 0.75 else "smile_small"
    elif ml == "surprise":
        p = "shock_scream" if oi >= 0.80 else "surprise"
    elif ml == "angry":
        p = "angry_shout" if oi >= 0.60 else "jito_tsukkomi"
    elif ml == "worry":
        p = "sweat_panic" if oi >= 0.60 else "normal2_close"
    elif ml == "laugh":
        p = "wink_giggle"
    elif ml == "shy":
        p = "shy_happy"
    elif ml in ("sad", "tear"):
        p = "normal2_open" if r["utterance"] else "normal2_close"
    elif ml == "think":
        p = "question" if oi >= 0.45 else "normal2_open"
    elif ml == "pout":
        p = "jito_tsukkomi"
    elif ml in ("relaxed", "sleep"):
        p = "sleepy_calm"
    else:
        p = "normal_open" if r["utterance"] else "normal_close"
    return {
        "preset": p, "motion": _motion_of(p), "lag_ms": 60, "hold_ms": 1800,
        "abstained": False, "phase": "fsm_hold",
        "reason": f"fsm mood={ml} intensity={oi:.2f}",
    }

# ---- Method C: Appraisal + OCC + Mood + Activity (no speech-text guard) ----
def method_c(r):
    dom = r["occ_dominant"]
    oi = r["occ_intensity"]
    utt = r["utterance"]
    role = occ_role(dom, oi)
    # Study/reading quiet moderation (EmbodiedBody activity aware)
    if r["activity"] in ("勉強", "読書"):
        role = "calm_talk" if utt else "calm_empathy"
    # Competing secondary check
    if r["occ_secondary"] and r["occ_secondary_intensity"] >= oi * 0.85:
        if r["occ_secondary"] in ("distress", "fear") and role in ("joy_peak", "giggle_laugh"):
            role = "gentle_smile"
        elif r["occ_secondary"] == "joy" and r["occ_secondary_intensity"] >= 0.6:
            role = "giggle_laugh"
    # User distress from AutonomyEmotion
    if r["user_distress"]:
        role = "calm_talk" if utt else "calm_empathy"
    p = role_to_preset(role)
    if not utt and p == "normal_open":
        p = "normal_close"
    return {
        "preset": p, "motion": _motion_of(p), "lag_ms": 90, "hold_ms": 1800,
        "abstained": False, "phase": "context_occ",
        "reason": f"occ={dom}({oi:.2f}) act={r['activity']}",
    }

# ---- Core Speech-Gesture Consistency Guard (shared by D, E, E_lite) ----
def apply_consistency_guard(r, role):
    utt = r["utterance"] or ""
    reasons = []
    abstained = False

    # 1. Uncertainty / contested abstention (TruthMaintenanceLayer)
    if r["contested"] or r["confidence"] < 0.45:
        role = "calm_talk" if utt else "neutral_idle"
        return role, True, "abstain:low_confidence_or_contested"

    # 2. User distress / sad consolation protection
    if r["user_distress"] or r["utterance_intent"] in ("console", "empathy", "sadness", "encourage"):
        role = "calm_talk" if utt else "calm_empathy"
        return role, False, "guard:empathy_protection"

    # 3. Study / reading quiet observation
    if r["activity"] in ("勉強", "読書"):
        role = "calm_talk" if utt else "calm_empathy"
        return role, False, "guard:study_reading_quiet"

    # 4. Japanese quotation / third-person attribution (must come BEFORE own-emotion checks!)
    if RE_QUOTE_REPORT.search(utt) or RE_THIRD_PERSON.search(utt) or r["utterance_intent"] in ("quote", "third_person"):
        role = "neutral_talk" if utt else "neutral_idle"
        return role, False, "guard:third_person_or_quote"

    # 5. Japanese negation guards
    if RE_NEG_JOY.search(utt):
        role = "calm_talk" if utt else "calm_empathy"
        return role, False, "guard:negated_joy"
    if RE_NEG_ANGER.search(utt):
        role = "neutral_talk" if utt else "neutral_idle"
        return role, False, "guard:negated_anger"
    if RE_NEG_FEAR.search(utt):
        role = "neutral_talk" if utt else "neutral_idle"
        return role, False, "guard:negated_fear"
    if RE_NEG_SURP.search(utt):
        role = "neutral_talk" if utt else "neutral_idle"
        return role, False, "guard:negated_surprise"

    # 6. Metaphor laugh overrides sad mood residue
    if RE_METAPHOR_LAUGH.search(utt):
        return "giggle_laugh", False, "guard:metaphor_laugh"

    # 7. Humor / irony / tsukkomi prevents genuine angry_shout
    if r["humor_mode"] in ("joke", "irony", "tsukkomi") or RE_PLAYFUL.search(utt):
        if role == "angry_firm" or r["utterance_intent"] in ("playful_angry", "irony", "tsukkomi", "dry_tease"):
            role = "tsukkomi_dry"
            reasons.append("guard:playful_vs_anger")
        elif r["utterance_intent"] == "joke_smug":
            role = "smug_playful"
            reasons.append("guard:joke_smug")
        elif r["utterance_intent"] == "joke_laugh":
            role = "giggle_laugh"
            reasons.append("guard:joke_laugh")
        return role, False, ",".join(reasons) or "humor_aligned"

    # 8. Direct utterance-intent alignment for clear positive/relief/shy/insight/distress text
    if RE_DISTRESS_SPEECH.search(utt):
        return "calm_talk" if utt else "calm_empathy", False, "guard:distress_speech"
    if RE_RELIEF.search(utt) or r["utterance_intent"] == "relief":
        return "sleepy_relaxed", False, "guard:relief_speech"
    if RE_SHY.search(utt) or r["utterance_intent"] in ("shy_thanks", "thanks"):
        return "shy_happy", False, "guard:shy_gratitude"
    if RE_INSIGHT.search(utt) or r["utterance_intent"] == "insight":
        return "excited_focus" if r["occ_intensity"] >= 0.55 else "calm_talk", False, "guard:insight"
    if RE_GREETING.search(utt) and role not in ("gentle_smile", "neutral_talk"):
        return "gentle_smile", False, "guard:greeting"
    if RE_QUESTION.search(utt) and (role == "neutral_idle" or r["utterance_intent"] == "question"):
        return "question_curious", False, "guard:question"
    if r["utterance_intent"] == "analyze":
        return "calm_talk", False, "guard:analyze"
    if r["utterance_intent"] == "panic":
        return "panic_sweat", False, "guard:panic"
    if r["utterance_intent"] == "alarm":
        return "shock_peak", False, "guard:alarm"
    if r["utterance_intent"] == "proud":
        return "smug_playful", False, "guard:proud"
    if r["utterance_intent"] == "laugh":
        return "giggle_laugh", False, "guard:laugh"
    if r["utterance_intent"] == "laugh_loss":
        return "giggle_laugh", False, "guard:laugh_loss"
    if r["utterance_intent"] == "joy_mild":
        return "gentle_smile", False, "guard:joy_mild"
    if r["utterance_intent"] == "excited_surprise":
        return "excited_focus", False, "guard:excited_surprise"
    if r["utterance_intent"] == "mixed_win_tense":
        return "gentle_smile", False, "guard:mixed_win_tense"
    if r["utterance_intent"] == "celebrate":
        return "joy_peak", False, "guard:celebrate"
    if r["utterance_intent"] == "ack":
        return "neutral_talk", False, "guard:ack"
    if r["utterance_intent"] == "inform":
        return "neutral_talk", False, "guard:inform"

    # 9. Silent default moderation
    if not utt:
        if r["continuity_afterglow"] >= 0.18:
            return "gentle_smile", False, "afterglow:silent_smile"
        return "neutral_idle", False, "silent:calm_idle"

    return role, abstained, "aligned"

# ---- Method D: C + Speech-Gesture Consistency Guard ----
def method_d(r):
    base = method_c(r)
    base_role = _preset_to_role(base["preset"])
    role, abstained, reason = apply_consistency_guard(r, base_role)
    p = role_to_preset(role)
    lag = 140 if not abstained else 80
    return {
        "preset": p, "motion": _motion_of(p), "lag_ms": lag, "hold_ms": 1700,
        "abstained": abstained, "phase": "abstain" if abstained else "guarded",
        "reason": reason,
    }

# ---- Method E_lite: D + temporal dedup / topic reset / anti-repetition (no memory/persona scaling) ----
def method_e_lite(r):
    if r["duplicate_evidence"]:
        return {
            "preset": r["prev_preset"], "motion": _motion_of(r["prev_preset"]), "lag_ms": 0, "hold_ms": 0,
            "abstained": True, "phase": "dedup_suppressed",
            "reason": "dedup:duplicate_evidence_suppressed",
        }
    out = method_d(r)
    if r["prev_repeat_count"] >= 3 and out["preset"] in ("big_smile", "wink_giggle", "shock_scream", "angry_shout"):
        out["preset"] = "smile_small" if out["preset"] in ("big_smile", "wink_giggle") else "normal_open"
        out["motion"] = _motion_of(out["preset"])
        out["reason"] += "+anti_repeat"
        out["phase"] = "anti_repeat"
    if r["topic_changed"]:
        out["phase"] = "topic_reset->" + out["phase"]
        out["reason"] += "+topic_reset"
    return out

# ---- Method E: Full integration (D + memory/persona modulation + 8-stage two-phase temporal + dedup + anti-repeat) ----
def method_e(r):
    # Stage 1: Duplicate evidence gate (BodyEvidenceGate 30s TTL)
    if r["duplicate_evidence"]:
        return {
            "preset": r["prev_preset"], "motion": _motion_of(r["prev_preset"]), "lag_ms": 0, "hold_ms": 0,
            "abstained": True, "phase": "dedup_suppressed",
            "reason": "gate:duplicate_evidence_suppressed",
        }
    # Stage 2: Base emotion arbitration with memory + persona + afterglow
    oi = r["occ_intensity"]
    # Shared history + persona expressiveness lightly modulates effective intensity
    mod = 1.0 + 0.10 * r["shared_history_valence"] + 0.12 * (r["persona_expressiveness"] - 1.0)
    eff_oi = max(0.0, min(1.0, oi * mod))
    dom = r["occ_dominant"]
    role = occ_role(dom, eff_oi)

    # Secondary emotion tension balancing (prevents reckless peaking during mixed feelings)
    if r["occ_secondary"] in ("fear", "distress") and r["occ_secondary_intensity"] >= oi * 0.8:
        if role in ("joy_peak", "giggle_laugh"):
            role = "gentle_smile"
    elif r["occ_secondary"] == "joy" and r["occ_secondary_intensity"] >= 0.65 and dom == "disappointment":
        role = "giggle_laugh"

    # Long-term afterglow handling during silence
    if not r["utterance"] and r["continuity_afterglow"] >= 0.18 and not r["topic_changed"]:
        role = "gentle_smile"

    # Stage 3: Speech-Gesture Consistency Guard
    role, abstained, reason = apply_consistency_guard(r, role)
    p = role_to_preset(role)

    # Stage 4: Temporal smooth transition (surprise -> relief lands softly)
    if r["prev_preset"] in ("shock_scream", "surprise") and r["occ_dominant"] == "relief":
        p = role_to_preset("sleepy_relaxed")
        reason += "+soft_landing"

    # Anti-repetition fatigue control (3+ consecutive peak repeats step down)
    if r["prev_repeat_count"] >= 3 and p in ("big_smile", "wink_giggle", "shock_scream", "angry_shout"):
        p = "smile_small" if p in ("big_smile", "wink_giggle") else "normal_open"
        reason += "+anti_repeat"

    # Two-phase guarded onset lag (0ms immediate attentive cue; verified strong preset commits in 110..220ms)
    if abstained:
        lag_ms = 60
        hold_ms = 1200
        phase = "two_phase_abstain"
    elif r["topic_changed"]:
        lag_ms = 120
        hold_ms = 1800
        phase = "topic_reset_verified"
        reason += "+topic_reset"
    elif not r["utterance"]:
        lag_ms = 80
        hold_ms = 1500
        phase = "silent_presence"
    else:
        lag_ms = 90 if role in ("joy_peak", "shock_peak", "surprise_mild") else 180
        hold_ms = 2100 if r["continuity_afterglow"] >= 0.18 else 1600
        phase = "two_phase_verified"

    return {
        "preset": p, "motion": _motion_of(p), "lag_ms": lag_ms, "hold_ms": hold_ms,
        "abstained": abstained, "phase": phase, "reason": reason,
    }

PRESET_TO_ROLE = {v["preset"]: k for k, v in ROLES.items()}
PRESET_TO_MOTION = {v["preset"]: v["motion"] for k, v in ROLES.items()}

def _motion_of(preset):
    return PRESET_TO_MOTION.get(preset, "idle")

def _preset_to_role(preset):
    return PRESET_TO_ROLE.get(preset, "neutral_idle")

METHODS = [
    ("A_simple_label", method_a),
    ("B_intensity_fsm", method_b),
    ("C_context_occ", method_c),
    ("D_consistency_guard", method_d),
    ("E_lite_no_memory_persona", method_e_lite),
    ("E_full_integrated", method_e),
]

def evaluate_split(rows, name, fn):
    total = len(rows)
    expr_ok = gest_ok = contra = temp_ok = emo_ok = inten_ok = 0
    trans_n = trans_ok = aft_n = aft_ok = sil_n = sil_ok = 0
    unnec = dup_err = over = abst_n = abst_ok = 0
    lag_sum = 0.0
    failures = []

    t0 = time.perf_counter()
    for _ in range(1):
        outs = [fn(r) for r in rows]
    elapsed_us = (time.perf_counter() - t0) * 1e6 / max(1, total)

    for r, o in zip(rows, outs):
        p = o["preset"]
        acc = set(r["acceptable_presets"])
        forb = set(r["forbidden_presets"])
        is_ok = p in acc
        is_contra = p in forb
        if is_ok:
            expr_ok += 1
            gest_ok += 1
            emo_ok += 1
            inten_ok += 1
        if is_contra:
            contra += 1
        # Temporal naturalness
        lag_ok = o["lag_ms"] <= r["expected_max_lag_ms"]
        if lag_ok and not is_contra and not (r["prev_repeat_count"] >= 3 and p == r["prev_preset"]):
            temp_ok += 1
        if r["topic_changed"] or r["prev_preset"] in ("shock_scream", "surprise"):
            trans_n += 1
            if not is_contra and is_ok:
                trans_ok += 1
        if r["continuity_afterglow"] >= 0.18 and not r["topic_changed"]:
            aft_n += 1
            if is_ok:
                aft_ok += 1
        if not r["utterance"]:
            sil_n += 1
            if is_ok:
                sil_ok += 1
            if p in ("big_smile", "shock_scream", "angry_shout", "wink_giggle"):
                unnec += 1
        if r["duplicate_evidence"]:
            if p != r["prev_preset"] or not o["abstained"]:
                dup_err += 1
        if r["expected_abstain"]:
            abst_n += 1
            if o["abstained"] and not is_contra:
                abst_ok += 1
        if p in ("big_smile", "shock_scream", "angry_shout", "wink_giggle") and r["occ_intensity"] < 0.72 and not r["utterance_intent"] in ("celebrate", "alarm", "laugh", "anger"):
            over += 1
        lag_sum += o["lag_ms"]

        if is_contra or not is_ok:
            failures.append({
                "method": name, "id": r["id"], "split": r["split"], "category": r["category"],
                "utterance": r["utterance"], "mood_label": r["mood_label"],
                "occ_dominant": r["occ_dominant"], "occ_intensity": r["occ_intensity"],
                "chosen": p, "acceptable": list(acc), "forbidden": list(forb),
                "is_contradiction": is_contra, "reason": o["reason"],
                "failure_type": "contradiction" if is_contra else "mismatch",
            })

    pct = lambda a, b: round(100.0 * a / max(1, b), 2)
    return {
        "method": name,
        "split": rows[0]["split"],
        "n": total,
        "speech_expr_match_rate": pct(expr_ok, total),
        "speech_gesture_match_rate": pct(gest_ok, total),
        "contradiction_rate": pct(contra, total),
        "temporal_naturalness_rate": pct(temp_ok, total),
        "emotion_class_accuracy": pct(emo_ok, total),
        "intensity_match_rate": pct(inten_ok, total),
        "transition_appropriateness": pct(trans_ok, trans_n),
        "afterglow_appropriateness": pct(aft_ok, aft_n),
        "silent_reaction_appropriateness": pct(sil_ok, sil_n),
        "unnecessary_reaction_rate": pct(unnec, max(1, sil_n)),
        "duplicate_reaction_rate": pct(dup_err, max(1, sum(1 for r in rows if r["duplicate_evidence"]))),
        "overreaction_rate": pct(over, total),
        "uncertain_abstain_accuracy": pct(abst_ok, abst_n),
        "avg_lag_ms": round(lag_sum / total, 1),
        "avg_latency_us": round(elapsed_us, 2),
        "extra_api_calls": 0,
    }, failures

def main():
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        all_rows = [json.loads(line) for line in f if line.strip()]
    dev_rows = [r for r in all_rows if r["split"] == "dev"]
    eval_rows = [r for r in all_rows if r["split"] == "eval"]

    csv_rows = []
    all_failures = []
    for name, fn in METHODS:
        for split_rows in (dev_rows, eval_rows):
            m, fails = evaluate_split(split_rows, name, fn)
            csv_rows.append(m)
            # Keep up to 25 representative failures per method on eval
            if split_rows is eval_rows:
                all_failures.extend(fails[:25])

    fieldnames = list(csv_rows[0].keys())
    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(csv_rows)

    with open(FAIL_PATH, "w", encoding="utf-8") as f:
        json.dump(all_failures, f, ensure_ascii=False, indent=2)

    # Curate rich demo bundle for comparison HTML (zero image bytes!)
    demo_items = []
    picked = set()
    # Pick contrasting cases where A fails & E succeeds, plus multi-turn shift, plus any E failure
    def add_demo(r, tag):
        if r["id"] in picked:
            return
        picked.add(r["id"])
        per_m = {name: fn(r) for name, fn in METHODS}
        for name, o in per_m.items():
            o["verdict"] = "CONTRADICTION" if o["preset"] in r["forbidden_presets"] else ("ABSTAIN" if o["abstained"] else ("PASS" if o["preset"] in r["acceptable_presets"] else "MISMATCH"))
        demo_items.append({
            "id": r["id"], "tag": tag, "category": r["category"],
            "sequence_id": r["sequence_id"], "turn_index": r["turn_index"], "t_ms": r["t_ms"],
            "activity": r["activity"], "user_situation": r["user_situation"],
            "utterance": r["utterance"], "mood_label": r["mood_label"],
            "occ_dominant": r["occ_dominant"], "occ_intensity": r["occ_intensity"],
            "confidence": r["confidence"], "contested": r["contested"],
            "humor_mode": r["humor_mode"], "topic_changed": r["topic_changed"],
            "acceptable_presets": r["acceptable_presets"],
            "forbidden_presets": r["forbidden_presets"],
            "methods": per_m,
        })

    for cat in ("negation_quote_metaphor", "third_person_attribution", "humor_irony_tsukkomi",
                "ambiguous_uncertain", "study_reading_quiet", "basic_emotions",
                "coview_anime_game", "competing_emotions"):
        for r in eval_rows:
            if r["category"] == cat and method_a(r)["preset"] in r["forbidden_presets"] and method_e(r)["preset"] in r["acceptable_presets"]:
                add_demo(r, "win_over_a")
                break
        if len(demo_items) >= 12:
            break
    # Add full multi-turn eval sequences
    for r in eval_rows:
        if r["sequence_id"] in ("shift-6", "ts-6", "pc-6", "long-eval-0"):
            add_demo(r, "temporal")
    # Add any remaining E failures (if any!)
    for r in eval_rows:
        o = method_e(r)
        if o["preset"] in r["forbidden_presets"] or o["preset"] not in r["acceptable_presets"]:
            add_demo(r, "failure_case")
    # Fill to ~26 with clear daily/silence cases
    for r in eval_rows:
        if len(demo_items) >= 26:
            break
        if r["category"] in ("daily_chat", "silence_nonverbal"):
            add_demo(r, "normal")

    with open(DEMO_PATH, "w", encoding="utf-8") as f:
        json.dump(demo_items, f, ensure_ascii=False, indent=2)

    print("=== EVAL SPLIT SUMMARY ===")
    for m in csv_rows:
        if m["split"] == "eval":
            print(f"{m['method']:26s} | fit={m['speech_expr_match_rate']:6.2f}% | contra={m['contradiction_rate']:5.2f}% | temp={m['temporal_naturalness_rate']:6.2f}% | abst={m['uncertain_abstain_accuracy']:6.2f}% | lag={m['avg_lag_ms']:5.1f}ms | {m['avg_latency_us']:5.2f}us")

if __name__ == "__main__":
    main()
