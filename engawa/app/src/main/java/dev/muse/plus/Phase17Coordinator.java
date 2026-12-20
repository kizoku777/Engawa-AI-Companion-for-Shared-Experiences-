package dev.muse.plus;

import dev.engawa.policy.SpontaneousSpeechGate;
import dev.engawa.world.Ev;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phase 17 integration coordinator. It is called from the real product execution path ({@link AutonomyHost}
 * step/model hooks and the chat prompt) and only acts when {@link Phase17Flags} resolves to the explicit debug
 * opt-in; LEGACY returns before touching storage and SHADOW only computes numeric diagnostics.
 *
 * <p>Phase 17 no longer carries its own memory ledger, humor engine, reflection ledger or speech gate. It
 * orchestrates the PR #24 unified foundation on top of the Phase 16 SQLite schema v6 Store:
 * {@link SharedExperienceMemory} writes/recalls entries through {@link Store}; derived records go through the
 * Store-backed {@link UnifiedMemoryLedger}; reflection uses {@link ReflectionIntegration} /
 * {@link StructuredReflectionLedger}; humor and inside jokes use {@link UnifiedHumorPolicy} /
 * {@link HumorStateStore} / {@link HumorIntegration}; the final speech/embodied decision uses
 * {@link UnifiedExperienceController} / {@link SpontaneousEmbodiedRouter}; budget stays in
 * {@link UnifiedBudgetGuard}. The coordinator adds only Phase 17-specific bounded personality evolution,
 * shared-experience classification and opt-in orchestration; it never adds a paid API call.</p>
 */
final class Phase17Coordinator {
    record Outcome(Phase17Flags.Mode mode, String channel, String reason, String proposedText,
                   String reflectionText, double reflectionValue, String jokeText, double jokeValue,
                   String insideJokeText, double insideJokeValue, boolean vetoedExternal, boolean replaced,
                   List<String> usedMemoryIds, List<String> vetoes, String hypothesisId) {}

    private static final Pattern QUOTE = Pattern.compile("「([^」]{2,20})」");
    private static final Pattern REJECT_CUE = Pattern.compile("(?s).*((そのネタ|その冗談|その話).*(嫌|やめ|しないで|禁止|不快)|"
            + "もう言わないで|笑えない|つまんないからやめ|そのジョーク.*(嫌|やめ)|不快だからやめ).*");
    private static final Pattern POSITIVE_REACTION = Pattern.compile("(?s).*(ありがとう|助かった|面白かった|おもしろかった|"
            + "楽しかった|また見よう|いいね|好き|最高|なるほど).*");
    private static final Pattern NEGATIVE_REACTION = Pattern.compile("(?s).*(つまらない|つまんない|滑った|寒い|スベった|"
            + "不快|やめて|うるさい|静かにして).*");
    private static final Pattern PREF_STATEMENT = Pattern.compile("(?:私は|わたしは|自分は)?\\s*([^、。！!？?\\s]{1,12}?)(?:が|の方が|のほうが)\\s*(好き|嫌い|苦手|得意)");
    private static final Pattern CAUSAL_RE = Pattern.compile("(だから|なので|のせいで|おかげで|が原因|という理由|理由は)");
    private static final Pattern NEG_WORDS = Pattern.compile("(嫌い|つまらない|つまんない|悪い|失敗|負け|怖い|不快|最悪|微妙|苦手|滑った|寒い|やられた|全滅|ミス)");
    private static final Pattern POS_WORDS = Pattern.compile("(好き|面白い|おもしろい|良い|いい|楽しい|勝利|成功|すごい|感動|おかしい|嬉しい|安心|納得|クリア|逆転)");
    private static final Pattern DISTRESS_RE = Pattern.compile("(死にたい|消えたい|つらい|辛い|苦しい|怖い|不安|助けて|"
            + "泣きたい|絶望|もうだめ|もうダメ|しんどい)");
    private static final Pattern STUDY_RE = Pattern.compile("(試験|勉強|宿題|レポート|論文|暗記|問題集)");
    private static final Pattern GENERIC_RE = Pattern.compile(
            "^(面白い|おもしろい|すごい|凄い|感動した|興味深い|なるほど|いい感じ|最高|楽しい|興味がある|気になる)[。！!…\\s]*$");
    private static final Pattern FUTURE_ASSERT_RE = Pattern.compile(
            "(次回|この後|今後|未来|明日|来週)(は|に)?[^。？?]{0,20}(する|なる|起きる|判明する|終わる)(だろう|はず|に違いない|。|$)");
    private static final Pattern QUESTION_RE = Pattern.compile("(？|\\?|かな|だろうか|なのかな|だろう|では|かも|気になる|知りたい)");

    private final Store store;
    private final long openedEpoch;
    private final PersonalityEvolution personality = new PersonalityEvolution();
    private final CognitiveCompanion cognitive = new CognitiveCompanion(true, true, true);
    private final ReflectionTiming reflectionTiming = new ReflectionTiming();
    private final ReflectionTiming reflectionPersistTiming = new ReflectionTiming(60_000L, 120_000L, 600_000L, 4);
    private final UnifiedExperienceController experience = new UnifiedExperienceController();
    private long lastGeneration = Long.MIN_VALUE;
    private long sessionStartedAt = System.currentTimeMillis();
    private long lastReflectAt, lastExperienceAt, lastObservedEntryId = -1, lastJokeAt;
    private String lastExperienceSig = "", lastObservedWork = "";
    private String lastJokeId = "", lastJokeLabel = "", lastJokeTopic = "", lastJokeText = "";
    private String lastChannel = "none", lastSummary = "";
    private Outcome lastOutcome;
    private int pendingEvidence, recordedMemories, dedupedObservations, droppedFuture, reflectionPersisted,
            reflectionSpoken, jokesUsed, insideJokesUsed, legacyVetoes, replacedDecisions, seq;

    Phase17Coordinator(Store store) {
        this.store = store;
        this.openedEpoch = store == null ? -1 : store.clearEpoch();
    }

    PersonalityEvolution personality() { return personality; }
    CognitiveCompanion cognitive() { return cognitive; }
    Outcome lastOutcome() { return lastOutcome; }
    int recordedMemories() { return recordedMemories; }
    int reflectionPersisted() { return reflectionPersisted; }
    int reflectionSpoken() { return reflectionSpoken; }
    int jokesUsed() { return jokesUsed; }
    int insideJokesUsed() { return insideJokesUsed; }
    int legacyVetoes() { return legacyVetoes; }
    int replacedDecisions() { return replacedDecisions; }
    int pendingEvidence() { return pendingEvidence; }
    long lastGeneration() { return lastGeneration; }

    private boolean stale() { return store == null || store.clearEpoch() != openedEpoch; }

    private void ensureFresh() {
        if (store == null) return;
        long gen = store.deletionGeneration();
        if (lastGeneration == Long.MIN_VALUE || gen != lastGeneration) {
            lastGeneration = gen;
            reloadState();
        }
    }

    private void reloadState() {
        long now = System.currentTimeMillis();
        List<PersonalityEvolution.Event> events = new ArrayList<>();
        if (store.episodeWipePending() <= 0) {
            for (UnifiedMemoryLedger.Derived d : UnifiedMemoryLedger.liveDerived(store.narrative(), now)) {
                if (!"character_event".equals(d.kind())) continue;
                PersonalityEvolution.Event e = eventFromJson(d.text(), "derived:" + d.id());
                if (e != null) events.add(e);
            }
        }
        personality.loadEvents(events);
    }

    private static PersonalityEvolution.Event eventFromJson(String text, String fallbackId) {
        try {
            if (text == null || text.isBlank()) return null;
            JSONObject o = new JSONObject(text);
            PersonalityEvolution.Kind kind;
            try { kind = PersonalityEvolution.Kind.valueOf(o.optString("kind", "EXPERIENCE")); }
            catch (IllegalArgumentException bad) { kind = PersonalityEvolution.Kind.EXPERIENCE; }
            return new PersonalityEvolution.Event(fallbackId, kind, o.optString("topic", ""),
                    o.optDouble("delta", 0.0), o.optString("attribute", "preference"), o.optString("value", ""),
                    o.optString("evidenceId", ""), o.optLong("at", 0));
        } catch (org.json.JSONException | RuntimeException bad) { return null; }
    }

    private static String eventToJson(PersonalityEvolution.Event e) {
        try {
            return new JSONObject().put("v", 1).put("kind", e.kind().name()).put("topic", e.topic())
                    .put("delta", e.delta()).put("attribute", e.attribute()).put("value", e.value())
                    .put("evidenceId", e.evidenceId()).put("at", e.atMs()).toString();
        } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
    }

    private void persistPersonalityEvent(PersonalityEvolution.Event e, long entryId, String workKey, long now) {
        if (e == null || entryId <= 0 || store.memoryRow(entryId) == null) return;
        UnifiedMemoryLedger.putDerived(store.narrative(), "character_event", eventToJson(e),
                List.of("entry:" + entryId), workKey, now, 60, false);
    }

    // ------------------------------------------------------------------ main entry from AutonomyHost

    AutonomyTypes.Decision process(AutonomyBridge.Observation o, AutonomyTypes.Decision legacy, boolean userTurn,
                                   String note, WorldModelSession world, long wallMs) {
        if (store == null || o == null || legacy == null) return legacy;
        Phase17Flags.Mode mode = Phase17Flags.mode(store);
        if (mode == Phase17Flags.Mode.LEGACY) return legacy;
        if (stale()) return legacy;
        try {
            ensureFresh();
            if (mode == Phase17Flags.Mode.SHADOW) return shadow(o, legacy, userTurn, wallMs);
            return optIn(o, legacy, userTurn, note, world, wallMs);
        } catch (RuntimeException broken) {
            return legacy; // fail closed to the existing product path
        }
    }

    /** SHADOW: diagnostics and numeric counters only. No writes, no retrieval, no calls, decision unchanged. */
    private AutonomyTypes.Decision shadow(AutonomyBridge.Observation o, AutonomyTypes.Decision legacy, boolean userTurn, long wallMs) {
        String screen = safe(o.screenText()), sub = safe(o.subtitle()), user = safe(o.userText());
        String all = screen + " " + sub + " " + user;
        boolean distress = DISTRESS_RE.matcher(all).find();
        boolean serious = distress || o.tense() || focused(o.activity());
        UnifiedHumorPolicy.Input hin = new UnifiedHumorPolicy.Input(wallMs)
                .scene(screen).observation(sub.isBlank() ? clip(screen, 80) : clip(sub, 80))
                .userUtterance(user).activity(o.activity()).userSpeaking(o.userSpeaking())
                .signals(new UnifiedHumorPolicy.Signals().distress(distress ? 1f : 0f)
                        .seriousness(serious ? 1f : 0f).receptivity(0.65f)
                        .interruptionRisk(o.userSpeaking() ? 1f : 0f).tense(o.tense() ? 1f : 0f));
        boolean legacySpeech = legacy.emitsText() && !legacy.text().isBlank();
        if (legacySpeech) hin.externalCandidates(List.of(UnifiedHumorPolicy.Candidate.external(
                AutonomyBridge.speakable(legacy.text()), "tsukkomi", 1, List.of(), "")));
        UnifiedHumorPolicy.Result hr = UnifiedHumorPolicy.decide(hin);
        boolean suppress = focused(o.activity()) || o.tense() || distress || videoExplanation(o, o.activity(), all, userTurn);
        SpontaneousEmbodiedRouter router = new SpontaneousEmbodiedRouter();
        SpontaneousEmbodiedRouter.Output out = router.route(SpontaneousEmbodiedRouter.Input.of(wallMs,
                features(o, o.userSpeaking(), o.tense() || focused(o.activity()), suppress, o.mediaDialogue()),
                legacyGate(legacySpeech), o.activity()), SpontaneousEmbodiedRouter.Mode.UNIFIED);
        boolean proposedSpeaks = out.speaks() && !hr.vetoes().contains("consent_or_stop");
        boolean vetoed = !hr.blocked().isEmpty() || !hr.vetoes().isEmpty();
        Phase17Flags.shadowObserved(legacySpeech, proposedSpeaks, vetoed);
        lastOutcome = new Outcome(Phase17Flags.Mode.SHADOW, out.contract().name(), out.reason(), out.clip(),
                "", 0.0, hr.text(), hr.isJoke() ? 0.70 : 0.0, "", 0.0, vetoed, false, List.of(), hr.vetoes(), "");
        return legacy;
    }

    private AutonomyTypes.Decision optIn(AutonomyBridge.Observation o, AutonomyTypes.Decision legacy, boolean userTurn,
                                         String note, WorldModelSession world, long wallMs) {
        long now = wallMs > 0 ? wallMs : (o.wallMs() > 0 ? o.wallMs() : System.currentTimeMillis());
        if (sessionStartedAt <= 0 || sessionStartedAt > now) sessionStartedAt = now;
        String app = safe(o.app()).strip();
        String work = safe(o.work()).strip();
        String wk = MemoryKeys.workKey(work);
        String activity = safe(o.activity());
        String screen = safe(o.screenText()).strip();
        String sub = safe(o.subtitle()).strip();
        String userText = safe(o.userText()).strip();
        boolean actualUserTurn = userTurn && !userText.isEmpty();
        boolean permitted = o.permitted();
        double importance = o.packet() == null ? 0.5 : o.packet().importance();
        if (PerceptionRules.outcome(screen + " " + sub) != PerceptionRules.Outcome.NONE) importance = Math.max(importance, 0.7);
        String worldContext = "";
        if (world != null) {
            try { worldContext = clip(world.promptContext(now, now), 240); } catch (RuntimeException ignored) {}
        }
        boolean screenUsable = permitted && !Rules.confidential(screen + " " + sub) && (screen.length() + sub.length() >= 8);
        boolean writeConsent = store.flag("narrativeMemory");
        boolean historyConsent = store.flag("history");

        // 1) Shared-experience entries go to the Phase 16 SQLite schema v6 Store (entries + durable index).
        long obsEntryId = -1, userEntryId = -1;
        SharedExperienceMemory.Experience userExp = null, obsExp = null;
        if (actualUserTurn && historyConsent) {
            userExp = SharedExperienceMemory.fromObservation(now, app, work, activity, "", "", userText, true, 0.6);
            String sig = "user|" + userText;
            if (!sig.equals(lastExperienceSig)) {
                userEntryId = SharedExperienceMemory.record(store, userExp, now);
                if (userEntryId > 0) { recordedMemories++; pendingEvidence++; lastExperienceSig = sig; }
            }
        }
        if (screenUsable && writeConsent) {
            obsExp = SharedExperienceMemory.fromObservation(now, app, work, activity, screen, sub, "", false, importance);
            String sig = "obs|" + wk + "|" + obsExp.text();
            boolean repeatSoon = sig.equals(lastExperienceSig) && now - lastExperienceAt < 20_000L;
            if (repeatSoon) dedupedObservations++;
            else {
                obsEntryId = SharedExperienceMemory.record(store, obsExp, now);
                if (obsEntryId > 0) {
                    recordedMemories++;
                    lastExperienceSig = sig; lastExperienceAt = now;
                    if (obsEntryId != lastObservedEntryId) {
                        pendingEvidence++;
                        lastObservedEntryId = obsEntryId;
                        if (!wk.equals(lastObservedWork)) { pendingEvidence++; lastObservedWork = wk; }
                    }
                }
            }
        }
        long primaryEntry = obsEntryId > 0 ? obsEntryId : userEntryId;

        // 2) User turn: preferences, relationship evidence, humor feedback/rejection.
        handleUserTurn(actualUserTurn, userText, userEntryId, wk, now);

        // 3) Recall only relevant shared experiences (Store.searchMemories); current tick is excluded.
        String query = (userText + " " + sub + " " + clip(screen, 140) + " " + work).strip();
        List<SharedExperienceMemory.Recall> recalls = new ArrayList<>();
        for (SharedExperienceMemory.Recall r : SharedExperienceMemory.recall(store, query, "", 5, now, false)) {
            if (r.id() == obsEntryId || r.id() == userEntryId) continue;
            recalls.add(r);
            if (recalls.size() >= 4) break;
        }
        List<Long> recallIds = new ArrayList<>();
        for (var r : recalls) if (!recallIds.contains(r.id())) recallIds.add(r.id());
        if (!recallIds.isEmpty()) {
            try { store.noteRetrievals(recallIds, now); } catch (RuntimeException ignored) {}
        }

        boolean videoExplanation = videoExplanation(o, activity, screen + " " + sub, actualUserTurn);
        boolean focused = focused(activity);
        boolean distress = DISTRESS_RE.matcher(userText + " " + screen + " " + sub).find();
        boolean seriousTense = o.tense() || isSerious(obsText(obsExp, userText, actualUserTurn), userText);
        String obsText = obsText(obsExp, userText, actualUserTurn);

        // 4) Structured reflection via PR #24 ReflectionIntegration + schema v6 ledgers.
        String reflectionText = "";
        double reflectionValue = 0.0;
        String reflectionTarget = "";
        ReflectionIntegration.Outcome reflectionOutcome = null;
        boolean dueReflection = pendingEvidence > 0 && now - lastReflectAt >= 60_000L
                && (pendingEvidence >= 2 || now - sessionStartedAt >= 60_000L || pendingEvidence >= 3);
        if (dueReflection) {
            String subject = subjectFor(wk, app, actualUserTurn);
            int obsPolarity = polarityOf(obsText);
            List<String> evidenceFor = new ArrayList<>(), evidenceAgainst = new ArrayList<>();
            List<String> sources = new ArrayList<>();
            if (primaryEntry > 0) {
                String src = "entry:" + primaryEntry;
                sources.add(src);
                String evId = "p17:obs:" + primaryEntry;
                evidenceFor.add(evId);
                ingestCognitive(evId, subject, keyword(obsText), obsText, wk, obsPolarity, now, actualUserTurn);
            }
            String positiveKw = "", negativeKw = "";
            for (SharedExperienceMemory.Recall r : recalls) {
                String src = "entry:" + r.id();
                if (!sources.contains(src)) sources.add(src);
                int pol = polarityOf(r.text());
                String evId = "p17:mem:" + r.id() + ":" + (++seq);
                if (pol < 0) { evidenceAgainst.add(evId); negativeKw = keyword(r.text()); }
                else { evidenceFor.add(evId); positiveKw = keyword(r.text()); }
                ingestCognitive(evId, subjectFor(MemoryKeys.workKey(r.workKey()), app, false),
                        keyword(r.text()), r.text(), wk, pol, now, false);
            }
            boolean contradiction = (obsPolarity < 0 && !positiveKw.isBlank()) || (obsPolarity > 0 && !negativeKw.isBlank());
            String kw = keyword(obsText.isBlank() ? userText : obsText);
            if (!sources.isEmpty() && !kw.isBlank()) {
                String claim;
                if (!recalls.isEmpty()) {
                    if (contradiction) {
                        String prev = !negativeKw.isBlank() ? negativeKw : positiveKw;
                        claim = "前に「" + prev + "」、今回は「" + kw + "」。印象が変わったのかな？";
                        if (obsPolarity > 0 && !evidenceAgainst.isEmpty()) {
                            String moved = evidenceAgainst.remove(0);
                            evidenceFor.add(moved);
                        }
                    } else {
                        claim = "「" + shortSubject(subject) + "」では「" + kw + "」の場面が続いている。気になるテーマなのかもしれない。";
                    }
                } else {
                    claim = "「" + kw + "」は初めて見る。どういうものか気になる。";
                }
                String timingBlock = reflectionPersistTiming.blockReason(now, subject, false, actualUserTurn, false,
                        o.userSpeaking(), videoExplanation, o.tense(), false, null);
                if (timingBlock.isEmpty()) {
                    ReflectionIntegration.Input rin = new ReflectionIntegration.Input(now, claim)
                            .kind(contradiction ? StructuredReflectionLedger.HYPOTHESIS
                                    : (CAUSAL_RE.matcher(obsText).find() ? StructuredReflectionLedger.INFERENCE
                                    : StructuredReflectionLedger.HYPOTHESIS))
                            .work(wk).target(subject).prior(contradiction ? 0.44 : 0.42)
                            .forEvidence(evidenceFor.toArray(new String[0]))
                            .againstEvidence(evidenceAgainst.toArray(new String[0]))
                            .sources(sources.toArray(new String[0]))
                            .reading(cognitive.appraisal().peek(now))
                            .timing(false, actualUserTurn, false, o.userSpeaking(), videoExplanation, o.tense(), false);
                    reflectionOutcome = ReflectionIntegration.reflect(store.narrative(), rin, cognitive.truth(),
                            cognitive.narrative(), world, cognitive.appraisal(), store.adaptation(), reflectionTiming);
                    if (reflectionOutcome != null && reflectionOutcome.record() != null) {
                        reflectionPersisted++;
                        reflectionPersistTiming.spoken(now, subject);
                        if (reflectionOutcome.speakEligible() && reflectionSpeakable(claim, screen + " " + worldContext, now)) {
                            reflectionText = claim; reflectionValue = 0.72; reflectionTarget = subject;
                        }
                        if (primaryEntry > 0 && store.memoryRow(primaryEntry) != null) {
                            String evSrc = "entry:" + primaryEntry;
                            personality.applyTraitExperience("curiosity", reflectionOutcome.record().confidence >= 0.5 ? 0.5 : 0.25,
                                    evSrc, now, "reflect:trait:" + reflectionOutcome.record().id);
                            persistPersonalityEvent(personality.lastEvent(), primaryEntry, wk, now);
                            String topicKey = !wk.isBlank() ? "work:" + wk : (!app.isBlank() ? "app:" + app : "");
                            if (!topicKey.isBlank()) {
                                personality.reconsiderOwnOpinion(topicKey, contradiction ? -0.03 : 0.02, evSrc, now);
                                persistPersonalityEvent(personality.lastEvent(), primaryEntry, wk, now);
                                personality.addAfterglowEvent(topicKey, obsPolarity < 0 ? -0.6 : 0.5, 0.6, evSrc, now);
                                persistPersonalityEvent(personality.lastEvent(), primaryEntry, wk, now);
                            }
                        }
                    }
                }
            }
            pendingEvidence = 0;
            lastReflectAt = now;
        }

        // 5) Humor / inside jokes via PR #24 UnifiedHumorPolicy + HumorStateStore + HumorIntegration.
        boolean quietPreferred = store.flag("preferSilent");
        boolean humorAverse = store.prefs.getBoolean("humorAverse", false);
        double receptivity = clamp(store.prefs.getInt("humorReceptivity", 60) / 100.0, 0.0, 1.0);
        Map<String, HumorStateStore.Joke> jokes = HumorStateStore.jokes(store.narrative());
        List<UnifiedHumorPolicy.MemoryRef> memoryRefs = new ArrayList<>();
        for (SharedExperienceMemory.Recall r : recalls) {
            String id = Long.toString(r.id());
            String label = "", jokeId = "", topic = MemoryKeys.workKey(r.workKey());
            for (HumorStateStore.Joke j : jokes.values()) {
                if (j.deleted || j.rejected) continue;
                if (("entry:" + r.id()).equals(UnifiedMemoryLedger.canonicalSource(j.sourceMemoryId))
                        || (!topic.isBlank() && topic.equals(j.workKey))) {
                    label = j.label; jokeId = j.id;
                    if (!j.topic.isBlank()) topic = j.topic;
                    break;
                }
            }
            memoryRefs.add(UnifiedHumorPolicy.MemoryRef.active(id, jokeId, label, topic));
        }
        UnifiedHumorPolicy.Input hin = new UnifiedHumorPolicy.Input(now)
                .activity(activity).scene(screen).observation(sub.isBlank() ? clip(screen, 80) : sub)
                .userUtterance(userText).userSpeaking(o.userSpeaking()).consent(true).stop(false)
                .deletionPending(store.episodeWipePending() > 0).insideJokeEnabled(true)
                .signals(new UnifiedHumorPolicy.Signals().distress(distress ? 1f : 0f)
                        .seriousness(seriousTense || focused || humorAverse ? 1f : 0f)
                        .receptivity(humorAverse ? 0f : (float) receptivity).boredom(0f)
                        .relationship(0.3f).interruptionRisk(o.userSpeaking() ? 1f : 0f)
                        .tense(o.tense() ? 1f : 0f))
                .memories(memoryRefs);
        boolean legacySpeech = legacy.emitsText() && !legacy.text().isBlank();
        UnifiedHumorPolicy.Candidate legacyCandidate = null;
        if (legacySpeech) {
            List<String> topicKeys = legacy.topicKey() == null || legacy.topicKey().isBlank()
                    ? List.of() : List.of(legacy.topicKey());
            legacyCandidate = UnifiedHumorPolicy.Candidate.external(AutonomyBridge.speakable(legacy.text()),
                    "tsukkomi", 1, topicKeys, "");
            hin.externalCandidates(List.of(legacyCandidate));
        }
        UnifiedHumorPolicy.Input merged = HumorIntegration.mergeState(store, hin, true);
        UnifiedHumorPolicy.Result hr = HumorIntegration.decideMerged(store, merged, true);
        List<String> vetoes = new ArrayList<>();
        boolean legacyVetoed = false;
        if (legacyCandidate != null) {
            List<String> v = UnifiedHumorPolicy.candidateVetoes(merged, legacyCandidate);
            if (!v.isEmpty()) { legacyVetoed = true; legacyVetoes++; vetoes.addAll(v); }
        }
        if (!hr.vetoes().isEmpty()) vetoes.addAll(hr.vetoes());
        boolean jokeIsInside = hr.isJoke() && "inside_joke".equals(hr.humorType());
        double jokeValue = hr.isJoke() && !jokeIsInside ? clamp(0.58 + 0.08 * hr.intensity(), 0, 0.95) : 0.0;
        double insideJokeValue = jokeIsInside ? clamp(0.78 + 0.04 * hr.intensity(), 0, 0.95) : 0.0;

        // 6) Final speech/embodied arbitration via PR #24 UnifiedExperienceController + SpontaneousEmbodiedRouter.
        boolean suppress = focused || quietPreferred || videoExplanation || distress
                || (seriousTense && !o.tense());
        SpontaneousSpeechGate.Features feats = features(o, o.userSpeaking(), o.tense() || focused || videoExplanation,
                suppress, o.mediaDialogue() || videoExplanation);
        SpontaneousEmbodiedRouter.Input emb = SpontaneousEmbodiedRouter.Input.of(now, feats, legacyGate(legacySpeech), activity)
                .consent(true).stop(false).deletionPending(store.episodeWipePending() > 0)
                .busy(false, actualUserTurn, false);
        UnifiedPerceptionRouter.Input pin = new UnifiedPerceptionRouter.Input(now)
                .app(app).activity(activity).title(work).text(screen + " " + sub).image(false)
                .screenChanged(o.packet() != null && o.packet().novelty() >= 0.5)
                .offline(true).deviceOnly(true).observe(true).shareContext(false)
                .cloudVision(false).localVision(false).deepseekImages(false)
                .audio(false, false, false).userSpeaking(o.userSpeaking()).tier(RuntimeBudget.Tier.FULL);
        UnifiedExperienceController.StepInput step = new UnifiedExperienceController.StepInput(now)
                .perception(pin).embodied(emb).embodiedMode(SpontaneousEmbodiedRouter.Mode.UNIFIED)
                .humor(merged).humorResult(hr).reflection(reflectionOutcome).reflectionFirst(!hr.isJoke())
                .flags(true, true, false).workKey(wk);
        UnifiedExperienceController.Decision cd = experience.step(step);
        String channel = channelOf(cd);
        List<String> usedMemoryIds = new ArrayList<>();
        for (var r : recalls) if (!usedMemoryIds.contains(Long.toString(r.id()))) usedMemoryIds.add(Long.toString(r.id()));
        for (String id : hr.memoryIds()) if (!usedMemoryIds.contains(id)) usedMemoryIds.add(id);
        List<String> recalledLines = new ArrayList<>();
        for (var r : recalls) recalledLines.add("[" + (r.type() == null ? "共有体験" : r.type().label) + "] " + clip(r.text(), 70));

        boolean replaced = false;
        AutonomyTypes.Decision result = legacy;
        if (!actualUserTurn) {
            boolean controllerSpeaks = cd != null && cd.speaks() && !cd.apiCall() && cd.text() != null && !cd.text().isBlank();
            if (controllerSpeaks) {
                String cls = cd.classification() == null ? "" : cd.classification();
                if ("reflection".equals(cls)) {
                    if (!legacySpeech || legacyVetoed || !"normal".equals(cls)) {
                        result = withChannel(legacy, "SPEAK", AutonomyBridge.speakable(cd.text()), "curious_lean",
                                "curious", "reflection", "PHASE17_SPONTANEOUS_REFLECTION", legacy.voiceAllowed(),
                                usedMemoryIds, recalledLines);
                        replaced = true;
                        reflectionSpoken++;
                        if (!reflectionTarget.isBlank()) reflectionTiming.spoken(now, reflectionTarget);
                    }
                } else if ("joke".equals(cls) || "inside_joke".equals(cls)) {
                    boolean inside = "inside_joke".equals(cls);
                    String animation = validAnimation(cd.bodyClip(), inside ? "laugh_shoulder" : "laugh_shoulder");
                    String text = AutonomyBridge.speakable(cd.text());
                    result = withChannel(legacy, text.length() <= 18 ? "SHORT_REACTION" : "SPEAK", text, animation,
                            "funny", inside ? "inside_joke" : "joke_tsukkomi",
                            inside ? "PHASE17_INSIDE_JOKE" : "PHASE17_JOKE_TSUKKOMI", legacy.voiceAllowed(),
                            usedMemoryIds, recalledLines);
                    replaced = true;
                    String label = "", topic = wk;
                    String sourceId = hr.memoryIds().isEmpty() ? "" : hr.memoryIds().get(0);
                    for (UnifiedHumorPolicy.MemoryRef ref : memoryRefs) {
                        if (!sourceId.isEmpty() && sourceId.equals(ref.id)) {
                            if (!ref.humorLabel.isBlank()) label = ref.humorLabel;
                            if (!ref.topicKey.isBlank()) topic = ref.topicKey;
                            break;
                        }
                    }
                    if (label.isBlank() && !memoryRefs.isEmpty()) {
                        label = memoryRefs.get(0).humorLabel;
                        if (topic.isBlank() && !memoryRefs.get(0).topicKey.isBlank()) topic = memoryRefs.get(0).topicKey;
                    }
                    String jokeId = HumorIntegration.recordUseAndId(store, merged, hr, label, topic, sourceId, wk);
                    if (!jokeId.isBlank()) {
                        lastJokeId = jokeId; lastJokeLabel = label; lastJokeTopic = topic;
                        lastJokeText = text; lastJokeAt = now;
                    }
                    if (inside) insideJokesUsed++; else jokesUsed++;
                } else if (legacyVetoed || !legacySpeech) {
                    result = withChannel(legacy, "SPEAK", AutonomyBridge.speakable(cd.text()), validAnimation(cd.bodyClip(), "nod"),
                            legacy.emotion(), "react", "PHASE17_UNIFIED", legacy.voiceAllowed(), usedMemoryIds, recalledLines);
                    replaced = true;
                }
            } else if (cd != null && cd.embodiedOnly()) {
                String clip = validAnimation(cd.bodyClip(), "emotional_silence");
                if (legacySpeech || legacyVetoed || !clip.equals(legacy.animation())) {
                    result = withChannel(legacy, "idle_alive".equals(clip) ? "SILENCE" : "BODY_GESTURE", "",
                            clip, legacy.emotion(), "silent_tsukkomi", "PHASE17_SILENT_BODY", false,
                            usedMemoryIds, recalledLines);
                    replaced = true;
                    try { experience.confirmDisplayed(cd); } catch (RuntimeException ignored) {}
                }
            } else if (legacySpeech && (legacyVetoed || suppress || o.userSpeaking())) {
                String clip = validAnimation(legacy.animation(), "curious_lean");
                result = withChannel(legacy, "BODY_GESTURE", "", clip, legacy.emotion(), "silent_tsukkomi",
                        "PHASE17_QUIET_OBSERVATION", false, usedMemoryIds, recalledLines);
                replaced = true;
            }
        }
        if (replaced) replacedDecisions++;
        if (!"none".equals(channel)) lastChannel = channel;
        Phase17Flags.optInAction(replaced, legacyVetoed, channel);
        lastSummary = "mode=opt_in memories=" + recordedMemories + " recalls=" + recalls.size()
                + " pending=" + pendingEvidence + " reflections=" + reflectionPersisted + "/" + reflectionSpoken
                + " jokes=" + jokesUsed + " inside=" + insideJokesUsed + " veto=" + legacyVetoed
                + " generated=" + replaced + " channel=" + channel;
        lastOutcome = new Outcome(Phase17Flags.Mode.EXPLICIT_OPT_IN, channel, cd == null ? "no_decision" : cd.reason(),
                cd == null ? "" : cd.text(), reflectionText, reflectionValue,
                hr.isJoke() && !jokeIsInside ? hr.text() : "", jokeValue,
                jokeIsInside ? hr.text() : "", insideJokeValue, legacyVetoed, replaced,
                usedMemoryIds, vetoes, reflectionTarget);
        return result;
    }

    private static String channelOf(UnifiedExperienceController.Decision cd) {
        if (cd == null) return "IGNORE";
        if (cd.speaks()) return "reflection".equals(cd.classification()) ? "SPONTANEOUS_REFLECTION"
                : ("inside_joke".equals(cd.classification()) ? "INSIDE_JOKE"
                : ("joke".equals(cd.classification()) ? "JOKE_TSUKKOMI" : "NORMAL_CONVERSATION"));
        if (cd.embodiedOnly()) return "SILENT_BODY_REACTION";
        return "QUIET_OBSERVATION";
    }

    private AutonomyTypes.Decision withChannel(AutonomyTypes.Decision d, String action, String text, String animation,
                                              String emotion, String intent, String reasonCode, boolean voice,
                                              List<String> extraMemories, List<String> extraRecalled) {
        List<String> used = new ArrayList<>(d.usedMemoryIds() == null ? List.of() : d.usedMemoryIds());
        for (String m : extraMemories) if (!used.contains(m)) used.add(m);
        List<String> recalled = new ArrayList<>(d.recalled() == null ? List.of() : d.recalled());
        for (String r : extraRecalled) if (!recalled.contains(r) && recalled.size() < 8) recalled.add(r);
        if (text != null && !text.isBlank() && !recalled.contains(text) && recalled.size() < 8) recalled.add(text);
        List<String> reasons = new ArrayList<>(d.reasons() == null ? List.of() : d.reasons());
        reasons.add("phase17:" + reasonCode);
        if (reasons.size() > 8) reasons = new ArrayList<>(reasons.subList(reasons.size() - 8, reasons.size()));
        return new AutonomyTypes.Decision(d.tickId(), d.tSec(), d.sessionId(), action, voice, reasonCode,
                reasons, text, d.innerThought(), emotion, animation, intent, d.topicKey(), d.salience(), d.thinkStrength(),
                d.thoughtScore(), d.momentum(), d.moodValence(), d.moodArousal(), d.stagedCount(), d.activeOpinions(),
                d.reflected(), d.opinionRevised(), d.opinionTopicRevised(), used, d.surfacedTopicId(), d.llmCalls(),
                d.injection(), d.hudOscillation(), d.arc(), d.apiSaved(), d.delegated(), d.expressions(), d.topicSummary(),
                recalled);
    }

    private void handleUserTurn(boolean actualUserTurn, String userText, long userEntryId, String wk, long now) {
        if (!actualUserTurn || userEntryId <= 0) return;
        String ev = "entry:" + userEntryId;
        Matcher pm = PREF_STATEMENT.matcher(userText);
        if (pm.find()) {
            String topic = pm.group(1).strip();
            double value = pm.group(2).contains("好き") || pm.group(2).contains("得意") ? 0.65 : -0.65;
            if (!topic.isBlank()) {
                personality.observeUserStatement(topic, value, ev, now);
                persistPersonalityEvent(personality.lastEvent(), userEntryId, wk, now);
            }
        }
        if (POSITIVE_REACTION.matcher(userText).find() && !NEGATIVE_REACTION.matcher(userText).find()
                && !REJECT_CUE.matcher(userText).find()) {
            personality.recordRelationshipEvidence("conversationalCloseness", 0.02, ev, now);
            persistPersonalityEvent(personality.lastEvent(), userEntryId, wk, now);
            personality.recordRelationshipEvidence("topicSharedness", 0.015, ev, now);
            persistPersonalityEvent(personality.lastEvent(), userEntryId, wk, now);
        }
        boolean reject = REJECT_CUE.matcher(userText).find();
        boolean positive = POSITIVE_REACTION.matcher(userText).find() && !NEGATIVE_REACTION.matcher(userText).find() && !reject;
        boolean negative = NEGATIVE_REACTION.matcher(userText).find() && !reject;
        String topic = !wk.isBlank() ? wk : lastJokeTopic;
        if (reject && (!lastJokeId.isBlank() || !lastJokeLabel.isBlank() || !lastJokeText.isBlank())) {
            String tp = !lastJokeLabel.isBlank() ? lastJokeLabel : (!topic.isBlank() ? topic : clip(lastJokeText, 16));
            List<String> aliases = new ArrayList<>();
            if (!lastJokeLabel.isBlank()) aliases.add(lastJokeLabel);
            if (!lastJokeText.isBlank() && lastJokeText.length() <= 24) aliases.add(lastJokeText);
            HumorIntegration.onExplicitReject(store, lastJokeId, tp, aliases, now);
            if (!topic.isBlank() && !topic.equals(tp)) HumorIntegration.onExplicitReject(store, "", topic, List.of(), now);
            lastJokeId = ""; lastJokeLabel = ""; lastJokeText = "";
        } else if (!lastJokeId.isBlank()) {
            String signal = positive ? "positive" : negative ? "negative" : "unknown";
            HumorIntegration.onFeedback(store, lastJokeId, topic, signal, now);
            if (!"unknown".equals(signal)) lastJokeId = "";
        }
    }

    private static boolean isSerious(String obsText, String userText) {
        String all = safe(obsText) + " " + safe(userText);
        return DISTRESS_RE.matcher(all).find() || STUDY_RE.matcher(all).find();
    }

    private static String obsText(SharedExperienceMemory.Experience obsExp, String userText, boolean userTurn) {
        return obsExp != null ? obsExp.text() : (userTurn ? userText : "");
    }

    private static boolean focused(String activity) {
        return "勉強".equals(activity) || "読書".equals(activity);
    }

    private static boolean videoExplanation(AutonomyBridge.Observation o, String activity, String text, boolean userTurn) {
        if (userTurn) return false;
        if (o.mediaDialogue()) return true;
        return "動画".equals(activity) && SharedExperienceMemory.looksLikeExplanation(text);
    }

    private void ingestCognitive(String evidenceId, String subject, String keyword, String text, String wk,
                                 int polarity, long nowMs, boolean userSource) {
        try {
            Ev ev = new Ev();
            ev.eventId = evidenceId;
            ev.eventType = "observation";
            ev.text = clip(text, 120);
            ev.mediaMs = nowMs; ev.availableMs = nowMs;
            ev.source = userSource ? "user:conversation" : "screen:ocr";
            ev.sourceType = userSource ? "direct" : "sensor";
            ev.confidence = 0.72; ev.state = "observed";
            ev.attrs.put("topic", keyword); ev.attrs.put("work", wk == null ? "" : wk);
            ev.attrs.put("subject", subject); ev.attrs.put("claim", clip(text, 60));
            ev.attrs.put("polarity", polarity);
            cognitive.ingest(ev, nowMs);
        } catch (RuntimeException ignored) {}
    }

    private static String subjectFor(String wk, String app, boolean userTurn) {
        if (userTurn) return "user:conversation";
        if (wk != null && !wk.isBlank()) return wk;
        if (app != null && !app.isBlank()) return "app:" + app;
        return "general";
    }

    private static int polarityOf(String text) {
        String t = safe(text);
        if (NEG_WORDS.matcher(t).find()) return -1;
        if (POS_WORDS.matcher(t).find()) return 1;
        return 1;
    }

    private static String keyword(String text) {
        String t = safe(text).replaceAll("[\\[\\]【】「」『』（）()#＠@:：、。・\\-\\s]", " ").strip();
        t = t.replaceFirst("^共有体験[^\\]]*\\]\\s*", "");
        t = t.replaceFirst("^[A-Za-z0-9_.]+\\s+", "");
        if (t.isBlank()) return "";
        String[] parts = t.split("\\s+");
        String k = parts.length > 0 ? parts[0] : t;
        if (k.length() > 12) k = k.substring(0, 12);
        return k.strip();
    }

    private static String shortSubject(String s) {
        if (s == null) return "";
        String t = s.startsWith("app:") ? s.substring(4) : s;
        return t.length() > 14 ? t.substring(0, 14) : t;
    }

    /** Phase 17 speech-value guard applied before a structured reflection may be spoken. */
    static boolean reflectionSpeakable(String claim, String sceneText, long now) {
        if (claim == null) return false;
        String c = claim.strip();
        if (c.length() < 6 || c.length() > 140) return false;
        if (GENERIC_RE.matcher(c).matches()) return false;
        if (FUTURE_ASSERT_RE.matcher(c).find()) return false;
        if (!QUESTION_RE.matcher(c).find() && overlap(c, sceneText) >= 0.80) return false;
        if (c.contains("見た") && c.contains("気がする") && !QUESTION_RE.matcher(c).find()) return false;
        return true;
    }

    private static double overlap(String a, String b) {
        Set<String> x = bigrams(a), y = bigrams(b);
        if (x.isEmpty()) return 0;
        int hit = 0;
        for (String s : x) if (y.contains(s)) hit++;
        return hit / (double) x.size();
    }

    private static Set<String> bigrams(String s) {
        String clean = s == null ? "" : s.replaceAll("[\\s、。・「」『』（）()！!？?…:：/]", "");
        Set<String> out = new LinkedHashSet<>();
        for (int i = 0; i + 1 < clean.length(); i++) out.add(clean.substring(i, i + 2));
        return out;
    }

    private static SpontaneousSpeechGate.Features features(AutonomyBridge.Observation o, boolean userSpeaking,
                                                            boolean tense, boolean suppress, boolean mediaDialogue) {
        String activity = safe(o.activity());
        float visual = 0.85f;
        float scene = o.packet() != null && o.packet().novelty() >= 0.5 ? 1f : 0.6f;
        float occInt = 0.45f, occArousal = 0.45f, valenceAbs = 0.35f, expectation = 0.1f;
        float payoff = suppress ? 0f : 1f; // narrative marker guarantees a SPEAK candidate unless a hard guard blocks
        float userSpeak = userSpeaking ? 1f : 0f;
        float tenseF = tense ? 0.9f : 0.05f;
        float video = "動画".equals(activity) ? 1f : 0f;
        float game = "ゲーム".equals(activity) ? 1f : 0f;
        float reading = focused(activity) ? 1f : 0f;
        float recency = 0.5f, load = 0.2f, embodied = 1f, duplicate = 0f;
        float budget = suppress ? 0.05f : 1f;
        return new SpontaneousSpeechGate.Features(visual, scene, 0f, 0f, mediaDialogue ? 1f : 0f,
                occInt, occArousal, valenceAbs, expectation, payoff, 0f, 0f, userSpeak, tenseF,
                video, game, reading, recency, load, embodied, duplicate, budget);
    }

    private static CompanionPolicy.Gate legacyGate(boolean legacySpeech) {
        return new CompanionPolicy.Gate(legacySpeech, CompanionPolicy.Action.NONE, legacySpeech ? 80 : 20, 50,
                List.of("legacy"));
    }

    private static String validAnimation(String clip, String fallback) {
        if (clip != null && !clip.isBlank() && AutonomyPersona.ALL_ANIMATIONS.contains(clip)) return clip;
        return AutonomyPersona.ALL_ANIMATIONS.contains(fallback) ? fallback : "idle_alive";
    }

    // ------------------------------------------------------------------ prompt context (no extra API calls)

    String promptContext(AutonomyBridge.Observation o, String query, long nowMs) {
        if (store == null || !Phase17Flags.optIn(store) || stale()) return "";
        try {
            ensureFresh();
            StringBuilder sb = new StringBuilder();
            List<SharedExperienceMemory.Recall> recalls = SharedExperienceMemory.recall(store, query, "", 4, nowMs, true);
            if (!recalls.isEmpty()) {
                sb.append("共有体験の記憶（参考・未確認、閲覧は同意ではない）:");
                for (var r : recalls) sb.append("\n- [").append(r.type() == null ? "共有体験" : r.type().label)
                        .append("] ").append(clip(r.text(), 80));
            }
            String derived = UnifiedMemoryIntegration.derivedContext(store.narrative(), query,
                    o == null ? "" : o.work(), nowMs, 2);
            if (derived != null && !derived.isBlank()) sb.append("\n").append(clip(derived, 240));
            String refl = ReflectionIntegration.promptContext(store.narrative(), nowMs, 2);
            if (refl != null && !refl.isBlank()) sb.append("\n直近の考察（未確認の仮説を含む）: ").append(clip(refl, 240));
            String ps = personality.promptFragment(nowMs);
            if (!ps.isBlank()) sb.append("\n").append(clip(ps, 220));
            return sb.length() == 0 ? "" : clip(sb.toString(), 900);
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    /** Static helper for ChatPanel (existing chat request); explicit opt-in only, returns empty otherwise. */
    static String chatPromptContext(Store store, String query, String workKey, long nowMs) {
        if (store == null || !Phase17Flags.optIn(store)) return "";
        try {
            StringBuilder sb = new StringBuilder();
            List<SharedExperienceMemory.Recall> recalls = SharedExperienceMemory.recall(store, query, "", 4, nowMs, true);
            if (!recalls.isEmpty()) {
                sb.append("[共有体験の記憶（参考・未確認、閲覧は同意ではない）]\n");
                for (var r : recalls) sb.append("- [").append(r.type() == null ? "共有体験" : r.type().label)
                        .append("] ").append(clip(r.text(), 90)).append("\n");
            }
            String derived = UnifiedMemoryIntegration.derivedContext(store.narrative(), query, workKey, nowMs, 2);
            if (derived != null && !derived.isBlank()) sb.append("[派生記憶]\n").append(clip(derived, 220)).append("\n");
            String refl = ReflectionIntegration.promptContext(store.narrative(), nowMs, 2);
            if (refl != null && !refl.isBlank()) sb.append("[考察]\n").append(clip(refl, 220)).append("\n");
            PersonalityEvolution p = new PersonalityEvolution();
            List<PersonalityEvolution.Event> events = new ArrayList<>();
            for (UnifiedMemoryLedger.Derived d : UnifiedMemoryLedger.liveDerived(store.narrative(), nowMs)) {
                if (!"character_event".equals(d.kind())) continue;
                PersonalityEvolution.Event e = eventFromJson(d.text(), "derived:" + d.id());
                if (e != null) events.add(e);
            }
            p.loadEvents(events);
            String pf = p.promptFragment(nowMs);
            if (!pf.isBlank()) sb.append("[").append(pf).append("]\n");
            return sb.length() == 0 ? "" : clip(sb.toString(), 800);
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    // ------------------------------------------------------------------ hooks for deletion / diagnostics

    void forgetWork(String title) {
        if (store == null) return;
        try {
            reflectionTiming.reset(); reflectionPersistTiming.reset();
            pendingEvidence = 0; lastObservedEntryId = -1; lastExperienceSig = ""; lastObservedWork = "";
            if (title != null && (lastJokeTopic.equals(MemoryKeys.workKey(title)) || lastJokeTopic.equals(title.strip()))) {
                lastJokeId = ""; lastJokeLabel = ""; lastJokeText = "";
            }
            lastGeneration = Long.MIN_VALUE;
            ensureFresh();
        } catch (RuntimeException ignored) {}
    }

    void forgetText(String deletedText) {
        if (store == null || deletedText == null || deletedText.isBlank()) return;
        if (lastJokeText != null && !lastJokeText.isBlank()
                && (lastJokeText.contains(deletedText) || deletedText.contains(lastJokeText))) {
            lastJokeId = ""; lastJokeLabel = ""; lastJokeText = "";
        }
        try {
            pendingEvidence = 0;
            lastGeneration = Long.MIN_VALUE;
            ensureFresh();
        } catch (RuntimeException ignored) {}
    }

    void resetSession() {
        cognitive.clear(); reflectionTiming.reset(); reflectionPersistTiming.reset();
        pendingEvidence = 0; lastReflectAt = 0; sessionStartedAt = System.currentTimeMillis();
        lastGeneration = Long.MIN_VALUE;
        try { ensureFresh(); } catch (RuntimeException ignored) {}
    }

    String summary() {
        if (store == null) return "phase17 mode=legacy";
        Phase17Flags.Mode mode = Phase17Flags.mode(store);
        if (mode == Phase17Flags.Mode.LEGACY) return "phase17 mode=legacy";
        if (mode == Phase17Flags.Mode.SHADOW) return "phase17 mode=shadow " + Phase17Flags.summary();
        return "phase17 " + lastSummary + " gen=" + lastGeneration + " fresh=" + !stale();
    }

    private static boolean blank(String s) { return s == null || s.isBlank(); }
    private static String safe(String s) { return s == null ? "" : s; }
    private static double clamp(double v, double lo, double hi) {
        return !Double.isFinite(v) ? lo : Math.max(lo, Math.min(hi, v));
    }
    private static String clip(String s, int max) {
        String t = safe(s).replaceAll("\\s+", " ").strip();
        if (max <= 0 || t.length() <= max) return t;
        return t.substring(0, Math.max(1, max - 1)).stripTrailing() + "…";
    }
}
