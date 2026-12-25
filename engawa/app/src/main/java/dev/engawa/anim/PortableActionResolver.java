package dev.engawa.anim;

import java.util.ArrayList;
import java.util.List;

/** Resolves legacy semantic action IDs through a pack's motions/fallback table (never character-specific Java). */
public final class PortableActionResolver {
    private PortableActionResolver() {}

    public static final class Resolution {
        public final String requestedId, resolvedId, expression;
        public final CharacterPack.Motion motion;
        public final boolean direct, fallbackUsed, expressionOnly;
        Resolution(String requestedId, String resolvedId, CharacterPack.Motion motion, String expression,
                   boolean direct, boolean expressionOnly) {
            this.requestedId = requestedId == null ? "" : requestedId;
            this.resolvedId = resolvedId;
            this.motion = motion;
            this.expression = expression;
            this.direct = direct;
            this.fallbackUsed = !direct;
            this.expressionOnly = expressionOnly;
        }
    }

    /** Resolve a semantic action ID; unknown IDs never throw and use pack fallback chains. */
    public static Resolution resolve(CharacterPack pack, String actionId) {
        if (pack == null) return null;
        if (actionId != null && pack.motions.containsKey(actionId)) {
            CharacterPack.Motion m = pack.motions.get(actionId);
            return new Resolution(actionId, actionId, m, m.emotion, true, false);
        }
        List<String> chain = new ArrayList<>();
        if (actionId != null && pack.fallbackOverrides.containsKey(actionId)) {
            chain.addAll(pack.fallbackOverrides.get(actionId));
        }
        chain.addAll(pack.defaultFallback);
        for (String cand : chain) {
            if (pack.motions.containsKey(cand)) {
                CharacterPack.Motion m = pack.motions.get(cand);
                return new Resolution(actionId, cand, m, m.emotion, false, false);
            }
        }
        // Expression-only fallback stage: no rig motion, only a pack-defined expression (e.g. "idle").
        for (String cand : chain) {
            if (pack.expressions.containsKey(cand)) {
                return new Resolution(actionId, cand, null, cand, false, true);
            }
        }
        return null;
    }

    /** Canonical pack expression style for a raw expression token: direct, alias, fallback then default. */
    public static String resolveExpressionStyle(CharacterPack pack, String style) {
        if (pack == null) return "idle";
        if (style != null) {
            if (pack.expressions.containsKey(style)) return style;
            String alias = pack.expressionAliases.get(style);
            if (alias != null && pack.expressions.containsKey(alias)) return alias;
        }
        if (pack.expressions.containsKey(pack.fallbackExpression)) return pack.fallbackExpression;
        return pack.defaultExpression;
    }

    /** Resolve an expression alias/style to a pack texture id; unknown falls back to the pack default. */
    public static String resolveExpressionTexture(CharacterPack pack, String style) {
        if (pack == null) return null;
        return pack.expressions.get(resolveExpressionStyle(pack, style));
    }

    /** Applies a resolved motion to the shared rig with pack-defined parameters (no-op on unknown/expression-only). */
    public static Resolution apply(CharacterPack pack, CharacterRigState rig, String actionId, Integer variation,
                                   boolean withEmotion) {
        if (rig == null) return null;
        Resolution res = resolve(pack, actionId);
        if (res == null) return null;
        if (res.motion == null) {
            if (res.expression != null) rig.setEmotion(res.expression, 0.6);
            return res;
        }
        CharacterPack.Motion m = res.motion;
        if (m.hasHybridChoreography() || pack.rig.hasLayeredParts()) {
            rig.triggerHybridMotion(m, variation, withEmotion);
            return res;
        }
        Action53Bridge.ActionDef def = new Action53Bridge.ActionDef(
                m.id, "pack:" + pack.characterId,
                "passthrough".equals(m.mode) ? Action53Bridge.Mode.PASSTHROUGH_ORIGINAL : Action53Bridge.Mode.RIG_CONTINUOUS,
                m.emotion, m.power, m.sway, m.bob, m.tilt, m.turn, m.nod, m.ear);
        rig.triggerMotion(def, variation, withEmotion);
        return res;
    }
}
