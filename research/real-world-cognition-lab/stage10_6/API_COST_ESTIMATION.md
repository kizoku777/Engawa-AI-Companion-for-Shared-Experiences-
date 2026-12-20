# Stage 10.6 — API Cost & Token Estimation (Mocked; 0 Paid API Calls)

- Branch `research/stage10.6-semantic-game-distillation`. **Paid external API calls in Stage 10.6: 0.** All teacher attempts use local/Colab GPU with open Apache-2.0 models; no DeepSeek/VLM API is called. All cloud-consultation numbers below are **estimates from a mock rule**, not billed measurements.
- Cloud consultation Layer 5 is evaluated as **proposal counts and token estimates only** (`cascade_eval.py`, `phase7_longrun.py`); no network/API request is made.

## 1. Token assumptions (parameters, not provider quotes)

| Parameter | Value | Basis |
|---|---|---|
| `tokens_per_consultation` | **1,450** (≈1,200 input tokens: 4 image tiles + structured game event/evidence JSON + instruction; ≈250 output tokens JSON) | Assumption for a hypothetical vision/LLM API call; image tokenization varies by provider/model |
| Naive baseline | all observation windows (2 fps → 120 windows/min) sent at 1,450 tokens each | Hypothetical "send every frame to cloud VLM" |
| Cascade policy | proposals only when high-score/important + uncertain/critical with cooldown/dedup; local GPU/CV layers cost no API tokens | Mock policy in `cascade_eval.py` / `phase7_longrun.py` |
| Monetary cost | **$0 actual**; formula: `cost = (tokens_in/1e6)*P_in + (tokens_out/1e6)*P_out` | Unit prices intentionally left as deployment-time parameters; no provider price asserted. Any future paid consultation requires user opt-in and budget cap. |

## 2. Measured token estimates (mock proposals; synthetic/held-out windows)

### 2.1 Teacher windows v2 (final_test 93 windows; rule proposal from cascade layer 5)

| Policy | Consultations | Tokens | Notes |
|---|---|---|---|
| Naive all windows | 93 | 134,850 | hypothetical 1,450 tokens/window |
| Cascade layer-5 mock proposals | **6** (6.5% of windows) | **8,700** | 1 of 6 on a negative window (16.7% unnecessary); **15.5× token reduction** estimate |

### 2.2 Virtual long-run synthetic streams (Stage 10.6 mock cascade; 1,450 tokens/proposal)

| Virtual duration | Naive 2 fps all-frame tokens | Mock cascade proposals | Mock cascade tokens | Token reduction est. | Proposals/min |
|---|---|---|---|---|---|
| 15 min | 2,610,000 | 10 | 14,500 | 180.0× | 0.667 |
| 30 min | 5,220,000 | 21 | 30,450 | 171.4× | 0.700 |
| 60 min | 10,440,000 | 40 | 58,000 | 180.0× | 0.667 |
| 120 min | 20,880,000 | 80 | 116,000 | 180.0× | 0.667 |

- Token reduction scales linearly because proposal rate is ~0.67/min and naive rate is 120/min × 1,450 tokens. These are **virtual synthetic streams** (not real-time/device or real-game); Layer 3 OCR is mock invocation count; proposal usefulness is not human-evaluated.
- **Unnecessary proposals:** in the 120-min virtual run, mock proposal logic reported 0 duplicate-type proposals; on final_test windows 1/6 proposals hit a negative label. Real-world cost depends on the accepted precision of the trigger; do not deploy cloud consultation from these estimates.

## 3. Local teacher compute cost (CU, not API)

- Stage 10.6 acquired **one L4 session** (`engawa-s10.6-lead`, rate 2.73 CU/hr) after A100 refused HTTP 503 and earlier refusals during `engawa-s11-lead`; budget cap 30 CU, shared reserve 30 CU. Session READY balance 83.59 CU (~15:41) → final balance **79.69 CU** after stopping our session at 17:12:39 → **account delta 3.90 CU** (L4 nominal ~4.1 CU for ~1.5 h; concurrent unrelated `engawa-sw-cpu` CPU session ~0.02 CU included). Far below the 30 CU cap; reserve 79.69 CU ≥ 30 CU. Details: `CU_USAGE.md`.
- Teacher inference cost is GPU CU/time, not per-token API fees: Qwen3-VL-2B 8.9–11.4 s/window (4.5 GB VRAM), 4B 8.5 s/window (9.2 GB), 8B 13.2 s/window (17.9 GB); InternVL3-2B failed to load (0 records). 2B modes A–G on 42 windows used ~51 min ≈ 2.3 CU nominal; 4B/8B on 30 windows used ~13 min ≈ 0.6 CU nominal.
- Local/Colab teacher inference (Qwen3-VL/InternVL) has **no per-token API fee**; cost is GPU CU + time. DINOv2/SigLIP CPU runs used 0 CU but took 269 s / 375 s for 1,176 frames each on local CPU.
- Prior Stage 15 Astra cost estimate (3 h/day × 30 days: ~144 JPY no cache / ~88 JPY with half hits) is a **reference from another branch** for cloud chat consultation; it is not a Stage 10.6 measurement or quote. Any cloud `consult_cloud_llm` path should reuse the product's existing budget/consent controls and be capped.

## 4. Privacy and consent conditions for any future real call

1. Never auto-call a paid API from Stage 10.6; proposals remain UI/companion suggestions or gated by explicit user opt-in.
2. Send only minimal structured event/evidence summary (no raw screenshots/OCR text unless user explicitly consents); respect deletion closure (no deleted events in prompts).
3. Enforce per-session/daily token & currency budgets, backoff, and RuntimeBudget SEVERE veto.
4. Re-measure real latency/cost/usefulness with human raters before claiming token-saving benefits; current estimates are mock.
