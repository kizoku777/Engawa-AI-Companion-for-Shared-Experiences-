# RELATIONSHIP_LEARNING_REPORT — A2-4 長期関係性・記憶・削除

- データ: 教師生成 4,032→有効3,892会話（good 2,682）。10ペア、関係性4段階、day 1〜180、共有記憶（2〜60日前）。
- 関連実装: 既存 Engawa `research/multi-character-dialogue/src/mcd/relationship_memory.py`（Stage A）、Java `dev.engawa.dialogue.ThreeEdgeRelationship` / `DialogueMemoryStore`（Stage A debug prototype）。**新規の重複記憶DBは追加していない。**
- 関連成果: `stage_a2/results/sotopia/sotopia_longterm_results.json`, `longterm_samples.jsonl`, `models/a2_redistill/redistill_social_memory.json`

## 1. 関係性の自然な発展（観測と限界）
- 関係性4段階（初対面/顔見知り/親しい友人/長年の相棒）の表層言語差は小さい（「です」率 0.100→0.071→0.064→0.077、「だろ」率 0.139→0.175→0.189→0.198）。初対面がやや丁寧な傾向はあるが、単調な親密化は確認できない。
- 関係性ステージ分類（本文TF-IDF→logistic）：dev acc 0.3763、test acc **0.3919**（4クラス、chance 0.25）、マスク後 dev 0.3892。弱い信号のみ。
- 結論: 関係性のプロンプト条件は表層に弱く現れるが、「関係性が自然に発展した」とは主張できない。連続する同一ペアの日次セッションを生成・更新する長期ループと、人間評価が必要。

## 2. 過去記憶・内輪ネタ・意見対立・訂正・沈黙
- 内輪ネタ場面の内輪語出現率 1.000（n=133） vs 日常雑談場面 0.000（n=134）。
- 過去の思い出参照場面の過去語出現率 1.000（n=133）。
- 意見対立 0.940（n=133）、誤解と訂正 0.993（n=134）、沈黙・終了 0.971（n=136）。
- 削除場面の「触れない/別の話」マーカー率 0.657（n=131）。
- これらは教師が与えられた記憶文を会話に組み込む傾向を示すが、**状況に応じた記憶選択の正解率**は別タスク（下記）で測った。

## 3. 状況に応じた思い出の選択（memory selection）
- 場面文から6候補記憶（同一シナリオhard negative含む）から正解を選ぶランキング:
  - 文字bigram重複ルール: dev recall@1 0.4328 / MRR 0.5719
  - logistic（字句特徴）: dev recall@1 0.4925、test recall@1 0.4882 / recall@4 0.5906
  - torch MLP ranker: dev recall@1 **0.6493** / MRR 0.7399 / recall@4 0.7985、test recall@1 **0.6063** / MRR 0.6972 / recall@4 **0.7795**
- 特徴は字句重複のみで、埋め込み・BM25・時間妥当性は未結合。既存 Engawa narrative-memory の BM25正規化・時間スコア・Graphiti 由来の valid/invalid を再利用すれば改善余地。新規DBは作らない。

## 4. 記憶の訂正・削除・同意撤回の伝播
- Python `SharedDialogueMemory`: `delete_memory("m3")` により派生 summary 2件削除、関連 lookahead 候補1件を `memory_deleted` で破棄、削除後検索に m3 が再出現しない（`deleted_still_retrieved=false`）。tombstone により同文の再登録を拒否。
- Java `DialogueMemoryStore`（既存 Stage A、A2でも JVM 回帰実行）: 削除・同意撤回・再出現拒否・関係性 inside_jokes 除去を確認。
- 教師生成の記憶削除シナリオでは明示的削除対象事実をコンテキストから消した因果テストは未実施（将来の Neon 監査・追加データが必要）。

## 5. 長期的な人格ドリフト（近似）
- day bins（<=60 / 61-120 / >120）の文字bigram centroid 類似度:
  - 同一ペア early-mid 0.9660、mid-late 0.9641、別ペア early-other 0.9413。
- 同一ペア内の類似度は高い（ドリフトは小さい）が、別ペアとの差は0.025程度で「強い個性維持」とまでは言えない。ペア識別 test acc 0.5757（chance 0.10）は中程度の信号。
- 教師生成の人格差は限定的で、プロンプトの人格記述の影響を強く受けている可能性がある。

## 6. 未実施・制約
- 実ユーザーとの長期対話、実SQLite/Androidでの再起動越し削除伝播、実機メモリ/電力は未計測。
- 関係性の信頼・共通体験・冗談許容度・価値観理解の多次元評価は、簡易3エッジ（trust/closeness/preference/inside_jokes）と表層マーカーに留まる。
- 迎合・依存誘導・実在しない思い出の捏造率の人間評価は未実施。
