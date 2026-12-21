# API_COST_REPORT — Stage A2

- 有料API呼び出し: **0回 / $0**（DeepSeek API・OpenAI API・Gemini API等、一切未使用）
- 追加購入: 0、有料データ購入: 0、GPUはColabの許可済みCU枠のみ
- すべての「API換算費用」は**オフラインproxy**であり、実際の請求・実APIレイテンシではない。

## 1. 換算方法
Stage A `cost_model.py` と同じ保守的単価を使用:
- 入力 cache-miss $0.15 / 1M tokens（A2は全入力をcache-miss扱い）
- 出力 $0.60 / 1M tokens
- FX 165円/USD
- `proxy_yen = ((tokens_in * 0.15 + tokens_out * 0.60) / 1e6) * 165`

## 2. 実測トークンからの proxy（詳細は `TOKEN_USAGE_LEDGER.json`）
- 教師会話生成（Qwen3-8B, 4,032会話）: 入力 1,650,408 / 出力 458,804 → **約86.3円**（全入力miss扱いの保守的上限。実際は0円）。
- 追加生成（unseen/turn-taking/no-persona）: 入力 186,388 / 出力 75,046 → 約12.0円 proxy。
- replan教師ラベル（576遷移）・独立Judge（Qwen2.5-14B 180件）・実況（accelerated virtual 10h + rendered 2h + realtime 30min）のトークンとproxyは `TOKEN_USAGE_LEDGER.json` および `commentary_analysis.json` に記録。
- 実況のAPI換算（オフラインproxy）: 1仮想時間あたり約0.76〜0.96円（方式により差）。10時間仮想で約8〜9円 proxy。ただしactual API calls 0。
- **総proxy**: **?120.3?**?????2,381,931 ? $0.15/1M + ??619,622 ? $0.60/1M = ?$0.729 ? 165??Judge????????????????????miss?????????0??（あくまで保守的換算。実際の支払額は0円。）
- Stage A の fake SSE 見積（E: 5.48円/10min、A: 14.06円/10minなど）はテンプレート＋fake SSEの推定であり、A2の実生成トークンとは前提が異なる。直接比較しない。

## 3. 1回APIで複数キャラ会話を生成する設計への示唆
- deepseek等の実APIでは1回の呼び出しで複数話者・複数ターンをJSON生成する方が、話者ごとに別呼び出しするより呼び出し数・入力プロンプト重複を削減できる。A2の教師生成でも1回のJSON出力に4〜6行を含める方式を採用。
- ただし実況の先読み＋再計画では出力トークンが増える（A2 proxyでsequential比+22%程度）一方、画面変化への追従・stale削減が期待される。A2の実測ではlookaheadのキャッシュ的中率が低く（17/120、E 3/120）費用対効果は限定的だったため、実運用前に予測・プロンプト改善が必要。
- 既存製品の予算保護（UnifiedBudgetGuard等）は未変更。旧「毎分2回・月額500円」目標はA2研究では適用していない。

## 4. 未確認
- 実DeepSeek APIの請求・prompt_cache_hit_tokens・実P50/P95レイテンシは未検証（Stage B/有料API承認待ち、0回/$0）。
- 実機のネットワーク・端末電力・TTS費用は未計測。Irodori-TTSは対象外。
