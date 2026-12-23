# A4 latency/E2 GPU benchmark report (a4_latency_lat_20261223_083930)

注意: 本結果はColab GPU上のOSSモデル実測。有料DeepSeek API速度ではない。E2のイベント時刻は合成トレース、表示はルールベースで、TTS/Android実機・人間/独立Judge品質評価は含まない。

### constrained_packages

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=100.22s / completed=True
- package probe: `{"xgrammar": {"installed": true, "version": "unknown", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}, "llguidance": {"installed": true, "version": "1.11.0", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}}` / skipped=[] / prepare_errors={}

| backend | cap | mode | n | parse failure | strict success | timeout | hit cap | tokens mean | first P50 | full P50 | full P95 | mask P50 | parse P50 |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llguidance | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1548 | 3620 | 3637 | 52 | 1 |
| llguidance | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1033 | 2664 | 2693 | 37 | 1 |
| llguidance | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1505 | 3052 | 3365 | 40 | 1 |
| llguidance | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 960 | 2792 | 2955 | 39 | 1 |
| unconstrained | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1515 | 3617 | 3622 | 0 | 1 |
| unconstrained | 64 | single | 2 | 100.0% | 0.0% | 0.0% | 50.0% | 45.0 | 2473 | 2671 | 3674 | 0 | 2 |
| unconstrained | 96 | duo | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 81.5 | 2122 | 4560 | 4902 | 0 | 1 |
| unconstrained | 96 | single | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 66.0 | 2541 | 3798 | 3889 | 0 | 1 |
| xgrammar | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1500 | 3538 | 3550 | 26 | 1 |
| xgrammar | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1021 | 2638 | 2674 | 20 | 1 |
| xgrammar | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1475 | 2981 | 3276 | 21 | 1 |
| xgrammar | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 932 | 2707 | 2853 | 20 | 1 |

- reference prior SchemaFsm: `{"experiment": "A4-G10-REPAIR-001", "model": "Qwen2.5-0.5B-Instruct CPU", "schema": "six-field G10 schema", "strict_schema_rate": 1.0, "natural_completion_rate": 0.2917, "note": "different model/schema/CPU; not directly paired with this GPU minimal-schema run"}`

### e2_methods_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=143.87s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 30.5 | 75.0% | 0.0% | 671 | 671 | 3559 | 0 | - | -/- | -/- | - | 0.0 | 12.5% | 50.0% | 62.5% |
| B_batch | 8 | 1.0 | 31.9 | 50.0% | 0.0% | 725 | 1870 | 2147 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 75.0% | 0.0% |
| D_stream | 8 | 1.0 | 36.2 | 50.0% | 0.0% | 960 | 960 | 2869 | 0 | - | -/- | -/- | - | 0.0 | 62.5% | 50.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 16.2 | 87.5% | 0.0% | 626 | 625 | 630 | 0 | - | 25/30 | 648/660 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| F_stream_selective | 8 | 1.5 | 16.1 | 100.0% | 0.0% | 625 | 620 | 631 | 0 | - | 21/32 | 658/686 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 16.4 | 75.0% | 0.0% | 628 | 619 | 633 | 0 | - | 27/34 | 680/718 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 69.8 | 62.5% | 0.0% | 994 | 3975 | 4463 | 2473 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 71.1 | 0.0% | 0.0% | 675 | 1761 | 5142 | 341 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 62.5% | 0.0% |

### e2_methods_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=210.21s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 31.1 | 100.0% | 0.0% | 1113 | 1113 | 3000 | 0 | - | -/- | -/- | - | 0.0 | 0.0% | 87.5% | 25.0% |
| B_batch | 8 | 1.0 | 46.4 | 87.5% | 0.0% | 1272 | 3246 | 4242 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| D_stream | 8 | 1.0 | 41.6 | 75.0% | 0.0% | 1126 | 1126 | 3543 | 0 | - | -/- | -/- | - | 0.0 | 18.8% | 100.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 15.2 | 100.0% | 0.0% | 620 | 620 | 646 | 0 | - | 30/47 | 1158/1261 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| F_stream_selective | 8 | 1.5 | 15.0 | 100.0% | 0.0% | 625 | 625 | 644 | 0 | - | 32/45 | 999/1442 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 14.9 | 100.0% | 0.0% | 622 | 622 | 650 | 0 | - | 35/51 | 1124/1155 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 82.2 | 87.5% | 0.0% | 1123 | 6055 | 6742 | 4526 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 85.0 | 0.0% | 0.0% | 1367 | 3428 | 7083 | 1947 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 100.0% | 0.0% |

### latency_custom_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=107.62s, completed=True, requests=40, failures=29, timeouts=0, strict_success=27.5%
- **First meaningful P50: 1010 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 1828 / 2693 / 2913 ms** (target P95 ≤ 3000 ms: PASS; stretch ≤ 2000 ms)
- ≤2s rate: 62.5% / ≤3s rate: 100.0% / gap within 150–600ms: 60.5%
- component P50 ms: preprocess=2, prefill=71, decode=1754, parse=0, display_schedule=0, decode tok/s=18.015
- quality heuristics: screen_grounded=55.0%, repetition_flag=7.5%, user_reply=29.2%, mean_chars=11.7
- success-only: n=11, first P50=626ms, full P95=2801ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 3 | 0 | 655 | 1798 | 2369 | 100.0% | 70.0% | 80.0% | 0.0% | 33.3% |
| 128 | custom | single | 5 | 3 | 0 | 967 | 1819 | 2559 | 100.0% | 50.0% | 40.0% | 0.0% | 33.3% |
| 48 | custom | duo | 5 | 3 | 0 | 670 | 1885 | 2309 | 100.0% | 50.0% | 60.0% | 20.0% | 33.3% |
| 48 | custom | single | 5 | 5 | 0 | 1727 | 1873 | 2724 | 100.0% | 87.5% | 40.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 2 | 0 | 626 | 1675 | 2536 | 100.0% | 50.0% | 40.0% | 0.0% | 33.3% |
| 64 | custom | single | 5 | 4 | 0 | 1114 | 1561 | 1842 | 100.0% | 87.5% | 60.0% | 20.0% | 0.0% |
| 96 | custom | duo | 5 | 5 | 0 | 1458 | 2005 | 2563 | 100.0% | 60.0% | 80.0% | 0.0% | 33.3% |
| 96 | custom | single | 5 | 4 | 0 | 670 | 1833 | 2809 | 100.0% | 40.0% | 40.0% | 20.0% | 33.3% |

### latency_custom_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=158.07s, completed=True, requests=40, failures=18, timeouts=0, strict_success=55.0%
- **First meaningful P50: 1195 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 2963 / 3749 / 3989 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 0.0% / ≤3s rate: 50.0% / gap within 150–600ms: 28.2%
- component P50 ms: preprocess=2, prefill=152, decode=2806, parse=0, display_schedule=0, decode tok/s=14.23
- quality heuristics: screen_grounded=77.5%, repetition_flag=0.0%, user_reply=62.5%, mean_chars=14.9
- success-only: n=22, first P50=1114ms, full P95=3732ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 2 | 0 | 1256 | 2787 | 4003 | 60.0% | 10.0% | 80.0% | 0.0% | 66.7% |
| 128 | custom | single | 5 | 3 | 0 | 1469 | 3025 | 3380 | 40.0% | 50.0% | 100.0% | 0.0% | 66.7% |
| 48 | custom | duo | 5 | 3 | 0 | 1254 | 3206 | 3440 | 20.0% | 20.0% | 80.0% | 0.0% | 66.7% |
| 48 | custom | single | 5 | 2 | 0 | 1284 | 3170 | 3648 | 20.0% | 50.0% | 80.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 1 | 0 | 1111 | 2640 | 3537 | 80.0% | 12.5% | 100.0% | 0.0% | 66.7% |
| 64 | custom | single | 5 | 2 | 0 | 897 | 2517 | 3552 | 80.0% | 10.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | duo | 5 | 2 | 0 | 1120 | 3300 | 3704 | 40.0% | 30.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | single | 5 | 3 | 0 | 1626 | 2703 | 3401 | 60.0% | 40.0% | 60.0% | 0.0% | 66.7% |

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
