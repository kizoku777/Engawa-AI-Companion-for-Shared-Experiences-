# GPU_DUPLICATION_ROOT_CAUSE — A4-LAT-002 7回反復の原因分析（Stage A7.1 Priority 0）

## 事実（2026-12-23）
- A4-LAT-001（所有NVIDIA L4, run `lat_20261223_040930`）は04:07確保→04:42リモート完了→worker probeの`DONE.json`12,000文字切り詰めバグで05:12に55分タイムアウト停止。成果物回収・所有セッション停止済み（balance 250.14→247.31、2.83 CU）。
- その後、A4-LAT-002用にworker planを更新し、05:18のscoutは一時UNAVAILABLE、05:24頃にscout/worker automationを再開。以降、**同一A4-LAT-002 planが7回反復実行**された:
  - `lat_20261223_060930`, `063929`, `070929`, `073929`, `080929`, `083930`, `093929`
  - 各runは約20–30分でDONE、所有L4セッションは停止されていたが、次の30分scoutがactive 0を検知して再確保し、workerが同じplanを再起動した。
  - 消費: balance **247.31→240.82 CU（6.49 CU）**、計測トークン **1,244,586**（7run合計。各runのraw結果は `stage_a4/data/a4_latency_lat_20261223_*` に保存、削除せず）。
  - 成果は同質の再現で、新規実験としての情報増加はなかった（無駄な重複実行）。

## 根本原因（5つ）
1. **実験の永続的一意IDが存在しなかった**: `run_id`は時刻ベースで毎回新規。plan内容（plan_version/models/commands/hyperparameters）から決まるIDがなく、同じ実験かどうか判定できなかった。
2. **COMPLETED状態の永続管理がなかった**: worker終了時に「このplanは完了」と記録する場所がなく、scout/workerは再起動後に完了済みを認識できなかった。
3. **scoutが無条件にGPUを再確保した**: `active=0`かつ残高十分なら取得する設計で、「実行すべきPENDING実験があるか」を確認していなかった。予算ガード（残高≥30/累積≤80）は効いていたが、実験重複ガードはなかった。
4. **workerが取得後に実験有無を確認せず起動した**: GPUを取得した後、既完了・割当不要なら即停止するガードがなかった。
5. **automation再開時の完了後自動停止/自動pauseがなかった**: A4-LAT-001完了後にscout/workerを再開した際、実験完了で自動停止する仕組みがなく、30分ごとに同じ処理を繰り返した。

## 直接の引き金と寄与因子
- 発端はA4-LAT-001のDONE検知遅れ（probe切り詰め）→修正後、A4-LAT-002を同じworker/scoutのまま再開したこと。worker planは「run_idが違えば別実験」として毎回実行した。
- 当時はGPU workerを手動でpause/resumeしていたが、**完了時に自動pauseする処理がなかった**。scoutは30分間隔で動き続け、空きを見つけるたびに新規所有セッションを作成した。
- 金銭的被害は既存予算内（残高30以上・累積80以内）だが、6.49 CUと124万トークンは本来不要な浪費であり、負の運用結果として記録する。

## 再発防止（実装済み）
- `stage_a7_1/scripts/experiment_registry.py`: 実験名・model/revision・dataset SHA256・code revision・hyperparameters・seed・評価条件・目的から**決定的experiment_id**を生成。状態機械 PENDING/CLAIMED/RUNNING/CHECKPOINTED/COMPLETED/FAILED/BLOCKED/CANCELLED。COMPLETEDは自動claim不可（意図的再現は新purpose→別IDのみ）。排他ファイルロック＋原子JSON置換、lease/TTL、max_attempts、checkpoint/result SHA256検証。
- `stage_a7_1/scripts/gpu_execution_guard.py`: planからrun_id/session/outdir/timeを除いた正規化plan SHAでspec生成。`registry_has_runnable`でPENDING/再試行可能FAILEDのみ許可。
- `stage_a4/scripts/a4_gpu_worker.py`: 所有GPU取得後、remoteアップロード・起動前にplanをclaim。COMPLETED重複/claim競合/retry上限/registry不調なら**所有セッションを直ちに停止**し起動しない。起動時にRUNNING、完了時はDONE.json存在時のみCOMPLETED、失敗/タイムアウトはFAILED（回数上限で停止）。
- `stage_a4/scripts/gpu_scout.py`: runnable experimentが0ならGPUを確保せず `NO_PENDING_EXPERIMENTS` を記録（`SCOUT_NO_PENDING_EXPERIMENTS`確認済み）。
- `stage_a7_1/EXPERIMENT_REGISTRY.json`: A4-LAT-001/002、Stage A7 DeepSeek pilot/full/extension、A7 T4 weak-label学習の履歴を登録。現在runnable=0のためscout/workerは停止中で、次回GPU実験はPENDING登録後のみ取得する。

## 確認
- `test_experiment_registry.py` 8件 + `test_gpu_execution_guard.py` 2件 = **10 tests PASS**（強制終了後のstale reclaim、ネットワーク切断相当のfail、完了ファイル破損検知、所有権喪失→BLOCKED、2 worker同時claim、完了直後再起動block、scout再起動idempotence、意図的再現の別ID）。
- 現在Colab（12:44 JST観測）: balance **240.67 CU**、active 0、sessionsなし（他担当セッションは停止していない）。累積GPU 30.40/80 CU（12:00時点30.32/240.75から0.08 CUのアカウント全体driftを保守加算、Stage A7.1所有GPU消費0.00）、残49.60 CU。
