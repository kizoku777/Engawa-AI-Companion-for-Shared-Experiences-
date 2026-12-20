package dev.engawa.anim;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

/** Abstract read-only source for a pack directory (Android assets, tests in-memory, or local dev folder). */
public interface CharacterPackSource {
    byte[] read(String relativePath) throws IOException;

    /** Directory-backed source for JVM tests / local tooling; rejects path escapes before reading. */
    final class Directory implements CharacterPackSource {
        private final Path base;

        public Directory(Path base) {
            this.base = base.toAbsolutePath().normalize();
        }

        @Override public byte[] read(String relativePath) throws IOException {
            if (relativePath == null || relativePath.startsWith("/") || relativePath.contains("\\")
                    || relativePath.contains("..")) throw new IOException("unsafe path: " + relativePath);
            Path p = base.resolve(relativePath).normalize();
            if (!p.startsWith(base)) throw new IOException("path escape: " + relativePath);
            return Files.readAllBytes(p);
        }
    }

    /** In-memory source for loader boundary tests. */
    final class Memory implements CharacterPackSource {
        private final java.util.Map<String, byte[]> files;
        public Memory(java.util.Map<String, byte[]> files) { this.files = files; }

        @Override public byte[] read(String relativePath) throws IOException {
            byte[] data = files.get(relativePath);
            if (data == null) throw new IOException("missing: " + relativePath);
            return data.clone();
        }
        public static byte[] utf8(String s) { return s.getBytes(StandardCharsets.UTF_8); }
    }
}
