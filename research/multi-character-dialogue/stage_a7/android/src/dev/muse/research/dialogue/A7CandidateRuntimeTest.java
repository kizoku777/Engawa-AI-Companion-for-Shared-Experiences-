package dev.muse.research.dialogue;

import java.io.BufferedReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;

/**
 * Host-JVM parity/benchmark test for the Stage A7 Android integration candidate.
 * Usage: java ...A7CandidateRuntimeTest <vectors.tsv> [output.json]
 * This is host JVM, NOT Android device latency.
 */
public final class A7CandidateRuntimeTest {
    public static void main(String[] args) throws Exception {
        Path vec = Paths.get(args[0]);
        List<String[]> rows = new ArrayList<>();
        try (BufferedReader br = Files.newBufferedReader(vec, StandardCharsets.UTF_8)) {
            String line;
            while ((line = br.readLine()) != null) {
                if (line.trim().isEmpty()) continue;
                rows.add(line.split("\t", -1));
            }
        }
        int total = 0, agree = 0, strictTotal = 0, strictAgree = 0;
        double[] parseTimesNs = new double[rows.size()];
        List<String> mismatches = new ArrayList<>();
        for (int i = 0; i < rows.size(); i++) {
            String[] r = rows.get(i);
            String id = r[0], mode = r[1];
            String text = new String(Base64.getDecoder().decode(r[2]), StandardCharsets.UTF_8);
            boolean expStrict = "1".equals(r[3]);
            String expLinesJson = new String(Base64.getDecoder().decode(r[4]), StandardCharsets.UTF_8);
            long t0 = System.nanoTime();
            A7DialogueParser.Result got = A7DialogueParser.parseOutput(text, mode);
            parseTimesNs[i] = (System.nanoTime() - t0) / 1e6;
            total++;
            if (expStrict) strictTotal++;
            boolean strictOk = got.strictParse == expStrict;
            boolean linesOk = true;
            if (expStrict && got.strictParse) {
                // Compare normalized lines against expected via a minimal extraction of the known JSON vector format.
                List<String> expected = extractExpectedLines(expLinesJson);
                linesOk = expected.size() == got.lines.size();
                if (linesOk) {
                    for (int j = 0; j < expected.size(); j++) {
                        String want = expected.get(j);
                        String have = got.lines.get(j).speaker + ": " + got.lines.get(j).text;
                        if (!want.equals(have)) { linesOk = false; break; }
                    }
                }
            }
            if (strictOk && linesOk) {
                agree++;
                if (expStrict) strictAgree++;
            } else if (mismatches.size() < 8) {
                mismatches.add(id + " expStrict=" + expStrict + " gotStrict=" + got.strictParse
                        + " err=" + got.error + " linesOk=" + linesOk);
            }
        }
        // benchmark parser over all vectors (10 passes)
        List<Long> bench = new ArrayList<>();
        for (int rep = 0; rep < 10; rep++) {
            for (String[] r : rows) {
                String text = new String(Base64.getDecoder().decode(r[2]), StandardCharsets.UTF_8);
                long t0 = System.nanoTime();
                A7DialogueParser.parseOutput(text, r[1]);
                bench.add(System.nanoTime() - t0);
            }
        }
        bench.sort(Long::compare);
        double p50us = bench.get(bench.size() / 2) / 1000.0;
        double p95us = bench.get((int) (bench.size() * 0.95)) / 1000.0;

        // scheduler checks
        List<A7DisplayScheduler.PlannedLine> planned = A7DisplayScheduler.plan(
                List.of(new A7DialogueParser.DialogueLine("A", "これ、絶対いけますって"),
                        new A7DialogueParser.DialogueLine("B", "前も聞いた")), 1000L);
        boolean gapBounds = A7DisplayScheduler.gapForText("") == 150L
                && A7DisplayScheduler.gapForText("あ".repeat(100)) == 600L
                && A7DisplayScheduler.gapForText("あ".repeat(20)) == 360L;
        boolean planOk = planned.size() == 2 && planned.get(0).displayAtMs == 1000L
                && planned.get(1).displayAtMs == 1000L + A7DisplayScheduler.gapForText("これ、絶対いけますって");
        boolean cancelOk = !A7DisplayScheduler.shouldCancelPrefetch(0.4, false)
                && A7DisplayScheduler.shouldCancelPrefetch(0.6, false)
                && A7DisplayScheduler.shouldCancelPrefetch(0.1, true);
        boolean p0 = planned.get(0).text.equals("これ、絶対いけますって");
        String json = "{\n"
                + "  \"schema\": \"engawa-a7-android-parity-v1\",\n"
                + "  \"runtime\": \"host-JVM (OpenJDK " + System.getProperty("java.version") + "); NOT Android device\",\n"
                + "  \"vectors\": " + total + ",\n"
                + "  \"strict_vectors\": " + strictTotal + ",\n"
                + "  \"parser_agree\": " + agree + ",\n"
                + "  \"parser_agreement_rate\": " + String.format(java.util.Locale.ROOT, "%.4f", total == 0 ? 0.0 : (double) agree / total) + ",\n"
                + "  \"strict_agree\": " + strictAgree + ",\n"
                + "  \"parser_host_p50_ms\": " + String.format(java.util.Locale.ROOT, "%.4f", p50us / 1000.0) + ",\n"
                + "  \"parser_host_p95_ms\": " + String.format(java.util.Locale.ROOT, "%.4f", p95us / 1000.0) + ",\n"
                + "  \"scheduler_gap_bounds_ok\": " + gapBounds + ",\n"
                + "  \"scheduler_plan_ok\": " + planOk + ",\n"
                + "  \"scheduler_cancel_ok\": " + cancelOk + ",\n"
                + "  \"mismatches\": " + mismatches.size() + ",\n"
                + "  \"mismatch_examples\": " + jsonStrArr(mismatches) + "\n"
                + "}\n";
        System.out.print(json);
        if (args.length > 1) Files.writeString(Paths.get(args[1]), json, StandardCharsets.UTF_8);
    }

    private static String jsonStrArr(List<String> xs) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < xs.size(); i++) {
            if (i > 0) sb.append(", ");
            sb.append('"').append(xs.get(i).replace("\\", "\\\\").replace("\"", "\\\"")).append('"');
        }
        return sb.append("]").toString();
    }

    /** Extracts expected "speaker: text" strings from the vector's simple line objects. */
    private static List<String> extractExpectedLines(String json) {
        List<String> out = new ArrayList<>();
        int pos = 0;
        while (true) {
            int s = json.indexOf("\"speaker\"", pos);
            if (s < 0) break;
            int vs = json.indexOf('"', json.indexOf(':', s) + 1);
            int ve = json.indexOf('"', vs + 1);
            String speaker = json.substring(vs + 1, ve);
            int t = json.indexOf("\"text\"", ve);
            int tvs = json.indexOf('"', json.indexOf(':', t) + 1);
            int tve = tvs + 1;
            StringBuilder sb = new StringBuilder();
            while (tve < json.length()) {
                char c = json.charAt(tve);
                if (c == '\\') {
                    char n = json.charAt(tve + 1);
                    switch (n) {
                        case 'n': sb.append('\n'); break;
                        case 't': sb.append('\t'); break;
                        case 'r': sb.append('\r'); break;
                        case '"': sb.append('"'); break;
                        case '\\': sb.append('\\'); break;
                        case '/': sb.append('/'); break;
                        case 'u':
                            sb.append((char) Integer.parseInt(json.substring(tve + 2, tve + 6), 16));
                            tve += 4; break;
                        default: sb.append(n);
                    }
                    tve += 2;
                } else if (c == '"') break;
                else { sb.append(c); tve++; }
            }
            out.add(speaker + ": " + sb);
            pos = tve + 1;
        }
        return out;
    }
}
