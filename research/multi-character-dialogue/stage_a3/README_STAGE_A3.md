# Stage A3 — 自然な複数キャラ連続会話・先読み・選好・長期関係・Android debug経路

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`（Stage A2基準 `a99c234540043fbd2ea1735bfc6a40ebbf3228a8` は保持。Stage A3は `stage_a3/` 配下に追加）
- 状態: コード・Pilot生成・独立Judge・分析・Android JVMテスト・**実時間30.35分デモ（完走）**・ドキュメント・動画・台帳は完了。人間評価・実機/エミュレータ・実DeepSeek API・Neon独立監査は未実施（`handoff_required=true`）。
- 有料API: **0回 / $0**。Irodori TTSなし。mainマージ・既定ON・公開リリースなし。

## 1. 最初に読むもの
1. `FINAL_REPORT.md` — 全体の達成・未達・限界・次段引継ぎ
2. `A3_INDEPENDENT_AUDIT.md` / `A3_BASELINE_FAILURES.json` — Stage A2実ログの独立監査（例文share 23.99%等）
3. `A3_RESEARCH_PROTOCOL.md` — 事前登録した目標・分割・評価方針
4. `CONTINUOUS_DIALOGUE_REPORT.md` — 継続会話の実モデル比較（Dが独立Judge総合でCに負けた事実を含む）
5. `TURN_TAKING_REPORT.md` — 非交互/B先行/emotion/timing/reply_to/記憶引用
6. `STREAMING_LOOKAHEAD_REPORT.md` — A–G先読み・API呼び出し削減・ストリーミングfail-closed
7. `PREFERENCE_LEARNING_REPORT.md` — good同士選好・独立Judgeラベル・過学習/限界
8. `LONG_TERM_RELATIONSHIP_REPORT.md` — 5日スパン・有界関係・削除記憶・内輪ネタ
9. `GAME_COMMENTARY_REPORT.md` — 実時間30分デモ・画素知覚・被験的限界
10. `ANDROID_INTEGRATION_REPORT.md` — debug限定・既定OFFの純Java実装とJVM 867 tests
11. `OSS_REPRODUCTION_REPORT.md`, `DISTILLATION_REPORT.md`, `DATASET_CARD.md`, `MODEL_CARD.md`, `HUMAN_EVALUATION_PROTOCOL.md`, `API_COST_REPORT.md`, `REPRODUCE_STAGE_A3.md`
12. `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `logs/cu_usage_log.jsonl`, `videos/video_report.json`

## 2. 主要成果（数字は各レポート参照）
- Stage A2の重大欠陥を修正: 例文模倣 23.99% → A3 **0%**、A固定先頭 100% → **43.75%**（B 56.25%）、同一話者連続 0% → **4.17%**、emotion 0% → **100%**、memory引用 valid 0/60 → **83/84**。
- 状態エンジン（履歴・画面・話題・未解決・記憶・3辺関係・最新ユーザー・表示済み/未表示・再計画）を新規実装。プロンプトに具体例文なし。parserデフォルト補完なし。既存 `SharedDialogueMemory` 再利用（新規DBなし）。
- 先読みA–G実生成比較: 可変長で呼び出し **-77.3%**（オフラインシミュレーション）。E_8は1/8パース失敗、A2 replan学生は過剰再生成でFより悪化。
- ストリーミング/UTF-8逐次パーサをPython/Javaでfail-closedテスト（Python 6/6、A3 Java 5/5、全JVM 156 suites/867 tests/0 failures）。
- 選好ランカー: e5_pairwise_logisticが合成Judge sealed test pairwise acc **0.706**（34ペア、人間GTではない）。
- 長期: 3ペア×5日、関係値有界・非単調、削除記憶誤想起0、内輪ネタ言及1件のみ、day180で1ペア0発言。
- 実時間30分デモ（0–10分雑談、10–30分画素知覚の自作アクションゲーム実況）: 結果は `GAME_COMMENTARY_REPORT.md`。画素知覚は合成フレーム144枚でラベル正解率1.00（手作り模様限定、実画面性能ではない）。

## 3. 正直な未達・負の結果（隠さない）
- **独立Judge総合: D_continuous 3.25 vs C_normal 3.50（n=16、合成Judge）**。状態を載せても面白さ・新鮮さはCを上回らなかった。
- ユーザー明示応答 `reply_to="user"` は連続会話Pilotで **3/12**。実時間デモではロガーのキー誤りで表示ログ上は常にnull（生成`raw_preview`から下限値を復元、詳細はGAME報告）。
- 沈黙イベントは連続会話Pilotで0（実時間デモではモデルがSILENCEを複数生成）。
- 実時間デモは反復（靴下・鍵・宝箱ループ）やユーザー発言への応答弱さが見られた（最終集計参照）。
- Teacher生成の多くはトークン上限によるJSON truncationのため `fragment_objects` で完成イベントのみ回収（デフォルト補完なし）。strict JSON生成は実時間デモでは全成功。
- Judgeプロンプトの理由例「短い理由」をJudgeがそのまま複写（preference 96/120、continuous 21/32）。数値スコアは変動するが理由文の質は低く、再評価が必要。
- 大規模生成（Phase 7: 1,000〜3,000+件、1万/3〜5万/10万+）、SFT/LoRA/DPO本番学習、新規ONNX、A3データでのreplan再学習は**未実施**（Phase 0修正検証を優先したため）。
- 人間評価48サンプルは**空欄**（未実施）、実機/エミュレータ/電力/実DeepSeek APIは未実施。Neon独立監査が必要。

## 4. ディレクトリ
- `scripts/`: `a3_audit_baseline.py`, `a3_engine.py`, `a3_contexts.py`, `a3_game_env.py`, `run_a3_teacher.py`, `run_a3_lookahead_retry.py`, `run_a3_judge.py`, `analyze_a3.py`, `analyze_a3_realtime.py`, `train_preference_a3.py`, `make_human_eval_a3.py`, `make_videos_a3.py`, `test_a3_engine.py`, `build_ledgers_a3.py`
- `data/teacher_runs/`, `data/teacher_runs2/`, `data/judge_runs/`, `data/realtime/`
- `results/`（metrics, judge jsonl, perception, preference models）
- `human_eval/`（空欄48件シート＋キー）
- `videos/`（実時間デモ3本、Stage A/A2/A3比較、6ジャンル比較、report）
- `logs/`（download/watch/cu_usage）
