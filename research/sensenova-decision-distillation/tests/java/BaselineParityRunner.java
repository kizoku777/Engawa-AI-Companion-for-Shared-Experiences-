package dev.muse.plus;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/** Off-product parity harness: feeds exported fingerprints into main's pure-Java VisionEscalationFilter. */
public final class BaselineParityRunner {
    public static void main(String[] args) throws Exception {
        List<String> lines = Files.readAllLines(Path.of(args[0]), StandardCharsets.UTF_8);
        int i = 0;
        String source = "";
        VisionEscalationFilter filter = null;
        StringBuilder out = new StringBuilder();
        while (i < lines.size()) {
            String line = lines.get(i++).trim();
            if (line.isEmpty()) continue;
            if (line.startsWith("SEQ ")) {
                source = line.substring(4);
                filter = new VisionEscalationFilter(180);
                continue;
            }
            if (line.startsWith("FRAME ")) {
                String[] p = line.split(" ");
                int w = Integer.parseInt(p[1]), h = Integer.parseInt(p[2]);
                long dhash = Long.parseUnsignedLong(p[3], 16);
                boolean blackout = Boolean.parseBoolean(p[4]);
                int frame = Integer.parseInt(p[5]);
                String[] lv = lines.get(i++).trim().split(" ");
                float[] luma = new float[w * h];
                for (int k = 0; k < luma.length; k++) luma[k] = Float.parseFloat(lv[k]);
                String[] hv = lines.get(i++).trim().split(" ");
                float[] hist = new float[64];
                for (int k = 0; k < 64; k++) hist[k] = Float.parseFloat(hv[k]);
                var fp = new VisionEscalationFilter.Fingerprint(w, h, luma, hist, dhash, blackout);
                long now = frame * 12_000L;
                var d = filter.evaluate("app." + source, fp, now, 0);
                if (d.action() == VisionEscalationFilter.Action.ALLOW_VISION) filter.noteVisionSent(dhash, now);
                out.append(source).append('\t').append(frame).append('\t').append(d.action()).append('\n');
            }
        }
        System.out.print(out);
    }
}
