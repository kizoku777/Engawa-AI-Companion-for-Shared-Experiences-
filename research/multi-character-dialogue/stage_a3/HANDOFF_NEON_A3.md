# HANDOFF_NEON_A3 — Antigravity Neon 独立監査・難課題引継書

- 状態: `handoff_required = true`（Neon未実施・監査完了ではない）
- 日付: 2026-12-22 JST
- 基点: `research/multi-character-dialogue` commit `a99c234540043fbd2ea1735bfc6a40ebbf3228a8`
- Stage A3成果物: `research/multi-character-dialogue/stage_a3/`

## 1. 独立監査依頼の対象・再現コマンド
1. **Stage A2 生ログ再集計**
   - 対象: `stage_a2/results/commentary_realtime.jsonl`（642レコード、222イベント）。
   - 再現: `python stage_a3/scripts/a3_audit_baseline.py`
   - 期待: 「え、今の見た？」113、「見た見た、すごいな。」41（計23.99%）、A先頭222/222、emotion=neutral 642/642、timing_ms=250 642/642、reply_to=None 642/642、user割込37、reply_to=user 0、29.65分。
   - 生JSON: `stage_a3/A3_BASELINE_FAILURES.json`、監査文: `stage_a3/A3_INDEPENDENT_AUDIT.md`。
2. **コード原因の監査**
   - `stage_a2/scripts/commentary_engine.py` の `build_lines_prompt`（実台詞例埋込）、`run_realtime`（単一イベントのみ、履歴/記憶なし、`or len(c["text"]) > 0` の弱ack）、`event_prompts_sequence`（未来イベントguess）、`parse_comments`（emotion/timing/reply_toデフォルト補完）。
   - 依存固定: 全Stage A2/S3ファイルのhashは各stageのSHA256SUMS参照。
3. **データ・評価の統計監査**
   - Stage A2 品質モデルの good/bad条件ラベル交絡（`DIALOGUE_EVALUATION_REPORT.md`）と、Stage A3 選好学習の good-vs-good ラベルが独立Judge合成であり人間GTでないこと。
   - sealed test使用回数、dev/fresh-dev反復、A3グループ分割（同一会話/日次系列/派生の漏洩0）の確認。
4. **ストリーミング・再計画アーキテクチャ監査**
   - UTF-8バイト分割、不完全JSONバッファ、壊れたJSON fail-closed、キャンセル/world_revision、未表示発言のみ破棄、表示済み発言不変の検証。
   - 先読みが未来画面事実を捏造しないこと、現在話題の複数発言継続になっていること、API呼び出し削減と品質のトレードオフ。
5. **実画面・VLM教師**
   - 実画面条件が理想イベントと分離されているか。既存Engawa画面認知（ML Kit OCR/perception-lab）との差、OSSゲーム/自作ゲームのライセンス・素材条件、VLM利用条件を再監査。
6. **Android**
   - debug限定・既定OFF、AutonomyHost単一所有、共有記憶/予算/同意/削除の非重複、既存JVM回帰全件、Python-Java特徴量一致テスト、実機未計測の明記。
7. **GPU/CU・トークン台帳**
   - `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `logs/cu_usage_log.jsonl` の残高差分・上限（合算50CU/1B）/予備30CU、入力/生成/学習epoch/評価トークン分離。
8. **Colab VM回収対策**
   - Stage A2では2回VM回収でログ喪失。A3ではイベント/会話状態/生成データを定期ローカル退避し、30分以上の実時間完走ログを確認すること。

## 2. Neonに期待する独立検証（未実施）
- 上記の再実行と、Stage A3の結果・主張・動画・デモ・Androidテストの独立再現。
- 人間評価（40〜100件以上ブラインド）の実施または評価設計監査。
- 実機 Motorola edge 40 の推論時間・メモリ・電力・発熱、実SQLite削除再起動、実API課金検証。
- ライセンス最終確認（Qwen/埋め込み/Teacher出力、OSSゲーム素材、VLM、LiveCC/VideoLLM-online等）。
- 本書は引継ぎ依頼であり、Neonによる監査完了を意味しない。`handoff_required=true` を維持する。

## 3. A3実行後に判明した追加の引継ぎ事項（2026-12-22 JST）
- **実時間デモのロガー**: 実行版 `run_a3_realtime_demo.py` は表示ログの `reply_to_user` を存在しないキーで参照し常にnullだった。`realtime_metrics.json` は生成 `raw_preview` から `reply_to="user"` を下限値として復元。スクリプトは将来実行用に `reply_to` 出力へ修正済みだが、保存済み `data/realtime/realtime.jsonl` は旧版形式。独立再解析時は注意。
- **実時間デモのユーザー割込み**: 保存ログ実行時はユーザー追加時に即時キャンセル/再計画を呼ばず、ブロッキング生成のため、in-flight/queued台詞が先に表示され応答遅延が発生した。エンジン/Javaの `replan_after_screen_change(user_interrupt=True)` は配線済みだが、デモハーネス側は後の修正まで未配線。本番想定では即時破棄・再生成が必要。
- **Teacher JSON truncation**: continuous 76/96、preference候補 118/120、longterm 14/15 は末尾truncationで `fragment_objects` 回収（完成イベントのみ、デフォルト補完なし）。実時間でも5発言要求時に0パース8回。strict JSON率を上げるためmax_new_tokens増加・スキーマ短縮が急務。E_8は1/8失敗。
- **Judgeプロンプト**: `run_a3_judge.py` のRUBRIC JSON例 `"reason":"短い理由"` をJudgeが複写（preference 96/120、continuous 21/32）。数値スコアは独立Judge出力だが理由文の質的根拠は使えない。RUBRIC修正・再評価が必要。
- **独立Judge負け**: D_continuous overall 3.25 vs C_normal 3.50（n=16）。状態情報過多・説明調・発言数減が仮説。大規模追加検証なしで「自然な連続会話完成」と宣言しない。
- **Androidログ/計測**: 実機・エミュレータ・電力・実DeepSeek API・SQLite再起動は未実施のまま。JVM 867 testsは成功。
- **A3例外**: 実時間デモのsession `engawa-mcd-a3c` は0.41分で旧バグにより失敗（0.95 CU消費）。最終実行は `engawa-mcd-a3d`（10:25 JST開始、10:57完了、計画30.05分に対し30.35分）。詳細・最終残高は `GAME_COMMENTARY_REPORT.md`, `GPU_RESOURCE_LEDGER.json`, `logs/cu_usage_log.jsonl`。

## 4. A3最終実行結果（2026-12-22 10:58 JST時点）
- 実時間30分デモ a3d: 壁時計 **30.35分**（1820.99秒）、43 call、91,688入力/21,663出力tok、表示90（発話81+沈黙9）、知覚59/59（自作画面）、エラー0、`complete=true`。strict JSON 16/43、fragment回収19、0パース8（ゲーム5発言要求）。`GAME_COMMENTARY_REPORT.md` 参照。
- セッション停止確認: `sessions` なし、balance **258.97 CU**、rate **0.00/hr**、active assignments **0**。A3追加CU **4.21**（開始263.18 − 最終258.97）。`GPU_RESOURCE_LEDGER.json`, `logs/cu_usage_log.jsonl`。
- Token台帳: Teacher 342,350/104,704 + realtime 91,688/21,663 = **560,405 tok**（Judge未計測分を除く）。1B上限内。A3追加42.11 CU上限内、残高30 CU以上。
- 再検証で優先すべき点: (a) Judge RUBRICの理由例修正→preference/continuous再採点、(b) 実時間ハーネスのストリーミング/非ブロッキング化・ユーザー即時replan（コミット版スクリプトはreplan修正済み）、(c) 5発言要求のスキーマ/トークン上限改善、(d) 画面グラウンディング・話題転換の独立・人間評価、(e) 実機/実API/人間評価/Neon独立監査。
