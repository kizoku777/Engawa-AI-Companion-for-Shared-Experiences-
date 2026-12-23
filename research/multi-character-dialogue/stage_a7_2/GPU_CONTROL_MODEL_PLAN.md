# GPU_CONTROL_MODEL_PLAN — Stage A7.2 (CPU-only cycle, GPU disabled)

- This cycle is **CPU-only**: GPU disabled, no Colab session, **0 new GPU CU**, no paid API.
- Existing Stage A7 T4 weak-label study is preserved unchanged: 5 shared-encoder MLP models (linear/h32/h64/h128/h256), 14 heads (R1–R14 / M1–M9 coverage), 21.02 s wall, 33.11 MB peak, **0.07 CU** already recorded in the canonical GPU ledger (cumulative 30.32 / 80 CU, reserve ≥30 CU, balance 240.75 CU).
- A7.2 GPU control-model improvement work is **BLOCKED this cycle** by (1) GPU disabled directive, and (2) training-use data holds:
  - A6 commentary data: HELD pending rights/source/contract confirmation.
  - OpenCode Go / DeepSeek outputs: HELD for SFT/DPO/distillation/training pending terms confirmation.
- No new GPU training was run and no DeepSeek/A6 data was used for training. `results/gpu_control_status.json` records `gpu_used=false`, `gpu_cu=0`, `gpu_session=""`.
- A7.2 frozen data manifest pins the Stage A7 inputs for future contract-aware evaluation; it does not authorize training use.
- When GPU + rights are separately enabled, the candidate plan is: device-observable features only; existing rule baselines + Stage A7 M1–M9 models as baselines; synthetic weak-label smoke test first; adopt only on measured improvement with independent validation; no additional API; preserve deletion/consent/budget/safety guards.
