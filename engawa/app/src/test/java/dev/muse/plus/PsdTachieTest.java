package dev.muse.plus;

import static org.junit.Assert.*;

import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.Test;

public class PsdTachieTest {

    @Test
    public void defaultMappingAssetContainsZeroArtworkAndValid18Presets() throws Exception {
        Path p = Path.of("src/main/assets/psd_presets/itako_layer_mapping.json");
        if (!Files.isRegularFile(p)) {
            p = Path.of("engawa/app/src/main/assets/psd_presets/itako_layer_mapping.json");
        }
        String json = new String(Files.readAllBytes(p), StandardCharsets.UTF_8);
        assertFalse("Preset JSON must not embed base64 image data", json.contains("data:image/"));
        assertFalse("Preset JSON must not embed base64 field", json.contains("base64"));

        PsdTachieMapping m = PsdTachieMapping.parse(json);
        assertEquals("engawa-psd-layer-mapping-v2", m.schema);
        assertEquals(18, m.presets.size());
        assertEquals(6, m.bodyBaseLayerIndex);
        assertEquals(Integer.valueOf(7), m.overlayLayerIndices.get("blush_lines"));
        assertEquals(Integer.valueOf(8), m.overlayLayerIndices.get("face_sweat"));
        assertEquals(Integer.valueOf(9), m.overlayLayerIndices.get("cheek_dots"));

        // Verify every emotion map entry resolves to a real preset
        for (var e : m.emotionMap.entrySet()) {
            assertTrue("Missing preset for emotion " + e.getKey(), m.presets.containsKey(e.getValue()));
        }

        // Verify runtime resolution (idle, speaking, blink, emotion)
        assertEquals("normal_close", m.resolve("idle", "idle", false, "", false));
        assertEquals("normal_open", m.resolve("idle", "idle", true, "a", false));
        assertEquals("normal2_close", m.resolve("idle", "idle", false, "", true));
        assertEquals("angry_shout", m.resolve("angry", "idle", false, "", false));
        assertEquals("angry_shout", m.resolve("angry", "idle", false, "", true)); // angry doesn't blink
        assertEquals("sweat_panic", m.resolve("panic", "idle", false, "", false));
        assertEquals("shock_scream", m.resolve("shock", "idle", false, "", false));
        assertEquals("big_smile", m.resolve("laugh", "idle", false, "", false));
    }

    @Test
    public void packBitsRowDecoderExpandsRunsAndLiterals() {
        // Row 0: literal 2 bytes [10, 20], then repeat 3 bytes of [99] (n = 257-3 = 254)
        byte[] encoded = new byte[]{
                0, 5,                 // row0 byte count = 5
                1, 10, 20,            // literal (n=1 -> 2 bytes)
                (byte) 254, 99        // repeat (257-254 = 3 bytes)
        };
        byte[] out = PsdLayerPack.decodePackBitsRows(encoded, 0, 1, 5);
        assertArrayEquals(new byte[]{10, 20, 99, 99, 99}, out);
    }

    @Test
    public void syntheticPsdParsesFoldersAndUnicodeLayerNames() throws Exception {
        byte[] psd = buildSyntheticPsd2x2();
        PsdLayerPack.PsdDocument doc = PsdLayerPack.parsePsd(psd);
        assertEquals(2, doc.width);
        assertEquals(2, doc.height);
        PsdLayerPack.PsdLayer found = doc.findByPath("体/2");
        assertNotNull("Expected layer 体/2", found);

        int[] canvas = new int[4];
        PsdLayerPack.compositeOver(canvas, 2, 2, found);
        // Solid red pixel (A=255, R=255, G=0, B=0)
        assertEquals(0xFFFF0000, canvas[0]);

        float[] pivot = PsdLayerPack.measureFootPivot(canvas, 2, 2, 520, 640);
        assertTrue(pivot[0] > 0f && pivot[1] > 0f);
    }

    private static byte[] buildSyntheticPsd2x2() throws Exception {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        DataOutputStream dos = new DataOutputStream(bos);
        // Header: 8BPS v1, 6 reserved, 4 ch, 2x2, 8-bit RGB
        dos.writeBytes("8BPS");
        dos.writeShort(1);
        dos.write(new byte[6]);
        dos.writeShort(4);
        dos.writeInt(2);
        dos.writeInt(2);
        dos.writeShort(8);
        dos.writeShort(3);
        dos.writeInt(0); // Color mode data len
        dos.writeInt(0); // Image resources len

        // Build Layer Info with 3 records: divider(3), leaf "2" (2x2 red), open folder "体" (1)
        ByteArrayOutputStream li = new ByteArrayOutputStream();
        DataOutputStream lio = new DataOutputStream(li);
        lio.writeShort(3); // 3 layers

        // Helper records
        byte[] divRec = makeLayerRecord("", 0, 0, 0, 0, 3, new int[]{}, new int[]{});
        byte[] redCh = new byte[]{0, 0, (byte) 255, (byte) 255, (byte) 255, (byte) 255}; // raw 2x2 = 2+4 bytes
        byte[] zeroCh = new byte[]{0, 0, 0, 0, 0, 0};
        byte[] leafRec = makeLayerRecord("2", 0, 0, 2, 2, 0, new int[]{-1, 0, 1, 2}, new int[]{6, 6, 6, 6});
        byte[] grpRec = makeLayerRecord("体", 0, 0, 0, 0, 1, new int[]{}, new int[]{});
        lio.write(divRec);
        lio.write(leafRec);
        lio.write(grpRec);
        // Channel data for leafRec (-1, 0, 1, 2)
        lio.write(redCh);  // A=255
        lio.write(redCh);  // R=255
        lio.write(zeroCh); // G=0
        lio.write(zeroCh); // B=0

        byte[] liBytes = li.toByteArray();
        dos.writeInt(liBytes.length + 4); // Layer and Mask Info len
        dos.writeInt(liBytes.length);     // Layer Info len
        dos.write(liBytes);
        dos.flush();
        return bos.toByteArray();
    }

    private static byte[] makeLayerRecord(String unicodeName, int top, int left, int bottom, int right,
                                          int sectionType, int[] chIds, int[] chLens) throws Exception {
        ByteArrayOutputStream rec = new ByteArrayOutputStream();
        DataOutputStream o = new DataOutputStream(rec);
        o.writeInt(top);
        o.writeInt(left);
        o.writeInt(bottom);
        o.writeInt(right);
        o.writeShort(chIds.length);
        for (int i = 0; i < chIds.length; i++) {
            o.writeShort(chIds[i]);
            o.writeInt(chLens[i]);
        }
        o.writeBytes("8BIM");
        o.writeBytes("norm");
        o.writeByte(255); // opacity
        o.writeByte(0);   // clipping
        o.writeByte(0);   // flags (visible)
        o.writeByte(0);   // filler

        ByteArrayOutputStream extra = new ByteArrayOutputStream();
        DataOutputStream eo = new DataOutputStream(extra);
        eo.writeInt(0); // mask len
        eo.writeInt(0); // blending ranges len
        // Pascal string "x" padded to 4 bytes
        eo.writeByte(1);
        eo.writeByte('x');
        eo.writeByte(0);
        eo.writeByte(0);
        // 'luni' block
        byte[] uBytes = unicodeName.getBytes(StandardCharsets.UTF_16BE);
        eo.writeBytes("8BIM");
        eo.writeBytes("luni");
        eo.writeInt(4 + uBytes.length);
        eo.writeInt(unicodeName.length());
        eo.write(uBytes);
        if (uBytes.length % 2 == 1) eo.writeByte(0);
        // 'lsct' block if folder/divider
        if (sectionType != 0) {
            eo.writeBytes("8BIM");
            eo.writeBytes("lsct");
            eo.writeInt(4);
            eo.writeInt(sectionType);
        }
        byte[] eb = extra.toByteArray();
        o.writeInt(eb.length);
        o.write(eb);
        return rec.toByteArray();
    }
}
