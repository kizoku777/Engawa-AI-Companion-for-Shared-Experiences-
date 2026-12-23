# PROTOCOL_PILOT_PREREGISTRATION — Stage A7.2 G19-ALT-002 / G19-ALT-003

- Created (JST): 2026-12-23T13:22:28+09:00
- Status: **PREREGISTERED BEFORE PILOT GENERATION**; CPU-only preparation; 0 paid API calls/$0; 0 GPU CU; 0 new pilot tokens at registration.
- Model / path: `opencode-go/deepseek-v4.1-flash` via existing isolated OpenCode Go research path (`scripts/generate_a72.py`: clean temp workspace, tools denied, conversation-only, fresh session, serial `workers=1`, one attempt recorded). Not paid direct API.
- Frozen scene file: `data/scenarios_a72_protocol.jsonl` (sha256 `bc04ba93f59d445b332e9071f5e16463dd83531dc1c046f77a68a2ae52005e15`), **24 scenes = 12 single + 12 duo**:
  - 8 existing format scenes for paired comparison against frozen FMT_pipe / FMT_json_full (`a7_c0001, a7_c0026, a7_c0031, a7_c0063, a7_c0074, a7_c0080, a7_c0082, a7_c0095`).
  - 16 held-out scenes (8 single / 8 duo) sampled with seed 20261223 from the frozen A7 pool excluding all prior A7.2 subset IDs (format/single/banter/user/retry).
- Protocols (48 rows = 24 scenes x 2):
  - **P0 (`P0_plain_lines`)**: plain Japanese utterance text only, one per line, 1-4 lines, no JSON, no speaker labels, no prefixes. Client deterministically assigns speaker: single -> A; duo -> alternating A/B by line index. Reasoning/emotion/display/cancel are not generated.
  - **P1 (`P1_labeled_lines`)**: same with single-letter `A:`/`B:` tags (single allows A only; ASCII/fullwidth colon accepted); 1-4 lines, <=60 chars/line.
  - Both use the same G dynamic content base as the frozen format baseline, with the inline JSON literal/zero-line allowance and `speaker` instruction sanitized for plain-line output (prompt isolation approximately format-only; exact prompt builder is `scripts/prompts_a72.py`).
- Strict parser contract (fail-closed): non-empty, 1-4 non-empty lines, each <=60 chars, no JSON/code fence/markdown/list/speaker-prefix/meta leak; timeout or empty output fails. For P0 any `A:`/`B:`/`A|` prefix fails; for P1 every line must match `A:`/`B:`.

## Pre-registered decision gate (computed against frozen baseline before pilot)

Frozen baseline on the same 8 paired scenes (actual rows in `data/deepseek_formats.jsonl`):
- FMT_pipe strict: **6/8 (0.7500)**; failures = {'strict_success': 6, 'parse_failure': 0, 'timeout': 0, 'empty_output': 0, 'contamination/meta_leak': 2, 'hit_cap': 0, 'other': 0}.
- FMT_json_full strict: **6/8 (0.7500)**; failures = {'strict_success': 6, 'parse_failure': 0, 'timeout': 0, 'empty_output': 1, 'contamination/meta_leak': 1, 'hit_cap': 0, 'other': 0}.
- Pipe screen-grounding refined all-attempts: 0.7500; user-reply refined all-attempts: 1.0; banter strict: 72.5; single strict: 92.5; output tokens / valid line (all-attempt): 25.56.

**Continue only if ALL hold:**
1. At least one of P0/P1 has paired all-attempt contract strict success **>= 7/8** (strictly greater than frozen pipe 6/8).
2. Across all pilot attempts, empty_output + timeout + contamination/meta_leak **< 50%**.
3. No proxy regression vs frozen pipe on the paired scenes: refined screen-grounding all-attempt rate >= 0.7; refined user-reply all-attempt rate >= 0.95; strict banter proxy >= 67.5; strict single proxy >= 87.5; all-attempt output tokens per valid line <= 25.56.
4. Complete-line incremental parser replay passes for the protocol (line-delimited output, complete lines emitted before end; not direct-API streaming latency).

**Early stop (inspected after first 8 serial attempts = 4 paired scenes x P0/P1):** if (empty_output + timeout + contamination/meta_leak) / 8 >= 0.50, stop immediately; record `stopped_early=true`; do not run remaining 40 rows.

**On gate failure:** stop prompt-only iteration and escalate to owner-gated direct API (G19-GATE-001) and human validation (G19-VALIDATE-001). No 99.5% / 98% claims from this 48-row pilot.

## Reporting contract (G19-ALT-003)
- Report all-attempt and strict-conditional denominators separately for contract success, empty/timeout/meta-leak, output tokens per valid line, user-reply/screen-grounding/banter proxies, incremental-display compatibility, and wall time.
- Proxies are deterministic heuristics, not human ratings. Wall time is explicitly **T3/OpenCode CLI wall including harness overhead — NOT direct API latency/TTFT**.
- Paid direct API stays 0 calls/$0; human ratings 0; independent non-DeepSeek judge 0; Android device E2E unverified; GPU disabled/0 CU.
