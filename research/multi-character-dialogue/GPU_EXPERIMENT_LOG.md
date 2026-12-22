# GPU_EXPERIMENT_LOG

## 2026-12-22 20:30-20:32 JST
- A100/L4 allocation attempts failed to become READY within 80s each; T4 session engawa-gpu-t4 READY at 20:30:16 JST (rate 1.32 CU/hr).
- Uploaded a3_engine.py, a3_contexts.py, a4_engine.py, run_a4_e1_teacher.py, run_a4_e1_judge.py, relationship_memory.py; patched bnb compute dtype to float16 when capability<8; installed bitsandbytes.
- Launched A4-E1 teacher+judge PID 7053: Qwen/Qwen3-8B 4bit, n_ctx=8 offset=200, max_new_tokens=460, batch=4, methods C_normal/D_A3/D_A4; judge Qwen2.5-14B-Instruct 4bit after teacher.
- Status at report: model loading/downloading; first generation pending.

### e1.log tail
```
Warning: You are sending unauthenticated requests to the HF Hub. Please set a HF_TOKEN to enable higher rate limits and faster downloads.
```
