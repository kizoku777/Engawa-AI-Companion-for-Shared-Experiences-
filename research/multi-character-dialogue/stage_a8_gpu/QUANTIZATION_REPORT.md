# QUANTIZATION_REPORT — Stage A8-GPU Phase G1/Android向け

- 方針: 量子化は対応方式のみ実測。Gemma270MはT4上でbitsandbytes INT8/INT4 NF4を試行（`bitsandbytes` 未導入時はpip自動導入を試みる）、使えない場合はCPU dynamic INT8へフォールバック。教師なし量子化の精度差・速度・VRAM・保存サイズを記録。Android実機での推論速度は未計測。
- FP16参照: 120サブセット（IID 3状態+OOD 3状態×20=120 task samples）で accuracy 42.5%、IID 46.7% / OOD 38.3%、ms/sample 66.70、peak VRAM 844.00MB。
- 結果:
| mode | n | accuracy | IID | OOD | ms/sample | VRAM/disk MB | size/notes |
|---|---|---|---|---|---|---|---|
| Gemma3-270M-IT fp16 reference (T4) | 120 | 42.5% | 46.7% | 38.3% | 66.70 | 844.00 | 536MB weights + tokenizer 33.4MB |
| Gemma3-270M-IT INT8 bnb (T4) | 120 | 44.2% | 48.3% | 40.0% | 327.60 | 699.40 | ~268MB est + scales |
| Gemma3-270M-IT INT4 NF4 bnb (T4) | 120 | 43.3% | 48.3% | 38.3% | 206.20 | 652.70 | ~134MB est + scales |
| Gemma3-270M-IT CPU dynamic INT8 | - | - | - | - | - | - | not_run (bitsandbytes int8/int4 succeeded) |
- BNB情報: bitsandbytes version=0.51.0、install/initial errors: ModuleNotFoundError:No module named 'bitsandbytes'
- Encoder量子化（Part2）: DeBERTa-tiny CPU dynamic INT8 state 30840981→26855507 bytes、accuracy 51.7%→51.7%（subset 60）、CPU latency 14.32→16.75ms/sample。モデル容量は大幅削減でき精度劣化も小さい。
- MLP量子化（ローカル）: 9,660 params fp32 38.6KB → 概算INT8 10736 bytes（per-row scale）、評価1000予測で fp32 61.7% → int8 61.6%。
- 結論: Gemmaの量子化はサイズ・VRAMを下げられるが、T4のbnb/CPU実測レイテンシと精度劣化を確認の上でAndroid（llama.cpp/ONNX Runtime/LiteRT等）へ移植する必要がある。現時点で**AndroidでGemmaを毎秒常駐推論する速度・電池・発熱の証拠はない**（UNVERIFIED）。Encoder/MLPは量子化親和性が高い。
- 未実施: Android実機でのINT8/INT4実推論、KV cache量子化、量子化 aware training、GGUF変換とllama.cpp実測（環境制約/時間のため次段）。
