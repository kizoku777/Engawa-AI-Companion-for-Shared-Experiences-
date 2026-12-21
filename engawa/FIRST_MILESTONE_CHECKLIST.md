# First Milestone チェックリスト（Issue #26 / 第一段階）

更新: 2026-12-21 JST  
モデル: `opencode-go/deepseek-v4.1-flash` 固定  
関連: [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) · [SCREEN_UNDERSTANDING_ACCEPTANCE.md](SCREEN_UNDERSTANDING_ACCEPTANCE.md) · [PHASE19_INTEGRATION_REPORT.md](PHASE19_INTEGRATION_REPORT.md) · [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) · [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv)

## 現在地

- **main**: `0c02739`（PR #33/#34/#35/#37 統合済み）。
- **統合候補**: Draft PR #36（`cd367f2`、OPEN/Draft/MERGEABLE、main未マージ）。CI run `50759799424` は `debug-apk` / `android-tests` / `upgrade-from-051` すべて success。
- **正式受入**: **未完了 / 未判定**。プロキシ評価90%超は達成済みだが、実機・実画面・人間ラベル・人間評価・実API請求は未実施で、Issue #26の正式受入・公開可の根拠にはならない。
- **公開状態**: 公開凍結継続（NO-GO）。既定は `LEGACY`、実験機能はdebug限定opt-in・既定OFF、`DISTILLED` 未解禁、音声出力の新規開発は対象外。

## 1. 統合・実行経路

- [x] **PR #33 main統合済み**: merge commit `38c044b`（2026-12-21T04:36:37Z、オーナー実施）。Phase 19 Method C、schema v6正本記憶、同意ゲート、同意撤回削除、C2-F03、Cycle 4 fixture修正がmain上に存在。
- [x] **Phase 19 Method C 前方移植（分類B）**: `SocialWebScreenEngine` / `SocialWebExperienceBridge` / `Phase19Flags` を main の schema v6 正本記憶・`AutonomyHost` 単一v3経路へ接続。既定 `LEGACY`、`EXPLICIT_OPT_IN` はdebug + 明示同意 + observe + narrativeMemory + 許可アプリ + 非重複時のみ、releaseはfail-closed。
- [x] **schema v6 唯一の記憶基盤**: 新規並列DB・重複記憶システム・スキーマ変更なし。
- [x] **同意ゲート**: ランタイムepisodic記憶書き込みを同意フラグで制御。ChatPanelローカル保存OFF時の自動保存・AdaptiveProfile観測を停止。
- [x] **同意撤回時の出典ベース削除**: `Store.applyConsentScope` が画面観測entry・派生closure・検索索引・episodicミラー・削除対象entry由来の日記項目/本文/adaptationを削除。手動日記・対象外記憶・履歴会話は保持。一括削除は不使用。
- [x] **tombstone回復SQL・fixture修正**: `Store` の `deletion_tombstones` 実テーブル参照修正、`Phase18ConsentWithdrawalDeviceTest` のgeneration行永続化修正。
- [x] **PR #36 統合候補**: PrivacySanitizer非JP/ドット電話検出、Stage15時間文脈・grounding、Phase17 workKeyスコープ想起、PR #36 fixture修正、docs/CSV正本化。CI run `50759799424` success。
- [ ] **PR #36 mainマージ**: オーナー承認待ち。
- [ ] **未統合ブランチ**: `t3/b9812ac9`（Phase16Reflection単独ON配線）、`t3/cde70336`（Stage15 duration UI解析）等は未レビュー・未統合。

## 2. 画面理解・受入基準（Issue #26）

| 項目 | 状態 | 根拠・注記 |
| --- | --- | --- |
| YouTube 意味内容理解 90%以上 | **プロキシ達成 / 正式受入未完了** | 固定オフラインJVM DOM-proxy: 131/139 = **0.9424** |
| X 意味内容理解 90%以上 | **プロキシ達成 / 正式受入未完了** | 132/140 = **0.9429** |
| Web 意味内容理解 90%以上 | **プロキシ達成 / 正式受入未完了** | 134/140 = **0.9571** |
| 回答不能時の棄権 | プロキシ 32/32 = 1.0000 | 誤回答0（proxy） |
| 再訪重複抑制 | プロキシ 84/84 = 1.0000 | LEGACY Phase16 0/84との比較 |
| key_point | X 0.8750 / YouTube 0.8545 / Web 0.8929 | プロキシ改善。実データ未評価 |
| 実画面 Accessibility + ML Kit OCR / ASR | **未実施** | 実機・実画面・実OCR/ASRは0件 |
| 実データ + 人間ラベル100場面以上 | **未実施** | 人間ラベル・言語別・信頼区間は未取得 |
| 未知レイアウト・独立評価データ | **未実施** | 既存fixtureへの過剰適合を避け、独立評価データ追加が必要 |
| 日本語・英語・繁体字 / 画像・本文・字幕帰属 / 投稿・引用・返信区別 / 時間文脈 | 一部実装・プロキシ検証済み | 実機・人間評価待ち。Stage15時間文脈はPR #36で限定再移植済み |

### プロキシと実機/人間評価の区別

- 上記数値は `engawa/quality/phase19/`・`engawa/quality/autonomous/` の固定オフラインJVM DOM-proxy fixtureによる参考値。
- **実機・実画面・人間ラベル・人間評価・実DeepSeek API請求とは別物**であり、90%達成をもってIssue #26正式受入・公開可としない。
- プロキシ残存失敗22件は失敗例として保持し、個別答えのハードコードやテスト期待値の緩和は行わない。

## 3. テスト・検証

| 種別 | 結果 |
| --- | --- |
| PR #36 CI run `50759799424`（head `cd367f2`） | `debug-apk` success、`android-tests` success、`upgrade-from-051` success、`release-signed-apk`/`eval` skipped |
| PR #36 コード検証 run `50756399997` | Android 15計装 130 tests = **109 passed / 0 failed / 21 skipped**（既存skip 21不変、skip追加なし） |
| ローカル JVM（JDK17、Cycle 2統合） | **154 suites / 868 tests / 0 failures / 0 errors / 0 skipped** |
| ローカル JVM（JDK21対象） | 5 suites / 71 tests / 0 failures |
| lint / build | `lintDebug` 0 errors / 51 warnings、`assembleDebug` 成功、AndroidTestコンパイル成功 |
| テスト方針 | 既存テスト削除・skip追加・期待値緩和なし。追加回帰のみ |

## 4. 体験品質（P2/P3）

- [ ] **改善前後の具体的な日本語会話例**を作成・比較（動画重要場面での自然反応、数日前の共同体験の想起、関連情報からの自発的考察、文脈に合った短いツッコミ、集中妨害抑制、無言身体反応、キャラクター独自の意見・嗜好）。
- [ ] Phase17/18/Stage12の既存成果を再利用し、新規認知システムを重複作成しない。
- [ ] モック・実LLM出力・人間評価を厳密に区別し、合成評価だけで「面白くなった」「自然になった」と断定しない。
- [ ] 発話抑制と重要な発話機会の保持、感情の持続と変化、内輪ネタ・ユーモアの反復抑制を実機・人間評価で確認する。

## 5. API効率化（P4）

- 前提: 1日2時間 × 月30日 = 月60時間、月500円以内。既存の予算ガードを維持。
- 改善対象: OCR/ASRコンテキスト重複除去、重要情報抽出、関連記憶選択、安定prefix cache、不要な自発発話/API相談削減、端末内判断、長時間コンテキスト肥大化防止。
- 研究目標: 同等品質でAPI相談回数 **30〜50%削減**。
- 計測必須: 改善前後の推定トークン量、API呼び出し数、重要情報保持率、発話機会喪失率。
- **実APIは使用しない**。試算・シミュレーション値と実請求額を区別する（[API_BUDGET_REPORT.md](API_BUDGET_REPORT.md)）。

## 6. 実機・人間評価 / オーナー承認待ち

- [ ] 実機 **Motorola edge 40** で30/60/120分の発熱・電池・PSS・FPS・実画面Accessibility/ML Kit OCR/ASR・削除再起動・0.5.1移行を評価（[REAL_DEVICE_CHECKLIST.md](REAL_DEVICE_CHECKLIST.md)）。
- [ ] 実データ・人間ラベルによる X / YouTube / Web 各90%以上の正式評価、人間による自然さ・面白さ・総合評価。
- [ ] 承認済み少額の実DeepSeek API試験で請求突合・月500円/60時間契約を確認（現時点実API 0回・有料API 0）。
- [ ] 継続署名鍵の登録、署名APK生成・同一鍵更新、タグ・公開リリースは公開凍結解除のオーナー判断後（現時点NO-GO）。
- [ ] GPU研究（Glimmer/Nemotron蒸留）: 別ブランチ `research/glimmer-nemotron-cognitive-distillation` `8752da6` はA100 HTTP 503で凍結、CU 0.00、モデル重みなし。教師研究はA100以上の確保条件を維持し、他研究のGPUを停止しない。GPU成果到着時に独立評価・容量・ライセンス・Android互換性を確認する。
