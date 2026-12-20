# 品質修復フェーズ / Release freeze（2026-12-21 更新）

## 現在の状況

- **公開リリース（0.6.0-preview 等）は引き続き凍結中。** オーナーの明示判断まで、公開・タグ作成・署名鍵の登録/変更・既定フラグの有効化を行わない。
- **Issue #21 の Android 15 回帰5件は修正・main 統合済み**（PR #22 `2c83d36`、PR #24 `11cde2a`）。main の製品基点は PR #24 マージ後の `11cde2a` 以降。Phase 15 の PII サニタイズ、deletion generation、tombstone、起動時回復、停止・同意撤回、旧ゲート既定は維持。
- **Phase 18/19 統合作業は PR #29（`integration/phase18-canonical-memory`）を唯一の統合候補として許可された範囲で実施中。** PR #28（記憶/schema v6）、PR #27（キャラクター/UX）、PR #25 の固有資産 `PersonalityEvolution` を取り込み済み。旧 PR #23 / #25 は直接マージせず、PR #23 の `PrivacySanitizer` 修正と PR #25 の必要部分のみ移植した。
- schema v6・Phase 18 記憶・キャラクター UX・PR #29 の P0 修正は、すべて **デバッグビルド限定の実験的オプトイン（既定 OFF）** であり、公開ビルドの既定機能ではない。通常ユーザー向け設定は追加していない。
- 独立監査 `research/core-product-acceptance-audit @ 87a2fd0` の P0 のうち、本 PR で解消可能なもの（MB-P0-01〜05, MB-P0-07）と音響ゲート、DUP-01〜11 の実行経路整理を実施。詳細な前後比較は [CORE_PRODUCT_INTEGRATION_REPORT.md](CORE_PRODUCT_INTEGRATION_REPORT.md)。

## 凍結範囲と許可範囲

- **引き続き停止:** main への直接 push、公開リリース・RC・タグ作成、署名鍵の登録/変更、公開ビルドでの実験フラグ既定 ON、通常ユーザー向けの新設定追加。
- **許可（PR #29 のレビュー・受入準備まで）:** P0 修正、回帰テスト、プライバシー/削除契約の維持、ドキュメントの実態整合、CI 緑化、レビュー対応。
- **本 PR に含めない:** YouTube/X/Web 内容理解 Method C の移植（Phase 19 担当）、GPU 研究（別担当）、有料 API による請求突合、実機 Motorola edge 40 での人間評価。
- 共有 worktree・他担当のセッション・他エミュレーター（`emulator-5596` / `emulator-5598`）は操作しない。専用エミュレーターは `emulator-5580`（Phase15QA）。

## PR #29 P0 修正の受入条件と検証状況

- [x] **MB-P0-01:** `AutonomyHost` へ `UnifiedExperienceController` / `UnifiedPerceptionRouter` / `SpontaneousEmbodiedRouter` / `SpontaneousSpeechIntegration` を一本化接続。`MuseOverlay` の重複コントローラーと `unifiedExperienceStep` を削除し、`autonomous()` 早期リターンは v3 経路のまま維持（バイパス解消）。device / deepseek 両モードの Android 統合テストで `PHASE16_UNIFIED` 実行を確認。
- [x] **MB-P0-02:** 実行時書込み経路を接続（`SharedExperienceMemory.record` / `MemoryCognitionBridge.runtimeHumor` / `ReflectionIntegration.reflect` / `HumorIntegration.recordUse` / `onFeedback` / `onExplicitReject`）。Android 統合テストで記憶・振り返り・ユーモア使用・明示拒否の永続化を両モードで確認。
- [x] **MB-P0-03:** PR #23 `PrivacySanitizer.addCardFindings` の電話番号直後 PAN 再スキャン修正と回帰テストを移植。
- [x] **MB-P0-04:** `PersonalityEvolution` を保持し `Phase17Coordinator` 経路で検証（Phase17 device/JVM テスト通過）。
- [x] **MB-P0-05:** 月 500 円契約を既定へ反映（`UsageBudget.DEFAULT_MONTHLY_BUDGET_CENTS=303`、保守為替 165 円/USD、`Ai.online` の DeepSeek ガード常時 ON、実残予算 `UnifiedBudgetGuard.remainingFraction` 連携、固定 `0.8` 削除）。有料 API 呼び出しは 0 回。
- [x] **音響ゲート:** 単一 `Stage11AcousticGate` へ再生音声可否と Silero VAD を実配線し、`UnifiedPerceptionRouter` と共有。`AcousticEventStateMachine` はテストソースのみへ移動。
- [x] **MB-P0-07:** 本書の古い事実記載（Issue #21 未マージ、schema v6/UI 凍結の矛盾）を現状へ更新。公開リリース凍結は解除しない。
- [x] **MB-P0-06:** 未解決のまま（Phase 19 / 別担当）。Method C 未移植、内容理解 90% 目標・実機人間評価・実 API 請求突合は未達であり、公開判定は **NO-GO 継続**。
- [x] **PR #29 ローカル回帰（オフライン、専用 Android 15 エミュレーター）:** JVM **150 suites / 805 tests / 0 failed / 0 errors / 0 skipped**、lint **0 errors / 51 warnings**（既存 UI/ locale/accessibility 警告、新規修正ファイルに警告なし）、`assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac` 成功。Android 15 full device suite（fixture、`UpgradeFrom051Test` 除外）**114 tests / 93 passed / 0 failed / 21 skipped**（skip は既存の opt-in soak/benchmark/eval/deletion-restart 仮定のみ。新規 skip・削除なし）。`ScreenObservationTest` 4/4 成功（既定保持の画面テキスト非保存を含む）。新規 `Phase18CanonicalRuntimeDeviceTest` 3/3 成功。証跡: `quality/phase18/p0-repair/`。
- [x] **CI 成功:** プッシュ後の PR #29 CI（run `50650072881`、commit `b102c7e`）で **debug-apk / android-tests / upgrade-from-051 がすべて success**（`release-signed-apk` は pull_request のため skipped）。証跡コミット追加後の再実行も PR #29 checks で確認する。
- [x] **0.5.1-preview → 0.6 実機インプレース更新:** CI `upgrade-from-051`（公開 0.5.1-preview のデータ書込み、同一鍵インプレース更新、強制停止、アンインストール + JSON インポート）が success。ローカルでは未実行。
- [ ] **署名鍵:** オーナーが安全に作成・保管し GitHub Actions Secrets に登録。署名 APK の証明書 SHA-256 / APK SHA-256 / 同一鍵上書き更新を検証。鍵やパスワードはリポジトリ・ログ・チャットに保存しない（[手順](SIGNING.md)）。
- [ ] **Motorola edge 40 実機 30 分以上:** 発熱・電池、クラッシュ/ANR、画面アクセス・権限拒否/停止、記憶復旧、再起動、プライバシー、旧版移行を評価（エミュレーター数値とは区別）。
- [ ] **有料 API 請求突合:** 承認された少額実 API テストで DeepSeek 実請求と保守的予算ガード（165 円/USD、月 500 円）を突合（本 PR では 0 回）。
- [ ] **公開判断:** 全ゲート成功後にオーナーが 0.6.0-preview 昇格を判断。非商用無料プレビューと商用配布を区別し、権利・配布条件を確認。

現時点で署名鍵登録、実機試験、新規 RC、公開は未実施。品質凍結の解除はオーナーの明示判断後のみ。
