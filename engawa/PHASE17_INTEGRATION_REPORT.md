# Phase 17 統合レポート — Shared Experience & Personality Integration

- **リポジトリ:** `kizoku777/Engawa-AI-Companion-for-Shared-Experiences-`
- **ブランチ:** `integration/phase17-shared-experience`（独立 worktree `C:\Users\junca\AppData\Local\Temp\opencode\phase17-integration`、未マージ・未公開）
- **基点:** 最新 `origin/main` @ `147f6db` に Phase 15.1 `fix/phase15-release-reliability` @ `650a21b` と Phase 16 `feature/phase16-memory-reliability` @ `1c6428e` を統合（マージコミット `b6c2e28`, `3ccf448`）
- **実装コミット:** `27e64b6`（Phase 17 統合実装）、`c991bae`（強固なジョーク/内輪ネタが反省より優先されるアービトレーション調整）、`f627f68`（既存 Stage 12 小型判定モデル `linear_authored` の統合）。文書・証跡の最終コミットは `PROGRESS.md` / `RESEARCH_STATE.json` / git log 参照。
- **制約遵守:** CPU のみ（GPU 0）、有料 API 0 回、個人データ/Astra 封印データ 0、新規通常ユーザー設定 0、`LEGACY` 既定 / `DISTILLED` 未解禁、`main`・他ブランチ・他 worktree・他セッションのエミュレーターは未変更。依存先（Colab Social & Web Understanding、Antigravity アニメーション/UX 修正）は未統合。

## 1. 完了要約

1. **Phase 0 統合:** Phase15.1 と Phase16 を新ブランチへマージ。`PrivacySanitizer`（MyNumber 文脈判定・接着数字ガード）と `CompanionMemory`（`ABSTAIN_MESSAGE` / `LEGACY_USER_LABEL` / `LEGACY_AI_LABEL` 復元）の競合を両立解決。schema v6・SQLite 転置索引・BM25+rerank・適応忘却・階層ダイジェスト・`source_ids`・削除世代・墓標・既存 652 JVM テストを維持。
2. **共有体験記憶（Phase 1）:** 8 種分類（X 投稿 / YouTube / ニュース・ブログ / 技術記事 / 勉強・読書 / アニメ / ゲーム実況 / 利用者会話）を Phase16 `Store.addDetailed`（`episode`, `work_key`, `event_key`）へ保存し、`Store.searchMemories` で関連時のみ想起。閲覧は同意ではない（`endorsement=false`）、未知語は棄権、想起カウンタのみ更新。新規 DB なし。
3. **自律反省（Phase 2）:** `StructuredReflection` の構造化仮説（支持/反証/不確実性/訂正/未来証拠拒否/冪等/共起と因果の分離）を、既存 `CognitiveCompanion` 経由で `TruthMaintenanceLayer` / `NarrativeUnderstanding` / `OccAppraisal` に接続し、`WorldModelSession` の文脈と `ReflectionTiming` のタイミング制御を使用。筋書き復唱・一般感想・未来リーク・捏造を発話価値判断で拒否。
4. **キャラクター人格進化（Phase 3）:** 利用者適応と分離したキャラ自身の嗜好・意見・好奇心・余韻・再考・関係性 5 次元を event sourcing で管理。経験 1 回 ±0.06 / ドリフト ±0.30、ユーザー圧力累計 ±0.04、ユーザー発言は自分嗜好を書き換えず、不在で関係劣化させず、削除でベースラインへ可逆復帰。
5. **日本語ユーモア（Phase 4）:** Stage12 `UnifiedHumorPolicy` の主要規則と既存の小型判定モデル `linear_authored`（`TinyHumorJudge` として移植）を統合。内部記憶/ルール/外部/LLM 候補すべてに統一安全ガードを適用し、A LLM のみ / B ルール / C ルール+小型判定 / D ルール+小型+DeepSeek（モック）を比較。短いツッコミ・矛盾・誇張・比喩・言葉遊び・軽い皮肉・共有体験ジョーク・無言ツッコミ、追加 API 呼び出しなし。
6. **内輪ネタ（Phase 5）:** `candidate / forming / mature / saturated / dormant / rediscovered / rejected / deleted` の状態機械、時間・使用依存の鮮度、7 日クールダウン、4 回使用で飽和、21 日休止、明示拒否の永久保持、削除記憶からの復活禁止を `derived_memories`（`inside_joke` / `inside_joke_rejection`）で永続化。
7. **発話・身体アービトレーション（Phase 6）:** 通常会話 / 自発反省 / ジョーク・ツッコミ / 内輪ネタ / 無言身体反応 / 静かな観察を仲裁。動画解説・利用者発話・集中・緊迫/深刻・静か設定で抑制し、既存 53 アニメ ID のみ使用。`LEGACY` 既定を維持し、`SHADOW`（数値診断のみ）と debug 明示オプトイン（`phase17Mode=on` + `phase17ExplicitOptIn=true`）を追加。新機能は既定で有効化しない。
8. **DeepSeek 予算（Phase 7）:** 既存 `Ai` / `DeepSeekProtocol` / `ApiUsage` 価格表を再利用し、`deepseek-flash`・月 500 円以内（2h/日×30 日=60h）の計画とゲートを実装。画像/キャッシュ/出力/推論/FX/20% バッファ込みで worst 0.47196 円/回、17 回/時=1020 回/月=worst 481.40 円（最大 1059 回）。有料 API 呼び出し 0、実 DeepSeek 品質評価なし。
9. **経験比較（Phase 8）:** 9 シナリオ × 7 バリアント = **63 組**の旧 vs 改善ペア（改善非空 52、意図的沈黙 11）を生成し、`EXPERIENCE_COMPARISON.md` / `JAPANESE_CONVERSATION_EXAMPLES.md` / `phase17_evidence/experience_pairs.csv` に保存。A〜E のモード比較付き。全出力はモック/ルールで、実 LLM 出力・人間評価・面白さ/自然さの主張と明確に分離。
10. **検証（Phase 9）:** JVM **127 classes / 670 tests / 0 failures / 0 errors / 0 skipped**、Android 15 専用エミュレーター全端末テスト **OK (97 tests)**、Phase16 schema **8/8**、Phase17 kill/restart **Phase 2 OK**、Phase16 kill/restart 再実行 **OK**、privacy probes **12/12**、runtime **28 tests / 25/25 fault probes**、lint **0 errors / 40 warnings**、APK ビルド成功、31 分 soak は下記 §4 参照。

## 2. 実製品実行経路への統合（クラス存在だけでなく実経路で検証）

- **v3 標準経路:** `MuseOverlay.rememberFrame` → `AutonomyHost.observe/step` → `Phase17Coordinator.process`（LEGACY は即 return、SHADOW は数値のみ、opt-in のみ記憶・反省・人格・ユーモア・内輪ネタ・仲裁を実行）→ `stage.perform` → 既存 `MuseOverlay.performDecision`。
- **思考・会話:** `AutonomyHost.model().think` の既存 1 回の呼び出しプロンプト末尾へ `phase17.promptContext` を追記（追加 API なし）。`ChatPanel.request` の既存コンテキストへ `Phase17Coordinator.chatPromptContext` を追記（opt-in 時のみ）。
- **記憶基盤:** 実 SQLite v6 `Store` の `entries` / `derived_memories` / 検索索引 / 削除連鎖 / 世代フェンスを使用。端末テスト `Phase17DeviceTest` が実 `Store` と実 `WorldModelSession` を使って 6/6 PASS。
- **ワールドモデル:** `MuseOverlay.autonomyStage.worldModelForPhase17()` が既存 `WorldModelSession` を渡し、反省が `promptContext` / `eventCount` を参照。
- **削除フック:** `AutonomyHost.forgetWork` / `onMemoryDeleted` から `phase17.forgetWork` / `forgetText` を呼び、派生行は `Store` が連鎖削除、coordinator は世代変化で再読込。
- 詳細は `ACTIVE_EXECUTION_PATHS.md`。

## 3. 成果物（`engawa/`）

必須 17 成果物 + README 更新:

1. `PHASE17_INTEGRATION_REPORT.md`（本書）
2. `MASTER_INTEGRATION_MATRIX.csv`（29 行の要件→実装→実行経路→検証→限界）
3. `ACTIVE_EXECUTION_PATHS.md`
4. `SHARED_MEMORY_REPORT.md`
5. `AUTONOMOUS_REFLECTION_REPORT.md`
6. `PERSONALITY_EVOLUTION_REPORT.md`
7. `HUMOR_INTEGRATION_REPORT.md`
8. `INSIDE_JOKE_REPORT.md`
9. `SPEECH_AND_EMBODIED_REPORT.md`
10. `EXPERIENCE_COMPARISON.md`
11. `JAPANESE_CONVERSATION_EXAMPLES.md`
12. `API_BUDGET_REPORT.md`
13. `REGRESSION_REPORT.md`
14. `FAILURE_CASES.json`
15. `REPRODUCE.md`
16. `PROGRESS.md`（Phase17 追記）
17. `RESEARCH_STATE.json`（Phase17 更新）

- 補助: `tools/phase17/build_phase17_reports.py`（経験比較・例・マトリクス生成）、`phase17_evidence/`（JVM/lint/build ログ、端末スイート、schema、kill/restart、privacy/runtime サマリ、experience_replay.json、experience_pairs.csv、soak ログ）。
- README 更新: `README.md`（日本語）、`README.en.md`（英語）、`engawa/README.md`。

## 4. 検証結果（要約）

| 項目 | 結果 |
| --- | --- |
| JVM | **127 classes / 670 tests / 0 failures / 0 errors / 0 skipped** |
| Android 15 専用エミュレーター（AVD `EngawaP17` / `emulator-5596`）全端末スイート | **OK (97 tests)**、283.106s |
| Phase17DeviceTest | **6/6 PASS** |
| Phase16 schema/migration | **8/8 PASS** |
| Phase17 kill/restart | Phase 1 crash → Phase 2 **OK (1 test)** |
| Phase16 kill/restart 再実行 | Phase 1 crash → Phase 2 **OK (1 test)** |
| Privacy probes | **12/12 PASS**（`f627f68`） |
| Runtime replay / fault probes | **28 tests / 0 failures、25/25 fault probes PASS**（`f627f68`） |
| lintDebug | **0 errors / 40 warnings** |
| APK | Debug 111,101,594 B / SHA-256 `a6239edabbb2c2c8881c194b1c2e21c95326bea5476b34965685a36f0527f093`。Test 2,395,034 B / SHA-256 `a0f60135a8faf1ff43f13c2a1afb9995608ab44285f2298f6b507fcd98686d97` |
| 31 分 soak | **OK (1 test)**、31 分・1861.9 秒、entries=9 / derived=63 / DB=144 KB、unknownHits=0（`phase17_evidence/phase17_soak.log`） |
| 有料 API / GPU / 人間評価 | **0 回 / 0 CU / 0 名** |

## 5. 未統合・未検証・拒否したもの

- **未統合（指示どおり）:** Colab Social & Web Understanding、Antigravity アニメーション/UX 修正、他セッションの学習モデル・知覚/ユーモアモデル・GPU 研究。参照ブランチは読み取り専用。
- **未検証:** 実 DeepSeek 品質評価（戦略 D・反省委譲）、面白さ/自然さ/関係性/人格変化の人間評価、実機（Motorola edge 40）・電池/発熱/PSS・実ユーザー長期データ。
- **意図的に行っていない:** `main` へのマージ、公開/リリース、既定での新機能有効化、`DISTILLED` 解禁、新規通常ユーザー設定、有料 API/GPU 利用、他セッションのエミュレーター操作。
- **既知の制約:** 分類・反省・ユーモア・安全判定はルール/ヒューリスティックで、語彙検索の同義語・表記ゆれ、文脈依存の皮肉/矛盾検出、`bubbleBusy` のホスト側未伝播（既存 `performDecision` ガードで補完）、FX 固定 150 円/ドル・税/手数料未モデル化など。詳細は各レポートと `FAILURE_CASES.json`。

## 6. ロールバック・安全性

- 既定 `LEGACY` のため、既存ユーザー影響なし。debug 検証時も pref を `legacy` に戻すか `phase17Mode` / `phase17ExplicitOptIn` を消せば即無効。
- `process` は例外を `legacy` に fail-closed。opt-in でもユーザー発話ターンの既存返答は変更しない。
- 削除・同意撤回・全削除は Phase16 `Store` の世代・墓標・派生連鎖をそのまま通り、kill/restart 後も復活しないことを専用エミュレーターで確認。
