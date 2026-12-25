package dev.muse.plus;

import android.content.Context;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.provider.OpenableColumns;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.json.JSONObject;

/**
 * Local-only generic PSD v1 / ZIP importer and pure-Java PackBits compositor.
 * Never bundles, uploads, or exports third-party artwork. All cached sprites live
 * strictly inside app-private storage (filesDir/psd_tachie/).
 */
final class PsdLayerPack {
    static final String DIR_NAME = "psd_tachie";
    static final String BUNDLED_ASSET_DIR = "psd_tachie_bundled";
    static final String META_FILE = "meta.json";
    static final int DEFAULT_TARGET_W = 520;
    static final int DEFAULT_TARGET_H = 640;
    private static final int MAX_PSD_BYTES = 128 * 1024 * 1024; // 128 MiB guard

    interface ProgressCallback {
        void onProgress(int done, int total, String label);
    }

    static final class Meta {
        final String sourceName;
        final int width;
        final int height;
        final float pivotX;
        final float pivotY;
        final int presetCount;
        final long importedAt;
        final boolean bundled;

        Meta(String sourceName, int width, int height, float pivotX, float pivotY, int presetCount, long importedAt) {
            this(sourceName, width, height, pivotX, pivotY, presetCount, importedAt, false);
        }

        Meta(String sourceName, int width, int height, float pivotX, float pivotY, int presetCount, long importedAt, boolean bundled) {
            this.sourceName = sourceName;
            this.width = width;
            this.height = height;
            this.pivotX = pivotX;
            this.pivotY = pivotY;
            this.presetCount = presetCount;
            this.importedAt = importedAt;
            this.bundled = bundled;
        }
    }

    // ---- Pure-Java PSD v1 model (JVM unit-testable) ----
    static final class PsdLayer {
        final int idx;
        final String name;
        String path = "";
        final int left, top, right, bottom;
        final int opacity;
        final boolean visible;
        final String blendMode;
        final int sectionType; // 0=normal, 1/2=folder open/closed, 3=divider
        boolean isGroup;
        boolean isDivider;
        final int[] chIds;
        final int[] chLens;
        final Map<Integer, byte[]> channels = new LinkedHashMap<>();

        PsdLayer(int idx, String name, int left, int top, int right, int bottom,
                 int opacity, boolean visible, String blendMode, int sectionType,
                 int[] chIds, int[] chLens) {
            this.idx = idx;
            this.name = name;
            this.left = left;
            this.top = top;
            this.right = right;
            this.bottom = bottom;
            this.opacity = opacity;
            this.visible = visible;
            this.blendMode = blendMode;
            this.sectionType = sectionType;
            this.chIds = chIds;
            this.chLens = chLens;
        }

        int width() { return Math.max(0, right - left); }
        int height() { return Math.max(0, bottom - top); }
    }

    static final class PsdDocument {
        final int width;
        final int height;
        final List<PsdLayer> layers; // PSD storage order (bottom -> top)

        PsdDocument(int width, int height, List<PsdLayer> layers) {
            this.width = width;
            this.height = height;
            this.layers = layers;
        }

        PsdLayer findByIndex(int idx) {
            for (PsdLayer l : layers) {
                if (l.idx == idx && !l.isGroup && !l.isDivider) return l;
            }
            return null;
        }

        PsdLayer findByPath(String path) {
            for (PsdLayer l : layers) {
                if (path.equals(l.path) && !l.isGroup && !l.isDivider) return l;
            }
            return null;
        }
    }

    static PsdDocument parsePsd(byte[] buf) throws IOException {
        if (buf.length < 26) throw new IOException("PSD data too short");
        ByteBuffer bb = ByteBuffer.wrap(buf).order(ByteOrder.BIG_ENDIAN);
        byte[] sig = new byte[4];
        bb.get(sig);
        int ver = bb.getShort() & 0xFFFF;
        if (sig[0] != '8' || sig[1] != 'B' || sig[2] != 'P' || sig[3] != 'S' || ver != 1) {
            throw new IOException("Unsupported PSD header (expected 8BPS v1)");
        }
        bb.position(12); // skip reserved 6 bytes
        int channels = bb.getShort() & 0xFFFF;
        int height = bb.getInt();
        int width = bb.getInt();
        int depth = bb.getShort() & 0xFFFF;
        int colorMode = bb.getShort() & 0xFFFF;
        if (depth != 8 || colorMode != 3 || width <= 0 || height <= 0 || channels < 3) {
            throw new IOException("Unsupported PSD format: " + width + "x" + height + " depth=" + depth + " mode=" + colorMode);
        }

        // Color Mode Data
        int cmLen = bb.getInt();
        bb.position(bb.position() + cmLen);
        // Image Resources
        int irLen = bb.getInt();
        bb.position(bb.position() + irLen);
        // Layer and Mask Info
        long lmLen = bb.getInt() & 0xFFFFFFFFL;
        if (lmLen == 0) throw new IOException("PSD contains no layers");
        int liLen = bb.getInt();
        if (liLen <= 0) throw new IOException("PSD layer info empty");
        int rawCount = bb.getShort();
        int layerCount = Math.abs(rawCount);

        Charset cp932;
        try { cp932 = Charset.forName("MS932"); } catch (Exception e) { cp932 = StandardCharsets.ISO_8859_1; }

        List<PsdLayer> layers = new ArrayList<>(layerCount);
        for (int i = 0; i < layerCount; i++) {
            int top = bb.getInt();
            int left = bb.getInt();
            int bottom = bb.getInt();
            int right = bb.getInt();
            int numCh = bb.getShort() & 0xFFFF;
            int[] chIds = new int[numCh];
            int[] chLens = new int[numCh];
            for (int c = 0; c < numCh; c++) {
                chIds[c] = bb.getShort();
                chLens[c] = bb.getInt();
            }
            bb.position(bb.position() + 4); // blend sig '8BIM'
            byte[] bmBytes = new byte[4];
            bb.get(bmBytes);
            String blendMode = new String(bmBytes, StandardCharsets.US_ASCII);
            int opacity = bb.get() & 0xFF;
            bb.get(); // clipping
            int flags = bb.get() & 0xFF;
            bb.get(); // filler
            boolean visible = (flags & 2) == 0;

            int extraLen = bb.getInt();
            int extraEnd = bb.position() + extraLen;

            int maskLen = bb.getInt();
            bb.position(bb.position() + maskLen);
            int brLen = bb.getInt();
            bb.position(bb.position() + brLen);

            int nameLen = bb.get() & 0xFF;
            byte[] nameBytes = new byte[nameLen];
            bb.get(nameBytes);
            String pascalName = new String(nameBytes, cp932);
            int pad = (4 - ((1 + nameLen) % 4)) % 4;
            bb.position(bb.position() + pad);

            String unicodeName = null;
            int sectionType = 0;
            while (bb.position() + 12 <= extraEnd) {
                bb.position(bb.position() + 4); // '8BIM'/'8B64'
                byte[] keyBytes = new byte[4];
                bb.get(keyBytes);
                String key = new String(keyBytes, StandardCharsets.US_ASCII);
                int alen = bb.getInt();
                int apos = bb.position();
                if ("luni".equals(key) && alen >= 4) {
                    int ulen = bb.getInt();
                    int byteCount = Math.min(ulen * 2, alen - 4);
                    if (byteCount > 0) {
                        byte[] ub = new byte[byteCount];
                        bb.get(ub);
                        unicodeName = new String(ub, StandardCharsets.UTF_16BE).replace("\0", "");
                    }
                } else if (("lsct".equals(key) || "lsdk".equals(key)) && alen >= 4) {
                    sectionType = bb.getInt();
                }
                bb.position(apos + alen + (alen % 2 == 1 ? 1 : 0));
            }
            bb.position(extraEnd);
            layers.add(new PsdLayer(
                    i, unicodeName != null ? unicodeName : pascalName,
                    left, top, right, bottom, opacity, visible, blendMode, sectionType,
                    chIds, chLens
            ));
        }

        // Decode channel pixel arrays sequentially
        int pos = bb.position();
        for (PsdLayer lyr : layers) {
            int w = lyr.width();
            int h = lyr.height();
            for (int c = 0; c < lyr.chIds.length; c++) {
                int chId = lyr.chIds[c];
                int chLen = lyr.chLens[c];
                if (pos + chLen > buf.length) throw new IOException("Truncated PSD channel data");
                if (w > 0 && h > 0 && chLen >= 2 && chId >= -1 && chId <= 2) {
                    int comp = ((buf[pos] & 0xFF) << 8) | (buf[pos + 1] & 0xFF);
                    if (comp == 0) {
                        byte[] arr = new byte[w * h];
                        System.arraycopy(buf, pos + 2, arr, 0, Math.min(arr.length, chLen - 2));
                        lyr.channels.put(chId, arr);
                    } else if (comp == 1) {
                        lyr.channels.put(chId, decodePackBitsRows(buf, pos + 2, h, w));
                    } else {
                        throw new IOException("Unsupported PSD compression " + comp + " on layer " + lyr.name);
                    }
                }
                pos += chLen;
            }
        }

        // Build folder paths scanning top -> bottom
        List<String> stack = new ArrayList<>();
        for (int i = layers.size() - 1; i >= 0; i--) {
            PsdLayer lyr = layers.get(i);
            if (lyr.sectionType == 1 || lyr.sectionType == 2) {
                lyr.isGroup = true;
                lyr.path = joinPath(stack, lyr.name);
                stack.add(lyr.name);
            } else if (lyr.sectionType == 3) {
                lyr.isDivider = true;
                lyr.path = joinPath(stack, null);
                if (!stack.isEmpty()) stack.remove(stack.size() - 1);
            } else {
                lyr.path = joinPath(stack, lyr.name);
            }
        }
        return new PsdDocument(width, height, layers);
    }

    private static String joinPath(List<String> stack, String leaf) {
        StringBuilder sb = new StringBuilder();
        for (String s : stack) {
            if (sb.length() > 0) sb.append('/');
            sb.append(s);
        }
        if (leaf != null) {
            if (sb.length() > 0) sb.append('/');
            sb.append(leaf);
        }
        return sb.toString();
    }

    static byte[] decodePackBitsRows(byte[] buf, int offset, int rows, int cols) {
        byte[] out = new byte[rows * cols];
        int countsPos = offset;
        int dataPos = offset + rows * 2;
        for (int r = 0; r < rows; r++) {
            int rowBytes = ((buf[countsPos + r * 2] & 0xFF) << 8) | (buf[countsPos + r * 2 + 1] & 0xFF);
            int end = Math.min(buf.length, dataPos + rowBytes);
            int dst = r * cols;
            int dstEnd = dst + cols;
            while (dataPos < end && dst < dstEnd) {
                int n = buf[dataPos++] & 0xFF;
                if (n < 128) {
                    int cnt = n + 1;
                    int copy = Math.min(cnt, Math.min(end - dataPos, dstEnd - dst));
                    System.arraycopy(buf, dataPos, out, dst, copy);
                    dataPos += cnt;
                    dst += copy;
                } else if (n > 128) {
                    int cnt = 257 - n;
                    if (dataPos >= end) break;
                    byte v = buf[dataPos++];
                    int fill = Math.min(cnt, dstEnd - dst);
                    for (int k = 0; k < fill; k++) out[dst++] = v;
                }
            }
            dataPos = end;
        }
        return out;
    }

    /** Composites a single PSD layer onto an ARGB int[] canvas (Porter-Duff src-over, supports normal & multiply). */
    static void compositeOver(int[] canvas, int cw, int ch, PsdLayer lyr) {
        if (lyr == null || lyr.channels.isEmpty()) return;
        int lw = lyr.width();
        int lh = lyr.height();
        if (lw == 0 || lh == 0) return;
        byte[] rArr = lyr.channels.get(0);
        byte[] gArr = lyr.channels.get(1);
        byte[] bArr = lyr.channels.get(2);
        byte[] aArr = lyr.channels.get(-1);
        if (rArr == null || gArr == null || bArr == null) return;

        int x0 = Math.max(0, lyr.left);
        int y0 = Math.max(0, lyr.top);
        int x1 = Math.min(cw, lyr.right);
        int y1 = Math.min(ch, lyr.bottom);
        if (x1 <= x0 || y1 <= y0) return;

        boolean mul = "mul ".equals(lyr.blendMode);
        float op = lyr.opacity / 255f;

        for (int y = y0; y < y1; y++) {
            int sy = y - lyr.top;
            int sRow = sy * lw;
            int dRow = y * cw;
            for (int x = x0; x < x1; x++) {
                int si = sRow + (x - lyr.left);
                float sa = (aArr != null ? (aArr[si] & 0xFF) / 255f : 1f) * op;
                if (sa <= 0.001f) continue;

                float sr = (rArr[si] & 0xFF) / 255f;
                float sg = (gArr[si] & 0xFF) / 255f;
                float sb = (bArr[si] & 0xFF) / 255f;

                int dst = canvas[dRow + x];
                float da = ((dst >>> 24) & 0xFF) / 255f;
                float dr = ((dst >>> 16) & 0xFF) / 255f;
                float dg = ((dst >>> 8) & 0xFF) / 255f;
                float db = (dst & 0xFF) / 255f;

                float oa = sa + da * (1f - sa);
                float or, og, ob;
                if (mul) {
                    or = (sr * sa * (1f - da) + dr * da * (1f - sa) + (sr * dr) * sa * da) / oa;
                    og = (sg * sa * (1f - da) + dg * da * (1f - sa) + (sg * dg) * sa * da) / oa;
                    ob = (sb * sa * (1f - da) + db * da * (1f - sa) + (sb * db) * sa * da) / oa;
                } else {
                    or = (sr * sa + dr * da * (1f - sa)) / oa;
                    og = (sg * sa + dg * da * (1f - sa)) / oa;
                    ob = (sb * sa + db * da * (1f - sa)) / oa;
                }
                int ia = Math.min(255, Math.max(0, Math.round(oa * 255f)));
                int ir = Math.min(255, Math.max(0, Math.round(or * 255f)));
                int ig = Math.min(255, Math.max(0, Math.round(og * 255f)));
                int ib = Math.min(255, Math.max(0, Math.round(ob * 255f)));
                canvas[dRow + x] = (ia << 24) | (ir << 16) | (ig << 8) | ib;
            }
        }
    }

    /** Measures bottom-center foot pivot from alpha channel of the base body canvas. */
    static float[] measureFootPivot(int[] argb, int w, int h, int targetW, int targetH) {
        int minY = h, maxY = -1;
        for (int y = 0; y < h; y++) {
            int row = y * w;
            for (int x = 0; x < w; x++) {
                if (((argb[row + x] >>> 24) & 0xFF) > 20) {
                    if (y < minY) minY = y;
                    if (y > maxY) maxY = y;
                }
            }
        }
        if (maxY < minY) return new float[]{targetW * 0.5f, targetH * 0.96f};
        int bandTop = maxY - Math.round((maxY - minY) * 0.10f);
        long sumX = 0, cnt = 0;
        for (int y = Math.max(minY, bandTop); y <= maxY; y++) {
            int row = y * w;
            for (int x = 0; x < w; x++) {
                if (((argb[row + x] >>> 24) & 0xFF) > 20) {
                    sumX += x;
                    cnt++;
                }
            }
        }
        float footX = cnt > 0 ? (float) sumX / cnt : w * 0.5f;
        return new float[]{
                footX * ((float) targetW / w),
                maxY * ((float) targetH / h)
        };
    }

    /** Clean area-averaged downscale for crisp lineart at target dimensions. */
    static int[] downscaleArea(int[] src, int sw, int sh, int dw, int dh) {
        int[] dst = new int[dw * dh];
        float fx = (float) sw / dw;
        float fy = (float) sh / dh;
        for (int dy = 0; dy < dh; dy++) {
            int y0 = (int) (dy * fy);
            int y1 = Math.min(sh, Math.max(y0 + 1, (int) Math.ceil((dy + 1) * fy)));
            for (int dx = 0; dx < dw; dx++) {
                int x0 = (int) (dx * fx);
                int x1 = Math.min(sw, Math.max(x0 + 1, (int) Math.ceil((dx + 1) * fx)));
                float aSum = 0, rSum = 0, gSum = 0, bSum = 0;
                int count = 0;
                for (int sy = y0; sy < y1; sy++) {
                    int row = sy * sw;
                    for (int sx = x0; sx < x1; sx++) {
                        int p = src[row + sx];
                        float a = ((p >>> 24) & 0xFF) / 255f;
                        aSum += a;
                        rSum += ((p >>> 16) & 0xFF) * a;
                        gSum += ((p >>> 8) & 0xFF) * a;
                        bSum += (p & 0xFF) * a;
                        count++;
                    }
                }
                if (count == 0 || aSum <= 0.001f) {
                    dst[dy * dw + dx] = 0;
                } else {
                    int ia = Math.min(255, Math.round((aSum / count) * 255f));
                    int ir = Math.min(255, Math.round(rSum / aSum));
                    int ig = Math.min(255, Math.round(gSum / aSum));
                    int ib = Math.min(255, Math.round(bSum / aSum));
                    dst[dy * dw + dx] = (ia << 24) | (ir << 16) | (ig << 8) | ib;
                }
            }
        }
        return dst;
    }

    // ---- Android local private storage helpers ----

    static File rootDir(Context ctx) {
        return new File(ctx.getFilesDir(), DIR_NAME);
    }

    static File spriteFile(Context ctx, String presetKey) {
        return new File(rootDir(ctx), presetKey + ".webp");
    }

    static boolean hasImported(Context ctx) {
        return new File(rootDir(ctx), META_FILE).isFile();
    }

    static boolean hasBundledAssets(Context ctx) {
        try (InputStream is = ctx.getAssets().open(BUNDLED_ASSET_DIR + "/" + META_FILE)) {
            return true;
        } catch (IOException absent) {
            return false;
        }
    }

    static boolean hasAvailablePack(Context ctx) {
        return hasImported(ctx) || hasBundledAssets(ctx);
    }

    static Bitmap decodeSprite(Context ctx, String presetKey) {
        if (presetKey == null || presetKey.isEmpty()) return null;
        File file = spriteFile(ctx, presetKey);
        if (file.isFile()) {
            return BitmapFactory.decodeFile(file.getAbsolutePath());
        }
        try (InputStream is = ctx.getAssets().open(BUNDLED_ASSET_DIR + "/" + presetKey + ".webp")) {
            return BitmapFactory.decodeStream(is);
        } catch (IOException | OutOfMemoryError ignored) {
            return null;
        }
    }

    static Meta loadMeta(Context ctx) {
        File f = new File(rootDir(ctx), META_FILE);
        if (f.isFile()) {
            try {
                String text = new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8);
                return parseMetaJson(text, false);
            } catch (Exception ignored) { }
        }
        try (InputStream is = ctx.getAssets().open(BUNDLED_ASSET_DIR + "/" + META_FILE)) {
            String text = new String(is.readAllBytes(), StandardCharsets.UTF_8);
            return parseMetaJson(text, true);
        } catch (Exception ignored) {
            return null;
        }
    }

    private static Meta parseMetaJson(String text, boolean bundled) throws org.json.JSONException {
        JSONObject obj = new JSONObject(text);
        return new Meta(
                obj.optString("sourceName", "PSD"),
                obj.optInt("width", DEFAULT_TARGET_W),
                obj.optInt("height", DEFAULT_TARGET_H),
                (float) obj.optDouble("pivotX", DEFAULT_TARGET_W * 0.5),
                (float) obj.optDouble("pivotY", DEFAULT_TARGET_H * 0.96),
                obj.optInt("presetCount", 0),
                obj.optLong("importedAt", 0L),
                bundled || obj.optBoolean("bundled", false)
        );
    }

    static void clear(Context ctx) {
        File dir = rootDir(ctx);
        if (!dir.exists()) return;
        File[] files = dir.listFiles();
        if (files != null) {
            for (File f : files) f.delete();
        }
        dir.delete();
    }

    static PsdTachieMapping loadDefaultMapping(Context ctx) throws IOException {
        try (InputStream is = ctx.getAssets().open(PsdTachieMapping.DEFAULT_ASSET_PATH)) {
            return PsdTachieMapping.parse(new String(is.readAllBytes(), StandardCharsets.UTF_8));
        } catch (org.json.JSONException e) {
            throw new IOException("Invalid PSD mapping JSON", e);
        }
    }

    static Meta importFromUri(Context ctx, Uri uri, PsdTachieMapping mapping, ProgressCallback cb) throws IOException {
        String displayName = queryDisplayName(ctx, uri);
        byte[] psdBytes = readPsdBytesFromUri(ctx, uri, displayName);
        PsdDocument doc = parsePsd(psdBytes);
        psdBytes = null; // release raw file bytes early before compositing

        PsdLayer baseLayer = mapping.bodyBaseLayerIndex >= 0 ? doc.findByIndex(mapping.bodyBaseLayerIndex) : null;
        if (baseLayer == null) {
            baseLayer = doc.findByPath(mapping.folderBody + "/2");
        }
        if (baseLayer == null) {
            throw new IOException("Base body layer not found in PSD");
        }

        int w = doc.width, h = doc.height;
        int targetW = DEFAULT_TARGET_W;
        int targetH = Math.max(1, Math.round((float) h * targetW / w));
        int[] baseCanvas = new int[w * h];
        compositeOver(baseCanvas, w, h, baseLayer);
        float[] pivot = measureFootPivot(baseCanvas, w, h, targetW, targetH);

        File dir = rootDir(ctx);
        File tmpDir = new File(ctx.getFilesDir(), DIR_NAME + "_tmp");
        if (tmpDir.exists()) {
            File[] old = tmpDir.listFiles();
            if (old != null) for (File f : old) f.delete();
        } else if (!tmpDir.mkdirs()) {
            throw new IOException("Could not create cache dir");
        }

        int total = mapping.presets.size();
        int done = 0;
        int[] comp = new int[w * h];
        for (PsdTachieMapping.PresetSpec p : mapping.presets.values()) {
            System.arraycopy(baseCanvas, 0, comp, 0, comp.length);
            for (String ovKey : p.overlays) {
                Integer ovIdx = mapping.overlayLayerIndices.get(ovKey);
                if (ovIdx != null) compositeOver(comp, w, h, doc.findByIndex(ovIdx));
            }
            compositeOver(comp, w, h, doc.findByPath(mapping.folderExpression + "/" + mapping.folderBrow + "/" + p.brow));
            compositeOver(comp, w, h, doc.findByPath(mapping.folderExpression + "/" + mapping.folderMouth + "/" + p.mouth));
            compositeOver(comp, w, h, doc.findByPath(mapping.folderExpression + "/" + mapping.folderEye + "/" + p.eye));
            if (p.emotion != null) {
                compositeOver(comp, w, h, doc.findByPath(mapping.folderEmotion + "/" + p.emotion));
            }

            int[] scaled = downscaleArea(comp, w, h, targetW, targetH);
            Bitmap bmp = Bitmap.createBitmap(scaled, targetW, targetH, Bitmap.Config.ARGB_8888);
            try (FileOutputStream fos = new FileOutputStream(new File(tmpDir, p.key + ".webp"))) {
                bmp.compress(Bitmap.CompressFormat.WEBP_LOSSY, 90, fos);
            } finally {
                bmp.recycle();
            }
            done++;
            if (cb != null) cb.onProgress(done, total, p.num + " " + p.name);
        }

        Meta meta = new Meta(displayName, targetW, targetH, pivot[0], pivot[1], total, System.currentTimeMillis());
        JSONObject mJson = new JSONObject();
        try {
            mJson.put("sourceName", meta.sourceName);
            mJson.put("width", meta.width);
            mJson.put("height", meta.height);
            mJson.put("pivotX", meta.pivotX);
            mJson.put("pivotY", meta.pivotY);
            mJson.put("presetCount", meta.presetCount);
            mJson.put("importedAt", meta.importedAt);
            Files.write(new File(tmpDir, META_FILE).toPath(), mJson.toString(2).getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            throw new IOException("Failed writing meta.json", e);
        }

        // Atomic-ish swap into final private dir
        clear(ctx);
        if (!tmpDir.renameTo(dir)) {
            dir.mkdirs();
            File[] files = tmpDir.listFiles();
            if (files != null) {
                for (File f : files) {
                    Files.copy(f.toPath(), new File(dir, f.getName()).toPath());
                    f.delete();
                }
            }
            tmpDir.delete();
        }
        return meta;
    }

    private static byte[] readPsdBytesFromUri(Context ctx, Uri uri, String displayName) throws IOException {
        boolean isZip = displayName.toLowerCase(Locale.ROOT).endsWith(".zip");
        try (InputStream raw = ctx.getContentResolver().openInputStream(uri)) {
            if (raw == null) throw new IOException("Cannot open selected file");
            if (isZip) {
                return extractFirstPsdFromZip(raw);
            }
            byte[] data = readBounded(raw);
            // Fallback: detect ZIP magic ('PK\x03\x04') even if filename lacked .zip
            if (data.length >= 4 && data[0] == 'P' && data[1] == 'K' && data[2] == 3 && data[3] == 4) {
                return extractFirstPsdFromZip(new java.io.ByteArrayInputStream(data));
            }
            return data;
        }
    }

    private static byte[] extractFirstPsdFromZip(InputStream in) throws IOException {
        try (ZipInputStream zis = new ZipInputStream(in)) {
            ZipEntry entry;
            while ((entry = zis.getNextEntry()) != null) {
                if (!entry.isDirectory() && entry.getName().toLowerCase(Locale.ROOT).endsWith(".psd")) {
                    return readBounded(zis);
                }
            }
        }
        throw new IOException("ZIP内に .psd ファイルが見つかりません");
    }

    private static byte[] readBounded(InputStream is) throws IOException {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[65536];
        int total = 0;
        int n;
        while ((n = is.read(buf)) != -1) {
            total += n;
            if (total > MAX_PSD_BYTES) throw new IOException("PSD file exceeds 128 MB limit");
            bos.write(buf, 0, n);
        }
        return bos.toByteArray();
    }

    private static String queryDisplayName(Context ctx, Uri uri) {
        try (Cursor c = ctx.getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                String s = c.getString(0);
                if (s != null && !s.isBlank()) return s;
            }
        } catch (Exception ignored) { }
        String last = uri.getLastPathSegment();
        return last != null ? last : "character.psd";
    }

    static List<String> safePresetKeys(PsdTachieMapping mapping) {
        return Collections.unmodifiableList(new ArrayList<>(mapping.presets.keySet()));
    }
}
