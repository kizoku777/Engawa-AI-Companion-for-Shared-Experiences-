#!/usr/bin/env python3
"""Generate the reproducible Colab notebook (no weights or large images embedded)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks" / "engawa_sensenova_decision_distillation_colab.ipynb"


def md(s): return {"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(keepends=True)}
def code(s): return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": s.strip("\n").splitlines(keepends=True)}

cells = [
md("""
# Engawa × SenseNova-Decision-4B 画面判定ゲート蒸留（再現用 Colab ノートブック）

- ブランチ: `research/sensenova-decision-distillation`（main 未統合）
- 目的: `sensenova/SenseNova-Decision-4B`（Apache-2.0）を教師に、3 出力（`speak_worthiness` / `scene_type` / `focus_bbox`）の小型判定器を蒸留し、RAM 250MB 枠（S-Img/S-Hybrid）と 1.0GB 枠（M-1GB）、4B Q4 を比較する。
- **有料 API は使いません。** 会話文生成・人格・感情・アニメーションは扱いません。モデル重み・生成画像・ONNX/TFLite バイナリはノートブックに埋め込まず、`/content`（必要なら Drive）にのみ保存します。
- **GPU 予算:** 実行前に `colab usage` で残高確認。予備 30 CU を残す。A100 優先、確保できなければ L4 → T4。実行後は必ず `colab stop`。
- 本ノートブックは 2 vCPU / T4 でも動くよう、T4 では BF16 チェックポイントを FP16 計算にキャストする（A100 では BF16 のまま）。レポートの実測は T4 フォールバックで取得した。
"""),
code("""
# 1) 環境確認（GPU / RAM / ディスク）
import json, os, platform, shutil, subprocess, sys
print("python", sys.version)
print("gpu", subprocess.run("nvidia-smi --query-gpu=name,memory.total,compute_cap --format=csv,noheader", shell=True, capture_output=True, text=True).stdout.strip())
print("mem", [l for l in open("/proc/meminfo") if l.startswith(("MemTotal", "MemAvailable"))])
print("disk", shutil.disk_usage("/content"))
# 実行前にローカル CLI 側で: colab usage / colab sessions を確認し、予備30CU以上を残すこと。
"""),
md("""
## 1. 公式コードと重み（pinned revisions）

- 公式リポジトリ: `OpenSenseNova/SenseNova-Decision` @ `757d60d89cd1759679ca64eee1ab281520644e58`
- 重み: `sensenova/SenseNova-Decision-4B` @ `b90dab0b176188260a3fba91e0b3af99b8fb0503`（Apache-2.0、SHA256照合）
- 4bit候補: `sensenova/SenseNova-Decision-4B-GGUF-Q4` @ `017e641316c3999ecac2ffcd88f678a0280994ce`（Q4_K_M 2.763GB + F16 mmproj 0.672GB）
- 9.1GB / 3.4GB の重みは Git にコミットせず、Colab の `/content/models` 等に置く。必要なら `google.colab.drive.mount('/content/drive')` で外部保存する。
"""),
code("""
# 2) リポジトリの scripts を /content/scripts に置く（このノートブックが branch 内にある場合）
from pathlib import Path
import subprocess, sys
REPO = Path.cwd().resolve()
while not (REPO / "research" / "sensenova-decision-distillation" / "scripts").exists() and REPO != REPO.parent:
    REPO = REPO.parent
SRC = REPO / "research" / "sensenova-decision-distillation" / "scripts"
if not (Path("/content/scripts") / "sensenova_data.py").exists():
    Path("/content/scripts").mkdir(exist_ok=True)
    subprocess.run(["cp", "-r", str(SRC) + "/.", "/content/scripts/"], check=True)
sys.path.insert(0, "/content/scripts")
print("scripts ready", len(list(Path("/content/scripts").glob("*.py"))))
"""),
code("""
# 3) データ生成（600枚、ソース単位 train/val/test 分割、画像は /content のみ）
subprocess.run([sys.executable, "/content/scripts/sensenova_data.py", "--out", "/content/sensenova_data"], check=True)
print(Path("/content/sensenova_data/dataset_summary.json").read_text(encoding="utf-8")[:1200])
"""),
md("""
## 2. Teacher（SenseNova-Decision-4B）の単一パス判定

公式 `sensenova_decision.load_model` を使い、生成を伴わない 3 質問（Score 10段階 → `speak_worthiness`、Choice 7分類 → `scene_type`、Box → `focus_bbox` xyxy）を送る。A100 では BF16、T4 では FP16 計算にキャスト（T4 は BF16 ネイティブ非対応のため）。
"""),
code("""
# 4) 公式リポジトリ取得 + safetensors 重み取得（pinned, SHA256照合）
subprocess.run([sys.executable, "/content/scripts/download_teacher.py"], check=True)
"""),
code("""
# 5) Teacher 推論（全 600 フレーム: val/test/train。途中再開可能）
subprocess.run([sys.executable, "/content/scripts/eval_teacher.py", "--data", "/content/sensenova_data",
                "--out", "/content/sensenova_out/teacher_predictions.jsonl", "--splits", "val,test,train",
                "--compute-dtype", "auto"], check=True)
"""),
md("""
## 3. 4B Q4_K_M（12GB候補）の取得・ビルド・評価

公式 GGUF には Q4_K_M と F16 mmproj が必要。公式 C++ は CUDA 前提で、評価ハーネスでは `--worker` に mmproj を渡すための 1箇所だけの引数パッチを当てる（推論演算は不変）。初回ビルドは CPU 2コアでは時間がかかる。
"""),
code("""
# 6) Q4_K_M + mmproj ダウンロード・SHA256照合・T4(sm75)向けビルド（任意）
subprocess.run([sys.executable, "/content/scripts/q4_prepare.py"], check=True)
"""),
code("""
# 7) Q4 評価（val/test; 生成なしの3質問）
subprocess.run([sys.executable, "/content/scripts/eval_gguf.py", "--data", "/content/sensenova_data",
                "--out", "/content/sensenova_out/q4_predictions.jsonl", "--splits", "val,test"], check=True)
"""),
md("""
## 4. Student 蒸留（S-Img / S-Hybrid / M-1GB）

- S-Img: MobileNetV4 + 3 heads（画像のみ）
- S-Hybrid: MobileNetV4 + 数値特徴 13 次元（main の VisionEscalationFilter / ScreenTextCompressor 相当: 動き補償残差、HSV距離、dHash距離、OCR文字数/信頼度、黒画面、高周波エネルギー、シフト等）。訓練時のみ、単一フレーム教師の pan/scroll 弱点を数値特徴で補正するフィルタを適用（テストラベルは不使用）。
- M-1GB: ConvNeXt-Base（ImageNet-22k pretrained, frozen vision tower）+ 蒸留 heads。特徴標準化をモデル内に焼き込む。ONNX と LiteRT の両方へ安定して変換できる CNN バックボーンを採用（SigLIP は候補として調査したが、T4フォールバックと LiteRT 変換リスクを考慮して ConvNeXt-Base を実測に採用）。
"""),
code("""
# 8) Student 学習（GPU T4 で各数分 + M-1GB の ConvNeXt-Base 特徴抽出）
for mode, extra in [("s_img", []), ("s_hybrid", ["--filter-pan"]), ("m_1gb", [])]:
    subprocess.run([sys.executable, "/content/scripts/train_students.py", "--mode", mode,
                    "--data", "/content/sensenova_data", "--teacher", "/content/sensenova_out/teacher_predictions.jsonl",
                    "--out", "/content/sensenova_out/students", *extra], check=True)
"""),
md("""
## 5. ONNX / LiteRT(TFLite) エクスポートと CPU 実測

- ONNX: FP32 / FP16 / dynamic INT8
- LiteRT: FP32 / dynamic weight INT8（`litert-torch` + `litert-quantizer`）
- 実測は別プロセスで、`measure_runtime.py` が CPU 推論 P50/P95/P99 とプロセスピーク RSS（`ru_maxrss`/`VmHWM`）を記録する。**Android 実機での値ではない**。
"""),
code("""
# 9) エクスポート用依存（初回のみ）
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "onnxconverter-common", "litert-torch"], check=True)
"""),
code("""
# 10) ONNX / TFLite エクスポート（S-Img / S-Hybrid / M-1GB）
for name in ["s_img", "s_hybrid", "m_1gb"]:
    subprocess.run([sys.executable, "/content/scripts/export_students.py",
                    "--ckpt", f"/content/sensenova_out/students/{name}.pt",
                    "--name", name, "--out", "/content/sensenova_out/exports"], check=True)
"""),
code("""
# 11) CPU 実測（各モデルの ONNX INT8/FP16 と TFLite INT8/FP32 を代表入力で計測）
import glob, json
runtime = []
for name in ["s_img", "s_hybrid", "m_1gb"]:
    img_npy = f"/content/sensenova_out/exports/{name}_sample_image.npy"
    num_npy = f"/content/sensenova_out/exports/{name}_sample_numeric.npy"
    numeric = name == "s_hybrid"
    for backend, suffixes in [("onnx", ["int8.onnx", "fp16.onnx", "fp32.onnx"]), ("tflite", ["int8.tflite", "fp32.tflite"])]:
        for suffix in suffixes:
            model = f"/content/sensenova_out/exports/{name}_{suffix}"
            if not Path(model).exists():
                continue
            cmd = [sys.executable, "/content/scripts/measure_runtime.py", "--backend", backend, "--model", model,
                   "--image", img_npy, "--runs", "30", "--warmup", "5", "--threads", "2"]
            if numeric: cmd += ["--numeric", num_npy]
            r = subprocess.run(cmd, capture_output=True, text=True, check=True)
            runtime.append(json.loads(r.stdout.strip().splitlines()[-1]))
Path("/content/sensenova_out/runtime_measurements.json").write_text(json.dumps(runtime, ensure_ascii=False, indent=2), encoding="utf-8")
print("runtime rows", len(runtime))
"""),
md("""
## 6. 結果集計・失敗ケース・終了

`summarize_results.py` は同一 test 150 枚で、Baseline / Teacher / Q4 / S-Img / S-Hybrid / M-1GB の AUROC・F1・Scene Accuracy/Macro-F1・IoU/包含ヒット・負例棄権率・Teacher一致率・60h/月コスト試算を揃える。終了後は必ずセッションを停止する。
"""),
code("""
# 12) 集計
subprocess.run([sys.executable, "/content/scripts/summarize_results.py", "--raw", "/content/sensenova_out", "--out", "/content/sensenova_out/summary"], check=True)
print("Done. Colab CLI 側で `colab stop -s <session>` と `colab sessions` を確認してください。")
"""),
md("""
### 既知の限界（必ずレポートに併記）

- 合成画面 600 枚（10カテゴリ、ソース分割）であり、実ゲーム/実動画/日本語 OCR/実 SNS ではない。
- Teacher は単一フレーム入力なので、パン/スクロールなどの時間的負例は原理的に弱点。S-Hybrid の数値特徴で補う設計を検証する。
- T4 では BF16 ネイティブ非対応のため FP16 計算。A100 が確保できた場合は `--compute-dtype bf16` で再実行する。
- Android 実機（RAM 8GB/12GB）のレイテンシ・RAM・発熱・電池・長時間安定性は未計測。Google Drive 等への重み保存は認証・容量の都合で未実施（再現スクリプトで再取得可能）。
"""),
]

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                  "language_info": {"name": "python", "version": "3.13"},
                                  "colab": {"provenance": [], "gpuType": "A100"}} , "nbformat": 4, "nbformat_minor": 5}
NB.parent.mkdir(parents=True, exist_ok=True)
NB.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("wrote", NB)
