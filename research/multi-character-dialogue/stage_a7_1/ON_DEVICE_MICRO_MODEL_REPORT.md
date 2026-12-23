# ON_DEVICE_MICRO_MODEL_REPORT — オンデバイス超小型判断モデル比較（Stage A7.1）

- 範囲: **ホストCPU（Windows 11 / AMD64 / Python 3.15.2 / PyTorch 2.16.0+cpu, 1 thread）のみ**。Motorola edge 40実機・Androidエミュレータ・TFLite/NNAPI/ONNX Runtimeの実測は**未実施/UNVERIFIED**。
- 重要な区別: 本A7.1では**Gemma-3-270MやQwen3.5-0.8B等の重みをダウンロード・実行していない**。それらはHF APIで確認したパラメータ数・ライセンス・推定サイズの**スペック比較**であり、日本語会話能力・端末内速度・電池消費の主張ではない。
- 既存MLPの精度はA7の**合成weak-label（ルール+ノイズ）**に対するもので、DeepSeek実会話・人間評価・実品質ではない。実DeepSeekラベル学習は学習利用条件確認まで保留、A6人手データは権利確認まで保留。

## 1. 同一性再現（ホストCPU、GPUなし）
- `stage_a7_1/scripts/eval_on_device_micro.py` が `stage_a7/results/gpu/models/*.pt` をCPUロードし、同じseed (`SEED+3`, `SEED+4`) でtest_iid/test_ood 4,000件ずつを再生成。
- 5モデル全部でA7報告のIID/OOD平均精度を再現（`reproduces_reported_metrics=true`）。ルール単体もIID 60.34% / OOD 63.15%で報告値と一致。
- NumPy手実装の順伝播はPyTorch CPU出力と最大絶対差 2e-6〜4e-6 で一致（linearは0.0）。Android/ONNX移植の参照実装として使えるが、実機移植・速度検証は未実施。

## 2. 階層比較（実測はホストCPUのみ、推測は明記）

### 2.1 実測した軽量モデル（A7 T4学習済み重みをCPU評価）
| モデル | params | float32 KB | IID acc | OOD acc | fallback OOD acc | R14 OOD acc (rule) | PyTorch CPU b1 P50 / P95 ms | NumPy CPU b1 P50 / P95 ms | PyTorch CPU batch32 per-call ms | 区分 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 決定論的ルール | 0 | 0 | 60.34% | 63.15% | — | **68.4%（rule）** | — | 0.156 / 0.450 | — | 実装・実測（ホスト） |
| linear_multihead | 629 | 2.46 | 83.44% | 84.67% | 85.44% | 64.7% (68.4%) | 0.183 / 0.720 | 0.188 / 0.671 | 0.372 | 学習済み(A7 T4)・ホスト実測 |
| mlp_h32 | 2,801 | 10.94 | 86.77% | 88.13% | 88.12% | 65.8% (68.4%) | 0.240 / 0.896 | 0.243 / 0.719 | 0.446 | 同上 |
| **mlp_h64（推奨候補）** | 7,633 | **29.82** | 86.94% | 88.30% | 88.32% | 65.5% (68.4%) | 0.292 / 1.548 | 0.245 / 0.757 | 0.533 | 同上 |
| mlp_h128 | 23,441 | 91.57 | 87.21% | 88.41% | 88.55% | 65.1% (68.4%) | 0.246 / 0.889 | 0.247 / 1.107 | 0.349 | 同上 |
| mlp_h256 | 79,633 | 311.07 | 87.29% | 88.59% | 88.41% | 66.8% (68.4%) | 0.286 / 1.280 | 0.264 / 1.082 | 1.054 | 同上 |
| 既存PSD Method F（参考） | — | 122.51 | — | — | — | — | — | — | — | 別stage成果物（未再学習・本A7.1未再計測）。採用は凍結候補 |

- ホストCPU値は単一スレッドのPython呼び出しオーバーヘッドを含み、GC/OSスケジューリングによるP95のばらつきが大きい（h64 P95 1.55ms等）。**端末でのレイテンシ・メモリ・発熱・電池の数値ではない**。
- R14 Dynamic Batchでは全MLPがルール単体（68.4%）を下回り、信頼度<0.6のルールフォールバックでも68.9%（coverage 45.6%）と改善は小さい。**動的バッチ判断はルール優先**が合理的。
- mlp_h64は29.82KB（推定INT8 7.6KB）でh128/h256に対する精度差はOODで+0.1〜0.3pt程度、容量は1/3〜1/10。A7 T4での学習コストは5モデル合計で0.07 CU・21.02秒。

### 2.2 スペック比較のみ（未学習/未ダウンロード/未実行）
| 階層 | 例 | パラメータ数 | 重みサイズ目安 | 実行形態 | ライセンス/状態 | 端末内 latency/RAM/電池 |
|---|---|---:|---:|---|---|---|
| 30M encoder tier | 汎用30M級エンコーダ（具体モデル未選定） | 30,000,000 | BF16 約57.2 MiB / FP32 約114.4 MiB / INT8 約28.6 MiB（推定） | ONNX/TFLite/NNAPI想定 | **未学習・未選定・未検証** | UNVERIFIED |
| 100M encoder tier | 汎用100M級エンコーダ（具体モデル未選定） | 100,000,000 | BF16 約190.7 MiB / FP32 約381.5 MiB / INT8 約95.4 MiB（推定） | ONNX/TFLite/NNAPI想定 | **未学習・未選定・未検証** | UNVERIFIED |
| Gemma-3-270M | `google/gemma-3-270m` | 268,098,176 | BF16 約511.4 MiB（HF実ファイル 536,223,056 bytes） / INT8 約255.7 MiB / INT4 約127.8 MiB（推定） | llama.cpp/ONNX/MediaPipe等（未実装） | **Gemma Terms of Use（custom, gated manual）**、商用条件付き・OSI非該当 | UNVERIFIED（未取得） |
| Qwen3.5-0.8B | `Qwen/Qwen3.5-0.8B` | 873,438,784 | BF16 約1.63 GiB（HF実ファイル 1,746,993,500 bytes） / INT8 約833 MiB / INT4 約416.5 MiB（推定） | llama.cpp/ONNX等（未実装） | **Apache-2.0**（非gated、text/image/video） | UNVERIFIED（未取得） |

- 30M/100Mの行は「パラメータ数ティアのサイズ見積り」であり、実在の選定モデル・学習済み重み・精度・速度ではない。**比較のための枠組み**として置いている。
- Gemma-3-270Mは約268M、Qwen3.5-0.8Bは約873Mで、mlp_h64（7,633 params / 29.82KB）とは重みスケールが約3.5万〜11万倍異なる。両者ともAndroid常駐には量子化・KVキャッシュ・ランタイム・メモリ・発熱の追加検証が必要で、本A7.1では有望/非有望の性能判断をしない（仕様とライセンスのみ確認）。
- Gemma-3-270Mの詳細条件（gated同意、再配布・派生物条項、禁止用途）は `OSS_TECHNOLOGY_AUDIT.md` に記録。Qwen3.5-0.8BはApache-2.0だが、モデルカード上 multimoal / 262K context の大きさもあり、端末内ではコンテキスト/画像入力を絞る設計が必要。

## 3. 推奨（現時点の判断）
1. **既定は決定論的ルールポリシー**（0重み、ホストP50 0.156ms）。クラウドGPU推論は使わない。
2. **mlp_h64（29.82KB）を候補SHADOWモデル**として維持。実ラベル・学習条件・独立評価が揃うまで本番判断に使わない。AndroidへはNumPy相当の手実装またはONNX変換で移植候補にできるが、実機instrumented testが必須。
3. **Gemma-3-270M / Qwen3.5-0.8B / 30M・100Mエンコーダは現時点で非採用**（未取得・未実測・ライセンス条件未確定）。将来試す場合も、(a) ライセンス/利用規約確認、(b) 端末RAM/発熱/電池の実測、(c) 既存mlp_h64/ルールとの同一入力・同一評価での比較、(d) 学習にDeepSeek/A6データを使う場合は別途権利・規約確認、を前提とする。
4. 次にGPU学習を行う場合は新規PENDING experiment登録→prereg→scout/worker→停止の順。現時点でrunnable experimentは0。

## 4. 成果物
- 実測JSON: `stage_a7_1/results/on_device_micro.json`
- 再現スクリプト: `stage_a7_1/scripts/eval_on_device_micro.py`
- 元モデル/データ: `stage_a7/results/gpu/models/*.pt`, `stage_a7/results/gpu/gpu_metrics.json`, `stage_a7/results/gpu/feature_schema.json`
- ライセンス監査: `stage_a7_1/OSS_TECHNOLOGY_AUDIT.md`
