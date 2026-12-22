# A4-E2 / 会話生成2〜3秒目標：実装・実行待ち状態（2026-12-22 23:10 JST）

## 目的（最優先追加指令）
- 最初の意味のある発言: P50 ≤ 1秒
- 1回の生成全体: P95 ≤ 3秒（可能なら2秒以内）
- 通常の発話間隔: 0.15〜0.60秒
- ユーザー割込み処理: ≤100ms
- TTFTのみで成功判定しない。リクエスト開始→全発話生成完了を計測し、comms/wait/prefill/decode/parse/displayを分離。
- 強制JSON閉鎖、無意味な相槌、途中切断、タイムアウト/未応答は失敗。速度と自然さ・面白さ・画面整合を同時評価。

## 実装済み（CPUテスト40件PASS、実モデルCPUスモークPASS）
- `stage_a4/scripts/a4_latency_core.py`
  - 新規独立シナリオ12件（`lat_001`–`lat_012`、1人/2人、アクション/レース/戦略/RPG/ホラー/シミュ、ユーザー質問含む）
  - 短縮プロンプト＋3形式: `json_min` / `ndjson` / `custom`（`A|台詞`）
  - 感情・表情・しぐさ・表示時間・優先度・有効期限・キャンセル判断は **LLMに生成させず端末内ルールで推定**（`local_rules_v1_no_llm`、T3ExpressionBridge IC-001と整合）
  - ストリーミングパーサ（JSON途中切れは非修復で失敗、NDJSON/Customの途中行は破棄、純粋な相槌のみの失敗判定、文末完了性ヒューリスティック）
  - 150–600ms表示ギャップのスケジューラ、P50/P95/P99集計、設定別集計、品質ヒューリスティック
- `stage_a4/scripts/run_a4_latency_bench.py`
  - 実OSSモデルGPU用（transformers手動トークンストリーミング）。`prefill_ms` / `decode_compute_ms` / `parse_ms` / `first_meaningful_ms` / `full_generation_ms` / `full_display_*` を分離計測
  - caps 24/48/64/96/128、3形式、single/duo、prefix KV cache対応、timeout/failure計上、resume/上限制御
- `stage_a4/scripts/run_a4_e2_bench.py`
  - A:直列 / B:一括 / C:非同期先読み / D:ストリーミング / E:即時キャンセル / F:選択的キャンセル / G:可変長＋軽量ローカル制御
  - 動的画面変化・ユーザー割込みイベント（実測キャンセル処理時間、割込み後応答時間、破棄率、無駄トークン、API呼び出し相当回数、品質）
- `stage_a4/scripts/test_a4_latency.py`: 16テスト（全体40テストPASS）
- `stage_a4/scripts/gpu_scout.py`（30分間隔、G4→A100→L4、予算ガード・所有権保護・20分放置で所有セッション停止）
- `stage_a4/scripts/a4_gpu_worker.py` + `a4_remote_driver.py`（5分間隔worker。scoutが所有GPUを確保したら scripts/planをアップロードし、Colab上で実測ジョブを非同期起動→完了後に成果物回収・所有セッション停止・CU差分記録）

## 現在のGPUブロッカー（正直な状態）
- 23:05 JST実測: Colab残高 **255.40 CU**、rate **1.32/hr**、active **1**。アクティブセッションは `engawa-psd-emotion-gpu`（T4、別研究の所有・稼働中）。
- ため scout は `WAITING_SESSION_SLOT` を記録し、他セッションを停止せず重複確保しない。
- 予算台帳: GPU **15.30 / 80 CU** 使用、残 **64.70 CU**。measured tokens **4,099,547 / 1B**。有料API 0/$0。
- GPU worker automation `aut_29e15e4f90016Ardyr7C9OvxL7`（5分間隔）が slot 解放＋scout確保を検知次第、自動で実測を開始し、成果を `stage_a4/data/a4_latency_<run_id>/` に保存して所有セッションを停止する。

## 実行計画（自動workerが実行）
1. T4: `Qwen/Qwen3-1.7B` 4bit float16、/ 高性能GPU(G4/A100/L4): `Qwen/Qwen3-4B` + `Qwen/Qwen3-1.7B`（E1のQwen3-8B 4bit 13.8 tok/s 実測との比較）
2. 本計測: caps 24/48/64/96/128 × json_min/ndjson/custom × single/duo × 5シナリオ（lat_001,002,009,010,011）
3. prefix KV cache比較: caps 48/96 × 3形式 × single/duo × 3シナリオ
4. A4-E2 A–G比較: 4シナリオ × single/duo、event 600ms（画面変化/ユーザー割込み）、cap64
5. 完了後: 結果を分析し、独立評価・品質Judge・次段（高速＋高品質方式の確定→大規模生成/選好学習/蒸留）へ接続

注: 本番の実DeepSeek API速度とは混同しない（本実験はColab GPU上のOSSモデル実測）。TTS/Android実機計測は未実施。

## 追記 (2026-12-22 23:55 JST, CPU-only pre-registration cycle)
- G18の段階的スクリーニングを事前登録: stage_a4/results/g18_staged_preregistration.json (sha256 3f0556773a81c0d8b55000e932c559bcb969be48bd800f56cd17f9cf866e2a66)
- 実装: stage_a4/scripts/g18_staged.py, stage_a4/scripts/run_a4_g18_staged.py, stage_a4/scripts/test_g18_staged.py (20 tests PASS; 既存16 testsもPASS)
- 詳細: stage_a4/G18_STAGED_PREREGISTRATION.md
- 次のGPU実行はまず A4-LAT-GPU-SCREEN-001 (smoke 2 + 32 requests, cap48, ndjson/custom, single/duo, 4 scenarios x 2 seeds) のみ。PASS/NEAR_MISS時のみExpand、人間ブラインド評価PASS後にE2。広い150リクエストスイープは先行実行しない。
- このサイクルはGPU無効・CPUのみ。実GPU計測・E2・人間評価は未実施のため G18 は ACHIEVED ではない。
