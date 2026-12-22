#!/usr/bin/env python3
"""Generates the reproducible Colab notebook JSON (no outputs, no artwork)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "notebooks" / "engawa_psd_emotion_policy_colab.ipynb"
OUT.parent.mkdir(parents=True, exist_ok=True)

def md(src):
    return {"cell_type": "markdown", "metadata": {}, "source": src.splitlines(keepends=True)}

def code(src):
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": src.splitlines(keepends=True)}

cells = [
    md("""# Engawa PSD感情表出・会話整合性・非言語判断 GPU研究（再現用Colabノートブック）

このノートブックは `research/gpu-emotional-expression-policy` の研究を再現するための手順です。

- GPU: T4 16GB を想定（L4/A100が利用可能ならそちらを優先。T4では4bit量子化・batch 2〜8で実行）。
- 有料API・追加課金・外部GPU購入は使用しない。Colab GPUのCU上限は研究全体で30CU（pilot 3 / 教師データ 12 / 学習 10 / 独立評価 5 の内訳）。
- 出力は既存18プリセットと既存18モーションのみ。画像生成・描画品質・Live2D・PSDアニメーション変更は行わない。
- 実ユーザーの非公開会話・個人情報は入力しない。すべて新規作成の合成日本語シナリオと手書きOOD評価シナリオ。
- 実機評価・人間評価はこのノートブックでは実施できない（未実施として明記する）。
"""),
    md("""## 1. リポジトリと依存関係

Colabでこのブランチを取得します。既にローカルでclone済みなら `REPO_DIR` を変更してください。`bitsandbytes` は4bit量子化、`protobuf>=7` はSarashinaトークナイザ用です。
"""),
    code("""!nvidia-smi
!pip -q install -U "transformers>=4.45" accelerate bitsandbytes sentencepiece "protobuf>=7" scikit-learn
import torch, transformers, os
print("torch", torch.__version__, "cuda", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU")
print("transformers", transformers.__version__)
# git clone if needed:
# !git clone -b research/gpu-emotional-expression-policy https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-.git /content/engawa
# %cd /content/engawa
REPO_DIR = "/content/engawa"  # change to your cloned repo path
%cd $REPO_DIR
!git rev-parse --abbrev-ref HEAD && git log --oneline -1
"""),
    md("""## 2. データセット再生成（6,025場面 = 生成5,825 + 手書きOOD 200）

- train 4,200 / dev 707 / test_id 707 / test_ood_extra 211 / test_ood（手書きOOD著者正解）200
- `family_id` / `sequence_id` は分割をまたがない。教師入力からは全ラベルを除去する。
"""),
    code("""%cd $REPO_DIR/research/gpu-emotional-expression-policy
!python scripts/build_dataset.py
!python scripts/build_gold_eval.py
!python scripts/prepare_splits.py
"""),
    md("""## 3. 教師モデル（オープンウェイト、4bit NF4）

候補:
1. Qwen/Qwen2.5-7B-Instruct (Apache-2.0)
2. tokyotech-llm/Llama-3.1-Swallow-8B-Instruct-v0.3 (Llama 3.1 community license)
3. sbintuitions/sarashina2.2-3b-instruct-v0.1 (MIT) — 品質・JSON遵守の確認用（pilot部分評価）

pilot 420場面（train 300 / dev 60 / test_id 60）を教師比較に使います。T4では `--batch-size 4` が実測で安全でした。
"""),
    code("""# Upload the label-free teacher inputs (or generate them in the same session from section 2)
!python scripts/run_teachers_colab.py \\
  --input data/teacher_inputs_pilot.jsonl \\
  --output results/teacher_outputs_pilot.jsonl \\
  --meta results/teacher_run_meta_pilot.jsonl \\
  --models qwen2.5-7b-instruct,swallow-8b,sarashina-3b \\
  --batch-size 4 --max-new-tokens 300
# Gold OOD 200場面の教師判断（Method G の独立評価用）
!python scripts/run_teachers_colab.py \\
  --input data/teacher_inputs_gold.jsonl \\
  --output results/teacher_outputs_gold.jsonl \\
  --meta results/teacher_run_meta_gold.jsonl \\
  --models qwen2.5-7b-instruct,swallow-8b \\
  --batch-size 4 --max-new-tokens 300
"""),
    md("""## 4. 教師品質・コンセンサスラベル

単一教師を正解にしません。JSON遵守率・既存プリセット外出力率・教師間一致・ルール/弱ラベルとの一致・失敗例を保存し、基準を満たした教師だけをコンセンサスに使います。
"""),
    code("""!python scripts/build_teacher_labels.py
"""),
    md("""## 5. 小型モデル学習（GPU）

- Method C: int8量子化 MLP（100KB / 1MB / 5MB / 10MB）
- Method B: HistGradientBoosting + char TF-IDF（100KB / 1MB 設定、実サイズはmeta参照）
- Method D: EmbeddingBag + GRU（100KB / 1MB / 5MB / 10MB）
- Method E: `bluolightning/bert-tiny-japanese-char` (Apache-2.0) をfine-tune（int8約5MB / fp16約9MB）

教師ラベルがある行は教師コンセンサス、無い行は弱いテンプレートラベルを低重みで使う `teacher_mix` を主設定とします。
"""),
    code("""%cd $REPO_DIR/research/gpu-emotional-expression-policy
# C (MLP) + B (GBDT)
!python scripts/train_mlp_gbdt_colab.py \\
  --data data/scenarios_all.jsonl --teacher-labels data/teacher_consensus.jsonl \\
  --out-root /content/models_out --regimes teacher_mix,weak_all \\
  --mlp-configs 100kb,1mb,5mb,10mb --gbdt-configs 100kb,1mb \\
  --epochs 10 --batch-size 128 --teacher-weight 3.0 --weak-weight 0.5
# D (GRU)
!python scripts/train_gru_colab.py \\
  --data data/scenarios_all.jsonl --teacher-labels data/teacher_consensus.jsonl \\
  --out-root /content/models_out --regimes teacher_mix \\
  --configs 100kb,1mb,5mb,10mb --epochs 8 --batch-size 64
# E (tiny Japanese encoder)
!python scripts/train_bert_colab.py \\
  --data data/scenarios_all.jsonl --teacher-labels data/teacher_consensus.jsonl \\
  --out-dir /content/models_out/teacher_mix/bert_tiny_ja --regime teacher_mix --epochs 4
"""),
    md("""## 6. ローカル評価（A–G、ハイブリッドF、失敗事例、アブレーション）

Colabから `models_out` と教師出力をダウンロードし、リポジトリの `models/` / `results/` に配置して実行します。評価は手書きOOD 200場面（`test_ood`）を主指標とし、`test_ood_extra` / `test_id` / `dev` を補助指標とします。
"""),
    code("""# Example artifact collection on Colab (download to local repo afterward)
!cd /content && tar -czf models_out.tar.gz models_out
# Then locally:
#   tar -xzf models_out.tar.gz -C research/gpu-emotional-expression-policy/models
#   python scripts/evaluate_all.py --models-dir models --g-teacher qwen2.5-7b-instruct
#   python scripts/verify_java_parity.py models/teacher_mix/mlp_100kb
"""),
    md("""## 7. 既知の限界（研究としての誠実さ）

- 独立評価の `test_ood` 200場面は著者が作成した**参照ラベル**であり、人間被験者による主観評価ではない。`test_id`/`test_ood_extra` は合成テンプレート由来の弱ラベルで、未知の実会話への一般化を保証しない。
- 教師モデルの判断は正解ではなく、教師間不一致・失敗例を保存している。Method Gの数値も著者参照ラベルとの比較である。
- 実機（Android端末）での推論時間・メモリ・発熱・バッテリーは未計測。JVMホストでのみ検証している。
- 生成データは日本語テンプレートと人手作成シナリオであり、実ユーザー分布を代表しない。
- 17B/22B級の大型教師や音声・視覚入力は今回のGPU予算・T4 16GB制約では扱っていない。
"""),
]

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python", "version": "3.x"}}, "nbformat": 4, "nbformat_minor": 5}
OUT.write_text(json.dumps(nb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote", OUT, "cells", len(cells))
