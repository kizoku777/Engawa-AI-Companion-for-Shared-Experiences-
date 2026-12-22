# AUTO_PROGRESS — 自動進捗（30分ごと）

- 更新JST: 2026-12-22T20:57:10.343+09:00
- runId: 45f1ac9e5be23fdff60b12888d0d2f30
- run_status: waiting_agent research-4 (cycle 4)
- cycle: 4
- 研究内容: A4-E1 fresh-context dialogue comparison on T4 float16 (Qwen3-8B 4bit teacher, batch4/nctx8/max460; judge Qwen2.5-14B 4bit)
- 担当モデル: {"researcher":"opencode-go/deepseek-v4.1-flash","evaluator":"antigravity/gemini-4-neon (failed to open provider session in cycle1)","evaluator_fallback":"opencode-go/deepseek-v4.1-flash"}
- GPU: {"balance":257.65,"rate":1.32,"active":1,"ok":true}
- 予算: {"provider":"Colab","session":"engawa-gpu-t4","session_state":"ACTIVE","gpu_type":"T4 14.56GiB","active_assignments":1,"rate_cu_per_hr":1.32,"balance_cu":257.65,"budget_cap_cu":80,"used_cu":12.9,"remaining_cu":67.1,"reserve_min_cu":30}
- トークン: {"measured_total":3975149,"cap":1000000000,"remaining":996024851,"reserved_unmeasured_store_tokens":750000,"note":"token reservation retained conservatively; agents not instrumented"}
- 完了: ["A3 complete","A4-DIAG-001 realtime diagnostics","A4-E2 prefetch unit tests 6/6","Workflow v2/v3 mock + real agent smoke; cycle1 ledger update (evaluation FAIL due timeouts)","Cycle2 A4-RT-REPLAY/streaming PASS independent eval (b6f5181, 24/24 tests, controller-only)","Cycle2 artifacts saved into research branch"]
- 失敗: ["A4-E1 GPU T4 OOM/bf16 too slow; L4 allocation hung","CPU trial run 5182502 evaluator failed/timeout","prod run cycle1: research-1 timeout 1h30m, research-fallback-1 worktree provisioning git failure, antigravity evaluator failed, fallback evaluator verified FAIL"]
- 次の実験: Complete cycle2 CPU replay, then A4-E1 on available L4 (T4 only with float16), A4-E2 runtime integration, screen-loop fix, preference learning, long-term/OSS audits
- 障害: none
- 注: 実測不能項目はUNKNOWN。自動生成（engawa-auto-report）。
