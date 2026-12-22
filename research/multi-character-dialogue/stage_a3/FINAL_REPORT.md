# FINAL_REPORT — Stage A3（継続会話・先読み・選好・長期関係・Android debug経路）

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`（Stage A2基準 `a99c234540043fbd2ea1735bfc6a40ebbf3228a8` は保持。A3は `research/multi-character-dialogue/stage_a3/` に追加）
- 有料API: **0回 / $0**。Irodori TTSなし。mainマージ・既定ON・公開リリースなし。
- 独立監査: **未完了（`handoff_required=true`、`HANDOFF_NEON_A3.md`）**。人間評価・実機/エミュレータ・実DeepSeek APIは未実施。
- 実時間30分デモ: **完走（`engawa-mcd-a3d`、壁時計30.35分 = 1820.99秒、43 call、表示90発言、知覚59/59、エラー0）。詳細・限界は `GAME_COMMENTARY_REPORT.md`。**

## 1. エグゼクティブサマリ（達成と未達を分離）
### 達成したこと
- **Stage A2重大欠陥の修正**: 例文模倣 23.99% → **0%**、A固定先頭 100% → **43.75%（B 56.25%）**、同一話者連続 0% → **4.17%**、モデル emotion 0% → **100%**、reply_to 0% → **87.9%**、memory引用の整合 0/60 → **83/84（98.8%）**（16ctx×3ターン×2方式のPilot）。
- **状態エンジン**: `a3_engine.py` / Java `A3ContinuousDialogueSession` に、ペルソナ・画面状態/変化・直近履歴・話題・未解決質問/冗談・共有記憶検索（既存 `SharedDialogueMemory` 再利用、新規DBなし）・3辺関係・最新ユーザー発言・直前表示・未表示先読みを統合。プロンプトに具体例文なし、parserデフォルト補完なし、表示スケジュールをモデルtimingから分離。
- **現在話題先読みA–G実生成比較**: 可変長F_variableでシミュレーション上 **-77.3%** API呼び出し（128→29 calls/8ctx/90s）。E_8のみ1/8パース失敗。API頻度4/6/10/15回・イベント駆動を計算比較。ストリーミング/UTF-8逐次・不正JSON/途中切断fail-closed・cancelをPython/Javaでテスト。
- **good同士の選好学習（Pilot）**: 独立Judge（Qwen2.5-14B）ラベルで、e5_pairwise_logisticがsealed test pairwise acc **0.706** / Spearman 0.323。TF-IDF pairwise 0.588、heuristic 0.529。
- **長期関係（Pilot）**: 3ペア×day 1/7/30/90/180で、関係値の有界更新、履歴保持、削除記憶誤想起0、内輪ネタ1件を確認。新規DBなし。
- **自作レンダリングゲーム画素知覚**: 144合成フレームでラベル正解率1.00（手作り模様限定、実画面/ML Kit性能ではない）。HUDに正解イベントコード/説明なし。
- **Android debug経路**: 既定OFF・debug限定の純Java `A3ContinuousDialogueSession` / `A3StreamingDialogueParser` / `A3DialogueEvent`、既存controller/記憶store/AutonomyHost接続。A3 5 tests追加、全JVM **156 suites / 867 tests / 0 failures / 0 errors / 0 skipped**。
- **人間評価シート**: 48ブラインドサンプル（good同士24 + C/D 24）、スコア欄空欄、キー別管理。
- **実時間30分デモ（完了）**: 0–10分雑談＋10–30分画素知覚ゲーム実況を実壁時計 **30.35分**（目標30.05分超）で完走。43 call、入力91,688 / 出力21,663 tok、生成平均38.28秒/回、表示90発言（A36/B45/SILENCE9）、例文0、非交互（同一話者連続13.75%、B先行86.7%）、知覚59/59。一方でstrict JSON 16/43、0パース8 call、生成が壁時計の90%を占有、反復・画面非追従・ユーザー応答遅延という重大な限界を確認。
- **ドキュメント・動画・台帳**: 全レポート、動画5本、CU/token台帳、再現手順。

### 未達・負の結果（正直な記録）
- **独立Judge総合でD_continuousはC_normalに負けた**: overall **3.25 vs 3.50**（n=16、合成Judge）。状態・記憶を載せても面白さ・新鮮さ・掛け合いはCを上回らなかった（joke_fresh 2.125 vs 2.188 等）。
- **ユーザー明示応答が弱い**: 連続会話Pilotで `reply_to="user"` 明示は **3/12**（目標≥70%に未達）。実時間デモのロガーはキー誤りで表示ログ上nullだったため、生成`raw_preview`から下限値を復元して評価（`GAME_COMMENTARY_REPORT.md`）。
- **沈黙**: 連続会話Pilotでは0件。実時間デモではSILENCEが複数生成されたが、頻度・自然さは人間評価未実施。
- **A2 replan学生の過剰再生成**: 先読みGはFより破棄19 vs 2・呼び出し35 vs 29で悪化。A2モデルがA3イベント分布に未適応。A3での再学習は未実施。
- **E_8不安定**: 8発言スキーマは1/8パース失敗。長いJSONと生成トークン上限のトレードオフ。Teacher Pilotの多くは `fragment_objects` で完成済みイベントのみ回収（不正末尾は破棄、デフォルト補完なし）。
- **Judgeの理由プレースホルダ**: preference 96/120、continuous 21/32で理由が「短い理由」のまま（プロンプトのJSONスキーマ例を複写）。数値スコアは変動するが理由文は質的根拠に使えない。再評価が必要。
- **長期の弱さ**: 関係値の非単調変化は著者定義のイベントスケジュールによるもので、創発的学習ではない。day180で1ペアが0発言、別ペアで重複拒否2件、内輪ネタ言及は1/3ペアのみ。
- **実時間デモ**: 反復ループ（靴下・鍵・宝箱）やユーザー応答の弱さを確認（詳細は `GAME_COMMENTARY_REPORT.md`）。
- **未実施**: 大規模データ生成（Phase 7: 1,000〜3,000+件、1万/3–5万/10万+）、SFT/LoRA/DPO、A3データでの学生再学習、新規ONNX化、人間評価、実機/エミュレータ/電力、実DeepSeek API、Neon独立監査。

## 2. Phase 0 監査（`A3_INDEPENDENT_AUDIT.md`, `A3_BASELINE_FAILURES.json`）
- Stage A2実ログ642発言/222イベントを独立再集計: `え、今の見た？`113 + `見た見た、すごいな。`41 = **23.99%**、A先頭 **222/222**、emotion neutral 642/642、timing 250 642/642、reply_to None 642/642、user interrupt 37件・reply_to=user 0、観測29.65分。
- 原因をコードで確認: `commentary_engine.py` の例文を含む `build_lines_prompt`、1イベントのみ生成・履歴/記憶なし、`or len(c["text"]) > 0` の弱いack、`event_prompts_sequence` の未来イベントguess、parserのデフォルト補完。
- モデル能力（Qwen3-8Bの生成）とStage A2のparser/プロンプト既定値を分離して記録。

## 3. 継続会話 Pilot（`CONTINUOUS_DIALOGUE_REPORT.md`, `TURN_TAKING_REPORT.md`）
- 16ctx×3ターン、C_normal vs D_continuous、教師Qwen3-8B 4bit。Dは状態エンジン、Cは通常複数キャラプロンプト。
- 上記の改善（例文0%・B先行56.25%・emotion 100%・memory 83/84 valid・文脈具体語55.73%）。一方で独立Judge overallはC 3.50 > D 3.25。理由は「新鮮さ・驚き・相互作用の弱さ」「状況説明寄り」。
- 独立Judge 32/32 parse成功だが `user_reply` は全件null。合成スコアであり人間GTではない。
- n=16と小規模。差0.25の統計的意義は主張しない。

## 4. 先読み・ストリーミング・API頻度（`STREAMING_LOOKAHEAD_REPORT.md`）
- A_1/B_2/C_4/D_6/E_8/F_variable/G_variable_replanを8ctxで実生成（56生成/236発言）。E_8は1ctx失敗。
- オフラインスケジュールシミュレーション（90秒、5画面変化、6秒間隔）: A 128 calls → F 29（**-77.3%**）、G 35（-72.7%）、D 24（-81.3%）。Fの破棄2、Gは19（A2 replan学生の過剰再生成）。再呼び出しトークンは実測平均からのシミュレーションで追加生成ではない。
- API頻度計算（G平均505出力tok/呼び出し）: 4回/分=60,624、6回=90,936、10回=151,560、15回=227,340 出力tok/30分。
- Python/JavaともUTF-8 1バイト分割・完全イベント逐次emit・不正JSON/途中切断fail-closed・cancel・欠損フィールド非補完をテスト。実LLMトークンストリームTTFTは未計測（呼び出し完了までの初回発言確定時間は実時間デモで別記）。

## 5. 選好学習（`PREFERENCE_LEARNING_REPORT.md`）
- 20ctx×6候補=120、独立Judge採点120/120。overall分布4点70/3点48/2点2（天井効果）。context group分割 train12/dev1/test7 ctx。
- sealed test (34ペア): e5_pairwise_logistic **0.706**/Spearman 0.323、tfidf_pairwise 0.588、tfidf_ridge/e5_ridge 0.559、heuristic 0.529。devは1ctx5ペアのみで不安定。
- 合成Judgeラベルに対する順位一致であり、人間の楽しさ・TalkMatrix構造指標とは別物。Judge理由プレースホルダ問題と小標本のため、過大解釈しない。

## 6. 長期関係（`LONG_TERM_RELATIONSHIP_REPORT.md`）
- 3ペア×5日。trustは全9辺で0〜1有界、day30に-0.021の非単調更新（著者イベントスケジュール）。履歴9〜11発言保持、削除記憶誤想起0、内輪ネタ言及1件、例文0。day7で重複拒否2件、day180で1ペア0発言。
- 生成テキストから関係値を推論する創発的学習は未実装。実機SQLite再起動検証も未実施。

## 7. 実時間30分デモ・ゲーム実況（`GAME_COMMENTARY_REPORT.md`）
- 0–10分雑談、10–30分は自作ピクセル描画アクションゲームを `a3_game_env.perceive_frame`（画素差分・色/形検出、HUDに正解コードなし）で知覚し、A3状態エンジンで連続実況する実時間試験。教師Qwen3-8B 4bit、Colab L4。
- **結果（a3d、10:25–10:57 JST、`complete=true`）**: 実壁時計 **1820.99秒 = 30.35分**（計画30.05分）。Qwen3-8B 4bit呼び出し **43回**、入力91,688 / 出力21,663 tok、生成平均38.28秒/回（最小28.40・最大42.81、生成合計1645.83秒）。要求196発言に対しパース121・採用106、表示 **90**（発話A/B 81 + SILENCE 9、雑談48/ゲーム42）。strict `json_object` 16回、`fragment_objects` 17回、`ndjson` 2回、**パース不能8回（すべてゲーム実況の5発言要求）**。例文0件、A先行13.3%（B先行86.7%）、同一話者連続13.75%、発話のemotion/stance 87.65%・timing 82.72%（SILENCE除く）。完全一致重複拒否15件（言い換え反復は残存）。前回試行（a3c）は0.41分でdict属性バグ失敗（0.95 CU）、修正後のa3dで完走。
- **知覚・ユーザー**: 実時間59イベントで `event_guess == visible_event` **59/59（1.00）**（自作描画フレーム、事後監査のみ）。画面変化時の再計画で未表示14発言を破棄。ユーザー割込み14回中9回で明示`reply_to="user"`（`raw_preview`復元の下限・14表示発言）。ただし実行版ハーネスは即時replan未配線・ブロッキング生成のため、先行stale 1〜4発言・応答遅延0.03〜99.17秒が発生し、応答内容も不安定。
- **画素知覚オフライン評価**: 144合成フレームで正解率1.00（既知の手作り模様のみ、実画面/ML Kitの性能ではない）。
- **既知の不具合・評価**: 保存表示ログの `reply_to_user` は誤キーで常にnull（`raw_preview`から復元、スクリプトは将来実行用に修正済み）。summaryの `wall_minutes_observed` は秒単位（1820.994）。ユーザー割込み時再計画・reply_to出力もコミット版スクリプトで修正済み（保存ログは旧版）。30分超の連続実行・状態/表示/知覚パイプライン・fail-closedは確認できたが、平均38秒のブロッキング生成、反復ループ（靴下・鍵・ドア）、画面グラウンディングの弱さ、ユーザー応答遅延/質の不足により、実用の自然な実況・会話品質には未達（`GAME_COMMENTARY_REPORT.md` §6）。

## 8. Android（`ANDROID_INTEGRATION_REPORT.md`）
- 追加: `A3ContinuousDialogueSession.java`, `A3StreamingDialogueParser.java`, `A3DialogueEvent.java`、変更: `DialogueMemoryStore.java`, `MultiCharacterDialogueController.java`, `AutonomyHost.java`。デバッグフラグOFFが既定、通常経路は不変。単一 `DialogueMemoryStore` 共有、新規DB・キャラ別APIループなし。
- テスト: A3ContinuousDialogueTest 5/5、全JVM 156 suites / 867 tests / 0 failures / 0 errors / 0 skipped（最終Java編集後10:17 JST再実行）。
- 未実施: Python-Java網羅的一致テスト、実機 Motorola edge 40 / エミュレータ、メモリ/電力/発熱、実DeepSeek APIアダプタ、SQLite再起動削除。

## 9. 人間評価（`HUMAN_EVALUATION_PROTOCOL.md`）
- `human_eval/human_scoring_sheet.csv`: 48サンプル、シャッフル、方式非提示、**全スコア空欄**。`human_scoring_key.json` は別管理。実施・IAA・Judge相関は未実施。

## 10. OSS・ライセンス・コスト・台帳
- 使用: Qwen3-8B (Apache-2.0)、Qwen2.5-14B-Instruct (Apache-2.0)、e5-small (MIT)、PyTorch/transformers/bitsandbytes/Pillow/scikit-learn/scipy/OpenCV。Stage A2のTalkMatrix (MIT) / Distilabel (Apache-2.0) 上流実行結果は保持・参照のみ（A3で再実行せず）。LiveCC repo code・CharacterBench/Judge・sarashina・Gemma-3・SillyTavern・Irodori TTSは不使用（`OSS_REPRODUCTION_REPORT.md`）。
- 有料API **0回/$0**。`API_COST_REPORT.md`。
- GPU/CU: `GPU_RESOURCE_LEDGER.json`, `logs/cu_usage_log.jsonl`。A3開始263.18 → 最終残高 **258.97 CU**、**A3追加 4.21 CU**（a3a+a3b 1.89、a3c 0.95、a3d 1.37）。上限42.11 CU（総50 CU）・残高≥30 CUを大きく満たす。最終確認: `usage` balance 258.97 / rate 0.00/hr / active 0、`ls` sessions none。
- Token: `TOKEN_USAGE_LEDGER.json`。Teacher 4ファイル計 入力342,350 / 出力104,704 tok（lookahead再計測含む、重複コピー除外）＋実時間デモ 入力91,688 / 出力21,663 tok = **measured subtotal 入力434,038 / 出力126,367 = 560,405 tok**。Judgeトークンはスクリプト未計測のためnull/明記。大規模学習なし、1B上限を大きく下回る。

## 11. 動画（`videos/video_report.json`）
- `a3_realtime_first_620s.mp4`（実時間ログ最初の620秒、1fps）
- `a3_realtime_casual_chat_10min.mp4`（0–600秒雑談）
- `a3_realtime_game_commentary_10min.mp4`（600–1200秒ゲーム実況、観測が短ければその範囲）
- `stageA_A2_A3_comparison_30s.mp4`（Stage Aテンプレート vs A2実ログ vs A3実ログ）
- `a3_multigenre_6genres_30s.mp4`（6ジャンル描画＋A3 F_variable実生成台詞）
- すべて自作描画・TTSなし。実時間デモ動画は保存済み実ログの時刻に基づく（`video_report.json`: 実時間3本は621/600/600秒、比較はA2 10発言・A3 4発言の30秒窓、6ジャンル30秒）。

## 12. 再現・成果物
- 再現: `REPRODUCE_STAGE_A3.md`、各カード・レポート内コマンド。
- 成果物一覧: `README_STAGE_A3.md`。SHA256: `SHA256SUMS.txt`（コミット時生成）。
- 次の段（Neon/オーナー）: 人間評価、実機/エミュレータ・電力、実DeepSeek API、Judge修正再評価、A3データでのreplan/選好学生再学習、大規模データ生成、独立監査・ライセンス最終確認。`HANDOFF_NEON_A3.md` 参照。
