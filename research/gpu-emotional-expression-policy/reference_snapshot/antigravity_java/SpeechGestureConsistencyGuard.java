package dev.muse.plus;

import java.util.regex.Pattern;

/**
 * General linguistic/pragmatic Phase C speech-gesture consistency guard (zero API calls, pure Java).
 * Works directly on natural Japanese utterances and context WITHOUT requiring oracle utterance_intent
 * or mood_label shortcuts.
 *
 * <p>Handles:</p>
 * <ul>
 *   <li>Uncertainty / contested claims (TruthMaintenanceLayer)</li>
 *   <li>User distress &amp; indirect/euphemistic sadness/exhaustion</li>
 *   <li>Study / reading quiet observation</li>
 *   <li>Quotation &amp; third-person attribution</li>
 *   <li>Contrastive clause splitting (AけどB / Aが、B / AのにB / Aでも、B)</li>
 *   <li>Double negation vs plain negation (e.g. 嬉しくないわけじゃない vs 嬉しくない)</li>
 *   <li>General irony/sarcasm (hyperbole + failure/mistake context) &amp; playful softening</li>
 * </ul>
 */
final class SpeechGestureConsistencyGuard {
    static final double ABSTAIN_CONFIDENCE_MIN = 0.45;

    // Contrastive clause splitters — concluding clause carries primary pragmatic stance
    private static final Pattern RE_CONTRAST_SPLIT = Pattern.compile(
            "(?:けれども|けれど|けど、?|ものの、?|のに、?|ですが、?|ますが、?|ただ、|でも、|しかし、|一方で、)");

    // Double negation (mild positive / shy / reluctant concession)
    private static final Pattern RE_DOUBLE_NEG_POS = Pattern.compile(
            "(嬉し|うれし|楽し|たのし|ありがた|悪く)(?:く)?(?:ない|なく)(?:わけじゃ(?:ない|ありません)|わけではない|こともない|はずはない)");
    private static final Pattern RE_DOUBLE_NEG_ANGER = Pattern.compile(
            "(怒っ|腹が立)(?:てない|ていない)(?:わけじゃ(?:ない|ありません)|わけではない)");

    // Plain negation scoped to emotion stem (Note: 許せません is emphatic ANGER, NOT negated anger!)
    private static final Pattern RE_NEG_JOY = Pattern.compile(
            "(嬉し|うれし|楽し|たのし|面白|おもしろ|喜|ありがた)(?:く(?:ない|なかった|ありません|はな)|じゃ(?:ない|なかった)|では(?:ない|なかった)|えない|えなかった|くもな)");
    private static final Pattern RE_NEG_ANGER = Pattern.compile(
            "(怒っ|おこっ|腹が立|キレ)(?:て(?:は)?(?:ない|いない|なかった)|ない|なかった|ません)");
    private static final Pattern RE_NEG_FEAR = Pattern.compile(
            "(怖|こわ|恐ろ|不安|焦|ビビ)(?:く(?:ない|なかった|はな)|じゃ(?:ない|なかった)|って(?:は)?(?:ない|いない|なかった)|くない)");
    private static final Pattern RE_NEG_SURP = Pattern.compile(
            "(驚|びっくり|ショック)(?:い?て|して)(?:は)?(?:いない|ない|なかった)|(?:驚|びっくり|ショック)(?:しなかった|じゃ(?:ない|なかった)|はしない)");

    // Quotation & third-person attribution (allows optional subject between と and reporting verb: 「…」と主人公が言って)
    private static final Pattern RE_QUOTE_REPORT = Pattern.compile(
            "(「[^」]+」|『[^』]+』).{0,18}(?:と|って)(?:[^。！？]{0,8}が)?(?:言っ|言え|書い|叫ん|反応|感想|評価|コメント|台詞|いう台詞)");
    private static final Pattern RE_THIRD_PERSON = Pattern.compile(
            "(彼は|彼女は|あの子は|友達は|友人は|同僚は|相手(?:チーム|側)?は|主人公は|登場人物は|キャラは|先輩は|後輩は|みんなは|視聴者は|コメント欄は).{0,22}(怒|嬉|喜|悲|泣|びっく|驚|焦|笑|落ち込|怖|不安|悔し|満足|安心)");

    // Hyperbolic irony / sarcasm (praise word co-occurring with failure / repetition / self-own)
    private static final Pattern RE_IRONY_PRAISE = Pattern.compile("(さすが|完璧|見事|革命的|天才|安定の|プロ|素晴らし|最高)");
    private static final Pattern RE_IRONY_FAIL = Pattern.compile("(ミス|失敗|自爆|迷子|同じ罠|落下|落ち|全滅|壊|バグ|\\d+回目|何度目|やり直|迷い込|またか|フラグ)");

    // Playful softening / banter / tsukkomi (avoid matching normal verb 笑って inside non-joking clauses)
    private static final Pattern RE_PLAYFUL = Pattern.compile("(?:[笑ｗw]+$|冗談|なんてね|なんちゃって|ぷっ|くすっ|やれやれ|いやいや|待ってよぉ|ずるいぞ)");

    // Indirect / euphemistic distress & consolation
    private static final Pattern RE_DISTRESS = Pattern.compile(
            "(つらい|辛い|悲し|寂し|怪我|大変でしたね|無理しすぎ|無理しない|惜しかった|胸がいっぱい|心配|不安|しんどい|疲れた|報われな|落ち込|静かにしてたい|見なかったことに|心が折れ|うまくいかず|泣きそう|悔しいです|大丈夫じゃない|気が重い|切ない|悲報|入院|別れ|失っ|話題が変わ)");

    // Metaphor laugh overriding residual negative words
    private static final Pattern RE_METAPHOR_LAUGH = Pattern.compile(
            "(腹(?:筋|が)|お腹が)(?:痛い|崩壊|よじれ).{0,8}笑|死ぬほど笑|笑いすぎ|爆笑|あはは|わはは|ははは");

    // Natural utterance stance cues
    private static final Pattern RE_RELIEF = Pattern.compile("(安心|ほっと|よかった|セーフ|無事|助かった|落ち着き|ひと安心|お疲れさま)");
    private static final Pattern RE_SHY = Pattern.compile("(照れ|はずかし|恥ずかし|褒められ|ありがと|助かりました|えへへ)");
    private static final Pattern RE_SMUG = Pattern.compile("(ふふん|朝飯前|お手の物|計算どおり|計算通り|任せて|ドヤ|完璧すぎ)");
    private static final Pattern RE_INSIGHT = Pattern.compile("(つながっ|布石|伏線|描写|公式|解きやす|なるほど|そういうこと|気づき|発見|ポイント|推理|考察)");
    private static final Pattern RE_SHOCK = Pattern.compile("(きゃあ|ぎゃあ|うわっ！？|うそっ！？|待って！？|危ない！|落ちた！|ヤバい！|やばい！|えっ！？|！？)");
    private static final Pattern RE_SURPRISE_MILD = Pattern.compile("(えっ、|おっ！|まさか|予想外|びっくり|驚いた|急に|突然)");
    private static final Pattern RE_PANIC = Pattern.compile("(あわわ|冷や汗|焦り|焦っ|ピンチ|どうしよう|まずい|やばい…|待って、)");
    private static final Pattern RE_CONFUSED = Pattern.compile("(追いつきません|意味が分から|よく分か|混乱|カオス|はて？|どういう仕組み|訳が分から|謎すぎ)");
    private static final Pattern RE_JOY_PEAK = Pattern.compile("(やったー|大成功|大勝利|優勝|クリア！|一発で|最高です|最高っ|やったぞ)");
    private static final Pattern RE_JOY_MILD = Pattern.compile("(嬉しい|うれしい|楽しい|たのしい|いい感じ|順調|よかったですね|かわいい|可愛い|素敵|おはよう|こんにちは)");
    private static final Pattern RE_ANGER_SERIOUS = Pattern.compile("(許せません|許せない|ひどいです|理不尽|抗議|腹が立ち|絶対にダメ|不誠実|最低です|ズルい)");
    private static final Pattern RE_SLEEPY = Pattern.compile("(ふぁ|眠い|ねむい|うとうと|おやすみ|まったり|ゆっくり休み|深夜)");
    private static final Pattern RE_QUESTION = Pattern.compile("(ですか？|ますか？|かな？|どう思|なんで|どうして|なぜ|ですか\\?|\\?$)");
    private static final Pattern RE_HESITANT = Pattern.compile("(はっきり確認|見えていない|分からない|わかりません|もう少し見て|誤認|勘違い|不確か|判断でき)");

    record GuardResult(String role, boolean abstained, String reason) {}

    private SpeechGestureConsistencyGuard() {}

    static GuardResult check(PsdEmotionExpressionAdapter.Context ctx, String candidateRole) {
        return check(ctx, candidateRole, true);
    }

    static GuardResult check(PsdEmotionExpressionAdapter.Context ctx, String candidateRole, boolean enabled) {
        String role = (candidateRole == null || candidateRole.isEmpty()) ? "neutral_idle" : candidateRole;
        String utt = ctx.utterance == null ? "" : ctx.utterance;
        String userUtt = ctx.userUtterance == null ? "" : ctx.userUtterance;
        String act = ctx.activity == null ? "" : ctx.activity;
        String humor = ctx.humorMode == null ? "none" : ctx.humorMode;
        String intent = ctx.utteranceIntent == null ? "" : ctx.utteranceIntent;

        if (!enabled) {
            return new GuardResult(role, false, "guard_disabled");
        }

        // 1. Uncertainty / contested / hesitant recognition abstention
        if (ctx.contested || ctx.confidence < ABSTAIN_CONFIDENCE_MIN || RE_HESITANT.matcher(utt).find()) {
            return new GuardResult(utt.isEmpty() ? "neutral_idle" : "calm_talk",
                    true, "abstain:low_confidence_or_contested");
        }

        // 2. Study / reading quiet observation (unless user distress requires empathy)
        if (("勉強".equals(act) || "読書".equals(act)) && !ctx.userDistress) {
            return new GuardResult(utt.isEmpty() ? "calm_empathy" : "calm_talk",
                    false, "guard:study_reading_quiet");
        }

        // 3. Explicit user distress or indirect euphemistic distress in user/AI utterance
        boolean userSad = !userUtt.isEmpty() && RE_DISTRESS.matcher(userUtt).find() && !RE_METAPHOR_LAUGH.matcher(userUtt).find();
        if (ctx.userDistress || userSad
                || "console".equals(intent) || "empathy".equals(intent)
                || "sadness".equals(intent) || "encourage".equals(intent)) {
            return new GuardResult(utt.isEmpty() ? "calm_empathy" : "calm_talk",
                    false, "guard:empathy_protection");
        }

        // 4. Quotation & third-person attribution (must precede own-emotion rules!)
        if (RE_QUOTE_REPORT.matcher(utt).find()
                || RE_THIRD_PERSON.matcher(utt).find()
                || "quote".equals(intent) || "third_person".equals(intent)) {
            return new GuardResult(utt.isEmpty() ? "neutral_idle" : "neutral_talk",
                    false, "guard:third_person_or_quote");
        }

        // 5. Contrastive clause focus: examine concluding clause first when utterance contains AけどB / AのにB
        String[] clauses = RE_CONTRAST_SPLIT.split(utt);
        String tail = clauses.length > 1 ? clauses[clauses.length - 1].trim() : utt;
        boolean hasContrast = clauses.length > 1 && !tail.isEmpty();

        // 6. Double negation (before plain negation!)
        if (RE_DOUBLE_NEG_POS.matcher(utt).find()) {
            return new GuardResult("shy_happy", false, "guard:double_negation_warm");
        }
        if (RE_DOUBLE_NEG_ANGER.matcher(utt).find()) {
            return new GuardResult("tsukkomi_dry", false, "guard:double_negation_mild_anger");
        }

        // 7. Plain negation guards (scoped over tail clause or full utterance)
        String negTarget = hasContrast ? tail : utt;
        if (RE_NEG_JOY.matcher(negTarget).find() || (!hasContrast && RE_NEG_JOY.matcher(utt).find())) {
            return new GuardResult(utt.isEmpty() ? "calm_empathy" : "calm_talk",
                    false, "guard:negated_joy");
        }
        if (RE_NEG_ANGER.matcher(negTarget).find()) {
            return new GuardResult(utt.isEmpty() ? "neutral_idle" : "neutral_talk",
                    false, "guard:negated_anger");
        }
        if (RE_NEG_FEAR.matcher(negTarget).find()) {
            return new GuardResult(utt.isEmpty() ? "neutral_idle" : "neutral_talk",
                    false, "guard:negated_fear");
        }
        if (RE_NEG_SURP.matcher(negTarget).find()) {
            return new GuardResult(utt.isEmpty() ? "neutral_idle" : "neutral_talk",
                    false, "guard:negated_surprise");
        }

        // 8. Metaphor laugh overrides sad residue
        if (RE_METAPHOR_LAUGH.matcher(utt).find()) {
            return new GuardResult("giggle_laugh", false, "guard:metaphor_laugh");
        }

        // 9. Contrastive concluding distress / worry / relief overrides leading praise/joy
        if (hasContrast) {
            if (RE_DISTRESS.matcher(tail).find() || RE_PANIC.matcher(tail).find()) {
                return new GuardResult("calm_talk", false, "guard:contrast_tail_distress");
            }
            if (RE_RELIEF.matcher(tail).find()) {
                return new GuardResult("sleepy_relaxed", false, "guard:contrast_tail_relief");
            }
            if (RE_QUESTION.matcher(tail).find() || RE_CONFUSED.matcher(tail).find()) {
                return new GuardResult("question_curious", false, "guard:contrast_tail_question");
            }
            if (RE_METAPHOR_LAUGH.matcher(tail).find() || RE_JOY_MILD.matcher(tail).find()) {
                return new GuardResult("gentle_smile", false, "guard:contrast_tail_positive");
            }
        }

        // 10. General irony / sarcasm (hyperbole + failure/mistake context)
        boolean ironic = "irony".equals(humor)
                || (RE_IRONY_PRAISE.matcher(utt).find() && RE_IRONY_FAIL.matcher(utt + " " + userUtt).find());
        if (ironic && !ctx.humorSerious) {
            return new GuardResult("tsukkomi_dry", false, "guard:irony_sarcasm");
        }

        // 11. Humor / playful banter / tsukkomi prevents genuine angry_shout or inappropriate peak joy on teasing
        if ("joke".equals(humor) || "tsukkomi".equals(humor) || RE_PLAYFUL.matcher(utt).find()) {
            if ("angry_firm".equals(role) || "shock_peak".equals(role)
                    || "playful_angry".equals(intent) || "tsukkomi".equals(intent) || "dry_tease".equals(intent)
                    || utt.contains("ずるい") || utt.contains("やれやれ") || utt.contains("なんてね")) {
                return new GuardResult("tsukkomi_dry", false, "guard:playful_vs_anger");
            }
            if (RE_SMUG.matcher(utt).find() || "joke_smug".equals(intent)) {
                return new GuardResult("smug_playful", false, "guard:joke_smug");
            }
            if (RE_METAPHOR_LAUGH.matcher(utt).find() || "joke_laugh".equals(intent)) {
                return new GuardResult("giggle_laugh", false, "guard:joke_laugh");
            }
            return new GuardResult(role, false, "humor_aligned");
        }

        // 12. Distress/empathy text in AI utterance
        if (RE_DISTRESS.matcher(utt).find()) {
            return new GuardResult(utt.isEmpty() ? "calm_empathy" : "calm_talk",
                    false, "guard:distress_speech");
        }

        // 13. Pragmatic surface cues (works even when utteranceIntent is empty!)
        if (!utt.isEmpty()) {
            if (RE_RELIEF.matcher(utt).find() || "relief".equals(intent)) {
                return new GuardResult("sleepy_relaxed", false, "guard:relief_speech");
            }
            if (RE_SLEEPY.matcher(utt).find()) {
                return new GuardResult("sleepy_relaxed", false, "guard:sleepy_calm");
            }
            if (RE_SHY.matcher(utt).find() || "shy_thanks".equals(intent) || "thanks".equals(intent)) {
                return new GuardResult("shy_happy", false, "guard:shy_gratitude");
            }
            if (RE_SMUG.matcher(utt).find() || "proud".equals(intent)) {
                return new GuardResult("smug_playful", false, "guard:smug_cue");
            }
            if (RE_ANGER_SERIOUS.matcher(utt).find() || "anger".equals(intent)) {
                return new GuardResult("angry_firm", false, "guard:serious_anger");
            }
            if (RE_SHOCK.matcher(utt).find() || "alarm".equals(intent)) {
                return new GuardResult("shock_peak", false, "guard:alarm_cue");
            }
            if (RE_PANIC.matcher(utt).find() || "panic".equals(intent)) {
                return new GuardResult("panic_sweat", false, "guard:panic_cue");
            }
            if (RE_CONFUSED.matcher(utt).find()) {
                return new GuardResult("confused_chaos", false, "guard:confused_cue");
            }
            if (RE_JOY_PEAK.matcher(utt).find() || "celebrate".equals(intent)) {
                return new GuardResult("joy_peak", false, "guard:joy_peak_cue");
            }
            if (RE_INSIGHT.matcher(utt).find() || "insight".equals(intent)) {
                return new GuardResult(ctx.occIntensity >= 0.55 ? "excited_focus" : "calm_talk",
                        false, "guard:insight");
            }
            if (RE_SURPRISE_MILD.matcher(utt).find()) {
                return new GuardResult("surprise_mild", false, "guard:surprise_cue");
            }
            if (RE_QUESTION.matcher(utt).find() && !"gentle_smile".equals(role)) {
                return new GuardResult("question_curious", false, "guard:question");
            }
            if (RE_JOY_MILD.matcher(utt).find() || "joy_mild".equals(intent)) {
                return new GuardResult("gentle_smile", false, "guard:joy_mild_cue");
            }
            // Optional legacy intent hints (kept non-essential)
            switch (intent) {
                case "analyze": return new GuardResult("calm_talk", false, "guard:analyze");
                case "laugh":
                case "laugh_loss": return new GuardResult("giggle_laugh", false, "guard:laugh");
                case "excited_surprise": return new GuardResult("excited_focus", false, "guard:excited_surprise");
                case "mixed_win_tense": return new GuardResult("gentle_smile", false, "guard:mixed_win_tense");
                case "ack":
                case "inform": return new GuardResult("neutral_talk", false, "guard:neutral_speech");
                default: break;
            }
        }

        // 14. Silent moderation
        if (utt.isEmpty()) {
            if (ctx.continuityAfterglow >= 0.18) {
                return new GuardResult("gentle_smile", false, "afterglow:silent_smile");
            }
            return new GuardResult("neutral_idle", false, "silent:calm_idle");
        }
        return new GuardResult(role, false, "aligned");
    }
}
