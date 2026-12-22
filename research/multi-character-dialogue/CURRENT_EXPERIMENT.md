# CURRENT_EXPERIMENT — 2026-12-22 16:32 JST

- Workflow run: `45f1ac9e5be23fdff60b12888d0d2f30` (version 3, `engawa-autonomous-research`, status **waiting agent `research-2`**)
- Cycle: 2（cycle 1は独立評価FAILで台帳更新済み）
- Active child worktree: `C:/Users/junca/.t3/worktrees/engawa-dev/t3-26974ca9-d128e08fdca5b0b0`
  - modified: `research/multi-character-dialogue/stage_a4/scripts/a4_prefetch_controller.py`
  - new: `stage_a4/scripts/a4_rt_replay.py`, `stage_a4/results/a4_rt_replay_results.json`, `stage_a4/results/a4_rt_gate_preregistration.json`
  - 実行中runの作業ツリーのため、リセット・上書き禁止。
- 現在の実験: `A4-RT-REPLAY-001`（CPU-only、実モデル/GPU/有料APIなし）— A3実時間ログトレース（SHA256検証）に対して、A3 blocking方式 vs A4-E2 prefetch/invalidation/controller replayを比較し、user-interrupt stale破棄・表示テンポ・仮想時間遅延ゲートを検証する。`a4_rt_gate_preregistration.json` に事前登録ゲートあり。
- Cycle 1の結果: `research-1` が1h30m timeout、`research-fallback-1` はworktree provisionのgit失敗、Antigravity evaluatorはprovider session起動失敗、OpenCodeフォールバックevaluatorが **FAIL**（新規成果なし）と判定。GOAL_REGISTRY/EXPERIMENT_LEDGER/GPU/TOKEN台帳はworkflowにより更新済み（GPU 12.46→12.90 CU、残高258.17、残67.10）。
- GPU: T4セッション `engawa-a4-45f1ac9e` を一度確保したが現在は停止/prune済み。WSL確認: balance **258.17 CU**, rate 0.00/hr, active 0, sessionsなし。
- 次の実験（優先）:
  1. A4-RT-REPLAY-001の完了・独立評価・worktree変更の確認（run完了後に統合）
  2. A4-E1 fresh-context実モデル比較（L4確保時。T4はfloat16・batch1–2で小規模pilot）
  3. A4-E2 非同期生成/ストリーミング/即時ユーザー割込み・3発言compact schema
  4. 画面ループ解消（最新画面アンカー優先・話題リセット・意味的反復検出）
  5. OSS候補のL2以降再現（ライセンス確認済みのものから）
- 状態ファイル: `LIVE_STATUS.json`, `RESEARCH_HEARTBEAT.json`, `RESEARCH_PROGRESS.md`, `GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`
