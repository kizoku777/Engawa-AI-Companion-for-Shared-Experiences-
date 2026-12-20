package dev.muse.plus;

import dev.engawa.episodic.MemoryRecord;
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
}
