# PROGRESS — Engawa Stage A3

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`（Stage A2基準 `a99c234540043fbd2ea1735bfc6a40ebbf3228a8` は保持）
- 状態: Phase 0〜9のローカル検証・ドキュメント・動画・台帳・Android JVM回帰・実時間30.35分デモは完了。人間評価・実機/エミュレータ・実DeepSeek API・Neon独立監査は未実施（`handoff_required=true`）。

## 1. 完了項目
### Phase 0: Stage A2独立監査・失敗修正
- `A3_INDEPENDENT_AUDIT.md`, `A3_BASELINE_FAILURES.json`, `HANDOFF_NEON_A3.md`, `A3_RESEARCH_PROTOCOL.md` 作成。
- 642発言/222イベントを再集計: 例文share `23.99%`（113+41）、A先頭 `222/222`、emotion `neutral` 642/642、timing 250 642/642、reply_to None 642/642、user割込み37・reply_to=user 0、観測29.65分、弱いack条件 `or len(c["text"]) > 0` をコードで確認。
- A3プロンプトから具体例文を削除、parserデフォルト補完を廃止、未来イベント先読みを現在話題先読みへ変更、表示スケジュールとモデルtimingを分離。

### Phase 1–3: 状態エンジン・先読み・ストリーミング
- `scripts/a3_engine.py`（`A3DialogueState`, `A3StreamParser`, `parse_events`, `validate_events`, `SharedDialogueMemory` top-k再利用）、`a3_contexts.py`、`a3_game_env.py` 実装。
- Python単体テスト `test_a3_engine.py` **6/6 pass**（UTF-8バイト分割、不完全/壊れたJSON fail-closed、cancel、欠損フィールド非補完、履歴/記憶/未表示/重複拒否、表示済み不変・未表示のみ破棄）。
- 先読みA–G: 8ctx×7方式を教師 Qwen3-8B で再計測（56レコード/236発言）。E_8は7/8 ctx成功。オフライン90秒シミュレーションで F_variable 29 calls（A_1 128比 **-77.3%**）、G 35 calls（-72.7%、A2 replan学生が過剰再生成）、D_6 24 calls（-81.3%）。`STREAMING_LOOKAHEAD_REPORT.md`。

### Phase 4: 連続会話C vs D・独立Judge
- `data/teacher_runs/continuous.jsonl`（16ctx×3ターン、C_normal 48 / D_continuous 48、307発言）。Dは履歴・画面変化・話題・未解決・記憶・3辺関係・最新ユーザー・表示済み/未表示を状態共有。
- D: 例文share **0%**、A先頭43.75% / B先頭56.25%、同一話者連続4.17%、文脈具体語55.73%、emotion 100%、reply_to 87.9%、memory引用83/84 valid（Cは0/60）。沈黙0。ユーザー明示reply_to=user 3/12。
- 独立Judge Qwen2.5-14B（32会話、方式名非提示）: **D overall 3.25 vs C 3.50（n=16）でDは負け**。理由は「新鮮さ・掛け合いの弱さ」「説明寄り」。Judge `user_reply` は全件null。`CONTINUOUS_DIALOGUE_REPORT.md`。

### Phase 5: 良質会話同士の選好学習
- `data/teacher_runs/preference_candidates.jsonl`（20ctx×6候補=120）→ 独立Judge 120/120採点（overall 4:70/3:48/2:2）。
- コンテキスト分割 train 12ctx/dev 1ctx/test 7ctx。**e5_pairwise_logisticがsealed test pairwise acc 0.706 / Spearman 0.323**、tfidf_pairwise 0.588、Ridge 0.559、heuristic 0.529。
- 限界: 小標本・天井効果・dev 1ctx・Judge理由の「短い理由」複写（preference 96/120、continuous 21/32）・人間GTなし。`PREFERENCE_LEARNING_REPORT.md`。

### Phase 6: 長期関係・共有記憶
- `longterm.jsonl`（3ペア×day 1/7/30/90/180=15生成/33発言）。関係値0〜1有界・全9辺でday30 -0.021の非単調（著者イベントスケジュールによる）。削除記憶誤想起0、内輪ネタ言及1件、day180で1ペア0発言。`LONG_TERM_RELATIONSHIP_REPORT.md`。

### Phase 7: 実時間30分ゲーム実況＋画素知覚
- 自作レンダリングゲーム `a3_game_env.py`（6ジャンル、HUDに正解イベントコード/説明なし）。合成144フレームで画素知覚ラベル正解率 **1.00**（手作り模様限定、実画面/ML Kit性能ではない）。
- 実時間30分デモ（0–10分雑談、10–30分ゲーム実況、Qwen3-8B 4bit、実モデル呼び出し、`realtime.jsonl` 逐次保存）: **完走30.35分**（1820.99秒、`complete=true`）、43 call、91,688/21,663 tok、表示90（A36/B45/SILENCE9）、知覚59/59、replan破棄14、例文0。strict JSON 16/43、fragment回収19、0パース8（ゲーム5発言要求）、ユーザー応答遅延・反復・画面非追従が課題。`GAME_COMMENTARY_REPORT.md` と `results/realtime_metrics.json`。
- 注意: 保存ログの `reply_to_user` フィールドは旧スクリプトのキー誤りで常にnull。解析では生成 `raw_preview` から明示 `reply_to="user"` を下限値として復元し、スクリプトは将来実行用に修正済み。

### Phase 8: Android debug統合
- 新規 `A3ContinuousDialogueSession.java`, `A3StreamingDialogueParser.java`, `A3DialogueEvent.java`、`A3ContinuousDialogueTest.java`（5 tests）。
- `DialogueMemoryStore.retrieveTopK`、`MultiCharacterDialogueController.a3Session/a3SessionOrNull`、`AutonomyHost.multiCharacterA3Session`（debug限定・既定OFF・既存の単一memory/relationshipを共有）。
- 全JVM回帰: **156 suites / 867 tests / failures 0 / errors 0 / skipped 0**（最終Java編集後 2026-12-22 10:17 JST 再実行）。実機は未検証。`ANDROID_INTEGRATION_REPORT.md`。

### Phase 9: 人間評価準備・動画・台帳・レポート
- `human_eval/human_scoring_sheet.csv`: **48サンプル**（good同士24 + C/D 24）、順序シャッフル・方式非提示、スコア欄すべて空。`HUMAN_EVALUATION_PROTOCOL.md`。**人間評価は未実施**。
- 動画 `videos/`: 実時間デモ3本（最初の620秒、0–600秒雑談、600–1200秒ゲーム実況）、Stage A/A2/A3比較30秒、6ジャンル比較30秒、`video_report.json`。TTSなし、実ログと自作描画のみ。
- 台帳: `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `logs/cu_usage_log.jsonl`。有料API **0回/$0**。
- その他: `OSS_REPRODUCTION_REPORT.md`, `DISTILLATION_REPORT.md`, `DATASET_CARD.md`, `MODEL_CARD.md`, `API_COST_REPORT.md`, `REPRODUCE_STAGE_A3.md`, `FINAL_REPORT.md`。

## 2. 主な未達・正直な負の結果
- 独立Judge総合でD_continuousがC_normalに負け（3.25 vs 3.50、n=16、合成Judge）。
- ユーザー明示 `reply_to="user"` は連続会話Pilotで3/12。実時間デモは旧ロガーのキー誤りで厳密集計不可（raw_preview下限と手動確認を併記）。
- 沈黙は連続会話Pilotで0（実時間デモではSILENCEイベントが複数発生）。
- 大規模生成（1,000〜3,000+、1万/3–5万/10万+）・SFT/LoRA/DPO本番学習・新規ONNX・A3再計画学生の再学習は未実施。
- 人間評価、実機/エミュレータ/電力、実DeepSeek API、Neon独立監査は未実施。
- Teacher JSON truncation（continuous 76/96等は `fragment_objects` 回収）、Judge理由プレースホルダは残課題。

## 3. 次段（Neon/オーナー）への引継ぎ
`HANDOFF_NEON_A3.md` の独立再検証項目を参照。特に (1) 実時間ログの独立再解析・ロガー修正版での再実行、(2) Judgeプロンプト理由例修正と再評価、(3) 大規模選好/会話データ、(4) A3適応replan・選好モデルの再学習とONNX/端末化、(5) 人間評価・実機・実API・SQLite再起動削除、(6) ライセンス最終確認。
