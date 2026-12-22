# A4 latency/E2 GPU benchmark report (a4_latency_lat_20261223_040930)

注意: 本結果はColab GPU上のOSSモデル実測。有料DeepSeek API速度ではない。E2のイベント時刻は合成トレース、表示はルールベースで、TTS/Android実機・人間/独立Judge品質評価は含まない。

### constrained_packages

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=101.91s / completed=True
- package probe: `{"xgrammar": {"installed": true, "version": "unknown", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}, "llguidance": {"installed": true, "version": "1.11.0", "install_attempted": true, "error": null, "install_rc": 0, "install_tail": "\n"}}` / skipped=[] / prepare_errors={}

| backend | cap | mode | n | parse failure | strict success | timeout | hit cap | tokens mean | first P50 | full P50 | full P95 | mask P50 | parse P50 |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llguidance | 48 | duo | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 47.0 | 1231 | 3514 | 3532 | 35 | 1 |
| llguidance | 48 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 45.0 | 2656 | 4814 | 6077 | 1463 | 1 |
| llguidance | 64 | duo | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 47.0 | 1338 | 3497 | 3576 | 35 | 1 |
| llguidance | 64 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 45.5 | 1222 | 3403 | 3508 | 34 | 1 |
| unconstrained | 48 | duo | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 47.0 | 1209 | 3444 | 3466 | 0 | 1 |
| unconstrained | 48 | single | 2 | 50.0% | 50.0% | 0.0% | 0.0% | 43.5 | 1493 | 3513 | 3599 | 0 | 2 |
| unconstrained | 64 | duo | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 47.0 | 1309 | 3413 | 3491 | 0 | 1 |
| unconstrained | 64 | single | 2 | 100.0% | 0.0% | 0.0% | 0.0% | 43.5 | 1217 | 3231 | 3342 | 0 | 1 |
| xgrammar | 48 | duo | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 47.0 | 1219 | 3498 | 3504 | 18 | 1 |
| xgrammar | 48 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 45.0 | 3276 | 5413 | 7225 | 2043 | 1 |
| xgrammar | 64 | duo | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 47.0 | 1324 | 3467 | 3542 | 19 | 1 |
| xgrammar | 64 | single | 2 | 0.0% | 50.0% | 0.0% | 0.0% | 45.5 | 1224 | 3374 | 3470 | 18 | 1 |

- reference prior SchemaFsm: `{"experiment": "A4-G10-REPAIR-001", "model": "Qwen2.5-0.5B-Instruct CPU", "schema": "six-field G10 schema", "strict_schema_rate": 1.0, "natural_completion_rate": 0.2917, "note": "different model/schema/CPU; not directly paired with this GPU minimal-schema run"}`

### e2_methods_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=208.36s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 21.2 | 100.0% | 0.0% | 687 | 687 | 1762 | 0 | - | -/- | -/- | - | 0.0 | 25.0% | 50.0% | 50.0% |
| B_batch | 8 | 1.0 | 34.4 | 62.5% | 0.0% | 643 | 1691 | 2958 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 62.5% | 0.0% |
| C_prefetch | 8 | 2.5 | 85.8 | 50.0% | 0.0% | 648 | 606 | 2529 | 0 | - | -/- | -/- | 22.9% | 17.5 | 58.3% | 62.5% | 0.0% |
| D_stream | 8 | 1.0 | 34.1 | 62.5% | 0.0% | 634 | 634 | 2299 | 0 | - | -/- | -/- | - | 0.0 | 62.5% | 62.5% | 0.0% |
| E_stream_cancel | 8 | 1.5 | 16.4 | 87.5% | 0.0% | 600 | 598 | 651 | 0 | - | 26/51 | 650/693 | 0.0% | 0.0 | 0.0% | 37.5% | 0.0% |
| F_stream_selective | 8 | 1.5 | 16.6 | 87.5% | 0.0% | 598 | 583 | 652 | 0 | - | 35/52 | 648/885 | 0.0% | 0.0 | 0.0% | 50.0% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 15.5 | 75.0% | 0.0% | 602 | 549 | 633 | 0 | - | 2/49 | 600/601 | 0.0% | 0.0 | 12.5% | 12.5% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 68.8 | 37.5% | 0.0% | 669 | 3680 | 4633 | 2357 | 0.0% | -/- | -/- | - | 0.0 | 100.0% | 62.5% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 72.6 | 0.0% | 0.0% | 997 | 1789 | 5269 | 307 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 75.0% | 0.0% |
| J_parallel_random | 8 | 2.0 | 76.9 | 0.0% | 0.0% | 1176 | 2172 | 5240 | 538 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 62.5% | 0.0% |

### e2_methods_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / wall=330.81s / completed=True

| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| A_serial | 8 | 2.0 | 33.8 | 100.0% | 0.0% | 1144 | 1144 | 3384 | 0 | - | -/- | -/- | - | 0.0 | 0.0% | 87.5% | 12.5% |
| B_batch | 8 | 1.0 | 49.2 | 75.0% | 0.0% | 1229 | 3601 | 4358 | 0 | - | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| C_prefetch | 8 | 2.5 | 107.9 | 62.5% | 0.0% | 1191 | 1191 | 4462 | 0 | - | -/- | -/- | 25.0% | 20.62 | 25.0% | 100.0% | 12.5% |
| D_stream | 8 | 1.0 | 43.8 | 75.0% | 0.0% | 1173 | 1173 | 3699 | 0 | - | -/- | -/- | - | 0.0 | 6.2% | 87.5% | 12.5% |
| E_stream_cancel | 8 | 1.5 | 15.6 | 100.0% | 0.0% | 629 | 629 | 647 | 0 | - | 30/49 | 1233/1396 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| F_stream_selective | 8 | 1.5 | 15.0 | 87.5% | 0.0% | 613 | 613 | 643 | 0 | - | 16/45 | 1078/1123 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| G_variable_prefetch | 8 | 1.5 | 15.4 | 87.5% | 0.0% | 628 | 628 | 662 | 0 | - | 17/64 | 1133/1385 | 0.0% | 0.0 | 0.0% | 25.0% | 0.0% |
| H_parallel_latest | 8 | 2.0 | 85.2 | 75.0% | 0.0% | 1340 | 6156 | 7173 | 4692 | 0.0% | -/- | -/- | - | 0.0 | 87.5% | 100.0% | 0.0% |
| I_parallel_oldest | 8 | 2.0 | 90.9 | 0.0% | 0.0% | 1275 | 3393 | 7389 | 1878 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 87.5% | 0.0% |
| J_parallel_random | 8 | 2.0 | 87.4 | 0.0% | 0.0% | 1268 | 3399 | 7102 | 1857 | 100.0% | -/- | -/- | - | 0.0 | 100.0% | 100.0% | 0.0% |

### latency_main_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=353.86s, completed=True, requests=150, failures=131, timeouts=0, strict_success=12.7%
- **First meaningful P50: 1094 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 2142 / 3494 / 4994 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 46.7% / ≤3s rate: 82.0% / gap within 150–600ms: 47.5%
- component P50 ms: preprocess=2, prefill=69, decode=2070, parse=0, display_schedule=0, decode tok/s=18.845
- quality heuristics: screen_grounded=60.7%, repetition_flag=11.3%, user_reply=27.8%, mean_chars=11.1
- success-only: n=19, first P50=573ms, full P95=2247ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 3 | 0 | 650 | 1944 | 2419 | 100.0% | 70.0% | 80.0% | 0.0% | 33.3% |
| 128 | custom | single | 5 | 2 | 0 | 753 | 1824 | 2152 | 100.0% | 80.0% | 80.0% | 0.0% | 33.3% |
| 128 | json_min | duo | 5 | 5 | 0 | 1236 | 2962 | 5010 | 60.0% | 75.0% | 60.0% | 0.0% | 33.3% |
| 128 | json_min | single | 5 | 5 | 0 | 1170 | 1321 | 3104 | 80.0% | 0.0% | 60.0% | 0.0% | 33.3% |
| 128 | ndjson | duo | 5 | 5 | 0 | 1126 | 3070 | 3524 | 40.0% | 37.5% | 80.0% | 0.0% | 33.3% |
| 128 | ndjson | single | 5 | 5 | 0 | 1120 | 2925 | 3225 | 60.0% | 25.0% | 60.0% | 60.0% | 0.0% |
| 24 | custom | duo | 5 | 4 | 0 | 711 | 1299 | 1324 | 100.0% | 60.0% | 60.0% | 0.0% | 33.3% |
| 24 | custom | single | 5 | 4 | 0 | 989 | 1304 | 1329 | 100.0% | 50.0% | 60.0% | 0.0% | 66.7% |
| 24 | json_min | duo | 5 | 5 | 0 | 1192 | 1297 | 1299 | 100.0% | 0.0% | 20.0% | 0.0% | 0.0% |
| 24 | json_min | single | 5 | 5 | 0 | 1180 | 1291 | 1743 | 100.0% | 0.0% | 60.0% | 0.0% | 33.3% |
| 24 | ndjson | duo | 5 | 5 | 0 | 1156 | 1304 | 1351 | 100.0% | 0.0% | 80.0% | 0.0% | 33.3% |
| 24 | ndjson | single | 5 | 5 | 0 | 1084 | 1288 | 1322 | 100.0% | 0.0% | 40.0% | 20.0% | 0.0% |
| 48 | custom | duo | 5 | 4 | 0 | 974 | 2107 | 2352 | 100.0% | 70.0% | 60.0% | 20.0% | 33.3% |
| 48 | custom | single | 5 | 4 | 0 | 1083 | 1719 | 1928 | 100.0% | 60.0% | 60.0% | 0.0% | 66.7% |
| 48 | json_min | duo | 5 | 5 | 0 | 1184 | 2553 | 2572 | 100.0% | 25.0% | 60.0% | 0.0% | 33.3% |
| 48 | json_min | single | 5 | 5 | 0 | 1118 | 1488 | 2612 | 100.0% | 100.0% | 60.0% | 20.0% | 0.0% |
| 48 | ndjson | duo | 5 | 5 | 0 | 1184 | 2563 | 2590 | 100.0% | 50.0% | 80.0% | 0.0% | 33.3% |
| 48 | ndjson | single | 5 | 5 | 0 | 1150 | 2539 | 2546 | 100.0% | 50.0% | 40.0% | 20.0% | 0.0% |
| 64 | custom | duo | 5 | 2 | 0 | 637 | 1910 | 2261 | 100.0% | 30.0% | 60.0% | 0.0% | 33.3% |
| 64 | custom | single | 5 | 3 | 0 | 825 | 1687 | 2451 | 100.0% | 70.0% | 60.0% | 20.0% | 33.3% |
| 64 | json_min | duo | 5 | 5 | 0 | 1272 | 3413 | 3479 | 20.0% | 20.0% | 60.0% | 0.0% | 33.3% |
| 64 | json_min | single | 5 | 5 | 0 | 1328 | 3093 | 3487 | 40.0% | 33.3% | 40.0% | 0.0% | 33.3% |
| 64 | ndjson | duo | 5 | 5 | 0 | 1097 | 2945 | 3354 | 60.0% | 33.3% | 60.0% | 0.0% | 33.3% |
| 64 | ndjson | single | 5 | 5 | 0 | 1217 | 2886 | 3137 | 80.0% | 50.0% | 40.0% | 20.0% | 0.0% |
| 96 | custom | duo | 5 | 2 | 0 | 674 | 1750 | 2206 | 100.0% | 70.0% | 80.0% | 0.0% | 33.3% |
| 96 | custom | single | 5 | 3 | 0 | 696 | 1838 | 2109 | 100.0% | 50.0% | 80.0% | 0.0% | 66.7% |
| 96 | json_min | duo | 5 | 5 | 0 | 1210 | 3980 | 5025 | 20.0% | 20.0% | 80.0% | 60.0% | 0.0% |
| 96 | json_min | single | 5 | 5 | 0 | 1178 | 2794 | 3416 | 80.0% | 12.5% | 60.0% | 20.0% | 66.7% |
| 96 | ndjson | duo | 5 | 5 | 0 | 1060 | 3038 | 3188 | 40.0% | 37.5% | 40.0% | 40.0% | 0.0% |
| 96 | ndjson | single | 5 | 5 | 0 | 1023 | 2890 | 3039 | 80.0% | 30.0% | 60.0% | 40.0% | 0.0% |

### latency_main_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=False
- load=Nones, wall=481.96s, completed=True, requests=150, failures=91, timeouts=0, strict_success=39.3%
- **First meaningful P50: 1185 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 3178 / 3916 / 4252 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 20.0% / ≤3s rate: 35.3% / gap within 150–600ms: 11.6%
- component P50 ms: preprocess=2, prefill=129, decode=3050, parse=0, display_schedule=0, decode tok/s=14.51
- quality heuristics: screen_grounded=65.3%, repetition_flag=0.0%, user_reply=65.6%, mean_chars=11.6
- success-only: n=59, first P50=1131ms, full P95=3997ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | custom | duo | 5 | 1 | 0 | 1229 | 3591 | 4057 | 20.0% | 10.0% | 80.0% | 0.0% | 66.7% |
| 128 | custom | single | 5 | 1 | 0 | 897 | 2572 | 3775 | 60.0% | 10.0% | 100.0% | 0.0% | 66.7% |
| 128 | json_min | duo | 5 | 1 | 0 | 1193 | 3279 | 3866 | 0.0% | 0.0% | 60.0% | 0.0% | 66.7% |
| 128 | json_min | single | 5 | 4 | 0 | 1117 | 3236 | 3349 | 20.0% | 12.5% | 40.0% | 0.0% | 100.0% |
| 128 | ndjson | duo | 5 | 3 | 0 | 1220 | 3442 | 3619 | 0.0% | 10.0% | 80.0% | 0.0% | 66.7% |
| 128 | ndjson | single | 5 | 3 | 0 | 1290 | 3411 | 4149 | 20.0% | 0.0% | 80.0% | 0.0% | 66.7% |
| 24 | custom | duo | 5 | 5 | 0 | 888 | 1748 | 1755 | 100.0% | 0.0% | 40.0% | 0.0% | 33.3% |
| 24 | custom | single | 5 | 4 | 0 | 888 | 1712 | 1736 | 100.0% | 33.3% | 40.0% | 0.0% | 66.7% |
| 24 | json_min | duo | 5 | 5 | 0 | 1197 | 1726 | 1753 | 100.0% | 0.0% | 40.0% | 0.0% | 100.0% |
| 24 | json_min | single | 5 | 5 | 0 | 1267 | 1748 | 2859 | 80.0% | 0.0% | 40.0% | 0.0% | 100.0% |
| 24 | ndjson | duo | 5 | 5 | 0 | 1124 | 1730 | 1776 | 100.0% | 0.0% | 20.0% | 0.0% | 66.7% |
| 24 | ndjson | single | 5 | 5 | 0 | 1180 | 1723 | 1744 | 100.0% | 0.0% | 20.0% | 0.0% | 66.7% |
| 48 | custom | duo | 5 | 4 | 0 | 1395 | 3045 | 3394 | 40.0% | 50.0% | 100.0% | 0.0% | 66.7% |
| 48 | custom | single | 5 | 4 | 0 | 1703 | 3133 | 3441 | 20.0% | 40.0% | 100.0% | 0.0% | 33.3% |
| 48 | json_min | duo | 5 | 4 | 0 | 1311 | 3371 | 3465 | 0.0% | 0.0% | 80.0% | 0.0% | 66.7% |
| 48 | json_min | single | 5 | 5 | 0 | 1186 | 3244 | 3375 | 0.0% | 0.0% | 60.0% | 0.0% | 100.0% |
| 48 | ndjson | duo | 5 | 4 | 0 | 1185 | 3339 | 3375 | 0.0% | 0.0% | 40.0% | 0.0% | 33.3% |
| 48 | ndjson | single | 5 | 4 | 0 | 1431 | 3396 | 3414 | 0.0% | 0.0% | 80.0% | 0.0% | 33.3% |
| 64 | custom | duo | 5 | 2 | 0 | 1396 | 2888 | 3589 | 60.0% | 12.5% | 100.0% | 0.0% | 66.7% |
| 64 | custom | single | 5 | 1 | 0 | 906 | 2553 | 3387 | 80.0% | 10.0% | 60.0% | 0.0% | 66.7% |
| 64 | json_min | duo | 5 | 2 | 0 | 1244 | 3490 | 4274 | 0.0% | 10.0% | 60.0% | 0.0% | 66.7% |
| 64 | json_min | single | 5 | 3 | 0 | 1221 | 3383 | 4107 | 0.0% | 0.0% | 40.0% | 0.0% | 66.7% |
| 64 | ndjson | duo | 5 | 1 | 0 | 1221 | 3642 | 3930 | 0.0% | 10.0% | 100.0% | 0.0% | 33.3% |
| 64 | ndjson | single | 5 | 3 | 0 | 1118 | 3326 | 3871 | 20.0% | 20.0% | 60.0% | 0.0% | 66.7% |
| 96 | custom | duo | 5 | 1 | 0 | 1150 | 3131 | 3746 | 20.0% | 40.0% | 80.0% | 0.0% | 66.7% |
| 96 | custom | single | 5 | 1 | 0 | 1019 | 2679 | 3415 | 60.0% | 40.0% | 40.0% | 0.0% | 66.7% |
| 96 | json_min | duo | 5 | 3 | 0 | 1155 | 3150 | 3477 | 20.0% | 0.0% | 60.0% | 0.0% | 66.7% |
| 96 | json_min | single | 5 | 3 | 0 | 1131 | 3088 | 3311 | 20.0% | 0.0% | 80.0% | 0.0% | 66.7% |
| 96 | ndjson | duo | 5 | 0 | 0 | 1182 | 3494 | 3891 | 20.0% | 0.0% | 80.0% | 0.0% | 66.7% |
| 96 | ndjson | single | 5 | 4 | 0 | 1331 | 3675 | 3772 | 0.0% | 0.0% | 100.0% | 0.0% | 66.7% |

### latency_prefix_Qwen3_17B

- model: `Qwen/Qwen3-1.7B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=True
- load=Nones, wall=99.67s, completed=True, requests=36, failures=32, timeouts=0, strict_success=11.1%
- **First meaningful P50: 1122 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 2598 / 3979 / 4943 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 27.8% / ≤3s rate: 86.1% / gap within 150–600ms: 32.8%
- component P50 ms: preprocess=2, prefill=76, decode=2520, parse=0, display_schedule=0, decode tok/s=18.380000000000003
- quality heuristics: screen_grounded=52.8%, repetition_flag=2.8%, user_reply=8.3%, mean_chars=10.4
- success-only: n=4, first P50=608ms, full P95=2265ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 48 | custom | duo | 3 | 2 | 0 | 805 | 2178 | 2458 | 100.0% | 83.3% | 66.7% | 33.3% | 0.0% |
| 48 | custom | single | 3 | 3 | 0 | 1226 | 1589 | 1813 | 100.0% | 83.3% | 33.3% | 0.0% | 50.0% |
| 48 | json_min | duo | 3 | 3 | 0 | 1209 | 2619 | 2652 | 100.0% | 0.0% | 66.7% | 0.0% | 0.0% |
| 48 | json_min | single | 3 | 3 | 0 | 2016 | 1467 | 2823 | 100.0% | 0.0% | 66.7% | 0.0% | 0.0% |
| 48 | ndjson | duo | 3 | 3 | 0 | 1021 | 2610 | 2681 | 100.0% | 0.0% | 33.3% | 0.0% | 0.0% |
| 48 | ndjson | single | 3 | 3 | 0 | 1122 | 2636 | 2652 | 100.0% | 0.0% | 33.3% | 0.0% | 0.0% |
| 96 | custom | duo | 3 | 1 | 0 | 685 | 1846 | 2255 | 100.0% | 66.7% | 66.7% | 0.0% | 0.0% |
| 96 | custom | single | 3 | 2 | 0 | 868 | 1917 | 2051 | 100.0% | 33.3% | 66.7% | 0.0% | 50.0% |
| 96 | json_min | duo | 3 | 3 | 0 | 1446 | 3543 | 5058 | 33.3% | 0.0% | 66.7% | 0.0% | 0.0% |
| 96 | json_min | single | 3 | 3 | 0 | 2015 | 3833 | 4358 | 33.3% | 16.7% | 66.7% | 0.0% | 0.0% |
| 96 | ndjson | duo | 3 | 3 | 0 | 886 | 2904 | 2983 | 100.0% | 50.0% | 33.3% | 0.0% | 0.0% |
| 96 | ndjson | single | 3 | 3 | 0 | 1065 | 2802 | 3066 | 66.7% | 16.7% | 33.3% | 0.0% | 0.0% |

### latency_prefix_Qwen3_4B

- model: `Qwen/Qwen3-4B` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / 4bit=True / prefix_cache=True
- load=Nones, wall=132.94s, completed=True, requests=36, failures=19, timeouts=0, strict_success=47.2%
- **First meaningful P50: 1181 ms** (target ≤ 1000 ms: FAIL)
- **Full generation P50/P95/P99: 3382 / 3842 / 4521 ms** (target P95 ≤ 3000 ms: FAIL; stretch ≤ 2000 ms)
- ≤2s rate: 0.0% / ≤3s rate: 2.8% / gap within 150–600ms: 11.1%
- component P50 ms: preprocess=2, prefill=114, decode=3261, parse=0, display_schedule=0, decode tok/s=14.24
- quality heuristics: screen_grounded=88.9%, repetition_flag=0.0%, user_reply=54.2%, mean_chars=12.4
- success-only: n=17, first P50=1132ms, full P95=4129ms

| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 48 | custom | duo | 3 | 1 | 0 | 1252 | 3449 | 3511 | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% |
| 48 | custom | single | 3 | 1 | 0 | 1211 | 3079 | 3180 | 33.3% | 33.3% | 100.0% | 0.0% | 0.0% |
| 48 | json_min | duo | 3 | 2 | 0 | 1330 | 3398 | 3415 | 0.0% | 16.7% | 66.7% | 0.0% | 50.0% |
| 48 | json_min | single | 3 | 3 | 0 | 1132 | 3212 | 3449 | 0.0% | 0.0% | 100.0% | 0.0% | 100.0% |
| 48 | ndjson | duo | 3 | 3 | 0 | 1428 | 3400 | 3405 | 0.0% | 0.0% | 66.7% | 0.0% | 50.0% |
| 48 | ndjson | single | 3 | 2 | 0 | 1130 | 3381 | 3400 | 0.0% | 0.0% | 100.0% | 0.0% | 50.0% |
| 96 | custom | duo | 3 | 0 | 0 | 1132 | 3204 | 4664 | 0.0% | 50.0% | 100.0% | 0.0% | 50.0% |
| 96 | custom | single | 3 | 1 | 0 | 1242 | 3431 | 3637 | 0.0% | 33.3% | 66.7% | 0.0% | 50.0% |
| 96 | json_min | duo | 3 | 2 | 0 | 1125 | 3173 | 3202 | 0.0% | 0.0% | 66.7% | 0.0% | 100.0% |
| 96 | json_min | single | 3 | 2 | 0 | 1121 | 3286 | 3431 | 0.0% | 0.0% | 100.0% | 0.0% | 100.0% |
| 96 | ndjson | duo | 3 | 1 | 0 | 1181 | 3415 | 3766 | 0.0% | 0.0% | 100.0% | 0.0% | 50.0% |
| 96 | ndjson | single | 3 | 1 | 0 | 1164 | 3378 | 3897 | 0.0% | 0.0% | 100.0% | 0.0% | 50.0% |

### quality_judge

- judge model: `Qwen/Qwen2.5-3B-Instruct` / GPU: `NVIDIA L4` / dtype: `torch.bfloat16` / samples=50 / parse_rate=68.0% / tokens=30504
- 注: 補助OSS Judge（Qwen2.5-3B）であり、最終的な独立/人間評価の代替ではない。

| model | config | n | natural | interest | screen_fit | user_reply | repetition_low | completeness | overall |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen/Qwen3-1.7B | A_serial|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | A_serial|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | B_batch|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | B_batch|single | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | C_prefetch|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | C_prefetch|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | D_stream|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | D_stream|single | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | E_stream_cancel|duo | 1 | 5.0 | 2.0 | 4.0 | None | 5.0 | 5.0 | 4.0 |
| Qwen/Qwen3-1.7B | E_stream_cancel|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | F_stream_selective|duo | 1 | 5.0 | 2.0 | 4.0 | None | 5.0 | 5.0 | 4.0 |
| Qwen/Qwen3-1.7B | F_stream_selective|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | G_variable_prefetch|duo | 1 | 5.0 | 2.0 | 4.0 | None | 5.0 | 5.0 | 4.0 |
| Qwen/Qwen3-1.7B | G_variable_prefetch|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | H_parallel_latest|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | H_parallel_latest|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | I_parallel_oldest|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | I_parallel_oldest|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | J_parallel_random|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | J_parallel_random|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | cap96|custom|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | cap96|custom|single | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | A_serial|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | A_serial|single | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | B_batch|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | B_batch|single | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | C_prefetch|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | C_prefetch|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | D_stream|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | D_stream|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | E_stream_cancel|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | E_stream_cancel|single | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | F_stream_selective|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | F_stream_selective|single | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | G_variable_prefetch|duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | G_variable_prefetch|single | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | H_parallel_latest|duo | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | H_parallel_latest|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | I_parallel_oldest|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | I_parallel_oldest|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | J_parallel_random|duo | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | J_parallel_random|single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | cap48|custom|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | cap48|custom|single | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | cap96|custom|duo | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | cap96|custom|single | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | cap96|json_min|duo | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | cap96|json_min|single | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | cap96|ndjson|duo | 1 | None | None | None | None | None | None | None |
| Qwen/Qwen3-4B | cap96|ndjson|single | 1 | None | None | None | None | None | None | None |

| model | e2_method | mode | n | natural | interest | screen_fit | user_reply | completeness | overall |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen/Qwen3-1.7B | A_serial | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | A_serial | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | B_batch | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | B_batch | single | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | C_prefetch | duo | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | C_prefetch | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | D_stream | duo | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | D_stream | single | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | E_stream_cancel | duo | 1 | 5.0 | 2.0 | 4.0 | None | 5.0 | 4.0 |
| Qwen/Qwen3-1.7B | E_stream_cancel | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | F_stream_selective | duo | 1 | 5.0 | 2.0 | 4.0 | None | 5.0 | 4.0 |
| Qwen/Qwen3-1.7B | F_stream_selective | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | G_variable_prefetch | duo | 1 | 5.0 | 2.0 | 4.0 | None | 5.0 | 4.0 |
| Qwen/Qwen3-1.7B | G_variable_prefetch | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | H_parallel_latest | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | H_parallel_latest | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | I_parallel_oldest | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | I_parallel_oldest | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-1.7B | J_parallel_random | duo | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-1.7B | J_parallel_random | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | A_serial | duo | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-4B | A_serial | single | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-4B | B_batch | duo | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-4B | B_batch | single | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-4B | C_prefetch | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | C_prefetch | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | D_stream | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | D_stream | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | E_stream_cancel | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | E_stream_cancel | single | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-4B | F_stream_selective | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | F_stream_selective | single | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-4B | G_variable_prefetch | duo | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | G_variable_prefetch | single | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | H_parallel_latest | duo | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | H_parallel_latest | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | I_parallel_oldest | duo | 1 | None | None | None | None | None | None |
| Qwen/Qwen3-4B | I_parallel_oldest | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
| Qwen/Qwen3-4B | J_parallel_random | duo | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Qwen/Qwen3-4B | J_parallel_random | single | 1 | 1.0 | 1.0 | 1.0 | None | 1.0 | 1.0 |
