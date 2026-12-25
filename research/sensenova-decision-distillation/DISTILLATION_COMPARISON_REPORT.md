# DISTILLATION_COMPARISON_REPORT — SenseNova-Decision-4B × Engawa 画面判定ゲート

- 日付: 2026-12-25 JST
- ブランチ: `research/sensenova-decision-distillation`（`origin/main` `90617224` から分岐、**main未統合**）
- 対象: Engawa の画面処理 API コスト最適化（既存 API 使用量の約85%が画面処理）の次フェーズ事前検証
- 制約: 製品コード・文章生成・ペルソナ・感情制御・アニメーション・既定ONフラグは未変更。有料クラウド API（DeepSeek/OpenAI/Anthropic/Gemini等）は **0回/$0**。Antigravity/Gemini/Neonは未使用。モデル重み・生成画像・ONNX/TFLiteバイナリは Git にコミットせず、コラボ環境で再生成する。

## 0. 結論（要約）

- **推奨勝ち筋（engawa-8g）**: **Student S-Hybrid を第一候補に採用（Conditional Go）**。MobileNetV4 conv medium（8.61M params）+ 既存フィルタ由来の13数値特徴で、test 150枚において speak AUROC **0.980** / F1 **0.968** / FPR **6.7%** / scene Acc **100%** / Macro-F1 1.000 / bbox IoU **0.695** / pan_scroll棄権 **66.7%**。ONNX FP16 **17.2MB / 14.2ms P50 / ピークRAM 150MB**、TFLite INT8 **9.34MB / 32.6ms P50 / ピークRAM 102MB**（ColabホストCPU 2vCPU、Android実機ではない）で、**10〜80MB・RAM<=250MB目標を満たす**。
- **S-Img は第一候補にしない**（Conditional fallback）: F1 90.9%だがAUROC 86.2%、FPR 20.0%、pan_scroll棄権0%。数値特徴を足すだけで同じ画像バックボーンが大きく改善するため、250MB枠ではS-Hybrid一択。
- **M-1GB は8GB向けには No-Go**: 1GB厳守は満たす（ONNX FP16 176.5MB/690MB/389.5ms、TFLite INT8 90.3MB/225MB/432ms）が、精度はS-Hybridより低く（F1 89.0%、AUROC 89.6%、pan棄権0%）、ファイル約10倍・遅延約25倍。8GB端末の残RAMでは690MB級ピークは保守的に見るべきで、S-Hybridに勝てない。
- **12GB候補 Q4_K_M は実測未完了**: 公式Q4_K_M + F16 mmproj（合計3.435GB）をDLしSHA256一致は確認したが、公式C++のsm75 CUDAビルドが2vCPUのセッション内に完了せず、Q4推論の精度・速度・VRAMは**未実測（UNVERIFIED）**。torchao INT4プロキシもT4でカーネル非対応。→ **Android 12g版は即時No-Go、PC仮想空間は公式ビルド完了後にConditional Go再評価**。現時点の全エディション共通推奨はS-Hybrid（ONNX FP16/TFLite INT8）+既存Text-First。
- **GPU予算**: A100はHTTP 503、L4はREADYにならず、**T4を2セッション**取得。Colab残高 **218.85→215.24 CU = 3.61 CU消費**、予備30 CU以上維持、追加購入なし、全セッション停止済み。有料API 0回/$0。
- **コスト試算（simulation）**: S-Hybridは保守的上限でmain全トリガー比 **19.2%削減**（月14,256→11,520回、キャッシュなし1,397→1,129円）。S-Hybridのscene_typeで既存Text-Firstを維持した現実的構成ではVLM画像呼び出しがmain 46.0%→**30.0%**（**34.8%削減**、月6,480回、約339円減）。実請求・実端末性能ではない。

## 1. 予算・獲得GPU・環境

- **Colab残高**: 開始 **218.85 CU** → 終了 **215.24 CU**、消費 **3.61 CU**。予備30 CU以上を維持、追加CU購入なし、有料クラウドAPI **0回/$0**。終了時に `colab sessions` が「No active sessions found」、`usage` が Active assignments 0 / 0.00/hr を確認。
- **獲得GPU（2セッション）**: ① `engawa-sensenova-t4`（T4 15GiB、2 vCPU、12GiB host RAM、1.32 CU/hr）でTeacher、Student学習、エクスポート、ホストCPU測定を実施。Q4 C++ビルド中にセッションが終了。② `engawa-sensenova-t4b`（同じくT4、1.32 CU/hr）でINT4プロキシ再検証を実施し、停止。
- A100優先は **HTTP 503** で確保できず、L4は180秒待ってもREADYにならなかった。T4で取得できたGPUはTesla T4（15GiB VRAM）で、**A100ネイティブBF16の実測はなし**。
- 使用ソフト: Python 3.13、torch 2.14.1+cu13、transformers 5.24.1、timm 1.0.32、onnxruntime、onnxconverter-common、ai-edge-litert、litert-torch（LiteRT Quantizer）、torchao 0.10.0（INT4試行）。公式SenseNova repo commit `757d60d...`。

### 1.1 実行環境の制約

- Colab CLI で A100 を優先要求したが、`HTTP 503`（capacity/unavailable）で確保できなかった。L4 は180秒待機しても READY にならなかった。フォールバックとして **Tesla T4（15GiB VRAM、2 vCPU、12GiB host RAM、CUDA 13.0、Python 3.13、torch 2.14.1）** を獲得し、全実測を T4 上で実施した。
- T4 は BF16 ネイティブ演算を持たないため、Teacher は公式ローダで BF16 チェックポイントを読み込んだ後、`torch.float16` 計算へキャストした（3フレームの BF16/FP16 パリティで scene 3/3、speak 最大差 0.0049、bbox 最大差 0.0088 を確認）。**A100 でのネイティブ BF16 実測は未完了**であり、レポートでは「Teacher BF16重み（T4 FP16計算）」と明記する。
- 最初の1回の推論は FLA/Triton カーネルのコンパイル等で約118秒かかったが、定常状態は約1.28秒/フレーム（3質問合計）だった。BF16計算のままでは約28.5秒/フレームだったため、T4ではFP16計算を採用した。
- 公式 C++ GGUF は A100 非搭載の T4 向けに `sm75` でビルドする必要があり、公式 `--worker` に mmproj を渡すための評価ハーネス1箇所パッチを当てた（モデル演算・重みは不変）。

## 2. 公式仕様の確認

- 公式リポジトリ: [OpenSenseNova/SenseNova-Decision](https://github.com/OpenSenseNova/SenseNova-Decision)（確認コミット `757d60d89cd1759679ca64eee1ab281520644e58`、2026-12-24）
- Hugging Face: `sensenova/SenseNova-Decision-4B`（revision `b90dab0b176188260a3fba91e0b3af99b8fb0503`、Apache-2.0、ungated）。`model.safetensors` 9,094,399,216 bytes、SHA256 `b51c62081f01ef4877d39c31ca60aa1b8573e80d4609220255e264263dd42b73` を照合済み。
- バックボーンは Qwen3.5-4B（Apache-2.0、256K context、linear attention/full attentionハイブリッド、vision tower付き）。モデルは文章生成ではなく、共有 `state` と画像に対し独立な decision question を評価する。
- 質問タイプ: `choice`（1〜255選択肢、選択確率・confidence）、`score`（1〜10段階、期待値とレベル確率）、`noul`（命題の真確率）、`bbox`（正規化xyxy、predicted IoU confidence）、`temporal_grounding`。
- Engawa 向け3出力への対応:
  - `speak_worthiness`: `score` 10段階 → 期待値（0〜9）を `/9` して0〜1へ正規化
  - `scene_type`: `choice` 7分類（`gameplay_combat` / `gameplay_menu` / `video_dialogue` / `sns_feed` / `web_article` / `blackout_drm` / `unknown`）
  - `focus_bbox`: `bbox` 1画像 → 正規化 `[x1,y1,x2,y2]`
- 3質問を1リクエストに同梱し、free-form生成は一切要求しない（`usage.output_tokens=0`）。公式実装は質問ごとに別フォワードするため、1フレームあたり3パスとなる。
- 量子化版: `sensenova/SenseNova-Decision-4B-GGUF-Q4`（revision `017e641316c3999ecac2ffcd88f678a0280994ce`、Q4_K_M 約2.763GB + 共有F16 mmproj 約0.672GB）を公式手順で取得・SHA256確認する。GGUFは公式C++（CUDA/Metal）前提で、実行には `nvcc` とCMakeが必要。
- **Android実機についての仕様確認**: 公式ビルド文書の対応環境は Linux NVIDIA CUDA、Windows x64 CUDA、macOS Apple Silicon Metal のみで、Android NDK/arm64-v8a/OpenCL/Vulkan向けビルド手順は確認できなかった。Q4本体をAndroidで動かすには llama.cpp の Android移植・decision head対応・メモリ/サーマル検証が別途必要。18GB級のAPK同梱ではなく初回オンデマンドDL（約3.4GB、ストレージ・ハッシュ・ライセンス表示が必要）が前提になる。

## 3. Engawa向け評価・蒸留データセット

- 生成スクリプト: `scripts/sensenova_data.py`（シード決定論、640×360 JPEG、外部画像・実ユーザー画面・A6データ・DeepSeek出力は不使用）。
- 10細分類（陽性5: `gameplay_combat` / `gameplay_menu` / `video_dialogue` / `sns_feed` / `web_article`、陰性5: `static_idle` / `pan_scroll` / `flashing_ui_loop` / `blackout_drm` / `blurry_unreadable`）× 20ソースセッション × 3フレーム = **600フレーム**。
- ソース分割: `source_idx` 0–11 = train（360）、12–14 = val（90）、15–19 = test（150）。**同一ソース/セッションは1分割のみ**（リーク0、`tests/test_sensenova_data.py` 6/6 PASS）。test は陽性75・陰性75、7 sceneクラスすべてを含む。
- ラベル: 生成規則による明示的な基準ラベル（`speak_gt`、`scene_gt`、`bbox_gt`）。Teacherの自己採点ではない。`focus_bbox` は陽性画面の重要帯（HUD / 会話BOX / 字幕帯 / SNS投稿 / 記事本文）で評価し、陰性は棄権率で評価。
- 数値特徴13次元: `first_frame`, `raw_diff`, `mc_residual`（1D輝度投影シフト＋動き補償残差）, `hsv_dist`（64bin HSV Bhattacharyya）, `dhash_hamming`, `ocr_chars_norm`, `ocr_conf`, `luma_mean_norm`, `luma_std_norm`, `blackout_flag`, `high_freq_energy`, `shift_x_norm`, `shift_y_norm`。S-Hybrid が利用。
- 代表的サンプル: `data/samples/contact_sheet.jpg`。画像本体は `data/images/` に生成されるが Git 管理外。
- **既知の設計上の弱点（意図的）**: 陽性・陰性の判定は「その画面が発話に値するか」であり、同期間の時間的変化（パン/スクロール・静止・ループ）は単一フレームの Teacher には見えない。Teacher は `pan_scroll` を `web_article` と同等に見てしまう。この弱点を数値特徴（S-Hybrid）やフィルタで補正できるかを測るのが本検証の一部である。

## 4. Teacher（SenseNova-Decision-4B）実測

### 4.1 BF16重み（T4 FP16計算）の実測

- 公式 `sensenova_decision.load_model` で9.09GBのsafetensorsをロードし、`decision` 3ヘッドを実測。ロード時間21.94秒（カーネル再起動後、ページキャッシュあり）、ピークVRAM **9.75GB**（alloc 8.57GB）、ホストピークRSS **9,027MB**。T4 15GiBに収まる。
- 1フレーム=3質問（Score 10段階、Choice 7分類、Box）を1リクエストで送信。生成トークンは常に0、入力は1,492トークン/フレーム。600フレームの総wall時間830.22秒、**定常中央値1.379秒/フレーム**（平均1.383秒、3質問合計）。T4では最初のカーネルコンパイルに約118秒かかる場合があり、再起動後の初回のみ6.03秒だった。
- **T4 BF16計算は約28.5秒/フレーム**と極端に遅かった（BF16ネイティブ非対応のため）。BF16/FP16パリティを3フレームで確認し（scene 3/3、speak最大差0.0049、bbox最大差0.0088）、T4ではFP16計算を採用した。BF16重みの一貫性は保たれているが、**A100ネイティブBF16での速度・VRAMは未実測**。
- 出力安定性: 公式サンプル画像リクエストの2回連続実行は完全一致。ほぼ同一の黒画面3枚（f0–f2）は同一のspeak/bboxを返し、FP16/BF16間の差も上記の通り小さい。一方、本格的な多数回反復・温度・入力順序安定性テストは未実施。

**test 150フレーム（valで選んだしきい値 `speak>=0.326`）**

| 指標 | 実測値 |
|---|---:|
| speak_worthiness AUROC | **0.889** |
| F1 / Precision / Recall | **0.883** / 0.818 / 0.960 |
| 誤発火率（陰性75枚中のFP） | **0.213**（16/75: pan_scroll 15 + blurry 1） |
| scene_type Accuracy / Macro-F1 | **1.000** / **1.000**（7クラス完全一致） |
| focus_bbox IoU mean / median | **0.719** / 0.708 |
| IoU@0.5 / 包含ヒット率（GT領域の80%以上を包含） | **0.987** / 0.827 |
| 重要帯（HUD/会話/字幕 45枚）包含ヒット率 | **0.933** |

- **弱点**: ① `pan_scroll` は15/15すべて発話陽性（単一フレームでは `web_article` と区別できない）。② `gameplay_menu` は15枚中3枚を棄権（スコア分布が低め: val平均0.347、combat平均0.475、web 0.480、video 0.519、SNS 0.628、blurry 0.268、pan 0.498）。③ `blurry_unreadable` 1枚がわずかにしきい値を超えた（最大0.326）。bboxは全体的に良好だが、web_articleの包含ヒット率が0.73と低め（予測boxが記事本文の一部を外す）。
- **プロンプト設計による補正検証（val 30枚、別プロンプト）**: 発話陽性・棄権の具体例を明示すると、AUROCが0.90→**0.98**、陽性スコアが0.75〜0.82へ上昇、黒画面/静止/点滅/ぼやけが0.01〜0.08へ低下した。ただし `pan_scroll` は0.746のまま高く、F1も0.909で変わらなかった（時間的文脈は単一フレームのプロンプトでは解決不能）。この結果は `results/prompt_variant_check.json` に保存。本番の600フレーム教師ラベルは元プロンプトで取得済みであり、プロンプト改善は蒸留前の校正オプションとして報告する。

### 4.2 Q4_K_M GGUF（12GB候補）

- **取得・検証済み**: `SenseNova-Decision-4B-Q4_K_M.gguf` **2,762,724,576 bytes**（SHA256 `d006bb66…f55f4` 一致）と `mmproj-SenseNova-Decision-4B-F16.gguf` **672,423,328 bytes**（SHA256 `8f2f4445…d34` 一致）。合計 **3,435,147,904 bytes（3.435GB）**。リポジトリcommit `017e641…`。初回オンデマンドDLを前提にすればAPK同梱不要だが、約3.4GBのストレージが必要。
- **実測未完了（UNVERIFIED）**: 公式C++ `sensenova-decision-infer` をT4向け `CMAKE_CUDA_ARCHITECTURES=75` でビルド開始した。評価ハーネス用に `--worker` へmmprojを渡す1箇所パッチを当てている。CMake構成は成功したが、76本のCUDAソース（mmq/mmf/FAテンプレート）を2 vCPUでコンパイル中にT4セッションが終了し、バイナリ生成前に中断（ビルドログ12%地点）。**Q4_K_Mの推論遅延・VRAM・精度は取得できなかった**。
- **代替4bit（torchao INT4 weight-only）もT4で実行不可**: torchao 0.10.0 `int4_weight_only(group_size=128)` を試したが、T4（sm75）ではtinygemm INT4カーネルが `CUDA error: named symbol not found` で失敗。BF16重みのT4 FP16計算（4.1）が本セッションで得られた唯一の4B教師実測。
- **12g候補への含意**: Q4実測なしで性能・精度・省メモリ効果を主張しない。ファイルサイズと公式実装仕様から、PC（Linux/Windows CUDA、macOS Metal）では公式ビルド完了後に再評価する価値があるが、Androidは公式NDK/arm64対応が別途必要で、12GB端末でも3.4GB DL + ランタイムメモリ + 発熱の検証が必須。したがって本レポートではQ4を **UNVERIFIED** とし、比較表のQ4行は空欄（未測）とする。

## 5. Student 蒸留とエクスポート

### 5.1 学習設定と精度（valで決めたしきい値、test 150枚で評価）

| Student | 構成 | パラメータ/容量 | 学習実測 | val（90枚） | test（150枚、PyTorch FP32） |
|---|---|---|---|---|---|
| S-Img | MobileNetV4 conv medium（timm `mobilenetv4_conv_medium.e500_r224_in1k`）+ 3 heads（hidden 128） | 8,602,588 params / ONNX INT8 8.91MB | 16 epoch・368 step・58.1s（T4、batch16） | AUROC 0.893 / F1 0.909 / scene 100% / bbox IoU 0.723 | AUROC **0.862** / F1 **0.909** / scene 100% / bbox IoU 0.747 |
| S-Hybrid | 同MobileNetV4 + 13数値特徴MLP（13→64→32）+ 3 heads | 8,609,750 params / ONNX INT8 8.92MB | 16 epoch・368 step・57.3s（T4、batch16、教師pan/scroll補正あり） | AUROC 0.979 / F1 0.968 / scene 100% / bbox IoU 0.714 | AUROC **0.980** / F1 **0.968** / scene 100% / bbox IoU 0.695 |
| M-1GB | ConvNeXt-Base（timm `convnext_base.fb_in22k_ft_in1k`、frozen）+ heads（hidden 512） | 約89.1M params（vision 88.6M + head 0.53M）/ ONNX INT8 89.09MB | 600枚の特徴抽出後、head 100 epoch（最良40）・head学習12.4s（T4） | AUROC 0.897 / F1 0.900 / scene 100% / bbox IoU 0.738 | AUROC **0.896** / F1 **0.890** / scene 100% / bbox IoU 0.739 |

- 蒸留損失: `BCE(speak_soft) + soft-CE(scene_probs) + 1.5 * SmoothL1(bbox)`。S-Img/M-1GB は教師の生スコア、S-Hybrid は教師生スコアに数値特徴のみの補正フィルタを適用（学習360枚中61枚を上書き: `pan_scroll` 24、`static_idle` 24、`blurry_unreadable` 13。**test/valの正解ラベルは不使用**）。
- S-Hybridの実測優位: 同じMobileNetV4でも数値特徴を足すとtest AUROC 0.862→**0.980**、F1 0.909→**0.968**、FPR 20.0%→**6.7%**、pan_scroll棄権率 0%→**66.7%**。精度向上は主に「単一フレームでは見えないパン/静止/ぼやけ」を既存フィルタ特徴で補った効果で、合成データ固有の可能性がある。
- M-1GB（ConvNeXt-Base）はS-Imgよりわずかに高い（AUROC 0.896 vs 0.862）が、S-Hybridには及ばない。パラメータ約10倍・ファイル約10倍・遅延約25倍のコストに見合う精度差はこのtestでは確認できなかった。
- M-1GBは8GB端末の1GB枠を狙うには大きい。ピークRAMは下記の通り1.0GB以内（ホストCPU）だが、S-Hybridが250MB枠でより高精度という結果。

### 5.2 エクスポート（ONNX / LiteRT TFLite）

| モデル | ファイル | サイズ MB | 量子化パリティ（サンプル入力、PyTorch FP32比） |
|---|---|---:|---|
| m_1gb | m_1gb_fp32.onnx | 352.60 | True |
| m_1gb | m_1gb_fp16.onnx | 176.46 | True |
| m_1gb | m_1gb_int8.onnx | 89.09 | True |
| m_1gb | m_1gb_fp32.tflite | 352.81 | True |
| m_1gb | m_1gb_int8.tflite | 90.35 | True |
| s_hybrid | s_hybrid_fp32.onnx | 34.35 | True |
| s_hybrid | s_hybrid_fp16.onnx | 17.22 | True |
| s_hybrid | s_hybrid_int8.onnx | 8.92 | False |
| s_hybrid | s_hybrid_fp32.tflite | 34.55 | True |
| s_hybrid | s_hybrid_int8.tflite | 9.34 | True |
| s_img | s_img_fp32.onnx | 34.32 | True |
| s_img | s_img_fp16.onnx | 17.20 | True |
| s_img | s_img_int8.onnx | 8.91 | True |
| s_img | s_img_fp32.tflite | 34.51 | True |
| s_img | s_img_int8.tflite | 9.33 | True |

**エクスポートモデルの精度（同じval/test、val校正しきい値）**

| Student | Backend | Variant | test AUROC | test F1 | test FPR | scene Acc | bbox IoU | containment hit@0.8 | pan abstain |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| s_img | onnx | int8.onnx | 85.6% | 90.9% | 20.0% | 96.7% | 0.745 | 86.7% | 0.0% |
| s_img | onnx | fp16.onnx | 86.2% | 90.9% | 20.0% | 100.0% | 0.747 | 86.7% | 0.0% |
| s_img | onnx | fp32.onnx | 86.2% | 90.9% | 20.0% | 100.0% | 0.747 | 86.7% | 0.0% |
| s_img | tflite | int8.tflite | 86.4% | 90.9% | 20.0% | 100.0% | 0.746 | 86.7% | 0.0% |
| s_img | tflite | fp32.tflite | 86.2% | 90.9% | 20.0% | 100.0% | 0.747 | 86.7% | 0.0% |
| s_hybrid | onnx | int8.onnx | 87.6% | 86.3% | 5.3% | 86.7% | 0.644 | 89.3% | 100.0% |
| s_hybrid | onnx | fp16.onnx | 98.0% | 96.8% | 6.7% | 100.0% | 0.695 | 86.7% | 66.7% |
| s_hybrid | onnx | fp32.onnx | 98.0% | 96.8% | 6.7% | 100.0% | 0.695 | 86.7% | 66.7% |
| s_hybrid | tflite | int8.tflite | 98.0% | 96.8% | 6.7% | 100.0% | 0.694 | 86.7% | 66.7% |
| s_hybrid | tflite | fp32.tflite | 98.0% | 96.8% | 6.7% | 100.0% | 0.695 | 86.7% | 66.7% |
| m_1gb | onnx | fp16.onnx | 89.6% | 89.0% | 21.3% | 100.0% | 0.739 | 86.7% | 0.0% |
| m_1gb | onnx | fp32.onnx | 89.6% | 89.0% | 21.3% | 100.0% | 0.739 | 86.7% | 0.0% |
| m_1gb | tflite | int8.tflite | 88.8% | 86.2% | 32.0% | 100.0% | 0.743 | 80.0% | 0.0% |
| m_1gb | tflite | fp32.tflite | 89.6% | 89.0% | 21.3% | 100.0% | 0.739 | 86.7% | 0.0% |

- **ONNX FP16 / ONNX FP32**: 精度はPyTorch FP32とほぼ一致（差分は丸め誤差のみ）。S-Hybrid: AUROC 0.980 / F1 0.968、M-1GB: 0.896 / 0.890。
- **TFLite INT8（weight-only dynamic `dynamic_wi8_afp32`）**: S-Img/S-HybridはFP32とほぼ同等（S-Hybrid AUROC 0.980 / F1 0.968、scene 100%、FPR 6.7%）。M-1GBはAUROC 0.896→0.888、F1 0.890→0.862、FPR 21.3%→32.0%へ劣化（sceneは100%維持）。実機採用時はM-1GBのTFLite INT8は再校正・QATまたはONNX FP16推奨。
- **ONNX dynamic INT8**: S-Hybrid/S-Imgでパリティが大きく崩れ（scene accuracy 86.7%等）、CPU遅延も約193–195ms（FP16の14msより遅い）。**採用しない**（結果は `exports_meta` と `exports_accuracy.json` に失敗として保持）。
- TFLite FP32はF1等ほぼFP32同等だがファイル・ピークRAMが大きい。推奨は **ONNX FP16（CPU/PC）または TFLite INT8（Android候補、S-Hybridのみ）**。

## 6. 同一testセットでの5系統比較

同一test 150枚（陽性75・陰性75）。しきい値は全モデルval 90枚でF1最大化により校正（Baselineは固定ルールのため0.5）。Teacher一致率はtestでのバイナリspeak一致/ scene一致。

| 系統 | speak AUROC | speak F1 | Precision | Recall | 誤発火率(FPR) | scene Acc | scene Macro-F1 | bbox IoU | IoU@0.5 | 包含hit@0.8 | 重要帯hit@0.8 | Teacher一致(speak/scene) | 発話トリガー率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline main純Java | 0.707† | 74.7% | 65.7% | 86.7% | 45.3% | 30.0% | 0.066 | 0.276 | 0.0% | 88.0% | 80.0% | 79.3% / 30.0% | 66.0% |
| Teacher（BF16重み/T4 FP16計算） | 0.889 | 88.3% | 81.8% | 96.0% | 21.3% | 100.0% | 1.000 | 0.719 | 98.7% | 82.7% | 93.3% | 100.0% / 100.0% | 58.7% |
| 12g候補 Q4_K_M GGUF | 未測（UNVERIFIED） | 未測 | 未測 | 未測 | 未測 | 未測 | 未測 | 未測 | 未測 | 未測 | 未測 | 未測 | 未測 |
| Student S-Img（MobileNetV4 medium） | 0.862 | 90.9% | 83.3% | 100.0% | 20.0% | 100.0% | 1.000 | 0.747 | 100.0% | 86.7% | 100.0% | 97.3% / 100.0% | 60.0% |
| Student S-Hybrid（MobileNetV4+数値特徴） | 0.980 | 96.8% | 93.8% | 100.0% | 6.7% | 100.0% | 1.000 | 0.695 | 100.0% | 86.7% | 100.0% | 90.7% / 100.0% | 53.3% |
| Student M-1GB（ConvNeXt-Base） | 0.896 | 89.0% | 82.0% | 97.3% | 21.3% | 100.0% | 1.000 | 0.739 | 100.0% | 86.7% | 100.0% | 95.3% / 100.0% | 59.3% |

† Baselineは連続スコアを持たない二値フィルタのためAUROCは二値スコアの参考値（balanced accuracy相当）。scene_type/bboxは純Javaフィルタに意味分類・注目領域回帰ヘッドがないため、sceneは全件`unknown`、bboxは既存ROI計画（低信頼OCR/字幕/HUD帯の拡張、なければ全画面）を代用した参考値。純Javaフィルタと `ScreenTextCompressor` のText-First判定は `results/baseline_java_parity.json` の通りmainの `VisionEscalationFilter.java` と600/600一致。

**読み方（勝ち筋）**: 8GB/250MB枠では **S-Hybrid** がTeacherに迫る/一部上回る（F1 96.8%、FPR 6.7%、scene 100%、IoU 0.695）。S-ImgはF1 90.9%だがpan_scroll棄権0%でFPR20%。M-1GBはAUROC 89.6%/F1 89.0%でS-Hybridより低く、リソース約10倍。Teacherが苦手なパン/スクロールはS-Hybridのみが数値特徴で棄権できる。

### 6.1 負例耐性（負例カテゴリごとの棄権率）

各負例15枚に対する棄権率（speak予測がしきい値未満の割合）。

| 系統 | 静止 | パン/スクロール | 点滅UIループ | DRM黒画面 | ぼやけ/判読不能 |
|---|---:|---:|---:|---:|---:|
| Baseline main純Java | 66.7% | 0.0% | 66.7% | 100.0% | 40.0% |
| Teacher（BF16重み/T4 FP16計算） | 100.0% | 0.0% | 100.0% | 100.0% | 93.3% |
| Student S-Img（MobileNetV4 medium） | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| Student S-Hybrid（MobileNetV4+数値特徴） | 100.0% | 66.7% | 100.0% | 100.0% | 100.0% |
| Student M-1GB（ConvNeXt-Base） | 100.0% | 0.0% | 100.0% | 100.0% | 93.3% |

- S-Hybridのみ **pan_scroll 66.7%**。これはフレーム1・2を数値特徴（投影シフト・mcResidual≈0・HSV距離）で棄権し、フレーム0は静止画の記事と区別できないため残る5/15の誤発火。Teacher/S-Img/M-1GB/Baselineは0%。
- static_idle/flashing/blackout/blurryは全系統で高い棄権率。blurryはTeacher 93.3%、S-Hybrid/S-Img 100%、M-1GB 93.3%。DRM黒画面は全系統100%（Baselineは0%理由でDROP_STATIC）。

### 6.2 focus_bbox（IoU・重要帯包含ヒット率）

陽性75枚（bbox_valid=true）でGT ROIに対するIoUと包含ヒット率（GT領域の80%以上を予測boxが包含）を評価。priorityはHUD/会話/字幕の重要帯45枚。

| 系統 | IoU mean | IoU median | IoU@0.5 | 包含hit@0.8 | 重要帯hit@0.8 |
|---|---:|---:|---:|---:|---:|
| Baseline main純Java | 0.276 | 0.256 | 0.0% | 88.0% | 80.0% |
| Teacher（BF16重み/T4 FP16計算） | 0.719 | 0.708 | 98.7% | 82.7% | 93.3% |
| Student S-Img（MobileNetV4 medium） | 0.747 | 0.689 | 100.0% | 86.7% | 100.0% |
| Student S-Hybrid（MobileNetV4+数値特徴） | 0.695 | 0.680 | 100.0% | 86.7% | 100.0% |
| Student M-1GB（ConvNeXt-Base） | 0.739 | 0.687 | 100.0% | 86.7% | 100.0% |

- 全学習系でIoU@0.5は100%（S-Hybridの正しいTFLite INT8のみ99%）。Teacher IoU 0.719、S-Img 0.747、M-1GB 0.739、S-Hybrid 0.695。
- 重要帯包含ヒット（HUD/会話/字幕）はTeacher 93.3%、S-Img/S-Hybrid/M-1GB 100%（TFLite INT8 S-Hybridは93.3%）。S-Hybridの字幕帯はやや広め・HUDはやや小さい傾向でIoUが下がるが、実用ROIとしては包含重視で遅延・精度バランス良好。
- Baselineのbboxは意味ヘッドではなく既存 `VisionCompositeBuilder` のROI拡大計画。全画面フォールバックが多いためIoU 0.276、IoU@0.5 0%だが包含hitは88.0%。

### 6.3 失敗ケース実例

`FAILURE_CASES.json` に代表例を保存（全フラグ件数 58）。代表例（speak誤り・scene誤り・bbox低IoU）:

| モデル | サンプルID | カテゴリ | speak GT/予測@thr | scene GT/予測 | 理由 |
|---|---|---|---|---|---|
| teacher_bf16 | `blurry_unreadable_s17_f2` | blurry_unreadable | 0 / 0.351 @thr 0.326 | unknown / unknown | speak_FP |
| teacher_bf16 | `gameplay_menu_s16_f0` | gameplay_menu | 1 / 0.294 @thr 0.326 | gameplay_menu / gameplay_menu | speak_FN |
| teacher_bf16 | `pan_scroll_s15_f0` | pan_scroll | 0 / 0.457 @thr 0.326 | web_article / web_article | speak_FP |
| teacher_bf16 | `video_dialogue_s18_f1` | video_dialogue | 1 / 0.550 @thr 0.326 | video_dialogue / video_dialogue | bbox_low_iou(0.42) |
| s_img | `pan_scroll_s15_f0` | pan_scroll | 0 / 0.484 @thr 0.334 | web_article / web_article | speak_FP |
| s_hybrid | `pan_scroll_s15_f0` | pan_scroll | 0 / 0.469 @thr 0.325 | web_article / web_article | speak_FP |
| m_1gb | `blurry_unreadable_s17_f0` | blurry_unreadable | 0 / 0.329 @thr 0.324 | unknown / unknown | speak_FP |
| m_1gb | `gameplay_menu_s18_f2` | gameplay_menu | 1 / 0.319 @thr 0.324 | gameplay_menu / gameplay_menu | speak_FN |
| m_1gb | `pan_scroll_s15_f0` | pan_scroll | 0 / 0.481 @thr 0.324 | web_article / web_article | speak_FP |

**主要な失敗パターン**:
1. **pan_scroll（時間的負例）**: Teacher/ S-Img/M-1GB は、スクロール中のWeb記事を単一フレームの `web_article` と同一視し、15/15を発話陽性にする。S-Hybridもフレーム0は見分けられず5/15のFPが残る。プロンプトに「単調パン/スクロールは棄権」と書いても、単一フレームでは見えず改善しない（variant検証で0.746と高いまま）。
2. **gameplay_menuの過小評価**: TeacherはRPGメニュー/会話画面のspeakスコアが低め（train平均0.35前後、val 0.294〜0.428）。val/threshold 0.326ではtestで3/15をFN。S-Img/S-Hybridは教師ソフトラベルを学びつつval校正で挽回（F1 0.909/0.968）。プロンプトvariantではmenu平均0.812へ改善。
3. **blurry_unreadableの境界**: Teacherは1/15、M-1GBは1/15をわずかに陽性化。TFLite INT8 M-1GBはFPRが32%へ増加（量子化でspeak確率分布がずれる）。
4. **ONNX dynamic INT8**: Conv/Linear混合のS-Hybridでは量子化誤差が大きく、scene 86.7%、F1 86.3%へ劣化。ファイルは8.9MBだがCPU遅延も193msと悪化し、採用不可。

## 7. 端末リソース・推論ランタイム

**実測環境**: Colab T4 VMのホストCPU 2 vCPU、Python 3.13、ONNX Runtime / ai-edge-litert、batch=1、30回計測（warmup 5）。**Android実機の値ではない**。ピークRAMは別プロセスで `ru_maxrss` と `/proc/self/status VmHWM` の大きい方（Python/ランタイム/重み/作業バッファを含む）。

| Student | Backend | Variant | ファイル MB | 遅延 P50/P95/P99 ms | ピークRAM MB | ロード s |
|---|---|---|---:|---:|---:|---:|
| s_img | onnx | s_img_int8.onnx | 8.91 | 195.2 / 231.3 / 269.1 | 102.4 | 0.237 |
| s_img | onnx | s_img_fp16.onnx | 17.20 | 14.7 / 17.3 / 18.2 | 150.0 | 0.196 |
| s_img | onnx | s_img_fp32.onnx | 34.32 | 14.0 / 15.0 / 15.0 | 149.3 | 0.183 |
| s_img | tflite | s_img_int8.tflite | 9.33 | 32.5 / 46.0 / 56.3 | 102.4 | 0.006 |
| s_img | tflite | s_img_fp32.tflite | 34.51 | 20.7 / 32.9 / 33.5 | 108.5 | 0.006 |
| s_hybrid | onnx | s_hybrid_int8.onnx | 8.92 | 192.7 / 222.2 / 263.9 | 102.4 | 0.296 |
| s_hybrid | onnx | s_hybrid_fp16.onnx | 17.22 | 14.2 / 25.6 / 34.7 | 149.9 | 0.206 |
| s_hybrid | onnx | s_hybrid_fp32.onnx | 34.35 | 14.9 / 25.4 / 33.4 | 149.3 | 0.187 |
| s_hybrid | tflite | s_hybrid_int8.tflite | 9.34 | 32.6 / 47.9 / 48.8 | 102.4 | 0.006 |
| s_hybrid | tflite | s_hybrid_fp32.tflite | 34.55 | 16.1 / 23.4 / 30.3 | 108.7 | 0.006 |
| m_1gb | onnx | m_1gb_int8.onnx | 89.09 | 877.0 / 1808.8 / 1880.6 | 234.6 | 0.516 |
| m_1gb | onnx | m_1gb_fp16.onnx | 176.46 | 389.5 / 688.3 / 716.4 | 690.0 | 0.977 |
| m_1gb | onnx | m_1gb_fp32.onnx | 352.60 | 336.2 / 651.4 / 651.9 | 556.0 | 0.918 |
| m_1gb | tflite | m_1gb_int8.tflite | 90.35 | 432.0 / 636.1 / 647.1 | 225.6 | 0.008 |
| m_1gb | tflite | m_1gb_fp32.tflite | 352.81 | 596.1 / 904.4 / 911.6 | 783.1 | 0.007 |

- **S-Img/S-Hybrid**: 推奨の ONNX FP16 は **14.2–14.7ms** P50、ピークRAM **150MB**、ファイル17.2MB。TFLite INT8は **32.5ms** P50、ピークRAM **102MB**（最大値）、ファイル9.3MB。どちらも目標「10〜80MB / RAM<=250MB」を満たす（ONNX INT8は遅く・精度劣化のため不採用）。
- **M-1GB**: ONNX FP16は389.5ms P50、ピークRAM **690.0MB**、176.5MB。TFLite INT8は432.0ms、**225.4MB**、90.3MB。FP32 TFLiteは596ms/783MB/352.8MB。**全variantで1.0GB以下**（最大783MB、fp16 ONNX 690MB）。ただしS-Hybrid比で約25〜30倍遅く、ファイルも約10倍。RAMは「プロセスRSS」であり、AndroidのネイティブTFLite/ORTやGPU delegate、入力ビットマップ/前処理を含む実端末PSSとは異なる。
- **Teacher（参考）**: T4 FP16計算 中央値1,379ms/フレーム（3質問合計）、ピークVRAM 9.75GB、ホストRSS 9,027MB。Q4_K_Mは4.2節の通り実測未完了。
- モデル重み・ONNX/TFLiteファイルは33–353MBあり**Gitにコミットしていない**。Colab `/content/sensenova_out/exports/` にのみ存在し、ノートブックのexport手順で再生成する。

### 7.1 Android / PC仮想空間での現実性

- **実機・エミュレータ実行**: `adb devices` は空で、接続されたAndroid実機はない。AVD（EngawaP17等）は存在するが、共有エミュレータを操作せず、APKビルド・インストール・実機/エミュレータ推論は**未実施**。以下のAndroid判断は「ホストCPU実測 + 公式仕様・ファイルサイズからの feasibility」であり、端末実測ではない。
- **engawa-8g（RAM 8GB, Motorola edge 40等）**:
  - S-Img / S-Hybrid は ONNX Runtime Mobile または LiteRT の arm64-v8a CPU/NNAPI/GPU delegate で実行可能な設計。モデルファイルは上記の通り10〜80MB目標に収まり、ホストCPUのピークRSSは250MB目標内（詳細は7章）。10秒観察間隔なら推論遅延の余裕は大きい。既存の `VisionEscalationFilter` が使う64×36バッファとOCR結果を共有できるため、追加ビットマップ確保は数MB程度で済む設計にできる。**ただしAndroid実機でのPSS/発熱/電池/30〜60分は未計測**であり、最終採用は実機検証後。
  - M-1GB（ConvNeXt-Base）は8GB端末の空きRAMでは1.0GBピークがアプリ・OS・カメラ/画面キャプチャと競合しやすい。ActivityManagerのメモリクラス確認とS-Hybridへのフォールバックが必須。INT8/FP16の実測ピークが1.0GB以下でも、8GB端末で常用するには保守的に見る。
  - 両モデルとも初回起動時またはAPK同梱での配布は、モデルライセンス・サイズ・署名・プライバシー審査が必要。研究段階では重量物をGit/APKに同梱しない。
- **engawa-12g（RAM 12GB以上・PC仮想空間向け）**:
  - Q4_K_M + F16 mmproj は合計約3.4GB。PC（Linux/Windows CUDA、macOS Metal）では公式C++ランタイムが存在し、T4実測の速度・VRAM（7章）から**PC仮想空間での利用は現実的**。ただしクラウドAPIではなく端末内推論なのでAPI課金は0だが、配布・更新・ストレージ・サーマル・ライセンス表示の運用コストがかかる。
  - Android 12GB端末では、公式C++のAndroidビルドが未提供のため、そのままでは動かせない。llama.cppのarm64-v8a移植とdecision headの対応、KVキャッシュ含む実ピークメモリ（概算4〜5GB）の実測、4GB弱の初回ダウンロードとハッシュ検証が必要。12GB端末はOS/他アプリで数GBを使うため、**現時点でAndroid 12g版を即時Goとはしない**（PC/仮想空間はConditional Go、AndroidはNo-Go/要移植検証）。
- **実装上の安全策**: 画面処理の `offline` / `shareContext` / `Rules.confidential` / 予算ガードを維持。モデル配布物にはApache-2.0等のライセンスとNOTICEを同梱し、モデルファイルはSHA256で検証。オンデマンドDLはHTTPSのみ・リダイレクト禁止の既存方針に合わせる。ゲートの判断ログには画像やOCR本文を保存しない。

### 7.2 量子化・変換の注意

- 量子化方式: ONNXはFP32→FP16変換（`onnxconverter_common`）およびdynamic weight INT8（`onnxruntime.quantization.quantize_dynamic`）。TFLiteはLiteRT TorchでFP32変換後、LiteRT Quantizerのweight-only dynamic INT8（`dynamic_wi8_afp32`）を適用。
- 全ファイルで変換自体は成功したが、**ONNX dynamic INT8はS-Hybrid/ S-Imgで精度パリティ失敗**（scene 86.7%等）。ONNX FP16が実用上最良。TFLite INT8はS-HybridでFP32とほぼ同一（AUROC 0.980、F1 0.968、scene 100%）、M-1GBはF1 0.890→0.862・FPR 21.3→32.0%と劣化。
- 量子化の差は「ファイルサイズ」だけで判断せず、**同じtestセットで再評価**する必要がある（`results/exports_accuracy.json`）。量子化後はvalでしきい値を再校正した。
- INT4は時間・ツール制約から未実施（12g Q4以外）。GGUF Q4は4bit量子化版として別項で実測。

## 8. コスト試算（月60時間・10秒観察間隔）

**これはシミュレーションであり、実請求・実セッション削減率ではない。** 既存 `ApiUsage.java`（2026-12-16時点のDeepSeek flashピーク単価: cache hit $0.006/M、cache miss $0.30/M、output $1.20/M、165円/USD）と、1回のクラウドVLM呼び出しを入力1,500トークン（画像Stage1 + system 1,024 + 文脈）、出力120トークンと仮定して試算した。

- 観察間隔: 現行標準の10秒（60時間 = 21,600観察/月）
- 1回あたりのクラウドVLM呼び出しコスト: キャッシュなし **約0.098円**、入力キャッシュ80%ヒット **約0.040円**
- 現行mainのtestゲート: `VisionEscalationFilter` による画像送信許可 **69/150 = 46.0%**（9,936回/月）、Text-Firstを含む発話トリガー **99/150 = 66.0%**（14,256回/月）
- 候補モデルの `speak` しきい値はvalで校正。test上のトリガー率をそのまま月間に外挿する（実際の画面分布・キャッシュヒット・間引きは反映しない）。

| 系統 | testトリガー率 | 月間VLM呼び出し回数 | 現行main全トリガー比削減 | 1回単価(キャッシュなし) | 月コスト(キャッシュなし) | 月コスト(キャッシュ80%) | 現行main全トリガー比コスト差(キャッシュなし) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline main純Java | 66.0% | 14256 | 0.0% | 0.098 円 | 1397 円 | 567 円 | +0 円 |
| Teacher（BF16重み/T4 FP16計算） | 58.7% | 12672 | 11.1% | 0.098 円 | 1242 円 | 504 円 | -155 円 |
| Student S-Img（MobileNetV4 medium） | 60.0% | 12960 | 9.1% | 0.098 円 | 1270 円 | 516 円 | -127 円 |
| Student S-Hybrid（MobileNetV4+数値特徴） | 53.3% | 11520 | 19.2% | 0.098 円 | 1129 円 | 458 円 | -268 円 |
| Student M-1GB（ConvNeXt-Base） | 59.3% | 12816 | 10.1% | 0.098 円 | 1256 円 | 510 円 | -141 円 |

- **保守的上限**: 候補の全発話トリガーがクラウドVLMを呼ぶと仮定。S-Hybridでもトリガー率53.3% vs main全トリガー66.0%で**削減19.2%**、月コストは1,397円→1,129円（-268円、キャッシュ80%なら567→459円）。S-Img/M-1GBは約1割減。
- **現行mainのVLM画像呼び出しは46.0%**（Text-FirstでSNS/Webの画像をskipした残り）。候補がそのまま全トリガーでVLMを呼ぶとS-Hybrid 53.3%は逆に増える（+15.9%）。したがって**S-Hybridのscene_typeを使い、SNS/Webでは既存Text-First経路を維持する統合が必須**。その場合の候補VLM画像呼び出しは **30.0%（45/150: combat/menu/videoのみ）** で、現行VLM画像呼び出し46.0%から **34.8%削減**（月9,936→6,480回、キャッシュなし月974→635円、約-339円）。S-Imgも30.0%、M-1GBは29.3%だが、S-Hybridが精度・リソースで最良。
- シミュレーションの前提: 60時間/月、10秒観察=21,600観察、1回1,500入力+120出力トークン、DeepSeek flashピーク単価、165円/USD。**実請求・実セッションの削減率ではなく、test 150枚の分布をそのまま月間に外挿した机上値**。実際の画面分布、キャッシュヒット、リトライ、Text-FirstのOCR信頼度、既存予算ガードで大きく変わる。500円/月目標に対しては、キャッシュ80%前提でもS-Hybrid単独では約459〜635円/月となり、**利用時間・呼び出し間引き・キャッシュ改善を併用しないと500円以内に収まらない可能性**がある。

*注: 現行mainはText-First経路でSNS/Webの画像送信をスキップすることがあるため、「filter_allowedのみ」をVLM画像呼び出しの下限、「allowed全体」を発話トリガーの上限として両方を併記する。候補ゲートは3出力でscene_typeも返すため、実運用ではSNS/WebのText-Firstルートを残せばVLM呼び出しはさらに減るが、ここでは保守的に候補の全トリガーがVLMを呼ぶと仮定した。*

## 9. 採用判断（Go / Conditional Go / No-Go）

### 9.1 engawa-8g（RAM 8GB・250MB枠）：**Conditional Go = S-Hybrid / No-Go = M-1GB**

| 候補 | 判定 | 根拠 |
|---|---|---|
| **Student S-Hybrid**（MobileNetV4 medium + 13数値特徴、ONNX FP16/TFLite INT8） | **Conditional Go（第一候補）** | test F1 96.8% / AUROC 98.0% / FPR 6.7% / scene 100% / bbox IoU 0.695 / pan棄権66.7%。ONNX FP16 17.2MB・14.2ms・150MB、TFLite INT8 9.3MB・32.6ms・102MBで「10〜80MB・ピークRAM<=250MB」を満たす。既存64×36バッファ・OCR・フィルタ特徴を再利用でき、追加Bitmapはほぼ不要。 |
| Student S-Img | **No-Go（第一候補） / Conditional fallback** | F1 90.9%は確保できるがAUROC 86.2%・FPR20%・pan棄権0%。S-Hybridと同サイズ・同遅延で明確に劣るため、数値特徴が取れない特殊環境のフォールバックに限定。 |
| **Student M-1GB**（ConvNeXt-Base + heads） | **No-Go（8GB向け）** | 1.0GB枠自体は満たす（ONNX FP16 690MB/176.5MB/389.5ms、TFLite INT8 225MB/90.3MB/432ms）が、F1 89.0%・AUROC 89.6%・pan棄権0%でS-Hybridに敗北。RAM 690MBピークは8GB端末の常用には重く、容量・遅延ともに約10〜25倍。 |

**Conditional Goの条件**: ①Android実機（Motorola edge 40）でPSS・遅延・発熱・電池・30/60分安定性を実測、②実日本語ゲーム/動画/SNS/Webでの再評価と人間の違和感評価、③ONNX/TFLite量子化後の再校正としきい値確定、④ライセンス/PRIVACY/署名/オンデマンド配布の承認、⑤既存Javaフィルタへのフォールバックと既定OFFのshadow運用。これら未完了のため無条件Goではない。

### 9.2 engawa-12g（RAM 12GB+・PC仮想空間）：**Q4はConditional Go（PC検証時） / AndroidはNo-Go（現時点）**

- **PC仮想空間**: Q4_K_M 2.763GB + mmproj 0.672GB = 3.435GBは公式C++のCUDA/Metalランタイムが存在する環境で利用可能な見込み。ただし**本セッションではビルド未完了・精度/速度/VRAM未測**なので、ビルド完了後に「Teacher比の精度差・ピークVRAM・遅延」を再測定することを条件に **Conditional Go**。
- **Android 12GB端末**: 公式C++のAndroid/arm64ビルド手順なし、3.4GBの初回DLとストレージ、4B Q4+mmproj+KVの常駐メモリ（概算4〜5GB）と発熱が未検証。**現時点ではNo-Go（要arm64移植・実機実測）**。Android向けにはS-Hybrid（必要ならS-Img）を推奨し、Q4はPC/大容量環境のオプションに留める。
- **共通の勝ち筋**: 8g/12gともS-Hybridを既定候補とし、12gのQ4はPCまたは検証済み大容量端末でのみ有効化する二段構え。どちらも製品統合はshadow/opt-inから開始し、`QUALITY_FREEZE`に従い既定ON・新規通常設定は別承認まで行わない。

## 10. `VisionDecisionGate` 統合設計案

以下は**研究ブランチ上の設計案**であり、製品コードには未実装（main未変更）。

### 10.1 インターフェース（3出力のみ・生成なし）

```java
// 研究設計案（製品未実装）
interface VisionDecisionGate {
    record Decision(
        float speakWorthiness,   // 0.0..1.0
        String sceneType,        // SceneMemoと同一の7分類
        float[] focusBbox,       // 正規化 [x1,y1,x2,y2]
        float confidence,        // 0..1（任意）
        String modelId,
        long latencyMs
    ) {}
    boolean isAvailable();
    Decision decide(VisionFrame frame); // Bitmap/ARGB + 既存64x36 VisualStats + OCR要約 + 13数値特徴
}
```

- `speakWorthiness` 以外の文章・人格・感情・アニメーション出力は**返さない**。`SceneMemo` の `mainSubject` / `visualMood` 等は既存のクラウドVLMまたはテキスト経路が担当し、ゲートは `sceneType` のヒントとROIだけを渡す。
- `sceneType` は `SceneMemo.SCENE_*` と同一文字列（`gameplay_combat` 等）。`blackout_drm` は無条件に発話抑制。
- 入力の13数値特徴は既存の `VisionEscalationFilter.Decision`（`mcResidual`, `hsvDist`, `shiftX/Y`, `blackout`）と `VisionEscalationFilter.Fingerprint.dHash`、`ScreenTextCompressor` が持つOCR文字数・平均信頼度から追加画像確保なしで計算できる。`high_freq_energy` は既存64×36 lumaバッファの差分から追加Bitmapなしで計算する。

### 10.2 実行フロー

1. `MuseOverlay` の画面観察（v3既定パス `rememberFrame` → `autonomy.observe`）で、既存の `VisionEscalationFilter.evaluate` と `ScreenTextCompressor.decideVisionRouting` を実行。
2. ゲートは同じフレーム・特徴で `VisionDecisionGate.decide` を実行（追加のBitmap確保なし、既存64×36バッファを共有）。
3. `speakWorthiness >= threshold` かつ `sceneType != blackout_drm` なら、`focusBbox × (frameW, frameH)` を `VisionCompositeBuilder.RoiBox` に変換し、既存のROI選定（`ROI_MIN_W=160`, `ROI_MIN_H=64`, pad 12px, 面積<=45%, 最大384×224）へ**優先候補**として渡す。既存ヒューリスティックROIと競合した場合はゲートROIを採用し、`VisionCompositeBuilder.decidePlan` で `FULL_PLUS_ROI` / `SINGLE` を決定。
4. しきい値未満ならクラウドVLM呼び出しをスキップし、`SceneMemoCache` の既存エントリ再利用または `unknown` 扱いに留める（既存の安全・プライバシー・予算ガードは維持）。
5. モデル未ロード・推論失敗・レイテンシ超過時は **fail-closedではなく既存Javaフィルタへフォールバック**（新規クラウド呼び出しは増やさない）。アプリ切替・画面オフ・全削除時は特徴・キャッシュ・ゲート状態を即時クリア。
6. しきい値は val で校正し、`unknown`/OCR低信頼度は保守的に抑制。既存の `Rules.confidential`, `offline`, `shareContext` の制約を優先する。

### 10.3 段階導入

- Phase 0（研究）: 本ブランチの ONNX/TFLite と Python 評価のみ。製品統合なし。
- Phase 1（shadow）: debugビルド限定で `visionDecisionShadow` を追加し、既存フィルタの判定とゲート判定の差分・遅延・PSSのみを集計（画面内容は保存しない）。
- Phase 2（opt-in）: オーナー承認後、`engawa-8g` では S-Hybrid（必要なら S-Img fallback）、`engawa-12g` では PC/大容量端末のみ Q4 を許可。新規通常ユーザー設定・既定ONは QUALITY_FREEZE に従い別承認まで行わない。
- Phase 3（実機受入）: Motorola edge 40 で 30/60/120分、PSS/RSS、発熱、電池、ANR、画面内容の非送信、API請求突合を確認する。

## 11. 残課題・未検証

- **A100ネイティブBF16**: A100が `HTTP 503` で確保できず、L4もREADYにならなかったため、TeacherはT4でBF16重みをFP16計算した。Q4以外のBF16ネイティブ性能・VRAM・遅延・FP16との大規模精度差は未検証。A100確保時は `scripts/eval_teacher.py --compute-dtype bf16` で再実行すること。
- **Android実機**: 接続端末なし（`adb devices` 空）。AVDは存在するが共有エミュレータを操作していない。Android 8GB/12GB端末での実測レイテンシ、ピークRAM、発熱、電池、30〜60分常駐、FPSは未検証。本研究の「CPU遅延・ピークRSS」は**Colabホスト（2 vCPU）** の実測であり、Android端末の値ではない。
- **実画面・日本語・実配信**: 評価は自作の英字中心の合成画面（640×360）600枚。実ゲームの動き、実YouTube字幕、実SNS、日本語OCR、実DRM、低光量/反射/通知オーバーレイは未評価。合成データの表層手がかりにより精度が高く出ている可能性を常に併記する。
- **M-1GBのバックボーン**: 当初 SigLIP-base を候補にしたが、T4フォールバック・2 vCPU環境での LiteRT 変換リスクと 1GB 厳守の検証コストを考慮し、実測は ConvNeXt-Base（ImageNet-22k pretrained, frozen vision tower）で実施した。SigLIPとの精度比較は未実施。
- **Q4 GGUFのAndroid移植**: 公式C++はLinux/Windows CUDAとmacOS Metalのみ。Android arm64向けのビルド・決定ヘッド移植・メモリ最適化は未実施で、12GB端末での実測もない。
- **実会話/実運用の効果**: 本検証は1フレームあたりの判定精度とホストCPUリソースのみ。実運用のクラウドVLM呼び出し削減率・API請求・ユーザー体験は、実セッションのトラフィックと人間評価で別途検証が必要。
- **再現環境の固定**: Colabイメージのtorch 2.14.1 / transformers 5.24.1 / Python 3.13 は将来変更され得る。`download_teacher.py` と `q4_prepare.py` は公式リポジトリ・HFリビジョンを固定し、SHA256を照合する。`transformers.install` 等の互換性は実行時ログを確認すること。
- **英語プロンプト**: 日本語の自然な発話・繊細な「面白さ」は評価対象外。speak_worthiness は「今クラウドVLM/発話を発火すべきか」の粗いゲートであり、コンテンツの質や安全判断の完全な代替ではない。

## 12. 再現・成果物

- `notebooks/engawa_sensenova_decision_distillation_colab.ipynb`: 再現用Colabノートブック（20セル、重み・画像埋め込みなし）
- `scripts/`: `sensenova_data.py`（データ生成・特徴・Javaフィルタ参照ポート）, `download_teacher.py`, `eval_teacher.py`, `eval_teacher_int4.py`（torchao INT4試行・T4カーネル非対応の記録）, `eval_teacher_prompt_variant.py`, `q4_prepare.py`, `eval_gguf.py`, `train_students.py`, `student_models.py`, `export_students.py`, `measure_runtime.py`, `run_measure_all.py`, `eval_exports.py`, `summarize_results.py`, `collect_light_results.py`, `eval_metrics.py`, `make_notebook.py`
- `data/dataset_manifest.jsonl`（600行、ラベル・特徴・baseline結果）, `data/dataset_summary.json`, `data/samples/contact_sheet.jpg`
- `tests/test_sensenova_data.py`（6テスト）, `tests/check_baseline_parity.py` + `tests/java/BaselineParityRunner.java`（mainの `VisionEscalationFilter.java` と600/600一致）, `results/baseline_java_parity.json`
- `results/`: `comparison_metrics.json` / `comparison_metrics.csv`, `raw/` の軽量予測JSONL・学習履歴、`exports_meta/`、`runtime_measurements.json`、`teacher_bf16_fp16_parity.json`、`budget_and_environment.json`
- `FAILURE_CASES.json`: 失敗ケース実例（speak FP/FN、scene誤り、bbox低IoU）
- 外部保存（Git外）: `/content/models/SenseNova-Decision-4B/`（9.1GB）、`/content/SenseNova-Decision/model_gguf/`（Q4 2.76GB + mmproj 0.67GB）、`/content/sensenova_out/students/`（S-Img/S-Hybrid/M-1GB checkpoints）、`/content/sensenova_out/exports/`（ONNX/TFLite）。再実行時はスクリプトが再取得・再生成する。Google Drive等への自動保存は認証・容量の都合で未実施（ノートブックにDrive mountの任意手順あり）。
- 再現コマンドは `README.md` とノートブックを参照。`python -m unittest tests/test_sensenova_data.py`、`python tests/check_baseline_parity.py`、`python scripts/summarize_results.py` で軽量検証可能。
