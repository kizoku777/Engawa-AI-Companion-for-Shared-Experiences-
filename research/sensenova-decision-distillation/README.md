# SenseNova-Decision-4B × Engawa 画面判定ゲート 蒸留研究

- ブランチ: `research/sensenova-decision-distillation`（`origin/main` `90617224` から分岐、**main 未統合**）
- 目的: 画面処理 API コスト最適化の次フェーズとして、`sensenova/SenseNova-Decision-4B`（Apache-2.0）を教師にした 3 出力（`speak_worthiness` / `scene_type` / `focus_bbox`）のオンデバイス判定器を、RAM 250MB 枠と 1.0GB 枠で蒸留・比較する事前検証。
- 製品コード・文章生成・ペルソナ・感情制御・アニメーション・既定 ON フラグは未変更。有料クラウド API は未使用。
- モデル重み・生成画像・ONNX/TFLite バイナリは **Git にコミットしない**。Colab 上で再生成・再学習・再エクスポートする手順を本 README とノートブックに記載する。

## 成果物

| ファイル | 内容 |
|---|---|
| `DISTILLATION_COMPARISON_REPORT.md` | 5 系統の定量比較、失敗例、Go/Conditional Go/No-Go、VisionDecisionGate 設計案 |
| `notebooks/engawa_sensenova_decision_distillation_colab.ipynb` | 再現用 Colab ノートブック |
| `scripts/sensenova_data.py` | 決定論的合成画面 600 枚（10 カテゴリ × 20 ソース × 3 フレーム、ソース単位分割）生成、数値特徴、現行 Java フィルタ参照ポート |
| `scripts/eval_teacher.py` | BF16 Teacher の 3  decision head 推論（Score/Choice/Box、テキスト生成なし） |
| `scripts/eval_gguf.py` / `scripts/q4_prepare.py` | 公式 Q4_K_M GGUF + F16 mmproj の取得・ビルド・評価 |
| `scripts/train_students.py` | S-Img / S-Hybrid / M-1GB の蒸留学習 |
| `scripts/export_students.py` | ONNX（FP32/FP16/INT8）と LiteRT/TFLite（FP32/INT8）エクスポート |
| `scripts/eval_exports.py` / `scripts/run_measure_all.py` | エクスポート各variantのval/test再評価、別プロセスでのCPU遅延・ピークRAM計測 |
| `scripts/measure_runtime.py` | CPU 推論遅延・プロセスピーク RAM 計測 |
| `scripts/eval_metrics.py` | AUROC/F1/Accuracy/Macro-F1/IoU/包含ヒット率 |
| `data/dataset_manifest.jsonl` | 600 サンプルのラベル・特徴・分割（画像本体は含まない） |
| `data/samples/contact_sheet.jpg` | 10 カテゴリ代表サンプルのコンタクトシート |
| `results/` | 計測結果 JSON/CSV、学習曲線、失敗ケース、比較表、CU/実行記録（軽量のみ） |

## データ分割・リーク防止

- 10 細分類（陽性 5: `gameplay_combat` / `gameplay_menu` / `video_dialogue` / `sns_feed` / `web_article`、陰性 5: `static_idle` / `pan_scroll` / `flashing_ui_loop` / `blackout_drm` / `blurry_unreadable`）。
- 各 20 ソースセッション × 3 フレーム = 600 サンプル。
- ソース番号 0–11 = train（360）、12–14 = val（90）、15–19 = test（150）。**同一ソース/セッションは 1 分割にのみ所属**。
- 画像はスクリプトのシードから決定論的に再生成（外部画像・実ユーザー画面・A6 データ等は不使用）。
- test のラベルは生成規則による明確な基準ラベル。Teacher の自己採点ではない。
- Teacher は単一フレーム入力のため、時間的負例（パン/スクロール、静止、ループ）は構造的に弱点になり得る。これは S-Hybrid の数値特徴の必要性を測るための意図的な設計であり、結果に明記する。

## Colab での再現手順（T4 実測時）

> 実行前に `colab usage` で CU 残高を確認し、予備 30 CU 以上を残す。A100 優先、確保できない場合は L4 → T4。終了後に `colab stop` と `colab sessions` で停止確認。本セッションでは A100/L4 が確保できず T4 を使用した。

```bash
# 1) データ生成（画像は /content のみ。Git には manifest と contact sheet だけ）
python /content/scripts/sensenova_data.py --out /content/sensenova_data

# 2) Teacher BF16（公式 repo + safetensors）
python /content/scripts/download_teacher.py
python /content/scripts/eval_teacher.py --data /content/sensenova_data \
  --out /content/sensenova_out/teacher_predictions.jsonl --splits val,test,train

# 3) Q4_K_M GGUF + F16 mmproj（任意。ビルドには nvcc / cmake が必要）
python /content/scripts/q4_prepare.py
python /content/scripts/eval_gguf.py --data /content/sensenova_data \
  --out /content/sensenova_out/q4_predictions.jsonl --splits val,test

# 4) Student 蒸留（S-Hybrid は pan/scroll フィルタ補正あり）
python /content/scripts/train_students.py --mode s_img    --out /content/sensenova_out/students
python /content/scripts/train_students.py --mode s_hybrid --filter-pan --out /content/sensenova_out/students
python /content/scripts/train_students.py --mode m_1gb    --out /content/sensenova_out/students

# 5) ONNX / LiteRT エクスポート
python /content/scripts/export_students.py --ckpt /content/sensenova_out/students/s_img.pt --name s_img
python /content/scripts/export_students.py --ckpt /content/sensenova_out/students/s_hybrid.pt --name s_hybrid
python /content/scripts/export_students.py --ckpt /content/sensenova_out/students/m_1gb.pt --name m_1gb

# 6) CPU 遅延・ピーク RAM 計測（ONNX/TFLite は別プロセスで各 30 回）
python /content/scripts/measure_runtime.py --backend onnx --model ... --image ... --numeric ...
```

## 実測とシミュレーションの区分

- 実測: Colab GPU 推論、Teacher/Student の test 予測、CPU 推論遅延、プロセスピーク RSS、モデルファイルサイズ。
- シミュレーション: 月 60 時間利用時のクラウド VLM 呼び出し削減・課金差（既存の実測単価/回帰に基づく計算、実請求ではない）。
- 未検証: Android 実機（RAM 8GB/12GB）での ONNX/LiteRT/GGUF 実行、発熱・電池・長時間安定性、実画面/日本語 OCR/実ゲームでの精度、人間評価。これらは採用判断で明示する。

## 実測結果（概要・詳細はレポート）

- 実行GPU: A100は `HTTP 503` で確保できず、L4もREADYにならず、**T4 15GiB** を2セッション取得（2 vCPU / 12GiB host RAM）。Colab残高は開始218.85 CU → 終了215.24 CU（**3.61 CU消費**、予備30 CU以上維持、全セッション停止）。有料API 0回/$0。
- Teacher（BF16チェックポイントをT4でFP16計算）: 600フレームを3 decision headsで推論、中央値1.379秒/フレーム、VRAMピーク9.75GB。test 150枚で speak AUROC 0.889 / F1 0.883、scene 100%、bbox IoU 0.719。弱点は `pan_scroll` 全15枚の誤発火と `gameplay_menu` 3枚の棄権。
- S-Hybrid（MobileNetV4 medium + 13数値特徴、ONNX FP16 17.2MB / TFLite INT8 9.3MB）: test AUROC **0.980** / F1 **0.968** / FPR **6.7%** / scene 100% / bbox IoU 0.695、pan_scroll弃権 **66.7%**。ONNX FP16 P50 **14.2ms**・ピークRAM **150MB**、TFLite INT8 P50 **32.6ms**・ピークRAM **102MB**（ColabホストCPU、Android実機ではない）。
- S-Img（8.60M params）: F1 0.909 / FPR 20.0% / pan弃権0%。M-1GB（ConvNeXt-Base 約89M、ONNX FP16 176.5MB）: F1 0.890 / AUROC 0.896、P50 389.5ms / ピークRAM 690MB（TFLite INT8 90.3MB・432ms・225MB）で、S-Hybridより低精度・高リソース。
- Q4_K_M GGUF + mmproj（合計3.435GB）はDL・SHA256照合済みだが、公式C++のT4向けCUDAビルドがセッション内に完了せず**Q4推論は未測**。torchao INT4はT4でカーネル非対応。詳細はレポート4.2。Android実機・APKビルドは未検証。

## ライセンス・注意

- 公式 `sensenova/SenseNova-Decision-4B` は Apache-2.0（`LICENSE` 確認済み）、バックボーン Qwen3.5-4B（Apache-2.0）。Pythonパッケージ `sensenova-decision` はリポジトリの Apache-2.0 `LICENSE` を確認。GGUF は公式 `SenseNova-Decision-4B-GGUF-Q4`（`Q4_K_M` 2,762,724,576 bytes + `mmproj` 672,423,328 bytes）を pinned revision で取得し SHA256 を確認済み。
- timm の MobileNetV4 / ConvNeXt 事前学習重み（`mobilenetv4_conv_medium.e500_r224_in1k`, `convnext_base.fb_in22k_ft_in1k`）は各モデルカード・timmのライセンス条件に従う。研究用にColab外へ再配布していない。
- 研究データは本リポジトリのスクリプトが生成する合成画面のみ。第三者画像・実ユーザー画面・DeepSeek/A6データは含まない。
- 公式 repo の `--worker` は mmproj パスを CLI 引数で渡せないため、評価ハーネスでは `MODEL MMPROJ --worker` を受けられるように 1 箇所だけローカルパッチを当てる（モデル演算・重みは不変）。このパッチは `scripts/q4_prepare.py` に明記。
- 本番の `VisionDecisionGate` は発話文・人格・感情・アニメーションを生成しない。3 出力のみを返し、既存の `VisionCompositeBuilder` ROI と `SceneMemo` 7 分類へ接続する想定。
