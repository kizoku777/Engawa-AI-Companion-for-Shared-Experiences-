# A4 latency/E2 GPU benchmark report (a4_latency_lat_20261223_070929)

注意: 本結果はColab GPU上のOSSモデル実測。有料DeepSeek API速度ではない。E2のイベント時刻は合成トレース、表示はルールベースで、TTS/Android実機・人間/独立Judge品質評価は含まない。

### constrained_packages

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=97.93s / completed=True
- package probe: `{"xgrammar": {"installed": true, "version": "unknown", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}, "llguidance": {"installed": true, "version": "1.11.0", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}}` / skipped=[] / prepare_errors={}

| backend | cap | mode | n | parse failure | strict success | timeout | hit cap | tokens mean | first P50 | full P50 | full P95 | mask P50 | parse P50 |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llguidance | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1504 | 3532 | 3539 | 49 | 1 |
| llguidance | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1020 | 2649 | 2735 | 35 | 1 |
| llguidance | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1476 | 2976 | 3257 | 38 | 1 |
| llguidance | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 934 | 2769 | 2898 | 37 | 1 |
| unconstrained | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1444 | 3466 | 3473 | 0 | 1 |
| unconstrained | 64 | single | 2 | 100.0% | 0.0% | 0.0% | 50.0% | 45.0 | 2421 | 2612 | 3601 | 0 | 2 |
| unconstrained | 96 | duo | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 81.5 | 2113 | 4533 | 4786 | 0 | 1 |
| unconstrained | 96 | single | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 66.0 | 2461 | 3677 | 3758 | 0 | 1 |
| xgrammar | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1538 | 3562 | 3626 | 25 | 1 |
| xgrammar | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1018 | 2602 | 2659 | 19 | 1 |
| xgrammar | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1442 | 2919 | 3211 | 20 | 1 |
| xgrammar | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 916 | 2726 | 2892 | 19 | 1 |

- reference prior SchemaFsm: `{"experiment": "A4-G10-REPAIR-001", "model": "Qwen2.5-0.5B-Instruct CPU", "schema": "six-field G10 schema", "strict_schema_rate": 1.0, "natural_completion_rate": 0.2917, "note": "different model/schema/CPU; not directly paired with this GPU minimal-schema run"}`

### e2_methods_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=144.76s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 30.5 | 75.0% | 0.0% | 687 | 687 | 3677 | 0 | - | -/- | -/- | - | 0.0 | 12.5% | 50.0% | 62.5% |
| B_batch | 8 | 1.0 | 31.9 | 50.0% | 0.0% | 753 | 1950 | 2201 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 75.0% | 0.0% |
| D_stream | 8 | 1.0 | 36.2 | 50.0% | 0.0% | 969 | 969 | 2884 | 0 | - | -/- | -/- | - | 0.0 | 62.5% | 50.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 16.1 | 87.5% | 0.0% | 620 | 620 | 633 | 0 | - | 22/34 | 659/661 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| F_stream_selective | 8 | 1.5 | 16.0 | 100.0% | 0.0% | 623 | 617 | 644 | 0 | - | 20/52 | 654/681 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 16.4 | 75.0% | 0.0% | 615 | 614 | 622 | 0 | - | 15/25 | 657/682 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 69.8 | 62.5% | 0.0% | 966 | 3929 | 4478 | 2475 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 71.1 | 0.0% | 0.0% | 682 | 1802 | 5241 | 378 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 62.5% | 0.0% |

### e2_methods_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=210.34s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 31.1 | 100.0% | 0.0% | 1091 | 1091 | 2987 | 0 | - | -/- | -/- | - | 0.0 | 0.0% | 87.5% | 25.0% |
| B_batch | 8 | 1.0 | 46.4 | 87.5% | 0.0% | 1266 | 3287 | 4262 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| D_stream | 8 | 1.0 | 41.6 | 75.0% | 0.0% | 1107 | 1107 | 3537 | 0 | - | -/- | -/- | - | 0.0 | 18.8% | 100.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 15.2 | 100.0% | 0.0% | 633 | 633 | 653 | 0 | - | 44/55 | 1173/1302 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| F_stream_selective | 8 | 1.5 | 15.0 | 100.0% | 0.0% | 632 | 632 | 659 | 0 | - | 34/59 | 1034/1428 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 14.8 | 100.0% | 0.0% | 622 | 622 | 653 | 0 | - | 33/55 | 1123/1160 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 82.2 | 87.5% | 0.0% | 1139 | 6070 | 6811 | 4558 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 85.0 | 0.0% | 0.0% | 1354 | 3425 | 7033 | 1928 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 100.0% | 0.0% |

### latency_custom_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=106.65s, completed=True, requests=40, failures=29, timeouts=0, strict_success=27.5%
- **First meaningful P50: 1000 ms** (target ≤ 1000 ms: PASS)
- **Full generation P50/P95/P99: 1819 / 2626 / 2888 ms** (target P95 ≤ 3000 ms: PASS; stretch ≤ 2000 ms)
- ≤2s rate: 67.5% / ≤3s rate: 100.0% / gap within 150–600ms: 70.6%
- component P50 ms: preprocess=2, prefill=70, decode=1745, parse=0, display_schedule=0, decode tok/s=18.075
- quality heuristics: screen_grounded=55.0%, repetition_flag=7.5%, user_reply=29.2%, mean_chars=11.7
- success-only: n=11, first P50=617ms, full P95=2757ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 3 | 0 | 642 | 1806 | 2392 | 100.0% | 80.0% | 80.0% | 0.0% | 33.3% |
| 128 | custom | single | 5 | 3 | 0 | 932 | 1827 | 2478 | 100.0% | 70.0% | 40.0% | 0.0% | 33.3% |
| 48 | custom | duo | 5 | 3 | 0 | 669 | 1835 | 2267 | 100.0% | 60.0% | 60.0% | 20.0% | 33.3% |
| 48 | custom | single | 5 | 5 | 0 | 1727 | 1921 | 2663 | 100.0% | 87.5% | 40.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 2 | 0 | 636 | 1670 | 2519 | 100.0% | 66.7% | 40.0% | 0.0% | 33.3% |
| 64 | custom | single | 5 | 4 | 0 | 1159 | 1586 | 1835 | 100.0% | 87.5% | 60.0% | 20.0% | 0.0% |
| 96 | custom | duo | 5 | 5 | 0 | 1441 | 1994 | 2577 | 100.0% | 60.0% | 80.0% | 0.0% | 33.3% |
| 96 | custom | single | 5 | 4 | 0 | 670 | 1807 | 2817 | 100.0% | 60.0% | 40.0% | 20.0% | 33.3% |

### latency_custom_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=159.23s, completed=True, requests=40, failures=18, timeouts=0, strict_success=55.0%
- **First meaningful P50: 1207 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 2963 / 3846 / 4154 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 0.0% / ≤3s rate: 50.0% / gap within 150–600ms: 28.2%
- component P50 ms: preprocess=2, prefill=148, decode=2817, parse=0, display_schedule=0, decode tok/s=13.96
- quality heuristics: screen_grounded=77.5%, repetition_flag=0.0%, user_reply=62.5%, mean_chars=14.9
- success-only: n=22, first P50=1125ms, full P95=3696ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 2 | 0 | 1269 | 2822 | 4171 | 60.0% | 10.0% | 80.0% | 0.0% | 66.7% |
| 128 | custom | single | 5 | 3 | 0 | 1513 | 3061 | 3425 | 40.0% | 50.0% | 100.0% | 0.0% | 66.7% |
| 48 | custom | duo | 5 | 3 | 0 | 1317 | 3337 | 3496 | 20.0% | 20.0% | 80.0% | 0.0% | 66.7% |
| 48 | custom | single | 5 | 2 | 0 | 1301 | 3190 | 3619 | 20.0% | 50.0% | 80.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 1 | 0 | 1125 | 2697 | 3595 | 80.0% | 12.5% | 100.0% | 0.0% | 66.7% |
| 64 | custom | single | 5 | 2 | 0 | 924 | 2532 | 3672 | 80.0% | 10.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | duo | 5 | 2 | 0 | 1153 | 3364 | 3803 | 40.0% | 30.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | single | 5 | 3 | 0 | 1693 | 2796 | 3455 | 60.0% | 40.0% | 60.0% | 0.0% | 66.7% |

### quality_judge

- judge model: `Qwen/Qwen2.5-7B-Instruct` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / samples=17 / parse_rate=100.0% / tokens=11643
- 注: 補助OSS Judge（Qwen2.5-3B）であり、最終的な独立/人間評価の代替ではない。

| model | config | n | natural | interest | screen_fit | user_reply | repetition_low | completeness | overall |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen/Qwen3-1.7B | A_serial|duo | 1 | 5.0 | 3.0 | 4.0 | None | 2.0 | None | 4.0 |
| Qwen/Qwen3-1.7B | A_serial|single | 1 | 5.0 | 3.0 | 5.0 | 5.0 | 2.0 | 4.0 | 4.0 |
| Qwen/Qwen3-1.7B | B_batch|duo | 1 | 5.0 | 3.0 | 4.0 | None | 4.0 | 4.0 | 4.0 |
| Qwen/Qwen3-1.7B | B_batch|single | 1 | 5.0 | 2.0 | 4.0 | None | 3.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | D_stream|duo | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | D_stream|single | 1 | 5.0 | 2.0 | 3.0 | None | 4.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | E_stream_cancel|duo | 1 | 5.0 | 2.0 | 3.0 | None | 4.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | E_stream_cancel|single | 1 | 4.0 | 2.0 | 3.0 | None | 2.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | F_stream_selective|duo | 1 | 5.0 | 2.0 | 3.0 | None | 4.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | F_stream_selective|single | 1 | 5.0 | 2.0 | 3.0 | None | 4.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | G_variable_prefetch|duo | 1 | 5.0 | 2.0 | 3.0 | None | 4.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | G_variable_prefetch|single | 1 | 4.0 | 2.0 | 3.0 | None | 2.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | H_parallel_latest|duo | 1 | 5.0 | 2.0 | 3.0 | None | 4.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | H_parallel_latest|single | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | I_parallel_oldest|duo | 1 | 5.0 | 3.0 | 4.0 | None | 4.0 | 4.0 | 4.0 |
| Qwen/Qwen3-1.7B | I_parallel_oldest|single | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 2.0 | 3.0 |
| Qwen/Qwen3-4B | cap48|custom|single | 1 | 5.0 | 4.0 | 5.0 | 5.0 | 4.0 | 5.0 | 4.0 |

| model | e2_method | mode | n | natural | interest | screen_fit | user_reply | completeness | overall |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen/Qwen3-1.7B | A_serial | duo | 1 | 5.0 | 3.0 | 4.0 | None | None | 4.0 |
| Qwen/Qwen3-1.7B | A_serial | single | 1 | 5.0 | 3.0 | 5.0 | 5.0 | 4.0 | 4.0 |
| Qwen/Qwen3-1.7B | B_batch | duo | 1 | 5.0 | 3.0 | 4.0 | None | 4.0 | 4.0 |
| Qwen/Qwen3-1.7B | B_batch | single | 1 | 5.0 | 2.0 | 4.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | D_stream | duo | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | D_stream | single | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | E_stream_cancel | duo | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | E_stream_cancel | single | 1 | 4.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | F_stream_selective | duo | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | F_stream_selective | single | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | G_variable_prefetch | duo | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | G_variable_prefetch | single | 1 | 4.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | H_parallel_latest | duo | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | H_parallel_latest | single | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
| Qwen/Qwen3-1.7B | I_parallel_oldest | duo | 1 | 5.0 | 3.0 | 4.0 | None | 4.0 | 4.0 |
| Qwen/Qwen3-1.7B | I_parallel_oldest | single | 1 | 5.0 | 2.0 | 3.0 | None | 2.0 | 3.0 |
