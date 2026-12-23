# ANDROID_RUNTIME_REPORT — Stage A8-GPU

- 対象端末: Motorola edge 40（RAM 8GB）を想定。本環境ではADB/エミュレータ/実機接続を確認:
  - Android SDK: `C:\Users\junca\AppData\Local\Android\Sdk`（adb.exe, emulator.exe, platform-tools等）。`adb devices` は接続端末0台（daemon起動のみ）。
  - AVD: `EngawaP17`, `EngawaP7`, `EngawaUnifiedQA`, `MuseCI10` を確認。**本サイクルではエミュレータAPK起動・実機計測は未完（UNVERIFIED）**。
- 制作したAndroid向け候補:
  - `android/src/dev/muse/research/a8/A8MlpRuntime.java`: 純Java 20ヘッドMLP推論（24→64→64→20クラス）。weightsは `android/weights/a8_mlp_h64/mlp_h64_a8.weights.txt`。**host JVMでPython参照と 1000/1000 予測一致（100.0%）**、50状態×20タスク。host JVM load 88.7ms、全20ヘッドbatch1 P50 **0.0088ms** / P95 0.0540ms / P99 0.0954ms（**host JVM Java17、Android実機ではない**）。
  - `A8OnDeviceEngine.java`: モデル非依存インターフェース（load/infer/release/latency/modelBytes）。
  - `scripts/android_benchmark_adb.sh`: 実機/エミュレータ用 ADB ベンチマーク（cold/warm start、meminfo、batterystats、thermalservice、gfxinfo、30/60分常駐は外部ループ）。
  - モデル容量: MLP 9,660 params = fp32 38640 bytes / INT8概算 10736 bytes（per-row symmetric、精度 61.6% vs fp32 61.7%）。DeBERTa-tiny 7.70M params、int8 dynamic state 26855507 bytes。Gemma270M fp16 ~536MB + tokenizer 33.4MB + KV cache（f16, 256 tokensで数百MB追加想定・実測未） / int8 ~268MB / int4 ~134MB（推定）。
- Android実機で必須の未計測項目: 初回/ウォームロード時間、P50/P95/P99（Gemma/encoder/MLP）、RAM/CPU負荷、発熱、バッテリー、ゲームFPSへの影響、30/60分常駐、バックグラウンド復帰。**T4 GPUやhost JVMの数値をスマホ性能として扱わない**。
- 推奨統合: L0/L1（Arbiter + MLP ~10KB int8）は純Javaで即組み込み可能候補。L2 DeBERTa encoderはONNX Runtime Mobile/TFLite/LiteRT変換後に計測。L3 Gemma270MはINT4量子化・llama.cpp等でRAM/熱/速度を実機計測し、採用はそれから判断。PSD立ち絵・既存T3ExpressionBridge・製品コードは未変更。main統合・既定ONなし。
- 次: A8MlpRuntimeをAndroid instrumentationテストへ移植し、エミュレータ/実機で計測ログを取得（本環境ではAPKビルド/起動まで未到達、隠さず記録）。
