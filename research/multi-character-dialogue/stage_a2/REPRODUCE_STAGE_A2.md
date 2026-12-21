# REPRODUCE — Stage A2

- 作業ディレクトリ: `research/multi-character-dialogue/stage_a2/`
- すべての Python スクリプトは `stage_a2/scripts/`、出力は `stage_a2/{data,results,models,logs,teacher,videos,reports}`。
- Stage A の成果物 (`data/pilot`, Stage A ルート文書, `src/mcd`, Android Stage A クラス) は変更しない。
- 有料 API は一切呼ばない。GPU は Colab の許可枠のみ、`colab --auth adc` を使用。

## 0. 環境
```powershell
# ローカル: Windows + Python 3.15, torch 2.16.0+cpu, transformers, sklearn, scipy, onnx, sentence-transformers (pip), distilabel/trl
# GPU: Colab L4 22.03GB (torch 2.14.1+cu130, transformers 5.24.1, bitsandbytes 4bit nf4)
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc sessions
```
- Qwen3-8B 4bit、Qwen2.5-14B-Instruct 4bit は初回のみ HF からダウンロード。モデル重みは Git に含めない。
- ローカル HF キャッシュ: `cl-nagoya/ruri-v3-30m`, `intfloat/multilingual-e5-small`, `hotchpotch/japanese-reranker-cross-encoder-small-v1`, `StyleDistance/mstyledistance`。

## 1. A2-0 監査
```powershell
cd research/multi-character-dialogue
python -X utf8 stage_a2\scripts\a2_audit_stage_a.py
# -> stage_a2/results/stage_a_audit.json, A2_0_AUDIT_REPORT.md
```

## 2. A2-1 教師比較（Colab L4）
- `scripts/teacher_pilot.py` を Colab へ upload し、pilot 実行（Qwen2.5-7B 4bit/bf16、Qwen3-8B 4bit b6/b24、Qwen2.5-14B 4bit b16）。
- 結果は `stage_a2/teacher/pilot_*/pilot_summary.json`, `samples.jsonl`。
- 選定: **Qwen3-8B 4bit**。詳細 `A2_1_TEACHER_SELECTION.md`。

## 3. A2-2 大規模生成 / データセット化
```bash
# Colab (GPU), resumable: 既存 id をスキップし JSONL に追記
colab --auth adc upload -s <session> stage_a2/scripts/generate_dialogues.py /content/generate_dialogues.py
python /content/generate_dialogues.py --model Qwen/Qwen3-8B --out /content/gen_data.jsonl \
  --n 10000 --start 0 --batch-size 48 --max-new-tokens 190 --load-4bit --max-seconds 7200
# metrics: /content/gen_data.metrics.jsonl, state: /content/gen_data.state.json
```
- 追加データ（unseen人物/ゲーム、DialogLab用ターン制御、no-personaベースライン、replan教師ラベル）:
  `scripts/generate_extras.py`（`--unseen-n 360 --turns-n 96 --nopersona-n 32`）と `scripts/generate_replan_labels.py --seeds-per-genre 8`。
- ローカルで検証・重複除去・グループ分割:
```powershell
python -X utf8 stage_a2\scripts\prepare_dataset.py --input stage_a2\data\teacher_gen.jsonl --out-dir stage_a2\data\a2_dataset
# -> train/dev/test.jsonl, parse_failures.jsonl, stats.json
```

## 4. A2-3 品質モデル / 独立Judge / 人間評価シート
```powershell
python -X utf8 stage_a2\scripts\quality_models.py --data-dir stage_a2\data\a2_dataset --out stage_a2\results\quality_full --evaluate-test
python -X utf8 stage_a2\scripts\quality_dense_student.py --data-dir stage_a2\data\a2_dataset --out stage_a2\models\a2_quality --evaluate-test
python -X utf8 stage_a2\scripts\make_human_eval.py --data-dir stage_a2\data\a2_dataset --out stage_a2\human_eval --n 40
```
- 独立 Judge（Colab L4、Qwen2.5-14B-Instruct 4bit）:
```bash
# a2_dataset の train/dev を /content/a2_dataset へ upload 後
python /content/teacher_judge.py --data-dir /content/a2_dataset --out /content/judge_scores.jsonl \
  --model Qwen/Qwen2.5-14B-Instruct --train-n 120 --dev-n 60 --batch-size 16 --load-4bit
```
- テストセットは `--evaluate-test` を付けた最終実行でのみ1回評価。反復中は dev のみ。

## 5. A2-4 関係性・記憶（Sotopia 適応）/ A2-6 再蒸留
```powershell
python -X utf8 stage_a2\scripts\redistill_a2.py --data-dir stage_a2\data\a2_dataset --out stage_a2\models\a2_redistill \
  --replan-labels stage_a2\data\gen_replan_labels.jsonl --unseen stage_a2\data\gen_unseen.jsonl --evaluate-test --tasks turn,memory,social,replan
python -X utf8 stage_a2\scripts\sotopia_experiment.py --data-dir stage_a2\data\a2_dataset --out stage_a2\results\sotopia
python -X utf8 stage_a2\scripts\auto_iterate.py --data-dir stage_a2\data\a2_dataset --out stage_a2\results\auto_iterate --max-cycles 3
```
- ONNX は `redistill_a2.py` / `quality_dense_student.py` が ONNX ReferenceEvaluator で検証して出力。大容量重みは Git に含めない。

## 6. TalkMatrix / DialogLab / Distilabel（OSS-first 再現）
```powershell
# 上流リポジトリを固定コミットで取得（作業用一時ディレクトリ）
git clone --depth 1 https://github.com/CyberAgentAILab/TalkMatrix.git <tmp>/TalkMatrix
git clone --depth 1 https://github.com/ecruhue/DialogLab.git <tmp>/DialogLab
git clone --depth 1 https://github.com/sotopia-lab/sotopia.git <tmp>/sotopia
git clone --depth 1 https://github.com/sotopia-lab/sotopia-pi.git <tmp>/sotopia-pi
# TalkMatrix (MIT) objective を import。デフォルト sarashina 埋め込みはライセンス未記載のため ruri + StyleDistance を使用
python -X utf8 stage_a2\scripts\talkmatrix_repro.py --data-dir stage_a2\data\a2_dataset --talkmatrix-dir <tmp>\TalkMatrix --out stage_a2\results\talkmatrix
# DialogLab (MIT) 監査 + ローカル適応実験
python -X utf8 stage_a2\scripts\dialoglab_experiment.py --turns stage_a2\data\gen_turntaking.jsonl --out stage_a2\results\dialoglab
# Distilabel (Apache-2.0) 上流 Pipeline 実行
python -X utf8 stage_a2\scripts\distilabel_filter_pipeline.py --input stage_a2\data\a2_dataset\train.jsonl --out stage_a2\results\distilabel_filter.json
```

## 7. A2-5 動的ゲーム実況（Colab L4）
```bash
# 自作レンダリング環境の単体確認（ローカルCPU）
python stage_a2/scripts/game_env.py stage_a2/videos/frames
# 加速仮想 10h（6ジャンル×5方式×20分=600分、固定seed、加速シミュレーションと明記）
python /content/commentary_engine.py --mode virtual --out /content/commentary_virtual.jsonl \
  --model Qwen/Qwen3-8B --virtual-minutes 20 --event-interval 12 --batch-size 32
# 実時間 30分連続（壁時計、1イベントごとに教師呼び出し）
python /content/commentary_engine.py --mode realtime --out /content/commentary_realtime.jsonl \
  --model Qwen/Qwen3-8B --genres action --schemes sequential --condition ideal_event --realtime-minutes 30 --event-interval 8
# レンダリング画面知覚条件（HUD OCR + 画素変化）の比較実行
python /content/commentary_engine.py --mode virtual --out /content/commentary_rendered.jsonl \
  --model Qwen/Qwen3-8B --genres action,strategy,exploration,puzzle,narrative,unpredictable --schemes sequential \
  --condition rendered_screen --virtual-minutes 20 --event-interval 12 --batch-size 32
```
- 動画生成は `game_env.write_episode_video()` を使用（旧 Stage A テンプレート比較 → `stage_a2/videos/`）。

## 8. A2-7 自動反復 / A2-8 Android
- `auto_iterate.py`（上記）: train→dev失敗抽出→dev_iterの失敗/不確実例を hard example として追加→再学習→fresh_dev 比較→飽和停止。test 非使用。
- Android: `scripts/generate_android_quality_student.py` で係数から `DialogueQualityStudent.java` を生成し、debug限定・既定OFFの `dev.engawa.dialogue` へ統合。JVM回帰テスト実行。実機・電力・実レイテンシは未計測。

## 9. 記録・台帳・チェックサム
- `stage_a2/logs/cu_usage_log.jsonl`: Colab usage の実測チェックポイント。
- `stage_a2/scripts/build_ledgers.py`: `GPU_RESOURCE_LEDGER.json` / `TOKEN_USAGE_LEDGER.json` を生成。
- `stage_a2/SHA256SUMS.txt`: A2 配下の成果物ハッシュ（LF正規化）。
- Colab セッションは最後に必ず `colab stop -s engawa-mcd-a2` し、`sessions` なし・`usage` の active 0 / rate 0.00/hr を確認する。
