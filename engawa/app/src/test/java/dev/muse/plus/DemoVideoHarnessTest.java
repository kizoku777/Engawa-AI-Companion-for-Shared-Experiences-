package dev.muse.plus;

import static org.junit.Assert.*;

import dev.engawa.dialogue.LookaheadQueue;
import dev.engawa.dialogue.SemanticDeltaReplanner;
import org.junit.Test;

public class DemoVideoHarnessTest {

    @Test
    public void allNineScenariosHaveValidDurationsAndEvidenceLabels() {
        String[] ids = {"A", "B", "C", "D", "E", "F", "G", "H", "I"};
        int[] expectedSec = {180, 300, 180, 120, 180, 120, 60, 60, 120};
        for (int i = 0; i < ids.length; i++) {
            var sc = DemoScenarioCatalog.get(ids[i], "");
            assertEquals(ids[i], sc.id);
            assertEquals(expectedSec[i], sc.durationSec);
            assertNotNull(sc.evidenceLevel);
            assertFalse("Evidence label must not be blank for " + ids[i], sc.evidenceLevel.isBlank());
            assertFalse("Beats must not be empty for " + ids[i], sc.beats.isEmpty());
        }
    }

    @Test
    public void duoActorsHaveIndependentExpressionStateAndPersona() {
        T3ExpressionBridge bridgeA = new T3ExpressionBridge();
        T3ExpressionBridge bridgeB = new T3ExpressionBridge();

        var outA = bridgeA.evaluate(new T3ExpressionBridge.SignalPacket(
                1000L, "game", "", "えっ、ここで敵が出るの！？", "surprise", 0.86, "", 0.0,
                0.0, 0.86, 0.7, 0.2, 0.0, false, "none", false, 0.9, false, false,
                0.4, 0.78, 1.24, "", "h1-a", false));
        var outB = bridgeB.evaluate(new T3ExpressionBridge.SignalPacket(
                1500L, "game", "", "だからさっき言ったじゃないですか", "anger", 0.72, "", 0.0,
                -0.2, 0.55, 0.65, 0.2, 0.0, false, "tsukkomi", false, 0.9, false, false,
                0.4, 0.78, 0.74, "", "h1-b", false));

        assertEquals("shock_scream", outA.presetKey());
        assertEquals("jito_tsukkomi", outB.presetKey());
        assertNotEquals(outA.presetKey(), outB.presetKey());
        assertNotEquals(outA.motionHint(), outB.motionHint());
    }

    @Test
    public void lookaheadDiscardPreventsStaleExpressionPlayback() {
        LookaheadQueue q = new LookaheadQueue();
        q.offer(new LookaheadQueue.Candidate(1, 0, 10_000L, "A", "やったー大勝利！（破棄予定）", "joy", "normal", true));
        q.offer(new LookaheadQueue.Candidate(1, 0, 10_000L, "B", "この調子で余裕！（破棄予定）", "joy", "normal", true));
        assertEquals(2, q.size());

        LookaheadQueue.DiscardReport rep = new LookaheadQueue.DiscardReport();
        int dropped = q.onUserInterrupt(rep);
        assertEquals(2, dropped);
        assertEquals(0, q.size());

        SemanticDeltaReplanner replanner = new SemanticDeltaReplanner();
        var dec = replanner.decide(new SemanticDeltaReplanner.Delta(
                0.85, true, false, false, false, 0.0, 0.9, 0.8, 0.0, 0.0, 0, 0.8, 1, 0.7));
        assertEquals(SemanticDeltaReplanner.Action.REGENERATE_NOW, dec.action());
    }
}
