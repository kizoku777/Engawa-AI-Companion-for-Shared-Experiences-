# Android独立推論レポート（ANDROID_RUNTIME_REPORT.md）

- 対象: `research/gpu-emotional-expression-policy/android/` の独立試作。**Android製品コード・Antigravity作業領域は未変更**。
- 目的: 学習した軽量モデルをAndroidで追加APIなし・既存18プリセット制約のまま動かせるかを、純Java推論・特徴量一致・JVMホスト遅延・契約テストで検証する。
- 制約: Android実機（ARM64）でのレイテンシ・メモリ・発熱・バッテリー・60fps描画は**未計測**。以下はデスクトップJVM 17ホストでの計測であり、実機性能を保証しない。

## 1. 実装内容

| ファイル | 機能 |
|---|---|
| `android/src/dev/muse/research/emotionpolicy/PolicyInput.java` | Android取得可能な入力（activity/situation/発話、persona/relationship、mood/OCC/continuity/confidence/topicChanged/userDistress/humor/prevPreset/repeatCount/duplicateEvidence/silenceMs）。ラベル・教師専用情報なし |
| `PolicyDecision.java` | `preset`(既存18のみ), `gesture`(preset付随motion), `emotion`, `emotionIntensity`, `target`, `mode`, `continuity`, `abstained`, `confidence`, `abstainProbability`, `presetProbability` |
| `FeatureConstants.java` | `scripts/generate_java_constants.py`が`features.py`から自動生成。36キュー×単語リスト、10 activity、18 OCC、18 previous presets、18プリセット/モーション対応 |
| `EmotionPolicyRuntime.java` | EPM1 int8 MLPの純Java推論。`load(Path)` / `load(InputStream, InputStream)`。NFKC・小文字化・空白除去、FNV-1a 32bit over UTF-8、文字1–3gramのhashed sparse、151次元dense、ReLU隠れ層、多頭softmax/sigmoid。ネットワーク・Android依存なし |
| `EmotionPolicyCli.java` | 研究用TSV CLI（Python/Javaパリティ検証・ホスト遅延測定） |
| `EmotionPolicyRuntimeTest.java` | 依存なしの契約テスト（出力が18プリセット/18モーション、motionがpresetから導出、確率範囲、決定性） |
| `android/README.md` | コンパイル・読み込み・安全境界 |

## 2. モデル形式（EPM1）

- `model.bin`（リトルエンディアン）:
  - magic `EPM1`, version=1, n_sparse, dense_dim=151, hidden, n_heads
  - 各head名とクラス数（`preset`, `emotion`, `target`, `mode`, `continuity`, `intensity`, `abstain`）
  - 第1層: `q_hashed[N,H]` int8、`q_dense[D,H]` int8、`w1_scale[H]` float32、`b1_folded[H]` float32（dense標準化は重み・バイアスへ折り込み済み）
  - 各head: `qW[H,C]` int8、`scale[C]` float32、`bias[C]` float32（列ごと対称int8量子化）
- `runtime.txt`: 次元、ヘッド順、クラス一覧、dense特徴名（JSONパーサ不要）。
- `meta.json`: 学習履歴・実バイト数・SHA-256・ライセンス・評価用情報。
- 推論: 入力`x`（dense＋hashed sparse）→ `h = ReLU((Σ q・x)*w1_scale + b1)` → 各head logits → preset softmax/argmax、他head argmax、intensity/abstain sigmoid。`confidence = min(1, presetProb*(1-abstainProb)+0.05)`。`gesture = FeatureConstants.motionOf(preset)`。
- 重みはint8、入力・活性・出力はfloat32。量子化誤差は許容範囲だが、**Python参照実装と同じ量子化重み・同じ計算順序**で一致を検証する。

## 3. Python↔Javaパリティ（`scripts/verify_java_parity.py`）

- 手順: `data/scenarios_all.jsonl`の`test_ood` 200場面をTSV化 → Java CLIで推論 → Python参照`mlp_runtime.MLPModel`と比較。`javac -encoding UTF-8`でコンパイル、JDK 17。
- **採用候補 C_mlp_100kb_weak_all の実測**（`results/java_parity_selected_mlp_100kb.json`）:
  - `preset` / `gesture` / `emotion` / `target` / `mode` / `continuity` のargmax一致率 **すべて100.0%**（200/200）。
  - 最大confidence差 **0.00005**、最大intensity差 **0.000001**（浮動小数点丸めのみ）。
  - JVMホスト単行推論: **p50 358.5 µs / p95 1237.3 µs / p99 4144.21 µs**、mean 689.4 µs（200行、モデル読込除外、JDK17デスクトップJVM）。
- スモーク（未学習1epoch）でもparity100%、1MB/5MB/10MBのプレビューでも100%を確認しており、特徴量・重み量子化・ヘッド計算の実装は同一。PythonとJavaのキーワード表・OCC/activity/previous-preset順・18モーション対応は`generate_java_constants.py`で自動同期する。

## 4. モデルサイズ・メモリ・遅延

- 実測サイズ（`model.bin`+`runtime.txt`+`meta.json`）:
  - 100KB設定: **107,018 bytes = 104.51 KB**（`model.bin` 96,857 bytes）。**F hybridはルール約18KB込みで約122.51 KB**。
  - 1MB設定: 817,705 bytes = 798.54 KB。5MB設定: 4,259,824 bytes = 4,159.98 KB。10MB設定: 9,509,553 bytes = 9,286.67 KB。
  - 参考: GRU 100KB 94.88 KB、BERT-tiny-ja int8 4.42 MB / fp16 9.42 MB、GBDT pickle 1MB設定12.99 MB（実サイズはmeta参照）。
- Python numpy参照実装での推論は100KB p50 0.507 ms / p99 0.664 ms、1MB p50 1.048 ms、10MB p50 1.028 ms（Colab CPU、行あたり）。**Javaホストはp50 0.359 ms / p99 4.14 ms**で、100KBは十分軽量。Javaのp99はJIT/GC/スレッドスケジュールを含むホスト値で、端末値ではない。
- 推論1回はdense 151×48 + 文字n-gram疎ベクトル×48 + 48×55の計算（100KB、H=48）。疎nnzは1行あたり約100–300。CPUのみ・ネットワーク0・追加API呼び出し0。60fps描画予算(16.67ms)とは別に、1ターンごとにイベント駆動で1回だけ推論する想定で、`PsdTachieDrawable`のフレーム内で毎回推論しない。
- **Android実機（ARM64）のlatency/memory/発熱/バッテリー/GCは未計測**。ホストJVMの数値を実機保証として扱わない。

## 5. 契約テスト・安全性

- `EmotionPolicyRuntimeTest`: 出力presetが18キー内、motionが18モーション内かつpresetから導出、確率・強度が[0,1]、同一入力で決定的、を検証。
- 安全条件（duplicateEvidence/contested/低confidence/userDistress/勉強・読書静観/認識訂正）は、Method Fの統合層で**既存ルール/adapterを優先**する。独立ランタイム単体はモデル出力を返すだけであり、製品のプライバシー・同意・削除・拒否・予算ガードには関与しない。
- 出力に存在しないプリセット/モーション/パラメータを追加するAPIは持たない。

## 6. 未実施・限界

- 実機Android（ARM64）での推論時間 p50/p95/p99、メモリ、発熱、バッテリー、長時間連続実行、60fps描画への影響は未計測。
- BERT/GRUを製品へ載せる場合のTFLite/ONNX変換・量子化・Androidランタイム実装は未実施（独立試作はMLP EPM1のみ）。
- モデルのアセット圧縮・読み込み遅延・初回起動時ロードはJVMで未計測。
- `PolicyInput`の全フィールドが実際のEngawaから供給できるかはAntigravity統合時に確認が必要（既定OFFのOCC/記憶/人格は既定値fallback）。
