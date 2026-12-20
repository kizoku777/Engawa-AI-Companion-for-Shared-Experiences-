package dev.engawa.anim;

/**
 * Pure-Java zero-allocation 2D mesh vertex generator for Android {@code Canvas.drawBitmapMesh}
 * (Stage 4 S4-FIX-02 / S4-FIX-03 / S4-RES-01, fully normalized for arbitrary character proportions).
 *
 * <p>Generates:</p>
 * <ul>
 *   <li>Grounded torso mesh (cols x rows, default 4x4 = 25 verts = 50 floats) with bottom row strictly
 *       pinned to normalized {@code footAnchor} (foot drift <= 1.0 px) and smooth quadratic bend upward</li>
 *   <li>Optional articulated ear mesh (2x2 = 9 verts = 18 floats) anchored at ear root pivot</li>
 *   <li>Optional behind-torso back-hair spring mesh (3x3 = 16 verts = 32 floats) eliminating Stage 4's
 *       horizontal y=280 split seam (S4-RES-01) during large head tilts</li>
 *   <li>Deterministic triangle orientation validator guaranteeing zero mesh inversions</li>
 * </ul>
 */
public final class MeshDeformer {

    private MeshDeformer() {}

    /**
     * Populates {@code outVerts} (length >= (cols+1)*(rows+1)*2) with deformed torso vertices in
     * character-local pixel space {@code [0..canvasW, 0..canvasH]}.
     * Bottom row (r == rows) stays locked at {@code footAnchor} so feet NEVER slide on the veranda floor.
     */
    public static void buildGroundedTorsoMesh(
            float canvasW, float canvasH,
            float footU, float footV,
            int cols, int rows,
            float swayPx, float bobPx, float tiltDeg, float breathScaleY,
            float[] outVerts) {
        float pivotX = footU * canvasW;
        float pivotY = footV * canvasH;
        float clampedTilt = clamp(tiltDeg, -14f, 14f);
        double rad = Math.toRadians(clampedTilt);
        float sinT = (float) Math.sin(rad);
        float cosT = (float) Math.cos(rad);
        float safeBreath = clamp(breathScaleY, 0.96f, 1.04f);

        int idx = 0;
        for (int r = 0; r <= rows; r++) {
            float v = r / (float) rows;
            float baseY = v * canvasH;
            // Weight = 0 at foot row (r == rows -> strictly grounded), ramps smoothly upward to 1 at top
            float heightWeight = 1f - v;
            float bendWeight = heightWeight * heightWeight * (3f - 2f * heightWeight); // smoothstep
            float wSin = sinT * bendWeight;
            float wCos = 1f + (cosT - 1f) * bendWeight;
            float localBreath = 1f + (safeBreath - 1f) * heightWeight;

            for (int c = 0; c <= cols; c++) {
                float u = c / (float) cols;
                float baseX = u * canvasW;

                float dx = baseX - pivotX;
                float dy = (baseY - pivotY) * localBreath;

                // Rotate/shear smoothly around grounded foot anchor
                float rx = pivotX + dx * wCos - dy * wSin + swayPx * bendWeight;
                float ry = pivotY + dx * wSin + dy * wCos + bobPx * bendWeight;

                // Strictly lock bottom contact row to prevent any foot slide (Stage 4 S4-FIX-03)
                if (r == rows) {
                    rx = baseX;
                    ry = baseY;
                }
                outVerts[idx++] = rx;
                outVerts[idx++] = ry;
            }
        }
    }

    /**
     * Populates {@code outVerts} (length >= (cols+1)*(rows+1)*2) for an articulated ear mesh
     * anchored at its normalized root pivot {@code (pivotU, pivotV)} inside its bounding box.
     * The root edge stays pinned so the ear never detaches or slices cheek hair (Stage 4 S4-FIX-02).
     */
    public static void buildArticulatedEarMesh(
            float boxX, float boxY, float boxW, float boxH,
            float pivotX, float pivotY,
            int cols, int rows,
            float rotDeg, float tipBendPx, boolean isLeft,
            float[] outVerts) {
        float clampedRot = clamp(rotDeg, -18f, 18f);
        float signedRot = isLeft ? -clampedRot : clampedRot;
        double rad = Math.toRadians(signedRot);
        float maxDist = Math.max(1f, (float) Math.hypot(boxW, boxH));

        int idx = 0;
        for (int r = 0; r <= rows; r++) {
            float v = r / (float) rows;
            float y = boxY + v * boxH;
            for (int c = 0; c <= cols; c++) {
                float u = c / (float) cols;
                float x = boxX + u * boxW;
                float dx = x - pivotX;
                float dy = y - pivotY;
                // Tip weight increases smoothly with distance from ear root pivot (0 at root -> 1 at tip)
                float distW = clamp((float) Math.hypot(dx, dy) / (maxDist * 0.85f), 0f, 1f);
                // Bottom row near scalp stays rooted
                float rootWeight = (1f - v) * (0.35f + 0.65f * distW);
                double localRad = rad * rootWeight;
                float cosA = (float) Math.cos(localRad);
                float sinA = (float) Math.sin(localRad);

                float nx = pivotX + dx * cosA - dy * sinA + (isLeft ? -tipBendPx : tipBendPx) * rootWeight * rootWeight;
                float ny = pivotY + dx * sinA + dy * cosA;
                outVerts[idx++] = nx;
                outVerts[idx++] = ny;
            }
        }
    }

    /**
     * Populates {@code outVerts} for an independent behind-torso back-hair mesh (Stage 4 S4-RES-01 fix).
     * Top row follows the neck/head pivot cleanly while lower strands sway smoothly with secondary spring lag,
     * eliminating the horizontal y=280 split seam during large head tilts.
     */
    public static void buildBackHairMesh(
            float boxX, float boxY, float boxW, float boxH,
            int cols, int rows,
            float headShiftX, float headShiftY, float hairSwayPx, float hairBouncePx,
            float[] outVerts) {
        int idx = 0;
        for (int r = 0; r <= rows; r++) {
            float v = r / (float) rows; // 0 = attached near crown/neck, 1 = free hair tips
            float followHead = 1f - v * 0.65f;
            float lagWeight = v * v;
            float y = boxY + v * boxH;
            for (int c = 0; c <= cols; c++) {
                float u = c / (float) cols;
                float x = boxX + u * boxW;
                float nx = x + headShiftX * followHead + hairSwayPx * lagWeight;
                float ny = y + headShiftY * followHead + hairBouncePx * lagWeight;
                outVerts[idx++] = nx;
                outVerts[idx++] = ny;
            }
        }
    }

    /**
     * Checks every triangle in a {@code (cols x rows)} mesh grid for negative signed area (flip/inversion).
     * Returns {@code true} if ANY triangle is inverted or collapsed.
     */
    public static boolean hasInvertedTriangle(float[] verts, int cols, int rows) {
        int stride = cols + 1;
        for (int r = 0; r < rows; r++) {
            for (int c = 0; c < cols; c++) {
                int i00 = (r * stride + c) * 2;
                int i10 = (r * stride + c + 1) * 2;
                int i01 = ((r + 1) * stride + c) * 2;
                int i11 = ((r + 1) * stride + c + 1) * 2;
                // Screen-space Y grows downward -> clockwise (p00 -> p10 -> p11) has positive cross product
                float area1 = cross(verts[i00], verts[i00 + 1], verts[i10], verts[i10 + 1], verts[i11], verts[i11 + 1]);
                float area2 = cross(verts[i00], verts[i00 + 1], verts[i11], verts[i11 + 1], verts[i01], verts[i01 + 1]);
                if (area1 <= 1e-3f || area2 <= 1e-3f) return true;
            }
        }
        return false;
    }

    private static float cross(float ax, float ay, float bx, float by, float cx, float cy) {
        return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
    }

    private static float clamp(float v, float lo, float hi) {
        return Math.max(lo, Math.min(hi, v));
    }
}
