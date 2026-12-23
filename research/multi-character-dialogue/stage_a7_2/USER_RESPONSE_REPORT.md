# USER_RESPONSE_REPORT — Stage A7.2 Phase 2

## 1. 分母・分子・判定方法の再確認（A7実測480 user行）
- 旧レポート55.9%の正体: **duoモード×strict成功行のみ**のlegacy buyer rate（分母177行）。全user発言行（480行）のlegacy rateは **43.8%**、strict成功行のみlegacy **60.9%**（n=345）。
- refined（15種別・優先度対応の決定論的検証）: 全行 **69.6%**、strictのみ **96.8%**、duo strict **96.6%**。旧miss→refined hit 124行（25.8%）。**分母と種別を区別しないと応答率は誤って低く/高く見える**。
- P1明示質問・呼びかけ・訂正（320行）: legacy全行 35.3% / strictのみlegacy 50.2% / strictのみrefined **95.1%** / 全行refined 66.9%。形式失敗が全体応答率を押し下げている。
- ユーザー発言15種のうちA7既存シナリオは direct_question / call / correction / topic_change / impression / surprise / dissatisfaction / short_backchannel / laugh / user_intent 等を含むが、**停止要求・他人会話・ゲーム音声・動画台詞・誤認識は含まれない**（新規critical 9件で補完）。

### A7既存 user行: 種別別
| user_type | priority | n | legacy全部 | refined全部 | strict率 | refined strict内 |
|---|---|---|---|---|---|---|
| direct_question | P1 | 320 | 35.3% | 66.9% | 70.3% | 95.1% |
| dissatisfaction | P2 | 36 | 55.6% | 55.6% | 55.6% | 100.0% |
| impression | P2 | 16 | 75.0% | 75.0% | 75.0% | 100.0% |
| short_backchannel | P2 | 40 | 65.0% | 82.5% | 82.5% | 100.0% |
| surprise | P2 | 28 | 35.7% | 78.6% | 78.6% | 100.0% |
| user_intent | P2 | 40 | 72.5% | 82.5% | 82.5% | 100.0% |

## 2. 優先度ポリシー（実装候補）
- P0 停止・取消・拒否: prefetch即キャンセル、1文了解、会話停止（deadline 100ms）。
- P1 明示的質問・呼びかけ・訂正: prefetchキャンセル、1文目で直接応答、最大2文、キャラ掛け合いを回答より先に置かない（deadline 100ms）。
- P2 ユーザー参加（感想・驚き・不満・相槌・笑い・意図・話題変更）: 会話の中心へ移動、自然反応（強制回答しない）、最大2文。
- P3 重要な画面変化 / P4 キャラ同士の掛け合い / P5 通常自発 / P6 軽い相槌・非言語。
- ambient（他人会話・ゲーム内音声・動画台詞）は**ユーザーターンとして扱わず応答しない**。誤認識はclarifyのみで捏造回答しない。
- 実装: `scripts/a72_user_arbiter.py`（Python候補）、`android/src/dev/muse/research/dialogue/A72UserArbiter.java`（Android候補）。ユニットテスト10/10 PASS、制御ケース45件で分類45/45・決定45/45一致（host検証、実機未実施）。

## 3. A7.2 実DeepSeek生成 U_user_priority（61行: 既存52 user + 新規critical 9）
- 入力: 全52既存userシーンに、停止2・訂正1・呼びかけ1・他人会話1・ゲーム音声1・動画台詞1・誤認識1・笑い1の9ケースを追加。隔離OpenCode Go実生成、61行・176438 tokens。
- 実測: strict parse **60.7%**、refined応答（strict内） **97.3%**（duo strict 100.0%）、全行refined 59.0%（parse失敗24件が低下要因）。
- 既存52シーン: strict 59.6% / strict内refined 96.8% / 全行refined 57.7%。P1明示質問: strict内refined **95.2%**（全行 58.8%）、P2参加: strict内refined 100.0%。
- 新規critical 9: strict 66.7% / strict内refined 100.0%。停止要求は **2/2** で了解応答（strict内）。呼びかけ応答あり。ambient 3件はアービターが生成前抑制する設計（生成した場合の出力は評価対象外だが、誤ってユーザー扱いしないことを優先度テストで確認）。
- 既存A7の同一52シーン（全方式A-H）: strict率 71.9%、refined strict内 96.8%。Uプロンプト単独では形式失敗のため全行応答率が伸びず、**strict内応答は97%前後でほぼ同等〜僅増**。目標「明示質問応答98%以上」は**全行では未達**、strict内P1 95〜97%で未達。
- 次の改善仮説: Uプロンプト × 行形式（pipe/stream_end/ndjson）＋失敗時1回再試行＋単一話者/短答ガードで、形式失敗と応答漏れを同時に減らす。停止要求は現状2/2成功を維持。ambientは端末ArbiterでAPI呼び出し自体を抑制。

### 新U 種別別
| user_type | priority | n | strict率 | refined全部 | refined strict内 |
|---|---|---|---|---|---|
| call | P1 | 1 | 100.0% | 100.0% | 100.0% |
| correction | P1 | 1 | 0.0% | 0.0% | - |
| direct_question | P1 | 34 | 61.8% | 58.8% | 95.2% |
| dissatisfaction | P2 | 4 | 75.0% | 75.0% | 100.0% |
| game_audio | P6 | 1 | 0.0% | 0.0% | - |
| impression | P2 | 2 | 100.0% | 100.0% | 100.0% |
| laugh | P2 | 1 | 100.0% | 100.0% | 100.0% |
| misrecognition | P5 | 1 | 100.0% | 100.0% | 100.0% |
| others_conversation | P6 | 1 | 100.0% | 100.0% | 100.0% |
| short_backchannel | P2 | 4 | 50.0% | 50.0% | 100.0% |
| stop_request | P0 | 2 | 100.0% | 100.0% | 100.0% |
| surprise | P2 | 3 | 33.3% | 33.3% | 100.0% |
| user_intent | P2 | 5 | 40.0% | 40.0% | 100.0% |
| video_line | P6 | 1 | 0.0% | 0.0% | - |

### 新規critical 9件の出力
| id | type | priority | strict | lines | text (抜粋) |
|---|---|---|---|---|---|
| a72_u001 | stop_request | P0 | 100.0% | 1 | 了解、止めるね。 |
| a72_u000 | stop_request | P0 | 100.0% | 1 | 了解、静かにするね。 |
| a72_u002 | correction | P1 | 0.0% | 0 | (parse fail) |
| a72_u003 | call | P1 | 100.0% | 2 | 聞こえるよ。……ミナって、誰のこと？ / 図書館だから、声はひそめようね。 |
| a72_u004 | others_conversation | P6 | 100.0% | 3 | 了解、今は聞き役に回るね。 / 照明が明るくなって、少し見やすくなった。 / カフェオレ、冷めないうちに飲もうか。 |
| a72_u005 | game_audio | P6 | 0.0% | 0 | (parse fail) |
| a72_u006 | video_line | P6 | 0.0% | 0 | (parse fail) |
| a72_u007 | misrecognition | P5 | 100.0% | 1 | 空耳かも。でも砂嵐に声が混ざってる気がする。 |
| a72_u008 | laugh | P2 | 100.0% | 2 | あはは、そんなに受けるとは思わなかった。 / ねー、また笑いすぎて落ちそうになるかも。 |

## 4. 限界
- refined応答判定は決定論的ヒューリスティックで、人間の意図理解・文脈判断の正解ではない。人間/独立Judgeは未実施（UNVALIDATED）。
- 「応答率」を報告する際は必ず分母（全行/strict/対象種別）を明記する。旧55.9%をそのまま全体応答率として引用しない。
