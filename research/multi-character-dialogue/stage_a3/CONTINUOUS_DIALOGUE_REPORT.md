# CONTINUOUS_DIALOGUE_REPORT — 履歴・記憶・画面状態を共有した連続二人会話

- 日付: 2026-12-22 JST
- データ: `stage_a3/data/teacher_runs/continuous.jsonl`（16コンテキスト×3ターン×2方式=96生成、C_normal 48 / D_continuous 48、教師 Qwen3-8B 4bit）
- 独立Judge: `stage_a3/data/judge_runs/continuous_judge.jsonl`（Qwen2.5-14B-Instruct 4bit、32会話=16ctx×2方式、方式名非提示）
- 集計: `stage_a3/results/continuous_metrics.json`、実装: `stage_a3/scripts/a3_engine.py` / `run_a3_teacher.py`
- 監査・比較基準: `stage_a3/A3_INDEPENDENT_AUDIT.md`、`stage_a3/TURN_TAKING_REPORT.md`

## 1. 比較設計
- **C_normal**: 通常の複数キャラ会話プロンプト。「AとBの掛け合いを書け」程度の一般的指示で、A3の状態機械・履歴・記憶検索・スキーマ強制を使わない。
- **D_continuous**: A3継続会話エンジン。プロンプトに現在のペルソナA/B、画面状態と最近の画面変化、直近履歴、現在の話題、未解決の質問/冗談、既存 `SharedDialogueMemory` の共有記憶検索上位（文字bigram top-k補助）、3辺関係（u_a, u_b, a_b）、最新ユーザー発言、直前に表示した台詞、未表示の先読み、重複禁止リストを含める。
- 両方式に同じ場面・ペルソナ・記憶・ユーザー割込み・画面イベントを提示。Dのみ3ターン目でイベント変化とユーザー割込みを状態に注入し、未表示先読みを再計画（表示済みは不変）。
- プロンプトに**具体的な例文台詞を含めない**。パーサは欠損した emotion/stance/timing/reply_to をデフォルト補完せず `present` フラグで別集計し、`neutral/250/None` の捏造をしない。

## 2. 結果（実モデル生成、同一教師・同一条件）

### 2.1 自然さ・多様性・非交互性（TalkMatrix系の構造指標。人間の面白さではない）
| 指標 | Stage A2実ログ | C_normal | D_continuous |
|---|---:|---:|---:|
| 生成数 / 発言数 | 642発言/222イベント | 48 / 165 | 48 / 124 |
| 例文 `え、今の見た？` / `見た見た、すごいな。` share | **23.99%** | 0.0% | **0.0%** |
| 完全一致重複率 / 言い換え率（bigram≥0.80） | 多発 / 未計測 | 0.0% / 0.0% | 0.0% / 0.0% |
| 文脈具体語ヒット率 | 未計測（低） | 29.34% | **55.73%** |
| 最初がA / B | 100% / 0% | 75.0% / 25.0% | **43.75% / 56.25%** |
| 同一話者連続遷移率 | 0% | 0.0% | **4.17%** |
| 上位パターン | 固定交互 | `ABA`(24), `ABB`等 | `BAB`(17), `ABA`(14), `BB`(2) 等 |
| 沈黙イベント | 0 | 0 | **0** |
| 平均文字数/発言 | - | 22.6 | 27.4 |

### 2.2 モデル明示フィールドと記憶引用（parserデフォルトとの分離）
| 指標 | A2実ログ | C_normal | D_continuous |
|---|---:|---:|---:|
| emotion 非null率 | 0%（neutral固定） | 30.9% | **100%** |
| stance 非null率 | 未計測 | 1.0%* | **98.3%*** |
| model timing_ms 非null率 | 0%（250固定） | 91.7% | **100%** |
| reply_to 非null率 | 0%（None固定） | 69.1% | **87.9%** |
| memory_ids 付与率（イベント） | 0% | 40.1% | 62.9% |
| 引用memory IDが提示IDと一致 | - | **0/60（全件不正/捏造）** | **83/84（98.8%）** |
| ユーザー発言レコードで `reply_to="user"` 明示 | 0/37 | 4/12 | **3/12（25%）** |

\* Dの生成後に候補外stanceをnull化しないようパーサを修正した。teacher実行時点の一部JSONは旧パーサ経由のため、98.3%は保守的下限。Cは汎用ラベル中心のため低い。

- **会話行動の種類**: Dは `tsukkomi`30, `boke`29, `joke_react`21, `observation`20, `question`16, `disagree`3, `surprise`1, `concerned`1 等。Cは `dialogue`38, `statement`30, `response`16, `comment`12, `reaction`11 等の汎用ラベルに分散。ラベルの語用的一致は人間/Judge確認が必要。
- **記憶の正直さ**: Cは記憶をプロンプトに与えていないのに60件のmemory IDを引用し、すべて不存在的/未提示IDだった。Dは記憶カタログを提示し、84件中83件が提示IDまたは画面観測IDと一致。残り1件は引用形式の揺れ/未提示IDで、捏造ゼロとは主張しない。

## 3. 独立Judge評価（Qwen2.5-14B-Instruct 4bit、16ctx×2方式）
9観点を5段階で採点。方式名は提示せず、同じ文脈で独立に採点。

| 観点 | C_normal (n=16) | D_continuous (n=16) | 差分(D-C) |
|---|---:|---:|---:|
| react_natural | 3.375 | 3.312 | -0.063 |
| joke_fresh | 2.188 | 2.125 | -0.063 |
| interaction | 3.625 | 3.562 | -0.063 |
| context_specific | **4.062** | 3.875 | -0.187 |
| surprise_natural | 2.750 | 2.688 | -0.062 |
| length_balance | 3.938 | 4.000 | +0.062 |
| topic_continuity | **4.062** | 4.000 | -0.062 |
| persona_consistency | **4.812** | 4.688 | -0.124 |
| low_explanation | 3.688 | 3.812 | +0.124 |
| **overall** | **3.50** | **3.25** | **-0.25** |
| user_reply | null | null | - |

- **正直な結論**: D_continuousは「例文模倣0・履歴参照・記憶引用の高整合・モデルフィールド明示・B先行/非交互」を達成したが、独立Judgeの総合スコアではC_normalを上回らなかった（3.25 vs 3.50）。judgeの理由には「反応は自然だが驚き・新鮮さ・掛け合いの面白さが弱い」「キャラの個性は出るが状況説明寄り」が目立った。
- `user_reply` は全32件でnull（Judgeがユーザー発言なし/評価不能と判断、またはJSONでnull返却）。ユーザー応答の質は独立Judgeで測れていない。Dの明示reply_to=userは3/12（25%）に留まり、目標（意味応答≥70%）は未達。プロンプトに「最新ユーザー発言へ最優先で意味応答」を追加した改良版を実時間デモ（30分、`GAME_COMMENTARY_REPORT.md`）で追加検証した。
- このJudge結果は**合成LLM評価**であり人間GTではない。順位・差0.25は小標本（n=16）で統計的意義を主張しない。

## 4. なぜDがJudge総合で勝てなかったか（原因仮説）
1. **状態情報過多による説明調**: 履歴・記憶・画面・関係を全部載せたため、モデルが無難な状況説明/確認に寄り、Cより冒険的なボケ・ツッコミの応酬が減った可能性。
2. **トークン/スキーマ負荷**: Dは124発言（1生成あたり平均2.58）でC165より発言数が少なく、テンポ・掛け合い量が不足。長いJSONスキーマと状態プロンプトが生成予算を圧迫。
3. **記憶引用の満足**: 提示IDを正しく引用できても、それが会話の面白さに寄与するとは限らない。Judgeの `joke_fresh` は両方式とも2.1前後で低い。
4. **小規模Pilot**: 16ctx・単一教師・単一Judge。プロンプト1回のチューニングで順位が反転し得る。

## 5. 再現
```powershell
# Colab L4: Qwen/Qwen3-8B 4bit
python run_a3_teacher.py --model Qwen/Qwen3-8B --out-dir /content/a3_out --tasks continuous --load-4bit
# 独立Judge: Qwen/Qwen2.5-14B-Instruct 4bit
python run_a3_judge.py --teacher-dir /content --out-dir /content/a3_out --model Qwen/Qwen2.5-14B-Instruct --load-4bit --task continuous
python -X utf8 stage_a3\scripts\analyze_a3.py --teacher-dir stage_a3\data\teacher_runs --out-dir stage_a3\results
```

## 6. 限界・未完了
- 教師生成の多くでトークン上限によるJSON途中打切りが発生し、`fragment_objects` が完成済みイベントのみ回収した（continuous 76/96、longterm 14/15、preference候補 118/120）。D発言数がCより少ない一因であり、不完全イベントのデフォルト補完はしていない。生成上限/スキーマ設計は改善余地。
- Pilot規模（16ctx×3ターン）で、大規模生成（Phase 7の1,000〜3,000件以上）は未実施。ユーザー指示によりPhase 0の修正検証を優先。
- 人間評価（ブラインド48サンプル）はシートのみで未実施。
- ユーザー応答の意味評価、3者会話の自然な割込み復帰、沈黙の生成は限定的。
- 独立Judgeの `user_reply` null問題と、Judgeスコアの分散（overall 3.25 vs 3.50）は標本を増やして再検証が必要。
- Teacher生成の大半（continuous 76/96、preference 118/120、longterm 14/15）はJSON末尾truncationのため `fragment_objects` で完全イベントのみ回収した（要求4発言に対し3発言など）。これはDの発言数がCより少ない一因でもあり、strict JSON生成の改善（max_new_tokens増加・スキーマ簡素化）が望ましい。実時間デモ（30分）はmax_new_tokens=560でstrict JSON全成功。
- DがCに勝てなかった事実を保存し、「A3で自然な掛け合いが完成した」とは主張しない。改善の実証は次段（Neon/追加Pilot）の課題。
