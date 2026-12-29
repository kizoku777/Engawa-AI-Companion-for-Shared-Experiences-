package dev.muse.plus;

import org.junit.Test;
import static org.junit.Assert.*;

public class MultiCharacterPrototypeWiringTest {
    @Test public void bothBuildsHonorMultiCharacterPreference() {
        assertTrue(MultiCharacterFlags.resolve(false, true));
        assertFalse(MultiCharacterFlags.resolve(true, false));
        assertTrue(MultiCharacterFlags.resolve(true, true));
        assertEquals("multiCharacterDialoguePrototype", MultiCharacterFlags.PREF_ENABLED);
    }
    @Test public void factoryReturnsNullWhenDisabledWithoutTouchingLegacyPath() {
        assertNull(AutonomyHost.multiCharacterPrototype(null, null));
    }
}
