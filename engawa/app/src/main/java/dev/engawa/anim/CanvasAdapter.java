package dev.engawa.anim;

/**
 * Minimal Android android.graphics.Canvas-compatible drawing interface.
 * Implement with a thin wrapper around android.graphics.Canvas on Android,
 * or with a test/mock recorder on JVM.
 *
 * <p>Stage 4 and visual-recovery additions have safe default no-op implementations so
 * existing V2 adapters/mocks remain source-compatible.</p>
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

    /** Clip subsequent drawing to a closed polygon given as interleaved [x0, y0, x1, y1, ...]. */
    default void clipPolygon(float[] xy) {}

    /** Exclude a closed polygon [x0, y0, x1, y1, ...] from the current clip (e.g., static ear erase). */
    default void clipOutPolygon(float[] xy) {}

    /** Clip subsequent drawing to an axis-aligned ellipse. */
    default void clipOval(float cx, float cy, float rx, float ry) {}

    /** Fill a closed polygon with a vertical two-stop linear gradient (e.g., forehead-shadow skin clear). */
    default void fillPolygonVerticalGradient(float[] xy, float y0, int topArgb, float y1, int bottomArgb) {}

    /** Fill a two-quad eye socket path (upper arc + lower arc returning to x0,y0). */
    default void fillEyeSocket(float x0, float y0, float ux, float uy, float x1, float y1,
                               float lx, float ly, int argb) {}

    /** Clip subsequent drawing to a two-quad eye socket path. */
    default void clipEyeSocket(float x0, float y0, float ux, float uy, float x1, float y1,
                               float lx, float ly) {}

    /** Draw a vertical two-stop linear gradient rectangle (e.g., upper-lid iris cast shadow). */
    default void drawVerticalGradientRect(float x, float y, float width, float height, int topArgb, int bottomArgb) {}

    /** Draw a soft radial glow ellipse (e.g., cheek blush or translucent tear meniscus). */
    default void drawRadialGlow(float cx, float cy, float rx, float ry, int centerArgb, int edgeArgb) {}

    /** Fill and/or stroke a closed polygon path (e.g., sculpted mouth contour). */
    default void drawClosedPolygon(float[] xy, boolean fill, int fillArgb, float strokeWidth, int strokeArgb) {}

    /** Draw one affine-mapped textured triangle (pack mesh cell, 0.35px seam bleed applied by caller). */
    default void drawTexturedTriangle(String assetKey,
                                      float sx0, float sy0, float sx1, float sy1, float sx2, float sy2,
                                      float dx0, float dy0, float dx1, float dy1, float dx2, float dy2) {}

    /** Optional Android Canvas.drawBitmapMesh() path for uniform whole-bitmap grid deformation. */
    default void drawBitmapMesh(String assetKey, int meshWidth, int meshHeight, float[] verts, int color) {}

    /** Optional regional bitmap mesh: maps a source rectangle onto a deformed (cols+1)x(rows+1) vertex grid. */
    default boolean drawRegionBitmapMesh(String assetKey, float srcX, float srcY, float srcW, float srcH,
                                         int meshCols, int meshRows, float[] dstVerts) {
        return false;
    }
}
