# RESEARCH_PROGRESS — 2026-12-22 16:32 JST

- Run: `45f1ac9e5be23fdff60b12888d0d2f30`（v3, waiting agent `research-2`）/ cycle 2。cycle 1は独立評価FAIL（research timeout 90m、fallback worktree git失敗、Antigravity provider起動失敗、OpenCode fallback evaluator FAIL）。台帳更新済み: GPU 12.90/80 CU、残67.10、balance 258.17、tokens measured 3,975,149/1B、token予約750,000は保守的保持。
- 現在の子エージェント: worktree `t3-26974ca9-d128e08fdca5b0b0` で `A4-RT-REPLAY-001`（事前登録ゲート付きCPUリプレイ）を実行中。A4-E2 prefetch controller変更＋`a4_rt_replay.py`＋結果JSON（未コミット、リセット禁止）。
- 既存完了: Stage A3 完了（`aa8073f`）・全JVM 867 tests pass・A3 30.35min realtime（negative findings保存）。A4-E2 prefetch controller単体テスト6/6 pass（`0b05754`）。
- OSS監査: GitHub APIで18候補のlicense照会完了（`oss_repo_audit_20261222.json`, `OSS_REPRODUCTION_MATRIX.md`）。MIT/Apacheの候補は次段L2-5へ。livecc/LoopSpeechはlicense None、DuplexChat/Full-Duplex-Bench/Open-LLM-VTuberはNOASSERTIONのため学習・蒸留不使用。Proact-VLは404。arXiv IDは独立確認未了。
- 予算: GPU 12.90/80 CU（残67.10）、Colab残高258.17（予備30以上）、tokens measured 3,975,149/1B（未計測agent分・予約分は別管理）、有料API 0/$0、追加CU購入なし。Irodori TTSなし。
- 重要未達: A4-E1実モデル比較（GPU確保待ち）、A4-E2実時間検証、画面ループ解消（A3時点 85.71%ループ/9.52%画面語）、strict JSON 16/43、ユーザー応答遅延P50/P95未達、大規模生成/SFT/LoRA/DPO/蒸留未着手、実機・人間評価・実DeepSeek API・Neon監査はBLOCKED。
- 次の実験順: (1) research-2完了確認・独立評価・変更統合、(2) L4でA4-E1（T4はfloat16+batch1-2）、(3) A4-E2非同期・割込み・3-4発言schema、(4) 画面アンカー/話題リセット/意味的反復検出、(5) 良質会話選好学習、(6) 段階的10k→50k→100k→300k生成とLoRA/DPO比較、(7) 365日長期記憶、(8) OSS L2-5再現、(9) Android軽量モデル/profiling、(10) 独立評価。
- 更新: `LIVE_STATUS.json`, `RESEARCH_HEARTBEAT.json`, `CURRENT_EXPERIMENT.md`, `OSS_REPRODUCTION_MATRIX.md`, `GOAL_REGISTRY.json`（subgoals追加）。
