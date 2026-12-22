#!/usr/bin/env python3
"""
Evaluates Methods A..E AND a 7-way controlled ablation study on EVALUATION_DATASET_INDEPENDENT_V2.jsonl
(320 unseen scenarios with ZERO oracle utterance_intent or mood_label shortcuts!).

Writes:
  - INDEPENDENT_EVAL_COMPARISON.csv
  - ABLATION_COMPARISON.csv
  - FAILURE_CASES_V2.json
"""
import csv
import json
import math
import os
import re
import time
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V2_PATH = os.path.join(BASE, "EVALUATION_DATASET_INDEPENDENT_V2.jsonl")
MAP_PATH = os.path.join(BASE, "PSD_EXPRESSION_MAPPING.json")
IND_CSV = os.path.join(BASE, "INDEPENDENT_EVAL_COMPARISON.csv")
ABL_CSV = os.path.join(BASE, "ABLATION_COMPARISON.csv")
FAIL_V2 = os.path.join(BASE, "FAILURE_CASES_V2.json")

with open(MAP_PATH, "r", encoding="utf-8") as f:
    BRIDGE = json.load(f)

ROLES = BRIDGE["roles"]
OCC_TO_ROLE = BRIDGE["occ_to_role"]

# General pragmatic regexes matching SpeechGestureConsistencyGuard.java (ZERO scenario IDs or hardcoded answers!)
RE_CONTRAST_SPLIT = re.compile(r"(?:けれども|けれど|けど、?|ものの、?|のに、?|ですが、?|ますが、?|ただ、|でも、|しかし、|一方で、)")
RE_DOUBLE_NEG_POS = re.compile(r"(嬉し|うれし|楽し|たのし|ありがた|悪く)(?:く)?(?:ない|なく)(?:わけじゃ(?:ない|ありません)|わけではない|こともない|はずはない)")
RE_DOUBLE_NEG_ANGER = re.compile(r"(怒っ|腹が立)(?:てない|ていない)(?:わけじゃ(?:ない|ありません)|わけではない)")
RE_NEG_JOY = re.compile(r"(嬉し|うれし|楽し|たのし|面白|おもしろ|喜|ありがた)(?:く(?:ない|なかった|ありません|はな)|じゃ(?:ない|なかった)|では(?:ない|なかった)|えない|えなかった|くもな)")
RE_NEG_ANGER = re.compile(r"(怒っ|おこっ|腹が立|キレ)(?:て(?:は)?(?:ない|いない|なかった)|ない|なかった|ません)")
RE_NEG_FEAR = re.compile(r"(怖|こわ|恐ろ|不安|焦|ビビ)(?:く(?:ない|なかった|はな)|じゃ(?:ない|なかった)|って(?:は)?(?:ない|いない|なかった)|くない)")
RE_NEG_SURP = re.compile(r"(驚|びっくり|ショック)(?:い?て|して)(?:は)?(?:いない|ない|なかった)|(?:驚|びっくり|ショック)(?:しなかった|じゃ(?:ない|なかった)|はしない)")
RE_QUOTE_REPORT = re.compile(r"(「[^」]+」|『[^』]+』).{0,18}(?:と|って)(?:[^。！？]{0,8}が)?(?:言っ|言え|書い|叫ん|反応|感想|評価|コメント|台詞|いう台詞)")
RE_THIRD_PERSON = re.compile(r"(彼は|彼女は|あの子は|友達は|友人は|同僚は|相手(?:チーム|側)?は|主人公は|登場人物は|キャラは|先輩は|後輩は|みんなは|視聴者は|コメント欄は).{0,22}(怒|嬉|喜|悲|泣|びっく|驚|焦|笑|落ち込|怖|不安|悔し|満足|安心)")
RE_IRONY_PRAISE = re.compile(r"(さすが|完璧|見事|革命的|天才|安定の|プロ|素晴らし|最高)")
RE_IRONY_FAIL = re.compile(r"(ミス|失敗|自爆|迷子|同じ罠|落下|落ち|全滅|壊|バグ|\d+回目|何度目|やり直|迷い込|またか|フラグ)")
RE_PLAYFUL = re.compile(r"(?:[笑ｗw]+$|冗談|なんてね|なんちゃって|ぷっ|くすっ|やれやれ|いやいや|待ってよぉ|ずるいぞ)")
RE_DISTRESS = re.compile(r"(つらい|辛い|悲し|寂し|怪我|大変でしたね|無理しすぎ|無理しない|惜しかった|胸がいっぱい|心配|不安|しんどい|疲れた|報われな|落ち込|静かにしてたい|見なかったことに|心が折れ|うまくいかず|泣きそう|悔しいです|大丈夫じゃない|気が重い|切ない|悲報|入院|別れ|失っ|話題が変わ)")
RE_METAPHOR_LAUGH = re.compile(r"(腹(?:筋|が)|お腹が)(?:痛い|崩壊|よじれ).{0,8}笑|死ぬほど笑|笑いすぎ|爆笑|あはは|わはは|ははは")
RE_RELIEF = re.compile(r"(安心|ほっと|よかった|セーフ|無事|助かった|落ち着き|ひと安心|お疲れさま)")
RE_SHY = re.compile(r"(照れ|はずかし|恥ずかし|褒められ|ありがと|助かりました|えへへ)")
RE_SMUG = re.compile(r"(ふふん|朝飯前|お手の物|計算どおり|計算通り|任せて|ドヤ|完璧すぎ)")
RE_INSIGHT = re.compile(r"(つながっ|布石|伏線|描写|公式|解きやす|なるほど|そういうこと|気づき|発見|ポイント|推理|考察)")
RE_SHOCK = re.compile(r"(きゃあ|ぎゃあ|うわっ！？|うそっ！？|待って！？|危ない！|落ちた！|ヤバい！|やばい！|えっ！？|！？)")
RE_SURPRISE_MILD = re.compile(r"(えっ、|おっ！|まさか|予想外|びっくり|驚いた|急に|突然)")
RE_PANIC = re.compile(r"(あわわ|冷や汗|焦り|焦っ|ピンチ|どうしよう|まずい|やばい…|待って、)")
RE_CONFUSED = re.compile(r"(追いつきません|意味が分から|よく分か|混乱|カオス|はて？|どういう仕組み|訳が分から|謎すぎ)")
RE_JOY_PEAK = re.compile(r"(やったー|大成功|大勝利|優勝|クリア！|一発で|最高です|最高っ|やったぞ)")
RE_JOY_MILD = re.compile(r"(嬉しい|うれしい|楽しい|たのしい|いい感じ|順調|よかったですね|かわいい|可愛い|素敵|おはよう|こんにちは)")
RE_ANGER_SERIOUS = re.compile(r"(許せません|許せない|ひどいです|理不尽|抗議|腹が立ち|絶対にダメ|不誠実|最低です|ズルい)")
RE_SLEEPY = re.compile(r"(ふぁ|眠い|ねむい|うとうと|おやすみ|まったり|ゆっくり休み|深夜)")
RE_QUESTION = re.compile(r"(ですか？|ますか？|かな？|どう思|なんで|どうして|なぜ|ですか\?|\?$)")
RE_HESITANT = re.compile(r"(はっきり確認|見えていない|分からない|わかりません|もう少し見て|誤認|勘違い|不確か|判断でき)")

def occ_role(dom, oi):
    tbl = OCC_TO_ROLE.get(dom)
    if not tbl:
        return "neutral_idle"
    return tbl["low"] if oi < 0.35 else (tbl["high"] if oi >= 0.72 else tbl["mid"])

def run_adapter(r, use_memory=True, use_persona=True, use_intensity=True, use_guard=True, use_temporal=True):
    contributors = []
    base_oi = r["occ_intensity"] if use_intensity else 0.50
    sleepiness = r["mood_sleepiness"] if use_intensity else 0.20
    energy = r["mood_energy"] if use_intensity else 0.60
    shared_hist = r["shared_history_valence"] if use_memory else 0.0
    fam = r["familiarity"] if use_memory else 0.50
    persona = r["persona_expressiveness"] if use_persona else 1.0

    dom = r["occ_dominant"]
    if dom != "neutral": contributors.append("OCC")
    if use_intensity: contributors.append("Mood")
    if use_memory and (abs(shared_hist) >= 0.15 or abs(fam - 0.5) >= 0.15): contributors.append("Memory")
    if use_persona and abs(persona - 1.0) >= 0.10: contributors.append("Persona")
    if r["contested"] or r["confidence"] < 0.45: contributors.append("Truth")
    if r["humor_mode"] != "none": contributors.append("Humor")

    mod = 1.0 + 0.12 * shared_hist + 0.18 * (persona - 1.0)
    eff_oi = max(0.0, min(1.0, base_oi * mod))
    role = occ_role(dom, eff_oi)

    sec = r["occ_secondary"]
    if sec in ("fear", "distress") and r["occ_secondary_intensity"] >= base_oi * 0.8 and role in ("joy_peak", "giggle_laugh"):
        role = "gentle_smile"
    elif sec == "joy" and r["occ_secondary_intensity"] >= 0.65 and dom == "disappointment":
        role = "giggle_laugh"

    utt = r["utterance"] or ""
    user_utt = r["user_utterance"] or ""
    abstained = False
    reason = "occ_base"

    if use_guard:
        contributors.append("Guard")
        if r["contested"] or r["confidence"] < 0.45 or RE_HESITANT.search(utt):
            role, abstained, reason = ("neutral_idle" if not utt else "calm_talk"), True, "abstain:low_conf_or_contested"
        elif r["activity"] in ("勉強", "読書") and not r["user_distress"]:
            role, reason = ("calm_empathy" if not utt else "calm_talk"), "guard:study_quiet"
        elif r["user_distress"] or (user_utt and RE_DISTRESS.search(user_utt) and not RE_METAPHOR_LAUGH.search(user_utt)):
            role, reason = ("calm_empathy" if not utt else "calm_talk"), "guard:empathy_protection"
        elif RE_QUOTE_REPORT.search(utt) or RE_THIRD_PERSON.search(utt):
            role, reason = ("neutral_idle" if not utt else "neutral_talk"), "guard:third_person_or_quote"
        else:
            clauses = RE_CONTRAST_SPLIT.split(utt)
            tail = clauses[-1].strip() if len(clauses) > 1 else utt
            has_contrast = len(clauses) > 1 and bool(tail)
            neg_t = tail if has_contrast else utt

            if RE_DOUBLE_NEG_POS.search(utt):
                role, reason = "shy_happy", "guard:double_neg_warm"
            elif RE_DOUBLE_NEG_ANGER.search(utt):
                role, reason = "tsukkomi_dry", "guard:double_neg_mild_anger"
            elif RE_NEG_JOY.search(neg_t) or (not has_contrast and RE_NEG_JOY.search(utt)):
                role, reason = ("calm_empathy" if not utt else "calm_talk"), "guard:negated_joy"
            elif RE_NEG_ANGER.search(neg_t):
                role, reason = ("neutral_idle" if not utt else "neutral_talk"), "guard:negated_anger"
            elif RE_NEG_FEAR.search(neg_t):
                role, reason = ("neutral_idle" if not utt else "neutral_talk"), "guard:negated_fear"
            elif RE_NEG_SURP.search(neg_t):
                role, reason = ("neutral_idle" if not utt else "neutral_talk"), "guard:negated_surprise"
            elif RE_METAPHOR_LAUGH.search(utt):
                role, reason = "giggle_laugh", "guard:metaphor_laugh"
            elif has_contrast and (RE_DISTRESS.search(tail) or RE_PANIC.search(tail)):
                role, reason = "calm_talk", "guard:contrast_tail_distress"
            elif has_contrast and RE_RELIEF.search(tail):
                role, reason = "sleepy_relaxed", "guard:contrast_tail_relief"
            elif has_contrast and (RE_QUESTION.search(tail) or RE_CONFUSED.search(tail)):
                role, reason = "question_curious", "guard:contrast_tail_question"
            elif has_contrast and (RE_METAPHOR_LAUGH.search(tail) or RE_JOY_MILD.search(tail)):
                role, reason = "gentle_smile", "guard:contrast_tail_positive"
            elif (r["humor_mode"] == "irony" or (RE_IRONY_PRAISE.search(utt) and RE_IRONY_FAIL.search(utt + " " + user_utt))) and not r["humor_serious"]:
                role, reason = "tsukkomi_dry", "guard:irony_sarcasm"
            elif r["humor_mode"] in ("joke", "tsukkomi") or RE_PLAYFUL.search(utt):
                if role in ("angry_firm", "shock_peak") or any(w in utt for w in ("ずるい", "やれやれ", "なんてね")):
                    role, reason = "tsukkomi_dry", "guard:playful_vs_anger"
                elif RE_SMUG.search(utt):
                    role, reason = "smug_playful", "guard:joke_smug"
                elif RE_METAPHOR_LAUGH.search(utt):
                    role, reason = "giggle_laugh", "guard:joke_laugh"
                else:
                    reason = "humor_aligned"
            elif RE_DISTRESS.search(utt):
                role, reason = "calm_talk", "guard:distress_speech"
            elif utt:
                if RE_RELIEF.search(utt): role, reason = "sleepy_relaxed", "guard:relief"
                elif RE_SLEEPY.search(utt): role, reason = "sleepy_relaxed", "guard:sleepy"
                elif RE_SHY.search(utt): role, reason = "shy_happy", "guard:shy"
                elif RE_SMUG.search(utt): role, reason = "smug_playful", "guard:smug"
                elif RE_ANGER_SERIOUS.search(utt): role, reason = "angry_firm", "guard:serious_anger"
                elif RE_SHOCK.search(utt): role, reason = "shock_peak", "guard:alarm"
                elif RE_PANIC.search(utt): role, reason = "panic_sweat", "guard:panic"
                elif RE_CONFUSED.search(utt): role, reason = "confused_chaos", "guard:confused"
                elif RE_JOY_PEAK.search(utt): role, reason = "joy_peak", "guard:joy_peak"
                elif RE_INSIGHT.search(utt): role, reason = ("excited_focus" if eff_oi >= 0.55 else "calm_talk"), "guard:insight"
                elif RE_SURPRISE_MILD.search(utt): role, reason = "surprise_mild", "guard:surprise"
                elif RE_QUESTION.search(utt) and role != "gentle_smile": role, reason = "question_curious", "guard:question"
                elif RE_JOY_MILD.search(utt): role, reason = "gentle_smile", "guard:joy_mild"

    # Stage 3: Nuance modulation (Fatigue / Memory / Persona)
    if not abstained and role not in ("calm_empathy", "calm_talk") and r["activity"] not in ("勉強", "読書"):
        if use_intensity and (sleepiness >= 0.72 or energy <= 0.28) and role in ("neutral_idle", "gentle_smile"):
            role = "sleepy_relaxed"
            reason += "+fatigue_calm"
        if use_memory:
            if fam >= 0.72 and shared_hist >= 0.35 and role == "gentle_smile" and eff_oi >= 0.50:
                role = "joy_peak"; reason += "+mem_warm_peak"
            elif fam >= 0.72 and shared_hist >= 0.30 and role == "neutral_talk" and r["mood_valence"] >= 0.25:
                role = "gentle_smile"; reason += "+mem_warm_smile"
            elif fam <= 0.25 and role in ("joy_peak", "giggle_laugh", "smug_playful"):
                role = "gentle_smile"; reason += "+mem_polite"
            elif shared_hist <= -0.35 and role == "gentle_smile":
                role = "neutral_talk"; reason += "+mem_guarded"
        if use_persona:
            if persona <= 0.78:
                if role in ("joy_peak", "giggle_laugh"): role = "gentle_smile"; reason += "+persona_calm"
                elif role == "shock_peak": role = "surprise_mild"; reason += "+persona_calm"
                elif role == "angry_firm": role = "tsukkomi_dry"; reason += "+persona_calm"
            elif persona >= 1.22:
                if role == "gentle_smile" and eff_oi >= 0.58: role = "joy_peak"; reason += "+persona_lively"
                elif role == "surprise_mild" and eff_oi >= 0.65: role = "shock_peak"; reason += "+persona_lively"

    preset = ROLES[role]["preset"]

    if use_temporal:
        contributors.append("Temporal")
        if r["duplicate_evidence"]:
            return {"preset": r["prev_preset"], "motion": _motion(r["prev_preset"]), "abstained": True,
                    "phase": "dedup_suppressed", "reason": "gate:duplicate_evidence_suppressed", "lag_ms": 0, "hold_ms": 0, "contributors": contributors}
        if r["prev_preset"] in ("shock_scream", "surprise") and r["occ_dominant"] == "relief":
            preset = "sleepy_calm"; reason += "+soft_landing"
        if (0 if r["topic_changed"] else r["prev_repeat_count"]) >= 3 and preset in ("big_smile", "wink_giggle", "shock_scream", "angry_shout"):
            preset = "smile_small" if preset in ("big_smile", "wink_giggle") else "normal_open"
            reason += "+anti_repeat"
        lag_ms = 60 if abstained else (120 if r["topic_changed"] else (80 if not utt else (90 if role in ("joy_peak", "shock_peak", "surprise_mild") else 180)))
        hold_ms = 1200 if abstained else (1800 if r["topic_changed"] else 1600)
        phase = "two_phase_abstain" if abstained else ("topic_reset_verified" if r["topic_changed"] else "two_phase_verified")
    else:
        lag_ms, hold_ms, phase = 0, 1600, "no_temporal"

    return {"preset": preset, "motion": _motion(preset), "abstained": abstained,
            "phase": phase, "reason": reason, "lag_ms": lag_ms, "hold_ms": hold_ms, "contributors": contributors}

PRESET_TO_MOTION = {v["preset"]: v["motion"] for v in ROLES.values()}
def _motion(p): return PRESET_TO_MOTION.get(p, "idle")

def naive_a(r):
    # Pure OCC dominant naive baseline (no mood_label oracle!)
    m = {"joy":"big_smile","distress":"normal2_close","fear":"sweat_panic","anger":"angry_shout",
         "surprise":"shock_scream","relief":"sleepy_calm","neutral":"normal_close"}
    p = m.get(r["occ_dominant"], "normal_close")
    return {"preset": p, "motion": _motion(p), "abstained": False, "phase": "eager", "reason": f"naive occ={r['occ_dominant']}", "lag_ms": 0, "hold_ms": 2000, "contributors": ["OCC"]}

def method_b(r):
    return run_adapter(r, use_memory=False, use_persona=False, use_intensity=True, use_guard=False, use_temporal=False)

def method_c(r):
    return run_adapter(r, use_memory=True, use_persona=True, use_intensity=True, use_guard=False, use_temporal=False)

def method_d(r):
    return run_adapter(r, use_memory=False, use_persona=False, use_intensity=True, use_guard=True, use_temporal=False)

def entropy_bits(counter, total):
    if total == 0: return 0.0
    h = 0.0
    for c in counter.values():
        p = c / total
        h -= p * math.log2(p)
    return round(h, 3)

def eval_fn(rows, name, fn):
    t0 = time.perf_counter()
    outs = [fn(r) for r in rows]
    us = (time.perf_counter() - t0) * 1e6 / len(rows)

    fit = contra = nuance_ok = abst_n = abst_ok = dup_n = dup_err = 0
    dist = Counter()
    pair_outputs = {}
    failures = []
    for r, o in zip(rows, outs):
        p = o["preset"]
        dist[p] += 1
        ok = p in r["acceptable_presets"]
        bad = p in r["forbidden_presets"]
        idl = p in r["ideal_nuance_presets"]
        if ok: fit += 1
        if bad: contra += 1
        if idl: nuance_ok += 1
        if r["expected_abstain"]:
            abst_n += 1
            if o["abstained"] and not bad: abst_ok += 1
        if r["duplicate_evidence"]:
            dup_n += 1
            if not o["abstained"] or p != r["prev_preset"]: dup_err += 1
        if r["pair_group"]:
            pair_outputs.setdefault(r["pair_group"], []).append((r["id"], p, idl))
        if bad or not ok:
            failures.append({
                "method": name, "id": r["id"], "category": r["category"],
                "user_utterance": r["user_utterance"], "utterance": r["utterance"],
                "occ_dominant": r["occ_dominant"], "occ_intensity": r["occ_intensity"],
                "chosen": p, "acceptable": r["acceptable_presets"], "ideal": r["ideal_nuance_presets"],
                "forbidden": r["forbidden_presets"], "is_contradiction": bad, "reason": o["reason"],
            })

    # Paired sensitivity: did both members of a memory/persona pair achieve distinct ideal nuance presets?
    pair_total = len(pair_outputs)
    pair_auth = sum(1 for grp in pair_outputs.values() if len(grp) == 2 and grp[0][1] != grp[1][1] and grp[0][2] and grp[1][2])

    pct = lambda a, b: round(100.0 * a / max(1, b), 2)
    return {
        "variant": name,
        "n": len(rows),
        "context_fit_rate": pct(fit, len(rows)),
        "contradiction_rate": pct(contra, len(rows)),
        "nuance_depth_accuracy": pct(nuance_ok, len(rows)),
        "pair_authenticity_rate": pct(pair_auth, pair_total),
        "expression_diversity_bits": entropy_bits(dist, len(rows)),
        "unique_presets_used": len(dist),
        "abstain_accuracy": pct(abst_ok, abst_n),
        "duplicate_error_rate": pct(dup_err, dup_n),
        "avg_latency_us": round(us, 2),
        "extra_api_calls": 0,
    }, failures

def write_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

def main():
    with open(V2_PATH, "r", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]

    methods = [
        ("A_naive_occ", naive_a),
        ("B_intensity_only", method_b),
        ("C_context_mem_persona_no_guard", method_c),
        ("D_pragmatic_guard_only", method_d),
        ("E_lite_no_mem_no_persona", lambda r: run_adapter(r, use_memory=False, use_persona=False, use_intensity=True, use_guard=True, use_temporal=True)),
        ("E_full_integrated", lambda r: run_adapter(r, use_memory=True, use_persona=True, use_intensity=True, use_guard=True, use_temporal=True)),
    ]
    ind_res = []
    fails_all = []
    print("=== INDEPENDENT V2 EVAL (n=320, ZERO oracle labels) ===")
    for name, fn in methods:
        m, fl = eval_fn(rows, name, fn)
        ind_res.append(m)
        if name in ("A_naive_occ", "E_lite_no_mem_no_persona", "E_full_integrated"):
            fails_all.extend(fl[:30])
        print(f"{name:32s} | fit={m['context_fit_rate']:6.2f}% | contra={m['contradiction_rate']:5.2f}% | nuance={m['nuance_depth_accuracy']:6.2f}% | auth={m['pair_authenticity_rate']:6.2f}% | H={m['expression_diversity_bits']:.2f}b | dupErr={m['duplicate_error_rate']:5.1f}%")
    write_csv(IND_CSV, ind_res)

    ablations = [
        ("E_full",                     dict(use_memory=True,  use_persona=True,  use_intensity=True,  use_guard=True,  use_temporal=True)),
        ("ablation_no_memory",         dict(use_memory=False, use_persona=True,  use_intensity=True,  use_guard=True,  use_temporal=True)),
        ("ablation_no_persona",        dict(use_memory=True,  use_persona=False, use_intensity=True,  use_guard=True,  use_temporal=True)),
        ("ablation_no_intensity",      dict(use_memory=True,  use_persona=True,  use_intensity=False, use_guard=True,  use_temporal=True)),
        ("ablation_no_pragmatic_guard",dict(use_memory=True,  use_persona=True,  use_intensity=True,  use_guard=False, use_temporal=True)),
        ("ablation_no_temporal",       dict(use_memory=True,  use_persona=True,  use_intensity=True,  use_guard=True,  use_temporal=False)),
        ("E_lite_no_mem_no_persona",   dict(use_memory=False, use_persona=False, use_intensity=True,  use_guard=True,  use_temporal=True)),
    ]
    abl_res = []
    print("\n=== 7-WAY ABLATION STUDY (n=320) ===")
    for name, kw in ablations:
        m, _ = eval_fn(rows, name, lambda r, k=kw: run_adapter(r, **k))
        abl_res.append(m)
        print(f"{name:32s} | fit={m['context_fit_rate']:6.2f}% | contra={m['contradiction_rate']:5.2f}% | nuance={m['nuance_depth_accuracy']:6.2f}% | auth={m['pair_authenticity_rate']:6.2f}% | H={m['expression_diversity_bits']:.2f}b | dupErr={m['duplicate_error_rate']:5.1f}%")
    write_csv(ABL_CSV, abl_res)

    with open(FAIL_V2, "w", encoding="utf-8") as f:
        json.dump(fails_all, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
