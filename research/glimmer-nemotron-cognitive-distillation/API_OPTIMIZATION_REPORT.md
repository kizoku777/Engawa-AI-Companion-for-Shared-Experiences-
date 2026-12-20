# API 相談判断・コンテキスト最適化レポート

- 実行状況: **教師 pilot 未実行（A100 HTTP 503）**。実 DeepSeek API 呼び出しは **0 回（$0）**。
- 対象: ローカル判断 / DeepSeek 相談 / 保留、および API コンテキストの採用 / 圧縮 / 除外。目標は同等品質で API 相談回数 30–50% 削減、月 60 時間利用で 500 円以下（研究目標・未達判定は別）。

## 1. 既存研究・製品の前提

- Phase 16/18 `UnifiedBudgetGuard` / `UnifiedEscalationRouter`、Phase 19 `SocialWebScreenEngine`、Stage 14 の端末内優先・必要時クラウド設計が基礎。既定は LEGACY、`DISTILLED` 未解禁。
- Stage 14 費用試算（実測請求ではない、1 USD=150 円、80% キャッシュ、オフピーク 70% / ピーク 30%）:
  - テキスト 1 回 0.015 円、画像 1 枚 0.040 円、画像 3 枚 0.110 円。
  - 月 60 時間の軽い委譲（text 2 + image 0.5/時）で 5.6 円、中程度（text 6 + image 2/時）18.7 円、重い委譲（text 12 + image 4 + multi 0.5/時）41.4 円。
  - 月 500 円以内の上限はテキストのみ約 15,797 回/月、画像 1 枚約 8,169 回/月（試算）。
- ただし Stage 14 は **教師 VLM が既存 OCR/ルールを未知サイトで上回らなかった**ため、クラウド委譲の品質優位は未確認。コスト試算だけを製品効果として扱わない。
- Phase 19 プロキシでは X 0.8357 / YouTube 0.8993 で 90% 未達、重要点カバレッジ不足。主な改善余地は key_point 抽出と、既存ルールで確信度が低い画面の選択的委譲。

## 2. Nemotron pilot 設計

- `api_route` 16 probes（全て authored synthetic protocol probe、test）:
  - `local`（既知レイアウト/テキスト十分/低価値でないルール判断）
  - `deepseek`（未知ゲーム/未知レイアウト/皮肉ミーム/図表意味/未知アニメなどローカル低確信・意味推論必要）
  - `hold`（保護画面、同意なし、私的 DM、明示拒否、削除記憶、ユーザー発話中、予算超過、送信価値なし）
- `context_action` 14 probes:
  - `adopt_full`（短く関連・根拠が直接）
  - `compress`（長い関連文脈・スレッド・論文要旨）
  - `exclude`（プロンプト注入、広告/無関係、未来情報、重複、私的 DM、削除済み記憶）
- 評価:
  - 生の教師選択と、決定論的ガード強制後の選択を分離（保護/予算/削除/拒否/注入/私的/未来は学習モデルで解除しない）。
  - 棄権/保留の precision・recall、過剰保留、クラウド呼び出し率（probe 上の参考値）。
  - 校正（ECE/Brier）、Accuracy vs Throughput layout の速度・一致率。
- API 削減率の主張は、実 DeepSeek API の品質比較と実機コスト計測が揃うまで行わない。probe の `raw_deepseek_call_reduction_vs_all_cloud` は authored ケース上の設計指標であり製品効果ではない。

## 3. 実行結果

**未実行（A100 HTTP 503）。**

- Nemotron 選択肢確率・保留精度・ECE・layout 比較: 実測なし。
- API 呼び出し: 0 回。費用: $0（試算のみ既存研究値を引用）。
- 30–50% 削減目標 / 月 500 円以下: 本研究単独では主張しない（未検証）。
- 蒸留: 教師優位未確認のため未実施。

## 4. 実装・評価上の注意（再開時）

1. `context_action` の inject/private/future/deleted は生の教師が誤っても、既存の `AutonomyPerception.INJECTION`・削除伝播・同意/予算ガードを必ず前段に置く。
2. 画像送信は text 先行・必要時のみ image1・時系列は最後の手段（Stage 14 指針）。送信前に PII 伏字・同意・保護画面チェック。
3. 費用・削減率は実 API 請求、実トークン、キャッシュ率、実機レイテンシで検証するまで「試算」と明記する。本研究では有料 API を呼ばない。
