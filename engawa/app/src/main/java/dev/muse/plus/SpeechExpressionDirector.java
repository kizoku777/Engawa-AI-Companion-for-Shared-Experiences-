package dev.muse.plus;

/**
 * Pure Java choreographer separating body reaction timing from speech bubble presentation
 * (Phase 6) and defining the clean read-only boundary to Character Animation Engine V2.
 *
 * <p>Design invariants:</p>
 * <ul>
 *   <li>Body reactions fire at t = 0 ms without waiting for speech/LLM responses.</li>
 *   <li>Staged conversational beats (A: Game fail, B: Game win, C: Anime insight,
 *       D: Emotional scene, E: Study quiet) keep body and bubble naturally timed.</li>
 *   <li>Emergency observation stop or user speech bumps {@code generation} immediately,
 *       cancelling any pending delayed bubble or late API response so stale text never appears.</li>
 *   <li>Lip-sync protection flag prevents body actions from overriding active mouth animation.</li>
 *   <li>Zero new LLM calls, zero new policy models, and zero edits to Animation V2 internals.</li>
 * </ul>
 */
final class SpeechExpressionDirector {
    enum Scenario {
        DEFAULT,
        GAME_FAIL,      // A: 驚く -> 一瞬の間 -> 横目・首傾き -> 短いツッコミ -> 微笑み
        GAME_WIN,       // B: 即時の喜び -> 大きな身体反応 -> 短い祝福 -> 喜びの余韻
        ANIME_INSIGHT,  // C: 画面へ集中 -> 考え込む -> 短い考察 -> 通常視聴へ復帰
        EMOTIONAL_SCENE,// D: 静かな表情変化 -> 短い共感 -> 余韻
        STUDY_QUIET     // E: 静かな身体反応 -> 必要な場面のみ会話
    }

    /**
     * Immutable boundary DTO consumable by both legacy {@link BodyMotion}/{@link EmbodiedBody}
     * and the separate Animation V2 {@code CharacterAnimationPhase14Adapter} without coupling.
     */
    record EmbodiedUxCue(
            long generation,
            Scenario scenario,
            SpeechBubbleStyle.Emotion emotion,
            String immediateBodyClip,
            String followUpBodyClip,
            long followUpBodyDelayMs,
            long bubbleLeadDelayMs,
            long afterglowMs,
            boolean lipsyncProtected,
            String afterglowExpression
    ) {}

    private long generation = 1L;
    private boolean emergencyStopped;
    private boolean userSpeaking;

    synchronized long currentGeneration() {
        return generation;
    }

    synchronized boolean isEmergencyStopped() {
        return emergencyStopped;
    }

    synchronized boolean isUserSpeaking() {
        return userSpeaking;
    }

    /** Called when user starts talking or typing: cancels queued spontaneous beats immediately. */
    synchronized long onUserSpeaking(boolean speaking) {
        this.userSpeaking = speaking;
        if (speaking) generation++;
        return generation;
    }

    /** Called on emergency observation stop / wipe: invalidates all delayed bubbles & API callbacks. */
    synchronized long onEmergencyStop() {
        this.emergencyStopped = true;
        return ++generation;
    }

    /** Re-arms director when user explicitly resumes a session. */
    synchronized long onResumeSession() {
        this.emergencyStopped = false;
        this.userSpeaking = false;
        return ++generation;
    }

    /** Returns true ONLY if the cue still belongs to the active, un-interrupted generation. */
    synchronized boolean canDeliver(long cueGeneration, boolean isUserReply) {
        if (cueGeneration != generation) return false;
        if (emergencyStopped && !isUserReply) return false;
        if (userSpeaking && !isUserReply) return false;
        return true;
    }

    /** Maps scenario + emotion into an independent body/bubble timeline cue. */
    synchronized EmbodiedUxCue plan(Scenario scenario, SpeechBubbleStyle.Emotion emotion,
                                    boolean activeSpeechOutput, boolean reducedMotion) {
        Scenario sc = scenario == null ? Scenario.DEFAULT : scenario;
        SpeechBubbleStyle.Emotion em = emotion == null ? SpeechBubbleStyle.Emotion.NORMAL : emotion;
        long gen = generation;

        if (reducedMotion) {
            return new EmbodiedUxCue(gen, sc, em, em.defaultBodyClip, "", 0L, 0L, 0L,
                    activeSpeechOutput, "idle");
        }

        return switch (sc) {
            case GAME_FAIL -> new EmbodiedUxCue(
                    gen, sc,
                    em == SpeechBubbleStyle.Emotion.NORMAL ? SpeechBubbleStyle.Emotion.TSUKKOMI : em,
                    "surprise",      // 0 ms: immediate shock
                    "head_shake",    // 180 ms: side-glance / tilt
                    180L,
                    240L,            // short beat before tsukkomi bubble
                    900L,            // gentle smile afterglow
                    activeSpeechOutput,
                    "happy");
            case GAME_WIN -> new EmbodiedUxCue(
                    gen, sc, SpeechBubbleStyle.Emotion.JOY,
                    "win",           // 0 ms: immediate celebration
                    "laugh",         // 220 ms: follow-up joy
                    220L,
                    90L,             // quick congratulatory bubble
                    1200L,
                    activeSpeechOutput,
                    "happy");
            case ANIME_INSIGHT -> new EmbodiedUxCue(
                    gen, sc, SpeechBubbleStyle.Emotion.INSIGHT,
                    "curious_lean",  // 0 ms: lean toward screen
                    "interesting",   // 200 ms: thoughtful posture
                    200L,
                    300L,            // thoughtful lead-in before insight bubble
                    1100L,
                    activeSpeechOutput,
                    "idle");
            case EMOTIONAL_SCENE -> new EmbodiedUxCue(
                    gen, sc, SpeechBubbleStyle.Emotion.SAD,
                    "moved",         // 0 ms: quiet emotional shift
                    "emotional_silence",
                    240L,
                    280L,            // gentle beat before empathy bubble
                    1500L,
                    activeSpeechOutput,
                    "relaxed");
            case STUDY_QUIET -> new EmbodiedUxCue(
                    gen, sc, em,
                    "read",          // 0 ms: quiet study presence
                    "nod",
                    260L,
                    220L,
                    600L,
                    activeSpeechOutput,
                    "relaxed");
            case DEFAULT -> new EmbodiedUxCue(
                    gen, sc, em,
                    em.defaultBodyClip,
                    "",
                    0L,
                    em.beatDelayMs,
                    em.afterglowMs,
                    activeSpeechOutput,
                    "idle");
        };
    }

    /** Classifies an activity + event string into one of the 5 canonical Phase 6 scenarios. */
    static Scenario inferScenario(String activity, String event, SpeechBubbleStyle.Emotion emotion) {
        String act = activity == null ? "" : activity;
        String ev = event == null ? "" : event;
        if (ev.contains("lose") || ev.contains("loss") || ev.contains("fail")) return Scenario.GAME_FAIL;
        if (ev.contains("win") || ev.contains("victory")) return Scenario.GAME_WIN;
        if (act.contains("勉強") || act.equalsIgnoreCase("study")) return Scenario.STUDY_QUIET;
        if (emotion == SpeechBubbleStyle.Emotion.INSIGHT || ev.contains("foreshadow") || ev.contains("predict")) {
            return Scenario.ANIME_INSIGHT;
        }
        if (emotion == SpeechBubbleStyle.Emotion.SAD || ev.contains("moved") || ev.contains("emotional")) {
            return Scenario.EMOTIONAL_SCENE;
        }
        return Scenario.DEFAULT;
    }
}
