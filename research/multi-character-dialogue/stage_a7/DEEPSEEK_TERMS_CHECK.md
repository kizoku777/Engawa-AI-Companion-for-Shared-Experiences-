# DeepSeek / OpenCode Go 利用条件・学習利用確認メモ（2026-12-23 JST）

## 確認した事実（公開情報、確認日 2026-12-23）
- OpenCode Terms of Service（https://opencode.ai/legal/terms-of-service）:
  - ユーザーは Input の所有権を保持し、**Output の所有権もユーザーに帰属**する（"You keep ownership of your Input and you own the Output"）。
  - OpenCodeはContentをサービス提供・法令遵守・規約執行・安全維持のために利用する。未払いアカウントではサービス改善に利用され得るが、Connected Service由来のContentは対象外。
  - 第三-partyモデル提供者の保持・学習条件はOpenCodeが制御しないため、Documentation/各モデルの条件確認が必要。
- OpenCode Go / Console privacy（検索結果および https://opencode.ai/docs/console/go の公開情報）:
  - Goの有料エンドポイントは request data で学習するものを**デフォルトでブロック**。Contributor/free系は例外（今回使用しない）。
  - DeepSeekモデルの保持は **0 days（ZDR agreementは月次更新、2026-12-31まで有効）** と記載。第三-party DeepSeek側の学習条件はConsole/契約文書での最終確認が必要。
  - T3/OpenCode Goは既存契約の研究・開発用途で使用し、**製品実行時APIとしての迂回運用はしない**（`DEEPSEEK_FIRST_RESEARCH_POLICY.md`）。
- 今回の生成: `opencode-go/deepseek-v4.1-flash` を既存OpenCode Go契約内で使用。**直接DeepSeek APIは0回/$0**（別途実費承認まで）。

## 本研究での扱い
1. 生成出力は **研究評価・プロンプト最適化・失敗分析用** に保存する。
2. **学習データ（SFT/DPO/蒸留）への利用は、OpenCode Go/DeepSeek側の学習利用条件を契約上確認できるまで保留**する。今回のStage A7サイクルでは出力を学習に使用しない。
3. 生成入力にはユーザーの実個人情報・秘密情報を含めない（合成シナリオのみ）。OpenCode agentは専用会話生成用・ツール拒否・空の一時workdirで実行し、開発リポジトリ情報や他会話履歴を混入させない。
4. T3/OpenCodeのwall time・tokensは **直接APIのレイテンシ/課金の実測ではない**。直接APIのusage・請求・キャッシュhitは未検証（BLOCKED）。

## 未確認・要承認
- DeepSeek提供者側の学習利用条件の契約文書（Console/DPA等）による最終確認 → 学習利用は保留。
- 直接DeepSeek APIの実費枠・実測latency/usage/cache/Android E2E → 別途承認まで0回。
- OpenCode Goの契約枠（レート/上限）は通常利用の範囲で実行し、制限回避をしない。
