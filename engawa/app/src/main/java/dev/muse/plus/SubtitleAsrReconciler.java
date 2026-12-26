package dev.muse.plus;

import java.text.Normalizer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Pure-Java cross-correction engine aligning timestamped OCR subtitles and SenseVoice ASR segments (Phase 4).
 *
 * <p>Preserves raw pre-correction text and multiple candidates, supports Japanese NFKC/kana normalization
 * and glossary proper-noun refinement, detects conflicts honestly without merging contradictory text,
 * enforces app/work scoping, and drops confidential text via {@link Rules#confidential}.</p>
 */
final class SubtitleAsrReconciler {
    static final long ALIGN_WINDOW_MS = 2_500L;
    static final long SUBTITLE_TTL_MS = 10_000L;
    static final int MAX_SUBTITLES = 16;
    static final int MAX_GLOSSARY = 64;
    static final double CORROBORATED_THRESHOLD = 0.58;
    static final double CONFLICT_THRESHOLD = 0.28;

    enum Outcome {
        CORROBORATED,
        PROPER_NOUN_REFINED,
        CONFLICT,
        ASR_ONLY,
        SUBTITLE_ONLY
    }

    record SubtitleSpan(long capturedAtMs, String text, String normalized, double ocrConfidence) {}

    record Reconciled(Outcome outcome, String chosenText, String rawAsr, String rawSubtitle,
                      double similarity, List<String> candidates, boolean conflict) {
        boolean corroborated() {
            return outcome == Outcome.CORROBORATED || outcome == Outcome.PROPER_NOUN_REFINED;
        }
    }

    private String activeApp = "";
    private String activeWork = "";
    private final ArrayDeque<SubtitleSpan> subtitles = new ArrayDeque<>(MAX_SUBTITLES);
    private final LinkedHashSet<String> glossary = new LinkedHashSet<>();

    synchronized void bind(String app, String work) {
        String a = clean(app);
        String w = clean(work);
        if (!a.equals(activeApp) || !w.equals(activeWork)) {
            subtitles.clear();
            glossary.clear();
            activeApp = a;
            activeWork = w;
        }
    }

    synchronized void clear() {
        subtitles.clear();
        glossary.clear();
        activeApp = "";
        activeWork = "";
    }

    synchronized void recordSubtitle(String app, String work, long capturedAtMs, String rawText, double ocrConfidence) {
        if (rawText == null || rawText.isBlank()) return;
        String text = rawText.replaceAll("\\s+", " ").strip();
        if (text.isEmpty() || Rules.confidential(text)) return;
        bind(app, work);
        prune(capturedAtMs);
        String norm = normalizeJa(text);
        if (norm.length() < 2) return;
        // Deduplicate immediately repeated subtitle lines while refreshing timestamp.
        SubtitleSpan last = subtitles.peekLast();
        if (last != null && last.normalized().equals(norm)) {
            subtitles.removeLast();
        }
        while (subtitles.size() >= MAX_SUBTITLES) subtitles.removeFirst();
        subtitles.addLast(new SubtitleSpan(capturedAtMs, text, norm, ocrConfidence));
    }

    synchronized void recordGlossaryTerms(String app, String work, List<String> terms) {
        if (terms == null || terms.isEmpty()) return;
        bind(app, work);
        for (String term : terms) {
            if (term == null) continue;
            String t = term.strip();
            if (t.length() < 2 || t.length() > 32 || Rules.confidential(t)) continue;
            glossary.remove(t);
            while (glossary.size() >= MAX_GLOSSARY) {
                var it = glossary.iterator();
                if (it.hasNext()) { it.next(); it.remove(); }
            }
            glossary.add(t);
        }
    }

    synchronized Reconciled reconcileAsr(String app, String work, long startMs, long endMs, String rawAsrText) {
        String asr = rawAsrText == null ? "" : rawAsrText.replaceAll("\\s+", " ").strip();
        if (asr.isEmpty() || Rules.confidential(asr)) {
            return new Reconciled(Outcome.ASR_ONLY, "", "", "", 0.0, List.of(), false);
        }
        bind(app, work);
        long midMs = endMs > startMs ? (startMs + endMs) / 2L : Math.max(startMs, endMs);
        prune(Math.max(endMs, midMs));

        String asrNorm = normalizeJa(asr);
        List<String> candidates = new ArrayList<>();
        candidates.add(asr);

        // Step 1: Try proper-noun glossary refinement (preserves rawAsr and adds candidate).
        String glossaryRefined = refineWithGlossary(asr);
        boolean glossaryChanged = !glossaryRefined.equals(asr);
        if (glossaryChanged && !candidates.contains(glossaryRefined)) {
            candidates.add(glossaryRefined);
        }

        // Step 2: Find best temporally aligned OCR subtitle in [start - window, end + window].
        SubtitleSpan bestSub = null;
        double bestSim = -1.0;
        long lo = startMs - ALIGN_WINDOW_MS;
        long hi = endMs + ALIGN_WINDOW_MS;
        for (SubtitleSpan span : subtitles) {
            if (span.capturedAtMs() < lo || span.capturedAtMs() > hi) continue;
            double sim = similarity(asrNorm, span.normalized());
            if (sim > bestSim) {
                bestSim = sim;
                bestSub = span;
            }
        }

        if (bestSub == null) {
            if (glossaryChanged) {
                return new Reconciled(Outcome.PROPER_NOUN_REFINED, glossaryRefined, asr, "", 0.0,
                        List.copyOf(candidates), false);
            }
            return new Reconciled(Outcome.ASR_ONLY, asr, asr, "", 0.0, List.copyOf(candidates), false);
        }

        if (!candidates.contains(bestSub.text())) {
            candidates.add(bestSub.text());
        }

        if (bestSim >= CORROBORATED_THRESHOLD) {
            // Prefer OCR surface form when it carries more specific kanji/katakana/latin orthography
            // (typical when SenseVoice outputs hiragana/homophone vs crisp subtitle kanji).
            String preferred = preferSurfaceForm(glossaryChanged ? glossaryRefined : asr, bestSub.text(), bestSub.ocrConfidence());
            if (!candidates.contains(preferred)) candidates.add(preferred);
            return new Reconciled(Outcome.CORROBORATED, preferred, asr, bestSub.text(), bestSim,
                    List.copyOf(candidates), false);
        }

        // Genuine low-overlap conflict inside the same time window: keep BOTH candidates separately.
        if (bestSim < CONFLICT_THRESHOLD && asrNorm.length() >= 4 && bestSub.normalized().length() >= 4) {
            return new Reconciled(Outcome.CONFLICT, glossaryChanged ? glossaryRefined : asr,
                    asr, bestSub.text(), bestSim, List.copyOf(candidates), true);
        }

        // Ambiguous middle similarity: keep ASR (or glossary-refined form) without overwriting.
        return new Reconciled(glossaryChanged ? Outcome.PROPER_NOUN_REFINED : Outcome.ASR_ONLY,
                glossaryChanged ? glossaryRefined : asr, asr, bestSub.text(), bestSim,
                List.copyOf(candidates), false);
    }

    /** Japanese NFKC + katakana-to-hiragana + lowercase + punctuation removal for robust matching. */
    static String normalizeJa(String raw) {
        if (raw == null || raw.isEmpty()) return "";
        String nfkc = Normalizer.normalize(raw, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT);
        StringBuilder out = new StringBuilder(nfkc.length());
        for (int i = 0; i < nfkc.length(); i++) {
            char c = nfkc.charAt(i);
            // Fold full-width katakana (ァ..ヶ) to hiragana (ぁ..ゖ).
            if (c >= '\u30A1' && c <= '\u30F6') {
                c = (char) (c - 0x60);
            }
            if (Character.isLetterOrDigit(c) || c == 'ー') {
                out.append(c);
            }
        }
        return out.toString();
    }

    /** Dice bigram similarity in [0, 1] (falls back to unigram overlap for 1-char strings). */
    static double similarity(String normA, String normB) {
        if (normA == null || normB == null || normA.isEmpty() || normB.isEmpty()) return 0.0;
        if (normA.equals(normB)) return 1.0;
        if (normA.length() < 2 || normB.length() < 2) {
            return normA.contains(normB) || normB.contains(normA) ? 0.5 : 0.0;
        }
        Set<String> bigA = bigrams(normA);
        Set<String> bigB = bigrams(normB);
        int inter = 0;
        for (String g : bigA) {
            if (bigB.contains(g)) inter++;
        }
        return (2.0 * inter) / (bigA.size() + bigB.size());
    }

    private static Set<String> bigrams(String s) {
        Set<String> out = new LinkedHashSet<>();
        for (int i = 0; i + 1 < s.length(); i++) {
            out.add(s.substring(i, i + 2));
        }
        return out;
    }

    private String refineWithGlossary(String asr) {
        String refined = asr;
        String asrNorm = normalizeJa(asr);
        for (String term : glossary) {
            if (refined.contains(term)) continue;
            String termNorm = normalizeJa(term);
            if (termNorm.length() < 2) continue;
            // Exact normalized match (e.g., katakana/hiragana/width mismatch on a proper noun).
            if (asrNorm.contains(termNorm)) {
                String replaced = replaceNormalizedSpan(refined, termNorm, term);
                if (!replaced.equals(refined)) refined = replaced;
            }
        }
        return refined;
    }

    private static String replaceNormalizedSpan(String text, String targetNorm, String canonical) {
        // Walk character ranges mapping normalized positions back to raw substring indices.
        int n = text.length();
        for (int start = 0; start < n; start++) {
            if (normalizeJa(String.valueOf(text.charAt(start))).isEmpty()) continue;
            for (int end = start + 1; end <= Math.min(n, start + targetNorm.length() + 4); end++) {
                String subNorm = normalizeJa(text.substring(start, end));
                if (subNorm.equals(targetNorm)) {
                    return text.substring(0, start) + canonical + text.substring(end);
                }
                if (subNorm.length() > targetNorm.length()) break;
            }
        }
        return text;
    }

    private static String preferSurfaceForm(String asr, String subtitle, double ocrConf) {
        if (ocrConf >= 0.0 && ocrConf < 0.55) return asr;
        return specificityScore(subtitle) > specificityScore(asr) ? subtitle : asr;
    }

    private static int specificityScore(String s) {
        int score = 0;
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            Character.UnicodeBlock blk = Character.UnicodeBlock.of(c);
            if (blk == Character.UnicodeBlock.CJK_UNIFIED_IDEOGRAPHS) score += 2;
            else if (blk == Character.UnicodeBlock.KATAKANA) score += 1;
            else if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')) score += 1;
        }
        return score;
    }

    private void prune(long nowMs) {
        while (!subtitles.isEmpty()) {
            SubtitleSpan head = subtitles.peekFirst();
            if (nowMs - head.capturedAtMs() > SUBTITLE_TTL_MS || head.capturedAtMs() > nowMs + ALIGN_WINDOW_MS) {
                subtitles.removeFirst();
            } else {
                break;
            }
        }
    }

    private static String clean(String v) {
        return v == null ? "" : v.strip();
    }
}
