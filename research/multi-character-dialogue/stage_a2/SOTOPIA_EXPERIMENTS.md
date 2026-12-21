# SOTOPIA_EXPERIMENTS — 社会的交流・関係性・長期記憶のオフライン再現

- 上流: `sotopia-lab/sotopia` commit `a0aaafb440` (MIT)、`sotopia-lab/sotopia-pi` commit `245fa7bbfc` (Apache-2.0)。上流は OpenAI API キーと Redis (または local backend) を要求し、Sotopia-π は GPT-4 評価・Redis・LLaMA-Factory を要求。
- 実施内容: 上流コード/README を監査し、有料 API を使わずに、社会的交流の評価軸（関係性・信頼・共感・記憶の正直さ・迎合/捏造の回避・目標達成）をローカル教師生成の多日対話と既存 Engawa `SharedDialogueMemory` で評価。上流 Sotopia の Redis 環境・GPT-4 ロールプレイは未実行。
- スクリプト: `stage_a2/scripts/sotopia_experiment.py`、入力 `stage_a2/data/a2_dataset/`（有効3,892、good 2,682）
- 結果: `stage_a2/results/sotopia/sotopia_longterm_results.json`、`longterm_samples.jsonl`

## 1. 関係性ステージ別の言語プロファイル（教師生成、good 2,682件）

| 関係性 | n | 平均文字数 | 「です」率 | 「ます」率 | 「じゃん」率 | 「だろ」率 | 疑問文率 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 初対面 | 692 | 123.6 | 0.100 | 0.042 | 0.108 | 0.139 | 0.866 |
| 顔見知り | 674 | 122.5 | 0.071 | 0.042 | 0.093 | 0.175 | 0.862 |
| 親しい友人 | 639 | 119.5 | 0.064 | 0.027 | 0.119 | 0.189 | 0.917 |
| 長年の相棒 | 677 | 124.1 | 0.077 | 0.037 | 0.055 | 0.198 | 0.838 |

- 初対面で「です」率がやや高く「だろ」率が低い傾向はあるが、差は小さく単調ではない。教師は関係性ステージをプロンプトで与えられたが、表層言語への反映は弱い。**「関係性が自然に発展した」と主張できる証拠ではない。** 関係性表現の評価は意味的・人間的判断が必要。

## 2. 記憶・内輪ネタ・意見対立・訂正・沈黙・削除（シナリオ別マーカー）

| シナリオ | n | マーカー出現率 | 主なキーワード |
|---|---:|---:|---|
| 過去の思い出参照 (`memory_reference`) | 133 | **1.000** | 前/あの日/雨/覚え/夕日/坂/びしょ濡れ/一緒 |
| 内輪ネタ (`inside_joke`) | 133 | **1.000** | 靴下/宝箱/炭酸/味噌/罰ゲーム |
| 対照: 日常雑談 (`casual`) で同じ内輪ネタ語 | 134 | **0.000** | 靴下/宝箱 |
| 意見の対立 (`disagreement`) | 133 | 0.940 | でも/いや/違う/反対/だめ/待て/危険/安全/譲れ |
| 沈黙・終了 (`silence_end`) | 136 | 0.971 | 静か/黙/余韻/終わ/お疲れ/またね/… |
| 誤解と訂正 (`misunderstanding_correction`) | 134 | 0.993 | 違う/じゃなく/そうじゃ/見間違/訂正/青/赤/レギオン |
| 削除・触れない (`memory_deletion`) | 131 | 0.657 | 触れない/やめ/別の話/削除/覚えてない/忘れ |

- 内輪ネタ語が内輪ネタ場面で100%、日常雑談場面で0%という強い対照は、教師が意図された記憶・内輪ネタを会話に取り入れていることを示す（もっともプロンプトに記憶文を直接含めた条件であり、検索選択能力の証明ではない）。
- 削除場面のマーカー率65.7%は「触れない」旨を明示する台詞が多いことを示す。削除済み内容の実際の非漏出・tombstone は下記の記憶ストア検証で別途確認。

## 3. Engawa 既存記憶・同意・削除の再利用（新規DBなし）
- `stage_a2/src/mcd/relationship_memory.py`（Stage A 参照実装）で多日共有イベントを追加し、`delete_memory("m3")` を実行:
  - `deleted_still_retrieved = false`（削除後の検索で m3 と派生 summary が再出現しない）
  - `lookahead_candidates_after_delete`: g1 が `discarded=true`, reason `memory_deleted`
  - audit: `{"op":"delete_memory","id":"m3","removed_derived":2,"discarded_candidates":1}`
- Java 側は既存 Stage A `DialogueMemoryStore` / `MultiCharacterDialogueTest.deletionConsentCorrectionPropagateToDerivedMemoryAndLookahead` が削除・同意撤回・tombstone 再出現拒否を検証済み（Stage A2 でも JVM テスト実行）。
- 記憶想起（A2-6 のメモリ選択タスク）: 場面文→6候補記憶から正解選択。dev 134クエリ:
  - rule char-overlap: recall@1 0.4328 / MRR 0.5719 / recall@4 0.7015
  - logistic learner: dev recall@1 0.4925、test（127クエリ）recall@1 0.4882 / recall@4 0.5906
  - torch MLP ranker: dev recall@1 0.6493 / MRR 0.7399 / recall@4 0.7985、**test recall@1 0.6063 / MRR 0.6972 / recall@4 0.7795**
  - 学習は単純な字句重複特徴のみ。埋め込み・既存BM25/Graphiti時間検索と組み合わせれば改善余地が大きい（既存 Engawa の n-gram BM25+時間妥当性は別途実装済み）。

## 4. 迎合・捏造・依存誘導の評価（限定的）
- 本実験では独自の迎合率・捏造率の定量指標は確立できていない。プロンプトに「削除済み記憶に触れない」「ユーザー発言に自然に応答」を含めたが、LLM Judge の `memory_use`（good 3.496 / bad 2.714）以外に、実在しない思い出の捏造率・過剰迎合率の人間評価はない。
- Sotopia/Sotopia-π の社会的目標達成・関係性スコアの完全な自動評価は上流の LLM API に依存するため未実行。ローカル LLM Judge による代替評価設計は Neon 引継ぎ対象。

## 5. 限界・未実施
- 多日・数か月の連続軌跡生成（同一キャラが同一pairで日を追って会話）は、独立コンテキストのday属性分析に留まり、実際の連続セッション記憶更新ループではない。長期的ドリフト評価は近似。
- 上流 Sotopia の社会的タスク生成→交流→評価→自己訓練ループは未実行。Sotopia-π の手法（社会的タスク生成・自己強化）は設計参考。
- 実在人物・ユーザー個人データは不使用。人間評価0。
