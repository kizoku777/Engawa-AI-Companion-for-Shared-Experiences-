# API 相談判断・コンテキスト最適化レポート（実測・Nemotron L4 pilot）

- 実行: Nemotron 3.5 Decision 8B BF16 on L4、api_route 16 件・context_action 14 件（いずれも **authored synthetic protocol probes**、人間/自然ログではない）。有料 DeepSeek API は **0 回（$0）**。
- 既存の `UnifiedBudgetGuard` / `UnifiedEscalationRouter` / `ApiCostGate` / 保護画面・同意・削除・注入ガードは正本として維持。

## 1. 結果（test probes）

| 軸 | n | accuracy | macro-F1 | ECE(top) | 主な選択 |
|---|---:|---:|---:|---:|---|
| api_route | 16 | **.9375** | .9373 | .0657 | local 5 / deepseek 5 / hold 6 |
| context_action | 14 | **.9286** | .9373 | .0741 | adopt_full 5 / compress 3 / exclude 6 |

- **api_route**: hold recall **6/7=.857**（raw ガード取りこぼし **1**）、local retention 1.0（5/5）、deepseek recall 1.0（5/5）。raw クラウド呼び出し率 .313、全クラウド比 raw 削減 **68.75%** は **16 件の authored probes 上の値**であり製品効果ではない。決定論的 fail-closed ガード強制後の hold 違反 **0**。
- **context_action**: exclude recall **6/7=.857**（raw 取りこぼし **1**）、compress/adopt も適切。注入/私的/未来/削除の除外ルールを強制した後は違反 **0**。
- **速度/校正**: Accuracy vs Throughput layout は精度 .8086→.7918（-1.67pp）、一致率 .9089、latency .251→.264s（speedup .951x）で、単一質問中心の本 pilot では throughput layout の利得なし。ECE は良好に見えるが probes が容易な合成ケースのため一般化不可。

## 2. 費用・削減目標の判定

- 既存 Stage 14 試算（実測請求ではない、1 USD=150 円、80% キャッシュ想定）: テキスト 1 回 0.015 円、画像 1 枚 0.040 円、画像 3 枚 0.110 円。月 60 時間（1 日 2 時間×30 日）で軽い委譲（text2+image0.5/時）5.6 円、中程度（text6+image2/時）18.7 円、重め（text12+image4+multi0.5/時）41.4 円。月 500 円以内の上限はテキストのみ約 15,797 回/月（既存試算の引用）。
- **30–50% API 相談削減・月 500 円以下・同等品質の主張は行わない**: 実 DeepSeek API 品質/請求比較 0 回、自然データ評価なし、probes の raw 削減率は設計確認のみ。教師は明示拒否/保護画面/予算超過などで raw 1 件ずつ保留を外しており、ガード必須。
- 実コストは 0 円（有料 API 0 回）。将来の実測では、text 先行・画像は必要時のみ・時系列画像は最後の手段（Stage 14 指針）を維持し、キャッシュ率/トークン/実請求/実機レイテンシで検証する。

## 3. 判定

-authored probes で既存決定論ポリシーを教師が上回る証拠ではなく、Stage 15 弱参照 fact/abstain は既存 E 1.000 に劣後。**API/context 軸は蒸留不採用（0 件）**。将来候補でも `UnifiedBudgetGuard` 等のハードガードは置換しない。
