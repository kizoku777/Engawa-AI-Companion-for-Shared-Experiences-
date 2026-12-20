package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;

/**
 * Phase 17 unified speech/body arbitration. Decides among normal conversation, spontaneous reflection,
 * joke/tsukkomi, inside joke, silent body reaction and quiet observation. User turns always keep the normal
 * conversation reply. Proactive speech (including humor and reflection) is suppressed during video explanation,
 * user speech, focus/study, tense or serious scenes, quiet preference and while a bubble is busy; suppressed
 * humor still falls back to an existing silent body reaction where appropriate. Pure Java, no API call.
 */
final class SpeechArbitration {
    enum Channel {
        NORMAL_CONVERSATION, SPONTANEOUS_REFLECTION, JOKE_TSUKKOMI, INSIDE_JOKE, SILENT_BODY_REACTION, QUIET_OBSERVATION
    }

    record Candidate(Channel channel, String text, String bodyId, double value, String reason) {}

    record Input(boolean userTurn, boolean userSpeaking, boolean mediaExplanation, boolean focused,
                 boolean quietPreferred, boolean tense, boolean serious, boolean bubbleBusy,
                 double reflectionValue, String reflectionText, String reflectionBody, String reflectionTarget,
                 double jokeValue, String jokeText, String jokeBody,
                 double insideJokeValue, String insideJokeText, String insideJokeBody,
                 boolean silentTsukkomi, String legacyAction, String legacyText, String legacyAnimation,
                 String emotion) {}

    record Outcome(Channel channel, String text, String animation, String reason, String targetKey,
                   List<String> suppressed, boolean changedFromLegacy) {}

    static final double REFLECTION_THRESHOLD = 0.55, JOKE_THRESHOLD = 0.58, INSIDE_JOKE_THRESHOLD = 0.55;

    private SpeechArbitration() {}

    static boolean legacyEmits(String action) {
        return action != null && switch (action) {
            case "SPEAK", "SHORT_REACTION", "QUESTION", "BUBBLE_ONLY" -> true;
            default -> false;
        };
    }

    static Outcome arbitrate(Input in) {
        List<String> suppressed = new ArrayList<>();
        if (in == null) return new Outcome(Channel.QUIET_OBSERVATION, "", "idle_alive", "no_input", "", suppressed, false);
        String legacyAnim = valid(in.legacyAnimation());
        boolean legacySpeech = legacyEmits(in.legacyAction()) && !blank(in.legacyText());
        String legacyAction = in.legacyAction() == null ? "SILENCE" : in.legacyAction();

        if (in.userTurn()) {
            if (in.reflectionValue() >= REFLECTION_THRESHOLD) suppressed.add("reflection:user_turn");
            if (in.jokeValue() > 0) suppressed.add("joke:user_turn");
            if (in.insideJokeValue() > 0) suppressed.add("inside_joke:user_turn");
            return new Outcome(Channel.NORMAL_CONVERSATION, in.legacyText() == null ? "" : in.legacyText(),
                    legacyAnim.isEmpty() ? "idle_alive" : legacyAnim, "user_turn_reply_preserved", "", suppressed, false);
        }

        boolean suppressReflection = false, suppressJoke = false, suppressInside = false;
        String hardReason = "";
        if (in.userSpeaking()) { hardReason = "user_speaking"; suppressReflection = suppressJoke = suppressInside = true; }
        else if (in.mediaExplanation()) { hardReason = "video_explanation"; suppressReflection = suppressJoke = suppressInside = true; }
        else if (in.focused()) { hardReason = "focus"; suppressReflection = suppressJoke = suppressInside = true; }
        else if (in.tense()) { hardReason = "tense_scene"; suppressReflection = suppressJoke = suppressInside = true; }
        else if (in.serious()) { hardReason = "serious_context"; suppressJoke = suppressInside = true; }
        else if (in.quietPreferred()) { hardReason = "quiet_preference"; suppressJoke = suppressInside = true; suppressReflection = true; }
        else if (in.bubbleBusy()) { hardReason = "bubble_busy"; suppressReflection = suppressJoke = suppressInside = true; }
        if (suppressReflection && in.reflectionValue() > 0) suppressed.add("reflection:" + hardReason);
        if (suppressJoke && in.jokeValue() > 0) suppressed.add("joke:" + hardReason);
        if (suppressInside && in.insideJokeValue() > 0) suppressed.add("inside_joke:" + hardReason);

        if (!hardReason.isEmpty()) {
            if ("tense_scene".equals(hardReason) || "user_speaking".equals(hardReason)) {
                String body = valid("emotional_silence");
                if (legacySpeech) suppressed.add("legacy_speech:" + hardReason);
                return new Outcome(Channel.SILENT_BODY_REACTION, "", body, hardReason, "", suppressed,
                        legacySpeech || !body.equals(legacyAnim));
            }
            if ("video_explanation".equals(hardReason) || "focus".equals(hardReason) || "serious_context".equals(hardReason)) {
                String body = legacyAnim.isEmpty() || legacySpeech ? "curious_lean" : legacyAnim;
                if (legacySpeech) suppressed.add("legacy_speech:" + hardReason);
                return new Outcome(Channel.QUIET_OBSERVATION, "", valid(body), hardReason, "", suppressed, legacySpeech);
            }
            // quiet preference or busy bubble: preserve an existing non-speech body gesture; suppress all speech.
            if (legacySpeech) suppressed.add("legacy_speech:" + hardReason);
            if (!legacySpeech && legacyAnim.isEmpty()) legacyAnim = "idle_alive";
            return new Outcome(Channel.QUIET_OBSERVATION, "", valid(legacyAnim), hardReason, "", suppressed, legacySpeech);
        }

        // No hard gate: choose the most valuable Phase 17 candidate above threshold.
        double rv = in.reflectionValue(), jv = in.jokeValue(), iv = in.insideJokeValue();
        boolean hasInside = iv >= INSIDE_JOKE_THRESHOLD && !blank(in.insideJokeText());
        boolean hasJoke = jv >= JOKE_THRESHOLD && !blank(in.jokeText()) && !in.silentTsukkomi();
        boolean hasSilentTsukkomi = in.silentTsukkomi() && jv >= 0.40;
        boolean hasReflection = rv >= REFLECTION_THRESHOLD && !blank(in.reflectionText());

        if (hasInside && iv >= Math.max(jv, rv)) {
            return new Outcome(Channel.INSIDE_JOKE, in.insideJokeText(), valid(firstNonBlank(in.insideJokeBody(), "laugh_shoulder")),
                    "inside_joke_highest_value", "inside_joke", suppressed, true);
        }
        if (hasSilentTsukkomi) {
            return new Outcome(Channel.SILENT_BODY_REACTION, "", valid(firstNonBlank(in.jokeBody(), "emotional_silence")),
                    "silent_tsukkomi", "joke", suppressed, true);
        }
        if (hasJoke && jv >= Math.max(rv, hasInside ? 0 : -1)) {
            return new Outcome(Channel.JOKE_TSUKKOMI, in.jokeText(), valid(firstNonBlank(in.jokeBody(), "laugh_shoulder")),
                    "joke_highest_value", "joke", suppressed, true);
        }
        if (hasReflection) {
            return new Outcome(Channel.SPONTANEOUS_REFLECTION, in.reflectionText(), valid(firstNonBlank(in.reflectionBody(), "curious_lean")),
                    "reflection_highest_value", in.reflectionTarget() == null ? "" : in.reflectionTarget(), suppressed, true);
        }

        // No Phase 17 candidate wins: preserve legacy decision semantics (normal conversation/body/silence).
        if (legacySpeech) {
            return new Outcome(Channel.NORMAL_CONVERSATION, in.legacyText(),
                    legacyAnim.isEmpty() ? "idle_alive" : legacyAnim, "legacy_speech_preserved", "", suppressed, false);
        }
        if (!legacyAnim.isEmpty() && !"idle_alive".equals(legacyAnim)) {
            return new Outcome(Channel.SILENT_BODY_REACTION, "", legacyAnim, "legacy_body_preserved", "", suppressed, false);
        }
        return new Outcome(Channel.QUIET_OBSERVATION, "", "idle_alive", "quiet_observation", "", suppressed, false);
    }

    /** Maps a Phase 17 outcome onto an AutonomyTypes action without inventing a new action vocabulary. */
    static String actionFor(Outcome out, String legacyAction) {
        if (out == null) return legacyAction;
        return switch (out.channel()) {
            case NORMAL_CONVERSATION -> legacyAction == null || legacyAction.isBlank() ? "SPEAK" : legacyAction;
            case JOKE_TSUKKOMI, INSIDE_JOKE -> out.text() != null && out.text().length() <= 18 ? "SHORT_REACTION" : "SPEAK";
            case SPONTANEOUS_REFLECTION -> "SPEAK";
            case SILENT_BODY_REACTION -> "BODY_GESTURE";
            case QUIET_OBSERVATION -> "SILENCE";
        };
    }

    static boolean compatibleWithLegacy(Outcome out) {
        if (out == null) return true;
        switch (out.channel()) {
            case JOKE_TSUKKOMI, INSIDE_JOKE, SPONTANEOUS_REFLECTION -> { return out.changedFromLegacy(); }
            case SILENT_BODY_REACTION, QUIET_OBSERVATION -> { return true; }
            default -> { return true; }
        }
    }

    private static String valid(String anim) {
        if (anim == null || anim.isBlank()) return "idle_alive";
        return AutonomyPersona.ALL_ANIMATIONS.contains(anim) ? anim : "idle_alive";
    }
    private static String firstNonBlank(String a, String b) { return a == null || a.isBlank() ? b : a; }
    private static boolean blank(String s) { return s == null || s.isBlank(); }
}
