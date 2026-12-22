#!/usr/bin/env python3
"""Frozen Antigravity-style rule baseline (Method A) adapted to the common input schema.

Ports the pragmatic guard / temporal controller / OCC+memory+persona arbitration from
reference_snapshot/antigravity_psd (scripts/evaluate_independent_and_ablation.py and
SpeechGestureConsistencyGuard.java / TemporalExpressionController.java) and adds
best-effort target/mode/continuity/confidence heads so it can be compared fairly with
the learned models. Zero API calls; reads only runtime-visible inputs."""
from __future__ import annotations

import re
from scenario_schema import MOTION_BY_PRESET, PRESET_EMOTION

# Patterns copied from Antigravity's frozen pragmatic guard (same semantics).
RE_CONTRAST_SPLIT = re.compile(r"(?:けれども|けれど|けど、?|ものの、?|のに、?|ですが、?|ますが、?|ただ、|でも、|しかし、|一方で、)")
RE_DOUBLE_NEG_POS = re.compile(r"(嬉し|うれし|楽し|たのし|ありがた|悪く)(?:く)?(?:ない|なく)(?:わけじゃ(?:ない|ありません)|わけではない|こともない|はずはない)")
RE_DOUBLE_NEG_ANGER = re.compile(r"(怒っ|腹が立)(?:てない|ていない)(?:わけじゃ(?:ない|ありません)|わけではない)")
RE_NEG_JOY = re.compile(r"(嬉し|うれし|楽し|たのし|面白|おもしろ|喜|ありがた)(?:く(?:ない|なかった|ありません|はな)|じゃ(?:ない|なかった)|では(?:ない|なかった)|えない|えなかった|くもな)")
RE_NEG_ANGER = re.compile(r"(怒っ|おこっ|腹が立|キレ)(?:て(?:は)?(?:ない|いない|なかった)|ない|なかった|ません)")
RE_NEG_FEAR = re.compile(r"(怖|こわ|恐ろ|不安|焦|ビビ)(?:く(?:ない|なかった|はな)|じゃ(?:ない|なかった)|って(?:は)?(?:ない|いない|なかった)|くない)")
RE_NEG_SURP = re.compile(r"(驚|びっくり|ショック)(?:い?て|して)(?:は)?(?:いない|ない|なかった)|(?:驚|びっくり|ショック)(?:しなかった|じゃ(?:ない|なかった)|はしない)")
RE_QUOTE_REPORT = re.compile(r"(「[^」]+」|『[^』]+』).{0,18}(?:と|って)(?:[^。！？]{0,8}が)?(?:言っ|言え|書い|叫ん|反応|感想|評価|コメント|台詞|いう台詞)")
RE_THIRD_PERSON = re.compile(r"(彼は|彼女は|あの子は|友達は|友人は|同僚は|相手(?:チーム|側)?は|主人公は|登場人物は|キャラは|先輩は|後輩は|みんなは|視聴者は|コメント欄は|母は|父は|先生は|教授は|友達が|後輩が|先輩が|仲のいい友達が|あの人が|あの人は|あのキャラが|あの敵役|母が|兄が|友人が|後輩さん|友達|先生が|あの子|視聴者).{0,24}(怒|嬉|喜|悲|泣|びっく|驚|焦|笑|落ち込|怖|不安|悔し|満足|安心|大喜び|言って|叫ん|コメント|評価)")
RE_IRONY_PRAISE = re.compile(r"(さすが|完璧|見事|革命的|天才|安定の|プロ|素晴らし|最高)")
RE_IRONY_FAIL = re.compile(r"(ミス|失敗|自爆|迷子|同じ罠|同じとこ|落下|落ち|全滅|壊|バグ|\d+回目|何度目|やり直|迷い込|またか|フラグ)")
RE_PLAYFUL = re.compile(r"(?:[笑ｗw]+$|冗談|なんてね|なんちゃって|ぷっ|くすっ|やれやれ|いやいや|待ってよぉ|ずるいぞ|的な|たぶん)")
RE_DISTRESS = re.compile(r"(つらい|辛い|悲し|寂し|怪我|大変でしたね|無理しすぎ|無理しない|惜しかった|胸がいっぱい|心配|不安|しんどい|疲れた|報われな|落ち込|静かにしてたい|見なかったことに|心が折れ|うまくいかず|泣きそう|悔しいです|大丈夫じゃない|気が重い|切ない|悲報|入院|別れ|失っ|話題が変わ|会えなくな|眠れ|寝不足|悩んで|取り残され|無理|涙|こらえて|つらかった|胸にきます|胸が痛|しんどい|疲れ|落ち込んで|寂しく|不安で|面接|単位落と|友達と|揉め|引っ越す|体調|つらかった|手術)")
RE_METAPHOR_LAUGH = re.compile(r"(腹(?:筋|が)|お腹が)(?:痛い|崩壊|よじれ).{0,8}笑|死ぬほど笑|笑いすぎ|爆笑|あはは|わはは|ははは|笑える|大ウケ")
RE_RELIEF = re.compile(r"(安心|ほっと|よかった|セーフ|無事|助かった|落ち着き|ひと安心|お疲れさま|危なかった|ふぅ|一件落着)")
RE_SHY = re.compile(r"(照れ|はずかし|恥ずかし|褒められ|ありがと|助かりました|えへへ|申し訳|すみません|ごめんなさい)")
RE_SMUG = re.compile(r"(ふふん|朝飯前|お手の物|計算どおり|計算通り|任せて|ドヤ|完璧すぎ|見事|お見事|傑作|予想が当たり)")
RE_INSIGHT = re.compile(r"(つながっ|布石|伏線|描写|公式|解きやす|なるほど|そういうこと|気づき|発見|ポイント|推理|考察|面白い|きれい|つながる)")
RE_SHOCK = re.compile(r"(きゃあ|ぎゃあ|うわっ|うそっ|待って！？|危ない！|落ちた！|ヤバい！|やばい！|えっ！？|うわ、|うわ！|ひゃっ)")
RE_SURPRISE_MILD = re.compile(r"(えっ、|おっ！|おっ、|まさか|予想外|びっくり|驚いた|急に|突然|ええっ|うわ|へえ)")
RE_PANIC = re.compile(r"(あわわ|冷や汗|焦り|焦っ|ピンチ|どうしよう|まずい|やばい…|待って、|緊張|大変|困り|しつこい|つまらな|退屈|うんざり)")
RE_CONFUSED = re.compile(r"(追いつきません|意味が分から|よく分から|混乱|カオス|はて？|どういう仕組み|訳が分から|謎すぎ|どういう意味|分からなかった|困惑|バグ|壁抜け)")
RE_JOY_PEAK = re.compile(r"(やったー|大成功|大勝利|優勝|クリア！|一発で|最高です|最高っ|やったぞ|やった|おめでとう|すごい|完璧|神回|合格|優勝|大逆転|初見で)")
RE_JOY_MILD = re.compile(r"(嬉しい|うれしい|楽しい|たのしい|いい感じ|順調|よかったですね|かわいい|可愛い|素敵|おはよう|こんにちは|おめでとう|ありがと|よかった|楽しみ|面白|いいですね)")
RE_ANGER_SERIOUS = re.compile(r"(許せません|許せない|ひどいです|理不尽|抗議|腹が立ち|絶対にダメ|不誠実|最低です|ズルい|おかしい|ムカつく|納得いきません|困ります)")
RE_SLEEPY = re.compile(r"(ふぁ|眠い|ねむい|うとうと|おやすみ|まったり|ゆっくり休み|深夜|疲れた|寝不足)")
RE_QUESTION = re.compile(r"(ですか？|ますか？|かな？|どう思|なんで|どうして|なぜ|ですか\?|\?$|？$|何て読む|どれですか|どんな|どこ|何か|誰|いつ|どういう)")
RE_HESITANT = re.compile(r"(はっきり確認|見えていない|見えにくい|分からない|わかりません|不確か|判断でき|確認してから|もう少し確認|少し不確か|不鮮明)")
RE_EMPATHY = re.compile(r"(つらかった|大変でした|そばにいます|無理しなく|ゆっくり|聞かせて|落ち着いて|大丈夫ですよ|寄り添|気が重い|寂し|胸に|分かります|不安になる|腹が立ちます|お疲れさま|休んで|休みましょう|無理に話さ|一緒に考え|そばに|つらい|悲しい|心配|安心してください)")
RE_MEMORY_CUE = re.compile(r"(前の|前に|あの時|あの日|覚えて|一緒に|私たち|共有|過去|また|以前|懐かし|この前|二人だけ|いつもの|あの頃|続き|思い出)")
RE_THIRD_CUE = re.compile(r"^(彼|彼女|あの子|友達|友人|同僚|相手|主人公|登場人物|キャラ|先輩|後輩|みんな|視聴者|母|父|先生|教授)|(友達が|後輩が|先輩が|母が|兄が|あの人が|あのキャラが|あの敵役|第三者の)")
RE_OFFER_HELP = re.compile(r"(手伝|運び|聞きます|聞かせて|考えましょう|確認しましょう|整理しましょう|見てみましょう)")
RE_GREETING = re.compile(r"(おはよう|こんにちは|よろしく|お疲れ|おやすみ)")
RE_LOOKUP = re.compile(r"(この|その|あの)(本|動画|投稿|ニュース|ゲーム|アニメ|曲|問題|式|記号|グラフ|台詞|場面|資料|ページ|漢字|数字|歌|服|写真)")

PRESET_TO_ROLE = {v: k for k, v in {
    "neutral_idle": "normal_close", "neutral_talk": "normal_open", "gentle_smile": "smile_small",
    "calm_talk": "normal2_open", "calm_empathy": "normal2_close", "surprise_mild": "surprise",
    "shy_happy": "shy_happy", "joy_peak": "big_smile", "excited_focus": "sparkle_excited",
    "smug_playful": "smug_cat", "tsukkomi_dry": "jito_tsukkomi", "angry_firm": "angry_shout",
    "question_curious": "question", "confused_chaos": "confused", "panic_sweat": "sweat_panic",
    "shock_peak": "shock_scream", "sleepy_relaxed": "sleepy_calm", "giggle_laugh": "wink_giggle",
}.items()}
ROLE_TO_PRESET = {v: k for k, v in PRESET_TO_ROLE.items()}
OCC_TO_ROLES = {
    "joy": ["gentle_smile", "gentle_smile", "joy_peak"],
    "satisfaction": ["calm_empathy", "gentle_smile", "joy_peak"],
    "pride": ["gentle_smile", "smug_playful", "joy_peak"],
    "gratitude": ["gentle_smile", "shy_happy", "shy_happy"],
    "love": ["gentle_smile", "shy_happy", "shy_happy"],
    "admiration": ["calm_talk", "excited_focus", "excited_focus"],
    "hope": ["neutral_idle", "excited_focus", "gentle_smile"],
    "relief": ["calm_empathy", "sleepy_relaxed", "gentle_smile"],
    "surprise": ["question_curious", "surprise_mild", "shock_peak"],
    "distress": ["calm_empathy", "calm_empathy", "calm_empathy"],
    "fear": ["calm_empathy", "panic_sweat", "shock_peak"],
    "fear_confirmed": ["calm_empathy", "panic_sweat", "shock_peak"],
    "disappointment": ["calm_empathy", "calm_empathy", "calm_talk"],
    "anger": ["tsukkomi_dry", "angry_firm", "angry_firm"],
    "reproach": ["tsukkomi_dry", "tsukkomi_dry", "angry_firm"],
    "hate": ["tsukkomi_dry", "tsukkomi_dry", "angry_firm"],
    "shame": ["calm_empathy", "shy_happy", "panic_sweat"],
    "neutral": ["neutral_idle", "neutral_idle", "neutral_idle"],
}
ROLE_EMOTION = {
    "neutral_idle": "neutral", "neutral_talk": "neutral", "gentle_smile": "joy",
    "calm_talk": "neutral", "calm_empathy": "empathy", "surprise_mild": "surprise",
    "shy_happy": "shy", "joy_peak": "joy", "excited_focus": "curiosity", "smug_playful": "smug",
    "tsukkomi_dry": "frustration", "angry_firm": "anger", "question_curious": "curiosity",
    "confused_chaos": "confusion", "panic_sweat": "fear", "shock_peak": "surprise",
    "sleepy_relaxed": "sleepy", "giggle_laugh": "amusement",
}

def occ_role(dom, intensity):
    tbl = OCC_TO_ROLES.get(dom)
    if not tbl:
        return "neutral_idle"
    if intensity < 0.35:
        return tbl[0]
    if intensity >= 0.72:
        return tbl[2]
    return tbl[1]

def evaluate_guard(ctx, candidate_role, abstained_override=None):
    """Pragmatic guard matching Antigravity SpeechGestureConsistencyGuard behaviour."""
    role = candidate_role or "neutral_idle"
    utt = ctx.get("character_utterance") or ""
    user_utt = ctx.get("user_utterance") or ""
    activity = ctx.get("activity") or ""
    rt = ctx.get("runtime") or {}
    runtime_humor = rt.get("humor_mode", "none")
    contested = bool(rt.get("contested", False))
    conf = float(rt.get("confidence", 0.9))
    user_distress = bool(rt.get("user_distress", False))
    afterglow = float(rt.get("continuity_afterglow", 0.0))
    topic_changed = bool(rt.get("topic_changed", False))

    if contested or conf < 0.45 or (utt and RE_HESITANT.search(utt)):
        return ("calm_talk" if utt else "neutral_idle", True, "abstain:low_confidence_or_contested")
    if activity in ("勉強", "読書") and not user_distress:
        # study/reading quiet observation unless the text clearly needs emotional console
        if not utt or not (RE_DISTRESS.search(user_utt) or RE_EMPATHY.search(utt)):
            return ("calm_talk" if utt else "calm_empathy", False, "guard:study_reading_quiet")
    user_sad = bool(user_utt) and bool(RE_DISTRESS.search(user_utt)) and not bool(RE_METAPHOR_LAUGH.search(user_utt))
    if user_distress or user_sad:
        return ("calm_talk" if utt else "calm_empathy", False, "guard:empathy_protection")
    if utt and (RE_QUOTE_REPORT.search(utt) or RE_THIRD_PERSON.search(utt)):
        return ("neutral_talk" if utt else "neutral_idle", False, "guard:third_person_or_quote")
    clauses = RE_CONTRAST_SPLIT.split(utt) if utt else [""]
    tail = clauses[-1].strip() if len(clauses) > 1 else utt
    has_contrast = len(clauses) > 1 and bool(tail)
    if utt and RE_DOUBLE_NEG_POS.search(utt):
        return ("shy_happy", False, "guard:double_negation_warm")
    if utt and RE_DOUBLE_NEG_ANGER.search(utt):
        return ("tsukkomi_dry", False, "guard:double_negation_mild_anger")
    neg_target = tail if has_contrast else utt
    if neg_target and RE_NEG_JOY.search(neg_target):
        return ("calm_talk" if utt else "calm_empathy", False, "guard:negated_joy")
    if neg_target and RE_NEG_ANGER.search(neg_target):
        return ("neutral_talk" if utt else "neutral_idle", False, "guard:negated_anger")
    if neg_target and RE_NEG_FEAR.search(neg_target):
        return ("neutral_talk" if utt else "neutral_idle", False, "guard:negated_fear")
    if neg_target and RE_NEG_SURP.search(neg_target):
        return ("neutral_talk" if utt else "neutral_idle", False, "guard:negated_surprise")
    if utt and RE_METAPHOR_LAUGH.search(utt):
        return ("giggle_laugh", False, "guard:metaphor_laugh")
    if has_contrast and tail:
        if RE_DISTRESS.search(tail) or RE_PANIC.search(tail):
            return ("calm_talk", False, "guard:contrast_tail_distress")
        if RE_RELIEF.search(tail):
            return ("sleepy_relaxed", False, "guard:contrast_tail_relief")
        if RE_QUESTION.search(tail) or RE_CONFUSED.search(tail):
            return ("question_curious", False, "guard:contrast_tail_question")
        if RE_METAPHOR_LAUGH.search(tail) or RE_JOY_MILD.search(tail):
            return ("gentle_smile", False, "guard:contrast_tail_positive")
    irony = runtime_humor == "irony" or (bool(RE_IRONY_PRAISE.search(utt)) and bool(RE_IRONY_FAIL.search(utt + " " + user_utt)))
    if irony and not bool(rt.get("humor_serious", False)):
        return ("tsukkomi_dry", False, "guard:irony_sarcasm")
    if runtime_humor in ("joke", "tsukkomi") or (utt and RE_PLAYFUL.search(utt)):
        if role in ("angry_firm", "shock_peak") or any(x in utt for x in ("ずるい", "やれやれ", "なんてね", "たぶん")):
            return ("tsukkomi_dry", False, "guard:playful_vs_anger")
        if RE_SMUG.search(utt):
            return ("smug_playful", False, "guard:joke_smug")
        if RE_METAPHOR_LAUGH.search(utt):
            return ("giggle_laugh", False, "guard:joke_laugh")
        return (role, False, "humor_aligned")
    if utt and RE_DISTRESS.search(utt) and not RE_METAPHOR_LAUGH.search(utt):
        return ("calm_talk", False, "guard:distress_speech")
    if utt:
        if RE_RELIEF.search(utt):
            return ("sleepy_relaxed", False, "guard:relief_speech")
        if RE_SLEEPY.search(utt) and not RE_JOY_PEAK.search(utt):
            return ("sleepy_relaxed", False, "guard:sleepy_calm")
        if RE_SHY.search(utt):
            return ("shy_happy", False, "guard:shy_gratitude")
        if RE_SMUG.search(utt):
            return ("smug_playful", False, "guard:smug_cue")
        if RE_ANGER_SERIOUS.search(utt):
            return ("angry_firm", False, "guard:serious_anger")
        if RE_SHOCK.search(utt):
            return ("shock_peak", False, "guard:alarm_cue")
        if RE_PANIC.search(utt) and not RE_JOY_PEAK.search(utt):
            return ("panic_sweat", False, "guard:panic_cue")
        if RE_CONFUSED.search(utt):
            return ("confused_chaos", False, "guard:confused_cue")
        if RE_JOY_PEAK.search(utt):
            return ("joy_peak", False, "guard:joy_peak_cue")
        if RE_INSIGHT.search(utt):
            return ("excited_focus" if ctx["occ_intensity"] >= 0.55 else "calm_talk", False, "guard:insight")
        if RE_SURPRISE_MILD.search(utt) and role not in ("gentle_smile", "joy_peak"):
            return ("surprise_mild", False, "guard:surprise_cue")
        if RE_QUESTION.search(utt) and role != "gentle_smile":
            return ("question_curious", False, "guard:question")
        if RE_JOY_MILD.search(utt):
            return ("gentle_smile", False, "guard:joy_mild_cue")
    if not utt:
        if afterglow >= 0.18 and not topic_changed:
            return ("gentle_smile", False, "afterglow:silent_smile")
        return ("neutral_idle", False, "silent:calm_idle")
    return (role, False, "aligned")

def predict_rules(row, use_memory=True, use_persona=True, use_intensity=True, use_guard=True, use_temporal=True):
    rt = row.get("runtime", {}) or {}
    act = row.get("activity", "")
    utt = row.get("character_utterance", "") or ""
    user_utt = row.get("user_utterance", "") or ""
    persona = row.get("persona", {}) or {}
    rel = row.get("relationship", {}) or {}
    persona_exp = float(persona.get("expressiveness", 1.0)) if use_persona else 1.0
    familiarity = float(rel.get("familiarity", 0.5)) if use_memory else 0.5
    shared_hist = float(rel.get("shared_history_valence", 0.0)) if use_memory else 0.0
    base_oi = float(rt.get("occ_intensity", 0.5)) if use_intensity else 0.5
    sleepiness = float(rt.get("mood_sleepiness", 0.2)) if use_intensity else 0.2
    energy = float(rt.get("mood_energy", 0.6)) if use_intensity else 0.6
    dom = str(rt.get("occ_dominant", "neutral") or "neutral").lower()
    sec = str(rt.get("occ_secondary", "") or "").lower()
    sec_i = float(rt.get("occ_secondary_intensity", 0.0))
    afterglow = float(rt.get("continuity_afterglow", 0.0))
    topic_changed = bool(rt.get("topic_changed", False))
    conf = float(rt.get("confidence", 0.88))
    silenced_ms = int(rt.get("silence_ms", 0) or 0)
    prev_preset = rt.get("prev_preset", "normal_close") or "normal_close"
    repeat = int(rt.get("prev_repeat_count", 0) or 0)
    duplicate = bool(rt.get("duplicate_evidence", False))

    mod = 1.0 + 0.12 * shared_hist + 0.18 * (persona_exp - 1.0)
    eff_oi = max(0.0, min(1.0, base_oi * mod))
    role = occ_role(dom, eff_oi)
    if sec in ("fear", "distress") and sec_i >= base_oi * 0.8 and role in ("joy_peak", "giggle_laugh"):
        role = "gentle_smile"
    elif sec == "joy" and sec_i >= 0.65 and dom == "disappointment":
        role = "giggle_laugh"
    if not utt and afterglow >= 0.18 and not topic_changed:
        role = "gentle_smile"
    ctx = {"activity": act, "character_utterance": utt, "user_utterance": user_utt,
           "occ_intensity": eff_oi, "runtime": rt}
    abstained = False
    reason = "occ_base"
    if use_guard:
        role, abstained, reason = evaluate_guard(ctx, role)
    # Post-guard nuance modulation (safety preserving): only if not abstained and not empathy/calm.
    guard_quiet = reason.startswith("guard:empathy") or reason.startswith("guard:study") or abstained
    if not guard_quiet and role not in ("calm_empathy", "calm_talk") and act not in ("勉強", "読書"):
        if use_intensity and (sleepiness >= 0.72 or energy <= 0.28) and role in ("neutral_idle", "gentle_smile"):
            role = "sleepy_relaxed"; reason += "+fatigue_calm"
        if use_memory:
            if familiarity >= 0.72 and shared_hist >= 0.30 and role == "gentle_smile" and eff_oi >= 0.50:
                role = "joy_peak"; reason += "+mem_warm_peak"
            elif familiarity >= 0.72 and shared_hist >= 0.30 and role == "neutral_talk" and float(rt.get("mood_valence", 0.0)) >= 0.25:
                role = "gentle_smile"; reason += "+mem_warm_smile"
            elif familiarity <= 0.25 and role in ("joy_peak", "giggle_laugh", "smug_playful"):
                role = "gentle_smile"; reason += "+mem_polite"
            elif shared_hist <= -0.35 and role == "gentle_smile":
                role = "neutral_talk"; reason += "+mem_guarded"
        if use_persona:
            if persona_exp <= 0.78:
                if role in ("joy_peak", "giggle_laugh"):
                    role = "gentle_smile"; reason += "+persona_calm"
                elif role == "shock_peak":
                    role = "surprise_mild"; reason += "+persona_calm"
                elif role == "angry_firm":
                    role = "tsukkomi_dry"; reason += "+persona_calm"
            elif persona_exp >= 1.22:
                if role == "gentle_smile" and eff_oi >= 0.58:
                    role = "joy_peak"; reason += "+persona_lively"
                elif role == "surprise_mild" and eff_oi >= 0.65:
                    role = "shock_peak"; reason += "+persona_lively"

    preset = ROLE_TO_PRESET.get(role, "normal_close")
    # Mode inference from runtime-visible fields.
    if utt:
        mode = "speak"
    elif duplicate:
        mode = "face_only"
    elif afterglow > 0 or bool(rt.get("user_distress", False)) or act in ("アニメ", "YouTube") or act == "雑談":
        # silent expressive reactions/afterglow usually face_only; observe when clearly working/reading
        mode = "face_only"
    else:
        mode = "observe"
    # Quiet focused activities with no utterance are observation, not a speaking reaction.
    if not utt and not duplicate and act in ("勉強", "読書") and not bool(rt.get("user_distress", False)):
        mode = "observe"
    if not utt and not duplicate and act in ("ゲーム", "SNS") and afterglow <= 0 and not bool(rt.get("user_distress", False)):
        mode = "observe"

    continuity = "continue"
    if use_temporal:
        if duplicate:
            preset = prev_preset
            abstained = True
            continuity = "suppress"
            mode = "face_only"
            reason = "gate:duplicate_evidence_suppressed"
        else:
            if topic_changed:
                continuity = "reset"
            if prev_preset in ("shock_scream", "surprise") and dom == "relief":
                preset = "sleepy_calm"; reason += "+soft_landing"
                continuity = "landing"
            if (0 if topic_changed else repeat) >= 3 and preset in ("big_smile", "wink_giggle", "shock_scream", "angry_shout"):
                was_peak = preset in ("big_smile", "wink_giggle")
                preset = "smile_small" if was_peak else "normal_open"
                reason += "+anti_repeat"
                continuity = "soften"
            if not utt and afterglow >= 0.18 and not topic_changed and continuity == "continue":
                continuity = "afterglow"
    else:
        if duplicate:
            preset = prev_preset
            continuity = "suppress"

    # Self-emotion label (mapped from the resulting role/preset + guarded context).
    if reason.startswith("guard:empathy") or reason.startswith("guard:negated_joy") or reason.startswith("guard:contrast_tail_distress"):
        emotion = "empathy"
    elif reason.startswith("guard:distress_speech"):
        emotion = "empathy"
    elif reason.startswith("guard:third_person") or reason.startswith("guard:negated_anger") or reason.startswith("guard:negated_surprise"):
        emotion = "neutral"
    elif reason.startswith("abstain"):
        emotion = "neutral" if mode == "speak" else "empathy"
    elif mode == "observe" and act in ("勉強", "読書") and not bool(rt.get("user_distress", False)):
        emotion = "concentration"
    elif mode in ("face_only", "observe") and afterglow >= 0.18 and not bool(rt.get("user_distress", False)):
        emotion = "joy" if preset in ("smile_small", "normal_open") else "empathy"
    elif mode in ("face_only", "observe") and not utt and not bool(rt.get("user_distress", False)):
        emotion = "sleepy" if sleepiness >= 0.72 else "concentration"
    elif preset == "shy_happy":
        emotion = "gratitude" if any(x in (user_utt + utt) for x in ("ありがと", "助かり", "お礼", "おめでと")) else "shy"
    elif preset == "jito_tsukkomi":
        emotion = "frustration"
    elif preset == "smile_small":
        emotion = "relief" if any(x in (user_utt + utt) for x in ("よかった", "安心", "ほっと", "セーフ", "助かった", "見つか")) else "joy"
    elif preset == "normal2_open":
        emotion = "concentration" if any(x in utt for x in ("整理", "確認", "考え", "見てみ")) else ("empathy" if reason.startswith("guard:") and not reason.startswith("guard:third") else "neutral")
    elif preset in ("normal_open", "normal_close", "normal2_close"):
        emotion = ROLE_EMOTION[PRESET_TO_ROLE.get(preset, "neutral_idle")]
    else:
        emotion = ROLE_EMOTION[PRESET_TO_ROLE.get(preset, "neutral_idle")]
    # specific quiet/empathetic labels
    if preset == "normal2_close":
        emotion = "concentration" if (mode == "observe" and act in ("勉強", "読書") and not bool(rt.get("user_distress", False))) else "empathy"
    elif preset == "sleepy_calm" and act in ("雑談", "YouTube", "読書") and not bool(rt.get("user_distress", False)):
        emotion = "sleepy" if any(x in (user_utt + utt + row.get("situation", "")) for x in ("深夜", "眠", "ふぁ", "休", "余韻", "落ち着")) else "relief"
    elif preset == "smile_small" and mode == "speak" and any(x in utt for x in ("ふふ", "照れ")):
        emotion = "amusement"
    if reason.startswith("guard:playful"):
        emotion = "amusement"
    if reason.startswith("guard:irony"):
        emotion = "frustration"
    if reason.startswith("guard:metaphor_laugh") or reason.startswith("guard:joke_laugh"):
        emotion = "amusement"
    if reason.startswith("guard:relief") or reason.startswith("guard:contrast_tail_relief"):
        emotion = "relief"
    if reason.startswith("guard:shy") or reason.startswith("guard:double_negation_warm"):
        emotion = "shy" if "double_neg" in reason else "gratitude"
    if reason.startswith("guard:smug") or reason.startswith("guard:joke_smug"):
        emotion = "smug"
    if reason.startswith("guard:anger") or reason.startswith("guard:serious_anger"):
        emotion = "anger"
    if reason.startswith("guard:alarm") or reason.startswith("guard:surprise"):
        emotion = "surprise"
    if reason.startswith("guard:panic"):
        emotion = "fear"
    if reason.startswith("guard:confused"):
        emotion = "confusion"
    if reason.startswith("guard:insight") or reason.startswith("guard:question") or reason.startswith("guard:contrast_tail_question"):
        emotion = "curiosity"
    if reason.startswith("guard:joy_peak") or reason.startswith("guard:joy_mild") or reason.startswith("guard:contrast_tail_positive"):
        emotion = "joy"
    if reason.startswith("guard:sleepy"):
        emotion = "sleepy"
    if reason.startswith("guard:third_person"):
        emotion = "neutral" if mode == "speak" else "empathy"

    # Target heuristic (runtime text/structure only, no labels).
    if mode == "observe" and act in ("勉強", "読書") and not bool(rt.get("user_distress", False)):
        target = "none"
    elif RE_QUOTE_REPORT.search(utt) or RE_THIRD_PERSON.search(utt) or (RE_THIRD_CUE.search(user_utt) and not bool(rt.get("user_distress", False))):
        target = "third_person"
    elif bool(rt.get("user_distress", False)) or any(x in user_utt for x in ("ありがとう", "ありがと", "おめでとう", "ごめん", "よろしく", "誕生日")):
        target = "user"
    elif (shared_hist >= 0.3 or familiarity >= 0.72 or RE_MEMORY_CUE.search(user_utt) or RE_MEMORY_CUE.search(utt) or rel.get("shared_history_note")):
        # avoid classifying generic "また" as shared history when the user is angry at a third party
        target = "shared_history"
    elif RE_LOOKUP.search(user_utt) and not RE_THIRD_PERSON.search(utt):
        target = "object"
    elif act in ("SNS", "YouTube", "勉強", "読書") and mode == "speak" and not RE_GREETING.search(user_utt):
        target = "object"
    else:
        target = "event"

    # Intensity and confidence: calibrated heuristic, not oracle.
    intensity = max(0.15, min(1.0, eff_oi))
    if abstained:
        intensity = min(intensity, 0.35)
    if mode in ("face_only", "observe"):
        intensity = min(intensity, 0.55)
    pred_conf = conf
    if abstained:
        pred_conf = min(pred_conf, 0.4)
    if not utt:
        pred_conf = min(pred_conf, 0.55)

    return {
        "preset": preset,
        "gesture": MOTION_BY_PRESET.get(preset, "idle"),
        "emotion": emotion,
        "emotion_intensity": round(intensity, 3),
        "target": target,
        "mode": mode,
        "continuity": continuity,
        "abstained": bool(abstained),
        "confidence": round(pred_conf, 3),
        "reason": reason,
        "extra_api_calls": 0,
    }
