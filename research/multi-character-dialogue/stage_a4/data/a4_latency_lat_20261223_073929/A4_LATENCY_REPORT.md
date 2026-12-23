# A4 latency/E2 GPU benchmark report (a4_latency_lat_20261223_073929)

注意: 本結果はColab GPU上のOSSモデル実測。有料DeepSeek API速度ではない。E2のイベント時刻は合成トレース、表示はルールベースで、TTS/Android実機・人間/独立Judge品質評価は含まない。

### constrained_packages

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=98.51s / completed=True
- package probe: `{"xgrammar": {"installed": true, "version": "unknown", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}, "llguidance": {"installed": true, "version": "1.11.0", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}}` / skipped=[] / prepare_errors={}

| backend | cap | mode | n | parse failure | strict success | timeout | hit cap | tokens mean | first P50 | full P50 | full P95 | mask P50 | parse P50 |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llguidance | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1511 | 3551 | 3565 | 51 | 1 |
| llguidance | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1018 | 2596 | 2666 | 36 | 1 |
| llguidance | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1497 | 3027 | 3330 | 39 | 1 |
| llguidance | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 920 | 2697 | 2863 | 38 | 1 |
| unconstrained | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1480 | 3527 | 3529 | 0 | 1 |
| unconstrained | 64 | single | 2 | 100.0% | 0.0% | 0.0% | 50.0% | 45.0 | 2397 | 2586 | 3571 | 0 | 2 |
| unconstrained | 96 | duo | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 81.5 | 2074 | 4524 | 4828 | 0 | 1 |
| unconstrained | 96 | single | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 66.0 | 2453 | 3679 | 3731 | 0 | 1 |
| xgrammar | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1514 | 3555 | 3557 | 27 | 1 |
| xgrammar | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1016 | 2615 | 2664 | 19 | 1 |
| xgrammar | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1479 | 2991 | 3288 | 22 | 1 |
| xgrammar | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 931 | 2719 | 2873 | 20 | 1 |

- reference prior SchemaFsm: `{"experiment": "A4-G10-REPAIR-001", "model": "Qwen2.5-0.5B-Instruct CPU", "schema": "six-field G10 schema", "strict_schema_rate": 1.0, "natural_completion_rate": 0.2917, "note": "different model/schema/CPU; not directly paired with this GPU minimal-schema run"}`

### e2_methods_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=142.73s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 30.5 | 75.0% | 0.0% | 677 | 677 | 3640 | 0 | - | -/- | -/- | - | 0.0 | 12.5% | 50.0% | 62.5% |
| B_batch | 8 | 1.0 | 31.9 | 50.0% | 0.0% | 720 | 1852 | 2166 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 75.0% | 0.0% |
| D_stream | 8 | 1.0 | 36.2 | 50.0% | 0.0% | 944 | 944 | 2811 | 0 | - | -/- | -/- | - | 0.0 | 62.5% | 50.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 16.2 | 87.5% | 0.0% | 626 | 623 | 629 | 0 | - | 23/29 | 639/643 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| F_stream_selective | 8 | 1.5 | 16.1 | 100.0% | 0.0% | 622 | 613 | 633 | 0 | - | 21/34 | 646/705 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 16.4 | 75.0% | 0.0% | 618 | 613 | 626 | 0 | - | 16/26 | 658/686 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 69.8 | 62.5% | 0.0% | 986 | 3916 | 4481 | 2462 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 71.1 | 0.0% | 0.0% | 669 | 1750 | 5049 | 332 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 62.5% | 0.0% |

### e2_methods_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=207.4s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 31.1 | 100.0% | 0.0% | 1078 | 1078 | 2975 | 0 | - | -/- | -/- | - | 0.0 | 0.0% | 87.5% | 25.0% |
| B_batch | 8 | 1.0 | 46.4 | 87.5% | 0.0% | 1252 | 3231 | 4218 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| D_stream | 8 | 1.0 | 41.6 | 75.0% | 0.0% | 1112 | 1112 | 3492 | 0 | - | -/- | -/- | - | 0.0 | 18.8% | 100.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 15.2 | 100.0% | 0.0% | 614 | 614 | 640 | 0 | - | 26/40 | 1129/1273 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| F_stream_selective | 8 | 1.5 | 15.0 | 100.0% | 0.0% | 627 | 627 | 641 | 0 | - | 28/43 | 1002/1425 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 14.9 | 100.0% | 0.0% | 625 | 625 | 645 | 0 | - | 34/45 | 1115/1148 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 82.2 | 87.5% | 0.0% | 1104 | 5977 | 6621 | 4434 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 85.0 | 0.0% | 0.0% | 1342 | 3337 | 6993 | 1862 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 100.0% | 0.0% |

### latency_custom_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=105.79s, completed=True, requests=40, failures=29, timeouts=0, strict_success=27.5%
- **First meaningful P50: 982 ms** (target ≤ 1000 ms: PASS)
- **Full generation P50/P95/P99: 1814 / 2634 / 2874 ms** (target P95 ≤ 3000 ms: PASS; stretch ≤ 2000 ms)
- ≤2s rate: 67.5% / ≤3s rate: 100.0% / gap within 150–600ms: 77.6%
- component P50 ms: preprocess=2, prefill=70, decode=1740, parse=0, display_schedule=0, decode tok/s=18.25
- quality heuristics: screen_grounded=55.0%, repetition_flag=7.5%, user_reply=29.2%, mean_chars=11.7
- success-only: n=11, first P50=619ms, full P95=2734ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 3 | 0 | 645 | 1763 | 2341 | 100.0% | 90.0% | 80.0% | 0.0% | 33.3% |
| 128 | custom | single | 5 | 3 | 0 | 943 | 1813 | 2507 | 100.0% | 70.0% | 40.0% | 0.0% | 33.3% |
| 48 | custom | duo | 5 | 3 | 0 | 664 | 1867 | 2317 | 100.0% | 70.0% | 60.0% | 20.0% | 33.3% |
| 48 | custom | single | 5 | 5 | 0 | 1684 | 1864 | 2702 | 100.0% | 87.5% | 40.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 2 | 0 | 624 | 1644 | 2534 | 100.0% | 70.0% | 40.0% | 0.0% | 33.3% |
| 64 | custom | single | 5 | 4 | 0 | 1102 | 1533 | 1798 | 100.0% | 87.5% | 60.0% | 20.0% | 0.0% |
| 96 | custom | duo | 5 | 5 | 0 | 1402 | 1950 | 2501 | 100.0% | 90.0% | 80.0% | 0.0% | 33.3% |
| 96 | custom | single | 5 | 4 | 0 | 672 | 1812 | 2748 | 100.0% | 60.0% | 40.0% | 20.0% | 33.3% |

### latency_custom_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=157.92s, completed=True, requests=40, failures=18, timeouts=0, strict_success=55.0%
- **First meaningful P50: 1197 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 2945 / 3811 / 4065 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 0.0% / ≤3s rate: 50.0% / gap within 150–600ms: 28.2%
- component P50 ms: preprocess=2, prefill=150, decode=2789, parse=0, display_schedule=0, decode tok/s=14.19
- quality heuristics: screen_grounded=77.5%, repetition_flag=0.0%, user_reply=62.5%, mean_chars=14.9
- success-only: n=22, first P50=1127ms, full P95=3684ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 2 | 0 | 1255 | 2823 | 4078 | 60.0% | 10.0% | 80.0% | 0.0% | 66.7% |
| 128 | custom | single | 5 | 3 | 0 | 1471 | 3007 | 3385 | 40.0% | 50.0% | 100.0% | 0.0% | 66.7% |
| 48 | custom | duo | 5 | 3 | 0 | 1271 | 3211 | 3428 | 20.0% | 20.0% | 80.0% | 0.0% | 66.7% |
| 48 | custom | single | 5 | 2 | 0 | 1266 | 3162 | 3595 | 20.0% | 50.0% | 80.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 1 | 0 | 1135 | 2632 | 3575 | 80.0% | 12.5% | 100.0% | 0.0% | 66.7% |
| 64 | custom | single | 5 | 2 | 0 | 898 | 2538 | 3607 | 80.0% | 10.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | duo | 5 | 2 | 0 | 1149 | 3338 | 3764 | 40.0% | 30.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | single | 5 | 3 | 0 | 1626 | 2693 | 3427 | 60.0% | 40.0% | 60.0% | 0.0% | 66.7% |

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
