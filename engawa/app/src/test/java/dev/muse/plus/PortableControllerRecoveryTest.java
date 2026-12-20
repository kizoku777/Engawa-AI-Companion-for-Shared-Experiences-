package dev.muse.plus;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/** Verifies QA-P0-06 emotion preservation and Phase 6 bubble-tone emotion sync. */
public class PortableControllerRecoveryTest {

    @Test public void qaP0_06_resolveRigEmotionPreservesAllExpressionsWithoutIdleCollapse() {
        List<String> mustPreserve = List.of(
                "angry", "pout", "smug", "confused", "excited", "laugh_big",
                "shy", "surprise_mild", "curious", "sad", "tear", "cry", "worry", "happy", "relaxed", "sleep"
        );
        for (String emo : mustPreserve) {
            assertEquals("must not collapse " + emo + " to idle",
                    emo, PortableCharacterController.resolveRigEmotion(emo, emo));
            assertEquals("path-stripped token preserved for " + emo,
                    emo, PortableCharacterController.resolveRigEmotion("expressions/" + emo + ".webp", "idle"));
        }
        assertEquals("unknown falls back to resolved pack style",
                "happy", PortableCharacterController.resolveRigEmotion("unknown_token", "happy"));
        assertEquals("fully unknown falls back safely to idle",
                "idle", PortableCharacterController.resolveRigEmotion("unknown_token", "also_unknown"));
    }

    @Test public void phase6_bubbleToneMapsToMatchingFacialEmotion() {
        assertEquals("surprise", MuseOverlay.bubbleToneEmotion("驚き"));
        assertEquals("smug", MuseOverlay.bubbleToneEmotion("ツッコミ"));
        assertEquals("curious", MuseOverlay.bubbleToneEmotion("予想"));
        assertEquals("relaxed", MuseOverlay.bubbleToneEmotion("思い出"));
        assertEquals("", MuseOverlay.bubbleToneEmotion("返答"));
    }
}
