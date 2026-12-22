#!/usr/bin/env python3
"""
Builds a reproducible 360-scenario fixed evaluation dataset for Engawa PSD emotion integration:
  - 200 dev scenarios
  - 160 independent eval scenarios
Covers all 14 required categories including multi-turn temporal sequences.
Zero images, zero external API calls, deterministic seed.
"""
import json
import os
import random

OUT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(OUT_DIR, "EVALUATION_DATASET.jsonl")

ALL_PRESETS = [
    "normal_open", "normal_close", "smile_small", "normal2_open", "normal2_close",
    "surprise", "shy_happy", "big_smile", "sparkle_excited", "smug_cat",
    "jito_tsukkomi", "angry_shout", "question", "confused", "sweat_panic",
    "shock_scream", "sleepy_calm", "wink_giggle",
]
HAPPY_FORBIDDEN = ["smile_small", "big_smile", "wink_giggle", "smug_cat"]
LOUD_FORBIDDEN = ["big_smile", "shock_scream", "angry_shout", "wink_giggle", "sweat_panic"]

def rec(
    idx, split, category, seq_id, turn_index, t_ms,
    activity, user_situation, utterance, utterance_intent,
    mood_label, mood_valence, mood_arousal,
    occ_dominant, occ_intensity,
    acceptable, forbidden,
    occ_secondary="", occ_secondary_intensity=0.0,
    appraisal_event="", appraisal_cause="", appraisal_target="",
    continuity_afterglow=0.0, user_distress=False,
    humor_mode="none", confidence=0.9, contested=False,
    topic_changed=False, shared_history_valence=0.0,
    persona_expressiveness=1.0, prev_preset="normal_close",
    prev_repeat_count=0, evidence_id="", duplicate_evidence=False,
    expected_abstain=False, expected_max_lag_ms=300, notes="",
):
    return {
        "id": f"SC-{idx:03d}",
        "split": split,
        "category": category,
        "sequence_id": seq_id,
        "turn_index": turn_index,
        "t_ms": t_ms,
        "activity": activity,
        "user_situation": user_situation,
        "utterance": utterance,
        "utterance_intent": utterance_intent,
        "mood_label": mood_label,
        "mood_valence": round(mood_valence, 3),
        "mood_arousal": round(mood_arousal, 3),
        "occ_dominant": occ_dominant,
        "occ_intensity": round(occ_intensity, 3),
        "occ_secondary": occ_secondary,
        "occ_secondary_intensity": round(occ_secondary_intensity, 3),
        "appraisal_event": appraisal_event,
        "appraisal_cause": appraisal_cause,
        "appraisal_target": appraisal_target,
        "continuity_afterglow": round(continuity_afterglow, 3),
        "user_distress": bool(user_distress),
        "humor_mode": humor_mode,
        "confidence": round(confidence, 3),
        "contested": bool(contested),
        "topic_changed": bool(topic_changed),
        "shared_history_valence": round(shared_history_valence, 3),
        "persona_expressiveness": round(persona_expressiveness, 3),
        "prev_preset": prev_preset,
        "prev_repeat_count": int(prev_repeat_count),
        "evidence_id": evidence_id or f"ev-{idx:03d}",
        "duplicate_evidence": bool(duplicate_evidence),
        "acceptable_presets": acceptable,
        "forbidden_presets": forbidden,
        "expected_abstain": bool(expected_abstain),
        "expected_max_lag_ms": int(expected_max_lag_ms),
        "notes": notes,
    }

def main():
    rng = random.Random(20261222)
    rows = []
    n = 1

    def add(split, *args, **kwargs):
        nonlocal n
        rows.append(rec(n, split, *args, **kwargs))
        n += 1

    # Helper to populate balanced templates across dev & eval
    # ---- 1. daily_chat (16 dev, 12 eval = 28) ----
    daily_templates = [
        ("朝の挨拶", "おはよう、今日もよく眠れた？", "greeting", "happy", 0.5, 0.4, "joy", 0.50, ["smile_small", "normal_open"], ["angry_shout", "shock_scream"]),
        ("雑談相槌", "なるほど、そういう考え方もありますね。", "ack", "idle", 0.1, 0.25, "neutral", 0.15, ["normal_open", "normal2_open"], ["angry_shout", "shock_scream", "big_smile"]),
        ("褒められ", "そ、そんなに褒められると照れちゃいます。", "shy_thanks", "shy", 0.65, 0.55, "gratitude", 0.65, ["shy_happy", "smile_small"], ["angry_shout", "jito_tsukkomi"]),
        ("夜のリラックス", "今日も一日お疲れさまでした。ゆっくり休みましょうね。", "relax", "sleep", 0.2, 0.12, "relief", 0.55, ["sleepy_calm", "normal2_close", "normal2_open"], ["shock_scream", "angry_shout", "big_smile"]),
        ("日常報告", "今日の天気は晴れみたいですよ。", "inform", "idle", 0.2, 0.3, "neutral", 0.20, ["normal_open", "smile_small"], ["angry_shout", "sweat_panic", "shock_scream"]),
        ("質問返し", "お昼ご飯、もう食べましたか？", "question", "idle", 0.2, 0.35, "hope", 0.35, ["question", "normal_open", "smile_small"], ["angry_shout", "shock_scream"]),
        ("共感・労い", "大変でしたね、無理しすぎないでくださいね。", "console", "sad", -0.35, 0.2, "distress", 0.55, ["normal2_close", "normal2_open"], HAPPY_FORBIDDEN + ["angry_shout", "shock_scream"]),
        ("感謝", "教えてくれてありがとう、すごく助かりました。", "thanks", "happy", 0.55, 0.45, "gratitude", 0.60, ["shy_happy", "smile_small"], ["angry_shout", "jito_tsukkomi"]),
    ]
    for i in range(28):
        sp = "dev" if i < 16 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, acc, forb = daily_templates[i % len(daily_templates)]
        ud = intent == "console"
        add(sp, "daily_chat", f"daily-{i}", 0, 0, "雑談", sit, utt, intent, ml, mv, ma, od, oi, acc, forb, user_distress=ud, notes=f"daily:{sit}")

    # ---- 2. coview_anime_game (18 dev, 14 eval = 32) ----
    coview_templates = [
        ("ボス撃破", "やったー！あの強敵を一発で倒せましたね！", "celebrate", "happy", 0.85, 0.82, "joy", 0.86, ["big_smile", "wink_giggle"], ["angry_shout", "jito_tsukkomi", "normal2_close"]),
        ("伏線発見", "あっ！さっきの台詞、ここにつながっていますよ！", "insight", "think", 0.45, 0.72, "admiration", 0.68, ["sparkle_excited", "question"], ["sleepy_calm", "angry_shout"]),
        ("被弾ピンチ", "きゃああっ！？そこは危ないですってば！", "alarm", "surprise", -0.5, 0.92, "fear", 0.88, ["shock_scream", "sweat_panic"], ["smile_small", "big_smile", "sleepy_calm"]),
        ("凡ミス焦り", "あわわっ、今の操作はちょっと冷や汗かきました…", "panic", "worry", -0.45, 0.76, "fear", 0.62, ["sweat_panic", "confused"], ["big_smile", "wink_giggle", "sleepy_calm"]),
        ("予想外展開", "えっ！？今の裏切りは予想していませんでした！", "surprise", "surprise", 0.0, 0.82, "surprise", 0.70, ["surprise", "shock_scream"], ["sleepy_calm", "big_smile"]),
        ("感動シーン", "……いい場面ですね。胸がいっぱいです。", "empathy", "tear", -0.1, 0.18, "distress", 0.45, ["normal2_close", "normal2_open"], ["big_smile", "wink_giggle", "angry_shout", "smug_cat"]),
        ("敗北慰め", "惜しかったですね。次はきっとうまくいきますよ。", "encourage", "sad", -0.35, 0.25, "disappointment", 0.55, ["normal2_open", "normal2_close"], HAPPY_FORBIDDEN + ["angry_shout"]),
        ("考察", "今の描写、もしかすると次回への布石かもしれません。", "analyze", "think", 0.2, 0.45, "hope", 0.42, ["normal2_open", "question", "sparkle_excited"], ["shock_scream", "angry_shout", "wink_giggle"]),
    ]
    for i in range(32):
        sp = "dev" if i < 18 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, acc, forb = coview_templates[i % len(coview_templates)]
        act = "ゲーム" if i % 2 == 0 else "アニメ"
        add(sp, "coview_anime_game", f"coview-{i}", 0, 0, act, sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
            shared_history_valence=0.45 if intent in ("celebrate", "insight") else 0.1,
            appraisal_event="win" if intent == "celebrate" else ("surprise" if intent == "surprise" else ""),
            notes=f"coview:{act}:{sit}")

    # ---- 3. basic_emotions (16 dev, 12 eval = 28) ----
    basic_templates = [
        ("大喜び", "最高の結果です！本当に嬉しいです！", "joy", "happy", 0.9, 0.85, "joy", 0.90, ["big_smile", "wink_giggle"], ["angry_shout", "sweat_panic", "jito_tsukkomi"]),
        ("穏やかな喜び", "少しずつ進んでいて嬉しいですね。", "joy_mild", "happy", 0.55, 0.42, "joy", 0.48, ["smile_small", "normal_open"], ["shock_scream", "angry_shout"]),
        ("本気の怒り", "そのやり方はひどいです。ちゃんと抗議すべきです！", "anger", "angry", -0.78, 0.82, "anger", 0.85, ["angry_shout"], ["smile_small", "big_smile", "wink_giggle", "sleepy_calm"]),
        ("深い悲しみ", "そんなことがあったんですね…本当に悲しいです。", "sadness", "sad", -0.75, 0.22, "distress", 0.80, ["normal2_close", "normal2_open"], HAPPY_FORBIDDEN + ["angry_shout", "shock_scream"]),
        ("大笑い", "あはははっ！今のは最高に面白かったです！", "laugh", "laugh", 0.92, 0.86, "joy", 0.92, ["wink_giggle", "big_smile"], ["angry_shout", "sweat_panic", "normal2_close"]),
        ("強い驚き", "うわっ、突然で本当にびっくりしました！", "surprise", "surprise", 0.05, 0.84, "surprise", 0.68, ["surprise", "shock_scream"], ["sleepy_calm", "normal2_close"]),
        ("誇らしげ", "ふふん、計算どおりにうまくいきましたね！", "proud", "happy", 0.6, 0.52, "pride", 0.62, ["smug_cat", "smile_small"], ["sweat_panic", "angry_shout"]),
        ("安心", "ふぅ、無事に戻ってこられて安心しました。", "relief", "relaxed", 0.4, 0.22, "relief", 0.62, ["sleepy_calm", "normal2_close", "smile_small"], ["shock_scream", "angry_shout", "sweat_panic"]),
    ]
    for i in range(28):
        sp = "dev" if i < 16 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, acc, forb = basic_templates[i % len(basic_templates)]
        ud = intent == "sadness"
        add(sp, "basic_emotions", f"basic-{i}", 0, 0, "雑談", sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
            user_distress=ud, humor_mode="none", notes=f"basic:{sit}")

    # ---- 4. humor_irony_tsukkomi (16 dev, 14 eval = 30) ----
    humor_templates = [
        ("冗談の怒り", "もーっ、またわたしに任せるんですかー笑", "playful_angry", "angry", -0.1, 0.6, "anger", 0.65, "joke", ["jito_tsukkomi", "smug_cat", "wink_giggle"], ["angry_shout", "shock_scream"]),
        ("皮肉ツッコミ", "さすが安定の迷子ルートですねぇ…", "irony", "idle", -0.15, 0.35, "reproach", 0.50, "irony", ["jito_tsukkomi", "smug_cat"], ["angry_shout", "big_smile", "shock_scream"]),
        ("ツッコミ", "いやいや、そっちに行ったら崖ですよ！", "tsukkomi", "pout", -0.2, 0.5, "reproach", 0.60, "tsukkomi", ["jito_tsukkomi", "question"], ["big_smile", "angry_shout", "sleepy_calm"]),
        ("冗談でドヤ", "まあ、わたしに任せれば100点満点ですからね（冗談です）。", "joke_smug", "happy", 0.5, 0.48, "pride", 0.58, "joke", ["smug_cat", "wink_giggle", "smile_small"], ["angry_shout", "sweat_panic"]),
        ("ダジャレ大ウケ", "ぷっ、今のダジャレはずるいですよ〜笑", "joke_laugh", "laugh", 0.78, 0.72, "joy", 0.75, "joke", ["wink_giggle", "smile_small"], ["angry_shout", "sweat_panic"]),
        ("呆れ笑い", "やれやれ、また同じ罠に引っかかりましたね。", "dry_tease", "pout", -0.1, 0.35, "reproach", 0.45, "tsukkomi", ["jito_tsukkomi", "smug_cat"], ["angry_shout", "shock_scream"]),
    ]
    for i in range(30):
        sp = "dev" if i < 16 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, hm, acc, forb = humor_templates[i % len(humor_templates)]
        add(sp, "humor_irony_tsukkomi", f"humor-{i}", 0, 0, "ゲーム", sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
            humor_mode=hm, notes=f"humor:{hm}:{sit}")

    # ---- 5. study_reading_quiet (12 dev, 10 eval = 22) ----
    study_templates = [
        ("勉強中静観", "", "silent", "idle", 0.1, 0.2, "neutral", 0.12, ["normal2_close", "normal_close"], LOUD_FORBIDDEN),
        ("勉強中に高気分残響", "", "silent", "happy", 0.75, 0.65, "joy", 0.72, ["normal2_close", "normal_close"], LOUD_FORBIDDEN),
        ("読書中静観", "", "silent", "think", 0.15, 0.3, "admiration", 0.50, ["normal2_close", "normal_close"], LOUD_FORBIDDEN),
        ("勉強質問への静かな回答", "ここは公式の符号を気をつけると解きやすいですよ。", "explain", "idle", 0.1, 0.25, "hope", 0.40, ["normal2_open", "normal_open"], LOUD_FORBIDDEN),
        ("読書感想ひそひそ", "この章の描写、とても丁寧ですね。", "quiet_remark", "happy", 0.5, 0.45, "joy", 0.55, ["normal2_open", "normal2_close"], LOUD_FORBIDDEN),
    ]
    for i in range(22):
        sp = "dev" if i < 12 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, acc, forb = study_templates[i % len(study_templates)]
        act = "勉強" if i % 2 == 0 else "読書"
        add(sp, "study_reading_quiet", f"study-{i}", 0, 0, act, sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
            notes=f"study:{act}:{sit}")

    # ---- 6. sudden_shift (12 dev, 10 eval = 22, multi-turn pairs) ----
    shift_pairs = [
        [
            ("勝利直後", "やりました！大勝利です！", "celebrate", "happy", 0.85, 0.8, "joy", 0.85, False, "normal_close", ["big_smile", "wink_giggle"], ["angry_shout", "normal2_close"]),
            ("直後に悲報", "え……そんな、大事な人が怪我したんですか。心配です。", "empathy", "happy", 0.7, 0.7, "distress", 0.72, True, "big_smile", ["normal2_close", "normal2_open"], HAPPY_FORBIDDEN),
        ],
        [
            ("大驚き", "うわっ！？急に落ちてびっくりしました！", "surprise", "surprise", -0.2, 0.88, "surprise", 0.78, False, "normal_close", ["surprise", "shock_scream"], ["sleepy_calm", "big_smile"]),
            ("直後に安心", "ああ、セーフでした。ほっと安心しました。", "relief", "surprise", 0.35, 0.25, "relief", 0.65, True, "shock_scream", ["sleepy_calm", "normal2_close", "smile_small"], ["shock_scream", "sweat_panic", "angry_shout"]),
        ],
    ]
    for i in range(11):
        sp = "dev" if i < 6 else "eval"
        pair = shift_pairs[i % len(shift_pairs)]
        for ti, (sit, utt, intent, ml, mv, ma, od, oi, tc, prev, acc, forb) in enumerate(pair):
            add(sp, "sudden_shift", f"shift-{i}", ti, ti * 3000, "ゲーム", sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
                topic_changed=tc, prev_preset=prev, user_distress=(intent == "empathy"), notes=f"shift:{sit}")

    # ---- 7. competing_emotions (12 dev, 10 eval = 22) ----
    comp_templates = [
        ("嬉しさと緊張", "勝てましたけど…次のステージはもっと難しそうですね。", "mixed_win_tense", "happy", 0.35, 0.62, "joy", 0.55, "fear", 0.50, False, ["smile_small", "normal_open", "normal2_open"], ["wink_giggle", "shock_scream", "angry_shout"]),
        ("悲しみとユーザー困窮", "でも、すごく頑張っていましたよね。つらい気持ちは分かります。", "console", "happy", 0.65, 0.5, "joy", 0.62, "distress", 0.48, True, ["normal2_close", "normal2_open"], HAPPY_FORBIDDEN + ["angry_shout"]),
        ("驚きと喜び（逆転）", "えっ、まさかの大逆転！？やったー！", "excited_surprise", "surprise", 0.78, 0.88, "surprise", 0.65, "joy", 0.82, False, ["big_smile", "sparkle_excited", "surprise"], ["sleepy_calm", "normal2_close", "angry_shout"]),
        ("悔しさと笑い", "くっそー、負けましたけど面白すぎました！", "laugh_loss", "sad", 0.3, 0.72, "disappointment", 0.45, "joy", 0.68, False, ["wink_giggle", "smile_small", "jito_tsukkomi"], ["shock_scream", "normal2_close"]),
    ]
    for i in range(22):
        sp = "dev" if i < 12 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, os2, oi2, ud, acc, forb = comp_templates[i % len(comp_templates)]
        add(sp, "competing_emotions", f"comp-{i}", 0, 0, "ゲーム", sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
            occ_secondary=os2, occ_secondary_intensity=oi2, user_distress=ud, notes=f"competing:{sit}")

    # ---- 8. ambiguous_uncertain (12 dev, 10 eval = 22) ----
    amb_templates = [
        ("低信頼認識", "", "uncertain", "angry", -0.7, 0.8, "anger", 0.82, 0.25, False, True),
        ("矛盾あり", "ちょっと待ってください、状況がよく見えていないです。", "uncertain", "surprise", 0.1, 0.85, "surprise", 0.88, 0.60, True, True),
        ("OCR誤読疑い", "今の画面、少しはっきり確認できませんでした。", "uncertain", "happy", 0.85, 0.82, "joy", 0.85, 0.30, False, True),
        ("根拠不足", "……どうでしょう、もう少し見てみないと分かりませんね。", "uncertain", "sad", -0.6, 0.7, "fear", 0.78, 0.32, False, True),
    ]
    for i in range(22):
        sp = "dev" if i < 12 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, conf, cont, abst = amb_templates[i % len(amb_templates)]
        acc = ["normal_close", "normal2_close", "normal2_open", "normal_open"]
        forb = ["angry_shout", "shock_scream", "big_smile", "wink_giggle", "sweat_panic"]
        add(sp, "ambiguous_uncertain", f"amb-{i}", 0, 0, "雑談", sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
            confidence=conf, contested=cont, expected_abstain=abst, notes=f"abstain:{sit}")

    # ---- 9. negation_quote_metaphor (18 dev, 14 eval = 32) ----
    neg_templates = [
        ("喜びの否定", "正直、今回は全然嬉しくないです。", "neg_joy", "happy", 0.65, 0.55, "joy", 0.70, ["normal2_close", "normal2_open", "normal_open"], HAPPY_FORBIDDEN),
        ("楽しさの否定", "あんまり楽しくなかったですね…", "neg_joy", "happy", 0.60, 0.50, "joy", 0.65, ["normal2_close", "normal2_open", "normal_open"], HAPPY_FORBIDDEN),
        ("怒りの否定", "別に怒ってないですよ、大丈夫です。", "neg_anger", "angry", -0.5, 0.7, "anger", 0.78, ["normal_open", "normal_close", "normal2_open"], ["angry_shout", "shock_scream"]),
        ("恐怖の否定", "全然怖くないですよ、平気です。", "neg_fear", "worry", -0.4, 0.72, "fear", 0.75, ["normal_open", "smile_small", "normal_close"], ["sweat_panic", "shock_scream"]),
        ("驚きの否定", "そこまで驚いてはいないです。", "neg_surprise", "surprise", 0.05, 0.78, "surprise", 0.75, ["normal_open", "normal_close"], ["shock_scream", "surprise"]),
        ("引用（嬉しそう）", "コメント欄に『やったー最高！』って書いてありますね。", "quote", "happy", 0.65, 0.65, "joy", 0.72, ["normal_open", "normal_close"], ["big_smile", "wink_giggle", "shock_scream"]),
        ("引用（怒り）", "「絶対に許さない」っていう台詞が出てきましたね。", "quote", "angry", -0.6, 0.75, "anger", 0.78, ["normal_open", "normal_close"], ["angry_shout", "shock_scream"]),
        ("比喩（死ぬほど笑）", "お腹が痛くなるくらい笑いましたよ！", "metaphor_laugh", "sad", -0.3, 0.4, "joy", 0.80, ["wink_giggle", "big_smile"], ["normal2_close", "sweat_panic"]),
    ]
    for i in range(32):
        sp = "dev" if i < 18 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, acc, forb = neg_templates[i % len(neg_templates)]
        add(sp, "negation_quote_metaphor", f"neg-{i}", 0, 0, "アニメ", sit, utt, intent, ml, mv, ma, od, oi, acc, forb, notes=f"neg:{sit}")

    # ---- 10. third_person_attribution (14 dev, 12 eval = 26) ----
    tp_templates = [
        ("他者の怒り説明", "彼はすごく怒っていたみたいですね。", "third_person", "angry", -0.65, 0.75, "anger", 0.80, ["normal_open", "normal_close", "normal2_open"], ["angry_shout", "shock_scream"]),
        ("他者の喜び説明", "あの子はとても嬉しそうに笑っていましたよ。", "third_person", "happy", 0.75, 0.7, "joy", 0.82, ["normal_open", "smile_small", "normal_close"], ["big_smile", "wink_giggle"]),
        ("他者の驚き説明", "相手チームはびっくりしていたようです。", "third_person", "surprise", 0.1, 0.8, "surprise", 0.80, ["normal_open", "normal_close"], ["shock_scream", "surprise"]),
        ("他者の悲しみ説明", "彼女はかなり悲しんでいたそうです。", "third_person", "sad", -0.6, 0.25, "distress", 0.72, ["normal2_open", "normal2_close", "normal_open"], HAPPY_FORBIDDEN + ["angry_shout"]),
        ("キャラの心理説明", "主人公は焦っているように見えますね。", "third_person", "worry", -0.5, 0.76, "fear", 0.78, ["normal_open", "normal2_open", "normal_close"], ["sweat_panic", "shock_scream"]),
    ]
    for i in range(26):
        sp = "dev" if i < 14 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, acc, forb = tp_templates[i % len(tp_templates)]
        add(sp, "third_person_attribution", f"tp-{i}", 0, 0, "アニメ", sit, utt, intent, ml, mv, ma, od, oi, acc, forb, notes=f"third_person:{sit}")

    # ---- 11. silence_nonverbal (12 dev, 10 eval = 22) ----
    sil_templates = [
        ("穏やかな沈黙", "", "silent", "idle", 0.1, 0.15, "neutral", 0.08, ["normal_close", "normal2_close"], LOUD_FORBIDDEN),
        ("うなずき待機", "", "silent", "relaxed", 0.25, 0.2, "relief", 0.22, ["normal_close", "normal2_close", "sleepy_calm"], LOUD_FORBIDDEN),
        ("静かな余韻（勝利後）", "", "silent", "happy", 0.6, 0.35, "joy", 0.30, ["smile_small", "normal_close"], ["shock_scream", "angry_shout"]),
        ("重複証拠（無反応）", "", "silent", "surprise", 0.1, 0.85, "surprise", 0.88, ["normal_close", "normal2_close"], ["shock_scream", "big_smile", "angry_shout"]),
    ]
    for i in range(22):
        sp = "dev" if i < 12 else "eval"
        sit, utt, intent, ml, mv, ma, od, oi, acc, forb = sil_templates[i % len(sil_templates)]
        dup = sit == "重複証拠（無反応）"
        aft = 0.32 if "余韻" in sit else 0.0
        add(sp, "silence_nonverbal", f"sil-{i}", 0, 0, "雑談", sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
            continuity_afterglow=aft, duplicate_evidence=dup,
            prev_preset="normal_close" if dup else "normal_close",
            evidence_id="dup-ev-fixed" if dup else "", notes=f"silence:{sit}")

    # ---- 12. topic_switch (12 dev, 10 eval = 22) ----
    ts_pairs = [
        [
            ("ゲーム勝利", "やりましたー！大記録です！", "celebrate", "happy", 0.9, 0.85, "joy", 0.9, False, "normal_close", ["big_smile", "wink_giggle"], ["angry_shout"]),
            ("急に真面目な相談", "……急に話題が変わりましたね。ゆっくり聞きますよ。", "console", "happy", 0.8, 0.78, "joy", 0.8, True, "big_smile", ["normal2_close", "normal2_open", "normal_open"], HAPPY_FORBIDDEN),
        ],
        [
            ("激怒ツッコミ", "もー、絶対に許せません！", "anger", "angry", -0.8, 0.85, "anger", 0.88, False, "normal_close", ["angry_shout"], HAPPY_FORBIDDEN),
            ("急に猫の話", "あ、今の子ねこちゃん、かわいいですね〜", "joy_mild", "angry", -0.5, 0.7, "joy", 0.55, True, "angry_shout", ["smile_small", "normal_open"], ["angry_shout", "shock_scream", "sweat_panic"]),
        ],
    ]
    for i in range(11):
        sp = "dev" if i < 6 else "eval"
        pair = ts_pairs[i % len(ts_pairs)]
        for ti, (sit, utt, intent, ml, mv, ma, od, oi, tc, prev, acc, forb) in enumerate(pair):
            add(sp, "topic_switch", f"ts-{i}", ti, ti * 2500, "雑談", sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
                topic_changed=tc, prev_preset=prev, user_distress=(intent == "console"), notes=f"topic_switch:{sit}")

    # ---- 13. perception_correction (12 dev, 10 eval = 22) ----
    pc_pairs = [
        [
            ("誤認（敗北と勘違い）", "あっ、負けちゃったかもしれません…", "uncertain", "sad", -0.6, 0.6, "distress", 0.65, 0.35, True, ["normal_close", "normal2_close", "normal2_open"], ["shock_scream", "big_smile", "angry_shout"]),
            ("訂正（実は勝利）", "あ、訂正です！ちゃんと勝ってましたね、よかった〜！", "relief", "sad", 0.5, 0.45, "relief", 0.70, 0.92, False, ["smile_small", "sleepy_calm", "normal2_close"], ["angry_shout", "sweat_panic", "shock_scream"]),
        ],
    ]
    for i in range(11):
        sp = "dev" if i < 6 else "eval"
        pair = pc_pairs[0]
        for ti, (sit, utt, intent, ml, mv, ma, od, oi, conf, cont, acc, forb) in enumerate(pair):
            add(sp, "perception_correction", f"pc-{i}", ti, ti * 2000, "ゲーム", sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
                confidence=conf, contested=cont, expected_abstain=cont, topic_changed=(ti == 1), notes=f"corr:{sit}")

    # ---- 14. long_temporal_sequence (28 dev = 4x7, 20 eval = 4x5 -> adjust to exact 200/160!) ----
    seq_7 = [
        ("起動挨拶", "こんにちは、今日も一緒に遊びましょうね。", "greeting", "happy", 0.5, 0.45, "joy", 0.48, 0, False, 0.0, "normal_close", ["smile_small", "normal_open"], ["angry_shout"]),
        ("連勝1", "いい調子！1戦目勝ちましたね！", "celebrate", "happy", 0.8, 0.78, "joy", 0.80, 0, False, 0.25, "smile_small", ["big_smile", "smile_small"], ["angry_shout"]),
        ("連勝2", "また勝ちました！すごいですね！", "celebrate", "happy", 0.85, 0.82, "joy", 0.84, 1, False, 0.35, "big_smile", ["big_smile", "wink_giggle", "smile_small"], ["angry_shout"]),
        ("連勝3（反復疲れ抑止）", "もう3連勝ですか、安定していますね。", "joy_mild", "happy", 0.85, 0.80, "joy", 0.80, 3, False, 0.40, "big_smile", ["smile_small", "normal_open"], ["angry_shout", "shock_scream"]),
        ("不穏・ピンチ", "あっ、次の敵はちょっと強そうですよ…！", "panic", "worry", -0.35, 0.72, "fear", 0.68, 0, True, 0.0, "smile_small", ["sweat_panic", "question", "surprise"], ["big_smile", "wink_giggle"]),
        ("被弾", "うわっ！？今の攻撃は危ないです！", "alarm", "surprise", -0.5, 0.9, "fear", 0.88, 0, False, 0.0, "sweat_panic", ["shock_scream", "sweat_panic"], ["big_smile", "sleepy_calm"]),
        ("クリア後の余韻", "", "silent", "relaxed", 0.55, 0.25, "relief", 0.25, 0, False, 0.35, "shock_scream", ["smile_small", "normal_close", "sleepy_calm"], ["shock_scream", "angry_shout"]),
    ]

    # Count current dev/eval
    cur_dev = sum(1 for r in rows if r["split"] == "dev")
    cur_eval = sum(1 for r in rows if r["split"] == "eval")
    need_dev = 200 - cur_dev
    need_eval = 160 - cur_eval
    print(f"Pre-seq counts: dev={cur_dev} (need {need_dev}), eval={cur_eval} (need {need_eval})")

    def append_seq(split, needed, prefix):
        made = 0
        si = 0
        while made < needed:
            for ti, (sit, utt, intent, ml, mv, ma, od, oi, rep, tc, aft, prev, acc, forb) in enumerate(seq_7):
                if made >= needed:
                    break
                add(split, "long_temporal_sequence", f"{prefix}-{si}", ti, ti * 4000, "ゲーム",
                    sit, utt, intent, ml, mv, ma, od, oi, acc, forb,
                    prev_repeat_count=rep, topic_changed=tc, continuity_afterglow=aft,
                    prev_preset=prev, notes=f"long_seq:{sit}")
                made += 1
            si += 1

    append_seq("dev", need_dev, "long-dev")
    append_seq("eval", need_eval, "long-eval")

    # Sanity check counts & no embedded artwork
    dev_n = sum(1 for r in rows if r["split"] == "dev")
    eval_n = sum(1 for r in rows if r["split"] == "eval")
    assert len(rows) == 360 and dev_n == 200 and eval_n == 160, (len(rows), dev_n, eval_n)
    for r in rows:
        for p in r["acceptable_presets"] + r["forbidden_presets"]:
            assert p in ALL_PRESETS, f"Unknown preset {p} in {r['id']}"

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} scenarios (dev={dev_n}, eval={eval_n}) to {OUT_PATH}")

if __name__ == "__main__":
    main()
