package dev.muse.plus;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;

import dev.engawa.dialogue.A3DialogueEvent;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONObject;
import org.junit.Test;

/** JVM unit tests for the experimental 2-person Itako banter coordinator (zero network, fake scheduler). */
public class DualItakoBanterCoordinatorTest {

    private static final class FakeScheduler implements DualItakoBanterCoordinator.Scheduler {
        Runnable pending;
        long pendingDelay;
        long now = 1_000L;

        @Override public void postDelayed(Runnable r, long delayMs) {
            pending = r;
            pendingDelay = delayMs;
        }

        @Override public void removeCallbacks(Runnable r) {
            if (pending == r) pending = null;
        }

        @Override public long nowMs() { return now; }

        boolean runNext() {
            Runnable r = pending;
            if (r == null) return false;
            pending = null;
            now += Math.max(1L, pendingDelay);
            r.run();
            return true;
        }

        void drain() {
            int guard = 0;
            while (pending != null && guard++ < 500) runNext();
        }
    }

    private static final class RecordingListener implements DualItakoBanterCoordinator.Listener {
        final List<DualItakoBanterCoordinator.BanterTurn> turns = new ArrayList<>();
        final List<Boolean> hasMoreFlags = new ArrayList<>();
        final List<String> thinking = new ArrayList<>();
        final List<String> errors = new ArrayList<>();
        List<DualItakoBanterCoordinator.BanterTurn> finished;
        int finishedCount = 0;

        @Override public void onThinking(String statusText) { thinking.add(statusText); }

        @Override public void onTurn(DualItakoBanterCoordinator.BanterTurn turn, boolean hasMore) {
            turns.add(turn);
            hasMoreFlags.add(hasMore);
        }

        @Override public void onSequenceFinished(List<DualItakoBanterCoordinator.BanterTurn> deliveredTurns) {
            finished = deliveredTurns;
            finishedCount++;
        }

        @Override public void onError(String message) { errors.add(message); }
    }

    private static final class FakeSpeech implements SpeechOutput {
        int speakCalls = 0;
        int stopCalls = 0;

        @Override public boolean speak(String text, boolean offline, Runnable finished) {
            speakCalls++;
            if (finished != null) finished.run();
            return true;
        }

        @Override public void stop() { stopCalls++; }
    }

    private static DualItakoBanterCoordinator offlineCoordinator(FakeScheduler scheduler, AiRunnerProbe probe) {
        DualItakoBanterCoordinator.AiRunner runner = (store, request, ok, err) -> {
            probe.calls.incrementAndGet();
            throw new AssertionError("offline path must not call AI");
        };
        return new DualItakoBanterCoordinator(null, null, scheduler, runner);
    }

    private static final class AiRunnerProbe {
        final AtomicInteger calls = new AtomicInteger();
    }

    private static Set<String> speakers(List<A3DialogueEvent> events) {
        Set<String> out = new HashSet<>();
        for (A3DialogueEvent e : events) out.add(e.speaker);
        return out;
    }

    private static void assertTurnShape(DualItakoBanterCoordinator.BanterTurn t) {
        assertTrue("speaker A or B", DualItakoBanterCoordinator.SPEAKER_A.equals(t.speaker())
                || DualItakoBanterCoordinator.SPEAKER_B.equals(t.speaker()));
        String expectedLabel = DualItakoBanterCoordinator.SPEAKER_B.equals(t.speaker())
                ? DualItakoBanterCoordinator.LABEL_B : DualItakoBanterCoordinator.LABEL_A;
        assertEquals(expectedLabel, t.speakerLabel());
        assertFalse("text", t.text().isBlank());
        assertEquals("【" + expectedLabel + "】\n" + t.text(), t.formattedBubble());
        assertNotNull(t.kind());
        assertNotNull(t.bubbleEmotion());
        assertNotNull(t.speakerFace());
        assertFalse(t.speakerFace().isBlank());
        assertFalse(t.listenerFace().isBlank());
        assertFalse(t.bodyReaction().isBlank());
        assertTrue("holdMs >= 1900 but was " + t.holdMs(), t.holdMs() >= 1900);
        assertTrue("holdMs <= 5200 but was " + t.holdMs(), t.holdMs() <= 5200);
    }

    @Test public void mockJsonResponseHasTwoSpeakersAndRoundTripsThroughParser() throws Exception {
        String raw = DualItakoBanterCoordinator.mockJsonResponse("こんにちは", "");
        JSONObject root = new JSONObject(raw);
        assertEquals(2, root.getJSONArray("events").length());

        List<A3DialogueEvent> events = DualItakoBanterCoordinator.parseModelJson(raw, 7L, 9L);
        assertEquals(2, events.size());
        assertEquals("A", events.get(0).speaker);
        assertEquals("comment", events.get(0).kind);
        assertEquals("happy", events.get(0).emotion);
        assertEquals("warm", events.get(0).stance);
        assertTrue(events.get(0).replyToUser);
        assertEquals("B", events.get(1).speaker);
        assertEquals("tsukkomi", events.get(1).kind);
        assertEquals("pout", events.get(1).emotion);
        assertEquals("tease", events.get(1).stance);
        assertFalse(events.get(1).replyToUser);
        for (A3DialogueEvent e : events) {
            assertEquals(7L, e.generationId);
            assertEquals(9L, e.worldRevision);
            assertFalse(e.text.isBlank());
        }

        String withScreen = DualItakoBanterCoordinator.mockJsonResponse("これ見て", "YouTube 動画の画面");
        assertTrue(withScreen.contains("画面"));
        List<A3DialogueEvent> screenEvents = DualItakoBanterCoordinator.parseModelJson(withScreen, 1L, 1L);
        assertEquals(2, screenEvents.size());
        assertTrue(screenEvents.get(0).text.contains("画面"));
        assertFalse(screenEvents.get(0).text.equals(events.get(0).text));
    }

    @Test public void parseModelJsonRecoversFencesProseArraysTurnsAndSilence() {
        assertTrue(DualItakoBanterCoordinator.parseModelJson(null, 1L, 1L).isEmpty());
        assertTrue(DualItakoBanterCoordinator.parseModelJson("   ", 1L, 1L).isEmpty());
        assertTrue(DualItakoBanterCoordinator.parseModelJson("not json at all", 1L, 1L).isEmpty());

        String mock = DualItakoBanterCoordinator.mockJsonResponse("hi", "");
        List<A3DialogueEvent> fenced = DualItakoBanterCoordinator.parseModelJson(
                "```json\n" + mock + "\n```", 3L, 4L);
        assertEquals(2, fenced.size());
        assertEquals(3L, fenced.get(0).generationId);

        List<A3DialogueEvent> withProse = DualItakoBanterCoordinator.parseModelJson(
                "はい、どうぞ: " + mock + " 以上です", 5L, 6L);
        assertEquals(2, withProse.size());
        assertEquals("A", withProse.get(0).speaker);
        assertEquals("B", withProse.get(1).speaker);

        List<A3DialogueEvent> arrayRoot = DualItakoBanterCoordinator.parseModelJson(
                "[{\"speaker\":\"B\",\"text\":\"配列形式ですわ\",\"kind\":\"tsukkomi\",\"emotion\":\"pout\"}]", 8L, 9L);
        assertEquals(1, arrayRoot.size());
        assertEquals("B", arrayRoot.get(0).speaker);
        assertEquals("配列形式ですわ", arrayRoot.get(0).text);

        List<A3DialogueEvent> turnsRoot = DualItakoBanterCoordinator.parseModelJson(
                "{\"turns\":[{\"speaker\":\"A\",\"text\":\"turns形式ですわ\",\"kind\":\"comment\"}]}", 10L, 11L);
        assertEquals(1, turnsRoot.size());
        assertEquals("A", turnsRoot.get(0).speaker);

        List<A3DialogueEvent> jpSpeaker = DualItakoBanterCoordinator.parseModelJson(
                "{\"events\":[{\"speaker\":\"イタコB\",\"text\":\"日本語話者名\"}]}", 12L, 13L);
        assertEquals(1, jpSpeaker.size());
        assertEquals("B", jpSpeaker.get(0).speaker);

        List<A3DialogueEvent> silence = DualItakoBanterCoordinator.parseModelJson(
                "{\"events\":[{\"speaker\":\"SILENCE\",\"kind\":\"silence\",\"text\":\"\"}]}", 14L, 15L);
        assertEquals(1, silence.size());
        assertTrue(silence.get(0).isSilence());

        assertTrue(DualItakoBanterCoordinator.parseModelJson("{\"events\":[]}", 1L, 1L).isEmpty());
    }

    @Test public void localBanterEventsCoverIntroGameAnimeStudyAndRotatingChat() {
        List<A3DialogueEvent> intro0 = DualItakoBanterCoordinator.localBanterEvents(
                "__intro__", "", "待機", 0, 21L, 22L);
        assertEquals(3, intro0.size());
        assertEquals("A", intro0.get(0).speaker);
        assertEquals("B", intro0.get(1).speaker);
        assertEquals("A", intro0.get(2).speaker);
        assertEquals(Set.of("A", "B"), speakers(intro0));
        assertTrue(intro0.get(0).replyToUser);
        for (A3DialogueEvent e : intro0) {
            assertEquals(21L, e.generationId);
            assertEquals(22L, e.worldRevision);
            assertFalse(e.text.isBlank());
            assertNotNull(e.kind);
            assertNotNull(e.emotion);
            assertNotNull(e.stance);
        }

        List<A3DialogueEvent> intro1 = DualItakoBanterCoordinator.localBanterEvents(
                "__intro__", "", "待機", 1, 21L, 22L);
        assertEquals(3, intro1.size());
        assertEquals("B", intro1.get(0).speaker);
        assertEquals(Set.of("A", "B"), speakers(intro1));
        assertFalse(intro1.get(0).text.equals(intro0.get(0).text));

        List<A3DialogueEvent> gameWin = DualItakoBanterCoordinator.localBanterEvents(
                "勝利しました", "", "ゲーム", 0, 1L, 1L);
        assertEquals(4, gameWin.size());
        assertEquals(Set.of("A", "B"), speakers(gameWin));
        assertTrue(gameWin.get(0).text.contains("勝負"));
        assertTrue(gameWin.stream().anyMatch(e -> e.text.contains("ずんだ餅")));

        List<A3DialogueEvent> gameLose = DualItakoBanterCoordinator.localBanterEvents(
                "敗北した", "", "ゲーム", 0, 1L, 1L);
        assertEquals(3, gameLose.size());
        assertEquals(Set.of("A", "B"), speakers(gameLose));
        assertTrue(gameLose.get(0).text.contains("惜しかった"));

        List<A3DialogueEvent> gameGeneral = DualItakoBanterCoordinator.localBanterEvents(
                "ゲーム", "", "ゲーム", 0, 1L, 1L);
        assertEquals(3, gameGeneral.size());
        assertEquals(Set.of("A", "B"), speakers(gameGeneral));

        List<A3DialogueEvent> anime = DualItakoBanterCoordinator.localBanterEvents(
                "アニメを見ている", "", "動画", 0, 1L, 1L);
        assertEquals(3, anime.size());
        assertEquals(Set.of("A", "B"), speakers(anime));
        assertEquals("question", anime.get(1).kind);
        assertTrue(anime.stream().anyMatch(e -> "question".equals(e.kind)));

        List<A3DialogueEvent> study = DualItakoBanterCoordinator.localBanterEvents(
                "勉強中", "", "勉強", 0, 1L, 1L);
        assertEquals(3, study.size());
        assertEquals("B", study.get(0).speaker);
        assertEquals(Set.of("A", "B"), speakers(study));

        List<A3DialogueEvent> chat0 = DualItakoBanterCoordinator.localBanterEvents(
                "こんにちは", "", "会話", 0, 1L, 1L);
        List<A3DialogueEvent> chat1 = DualItakoBanterCoordinator.localBanterEvents(
                "こんにちは", "", "会話", 1, 1L, 1L);
        List<A3DialogueEvent> chat2 = DualItakoBanterCoordinator.localBanterEvents(
                "こんにちは", "", "会話", 2, 1L, 1L);
        List<A3DialogueEvent> chat3 = DualItakoBanterCoordinator.localBanterEvents(
                "こんにちは", "", "会話", 3, 1L, 1L);
        for (List<A3DialogueEvent> variant : List.of(chat0, chat1, chat2)) {
            assertEquals(3, variant.size());
            assertEquals(Set.of("A", "B"), speakers(variant));
            assertTrue(variant.stream().anyMatch(e -> e.replyToUser));
        }
        assertEquals("A", chat0.get(0).speaker);
        assertEquals("B", chat1.get(0).speaker);
        assertEquals("A", chat2.get(0).speaker);
        assertFalse(chat0.get(0).text.equals(chat1.get(0).text));
        assertFalse(chat1.get(0).text.equals(chat2.get(0).text));
        assertEquals(chat0.get(0).text, chat3.get(0).text);
    }

    @Test public void respondToUserOfflineDeliversTurnsWithZeroApiCalls() {
        FakeScheduler scheduler = new FakeScheduler();
        AiRunnerProbe probe = new AiRunnerProbe();
        DualItakoBanterCoordinator coordinator = offlineCoordinator(scheduler, probe);
        RecordingListener listener = new RecordingListener();

        coordinator.respondToUser("アニメを見ている", "", "", "", "動画", listener);

        // First turn is delivered immediately; the rest are paced by the scheduler.
        assertEquals(1, listener.turns.size());
        assertNotNull(scheduler.pending);
        assertEquals(0, probe.calls.get());
        assertTrue(listener.thinking.isEmpty());

        scheduler.drain();
        assertEquals(listener.turns.toString(), 3, listener.turns.size());
        assertEquals(1, listener.finishedCount);
        assertEquals(listener.turns, listener.finished);
        assertEquals(0, probe.calls.get());
        assertFalse(coordinator.isPlaying());
        assertEquals("", coordinator.activeSpeaker());

        DualItakoBanterCoordinator.BanterTurn a = listener.turns.get(0);
        DualItakoBanterCoordinator.BanterTurn b = listener.turns.get(1);
        DualItakoBanterCoordinator.BanterTurn a2 = listener.turns.get(2);
        assertTurnShape(a);
        assertTurnShape(b);
        assertTurnShape(a2);

        assertEquals("A", a.speaker());
        assertEquals(SpeechBubbleStyle.Emotion.SURPRISE, a.bubbleEmotion());
        assertEquals("surprise", a.speakerFace());
        assertEquals("surprise", a.listenerFace());
        assertEquals("surprise", a.bodyReaction());

        assertEquals("B", b.speaker());
        assertEquals("question", b.kind());
        assertEquals(SpeechBubbleStyle.Emotion.INSIGHT, b.bubbleEmotion());
        assertEquals("think", b.speakerFace());
        assertEquals("think", b.listenerFace());
        assertEquals("think", b.bodyReaction());

        assertEquals("A", a2.speaker());
        assertEquals(SpeechBubbleStyle.Emotion.JOY, a2.bubbleEmotion());
        assertEquals("happy", a2.speakerFace());
        assertEquals("happy", a2.listenerFace());

        assertEquals(List.of(true, true, false), listener.hasMoreFlags);
        assertNotNull(coordinator.session());
        assertEquals(4, coordinator.session().historySize()); // USER + 3 displayed turns
    }

    @Test public void playIntroBanterOfflinePlaysBothAndRotatesVariants() {
        FakeScheduler scheduler = new FakeScheduler();
        AiRunnerProbe probe = new AiRunnerProbe();
        DualItakoBanterCoordinator coordinator = offlineCoordinator(scheduler, probe);

        RecordingListener first = new RecordingListener();
        coordinator.playIntroBanter(first);
        scheduler.drain();
        assertEquals(0, probe.calls.get());
        assertEquals(3, first.turns.size());
        assertEquals(1, first.finishedCount);
        assertEquals("A", first.turns.get(0).speaker());
        assertEquals("B", first.turns.get(1).speaker());
        assertEquals("A", first.turns.get(2).speaker());

        DualItakoBanterCoordinator.BanterTurn tsukkomi = first.turns.get(1);
        assertTurnShape(tsukkomi);
        assertEquals("tsukkomi", tsukkomi.kind());
        assertEquals(SpeechBubbleStyle.Emotion.TSUKKOMI, tsukkomi.bubbleEmotion());
        assertEquals("pout", tsukkomi.speakerFace());
        assertEquals("happy", tsukkomi.listenerFace());
        assertEquals("surprise", tsukkomi.bodyReaction());

        DualItakoBanterCoordinator.BanterTurn boke = first.turns.get(2);
        assertEquals("boke", boke.kind());
        assertEquals("laugh", boke.speakerFace());
        assertEquals("surprise", boke.listenerFace());
        assertEquals("happy", boke.bodyReaction());

        RecordingListener second = new RecordingListener();
        coordinator.playIntroBanter(second);
        scheduler.drain();
        assertEquals(3, second.turns.size());
        assertEquals("B", second.turns.get(0).speaker());
        assertFalse(second.turns.get(0).text().equals(first.turns.get(0).text()));
    }

    @Test public void triggerBanterOfflineMatchesContextAndNeverCallsAiWithoutConsent() {
        FakeScheduler scheduler = new FakeScheduler();
        AiRunnerProbe probe = new AiRunnerProbe();
        DualItakoBanterCoordinator coordinator = offlineCoordinator(scheduler, probe);

        RecordingListener game = new RecordingListener();
        coordinator.triggerBanter("勝利", "", "", "", "ゲーム", false, game);
        scheduler.drain();
        assertEquals(0, probe.calls.get());
        assertEquals(game.turns.toString(), 4, game.turns.size());
        assertEquals(List.of("A", "B", "A", "B"), game.turns.stream().map(DualItakoBanterCoordinator.BanterTurn::speaker).toList());
        assertEquals(1, game.finishedCount);
        assertTrue(game.turns.get(0).text().contains("勝負"));

        RecordingListener chat = new RecordingListener();
        // store == null -> even with allowCloudCall there is no cloud call.
        coordinator.triggerBanter("縁側での雑談", "", "", "", "雑談", true, chat);
        scheduler.drain();
        assertEquals(0, probe.calls.get());
        assertEquals(3, chat.turns.size());
        assertEquals(Set.of("A", "B"), Set.of(chat.turns.get(0).speaker(), chat.turns.get(1).speaker()));
        for (DualItakoBanterCoordinator.BanterTurn t : chat.turns) assertTurnShape(t);
    }

    @Test public void repeatedOfflineResponsePreservesAllTurnsInHistory() {
        FakeScheduler scheduler = new FakeScheduler();
        AiRunnerProbe probe = new AiRunnerProbe();
        DualItakoBanterCoordinator coordinator = offlineCoordinator(scheduler, probe);

        for (int i = 0; i < 4; i++) {
            RecordingListener listener = new RecordingListener();
            coordinator.respondToUser("こんにちは", "", "", "", "会話", listener);
            scheduler.drain();
            assertEquals("call " + i + ": " + listener.turns, 3, listener.turns.size());
            assertEquals("call " + i, 1, listener.finishedCount);
            for (DualItakoBanterCoordinator.BanterTurn t : listener.turns) assertTurnShape(t);
        }
        assertEquals(0, probe.calls.get());
        assertEquals(16, coordinator.session().historySize());
        assertFalse(coordinator.isPlaying());
    }

    @Test public void blankUserMessageIsIgnored() {
        FakeScheduler scheduler = new FakeScheduler();
        AiRunnerProbe probe = new AiRunnerProbe();
        DualItakoBanterCoordinator coordinator = offlineCoordinator(scheduler, probe);
        RecordingListener listener = new RecordingListener();

        coordinator.respondToUser(null, "", "", "", "会話", listener);
        coordinator.respondToUser("   ", "", "", "", "会話", listener);

        assertTrue(listener.turns.isEmpty());
        assertEquals(0, listener.finishedCount);
        assertEquals(0, probe.calls.get());
        assertFalse(scheduler.runNext());
        assertEquals(0, coordinator.session().historySize());
    }

    @Test public void interruptStopsQueuedTurnsAndSpeech() {
        FakeScheduler scheduler = new FakeScheduler();
        FakeSpeech speech = new FakeSpeech();
        DualItakoBanterCoordinator.AiRunner runner = (store, request, ok, err) -> {
            throw new AssertionError("offline path must not call AI");
        };
        DualItakoBanterCoordinator coordinator = new DualItakoBanterCoordinator(null, speech, scheduler, runner);
        RecordingListener listener = new RecordingListener();

        coordinator.respondToUser("こんにちは", "", "", "", "会話", listener);
        assertEquals(1, listener.turns.size());
        assertNotNull(scheduler.pending);
        assertTrue(coordinator.isPlaying());
        assertEquals("A", coordinator.activeSpeaker());

        coordinator.interrupt();

        assertFalse(scheduler.runNext());
        assertEquals(1, listener.turns.size());
        assertEquals(0, listener.finishedCount);
        assertFalse(coordinator.isPlaying());
        assertEquals("", coordinator.activeSpeaker());
        assertTrue("interrupt must stop speech output", speech.stopCalls >= 1);
        assertEquals(0, speech.speakCalls);

        // Idempotent: interrupt again is safe and still yields no further turns.
        coordinator.interrupt();
        scheduler.drain();
        assertEquals(1, listener.turns.size());
        assertEquals(0, listener.finishedCount);
    }

    @Test public void withdrawConsentStopsPlaybackAndClearsPendingEvents() {
        FakeScheduler scheduler = new FakeScheduler();
        FakeSpeech speech = new FakeSpeech();
        DualItakoBanterCoordinator.AiRunner runner = (store, request, ok, err) -> {
            throw new AssertionError("offline path must not call AI");
        };
        DualItakoBanterCoordinator coordinator = new DualItakoBanterCoordinator(null, speech, scheduler, runner);
        RecordingListener listener = new RecordingListener();

        coordinator.respondToUser("アニメを見ている", "", "", "", "動画", listener);
        assertEquals(1, listener.turns.size());
        assertNotNull(scheduler.pending);
        assertTrue(coordinator.session().undisplayedSize() > 0);

        coordinator.withdrawConsent();

        assertFalse(scheduler.runNext());
        assertEquals(1, listener.turns.size());
        assertEquals(0, listener.finishedCount);
        assertFalse(coordinator.isPlaying());
        assertEquals(0, coordinator.session().undisplayedSize());
        assertEquals(0, coordinator.session().historySize());
        assertTrue("withdrawConsent must stop speech output", speech.stopCalls >= 1);
    }

    @Test public void completeBatchesOnlyAndUserFirst() {
        String raw = DualItakoBanterCoordinator.mockJsonResponse("こんにちは", "");
        var events = DualItakoBanterCoordinator.parseModelJson(raw, 1, 2);
        assertTrue(dev.engawa.dialogue.BanterResponse.playable(events, true));
        assertFalse(dev.engawa.dialogue.BanterResponse.playable(List.of(events.get(1), events.get(0)), true));
        assertFalse(dev.engawa.dialogue.BanterResponse.playable(List.of(events.get(0)), true));
        for (String bad : List.of(raw.substring(0, raw.length() - 1), raw + raw,
                raw.replace("\"speaker\":\"B\"", "\"speaker\":\"BAD\""),
                raw.replace("\"speaker\":\"B\"", "\"speaker\":\"A\",\"speaker\":\"B\""),
                raw.replace("\"speaker\":\"B\"", "\"speaker\":\"B\",\"other\":1"),
                "{\"events\":[{\"speaker\":\"A\",\"text\":12}]}",
                "{\"events\":[{\"speaker\":\"A\",\"text\":\"途中\"},{\"speaker\":\"B\"}]}")) {
            assertTrue(DualItakoBanterCoordinator.parseModelJson(bad, 1, 2).isEmpty());
        }
    }

    @Test public void stopCancelsPendingSpeechAndDoesNotSwallowQuestions() {
        FakeScheduler scheduler = new FakeScheduler();
        AiRunnerProbe probe = new AiRunnerProbe();
        var coordinator = offlineCoordinator(scheduler, probe);
        var previous = new RecordingListener();
        coordinator.respondToUser("こんにちは", "", "", "", "会話", previous);
        var stop = new RecordingListener();
        coordinator.respondToUser("静かにして", "", "", "", "会話", stop);
        scheduler.drain();
        assertEquals(1, previous.turns.size());
        assertTrue(stop.turns.isEmpty());
        assertEquals(1, stop.finishedCount);
        assertFalse(coordinator.isPlaying());
        assertEquals(0, coordinator.session().historySize());
        assertFalse(DualItakoBanterCoordinator.requestsSilence("動画の停止ボタンはどこ？"));
        assertFalse(DualItakoBanterCoordinator.requestsSilence("静かな映画が好き"));
        assertTrue(DualItakoBanterCoordinator.requestsSilence("二人とも、黙ってください。"));
        assertEquals(0, probe.calls.get());
    }

    @Test public void missingEquationAsksForEvidenceBeforeAnyBanter() {
        FakeScheduler scheduler = new FakeScheduler();
        AiRunnerProbe probe = new AiRunnerProbe();
        var coordinator = offlineCoordinator(scheduler, probe);
        var listener = new RecordingListener();
        coordinator.respondToUser("これ合ってる？", "ノートに連立方程式が3問。2問目で手が止まった。", "",
                "", "勉強", listener);
        scheduler.drain();
        assertEquals(2, listener.turns.size());
        assertTrue(listener.turns.get(0).text().contains("判断できません"));
        assertTrue(listener.turns.get(1).text().contains("途中の式"));
        assertEquals(0, probe.calls.get());
    }

    @Test public void dialoguePayloadRespectsContextConsent() throws Exception {
        String question = "これ合ってる？";
        String screen = "非共有画面";
        String memory = "非共有履歴";
        var restricted = new JSONObject(ApiPayload.build("dialogue", question, screen, memory, false, false));
        assertEquals(question, restricted.getString("user_input"));
        assertEquals("", restricted.getString("external_screen_data"));
        assertEquals("", restricted.getString("context_data"));
        var allowed = new JSONObject(ApiPayload.build("dialogue", question, screen, memory, true, false));
        assertEquals(question, allowed.getString("user_input"));
        assertEquals(screen, allowed.getString("external_screen_data"));
        assertEquals(memory, allowed.getString("context_data"));
    }

    @Test public void systemPromptAndStaticDefaultsAreSafe() {
        String prompt = DualItakoBanterCoordinator.systemPrompt(null);
        assertTrue(prompt.contains("イタコA"));
        assertTrue(prompt.contains("イタコB"));
        assertTrue(prompt.contains("{\"events\":[...]}"));
        assertTrue(prompt.contains("reply_to"));
        assertTrue(prompt.contains("画面参照はオフ"));
        assertFalse(prompt.contains("external_screen_data"));

        assertEquals("dualItakoBanter", DualItakoBanterCoordinator.PREF_ENABLED);
        assertEquals("イタコA", DualItakoBanterCoordinator.LABEL_A);
        assertEquals("イタコB", DualItakoBanterCoordinator.LABEL_B);
        assertTrue(DualItakoBanterCoordinator.PERSONA_A.contains("東北イタコ"));
        assertTrue(DualItakoBanterCoordinator.PERSONA_A.contains("わたくし"));
        assertTrue(DualItakoBanterCoordinator.PERSONA_B.contains("東北イタコ"));
        assertTrue(DualItakoBanterCoordinator.PERSONA_B.contains("ツッコミ"));

        // Default OFF and null-safe when no Store is available (e.g. previews/tests).
        assertFalse(DualItakoBanterCoordinator.enabled(null));
        DualItakoBanterCoordinator.setEnabled(null, true);
        assertFalse(DualItakoBanterCoordinator.enabled(null));
        DualItakoBanterCoordinator.setEnabled(null, false);
        assertFalse(DualItakoBanterCoordinator.enabled(null));
    }
}
