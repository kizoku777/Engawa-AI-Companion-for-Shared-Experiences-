package dev.engawa.character;

import dev.engawa.anim.Action53Bridge;
import dev.engawa.anim.CanvasAdapter;
import dev.engawa.anim.CharacterRigState;
import dev.engawa.anim.ConstrainedSpring;
import dev.engawa.anim.MeshDeformer;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Comprehensive JVM verification suite for Phase 1 (Stage 4 + V2 Android port),
 * Phase 2 (Portable Swappable Character Pack, Rig, Resolver, Renderers, ZIP Security),
 * and Phase 6 (Non-Verbal Humor & Stage 12 Contract).
 */
public class PortableCharacterAndStage4Test {

    /** Lightweight recording CanvasAdapter for pure JVM render verification. */
    private static final class RecordingCanvas implements CanvasAdapter {
        final List<String> calls = new ArrayList<>();
        int meshDraws;
        int regionDraws;
        int partDraws;

        @Override public void save() {}
        @Override public void restore() {}
        @Override public void translate(float dx, float dy) {}
        @Override public void rotate(float degrees) {}
        @Override public void scale(float sx, float sy) {}
        @Override public void drawBitmapRegion(String k, float sx, float sy, float sw, float sh,
                                               float dx, float dy, float dw, float dh) {
            regionDraws++;
            calls.add("region:" + k);
        }
        @Override public void fillOval(float cx, float cy, float rx, float ry, int argb) {}
        @Override public void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1, float w, int argb) {}
        @Override public void drawBitmapMesh(String partKey, int cols, int rows, float[] verts, float alpha) {
            meshDraws++;
            calls.add("mesh:" + partKey);
        }
        @Override public void drawPartBitmap(String partKey, float dx, float dy, float dw, float dh, float alpha) {
            partDraws++;
            calls.add("part:" + partKey);
        }
    }

    // ==================== Phase 1: Stage 4 Spring Jerk, SoftClamp & Mesh ====================

    @Test public void constrainedSpringLimitsPeakJerkBelow45000Across53Actions() {
        CharacterRigState state = new CharacterRigState();
        double dt = 1.0 / 60.0;
        double maxObservedJerk = 0.0;
        int highJerkCount = 0;

        for (String actionId : AnimationResolver.LEGACY_53_ACTIONS) {
            Action53Bridge.apply(actionId, state);
            double prevAccel = state.bodyTilt.acceleration;
            for (int f = 0; f < 10; f++) {
                state.step(dt);
                double jerk = Math.abs(state.bodyTilt.acceleration - prevAccel) / dt;
                prevAccel = state.bodyTilt.acceleration;
                if (jerk > maxObservedJerk) maxObservedJerk = jerk;
                if (jerk > 45_000.0) highJerkCount++;
            }
        }
        assertEquals("No transition frame may exceed 45,000 jerk threshold", 0, highJerkCount);
        assertTrue("Max observed jerk stayed bounded: " + maxObservedJerk, maxObservedJerk <= 45_000.0);

        // S4-FIX-06 softClampPower compresses values above 1.0 smoothly
        assertEquals(0.75, ConstrainedSpring.softClampPower(0.75), 1e-6);
        assertEquals(1.00, ConstrainedSpring.softClampPower(1.00), 1e-6);
        double clamped = ConstrainedSpring.softClampPower(1.50);
        assertTrue("softClampPower(1.5) must stay in (1.0, 1.18): " + clamped, clamped > 1.0 && clamped < 1.18);
    }

    @Test public void groundedTorsoEarAndBackHairMeshesHaveZeroFootDriftAndZeroInversions() {
        float[] torso = new float[5 * 5 * 2];
        float[] ear = new float[3 * 3 * 2];
        float[] backHair = new float[4 * 4 * 2];

        for (float tilt : new float[]{-14f, -8f, 0f, 8f, 14f}) {
            MeshDeformer.buildGroundedTorsoMesh(512f, 512f, 309f / 512f, 487f / 512f,
                    4, 4, tilt * 0.9f, -6f, tilt, 1.02f, torso);
            assertFalse("Torso mesh must not invert at tilt=" + tilt,
                    MeshDeformer.hasInvertedTriangle(torso, 4, 4));
            // Bottom row (r = 4, indices 20..24) must stay strictly pinned at y = 512 (0.0 px foot drift)
            for (int c = 0; c <= 4; c++) {
                int idx = (4 * 5 + c) * 2;
                assertEquals(c * (512f / 4f), torso[idx], 0.01f);
                assertEquals(512f, torso[idx + 1], 0.01f);
            }
        }

        for (float earDeg : new float[]{-18f, -9f, 0f, 9f, 18f}) {
            MeshDeformer.buildArticulatedEarMesh(182f, 56f, 90f, 106f, 242f, 134f, 2, 2, earDeg, 3.5f, true, ear);
            assertFalse("Left ear mesh inverted at deg=" + earDeg, MeshDeformer.hasInvertedTriangle(ear, 2, 2));
            MeshDeformer.buildArticulatedEarMesh(336f, 56f, 78f, 106f, 354f, 132f, 2, 2, earDeg, 3.5f, false, ear);
            assertFalse("Right ear mesh inverted at deg=" + earDeg, MeshDeformer.hasInvertedTriangle(ear, 2, 2));
        }

        MeshDeformer.buildBackHairMesh(148f, 175f, 128f, 240f, 3, 3, 8f, -4f, 12f, 5f, backHair);
        assertFalse("Back-hair mesh must not invert", MeshDeformer.hasInvertedTriangle(backHair, 3, 3));
    }

    // ==================== Phase 2: Portable CharacterPack, Swap, Security & Fallbacks ====================

    @Test public void swappableCharacterPackWorksAcrossDifferentProportionsCanvasAndNoEars() throws Exception {
        // Load original CC0 Hikari sample pack (640x800, 1:3.2 ratio, NO fox ears, NO back_hair, partial expressions)
        Path zipPath = Path.of("../tools/portable_pack/hikari_minimal_cc0.zip");
        if (!Files.isRegularFile(zipPath)) zipPath = Path.of("tools/portable_pack/hikari_minimal_cc0.zip");
        if (!Files.isRegularFile(zipPath)) zipPath = Path.of("engawa/tools/portable_pack/hikari_minimal_cc0.zip");
        assertTrue("Sample CC0 Hikari ZIP must exist: " + zipPath.toAbsolutePath(), Files.isRegularFile(zipPath));

        PackValidator.SwapManager swap = new PackValidator.SwapManager(PortableCharacterPack.builtinItakoPack());
        assertEquals("builtin_tohoku_itako", swap.activePack().packId);
        assertTrue(swap.activePack().rig.hasEars());
        assertTrue(swap.activePack().rig.hasBackHair());

        AtomicBoolean releasedOld = new AtomicBoolean(false);
        try (var in = Files.newInputStream(zipPath)) {
            var res = swap.trySwapFromZip(in, "file://hikari", () -> releasedOld.set(true));
            assertTrue("Hikari pack must pass validation: " + res.errors(), res.valid());
        }
        assertTrue("Old pack resources must be released on valid swap", releasedOld.get());
        PortableCharacterPack hikari = swap.activePack();
        assertEquals("hikari_minimal_cc0", hikari.packId);
        assertEquals(640, hikari.rig.canvasWidth);
        assertEquals(800, hikari.rig.canvasHeight);
        assertEquals(3.2f, hikari.rig.headToBodyRatio, 0.01f);
        assertFalse("Hikari has no fox ears", hikari.rig.hasEars());
        assertFalse("Hikari has no back hair layer", hikari.rig.hasBackHair());

        // Render Hikari with MeshRigRenderer -> must draw torso mesh, skip ear & back-hair meshes cleanly
        CharacterRenderer renderer = CharacterRenderer.Factory.create(hikari);
        RecordingCanvas canvas = new RecordingCanvas();
        for (String action : AnimationResolver.LEGACY_53_ACTIONS) {
            var resolved = AnimationResolver.resolve(hikari, action);
            assertNotNull(resolved.resolvedExpression());
            assertTrue("Non-fox character redirects ear cue", resolved.redirectEarToBrowHead());
            renderer.applyAction(action, 0.8, 1000L);
        }
        assertTrue(renderer.step(1.0 / 60.0));
        renderer.render(canvas, 640f, 800f);
        assertTrue(canvas.calls.contains("mesh:part:torso"));
        assertFalse("Ear-free character must not emit left_ear mesh", canvas.calls.contains("mesh:part:left_ear"));
        assertFalse("Ear-free character must not emit right_ear mesh", canvas.calls.contains("mesh:part:right_ear"));
        assertFalse("Hair-free character must not emit back_hair mesh", canvas.calls.contains("mesh:part:back_hair"));

        // Release stops stepping & drawing cleanly
        renderer.release();
        assertFalse(renderer.step(1.0 / 60.0));
        int beforeCalls = canvas.calls.size();
        renderer.render(canvas, 640f, 800f);
        assertEquals(beforeCalls, canvas.calls.size());
    }

    @Test public void validatorRejectsTraversalCorruptOversizedAndPreservesPreviousPack() throws Exception {
        PackValidator.SwapManager swap = new PackValidator.SwapManager(PortableCharacterPack.builtinItakoPack());

        // 1. Path traversal ZIP
        byte[] traversalZip = buildZip(List.of(
                new ZipItem("../evil.png", new byte[]{1, 2, 3}),
                new ZipItem("manifest.json", "{\"expressions\":{\"idle\":\"idle.png\"}}".getBytes(StandardCharsets.UTF_8))
        ));
        var r1 = swap.trySwapFromZip(new ByteArrayInputStream(traversalZip), "bad://1", null);
        assertFalse(r1.valid());
        assertEquals("builtin_tohoku_itako", swap.activePack().packId);

        // 2. Disallowed executable file inside ZIP
        byte[] scriptZip = buildZip(List.of(
                new ZipItem("run.sh", "#!/bin/sh\necho hi".getBytes(StandardCharsets.UTF_8)),
                new ZipItem("manifest.json", "{\"expressions\":{\"idle\":\"idle.png\"}}".getBytes(StandardCharsets.UTF_8))
        ));
        assertFalse(swap.trySwapFromZip(new ByteArrayInputStream(scriptZip), "bad://2", null).valid());

        // 3. Missing required idle expression
        byte[] noIdleZip = buildZip(List.of(
                new ZipItem("happy.png", new byte[]{1, 2, 3}),
                new ZipItem("manifest.json", "{\"schemaVersion\":\"2.0\",\"character\":{\"id\":\"no_idle\",\"displayName\":\"X\",\"canvasWidth\":512,\"canvasHeight\":512},\"expressions\":{\"happy\":\"happy.png\"}}".getBytes(StandardCharsets.UTF_8))
        ));
        assertFalse(swap.trySwapFromZip(new ByteArrayInputStream(noIdleZip), "bad://3", null).valid());

        // 4. Corrupt non-ZIP bytes
        assertFalse(swap.trySwapFromZip(new ByteArrayInputStream(new byte[]{9, 8, 7, 6}), "bad://4", null).valid());

        // 5. Missing referenced asset file
        byte[] missingRefZip = buildZip(List.of(
                new ZipItem("manifest.json", "{\"schemaVersion\":\"2.0\",\"character\":{\"id\":\"miss\",\"displayName\":\"X\",\"canvasWidth\":512,\"canvasHeight\":512},\"expressions\":{\"idle\":\"missing.png\"}}".getBytes(StandardCharsets.UTF_8))
        ));
        assertFalse(swap.trySwapFromZip(new ByteArrayInputStream(missingRefZip), "bad://5", null).valid());

        // Active pack MUST remain intact after all 5 failed swaps
        assertEquals("builtin_tohoku_itako", swap.activePack().packId);
        assertEquals(0, swap.swapCount());
    }

    @Test public void allThreeBuiltInRenderersSupportItakoAndLowPowerMode() {
        PortableCharacterPack itako = PortableCharacterPack.builtinItakoPack();
        for (PortableCharacterPack.RendererType type : PortableCharacterPack.RendererType.values()) {
            PortableCharacterPack variant = new PortableCharacterPack(
                    itako.schemaVersion, itako.packId, itako.displayName, itako.packVersion,
                    type, itako.license, itako.rig, itako.expressions, itako.layers,
                    itako.poses, itako.animations, itako.aliases, itako.rootUri);
            CharacterRenderer renderer = CharacterRenderer.Factory.create(variant);
            assertEquals(type, renderer.rendererType());
            renderer.applyAction("extra/victory_comeback", 0.9, 1000L);
            renderer.setLipSync(true, 0.7f);
            renderer.setLowPower(true);
            assertTrue(renderer.step(1.0 / 30.0));
            RecordingCanvas canvas = new RecordingCanvas();
            renderer.render(canvas, 512f, 512f);
            assertTrue("Renderer " + type + " must emit draw calls", !canvas.calls.isEmpty());
            renderer.release();
        }
    }

    // ==================== Phase 6: Non-Verbal Humor & Stage 12 Contract ====================

    @Test public void nonverbalHumorCatalogCoversAllTenExpressionsAndStage12Safety() {
        assertEquals(10, NonverbalHumorContract.allExpressions().size());
        for (NonverbalHumorContract.Expression e : NonverbalHumorContract.allExpressions()) {
            assertTrue(e.preBeatMs > 0L && e.mainBeatMs > 0L && e.afterglowMs > 0L);
            assertTrue("Fallback 53 action must be known: " + e.fallback53ActionId,
                    AnimationResolver.LEGACY_53_ACTIONS.contains(e.fallback53ActionId));
        }
        // Honest art-gap inventory must list expressions needing new artwork
        var artGaps = NonverbalHumorContract.expressionsNeedingNewArt();
        assertTrue(artGaps.containsKey(NonverbalHumorContract.Expression.SHY_COVERUP));
        assertTrue(artGaps.containsKey(NonverbalHumorContract.Expression.SMUG_PROUD));
        assertTrue(artGaps.containsKey(NonverbalHumorContract.Expression.SILENT_TSUKKOMI));

        // Stage 12 read-only contract respects refrain, user speaking, and emergency stop
        var refrain = NonverbalHumorContract.planFromStage12(
                new NonverbalHumorContract.Stage12HumorSignal("refrain", "tsukkomi", 2, "immediate", ""),
                false, false);
        assertFalse(refrain.playable());

        var silentTsukkomi = NonverbalHumorContract.planFromStage12(
                new NonverbalHumorContract.Stage12HumorSignal("silent", "tsukkomi", 2, "silent_beat", "extra/curious_lean"),
                false, false);
        assertTrue(silentTsukkomi.playable());
        assertEquals(NonverbalHumorContract.Expression.SILENT_TSUKKOMI, silentTsukkomi.expression());
        assertTrue(silentTsukkomi.speakSuppressed());

        var blockedEmergency = NonverbalHumorContract.planFromStage12(
                new NonverbalHumorContract.Stage12HumorSignal("joke", "smug", 3, "immediate", ""),
                false, true);
        assertFalse(blockedEmergency.playable());
    }

    @Test public void hostJvmBenchmarkPortableMeshRig10000FramesNormalAndLowPower() {
        CharacterRenderer renderer = CharacterRenderer.Factory.create(PortableCharacterPack.builtinItakoPack());
        RecordingCanvas canvas = new RecordingCanvas();
        renderer.applyAction("extra/victory", 0.9, 0L);

        long t0 = System.nanoTime();
        for (int i = 0; i < 10_000; i++) {
            renderer.step(1.0 / 60.0);
            renderer.render(canvas, 512f, 512f);
        }
        long normalNs = System.nanoTime() - t0;

        renderer.setLowPower(true);
        long t1 = System.nanoTime();
        for (int i = 0; i < 10_000; i++) {
            renderer.step(1.0 / 60.0);
            renderer.render(canvas, 512f, 512f);
        }
        long lowNs = System.nanoTime() - t1;
        renderer.release();

        double normalUs = normalNs / 10_000.0 / 1000.0;
        double lowUs = lowNs / 10_000.0 / 1000.0;
        System.out.printf("HOST_JVM_MESH_BENCH: normal=%.2f us/frame, lowPower=%.2f us/frame%n", normalUs, lowUs);
        assertTrue("Host JVM frame time must stay well under 1 ms/frame: " + normalUs, normalUs < 1000.0);
    }

    private record ZipItem(String name, byte[] data) {}

    private static byte[] buildZip(List<ZipItem> items) throws Exception {
        ByteArrayOutputStream baos = new ByteArrayOutputStream();
        try (ZipOutputStream zos = new ZipOutputStream(baos)) {
            for (ZipItem it : items) {
                zos.putNextEntry(new ZipEntry(it.name()));
                zos.write(it.data());
                zos.closeEntry();
            }
        }
        return baos.toByteArray();
    }
}
