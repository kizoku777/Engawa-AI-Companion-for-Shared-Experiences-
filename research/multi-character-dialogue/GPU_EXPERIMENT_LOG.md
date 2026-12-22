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


## 2026-12-23 04:07-05:12 JST ? A4-LAT-001 owned NVIDIA L4 run lat_20261223_040930
- Scout acquired NVIDIA L4 session `engawa-scout-l4-040306` at 04:07 JST; worker claimed at 04:09:30; remote driver ran 9 commands: latency_main/prefix/E2 A-J for Qwen3-4B & Qwen3-1.7B, speculative_probe, constrained_packages (xgrammar + llguidance), quality_judge (Qwen2.5-3B-Instruct).
- Setup: torch 2.14.1+cu130, transformers 5.24.1, accelerate 1.16.0, bitsandbytes 0.51.0, 4bit NF4 bf16; all 9 commands returncode=0; remote done 04:42:09 JST (1907.4s commands).
- Worker probe truncation bug (DONE.json cut to 12k chars of 20,849) delayed completion detection until 55-min hard timeout 05:12:15; artifacts downloaded, owned session stopped and verified (active 0, sessions none); ~30min (~1.37 CU) idle waste recorded; probe/download bugs fixed in a4_gpu_worker.py.
- Results: targets NOT met. Qwen3-4B strict 59/150(39.3%), first P50 1185ms, full P50/P95 3178/3916ms, <=3s 35.3%, decode 14.5 tok/s. Qwen3-1.7B strict 19/150(12.7%, custom-only 19/50), first P50 1094ms, full P95 3494ms, <=3s 82.0%, decode 18.8 tok/s. Prefix cache prefill -17ms no e2e gain. E/F/G interrupt ack P50 1.7-34.9ms max 63.7ms (<=100ms achieved) but strict 0/8. 1.7B A_serial strict 8/8 first 687ms full P95 1762ms (repeat 50%); D_stream strict 5/8 first 634ms full P95 2299ms. H/I/J Latest silence 2.36s/4.69s, Oldest stale 100%. xgrammar & llguidance installed; parse failure 0/8 vs unconstrained 3/8; warm mask 18.0ms vs 34.6ms/req; cold spike 4068/2892ms. Auxiliary judge degenerate/invalid. Detailed report: A4_LATENCY_GPU_REPORT.md; artifacts: stage_a4/data/a4_latency_lat_20261223_040930/.
- Budget: owned L4 delta 2.83 CU (balance 250.14->247.31), owned cumulative 17.02/80; account-wide conservative incl concurrent 23.76/80 (remaining 56.24); measured tokens this run 388,591; cumulative 4,488,138/1B; paid API $0; no additional CU purchase.
