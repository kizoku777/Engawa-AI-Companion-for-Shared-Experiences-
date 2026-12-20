# Phase 17 API 予算レポート（DeepSeek Flash・月 500 円以内）

- **実装:** `Phase17Budget.java`（計画・コスト計算・`canSpend` ゲート）
- **再利用:** `ApiUsage` の既存価格表（`deepseek-flash@2026-12-16/peak` / `off-peak`、`JPY_PER_USD = 150.0`）、既存 `Ai` / `UsageBudget` / `CallBudget` の single-flight・reserve/settle・使用量ログ・同意経路。**新しい API クライアントや二重課金経路は追加していない。**
- **実績:** 有料 API 呼び出し **0 回**（全テスト・検証・モック再生を含む）。GPU 使用 0。

## 1. 前提（2 時間/日 × 30 日 = 60 時間/月）

| 項目 | 既定値 | 根拠 |
| --- | ---: | --- |
| モデル | `deepseek-flash` | 既存 `Ai` / `DeepSeekProtocol` のモデル |
| 月上限 | 500 円 | 要件 |
| 月間利用時間 | 60 時間 | 2h/日 × 30 日 |
| 1 回あたり入力（キャッシュミス） | 6,000 tokens | ペルソナ/文脈/想起/指示の想定 |
| 1 回あたり入力（キャッシュヒット） | 2,000 tokens | 固定システムプレフィックス分 |
| 1 回あたり画像入力 | 1,500 tokens（画像あり時） | 画像トークンはキャッシュミス入力として課金 |
| 1 回あたり出力 | 300 tokens | 短い発話/JSON |
| 1 回あたり推論（reasoning） | 0 tokens | `deepseek-flash` の think/reflect は thinking 無効を維持（有効時は出力として加算） |
| 為替 | 150 円/USD | 既存 `ApiUsage.JPY_PER_USD` と同一 |
| 安全バッファ | 20% | 価格・トークン・FX 変動の余裕 |
| 目標呼び出し | 17 回/時間 | 自動的に上限内へ clamp |

- 価格（2026-12-16 時点の既存テーブル）: peak = キャッシュヒット $0.006 / ミス $0.30 / 出力 $1.20（per 1M tokens）。off-peak は半額。
- 計算式（`Phase17Budget.costYen`）:
  `入力ミス + 画像トークン` をミス単価、`キャッシュヒット` をヒット単価、`出力 + 推論` を出力単価で合算 → マイクロ USD → × 円/ドル。worst は peak、typical は off-peak で算出し、双方に 20% バッファを掛ける。

## 2. 既定プラン（`Phase17Budget.defaultPlan()` の実測出力）

| 指標 | 値 |
| --- | ---: |
| worst 円/回（画像込み・peak・+20%） | **0.47196 円** |
| typical 円/回（画像込み・off-peak・+20%） | **0.23598 円** |
| 月上限内の最大呼び出し数 | **1,059 回/月** |
| 最大呼び出し/時間（60h で割る） | **17 回/時** |
| 計画呼び出し/時間 | **17 回/時** |
| 計画呼び出し/月 | **1,020 回/月** |
| 計画 worst 月額 | **481.40 円**（≤ 500 円） |
| 計画 typical 月額 | **240.70 円** |
| 上限到達時の最大 worst 月額 | **499.81 円** |
| `withinCap` | **true** |

- 予算配分（上限 500 円に対する計画枠）: 通常会話 60% = 300 円、反省 15% = 75 円、ユーモア 10% = 50 円、内輪ネタ 5% = 25 円、予備 10% = 50 円。
- `Phase17Budget.canSpend(store, purpose, inputTokens, outputTokens, reasoningTokens, image, now)` は当月の `api_usage` 行（`Store.usageRows(month)`）から既存支出を集計し、worst 価格 + 20% バッファで月上限と目的別配分（+予備）を検査する。未報告コールは `reserved_micros` を保守的に計上し 0 と仮定しない。例外時は false（fail-closed）。
- 単体テスト `Phase17PureIntegrationTest.budgetCostIncludesInputCacheImageOutputReasoningAndFx` で、入力ミス 1M = 45 円、キャッシュヒット 1M = 0.9 円、出力 1M = 180 円、推論=出力換算、画像=ミス入力換算、FX 比例、希望回数過多時の自動 cap、画像なし時の最大回数増加を確認。
- 端末テスト `Phase17DeviceTest.budgetGateIsConservativeAndZeroPaidCallsWereMade` で、空使用量では許可、当月 520 円相当の使用量行があると `canSpend` が false になることを確認。

## 3. Phase 17 からの API 呼び出し方針

- 記憶検索、重要度、反省候補、ユーモア判断、内輪ネタ、発話/沈黙、感情・身体反応はすべて端末内（ルール/小型判定/構造化仮説）で処理する。
- 既存の `AutonomyHost.model().think` は従来どおり 1 回の呼び出しのみで、Phase 17 はそのプロンプト末尾に参考情報を追記するだけ（呼び出し回数を増やさない）。
- `reflect` の既存 DeepSeek 経路は変更していない。Phase 17 独自の DeepSeek 委譲（戦略 D のユーモア候補・反省の反省委譲）は **実装・呼び出しとも 0 回**。`phase17DeepSeekHumor` は既定 false で、仮に true でもモック候補以外は送信しない。
- 実 DeepSeek 品質評価（モデル比較・レイテンシ・実際のトークン分布）は本タスクの範囲外（有料 API 0 の制約）。

## 4. 限界

- 価格表・為替（150 円/USD 固定）・トークン数は前提/既存テーブルに基づく推定であり、実際の請求額・カード手数料・税・為替変動を保証しない。
- 画像トークン数は固定 1,500 と仮定しており、実際の画像サイズ/解像度で変動する。
- 20 時間/日など 60 時間/月を超える利用や、deepseek-flash 以外のモデル、thinking 有効化は既定プランの範囲外。
- 予算ゲートは補助であり、実際の送信・単一飛行・予約/精算・使用量ログ・同意は既存 `Ai` / `UsageBudget` / `CallBudget` 経路が最終責任を持つ。
