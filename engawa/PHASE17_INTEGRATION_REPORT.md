# Phase 17 統合レポート — Shared Experience & Personality Integration（main 統合基盤上）

- **リポジトリ:** `kizoku777/Engawa-AI-Companion-for-Shared-Experiences-`
- **ブランチ:** `integration/phase17-shared-experience`（独立 worktree、未マージ・未公開・draft PR #25）
- **基点:** 最新 `main` `11cde2a`（Phase 16 統合基盤 PR #24）をマージ（マージコミット `a760970`）。`main` は未変更。
- **制約遵守:** CPU のみ（GPU 0）、有料 API 0 回、個人データ/Astra 封印データ 0、新規通常ユーザー設定 0、`LEGACY` 既定 / `DISTILLED` 未解禁、`main`・他ブランチ・他 worktree・他セッションのエミュレーターは未変更。依存先（Colab Social & Web Understanding、Antigravity アニメーション/UX 修正）は未統合。

## 1. 完了要約

1. **main 統合と重複排除:** Phase 16 統合基盤（PR #24）の正規コンポーネントを維持し、Phase 17 独自の重複実装（`JapaneseHumor`, `InsideJokeStateMachine`, `StructuredReflection`, `SpeechArbitration`, `Phase17Budget`, `TinyHumorJudge`）を削除。`Phase17Coordinator` は以下の単一基盤を調停する:
   - 記憶: `SharedExperienceMemory`（8 型分類）+ Phase 16 schema v6 `Store`（`entries` / 検索索引 / `derived_memories` / `derived_sources` / `deletion_tombstones`）。`UnifiedMemoryLedger` と `StructuredReflectionLedger` は実 `Store` では schema v6 SQLite を使用し、レガシー JSON 経路は純 JVM のフェイク永続化テスト専用。
   - 反省: `ReflectionIntegration` + `StructuredReflectionLedger` + `TruthMaintenanceLayer` / `NarrativeUnderstanding` / `WorldModelSession` / `OccAppraisal` / `AdaptiveProfile` / `ReflectionTiming`。
   - 人格: `PersonalityEvolution`（event sourcing、`UnifiedMemoryLedger.putDerived("character_event", ...)`）。
   - ユーモア/内輪ネタ: `UnifiedHumorPolicy` + `HumorIntegration` + `HumorStateStore` + `TinyHumorModel`。
   - 発話/身体/知覚/予算: `UnifiedExperienceController` + `SpontaneousEmbodiedRouter` + `UnifiedPerceptionRouter` + `UnifiedBudgetGuard` + `UnifiedEscalationRouter`。
2. **共有体験記憶（Phase 1）:** 8 種分類（X 投稿 / YouTube / ニュース・ブログ / 技術記事 / 勉強・読書 / アニメ / ゲーム実況 / 利用者会話）を `Store.addDetailed(kind="episode", work_key, event_key)` へ保存し、`Store.searchMemories` で関連時のみ想起。閲覧は同意ではない（`endorsement=false`）、未知語は棄権、想起カウンタのみ更新。新規 DB なし。
3. **自律反省（Phase 2）:** 未来記録の不可視（`availableAt <= now`）、fact/inference/hypothesis 分離、支持/反証/確信度、共起と明示因果の分離、筋書き復唱・一般感想・未来リーク拒否（`reflectionSpeakable`）を `ReflectionIntegration` / `StructuredReflectionLedger` 上で実行。反省は `reflection_record`（data JSON）と `reflection` 派生行に保存され、ソース削除で連鎖削除。
4. **キャラクター人格進化（Phase 3）:** 利用者適応と分離したキャラ自身の嗜好・意見・好奇心・余韻・再考・関係性 5 次元を event sourcing で管理。経験 1 回 ±0.06 / ドリフト ±0.30、ユーザー圧力累計 ±0.04、ユーザー発言は自分嗜好を書き換えず、不在で関係劣化させず、削除でベースラインへ可逆復帰。`character_event` は `UnifiedMemoryLedger` 経由で schema v6 `derived_memories` に保存。
5. **日本語ユーモア（Phase 4）:** `UnifiedHumorPolicy` の統一安全ガード + 既存 Stage 12 小型判定モデル `TinyHumorModel`（`linear_authored` / `mlp_authored`）を `HumorIntegration.mergeState` / `decideMerged` で使用。coordinator は tiny model 反映済み `hr` を `UnifiedExperienceController.StepInput.humorResult(hr)` に渡し、二重評価によるガード漏れを防止。既存 v3 発話は `UnifiedHumorPolicy.candidateVetoes` で検査し、拒否・削除・攻撃・根拠なし候補を置換/抑制。追加 API 呼び出しなし。
6. **内輪ネタ（Phase 5）:** PR #24 `HumorStateStore` の状態機械（`candidate / forming / mature / saturated / dormant / rediscovered / rejected / deleted`）、14 日クールダウン、30 日以内 4 回で飽和、21 日休止、明示拒否の永久保持、削除フックによる復活禁止、unknown フィードバックの非肯定扱い。`Phase17Coordinator` は表示後 `HumorIntegration.recordUseAndId` で記録し、利用者ターンの拒否/フィードバックを `HumorIntegration.onExplicitReject` / `onFeedback` へ接続。
7. **発話・身体アービトレーション（Phase 6）:** `UnifiedExperienceController` + `SpontaneousEmbodiedRouter` の `SPEAK | SILENT_EMBODIED | IGNORE` を 6 チャネルへ写像し、既存 `AutonomyTypes.Decision` と既存 53 アニメ ID のみ使用。利用者発話ターンは既存返答を保持し、動画解説・集中・緊迫/深刻・静か設定・利用者発話中は抑制。`LEGACY` 既定、`SHADOW`（数値診断のみ）、debug 明示オプトイン（`phase17Mode=on` + `phase17ExplicitOptIn=true`）を維持。
8. **DeepSeek 予算（Phase 7）:** 既存 `UnifiedBudgetGuard` / `UnifiedEscalationRouter` をそのまま使用（別実装なし）。月 500 円・60h の計画（画像/キャッシュ/出力/推論/FX/20% バッファ込み worst 0.47196 円/回、17 回/時=1020 回/月=481.40 円、最大 1059 回）を文書化。Phase 17 からの追加 API 呼び出しは 0 回、有料 API 0 回。
9. **経験比較（Phase 8）:** 9 シナリオ × 7 バリアント = **63 組**の旧 vs 改善ペア（改善非空 52、意図的沈黙 11）を生成。チャネル内訳は `SPONTANEOUS_REFLECTION` 35、`JOKE_TSUKKOMI` 13、`SILENT_BODY_REACTION` 8、`INSIDE_JOKE` 4、`QUIET_OBSERVATION` 3。全出力は決定論的モック/ルールで、実 LLM 出力・人間評価・面白さ/自然さの主張と明確に分離。
10. **CI 回帰修正:** `ScreenObservationTest.autonomousEngineReactsOnTheDeviceWithoutAModel` の `default retention keeps no screen text` 失敗は、`Phase17DeviceTest` / `Phase17SoakDeviceTest` がグローバル SharedPreferences に `narrativeMemory` / `history` を残していたことが原因。両テストを隔離 SharedPreferences サンドボックス化し、`defaultRetentionNeverPersistsScreenTextWithoutConsent` を追加。本番既定（同意なしに画面本文を保存しない）は不変。
11. **検証（Phase 9）:** JVM **135 classes / 704 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` **0 errors / 40 warnings**、APK ビルド成功（Debug 111,542,191 B / SHA-256 `0be197f3c21225c223f5722fb0d134e686bfb5a03a749a9754df461f81bfef77`、Test 2,405,039 B / SHA-256 `f188ed85f2c89bb2c720ad15a6ff5a1eee167d3cfd67b3c95450885508bea16a`）。専用 AVD `EngawaP17` / `emulator-5596`: 修正後ターゲット実行 **OK (20 tests)**（`Phase17DeviceTest` 7/7、`Phase16UnifiedDeviceTest` 4/4、`StoreTest` 4/4、`NarrativeTest` 4/4、`ScreenObservationTest.autonomousEngineReactsOnTheDeviceWithoutAModel` fixture 使用 PASS）、Phase16 schema **8/8**、Phase17/Phase16 kill/restart **Phase 2 OK**、privacy probes **12/12**、runtime **28 tests / 25/25 fault probes**（`ec4b3ee`）。ローカル全端末スイートは 115 tests / 14 skipped / 3 timing-sensitive failures（低速エミュレーターの AdaptiveTurbo 間隔・ScreenObservation の periodicViewing/oneTap。対象テストと Phase17 テストは PASS）。31 分 soak: **OK (1 test)**、31 分実時間（1862.1 秒、587 ticks、利用者ターン 83、明示削除 25 回）、entries=9（上限 400）・derived=83（上限 250）・DB=160 KB（上限 32 MB）・PSS warm 38016 KB → final 39003 KB・unknownHits=0（棄権）・recorded=587、reflection=11/3、jokes=1、inside=0（`phase17_evidence/phase17_soak.log` / `soak_summary.json`）。

## 2. 実製品実行経路への統合（クラス存在だけでなく実経路で検証）

- **v3 標準経路:** `MuseOverlay.rememberFrame` → `AutonomyHost.observe/step` → `Phase17Coordinator.process`（LEGACY は即 return、SHADOW は数値のみ、opt-in のみ記憶・反省・人格・ユーモア・内輪ネタ・仲裁を実行）→ `stage.perform` → 既存 `MuseOverlay.performDecision`。
- **思考・会話:** `AutonomyHost.model().think` の既存 1 回の呼び出しプロンプト末尾へ `phase17.promptContext` を追記（追加 API なし）。`ChatPanel.request` の既存コンテキストへ `Phase17Coordinator.chatPromptContext` を追記（opt-in 時のみ）。
- **記憶基盤:** 実 SQLite v6 `Store` の `entries` / `derived_memories` / 検索索引 / 削除連鎖 / 世代フェンスを使用。端末テスト `Phase17DeviceTest` が実 `Store` と実 `WorldModelSession` を使って検証。
- **ワールドモデル:** `MuseOverlay.autonomyStage.worldModelForPhase17()` が既存 `WorldModelSession` を渡し、反省が文脈として参照。
- **削除フック:** `AutonomyHost.forgetWork` / `onMemoryDeleted` から `phase17.forgetWork` / `forgetText` を呼び、派生行は `Store` が連鎖削除、coordinator は世代変化で再読込。
- 詳細は `ACTIVE_EXECUTION_PATHS.md` §7。

## 3. 成果物（`engawa/`）

- Phase 17 必須レポート: `PHASE17_INTEGRATION_REPORT.md`（本書）、`SHARED_MEMORY_REPORT.md`、`AUTONOMOUS_REFLECTION_REPORT.md`、`PERSONALITY_EVOLUTION_REPORT.md`、`INSIDE_JOKE_REPORT.md`、`SPEECH_AND_EMBODIED_REPORT.md`、`EXPERIENCE_COMPARISON.md`、`JAPANESE_CONVERSATION_EXAMPLES.md`、`API_BUDGET_REPORT.md`、`REGRESSION_REPORT.md`、`REPRODUCE.md`、`PROGRESS.md`、`RESEARCH_STATE.json`、`FAILURE_CASES.json`。
- 統合ドキュメント: `ACTIVE_EXECUTION_PATHS.md`（Phase 16 §1–§6 + Phase 17 §7）、`HUMOR_INTEGRATION_REPORT.md`（Phase 16 §1–§4 + Phase 17 §5）、`MASTER_INTEGRATION_MATRIX.csv`（Phase 16 R01–R45 + Phase 17 P17-* 行）、`UNIFIED_ARCHITECTURE.md`、`INTEGRATED_FEATURES_REPORT.md`、`MEMORY_INTEGRATION_REPORT.md` 等（PR #24 から維持）。
- 補助: `tools/phase17/build_phase17_reports.py`（Phase 17 経験比較・例・サマリ生成。マスター行列は上書きしない）、`phase17_evidence/`（JVM/lint/build ログ、端末スイート、schema、kill/restart、privacy/runtime サマリ、experience_replay.json、experience_pairs.csv、soak ログ）。
- README 更新: `README.md`（日本語）、`README.en.md`（英語）、`engawa/README.md`。

## 4. 検証結果（要約）

| 項目 | 結果 |
| --- | --- |
| JVM | 135 classes / 704 tests / 0 failures / 0 errors / 0 skipped |
| Android 15 専用エミュレーター（AVD `EngawaP17` / `emulator-5596`）全端末スイート | ローカル全端末スイート: 115 tests / 14 skipped / 3 timing-sensitive failures（低速エミュレーターの `AdaptiveTurboDeviceTest.actualObservationIntervalsAndAudioBurst`、`ScreenObservationTest.periodicViewingReadsBothQuietCaptionsWithoutAnExtraAiEvaluation`、`oneTapSeesReaderAndConversationOperatesIt`。Phase 17 とは無関係な既存のタイミング試験で、対象の `autonomousEngineReactsOnTheDeviceWithoutAModel`・`permittedReaderScreenReachesMockObservation`・`Phase17DeviceTest` 7/7 は PASS）。修正後ターゲット実行 **OK (20 tests)**。CI 結果は PR #25 参照。 |
| `Phase17DeviceTest` | 7/7 PASS（隔離 prefs サンドボックス、既定保持回帰を含む） |
| Phase16 schema/migration | OK (8 tests) |
| Phase17 kill/restart | Phase 1 `Process crashed`（`Runtime.halt(0)`）→ Phase 2 **OK (1 test)** |
| Phase16 kill/restart 再実行 | Phase 1 `Process crashed` → Phase 2 **OK (1 test)** |
| Privacy probes | **12/12 PASS**（`ec4b3ee`。初回マージ `a760970` で double-delete の世代バンプを検出し `ec4b3ee` で修正） |
| Runtime replay / fault probes | **28 tests / 0 failures、25/25 fault probes PASS**（`ec4b3ee`） |
| `ScreenObservationTest.autonomousEngineReactsOnTheDeviceWithoutAModel`（fixture service） | PASS（fixture service 使用のターゲット実行 `OK (20 tests)` に含まれる。`permittedReaderScreenReachesMockObservation` も PASS） |
| lintDebug | 0 errors / 40 warnings |
| APK | Debug 111,542,191 B / SHA-256 `0be197f3c21225c223f5722fb0d134e686bfb5a03a749a9754df461f81bfef77`。Test 2,405,039 B / SHA-256 `f188ed85f2c89bb2c720ad15a6ff5a1eee167d3cfd67b3c95450885508bea16a` |
| soak | **OK (1 test)**、31 分・1862.1 秒、entries=9 / derived=83 / DB=160 KB、unknownHits=0（`phase17_evidence/phase17_soak.log` / `soak_summary.json`） |
| 有料 API / GPU / 人間評価 | **0 回 / 0 CU / 0 名** |

## 5. 未統合・未検証・拒否したもの

- **未統合（指示どおり）:** Colab Social & Web Understanding、Antigravity アニメーション/UX 修正、他セッションの学習モデル・知覚/ユーモアモデル・GPU 研究。参照ブランチは読み取り専用。
- **未検証:** 実 DeepSeek 品質評価、面白さ/自然さ/関係性/人格変化の人間評価、実機（Motorola edge 40）・電池/発熱/PSS・実ユーザー長期データ。
- **意図的に行っていない:** `main` へのマージ、公開/リリース、既定での新機能有効化、`DISTILLED` 解禁、新規通常ユーザー設定、有料 API/GPU 利用、他セッションのエミュレーター操作。
- **既知の制約:** 分類・反省・ユーモア・安全判定はルール/ヒューリスティックで、語彙検索の同義語・表記ゆれ、文脈依存の皮肉/矛盾検出、`bubbleBusy` のホスト側未伝播（既存 `performDecision` ガードで補完）、FX 固定 150 円/ドル・税/手数料未モデル化など。詳細は各レポートと `FAILURE_CASES.json`。

## 6. ロールバック・安全性

- 既定 `LEGACY` のため、既存ユーザー影響なし。debug 検証時も pref を `legacy` に戻すか `phase17Mode` / `phase17ExplicitOptIn` を消せば即無効。
- `process` は例外を `legacy` に fail-closed。opt-in でもユーザー発話ターンの既存返答は変更しない。
- 削除・同意撤回・全削除は Phase16 `Store` の世代・墓標・派生連鎖をそのまま通り、kill/restart 後も復活しないことを専用エミュレーターで確認。
