package dev.muse.plus;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import org.json.JSONArray;

/**
 * Stable identifiers shared by memory rows, derived records, deletion markers and caches.
 *
 * <p>A work key is derived only from the normalized title (episode suffix/clock removed), never from
 * a title substring match at read time. Source ids use stable prefixes: {@code entry:<id>},
 * {@code derived:<id>}, {@code event:<eventId>} and {@code work:<workKey>}. Tombstones and reverse
 * source edges store ids and 16-hex text hashes only, never raw memory bodies.</p>
 */
final class MemoryKeys {
    static final int MAX_SOURCE_ID_LENGTH = 200;
    static final int MAX_SOURCE_IDS = 64;

    private MemoryKeys() {}

    /** Normalized stable work key for a title or explicit setting (empty when unknown). */
    static String workKey(String titleOrSetting) {
        if (titleOrSetting == null) return "";
        String clean = titleOrSetting.strip();
        if (clean.isEmpty()) return "";
        NarrativeMemory.WorkRef ref = NarrativeMemory.ref(clean);
        return ref == null ? "" : ref.key();
    }

    /** Normalizes an already stable work key (idempotent for keys produced by {@link #workKey(String)}). */
    static String normalizeKey(String workKey) {
        if (workKey == null) return "";
        String clean = workKey.strip();
        if (clean.isEmpty()) return "";
        String normalized = StoryGraph.normalize(clean);
        return normalized.length() <= 120 ? normalized : normalized.substring(0, 120);
    }

    /** Extracts the stable work key from a ViewingSession tag embedded in a memory body, or "". */
    static String workKeyFromTaggedBody(String body) {
        if (body == null) return "";
        String marker = "作品指定「";
        int start = body.indexOf(marker);
        if (start < 0) return "";
        int from = start + marker.length();
        int end = body.indexOf('」', from);
        if (end <= from) return "";
        return workKey(body.substring(from, end));
    }

    static String eventKey(String raw) {
        if (raw == null) return "";
        String clean = raw.strip();
        if (clean.isEmpty()) return "";
        return clean.length() <= MAX_SOURCE_ID_LENGTH ? clean : clean.substring(0, MAX_SOURCE_ID_LENGTH);
    }

    static boolean validSourceId(String id) {
        if (id == null) return false;
        String s = id.strip();
        if (s.isEmpty() || s.length() > MAX_SOURCE_ID_LENGTH || s.chars().anyMatch(Character::isISOControl)) return false;
        int colon = s.indexOf(':');
        if (colon <= 0 || colon == s.length() - 1) return false;
        String prefix = s.substring(0, colon);
        String rest = s.substring(colon + 1).strip();
        if (rest.isEmpty()) return false;
        return switch (prefix) {
            case "entry", "derived" -> rest.chars().allMatch(Character::isDigit);
            case "event" -> !rest.isEmpty();
            case "work" -> !rest.isEmpty();
            default -> false;
        };
    }

    /** Validates and canonicalizes source ids (deduplicated, bounded, fail-closed for unknown forms). */
    static List<String> normalizeSourceIds(Collection<String> raw) {
        if (raw == null) return List.of();
        LinkedHashSet<String> out = new LinkedHashSet<>();
        for (String item : raw) {
            if (item == null) continue;
            String id = item.strip();
            if (!validSourceId(id)) throw new IllegalArgumentException("不正な出典IDです");
            if (id.startsWith("work:")) id = "work:" + workKey(id.substring(5));
            if (id.equals("work:")) throw new IllegalArgumentException("不正な出典IDです");
            out.add(id);
            if (out.size() > MAX_SOURCE_IDS) throw new IllegalArgumentException("出典IDが多すぎます");
        }
        return new ArrayList<>(out);
    }

    static List<String> parseSourceIds(String json) {
        List<String> out = new ArrayList<>();
        if (json == null || json.isBlank()) return out;
        try {
            JSONArray array = new JSONArray(json);
            for (int i = 0; i < array.length() && out.size() < MAX_SOURCE_IDS; i++) {
                String id = array.optString(i, "").strip();
                if (validSourceId(id)) out.add(id);
            }
        } catch (Exception ignored) { /* malformed metadata fails closed to no sources */ }
        return out;
    }

    static String jsonSourceIds(Collection<String> ids) {
        JSONArray array = new JSONArray();
        if (ids != null) for (String id : ids) if (id != null && !id.isBlank()) array.put(id.strip());
        return array.toString();
    }

    static Set<String> sourceIdSet(String json) {
        return new LinkedHashSet<>(parseSourceIds(json));
    }
}
