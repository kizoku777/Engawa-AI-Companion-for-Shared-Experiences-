package dev.muse.plus;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.util.Base64;
import java.io.ByteArrayOutputStream;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;

/**
 * P2 screen recognition enhancements (zero extra model weights, pure Java + Android Canvas):
 *
 * <ol>
 *   <li><b>Adaptive 2x2 Contact-Sheet Grid:</b> Combines 4 recent distinct thumbnails (labeled
 *       {@code 1}-{@code 4} with 2px black dividers) into one patch-aligned WebP Q75 frame on active
 *       action/game/video scenes to give 4x temporal context at the same single-frame token cost.</li>
 *   <li><b>On-Demand Low-Confidence OCR ROI Crop:</b> Detects low-confidence ML Kit OCR regions
 *       (&lt; 0.65) or missing-OCR subtitle/HUD changes, crops high-resolution text from the existing
 *       &lt;=1280px capture bitmap, and either stitches it below the full frame ({@code Full + ZOOM}
 *       single composite for DeepSeek to avoid the 544x544 upscale penalty) or attaches it as a
 *       compact standalone ROI image (~86 tok) for Qwen/OpenAI/Claude in Stage 1.</li>
 * </ol>
 */
final class VisionCompositeBuilder {
    static final String PREF_ADAPTIVE_GRID = "visionAdaptiveGrid";
    static final String PREF_ON_DEMAND_ROI = "visionOnDemandRoi";

    static final int RING_CAPACITY = 4;
    static final int THUMB_MAX_EDGE = 384;
    static final long GRID_MAX_SPAN_MS = 12_000L;
    static final long GRID_NORMAL_VISUAL_SPAN_MS = 45_000L;
    static final int GRID_MIN_HAMMING = 3;
    static final double GRID_MIN_MOTION = 0.08;

    private static final List<String> VIDEO_PACKAGE_HINTS = List.of(
            "youtube", "netflix", "twitch", "nicovideo", "bilibili", "primevideo"
    );
    private static final List<String> DETAIL_QUERY_KEYWORDS = List.of(
            "なんて書い", "何て書い", "書いてある", "文字", "読め", "読んで",
            "数字", "数値", "字幕", "左上", "右上", "左下", "右下",
            "hp", "mp", "スコア", "拡大", "ズーム", "細かい", "小さい",
            "read text", "zoom", "what does it say"
    );
    private static final List<String> TOP_HUD_KEYWORDS = List.of(
            "左上", "右上", "上部", "上の方", "hp", "mp", "スコア", "ステータス", "体力", "hud"
    );

    static final float ROI_LOW_OCR_CONF = 0.65f;
    static final double ROI_MIN_BAND_DIFF = 0.08;
    static final int ROI_MIN_W = 160;
    static final int ROI_MIN_H = 64;
    static final int ROI_PAD_PX = 12;
    static final double ROI_MAX_AREA_RATIO = 0.45;
    static final int ROI_MAX_W = 384;
    static final int ROI_MAX_H = 224;

    enum CaptureMode {
        SINGLE,
        GRID_2X2,
        FULL_PLUS_ROI
    }

    record RoiBox(int left, int top, int right, int bottom, String label) {
        int width() { return Math.max(0, right - left); }
        int height() { return Math.max(0, bottom - top); }
    }

    record Plan(CaptureMode mode, RoiBox roi, String promptHint, String reason) {
        static final Plan SINGLE = new Plan(CaptureMode.SINGLE, null, "", "単一フレーム");
    }

    record CompositeResult(String imageDataUri, String roiDataUri, String promptHint, CaptureMode mode) {
        static final CompositeResult EMPTY = new CompositeResult("", "", "", CaptureMode.SINGLE);
    }

    record Stats(long grid2x2Count, long roiCompositeCount, long roiStandaloneCount) {}

    private static final AtomicLong GRID_2X2_COUNT = new AtomicLong();
    private static final AtomicLong ROI_COMPOSITE_COUNT = new AtomicLong();
    private static final AtomicLong ROI_STANDALONE_COUNT = new AtomicLong();

    private VisionCompositeBuilder() {}

    static boolean isAdaptiveGridEnabled(Store store) {
        return store == null || store.prefs.getBoolean(PREF_ADAPTIVE_GRID, true);
    }

    static boolean isOnDemandRoiEnabled(Store store) {
        return store == null || store.prefs.getBoolean(PREF_ON_DEMAND_ROI, true);
    }

    static Stats stats() {
        return new Stats(GRID_2X2_COUNT.get(), ROI_COMPOSITE_COUNT.get(), ROI_STANDALONE_COUNT.get());
    }

    static void resetStats() {
        GRID_2X2_COUNT.set(0);
        ROI_COMPOSITE_COUNT.set(0);
        ROI_STANDALONE_COUNT.set(0);
    }

    /** Only DeepSeek (544x544 floor) and Gemini fixed-budget benefit more from single-frame stitching. */
    static boolean shouldUseStandaloneRoi(VisionImageEncoder.Profile profile) {
        return profile != VisionImageEncoder.Profile.DEEPSEEK
                && profile != VisionImageEncoder.Profile.GEMINI_LOW;
    }

    static long maxGridSpanMs(String pkg, String activity) {
        if ("ゲーム".equals(activity) || "動画".equals(activity)) return GRID_NORMAL_VISUAL_SPAN_MS;
        if (pkg != null && !pkg.isBlank()) {
            String lower = pkg.toLowerCase(java.util.Locale.ROOT);
            for (String hint : VIDEO_PACKAGE_HINTS) {
                if (lower.contains(hint)) return GRID_NORMAL_VISUAL_SPAN_MS;
            }
        }
        return GRID_MAX_SPAN_MS;
    }

    static boolean isDetailQuery(String userMessage) {
        if (userMessage == null || userMessage.isBlank()) return false;
        String lower = userMessage.toLowerCase(java.util.Locale.ROOT);
        for (String kw : DETAIL_QUERY_KEYWORDS) {
            if (lower.contains(kw)) return true;
        }
        return false;
    }

    static boolean prefersTopHudBand(String userMessage) {
        if (userMessage == null || userMessage.isBlank()) return false;
        String lower = userMessage.toLowerCase(java.util.Locale.ROOT);
        for (String kw : TOP_HUD_KEYWORDS) {
            if (lower.contains(kw)) return true;
        }
        return false;
    }

    /** Aspect-ratio-preserving centered fit of (srcW x srcH) inside (boxLeft, boxTop, boxW, boxH). */
    static int[] fitCenteredRect(int srcW, int srcH, int boxLeft, int boxTop, int boxW, int boxH) {
        if (srcW <= 0 || srcH <= 0 || boxW <= 0 || boxH <= 0) {
            return new int[]{boxLeft, boxTop, boxLeft, boxTop};
        }
        double scale = Math.min((double) boxW / srcW, (double) boxH / srcH);
        int drawW = Math.max(1, Math.min(boxW, (int) Math.round(srcW * scale)));
        int drawH = Math.max(1, Math.min(boxH, (int) Math.round(srcH * scale)));
        int l = boxLeft + (boxW - drawW) / 2;
        int t = boxTop + (boxH - drawH) / 2;
        return new int[]{l, t, l + drawW, t + drawH};
    }

    static boolean shouldUse2x2Grid(boolean enabled, String pkg, String activity,
                                    int bufferedFrames, long spanMs, double motionScore) {
        if (!enabled || bufferedFrames < RING_CAPACITY) return false;
        if (spanMs <= 0L || spanMs > maxGridSpanMs(pkg, activity)) return false;
        if (ScreenTextCompressor.isTextFirstPackage(pkg)) return false;
        if ("読書".equals(activity) || "勉強".equals(activity)) return false;
        return "ゲーム".equals(activity) || "動画".equals(activity) || motionScore >= GRID_MIN_MOTION;
    }

    static RoiBox selectLowConfidenceRoi(int frameW, int frameH, List<ScreenAccess.OcrLine> ocrLines,
                                         double hudDiff, double subtitleDiff, boolean userDetailQuery) {
        return selectLowConfidenceRoi(frameW, frameH, ocrLines, hudDiff, subtitleDiff, userDetailQuery, "");
    }

    static RoiBox selectLowConfidenceRoi(int frameW, int frameH, List<ScreenAccess.OcrLine> ocrLines,
                                         double hudDiff, double subtitleDiff,
                                         boolean userDetailQuery, String userQueryText) {
        if (frameW < ROI_MIN_W || frameH < 120) return null;

        // 1) Explicit union of low-confidence ML Kit OCR lines.
        if (ocrLines != null && !ocrLines.isEmpty()) {
            int minL = Integer.MAX_VALUE, minT = Integer.MAX_VALUE;
            int maxR = Integer.MIN_VALUE, maxB = Integer.MIN_VALUE;
            boolean found = false;
            for (ScreenAccess.OcrLine line : ocrLines) {
                if (line == null) continue;
                float c = line.confidence();
                if (c > 0f && Float.isFinite(c) && c < ROI_LOW_OCR_CONF) {
                    if (line.right() > line.left() && line.bottom() > line.top()) {
                        minL = Math.min(minL, line.left());
                        minT = Math.min(minT, line.top());
                        maxR = Math.max(maxR, line.right());
                        maxB = Math.max(maxB, line.bottom());
                        found = true;
                    }
                }
            }
            if (found) {
                int l = clamp(minL - ROI_PAD_PX, 0, frameW);
                int t = clamp(minT - ROI_PAD_PX, 0, frameH);
                int r = clamp(maxR + ROI_PAD_PX, 0, frameW);
                int b = clamp(maxB + ROI_PAD_PX, 0, frameH);
                if (r - l < ROI_MIN_W) {
                    int mid = (l + r) / 2;
                    l = clamp(mid - ROI_MIN_W / 2, 0, frameW - ROI_MIN_W);
                    r = l + ROI_MIN_W;
                }
                if (b - t < ROI_MIN_H) {
                    int mid = (t + b) / 2;
                    t = clamp(mid - ROI_MIN_H / 2, 0, frameH - ROI_MIN_H);
                    b = t + ROI_MIN_H;
                }
                long area = (long) (r - l) * (long) (b - t);
                long frameArea = (long) frameW * (long) frameH;
                if (r > l && b > t && area <= frameArea * ROI_MAX_AREA_RATIO) {
                    return new RoiBox(l, t, r, b, "OCR低信頼領域");
                }
            }
        }

        // 2) Explicit directional user detail query (e.g., "左上のHPいくつ？") before heuristic fallback.
        if (userDetailQuery && prefersTopHudBand(userQueryText)) {
            return topHudBand(frameW, frameH, "詳細要求(HUD)");
        }

        // 3) Subtitle band changed significantly with no OCR text detected there (e.g., decorative font).
        if (subtitleDiff >= ROI_MIN_BAND_DIFF && !hasOcrInBand(ocrLines, (int) (frameH * 0.72), frameH)) {
            return subtitleBand(frameW, frameH, "字幕帯");
        }

        // 4) Top HUD band changed significantly with no OCR text detected there.
        if (hudDiff >= ROI_MIN_BAND_DIFF && !hasOcrInBand(ocrLines, 0, (int) (frameH * 0.22))) {
            return topHudBand(frameW, frameH, "HUD帯");
        }

        // 5) Explicit user request asking about fine detail text (defaults to subtitle band).
        if (userDetailQuery) {
            return subtitleBand(frameW, frameH, "詳細要求");
        }
        return null;
    }

    static Plan decidePlan(boolean gridEnabled, boolean roiEnabled, String pkg, String activity,
                           int frameW, int frameH, List<ScreenAccess.OcrLine> ocrLines,
                           double hudDiff, double subtitleDiff, int bufferedFrames, long spanMs,
                           double motionScore, boolean userDetailQuery) {
        return decidePlan(gridEnabled, roiEnabled, pkg, activity, frameW, frameH, ocrLines,
                hudDiff, subtitleDiff, bufferedFrames, spanMs, motionScore, userDetailQuery, "");
    }

    static Plan decidePlan(boolean gridEnabled, boolean roiEnabled, String pkg, String activity,
                           int frameW, int frameH, List<ScreenAccess.OcrLine> ocrLines,
                           double hudDiff, double subtitleDiff, int bufferedFrames, long spanMs,
                           double motionScore, boolean userDetailQuery, String userQueryText) {
        if (roiEnabled) {
            RoiBox roi = selectLowConfidenceRoi(frameW, frameH, ocrLines, hudDiff, subtitleDiff,
                    userDetailQuery, userQueryText);
            if (roi != null) {
                return new Plan(CaptureMode.FULL_PLUS_ROI, roi,
                        "[下部ZOOM領域あり: " + roi.label() + "]", "OCR補完ROI(" + roi.label() + ")");
            }
        }
        if (shouldUse2x2Grid(gridEnabled, pkg, activity, bufferedFrames, spanMs, motionScore)) {
            return new Plan(CaptureMode.GRID_2X2, null,
                    "[2x2時系列グリッド: 1(最古)→2→3→4(最新)]", "適応的2x2グリッド");
        }
        return Plan.SINGLE;
    }

    static VisionImageEncoder.TargetSize computeFullPlusRoiSize(int srcW, int srcH, RoiBox roi,
                                                                VisionImageEncoder.Profile profile) {
        VisionImageEncoder.TargetSize base = VisionImageEncoder.computeSize(srcW, srcH, profile);
        int patch = switch (profile == null ? VisionImageEncoder.Profile.DEEPSEEK : profile) {
            case DEEPSEEK -> VisionImageEncoder.DEEPSEEK_PATCH;
            case QWEN, OPENAI -> VisionImageEncoder.QWEN_PATCH;
            case CLAUDE -> VisionImageEncoder.CLAUDE_PATCH;
            case GEMINI_LOW -> 16;
        };
        int maxH = switch (profile == null ? VisionImageEncoder.Profile.DEEPSEEK : profile) {
            case DEEPSEEK -> VisionImageEncoder.DEEPSEEK_MAX_EDGE;
            case CLAUDE -> VisionImageEncoder.CLAUDE_MAX_EDGE;
            default -> VisionImageEncoder.QWEN_MAX_EDGE;
        };
        int outW = base.width();
        int desiredExtra = Math.max(patch * 2, Math.min(patch * 3, (int) Math.round(outW * 0.22)));
        int outH = base.height() + desiredExtra;
        // Snap height up to patch boundary, capped at maxH.
        int rows = Math.max(2, Math.min(maxH / patch, (outH + patch - 1) / patch));
        outH = rows * patch;
        int cols = Math.max(1, outW / patch);
        int tokens = switch (profile == null ? VisionImageEncoder.Profile.DEEPSEEK : profile) {
            case DEEPSEEK -> Math.min(VisionImageEncoder.DEEPSEEK_MAX_TOKENS, cols * rows + rows + 2);
            case QWEN -> cols * rows + 2;
            case OPENAI -> (int) Math.round(cols * rows * 1.2);
            case CLAUDE -> cols * rows;
            case GEMINI_LOW -> VisionImageEncoder.GEMINI_LOW_TOKENS;
        };
        return new VisionImageEncoder.TargetSize(outW, outH, tokens);
    }

    /** Memory-bounded ring of 4 distinct thumbnails (<= 384px long edge, ~1 MB max). */
    static final class FrameRing {
        private record Thumb(Bitmap bitmap, long hash, long atMs) {}

        private String currentApp = "";
        private final ArrayDeque<Thumb> thumbs = new ArrayDeque<>(RING_CAPACITY);

        synchronized void clear() {
            for (Thumb t : thumbs) {
                if (t.bitmap() != null && !t.bitmap().isRecycled()) t.bitmap().recycle();
            }
            thumbs.clear();
            currentApp = "";
        }

        synchronized void push(String app, Bitmap src, long hash, long nowMs) {
            String normalized = app == null ? "" : app;
            if (!normalized.equals(currentApp)) {
                clear();
                currentApp = normalized;
            }
            if (src == null || src.isRecycled() || src.getWidth() < 4 || src.getHeight() < 4) return;
            Thumb last = thumbs.peekLast();
            if (last != null && hash != 0L && last.hash() != 0L
                    && Long.bitCount(last.hash() ^ hash) < GRID_MIN_HAMMING) {
                return;
            }
            int sw = src.getWidth(), sh = src.getHeight();
            int edge = Math.max(sw, sh);
            int dw = edge <= THUMB_MAX_EDGE ? sw : Math.max(1, sw * THUMB_MAX_EDGE / edge);
            int dh = edge <= THUMB_MAX_EDGE ? sh : Math.max(1, sh * THUMB_MAX_EDGE / edge);
            Bitmap copy;
            if (sw == dw && sh == dh) {
                copy = src.copy(Bitmap.Config.ARGB_8888, false);
            } else {
                copy = Bitmap.createScaledBitmap(src, dw, dh, true);
            }
            if (copy == null) return;
            while (thumbs.size() >= RING_CAPACITY) {
                Thumb evicted = thumbs.removeFirst();
                if (evicted.bitmap() != null && !evicted.bitmap().isRecycled()) evicted.bitmap().recycle();
            }
            thumbs.addLast(new Thumb(copy, hash, nowMs));
        }

        synchronized int count(String app) {
            return (app != null && app.equals(currentApp)) ? thumbs.size() : 0;
        }

        synchronized long spanMs(String app) {
            if (app == null || !app.equals(currentApp) || thumbs.size() < 2) return 0L;
            return Math.max(0L, thumbs.peekLast().atMs() - thumbs.peekFirst().atMs());
        }

        synchronized VisionImageEncoder.Encoded compose2x2(String app, int refW, int refH,
                                                           VisionImageEncoder.Profile profile) {
            if (app == null || !app.equals(currentApp) || thumbs.size() < RING_CAPACITY) return null;
            List<Thumb> list = new ArrayList<>(thumbs);
            VisionImageEncoder.TargetSize target = VisionImageEncoder.computeSize(refW, refH, profile);
            Bitmap out = Bitmap.createBitmap(target.width(), target.height(), Bitmap.Config.ARGB_8888);
            try {
                Canvas canvas = new Canvas(out);
                canvas.drawColor(Color.BLACK);
                Paint imgPaint = new Paint(Paint.FILTER_BITMAP_FLAG);
                int halfW = target.width() / 2;
                int halfH = target.height() / 2;
                Rect dst = new Rect();
                for (int i = 0; i < RING_CAPACITY; i++) {
                    Bitmap b = list.get(i).bitmap();
                    if (b == null || b.isRecycled()) return null;
                    int col = i % 2;
                    int row = i / 2;
                    int l = col * halfW;
                    int t = row * halfH;
                    int r = col == 1 ? target.width() : halfW;
                    int bt = row == 1 ? target.height() : halfH;
                    dst.set(l, t, r, bt);
                    canvas.drawBitmap(b, null, dst, imgPaint);
                    drawBadge(canvas, l + 4, t + 4, Integer.toString(i + 1));
                }
                Paint divider = new Paint();
                divider.setColor(Color.BLACK);
                divider.setStrokeWidth(2f);
                canvas.drawLine(halfW, 0, halfW, target.height(), divider);
                canvas.drawLine(0, halfH, target.width(), halfH, divider);
                GRID_2X2_COUNT.incrementAndGet();
                return encodeDirect(out, target.estimatedTokens());
            } finally {
                out.recycle();
            }
        }
    }

    static VisionImageEncoder.Encoded composeFullPlusRoi(Bitmap fullSrc, RoiBox roi,
                                                         VisionImageEncoder.Profile profile) {
        if (fullSrc == null || fullSrc.isRecycled() || roi == null) return null;
        int fw = fullSrc.getWidth(), fh = fullSrc.getHeight();
        VisionImageEncoder.TargetSize base = VisionImageEncoder.computeSize(fw, fh, profile);
        VisionImageEncoder.TargetSize target = computeFullPlusRoiSize(fw, fh, roi, profile);
        int outW = target.width();
        int outH = target.height();
        int topH = Math.max(48, Math.min(base.height(), outH - 48));
        int roiStripH = outH - topH;

        Bitmap out = Bitmap.createBitmap(outW, outH, Bitmap.Config.ARGB_8888);
        try {
            Canvas canvas = new Canvas(out);
            canvas.drawColor(Color.BLACK);
            Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
            int[] topFitted = fitCenteredRect(fw, fh, 0, 0, outW, topH);
            canvas.drawBitmap(fullSrc, null, new Rect(topFitted[0], topFitted[1], topFitted[2], topFitted[3]), paint);

            // Dark matte bottom strip + aspect-ratio-preserving centered ROI (never stretched horizontally).
            Paint matte = new Paint();
            matte.setColor(0xFF111111);
            canvas.drawRect(0, topH, outW, outH, matte);
            Rect srcRoi = new Rect(clamp(roi.left(), 0, fw), clamp(roi.top(), 0, fh),
                    clamp(roi.right(), 0, fw), clamp(roi.bottom(), 0, fh));
            if (srcRoi.width() > 0 && srcRoi.height() > 0 && roiStripH > 4) {
                int[] roiFitted = fitCenteredRect(srcRoi.width(), srcRoi.height(), 0, topH + 2, outW, roiStripH - 2);
                canvas.drawBitmap(fullSrc, srcRoi,
                        new Rect(roiFitted[0], roiFitted[1], roiFitted[2], roiFitted[3]), paint);
            }
            Paint divider = new Paint();
            divider.setColor(Color.BLACK);
            divider.setStrokeWidth(2f);
            canvas.drawLine(0, topH, outW, topH, divider);
            drawBadge(canvas, 4, topH + 4, "ZOOM");
            ROI_COMPOSITE_COUNT.incrementAndGet();
            return encodeDirect(out, target.estimatedTokens());
        } finally {
            out.recycle();
        }
    }

    static VisionImageEncoder.Encoded encodeStandaloneRoi(Bitmap fullSrc, RoiBox roi,
                                                          VisionImageEncoder.Profile profile) {
        if (fullSrc == null || fullSrc.isRecycled() || roi == null) return null;
        int fw = fullSrc.getWidth(), fh = fullSrc.getHeight();
        int l = clamp(roi.left(), 0, fw - 1);
        int t = clamp(roi.top(), 0, fh - 1);
        int r = clamp(roi.right(), l + 1, fw);
        int b = clamp(roi.bottom(), t + 1, fh);
        int cw = r - l, ch = b - t;
        Bitmap crop = Bitmap.createBitmap(fullSrc, l, t, cw, ch);
        int patch = profile == VisionImageEncoder.Profile.CLAUDE
                ? VisionImageEncoder.CLAUDE_PATCH : VisionImageEncoder.QWEN_PATCH;
        int dw = Math.max(patch, Math.min(ROI_MAX_W, ((Math.min(cw, ROI_MAX_W) + patch - 1) / patch) * patch));
        int dh = Math.max(patch, Math.min(ROI_MAX_H, ((Math.min(ch, ROI_MAX_H) + patch - 1) / patch) * patch));
        Bitmap resized = (cw == dw && ch == dh) ? crop : Bitmap.createScaledBitmap(crop, dw, dh, true);
        try {
            int estTokens = Math.max(16, (dw / patch) * (dh / patch) + 2);
            ROI_STANDALONE_COUNT.incrementAndGet();
            return encodeDirect(resized, estTokens);
        } finally {
            if (resized != crop) resized.recycle();
            crop.recycle();
        }
    }

    private static VisionImageEncoder.Encoded encodeDirect(Bitmap bitmap, int estimatedTokens) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        boolean ok = bitmap.compress(Bitmap.CompressFormat.WEBP_LOSSY, VisionImageEncoder.WEBP_QUALITY, out);
        String mime = "image/webp";
        if (!ok) {
            out.reset();
            bitmap.compress(Bitmap.CompressFormat.JPEG, 72, out);
            mime = "image/jpeg";
        }
        String b64 = Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP);
        return new VisionImageEncoder.Encoded("data:" + mime + ";base64," + b64,
                bitmap.getWidth(), bitmap.getHeight(), estimatedTokens);
    }

    private static void drawBadge(Canvas canvas, int x, int y, String label) {
        Paint bg = new Paint(Paint.ANTI_ALIAS_FLAG);
        bg.setColor(0xD9000000);
        Paint fg = new Paint(Paint.ANTI_ALIAS_FLAG);
        fg.setColor(Color.WHITE);
        fg.setTypeface(Typeface.DEFAULT_BOLD);
        fg.setTextSize(18f);
        float textW = fg.measureText(label);
        float padX = 6f;
        float boxW = textW + padX * 2f;
        float boxH = 24f;
        canvas.drawRoundRect(x, y, x + boxW, y + boxH, 4f, 4f, bg);
        canvas.drawText(label, x + padX, y + 18f, fg);
    }

    private static boolean hasOcrInBand(List<ScreenAccess.OcrLine> ocrLines, int yStart, int yEnd) {
        if (ocrLines == null || ocrLines.isEmpty()) return false;
        for (ScreenAccess.OcrLine line : ocrLines) {
            if (line == null || line.text() == null || line.text().isBlank()) continue;
            int cy = (line.top() + line.bottom()) / 2;
            if (cy >= yStart && cy <= yEnd) return true;
        }
        return false;
    }

    private static RoiBox subtitleBand(int frameW, int frameH, String label) {
        return new RoiBox(
                clamp((int) Math.round(frameW * 0.05), 0, frameW),
                clamp((int) Math.round(frameH * 0.72), 0, frameH),
                clamp((int) Math.round(frameW * 0.95), 0, frameW),
                clamp((int) Math.round(frameH * 0.98), 0, frameH),
                label);
    }

    private static RoiBox topHudBand(int frameW, int frameH, String label) {
        return new RoiBox(
                clamp((int) Math.round(frameW * 0.02), 0, frameW),
                clamp((int) Math.round(frameH * 0.02), 0, frameH),
                clamp((int) Math.round(frameW * 0.98), 0, frameW),
                clamp((int) Math.round(frameH * 0.24), 0, frameH),
                label);
    }

    private static int clamp(int v, int min, int max) {
        return Math.max(min, Math.min(max, v));
    }
}
