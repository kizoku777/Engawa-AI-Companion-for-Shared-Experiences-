package dev.muse.plus;

import dev.engawa.anim.CanvasAdapter;
import dev.engawa.anim.CharacterPack;
import dev.engawa.anim.CharacterPackLoader;
import dev.engawa.anim.CharacterPackSource;
import dev.engawa.anim.CharacterRigState;
import dev.engawa.anim.PortableActionResolver;
import dev.engawa.anim.Stage4CharacterRenderer;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 1.4 / Phase 2 deterministic three-arm comparison & acceptance suite:
 * - Arm A: Legacy WebP track (MascotTrack + 38/84/160 ms cadence + blind 140 ms cross-fade + raw unaligned coords)
 * - Arm B: Existing Stage4 debug mesh backend (Stage4CharacterRenderer + CharacterRigState on bundled "itako" pack)
 * - Arm C: Experimental ExternalAnimationPipeline (30 fps cadence + Make Desktop Pet anchor alignment +
 *          silhouette-aware selective cross-fade + 2.8 s decoupled dwell + state-lazy bounded prefetch)
 *
 * Uses identical frozen 30-second event trace across all three arms and writes raw measured JSON evidence to
 * research/external-animation-pipeline/artifacts/three_arm_benchmark.json.
 */
public class ExternalAnimationPipelineComparisonTest {

    private static final float DISPLAY_SCALE_FROM_1024 = 336f / 1024f; // 112dp @ 3x density

    private static Path repoRoot() {
        return EvalLineEndingsTest.engawaDir().getParent();
    }

    private static Path assetsRoot() {
        return EvalLineEndingsTest.engawaDir().resolve("app/src/main/assets");
    }

    private static String readUtf8(Path p) throws IOException {
        return new String(Files.readAllBytes(p), StandardCharsets.UTF_8);
    }

    private static MascotTrack loadRealTrack() throws Exception {
        Path engawa = assetsRoot().resolve("engawa");
        JSONObject base = new JSONObject(readUtf8(engawa.resolve("manifest-light.json")))
                .getJSONObject("sourceManifest").getJSONObject("animations");
        MascotTrack track = new MascotTrack(base);
        JSONObject exp = new JSONObject(readUtf8(engawa.resolve("expansion/manifest-expansion.json")));
        track.expansion = new Expansion(exp);
        return track;
    }

    private static ExternalAnimationPipeline loadRealPipeline() throws Exception {
        Path corrFile = assetsRoot().resolve(ExternalAnimationPipeline.CORRECTIONS_ASSET);
        return ExternalAnimationPipeline.parseJson(readUtf8(corrFile));
    }

    private static Map<String, double[]> loadRawDriftMap() throws Exception {
        Path csv = repoRoot().resolve("research/external-animation-pipeline/artifacts/asset_drift_metrics.csv");
        Map<String, double[]> out = new HashMap<>();
        if (!Files.isRegularFile(csv)) return out;
        List<String> lines = Files.readAllLines(csv, StandardCharsets.UTF_8);
        for (int i = 1; i < lines.size(); i++) {
            String[] cols = lines.get(i).split(",", -1);
            if (cols.length < 9) continue;
            // key,category,safeToCorrect,iouToIdle,rawDxSrc,rawDySrc,rawDxDisplayPx,rawDyDisplayPx,...
            double dxSrc512 = Double.parseDouble(cols[4]);
            double dySrc512 = Double.parseDouble(cols[5]);
            double iou = Double.parseDouble(cols[3]);
            out.put(cols[0], new double[]{dxSrc512 * 2.0, dySrc512 * 2.0, iou}); // convert 512 -> 1024 space
        }
        return out;
    }

    @Test public void releaseBuildRejectsExperimentalFlagAndDebugOffMatchesLegacy() throws Exception {
        assertFalse("release must fail closed even when pref=true",
                CharacterAnimationFlags.resolveExternalPipeline(false, true));
        assertFalse("debug with pref=false stays LEGACY",
                CharacterAnimationFlags.resolveExternalPipeline(true, false));
        assertTrue("debug with pref=true enables Arm C",
                CharacterAnimationFlags.resolveExternalPipeline(true, true));

        // Deterministic replay with debug OFF: MascotTrack sequence outputs remain untouched legacy.
        MascotTrack legacyA = loadRealTrack();
        MascotTrack legacyB = loadRealTrack();
        long[] times = {0, 100, 350, 700, 1200, 2000, 3200};
        legacyA.perform("surprise", 100, 0.9f);
        legacyB.perform("surprise", 100, 0.9f);
        for (long t : times) {
            var fa = legacyA.choose(t, "idle", "idle", t, false, false, "");
            var fb = legacyB.choose(t, "idle", "idle", t, false, false, "");
            assertEquals(fa.path(), fb.path());
            assertEquals(fa.action(), fb.action());
        }
    }

    @Test public void all53UniqueSemanticIdsResolveIncludingDuplicateSad() throws Exception {
        MascotTrack track = loadRealTrack();
        ExternalAnimationPipeline pipe = loadRealPipeline();
        assertEquals(53, AutonomyPersona.ALL_ANIMATIONS.size());

        int resolved = 0;
        for (String id : AutonomyPersona.ALL_ANIMATIONS) {
            track.clear();
            assertTrue("ID must resolve in MascotTrack: " + id, track.perform(id, 1000L, 0.8f));
            var frame = track.choose(1050L, "idle", "idle", 0L, false, false, "");
            assertNotNull("frame path must be non-null for " + id, frame.path());
            assertFalse("frame path must be non-empty for " + id, frame.path().isEmpty());
            List<String> prefetched = pipe.prefetchKeysForAction(track, id);
            assertFalse("state-lazy prefetch must resolve keys for " + id, prefetched.isEmpty());
            assertTrue("prefetch must stay bounded <= " + ExternalAnimationPipeline.MAX_PREFETCH_FRAMES,
                    prefetched.size() <= ExternalAnimationPipeline.MAX_PREFETCH_FRAMES);
            resolved++;
        }
        assertEquals(53, resolved);

        // Verify duplicate "sad" mapping resolves cleanly to expansion clip (5 phases, 3700ms) while base fallback exists.
        assertTrue(track.sequences.containsKey("sad"));
        assertTrue(track.expansion.clips.containsKey("extra/sad"));
        track.clear();
        assertTrue(track.perform("sad", 5000L, 0.85f));
        assertEquals("extra/sad", track.choose(5100L, "idle", "idle", 0L, false, false, "").action());
        assertEquals(3700, track.expansion.clips.get("extra/sad").duration());

        // Verify airborne jumps keep dy1024 == 0 (never grounded!) and unestimable laugh_hard stays identity.
        assertEquals(0f, pipe.correctionFor("poses/win_jump").dy1024(), 0.001f);
        assertEquals(0f, pipe.correctionFor("poses/surprise_jump").dy1024(), 0.001f);
        assertTrue("unestimable laugh_hard remains identity",
                pipe.correctionFor("expansion/poses/laugh_hard").isIdentity());
        assertTrue("grounded poses have active horizontal corrections",
                pipe.correctionCount() >= 60);

        // Verify background pixel hygiene zeroes transparent RGB residue and defringes white edge halos.
        int[] px = new int[]{0x00FF8844, 0x80FFFFFF, 0xFF334455};
        ExternalAnimationPipeline.cleanDecodedPixels(px);
        assertEquals("transparent RGB residue zeroed", 0, px[0]);
        assertNotEquals("white halo pixel defringed", 0x80FFFFFF, px[1]);
        assertEquals("opaque interior pixel preserved", 0xFF334455, px[2]);
    }

    @Test public void threeArmDeterministicTraceComparisonWritesBenchmarkJson() throws Exception {
        MascotTrack trackA = loadRealTrack();
        MascotTrack trackC = loadRealTrack();
        ExternalAnimationPipeline pipeC = loadRealPipeline();
        Map<String, double[]> rawDrift = loadRawDriftMap();

        // Load real Stage 4 bundled "itako" pack for Arm B
        Path packRoot = assetsRoot().resolve("characters/itako");
        CharacterPackSource fsSource = rel -> Files.readAllBytes(packRoot.resolve(rel));
        CharacterPack itakoPack = CharacterPackLoader.load(fsSource, "itako");
        Stage4CharacterRenderer stage4 = new Stage4CharacterRenderer(itakoPack);
        stage4.setUseBitmapMesh(true);
        CharacterRigState rigB = new CharacterRigState();
        rigB.setStage4Mode(true);
        rigB.applyPackSpringConfig(itakoPack.rig.springs);
        RecordingCanvas canvasB = new RecordingCanvas();

        // Shared deterministic 30-second event schedule:
        // [0..10000ms]: Idle 10s with noisy ambient mood jitter every 500ms + natural blinks at 3100, 6400, 9300ms
        // [10000..20000ms]: 3 triggered semantic reactions: surprise@10000, victory_double_jump@13500, moved@17000
        // [20000..25000ms]: Speaking + lip-sync toggling talk_small / talk_large every 120ms
        // [25000..30000ms]: Thermal LIGHT@25000, MODERATE@27000, screen-off@29000
        String[] noisyIdleCycle = {"idle", "curious", "think", "relaxed"};

        // --- Arm A simulation (Legacy WebP: 38/84/160ms caps, blind 140ms crossfade, no dwell, no anchor alignment) ---
        List<Integer> intervalsA = new ArrayList<>();
        int idleSwitchesA = 0, totalSwitchesA = 0, ghostCrossfadesA = 0, lipSyncFramesA = 0;
        double maxGroundedDriftDispA = 0.0;
        Set<String> cacheA = new HashSet<>(Set.of("expressions/idle", "expressions/blink", "expressions/talk_small", "expressions/talk_large"));
        int cacheHitsA = 0, cacheMissesA = 0;
        String lastFaceA = "idle", lastSpriteA = "";
        long stateChangedA = 0L;
        long tA = 0L;
        long cpuNanosA = 0L;
        boolean trig1A = false, trig2A = false, trig3A = false;
        while (tA < 30_000L) {
            long ns0 = System.nanoTime();
            boolean interactive = tA < 29_000L;
            if (!interactive) break;
            if (tA >= 10_000L && !trig1A) { trackA.perform("surprise", tA, 0.9f); stateChangedA = tA; trig1A = true; }
            if (tA >= 13_500L && !trig2A) { trackA.perform("victory_double_jump", tA, 0.95f); stateChangedA = tA; trig2A = true; }
            if (tA >= 17_000L && !trig3A) { trackA.perform("moved", tA, 0.85f); stateChangedA = tA; trig3A = true; }

            boolean speaking = tA >= 20_000L && tA < 25_000L;
            String mouth = speaking ? (((tA - 20_000L) / 120L) % 2 == 0 ? "talk_small" : "talk_large") : "";
            boolean blink = !speaking && ((tA >= 3100 && tA < 3230) || (tA >= 6400 && tA < 6530) || (tA >= 9300 && tA < 9430));
            String desiredFace = tA < 10_000L ? noisyIdleCycle[(int) ((tA / 500L) % noisyIdleCycle.length)]
                    : speaking ? "happy" : "idle";
            if (!desiredFace.equals(lastFaceA)) {
                if (tA < 10_000L) idleSwitchesA++;
                totalSwitchesA++;
                lastFaceA = desiredFace;
                stateChangedA = tA;
            }
            var frame = trackA.choose(tA, desiredFace, "idle", tA, false, speaking, mouth);
            String key = blink && frame.action().isEmpty() ? "expressions/blink" : frame.path();
            if (speaking && (key.equals("expressions/talk_small") || key.equals("expressions/talk_large"))) lipSyncFramesA++;
            if (cacheA.contains(key)) cacheHitsA++;
            else { cacheMissesA++; cacheA.add(key); }

            // Legacy blind 140ms crossfade check
            String prev = trackA.previousPath(tA);
            float blend = trackA.transitionBlend(tA);
            if (!key.equals(lastSpriteA)) {
                if (!prev.isEmpty() && !prev.equals(key) && blend < 0.999f) {
                    if (pipeC.isDissimilarPose(prev) || pipeC.isDissimilarPose(key)) ghostCrossfadesA++;
                }
                lastSpriteA = key;
            }
            // Grounded drift (exclude airborne jumps)
            double[] d = rawDrift.get(key);
            if (d != null && !key.contains("jump")) {
                double disp = Math.hypot(d[0], d[1]) * DISPLAY_SCALE_FROM_1024;
                if (disp > maxGroundedDriftDispA) maxGroundedDriftDispA = disp;
            }
            boolean active = !frame.action().isEmpty();
            int activeCap = tA >= 27_000L ? 100 : tA >= 25_000L ? 66 : 38;
            int idleCap = tA >= 27_000L ? 200 : tA >= 25_000L ? 132 : 84;
            int idleStaticCap = tA >= 27_000L ? 333 : tA >= 25_000L ? 250 : 160;
            int step = active ? activeCap : (tA - stateChangedA >= 10_000L ? idleStaticCap : idleCap);
            intervalsA.add(step);
            cpuNanosA += (System.nanoTime() - ns0);
            tA += step;
        }

        // --- Arm B simulation (Existing Stage 4 mesh backend on bundled "itako" pack) ---
        List<Integer> intervalsB = new ArrayList<>();
        int idleSwitchesB = 0, totalSwitchesB = 0, inversionsB = 0, lipSyncFramesB = 0;
        double maxFootDriftPxB = 0.0, minAreaRatioB = Double.MAX_VALUE, maxAreaRatioB = 0.0;
        long totalTrianglesB = 0;
        String lastFaceB = "idle";
        long tB = 0L;
        long cpuNanosB = 0L;
        boolean trig1B = false, trig2B = false, trig3B = false;
        while (tB < 30_000L) {
            long ns0 = System.nanoTime();
            boolean interactive = tB < 29_000L;
            if (!interactive) break;
            if (tB >= 10_000L && !trig1B) { PortableActionResolver.apply(itakoPack, rigB, "surprise", 0, true); trig1B = true; }
            if (tB >= 13_500L && !trig2B) { PortableActionResolver.apply(itakoPack, rigB, "victory_double_jump", 0, true); trig2B = true; }
            if (tB >= 17_000L && !trig3B) { PortableActionResolver.apply(itakoPack, rigB, "moved", 0, true); trig3B = true; }

            boolean speaking = tB >= 20_000L && tB < 25_000L;
            String mouth = speaking ? (((tB - 20_000L) / 120L) % 2 == 0 ? "talk_small" : "talk_large") : "";
            String desiredFace = tB < 10_000L ? noisyIdleCycle[(int) ((tB / 500L) % noisyIdleCycle.length)]
                    : speaking ? "happy" : "idle";
            if (!desiredFace.equals(lastFaceB)) {
                rigB.setEmotion(desiredFace, 0.8);
                if (tB < 10_000L) idleSwitchesB++;
                totalSwitchesB++;
                lastFaceB = desiredFace;
            }
            rigB.talkManaged = true;
            rigB.setTalkLevel(speaking ? ("talk_large".equals(mouth) ? 0.9 : 0.55) : 0.0);
            int step = tB >= 27_000L ? 66 : tB >= 25_000L ? 33 : 33; // 30fps default / 15fps moderate thermal
            rigB.step(step / 1000.0);
            stage4.render(canvasB, rigB, desiredFace, 336f, 336f);
            Stage4CharacterRenderer.Telemetry tel = stage4.telemetry();
            if (speaking && tel.mouthDraws > 0) lipSyncFramesB++;
            inversionsB += tel.inversions;
            totalTrianglesB += tel.triangleDrawCalls;
            maxFootDriftPxB = Math.max(maxFootDriftPxB, tel.maxFootDriftPx);
            if (tel.minAreaRatio > 0) minAreaRatioB = Math.min(minAreaRatioB, tel.minAreaRatio);
            maxAreaRatioB = Math.max(maxAreaRatioB, tel.maxAreaRatio);
            intervalsB.add(step);
            cpuNanosB += (System.nanoTime() - ns0);
            tB += step;
        }

        // --- Arm C simulation (ExternalAnimationPipeline + aligned WebP + selective crossfade + 2.8s dwell + prefetch) ---
        List<Integer> intervalsC = new ArrayList<>();
        int idleSwitchesC = 0, totalSwitchesC = 0, ghostCrossfadesC = 0, lipSyncFramesC = 0;
        double maxGroundedDriftDispC = 0.0;
        Set<String> cacheC = new HashSet<>(Set.of("expressions/idle", "expressions/blink", "expressions/talk_small", "expressions/talk_large"));
        String lastFaceC = "idle";
        long tC = 0L;
        long cpuNanosC = 0L;
        boolean trig1C = false, trig2C = false, trig3C = false;
        while (tC < 30_000L) {
            long ns0 = System.nanoTime();
            boolean interactive = tC < 29_000L;
            if (!interactive) break;
            if (tC >= 10_000L && !trig1C) { trackC.perform("surprise", tC, 0.9f); trig1C = true; }
            if (tC >= 13_500L && !trig2C) { trackC.perform("victory_double_jump", tC, 0.95f); trig2C = true; }
            if (tC >= 17_000L && !trig3C) { trackC.perform("moved", tC, 0.85f); trig3C = true; }

            boolean speaking = tC >= 20_000L && tC < 25_000L;
            String mouth = speaking ? (((tC - 20_000L) / 120L) % 2 == 0 ? "talk_small" : "talk_large") : "";
            boolean blink = !speaking && ((tC >= 3100 && tC < 3230) || (tC >= 6400 && tC < 6530) || (tC >= 9300 && tC < 9430));
            String desiredFace = tC < 10_000L ? noisyIdleCycle[(int) ((tC / 500L) % noisyIdleCycle.length)]
                    : speaking ? "happy" : "idle";
            String resolvedFace = pipeC.resolveExpression(tC, desiredFace, speaking, false);
            if (!resolvedFace.equals(lastFaceC)) {
                if (tC < 10_000L) idleSwitchesC++;
                totalSwitchesC++;
                lastFaceC = resolvedFace;
            }
            var frame = trackC.choose(tC, resolvedFace, "idle", tC, false, speaking, mouth);
            if (!frame.action().isEmpty()) {
                for (String pk : pipeC.prefetchKeysForAction(trackC, frame.action())) {
                    cacheC.add(pk); // async prefetch warms upcoming clip frames before draw
                }
            }
            String key = blink && frame.action().isEmpty() ? "expressions/blink" : frame.path();
            if (speaking && (key.equals("expressions/talk_small") || key.equals("expressions/talk_large"))) lipSyncFramesC++;
            if (cacheC.contains(key)) pipeC.noteCacheHit();
            else { pipeC.noteCacheMiss(); cacheC.add(key); }

            var plan = pipeC.observeSpriteAndPlan(key, tC);
            if (plan.mode() == ExternalAnimationPipeline.BlendMode.SMOOTH_CROSSFADE
                    && (pipeC.isDissimilarPose(pipeC.previousSpriteKey()) || pipeC.isDissimilarPose(key))) {
                ghostCrossfadesC++;
            }
            double[] d = rawDrift.get(key);
            if (d != null && !key.contains("jump")) {
                var corr = pipeC.correctionFor(key);
                double resDx = d[0] + corr.dx1024();
                double resDy = d[1] + corr.dy1024();
                double disp = Math.hypot(resDx, resDy) * DISPLAY_SCALE_FROM_1024;
                if (disp > maxGroundedDriftDispC) maxGroundedDriftDispC = disp;
            }
            pipeC.noteFrameRendered();

            boolean active = !frame.action().isEmpty();
            int activeCap = tC >= 27_000L ? 100 : tC >= 25_000L ? 66 : 38;
            int step = ExternalAnimationPipeline.nextFrameIntervalMs(activeCap, 84, 160, active, false, true);
            intervalsC.add(step);
            cpuNanosC += (System.nanoTime() - ns0);
            tC += step;
        }

        var telC = pipeC.telemetry();

        // Acceptance assertions on identical trace:
        assertTrue("Arm C reduces idle unintended switches dramatically vs Arm A (" + idleSwitchesC + " vs " + idleSwitchesA + ")",
                idleSwitchesC <= 3 && idleSwitchesC < idleSwitchesA / 4);
        assertEquals("Arm C prevents 100% of dissimilar-pose ghost cross-fades", 0, ghostCrossfadesC);
        assertTrue("Arm A had real ghost-risk cross-fades on the trace", ghostCrossfadesA > 0);
        assertTrue("Arm C grounded anchor drift <= 1.0 display px (was " + maxGroundedDriftDispC + ")",
                maxGroundedDriftDispC <= 1.0);
        if (!rawDrift.isEmpty()) {
            assertTrue("Arm A grounded anchor drift exceeded 20 display px (was " + maxGroundedDriftDispA + ")",
                    maxGroundedDriftDispA >= 20.0);
        }
        assertEquals("Arm C P50 interval hits 30fps (33ms)", 33, percentile(intervalsC, 0.50));
        assertTrue("Arm C preserves crisp lip-sync frames", lipSyncFramesC >= 100);
        assertEquals("Arm B Stage4 stays zero triangle inversions", 0, inversionsB);
        assertEquals("Arm B Stage4 keeps zero foot drift", 0.0, maxFootDriftPxB, 1e-6);

        // Export raw JSON benchmark evidence for REPORT.md
        JSONObject out = new JSONObject();
        out.put("method", "deterministic_jvm_trace_replay_with_real_assets");
        out.put("deviceTested", false);
        out.put("deviceNote", "No physical Android device connected via adb; 30-min real-device PSS/battery/thermal metrics are UNTESTED.");
        out.put("traceDurationMs", 30_000);
        out.put("displayBadgePx", 336);

        out.put("armA_legacyWebp", new JSONObject()
                .put("frames", intervalsA.size())
                .put("intervalMsP50", percentile(intervalsA, 0.50))
                .put("intervalMsP95", percentile(intervalsA, 0.95))
                .put("intervalMsP99", percentile(intervalsA, 0.99))
                .put("idle10sUnintendedSwitches", idleSwitchesA)
                .put("totalExpressionSwitches", totalSwitchesA)
                .put("ghostCrossfadeTransitions", ghostCrossfadesA)
                .put("maxGroundedAnchorDriftDisplayPx", round2(maxGroundedDriftDispA))
                .put("cacheHits", cacheHitsA)
                .put("cacheMisses", cacheMissesA)
                .put("lipSyncFrames", lipSyncFramesA)
                .put("avgCpuStepUs", round2((cpuNanosA / 1000.0) / Math.max(1, intervalsA.size()))));

        out.put("armB_stage4Mesh", new JSONObject()
                .put("frames", intervalsB.size())
                .put("intervalMsP50", percentile(intervalsB, 0.50))
                .put("intervalMsP95", percentile(intervalsB, 0.95))
                .put("intervalMsP99", percentile(intervalsB, 0.99))
                .put("idle10sUnintendedSwitches", idleSwitchesB)
                .put("totalExpressionSwitches", totalSwitchesB)
                .put("triangleInversions", inversionsB)
                .put("totalTriangleDrawCalls", totalTrianglesB)
                .put("maxFootDriftDisplayPx", round2(maxFootDriftPxB))
                .put("minAreaRatio", round3(minAreaRatioB))
                .put("maxAreaRatio", round3(maxAreaRatioB))
                .put("lipSyncFrames", lipSyncFramesB)
                .put("avgCpuStepUs", round2((cpuNanosB / 1000.0) / Math.max(1, intervalsB.size()))));

        out.put("armC_externalPipelineWebp", new JSONObject()
                .put("frames", intervalsC.size())
                .put("intervalMsP50", percentile(intervalsC, 0.50))
                .put("intervalMsP95", percentile(intervalsC, 0.95))
                .put("intervalMsP99", percentile(intervalsC, 0.99))
                .put("idle10sUnintendedSwitches", idleSwitchesC)
                .put("suppressedRapidSwitches", telC.suppressedRapidSwitches())
                .put("totalExpressionSwitches", totalSwitchesC)
                .put("smoothCrossfades", telC.smoothCrossfades())
                .put("ghostPreventedHandoffs", telC.ghostPreventedHandoffs())
                .put("ghostCrossfadeTransitions", ghostCrossfadesC)
                .put("maxGroundedAnchorDriftDisplayPx", round2(maxGroundedDriftDispC))
                .put("cacheHits", telC.cacheHits())
                .put("cacheMisses", telC.cacheMisses())
                .put("prefetchEnqueued", telC.prefetchEnqueued())
                .put("lipSyncFrames", lipSyncFramesC)
                .put("avgCpuStepUs", round2((cpuNanosC / 1000.0) / Math.max(1, intervalsC.size()))));

        Path dest = repoRoot().resolve("research/external-animation-pipeline/artifacts/three_arm_benchmark.json");
        if (!Files.isDirectory(dest.getParent())) {
            dest = EvalLineEndingsTest.engawaDir().resolve("app/build/reports/external-animation-pipeline/three_arm_benchmark.json");
        }
        Files.createDirectories(dest.getParent());
        Files.write(dest, (out.toString(2) + "\n").getBytes(StandardCharsets.UTF_8));
    }

    private static int percentile(List<Integer> values, double p) {
        if (values.isEmpty()) return 0;
        List<Integer> sorted = new ArrayList<>(values);
        Collections.sort(sorted);
        int idx = Math.min(sorted.size() - 1, Math.max(0, (int) Math.ceil(sorted.size() * p) - 1));
        return sorted.get(idx);
    }

    private static double round2(double v) { return Math.rint(v * 100.0) / 100.0; }
    private static double round3(double v) { return Math.rint(v * 1000.0) / 1000.0; }

    /** Lightweight headless CanvasAdapter for Arm B Stage4 benchmarking on JVM. */
    private static final class RecordingCanvas implements CanvasAdapter {
        int calls;
        @Override public void save() { calls++; }
        @Override public void restore() { calls++; }
        @Override public void translate(float dx, float dy) { calls++; }
        @Override public void rotate(float degrees) { calls++; }
        @Override public void scale(float sx, float sy) { calls++; }
        @Override public void drawBitmapRegion(String assetKey, float srcX, float srcY, float srcW, float srcH,
                                               float dstX, float dstY, float dstW, float dstH) { calls++; }
        @Override public void fillOval(float cx, float cy, float rx, float ry, int argb) { calls++; }
        @Override public void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1,
                                         float width, int argb) { calls++; }
    }
}
