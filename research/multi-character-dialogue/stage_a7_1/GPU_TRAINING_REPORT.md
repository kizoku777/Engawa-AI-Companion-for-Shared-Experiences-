# GPU_TRAINING_REPORT — Stage A7.1 軽量判断モデルとGPU統制

## 1. Stage A7.1でのGPU利用方針（Priority 0）
- Stage A7.1では**新規のGPU学習・GPU推論を実施していない**。A7で完了済みのTesla T4学習（weak-label 14ヘッド5モデル）を唯一のGPU実験として継承し、`EXPERIMENT_REGISTRY.json` に `COMPLETED` 登録済み（6件の履歴の1つ）。重複実行・自動再取得は不可。
- 現在のGPU状態（12:44 JST観測）: Colab balance **240.67 CU**、active **0**、sessionsなし。累積GPU **30.40 / 80 CU**（残 49.60 CU、予備30 CU以上）。12:00時点は30.32/240.75で、0.08 CUのアカウント全体driftを他会分として保守加算（Stage A7.1所有GPU消費は **0.00 CU**）。A7 T4消費は **0.07 CU**。有料API 0 calls/$0、追加CU購入なし。
- GPU scout/worker automationはpause中。worker/scoutはregistryにrunnable experiment（PENDINGまたは再試行可能FAILED）がない限りGPUを確保しない。`gpu_scout.py` は `SCOUT_NO_PENDING_EXPERIMENTS` を確認済み。
- 新規GPU実験が必要になった場合は、先に一意なPENDING experimentを登録（plan正規化・dataset SHA256・code revision・hyperparameters・目的を含む）してからresumeする。無断の再実行・同名再現は別ID/purposeが必要。

## 2. 既存T4実験の要約（A7由来、再学習なし）
- 実行: Tesla T4、混在精度はT4制約に従いFP32安定、`AdamW`、batch 512、14 epochs、学習時間21.02秒、ピークGPU割当 33.11 MB、消費 0.07 CU。所有セッション `engawa-a7-gpu-m1m9` は停止・`No active sessions found` 確認済み。
- データ: 実行時観測可能な36次元の合成特徴。train 24,000 / dev 4,000 / test_iid 4,000 / test_ood 4,000（OODは画面変化・ユーザー発言・反復・意味変化を増加）。
- ラベル: **決定論的ルール＋ガウスノイズの合成弱ラベル**。**DeepSeek生成物は学習未使用**（OpenCode Go/DeepSeek学習利用条件の確認まで保留）。A6人手データも権利確認まで未使用。実ラベル学習・蒸留は未実施。
- タスク: R1 Dialogue Quality / R2 Banter / R3 Turn Taking / R4 Speech Timing / R5 Lookahead Validity / R6 Semantic Replan / R7 Memory Relevance / R8 Persona Consistency / R9 Relationship Context / R10 Grounding / R11 Repetition / R12 API Invocation / R13 Nonverbal Reaction / R14 Dynamic Batch（4class）の14ヘッド。

### モデル比較（A7 T4学習の記録値）
| model | params | float32 KB | est INT8 KB | train s | best epoch | IID acc | OOD acc | fallback OOD acc | fallback coverage | T4 GPU b1 P50 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| linear_multihead | 629 | 2.46 | 0.72 | 2.99 | 12 | 83.4% | 84.7% | 85.4% | 84.8% | 509.968 |
| mlp_h32 | 2,801 | 10.94 | 2.86 | 4.58 | 14 | 86.8% | 88.1% | 88.1% | 90.7% | 826.32 |
| mlp_h64 | 7,633 | 29.82 | 7.58 | 4.15 | 14 | 86.9% | 88.3% | 88.3% | 89.8% | 581.552 |
| mlp_h128 | 23,441 | 91.57 | 23.02 | 4.00 | 14 | 87.2% | 88.3–88.4% | 88.5% | 90.9% | 640.992 |
| mlp_h256 | 79,633 | 311.07 | 77.89 | 4.04 | 11 | 87.3% | 88.6% | 88.4% | 91.1% | 652.224 |
- ルールベースライン単体: IID 60.3% / OOD 63.1%。
- 推奨候補は **mlp_h64（29.82KB float32、7,633 params、推定INT8 7.6KB）**。h128/h256の容量増に対する精度改善は小さい（飽和）。ただし弱ラベル近似であり、実DeepSeek会話品質や人間の「面白さ」の予測精度ではない。
- タスク別OODではR14 Dynamic Batchが弱点: rule 68.4% / mlp_h64 65.5% / fallback 68.9%（coverage 45.6%）。**動的バッチ判断はルール優先が妥当**（`DYNAMIC_BATCH_POLICY_REPORT.md`参照）。
- 保存: `stage_a7/results/gpu/gpu_metrics.json`, `MODEL_COMPARISON.csv`, `TASK_COMPARISON.csv`, `feature_schema.json`, `models/*.pt`。再現: `stage_a7/scripts/gpu_train_m1_m9.py`（再実行はregistryの新規PENDING登録なしには行わない。本A7.1では再学習せず）。

## 3. A7.1ホストCPUでの再現・再計測（新規、GPUなし）
- `stage_a7_1/scripts/eval_on_device_micro.py` がA7保存チェックポイントをCPUへロードし、同じseedのtest_iid/test_ood 4,000件を再生成して5モデルすべての報告精度を再現（`reproduces_reported_metrics=true`、ルールIID 60.34%/OOD 63.15%も一致）。
- ホストCPU（Windows 11, AMD64, Python 3.15.2, PyTorch 2.16.0+cpu, 1 thread, **Android実機ではない**）のbatch=1 P50: rule 0.156ms、linear 0.183ms、mlp_h32 0.240ms、mlp_h64 0.292ms（PyTorch）/0.245ms（純NumPy、torch出力との最大絶対差2e-6）、mlp_h128 0.246ms、mlp_h256 0.286ms。
- 純NumPy実装はPyTorchとほぼ一致し、Android/ONNX移植の候補にできるが、**実機ラテンシ・RAM・発熱・電池・メモリ帯域は未計測（UNVERIFIED）**。

## 4. 限界・次ステップ
- 弱ラベルがルール生成のため、高精度は「ルール方針の近似」を示すだけ。実DeepSeekラベルや人間選好の学習はOpenCode Go/DeepSeek学習利用条件の確認後まで保留。
- M8 Vision Necessityは実画像/OCR特徴が未収集のためHUD/変化量の代理特徴のみ。
- 次にGPUを使う場合も、まずregistryへPENDING登録→prereg（仮説・評価指標・停止条件）→scout/worker resume→自動停止を守る。現時点でrunnable experimentは0。
- 関連: `stage_a7/GPU_TRAINING_REPORT.md`, `stage_a7_1/GPU_EXECUTION_GUARD_REPORT.md`, `stage_a7_1/GPU_DUPLICATION_ROOT_CAUSE.md`, `stage_a7_1/ON_DEVICE_MICRO_MODEL_REPORT.md`, `stage_a7_1/results/on_device_micro.json`。
