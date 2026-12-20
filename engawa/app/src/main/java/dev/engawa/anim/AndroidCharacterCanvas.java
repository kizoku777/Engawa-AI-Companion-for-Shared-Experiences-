package dev.engawa.anim;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Rect;
import android.graphics.RectF;
import android.util.LruCache;
import java.io.IOException;

/**
 * Android Canvas implementation of {@link CanvasAdapter} for a {@link CharacterPack}.
 * Uses only framework Canvas APIs (no third-party library): drawBitmap for regions,
 * clipPath + Matrix.setPolyToPoly for textured triangles (arbitrary data-driven pack meshes)
 * and Canvas.drawBitmapMesh for the optional uniform whole-bitmap mesh candidate.
 */
public final class AndroidCharacterCanvas implements CanvasAdapter {
    private final AssetManager assets;
    private final CharacterPack pack;
    private final LruCache<String, Bitmap> cache = new LruCache<>(16 * 1024) {
        @Override protected int sizeOf(String key, Bitmap value) {
            return Math.max(1, value.getAllocationByteCount() / 1024);
        }
    };
    private Canvas canvas;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Rect srcRect = new Rect();
    private final RectF srcRectF = new RectF();
    private final RectF dstRectF = new RectF();
    private final Path triPath = new Path();
    private final Matrix matrix = new Matrix();
    private final float[] srcPts = new float[6];
    private final float[] dstPts = new float[6];
    private final float[] clipPts = new float[6];
    private int bitmapLoads, bitmapFailures;

    public AndroidCharacterCanvas(AssetManager assets, CharacterPack pack) {
        this.assets = assets;
        this.pack = pack;
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeJoin(Paint.Join.ROUND);
    }

    public void begin(Canvas canvas) { this.canvas = canvas; }
    public int bitmapLoads() { return bitmapLoads; }
    public int bitmapFailures() { return bitmapFailures; }
    public void clearCache() { cache.evictAll(); }

    private Bitmap bitmap(String textureId) {
        if (textureId == null || pack == null) return null;
        String rel = pack.texturePaths.get(textureId);
        if (rel == null) return null;
        String key = pack.characterId + ":" + textureId;
        Bitmap existing = cache.get(key);
        if (existing != null && !existing.isRecycled()) return existing;
        try (var in = assets.open("characters/" + pack.characterId + "/" + rel)) {
            Bitmap bmp = BitmapFactory.decodeStream(in);
            if (bmp == null) { bitmapFailures++; return null; }
            String defaultTex = pack.expressions.get(pack.defaultExpression);
            if (pack.rig.face.preserveOriginalFace && textureId.equals(defaultTex)) {
                bmp = defringeSafely(bmp);
            }
            cache.put(key, bmp);
            bitmapLoads++;
            return bmp;
        } catch (IOException | OutOfMemoryError error) {
            bitmapFailures++;
            return null;
        }
    }

    private static Bitmap defringeSafely(Bitmap src) {
        try {
            Bitmap argb = src.isMutable() ? src : src.copy(Bitmap.Config.ARGB_8888, true);
            if (argb == null) return src;
            int w = argb.getWidth(), h = argb.getHeight();
            int[] px = new int[w * h];
            argb.getPixels(px, 0, w, 0, 0, w, h);
            // Sample every pixel for the 512px base art; keep operation bounded to ≤1024² validated packs.
            AlphaDefringe.defringeInPlace(px);
            argb.setPixels(px, 0, w, 0, 0, w, h);
            return argb;
        } catch (RuntimeException | OutOfMemoryError ignored) {
            return src;
        }
    }

    @Override public void save() { if (canvas != null) canvas.save(); }
    @Override public void restore() { if (canvas != null) canvas.restore(); }
    @Override public void translate(float dx, float dy) { if (canvas != null) canvas.translate(dx, dy); }
    @Override public void rotate(float degrees) { if (canvas != null) canvas.rotate(degrees); }
    @Override public void scale(float sx, float sy) { if (canvas != null) canvas.scale(sx, sy); }
    @Override public void clipRect(float x, float y, float width, float height) {
        if (canvas != null) canvas.clipRect(x, y, x + width, y + height);
    }

    @Override public void drawBitmapRegion(String textureId, float sx, float sy, float sw, float sh,
                                           float dx, float dy, float dw, float dh) {
        if (canvas == null) return;
        Bitmap bmp = bitmap(textureId);
        if (bmp == null) return;
        srcRect.set(Math.round(sx), Math.round(sy), Math.round(sx + sw), Math.round(sy + sh));
        dstRectF.set(dx, dy, dx + dw, dy + dh);
        canvas.drawBitmap(bmp, srcRect, dstRectF, paint);
    }

    @Override public void fillOval(float cx, float cy, float rx, float ry, int argb) {
        if (canvas == null) return;
        paint.setColor(argb);
        canvas.drawOval(cx - rx, cy - ry, cx + rx, cy + ry, paint);
    }

    @Override public void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1,
                                     float width, int argb) {
        if (canvas == null) return;
        stroke.setColor(argb);
        stroke.setStrokeWidth(Math.max(0.3f, width));
        triPath.reset();
        triPath.moveTo(x0, y0);
        triPath.quadTo(cx, cy, x1, y1);
        canvas.drawPath(triPath, stroke);
    }

    @Override public void drawTexturedTriangle(String textureId, float sx0, float sy0, float sx1, float sy1,
                                               float sx2, float sy2, float dx0, float dy0, float dx1,
                                               float dy1, float dx2, float dy2) {
        if (canvas == null) return;
        Bitmap bmp = bitmap(textureId);
        if (bmp == null) return;
        float mx = (dx0 + dx1 + dx2) / 3f, my = (dy0 + dy1 + dy2) / 3f;
        clipPts[0] = expand(dx0, mx); clipPts[1] = expand(dy0, my);
        clipPts[2] = expand(dx1, mx); clipPts[3] = expand(dy1, my);
        clipPts[4] = expand(dx2, mx); clipPts[5] = expand(dy2, my);
        triPath.reset();
        triPath.moveTo(clipPts[0], clipPts[1]);
        triPath.lineTo(clipPts[2], clipPts[3]);
        triPath.lineTo(clipPts[4], clipPts[5]);
        triPath.close();
        srcPts[0] = sx0; srcPts[1] = sy0; srcPts[2] = sx1; srcPts[3] = sy1; srcPts[4] = sx2; srcPts[5] = sy2;
        dstPts[0] = dx0; dstPts[1] = dy0; dstPts[2] = dx1; dstPts[3] = dy1; dstPts[4] = dx2; dstPts[5] = dy2;
        matrix.reset();
        if (!matrix.setPolyToPoly(srcPts, 0, dstPts, 0, 3)) return;
        int save = canvas.save();
        canvas.clipPath(triPath);
        canvas.concat(matrix);
        canvas.drawBitmap(bmp, 0, 0, paint);
        canvas.restoreToCount(save);
    }

    /** 0.35px outward bleed eliminates hairline seams between adjacent mesh triangles. */
    private static float expand(float v, float mid) { return v + (v >= mid ? 0.35f : -0.35f); }

    @Override public void drawBitmapMesh(String textureId, int meshWidth, int meshHeight, float[] verts, int color) {
        if (canvas == null || verts == null) return;
        Bitmap bmp = bitmap(textureId);
        if (bmp == null) return;
        paint.setColor(color);
        canvas.drawBitmapMesh(bmp, meshWidth, meshHeight, verts, 0, null, 0, paint);
    }
}
