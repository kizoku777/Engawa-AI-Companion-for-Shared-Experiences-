package dev.muse.plus;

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
 * step/model/tick hooks and the chat prompt) and only acts when {@link Phase17Flags} resolves to the explicit
 * debug opt-in; LEGACY returns before touching storage and SHADOW only computes numeric diagnostics.
 *
 * <p>When opted in it: classifies and records shared experiences into the Phase 16 SQLite v6 entries (no new
 * database), retrieves only lexically relevant memories, feeds evidence into the on-device cognitive companion
 * ({@link TruthMaintenanceLayer}, {@link NarrativeUnderstanding}, {@link OccAppraisal}) and
 * {@link StructuredReflection}, reads {@link WorldModelSession} context, uses {@link ReflectionTiming}, evolves
 * the character's own bounded personality ({@link PersonalityEvolution}) separately from the user model, runs
 * {@link JapaneseHumor} with the unified guard and {@link InsideJokeStateMachine}, and arbitrates with
 * {@link SpeechArbitration}. Derived records use Phase 16 {@code derived_memories} with required source ids, so
 * deleting a source entry/work/null wipes them through the store's existing cascade; the coordinator reloads its
 * state whenever the store deletion generation changes, preventing stale resurrection.</p>
 */
final class Phase17Coordinator {
    record Outcome(Phase17Flags.Mode mode, SpeechArbitration.Channel channel, String reason, String proposedText,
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
    private static final Pattern CUE_SEED = Pattern.compile("(例の|いつもの|合言葉|また|さっきの)");

    private final Store store;
    private final long openedEpoch;
    private final StructuredReflection reflection = new StructuredReflection();
    private final PersonalityEvolution personality = new PersonalityEvolution();
    private final InsideJokeStateMachine insideJokes = new InsideJokeStateMachine();
    private final CognitiveCompanion cognitive = new CognitiveCompanion(true, true, true);
    private final ReflectionTiming reflectionTiming = new ReflectionTiming();
    private final ReflectionTiming reflectionPersistTiming = new ReflectionTiming(60_000L, 120_000L, 600_000L, 4);
    private final Map<String, Long> derivedRowIds = new LinkedHashMap<>();
    private final List<String> reflectionHistory = new ArrayList<>();
    private final List<InsideJokeStateMachine.Rejection> negativeFeedback = new ArrayList<>();
    private long lastGeneration = Long.MIN_VALUE;
    private long sessionStartedAt = System.currentTimeMillis();
    private long lastReflectAt;
    private long lastExperienceAt;
    private long lastObservedEntryId = -1;
    private long lastJokeAt;
    private String lastExperienceSig = "", lastObservedWork = "";
    private String lastJokeId = "", lastJokeLabel = "", lastJokeTopic = "", lastJokeText = "";
    private String lastChannel = "none";
    private Outcome lastOutcome;
    private int pendingEvidence, recordedMemories, dedupedObservations, droppedFuture, reflectionPersisted,
            reflectionSpoken, jokesUsed, insideJokesUsed, legacyVetoes, replacedDecisions, seq;
    private long lastPromptTouch;

    Phase17Coordinator(Store store) {
        this.store = store;
        this.openedEpoch = store == null ? -1 : store.clearEpoch();
    }

    StructuredReflection reflection() { return reflection; }
    PersonalityEvolution personality() { return personality; }
    InsideJokeStateMachine insideJokes() { return insideJokes; }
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
    /** Runtime hooks read these values after process(); never mutate the coordinator state. */
    long lastObservedEntryId() { return lastObservedEntryId; }
    String lastHumorJokeId() { return lastJokeId == null ? "" : lastJokeId; }
    String lastHumorTopic() { return lastJokeTopic == null ? "" : lastJokeTopic; }
    String lastHumorLabel() { return lastJokeLabel == null ? "" : lastJokeLabel; }

    private boolean stale() { return store == null || store.clearEpoch() != openedEpoch; }

    // ------------------------------------------------------------------ state loading / persistence

    private void ensureFresh() {
        if (store == null) return;
        long gen = store.deletionGeneration();
        if (lastGeneration == Long.MIN_VALUE || gen != lastGeneration) { lastGeneration = gen; reloadState(); }
    }

    private void reloadState() {
        long gen = store.deletionGeneration();
        lastGeneration = gen;
        derivedRowIds.clear();
        reflectionHistory.clear();
        personality.loadEvents(List.of());
        insideJokes.clearState();
        if (store.episodeWipePending() > 0) return;
        // Character events (append-only, event sourced; deleting their source entry cascades here).
        List<PersonalityEvolution.Event> events = new ArrayList<>();
        for (JSONObject row : store.derivedMemories("character_event", null, "memory")) {
            PersonalityEvolution.Event e = eventFromJson(row);
            if (e != null) events.add(e);
        }
        personality.loadEvents(events);
        // Reflection history (readable claims for dedupe/context).
        for (JSONObject row : store.derivedMemories("reflection", null, "memory")) {
            String t = row.optString("text", "");
            if (!t.isBlank()) reflectionHistory.add(t);
            if (reflectionHistory.size() > 32) reflectionHistory.remove(0);
        }
        // Inside joke snapshots and rejections.
        for (JSONObject row : store.derivedMemories("inside_joke", null, "memory")) {
            InsideJokeStateMachine.Joke j = InsideJokeStateMachine.fromJson(row.optString("text", ""));
            if (j != null) {
                insideJokes.load(j);
                derivedRowIds.put("ik:" + j.id, row.optLong("id"));
            }
        }
        for (JSONObject row : store.derivedMemories("inside_joke_rejection", null, "memory")) {
            InsideJokeStateMachine.Rejection r = InsideJokeStateMachine.rejectionFromJson(row.optString("text", ""));
            if (r != null) insideJokes.loadRejection(r);
        }
    }

    private static PersonalityEvolution.Event eventFromJson(JSONObject row) {
        try {
            String text = row.optString("text", "");
            if (text.isBlank()) return null;
            JSONObject o = new JSONObject(text);
            PersonalityEvolution.Kind kind;
            try { kind = PersonalityEvolution.Kind.valueOf(o.optString("kind", "EXPERIENCE")); }
            catch (IllegalArgumentException bad) { kind = PersonalityEvolution.Kind.EXPERIENCE; }
            return new PersonalityEvolution.Event("derived:" + row.optLong("id"), kind, o.optString("topic", ""),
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

    private List<String> liveEntrySources(List<String> sourceIds) {
        List<String> out = new ArrayList<>();
        if (sourceIds == null) return out;
        for (String s : sourceIds) {
            if (s == null || !s.startsWith("entry:")) continue;
            try {
                long id = Long.parseLong(s.substring("entry:".length()));
                if (store.memoryRow(id) != null && !out.contains(s)) out.add(s);
            } catch (NumberFormatException ignored) {}
        }
        return out;
    }

    private long addDerivedTracked(String kind, String scope, String workKey, String text, List<String> sources) {
        List<String> live = liveEntrySources(sources);
        if (live.isEmpty()) return -1;
        long gen = store.deletionGeneration();
        long id = store.addDerived(gen, kind, scope, workKey, text, live);
        if (id > 0) {
            derivedRowIds.put(kind + ":" + id, id);
            lastGeneration = store.deletionGeneration();
        }
        return id;
    }

    private void persistEvent(PersonalityEvolution.Event e, String workKey) {
        if (e == null) return;
        List<String> sources = List.of(e.evidenceId());
        addDerivedTracked("character_event", "memory", workKey, eventToJson(e), sources);
    }

    private void persistJokeState(InsideJokeStateMachine.Joke j, long nowMs, String workKey) {
        if (j == null) return;
        List<String> sources = liveEntrySources(j.sourceMemoryIds);
        if (sources.isEmpty()) return;
        Long old = derivedRowIds.get("ik:" + j.id);
        if (old != null && old > 0) {
            try { store.deleteDerived(old, "phase17_update"); } catch (RuntimeException ignored) {}
            derivedRowIds.remove("ik:" + j.id);
        }
        long gen = store.deletionGeneration();
        long id = store.addDerived(gen, "inside_joke", "memory", workKey,
                InsideJokeStateMachine.toJson(j, nowMs), sources);
        if (id > 0) {
            derivedRowIds.put("ik:" + j.id, id);
            lastGeneration = store.deletionGeneration();
        } else {
            lastGeneration = store.deletionGeneration();
        }
    }

    private void persistRejection(InsideJokeStateMachine.Rejection r, long nowMs, String workKey, List<String> fallbackSources) {
        if (r == null) return;
        List<String> sources = liveEntrySources(r.sourceMemoryIds());
        if (sources.isEmpty()) sources = liveEntrySources(fallbackSources);
        if (sources.isEmpty()) return;
        addDerivedTracked("inside_joke_rejection", "memory", workKey,
                InsideJokeStateMachine.rejectionToJson(r), sources);
    }

    private boolean persistReflection(String text, String workKey, List<String> sources, List<String> hypothesisEvidence) {
        String clean = text == null ? "" : text.strip();
        if (clean.length() < 6 || clean.length() > 200) return false;
        if (reflectionHistory.contains(clean)) return false;
        long id = addDerivedTracked("reflection", "memory", workKey, clean, sources);
        if (id <= 0) return false;
        reflectionHistory.add(clean);
        if (reflectionHistory.size() > 32) reflectionHistory.remove(0);
        return true;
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
            // Fail closed to the existing product path; never let Phase 17 break conversation or observation.
            return legacy;
        }
    }

    /** SHADOW: diagnostics and numeric counters only. No writes, no retrieval, no calls, decision unchanged. */
    private AutonomyTypes.Decision shadow(AutonomyBridge.Observation o, AutonomyTypes.Decision legacy, boolean userTurn, long wallMs) {
        String screen = safe(o.screenText()), sub = safe(o.subtitle()), user = safe(o.userText());
        String all = screen + " " + sub + " " + user;
        JapaneseHumor.Context hc = new JapaneseHumor.Context();
        hc.scene = screen; hc.userUtterance = user; hc.observation = sub.isBlank() ? clip(screen, 80) : clip(sub, 80);
        boolean distress = NEG_DISTRESS.matcher(all).find();
        boolean serious = distress || o.tense() || "勉強".equals(o.activity()) || "読書".equals(o.activity());
        hc.signal = new JapaneseHumor.Signal(o.userSpeaking(), distress, serious, 0.6, 0.0,
                o.userSpeaking() ? 1.0 : 0.0, false, o.tense() ? "tense_scene" : "");
        JapaneseHumor.Decision hd = JapaneseHumor.decideWithStrategy(hc, JapaneseHumor.STRATEGY_C_RULES_SMALL_JUDGE, 0, 40,
                false, List.of());
        double jokeValue = hd.isJoke() ? 0.58 + 0.08 * hd.intensity : 0.0;
        SpeechArbitration.Input in = new SpeechArbitration.Input(userTurn && !user.isBlank(), o.userSpeaking(),
                !userTurn && (o.mediaDialogue() || ("動画".equals(o.activity())
                        && looksLikeExplanation(all))),
                "勉強".equals(o.activity()) || "読書".equals(o.activity()), false, o.tense(), serious, false,
                0.0, "", "", "", jokeValue, hd.isJoke() ? hd.text : "", hd.bodyId, 0.0, "", "",
                false, legacy.action(), legacy.text(), legacy.animation(), legacy.emotion());
        SpeechArbitration.Outcome out = SpeechArbitration.arbitrate(in);
        boolean legacySpeaks = SpeechArbitration.legacyEmits(legacy.action()) && !legacy.text().isBlank();
        boolean proposedSpeaks = SpeechArbitration.legacyEmits(SpeechArbitration.actionFor(out, legacy.action()))
                && !out.text().isBlank();
        boolean vetoed = !hd.blocked.isEmpty();
        Phase17Flags.shadowObserved(legacySpeaks, proposedSpeaks, vetoed);
        lastOutcome = new Outcome(Phase17Flags.Mode.SHADOW, out.channel(), out.reason(), out.text(), "", 0.0,
                hd.text, jokeValue, "", 0.0, vetoed, false, List.of(), List.of(), "");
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
        int worldEvents = 0;
        if (world != null) {
            try { worldContext = clip(world.promptContext(now, now), 240); worldEvents = world.eventCount(); }
            catch (RuntimeException ignored) {}
        }
        boolean screenUsable = permitted && !Rules.confidential(screen + " " + sub) && (screen.length() + sub.length() >= 8);
        boolean writeConsent = store.flag("narrativeMemory");
        boolean historyConsent = store.flag("history");

        // 1) Record shared-experience memories into Phase 16 SQLite entries (the only persistent store).
        long obsEntryId = -1, userEntryId = -1;
        ExperienceDraft userExp = null, obsExp = null;
        if (actualUserTurn && historyConsent) {
            userExp = draftObservation(now, app, work, activity, "", "", userText, true, 0.6);
            String sig = "user|" + userText;
            if (!sig.equals(lastExperienceSig)) {
                userEntryId = recordDraft(store, userExp, now);
                if (userEntryId > 0) { recordedMemories++; pendingEvidence++; lastExperienceSig = sig; }
            }
        }
        if (screenUsable && writeConsent) {
            obsExp = draftObservation(now, app, work, activity, screen, sub, "", false, importance);
            String sig = "obs|" + wk + "|" + obsExp.text();
            boolean repeatSoon = sig.equals(lastExperienceSig) && now - lastExperienceAt < 20_000L;
            if (repeatSoon) dedupedObservations++;
            else {
                obsEntryId = recordDraft(store, obsExp, now);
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

        // 2) User turn handling: explicit preferences, joke feedback/rejection, relationship evidence.
        handleUserTurn(actualUserTurn, userText, userEntryId, wk, now);

        // 3) Retrieve only lexically relevant shared-experience memories (abstain when none).
        String query = (userText + " " + sub + " " + clip(screen, 140) + " " + work).strip();
        List<RecallView> recalls = new ArrayList<>();
        for (RecallView r : recallCanonical(store, query, 5, now)) {
            // Never recall the entry recorded from this very tick as if it were a past memory.
            if (r.id() == obsEntryId || r.id() == userEntryId) continue;
            recalls.add(r);
            if (recalls.size() >= 4) break;
        }
        // Retrieval counters are touched by the canonical SharedExperienceMemory.recall itself.

        // 4) Reflection with StructuredReflection + CognitiveCompanion (TruthMaintenanceLayer, NarrativeUnderstanding, OccAppraisal) + WorldModelSession + ReflectionTiming.
        String obsText = obsExp != null ? obsExp.text() : (actualUserTurn ? userText : "");
        String refText = "";
        String refTextCandidate = "";
        double refValue = 0.0;
        String hypId = "";
        boolean dueReflection = pendingEvidence > 0 && now - lastReflectAt >= 60_000L
                && (pendingEvidence >= 2 || now - sessionStartedAt >= 60_000L || pendingEvidence >= 3);
        if (dueReflection) {
            List<String> evidenceIds = new ArrayList<>();
            String subject = subjectFor(wk, app, actualUserTurn);
            int obsPolarity = polarityOf(obsText);
            if (!obsText.isBlank()) {
                String evId = "p17:obs:" + (primaryEntry > 0 ? primaryEntry : ++seq);
                StructuredReflection.Evidence ev = new StructuredReflection.Evidence(evId,
                        primaryEntry > 0 ? Long.toString(primaryEntry) : "", subject, "experience",
                        keyword(obsText), "observed", 0.78, obsPolarity, now, clip(obsText, 90),
                        CAUSAL_RE.matcher(obsText).find(), CAUSAL_RE.matcher(obsText).find() ? keyword(obsText) : "",
                        CAUSAL_RE.matcher(obsText).find() ? "observation" : "");
                if (!reflection.addEvidence(ev, now)) droppedFuture++;
                evidenceIds.add(evId);
                ingestCognitive(evId, subject, keyword(obsText), obsText, wk, obsPolarity, now, actualUserTurn);
            }
            String positiveKw = "", negativeKw = "";
            boolean contradiction = false;
            for (RecallView r : recalls) {
                String rSubject = subjectFor(MemoryKeys.workKey(r.workKey()), app, false);
                int pol = polarityOf(r.text());
                String evId = "p17:mem:" + r.id() + ":" + (++seq);
                StructuredReflection.Evidence ev = new StructuredReflection.Evidence(evId, Long.toString(r.id()),
                        rSubject, "experience", keyword(r.text()), "recalled_memory", 0.66, pol, now,
                        clip(r.text(), 90), CAUSAL_RE.matcher(r.text()).find(), "", "");
                if (!reflection.addEvidence(ev, now)) droppedFuture++;
                evidenceIds.add(evId);
                ingestCognitive(evId, rSubject, keyword(r.text()), r.text(), wk, pol, now, false);
                if (pol < 0) negativeKw = keyword(r.text());
                if (pol > 0) positiveKw = keyword(r.text());
            }
            if (obsPolarity < 0 && !positiveKw.isBlank() || obsPolarity > 0 && !negativeKw.isBlank()) contradiction = true;
            String kw = keyword(obsText.isBlank() ? userText : obsText);
            if (!kw.isBlank()) {
                StructuredReflection.Hypothesis h;
                if (!recalls.isEmpty()) {
                    String claim = "「" + shortSubject(subject) + "」では「" + kw + "」の場面が続いている。気になるテーマなのかもしれない。";
                    h = reflection.form("h:common:" + Integer.toHexString((subject + kw).hashCode()), "この先どう展開するのかな？",
                            claim, subject, "experience", "", 0.42, false, now);
                    if (contradiction) {
                        String prev = !negativeKw.isBlank() ? negativeKw : positiveKw;
                        String cClaim = "前に「" + prev + "」、今回は「" + kw + "」。印象が変わったのかな？";
                        StructuredReflection.Hypothesis ch = reflection.form("h:contra:" + Integer.toHexString((subject + kw + prev).hashCode()),
                                "本当に印象が変わったのか、もう少し見てみたい。", cClaim, subject, "experience", "", 0.44, false, now);
                        if (ch != null) { reflection.markCorrected(ch.id, now); hypId = ch.id; }
                    }
                } else {
                    String claim = "「" + kw + "」は初めて見る。どういうものか気になる。";
                    h = reflection.form("h:new:" + Integer.toHexString((subject + kw).hashCode()),
                            "「" + kw + "」についてもう少し知りたいな。", claim, subject, "experience", "", 0.36, false, now);
                }
                if (hypId.isBlank() && h != null) hypId = h.id;
                if (CAUSAL_RE.matcher(obsText).find()) {
                    StructuredReflection.Hypothesis ch = reflection.form("h:cause:" + Integer.toHexString((subject + kw).hashCode()),
                            "なぜそうなったのか確かめたい。", "「" + kw + "」には理由がありそう。原因を確かめたい。",
                            subject, "experience", "", 0.50, false, now);
                    if (ch != null && hypId.isBlank()) hypId = ch.id;
                }
            }
            reflection.reflect(now);
            if (hypId.isBlank()) {
                List<StructuredReflection.Hypothesis> noteworthy = reflection.noteworthy(now);
                if (!noteworthy.isEmpty()) hypId = noteworthy.get(0).id;
            }
            boolean userSpeaking = o.userSpeaking();
            boolean videoExplanation = videoExplanation(o, activity, screen + " " + sub, actualUserTurn);
            boolean focused = focused(activity);
            boolean seriousTense = o.tense() || isSerious(obsText, userText);
            StructuredReflection.Speech speech = reflection.decideSpeech(now, screen + " " + worldContext, userSpeaking,
                    videoExplanation, focused, seriousTense);
            String timingBlocked = reflectionTiming.blockReason(now, hypId, false, actualUserTurn, false, userSpeaking,
                    videoExplanation, o.tense(), false, null);
            if (speech != null && timingBlocked.isEmpty()) {
                // Keep reflection valuable but below a strong grounded joke/inside joke in the unified arbitration.
                refTextCandidate = speech.text(); refValue = Math.min(0.72, speech.value());
            }
            // Persist a noteworthy reflection as a derived record (requires a live entry source).
            List<String> refSources = new ArrayList<>();
            if (primaryEntry > 0) refSources.add("entry:" + primaryEntry);
            for (RecallView r : recalls) refSources.add("entry:" + r.id());
            StructuredReflection.Hypothesis top = hypId.isBlank() ? null : reflection.hypothesis(hypId);
            String persistText = speech != null ? speech.text() : top == null ? "" : top.claim;
            if (top != null && reflectionPersistTiming.blockReason(now, top.id, false, false, false, userSpeaking,
                    videoExplanation, o.tense(), false, null).isEmpty()) {
                if (persistReflection(persistText, wk, refSources, evidenceIds)) {
                    reflectionPersisted++;
                    reflectionPersistTiming.spoken(now, top.id);
                    try { cognitive.truth().derive("p17:" + top.id, top.subject, top.claim, evidenceIds,
                            top.confidence, "reflection", wk); } catch (RuntimeException ignored) {}
                    // Bounded character evolution driven by reflection evidence, never by view count.
                    if (primaryEntry > 0) {
                        String evSrc = "entry:" + primaryEntry;
                        personality.applyTraitExperience("curiosity", top.confidence >= 0.5 ? 0.5 : 0.25, evSrc, now,
                                "reflect:trait:" + top.id);
                        persistEvent(personality.lastEvent(), wk);
                        String topicKey = !wk.isBlank() ? "work:" + wk : (!app.isBlank() ? "app:" + app : "");
                        if (!topicKey.isBlank()) {
                            personality.reconsiderOwnOpinion(topicKey, contradiction ? -0.03 : 0.02, evSrc, now);
                            persistEvent(personality.lastEvent(), wk);
                            personality.addAfterglowEvent(topicKey, obsPolarity < 0 ? -0.6 : 0.5, 0.6, evSrc, now);
                            persistEvent(personality.lastEvent(), wk);
                        }
                    }
                }
            }
            pendingEvidence = 0;
            lastReflectAt = now;
        }
        // pick latest noteworthy reflection text for prompt/recalled context (even if timing blocked speech)
        if (refTextCandidate.isBlank() && !reflectionHistory.isEmpty()) {
            // no fresh candidate this tick; do not reuse old reflection as new speech
        }

        // 5) Inside joke lifecycle and humor decision.
        boolean videoExplanation = videoExplanation(o, activity, screen + " " + sub, actualUserTurn);
        boolean focused = focused(activity);
        boolean seriousTense = o.tense() || isSerious(obsText, userText);
        boolean distress = NEG_DISTRESS.matcher(userText + " " + screen + " " + sub).find();
        boolean quietPreferred = store.flag("preferSilent");
        boolean humorAverse = store.prefs.getBoolean("humorAverse", false);
        double receptivity = clamp(store.prefs.getInt("humorReceptivity", 60) / 100.0, 0.0, 1.0);
        insideJokes.advance(now);
        String ikTopic = !wk.isBlank() ? wk : (!app.isBlank() ? app : "");
        List<String> activeSources = new ArrayList<>();
        if (obsEntryId > 0) activeSources.add("entry:" + obsEntryId);
        else if (userEntryId > 0) activeSources.add("entry:" + userEntryId);
        for (var r : recalls) if (!activeSources.contains("entry:" + r.id()) && (obsEntryId > 0 || userEntryId > 0))
            activeSources.add("entry:" + r.id());
        String seedLabel = quoteLabel(screen + " " + sub + " " + userText);
        if (seedLabel.isBlank() && (!wk.isBlank() || !work.isBlank())) seedLabel = work.length() <= 16 ? work : work.substring(0, 15);
        if (seedLabel.isBlank()) seedLabel = keyword(obsText);
        String seedId = "joke:" + Integer.toHexString((seedLabel + "|" + ikTopic).hashCode());
        boolean seededNow = false;
        if (!seedLabel.isBlank() && ikTopic != null && !seedLabel.isBlank() && !activeSources.isEmpty()
                && CUE_SEED.matcher(screen + " " + sub + " " + userText).find()
                && !recalls.isEmpty() && !insideJokes.hasJoke(seedId)
                && insideJokes.seed(seedId, seedLabel, ikTopic, activeSources, now) != null) {
            InsideJokeStateMachine.Joke seeded = insideJokes.joke(seedId);
            persistJokeState(seeded, now, wk);
            seededNow = true;
        }
        InsideJokeStateMachine.Joke chosenJoke = seededNow ? null : insideJokes.consider(ikTopic, now);
        String insideJokeText = "";
        double insideJokeValue = 0.0;
        if (chosenJoke != null) {
            double fresh = insideJokes.freshness(chosenJoke, now);
            if (fresh >= InsideJokeStateMachine.MIN_FRESHNESS) {
                insideJokeText = InsideJokeStateMachine.candidateTemplate(chosenJoke, 0);
                insideJokeValue = clamp(0.52 + 0.42 * fresh, 0.0, 0.95);
            }
        }

        JapaneseHumor.Context hc = new JapaneseHumor.Context();
        hc.scene = screen; hc.userUtterance = userText;
        hc.observation = sub.isBlank() ? clip(screen, 80) : clip(sub, 80);
        hc.prediction = "";
        for (var r : recalls) {
            String label = "";
            for (InsideJokeStateMachine.Joke j : insideJokes.jokes())
                if (j.sourceMemoryIds.contains("entry:" + r.id()) || j.topicKey.equals(MemoryKeys.workKey(r.workKey())))
                    label = j.label;
            hc.memories.add(new JapaneseHumor.Memory(Long.toString(r.id()), MemoryKeys.workKey(r.workKey()), label,
                    List.of(), clip(r.text(), 120)));
        }
        if (chosenJoke != null) {
            for (String src : chosenJoke.sourceMemoryIds) {
                if (src.startsWith("entry:")) {
                    String id = src.substring("entry:".length());
                    boolean exists = hc.memories.stream().anyMatch(m -> m.id().equals(id));
                    if (!exists) hc.memories.add(new JapaneseHumor.Memory(id, ikTopic, chosenJoke.label, List.of(), chosenJoke.label));
                }
            }
            hc.targetLabel = chosenJoke.label; hc.targetTopic = chosenJoke.topicKey; hc.preferredLabel = chosenJoke.label;
        }
        hc.rejectedTopics.addAll(insideJokes.rejectedTerms());
        for (var neg : negativeFeedback) {
            hc.feedbackHistory.add(new JapaneseHumor.Rejection(neg.jokeId(), neg.topicKey(), neg.label(), "", neg.atMs()));
        }
        hc.signal = new JapaneseHumor.Signal(o.userSpeaking(), distress, seriousTense || focused, receptivity,
                0.0, o.userSpeaking() ? 1.0 : 0.0, humorAverse,
                o.tense() ? "tense_scene" : distress ? "distress" : "");
        hc.situation = o.tense() ? "tense_scene" : distress ? "distress" : "";
        hc.activity = activity;
        hc.relationship = 0.3;
        boolean legacySpeech = legacy.emitsText() && !legacy.text().isBlank();
        List<JapaneseHumor.Candidate> external = new ArrayList<>();
        if (legacySpeech) {
            List<String> topicKeys = legacy.topicKey() == null || legacy.topicKey().isBlank() ? List.of() : List.of(legacy.topicKey());
            external.add(new JapaneseHumor.Candidate(AutonomyBridge.speakable(legacy.text()), "tsukkomi", "external",
                    legacy.usedMemoryIds() == null ? List.of() : legacy.usedMemoryIds(), topicKeys, "", 1, false));
        }
        boolean deepSeekAllowed = store.prefs.getBoolean("phase17DeepSeekHumor", false)
                && Phase17Budget.canSpend(store, "humor", 2000, 120, 0, false, now);
        JapaneseHumor.Decision hd = JapaneseHumor.decideWithStrategy(hc, JapaneseHumor.STRATEGY_C_RULES_SMALL_JUDGE,
                0, 40, false, external);
        List<String> vetoes = new ArrayList<>();
        boolean legacyVetoed = false;
        if (legacySpeech && !external.isEmpty()) {
            List<String> extVetoes = JapaneseHumor.unifiedCandidateCheck(hc, external.get(0));
            if (!extVetoes.isEmpty()) { legacyVetoed = true; legacyVetoes++; vetoes.addAll(extVetoes); }
        }
        if (!hd.vetoes.isEmpty()) vetoes.addAll(hd.vetoes);
        boolean jokeIsInside = hd.isJoke() && "inside_joke".equals(hd.humorType);
        double jokeValue = hd.isJoke() && !jokeIsInside ? clamp(0.58 + 0.08 * hd.intensity, 0, 0.95) : 0.0;
        String jokeText = hd.isJoke() && !jokeIsInside ? hd.text : "";
        String jokeBody = hd.bodyId;
        if (jokeIsInside && insideJokeText.isBlank()) {
            insideJokeText = hd.text;
            insideJokeValue = 0.80;
        }
        boolean hasBlockedHumor = hd.blocked.stream().anyMatch(b -> !"none".equals(b.humorType()));
        boolean hardRejection = !hc.rejectedTopics.isEmpty() || !hc.rejectedJokeIds.isEmpty()
                || vetoes.contains("explicit_rejection") || vetoes.contains("deleted_memory");
        boolean silentTsukkomi = hasBlockedHumor && !hardRejection && !legacySpeech && !distress
                && (o.userSpeaking() || focused || videoExplanation || quietPreferred || seriousTense || o.tense());
        if (legacyVetoed && legacySpeech) vetoes.add("external_speech_vetoed");

        // 6) Unified arbitration (speech / reflection / joke / inside joke / silent body / quiet observation).
        boolean suppressLegacy = legacyVetoed;
        SpeechArbitration.Input in = new SpeechArbitration.Input(actualUserTurn, o.userSpeaking(), videoExplanation,
                focused, quietPreferred, o.tense(), seriousTense || focused, false,
                refValue, refTextCandidate, "curious_lean", hypId,
                jokeValue, jokeText, jokeBody,
                insideJokeValue, insideJokeText, "laugh_shoulder",
                silentTsukkomi, suppressLegacy ? "SILENCE" : legacy.action(), suppressLegacy ? "" : legacy.text(),
                legacy.animation(), legacy.emotion());
        SpeechArbitration.Outcome out = SpeechArbitration.arbitrate(in);
        List<String> usedMemoryIds = new ArrayList<>();
        for (var r : recalls) if (!usedMemoryIds.contains(Long.toString(r.id()))) usedMemoryIds.add(Long.toString(r.id()));
        List<String> recalledLines = new ArrayList<>();
        for (var r : recalls) recalledLines.add("[" + r.label() + "] " + clip(r.text(), 70));

        boolean replaced = false;
        AutonomyTypes.Decision result = legacy;
        if (!actualUserTurn) {
            boolean legacyEmits = SpeechArbitration.legacyEmits(legacy.action()) && !legacy.text().isBlank();
            boolean shouldReplace = shouldReplace(legacy, out, legacyEmits, suppressLegacy, silentTsukkomi);
            if (shouldReplace) {
                result = withChannel(legacy, out, usedMemoryIds, recalledLines);
                replaced = true;
                replacedDecisions++;
                if (out.channel() == SpeechArbitration.Channel.INSIDE_JOKE && chosenJoke != null) {
                    InsideJokeStateMachine.Joke after = insideJokes.markUsed(chosenJoke.id, now);
                    if (after != null) {
                        persistJokeState(after, now, wk);
                        lastJokeId = after.id; lastJokeLabel = after.label; lastJokeTopic = after.topicKey;
                        lastJokeText = out.text(); lastJokeAt = now;
                        insideJokesUsed++;
                    }
                } else if (out.channel() == SpeechArbitration.Channel.JOKE_TSUKKOMI) {
                    jokesUsed++;
                    lastJokeId = jokeIsInside ? lastJokeId : "";
                    lastJokeLabel = "";
                    lastJokeTopic = ikTopic;
                    lastJokeText = out.text();
                    lastJokeAt = now;
                } else if (out.channel() == SpeechArbitration.Channel.SPONTANEOUS_REFLECTION) {
                    reflectionSpoken++;
                    reflectionTiming.spoken(now, hypId);
                    refText = out.text();
                }
            } else if (suppressLegacy && legacyEmits) {
                // External candidate vetoed by unified guard: never let it reach speech even if arbitration preserved it.
                SpeechArbitration.Outcome quiet = new SpeechArbitration.Outcome(SpeechArbitration.Channel.QUIET_OBSERVATION,
                        "", "curious_lean", "external_guard_veto", "", out.suppressed(), true);
                result = withChannel(legacy, quiet, usedMemoryIds, recalledLines);
                replaced = true;
                replacedDecisions++;
                out = quiet;
            }
        }
        if (out.channel() != SpeechArbitration.Channel.NORMAL_CONVERSATION || replaced) lastChannel = out.channel().name();
        Phase17Flags.optInAction(replaced, legacyVetoed, out.channel().name());
        String summary = "mode=opt_in memories=" + recordedMemories + " recalls=" + recalls.size()
                + " pending=" + pendingEvidence + " reflections=" + reflectionPersisted + "/" + reflectionSpoken
                + " jokes=" + jokesUsed + " inside=" + insideJokesUsed + " veto=" + legacyVetoed
                + " generated=" + replaced + " channel=" + out.channel().name();
        lastOutcome = new Outcome(Phase17Flags.Mode.EXPLICIT_OPT_IN, out.channel(), out.reason(), out.text(),
                refText.isBlank() ? refTextCandidate : refText, refValue, jokeText, jokeValue,
                insideJokeText, insideJokeValue, legacyVetoed, replaced, usedMemoryIds, vetoes, hypId);
        lastSummary = summary;
        return result;
    }

    private String lastSummary = "";

    private boolean shouldReplace(AutonomyTypes.Decision legacy, SpeechArbitration.Outcome out, boolean legacyEmits,
                                  boolean suppressLegacy, boolean silentTsukkomi) {
        if (out == null) return false;
        if (out.channel() == SpeechArbitration.Channel.NORMAL_CONVERSATION) return false;
        if (out.channel() == SpeechArbitration.Channel.QUIET_OBSERVATION || out.channel() == SpeechArbitration.Channel.SILENT_BODY_REACTION) {
            if (!legacyEmits && !suppressLegacy) {
                if (!out.animation().equals(legacy.animation()) && !"idle_alive".equals(out.animation())) return true;
                if (out.channel() == SpeechArbitration.Channel.SILENT_BODY_REACTION && silentTsukkomi) return true;
                return !out.animation().equals(legacy.animation()) && "emotional_silence".equals(out.animation());
            }
            return true;
        }
        return true; // reflection / joke / inside joke won arbitration
    }

    private AutonomyTypes.Decision withChannel(AutonomyTypes.Decision d, SpeechArbitration.Outcome out,
                                              List<String> extraMemories, List<String> extraRecalled) {
        String action = SpeechArbitration.actionFor(out, d.action());
        boolean emits = SpeechArbitration.legacyEmits(action) && out.text() != null && !out.text().isBlank();
        if (out.channel() == SpeechArbitration.Channel.SILENT_BODY_REACTION || out.channel() == SpeechArbitration.Channel.QUIET_OBSERVATION) {
            action = "idle_alive".equals(out.animation()) ? "SILENCE" : "BODY_GESTURE";
            emits = false;
        }
        boolean voice = emits && d.voiceAllowed();
        String text = emits ? AutonomyBridge.speakable(out.text()) : "";
        String emotion = switch (out.channel()) {
            case JOKE_TSUKKOMI, INSIDE_JOKE -> "funny";
            case SPONTANEOUS_REFLECTION -> "curious";
            default -> d.emotion();
        };
        String intent = switch (out.channel()) {
            case JOKE_TSUKKOMI -> "joke_tsukkomi";
            case INSIDE_JOKE -> "inside_joke";
            case SPONTANEOUS_REFLECTION -> "reflection";
            case SILENT_BODY_REACTION -> "silent_tsukkomi";
            default -> d.intent();
        };
        List<String> used = new ArrayList<>(d.usedMemoryIds() == null ? List.of() : d.usedMemoryIds());
        for (String m : extraMemories) if (!used.contains(m)) used.add(m);
        List<String> recalled = new ArrayList<>(d.recalled() == null ? List.of() : d.recalled());
        for (String r : extraRecalled) if (!recalled.contains(r) && recalled.size() < 8) recalled.add(r);
        if (emits && out.text() != null && !recalled.contains(out.text()) && recalled.size() < 8) recalled.add(out.text());
        List<String> reasons = new ArrayList<>(d.reasons() == null ? List.of() : d.reasons());
        reasons.add("phase17:" + out.channel().name() + ":" + out.reason());
        if (reasons.size() > 8) reasons = new ArrayList<>(reasons.subList(reasons.size() - 8, reasons.size()));
        String animation = out.animation() == null || out.animation().isBlank() ? d.animation() : out.animation();
        return new AutonomyTypes.Decision(d.tickId(), d.tSec(), d.sessionId(), action, voice, "PHASE17_" + out.channel().name(),
                reasons, text, d.innerThought(), emotion, animation, intent, d.topicKey(), d.salience(), d.thinkStrength(),
                d.thoughtScore(), d.momentum(), d.moodValence(), d.moodArousal(), d.stagedCount(), d.activeOpinions(),
                d.reflected(), d.opinionRevised(), d.opinionTopicRevised(), used, d.surfacedTopicId(), d.llmCalls(),
                d.injection(), d.hudOscillation(), d.arc(), d.apiSaved(), d.delegated(), d.expressions(), d.topicSummary(),
                recalled);
    }

    private void handleUserTurn(boolean actualUserTurn, String userText, long userEntryId, String wk, long now) {
        if (!actualUserTurn || userEntryId <= 0) return;
        String ev = "entry:" + userEntryId;
        // Explicit user preference statement -> user model only (never own preferences).
        Matcher pm = PREF_STATEMENT.matcher(userText);
        if (pm.find()) {
            String topic = pm.group(1).strip();
            double value = pm.group(2).contains("好き") || pm.group(2).contains("得意") ? 0.65 : -0.65;
            if (!topic.isBlank()) {
                personality.observeUserStatement(topic, value, ev, now);
                persistEvent(personality.lastEvent(), wk);
            }
        }
        // Relationship evidence only on explicit reaction; absence/quiet is never penalized.
        if (POSITIVE_REACTION.matcher(userText).find() && !NEGATIVE_REACTION.matcher(userText).find()
                && !REJECT_CUE.matcher(userText).find()) {
            personality.recordRelationshipEvidence("conversationalCloseness", 0.02, ev, now);
            persistEvent(personality.lastEvent(), wk);
            personality.recordRelationshipEvidence("topicSharedness", 0.015, ev, now);
            persistEvent(personality.lastEvent(), wk);
        }
        boolean reject = REJECT_CUE.matcher(userText).find() || JapaneseHumor.isExplicitReject(userText);
        boolean positive = JapaneseHumor.isExplicitPositive(userText) && !reject;
        boolean negative = JapaneseHumor.isExplicitNegative(userText) && !reject;
        String ikTopic = !wk.isBlank() ? wk : lastJokeTopic;
        if (reject && (!lastJokeId.isBlank() || !lastJokeLabel.isBlank() || !lastJokeText.isBlank())) {
            String label = !lastJokeLabel.isBlank() ? lastJokeLabel : clip(lastJokeText, 16);
            List<String> src = new ArrayList<>();
            InsideJokeStateMachine.Joke existing = lastJokeId.isBlank() ? null : insideJokes.joke(lastJokeId);
            if (existing != null) src.addAll(existing.sourceMemoryIds);
            if (src.isEmpty()) src.add(ev);
            InsideJokeStateMachine.Rejection r = insideJokes.reject(lastJokeId, label, ikTopic, src, "explicit_reject_user", now);
            persistRejection(r, now, wk, List.of(ev));
            for (InsideJokeStateMachine.Joke j : insideJokes.jokes())
                if (j.state == InsideJokeStateMachine.State.REJECTED && derivedRowIds.containsKey("ik:" + j.id))
                    persistJokeState(j, now, wk);
            negativeFeedback.add(new InsideJokeStateMachine.Rejection(lastJokeId, label, ikTopic, src, now, "explicit_reject"));
            lastJokeId = ""; lastJokeLabel = ""; lastJokeText = "";
        } else if (!lastJokeId.isBlank() && insideJokes.joke(lastJokeId) != null) {
            InsideJokeStateMachine.Feedback fb = positive ? InsideJokeStateMachine.Feedback.EXPLICIT_POSITIVE
                    : negative ? InsideJokeStateMachine.Feedback.EXPLICIT_NEGATIVE
                    : InsideJokeStateMachine.Feedback.NO_RESPONSE;
            insideJokes.feedback(lastJokeId, fb, now);
            InsideJokeStateMachine.Joke j = insideJokes.joke(lastJokeId);
            persistJokeState(j, now, wk);
            if (negative) negativeFeedback.add(new InsideJokeStateMachine.Rejection(lastJokeId,
                    j == null ? "" : j.label, j == null ? "" : j.topicKey, List.of(), now, "explicit_negative"));
            if (fb != InsideJokeStateMachine.Feedback.NO_RESPONSE) lastJokeId = "";
        }
    }

    private static boolean isSerious(String obsText, String userText) {
        String all = safe(obsText) + " " + safe(userText);
        return NEG_DISTRESS.matcher(all).find() || STUDY_RE.matcher(all).find() && all.contains("試験");
    }
    private static final Pattern NEG_DISTRESS = Pattern.compile("(死にたい|消えたい|つらい|辛い|苦しい|怖い|不安|助けて|"
            + "泣きたい|絶望|もうだめ|もうダメ|しんどい)");
    private static final Pattern STUDY_RE = Pattern.compile("(試験|勉強|宿題|レポート|論文|暗記|問題集)");

    private static boolean focused(String activity) {
        return "勉強".equals(activity) || "読書".equals(activity);
    }

    private static boolean videoExplanation(AutonomyBridge.Observation o, String activity, String text, boolean userTurn) {
        if (userTurn) return false;
        if (o.mediaDialogue()) return true;
        return "動画".equals(activity) && looksLikeExplanation(text);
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

    private static String quoteLabel(String text) {
        Matcher m = QUOTE.matcher(safe(text));
        return m.find() ? m.group(1) : "";
    }

    // ------------------------------------------------------------------ canonical shared-experience helpers (Phase 18 canonical memory)

    /** Narrow view over the canonical Phase 18 SharedExperienceMemory.Recalled (single source of truth). */
    record RecallView(long id, String text, String workKey, String label) {}

    private record ExperienceDraft(SharedExperienceMemory.Kind kind, String summary, String workKey, String eventId,
                                   boolean userShared, int weight, int confidence, String text) {}

    private static final Pattern P17_X_RE = Pattern.compile("(?i)(twitter|x\\.com|\\bx\\b|リポスト|ポスト|ツイート)");
    private static final Pattern P17_TECH_RE = Pattern.compile("(?i)(python|java|kotlin|javascript|typescript|api|github|gitlab|"
            + "arxiv|論文|paper|コード|実装|アルゴリズム|プログラミング|データベース|sql|llm|機械学習|技術記事|仕様|バグ|デバッグ)");
    private static final Pattern P17_STUDY_RE = Pattern.compile("(勉強|読書|問題集|単語帳|参考書|教科書|ノート|章|ページ|p\\.\\s*\\d+|"
            + "第[0-9一二三四五六七八九十]+章|復習|予習|受験|試験)");
    private static final Pattern P17_ANIME_RE = Pattern.compile("(?i)(アニメ|anime|第[0-9一二三四五六七八九十]+話|オープニング|エンディング|声優)");
    private static final Pattern P17_GAME_RE = Pattern.compile("(?i)(ゲーム|実況|プレイ|steam|switch|ps5|playstation|xbox|"
            + "レベル|ボス|クエスト|ハイスコア|ゲームオーバー|全滅|勝利|敗北)");
    private static final Pattern P17_VIDEO_RE = Pattern.compile("(?i)(youtube|ニコニコ|チャンネル|再生|動画|配信|切り抜き)");
    private static final Pattern P17_NEWS_RE = Pattern.compile("(?i)(ニュース|news|記事|ブログ|blog|解説|コラム|報道|サイト|web)");
    private static final Pattern P17_EXPLANATION_RE = Pattern.compile("(解説|説明|つまり|要するに|という意味|なぜなら|授業|講義|チュートリアル)");

    /** Maps Phase 17 observation categories onto the canonical Phase 18 SharedExperienceMemory.Kind taxonomy. */
    static SharedExperienceMemory.Kind canonicalKind(String app, String work, String activity, String screenText,
                                                     String subtitle, boolean userTurn) {
        if (userTurn) return SharedExperienceMemory.Kind.CONVERSATION;
        String a = safe(app).strip().toLowerCase(Locale.ROOT);
        String w = safe(work).strip().toLowerCase(Locale.ROOT);
        String act = activity == null ? "" : activity.strip();
        String text = (safe(screenText) + " " + safe(subtitle)).strip();
        String all = (a + " " + w + " " + act + " " + text).toLowerCase(Locale.ROOT);
        String lowerText = text.toLowerCase(Locale.ROOT);
        if (P17_X_RE.matcher(a).find() || P17_X_RE.matcher(w).find() || text.startsWith("X ") || text.contains("@")
                && (text.contains("リポスト") || text.contains("いいね"))) return SharedExperienceMemory.Kind.WEB_FINDING;
        if (P17_GAME_RE.matcher(a).find() || "ゲーム".equals(act) || P17_GAME_RE.matcher(text).find())
            return SharedExperienceMemory.Kind.GAME_STREAM;
        if (P17_ANIME_RE.matcher(w).find() || P17_ANIME_RE.matcher(text).find() || w.contains("アニメ"))
            return SharedExperienceMemory.Kind.WATCHED_ANIME;
        if (P17_TECH_RE.matcher(w).find() || P17_TECH_RE.matcher(text).find()) return SharedExperienceMemory.Kind.WEB_FINDING;
        if ("勉強".equals(act) || "読書".equals(act) || P17_STUDY_RE.matcher(a).find() || P17_STUDY_RE.matcher(w).find()
                || P17_STUDY_RE.matcher(text).find()) return SharedExperienceMemory.Kind.READING;
        if (P17_VIDEO_RE.matcher(a).find() || P17_VIDEO_RE.matcher(w).find()) return SharedExperienceMemory.Kind.WATCHED_VIDEO;
        if (P17_NEWS_RE.matcher(a).find() || P17_NEWS_RE.matcher(w).find() || P17_NEWS_RE.matcher(text).find())
            return SharedExperienceMemory.Kind.WEB_FINDING;
        if ("動画".equals(act)) return SharedExperienceMemory.Kind.WATCHED_VIDEO;
        return SharedExperienceMemory.Kind.WEB_FINDING;
    }

    /** Existing Phase 17 explanation cue (suppresses humor while a video/article is being explained; not a memory layer). */
    static boolean looksLikeExplanation(String text) {
        return text != null && !text.isBlank() && P17_EXPLANATION_RE.matcher(text).find();
    }

    private static ExperienceDraft draftObservation(long wallMs, String app, String work, String activity,
                                                    String screenText, String subtitle, String userText,
                                                    boolean userTurn, double importance) {
        String safeWork = MemoryKeys.workKey(work == null ? "" : work);
        String eventId = "obs_" + Long.toString(wallMs, 36) + "_" + Integer.toHexString(
                (safe(app) + "|" + safe(screenText) + "|" + safe(subtitle)).hashCode());
        boolean user = userTurn || (userText != null && !userText.isBlank() && safe(screenText).isBlank());
        SharedExperienceMemory.Kind kind = canonicalKind(app, work, activity, screenText, subtitle, user);
        String text;
        if (user) {
            text = safe(userText).strip();
        } else {
            String s = safe(screenText).strip();
            String sub = safe(subtitle).strip();
            if (!sub.isEmpty() && !s.contains(sub)) s = s.isEmpty() ? sub : s + " / " + sub;
            text = s;
        }
        if (text.length() > 240) text = text.substring(0, 239) + "…";
        double imp = Double.isFinite(importance) ? Math.max(0.0, Math.min(1.0, importance)) : 0.55;
        int weight = imp >= 0.7 ? 4 : 3;
        int confidence = user ? 90 : 80;
        return new ExperienceDraft(kind, text, safeWork, eventId, user, weight, confidence, text);
    }

    /** Records through the canonical Phase 18 SharedExperienceMemory (delegates to schema v6 entries + durable index). */
    private long recordDraft(Store store, ExperienceDraft d, long now) {
        if (store == null || d == null || d.summary().isBlank()) return -1;
        return SharedExperienceMemory.record(store, d.kind(), d.workKey(), d.eventId(), d.summary(), "",
                d.weight(), d.confidence(), d.userShared(), now, List.of());
    }

    private static List<RecallView> recallCanonical(Store store, String query, int limit, long now) {
        return recallCanonical(store, query, "", limit, now);
    }

    /**
     * Normalizes a caller-supplied title/work key the same way stored {@code entries.work_key} values are
     * normalized, so chat recall and canonical shared-experience entries share one stable scope key.
     */
    static String recallWorkKey(String workKey) {
        return MemoryKeys.workKey(workKey == null ? "" : workKey);
    }

    /**
     * Keeps current-work hits first and uses cross-work hits only as bounded fallback slots. Duplicate
     * entry ids or normalized texts are collapsed so fallback cannot repeat a scoped memory or push it out.
     */
    static List<RecallView> mergeScopedRecall(List<RecallView> scoped, List<RecallView> fallback, int limit) {
        if (limit <= 0) return List.of();
        List<RecallView> out = new ArrayList<>();
        Set<Long> seenIds = new LinkedHashSet<>();
        Set<String> seenTexts = new LinkedHashSet<>();
        appendRecallViews(out, scoped, seenIds, seenTexts, limit);
        appendRecallViews(out, fallback, seenIds, seenTexts, limit);
        return out;
    }

    private static void appendRecallViews(List<RecallView> out, List<RecallView> input, Set<Long> seenIds,
                                         Set<String> seenTexts, int limit) {
        if (input == null) return;
        for (RecallView r : input) {
            if (out.size() >= limit) return;
            if (r == null) continue;
            if (!seenIds.add(r.id())) continue;
            if (!seenTexts.add(normalizeRecallText(r.text()))) continue;
            out.add(r);
        }
    }

    private static List<RecallView> toRecallViews(List<SharedExperienceMemory.Recalled> recalled) {
        List<RecallView> out = new ArrayList<>();
        if (recalled == null) return out;
        for (SharedExperienceMemory.Recalled r : recalled) {
            SharedExperienceMemory.Stored m = r.memory();
            String body = m.body() == null ? "" : m.body();
            String prefix = "[" + m.kind().label + "] ";
            String clean = body.startsWith(prefix) ? body.substring(prefix.length()) : body;
            out.add(new RecallView(m.id(), clean, m.workKey() == null ? "" : m.workKey(), m.kind().label));
        }
        return out;
    }

    /**
     * Recalls shared experiences, using the current work scope first when {@code workKey} normalizes to a
     * non-empty key and filling any remaining slots from the unscoped lexical recall as cross-work fallback.
     * Deletion/tombstone fail-closed checks and the relevance floor remain inside SharedExperienceMemory.recall.
     */
    private static List<RecallView> recallCanonical(Store store, String query, String workKey, int limit, long now) {
        if (store == null || query == null || query.strip().length() < 2 || limit <= 0) return List.of();
        String scope = recallWorkKey(workKey);
        List<RecallView> scoped = scope.isEmpty() ? List.of()
                : toRecallViews(SharedExperienceMemory.recall(store, query, scope, now, limit));
        if (scoped.size() >= limit) return mergeScopedRecall(scoped, List.of(), limit);
        List<RecallView> fallback = toRecallViews(SharedExperienceMemory.recall(store, query, "", now, limit));
        return mergeScopedRecall(scoped, fallback, limit);
    }

    // ------------------------------------------------------------------ prompt context (no extra API calls)

    /** Context appended to the existing single think/chat request only in explicit opt-in; empty in LEGACY/SHADOW. */
    String promptContext(AutonomyBridge.Observation o, String query, long nowMs) {
        if (store == null || !Phase17Flags.optIn(store) || stale()) return "";
        try {
            ensureFresh();
            List<RecallView> recalls = recallCanonical(store, query, 4, nowMs);
            String recall = recallSection(recalls, "共有体験の記憶（参考・未確認、閲覧は同意ではない）:", 80, 600);
            String reflection = "";
            if (!reflectionHistory.isEmpty()) {
                reflection = "直近の考察（未確認の仮説を含む）: " + clip(reflectionHistory.get(reflectionHistory.size() - 1), 80);
            }
            String ps = personality.promptFragment(nowMs);
            String persona = ps.isBlank() ? "" : clip(ps, 220);
            String ik = insideJokeSummary(nowMs);
            return joinSections(List.of(recall, reflection, persona, ik), 900);
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    /**
     * Deduplicated recall block for a prompt (whole lines only). Duplicate ids or normalized texts
     * are dropped, each body is clipped to {@code perItemChars}, and lines stop being added before
     * the cap would be crossed instead of cutting a line in half.
     */
    static String recallSection(List<RecallView> recalls, String header, int perItemChars, int maxChars) {
        if (recalls == null || recalls.isEmpty()) return "";
        String head = header == null ? "" : header.strip();
        int cap = Math.max(head.isEmpty() ? 1 : head.length(), maxChars);
        List<String> lines = new ArrayList<>();
        Set<Long> seenIds = new LinkedHashSet<>();
        Set<String> seenTexts = new LinkedHashSet<>();
        int len = head.length();
        for (RecallView r : recalls) {
            if (r == null) continue;
            if (!seenIds.add(r.id())) continue;
            if (!seenTexts.add(normalizeRecallText(r.text()))) continue;
            String line = "- [" + safe(r.label()) + "] " + clip(r.text(), perItemChars);
            int add = (len == 0 ? 0 : 1) + line.length();
            if (len + add > cap) break;
            lines.add(line);
            len += add;
        }
        if (lines.isEmpty()) return "";
        StringBuilder sb = new StringBuilder();
        if (!head.isEmpty()) sb.append(head);
        for (String line : lines) {
            if (sb.length() > 0) sb.append('\n');
            sb.append(line);
        }
        return sb.toString();
    }

    private static String normalizeRecallText(String text) {
        return safe(text).toLowerCase(Locale.ROOT)
                .replaceAll("[\\s\\p{Punct}、。，．・！？「」『』（）【】…]+", "");
    }

    /**
     * Joins whole newline-separated prompt sections under a character cap without cutting a line in
     * half: a trailing section that would overflow is dropped along with later sections. If the
     * first section alone is over the cap it is clipped at its last complete line.
     */
    static String joinSections(List<String> sections, int maxChars) {
        int cap = Math.max(1, maxChars);
        StringBuilder out = new StringBuilder();
        if (sections == null) return "";
        for (String s : sections) {
            if (s == null || s.isBlank()) continue;
            String section = s.strip();
            String candidate = out.length() == 0 ? section : out + "\n" + section;
            if (candidate.length() <= cap) {
                out.setLength(0);
                out.append(candidate);
                continue;
            }
            if (out.length() == 0) out.append(clipSection(section, cap));
            break;
        }
        return out.toString();
    }

    private static String clipSection(String section, int cap) {
        if (section.length() <= cap) return section;
        if (cap <= 1) return "…";
        int cut = section.lastIndexOf('\n', Math.min(section.length() - 1, cap - 1));
        if (cut > 0) return section.substring(0, cut).stripTrailing();
        return section.substring(0, cap - 1).stripTrailing() + "…";
    }

    private String insideJokeSummary(long nowMs) {
        StringBuilder sb = new StringBuilder();
        for (InsideJokeStateMachine.Joke j : insideJokes.jokes()) {
            if (j.state == InsideJokeStateMachine.State.REJECTED || j.state == InsideJokeStateMachine.State.DELETED) continue;
            if (sb.length() == 0) sb.append("内輪ネタ（根拠記憶がある時だけ触れる）: ");
            else sb.append("、");
            sb.append("「").append(clip(j.label, 14)).append("」").append(j.state.key)
                    .append(String.format(Locale.ROOT, "(%.2f)", insideJokes.freshness(j, nowMs)));
            if (sb.length() > 160) break;
        }
        return sb.toString();
    }

    /** Static helper for ChatPanel (existing chat request); explicit opt-in only, returns empty otherwise. */
    static String chatPromptContext(Store store, String query, String workKey, long nowMs) {
        if (store == null || !Phase17Flags.optIn(store)) return "";
        try {
            List<RecallView> recalls = recallCanonical(store, query, workKey, 4, nowMs);
            String recall = recallSection(recalls, "[共有体験の記憶（参考・未確認、閲覧は同意ではない）]", 90, 560);
            PersonalityEvolution p = new PersonalityEvolution();
            List<PersonalityEvolution.Event> events = new ArrayList<>();
            for (JSONObject row : store.derivedMemories("character_event", null, "memory")) {
                PersonalityEvolution.Event e = eventFromJson(row);
                if (e != null) events.add(e);
            }
            p.loadEvents(events);
            String pf = p.promptFragment(nowMs);
            String persona = pf.isBlank() ? "" : "[" + pf + "]";
            return joinSections(List.of(recall, persona), 800);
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
            // derived rows are cascaded by Store.deleteWorkEntries; reload the surviving records on next use
            lastGeneration = Long.MIN_VALUE;
            ensureFresh();
        } catch (RuntimeException ignored) {}
    }

    void forgetText(String deletedText) {
        if (store == null || deletedText == null || deletedText.isBlank()) return;
        if (lastJokeText != null && !lastJokeText.isBlank() && (lastJokeText.contains(deletedText) || deletedText.contains(lastJokeText))) {
            lastJokeId = ""; lastJokeLabel = ""; lastJokeText = "";
        }
        try {
            reflection.forgetMemory(deletedText);
            lastGeneration = Long.MIN_VALUE;
            ensureFresh();
        } catch (RuntimeException ignored) {}
    }

    void resetSession() {
        reflection.clear(); cognitive.clear(); reflectionTiming.reset(); reflectionPersistTiming.reset();
        pendingEvidence = 0; lastReflectAt = 0; sessionStartedAt = System.currentTimeMillis();
        negativeFeedback.clear();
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
