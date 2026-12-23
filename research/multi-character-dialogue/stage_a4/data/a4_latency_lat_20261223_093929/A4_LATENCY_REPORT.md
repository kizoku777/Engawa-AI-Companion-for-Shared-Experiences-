# A4 latency/E2 GPU benchmark report (a4_latency_lat_20261223_093929)

注意: 本結果はColab GPU上のOSSモデル実測。有料DeepSeek API速度ではない。E2のイベント時刻は合成トレース、表示はルールベースで、TTS/Android実機・人間/独立Judge品質評価は含まない。

### constrained_packages

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=95.17s / completed=True
- package probe: `{"xgrammar": {"installed": true, "version": "unknown", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}, "llguidance": {"installed": true, "version": "1.11.0", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}}` / skipped=[] / prepare_errors={}

| backend | cap | mode | n | parse failure | strict success | timeout | hit cap | tokens mean | first P50 | full P50 | full P95 | mask P50 | parse P50 |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llguidance | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1495 | 3512 | 3519 | 44 | 1 |
| llguidance | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1002 | 2579 | 2621 | 30 | 0 |
| llguidance | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1469 | 2977 | 3238 | 32 | 1 |
| llguidance | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 926 | 2702 | 2827 | 31 | 0 |
| unconstrained | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1488 | 3569 | 3586 | 0 | 0 |
| unconstrained | 64 | single | 2 | 100.0% | 0.0% | 0.0% | 50.0% | 45.0 | 2392 | 2582 | 3563 | 0 | 2 |
| unconstrained | 96 | duo | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 81.5 | 2054 | 4434 | 4743 | 0 | 1 |
| unconstrained | 96 | single | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 66.0 | 2467 | 3700 | 3737 | 0 | 1 |
| xgrammar | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1485 | 3504 | 3507 | 21 | 1 |
| xgrammar | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1013 | 2629 | 2664 | 16 | 0 |
| xgrammar | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1432 | 2918 | 3204 | 17 | 1 |
| xgrammar | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 924 | 2681 | 2854 | 16 | 0 |

- reference prior SchemaFsm: `{"experiment": "A4-G10-REPAIR-001", "model": "Qwen2.5-0.5B-Instruct CPU", "schema": "six-field G10 schema", "strict_schema_rate": 1.0, "natural_completion_rate": 0.2917, "note": "different model/schema/CPU; not directly paired with this GPU minimal-schema run"}`

### e2_methods_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=138.58s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 30.5 | 75.0% | 0.0% | 684 | 684 | 3496 | 0 | - | -/- | -/- | - | 0.0 | 12.5% | 50.0% | 62.5% |
| B_batch | 8 | 1.0 | 31.9 | 50.0% | 0.0% | 708 | 1852 | 2138 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 75.0% | 0.0% |
| D_stream | 8 | 1.0 | 36.2 | 50.0% | 0.0% | 928 | 928 | 2782 | 0 | - | -/- | -/- | - | 0.0 | 62.5% | 50.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 16.8 | 87.5% | 0.0% | 605 | 597 | 650 | 0 | - | 30/50 | 645/667 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| F_stream_selective | 8 | 1.5 | 16.6 | 100.0% | 0.0% | 608 | 588 | 652 | 0 | - | 31/52 | 644/666 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 16.9 | 75.0% | 0.0% | 607 | 591 | 646 | 0 | - | 40/47 | 642/655 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 69.8 | 62.5% | 0.0% | 923 | 3734 | 4274 | 2288 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 71.1 | 0.0% | 0.0% | 660 | 1705 | 4996 | 298 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 62.5% | 0.0% |

### e2_methods_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=207.78s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 31.1 | 100.0% | 0.0% | 1108 | 1108 | 2981 | 0 | - | -/- | -/- | - | 0.0 | 0.0% | 87.5% | 25.0% |
| B_batch | 8 | 1.0 | 46.4 | 87.5% | 0.0% | 1262 | 3318 | 4219 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| D_stream | 8 | 1.0 | 41.6 | 75.0% | 0.0% | 1121 | 1121 | 3505 | 0 | - | -/- | -/- | - | 0.0 | 18.8% | 100.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 15.2 | 100.0% | 0.0% | 632 | 632 | 653 | 0 | - | 37/58 | 1179/1271 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| F_stream_selective | 8 | 1.5 | 15.0 | 100.0% | 0.0% | 627 | 627 | 648 | 0 | - | 26/53 | 1001/1408 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 14.6 | 100.0% | 0.0% | 614 | 614 | 639 | 0 | - | 16/40 | 1120/1173 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 82.2 | 87.5% | 0.0% | 1116 | 5999 | 6725 | 4490 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 85.0 | 0.0% | 0.0% | 1356 | 3362 | 7079 | 1879 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 100.0% | 0.0% |

### latency_custom_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=99.28s, completed=True, requests=40, failures=29, timeouts=0, strict_success=27.5%
- **First meaningful P50: 999 ms** (target ≤ 1000 ms: PASS)
- **Full generation P50/P95/P99: 1800 / 2601 / 2751 ms** (target P95 ≤ 3000 ms: PASS; stretch ≤ 2000 ms)
- ≤2s rate: 72.5% / ≤3s rate: 100.0% / gap within 150–600ms: 78.5%
- component P50 ms: preprocess=2, prefill=68, decode=1729, parse=0, display_schedule=0, decode tok/s=18.6
- quality heuristics: screen_grounded=55.0%, repetition_flag=7.5%, user_reply=29.2%, mean_chars=11.7
- success-only: n=11, first P50=595ms, full P95=2711ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 3 | 0 | 630 | 1711 | 2287 | 100.0% | 100.0% | 80.0% | 0.0% | 33.3% |
| 128 | custom | single | 5 | 3 | 0 | 935 | 1819 | 2458 | 100.0% | 60.0% | 40.0% | 0.0% | 33.3% |
| 48 | custom | duo | 5 | 3 | 0 | 639 | 1798 | 2210 | 100.0% | 70.0% | 60.0% | 20.0% | 33.3% |
| 48 | custom | single | 5 | 5 | 0 | 1688 | 1878 | 2473 | 100.0% | 87.5% | 40.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 2 | 0 | 602 | 1634 | 2447 | 100.0% | 76.7% | 40.0% | 0.0% | 33.3% |
| 64 | custom | single | 5 | 4 | 0 | 1058 | 1532 | 1781 | 100.0% | 87.5% | 60.0% | 20.0% | 0.0% |
| 96 | custom | duo | 5 | 5 | 0 | 1418 | 1919 | 2538 | 100.0% | 90.0% | 80.0% | 0.0% | 33.3% |
| 96 | custom | single | 5 | 4 | 0 | 638 | 1719 | 2723 | 100.0% | 60.0% | 40.0% | 20.0% | 33.3% |

### latency_custom_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=152.9s, completed=True, requests=40, failures=18, timeouts=0, strict_success=55.0%
- **First meaningful P50: 1215 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 2909 / 3774 / 4023 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 0.0% / ≤3s rate: 52.5% / gap within 150–600ms: 28.2%
- component P50 ms: preprocess=2, prefill=152, decode=2764, parse=0, display_schedule=0, decode tok/s=14.344999999999999
- quality heuristics: screen_grounded=77.5%, repetition_flag=0.0%, user_reply=62.5%, mean_chars=14.9
- success-only: n=22, first P50=1106ms, full P95=3668ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 2 | 0 | 1223 | 2764 | 4021 | 60.0% | 10.0% | 80.0% | 0.0% | 66.7% |
| 128 | custom | single | 5 | 3 | 0 | 1459 | 2997 | 3371 | 60.0% | 50.0% | 100.0% | 0.0% | 66.7% |
| 48 | custom | duo | 5 | 3 | 0 | 1261 | 3181 | 3430 | 20.0% | 20.0% | 80.0% | 0.0% | 66.7% |
| 48 | custom | single | 5 | 2 | 0 | 1237 | 3109 | 3623 | 20.0% | 50.0% | 80.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 1 | 0 | 1088 | 2631 | 3469 | 80.0% | 12.5% | 100.0% | 0.0% | 66.7% |
| 64 | custom | single | 5 | 2 | 0 | 898 | 2509 | 3582 | 80.0% | 10.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | duo | 5 | 2 | 0 | 1149 | 3315 | 3728 | 40.0% | 30.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | single | 5 | 3 | 0 | 1586 | 2677 | 3403 | 60.0% | 40.0% | 60.0% | 0.0% | 66.7% |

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
