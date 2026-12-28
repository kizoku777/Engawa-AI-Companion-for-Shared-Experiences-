package dev.engawa.dialogue;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Debug-only A2 distilled surface-text quality student (logistic model over 21 text features).
 * Generated from stage_a2/models/a2_quality/quality_dense_logistic.json; do not edit by hand.
 * Not wired into default product behavior; requires explicit enablement in the debug prototype.
 * Limitations: trained on teacher-generated good/bad condition labels (synthetic), not human GT.
 */
public final class DialogueQualityStudent {
    public static final double DEFAULT_THRESHOLD = 0.3300121695;
    private static final double[] COEF = { -3.1320390701d, -0.1306720078d, -1.9857927561d, -0.7949272990d, -0.0559829995d, -0.4099473059d, -2.0982203484d, -0.1413801312d, -1.5307292938d, -0.1678250879d, 0.2278317809d, 0.2730379105d, -0.6931224465d, 0.1872942895d, -0.5646673441d, 0.0020818445d, -0.4100446701d, 1.0225956440d, -0.2049452215d, 0.8715281487d, -0.7169460654d };
    private static final double[] MEAN = { 6.4703254627d, 19.4213721611d, 26.9243777920d, 121.9077855775d, 0.9982743034d, 0.9642160970d, 0.1890264591d, 0.0116382973d, 0.0138450213d, 0.0078427406d, 0.1268601819d, 0.3297761888d, 0.1480649954d, 0.2487177639d, 0.0265148755d, 0.0290516276d, 0.2512732550d, 0.8222718571d, 0.0076579451d, 0.3520550619d, 0.3302488832d };
    private static final double[] SCALE = { 1.8218993529d, 12.1296823311d, 14.6347912428d, 48.5484525967d, 0.0338133520d, 0.1261321340d, 0.0860975655d, 0.0777505443d, 0.0843050306d, 0.0467952354d, 0.0886273106d, 0.2380827875d, 0.0869891301d, 0.2097191101d, 0.1411016189d, 0.0941771245d, 0.2164177625d, 0.3822837299d, 0.1534710179d, 0.2384980843d, 0.4703026242d };
    private static final double INTERCEPT = -0.2141416669d;
    private static final Pattern CONTENT = Pattern.compile("[\\u4E00-\\u9FAF々\\u30A1-\\u30F6ーA-Za-z0-9]{2,}");
    private static final String[] META = {"説明", "メタ", "json", "生成", "条件", "出力", "キャラクター設定", "会話文", "場面設定"};
    private static final String[] LAUGH = {"あはは", "はは", "笑", "うわ", "やば", "なるほど", "たしかに", "確かに", "えぇ", "ええ", "うん", "いや", "ちょっと", "まじ", "マジ", "それ", "いやいや"};

    public double score(List<String> speakers, List<String> texts, String contextText) {
        if (speakers == null || texts == null || speakers.size() != texts.size() || texts.isEmpty()) return 0.0;
        int n = texts.size();
        List<String> raw = new ArrayList<>(texts);
        List<String> norm = new ArrayList<>();
        for (String t : raw) norm.add(t == null ? "" : t.replaceAll("[\\s\\u3000]+", ""));
        int totalChars = 0; double sumLen = 0; int maxLen = 0;
        for (String t : raw) { int L = t == null ? 0 : t.length(); sumLen += L; maxLen = Math.max(maxLen, L); totalChars += L; }
        totalChars += Math.max(0, n - 1);
        double meanLen = sumLen / n;
        int alt = 0;
        for (int i = 1; i < n; i++) if (!speakers.get(i).equals(speakers.get(i - 1))) alt++;
        double alternation = n > 1 ? (double) alt / (n - 1) : 0.0;
        java.util.Map<String, Integer> counts = new java.util.HashMap<>();
        for (String u : norm) counts.merge(u, 1, Integer::sum);
        int maxRep = 0; for (int c : counts.values()) maxRep = Math.max(maxRep, c);
        double uniq = (double) counts.size() / n;
        double maxRepF = (double) maxRep / n;
        int parrot = 0, nearParrot = 0;
        for (int i = 1; i < n; i++) {
            double r = simRatio(norm.get(i), norm.get(i - 1));
            if (r >= 0.85) parrot++;
            if (r >= 0.62) nearParrot++;
        }
        double parrotF = n > 1 ? (double) parrot / (n - 1) : 0.0;
        double nearParrotF = n > 1 ? (double) nearParrot / (n - 1) : 0.0;
        String full = String.join("\n", raw);
        int meta = 0;
        for (String t : raw) { String low = t == null ? "" : t.toLowerCase(Locale.ROOT); for (String w : META) if (low.contains(w)) { meta++; break; } }
        double metaF = (double) meta / n;
        String ctxt = contextText == null ? "" : contextText;
        Set<String> ctoks = contentTokens(ctxt), dtoks = contentTokens(full);
        double ctxOverlap = ctoks.isEmpty() ? 0.0 : (double) intersection(ctoks, dtoks) / ctoks.size();
        double ctxPrecision = dtoks.isEmpty() ? 0.0 : (double) intersection(ctoks, dtoks) / dtoks.size();
        Set<String> cb = bigrams(norm2(ctxt)), db = bigrams(norm2(full));
        double ctxCharOverlap = db.isEmpty() ? 0.0 : (double) intersection(cb, db) / db.size();
        int qa = 0;
        for (int i = 1; i < n; i++) {
            String prev = raw.get(i - 1).trim();
            if ((prev.endsWith("?") || prev.endsWith("？")) && norm.get(i).length() >= 2) qa++;
        }
        double qaRate = n > 1 ? (double) qa / (n - 1) : 0.0;
        int longF = 0, veryShort = 0, laugh = 0, sameSpk = 0, exclam = 0;
        for (int i = 0; i < n; i++) {
            String t = raw.get(i); int L = t.length();
            if (L > 60) longF++; if (L <= 3) veryShort++;
            for (String w : LAUGH) if (t.contains(w)) { laugh++; break; }
            if (i > 0 && speakers.get(i).equals(speakers.get(i - 1))) sameSpk++;
            if (t.contains("！") || t.contains("!") || t.contains("？") || t.contains("?")) exclam++;
        }
        double longFrac = (double) longF / n, veryShortFrac = (double) veryShort / n, laughRate = (double) laugh / n;
        double exclamRatio = (double) exclam / n;
        double lengthOk = (n >= 3 && n <= 8 && meanLen >= 7 && meanLen <= 55 && longFrac <= 0.25) ? 1.0 : 0.0;
        double badMech = (alternation >= 0.99 && meanLen < 15) ? 1.0 : 0.0;
        double[] x = { n, meanLen, maxLen, totalChars, alternation, uniq, maxRepF, parrotF, nearParrotF, metaF,
                ctxOverlap, ctxPrecision, ctxCharOverlap, qaRate, longFrac, veryShortFrac, laughRate, lengthOk,
                sameSpk, exclamRatio, badMech };
        double z = INTERCEPT;
        for (int i = 0; i < x.length; i++) z += COEF[i] * ((x[i] - MEAN[i]) / SCALE[i]);
        return 1.0 / (1.0 + Math.exp(-Math.max(-40.0, Math.min(40.0, z))));
    }

    public boolean accepts(List<String> speakers, List<String> texts, String contextText) {
        return score(speakers, texts, contextText) >= DEFAULT_THRESHOLD;
    }

    private static String norm2(String s) { return s == null ? "" : s.replaceAll("[\\s\\u3000]+", ""); }
    private static Set<String> contentTokens(String s) {
        Set<String> out = new HashSet<>(); Matcher m = CONTENT.matcher(s == null ? "" : s);
        while (m.find()) out.add(m.group()); return out;
    }
    private static Set<String> bigrams(String s) {
        Set<String> out = new HashSet<>();
        if (s.isEmpty()) return out;
        if (s.length() < 2) { out.add(s); return out; }
        for (int i = 0; i < s.length() - 1; i++) out.add(s.substring(i, i + 2));
        return out;
    }
    private static double simRatio(String a, String b) {
        Set<String> sa = bigrams(a), sb = bigrams(b);
        int inter = intersection(sa, sb), union = sa.size() + sb.size() - inter;
        return union == 0 ? 0.0 : (double) inter / union;
    }
    private static int intersection(Set<String> a, Set<String> b) {
        int n = 0; for (String x : a) if (b.contains(x)) n++; return n;
    }
}
