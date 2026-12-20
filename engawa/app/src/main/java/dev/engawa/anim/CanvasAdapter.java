package dev.engawa.anim;

/**
 * Minimal Android {@code android.graphics.Canvas}-compatible drawing interface (V2 + Stage 4 mesh port).
 * Implement with {@code AndroidCanvasAdapter} on Android, or a lightweight mock/recorder on JVM.
 * New Stage 4 mesh/part methods provide safe no-op defaults so existing Phase 1/2 adapters remain compatible.
 */
public interface CanvasAdapter {
    void save();
    void restore();
    void translate(float dx, float dy);
    void rotate(float degrees);
    void scale(float sx, float sy);
    void drawBitmapRegion(String assetKey, float srcX, float srcY, float srcW, float srcH,
                          float dstX, float dstY, float dstW, float dstH);
    void fillOval(float cx, float cy, float rx, float ry, int argb);
    void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1, float width, int argb);

    /** Stage 4: hardware-accelerated Android {@code Canvas.drawBitmapMesh} equivalent. */
    default void drawBitmapMesh(String partKey, int meshCols, int meshRows, float[] verts, float alpha) {}

    /** Stage 4: draws a pre-sliced/feathered character part bitmap without mutating original art. */
    default void drawPartBitmap(String partKey, float dstX, float dstY, float dstW, float dstH, float alpha) {
        drawBitmapRegion(partKey, 0f, 0f, dstW, dstH, dstX, dstY, dstW, dstH);
    }

    /** Stage 4: draws a soft linear gradient strip (e.g., subtle forehead shadow / eyelid cast). */
    default void drawLinearGradientOval(float cx, float cy, float rx, float ry, int topArgb, int bottomArgb) {
        fillOval(cx, cy, rx, ry, topArgb);
    }
}
