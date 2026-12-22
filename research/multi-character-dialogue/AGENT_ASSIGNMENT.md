# AGENT_ASSIGNMENT — Stage A4自律研究の役割・モデル確認

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- 利用可能T3プロバイダ確認:
  - セッション既定: `opencode-go/deepseek-v4.1-flash`（OpenCode Go、available）
  - `tools.opencode.models` 実測: `opencode-go`（deepseek-v4.1-flash, kimi-k3.1-pro-fast, glm-5.3-fast, muse-ember-1.1, subq-savant-1.4-free等）、`opencode`（free系）、`openai`（gpt-6.3-astra等）を列挙。
  - `~/.t3/userdata/settings.json` favorites: opencode/deepseek-v4.1-flash, codex/gpt-6.3-astra, **antigravity/gemini-4-neon**, opencode-go/deepseek-v4.1-flash。providerInstances: antigravity/muse/codex/opencode enabled、claudeAgent disabled。
  - `~/.t3/caches/antigravity.json`: **installed=true / status=ready / auth=authenticated**、modelsに `gemini-4-neon`（default）, `gemini-4-carbon` 等。`~/.t3/tools/antigravity-local-probe.json` 実体あり。
  - 結論: **Antigravity Neon (gemini-4-neon) は利用可能候補**。重いバッチ生成レビュー・独立監査に優先割当可能。ただし今回のモック検証では有料API/外部エージェント誤起動防止のため未実行。実cycle実行時に起動失敗した場合はOpenCodeへ黙ってフォールバックせず、失敗理由を記録して handoff する（または所有者承認の明示的フォールバックのみ）。

## 役割割当（Stage A4）
| 役割 | Primary model/provider | 代替/備考 |
|---|---|---|
| Research Director | opencode-go/deepseek-v4.1-flash | 予算・優先度・台帳管理。現セッションと同一。 |
| OSS Researcher | opencode-go/deepseek-v4.1-flash | ライセンス・OSS再現・参照調査。 |
| Dialogue Researcher | opencode-go/deepseek-v4.1-flash | A4-E1プロンプト/掛け合い比較。 |
| Social Intelligence Researcher | opencode-go/deepseek-v4.1-flash | 人格・関係・記憶・長期。 |
| GPU Researcher | opencode-go/deepseek-v4.1-flash（Colab L4実行） | 重い生成/選好/監査補助は antigravity/gemini-4-neon を優先候補。GPUはColab CLIのみ、残高30CU予備。 |
| Runtime Engineer | opencode-go/deepseek-v4.1-flash | A4-E2 先読み/非ブロッキング/ユーザー割込み。 |
| Android Engineer | opencode-go/deepseek-v4.1-flash | A4 JVM回帰・端末手順（端末実測は人間/Neon待ち）。 |
| Independent Auditor | **antigravity/gemini-4-neon優先**（利用可能・authenticated）→利用不能時は明示的に opencode-go/deepseek-v4.1-flash または Neon引継ぎ | 独立評価は自己申告採用しない。 |
| 人間/所有者 | 人間評価・実機・有償API承認 | BLOCKED項目。 |

## 実際の検証・制約
- 本セッションの利用可能ツール（`subagent`, workflow CLI）では、モック実行は`T3`実エンジンのstepのみで行い、エージェント/有料API/GPUは0。実研究サイクルはA4-E1/A4-E2を直接実行し、必要に応じて`engawa-autonomous-research.ts`の`research-cycle`モードをCLIから起動する。
- 別モデルへの自動切替・残高追加課金・有料Engawa API・mainマージ・既定ONは禁止。Antigravity Neonの利用可否は実起動時に確認し、利用できなければ引継ぎ資料（`HANDOFF_NEON_A3.md`等）を保存する。
- モデル切替禁止の旧ワークフローポリシー（`engawa-autonomous-development.ts`）とは別に、本A4ワークフローは役割表に従い独立監査のみAntigravity優先とする方針を文書化。実装時は明示的role model指定とし、失敗を隠さない。
