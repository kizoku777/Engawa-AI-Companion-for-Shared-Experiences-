package dev.muse.research.a8;

/**
 * Stage A8 Android on-device inference interface candidate (research only).
 * Implementations: A8MlpRuntime (pure Java, verified host parity 1000/1000),
 * future Gemma/encoder runtimes via ONNX Runtime/LiteRT/llama.cpp JNI.
 * No product code or Android framework dependency in this interface.
 */
public interface A8OnDeviceEngine {
    interface Result {
        int[] classIds();          // 20 task argmax indices
        float[] confidence();      // optional confidence per task (0..1), may be empty
        long latencyNanos();
    }
    String engineName();
    long modelBytes();
    void load() throws Exception;
    Result infer(float[] features24) throws Exception;
    void release();
}
