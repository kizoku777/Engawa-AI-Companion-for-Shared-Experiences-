package dev.muse.plus;

import dev.engawa.episodic.EngineConfig;
import dev.engawa.episodic.EpisodicMemoryEngine;
import dev.engawa.episodic.InMemoryStore;
import dev.engawa.episodic.MemoryRecord;
import dev.engawa.episodic.RecallQuery;
import dev.engawa.episodic.RecallResult;
import dev.engawa.episodic.RememberRequest;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * JVM regression contract for CompanionMemory consent retention: automatic screen-derived memories require
 * narrativeMemory, automatic turns require history, explicit chat saves are independent of global flags, and blank
 * or confidential text is never retained. Zero Android/network dependencies.
 */
public class MemoryConsentRetentionTest {
    private static final String SCREEN = "画面の字幕テキスト";
    private static final String INPUT = "ユーザーが入力した文";

    @Test public void defaultFlagsRejectBothAutomaticScreenAndTurnWrites() {
        assertFalse(CompanionMemory.retainWrite(false, false, false, true, SCREEN));
        assertFalse(CompanionMemory.retainWrite(false, false, false, false, INPUT));
    }

    @Test public void narrativeMemoryAloneAllowsOnlyScreenDerivedAutomaticWrites() {
        assertTrue(CompanionMemory.retainWrite(false, true, false, true, SCREEN));
        assertFalse(CompanionMemory.retainWrite(false, true, false, false, INPUT));
    }

    @Test public void historyAloneAllowsOnlyAutomaticTurns() {
        assertFalse(CompanionMemory.retainWrite(false, false, true, true, SCREEN));
        assertTrue(CompanionMemory.retainWrite(false, false, true, false, INPUT));
    }

    @Test public void bothFlagsAllowBothAutomaticCategories() {
        assertTrue(CompanionMemory.retainWrite(false, true, true, true, SCREEN));
        assertTrue(CompanionMemory.retainWrite(false, true, true, false, INPUT));
    }

    @Test public void explicitSaveWorksWithoutGlobalFlags() {
        assertTrue(CompanionMemory.retainWrite(true, false, false, true, SCREEN));
        assertTrue(CompanionMemory.retainWrite(true, false, false, false, INPUT));
    }

    @Test public void confidentialTextIsNeverRetained() {
        String card = "カード番号 4111 1111 1111 1111";
        String email = "連絡先 audit-synthetic@example.invalid";
        assertTrue(Rules.confidential(card));
        assertTrue(Rules.confidential(email));
        assertFalse(CompanionMemory.retainWrite(false, true, true, true, card));
        assertFalse(CompanionMemory.retainWrite(false, true, true, false, email));
        assertFalse("explicit save must not bypass confidential rejection",
                CompanionMemory.retainWrite(true, true, true, false, card));
        assertFalse("explicit save must not bypass confidential rejection",
                CompanionMemory.retainWrite(true, false, false, true, email));
    }

    @Test public void blankOrNullTextIsNeverRetained() {
        assertFalse(CompanionMemory.retainWrite(true, true, true, true, ""));
        assertFalse(CompanionMemory.retainWrite(true, true, true, false, "   \n\t"));
        assertFalse(CompanionMemory.retainWrite(false, true, true, false, null));
        assertFalse(CompanionMemory.retainWrite(true, true, true, false, null));
    }

    @Test public void screenDerivedClassificationMatchesRetentionContract() {
        assertTrue(CompanionMemory.screenDerived(null, null, "scene"));
        assertTrue(CompanionMemory.screenDerived("episodic", MemoryRecord.Provenance.OBSERVED, null));
        assertTrue(CompanionMemory.screenDerived("SHARED_EXPERIENCE", MemoryRecord.Provenance.USER_STATED, null));
        assertFalse(CompanionMemory.screenDerived("EPISODIC", MemoryRecord.Provenance.USER_STATED, "user"));
        assertFalse(CompanionMemory.screenDerived("EPISODIC", MemoryRecord.Provenance.USER_STATED, "assistant"));
        assertFalse(CompanionMemory.screenDerived(null, null, "ai"));
    }

    @Test public void explicitApiIsAvailableForChatPanel() throws Exception {
        assertNotNull(CompanionMemory.class.getDeclaredMethod("observeTurnExplicit",
                String.class, String.class, long.class, String.class, String.class));
        assertNotNull(CompanionMemory.class.getDeclaredMethod("rememberExplicit",
                String.class, String.class, MemoryRecord.Provenance.class, String.class, String.class, String.class,
                int.class, int.class, String.class, String.class, long.class, long.class, String.class));
        // The JVM contract also keeps ChatPanel on the explicit path without touching the global history flag.
        java.nio.file.Path chat = EvalLineEndingsTest.engawaDir().resolve("app/src/main/java/dev/muse/plus/ChatPanel.java");
        String source = new String(java.nio.file.Files.readAllBytes(chat), java.nio.charset.StandardCharsets.UTF_8);
        assertTrue(source.contains("observeTurnExplicit(\"user\""));
        assertTrue(source.contains("rememberExplicit(\"EPISODIC\""));
        assertTrue(source.contains("observeTurnExplicit(\"assistant\""));
        assertFalse("ChatPanel must not mutate the global history preference",
                source.contains("prefs.edit().putBoolean(\"history\""));
    }

    @Test public void chatPanelTurnsNeverWriteAutomaticallyForAllConsentCombinations() {
        for (boolean localSave : new boolean[]{false, true}) {
            for (boolean history : new boolean[]{false, true}) {
                assertFalse("ChatPanel turn must not auto-write (localSave=" + localSave + ", history=" + history + ")",
                        AutonomyHost.automaticUserTurnWrite(true, localSave, history));
            }
        }
        assertFalse("non-ChatPanel turn keeps history=false contract",
                AutonomyHost.automaticUserTurnWrite(false, true, false));
        assertTrue("non-ChatPanel turn keeps history=true contract",
                AutonomyHost.automaticUserTurnWrite(false, false, true));
    }

    @Test public void chatPanelLocalSaveSwitchIsPropagatedThroughOverlayToAutonomyHost() throws Exception {
        assertNotNull("AutonomyHost exposes a ChatPanel consent overload",
                AutonomyHost.class.getDeclaredMethod("userSaid", AutonomyBridge.Observation.class, boolean.class));
        assertNotNull("MuseOverlay forwards the local save switch",
                MuseOverlay.class.getDeclaredMethod("userText", String.class, boolean.class));
        String chat = source("app/src/main/java/dev/muse/plus/ChatPanel.java");
        assertTrue("ChatPanel passes the local switch state",
                chat.contains("MuseOverlay.active.userText(message, save.isChecked())"));
        assertFalse("ChatPanel must not call the legacy no-consent overload",
                chat.contains("MuseOverlay.active.userText(message)"));
        String overlay = source("app/src/main/java/dev/muse/plus/MuseOverlay.java");
        assertTrue("MuseOverlay receives the local switch",
                overlay.contains("void userText(String message, boolean localSave)"));
        assertTrue("MuseOverlay passes the local switch to AutonomyHost userSaid",
                overlay.contains("autonomy.userSaid(observation(packageHint, \"\", \"\", 0, message, workRef()), localSave)"));
        String host = source("app/src/main/java/dev/muse/plus/AutonomyHost.java");
        assertTrue("AutonomyHost exposes the consent overload",
                host.contains("void userSaid(AutonomyBridge.Observation o, boolean localSave)"));
        assertTrue("AutonomyHost gates automatic user-turn memory writes with the local switch",
                host.contains("automaticUserTurnWrite(chatTurn, localSave, store.flag(\"history\"))"));
    }

    @Test public void chatPanelAdaptationObservationRequiresLocalSaveAndSingleExplicitCall() throws Exception {
        String chat = source("app/src/main/java/dev/muse/plus/ChatPanel.java");
        int gate = chat.indexOf("boolean remember = save.isChecked();");
        int observe = chat.indexOf("store.adaptation().observeUserMessage(");
        assertTrue("ChatPanel reads the local save switch before any explicit save", gate >= 0);
        assertTrue("AdaptiveProfile observation is gated behind the local save switch", observe > gate);
        assertFalse("ChatPanel must not observe AdaptiveProfile before the local save gate",
                chat.substring(0, Math.max(0, gate)).contains("observeUserMessage"));
        assertEquals("AdaptiveProfile observation uses a single explicit-path call",
                1, occurrences(chat, "observeUserMessage("));
        String explicitBlock = chat.substring(gate, Math.min(chat.length(), observe + 160));
        assertTrue("AdaptiveProfile observation lives inside the explicit remember block",
                explicitBlock.contains("if (remember)"));
        String host = source("app/src/main/java/dev/muse/plus/AutonomyHost.java");
        assertEquals("both automatic user-turn write sites stay gated by the chat/local-save/history contract",
                2, occurrences(host, "automaticUserTurnWrite(chatTurn, localSave, store.flag(\"history\"))"));
    }

    @Test public void uniqueExplicitChatUtterancesEachRecallOneOwnHitAndParseOneAdaptationSignal() {
        EpisodicMemoryEngine engine = new EpisodicMemoryEngine(new InMemoryStore(), new EngineConfig());
        long now = 1_700_000_000_000L;
        long seed = 0x1234ABCDL;
        String[] topics = {"音楽", "読書", "映画", "料理"};
        for (int i = 0; i < 4; i++) {
            String token = probeLetters(seed + i * 1_000_003L, 16);
            String topic = topics[i] + probeLetters(seed + i * 1_000_003L + 99_991L, 8);
            String message = token + "\n" + topic + "が好きです";
            assertEquals("synthetic chat utterance parses one explicit preference signal",
                    1, AdaptationSignalParser.parse(message).size());
            var remembered = engine.remember(RememberRequest.of(MemoryRecord.Layer.EPISODIC, message,
                    MemoryRecord.Provenance.USER_STATED).importance(60).confidence(100).work("").allowMerge(true),
                    now + i * 1000L);
            assertTrue("explicit save returns a durable id", remembered != null && remembered.id > 0);
            RecallResult recall = engine.recall(RecallQuery.of(token, now + 10_000L).allowBrowse(false));
            assertNotNull(recall);
            assertFalse("explicit memory is recallable", recall.abstained);
            assertEquals("one explicit write persists exactly one hit", 1, recall.hits.size());
            assertTrue("recall is the current combination's utterance",
                    recall.hits.get(0).record.text.contains(token));
        }
    }

    private static String probeLetters(long seed, int length) {
        long value = seed ^ 0x9E3779B97F4A7C15L;
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < length; i++) {
            value ^= value >>> 12;
            value ^= value << 25;
            value ^= value >>> 27;
            out.append((char) ('a' + (int) Math.floorMod(value, 26L)));
        }
        return out.toString();
    }

    private static int occurrences(String text, String needle) {
        int count = 0;
        for (int at = text.indexOf(needle); at >= 0; at = text.indexOf(needle, at + needle.length())) count++;
        return count;
    }

    private static String source(String relative) throws Exception {
        java.nio.file.Path path = EvalLineEndingsTest.engawaDir().resolve(relative);
        return new String(java.nio.file.Files.readAllBytes(path), java.nio.charset.StandardCharsets.UTF_8);
    }
}
