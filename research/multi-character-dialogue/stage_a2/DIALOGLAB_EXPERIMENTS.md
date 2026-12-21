# DIALOGLAB_EXPERIMENTS — 自然な会話制御（ターン・相づち・割込・沈黙・テンポ）

- 上流: `ecruhue/DialogLab` commit `78194340a1`、MIT（コード）。Ready Player Me アバターは独自規約のため不使用。実行には OpenAI/Gemini API キーと Node/React 環境が必要。
- 実施内容: 上流 `server/agent.js`（interruptionInfo, derailer mode, proactiveThreshold, fillerWords）、`server/conversationmemory.js`（短期保持と要約）、`server/verificationAPI.js`（coherence/sentiment のJSON評価）をコード監査し、その会話制御概念をローカル教師 Qwen3-8B で再現。上流 Node アプリ本体の起動・API呼び出しは未実施。
- スクリプト: `stage_a2/scripts/generate_extras.py`（turn-taking データ生成、max_new_tokens 420）、`stage_a2/scripts/dialoglab_experiment.py`
- 生データ: `stage_a2/data/gen_turntaking.jsonl`（96件、パース成功65件=68%）、`stage_a2/results/dialoglab/dialoglab_results.json`

## 1. 生成した会話制御データ（6場面、意図的に非交互を指定）
- 有効65会話、平均 8.22 発話（合計 534 発話）。
- **非交互ダイアログ率 0.8923**（58/65）。厳密交互は7件のみ。
- 同一話者の連続発話率 0.2068（A→B→B→A 等）。top patterns: `ABBABABA`(12), `ABBABAB`(10), `ABBABABAB`(10), `ABBAABBA`(5) など。DialogLab が目的とする「機械的A→B交互を避ける」挙動が実データに現れた。
- 発話タイプ: main 331, backchannel 104（19.5%）, interrupt 43（8.1%）, silence_end 56（10.5%）。
- emotion は54種類（top: neutral 168, excited 53, confused 31, annoyed 26, surprised 26, suspicious 25...）。ただし自由生成のため正規化ラベルではない。
- timing_ms: P50 **250ms**、P95 **1200ms**。100〜500msの短い掛け合い 88.6%、800〜1500msの長い間 11.4%。100〜500ms の短い候補と感情的な場での長い間を共存させた。
- reply_to 付与率 23.0%。

## 2. 次話者予測（DialogLab の talker scheduling の学習版）
- 469 prefix 例（train 299 / dev 42 / test 128、会話IDでグループ分割）。
- 交互ルール（直前話者の反対を予測）: dev **0.7619** / test **0.8047**（dev macro F1 0.7614）。
- TF-IDF char1-4 + logistic regression: dev 0.7143 / test **0.6875**（macro F1 0.6875）。dev の同一話者継続予測率 42.9%。
- 解釈: 非交互を含むデータでも「交互」が依然として多数派のため、単純交互ルールが強く、文脈テキストからの次話者予測はまだ交互ルールを上回れなかった。42.9% は同一話者継続も予測しているが精度が不足。**発話タイミング/バックチャネル/割込の予測は別問題であり、話者予測の高精度を自然さの証明にしない。**
- 改善方向: 発話タイプ・reply_to・timing_ms を多クラス/回帰で同時学習、話者状態・割込フラグの時系列モデル、LLM の判断補助。Neon 引継ぎ事項。

## 3. 再生タイミング・シミュレーション（実通信遅延ではない）
- 観測 timing_ms 分布から3000ターンを再生:
  - 固定 1200ms スロット: 平均 1200ms、900ms超率 1.000
  - 適応 timing ポリシー（観測分布使用）: 平均 **317.1ms**、P95 1000ms、900ms超率 5.47%
- これは**再生ポリシーのシミュレーション**であり、ネットワーク/API 実測遅延ではない。実時間実況の遅延は A2-5 の realtime run（壁時計）で別途計測。
- 短い掛け合い 100〜500ms と長い発言 800〜1500ms の候補を分離。発話頻度増加＝テンポ向上とは扱わない（stale率・内容整合・割込成功率も同時評価）。

## 4. 限界・未実施
- 上流 DialogLab の Node サーバ・3Dアバター・LLM verification API は実行していない（APIキー・アバター規約）。ローカル概念再現のみ。
- 生成会話のパース成功率は 68%（初回 0% は max_new_tokens 不足による truncation、420 に増やして改善）。生成失敗・堅牢性は課題。
- ユーザーを含む3者会話の制御はプロンプトで一部生成したが、発話権の明示的 USER ラベルは未検証。
- 予定会話と即興的反応の両立、割込への応答成功率の独立評価は A2-5 実況側で一部実施。人間による自然さ評価は未実施。
