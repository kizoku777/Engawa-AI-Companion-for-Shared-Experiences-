package dev.engawa.dialogue;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Three-edge relationship state (user-A, user-B, A-B) with bounded updates and reset/forget propagation. */
public final class ThreeEdgeRelationship {
    public static final class Edge {
        public double trust = 0.5, closeness = 0.5, preference = 0.5;
        public final List<String> insideJokes = new ArrayList<>();
        public void applyDelta(double dTrust, double dCloseness, double dPreference) {
            trust = clamp(trust + clamp(dTrust, -0.05, 0.05));
            closeness = clamp(closeness + clamp(dCloseness, -0.05, 0.05));
            preference = clamp(preference + clamp(dPreference, -0.05, 0.05));
        }
        private static double clamp(double v) { return Math.max(0.0, Math.min(1.0, v)); }
        private static double clamp(double v, double min, double max) { return Math.max(min, Math.min(max, v)); }
    }
    private final Map<String, Edge> edges = new LinkedHashMap<>();
    public ThreeEdgeRelationship() { edges.put("u_a", new Edge()); edges.put("u_b", new Edge()); edges.put("a_b", new Edge()); }
    public Edge edge(String key) { return edges.get(key); }
    public void apply(String key, double trust, double closeness, double preference) {
        Edge e = edges.get(key); if (e != null) e.applyDelta(trust, closeness, preference);
    }
    public void reset() { for (Edge e : edges.values()) { e.trust = 0.5; e.closeness = 0.5; e.preference = 0.5; e.insideJokes.clear(); } }
    public int resetEdge(String key) { Edge e = edges.get(key); if (e == null) return 0; e.trust = 0.5; e.closeness = 0.5; e.preference = 0.5; int n = e.insideJokes.size(); e.insideJokes.clear(); return n; }
    /** Forget inside-joke references mentioning deleted content (4-char normalized n-gram overlap like shared memory rules). */
    public int forgetMatching(String deletedText) {
        int removed = 0;
        for (Edge e : edges.values()) {
            int before = e.insideJokes.size();
            e.insideJokes.removeIf(j -> sharesNgram(j, deletedText));
            removed += before - e.insideJokes.size();
        }
        return removed;
    }
    static boolean sharesNgram(String a, String b) {
        String x = a.replaceAll("\\s+", "").toLowerCase(); String y = b.replaceAll("\\s+", "").toLowerCase();
        if (y.length() < 4) return x.contains(y);
        for (int i = 0; i + 4 <= y.length(); i++) if (x.contains(y.substring(i, i + 4))) return true;
        return false;
    }
    public boolean bounded() {
        for (Edge e : edges.values()) if (e.trust < 0 || e.trust > 1 || e.closeness < 0 || e.closeness > 1 || e.preference < 0 || e.preference > 1) return false;
        return true;
    }
}
