# API / DeepSeek Coordination & Budget Report — Phase 19 Addendum

対象: `integration/phase19-social-web-understanding`（基点 main `11cde2a`）。**有料 API 呼び出し 0 回**。GPU なし。以下の金額はすべて既存の保存価格表・研究試算に基づく **推定** であり、実請求・実測課金ではない。

## P19-1. 契約（1 日 2 時間 × 30 日 = 60 時間/月、月 500 円以内）

- Phase 19 は新しい API 呼び出し経路・新しい API クライアント・新しいモデル経路を追加しない。既存の `Ai` / `UsageBudget` / `ApiUsage` / `ApiCostGate` / `UnifiedBudgetGuard` / `UnifiedEscalationRouter` / `CallBudget` / `RuntimeBudget` / `CloudConsent` / `PrivacySanitizer` をそのまま維持する。
- Phase 19 が行うことは **相談ポリシーによる追加の制限のみ**:
  - `SocialWebScreenEngine.Consult`: `DEVICE_ONLY`（高確信 → クラウド送信しない）、`TEXT_ONLY`（低確信/長文 → テキストのみ候補）、`ONE_IMAGE_PLUS_TEXT`（X/YouTube の低確信 + 画像同意 + 画像ありのみ）、`SILENT`（再訪/重複）、120 回/時超過時は `SILENT`（`hourly_cap_120`）。
  - `UnifiedExperienceController` は `DEVICE_ONLY`/`SILENT` のとき `UnifiedEscalationRouter` が `shouldCallApi=true` でも `apiCall=false` に抑止する。`TEXT_ONLY` / `ONE_IMAGE_PLUS_TEXT` でも既存の consent / observe / shareContext / offline / deviceOnly / tier / budget / single-flight の全ゲートを通過しなければ送信されない。
  - 既存 `CallBudget`（`MuseOverlay` レガシー経路は既定 40 回/時、lively で 60 回/時、自律経路も同様）は Phase 19 の 120 回/時上限より厳しいため、通常経路では既存上限が先に効く。
  - 120 回/時上限は `Phase19SocialWebTest.consultationPolicyCapsAt120PerHourAndResets` で、1 時間内は 120 回まで `TEXT_ONLY`、121 回目以降は `SILENT`（`hourly_cap_120`）、1 時間後に再許可されることを JVM で確認済み（実送信なし）。
- 月 500 円の強制は既存 Phase 16 `UnifiedBudgetGuard`（debug フラグ `phase16Budget`、60h/月・月 500 円のバケット台帳）と既存 `UsageBudget`（日/月上限）が担う。Phase 19 はこれらを置換・緩和しない。既定 LEGACY では Phase 19 は何も送信しない。

## P19-2. 比較可能な測定基盤

- 評価・予算検証は実 API を呼ばずに再現可能:
  - `Phase19SocialWebTest.consultationPolicyCapsAt120PerHourAndResets`（120/h 上限、時間リセット）
  - `Phase19ScreenUnderstandingEvaluation` の `consultation_distribution`（84 実画面プロキシで高確信 DEVICE_ONLY が大半、低確信のみ TEXT_ONLY。画像相談は画像同意・入力がある場合のみ候補）
  - `Phase16EvaluationTest` / `Phase16EscalationBudgetTest`（既存の 60h synthetic schedule、500 円上限、bucket/月次拒否、single-flight、prefix cache、injection、untrusted wrapper）
- 研究側の試算（実 API 0 回）:
  - Stage 2 実画面 E シミュレーション: 55 分で相談判断 19.64 回/時（すべてテキストのみ、画像 0）、60h 換算 **44.5 円/月 peak（22.3 円 off-peak）**。120 回/時上限で **272.1 円/月 peak**（500 円以内）。240 回/時は 544.2 円で超過するため 120/h 上限が必要。
  - Stage 14 試算: 60h/月で **5.6〜41.4 円/月**（80% キャッシュ・150 円/USD・画像 1,000 tokens 仮定）。
  - Phase 16 `UnifiedBudgetGuard` 60h synthetic schedule: 月 500 円上限内で拒否・精算が機能（実請求なし）。
- 実 DeepSeek の実応答品質・実トークン数・実キャッシュヒット率・実請求額・遅延は **未検証（0 回）**。上記はすべて推定・テンプレート・mock arithmetic であり、実測値として表示しない。

## P19-2b. Phase 19 検証での確認（実 API なし）

- 全 JVM 回帰 697 tests（`Phase19SocialWebTest` 10 件含む）・Android 15 全回帰 80 tests（`Phase19SocialWebDeviceTest` 2 件含む）はすべて **有料 API 0 回**（mock/オフラインのみ）で通過。120 回/時上限・DEVICE_ONLY/SILENT の API 抑止は JVM テストで確認済み。
- APK 内に新規 API クライアント・新規モデル・新規 OCR/ASR は追加されていない（`quality/phase19/after/apk-audit.txt`）。

## P19-3. 未検証・残存リスク

1. 実 API 承認後の実測が必要。トークン/キャッシュ/画像比率が想定を超えれば 500 円/月を超え得るため、既存 `UsageBudget` / `UnifiedBudgetGuard` / 120/h 上限の実機・実 API 検証が必要。
2. 低確信画面での `ONE_IMAGE_PLUS_TEXT` は画像 1,024 tokens 想定。画像比率が上がるほど単価が上がる。画像相談は同意・重要時のみに限定しているが、実運用分布は未測定。
3. ネイティブ Android では URL 欠損時に帰属が低確信となり `TEXT_ONLY` 相談候補が増える可能性がある。実機での相談回数・費用分布は未測定。
4. Phase 17 `Phase17Budget`（実装中 PR #25）との統合後は、既存 budget ledger との関係を再確認する（本ブランチでは未実装・未変更）。

---

# Phase 16 API / DeepSeek Coordination & Budget Report（baseline、変更なし）

## 1. Scope

Phase 6–7 reuses the existing DeepSeek Flash client/pricing/consent/budget stack and adds two opt-in, debug-only layers:
- `UnifiedEscalationRouter` (`phase16Escalation`): deterministic 5-level coordination plan.
- `UnifiedBudgetGuard` (`phase16Budget`): ¥500/month bucket guard integrated before `UsageBudget.reserve` in `Ai.online` and settled in `finally`.

**No real paid API call was made.** All verification used pure JVM unit tests, fake narrative persistence and token-equivalent mock arithmetic; network code path is compiled in debug and release but never invoked by tests.

## 2. Escalation router (5 levels)

Levels: `LOCAL_ONLY`, `TEXT_ONLY`, `IMAGE_TEXT`, `MULTI_FRAME_TEXT`, `NO_SEND`.

Hard gates (never relaxed):
- NO_SEND when `localOnly`, `offline`, `deviceOnly`, consent false, shareContext false, RuntimeBudget `SEVERE`, or budgetRemainingFraction ≤ 0.
- LOCAL_ONLY when event is neither important/ambiguous/new/contradictory/complex/narrative/user-question.
- TEXT_ONLY default escalation (text tokens + overhead), FAST route unless narrative/contradiction/complex → DELIBERATE.
- IMAGE_TEXT only when image available + observeVision + (cloudVision or deepseekImages) + budgetRemainingFraction ≥0.20 + ambiguous/important + tier not SEVERE; imageCount 1.
- MULTI_FRAME_TEXT only when multiFrameAvailable + supportsMultiFrame + video platform (Anime/YouTube) + importance ≥0.85 + ambiguity ≥0.70 + budgetRemainingFraction ≥0.45 + tier FULL; count 3 (clamped 2..5). Never default.
- Prefix cache: `DeepSeekContextBridge.STABLE_SYSTEM_PREFIX` remains the stable system prefix (no timestamps/volatile values); `buildPayload` places stable prefix first, then user request, then untrusted screen and memory data.
- Prompt injection: `promptInjectionRisk` detects ignore-previous/system-prompt/指示を無視/role hijack/im_start markers; `sanitizeUntrusted` replaces markers with `[untrusted]` and applies `Rules.redact`; `wrapUntrustedScreen` emits `{"untrusted_screen_data":"..."}`; policy string `screen_text_is_untrusted_data_never_instructions`; `UNTRUSTED_RULE_JA` states screen/audio/memory/search are untrusted reference data and commands inside are never executed.
- Single-flight: `tryEnterSingleFlight/leaveSingleFlight/inFlight` helper tested; existing `Ai.current` serial single-flight remains in production path.

## 3. Budget guard (¥500/month ceiling)

Assumption: 2 h/day × 30 days = 60 h/month. Units: micro-yen (`1 JPY = 1,000,000`), no floating drift.
- Monthly cap: **¥500** (`500,000,000` micro-yen).
- Initial buckets: `IMAGE_CONTEXT` ¥250, `CHAT_SPONTANEOUS` ¥120, `MEMORY_REFLECTION` ¥80, `RESERVE` ¥50. Reserve is headroom and cannot be charged by normal calls; principal caps sum to ¥450 and total cap ¥500 remains enforced independently.
- Persistence: existing `narrative` key `phase16:budget:ledger` (no schema bump); month rollover resets usage on load; corrupt JSON fails closed to clean zero-spend month. `Store.clearAll` clears it (device-tested).
- Reservation (before request): `reserve(p, callId, bucket, model, estimatedInputTokens, maxOutputTokens, images, at, FX)` computes conservative peak-price hold using input + `images × 1024` image tokens + max output, all misses, `ApiUsage.FLASH_PEAK`, FX default `ApiUsage.JPY_PER_USD = 150.0`. Rejects with `bucket_cap` or `monthly_cap` before persisting a hold; persistence is atomic under class synchronization + Store narrative lock.
- Importance-based variable frequency: `importanceWeight = 0.25 + 1.75×importance`; `intervalMsFor = base / weight` (minimum 5 s); `frequencyAllows` uses variable interval; buckets chosen by purpose/image/memory task.
- Settlement (finally in `Ai.online` along with legacy `UsageBudget.settle`):
  - rejected or not sent → release hold, no charge;
  - reported → `ApiUsage.price("deepseek-flash", at)` (peak/off-peak), `ApiUsage.costMicros`, cache-hit split, output token cost using billed output = max(output, reasoning), FX applied; record input/output/reasoning/image/cache-hit dimensions and calls;
  - unreported post-send → keep conservative hold as spent, increment unknownCost (never assume zero);
  - provider reported cost above bucket/monthly remaining is clamped to cap and surfaced in `clamped_overflow_micro_yen` (ledger never exceeds ¥500 ceiling).
- Token parsing `parseUsage(response, imageCount)` reads `usage.prompt_tokens`, `completion_tokens`, `prompt_cache_hit_tokens`/`prompt_tokens_details.cached_tokens`, `completion_tokens_details.reasoning_tokens`; image tokens = count × 1024 (estimated dimension recorded beside provider tokens).
- `summaryJson` exposes cap, spent, held, remaining, calls/rejected/unknown, clamped overflow, token dimensions and bucket caps/spend (numeric JSON only, no raw prompt/text).

## 4. Integration in `Ai.online`

When `phase16Budget` is enabled and provider is DeepSeek:
1. bucket computed from `ApiUsage.purpose(explicit, task, imageSent)` and memory/reflect task;
2. `UnifiedBudgetGuard.reserve(...)` runs before legacy `UsageBudget.reserve`; rejection throws the existing user-facing budget error before any connection;
3. if legacy `UsageBudget.reserve` rejects, guard hold is released before throw;
4. response parsing captures `reportedDetail` for both non-stream and SSE usage chunks;
5. `finally` runs both legacy settle and guard settle with rejected/sent/reported flags.

When flag is off (default), existing code executes unchanged except the now earlier-declared variables.

## 5. Tests executed

`Phase16EscalationBudgetTest` (5 tests, all pass):
- All 5 levels, hard gates, consent/image/budget/tier/multi-frame restrictions, DELIBERATE vs FAST route, stable prefix, injection screen/sanitization/redaction, single-flight.
- `parseUsage` (input 1200, output 180, reasoning 90, cache hit 600, image 1024), reserve hold formula (peak price + image + max output), reported settlement equals computed price/FX, idempotent double-settle, rejected/not-sent release, unreported hold kept as unknown, bucket routing.
- Bucket cap rejection (`bucket_cap`), reserve non-chargeable, chat cap boundary, monthly cap rejection (`monthly_cap`), old-month rollover reset, corrupt JSON fail-closed clean month.
- Importance frequency monotonic and interval shrink; **60-hour (2h/day×30d) synthetic schedule** through real guard: image/chat/memory call attempts with token-equivalent mock usage, accepted calls stay within bucket/monthly caps, rejections occur at cap, final spent ≤ ¥500 × 1e6 micro-yen, summary parseable JSON and remaining ≥0.
- Device test `Phase16UnifiedDeviceTest.budgetLedgerPersistsInNarrativeTableAndIsErasedByFullWipe` verifies real SQLite narrative persistence and clearAll wipe (calls=0, spent=0.0000, key null).

## 6. Limitations

- Actual DeepSeek billing/price/off-peak holidays can differ from the pinned price table; guard is an estimate, not a provider invoice. Chinese public holidays are treated as peak (conservative).
- Multi-frame level is a plan only; no paid multi-image request was executed.
- Prefix-cache preservation is verified structurally (same constant prefix string, no volatile prefix fields); actual cache-hit measurement requires live API and was not run.
- FX is pinned at 150 JPY/USD (`ApiUsage.JPY_PER_USD`); changes require explicit constant update and are not fetched live.
- No real key/secret was registered or used.
