# CONTINUOUS_COGNITION_REPORT — Stage A8-GPU Phase G7

- 目的: 発言していない間もスマートフォン上で状況を判断し続ける将来像に向け、実行スケジュール（イベント発生時のみ / 1s / 3s / 5s / 10s / 動的間隔）と階層構成（L0ルール→L1 MLP→L2 日本語encoder→L3 Gemma270M→L4 DeepSeek API）を比較。**すべてシミュレーション**（実時間待機・Android実機・直接APIなし）。
- 入力: A8 eval 50状態のencoder予測、実測コンポーネントレイテンシ（T4 GPU / Colab CPU host）。30分仮想ウィンドウ=90イベント（20秒間隔）を50状態プールで繰り返し。

## 実測コンポーネント（参考）
| component | measured |
|---|---|
| encoder_gpu_batch1_p50_ms | 9.226 |
| encoder_cpu_host_batch1_p50_ms | 19.346 |
| gemma_it_score_ms_per_sample_t4 | 39.4 |
| gemma_it_probe_extract_ms_per_sample_t4 | 7.42 |
| mlp_gpu_batch1_p50_ms | 0.583 |
| mlp_cpu_host_batch1_p50_ms | 0.236 |

## スケジュール別シミュレーション（30分）
| schedule | min | model evals/30m | evals/hour | sim model time GPU-T4 s/30m | sim model time CPU-host s/30m | mean event delay s (theory) | API calls/30m (gate sim) |
|---|---|---|---|---|---|---|---|
| event_only | 30 | 90 | 180 | 0.83 | 1.741 | 0.0 | 10.8 |
| poll_1s | 30 | 1800 | 3600 | 16.607 | 34.823 | 1.0 | 10.8 |
| poll_3s | 30 | 600 | 1200 | 5.536 | 11.608 | 3.0 | 10.8 |
| poll_5s | 30 | 360 | 720 | 3.321 | 6.965 | 5.0 | 10.8 |
| poll_10s | 30 | 180 | 360 | 1.661 | 3.482 | 10.0 | 10.8 |
| dynamic_1to10s | 30 | 900 | 1800 | 8.303 | 17.411 | 0.5 | 10.8 |
- 1s/3s/5s/10sポーリングはイベントがなくてもモデル評価が発生し、計算・電池・熱の負担がイベント数に比例しない。動的スケジュールはイベント時＋低信頼/アクティブ時のみ短周期にし、評価回数を大幅に減らせる（シミュレーション）。
- 応答遅延はポーリング周期の半分（平均）を理論値として置いただけ。実機のスケジューラ遅延・WakeLock・Doze・バックグラウンド復帰は未計測。

## 階層構成（L0〜L4）
| level | component | role | measured / status |
|---|---|---|---|
| L0 | ルール/状態機械 (A7.2 Arbiter) | 停止/ambient/静穏/安全側ゲート | host-JVM/ユニットテスト45/45、GPU 0 |
| L1 | MLP h64 (9,660 params, 38.6KB fp32 / 10.7KB int8) | 超軽量20タスク判断 | OOD 57.5%, GPU b1 0.583ms, CPU host 0.236ms |
| L2 | DeBERTa-v2-tiny-ja multi-task | テキスト観測の意味判断 | OOD 51.4%, GPU b1 9.226ms, CPU host 19.346ms |
| L3 | Gemma3-270M IT (LoRA 10k) | 微弱なゼロショット／LoRA後形式改善、自由生成補助候補 | OOD 48.5% constrained, freegen valid 100.0%；536MB fp16 / 量子化次第 |
| L4 | DeepSeek API | 本番会話生成 | 0 paid calls; policy coverageのみシミュレーション |
- Cascade仮定: L2 encoderのconfidence<0.7をL3 Gemmaへエスカレーションする場合のL3行き割合 = 100.0%（eval状態ベースのシミュレーション）。L3精度・レイテンシ・メモリはT4実測だが、ルーティング精度・実機レイテンシ・電池は未検証。
- 結論: 現時点の**最有力は L0ルール → L1 MLP/L2 DeBERTa encoder → 必要時のみ L4 DeepSeek API**。Gemma270Mは現状の精度/容量/速度ではL3常駐の主役にはまだ弱く、量子化・追加学習次第の比較候補。常駐評価はイベント駆動＋動的間隔を基本にし、ポーリングを無条件に多用しない。
