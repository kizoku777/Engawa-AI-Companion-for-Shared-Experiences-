package dev.engawa.dialogue;

/**
 * Deterministic fallback replanning policy (matches the Stage A MLP features / ontology).
 * A distilled ONNX model may replace decide(); safety overrides (user interrupt / deleted consent /
 * contradiction) remain deterministic and bounded.
 */
public final class SemanticDeltaReplanner {
    public enum Action { KEEP_ALL, PARTIAL_DISCARD, REGENERATE_NOW, WAIT }
    public record Delta(double semanticDelta, boolean userInterrupt, boolean deletedOrConsent, boolean contradiction,
                        boolean correction, double repetition, double importance, double novelty, double quiet,
                        double unknown, int pendingCandidates, double remainingBudgetFraction, int turnsSinceApi,
                        double arousal) {}
    public record Decision(Action action, boolean prepNextApi) {}

    public Decision decide(Delta d, Action modelHint) {
        if (d.userInterrupt() || d.deletedOrConsent() || d.contradiction()) return new Decision(Action.REGENERATE_NOW, true);
        if (d.pendingCandidates() == 0) {
            Action a = d.semanticDelta() > 0.35 ? Action.REGENERATE_NOW : Action.WAIT;
            return new Decision(a, d.semanticDelta() > 0.25 || d.importance() > 0.6);
        }
        Action action;
        if (modelHint != null) {
            action = modelHint;
            // safety clamps: never KEEP_ALL/WAIT on a large semantic change or correction; never regen on tiny delta
            if (d.semanticDelta() > 0.72 && action != Action.REGENERATE_NOW && action != Action.PARTIAL_DISCARD) action = Action.REGENERATE_NOW;
            if (d.correction() && action == Action.KEEP_ALL) action = Action.PARTIAL_DISCARD;
            if (d.semanticDelta() < 0.08 && d.repetition() < 0.3 && action == Action.REGENERATE_NOW) action = Action.KEEP_ALL;
        } else {
            if (d.semanticDelta() > 0.72) action = Action.REGENERATE_NOW;
            else if (d.semanticDelta() > 0.42 || d.correction()) action = Action.PARTIAL_DISCARD;
            else if (d.repetition() > 0.75) action = Action.PARTIAL_DISCARD;
            else action = Action.KEEP_ALL;
        }
        boolean prep = action == Action.REGENERATE_NOW || action == Action.PARTIAL_DISCARD
                || (d.pendingCandidates() <= 1 && d.remainingBudgetFraction() > 0.25 && d.semanticDelta() < 0.35);
        if (d.remainingBudgetFraction() < 0.08) prep = false;
        return new Decision(action, prep);
    }
    public Decision decide(Delta d) { return decide(d, null); }
}
