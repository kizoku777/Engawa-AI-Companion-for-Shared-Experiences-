package dev.engawa.anim;

/**
 * Minimal Android android.graphics.Canvas-compatible drawing interface.
 * Implement with a thin wrapper around android.graphics.Canvas on Android,
 * or with a test/mock recorder on JVM.
 *
 * <p>Stage 4 additions have safe default no-op implementations so existing V2
 * adapters/mocks remain source-compatible. AndroidCanvasAdapter implements
 * drawTexturedTriangle via clipPath + Matrix.setPolyToPoly and drawBitmapMesh
 * via Canvas.drawBitmapMesh (verified candidate for uniform full-bitmap meshes).</p>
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

    /** Clip subsequent drawing to a rectangle in current canvas coordinates. */
    default void clipRect(float x, float y, float width, float height) {}

    /** Draw one affine-mapped textured triangle (pack mesh cell, 0.35px seam bleed applied by caller). */
    default void drawTexturedTriangle(String assetKey,
                                      float sx0, float sy0, float sx1, float sy1, float sx2, float sy2,
                                      float dx0, float dy0, float dx1, float dy1, float dx2, float dy2) {}

    /** Optional Android Canvas.drawBitmapMesh() path for uniform whole-bitmap grid deformation. */
    default void drawBitmapMesh(String assetKey, int meshWidth, int meshHeight, float[] verts, int color) {}
}
