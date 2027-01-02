package dev.engawa.dialogue;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/** Validate the entire non-streaming response before displaying or speaking any part of it. */
public final class BanterResponse {
    private static final Set<String> KEYS = Set.of("speaker", "text", "kind", "emotion", "stance",
            "reply_to", "timing_ms", "memory_ids", "validity_condition");
    private static final Pattern FENCE = Pattern.compile("(?is)```(?:json)?\\s*([\\[{].*?)\\s*```");
    private static final Pattern LABEL = Pattern.compile("^(?:【?(?:イタコ)?[ABＡＢ]】?[:：\\s]+)");

    private BanterResponse() {}

    public static List<A3DialogueEvent> parse(String raw, long generation, long revision) {
        String text = unwrap(raw);
        if (text.isEmpty()) return List.of();
        try {
            Object root = A7DialogueParser.parseJson(text);
            if (root instanceof Map<?, ?> object && object.size() == 1) {
                root = object.containsKey("events") ? object.get("events") : object.get("turns");
            }
            if (!(root instanceof List<?> items) || items.size() > 4) return List.of();
            List<A3DialogueEvent> events = new ArrayList<>();
            Set<String> seen = new HashSet<>();
            for (Object item : items) {
                if (!(item instanceof Map<?, ?> row) || !KEYS.containsAll(row.keySet())
                        || !(row.get("speaker") instanceof String speaker)
                        || !(row.get("text") instanceof String line)) return List.of();
                String who = switch (speaker.strip()) {
                    case "A", "Ａ", "イタコA", "イタコＡ" -> "A";
                    case "B", "Ｂ", "イタコB", "イタコＢ" -> "B";
                    case "SILENCE" -> "SILENCE";
                    default -> "";
                };
                if (who.isEmpty()) return List.of();
                boolean silence = who.equals("SILENCE");
                String kind = field(row, "kind", silence ? "silence" : "comment");
                String emotion = field(row, "emotion", null);
                String stance = field(row, "stance", null);
                String spoken = LABEL.matcher(line.strip()).replaceFirst("").strip();
                if (silence != kind.equals("silence") || silence != spoken.isEmpty()
                        || spoken.length() > 60 || spoken.contains("```")
                        || spoken.chars().anyMatch(Character::isISOControl)
                        || (!silence && !seen.add(spoken))) return List.of();
                Object reply = row.get("reply_to");
                boolean user = "user".equals(reply);
                if (reply != null && !user && !(reply instanceof BigDecimal)) return List.of();
                Integer index = null;
                if (user) index = -1;
                else if (reply instanceof BigDecimal n) index = n.intValueExact();
                if (!user && index != null && index < 0) return List.of();
                events.add(new A3DialogueEvent(who, spoken, kind, emotion, stance, index, user, null,
                        List.of(), "", emotion != null, stance != null, false, reply != null, false,
                        generation, revision));
            }
            return List.copyOf(events);
        } catch (RuntimeException malformed) {
            return List.of();
        }
    }

    // Shared with the offline A7 replay. Never try to close a partial object or join multiple batches.
    static String unwrap(String raw) {
        if (raw == null || raw.isBlank() || raw.length() > 16000) return "";
        String text = raw.strip();
        var fence = FENCE.matcher(text);
        if (fence.find()) {
            String outside = text.substring(0, fence.start()) + text.substring(fence.end());
            if (outside.contains("{") || outside.contains("}") || outside.contains("```")) return "";
            text = fence.group(1);
        } else if (!text.startsWith("[") && !text.startsWith("{")) {
            int start = text.indexOf('{');
            int end = text.lastIndexOf('}');
            if (start < 0 || end <= start) return "";
            text = text.substring(start, end + 1);
        }
        return text;
    }

    private static String field(Map<?, ?> row, String key, String fallback) {
        Object value = row.get(key);
        if (value == null) return fallback;
        if (value instanceof String str && str.length() <= 24) return str;
        throw new IllegalArgumentException(key);
    }

    /** The first spoken turn must address a chat message. A deliberate pause is valid on its own. */
    public static boolean playable(List<A3DialogueEvent> events, boolean userTurn) {
        if (events.size() == 1 && events.get(0).isSilence()) return !userTurn;
        if (events.size() < 2 || events.size() > 3 || events.stream().anyMatch(A3DialogueEvent::isSilence)) return false;
        A3DialogueEvent first = events.get(0);
        if (first.isSilence() || (userTurn && (!first.replyToUser || "backchannel".equals(first.kind)))) return false;
        return events.stream().anyMatch(e -> !e.isSilence() && !e.speaker.equals(first.speaker));
    }
}
