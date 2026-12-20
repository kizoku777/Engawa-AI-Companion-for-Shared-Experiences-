# 記憶検索・Reranking レポート（Stage 15 Phase 4）

## 1. 目的と構成
- Stage 15 の検索記憶コーパス: 動画 334 ASR セグメント＋75 キーフレーム、SNS 127 画面、Web 1,585 文ユニット＋73 ページ、合計 **2,194 文書**。ベンチマーク全 split の **1,320 クエリ**（video 312 / sns 631 / web 377）を Qwen3-Embedding-0.6B でエンコードした。
- エンコード実測（T4）: docs 2,194 件 **31.2 秒**、queries 1,320 件 **7.4 秒**、VRAM ピーク **5.46GB**、モデル重み 1.19GB。出力 top20 を `results/dense_topk.json` に保存（埋め込みベクトル・モデル重みは非同梱）。
- 検索手法:
  - **Lexical**: 文字 n-gram/語彙重複（ローカル）
  - **Dense**: Qwen3-Embedding-0.6B コサイン top-k（T4）
  - **Hybrid C**: B の文脈統合＋dense＋字句＋概念グループ一致（C の記憶検索）
  - **Cross-encoder teacher**: BAAI/bge-reranker-v2-m3 による候補再ランキング（T4、7,217 ペア、28.5 秒 scoring、VRAM 2.34GB）

## 2. Stage 2 の記憶検索結果（読み取り再利用、再実行なし）
`inputs/stage2/real_memory.json` / `real_memory_embed.json`（Stage 2 commit `57f0497`）:
| 手法 | Hit@5 | MRR | テスト Hit@5 | クロス言語 Hit@5 |
|---|---:|---:|---:|---:|
| BM25 | 0.594 | 0.528 | 0.54 | 0.154 |
| 文字 3-gram | 0.632 | 0.574 | 0.54 | 0.308 |
| hybrid | 0.748 | 0.631 | 0.63 | 0.333 |
| hybrid + tiny reranker（不採用） | 0.723 | 0.641 | 0.69 | 0.051 |
| **Qwen3-Embedding-0.6B** | **0.845** | **0.747** | **0.80** | **0.769** |

- Stage 2 の削除テスト: tombstone 10 件、未適用トップ検索で削除済み候補 **190 件**が現れるが、適用後 **0**。ラベルは概念/出典グループで人間関連性ではない。
- Stage 15 では Stage 2 のコーパス・評価を重複再実行せず、上記を比較参照として保持した。

## 3. Stage 15 の記憶検索・関連ページ/投稿検索（test）
### 3.1 SNS cross-post memory（36 問、test）
| 手法 | Hit@5 | MRR |
|---|---:|---:|
| B（記憶検索なし、自分の投稿のみ） | 0.000 | 0.000 |
| Lexical top5 | 0.556 | 0.590 |
| Dense top5（Qwen3-Embedding） | 0.722 | 0.373 |
| **Hybrid C（dense＋lexical＋概念）** | **1.000** | **0.954** |

### 3.2 Web cross-article related（12 問、test）
| 手法 | Hit@5 | MRR |
|---|---:|---:|
| B（検索なし、自ページのみ） | 0.083 | 0.083 |
| Lexical top5 | 1.000 | 0.736 |
| Dense top5（Qwen3-Embedding） | 1.000 | 0.750 |
| **Hybrid C** | **1.000** | **0.833** |

- Dense 単独でも関連ページ・投稿を上位に拾えるが、SNS では MRR .373 と順位が低く、Web では 12 問中（正解集合が広い）で lexical と同等。C の概念・字句融合と複数根拠出力で MRR・Hit@5 が改善。
- Stage 15 の SNS/Web タスクは概念グループ・関連集合が広めで、Lexical だけでも Hit@5 が高い。これはラベルの性質（語彙・概念の重なり）による部分的に循環した評価であり、人間の「意味的関連性」の検索精度ではない。

## 4. Cross-encoder teacher reranking と蒸留
- BAAI/bge-reranker-v2-m3 を 406 クエリ・7,217 候補ペアに適用（候補は dense top20 + lexical top12 を上限 20 件に統合）。
- Teacher top-1: calib .585 / test .573。同じ候補で C は calib .915 / test .978、B は .798 / .725。**教師は既存 C を上回らない**。
- 課題別でも calib で教師 > C+1pp は **0/7**（`results/distillation_stage15.json`）。したがって再ランキング教師の蒸留・採用は行っていない。Qwen3-Reranker-0.6B は未実行、BGE のみ評価。
- 所見: 汎用 cross-encoder のペア関連度は、時刻・概念グループ・タイムスタンプ近傍・引用キーワードを明示的に使う検索・ルール融合の代替にならなかった。Stage 2 の小型 reranker 不採用（.723 vs .748）と整合的。

## 5. 削除・tombstone 契約
- **Stage 15 テスト**: Stage 15 の test クエリ（SNS+Web の検索クエリ）で dense top5 に頻出する 10 文書（ID は `results/memory_retrieval_stage15.json`）を tombstone 指定。
  - フィルタなし: 削除済み文書が top5 に **202 件**出現。
  - 検索前に tombstone を除外: 削除済み戻り **0**（残存 224 行）。
- **Stage 2 再利用**: 10 件 tombstone で未適用 190 → 適用後 0。
- 実装はオフライン Python 上の契約検証。Android 実機の DB 再起動込み検証は未実施（Stage 3 の Java 実装契約を再利用する設計は `ANDROID_INTEGRATION_HANDOFF.md`）。

## 6. 限界
- ラベルは概念辞書・同一出典・関連集合で、人間の関連性判定ではない。SNS/Web の関連集合が広く、dense の絶対値は甘く出やすい。
- Qwen3-Embedding-0.6B は約 1.2GB で Android 常駐不可。オフライン/クラウド参考上限であり、端末内小型埋め込み・量子化・NPU 配備は未検証。
- クエリは実際のユーザー質問ではなく、ベンチマークの質問文＋可視投稿/記事タイトル。言い換え・曖昧検索・長期間記憶・削除後再起動は未評価。
- 有料 API・DeepSeek は 0 回。Stage 15 では Stage 2 のモデル/結果を再実行せず、Qwen3-Embedding と BGE の新規実行のみ行った。
