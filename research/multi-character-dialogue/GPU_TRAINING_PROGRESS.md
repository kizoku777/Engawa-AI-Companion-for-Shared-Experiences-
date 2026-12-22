# GPU_TRAINING_PROGRESS

- status: not started (fast+quality gate not yet passed)
- current: A4-LAT-001 owned L4 run completed 2026-12-23 04:42 JST (lat_20261223_040930); targets NOT met; G18 remains RESEARCHING/achieved=false
- training step/epoch/loss: not started ? do not spend GPU on bulk static dialogue-data generation before a fast+quality method is proven
- data: no new bulk static dataset generated; latency/E2 raw outputs saved under stage_a4/data/a4_latency_lat_20261223_040930/ (N=150+36+80 E2 per model + 24 constrained + 50 judge samples)
- budget: owned cumulative 17.02/80 CU; account-side conservative 23.76/80 CU remaining 56.24; balance 247.31 CU (>=30 reserve); paid API $0
- next: vLLM/SGLang on L4/A100 for Qwen3-1.7B/4B/0.6B non-thinking+quantization+prefix; licensed EAGLE-3 (Qwen3-8B apache-2.0 heads only) or draft-free SuffixDecoding; custom prompt punctuation/caps; constrained warm-up; fix judge + human eval. Only after speed+quality gate passes: large-scale generation -> preference learning -> QLoRA/SFT/DPO/distillation -> Android lightweight conversion.
- report: A4_LATENCY_GPU_REPORT.md
