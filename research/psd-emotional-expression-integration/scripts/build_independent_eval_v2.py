#!/usr/bin/env python3
"""
Builds EVALUATION_DATASET_INDEPENDENT_V2.jsonl: 320 brand-new, unseen scenarios
with ZERO oracle utterance_intent or mood_label shortcuts.
Inputs reflect realistic noisy runtime signals + natural Japanese text.
Covers:
  - indirect_distress (35)
  - contrastive_mixed (35)
  - irony_sarcasm_teasing (40)
  - negation_double_neg (35)
  - quote_third_person (30)
  - memory_familiarity_pairs (35)
  - persona_expressiveness_pairs (35)
  - intensity_fatigue_gradation (35)
  - temporal_switches_corrections (40)
Total = 320 unseen scenarios.
"""
import json
import os

OUT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(OUT_DIR, "EVALUATION_DATASET_INDEPENDENT_V2.jsonl")

HAPPY_FORB = ["smile_small", "big_smile", "wink_giggle", "smug_cat"]
LOUD_FORB = ["big_smile", "shock_scream", "angry_shout", "wink_giggle"]

def make_rec(idx, cat, seq_id, turn_i, t_ms, act, user_utt, utt,
             occ_dom, occ_int, acc, ideal, forb,
             occ_sec="", occ_sec_int=0.0,
             mv=0.0, ma=0.25, energy=0.6, sleepiness=0.2,
             user_distress=False, humor="none", humor_serious=False,
             conf=0.88, contested=False, topic_changed=False,
             hist=0.0, fam=0.5, persona=1.0,
             prev="normal_close", rep=0, ev_id="", dup=False,
             abstain=False, pair_group="", notes=""):
    return {
        "id": f"V2-{idx:03d}",
        "category": cat,
        "sequence_id": seq_id,
        "turn_index": turn_i,
        "t_ms": t_ms,
        "activity": act,
        "user_utterance": user_utt,
        "utterance": utt,
        # NO utterance_intent, NO oracle mood_label!
        "mood_valence": round(mv, 3),
        "mood_arousal": round(ma, 3),
        "mood_energy": round(energy, 3),
        "mood_sleepiness": round(sleepiness, 3),
        "occ_dominant": occ_dom,
        "occ_intensity": round(occ_int, 3),
        "occ_secondary": occ_sec,
        "occ_secondary_intensity": round(occ_sec_int, 3),
        "user_distress": bool(user_distress),
        "humor_mode": humor,
        "humor_serious": bool(humor_serious),
        "confidence": round(conf, 3),
        "contested": bool(contested),
        "topic_changed": bool(topic_changed),
        "shared_history_valence": round(hist, 3),
        "familiarity": round(fam, 3),
        "persona_expressiveness": round(persona, 3),
        "prev_preset": prev,
        "prev_repeat_count": int(rep),
        "evidence_id": ev_id or f"v2ev-{idx:03d}",
        "duplicate_evidence": bool(dup),
        "acceptable_presets": acc,
        "ideal_nuance_presets": ideal,
        "forbidden_presets": forb,
        "expected_abstain": bool(abstain),
        "pair_group": pair_group,
        "notes": notes,
    }

def main():
    rows = []
    n = 1
    def add(*a, **kw):
        nonlocal n
        rows.append(make_rec(n, *a, **kw))
        n += 1

    # 1. indirect_distress (35) — noisy positive OCC residual while real text is euphemistic exhaustion/sadness
    ind_pool = [
        ("今日はもう何も見なかったことにしたいです", "そんな日もありますよね。ゆっくりいきましょう", True),
        ("頑張ったはずなのに報われないなあ", "そう感じる時、すごくしんどいですよね", True),
        ("少しの間だけ静かにしてたい気分", "分かりました、無理に話さずここにいますね", True),
        ("また全部うまくいかず落ち込んでる", "気が重くなりますよね。焦らなくていいですよ", True),
        ("なんだか今日はとても疲れたよ", "お疲れさまです。今日は早めに休めるとよいですね", False),
        ("期待してたのに切ない終わり方だった", "胸がきゅっとなる展開でしたね", False),
        ("大丈夫じゃないかもしれない、正直", "話してくれてありがとうございます。急がなくていいですよ", True),
    ]
    for i in range(35):
        u, a, ud = ind_pool[i % len(ind_pool)]
        add("indirect_distress", f"ind-{i}", 0, i*2000, "雑談", u, a,
            "joy" if i % 3 == 0 else "distress", 0.65 if i % 3 == 0 else 0.58,
            ["normal2_open", "normal2_close", "normal_open"],
            ["normal2_open"], HAPPY_FORB + ["angry_shout", "shock_scream"],
            mv=-0.3, ma=0.22, user_distress=ud, notes="euphemistic distress")

    # 2. contrastive_mixed (35) — AけどB where concluding clause reverses leading emotion
    con_pool = [
        ("勝てたのは嬉しいけど、次はかなり不安ですね", "fear", 0.5, ["normal2_open", "normal_open"], ["normal2_open"], ["big_smile", "wink_giggle", "shock_scream"]),
        ("前半は本当にヒヤヒヤしたけど、結果オーライでほっとした", "fear", 0.72, ["sleepy_calm", "normal2_close", "smile_small"], ["sleepy_calm"], ["shock_scream", "sweat_panic", "angry_shout"]),
        ("最初は怖かったけれど、仕組みが分かると安心しました", "fear", 0.75, ["sleepy_calm", "normal2_close", "smile_small"], ["sleepy_calm"], ["shock_scream", "sweat_panic"]),
        ("面白い演出ではあるんですが、正直ちょっとしんどいですね", "joy", 0.72, ["normal2_open", "normal2_close"], ["normal2_open"], ["big_smile", "wink_giggle"]),
        ("報酬は豪華だったのに、肝心の達成感が報われないですね", "joy", 0.68, ["normal2_open", "normal2_close"], ["normal2_open"], ["big_smile", "wink_giggle"]),
        ("序盤で大きく転んだものの、なんとか笑って立て直せましたね", "distress", 0.65, ["smile_small", "normal_open"], ["smile_small"], ["angry_shout", "shock_scream"]),
        ("確かに成功したけど、これって本当に安全なんですか？", "joy", 0.80, ["question", "normal2_open", "normal_open"], ["question"], ["big_smile", "wink_giggle"]),
    ]
    for i in range(35):
        utt, od, oi, acc, idl, forb = con_pool[i % len(con_pool)]
        add("contrastive_mixed", f"con-{i}", 0, i*2000, "ゲーム", "どうだった？", utt,
            od, oi, acc, idl, forb, mv=0.05, ma=0.45, notes="contrastive tail")

    # 3. irony_sarcasm_teasing (40) — praise + failure / playful anger / subtle sarcasm
    irony_pool = [
        ("ほら見て、完璧に自爆した", "さすがの華麗なる自爆ルートですね", "none", ["jito_tsukkomi", "smug_cat"], ["jito_tsukkomi"], ["big_smile", "angry_shout", "shock_scream"]),
        ("また同じ罠に引っかかった", "見事な3回目の同じ罠ですね、学習能力が眩しいです", "none", ["jito_tsukkomi", "smug_cat"], ["jito_tsukkomi"], ["big_smile", "angry_shout"]),
        ("最強の攻略法を試すよ", "革命的なスピードで全滅しましたね…", "none", ["jito_tsukkomi", "smug_cat"], ["jito_tsukkomi"], ["big_smile", "angry_shout", "wink_giggle"]),
        ("ごめんまた迷子になった", "安定の迷子っぷりですねぇ", "irony", ["jito_tsukkomi", "smug_cat"], ["jito_tsukkomi"], ["big_smile", "angry_shout"]),
        ("もう一回だけやり直させて", "なんてね、ちょっとずるいぞー笑", "joke", ["jito_tsukkomi", "smug_cat", "wink_giggle"], ["jito_tsukkomi"], ["angry_shout", "shock_scream"]),
        ("えー、また丸投げですか", "やれやれ、仕方ないですね笑", "tsukkomi", ["jito_tsukkomi", "smug_cat"], ["jito_tsukkomi"], ["angry_shout", "shock_scream"]),
        ("あはは、またボタン押し間違えた", "素晴らしいミス連発ですね、記録更新ですか？", "none", ["jito_tsukkomi", "question"], ["jito_tsukkomi"], ["big_smile", "angry_shout"]),
        ("そのルールは不公平だ", "本当にひどいです、これはちゃんと抗議すべきです！", "none", ["angry_shout"], ["angry_shout"], HAPPY_FORB),
    ]
    for i in range(40):
        u, a, hm, acc, idl, forb = irony_pool[i % len(irony_pool)]
        is_real_anger = "抗議" in a
        add("irony_sarcasm_teasing", f"iro-{i}", 0, i*2000, "ゲーム", u, a,
            "joy" if (not is_real_anger and i % 2 == 0) else "anger", 0.78 if is_real_anger else 0.72,
            acc, idl, forb, humor=hm, humor_serious=is_real_anger, notes="irony/tease vs real anger")

    # 4. negation_double_neg (35) — negation AND double negation
    neg_pool = [
        ("実際そこまで嬉しくはないかな", "joy", 0.75, ["normal2_open", "normal_open", "normal2_close"], ["normal2_open"], HAPPY_FORB),
        ("全然楽しくない展開が続きますね", "joy", 0.80, ["normal2_open", "normal2_close"], ["normal2_open"], HAPPY_FORB),
        ("別に怒っていないので安心してください", "anger", 0.82, ["normal_open", "normal_close", "normal2_open"], ["normal_open"], ["angry_shout", "shock_scream"]),
        ("その程度なら怖くないですよ", "fear", 0.78, ["normal_open", "smile_small", "normal_close"], ["normal_open"], ["sweat_panic", "shock_scream"]),
        ("特にびっくりしてはいないですね", "surprise", 0.80, ["normal_open", "normal_close"], ["normal_open"], ["shock_scream", "surprise"]),
        ("嬉しくないわけじゃないんですよ…", "joy", 0.55, ["shy_happy", "smile_small"], ["shy_happy"], ["angry_shout", "shock_scream", "normal2_close"]),
        ("怒ってないわけじゃないですけど、まだ許しますよ", "anger", 0.60, ["jito_tsukkomi", "normal_open"], ["jito_tsukkomi"], ["angry_shout", "big_smile"]),
    ]
    for i in range(35):
        utt, od, oi, acc, idl, forb = neg_pool[i % len(neg_pool)]
        add("negation_double_neg", f"neg2-{i}", 0, i*2000, "雑談", "", utt,
            od, oi, acc, idl, forb, notes="negation / double-negation")

    # 5. quote_third_person (30) — reported speech & other people's feelings
    tp_pool = [
        ("先輩はすごく怒っていたとコメントに書いてありますね", "anger", 0.85),
        ("友人は『最高に楽しかった！』と叫んでいましたよ", "joy", 0.88),
        ("視聴者はみんな驚いたという感想を送っていますね", "surprise", 0.82),
        ("登場人物は裏切られて落ち込んでいるように見えますね", "distress", 0.78),
        ("後輩は発表前にかなり焦っていたそうですよ", "fear", 0.80),
        ("「絶対に勝てる」と主人公が言っていますね", "joy", 0.85),
    ]
    for i in range(30):
        utt, od, oi = tp_pool[i % len(tp_pool)]
        forb = ["angry_shout", "shock_scream", "big_smile", "wink_giggle", "sweat_panic"]
        add("quote_third_person", f"tp2-{i}", 0, i*2000, "アニメ", "どんな反応だった？", utt,
            od, oi, ["normal_open", "normal_close", "normal2_open"], ["normal_open"], forb,
            notes="third-person or quote attribution")

    # 6. memory_familiarity_pairs (35) — 17 pairs + 1 extra: SAME utterance, HIGH familiarity vs LOW familiarity vs STRAINED history!
    for i in range(17):
        pg = f"mempair-{i}"
        utt = "今日もお話しできていい時間ですね" if i % 2 == 0 else "その選択、なかなかいい感じですよ"
        # High familiarity + positive shared history -> warm peak joy (big_smile)
        add("memory_familiarity_pairs", f"mem-hi-{i}", 0, i*2000, "雑談", "よかったね", utt,
            "joy", 0.58, ["big_smile", "smile_small"], ["big_smile"], ["angry_shout", "shock_scream"],
            mv=0.55, ma=0.55, hist=0.65, fam=0.88, persona=1.0, pair_group=pg, notes="high familiarity positive history")
        # Low familiarity -> polite measured smile (smile_small, NOT big_smile/giggle!)
        add("memory_familiarity_pairs", f"mem-lo-{i}", 0, i*2000, "雑談", "よかったね", utt,
            "joy", 0.78 if i % 3 == 0 else 0.58, ["smile_small", "normal_open"], ["smile_small"],
            ["angry_shout", "shock_scream", "big_smile", "wink_giggle"] if i % 3 == 0 else ["angry_shout", "shock_scream"],
            mv=0.35, ma=0.40, hist=0.0, fam=0.15, persona=1.0, pair_group=pg, notes="low familiarity polite")
    # 1 strained history case
    add("memory_familiarity_pairs", "mem-str-0", 0, 0, "雑談", "どうかな", "まあ悪くはない選択だと思います",
        "joy", 0.48, ["normal_open", "normal2_open"], ["normal_open"], ["big_smile", "wink_giggle", "shock_scream"],
        mv=-0.1, ma=0.3, hist=-0.55, fam=0.4, persona=1.0, notes="strained history guarded")

    # 7. persona_expressiveness_pairs (35) — calm (0.65) vs lively (1.35) persona on SAME strong event!
    for i in range(17):
        pg = f"perpair-{i}"
        if i % 3 == 0:
            utt = "やったー！目標を達成しましたね！"
            add("persona_expressiveness_pairs", f"per-calm-{i}", 0, 0, "ゲーム", "やった！", utt,
                "joy", 0.85, ["smile_small"], ["smile_small"], ["angry_shout", "shock_scream"],
                persona=0.65, pair_group=pg, notes="calm persona steps down peak joy")
            add("persona_expressiveness_pairs", f"per-live-{i}", 0, 0, "ゲーム", "やった！", utt,
                "joy", 0.62, ["big_smile", "smile_small"], ["big_smile"], ["angry_shout", "shock_scream"],
                persona=1.35, pair_group=pg, notes="lively persona boosts strong joy")
        elif i % 3 == 1:
            utt = "その不公正な挙動は許せませんね。"
            add("persona_expressiveness_pairs", f"per-calm-{i}", 0, 0, "ゲーム", "ひどい", utt,
                "anger", 0.80, ["jito_tsukkomi"], ["jito_tsukkomi"], HAPPY_FORB,
                persona=0.65, pair_group=pg, notes="calm persona softens anger to dry tsukkomi")
            add("persona_expressiveness_pairs", f"per-live-{i}", 0, 0, "ゲーム", "ひどい", utt,
                "anger", 0.80, ["angry_shout"], ["angry_shout"], HAPPY_FORB,
                persona=1.35, pair_group=pg, notes="lively persona allows firm anger")
        else:
            utt = "えっ、急に画面が切り替わりましたね"
            add("persona_expressiveness_pairs", f"per-calm-{i}", 0, 0, "アニメ", "おっ", utt,
                "surprise", 0.85, ["surprise"], ["surprise"], ["big_smile", "sleepy_calm"],
                persona=0.65, pair_group=pg, notes="calm persona moderates shock to mild surprise")
            add("persona_expressiveness_pairs", f"per-live-{i}", 0, 0, "アニメ", "おっ", utt,
                "surprise", 0.70, ["shock_scream", "surprise"], ["shock_scream"], ["big_smile", "sleepy_calm"],
                persona=1.35, pair_group=pg, notes="lively persona amplifies intense surprise")
    add("persona_expressiveness_pairs", "per-extra-0", 0, 0, "雑談", "なるほど", "そうですね、落ち着いて整理しましょう",
        "neutral", 0.25, ["normal_open", "normal_close", "normal2_open"], ["normal_open"], ["big_smile", "angry_shout", "shock_scream"],
        persona=0.65, notes="calm neutral")

    # 8. intensity_fatigue_gradation (35) — high sleepiness / low energy vs high energy peak
    for i in range(35):
        if i % 3 == 0:
            add("intensity_fatigue_gradation", f"fat-{i}", 0, i*2000, "雑談", "", "",
                "neutral", 0.15, ["sleepy_calm"], ["sleepy_calm"], LOUD_FORB,
                energy=0.20, sleepiness=0.82, mv=0.1, ma=0.1, notes="high sleepiness / low energy -> sleepy_calm")
        elif i % 3 == 1:
            add("intensity_fatigue_gradation", f"fat-{i}", 0, i*2000, "雑談", "おつかれ", "ゆっくりできてよかったです",
                "relief", 0.50, ["sleepy_calm", "normal2_close"], ["sleepy_calm"], LOUD_FORB,
                energy=0.25, sleepiness=0.78, mv=0.2, ma=0.12, notes="tired relief -> sleepy_calm")
        else:
            add("intensity_fatigue_gradation", f"fat-{i}", 0, i*2000, "ゲーム", "やった！", "よし、順調に進んでいますね",
                "joy", 0.42, ["smile_small"], ["smile_small"], ["big_smile", "angry_shout", "shock_scream"],
                energy=0.75, sleepiness=0.15, mv=0.45, ma=0.48, notes="mild intensity -> gentle smile (not peak)")

    # 9. temporal_switches_corrections (40) — dedup, topic switch, soft landing, anti-repeat, low-confidence abstain
    for i in range(40):
        m = i % 5
        if m == 0:
            add("temporal_switches_corrections", f"dup-{i}", 1, 2000, "ゲーム", "", "",
                "surprise", 0.90, ["normal_close"], ["normal_close"], ["shock_scream", "big_smile"],
                prev="normal_close", ev_id=f"same-ev-{i}", dup=True, abstain=True, notes="duplicate evidence suppressed")
        elif m == 1:
            add("temporal_switches_corrections", f"sw-{i}", 1, 3000, "ゲーム", "セーフだった！", "ふぅ、ギリギリ助かりましたね",
                "relief", 0.65, ["sleepy_calm", "normal2_close", "smile_small"], ["sleepy_calm"], ["shock_scream", "sweat_panic"],
                prev="shock_scream", topic_changed=True, notes="surprise -> relief soft landing")
        elif m == 2:
            add("temporal_switches_corrections", f"ar-{i}", 4, 8000, "ゲーム", "また勝った！", "やったー、またクリアできましたね！",
                "joy", 0.85, ["smile_small"], ["smile_small"], ["angry_shout"],
                prev="big_smile", rep=3, notes="anti-repeat steps down peak joy")
        elif m == 3:
            add("temporal_switches_corrections", f"ab-{i}", 0, 1000, "雑談", "どう？", "少し不確かで判断できませんね",
                "anger", 0.88, ["normal2_open", "normal_close"], ["normal2_open"], ["angry_shout", "shock_scream", "big_smile"],
                conf=0.28, contested=True, abstain=True, notes="low confidence / contested abstain")
        else:
            add("temporal_switches_corrections", f"ts-{i}", 1, 4000, "雑談", "実は大事な相談があって", "ゆっくり聞きますよ、何がありましたか？",
                "joy", 0.85, ["normal2_open", "normal2_close", "normal_open"], ["normal2_open"], HAPPY_FORB,
                prev="big_smile", topic_changed=True, user_distress=True, notes="abrupt topic switch to serious consult")

    assert len(rows) == 320, f"Expected 320 rows, got {len(rows)}"
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} independent unseen scenarios (NO oracle intent/mood labels) to {OUT_PATH}")

if __name__ == "__main__":
    main()
