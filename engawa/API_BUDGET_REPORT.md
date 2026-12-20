# API Budget Report — Phase 8（2h/日 × 30日 = 60h/月、≤ 500 円）

対象: `integration/unified-engawa-experience` の `UnifiedBudgetGuard` / `UsageBudget.reserveFor` / `Ai.online`
既定: **`unifiedBudgetGuard` は OFF**。有料 API 呼び出しは本ブランチ作業で **0 回**。以下の金額はすべて保存済み価格表に基づく**推定値**であり、請求実績・実測課金ではない。

## 1. 前提と価格表

- 想定運用: 2 時間/日 × 30 日 = **60 時間/月**、DeepSeek 合計 **500 円/月**以内。
- 使用モデル経路: 既存の `deepseek-flash`（`ApiUsage` の保存価格表 `deepseek-flash@2026-12-16`）。
  - peak: キャッシュヒット入力 $0.006 / 1M、キャッシュミス入力 $0.30 / 1M、出力 $1.20 / 1M
  - off-peak: 上記の半額（$0.003 / $0.15 / $0.60）
  - 換算: **150 円/USD**（`ApiUsage.JPY_PER_USD`）
- これらはアプリ内の推定用定数であり、2026-12-20 時点の保存値。実際の請求額・キャッシュヒット率・トークン数は DeepSeek の応答 usage と既存 `UsageBudget`/`ApiUsage` の精算経路で扱う。

## 2. 60 時間/月の参考コールミックス（推定）

`UnifiedBudgetGuard.estimateMonthly(500, cacheHitRate)` の既定ミックス。合計 **39 コール/時間**、60 時間で **2,340 コール/月**（推定）。

| 用途 | コール/時間 | 入力トークン/コール | 出力トークン/コール |
|---|---:|---:|---:|
| screen_image | 8 | 2,200 | 420 |
| screen_text | 16 | 900 | 300 |
| spontaneous | 5 | 700 | 80 |
| chat | 6 | 1,100 | 270 |
| memory | 2 | 500 | 150 |
| reflect | 2 | 900 | 400 |

- 入力トークンのうち `cacheHitRate` の割合がヒット単価、残りがミス単価で計算。出力は常に出力単価。画像入力の追加トークンは `screen_image` の入力トークンに含めた想定。
- 参考: Stage 12 / Social & Web 研究の API 費用試算（`research/stage12-japanese-humor/API_COST_ESTIMATE.md`, `research/social-web-understanding/API_COST_REPORT.md`）は別のコールミックス・別前提（80% キャッシュ時、light 15.4 / moderate 30.9 / heavy 69.7 円/月など）であり、本表とは前提が異なる。いずれも 500 円/月に対し十分な余裕がある。

## 3. 推定結果（`UnifiedBudgetGuard.estimateMonthly` の計算値）

| キャッシュヒット率 | peak 推定 (円/月) | off-peak 推定 (円/月) | 500 円/月に対する余裕 |
|---:|---:|---:|---|
| 0% | 243.05 | 121.53 | あり（最悪ケースでも 500 円未満） |
| 50% | 183.65 | 91.83 | あり |
| 75% | 153.95 | 76.97 | あり |
| 80% | 148.01 | 74.00 | あり |
| 90% | 136.13 | 68.06 | あり |

### 75% キャッシュヒット時の用途別内訳（peak、円/月 推定）

| 用途 | 推定 (円/月) |
|---|---:|
| screen_image | 48.88 |
| screen_text | 62.14 |
| spontaneous | 6.82 |
| chat | 22.22 |
| memory | 3.96 |
| reflect | 9.93 |
| **合計** | **153.95** |

- **テスト検証:** `UnifiedBudgetGuardTest.sixtyHourMonthlyEstimateStaysUnder500YenEvenAtPeakWithoutCache` が 60.0 時間、39.0 コール/時間、6 用途、peak 75% が 100〜500 円、off-peak < peak、0% peak < 500 円、`yenToMicros(500) = 3,333,333` を検証している。
- 留意: 上記は **1 活動あたり 39 コール/時間という想定ミックス**での計算。実運用で画像送信が多い・長い会話が多い・キャッシュが効かない場合は超過し得るため、ランタイムガードと既存の使用量監視が必要。

## 4. ランタイム予算ガード（`unifiedBudgetGuard` ON 時のみ）

`Ai.online` の DeepSeek 予約直前に `UsageBudget.reserveFor(...)` を呼ぶ。OFF のときは既存 `UsageBudget.reserve(...)` のまま（挙動不変）。

1. **上限の切り詰め（引き上げはしない）**
   - 月上限 = `min(既存月額上限 (既定 1000 cents = $10), UnifiedBudgetGuard.monthlyTargetMicros(store))`
   - 日上限 = `min(既存日額上限 (既定 100 cents = $1), UnifiedBudgetGuard.dailyTargetMicros(store))`
   - 月目標の既定は **500 円**（`unifiedMonthlyYen` が 1..500 の範囲で設定されていればその値、0 以下・未設定は 500）。日目標は月目標 / 30 日（500 円なら **16.67 円/日**、micros で 111,111）。
2. **優先度制御（`UnifiedBudgetGuard.evaluate`）** — 残予算比率（日・月の小さい方）に応じて**自動呼び出しだけを抑制**する。手動チャットは予算が残る限り維持。
   - 残 25% 未満: 低優先度の自動呼び出し（`spontaneous`・`memory`、または重要度 < 0.55）を `DEFER_LOCAL`。
   - 残 40% 未満: 自動の `memory` / `reflect` で重要度 < 0.7 を `DEFER_LOCAL`。
   - 残 10% 未満: 自動呼び出しはすべて `DEFER_LOCAL`、手動チャットのみ `ALLOW`。
   - 残 0%: `DENY`（`budget_exhausted`）。
   - 同意撤回・オフライン: `DENY`。画面消灯・熱 `SEVERE`（`PowerManager` の `isInteractive()` と `RuntimeBudget.rawTier(...)` から取得）: 自動は `DEFER_LOCAL`、手動は `DENY`。
   - 重要度: `observe` 画像あり 0.65 / 画像なし 0.45、`think` 0.55、`reflect` 0.40、`memory` 0.35、`chat` 0.90。
3. **安全性の優先:** このガードは既存の同意・オフライン・画面消灯・熱・停止・プライバシー境界を**バイパスも緩和もしない**。予算ガードは呼び出しを拒否/延期する方向にのみ作用する。
4. **テスト検証（`UnifiedBudgetGuardTest`）:** 低優先度自動呼び出しの抑制（25%/10%/40% 閾値）、20% での重要画面呼び出し許可、手動チャットの 5% での維持、残 0% 拒否、同意撤回/オフライン/画面消灯/熱 SEVERE が予算より優先すること。

## 5. 未検証・残存リスク

1. **実測課金なし:** 有料 API 0 回のため、実トークン数・実キャッシュ率・実請求額は未測定。推定値は参考ミックスに依存する。
2. **画像・長文会話:** 画像送信（1 回あたり入力 +2,200 トークン想定）や長い画面テキスト、追加のツール出力があると 1 コール単価が上がる。ガードは予約時に `estimate(input, output)` で都度コストを見積もるが、見積式・保存単価が実価格とずれた場合は 500 円を保証しない。
3. **価格・キャッシュ変動:** 保存価格表 (`ApiUsage`) は 2026-12-16 時点の peak/off-peak 単価。価格改定やプロバイダ側のキャッシュ挙動変更は未検証。
4. **実機・通知:** `PowerManager` の熱状態・画面消灯連携は JVM ではモック/引数検証のみ。Android 実機での 60 時間連続運用・予算ガードの実動は未検証。
5. **月境界・タイムゾーン:** 既存 `UsageBudget` と同じく `LocalDate.now()` / `YearMonth.now()` の端末ローカル日付に依存する。タイムゾーン変更時の境界は未検証（既存仕様を継承）。
6. **既定 OFF:** `unifiedBudgetGuard` を有効化しない限り 500 円/月への切り詰めは適用されない。有効化・既定化はオーナー判断。
