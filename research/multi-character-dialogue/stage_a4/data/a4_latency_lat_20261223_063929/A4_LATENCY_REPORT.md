# A4 latency/E2 GPU benchmark report (a4_latency_lat_20261223_063929)

注意: 本結果はColab GPU上のOSSモデル実測。有料DeepSeek API速度ではない。E2のイベント時刻は合成トレース、表示はルールベースで、TTS/Android実機・人間/独立Judge品質評価は含まない。

### constrained_packages

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=102.03s / completed=True
- package probe: `{"xgrammar": {"installed": true, "version": "unknown", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}, "llguidance": {"installed": true, "version": "1.11.0", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}}` / skipped=[] / prepare_errors={}

| backend | cap | mode | n | parse failure | strict success | timeout | hit cap | tokens mean | first P50 | full P50 | full P95 | mask P50 | parse P50 |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llguidance | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1516 | 3578 | 3581 | 51 | 1 |
| llguidance | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1024 | 2638 | 2683 | 38 | 1 |
| llguidance | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1497 | 3018 | 3332 | 40 | 1 |
| llguidance | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 935 | 2753 | 2884 | 39 | 1 |
| unconstrained | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1559 | 3712 | 3727 | 0 | 1 |
| unconstrained | 64 | single | 2 | 100.0% | 0.0% | 0.0% | 50.0% | 45.0 | 2566 | 2767 | 3817 | 0 | 2 |
| unconstrained | 96 | duo | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 81.5 | 2145 | 4714 | 4989 | 0 | 1 |
| unconstrained | 96 | single | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 66.0 | 2573 | 3863 | 3936 | 0 | 1 |
| xgrammar | 64 | duo | 2 | 100.0% | 0.0% | 0.0% | 100.0% | 64.0 | 1547 | 3637 | 3679 | 28 | 1 |
| xgrammar | 64 | single | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 46.0 | 1050 | 2692 | 2757 | 21 | 1 |
| xgrammar | 96 | duo | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 53.5 | 1474 | 2987 | 3287 | 22 | 1 |
| xgrammar | 96 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 48.0 | 949 | 2795 | 2941 | 21 | 1 |

- reference prior SchemaFsm: `{"experiment": "A4-G10-REPAIR-001", "model": "Qwen2.5-0.5B-Instruct CPU", "schema": "six-field G10 schema", "strict_schema_rate": 1.0, "natural_completion_rate": 0.2917, "note": "different model/schema/CPU; not directly paired with this GPU minimal-schema run"}`

### e2_methods_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=142.77s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 30.5 | 75.0% | 0.0% | 681 | 681 | 3661 | 0 | - | -/- | -/- | - | 0.0 | 12.5% | 50.0% | 62.5% |
| B_batch | 8 | 1.0 | 31.9 | 50.0% | 0.0% | 731 | 1883 | 2136 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 75.0% | 0.0% |
| D_stream | 8 | 1.0 | 36.2 | 50.0% | 0.0% | 937 | 937 | 2815 | 0 | - | -/- | -/- | - | 0.0 | 62.5% | 50.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 16.2 | 87.5% | 0.0% | 618 | 614 | 628 | 0 | - | 19/29 | 621/641 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| F_stream_selective | 8 | 1.5 | 16.1 | 100.0% | 0.0% | 617 | 606 | 633 | 0 | - | 16/35 | 644/687 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 16.4 | 75.0% | 0.0% | 617 | 611 | 626 | 0 | - | 17/28 | 657/692 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 69.8 | 62.5% | 0.0% | 971 | 3907 | 4443 | 2427 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 71.1 | 0.0% | 0.0% | 668 | 1753 | 5123 | 328 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 62.5% | 0.0% |

### e2_methods_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=212.48s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 31.1 | 100.0% | 0.0% | 1112 | 1112 | 3023 | 0 | - | -/- | -/- | - | 0.0 | 0.0% | 87.5% | 25.0% |
| B_batch | 8 | 1.0 | 46.4 | 87.5% | 0.0% | 1269 | 3288 | 4266 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| D_stream | 8 | 1.0 | 41.6 | 75.0% | 0.0% | 1130 | 1130 | 3563 | 0 | - | -/- | -/- | - | 0.0 | 18.8% | 100.0% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 15.2 | 100.0% | 0.0% | 631 | 631 | 651 | 0 | - | 32/53 | 1189/1299 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| F_stream_selective | 8 | 1.5 | 15.0 | 100.0% | 0.0% | 648 | 648 | 668 | 0 | - | 49/71 | 1066/1475 | 0.0% | 0.0 | 0.0% | 12.5% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 14.9 | 100.0% | 0.0% | 635 | 635 | 663 | 0 | - | 41/69 | 1138/1182 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 82.2 | 87.5% | 0.0% | 1124 | 6050 | 6869 | 4587 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 85.0 | 0.0% | 0.0% | 1377 | 3488 | 7152 | 1972 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 100.0% | 0.0% |

### latency_custom_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=108.48s, completed=True, requests=40, failures=29, timeouts=0, strict_success=27.5%
- **First meaningful P50: 1024 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 1849 / 2732 / 2985 ms** (target P95 ≤ 3000 ms: PASS; stretch ≤ 2000 ms)
- ≤2s rate: 62.5% / ≤3s rate: 97.5% / gap within 150–600ms: 61.8%
- component P50 ms: preprocess=2, prefill=71, decode=1775, parse=0, display_schedule=0, decode tok/s=17.805
- quality heuristics: screen_grounded=55.0%, repetition_flag=7.5%, user_reply=29.2%, mean_chars=11.7
- success-only: n=11, first P50=636ms, full P95=2863ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 3 | 0 | 656 | 1827 | 2387 | 100.0% | 80.0% | 80.0% | 0.0% | 33.3% |
| 128 | custom | single | 5 | 3 | 0 | 974 | 1847 | 2587 | 100.0% | 50.0% | 40.0% | 0.0% | 33.3% |
| 48 | custom | duo | 5 | 3 | 0 | 675 | 1889 | 2313 | 100.0% | 50.0% | 60.0% | 20.0% | 33.3% |
| 48 | custom | single | 5 | 5 | 0 | 1764 | 1949 | 2769 | 100.0% | 87.5% | 40.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 2 | 0 | 648 | 1707 | 2597 | 100.0% | 50.0% | 40.0% | 0.0% | 33.3% |
| 64 | custom | single | 5 | 4 | 0 | 1160 | 1600 | 1870 | 100.0% | 87.5% | 60.0% | 20.0% | 0.0% |
| 96 | custom | duo | 5 | 5 | 0 | 1465 | 2045 | 2609 | 100.0% | 60.0% | 80.0% | 0.0% | 33.3% |
| 96 | custom | single | 5 | 4 | 0 | 682 | 1852 | 2890 | 80.0% | 40.0% | 40.0% | 20.0% | 33.3% |

### latency_custom_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=157.16s, completed=True, requests=40, failures=18, timeouts=0, strict_success=55.0%
- **First meaningful P50: 1165 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 2934 / 3798 / 4047 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 0.0% / ≤3s rate: 50.0% / gap within 150–600ms: 28.2%
- component P50 ms: preprocess=2, prefill=146, decode=2784, parse=0, display_schedule=0, decode tok/s=14.2
- quality heuristics: screen_grounded=77.5%, repetition_flag=0.0%, user_reply=62.5%, mean_chars=14.9
- success-only: n=22, first P50=1127ms, full P95=3679ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 2 | 0 | 1235 | 2810 | 4057 | 60.0% | 10.0% | 80.0% | 0.0% | 66.7% |
| 128 | custom | single | 5 | 3 | 0 | 1438 | 3024 | 3370 | 40.0% | 50.0% | 100.0% | 0.0% | 66.7% |
| 48 | custom | duo | 5 | 3 | 0 | 1271 | 3247 | 3438 | 20.0% | 20.0% | 80.0% | 0.0% | 66.7% |
| 48 | custom | single | 5 | 2 | 0 | 1252 | 3151 | 3588 | 20.0% | 50.0% | 80.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 1 | 0 | 1137 | 2673 | 3589 | 80.0% | 12.5% | 100.0% | 0.0% | 66.7% |
| 64 | custom | single | 5 | 2 | 0 | 892 | 2510 | 3595 | 80.0% | 10.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | duo | 5 | 2 | 0 | 1127 | 3261 | 3687 | 40.0% | 30.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | single | 5 | 3 | 0 | 1597 | 2752 | 3451 | 60.0% | 40.0% | 60.0% | 0.0% | 66.7% |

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
