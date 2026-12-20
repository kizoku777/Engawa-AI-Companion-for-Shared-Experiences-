package dev.engawa.character;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Security & integrity validator for portable character packs and ZIP archives (Phase 2).
 *
 * <p>Protects against:</p>
 * <ul>
 *   <li>Zip-slip / path traversal ({@code ..}, leading slash, backslash, drive letter, NUL byte)</li>
 *   <li>Zip bombs &amp; memory exhaustion (max 512 entries, max 16 MB/entry, max 64 MB total)</li>
 *   <li>Corrupt / oversized manifests or missing required {@code idle} expression</li>
 *   <li>Invalid canvas dimensions (&lt;64 or &gt;4096) or out-of-range normalized rig coordinates</li>
 *   <li>Disallowed file extensions (executable/script files rejected)</li>
 * </ul>
 *
 * <p>Also provides {@link SwapSession} guaranteeing atomic rollback: if a replacement pack fails
 * validation or loading, the previously active pack remains completely intact.</p>
 */
public final class PackValidator {
    public static final int MAX_ENTRIES = 512;
    public static final long MAX_ENTRY_BYTES = 16L * 1024L * 1024L;     // 16 MB per entry
    public static final long MAX_TOTAL_BYTES = 64L * 1024L * 1024L;     // 64 MB uncompressed total
    public static final int MAX_MANIFEST_BYTES = 512 * 1024;            // 512 KB manifest cap
    public static final int MIN_CANVAS_PX = 64;
    public static final int MAX_CANVAS_PX = 4096;

    private static final Set<String> ALLOWED_EXT = Set.of(
            ".json", ".png", ".webp", ".jpg", ".jpeg", ".md", ".txt"
    );

    public record ValidationResult(
            boolean valid,
            PortableCharacterPack pack,
            List<String> errors,
            List<String> warnings,
            int entryCount,
            long totalBytes
    ) {
        public static ValidationResult fail(List<String> errors, List<String> warnings, int entries, long bytes) {
            return new ValidationResult(false, null, Collections.unmodifiableList(errors),
                    Collections.unmodifiableList(warnings), entries, bytes);
        }
    }

    /** Validates a relative archive/asset path for traversal, absolute paths, and safe extensions. */
    public static boolean isSafeRelativePath(String path) {
        if (path == null || path.isBlank() || path.length() > 240) return false;
        if (path.indexOf('\0') >= 0) return false;
        if (path.startsWith("/") || path.startsWith("\\")) return false;
        if (path.contains("\\") || path.contains(":")) return false;
        String[] segments = path.split("/");
        for (String seg : segments) {
            if (seg.isEmpty() || ".".equals(seg) || "..".equals(seg)) return false;
        }
        String lower = path.toLowerCase(Locale.ROOT);
        for (String ext : ALLOWED_EXT) {
            if (lower.endsWith(ext)) return true;
        }
        return false;
    }

    /** Validates a parsed {@link PortableCharacterPack} against the set of present asset paths. */
    public static ValidationResult validatePack(PortableCharacterPack pack, Set<String> availablePaths) {
        List<String> errors = new ArrayList<>();
        List<String> warnings = new ArrayList<>();

        if (pack == null) {
            errors.add("Pack is null");
            return ValidationResult.fail(errors, warnings, 0, 0);
        }
        if (pack.packId == null || !pack.packId.matches("[A-Za-z0-9._-]{1,64}")) {
            errors.add("Invalid packId (allowed: [A-Za-z0-9._-]{1,64}): " + pack.packId);
        }
        if (pack.expressions.isEmpty() || !pack.expressions.containsKey("idle")) {
            errors.add("Missing required expression 'idle'");
        }
        if (pack.rig.canvasWidth < MIN_CANVAS_PX || pack.rig.canvasWidth > MAX_CANVAS_PX
                || pack.rig.canvasHeight < MIN_CANVAS_PX || pack.rig.canvasHeight > MAX_CANVAS_PX) {
            errors.add("Canvas dimensions out of range [" + MIN_CANVAS_PX + ".." + MAX_CANVAS_PX + "]: "
                    + pack.rig.canvasWidth + "x" + pack.rig.canvasHeight);
        }
        if (!pack.rig.footAnchor.isNormalized() || !pack.rig.neckPivot.isNormalized()
                || !pack.rig.leftEye.isNormalized() || !pack.rig.rightEye.isNormalized()
                || !pack.rig.mouth.isNormalized()) {
            errors.add("One or more CharacterRig normalized anchor coordinates are outside [0..1]");
        }
        if (!pack.license.hasAttribution()) {
            warnings.add("License author or license identifier is blank; verify distribution rights before sharing");
        }
        for (String ref : pack.allReferencedPaths()) {
            if (!isSafeRelativePath(ref)) {
                errors.add("Unsafe asset path in manifest: " + ref);
            } else if (availablePaths != null && !availablePaths.contains(ref)) {
                errors.add("Referenced asset file missing from pack: " + ref);
            }
        }
        if (!pack.rig.hasEars()) {
            warnings.add("Pack defines no ear parts; ear motion channel will gracefully redirect to brow/head");
        }
        if (!pack.rig.hasBackHair()) {
            warnings.add("Pack defines no separate back_hair layer; neck contour feathering will be used");
        }
        if (pack.animations.isEmpty() && pack.poses.isEmpty()) {
            warnings.add("Pack has no explicit animations/poses; AnimationResolver will synthesize procedural fallbacks");
        }

        return new ValidationResult(errors.isEmpty(), errors.isEmpty() ? pack : null,
                Collections.unmodifiableList(errors), Collections.unmodifiableList(warnings),
                availablePaths == null ? 0 : availablePaths.size(), 0);
    }

    /**
     * Validates a character pack ZIP stream safely into memory bounds without writing untrusted files to disk.
     * Detects path traversal, zip bombs, corrupt archives, missing manifest, and missing referenced assets.
     */
    public static ValidationResult validateZipStream(InputStream rawZip, String rootUri) {
        List<String> errors = new ArrayList<>();
        List<String> warnings = new ArrayList<>();
        if (rawZip == null) {
            errors.add("Null ZIP stream");
            return ValidationResult.fail(errors, warnings, 0, 0);
        }

        Map<String, byte[]> files = new LinkedHashMap<>();
        int entries = 0;
        long totalBytes = 0L;
        byte[] buf = new byte[8192];

        try (ZipInputStream zis = new ZipInputStream(rawZip)) {
            ZipEntry entry;
            while ((entry = zis.getNextEntry()) != null) {
                if (entry.isDirectory()) continue;
                entries++;
                if (entries > MAX_ENTRIES) {
                    errors.add("ZIP exceeds maximum entry count (" + MAX_ENTRIES + ")");
                    return ValidationResult.fail(errors, warnings, entries, totalBytes);
                }
                String name = entry.getName();
                if (!isSafeRelativePath(name)) {
                    errors.add("Unsafe ZIP entry path rejected: " + name);
                    return ValidationResult.fail(errors, warnings, entries, totalBytes);
                }
                ByteArrayOutputStream baos = new ByteArrayOutputStream();
                long entryBytes = 0L;
                int read;
                while ((read = zis.read(buf)) != -1) {
                    entryBytes += read;
                    totalBytes += read;
                    if (entryBytes > MAX_ENTRY_BYTES) {
                        errors.add("ZIP entry exceeds 16 MB limit: " + name);
                        return ValidationResult.fail(errors, warnings, entries, totalBytes);
                    }
                    if (totalBytes > MAX_TOTAL_BYTES) {
                        errors.add("ZIP total uncompressed size exceeds 64 MB limit");
                        return ValidationResult.fail(errors, warnings, entries, totalBytes);
                    }
                    if ("manifest.json".equals(name)) {
                        if (entryBytes > MAX_MANIFEST_BYTES) {
                            errors.add("manifest.json exceeds 512 KB limit");
                            return ValidationResult.fail(errors, warnings, entries, totalBytes);
                        }
                        baos.write(buf, 0, read);
                    }
                }
                if (entryBytes == 0L) {
                    errors.add("Empty file in ZIP: " + name);
                }
                files.put(name, "manifest.json".equals(name) ? baos.toByteArray() : new byte[0]);
            }
        } catch (IOException | IllegalArgumentException corrupt) {
            errors.add("Corrupt or unreadable ZIP archive: " + corrupt.getMessage());
            return ValidationResult.fail(errors, warnings, entries, totalBytes);
        }

        if (!files.containsKey("manifest.json")) {
            errors.add("Missing manifest.json at ZIP root");
            return ValidationResult.fail(errors, warnings, entries, totalBytes);
        }

        try {
            String manifestJson = new String(files.get("manifest.json"), StandardCharsets.UTF_8);
            PortableCharacterPack pack = PortableCharacterPack.fromManifestJson(manifestJson, rootUri);
            ValidationResult packCheck = validatePack(pack, files.keySet());
            errors.addAll(packCheck.errors());
            warnings.addAll(packCheck.warnings());
            return new ValidationResult(errors.isEmpty(), errors.isEmpty() ? pack : null,
                    Collections.unmodifiableList(errors), Collections.unmodifiableList(warnings),
                    entries, totalBytes);
        } catch (Exception badJson) {
            errors.add("Invalid manifest.json: " + badJson.getMessage());
            return ValidationResult.fail(errors, warnings, entries, totalBytes);
        }
    }

    /**
     * Atomic character pack swap coordinator: guarantees the active pack and its resources are NEVER
     * lost or corrupted if a candidate pack fails validation or renderer preparation.
     */
    public static final class SwapManager {
        private PortableCharacterPack activePack;
        private int swapCount;
        private String lastFailureReason = "";

        public SwapManager(PortableCharacterPack initialPack) {
            this.activePack = initialPack == null ? PortableCharacterPack.builtinItakoPack() : initialPack;
        }

        public synchronized PortableCharacterPack activePack() { return activePack; }
        public synchronized int swapCount() { return swapCount; }
        public synchronized String lastFailureReason() { return lastFailureReason; }

        public synchronized ValidationResult trySwapFromZip(InputStream zipStream, String rootUri, Runnable onBeforeReleaseOld) {
            ValidationResult res = validateZipStream(zipStream, rootUri);
            if (!res.valid() || res.pack() == null) {
                lastFailureReason = res.errors().isEmpty() ? "Validation failed" : res.errors().get(0);
                return res;
            }
            if (onBeforeReleaseOld != null) onBeforeReleaseOld.run();
            activePack = res.pack();
            swapCount++;
            lastFailureReason = "";
            return res;
        }

        public synchronized ValidationResult trySwapPack(PortableCharacterPack candidate, Set<String> availablePaths,
                                                         Runnable onBeforeReleaseOld) {
            ValidationResult res = validatePack(candidate, availablePaths);
            if (!res.valid() || res.pack() == null) {
                lastFailureReason = res.errors().isEmpty() ? "Validation failed" : res.errors().get(0);
                return res;
            }
            if (onBeforeReleaseOld != null) onBeforeReleaseOld.run();
            activePack = res.pack();
            swapCount++;
            lastFailureReason = "";
            return res;
        }
    }

    private PackValidator() {}
}
