# DATASET_CARD — Stage A3

- 日付: 2026-12-22 JST
- データセット名: `engawa-stage-a3-continuous-dialogue-pilot`
- 教師生成モデル: `Qwen/Qwen3-8B` (Apache-2.0)、4bit nf4、Colab L4
- 独立評価モデル: `Qwen2.5-14B-Instruct` (Apache-2.0)、4bit nf4（合成LLM Judge、人間GTではない）
- スクリプト: `stage_a3/scripts/a3_engine.py`, `a3_contexts.py`, `run_a3_teacher.py`, `run_a3_lookahead_retry.py`, `run_a3_judge.py`, `analyze_a3.py`
- 生データ: `stage_a3/data/teacher_runs/`, `data/teacher_runs2/`, `data/judge_runs/`
- ライセンス/来歴: 自作の場面・人格・記憶・ルールのみ。既存作品・実況動画・個人データ・有料API出力を含まない。教師出力の合成データ。再配布・蒸留利用の最終確認はオーナー承認事項。

## 1. 成果物と規模（Pilot検証スケール。大規模拡張は未実施）
| ファイル | 内容 | レコード/発言 | 教師入力tok | 教師出力tok | 備考 |
|---|---|---|---:|---:|---|
| `teacher_runs/continuous.jsonl` | C_normal（通常複数キャラプロンプト）とD_continuous（A3状態エンジン）、16自作コンテキスト×3ターン | 96生成 / 307発言（C165, D142/受容124+未表示等） | 92,711 | 32,951 | 同一場面・人格・記憶条件。3ターン目にイベント変化・ユーザー割込み注入。 |
| `teacher_runs2/lookahead.jsonl` | 先読み方式A-G（1/2/4/6/8/可変/可変+replan）、8コンテキスト×7方式 | 56生成 / 236発言 | 71,365 | 25,979 | 現在話題の連続発言。未来画面の事実は入力しない。E_8は1ctxパース失敗。 |
| `teacher_runs/longterm.jsonl` | 同一3ペアをday 1/7/30/90/180で継続、共有体験/関係性/削除記憶を引継ぎ | 15生成 / 33発言 | 25,292 | 5,100 | 関係性更新は著者定義の共有イベントスケジュールに基づく（創発的学習ではない）。 |
| `teacher_runs/preference_candidates.jsonl` | 良質会話同士の選好候補（20コンテキスト×6候補、温度違い） | 120生成 / 323発言 | 152,982 | 40,674 | 独立Judge Qwen2.5-14Bで採点（`data/judge_runs/preference_judge.jsonl`）。 |
| `judge_runs/continuous_judge.jsonl` | C vs D の同一文脈会話を方式名非提示で独立Judge採点 | 32会話（16ctx×2方式） | - | - | 合成ラベル。人間評価は未実施。 |
| `judge_runs/preference_judge.jsonl` | 選好候補120件の独立Judge採点（9観点+overall+user_reply） | 120候補 | - | - | `preference_metrics.json` 参照。 |
| `stage_a3/A3_BASELINE_FAILURES.json` | Stage A2リアルタイム実ログの独立集計 | 642発言/222イベント | - | - | A3独立監査の根拠。 |
| `data/realtime/realtime.jsonl` | 実時間30.35分デモ（0–10分雑談、10–30分画素知覚ゲーム実況） | 43生成 / 表示90発言（発話81+沈黙9）、知覚59 | 91,688 | 21,663 | 学習データではなく実行時ログ。strict JSON 16/43、fragment回収19、0パース8（ゲーム5発言要求）。 |

- **合計**: 教師生成 287レコード、899発言（一部未表示含む）、教師入力 **342,350 tok**、教師出力 **104,704 tok**（上記4ファイル合計）。
- **Phase 7のPilot目標1,000〜3,000件に対して未達**: 本A3はPhase 0の重大な欠陥（例文模倣・履歴なし・parserデフォルト・弱い割込判定・未来イベント先読み）を修正し、小規模な検証で改善を確認することを優先した。**Round 1（1万）・Round 2（3〜5万）・Round 3（10万+）は未実施**。ユーザー指示「これらを修正する前に同様のデータを大量生成してはならない」に従った。

## 2. コンテキストと分割
- `a3_contexts.py`: 自作コンテキスト。ペルソナ6ペア、シーン12種（日常雑談、ゲームアクション/探索/パズル/戦略/物語/予測不能、ボケツッコミ、意見対立、ユーザー割込み等）、共有記憶（shared_event）と内輪ネタ（inside_joke）。
- 分割: `context_split(context_id)` のSHA-256で train/dev/test（60/20/20）に**context単位**で割当。同一コンテキストの全ターン・全候補は同一split。教師生成時のコンテキストID `a3_cXXXXX` で追跡可能。
- 選好候補は context_id でグループ化し、train/dev/testのコンテキストを跨いでペアを作らない（`train_preference_a3.py`）。
- 漏洩防止: Stage A2のtestや学習済み品質学生の学習データをA3生成・評価に混入していない。A3コンテキスト・教師出力はすべて新規。
- 既知の混入・制限: 外部由来のデータはなし。ただしA3教師 Qwen3-8B は Stage A2 生成でも使った同一モデルであり、生成スタイルの相関は残る。独立JudgeはQwen2.5-14Bで分離。

## 3. ラベル・来歴の注意
- 会話テキストはすべて教師モデルの実生成。台本・テンプレート再生ではない。
- 選好ラベル・継続評価は独立LLM Judge（Qwen2.5-14B）による合成スコア。**人間GTではない**。
- 関係性の数値変化は、対話テキストから自動推論したものではなく、A3評価用に定義した共有イベント（day1/7/30/90/180）の極性・強度に基づく有界更新である。自然な関係性発展の証明ではなく、状態管理・非単調更新・記憶搬送・削除の検証用。
- 記憶IDの利用: D_continuousではモデルが引用した84件中83件がプロンプトに提示されたID/画面観測IDと一致（98.8%）。C_normal（記憶未提示）では引用60件すべてが未提示/捏造IDだった。提示外IDの引用はハルシネーション指標として扱う。
- 6発言/8発言スキーマはJSONが長く、E_8で1/8パース失敗、Stage A2由来の例文・デフォルト補完はA3プロンプト/パーサで除去済み。
- **Teacher出力のstrict JSON率**: `continuous` 20/96、`preference_candidates` 2/120、`longterm` 0/15、`lookahead` 55/56のみ完全strict JSON。残りは `max_new_tokens` 不足による末尾truncation等でJSON全体は不正だが、`parse_events` の `fragment_objects` フォールバックが**完全なイベントオブジェクトだけを回収**し、途中の壊れたイベント/末尾は破棄した（parse_metaにformat/errorを保存）。これはfail-closedのストリーミングパーサとは別の、バッチ救済処理である。実時間30分デモでは `max_new_tokens=560` で全呼び出しstrict JSON成功。理由・影響（生成発言数が要求より少ない等）は各レポートに記載。

## 4. 既知の品質問題
- ユーザー発言への応答が弱い（Dで明示reply_to=user 3/12、初回Dデータでは「今のキャラ誰？」に話題継続で返す例あり）。プロンプト最優先応答を追加した改良版を後続の実時間・検証で使用。
- 沈黙（silence）イベントはDで0件。許可はしたが生成されなかった。
- 一部のemotion/stanceが指定候補外（remark/comment/inquisitive等）で返る。A3パーサは候補外を欠損扱いにせず実文字列として保持するよう修正済み（初期teacher runの一部JSONは旧パーサで候補外をnull化しているため、metricsのstance_present_rateは保守的下限）。
- 独立Judge・教師出力の事実誤認、内部の矛盾、安全・倫理的問題の完全フィルタは未実施。人間レビュー必須。
- パース内訳: continuous 76/96・longterm 14/15・preference候補 118/120は、生成トークン上限による途中打切りJSONから `fragment_objects` で**完成済みイベントのみ**を回収（不完全な末尾イベントはemitせずfail-closed、捏造補完なし）。lookaheadは再計測で55/56がstrict JSON、1件（E_8）は不正制御文字で失敗。実時間デモ（max_new_tokens=560）は全呼び出しstrict JSON成功。生成トークン上限とJSONスキーマ長のトレードオフは残課題。
- 実時間30分デモの表示ログは、`reply_to_user` フィールドを誤ったキーで記録したため常にnull（エンジンは `reply_to=="user"` を保持）。`realtime_metrics.json` では生成 `raw_preview` から明示 `reply_to="user"` を下限値として復元。スクリプトは将来実行用に修正済み（保存ログは旧版実行時のもの）。
- 個人情報・実在人物なし。

## 5. 再現
```powershell
python -X utf8 stage_a3\scripts\a3_audit_baseline.py
python -X utf8 stage_a3\scripts\test_a3_engine.py
python -X utf8 stage_a3\scripts\a3_game_env.py stage_a3\results\perception_a3.json
# Colab L4: Qwen3-8B 4bit
python run_a3_teacher.py --model Qwen/Qwen3-8B --out-dir /content/a3_out --tasks continuous,lookahead,longterm,preference --load-4bit
python run_a3_lookahead_retry.py --model Qwen/Qwen3-8B --out-dir /content/a3_out2 --load-4bit --n-ctx 8
# 独立Judge: Qwen2.5-14B-Instruct 4bit
python run_a3_judge.py --teacher-dir /content --out-dir /content/a3_out --model Qwen/Qwen2.5-14B-Instruct --load-4bit
# ローカル集計
python -X utf8 stage_a3\scripts\analyze_a3.py --teacher-dir stage_a3\data\teacher_runs --out-dir stage_a3\results
python -X utf8 stage_a3\scripts\train_preference_a3.py --teacher-dir stage_a3\data\teacher_runs --out-dir stage_a3\results
python -X utf8 stage_a3\scripts\make_human_eval_a3.py --teacher-dir stage_a3\data\teacher_runs --out-dir stage_a3\human_eval
```
