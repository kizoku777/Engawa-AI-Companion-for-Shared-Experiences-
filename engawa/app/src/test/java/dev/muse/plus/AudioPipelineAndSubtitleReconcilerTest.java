package dev.muse.plus;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Unit tests for Phase 1 (audio/acoustic pipeline fixes) and Phase 4 (subtitle OCR x ASR cross-correction).
 */
public class AudioPipelineAndSubtitleReconcilerTest {

    // ---- Phase 1.1: Separate speech VAD gating from acoustic/SFX gating ----

    @Test public void yamnetPassesNonSpeechSfxAndMusicWhileSkippingSilence() {
        var silence = new SoundWindow.Cue("", false, false, -72.0);
        var sfx = new SoundWindow.Cue("音量急増（効果音等の可能性）", true, true, -24.0);
        var bgm = new SoundWindow.Cue("再生音あり", true, false, -38.0);

        assertFalse("true silence stays gated off for power savings", PlaybackService.acousticActive(silence, false));
        assertTrue("non-speech SFX passes to YAMNet even when VAD speech=false", PlaybackService.acousticActive(sfx, false));
        assertTrue("non-speech BGM/env passes to YAMNet even when VAD speech=false", PlaybackService.acousticActive(bgm, false));
        assertTrue("VAD speech always passes to YAMNet", PlaybackService.acousticActive(silence, true));
    }

    // ---- Phase 1.2: PhraseBuffer 250ms pre-roll & validLength + PlaybackWords exact-length conversion ----

    @Test public void phraseBufferPrepends250msPreRollOnSpeechOnset() {
        PhraseBuffer buf = new PhraseBuffer();
        short[] pre = new short[4000];
        for (int i = 0; i < pre.length; i++) pre[i] = 111;
        short[] speech = new short[4000];
        for (int i = 0; i < speech.length; i++) speech[i] = 555;
        short[] tail = new short[4000];

        assertNull(buf.push(pre, 4000, false, false));      // cached in pre-roll ring
        assertNull(buf.push(speech, 4000, true, false));    // onset prepends 250ms pre-roll
        assertNull(buf.push(tail, 4000, false, false));     // 250ms quiet
        short[] out = buf.push(tail, 4000, false, false);   // 500ms quiet closes phrase
        assertNotNull(out);
        assertEquals(16000, out.length);                    // 250ms pre-roll + 250ms speech + 500ms tail
        assertEquals(111, out[0]);
        assertEquals(111, out[3999]);
        assertEquals(555, out[4000]);
        assertEquals(0, out[8000]);

        buf.reset();
        assertNull(buf.push(speech, 4000, true, false));    // after reset, no stale pre-roll leaks in
        assertNull(buf.push(tail, 4000, false, false));
        short[] out2 = buf.push(tail, 4000, false, false);
        assertNotNull(out2);
        assertEquals(12000, out2.length);
        assertEquals(555, out2[0]);
    }

    @Test public void pcmToUnitFloatUsesExactValidLengthWithoutTrailingSilence() {
        short[] longPcm = new short[128000];
        longPcm[0] = 16384;
        float[] first = PlaybackWords.pcmToUnitFloat(longPcm, longPcm.length);
        assertEquals(128000, first.length);
        assertEquals(0.5f, first[0], 0.0001f);

        // Short phrase after a long phrase must NOT inherit 8s length or trailing silence.
        short[] shortPcm = new short[4000];
        shortPcm[0] = -16384;
        shortPcm[2000] = 9999; // beyond validLength=1500
        float[] second = PlaybackWords.pcmToUnitFloat(shortPcm, 1500);
        assertEquals(1500, second.length);
        assertEquals(-0.5f, second[0], 0.0001f);
        assertEquals(0, PlaybackWords.pcmToUnitFloat(shortPcm, 0).length);
    }

    // ---- Phase 1.3: AudioEvidenceScope prevents cross-app/work/session leakage ----

    @Test public void audioEvidenceScopeIsolatesAppsWorksGenerationsAndInvalidation() {
        AudioEvidenceScope scope = new AudioEvidenceScope();
        long gen1 = scope.bind("com.google.android.youtube", "灯台の物語");
        var conf = AsrConfidenceEstimator.estimate("灯台が見えた",
                new AsrConfidenceEstimator.Signals(true, 0.9, -24.0, 1200, 300, true, false, 0.9));

        assertTrue(scope.recordSpeech("com.google.android.youtube", "灯台の物語", gen1,
                1000, 2200, "灯台が見えた", "とうだいが見えた", conf, true, false));
        assertFalse("rejects foreign app write",
                scope.recordSpeech("com.x.android", "灯台の物語", gen1, 1000, 2200, "leak", "leak", conf, false, false));

        assertEquals("灯台が見えた", scope.latestTextMatching("com.google.android.youtube", "灯台の物語", 5000, 10000));
        assertEquals("", scope.latestTextMatching("com.x.android", "灯台の物語", 5000, 10000));
        assertEquals("", scope.latestTextMatching("com.google.android.youtube", "別作品", 5000, 10000));
        assertEquals("", scope.latestTextMatching("com.google.android.youtube", "灯台の物語", 15000, 10000));

        // Work switch increments generation and wipes previous speech.
        long gen2 = scope.bind("com.google.android.youtube", "次の動画");
        assertTrue(gen2 > gen1);
        assertFalse("rejects stale generation write",
                scope.recordSpeech("com.google.android.youtube", "次の動画", gen1, 3000, 4000, "stale", "stale", conf, false, false));
        assertEquals("", scope.latestTextMatching("com.google.android.youtube", "灯台の物語", 5000, 10000));

        // Invalidate on stop/consent loss clears immediately.
        assertTrue(scope.recordSpeech("com.google.android.youtube", "次の動画", gen2, 3000, 4000, "新しい台詞", "新しい台詞", conf, false, false));
        scope.invalidate();
        assertNull(scope.latestMatching("com.google.android.youtube", "次の動画", 4500, 10000));
    }

    // ---- Phase 1.4: Evidence-based ASR confidence ----

    @Test public void asrConfidenceReturnsUnknownWithoutSignalsAndReflectsQuality() {
        var unk = AsrConfidenceEstimator.estimate("こんにちは", AsrConfidenceEstimator.Signals.unknown());
        assertEquals(AsrConfidenceEstimator.Level.UNKNOWN, unk.level());
        assertFalse(unk.known());
        assertTrue(Double.isNaN(unk.score()));

        var high = AsrConfidenceEstimator.estimate("ボス戦が始まった",
                new AsrConfidenceEstimator.Signals(true, 0.92, -20.0, 1400, 400, true, false, 0.95));
        var lowLag = AsrConfidenceEstimator.estimate("ボス戦が始まった",
                new AsrConfidenceEstimator.Signals(true, 0.45, -48.0, 220, 9200, false, false, Double.NaN));
        var conflict = AsrConfidenceEstimator.estimate("ボス戦が始まった",
                new AsrConfidenceEstimator.Signals(true, 0.92, -20.0, 1400, 400, false, true, 0.05));

        assertEquals(AsrConfidenceEstimator.Level.HIGH, high.level());
        assertTrue(high.score() > lowLag.score());
        assertTrue("subtitle conflict caps confidence conservatively", conflict.score() <= 0.38);
        assertEquals(AsrConfidenceEstimator.Level.LOW, conflict.level());
    }

    // ---- Phase 4: Subtitle OCR x ASR Cross-Correction ----

    @Test public void reconcilerCorroboratesJapaneseOrthographyAndPreservesRaw() {
        var rec = new SubtitleAsrReconciler();
        rec.recordSubtitle("com.google.android.youtube", "旅記録", 10_000L, "「ＮＨＫの灯台」が見えた", 0.92);
        var out = rec.reconcileAsr("com.google.android.youtube", "旅記録", 9_200L, 11_000L, "NHKのとうだいが見えた");

        assertEquals(SubtitleAsrReconciler.Outcome.CORROBORATED, out.outcome());
        assertFalse(out.conflict());
        assertEquals("「ＮＨＫの灯台」が見えた", out.chosenText());
        assertEquals("NHKのとうだいが見えた", out.rawAsr());
        assertTrue(out.candidates().contains("NHKのとうだいが見えた"));
        assertTrue(out.candidates().contains("「ＮＨＫの灯台」が見えた"));
    }

    @Test public void reconcilerRefinesProperNounFromGlossaryWhileRetainingRaw() {
        var rec = new SubtitleAsrReconciler();
        rec.recordGlossaryTerms("com.google.android.youtube", "実況シリーズ", List.of("ヴァルキリー", "Engawa"));
        var out = rec.reconcileAsr("com.google.android.youtube", "実況シリーズ", 5_000L, 6_200L, "う゛ぁるきりーとｅｎｇａｗａを見た");

        // Test exact kana/width/case proper-noun refinement without claiming a kanji-reading dictionary.
        var rec2 = new SubtitleAsrReconciler();
        rec2.recordGlossaryTerms("com.google.android.youtube", "実況シリーズ", List.of("ユウキ", "Engawa"));
        var out2 = rec2.reconcileAsr("com.google.android.youtube", "実況シリーズ", 5_000L, 6_200L, "ゆうきとｅｎｇａｗａを見たよ");

        assertEquals(SubtitleAsrReconciler.Outcome.PROPER_NOUN_REFINED, out2.outcome());
        assertEquals("ユウキとEngawaを見たよ", out2.chosenText());
        assertEquals("ゆうきとｅｎｇａｗａを見たよ", out2.rawAsr());
        assertEquals(2, out2.candidates().size());

        // Without a reading dictionary, unrelated kanji reading does not fabricate a false substitution.
        assertEquals("う゛ぁるきりーとｅｎｇａｗａを見た", out.rawAsr());
    }

    @Test public void reconcilerDetectsConflictWithoutOverwritingAndRespectsWindowAndScope() {
        var rec = new SubtitleAsrReconciler();
        rec.recordSubtitle("com.google.android.youtube", "アニメA", 10_000L, "全く別の字幕テキストを表示中", 0.90);
        var conflict = rec.reconcileAsr("com.google.android.youtube", "アニメA", 9_500L, 11_000L, "今日はカレーを食べたいな");
        assertEquals(SubtitleAsrReconciler.Outcome.CONFLICT, conflict.outcome());
        assertTrue(conflict.conflict());
        assertEquals("今日はカレーを食べたいな", conflict.chosenText());
        assertEquals("全く別の字幕テキストを表示中", conflict.rawSubtitle());
        assertTrue(conflict.candidates().size() >= 2);

        // Outside temporal window -> ASR_ONLY (no false alignment).
        var outside = rec.reconcileAsr("com.google.android.youtube", "アニメA", 15_000L, 16_000L, "次のセリフです");
        assertEquals(SubtitleAsrReconciler.Outcome.ASR_ONLY, outside.outcome());

        // Switching app clears prior subtitles and glossary.
        var foreign = rec.reconcileAsr("com.x.android", "アニメA", 9_500L, 11_000L, "今日はカレーを食べたいな");
        assertEquals(SubtitleAsrReconciler.Outcome.ASR_ONLY, foreign.outcome());
    }

    @Test public void reconcilerDropsConfidentialText() {
        var rec = new SubtitleAsrReconciler();
        rec.recordSubtitle("com.android.chrome", "login", 1_000L, "認証コード 123456 を入力してください", 0.95);
        var out = rec.reconcileAsr("com.android.chrome", "login", 900L, 1_500L, "認証コード 123456");
        assertEquals("", out.chosenText());
        assertTrue(out.candidates().isEmpty());
    }
}
