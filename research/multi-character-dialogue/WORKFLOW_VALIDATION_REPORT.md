# WORKFLOW_VALIDATION_REPORT — `engawa-autonomous-research.ts`

- 日付: 2026-12-22 JST
- ワークフロー: `~/.t3/workflows/engawa-autonomous-research.ts`（version 1、リポジトリ副本: `autonomous/engawa-autonomous-research.ts`）
- 検証スクリプト: `autonomous/mock_workflow_test.py`
- 生結果: `autonomous/workflow_mock_validation.json`
- onEndクリーンアップログ: `autonomous/workflow_onend_cleanup_snapshot.jsonl`（元: `~/.t3/workflows/engawa-autonomous-research.cleanup.jsonl`）
- 方針: 有料API **0回/$0**、GPU **0 CU**、エージェント **0**。T3の実workflowエンジンをCLI経由で実行して検証。

## 1. 実装した内容
- T3 workflow API: `workflow`, `step`, `step.try`, `agent`, `agent.try`, `ask`, `invoke`, `within`, `Effect.all`, `store`, `onEnd`, `title`, `tags`, `stop` を使用。
- `mode`:
  - `validate`: ポリシー/予算/GOAL_REGISTRY件数を返す（副作用なし）。
  - `mock-test`: エージェント/GPU/有料APIなしで、`within`+`Effect.all`、`store.entry.get/set`、子workflow `invoke`、`step.try` リトライ、GUI評価失敗、一時停止→`workflow resume`、予算停止、`onEnd` クリーンアップを検証。
  - `approval-check`: `ask(timeout 1 second)` のタイムアウト→`stop` を検証（サーバの15秒ポーリングで約16.7秒後に終了）。
  - `readonly-triage` / `research-cycle`: 実際の自律研究用。エージェントは `opencode-go/deepseek-v4.1-flash` 固定、編集はworktree、GPUは共有プール `engawa-research-gpu` limit 1、監査はplan/auto読み取り専用、失敗時は `agent.try` フォールバック→だめなら停止、独立監査不合格時は `ask` で所有者判断、`record-cycle` で `EXPERIMENT_LEDGER.json` 追記、`onEnd` でクリーンアップログ。
- 予算ガード: GPU 80 CU/予備30 CU、1Bトークン、有料API禁止、Irodori TTS禁止、mainマージ禁止、モデル切替禁止をプロンプト/validate/policyに明記。
- 永続化: `store.entry("engawa-autonomous-research/mock/<runKey>", Schema.Number)` に前回値+1を保存・返却（モック実行で `previous:0, value:1` を確認）。
- クリーンアップ: `onEnd` が全終了（completed/stopped/cancelled/timeout）で `~/.t3/workflows/engawa-autonomous-research.cleanup.jsonl` に `{id,outcome,reason,scenario,runKey}` を追記し、mock resume用フラグを削除。

## 2. モック検証結果（実T3 workflowエンジン、有料API/GPUなし）
| シナリオ | 期待 | 実結果 | passed |
|---|---|---|---:|
| validate | completed / registered=true | completed, title `Engawa autonomous research: validate` | true |
| normal completion | completed, 役割2step並列, store更新, 子workflow invoke | completed, stored previous0→1, parallel [dialogue_researcher, runtime_engineer], child completed | true |
| eval failure + retry | 1回目不合格→retryで成功、retried=true attempts=2 | completed, score 4, retried=true, attempts=2, step `mock-retry-eval-2` completed | true |
| hard eval failure | 2回失敗→停止 | stopped, reason `evaluation_failed_after_retries: mock hard failure`, step `mock-failure-record` completed | true |
| budget stop | 80 CU到達→停止 | stopped, reason `budget_exhausted: mock GPU CU cap reached (80 CU)` | true |
| pause + resume | 初回paused→`t3 workflow resume`→completed | paused `mock-resume-step: mock transient failure...` → resume後 completed, result `resumed-ok` | true |
| ask timeout | askがtimeout→停止 | waiting `owner-approval` →約16.7秒後 stopped `owner approval not granted (or timed out)` | true |
| onEnd cleanup | 各終了でcleanup log追記・フラグ削除 | 7件の新規cleanup entry、全シナリオで `onEnd` completed、resumeフラグ削除 | true |

- `allPassed=true`（`autonomous/workflow_mock_validation.json`）。実際のT3 CLI実行コマンドは `t3 workflow start engawa-autonomous-research --input '{"mode":"mock-test","scenario":"..."}' --key ... --json`、resumeは `t3 workflow resume <id> --json`。
- 追加で初期のvalidate実行（3件）も成功。run repositoryには `autonomous/workflow_onend_cleanup_snapshot.jsonl` を保持。

## 3. 実行上の注意
- `~/.t3/workflows/engawa-autonomous-research.ts` はT3サーバが自動ロード。変更時はversion bumpが必要（現在 v1、未完了runなし）。
- `research-cycle` / `readonly-triage` の実エージェント実行は**未実行**（今回の検証はモックのみ）。実行時はOpenCode Goモデル利用・GPU予算確認・worktree隔離・停止確認が必要。
- モック実行は `research/multi-character-dialogue/autonomous/mock_workflow_test.py` で再現可能。Windows PowerShellから直接 `--input` JSONを渡すとquoteが落ちるため、Python `subprocess.run([exe, bin.mjs, ...])` で引数配列を渡している。
- 全体予算: GPU 12.10/80 CU使用（残67.90、残高258.97）、トークン measured 3,975,149/1B。検証時GPU/有料API消費0。
