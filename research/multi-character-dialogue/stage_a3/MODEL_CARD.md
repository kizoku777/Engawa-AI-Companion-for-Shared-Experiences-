# MODEL_CARD — Stage A3

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- 方針: 実運用は DeepSeek API（有料、今回は0回/$0）＋端末内軽量処理。研究用教師/評価モデルは大規模で端末へ搭載しない。Stage A2の学習成果を基礎に、A3は継続会話制御・選好学習・Android debug経路を追加。

## 1. 研究用教師・独立評価モデル
| モデル | ライセンス | 用途 | 設定 | 備考 |
|---|---|---|---|---|
| `Qwen/Qwen3-8B` | Apache-2.0 | A3会話・先読み・長期関係・選好候補生成、実時間デモ | 4bit nf4, Colab L4 22GB | Stage A2と同じ教師。生成データ/蒸留利用可。重みはGit非同梱。 |
| `Qwen2.5-14B-Instruct` | Apache-2.0 | A3独立LLM Judge（良質会話選好・C vs D評価） | 4bit nf4 | 教師と別モデル系列。出力は合成スコアで人間GTではない。 |
| `Qwen2.5-7B-Instruct` | Apache-2.0 | Stage A2比較のみ | - | A3では不使用。 |
| `cl-nagoya/ruri-v3-30m` / `intfloat/multilingual-e5-small` | Apache-2.0 / MIT | 品質・選好ランカー埋め込み | 凍結 | 端末非同梱。 |
| `hotchpotch/japanese-reranker-cross-encoder-small-v1` | MIT | Stage A2 Cross-encoder比較 | - | A3選好では未再使用。 |
| `StyleDistance/mstyledistance` | MIT | Stage A2 TalkMatrix | - | 変更なし。 |
| Gemma-3 / LiveCC / CharacterBench / sarashina | gated/ライセンス不明 | 不使用 | - | 理由は `A3_INDEPENDENT_AUDIT.md` / Stage A2 LICENSE_AUDIT。 |

## 2. A3 会話制御（学習モデルではないが中核成果物）
- `stage_a3/scripts/a3_engine.py`: 状態機械ベースの継続会話エンジン。Python参照実装。
  - 構成: `A3DialogueState`（履歴・話題・未解決質問/冗談・共有記憶・3関係・表示済み/未表示・world_revision/generation_id）、`A3StreamParser`（増分UTF-8/JSON/NDJSON、fail-closed）、`parse_events/validate_events`（モデル出力フィールド有無を保持）。
  - 既存 Engawa Stage A `SharedDialogueMemory` を再利用（新規DBなし）。日本語未分かち書き検索は文字bigram top-kで補助。
  - プロンプトから具体的な例文台詞を排除（A2の24%例文模倣を0%に）。
- `engawa/app/src/main/java/dev/engawa/dialogue/A3ContinuousDialogueSession.java`, `A3StreamingDialogueParser.java`, `A3DialogueEvent.java`: Android debug限定・既定OFFの純Java移植。既存 `DialogueMemoryStore` / `ThreeEdgeRelationship` / `SpeechOutputAdapter` を共有。

## 3. A3 選好・軽量モデル
- `stage_a3/results/preference_metrics.json`, `stage_a3/results/preference_tfidf_pairwise.pkl`, `stage_a3/results/preference_e5_pairwise.json`: 良質会話同士の独立Judgeスコアに対するTF-IDF Ridge / pairwise logistic / e5 embedding Ridge・pairwise、ヒューリスティック比較。結果は `PREFERENCE_LEARNING_REPORT.md`。
- Stage A2軽量蒸留モデル（A3では再利用/参照）:
  - `a2_quality_dense_mlp.onnx`（10,138 bytes、21表面テキスト特徴MLP）、`quality_dense_logistic.json`（純Java `DialogueQualityStudent.java` の係数）
  - `a2_replan_mlp.onnx`（14,144 bytes）、`replan_student.json`（A3先読みシミュレーションGで使用）
  - `a2_memory_ranker_mlp.onnx`（2,019 bytes）、`a2_turn_control_mlp.onnx`（41,917 bytes）
  - 制約: A2品質学生はgood/bad条件検出寄りでgood同士の面白さ評価ではない。A2 turn controlは交互飽和で不採用。A2 replan学生はA3で過剰再生成傾向（`STREAMING_LOOKAHEAD_REPORT.md`）。
- 量子化・ONNX: A2でONNX checker/ReferenceEvaluator検証済み。A3では新規ONNXを追加せず、Androidは純Java A3制御＋既存A2品質学生。端末実測は未実施。

## 4. モデルハッシュ・来歴
- HFモデル重みはダウンロード・Git非同梱。固定モデルIDは上表の通り。生成データの来歴は `DATASET_CARD.md`、CU/トークンは `GPU_RESOURCE_LEDGER.json` / `TOKEN_USAGE_LEDGER.json`。
- A3で新規学習した軽量選好モデルは小さいpickle（`preference_tfidf_pairwise.pkl` 等）のみ `stage_a3/models/` に保存可能。大規模教師/埋め込み重みは保存しない。

## 5. 既知の制約・未検証
- 実DeepSeek API上での選好ランカー/プロンプト/会話制御の性能維持は未検証（有料API 0回/$0）。
- 人間評価未実施（`human_eval/human_scoring_sheet.csv` 空欄）。
- 実機Android推論/メモリ/電力未計測。ONNX/Javaの端末速度比較未実施。
- 教師・Judgeともに合成データであり、事実誤認・不適切発言の完全除去は保証しない。
