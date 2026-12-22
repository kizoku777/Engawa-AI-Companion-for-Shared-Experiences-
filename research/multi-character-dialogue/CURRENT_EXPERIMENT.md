# CURRENT_EXPERIMENT — 2026-12-22 23:14 JST

## 最優先指令（追加）
- **会話生成全体を2〜3秒以内**: 最初の意味のある発言 P50 ≤1s / 全体完了 P95 ≤3s（可能なら≤2s）/ 通常発話間隔 0.15–0.60s / ユーザー割込み処理 ≤100ms。
- TTFTのみで成功判定しない。request-start→全発話完了を計測し、comms/wait/prefill/decode/parse/display分離。
- 出力上限 24/48/64/96/128 tokens、json_min/NDJSON/custom、2〜4短文、single/duoを比較。感情・表情・しぐさ・表示時間・優先度・有効期限・キャンセルは端末内ルール推定（T3ExpressionBridge IC-001）に寄せ、LLMから生成しない。
- 強制JSON閉鎖・無意味な相槌・途中切断・タイムアウト/未応答は失敗。速度と自然さ・面白さ・画面整合を同時評価。
- 高速＋高品質方式が確認できるまで静的会話データの大量生成にGPUを使わない。

## 実装済み（commit `542ae2f` → `c4b32ef`、`research/multi-character-dialogue`）
- `stage_a4/scripts/a4_latency_core.py`: 新規シナリオ12件、3形式プロンプト、ストリーミング厳格パーサ、局所メタデータ推定、表示スケジューラ、品質ヒューリスティック、P50/P95/P99
- `stage_a4/scripts/run_a4_latency_bench.py`: 実OSSモデルGPU計測（caps/formats/modes、prefix KV cache、timeout/failure、成分分離、resume）
- `stage_a4/scripts/run_a4_e2_bench.py`: A直列/B一括/C先読み/Dストリーム/E即時キャンセル/F選択的キャンセル/G可変長軽量制御の実モデル比較
- `stage_a4/scripts/test_a4_latency.py`: 16 tests（既存A4テスト含め40 tests PASS）
- `stage_a4/scripts/gpu_scout.py`: 30分間隔 G4→A100→L4、残高30 CU・累積80 CUガード、所有権保護、20分放置で所有セッション停止
- `stage_a4/scripts/a4_gpu_worker.py` + `a4_remote_driver.py`: 5分間隔worker。スカウトが所有GPUを確保したら自動でColabにアップロード・非同期実行・結果回収・所有セッション停止・分析レポート生成
- 詳細: `A4_LATENCY_E2_IMPLEMENTATION.md`

## 現在のGPU状態（実測 2026-12-22 23:14 JST）
- Colab: 残高 **255.28 CU**、rate **1.32 CU/hr**、active **1**、セッション `engawa-psd-emotion-gpu`（T4、別研究の所有・稼働中）
- GPU scout（`aut_29dbd923a001qfOqN79AqId0Ze`、30分間隔）: 次回 23:32。他セッションを停止せず、重複確保せず `WAITING_SESSION_SLOT` を記録。
- GPU worker（`aut_29e15e4f90016Ardyr7C9OvxL7`、5分間隔、次回 23:14）: scoutが所有GPUを確保した時点で自動実行を開始。
- 予算台帳: account-side累積 **15.79 / 80 CU**（所有分14.19 + 並行他研究セッション消費分1.60を含む保守値）、残 **64.21 CU**、残高30 CU以上を維持。有料API 0/$0。
- Tokens: A4-E1実測 124,398 を含む measured **4,099,547 / 1,000,000,000**（workflowの古いin-memory値により台帳が3,975,149へ戻っているため、cycle 12台帳更新後に復旧・記録する）。
- 予算・状態: `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `stage_a4/GPU_ACQUISITION.json`, `stage_a4/A4_LATENCY_RUN_STATUS.json`（worker実行開始時に作成）

## 実行予定（自動worker）
1. T4: `Qwen/Qwen3-1.7B` 4bit float16 / G4・A100・L4: `Qwen/Qwen3-4B` + `Qwen/Qwen3-1.7B`（E1 Qwen3-8B 4bit 13.8 tok/s実測との比較）
2. Latency sweep: caps 24/48/64/96/128 × 3形式 × single/duo × 5シナリオ（150リクエスト/モデル）
3. Prefix KV cache比較: caps 48/96 × 3形式 × single/duo × 3シナリオ
4. A4-E2 A–G比較: 4シナリオ × single/duo、event 600ms、cap64
5. 成果物は `stage_a4/data/a4_latency_<run_id>/` に保存、`A4_LATENCY_REPORT.md` 自動生成。完了後に独立評価・品質Judge・次段へ接続。

## 追加候補（2026-12-23 02:36 JST、詳細: `A4_E2_ADDITIONAL_CANDIDATES.md`）
- **C1 制約付きデコーディング実パッケージ**: `run_a4_constrained_packages.py` で `xgrammar`（Apache-2.0） / `llguidance`（MIT）を最小カスタムJSON schema（e配列2〜4、s=A/B、t=1〜30文字）で比較。unconstrained対照・既存SchemaFsm参照値を併記。parse failure率・strict success・tokens・full完了P50/P95・mask/parse分離を計測。worker planに組込み済み（Colabで`--try-install`試行、失敗時はSKIPPED記録）。
- **C2 EAGLE-3 / Suffix Speculation（L4/A100のみ）**: `run_a4_speculative_probe.py`。Qwen3-8B draft headは `thoughtworks/Qwen3-8B-Eagle3` と `RedHatAI/Qwen3-8B-speculator.eagle3` がapache-2.0確認済み、`AngelSlim` 4B/8Bはlicense Noneのため利用除外。SuffixDecodingはarXiv:2411.04975（CC BY 4.0）、ArcticInference/vLLMはApache-2.0。T4では重いフレームワークを実行しない（`SKIPPED_T4_POLICY`）。
- **C3 並列候補生成 + Latest/Oldest/Random**: arXiv:2606.13322（Kawamatsu et al., IJCAI-ECAI 2026 Demos、CC BY 4.0、HTML/abs確認済み）のバッファ選択ポリシーを `run_a4_e2_bench.py` に H/I/J として追加（既存A〜G維持）。single-GPUでは候補生成が直列化されることを記録し、真の並列はvLLM/SGLang導入可能なL4/A100で別途検証。silence/stale selection/screen matchを計測。
- 除外: Proact-VL(404)、LiveCC(license None)、AngelSlim draft heads(license None)。T4重フレームワーク移行なし、有料APIなし、mainマージなし。
- G18 pre-GPU v2監査のcorrectness修正 C1–C5（singleモード非A話者拒否、ユーザー質問エコー拒否、finalize時first timing補完、strict parser厳格化、E2 single-mode speaker違反強制失敗）をcanonical scriptsへ統合（commit `5418b9fa`、テスト60件PASS）。
- 実測GPU状態: 02:36 JST時点で active 1 は別研究 `engawa-a6-gpu`（T4）。残高 **251.14 CU**、rate 1.32/hr。scoutは `WAITING_SESSION_SLOT`、workerは待機中（他セッションは停止しない）。テスト49件+worker mock PASS。

## 既存run・他研究
- 既存自律run `45f1ac9e5be23fdff60b12888d0d2f30` は cycle 12 `research-12` 実行中（継続、停止しない）。実行中worktree/未コミット台帳更新と競合しないよう、台帳統合はcycle境界で実施。
- 立ち絵・感情表現研究 `research/psd-emotional-expression-integration` commit `ac9f888` は IC-001 として登録済み（main未マージ）。
- T3ExpressionBridge接続契約: 話者別独立感情状態、確定表示発言のみ同期、破棄先読みでは変更しない、無言反応可、過剰切替防止、追加APIなし。
- 実有料DeepSeek API、Irodori TTS、mainマージ、Android実機長時間・人間評価は既存承認条件を維持。

## 追加候補（2026-12-23 03:50 JST、詳細: \stage_a4/G18_FP16_MICRO_PREREGISTRATION_20261223.md\）
- **A4-LAT-GPU-SCREEN-FP16-MICRO-001（frozen v2を変更しない別pre-reg）**: \g18_fp16_micro_preregistration.json\（sha256 8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a\）を新規凍結。Qwen2.5-1.5B-Instruct非量子化FP16/batch1/non-thinking/streaming、caps 24/48・ndjson/custom・single/duo・3シナリオ・seed 20261222、smoke 2+gate 24、同一の10ゲート・early stop（n=8/16/24）・wall<=420s/stage<=1.0CU、fallback Qwen2.5-0.5B（wall<=300s、累積1.0CU）。
- 実行器 un_a4_g18_fp16_micro.py\ とCPU単体テスト13件を追加してPASS。frozen v2（sha256 a68...\）は再検証して不変更。
- 状態: GPU無効cycle、所有AVAILABLEスロットなし。0 CU・paid API 0、GPU/モデル実行なし、research_evidence=false、achievedClaim=false。通常はfrozen v2 primaryを先に実行し、blocked/fail時のみ本代替を新鮮な所有スロットで実行する。CPU/mock結果はG18証拠にしない。

## Alternative FP16 Micro-Screen Preregistration (2026-12-23 03:50 JST)
- Detail: `stage_a4/G18_FP16_MICRO_PREREGISTRATION_20261223.md`.
- New separate prereg `A4-LAT-GPU-SCREEN-FP16-MICRO-001` frozen at `stage_a4/results/g18_fp16_micro_preregistration.json`, sha256 `8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a` (canonical LF bytes; the prior CRLF variant pin was invalid). Frozen v2 was NOT edited (sha256 re-verified `7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c`).
- Design: Qwen/Qwen2.5-1.5B-Instruct non-quantized FP16 batch-1 non-thinking streaming; caps 24/48, ndjson/custom, single/duo, 3 scenarios, seed 20261222; smoke 2 + gate 24; same 10 strict gates, early stop at n=8/16/24, wall<=420s and stage<=1.0 CU; fallback Qwen/Qwen2.5-0.5B-Instruct wall<=300s under the same cumulative 1.0 CU cap.
- Added `stage_a4/scripts/g18_fp16_micro.py`, `stage_a4/scripts/run_a4_g18_fp16_micro.py`, `stage_a4/scripts/test_g18_fp16_micro.py` (13 CPU-only unit tests PASS) and `stage_a4/results/g18_fp16_micro_plan.json`.
- GPU disabled this cycle; no owned AVAILABLE slot; 0 CU spent; paid API 0; no GPU/model run; research_evidence=false; achievedClaim=false. Frozen v2 primary A4-LAT-GPU-SCREEN-001 remains first choice when a fresh owned slot and GPU-enabled cycle exist; this FP16 micro-screen is only an alternative after primary is blocked or fails. CPU/mock runs never count as G18 evidence.
