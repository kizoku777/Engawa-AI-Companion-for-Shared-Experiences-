package dev.muse.plus;

import android.graphics.Bitmap;
import android.util.Base64;
import java.io.ByteArrayOutputStream;

/**
 * Separates high-resolution OCR bitmaps (up to 1280 px) from patch-aligned cloud VLM images.
 *
 * <p>Geometry and token math are pure Java so unit tests cover every profile without Android mocks.
 * Encoding uses WebP lossy (quality 75) by default to shrink mobile upload size while keeping UI edges sharp.</p>
 */
final class VisionImageEncoder {
    enum Profile {
        DEEPSEEK,
        QWEN,
        OPENAI,
        CLAUDE,
        GEMINI_LOW
    }

    record TargetSize(int width, int height, int estimatedTokens) {}
    record Encoded(String dataUri, int width, int height, int estimatedTokens) {}

    static final int WEBP_QUALITY = 75;
    static final int DEEPSEEK_MIN_AREA = 295_936; // ~544x544 prevents automatic server-side upscaling.
    static final int DEEPSEEK_PATCH = 42;        // ViT 14px x 3 downsample.
    static final int DEEPSEEK_MAX_EDGE = 798;    // 19 * 42
    static final int DEEPSEEK_MAX_TOKENS = 1024;
    static final int QWEN_PATCH = 32;
    static final int QWEN_MAX_EDGE = 640;        // 20 * 32
    static final int CLAUDE_PATCH = 28;
    static final int CLAUDE_MAX_EDGE = 560;      // 20 * 28
    static final int GEMINI_MAX_EDGE = 640;
    static final int GEMINI_LOW_TOKENS = 280;

    private static final String DATA_URI_PREFIX = "data:";
    private static final String BASE64_MARKER = ";base64,";

    private VisionImageEncoder() {}

    static Profile profileFor(String provider, String model) {
        String p = provider == null ? "" : provider.toLowerCase(java.util.Locale.ROOT);
        String m = model == null ? "" : model.toLowerCase(java.util.Locale.ROOT);
        if (p.contains("qwen") || m.contains("qwen")) return Profile.QWEN;
        if (p.contains("claude") || p.contains("anthropic") || m.contains("claude") || m.contains("haiku")) {
            return Profile.CLAUDE;
        }
        if (p.contains("gemini") || m.contains("gemini")) return Profile.GEMINI_LOW;
        if (p.contains("openai") || m.startsWith("gpt-")) return Profile.OPENAI;
        return Profile.DEEPSEEK;
    }

    static TargetSize computeSize(int srcW, int srcH, Profile profile) {
        int safeW = Math.max(1, srcW);
        int safeH = Math.max(1, srcH);
        Profile target = profile == null ? Profile.DEEPSEEK : profile;
        return switch (target) {
            case DEEPSEEK -> computeDeepSeek(safeW, safeH);
            case QWEN -> computeGrid(safeW, safeH, QWEN_PATCH, QWEN_MAX_EDGE, false);
            case OPENAI -> computeGrid(safeW, safeH, QWEN_PATCH, QWEN_MAX_EDGE, true);
            case CLAUDE -> computeClaude(safeW, safeH);
            case GEMINI_LOW -> computeGeminiLow(safeW, safeH);
        };
    }

    private static TargetSize computeDeepSeek(int srcW, int srcH) {
        // Scale straight to DeepSeek's optimal minimum area (~544x544) while keeping long edge <= 798 px.
        // This minimizes tokens (182-196 tok) with zero server-side auto-upscaling across all aspect ratios.
        double srcArea = (double) srcW * (double) srcH;
        double areaScale = Math.sqrt(DEEPSEEK_MIN_AREA / Math.max(1.0, srcArea));
        double maxEdgeScale = DEEPSEEK_MAX_EDGE / (double) Math.max(srcW, srcH);
        double scale = Math.min(1.0, Math.min(areaScale, maxEdgeScale));
        double w = srcW * scale;
        double h = srcH * scale;
        // If aspect ratio is very wide/tall, allow expanding up to DEEPSEEK_MAX_EDGE to meet the area floor.
        double area = w * h;
        if (area < DEEPSEEK_MIN_AREA) {
            double up = Math.sqrt(DEEPSEEK_MIN_AREA / Math.max(1.0, area));
            double maxUp = DEEPSEEK_MAX_EDGE / Math.max(w, h);
            double factor = Math.min(up, maxUp);
            w *= factor;
            h *= factor;
        }
        int cols = Math.max(1, (int) Math.round(w / DEEPSEEK_PATCH));
        int rows = Math.max(1, (int) Math.round(h / DEEPSEEK_PATCH));
        int maxCells = DEEPSEEK_MAX_EDGE / DEEPSEEK_PATCH;
        cols = Math.min(maxCells, cols);
        rows = Math.min(maxCells, rows);
        // Ensure snapped integer area meets DEEPSEEK_MIN_AREA when aspect ratio permits.
        while (cols * DEEPSEEK_PATCH * rows * DEEPSEEK_PATCH < DEEPSEEK_MIN_AREA && (cols < maxCells || rows < maxCells)) {
            if (cols * srcH <= rows * srcW && cols < maxCells) cols++;
            else if (rows < maxCells) rows++;
            else break;
        }
        int outW = cols * DEEPSEEK_PATCH;
        int outH = rows * DEEPSEEK_PATCH;
        int tokens = Math.min(DEEPSEEK_MAX_TOKENS, cols * rows + rows + 2);
        return new TargetSize(outW, outH, tokens);
    }

    private static TargetSize computeGrid(int srcW, int srcH, int patch, int maxEdge, boolean openAiFactor) {
        double edge = Math.max(srcW, srcH);
        double scale = Math.min(1.0, maxEdge / edge);
        int maxCells = Math.max(1, maxEdge / patch);
        int cols = Math.max(1, Math.min(maxCells, (int) Math.round((srcW * scale) / patch)));
        int rows = Math.max(1, Math.min(maxCells, (int) Math.round((srcH * scale) / patch)));
        int outW = cols * patch;
        int outH = rows * patch;
        int raw = cols * rows;
        int tokens = openAiFactor ? (int) Math.round(raw * 1.2) : raw + 2;
        return new TargetSize(outW, outH, tokens);
    }

    private static TargetSize computeClaude(int srcW, int srcH) {
        double edge = Math.max(srcW, srcH);
        double scale = Math.min(1.0, CLAUDE_MAX_EDGE / edge);
        int maxCells = CLAUDE_MAX_EDGE / CLAUDE_PATCH;
        int cols = Math.max(1, Math.min(maxCells, (int) Math.round((srcW * scale) / CLAUDE_PATCH)));
        int rows = Math.max(1, Math.min(maxCells, (int) Math.round((srcH * scale) / CLAUDE_PATCH)));
        return new TargetSize(cols * CLAUDE_PATCH, rows * CLAUDE_PATCH, cols * rows);
    }

    private static TargetSize computeGeminiLow(int srcW, int srcH) {
        double edge = Math.max(srcW, srcH);
        double scale = Math.min(1.0, GEMINI_MAX_EDGE / edge);
        int outW = Math.max(1, (int) Math.round(srcW * scale));
        int outH = Math.max(1, (int) Math.round(srcH * scale));
        return new TargetSize(outW, outH, GEMINI_LOW_TOKENS);
    }

    static Encoded encode(Bitmap source, Profile profile) {
        TargetSize target = computeSize(source.getWidth(), source.getHeight(), profile);
        Bitmap resized = (source.getWidth() == target.width() && source.getHeight() == target.height())
                ? source : Bitmap.createScaledBitmap(source, target.width(), target.height(), true);
        try {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            boolean ok = resized.compress(Bitmap.CompressFormat.WEBP_LOSSY, WEBP_QUALITY, out);
            String mime = "image/webp";
            if (!ok) {
                out.reset();
                resized.compress(Bitmap.CompressFormat.JPEG, 72, out);
                mime = "image/jpeg";
            }
            String b64 = Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP);
            return new Encoded(DATA_URI_PREFIX + mime + BASE64_MARKER + b64, target.width(), target.height(), target.estimatedTokens());
        } finally {
            if (resized != source) resized.recycle();
        }
    }

    static String toImageUrl(String image) {
        if (image == null || image.isEmpty()) return "";
        return image.startsWith(DATA_URI_PREFIX) ? image : "data:image/jpeg;base64," + image;
    }

    static String mimeType(String image) {
        if (image != null && image.startsWith(DATA_URI_PREFIX)) {
            int idx = image.indexOf(BASE64_MARKER);
            if (idx > DATA_URI_PREFIX.length()) {
                return image.substring(DATA_URI_PREFIX.length(), idx);
            }
        }
        return "image/jpeg";
    }

    static String rawBase64(String image) {
        if (image == null || image.isEmpty()) return "";
        if (image.startsWith(DATA_URI_PREFIX)) {
            int idx = image.indexOf(BASE64_MARKER);
            if (idx >= 0) return image.substring(idx + BASE64_MARKER.length());
        }
        return image;
    }

    static int estimateTokensFromDataUri(String image, Profile profile) {
        if (image == null || image.isEmpty()) return 0;
        if (image.startsWith("data:image/webp;base64,")) {
            return switch (profile == null ? Profile.DEEPSEEK : profile) {
                case DEEPSEEK -> 200;
                case QWEN -> 240;
                case OPENAI -> 288;
                case CLAUDE -> 240;
                case GEMINI_LOW -> GEMINI_LOW_TOKENS;
            };
        }
        return (int) UnifiedBudgetGuard.IMAGE_TOKENS;
    }
}
