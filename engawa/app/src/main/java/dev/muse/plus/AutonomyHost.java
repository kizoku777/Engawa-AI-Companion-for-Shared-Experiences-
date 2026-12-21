package dev.muse.plus;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Runs the v3 engine for the overlay: one worker thread, state restored from and saved to {@link Store}
 * (narrative row {@value #KEY}), model calls through the existing {@link Ai} client with its consent, budget and usage
 * log, and decisions handed back to the overlay on the main thread. Screen frames that arrive while a step is still
 * running are dropped (the next frame carries the newer state); user turns are always queued.
 *
 * Consent mapping: a tick is processed on the device whenever the screen is permitted for observation. The cloud is
 * reached only when {@link #cloudAllowed} holds: a generative mode, not offline, data sharing on, a DeepSeek key when
 * DeepSeek is chosen. Images are attached only with the existing Flash Vision consent (deepseekImages and observeVision).
 */
final class AutonomyHost {
    static final String KEY = "autonomy:v3";
    private static final long SAVE_EVERY_MS = 60_000;

    /** Implemented by the overlay; called on the main thread. */
    interface Stage {
        /** Whether a model call fits the overlay's hourly budget right now. */
        boolean mayCall();
        void callStarted();
        void callFinished(boolean ok);
        /** Shows the decision through the existing bubble, voice, mood and body. */
        void perform(AutonomyTypes.Decision decision, AutonomyBridge.Observation observation);
        /** The raw think reply, for its optional prediction and checks (NarrativeLink.modelReply). Main thread. */
        default void thought(String raw, AutonomyBridge.Observation observation) {}
        /** Phase 17: read-only access to the overlay's current world-model session (null when unavailable). */
        default WorldModelSession worldModelForPhase17() { return null; }
        /** Shared acoustic gate instance (playback availability + VAD + YAMNet) for the canonical path. */
        default Stage11AcousticGate acousticGate() { return null; }
        default boolean playbackAudioAvailable() { return false; }
        default boolean vadSpeechNow() { return false; }
        default RuntimeBudget.Tier runtimeTier() { return RuntimeBudget.Tier.FULL; }
        default boolean unifiedSpeaking() { return false; }
        default boolean unifiedAnswering() { return false; }
        default boolean unifiedBubbleVisible() { return false; }
        default boolean embodiedReady() { return false; }
    }

    private final Store store;
    private final Stage stage;
    private final CompanionMemory memory;
    private long lastMemoryRememberAt;
    private String lastMemoryRememberText = "";
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor(r -> new Thread(r, "engawa-autonomy"));
    private final AtomicBoolean busy = new AtomicBoolean();
    private final AutonomyBridge.Sessions sessions = new AutonomyBridge.Sessions();
    /** Phase 8 item 4: Android-only co-viewing review after the engine decision (never changes v3 parity). */
    private final CoViewingDirector director = new CoViewingDirector();
    /** Phase 9 item 7: local-first API cost gate before a proactive DeepSeek thought call. */
    private final ApiCostGate costGate = new ApiCostGate();
    /** Phase 17: shared-experience memory / reflection / personality / humor / arbitration (LEGACY default). */
    private final Phase17Coordinator phase17;
    /** Canonical Phase 16/18 opt-in orchestration executed from this single v3 host path. */
    private final UnifiedExperienceController unified;
    /** Phase 19 SHADOW diagnostics engine (separate so it never touches the ON-mode session). */
    private final SocialWebScreenEngine phase19Shadow = new SocialWebScreenEngine();
    private final TruthMaintenanceLayer reflectionTruth = new TruthMaintenanceLayer();
    private final ReflectionTiming reflectionTiming = new ReflectionTiming();
    private long lastRuntimeMemoryAt;
    private String lastRuntimeMemorySig = "";
    private long lastReflectionAt;
    private String lastReflectionSig = "";
    private String lastHumorJokeId = "", lastHumorTopic = "", lastHumorLabel = "";
    /** Opt-in Phase 18 evaluation counters (numbers only; exported in summary when EVALUATION is enabled). */
    private long evalUnifiedSteps, evalUnifiedLocalSpeaks, evalReflections, evalHumorUses, evalRejections;
    private AutonomyEngine engine;
    private int seq;
    private long lastSave;
    private volatile boolean closed;
    /** E2E-003: deletion generation captured at start; a clearAll (or discard) makes every pending save fail closed. */
    private final long openedEpoch;
    private volatile boolean discarded;
    private volatile String image = "", predictionNote = "", currentNote = "";
    private volatile ScreenAccess.Layout currentLayout = ScreenAccess.Layout.EMPTY;
    private volatile AutonomyBridge.Observation current;
    private volatile boolean userTurn;
    /** Non-null while a user turn came from ChatPanel: its local save switch decides whether any automatic write runs. */
    private volatile Boolean chatPanelTurnSave;
    private long evalPhase19Memories;

    AutonomyHost(Context context, Store store, Stage stage) {
        this.store = store;
        this.stage = stage;
        this.openedEpoch = store.clearEpoch();
        this.memory = CompanionMemory.get(context);
        this.phase17 = new Phase17Coordinator(store);
        Stage11AcousticGate sharedAcoustic = stage == null ? null : stage.acousticGate();
        UnifiedPerceptionRouter perceptionRouter = sharedAcoustic == null
                ? new UnifiedPerceptionRouter() : new UnifiedPerceptionRouter(sharedAcoustic);
        this.unified = new UnifiedExperienceController(perceptionRouter, new SpontaneousEmbodiedRouter());
        AutonomyConfig config = config(context);
        // Android-only perception hygiene (Phase 2). Applied only to the running host so the shipped research config
        // returned by config(Context) stays bit-identical to v3_optimized_config.json and the 1,676-tick parity fixture.
        config.perception_hygiene = store.prefs.getBoolean("perceptionHygiene", true);
        worker.execute(() -> {
            String saved = null;
            try { saved = store.narrative().read(KEY); } catch (RuntimeException unreadable) { /* start fresh */ }
            engine = AutonomyState.load(config, model(), saved);
            // Phase 10 personality/conversation lab layer: device-side budgets, pending queue, anti-sycophancy.
            // Feature flags default ON at runtime; AutonomyParityTest calls the engine directly so parity stays exact.
            boolean budgets = store.prefs.getBoolean("personalityLabBudgets", true);
            boolean pending = store.prefs.getBoolean("personalityLabPendingQueue", true);
            if (engine != null && (budgets || pending)) {
                PersonalityLayer layer = new PersonalityLayer(budgets, pending);
                layer.adaptation(store.adaptation());
                engine.personalityLayer(layer);
            } else if (engine != null && store.prefs.getBoolean("personalityLabSilence", true)) {
                PersonalityLayer layer = new PersonalityLayer(false, false);
                layer.adaptation(store.adaptation());
                engine.personalityLayer(layer);
            }
        });
    }

    static AutonomyConfig config(Context context) {
        try (InputStream in = context.getAssets().open("autonomy/v3_optimized_config.json")) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] b = new byte[4096];
            for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
            // The research configuration as shipped. Device parity (AutonomyDeviceParityTest) and the long-run
            // evaluations use this exact config, so Android-only switches are applied in the constructor below.
            return AutonomyConfig.v3(out.toString(StandardCharsets.UTF_8.name()));
        } catch (Exception missing) {
            throw new IllegalStateException("v3 configuration asset is missing", missing);
        }
    }

    /** Screen-derived memories are kept only with the work-memory consent, typed text only with chat history on. */
    static AutonomyState.Retention retention(Store store) {
        return new AutonomyState.Retention(store.flag("narrativeMemory"), store.flag("history"));
    }

    /** The v3 engine is the standard companion since 0.6; the developer switch keeps the 0.5 decision path reachable. */
    static boolean enabled(Store store) { return !store.flag("legacyCompanion"); }

    static boolean cloudAllowed(Store store) {
        String mode = store.text("mode", Ai.DEFAULT_MODE);
        return CloudConsent.allowed(new CloudConsent.Policy(Ai.generative(store), mode, Ai.DEVICE.equals(mode),
                store.flag("offline"), store.flag("shareContext"), Ai.flash(store), store.text("keyEndpoint", ""),
                !store.text("encryptedKey", "").isBlank()));
    }

    /** A screen moment. Dropped when the previous one is still being processed. */
    void observe(AutonomyBridge.Observation o, String frameImage) { observe(o, frameImage, "", ScreenAccess.Layout.EMPTY); }

    /**
     * {@code note}: the prediction instructions and open predictions (NarrativeLink.prompt), appended to a think request
     * after the canonical context so the persona prefix and context stay those of the research engine.
     */
    private boolean stale() { return discarded || store.clearEpoch() != openedEpoch; }

    void observe(AutonomyBridge.Observation o, String frameImage, String note) { observe(o, frameImage, note, ScreenAccess.Layout.EMPTY); }

    void observe(AutonomyBridge.Observation o, String frameImage, String note, ScreenAccess.Layout layout) {
        if (closed || stale() || !busy.compareAndSet(false, true)) return;
        worker.execute(() -> {
            try {
                if (stale()) return;
                image = frameImage == null ? "" : frameImage;
                predictionNote = note == null ? "" : note;
                currentNote = predictionNote;
                currentLayout = layout == null ? ScreenAccess.Layout.EMPTY : layout;
                current = o;
                step(o);
            } finally {
                image = ""; predictionNote = ""; currentNote = ""; current = null;
                currentLayout = ScreenAccess.Layout.EMPTY; busy.set(false);
            }
        });
    }

    /** What the user typed. The reply itself comes from the existing conversation panel; the engine only learns. */
    void userSaid(AutonomyBridge.Observation o) { enqueueUserSaid(o, null); }

    /**
     * ChatPanel user utterance with its local "会話を残す" switch state. The local switch is authoritative for
     * this turn: OFF suppresses automatic CompanionMemory/canonical writes even when global history=true, and ON
     * leaves the single write to ChatPanel's explicit save APIs so the automatic path cannot duplicate it.
     */
    void userSaid(AutonomyBridge.Observation o, boolean localSave) {
        enqueueUserSaid(o, Boolean.valueOf(localSave));
    }

    private void enqueueUserSaid(AutonomyBridge.Observation o, Boolean chatLocalSave) {
        if (closed || stale()) return;
        worker.execute(() -> {
            if (stale()) return;
            userTurn = true;
            chatPanelTurnSave = chatLocalSave;
            try { step(o); } finally { userTurn = false; chatPanelTurnSave = null; }
        });
    }

    /**
     * Whether the automatic CompanionMemory user-turn write may run. Non-ChatPanel paths keep the global history
     * consent unchanged. ChatPanel turns never write automatically: local save OFF must retain nothing even with
     * history=true, and local save ON already has one explicit writer in ChatPanel (no duplicate turn/memory row).
     */
    static boolean automaticUserTurnWrite(boolean chatPanelTurn, boolean localSave, boolean history) {
        if (chatPanelTurn) return false;
        return history;
    }

    /** The conversation panel's reply, so that the arc, repetition checks and topic turns know it. */
    /** Scene reset: clears the unified controller/perception/embodied state on the worker thread. */
    void resetRuntimeState() {
        if (closed || stale()) return;
        worker.execute(() -> {
            if (closed || stale()) return;
            try { unified.reset(); } catch (RuntimeException ignored) {}
            try { phase19Shadow.reset(); } catch (RuntimeException ignored) {}
        });
    }

    void replied(String text) {
        if (closed || stale() || text == null || text.isBlank()) return;
        worker.execute(() -> {
            if (engine == null) return;
            engine.conversation.recordEmitted(Math.max(engine.lastT, System.currentTimeMillis() / 1000.0), AutonomyBridge.speakable(text), "chat", false);
            director.record(System.currentTimeMillis(), AutonomyBridge.speakable(text), "会話");
        });
    }

    /** Called when the user deletes a work: the engine forgets its memories of it too. */
    void forgetWork(String title) {
        if (closed || stale()) return;
        memory.forgetWork(title, System.currentTimeMillis());
        worker.execute(() -> {
            if (stale()) return;
            if (engine != null) {
                int removed = AutonomyState.forgetWork(engine, title);
                if (engine.personality != null) engine.personality.forgetWork(title);
                if (removed >= 0) save(false);
            }
            try { phase17.forgetWork(title); } catch (RuntimeException ignored) {}
        });
    }

    /**
     * Deletion integrity for a single memory row: drop held speech and in-engine memory nodes that repeat the deleted
     * text, then persist the cleaned state. The Store row and CompanionMemory mirror are removed by the caller.
     */
    void onMemoryDeleted(String deletedText) {
        if (closed || stale() || deletedText == null || deletedText.isBlank()) return;
        worker.execute(() -> {
            if (stale()) return;
            if (engine == null) return;
            if (engine.personality != null) engine.personality.pending.purgeRelated(deletedText);
            int removed = AutonomyState.forgetText(engine, deletedText);
            if (removed > 0) save(false);
            try { phase17.forgetText(deletedText); } catch (RuntimeException ignored) {}
        });
    }

    /**
     * Forgets a deleted work in the running engine, or in the saved state when the overlay is not running.
     * The stored-state path is synchronous so a following reload (or app restart) can never observe stale opinions.
     */
    static void forget(Context context, Store store, String title) {
        var overlay = MuseOverlay.active;
        if (overlay != null && overlay.autonomy() != null) { overlay.autonomy().forgetWork(title); return; }
        forgetStoredWork(store, title);
    }

    /**
     * Synchronous stored-state purge for work deletion and for Store.deleteWorkEntries (overlay may not be running).
     * Writes back whenever the serialized state changed, which includes opinion-ledger/interest removal without any
     * memory node count change.
     */
    static void forgetStoredWork(Store store, String title) {
        if (store == null || title == null || title.isBlank()) return;
        try {
            long epoch = store.clearEpoch();
            String saved = store.narrative().read(KEY);
            if (saved == null || saved.isEmpty()) return;
            var engine = AutonomyState.load(config(store.context()), null, saved);
            AutonomyState.forgetWork(engine, title);
            // FULL preserves exactly what was already persisted (the loaded engine holds no new screen text) and
            // avoids the untouched-engine early return of limited retention discarding an opinions-only state.
            String cleaned = AutonomyState.save(engine, AutonomyState.Retention.FULL);
            if (!cleaned.equals(saved) && store.clearEpoch() == epoch) store.narrative().write(KEY, cleaned);
        } catch (RuntimeException ignored) { /* nothing saved to change */ }
    }

    /** Synchronous stored-state purge for a deleted memory row (Store deletion hook, overlay-independent). */
    static void forgetStoredText(Store store, String deletedText) {
        if (store == null || deletedText == null || deletedText.isBlank()) return;
        try {
            long epoch = store.clearEpoch();
            String saved = store.narrative().read(KEY);
            if (saved == null || saved.isEmpty()) return;
            var engine = AutonomyState.load(config(store.context()), null, saved);
            AutonomyState.forgetText(engine, deletedText);
            String cleaned = AutonomyState.save(engine, AutonomyState.Retention.FULL);
            if (!cleaned.equals(saved) && store.clearEpoch() == epoch) store.narrative().write(KEY, cleaned);
        } catch (RuntimeException ignored) { /* nothing saved to change */ }
    }

    /** Debug summary without screen text. */
    void summary(java.util.function.Consumer<String> out) {
        worker.execute(() -> {
            if (engine == null) return;
            var s = engine.emotion.state;
            String text = String.format(java.util.Locale.ROOT,
                    "自律人格 v3 · 会話 %s · 勢い %.2f · 気分 v%.2f a%.2f · 好奇心 %.2f · 疲れ %.2f · 意見 %d · 関心 %d · 保留話題 %d · 記憶 %d",
                    engine.conversation.s.arc, engine.conversation.s.momentum, s.moodValence, s.moodArousal, s.curiosity, s.fatigue,
                    engine.opinion.activeList().size(), engine.interest.interests.size(), engine.topicBuffer.activeCount(), engine.memory.nodes.size())
                    + "\n" + costGate.summary()
                    + "\n" + phase17.summary()
                    + (Phase18Flags.enabled(store, Phase18Flags.EVALUATION)
                        ? "\n\u8a55\u4fa1: unified=" + evalUnifiedSteps + " localSpeak=" + evalUnifiedLocalSpeaks
                            + " reflection=" + evalReflections + " humorUse=" + evalHumorUses
                            + " reject=" + evalRejections : "");
            main.post(() -> out.accept(text));
        });
    }

    /** Phase 9: API cost gate counters (no screen text, no keys). */
    String costSummary() { return costGate.summary(); }

    /** True while one observation step is still running (used as Turbo frame backpressure). */
    boolean busy() { return busy.get(); }

    void close() {
        if (closed) return;
        closed = true;
        long epoch = openedEpoch;
        worker.execute(() -> { if (!discarded && store.clearEpoch() == epoch) save(true); });
        worker.shutdown();
    }

    /**
     * E2E-003: stop without writing anything. Queued/in-flight workers fail closed through {@link #closed} and
     * {@link #stale()}, so a full wipe followed by the asynchronous onDestroy cannot recreate autonomy:v3.
     */
    void discard() {
        discarded = true;
        closed = true;
        worker.shutdownNow();
    }

    /** Phase 10: co-viewing observations and shared moments feed the same episodic memory used by the tabs and chat. */
    private void recordObservationMemory(AutonomyBridge.Observation o) {
        if (o == null || !o.permitted()) return;
        try {
            long wall = o.wallMs() > 0 ? o.wallMs() : System.currentTimeMillis();
            String work = o.work() == null ? "" : o.work();
            String screen = clipMemory(o.screenText(), 180);
            String sub = clipMemory(o.subtitle(), 120);
            boolean chatTurn = chatPanelTurnSave != null;
            boolean localSave = chatTurn && chatPanelTurnSave;
            if (Rules.confidential(screen + " " + sub + " " + o.userText())) return;
            if (o.userText() != null && !o.userText().isBlank()) {
                if (automaticUserTurnWrite(chatTurn, localSave, store.flag("history"))) {
                    memory.observeTurn("user", o.userText(), wall, work, "");
                    memory.remember("EPISODIC", o.userText(), dev.engawa.episodic.MemoryRecord.Provenance.USER_STATED, work,
                            "", "", 60, 100, "", "", 0, wall, "turn:" + wall);
                }
            } else if (!screen.isBlank() || !sub.isBlank()) {
                memory.observeTurn("scene", (screen + " " + sub).strip(), wall, work, "");
            }
            boolean outcome = PerceptionRules.outcome(screen + " " + sub) != PerceptionRules.Outcome.NONE;
            boolean important = o.packet() != null && o.packet().importance() >= .7;
            String text = (screen + (sub.isEmpty() ? "" : " / 字幕 " + sub)).strip();
            if (!text.isBlank() && (outcome || important) && (wall - lastMemoryRememberAt >= 30_000 || !text.equals(lastMemoryRememberText))) {
                lastMemoryRememberAt = wall;
                lastMemoryRememberText = text;
                memory.remember("SHARED_EXPERIENCE", clipMemory(text, 200),
                        dev.engawa.episodic.MemoryRecord.Provenance.OBSERVED, work, "", "", outcome ? 70 : 55, 70,
                        "", "", 0, wall, "observe:" + o.frameHash());
            }
        } catch (RuntimeException ignored) {}
    }

    private static String clipMemory(String text, int max) {
        if (text == null) return "";
        String s = text.strip();
        return s.length() <= max ? s : s.substring(0, max);
    }

    private void step(AutonomyBridge.Observation o) {
        if (engine == null || stale() || closed) return;
        recordObservationMemory(o);
        double now = Math.max(engine.lastT, o.wallMs() / 1000.0);
        String session = sessions.at(o.app(), o.work(), o.wallMs());
        PerceptionPacket.Packet packet = o.packet();
        AutonomyTypes.Decision decision;
        if (PerceptionIntegration.abstains(packet)) {
            // Visual/audio contradiction: no engine step, no memory node, no model call, no prediction settlement.
            // Only a neutral attentive look reaches the overlay (curious_lean); the caller already skipped storyLink.
            var state = engine.emotion.state;
            decision = PerceptionIntegration.abstainDecision(new PerceptionIntegration.PacketContext("abstain_" + (++seq), now,
                    session, engine.conversation.s.momentum, state.moodValence, state.moodArousal, engine.conversation.s.arc), packet);
        } else {
            try {
                decision = engine.step(AutonomyBridge.tick(o, session, now, ++seq), List.of(), List.of()).decision();
            } catch (RuntimeException broken) {
                return;
            }
        }
        final AutonomyTypes.Decision reviewed = coViewingReview(o, decision);
        AutonomyTypes.Decision finalDecision = reviewed;
        long wallNow = System.currentTimeMillis();
        long uptime = android.os.SystemClock.uptimeMillis();
        boolean userTurnNow = userTurn || (o.userText() != null && !o.userText().isBlank());
        Phase19Flags.Mode p19mode = Phase19Flags.mode(store);
        boolean phase19On = p19mode == Phase19Flags.Mode.EXPLICIT_OPT_IN;
        // Phase 19 SHADOW (debug-only): numeric/short-code diagnostics only. Never changes the decision, memory,
        // budget, body, or API calls; the LEGACY/Phase16/17/18 paths below are byte-for-byte unaffected.
        if (p19mode == Phase19Flags.Mode.SHADOW && o.permitted() && !userTurnNow) {
            try { phase19ShadowObserve(o, wallNow); } catch (RuntimeException ignored) {}
        }
        boolean unifiedActive = Phase16Flags.enabled(store, Phase16Flags.EXPERIENCE) || phase19On;
        long memoryEntryId = -1;
        // ChatPanel turns never auto-record canonical user memories: local save OFF retains nothing and local save
        // ON is written once by the panel's explicit APIs. Non-ChatPanel paths and SHADOW diagnostics are unchanged.
        boolean skipChatPhase17Writes = chatPanelTurnSave != null && Phase17Flags.optIn(store);
        if (!skipChatPhase17Writes && !unifiedActive && Phase17Flags.mode(store) != Phase17Flags.Mode.LEGACY) {
            try {
                finalDecision = phase17.process(o, reviewed, userTurnNow, currentNote, stage.worldModelForPhase17(), wallNow);
                if (Phase17Flags.optIn(store)) {
                    memoryEntryId = phase17.lastObservedEntryId();
                    syncHumorFromPhase17();
                }
            } catch (RuntimeException ignored) { finalDecision = reviewed; }
        }
        if (unifiedActive || !Phase17Flags.optIn(store)) {
            if (memoryEntryId <= 0) memoryEntryId = recordRuntimeExperience(o, wallNow, userTurnNow);
        }
        ReflectionIntegration.Outcome reflection = null;
        try { reflection = maybeCanonicalReflection(o, memoryEntryId, wallNow, uptime, unifiedActive); }
        catch (RuntimeException ignored) {}
        if (unifiedActive) {
            try {
                AutonomyTypes.Decision unifiedDecision = unifiedDecision(o, finalDecision, reflection, wallNow, uptime);
                if (unifiedDecision != null) finalDecision = unifiedDecision;
            } catch (RuntimeException ignored) {}
        }
        try { handleCanonicalFeedback(o, userTurnNow, wallNow); } catch (RuntimeException ignored) {}
        final AutonomyTypes.Decision delivered = finalDecision;
        main.post(() -> { if (!closed && !stale()) stage.perform(delivered, o); });
        long wall = System.currentTimeMillis();
        if (wall - lastSave >= SAVE_EVERY_MS) save(false);
    }

    /** OCC object from the host's read-only world model (null when unavailable). */
    private static OccAppraisal occAppraisal(WorldModelSession w) {
        try { return w != null && w.companion() != null ? w.companion().appraisal() : null; }
        catch (RuntimeException ignored) { return null; }
    }

    private static OccAppraisal.Reading occReading(WorldModelSession w, long nowMs) {
        try {
            OccAppraisal a = occAppraisal(w);
            return a == null ? null : a.peek(nowMs);
        } catch (RuntimeException ignored) { return null; }
    }

    private void syncHumorFromPhase17() {
        String joke = phase17.lastHumorJokeId();
        if (joke != null && !joke.isBlank()) {
            lastHumorJokeId = joke;
            lastHumorTopic = phase17.lastHumorTopic();
            lastHumorLabel = phase17.lastHumorLabel();
        }
    }

    private ContextEngine.Situation unifiedSituation(AutonomyBridge.Observation o, long uptime) {
        int importance = 35, novelty = 20;
        if (o.packet() != null) {
            importance = (int) Math.round(Math.max(0.0, Math.min(1.0, o.packet().importance())) * 100.0);
            novelty = (int) Math.round(Math.max(0.0, Math.min(1.0, o.packet().novelty())) * 100.0);
        } else if (o.screenText() != null && !o.screenText().isBlank()) {
            importance = PerceptionRules.outcome(o.screenText() + " " + (o.subtitle() == null ? "" : o.subtitle()))
                    != PerceptionRules.Outcome.NONE ? 75 : 35;
        }
        return new ContextEngine.Situation(uptime, o.app() == null ? "" : o.app(), o.activity() == null ? "" : o.activity(),
                75, false, List.of(), importance, novelty, o.userSpeaking(), o.mediaDialogue(), o.tense(), false,
                -1L, -1L, -1L, 0, Map.of(), List.of());
    }

    private static String runtimeQuery(AutonomyBridge.Observation o) {
        String q = ((o.userText() == null ? "" : o.userText()) + " "
                + (o.screenText() == null ? "" : o.screenText()) + " "
                + (o.subtitle() == null ? "" : o.subtitle())).strip();
        if (q.length() > 160) q = q.substring(0, 160);
        return q;
    }

    /** Runtime writes into the canonical schema v6 shared-experience memory (debug opt-in only). */
    private long recordRuntimeExperience(AutonomyBridge.Observation o, long wallNow, boolean userTurnNow) {
        if (store == null || o == null) return -1;
        // Phase 16/18 reflection needs a canonical source entry; a standalone reflection opt-in therefore writes
        // the same source-grounded observation entry as phase18SharedMemory, with the same consent/dedupe checks.
        if (!runtimeExperienceSourceEnabled(
                Phase18Flags.enabled(store, Phase18Flags.SHARED_MEMORY),
                Phase16Flags.enabled(store, Phase16Flags.REFLECTION),
                Phase18Flags.enabled(store, Phase18Flags.REFLECTION_MEMORY))) return -1;
        try {
            if (Phase18Flags.enabled(store, Phase18Flags.RETENTION)) {
                try { SharedExperienceMemory.consolidate(store, wallNow, MemoryRetention.Policy.ADAPTIVE); } catch (RuntimeException ignored) {}
            }
            if (!o.permitted()) return -1;
            String screen = o.screenText() == null ? "" : o.screenText().strip();
            String sub = o.subtitle() == null ? "" : o.subtitle().strip();
            String user = o.userText() == null ? "" : o.userText().strip();
            if (Rules.confidential(screen + " " + sub + " " + user)) return -1;
            boolean chatTurn = chatPanelTurnSave != null;
            boolean localSave = chatTurn && chatPanelTurnSave;
            boolean userWrite = userTurnNow && !user.isEmpty()
                    && automaticUserTurnWrite(chatTurn, localSave, store.flag("history"));
            boolean observationWrite = !userWrite && store.flag("narrativeMemory") && (screen.length() + sub.length() >= 8);
            if (!userWrite && !observationWrite) return -1;
            String text = userWrite ? user : (sub.isEmpty() || screen.contains(sub) ? screen : screen + " / " + sub);
            if (text.length() < 4) return -1;
            String sig = (userWrite ? "user|" : "obs|") + MemoryKeys.workKey(o.work() == null ? "" : o.work()) + "|" + text;
            if (sig.equals(lastRuntimeMemorySig) && wallNow - lastRuntimeMemoryAt < 20_000L) return -1;
            SharedExperienceMemory.Kind kind = Phase17Coordinator.canonicalKind(o.app(), o.work(), o.activity(), screen, sub, userWrite);
            String eventId = (userWrite ? "conv_" : "obs_") + Long.toString(wallNow, 36) + "_" + Integer.toHexString(sig.hashCode());
            double importance = o.packet() != null ? o.packet().importance()
                    : (PerceptionRules.outcome(screen + " " + sub) != PerceptionRules.Outcome.NONE ? 0.75 : 0.5);
            int weight = importance >= 0.7 ? 4 : 3;
            int confidence = userWrite ? 90 : 80;
            String summary = text.length() > 220 ? text.substring(0, 219) + "\u2026" : text;
            long id = SharedExperienceMemory.record(store, kind, o.work() == null ? "" : o.work(), eventId, summary, "",
                    weight, confidence, userWrite, wallNow, List.of());
            if (id > 0) {
                lastRuntimeMemorySig = sig;
                lastRuntimeMemoryAt = wallNow;
            }
            return id;
        } catch (RuntimeException ignored) { return -1; }
    }

    /** Canonical reflection flags (debug opt-in); pure helper shared by runtime and JVM regression tests. */
    static boolean canonicalReflectionEnabled(boolean phase16Reflection, boolean phase18ReflectionMemory) {
        return phase16Reflection || phase18ReflectionMemory;
    }

    /** Phase 16/18 reflection may create its own canonical source entry when standalone opt-in. */
    static boolean runtimeExperienceSourceEnabled(boolean sharedMemory, boolean phase16Reflection,
                                                   boolean phase18ReflectionMemory) {
        return sharedMemory || phase16Reflection || phase18ReflectionMemory;
    }

    /**
     * Whether the canonical reflection path owns this observation and suppresses the legacy Phase 11
     * reflection speech. When false (flags OFF or no canonical source can exist), legacy behaves unchanged.
     */
    static boolean canonicalReflectionGrounded(boolean phase16Reflection, boolean phase18ReflectionMemory,
                                               boolean sharedMemory, boolean permitted, boolean narrativeMemory,
                                               boolean history, boolean confidential, boolean userTurn,
                                               boolean chatTurn, boolean localSave, String screenText,
                                               String subtitle, String userText, boolean hasLiveCanonicalMemory) {
        if (!runtimeExperienceSourceEnabled(sharedMemory, phase16Reflection, phase18ReflectionMemory)) return false;
        if (!canonicalReflectionEnabled(phase16Reflection, phase18ReflectionMemory)) return false;
        if (!permitted || confidential) return false;
        if (!(narrativeMemory || history)) return false;
        String screen = screenText == null ? "" : screenText.strip();
        String sub = subtitle == null ? "" : subtitle.strip();
        String user = userText == null ? "" : userText.strip();
        boolean userWrite = userTurn && !user.isEmpty() && automaticUserTurnWrite(chatTurn, localSave, history);
        boolean observationWrite = !userWrite && narrativeMemory && (screen.length() + sub.length() >= 8);
        String text = userWrite ? user : (sub.isEmpty() || screen.contains(sub) ? screen : screen + " / " + sub);
        boolean canWrite = (userWrite || observationWrite) && text.length() >= 4;
        return canWrite || hasLiveCanonicalMemory;
    }

    /** Chooses the live canonical entry cited by a reflection; -1 when no live source is available. */
    static long reflectionSourceEntryId(long memoryEntryId, List<Long> recalledIds) {
        if (memoryEntryId > 0) return memoryEntryId;
        if (recalledIds != null) for (Long id : recalledIds) if (id != null && id > 0) return id;
        return -1L;
    }

    /** 60 s per-signature debounce shared by the standalone and unified canonical reflection paths. */
    static boolean reflectionDebounced(String sig, String lastSig, long wallNow, long lastSampledAt) {
        return sig != null && sig.equals(lastSig) && wallNow - lastSampledAt < 60_000L;
    }

    /**
     * Pure-JVM core of the direct cited reflection fallback used by {@link #maybeCanonicalReflection}; also
     * exercised by JVM regression tests so the standalone execution path is verified without source-string checks.
     */
    static ReflectionIntegration.Outcome persistStructuredReflection(
            NarrativeMemory.Persistence p, long sourceEntryId, String work, String evidenceText, long wallNow,
            TruthMaintenanceLayer truth, WorldModelSession world, OccAppraisal occ, AdaptiveProfile profile,
            ReflectionTiming timing, boolean speaking, boolean answering, boolean bubbleVisible,
            boolean userSpeaking, boolean mediaDialogue, boolean tense, boolean conservePower) {
        if (p == null || sourceEntryId <= 0) return null;
        try {
            String source = "entry:" + sourceEntryId;
            String evidence = evidenceText == null ? "" : evidenceText.strip();
            if (evidence.length() > 44) evidence = evidence.substring(0, 43) + "\u2026";
            String claim = "\u5171\u6709\u4f53\u9a8c\u300c" + evidence + "\u300d\u304b\u3089\u6c17\u3065\u304d\u304c\u3042\u3063\u305f";
            String safeWork = work == null ? "" : work;
            ReflectionIntegration.Input in = new ReflectionIntegration.Input(wallNow, claim)
                    .kind(StructuredReflectionLedger.INFERENCE).work(safeWork)
                    .target(MemoryKeys.workKey(safeWork))
                    .forEvidence(source).sources(source).confidence(0.6)
                    .timing(speaking, answering, bubbleVisible, userSpeaking, mediaDialogue, tense, conservePower);
            return ReflectionIntegration.reflect(p, in, truth, null, world, occ, profile, timing);
        } catch (RuntimeException ignored) { return null; }
    }

    private ReflectionIntegration.Outcome maybeCanonicalReflection(AutonomyBridge.Observation o, long memoryEntryId,
                                                                  long wallNow, long uptime, boolean unifiedActive) {
        if (store == null || o == null) return null;
        if (!canonicalReflectionEnabled(Phase16Flags.enabled(store, Phase16Flags.REFLECTION),
                Phase18Flags.enabled(store, Phase18Flags.REFLECTION_MEMORY))) return null;
        // Non-unified Phase 17 opt-in already persists its own structured reflection; keep one writer.
        if (!unifiedActive && Phase17Flags.optIn(store)) return null;
        if (!o.permitted()) return null;
        String work = o.work() == null ? "" : o.work();
        String query = runtimeQuery(o);
        if (query.isBlank()) query = work;
        if (query.isBlank()) return null;
        String screen = o.screenText() == null ? "" : o.screenText().strip();
        String sub = o.subtitle() == null ? "" : o.subtitle().strip();
        String user = o.userText() == null ? "" : o.userText().strip();
        if (Rules.confidential(screen + " " + sub + " " + user)) return null;
        if (!(store.flag("narrativeMemory") || store.flag("history"))) return null;
        long sourceEntryId = memoryEntryId;
        if (sourceEntryId <= 0) {
            List<Long> recalledIds = new ArrayList<>();
            try {
                for (SharedExperienceMemory.Recalled r : SharedExperienceMemory.recall(store, query, work, wallNow, 1)) {
                    if (r != null && r.memory() != null && r.memory().id() > 0) recalledIds.add(r.memory().id());
                }
            } catch (RuntimeException ignored) {}
            sourceEntryId = reflectionSourceEntryId(memoryEntryId, recalledIds);
        }
        if (sourceEntryId <= 0) return null;
        String sig = MemoryKeys.workKey(work) + "|" + query;
        if (reflectionDebounced(sig, lastReflectionSig, wallNow, lastReflectionAt)) return null;
        lastReflectionSig = sig;
        lastReflectionAt = wallNow;
        WorldModelSession wm = stage == null ? null : stage.worldModelForPhase17();
        OccAppraisal occ = occAppraisal(wm);
        long up = uptime > 0 ? uptime : android.os.SystemClock.uptimeMillis();
        boolean speaking = stage != null && stage.unifiedSpeaking();
        boolean answering = stage != null && stage.unifiedAnswering();
        boolean bubbleVisible = stage != null && stage.unifiedBubbleVisible();
        boolean conservePower = store.flag("preferSilent");
        ReflectionIntegration.Outcome outcome = null;
        try {
            outcome = MemoryCognitionBridge.reflect(store,
                    new MemoryCognitionBridge.ReflectionRequest(query, work, "")
                            .timing(speaking, answering, bubbleVisible, o.userSpeaking(), o.mediaDialogue(),
                                    o.tense(), conservePower),
                    reflectionTruth, null, wm, occ, store.adaptation(), reflectionTiming);
        } catch (RuntimeException ignored) {}
        if (outcome != null) { evalReflections++; return outcome; }
        // Fallback: write an inference reflection directly cited to the live source entry.
        ReflectionIntegration.Outcome written = persistStructuredReflection(store.narrative(), sourceEntryId, work,
                !screen.isEmpty() ? screen : user, wallNow, reflectionTruth, wm, occ, store.adaptation(),
                reflectionTiming, speaking, answering, bubbleVisible, o.userSpeaking(), o.mediaDialogue(),
                o.tense(), conservePower);
        if (written != null) evalReflections++;
        return written;
    }

    private void handleCanonicalFeedback(AutonomyBridge.Observation o, boolean userTurnNow, long wallNow) {
        if (store == null || o == null || !userTurnNow) return;
        String text = o.userText() == null ? "" : o.userText().strip();
        if (text.isBlank()) return;
        boolean optIn = Phase17Flags.optIn(store) || Phase16Flags.enabled(store, Phase16Flags.HUMOR)
                || Phase18Flags.enabled(store, Phase18Flags.HUMOR_MEMORY);
        if (!optIn) return;
        boolean reject = JapaneseHumor.isExplicitReject(text);
        boolean positive = !reject && JapaneseHumor.isExplicitPositive(text);
        boolean negative = !reject && JapaneseHumor.isExplicitNegative(text);
        String topic = !lastHumorTopic.isBlank() ? lastHumorTopic : MemoryKeys.workKey(o.work() == null ? "" : o.work());
        if (topic.isBlank()) topic = "general";
        if (reject) {
            try {
                HumorIntegration.onExplicitReject(store, lastHumorJokeId, topic,
                        lastHumorLabel.isBlank() ? List.of() : List.of(lastHumorLabel), wallNow);
            } catch (RuntimeException ignored) {}
            evalRejections++;
            lastHumorJokeId = ""; lastHumorTopic = ""; lastHumorLabel = "";
        } else if (positive || negative) {
            try {
                HumorIntegration.onFeedback(store, lastHumorJokeId, topic, positive ? "positive" : "negative", wallNow);
            } catch (RuntimeException ignored) {}
            if (negative) { lastHumorJokeId = ""; lastHumorTopic = ""; lastHumorLabel = ""; }
        }
    }

    private record UnifiedBundle(UnifiedExperienceController.StepInput input,
                                 ContextEngine.Situation situation, CompanionPolicy.Gate gate,
                                 MemoryCognitionBridge.RuntimeHumor humor, float remainingFraction) {}

    private UnifiedBundle buildUnifiedBundle(AutonomyBridge.Observation o, long wallNow, long uptime,
                                             ReflectionIntegration.Outcome reflection) {
        float remaining = (float) UnifiedBudgetGuard.remainingFraction(store, wallNow);
        ContextEngine.Situation situation = unifiedSituation(o, uptime);
        WorldModelSession wm = stage == null ? null : stage.worldModelForPhase17();
        OccAppraisal.Reading reading = occReading(wm, wallNow);
        boolean quiet = store.flag("preferSilent");
        boolean budgetOk = remaining > 0f;
        CompanionPolicy.Gate gate = new CompanionPolicy.Gate(false, CompanionPolicy.Action.NONE,
                situation.importance(), 45, List.of("autonomy_v3"));
        dev.engawa.policy.SpontaneousSpeechGate.Features features = SpontaneousSpeechIntegration.features(
                situation, null, budgetOk, remaining, quiet, stage.embodiedReady(), false,
                reading, uptime);
        SpontaneousEmbodiedRouter.Input embodiedIn = SpontaneousEmbodiedRouter.Input
                .of(uptime, features, gate, situation.activity())
                .busy(stage.unifiedSpeaking(), stage.unifiedAnswering(), stage.unifiedBubbleVisible());
        String work = o.work() == null ? "" : o.work();
        String activity = o.activity() == null ? "" : o.activity();
        MemoryCognitionBridge.RuntimeHumor runtimeHumor = null;
        boolean humorOptIn = Phase16Flags.enabled(store, Phase16Flags.HUMOR)
                || Phase18Flags.enabled(store, Phase18Flags.HUMOR_MEMORY);
        if (humorOptIn) {
            String query = runtimeQuery(o);
            if (query.isBlank()) query = work;
            float receptivity = Math.max(0f, Math.min(1f, store.prefs.getInt("humorReceptivity", 60) / 100f));
            String observation = (o.screenText() == null ? "" : o.screenText()) + " "
                    + (o.subtitle() == null ? "" : o.subtitle());
            runtimeHumor = MemoryCognitionBridge.runtimeHumor(store, query, work, activity, observation,
                    o.userSpeaking(), 0.1f, o.tense() || activity.startsWith("\u52c9\u5f37") || activity.startsWith("\u8aad\u66f8") ? 0.75f : 0.1f,
                    o.tense() ? 0.8f : 0.1f, receptivity, wallNow);
        }
        boolean deviceOnly = Ai.DEVICE.equals(store.text("mode", Ai.DEFAULT_MODE)) || store.flag("offline");
        boolean imageAvailable = image != null && !image.isEmpty();
        Phase19Flags.Mode p19mode = Phase19Flags.mode(store);
        boolean phase19On = p19mode == Phase19Flags.Mode.EXPLICIT_OPT_IN;
        SocialWebScreenEngine.Input phase19Input = phase19Input(o, wallNow);
        UnifiedEscalationRouter.Input escalation = new UnifiedEscalationRouter.Input(wallNow)
                .importance(Math.max(0.0, Math.min(1.0, situation.importance() / 100.0)))
                .ambiguity(Math.max(0.0, Math.min(1.0, situation.novelty() / 100.0)))
                .novelty(Math.max(0.0, Math.min(1.0, situation.novelty() / 100.0)))
                .budgetRemainingFraction(remaining)
                .tier(stage.runtimeTier())
                .platform(activity)
                .screenText(o.screenText() == null ? "" : o.screenText())
                .requestText(o.userText() == null ? "" : o.userText())
                .offline(store.flag("offline"))
                .deviceOnly(deviceOnly)
                .localOnly(!Ai.generative(store))
                .consented(Ai.generative(store))
                .shareContext(store.flag("shareContext"))
                .image(imageAvailable, store.flag("observe"), store.flag("cloudVision"), store.flag("deepseekImages"));
        UnifiedPerceptionRouter.Input perception = new UnifiedPerceptionRouter.Input(wallNow)
                .app(o.app() == null ? "" : o.app())
                .activity(activity)
                .title(work)
                .text(o.screenText() == null ? "" : o.screenText())
                .image(imageAvailable)
                .screenChanged(true)
                .offline(store.flag("offline"))
                .deviceOnly(deviceOnly)
                .observe(store.flag("observe"))
                .shareContext(store.flag("shareContext"))
                .cloudVision(store.flag("cloudVision"))
                .localVision(store.flag("localVision"))
                .deepseekImages(store.flag("deepseekImages"))
                .audio(store.flag("audioContext"), stage.playbackAudioAvailable(), stage.vadSpeechNow())
                .userSpeaking(o.userSpeaking())
                .tier(stage.runtimeTier())
                .phase19(p19mode, phase19Input);
        UnifiedExperienceController.StepInput step = new UnifiedExperienceController.StepInput(wallNow)
                .perception(perception)
                .embodied(embodiedIn)
                .embodiedMode(SpontaneousEmbodiedRouter.Mode.UNIFIED)
                .humor(runtimeHumor == null ? null : runtimeHumor.input())
                .humorResult(runtimeHumor == null ? null : runtimeHumor.result())
                .escalation(escalation)
                .reflection(reflection)
                .reflectionFirst(reflection != null)
                .flags(Phase16Flags.enabled(store, Phase16Flags.PERCEPTION) || phase19On,
                        Phase16Flags.enabled(store, Phase16Flags.HUMOR),
                        Phase16Flags.enabled(store, Phase16Flags.ESCALATION))
                .workKey(MemoryKeys.workKey(work));
        return new UnifiedBundle(step, situation, gate, runtimeHumor, remaining);
    }

    /** Structured Phase 19 input from the current frame's Accessibility/OCR layout (empty when unavailable). */
    private SocialWebScreenEngine.Input phase19Input(AutonomyBridge.Observation o, long nowMs) {
        ScreenAccess.Layout layout = currentLayout == null ? ScreenAccess.Layout.EMPTY : currentLayout;
        java.util.List<SocialWebScreenEngine.AxNode> ax = new ArrayList<>();
        java.util.List<SocialWebScreenEngine.OcrLine> ocr = new ArrayList<>();
        try {
            if (layout.nodes() != null) for (ScreenAccess.AxNode n : layout.nodes()) {
                if (n == null) continue;
                ax.add(new SocialWebScreenEngine.AxNode(n.text(), n.left(), n.top(), n.right(), n.bottom(),
                        n.heading(), n.clickable()));
            }
            if (layout.ocrLines() != null) for (ScreenAccess.OcrLine line : layout.ocrLines()) {
                if (line == null) continue;
                ocr.add(new SocialWebScreenEngine.OcrLine(line.text(), line.left(), line.top(), line.right(),
                        line.bottom(), line.confidence()));
            }
        } catch (RuntimeException ignored) { ax.clear(); ocr.clear(); }
        String windowTitle = layout.windowTitle() == null ? "" : layout.windowTitle();
        String url = layout.urlCandidate() == null ? "" : layout.urlCandidate();
        String titleHint = windowTitle.isBlank() ? (o.work() == null ? "" : o.work()) : windowTitle;
        UnifiedPerceptionRouter.Platform hint = UnifiedPerceptionRouter.detectPlatform(o.app(), o.activity(), titleHint);
        if (hint == UnifiedPerceptionRouter.Platform.UNKNOWN) {
            String low = (url + " " + titleHint).toLowerCase(java.util.Locale.ROOT);
            if (low.contains("x.com/") || low.contains("twitter.com/") || low.contains("mastodon")) hint = UnifiedPerceptionRouter.Platform.X;
            else if (low.contains("youtube.com/") || low.contains("youtu.be/")) hint = UnifiedPerceptionRouter.Platform.YOUTUBE;
        }
        boolean deviceOnly = Ai.DEVICE.equals(store.text("mode", Ai.DEFAULT_MODE)) || store.flag("offline");
        boolean hasImage = image != null && !image.isEmpty();
        return new SocialWebScreenEngine.Input(nowMs)
                .platform(hint).app(o.app()).activity(o.activity())
                .windowTitle(windowTitle).pageTitle(windowTitle).url(url)
                .text(o.screenText() == null ? "" : o.screenText())
                .axNodes(ax).ocrLines(ocr)
                .availability(!ax.isEmpty(), !ocr.isEmpty(), layout.layoutAvailable())
                .consent(store.flag("observe"), store.flag("shareContext"))
                .mode(store.flag("offline"), deviceOnly)
                .image(hasImage, store.flag("cloudVision"), store.flag("deepseekImages"), store.flag("localVision"))
                .tier(stage == null ? RuntimeBudget.Tier.FULL : stage.runtimeTier())
                .social(o.userSpeaking(), o.mediaDialogue(), o.tense());
    }

    /** SHADOW diagnostics: pure observation + numeric counters, no writes and no decision feedback. */
    private void phase19ShadowObserve(AutonomyBridge.Observation o, long nowMs) {
        if (o == null || o.screenText() == null || o.screenText().isBlank()) return;
        SocialWebScreenEngine.Observation sw = phase19Shadow.observe(phase19Input(o, nowMs));
        Phase19Flags.shadowObserved(sw.platform().name(), !sw.attribution().isEmpty(), sw.duplicateSuppressed(),
                sw.uncertain(), sw.consultation().name(), sw.injectionQuarantined());
    }

    /** Canonical schema v6 memory write for Phase 19 ON (agreement of explicit opt-in, observation and memory consent). */
    private long rememberPhase19(AutonomyBridge.Observation o, SocialWebScreenEngine.Observation sw, long nowMs) {
        if (o == null || sw == null || !o.permitted()) return -1;
        String work = o.work() != null && !o.work().isBlank() ? o.work() : sw.title();
        long id = SocialWebExperienceBridge.remember(store, sw, work, nowMs);
        if (id > 0) evalPhase19Memories++;
        return id;
    }

    /** Canonical Phase 16/18 opt-in orchestration from the v3 host path; never runs in release/default mode. */
    private AutonomyTypes.Decision unifiedDecision(AutonomyBridge.Observation o, AutonomyTypes.Decision base,
                                                    ReflectionIntegration.Outcome reflection, long wallNow, long uptime) {
        // User-typed turns are answered by the conversation panel; never override them from this proactive path.
        if (o.userText() != null && !o.userText().isBlank()) return base;
        UnifiedBundle bundle = buildUnifiedBundle(o, wallNow, uptime, reflection);
        try {
            WorldModelSession wm = stage.worldModelForPhase17();
            SpontaneousSpeechIntegration.observe(store, bundle.situation(), null, bundle.gate(),
                    bundle.remainingFraction() > 0f, false, store.flag("preferSilent"), stage.embodiedReady(),
                    false, wm != null ? wm.companion() : null, uptime, bundle.remainingFraction(), null);
        } catch (RuntimeException ignored) {}
        UnifiedExperienceController.Decision d = unified.step(bundle.input());
        if (d == null) return base;
        // Phase 19 ON: persist the canonical screen-understanding summary (explicit opt-in + observation/memory
        // consent + permitted non-duplicate observation). SHADOW/LEGACY never reach this path.
        try {
            UnifiedPerceptionRouter.Plan pp = d.perception();
            if (pp != null && pp.socialWebActive() && pp.socialWeb() != null) {
                rememberPhase19(o, pp.socialWeb(), wallNow);
            }
        } catch (RuntimeException ignored) {}
        evalUnifiedSteps++;
        if (d.speaks() && !d.apiCall()) evalUnifiedLocalSpeaks++;
        if (d.embodiedOnly()) {
            try { unified.confirmDisplayed(d); } catch (RuntimeException ignored) {}
        }
        if (d.speaks() && d.reflection() != null) {
            try {
                String key = d.reflection().record() == null
                        ? MemoryKeys.workKey(o.work() == null ? "" : o.work())
                        : d.reflection().record().targetKey;
                reflectionTiming.spoken(wallNow, key);
            } catch (RuntimeException ignored) {}
        }
        MemoryCognitionBridge.RuntimeHumor rh = bundle.humor();
        if (d.speaks() && d.humor() != null) {
            if (rh != null && rh.joke() && rh.result() != null && d.text() != null
                    && d.text().equals(rh.result().text())) {
                String jokeId = rh.jokeId() == null ? "" : rh.jokeId();
                try {
                    HumorIntegration.recordUse(store, rh.input(), rh.result(), rh.topLabel(), rh.topTopic(),
                            rh.topSourceId(), o.work() == null ? "" : o.work());
                    evalHumorUses++;
                    lastHumorJokeId = jokeId;
                    lastHumorTopic = rh.topTopic();
                    lastHumorLabel = rh.topLabel();
                } catch (RuntimeException ignored) {}
            }
        }
        return applyUnifiedDecision(d, base);
    }

    private AutonomyTypes.Decision applyUnifiedDecision(UnifiedExperienceController.Decision u,
                                                        AutonomyTypes.Decision base) {
        if (u == null || base == null) return base;
        String action;
        boolean voice;
        String text;
        String animation;
        String intent;
        String emotion = base.emotion();
        if (u.speaks() && !u.apiCall() && u.text() != null && !u.text().isBlank()) {
            action = "SPEAK";
            voice = base.voiceAllowed();
            text = u.text();
            animation = base.animation();
            intent = u.classification() == null || u.classification().isBlank() ? "normal" : u.classification();
            if ("reflection".equals(u.classification())) emotion = "curious";
            else if ("joke".equals(u.classification()) || "inside_joke".equals(u.classification())) emotion = "funny";
        } else if (u.embodiedOnly()) {
            action = "BODY_GESTURE";
            voice = false;
            text = "";
            animation = u.bodyClip() != null && !u.bodyClip().isBlank() ? u.bodyClip() : base.animation();
            intent = "silent_reaction";
        } else if (u.ignored()) {
            action = "SILENCE";
            voice = false;
            text = "";
            animation = "idle_alive";
            intent = "silence";
        } else {
            return base;
        }
        List<String> reasons = new ArrayList<>(base.reasons() == null ? List.of() : base.reasons());
        reasons.add("phase16_unified:" + u.classification() + ":" + u.reason());
        if ("screen_understanding".equals(u.classification())) reasons.add("phase19_screen_understanding");
        if (reasons.size() > 8) reasons = new ArrayList<>(reasons.subList(reasons.size() - 8, reasons.size()));
        List<String> used = new ArrayList<>(base.usedMemoryIds() == null ? List.of() : base.usedMemoryIds());
        if (u.humor() != null) for (String id : u.humor().memoryIds()) if (!used.contains(id)) used.add(id);
        List<String> recalled = new ArrayList<>(base.recalled() == null ? List.of() : base.recalled());
        if (!text.isBlank() && !recalled.contains(text) && recalled.size() < 8) recalled.add(text);
        return new AutonomyTypes.Decision(base.tickId(), base.tSec(), base.sessionId(), action, voice,
                "screen_understanding".equals(u.classification()) ? "PHASE19_SCREEN_UNDERSTANDING" : "PHASE16_UNIFIED",
                reasons, text, base.innerThought(), emotion, animation, intent, base.topicKey(), base.salience(),
                base.thinkStrength(), base.thoughtScore(), base.momentum(), base.moodValence(), base.moodArousal(),
                base.stagedCount(), base.activeOpinions(), base.reflected(), base.opinionRevised(),
                base.opinionTopicRevised(), used, base.surfacedTopicId(), base.llmCalls(), base.injection(),
                base.hudOscillation(), base.arc(), base.apiSaved(), base.delegated(), base.expressions(),
                base.topicSummary(), recalled);
    }

    /** Phase 8 item 4: co-viewing review after the engine decision; user replies are never modified. */
    private AutonomyTypes.Decision coViewingReview(AutonomyBridge.Observation o, AutonomyTypes.Decision d) {
        if (d == null) return null;
        boolean userReply = userTurn || (o.userText() != null && !o.userText().isBlank());
        if (userReply) return d;
        boolean outcome = PerceptionRules.outcome((o.screenText() == null ? "" : o.screenText()) + " "
                + (o.subtitle() == null ? "" : o.subtitle())) != PerceptionRules.Outcome.NONE;
        var context = new CoViewingDirector.Context(o.activity(), "", outcome, o.mediaDialogue(), o.tense(),
                o.userSpeaking(), false, false);
        var review = director.review(o.wallMs(), d, context);
        if (review.adjusted()) return review.decision();
        if (d.emitsText()) director.record(o.wallMs(), d.text(), o.activity());
        return d;
    }

    private void save(boolean closing) {
        if (engine == null || discarded || stale() || (!closing && closed)) return;
        try {
            String state = AutonomyState.save(engine, retention(store));
            if (state == null || state.isEmpty()) return;
            if (stale()) return;
            store.narrative().write(KEY, state);
            lastSave = System.currentTimeMillis();
        } catch (RuntimeException storage) { /* next save retries */ }
    }

    private AutonomyEngine.Model model() {
        return new AutonomyEngine.Model() {
            @Override public Reply think(JSONObject context, String model, boolean allowed) {
                // User turns are answered by the conversation panel; a second model reply would double the cost.
                if (!allowed || userTurn || !cloudAllowed(store)) return new Reply(null, false);
                // Phase 9 item 7: simple/repeated/known moments stay on-device; important/new/uncertain ones ask the API.
                var costDecision = costGate.decide(costInputs(current));
                if (costDecision.saved()) return new Reply(null, false);
                String picture = Ai.cloudImage(store) && store.flag("observeVision") ? image : "";
                // Phase 10: recall from the shared memory store (backend follows memorySearchMode) right before the call.
                String memoryNote = "";
                try {
                    var seen = current;
                    if (seen != null && seen.permitted()) {
                        String q = ((seen.userText() == null ? "" : seen.userText()) + " "
                                + (seen.subtitle() == null ? "" : seen.subtitle()) + " "
                                + clipMemory(seen.screenText(), 160)).strip();
                        if (!q.isEmpty())
                            memoryNote = memory.promptContext(q, seen.work() == null ? "" : seen.work(), "",
                                    System.currentTimeMillis(), 4, null);
                    }
                } catch (RuntimeException ignored) {}
                String timelineNote = "";
                try {
                    timelineNote = EventTimeline.get(store.context()).promptContext(android.os.SystemClock.uptimeMillis(), Long.MAX_VALUE, 6);
                } catch (RuntimeException ignored) {}
                String phase17Note = "";
                try {
                    var seen = current;
                    if (seen != null && seen.permitted()) {
                        String q = ((seen.userText() == null ? "" : seen.userText()) + " "
                                + (seen.subtitle() == null ? "" : seen.subtitle()) + " "
                                + clipMemory(seen.screenText(), 160)).strip();
                        if (!q.isEmpty()) phase17Note = phase17.promptContext(seen, q, System.currentTimeMillis());
                    }
                } catch (RuntimeException ignored) {}
                String prompt = AutonomyBridge.canonical(context) + predictionNote
                        + (memoryNote == null || memoryNote.isBlank() ? "" : "\n記憶（参考・推測は未確認）:\n" + memoryNote)
                        + (timelineNote == null || timelineNote.isBlank() ? "" : "\n共通イベント（推測は未確認）:\n" + timelineNote)
                        + (phase17Note == null || phase17Note.isBlank() ? "" : "\n" + phase17Note);
                String raw = call(new Ai.Request("think", prompt, "", "", picture,
                        picture.isEmpty() ? ApiUsage.SPONTANEOUS : ApiUsage.SCREEN));
                var seen = current;
                if (raw != null && seen != null && !predictionNote.isEmpty()) main.post(() -> { if (!closed) stage.thought(raw, seen); });
                return raw == null ? new Reply(null, false) : new Reply(AutonomyBridge.parse(raw), true);
            }

            @Override public Reply reflect(JSONArray nodes, JSONArray opinions, String model, boolean allowed) {
                if (!allowed || !cloudAllowed(store)) return new Reply(null, false);
                JSONObject payload = new JSONObject();
                try { payload.put("recent_memories", nodes).put("active_opinions", opinions); }
                catch (org.json.JSONException impossible) { return new Reply(null, false); }
                String raw = call(new Ai.Request("reflect", AutonomyBridge.canonical(payload), "", "", "", ApiUsage.MEMORY));
                return raw == null ? new Reply(null, false) : new Reply(AutonomyBridge.parse(raw), true);
            }
        };
    }

    /** Inputs for {@link ApiCostGate} from the moment already observed; no content is sent anywhere on a local gate. */
    private ApiCostGate.Inputs costInputs(AutonomyBridge.Observation o) {
        long now = android.os.SystemClock.uptimeMillis();
        if (o == null) return new ApiCostGate.Inputs(now, "", "", 0, List.of(), .5, .5, false, false, false, false,
                false, false, false, false);
        var packet = o.packet();
        String eventType = packet == null ? "" : packet.eventType();
        double novelty = packet == null ? .4 : packet.novelty();
        double importance = packet == null
                ? (PerceptionRules.outcome((o.screenText() == null ? "" : o.screenText()) + " "
                + (o.subtitle() == null ? "" : o.subtitle())) != PerceptionRules.Outcome.NONE ? .75 : .3)
                : packet.importance();
        if (packet == null) {
            String text = (o.screenText() == null ? "" : o.screenText()) + " " + (o.subtitle() == null ? "" : o.subtitle());
            var outcome = PerceptionRules.outcome(text);
            if (outcome == PerceptionRules.Outcome.WIN) eventType = "victory_or_clear";
            else if (outcome == PerceptionRules.Outcome.LOSS) eventType = "defeat_or_ko";
            else if (PerceptionRules.bossWarning(text)) eventType = "boss_or_entity_enter";
            else if (PerceptionRules.lowHealth(text)) eventType = "hud_hp_critical";
        }
        boolean contradiction = packet != null && packet.abstainDueToConflict();
        boolean uncertain = packet != null && packet.uncertainty() >= .7;
        boolean memoryLink = o.storyPos() >= 0 || (o.evidence() != null && !o.evidence().isEmpty());
        boolean complex = o.resolvedQuestion() != null && !o.resolvedQuestion().isBlank();
        boolean audioHighlight = "audio_only_highlight".equals(eventType);
        boolean clearNonverbal = audioHighlight || "scene_cut".equals(eventType) || "hud_oscillation".equals(eventType);
        return new ApiCostGate.Inputs(now, eventType, o.screenText() == null ? "" : o.screenText(), o.frameHash(),
                o.entities(), novelty, importance, false, contradiction, complex, false, memoryLink, uncertain,
                clearNonverbal, audioHighlight);
    }

    /** Blocks the worker (never the main thread) until the existing client answers; null when nothing was sent. */
    private String call(Ai.Request request) {
        var done = new CountDownLatch(1);
        var answer = new AtomicReference<String>();
        main.post(() -> {
            if (closed || !stage.mayCall()) { done.countDown(); return; }
            stage.callStarted();
            var job = Ai.run(store, request, ignored -> {}, text -> { answer.set(text); stage.callFinished(true); done.countDown(); },
                    error -> { stage.callFinished(false); done.countDown(); });
            if (job == null) done.countDown();
        });
        try { done.await(60, TimeUnit.SECONDS); } catch (InterruptedException stop) { Thread.currentThread().interrupt(); }
        return answer.get();
    }
}
