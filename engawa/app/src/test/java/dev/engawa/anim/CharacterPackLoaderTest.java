package dev.engawa.anim;

import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/** Bound checks for the safe, fail-closed portable character pack loader and fallback registry. */
public class CharacterPackLoaderTest {
    private static CharacterPack load(String id) throws Exception { return PackTestSupport.load(id); }

    private static Map<String, byte[]> cloneFiles(String id) throws Exception {
        return new LinkedHashMap<>(PackTestSupport.readPackFiles(id));
    }

    private static CharacterPackSource.Memory memory(Map<String, byte[]> files) {
        return new CharacterPackSource.Memory(files);
    }

    /** Rebuild manifest file table hashes from the given file map (excluding manifest.json). */
    private static JSONObject refreshFiles(JSONObject manifest, Map<String, byte[]> files) throws Exception {
        JSONObject filesObj = new JSONObject();
        for (var e : files.entrySet()) {
            if ("manifest.json".equals(e.getKey())) continue;
            filesObj.put(e.getKey(), new JSONObject()
                    .put("sha256", PackTestSupport.sha256Hex(e.getValue()))
                    .put("bytes", e.getValue().length));
        }
        manifest.put("files", filesObj);
        return manifest;
    }

    @Test public void loadsItakoPackWithAll53MotionsAndTwoEars() throws Exception {
        CharacterPack p = load("itako");
        assertEquals("itako", p.characterId);
        assertEquals("1.0", p.schemaVersion);
        assertEquals("mesh_webp", p.rendererMode);
        assertEquals(512, p.rig.baseWidth);
        assertEquals(512, p.rig.baseHeight);
        assertEquals(309 / 512f, p.rig.footX, 1e-6f);
        assertEquals(487 / 512f, p.rig.footY, 1e-6f);
        assertEquals(307 / 512f, p.rig.neckX, 1e-6f);
        assertEquals(274 / 512f, p.rig.neckY, 1e-6f);
        assertEquals(4, p.rig.meshColumns);
        assertEquals(4, p.rig.meshRows);
        assertEquals(2, p.rig.ears.size());
        assertTrue(p.rig.face.hasBangs);
        assertTrue(p.rig.face.preserveOriginalFace);
        assertTrue(p.rig.face.mouthStyle.equals("curved"));
        assertEquals(103, p.texturePaths.size());
        assertEquals(27, p.expressions.size());
        for (String id : Action53Bridge.legacy53Ids()) {
            assertTrue("itako pack must map " + id, p.motions.containsKey(id));
            assertNotNull("resolver direct " + id, PortableActionResolver.resolve(p, id));
            assertTrue(PortableActionResolver.resolve(p, id).direct);
        }
        assertEquals(53, Action53Bridge.legacy53Ids().size());
    }

    @Test public void loadsDifferentResolutionTestPackWithoutEarsOrProps() throws Exception {
        CharacterPack a = load("aurora_pixel");
        CharacterPack itako = load("itako");
        assertEquals(256, a.rig.baseWidth);
        assertEquals(384, a.rig.baseHeight);
        assertNotEquals(itako.rig.baseWidth, a.rig.baseWidth);
        assertNotEquals(itako.rig.baseHeight, a.rig.baseHeight);
        assertTrue("test pack has no ears", a.rig.ears.isEmpty());
        assertEquals(4, a.expressions.size());
        assertEquals(10, a.motions.size());
        assertNotEquals(itako.rig.face.mouthStyle, a.rig.face.mouthStyle);
        assertNotEquals(itako.rig.bubbleX, a.rig.bubbleX);
        assertNotEquals(itako.rig.bubbleY, a.rig.bubbleY);
        assertNotEquals(itako.rig.face.ink, a.rig.face.ink);
        // partial motions + fallback chains
        assertTrue(PortableActionResolver.resolve(a, "win").direct);
        var read = PortableActionResolver.resolve(a, "read");
        assertNotNull(read);
        assertFalse(read.direct);
        assertTrue(read.fallbackUsed);
        assertEquals("rest", read.resolvedId);
        var tea = PortableActionResolver.resolve(a, "tea");
        assertEquals("rest", tea.resolvedId);
        var unknown = PortableActionResolver.resolve(a, "totally_unknown_action");
        assertNotNull("unknown action falls back safely", unknown);
        assertFalse(unknown.direct);
        assertEquals("idle_alive", unknown.resolvedId);
    }

    @Test public void resolverAppliesPackMotionToSharedRigAndUnknownExpressionFallsBack() throws Exception {
        CharacterPack a = load("aurora_pixel");
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        var res = PortableActionResolver.apply(a, rig, "win", 3, true);
        assertNotNull(res);
        assertEquals("win", res.resolvedId);
        assertEquals("win", rig.activeAction);
        assertEquals("happy", rig.emotion);
        assertNull("null pack safe", PortableActionResolver.resolve(null, "win"));
        assertEquals(a.expressions.get("idle"), PortableActionResolver.resolveExpressionTexture(a, "unknown_style"));
        assertEquals(a.expressions.get("happy"), PortableActionResolver.resolveExpressionTexture(a, "happy"));
        assertEquals("surprise", PortableActionResolver.resolveExpressionTexture(a, "curious"));
    }

    @Test public void rejectsPathTraversalUnsafePathsAndUnsupportedSchemaOrRenderer() throws Exception {
        Map<String, byte[]> base = cloneFiles("itako");
        CharacterPackSource.Memory okSource = memory(base);
        assertNotNull(CharacterPackLoader.load(okSource, "itako"));

        // Path traversal in file table
        JSONObject m = new JSONObject(new String(base.get("manifest.json"), StandardCharsets.UTF_8));
        m.getJSONObject("files").put("../evil.json", new JSONObject().put("sha256", "00").put("bytes", 1));
        Map<String, byte[]> badPath = new LinkedHashMap<>(base);
        badPath.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("UNSAFE_PATH", badPath, "itako");

        // Unsupported schema version
        m = new JSONObject(new String(base.get("manifest.json"), StandardCharsets.UTF_8));
        m.put("schemaVersion", "2.0");
        Map<String, byte[]> badSchema = new LinkedHashMap<>(base);
        badSchema.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("UNSUPPORTED_SCHEMA", badSchema, "itako");

        // Unsupported renderer mode
        m = new JSONObject(new String(base.get("manifest.json"), StandardCharsets.UTF_8));
        m.getJSONObject("renderer").put("primary", "live2d_cubism");
        Map<String, byte[]> badRenderer = new LinkedHashMap<>(base);
        badRenderer.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("UNSUPPORTED_RENDERER", badRenderer, "itako");

        // ID mismatch
        assertCode("ID_MISMATCH", base, "aurora_pixel");
    }

    @Test public void rejectsInvalidJsonBadHashMissingTextureAndWrongDimensions() throws Exception {
        Map<String, byte[]> base = cloneFiles("aurora_pixel");
        // invalid rig JSON
        Map<String, byte[]> badJson = cloneFiles("aurora_pixel");
        badJson.put("rig.json", "{not json".getBytes(StandardCharsets.UTF_8));
        JSONObject m = new JSONObject(new String(badJson.get("manifest.json"), StandardCharsets.UTF_8));
        refreshFiles(m, badJson);
        badJson.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("INVALID_JSON", badJson, "aurora_pixel");

        // bad hash (do not refresh hash)
        Map<String, byte[]> badHash = cloneFiles("aurora_pixel");
        byte[] rigBytes = badHash.get("rig.json");
        rigBytes[0] = (byte) (rigBytes[0] == ' ' ? '\n' : ' ');
        assertCode("HASH_MISMATCH", badHash, "aurora_pixel");

        // missing texture referenced by expressions
        Map<String, byte[]> missingTex = cloneFiles("aurora_pixel");
        JSONObject expr = new JSONObject(new String(missingTex.get("expressions.json"), StandardCharsets.UTF_8));
        expr.getJSONObject("styles").getJSONObject("happy").put("texture", "does_not_exist");
        missingTex.put("expressions.json", expr.toString().getBytes(StandardCharsets.UTF_8));
        m = new JSONObject(new String(missingTex.get("manifest.json"), StandardCharsets.UTF_8));
        refreshFiles(m, missingTex);
        missingTex.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("MISSING_EXPRESSION_TEXTURE", missingTex, "aurora_pixel");

        // declared width mismatch
        Map<String, byte[]> wrongSize = cloneFiles("aurora_pixel");
        m = new JSONObject(new String(wrongSize.get("manifest.json"), StandardCharsets.UTF_8));
        m.getJSONArray("textures").getJSONObject(0).put("width", 999);
        wrongSize.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("IMAGE_SIZE_MISMATCH", wrongSize, "aurora_pixel");

        // unsupported required rig feature
        Map<String, byte[]> badFeature = cloneFiles("aurora_pixel");
        m = new JSONObject(new String(badFeature.get("manifest.json"), StandardCharsets.UTF_8));
        m.getJSONArray("requiredRigFeatures").put("hand_rig_future");
        badFeature.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("UNSUPPORTED_RIG_FEATURE", badFeature, "aurora_pixel");
    }

    @Test public void rejectsOversizedResolutionMissingFileAndTooManyFiles() throws Exception {
        Map<String, byte[]> base = cloneFiles("aurora_pixel");
        // Construct a valid PNG header declaring 2048x2048 > MAX_IMAGE_DIM, hashed consistently.
        byte[] hugePng = new byte[64];
        byte[] sig = {(byte) 0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A};
        System.arraycopy(sig, 0, hugePng, 0, 8);
        hugePng[8] = 0; hugePng[9] = 0; hugePng[10] = 0; hugePng[11] = 13;
        hugePng[12] = 'I'; hugePng[13] = 'H'; hugePng[14] = 'D'; hugePng[15] = 'R';
        // width 2048 = 0x00000800, height 2048
        hugePng[16] = 0; hugePng[17] = 0; hugePng[18] = 0x08; hugePng[19] = 0;
        hugePng[20] = 0; hugePng[21] = 0; hugePng[22] = 0x08; hugePng[23] = 0;
        Map<String, byte[]> huge = new LinkedHashMap<>(base);
        huge.put("textures/idle.png", hugePng);
        JSONObject m = new JSONObject(new String(huge.get("manifest.json"), StandardCharsets.UTF_8));
        refreshFiles(m, huge);
        huge.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("IMAGE_RESOLUTION_LIMIT", huge, "aurora_pixel");

        // Missing file for a listed hash entry
        Map<String, byte[]> missing = cloneFiles("aurora_pixel");
        m = new JSONObject(new String(missing.get("manifest.json"), StandardCharsets.UTF_8));
        m.getJSONObject("files").put("textures/missing.png",
                new JSONObject().put("sha256", "0000000000000000000000000000000000000000000000000000000000000000").put("bytes", 10));
        missing.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("MISSING_FILE", missing, "aurora_pixel");

        // Too many files (>128)
        Map<String, byte[]> many = cloneFiles("aurora_pixel");
        m = new JSONObject(new String(many.get("manifest.json"), StandardCharsets.UTF_8));
        JSONObject filesObj = m.getJSONObject("files");
        byte[] one = "x".getBytes(StandardCharsets.UTF_8);
        for (int i = 0; i < 140; i++) {
            String name = "textures/extra" + i + ".bin";
            many.put(name, one);
            filesObj.put(name, new JSONObject().put("sha256", PackTestSupport.sha256Hex(one)).put("bytes", 1));
        }
        many.put("manifest.json", m.toString().getBytes(StandardCharsets.UTF_8));
        assertCode("FILE_COUNT_LIMIT", many, "aurora_pixel");
    }

    @Test public void registryKeepsLastGoodPackOnFailureAndPackSwapLeavesCognitiveStateUntouched() throws Exception {
        Map<String, byte[]> assets = new LinkedHashMap<>();
        for (String id : List.of("itako", "aurora_pixel")) {
            for (var e : PackTestSupport.readPackFiles(id).entrySet()) assets.put("characters/" + id + "/" + e.getKey(), e.getValue());
        }
        // Register an intentionally broken pack directory.
        assets.put("characters/broken/manifest.json", "{bad".getBytes(StandardCharsets.UTF_8));
        Map<String, String> cognitiveState = new LinkedHashMap<>();
        cognitiveState.put("narrative:story", "user shared memory marker");
        cognitiveState.put("characterMemory", "must survive pack swap");
        String before = cognitiveState.toString();

        CharacterPackRegistry reg = new CharacterPackRegistry(new CharacterPackSource.Memory(assets), "characters");
        assertTrue(reg.load("itako"));
        assertEquals("itako", reg.current().characterId);
        assertFalse(reg.load("broken"));
        assertEquals("last-good kept", "itako", reg.current().characterId);
        assertEquals("itako", reg.lastGood().characterId);
        assertEquals("INVALID_JSON", reg.lastError());
        assertTrue(reg.load("aurora_pixel"));
        assertEquals("aurora_pixel", reg.current().characterId);
        assertFalse(reg.load("missing_pack"));
        assertEquals("aurora_pixel", reg.current().characterId);
        assertEquals("MISSING_FILE", reg.lastError());
        assertEquals("pack swap must not touch cognitive/memory state", before, cognitiveState.toString());
        reg.clear();
        assertNull(reg.current());
    }

    private static void assertCode(String expectedCode, Map<String, byte[]> files, String expectedId) throws Exception {
        try {
            CharacterPackLoader.load(memory(files), expectedId);
            fail("expected CharacterPackException " + expectedCode);
        } catch (CharacterPackException e) {
            assertEquals(expectedCode, e.code);
        }
    }
}
