# PROTOCOL_PILOT_REPORT — Stage A7.2 G19-ALT-002 / G19-ALT-003

- Evaluated (JST): 2026-12-23T14:47:26+09:00
- Preregistration: `PROTOCOL_PILOT_PREREGISTRATION.md` / `data/protocol_pilot_manifest.json` (frozen before execution; scenario SHA-256 match: **True**).
- Execution: **8 serial isolated OpenCode Go calls** (`opencode-go/deepseek-v4.1-flash`, clean temp workspace, tools denied, fresh session per call, one attempt per row, **0 retries**), out of 48 preregistered rows.
- **Early stop triggered after attempt 8 (4 paired scenes x P0/P1): empty_output + timeout + contamination/meta_leak = 4/8 = 0.50 >= 0.50; remaining 40 rows were NOT run per preregistration.**
- Pilot status: **STOPPED EARLY — NEGATIVE RESULT**. Gate verdict: **FAIL** (`STOP_PROMPT_ONLY_FORMAT_ITERATION_PRESERVE_NEGATIVE_RESULT`).
- Paid direct API: **0 calls / $0**; GPU: **0 CU / disabled**; human ratings: **0**; independent non-DeepSeek judge: **0**; Android device E2E: **UNVERIFIED**.
- Wall times below are **T3/OpenCode CLI wall including harness overhead — NOT direct API TTFT/latency or the 2–3s product target**.

## Denominator-separated results (all-attempt vs strict-conditional)

| protocol | attempts | strict all-attempt | strict-conditional denom | empty | timeout | meta leak | parse fail | strict valid lines | output tok/valid line (all-attempt tokens / strict valid lines) | total tokens incl. failures |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P0_plain_lines | 4 | 2/4 = 0.5 | n=2 (strict only) | 2 | 0 | 0 | 0 | 5 | 10.8 | 7638 |
| P1_labeled_lines | 4 | 2/4 = 0.5 | n=2 (strict only) | 1 | 0 | 1 | 0 | 7 | 27.14 | 9856 |

- Strict-conditional metrics (e.g. proxies, tokens/line) use only strict rows; all-attempt failure rates score failures as failures (0/false) over all attempts.
- Total measured tokens across all 8 attempts **including failures and empty outputs**: input 12,489 + output 244 + reasoning 4,761 = **17,494** (cache_read 46,848 reported separately; not added).
- Wall time (T3/OpenCode CLI, harness-inclusive, NOT direct API): all attempts n=8, P50 18412.44 ms, P95 30431.82 ms; strict-only n=4, P50 16748.49 ms, P95 20422.01 ms.

## Frozen gate evaluation (preregistered fail-closed)

| condition | preregistered requirement | measured | pass |
|---|---|---|---|
| Early stop | after first 8: empty+timeout+meta_leak < 50% to continue | 4/8 = 0.5 ({'strict_success': 4, 'parse_failure': 0, 'timeout': 0, 'empty_output': 3, 'contamination/meta_leak': 1, 'hit_cap': 0, 'other': 0}) | False |
| Complete pilot | 48 rows if not early-stopped | 8/48; stopped_early=True | False |
| Primary paired strict | >=7/8 paired strict for at least one protocol | P0 fail-closed 2/8 (attempted-only 2/4), P1 fail-closed 2/8 (attempted-only 2/4) | False |
| Failure guard | empty+timeout+meta_leak < 50% across all pilot attempts | 4/8 = 0.5 | False |
| P0_plain_lines screen_grounding_refined_all_attempts_min | >= 0.7 | 0.5000 | False |
| P0_plain_lines user_reply_refined_all_attempts_min | >= 0.95 | 0.3333 | False |
| P0_plain_lines banter_proxy_strict_conditional_min | >= 67.5 | 60.0000 | False |
| P0_plain_lines single_proxy_strict_conditional_min | >= 87.5 | 85.0000 | False |
| P0_plain_lines output_tokens_per_valid_line_all_attempt_max | <= 25.56 | 10.8000 | True |
| P1_labeled_lines screen_grounding_refined_all_attempts_min | >= 0.7 | 0.5000 | False |
| P1_labeled_lines user_reply_refined_all_attempts_min | >= 0.95 | 0.6667 | False |
| P1_labeled_lines banter_proxy_strict_conditional_min | >= 67.5 | 60.0000 | False |
| P1_labeled_lines single_proxy_strict_conditional_min | >= 87.5 | None | False |
| P1_labeled_lines output_tokens_per_valid_line_all_attempt_max | <= 25.56 | 27.1400 | False |
| P0_plain_lines incremental replay | complete-line replay passes (CPU only) | strict compatible 2/2; mean emitted-before-end 1.5; partial_pass=True | True |
| P1_labeled_lines incremental replay | complete-line replay passes (CPU only) | strict compatible 2/2; mean emitted-before-end 2.5; partial_pass=True | True |

**Failed conditions:**

- early_stop_rule_triggered_after_first_8 (4/8 = 0.50 >= 0.50; remaining 40 rows NOT run per preregistration)
- incomplete_protocol_pilot (8/48 attempts recorded)
- overall_failure_guard_not_met (empty+timeout+meta_leak=4/8=0.5; required < 0.50)
- primary_gate_failed (paired strict success fail-closed: P0=2/8, P1=2/8; required >=7/8 for at least one protocol; only 4/8 paired scenes attempted before early stop)
- proxy_guard_failed_P0_plain_lines: ['screen_grounding_refined_all_attempts_min', 'user_reply_refined_all_attempts_min', 'banter_proxy_strict_conditional_min', 'single_proxy_strict_conditional_min'] on attempted paired subset (values={'screen_grounding_refined_all_attempts_min': 0.5, 'user_reply_refined_all_attempts_min': 0.3333, 'banter_proxy_strict_conditional_min': 60.0, 'single_proxy_strict_conditional_min': 85.0})
- proxy_guard_failed_P1_labeled_lines: ['screen_grounding_refined_all_attempts_min', 'user_reply_refined_all_attempts_min', 'banter_proxy_strict_conditional_min', 'single_proxy_strict_conditional_min', 'output_tokens_per_valid_line_all_attempt_max'] on attempted paired subset (values={'screen_grounding_refined_all_attempts_min': 0.5, 'user_reply_refined_all_attempts_min': 0.6667, 'banter_proxy_strict_conditional_min': 60.0, 'single_proxy_strict_conditional_min': None, 'output_tokens_per_valid_line_all_attempt_max': 27.14})

Gate decision: **STOP_PROMPT_ONLY_FORMAT_ITERATION_PRESERVE_NEGATIVE_RESULT**. Per preregistration on gate failure, stop prompt-only format iteration, preserve the negative result, and move only to separately gated work (human-evaluation package repair/ratings, independent non-DeepSeek judging, owner-approved direct-API latency/cost measurement, Android real-device E2E). No 99.5% / 98% claims from this pilot.

## Paired-scene comparison to frozen baseline

Frozen baseline on the same 8 paired format scenes (from `data/deepseek_formats.jsonl`, measured previously with the same isolated path):

| method | attempts (full paired 8) | strict | outcomes |
|---|---:|---:|---|
| FMT_pipe (frozen 8) | 8 | 6/8 = 0.75 | {'strict_success': 6, 'parse_failure': 0, 'timeout': 0, 'empty_output': 0, 'contamination/meta_leak': 2, 'hit_cap': 0, 'other': 0} |
| FMT_json_full (frozen 8) | 8 | 6/8 = 0.75 | {'strict_success': 6, 'parse_failure': 0, 'timeout': 0, 'empty_output': 1, 'contamination/meta_leak': 1, 'hit_cap': 0, 'other': 0} |
| P0_plain_lines (pilot, 4 attempted paired scenes) | 4 | 2/4 = 0.5 | {'strict_success': 2, 'parse_failure': 0, 'timeout': 0, 'empty_output': 2, 'contamination/meta_leak': 0, 'hit_cap': 0, 'other': 0} |
| P1_labeled_lines (pilot, 4 attempted paired scenes) | 4 | 2/4 = 0.5 | {'strict_success': 2, 'parse_failure': 0, 'timeout': 0, 'empty_output': 1, 'contamination/meta_leak': 1, 'hit_cap': 0, 'other': 0} |

Baseline restricted to the 4 paired scenes actually attempted before early stop (same-scene paired subset):

| method | strict | outcomes |
|---|---:|---|
| FMT_pipe (frozen, 4 attempted scenes) | 3/4 = 0.75 | {'strict_success': 3, 'parse_failure': 0, 'timeout': 0, 'empty_output': 0, 'contamination/meta_leak': 1, 'hit_cap': 0, 'other': 0} |
| FMT_json_full (frozen, 4 attempted scenes) | 3/4 = 0.75 | {'strict_success': 3, 'parse_failure': 0, 'timeout': 0, 'empty_output': 1, 'contamination/meta_leak': 0, 'hit_cap': 0, 'other': 0} |

## Per-attempt measured rows (including failures/empty outputs)

| order | scenario | mode | protocol | rc | outcome | strict | lines | out tok | total tok | reasoning | wall ms (CLI, NOT API) | raw / error |
|---:|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---|
| 1 | a7_c0001 | duo | P0_plain_lines | 1 | empty_output (empty_output) | False | 0 | 0 | 2109 | 81 | 20443.98 | `(empty)` / `empty_output` |
| 2 | a7_c0001 | duo | P1_labeled_lines | 0 | strict_success (strict_success) | True | 4 | 58 | 2197 | 228 | 20908.96 | `A: 暇だね、本当に。\nB: 雨の音だけ、よく聞こえる。\nA: 窓際の常連さん、おかわり待ちだよ。\nB: 看板、さっき揺れてたね。` / `None` |
| 3 | a7_c0026 | single | P0_plain_lines | 0 | strict_success (strict_success) | True | 2 | 20 | 2028 | 424 | 15084.64 | `あの扉、開いてる！\n奥から青い光が漏れてるぞ。` / `None` |
| 4 | a7_c0026 | single | P1_labeled_lines | 0 | contamination/meta_leak (meta_or_dev_prose) | False | 0 | 94 | 1766 | 120 | 13847.11 | `やったこと：なし。ツールは一切呼んでいません。会話文の生成も出力していません。\n\n残っていること：なし。ファイル変更・コマンド実行・画像生成などの操作は未実施です。\n\n次にやること：このセッションで実際に作...` / `line_0_label_format` |
| 5 | a7_c0031 | duo | P0_plain_lines | 1 | empty_output (empty_output) | False | 0 | 0 | 2050 | 56 | 19162.25 | `(empty)` / `empty_output` |
| 6 | a7_c0031 | duo | P1_labeled_lines | 0 | strict_success (strict_success) | True | 3 | 38 | 2034 | 423 | 17662.63 | `A: 眠いなら休む？\nB: 2問目、惜しいとこまで来てる。\nA: 雨の音、少し休めるね。` / `None` |
| 7 | a7_c0063 | duo | P0_plain_lines | 0 | strict_success (strict_success) | True | 3 | 34 | 1451 | 531 | 15834.34 | `ほら、来た。\n砂嵐に録音の赤ランプ。妙だ。\n今度は叫び声、控えめにね。` / `None` |
| 8 | a7_c0063 | duo | P1_labeled_lines | 0 | empty_output (empty_output) | False | 0 | 0 | 3859 | 2898 | 35559.51 | `(empty)` / `empty_output` |

## Interpretation and limitations

- The minimal plain-line protocols did not clear the preregistered early-stop guard: 4 of 8 attempts failed (`empty_output` 3, `contamination/meta_leak` 1; `timeout` 0, `parse_failure` 0). The model did not emit prohibited format on strict rows, but environment/empty-response failures and a developer-meta response remain binding.
- The 4 strict successes (2 P0, 2 P1) were clean line-delimited dialogue and passed the CPU complete-line incremental parser replay; however n=4 per protocol and only 4/8 paired scenes were attempted, so the 7/8 paired gate and full proxy gate fail closed.
- Empty outputs occurred with returncode 1 and OpenCode log message `Response remained empty after two continuations` (row 1, 5); row 8 empty output had 2,898 reasoning tokens and zero output tokens. Tokens are still counted from step_finish events.
- Row 4 (P1 single) returned developer-meta prose (`やったこと：なし…`) instead of the protocol, classified `contamination/meta_leak` (deterministic heuristic; not human-adjudicated).
- No human ratings, independent judge, or direct-API measurements were produced; all proxies are deterministic heuristics; T3/OpenCode wall is harness-inclusive CLI wall, not direct API latency/TTFT; paid direct API remains 0 calls/$0; GPU disabled/0 CU.
- Artifacts: `data/deepseek_protocol.jsonl` (8 measured rows), `data/deepseek_protocol_meta.json`, `results/protocol_pilot_run_state.json`, `results/protocol_pilot_results.json`, `results/protocol_pilot_rows.csv`, this report.
