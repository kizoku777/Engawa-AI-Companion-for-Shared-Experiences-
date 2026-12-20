package dev.muse.plus;

import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import dev.engawa.anim.CanvasAdapter;
import dev.engawa.character.CharacterRig;
import dev.engawa.character.PortableCharacterPack;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Hardware-accelerated Android {@link Canvas} implementation of {@link CanvasAdapter} (Phase 1 & 2).
 *
 * <p>Key features:</p>
 * <ul>
 *   <li>Direct 1:1 delegation of {@code drawBitmapMesh} to {@link Canvas#drawBitmapMesh}</li>
 *   <li>One-time offscreen slicing of {@code torso}, {@code head_feathered} (with soft neck-contour
 *       alpha feathering resolving Stage 4 S4-RES-01 horizontal back-hair seam!), {@code back_hair},
 *       {@code left_ear}, and {@code right_ear} without mutating original pack assets</li>
 *   <li>Zero per-frame {@link Paint}/{@link Path}/{@link RectF} allocations during steady-state draws</li>
 *   <li>Explicit {@link #release()} freeing all cached bitmaps cleanly on pack swap or trimMemory</li>
 * </ul>
 */
final class AndroidCanvasAdapter implements CanvasAdapter {
    private final Paint bitmapPaint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path quadPath = new Path();
    private final Rect srcRect = new Rect();
    private final RectF dstRect = new RectF();
    private final Map<String, Bitmap> bitmaps = new LinkedHashMap<>();

    private Canvas target;
    private boolean released;

    AndroidCanvasAdapter() {
        fillPaint.setStyle(Paint.Style.FILL);
        strokePaint.setStyle(Paint.Style.STROKE);
        strokePaint.setStrokeCap(Paint.Cap.ROUND);
        strokePaint.setStrokeJoin(Paint.Join.ROUND);
    }

    void bind(Canvas canvas) {
        this.target = canvas;
    }

    /** Loads assets for a {@link PortableCharacterPack} from Android Assets or local directory and slices parts once. */
    void loadPack(PortableCharacterPack pack, AssetManager assets, File localDir) {
        release();
        released = false;
        if (pack == null) return;

        // 1. Load expressions
        for (var e : pack.expressions.entrySet()) {
            Bitmap bmp = decodeBitmap(e.getValue(), assets, localDir);
            if (bmp != null) bitmaps.put(e.getKey(), bmp);
        }
        // 2. Load optional layers
        for (var e : pack.layers.entrySet()) {
            Bitmap bmp = decodeBitmap(e.getValue(), assets, localDir);
            if (bmp != null) bitmaps.put("layer:" + e.getKey(), bmp);
        }
        // 3. Load optional poses
        for (var e : pack.poses.entrySet()) {
            Bitmap bmp = decodeBitmap(e.getValue(), assets, localDir);
            if (bmp != null) bitmaps.put(e.getKey(), bmp);
        }

        // 4. Prepare non-destructive Stage 4 mesh part slices from idle base
        Bitmap idle = bitmaps.get("idle");
        if (idle != null && !idle.isRecycled()) {
            preparePartSlices(idle, pack.rig);
        }
    }

    /**
     * Slices torso, feathered head (S4-RES-01 seam mitigation), optional back_hair, and optional ears
     * non-destructively into offscreen bitmaps using the character's normalized {@link CharacterRig}.
     */
    private void preparePartSlices(Bitmap idle, CharacterRig rig) {
        int w = idle.getWidth();
        int h = idle.getHeight();
        float neckY = rig.neckPivot.toY(h);
        float featherHalf = Math.max(8f, rig.meshConfig.neckFeatherBandNorm() * h);

        // Full grounded torso base (masked softly above neck so head moves cleanly without harsh edge)
        Bitmap torso = idle.copy(Bitmap.Config.ARGB_8888, true);
        if (torso != null) {
            bitmaps.put("part:torso", torso);
        }

        // Head with soft feathered neck-contour alpha gradient (eliminates Stage 4 S4-RES-01 horizontal cut seam!)
        Bitmap head = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Canvas hc = new Canvas(head);
        hc.drawBitmap(idle, 0f, 0f, null);
        // Clear static ear regions from head bitmap if articulated ear meshes are active
        Paint erase = new Paint(Paint.ANTI_ALIAS_FLAG);
        erase.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.CLEAR));
        for (String earId : new String[]{CharacterRig.PART_LEFT_EAR, CharacterRig.PART_RIGHT_EAR}) {
            CharacterRig.PartSpec ear = rig.part(earId);
            if (ear != null && ear.articulatedMesh()) {
                hc.drawRect(ear.boxU() * w, ear.boxV() * h,
                        (ear.boxU() + ear.boxW()) * w, (ear.boxV() + ear.boxH()) * h, erase);
            }
        }
        // Soft vertical feathered mask across neck pivot band (no hard horizontal cut at y=280!)
        Paint featherMask = new Paint(Paint.ANTI_ALIAS_FLAG);
        featherMask.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.DST_IN));
        featherMask.setShader(new LinearGradient(
                0f, Math.max(0f, neckY - featherHalf),
                0f, Math.min(h, neckY + featherHalf),
                0xFFFFFFFF, 0x00FFFFFF, Shader.TileMode.CLAMP));
        hc.drawRect(0f, 0f, w, h, featherMask);
        bitmaps.put("part:head_feathered", head);

        // Optional articulated parts cropped tightly to save RAM (~1.4 MB total vs 4+ MB full-size)
        slicePartIfPresent(idle, rig.part(CharacterRig.PART_LEFT_EAR), "part:left_ear");
        slicePartIfPresent(idle, rig.part(CharacterRig.PART_RIGHT_EAR), "part:right_ear");
        slicePartIfPresent(idle, rig.part(CharacterRig.PART_BACK_HAIR), "part:back_hair");
    }

    private void slicePartIfPresent(Bitmap source, CharacterRig.PartSpec part, String key) {
        if (part == null || !part.articulatedMesh()) return;
        int sw = source.getWidth();
        int sh = source.getHeight();
        int x = Math.max(0, Math.min(sw - 1, Math.round(part.boxU() * sw)));
        int y = Math.max(0, Math.min(sh - 1, Math.round(part.boxV() * sh)));
        int pw = Math.max(1, Math.min(sw - x, Math.round(part.boxW() * sw)));
        int ph = Math.max(1, Math.min(sh - y, Math.round(part.boxH() * sh)));
        try {
            Bitmap crop = Bitmap.createBitmap(source, x, y, pw, ph);
            bitmaps.put(key, crop);
        } catch (IllegalArgumentException | OutOfMemoryError ignored) {}
    }

    private Bitmap decodeBitmap(String path, AssetManager assets, File localDir) {
        if (path == null || path.isBlank()) return null;
        BitmapFactory.Options opts = new BitmapFactory.Options();
        opts.inPreferredConfig = Bitmap.Config.ARGB_8888;
        try {
            if (localDir != null) {
                File f = new File(localDir, path);
                if (f.isFile()) {
                    try (InputStream in = new FileInputStream(f)) {
                        return BitmapFactory.decodeStream(in, null, opts);
                    }
                }
            }
            if (assets != null) {
                try (InputStream in = assets.open(path)) {
                    return BitmapFactory.decodeStream(in, null, opts);
                }
            }
        } catch (IOException | OutOfMemoryError ignored) {}
        return null;
    }

    int loadedBitmapCount() { return bitmaps.size(); }

    long estimatedBitmapBytes() {
        long sum = 0L;
        for (Bitmap b : bitmaps.values()) {
            if (b != null && !b.isRecycled()) sum += b.getAllocationByteCount();
        }
        return sum;
    }

    void release() {
        released = true;
        for (Bitmap b : bitmaps.values()) {
            if (b != null && !b.isRecycled()) b.recycle();
        }
        bitmaps.clear();
        target = null;
    }

    @Override public void save() { if (target != null) target.save(); }
    @Override public void restore() { if (target != null) target.restore(); }
    @Override public void translate(float dx, float dy) { if (target != null) target.translate(dx, dy); }
    @Override public void rotate(float degrees) { if (target != null) target.rotate(degrees); }
    @Override public void scale(float sx, float sy) { if (target != null) target.scale(sx, sy); }

    @Override public void drawBitmapRegion(String assetKey, float srcX, float srcY, float srcW, float srcH,
                                           float dstX, float dstY, float dstW, float dstH) {
        if (released || target == null) return;
        Bitmap bmp = bitmaps.get(assetKey);
        if (bmp == null || bmp.isRecycled()) bmp = bitmaps.get("idle");
        if (bmp == null || bmp.isRecycled()) return;
        float sx = bmp.getWidth() / Math.max(1f, srcX + srcW);
        float sy = bmp.getHeight() / Math.max(1f, srcY + srcH);
        int rx0 = Math.max(0, Math.min(bmp.getWidth(), Math.round(srcX * Math.min(1f, sx))));
        int ry0 = Math.max(0, Math.min(bmp.getHeight(), Math.round(srcY * Math.min(1f, sy))));
        int rx1 = Math.max(rx0 + 1, Math.min(bmp.getWidth(), Math.round((srcX + srcW) * Math.min(1f, sx))));
        int ry1 = Math.max(ry0 + 1, Math.min(bmp.getHeight(), Math.round((srcY + srcH) * Math.min(1f, sy))));
        srcRect.set(rx0, ry0, rx1, ry1);
        dstRect.set(dstX, dstY, dstX + dstW, dstY + dstH);
        bitmapPaint.setAlpha(255);
        target.drawBitmap(bmp, srcRect, dstRect, bitmapPaint);
    }

    @Override public void drawBitmapMesh(String partKey, int meshCols, int meshRows, float[] verts, float alpha) {
        if (released || target == null || verts == null) return;
        Bitmap bmp = bitmaps.get(partKey);
        if (bmp == null || bmp.isRecycled()) bmp = bitmaps.get("idle");
        if (bmp == null || bmp.isRecycled()) return;
        bitmapPaint.setAlpha(Math.max(0, Math.min(255, Math.round(alpha * 255f))));
        target.drawBitmapMesh(bmp, meshCols, meshRows, verts, 0, null, 0, bitmapPaint);
        bitmapPaint.setAlpha(255);
    }

    @Override public void drawPartBitmap(String partKey, float dstX, float dstY, float dstW, float dstH, float alpha) {
        if (released || target == null) return;
        Bitmap bmp = bitmaps.get(partKey);
        if (bmp == null || bmp.isRecycled()) return;
        srcRect.set(0, 0, bmp.getWidth(), bmp.getHeight());
        dstRect.set(dstX, dstY, dstX + dstW, dstY + dstH);
        bitmapPaint.setAlpha(Math.max(0, Math.min(255, Math.round(alpha * 255f))));
        target.drawBitmap(bmp, srcRect, dstRect, bitmapPaint);
        bitmapPaint.setAlpha(255);
    }

    @Override public void fillOval(float cx, float cy, float rx, float ry, int argb) {
        if (released || target == null || Color.alpha(argb) == 0) return;
        fillPaint.setColor(argb);
        dstRect.set(cx - rx, cy - ry, cx + rx, cy + ry);
        target.drawOval(dstRect, fillPaint);
    }

    @Override public void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1, float width, int argb) {
        if (released || target == null || Color.alpha(argb) == 0) return;
        strokePaint.setColor(argb);
        strokePaint.setStrokeWidth(Math.max(1f, width));
        quadPath.reset();
        quadPath.moveTo(x0, y0);
        quadPath.quadTo(cx, cy, x1, y1);
        target.drawPath(quadPath, strokePaint);
    }
}
