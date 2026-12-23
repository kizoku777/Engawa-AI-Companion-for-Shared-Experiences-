package dev.muse.research.dialogue;

import java.io.BufferedReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Host-JVM verification/benchmark for the A7.2 Android integration candidate. NOT Android device. */
public final class A72CandidateRuntimeTest {
    static class Vec { String id, mode, fmt, text, expLines; boolean expStrict; }
    static class UCase { String id, utt, expType, gotType, expPrio, gotPrio, action, expRR, expCP, expMax, expST, expSup; }
    public static void main(String[] args) throws Exception {
        Path vecPath = Paths.get(args[0]);
        Path userPath = Paths.get(args[1]);
        Path outPath = args.length > 2 ? Paths.get(args[2]) : null;
        List<Vec> vecs = new ArrayList<>();
        try (BufferedReader br = Files.newBufferedReader(vecPath, StandardCharsets.UTF_8)) {
            String ln; while ((ln = br.readLine()) != null) {
                if (ln.trim().isEmpty()) continue;
                String[] r = ln.split("\t", -1);
                Vec v = new Vec(); v.id=r[0]; v.mode=r[1]; v.fmt=r[2];
                v.text = new String(Base64.getDecoder().decode(r[3]), StandardCharsets.UTF_8);
                v.expStrict = "1".equals(r[4]);
                v.expLines = new String(Base64.getDecoder().decode(r[5]), StandardCharsets.UTF_8);
                vecs.add(v);
            }
        }
        Map<String, Map<String,Integer>> byFmt = new LinkedHashMap<>();
        int agree=0, strictTotal=0, strictAgree=0, mismatches=0;
        List<String> mismatchEx = new ArrayList<>();
        for (Vec v : vecs) {
            A72FormatParser.Result got = A72FormatParser.parseOutput(v.text, v.mode, v.fmt);
            boolean ok = got.strictParse == v.expStrict;
            if (ok && v.expStrict) {
                List<String> exp = extractExpectedLines(v.expLines);
                ok = exp.size() == got.lines.size();
                if (ok) for (int i=0; i<exp.size(); i++) {
                    String have = got.lines.get(i).speaker + ": " + got.lines.get(i).text;
                    if (!exp.get(i).equals(have)) { ok = false; break; }
                }
            }
            Map<String,Integer> bm = byFmt.computeIfAbsent(v.fmt, k -> new LinkedHashMap<>());
            bm.put("total", bm.getOrDefault("total",0)+1);
            if (ok) bm.put("agree", bm.getOrDefault("agree",0)+1);
            if (v.expStrict) { strictTotal++; if (ok) strictAgree++; }
            if (ok) agree++; else { mismatches++; if (mismatchEx.size()<8) mismatchEx.add(v.id+" expStrict="+v.expStrict+" got="+got.strictParse+" err="+got.error); }
        }
        // streaming incremental tests
        A72IncrementalParser inc = new A72IncrementalParser("pipe", "duo");
        List<A7DialogueParser.DialogueLine> none = inc.feed("A|や");
        boolean partialBuffered = none.isEmpty() && inc.lines.isEmpty();
        List<A7DialogueParser.DialogueLine> one = inc.feed("あ\nB|どう");
        boolean firstComplete = one.size()==1 && one.get(0).text.equals("やあ");
        List<A7DialogueParser.DialogueLine> two = inc.feed("も\n");
        boolean secondComplete = two.size()==1 && two.get(0).text.equals("どうも");
        A72IncrementalParser incSingle = new A72IncrementalParser("pipe", "single");
        incSingle.feed("B|だめ\n");
        boolean singleRejectsB = incSingle.lines.isEmpty() && incSingle.error != null;
        A72IncrementalParser incEnd = new A72IncrementalParser("stream_end", "duo");
        incEnd.feed("A|やあ\nEND\n");
        boolean endStops = incEnd.lines.size()==1 && incEnd.done;
        A72IncrementalParser incFlush = new A72IncrementalParser("pipe", "duo");
        incFlush.feed("A|いち\nB|に");
        List<A7DialogueParser.DialogueLine> flushed = incFlush.flush();
        boolean eofFlush = flushed.size()==1 && flushed.get(0).text.equals("に") && incFlush.lines.size()==2 && incFlush.error==null;
        A72IncrementalParser incFlushEnd = new A72IncrementalParser("stream_end", "duo");
        incFlushEnd.feed("A|いち\nEND");
        List<A7DialogueParser.DialogueLine> flushedEnd = incFlushEnd.flush();
        boolean eofFlushEnd = flushedEnd.isEmpty() && incFlushEnd.done && incFlushEnd.lines.size()==1 && incFlushEnd.error==null;
        boolean incrementalOk = partialBuffered && firstComplete && secondComplete && singleRejectsB && endStops && eofFlush && eofFlushEnd;

        // user arbiter cases
        List<UCase> ucs = new ArrayList<>();
        try (BufferedReader br = Files.newBufferedReader(userPath, StandardCharsets.UTF_8)) {
            String ln; while ((ln = br.readLine()) != null) {
                if (ln.trim().isEmpty()) continue;
                String[] r = ln.split("\t", -1);
                UCase u = new UCase(); u.id=r[0]; u.utt=new String(Base64.getDecoder().decode(r[1]), StandardCharsets.UTF_8);
                u.expType=r[2]; u.gotType=r[3]; u.expPrio=r[4]; u.gotPrio=r[5]; u.action=r[6];
                u.expRR=r[7]; u.expCP=r[8]; u.expMax=r[9]; u.expST=r[10]; u.expSup=r[11]; ucs.add(u);
            }
        }
        A72UserArbiter arb = new A72UserArbiter();
        int arbClassOk=0, arbDecisionOk=0; List<String> arbMiss = new ArrayList<>();
        for (UCase u : ucs) {
            String gotType = arb.classify(u.utt);
            A72UserArbiter.Decision d = arb.decide(u.utt);
            boolean cok = gotType.equals(u.expType) && gotType.equals(u.gotType);
            boolean dok = d.priority.equals(u.gotPrio) && d.action.equals(u.action)
                    && (d.respondRequired? "1":"0").equals(u.expRR) && (d.cancelPrefetch? "1":"0").equals(u.expCP)
                    && String.valueOf(d.maxLines).equals(u.expMax) && (d.stopConversation? "1":"0").equals(u.expST)
                    && (d.suppressApiCall? "1":"0").equals(u.expSup) && d.firstLineDirectAnswer == expFDDummy(u);
            if (cok) arbClassOk++;
            if (cok && dok) arbDecisionOk++; else if (arbMiss.size()<8) arbMiss.add(u.id+" expType="+u.expType+" got="+gotType+" action="+d.action+" expAction="+u.action);
        }
        // scheduler checks
        boolean gapBounds = A7DisplayScheduler.gapForText("")==150L && A7DisplayScheduler.gapForText("あ".repeat(100))==600L
                && A7DisplayScheduler.gapForText("あ".repeat(20))==360L;
        List<A7DisplayScheduler.PlannedLine> planned = A7DisplayScheduler.plan(List.of(
                new A7DialogueParser.DialogueLine("A","これ、絶対いけますって"),
                new A7DialogueParser.DialogueLine("B","前も聞いた")), 1000L);
        boolean planOk = planned.size()==2 && planned.get(0).displayAtMs==1000L
                && planned.get(1).displayAtMs==1000L + A7DisplayScheduler.gapForText("これ、絶対いけますって");
        boolean cancelOk = !A7DisplayScheduler.shouldCancelPrefetch(0.4,false) && A7DisplayScheduler.shouldCancelPrefetch(0.6,false)
                && A7DisplayScheduler.shouldCancelPrefetch(0.1,true);
        // timing benchmark parser
        List<Long> bt = new ArrayList<>();
        for (int rep=0; rep<10; rep++) for (Vec v : vecs) {
            long t0=System.nanoTime(); A72FormatParser.parseOutput(v.text, v.mode, v.fmt); bt.add(System.nanoTime()-t0);
        }
        bt.sort(Long::compare);
        double p50us = bt.get(bt.size()/2)/1000.0; double p95us = bt.get((int)(bt.size()*0.95))/1000.0;
        StringBuilder sb = new StringBuilder();
        sb.append("{\n  \"schema\": \"engawa-a72-android-parity-v1\",\n");
        sb.append("  \"runtime\": \"host-JVM OpenJDK ").append(System.getProperty("java.version")).append(" (NOT Android device)\",\n");
        sb.append("  \"vectors\": ").append(vecs.size()).append(",\n");
        sb.append("  \"strict_vectors\": ").append(strictTotal).append(",\n");
        sb.append("  \"parser_agree\": ").append(agree).append(",\n");
        sb.append("  \"parser_agreement_rate\": ").append(String.format(java.util.Locale.ROOT,"%.4f", vecs.isEmpty()?0.0:(double)agree/vecs.size())).append(",\n");
        sb.append("  \"strict_agree\": ").append(strictAgree).append(",\n");
        sb.append("  \"mismatches\": ").append(mismatches).append(",\n");
        sb.append("  \"mismatch_examples\": ").append(jsonArr(mismatchEx)).append(",\n");
        sb.append("  \"by_format\": {");
        int fi=0; for (Map.Entry<String,Map<String,Integer>> e : byFmt.entrySet()) { if (fi++>0) sb.append(", "); sb.append("\"").append(e.getKey()).append("\": \"").append(e.getValue().get("agree")).append("/").append(e.getValue().get("total")).append("\""); }
        sb.append("},\n");
        sb.append("  \"parser_host_p50_ms\": ").append(String.format(java.util.Locale.ROOT,"%.4f", p50us/1000.0)).append(",\n");
        sb.append("  \"parser_host_p95_ms\": ").append(String.format(java.util.Locale.ROOT,"%.4f", p95us/1000.0)).append(",\n");
        sb.append("  \"incremental_streaming_ok\": ").append(incrementalOk).append(",\n");
        sb.append("  \"incremental_partial_buffered\": ").append(partialBuffered).append(",\n");
        sb.append("  \"incremental_first_complete_ok\": ").append(firstComplete).append(",\n");
        sb.append("  \"incremental_single_rejects_B\": ").append(singleRejectsB).append(",\n");
        sb.append("  \"incremental_end_marker_ok\": ").append(endStops).append(",\n");
        sb.append("  \"incremental_eof_flush_ok\": ").append(eofFlush).append(",\n");
        sb.append("  \"incremental_eof_flush_stream_end_ok\": ").append(eofFlushEnd).append(",\n");
        sb.append("  \"user_cases\": ").append(ucs.size()).append(",\n");
        sb.append("  \"user_classify_agree\": ").append(arbClassOk).append(",\n");
        sb.append("  \"user_decision_agree\": ").append(arbDecisionOk).append(",\n");
        sb.append("  \"user_mismatch_examples\": ").append(jsonArr(arbMiss)).append(",\n");
        sb.append("  \"scheduler_gap_bounds_ok\": ").append(gapBounds).append(",\n");
        sb.append("  \"scheduler_plan_ok\": ").append(planOk).append(",\n");
        sb.append("  \"scheduler_cancel_ok\": ").append(cancelOk).append("\n}\n");
        String json = sb.toString();
        System.out.print(json);
        if (outPath != null) Files.writeString(outPath, json, StandardCharsets.UTF_8);
    }
    private static boolean expFDDummy(UCase u) { return u.action.equals("acknowledge_stop") || u.action.equals("respond_now"); }
    private static String jsonArr(List<String> xs) {
        StringBuilder sb = new StringBuilder("[");
        for (int i=0;i<xs.size();i++) { if (i>0) sb.append(", "); sb.append("\"").append(xs.get(i).replace("\\","\\\\").replace("\"","\\\"")).append("\""); }
        return sb.append("]").toString();
    }
    private static List<String> extractExpectedLines(String json) {
        List<String> out = new ArrayList<>(); int pos=0;
        while (true) {
            int s = json.indexOf("\"speaker\"", pos); if (s < 0) break;
            int vs = json.indexOf('"', json.indexOf(':', s)+1); int ve = json.indexOf('"', vs+1);
            String sp = json.substring(vs+1, ve);
            int t = json.indexOf("\"text\"", ve); int tvs = json.indexOf('"', json.indexOf(':', t)+1); int j = tvs+1;
            StringBuilder tx = new StringBuilder();
            while (j < json.length()) {
                char c = json.charAt(j);
                if (c=='\\') { char n=json.charAt(j+1); switch(n){case 'n':tx.append('\n');break;case 't':tx.append('\t');break;case 'r':tx.append('\r');break;case '"':tx.append('"');break;case '\\':tx.append('\\');break;case '/':tx.append('/');break;case 'u':tx.append((char)Integer.parseInt(json.substring(j+2,j+6),16)); j+=4; break; default: tx.append(n);} j+=2; }
                else if (c=='"') break; else { tx.append(c); j++; }
            }
            out.add(sp + ": " + tx); pos = j+1;
        }
        return out;
    }
}
