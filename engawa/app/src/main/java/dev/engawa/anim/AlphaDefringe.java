package dev.engawa.anim;

/**
 * Non-destructive alpha defringe for near-white semi-transparent halo pixels (Stage 4 S4-FIX-05).
 * Works on an ARGB pixel array (Android Bitmap.getPixels/setPixels or tests); pure Java, no Android types.
 */
public final class AlphaDefringe {
    private AlphaDefringe() {}

    public static int[] defringe(int[] pixels) {
        if (pixels == null) return new int[0];
        int[] out = pixels.clone();
        defringeInPlace(out);
        return out;
    }

    public static void defringeInPlace(int[] argb) {
        if (argb == null) return;
        defringeInPlace(argb, argb.length);
    }

    public static void defringeInPlace(int[] argb, int length) {
        if (argb == null) return;
        int n = Math.max(0, Math.min(argb.length, length));
        for (int i = 0; i < n; i++) {
            int p = argb[i];
            int a = (p >>> 24) & 0xff;
            int r = (p >>> 16) & 0xff, g = (p >>> 8) & 0xff, b = p & 0xff;
            if (a >= 8 && a <= 215 && r > 215 && g > 215 && b > 215) {
                double t = (215 - a) / 215.0;
                r = (int) Math.round(r + (68 - r) * t * 0.72);
                g = (int) Math.round(g + (44 - g) * t * 0.72);
                b = (int) Math.round(b + (58 - b) * t * 0.72);
                int na = (int) Math.round(a * (1.0 - t * 0.25));
                argb[i] = (Math.max(0, Math.min(255, na)) << 24) | (clamp8(r) << 16) | (clamp8(g) << 8) | clamp8(b);
            }
        }
    }

    private static int clamp8(int v) { return v < 0 ? 0 : Math.min(255, v); }
}
