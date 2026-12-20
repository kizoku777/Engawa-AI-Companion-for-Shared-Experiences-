package dev.engawa.anim;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.stream.Stream;

/** Shared JVM test helpers for pack loading/recording. */
final class PackTestSupport {
    private PackTestSupport() {}

    static Path assetsRoot() {
        Path[] candidates = {
                Path.of("src/main/assets"),
                Path.of("app/src/main/assets"),
                Path.of("engawa/app/src/main/assets")
        };
        for (Path p : candidates) if (Files.isDirectory(p.resolve("characters"))) return p;
        throw new AssertionError("assets/characters not found from " + Path.of("").toAbsolutePath());
    }

    static CharacterPack load(String id) throws Exception {
        Path base = assetsRoot().resolve("characters").resolve(id);
        return CharacterPackLoader.load(new CharacterPackSource.Directory(base), id);
    }

    static byte[] sha256(byte[] data) {
        try {
            java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(data);
            StringBuilder sb = new StringBuilder();
            for (byte b : d) sb.append(String.format("%02x", b));
            return sb.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    static String sha256Hex(byte[] data) {
        return new String(sha256(data), java.nio.charset.StandardCharsets.UTF_8);
    }

    static Map<String, byte[]> readPackFiles(String id) throws IOException {
        Path base = assetsRoot().resolve("characters").resolve(id);
        Map<String, byte[]> out = new LinkedHashMap<>();
        try (Stream<Path> stream = Files.walk(base)) {
            stream.filter(Files::isRegularFile).forEach(p -> {
                try { out.put(base.relativize(p).toString().replace('\\', '/'), Files.readAllBytes(p)); }
                catch (IOException e) { throw new RuntimeException(e); }
            });
        }
        return out;
    }

    /** Records CanvasAdapter operations without Android framework; counts + bounded lists for assertions. */
    static final class RecordingCanvas implements CanvasAdapter {
        int saves, restores, translates, rotates, scales, clips, regions, ovals, strokes, triangles, bitmapMeshes;
        int minSaveBalance = 0;
        final java.util.List<String> triangleTextures = new java.util.ArrayList<>();
        final java.util.List<String> regionKeys = new java.util.ArrayList<>();
        final java.util.List<String> strokeColors = new java.util.ArrayList<>();
        final java.util.List<int[]> ovalColors = new java.util.ArrayList<>();
        final java.util.List<float[]> ovalParams = new java.util.ArrayList<>();
        final java.util.List<float[]> meshCalls = new java.util.ArrayList<>();
        boolean finite = true;
        private int depth = 0;

        private void check(float... vals) {
            for (float v : vals) if (!Float.isFinite(v)) finite = false;
        }
        @Override public void save() { saves++; depth++; }
        @Override public void restore() { restores++; depth--; }
        @Override public void translate(float dx, float dy) { translates++; check(dx, dy); }
        @Override public void rotate(float degrees) { rotates++; check(degrees); }
        @Override public void scale(float sx, float sy) { scales++; check(sx, sy); }
        @Override public void drawBitmapRegion(String key, float sx, float sy, float sw, float sh,
                                               float dx, float dy, float dw, float dh) {
            regions++; regionKeys.add(key); check(sx, sy, sw, sh, dx, dy, dw, dh);
        }
        @Override public void fillOval(float cx, float cy, float rx, float ry, int argb) {
            ovals++; ovalColors.add(new int[]{argb}); ovalParams.add(new float[]{cx, cy, rx, ry}); check(cx, cy, rx, ry);
        }
        @Override public void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1, float width, int argb) {
            strokes++; strokeColors.add(String.format("%08x", argb)); check(x0, y0, cx, cy, x1, y1, width);
        }
        @Override public void clipRect(float x, float y, float width, float height) {
            clips++; check(x, y, width, height);
        }
        @Override public void drawTexturedTriangle(String key, float sx0, float sy0, float sx1, float sy1,
                                                   float sx2, float sy2, float dx0, float dy0, float dx1,
                                                   float dy1, float dx2, float dy2) {
            triangles++; triangleTextures.add(key);
            check(sx0, sy0, sx1, sy1, sx2, sy2, dx0, dy0, dx1, dy1, dx2, dy2);
        }
        @Override public void drawBitmapMesh(String key, int meshW, int meshH, float[] verts, int color) {
            bitmapMeshes++; meshCalls.add(verts.clone()); check(verts);
        }
    }
}
