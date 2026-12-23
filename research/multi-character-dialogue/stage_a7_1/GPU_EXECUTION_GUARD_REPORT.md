# GPU_EXECUTION_GUARD_REPORT — Stage A7.1 Priority 0

## 実装
### 1. `experiment_registry.py`
- 一意ID: `exp_` + SHA256(canonical JSON of experiment_name, model, model_revision, dataset_sha256, code_revision, hyperparameters, seed, evaluation_conditions, purpose)[:16]。
- 状態: PENDING / CLAIMED / RUNNING / CHECKPOINTED / COMPLETED / FAILED / BLOCKED / CANCELLED。
- `claim`: 排他ロック下で原子的にclaim token発行。COMPLETEDは `ExperimentAlreadyCompleted`。他ownerがlease有効なACTIVE状態なら `ExperimentClaimConflict`。lease切れはstale reclaimしattempts+1、`max_attempts`超過で `RetryLimitExceeded`。BLOCKED/CANCELLEDはclaim不可。
- `complete`: 結果ファイルSHA256を記録。`verify_completed_result`で欠損・改変を検出。
- checkpoint: ファイルSHA256とmetadataを保存。
- 原子的保存: tempfile + fsync + `os.replace`。破損JSONはfail closed。
- 強制終了/ネットワーク断: lease TTL（workerは4200s、実行上限3300sより長い）で回収可能。無限リトライはmax_attempts=2/3で停止。

### 2. `gpu_execution_guard.py`
- `normalize_plan_for_id`: run_id/session/outdir/time等を除去し、plan_version/models/commands/argsの意味的内容のみIDへ反映。
- `spec_from_plan`: plan指紋をdataset_sha256・hyperparametersへ、git HEADをcode_revisionへ格納。
- `registry_has_runnable`: PENDINGまたは再試行可能FAILEDがある場合のみTrue。

### 3. `a4_gpu_worker.py` 統合
- `start_job`: plan作成直後に `guard_claim_plan`。失敗時（COMPLETED重複/claim競合/retry上限/registryエラー）は**所有GPUセッションを即停止**し、STATUS/ACQUISITIONへ理由を記録して終了。
- 起動成功時: 状態RUNNING、`experiment_id`/`claim_token`をstatusへ記録。
- 失敗時: remote setup/upload/launch失敗は `guard_fail`。
- `stop_and_finish`: 所有セッション停止・成果物回収後、`DONE.json`が存在しfinal_stateがDONE/PARTIALならCOMPLETED（DONE.jsonのSHA記録）、それ以外はFAILED（retry上限管理）。
- 旧問題のprobe DONE.json切り詰めは修正済み（最大300,000文字、judge_results.jsonl/speculative_probe.jsonもダウンロード）。

### 4. `gpu_scout.py` 統合
- 残高30 CU・累積80 CUガード後、`registry_has_runnable`がFalseならGPUを確保せず `NO_PENDING_EXPERIMENTS` を記録（`SCOUT_NO_PENDING_EXPERIMENTS`確認済み）。
- 他担当のactive sessionは停止しない。

## 障害注入テスト（CPU、GPU/APIなし）
実行: `python -X utf8 -m unittest test_experiment_registry test_gpu_execution_guard` → **10 tests PASS**
- worker強制終了: lease切れ後のstale claim回収、attempts加算、上限到達でRetryLimitExceeded。
- ネットワーク切断相当: `fail(retryable=True)`→FAILED→再claim可、max_attemptsで停止。
- 完了ファイル破損: SHA256不一致をResultIntegrityErrorで検出。
- GPU回収/所有権喪失相当: `fail(retryable=False)`→BLOCKED、再claim不可。
- scout再起動/workflow再開: 登録は冪等、registry状態からrunnable判定可能。
- 2 worker同時claim: 1つだけ成功、もう1つはConflict。
- 完了直後再起動: COMPLETEDは自動claim不可。意図的再現はpurpose変更で別IDのみ成功。
- checkpoint/lease期限切れ/破損JSON/原子的保存（temp残骸なし）を検証。

## 現在のガード状態
- `stage_a7_1/EXPERIMENT_REGISTRY.json` に6件の履歴（すべてCOMPLETED：A4-LAT-001/002、A7 DeepSeek pilot/full/extension、A7 T4 weak-label MLP）。
- runnable experiment=0のためscout/workerは新規GPUを取得しない（scout/worker automationはpause中、Colab active 0）。
- 新規GPU実験を行う場合は、先に一意なPENDING experimentを登録してからscout/workerをresumeする。
- 予算（12:44 JST観測）: 累積GPU 30.40/80 CU（12:00時点30.32/240.75から0.08 CUのアカウント全体driftを保守加算、Stage A7.1所有GPU消費0.00）、残49.60 CU、balance 240.67 CU（予備30以上）、有料API 0/$0。

## 未解決・注意
- 既存A4-LAT-002重複7回分の生データディレクトリは保存したまま（削除しない）。台帳には6.49 CU / 1,244,586 tokensを浪費として計上済み。
- Scout/worker automationの完全自動pause（実験完了時にT3 automationをpauseするAPI連携）はT3側の機能確認が必要。現状はrunnable=0をscoutが検出して停止する二重防御で防止。
