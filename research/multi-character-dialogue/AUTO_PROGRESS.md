# AUTO_PROGRESS — 自動進捗（30分ごと）

- 更新JST: 2026-12-25T22:13:18.132+09:00
- runId: d73bb3bd6ec7b61975017443c3a1a7b7
- run_status: running
- cycle: 1
- current_agent: triage-1
- 研究内容: Stage A7 DeepSeek-first: pilot 12 scenes x A-H=96 actual generations saved; retry+100-scene full A-H DeepSeek generation running in background
- 担当モデル: {"researcher":"opencode-go/deepseek-v4.1-flash","evaluator":"antigravity/gemini-4-neon (failed to open provider session in cycle1)","evaluator_fallback":"opencode-go/deepseek-v4.1-flash"}
- GPU: {"provider":"Colab","session":"UNKNOWN","session_state":"ACTIVE","active_assignments":1,"rate_cu_per_hr":1.32,"balance_cu":216.03,"budget_cap_cu":80,"used_cu":30.4,"remaining_cu":49.6,"reserve_min_cu":30,"ledger_source":"GPU_RESOURCE_LEDGER.json","ledger_updated":"2026-12-23T13:43:01.391Z","ledger_verified_at":"2026-12-23T13:43:01.347Z"}
- GPU実測probe: {"balance":216.03,"rate":1.32,"active":1,"ok":true}
- トークン: measured=5965151 / cap=1000000000 / remaining=994034849
- 完了: ["A3 complete","A4-DIAG-001 realtime diagnostics","A4-E2 prefetch unit tests 6/6","Workflow v2/v3 mock + real agent smoke; cycle1 ledger update (evaluation FAIL due timeouts)","Cycle2 A4-RT-REPLAY/streaming PASS independent eval (b6f5181, 24/24 tests, controller-only)","Cycle2 artifacts saved into research branch"]
- 失敗: ["A4-E1 GPU T4 OOM/bf16 too slow; L4 allocation hung","CPU trial run 5182502 evaluator failed/timeout","prod run cycle1: research-1 timeout 1h30m, research-fallback-1 worktree provisioning git failure, antigravity evaluator failed, fallback evaluator verified FAIL"]
- 次の実験: Complete cycle2 CPU replay, then A4-E1 on available L4 (T4 only with float16), A4-E2 runtime integration, screen-loop fix, preference learning, long-term/OSS audits
- 障害: none
- freshness: {"live_status_updated_jst":"2026-12-25T22:13:18.132+09:00","latest_artifact_mtime_jst":"2026-12-25T21:43:16.836+09:00","artifact_age_seconds":1801}
- 台帳ソース: GPU_RESOURCE_LEDGER.json / TOKEN_USAGE_LEDGER.json から再計算。
- 注: 実測不能項目はUNKNOWN。自動生成（engawa-auto-report、古いstateコピーを廃止）。
