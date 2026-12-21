# LICENSE_AUDIT — Stage A2 OSS-First

- 監査日: 2026-12-22 JST
- 対象: Stage A2 で新たに調査・実行・生成したコード、モデル重み、データ、教師出力
- Stage A の既存 `LICENSE_AUDIT.md` は保存（上書きしない）。本ファイルは A2 追加分の監査である。
- すべての外部情報は GitHub API / Hugging Face API / リポジトリ内 LICENSE・README を 2026-12-22 に取得して確認した。

## 1. コード・リポジトリ

| リポジトリ | 固定コミット | ライセンス | 本研究での利用 | 判定 |
|---|---|---|---|---|
| CyberAgentAILab/TalkMatrix | `f107b967c3` | MIT | 上流 objective 関数を import して実験 | 可（MIT通知を保持） |
| ecruhue/DialogLab | `78194340a1` | MIT | コード監査、概念をローカル再実装（コードコピーなし） | 可。Ready Player Me アバター資産は別規約のため未使用 |
| sotopia-lab/sotopia | `a0aaafb440` | MIT | コード監査、ローカル代替評価 | 可 |
| sotopia-lab/sotopia-pi | `245fa7bbfc` | Apache-2.0 | コード監査、概念応用 | 可。HFデータ/モデルのライセンスは未取得のため未使用 |
| showlab/livecc | `fdaa91e088` | **LICENSE なし（GitHub API license=None）** | 設計参考のみ、コード未実行・未コピー | コード利用不可扱い。HF `LiveCC-7B-Instruct` は Apache-2.0 だが未使用 |
| showlab/VideoLLM-online | `3da6322172` | Apache-2.0 | コード監査・設計参考のみ | コード可。重み `videollm-online-8b-v1plus` は gated:auto / MIT表記、ベース Llama-3-8B のライセンス確認が必要なため未使用 |
| thu-coai/CharacterBench | `66c113cf3c` | **LICENSE なし（GitHub API license=None）** | 文献参考のみ、コード・データ未使用 | ライセンス明確化まで不採用。HF `thu-coai/CharacterJudge` もライセンス未記載 |
| getzep/graphiti | `2019b9229f`（既存研究 `d34b01a`） | Apache-2.0 | 既存 Engawa narrative-memory の移植結果を再利用、新規実行なし | 可（既存 THIRD_PARTY_NOTICES/MEMORY_RESEARCH に記録済み） |
| argilla-io/distilabel | `313fac85b1` / PyPI 1.5.3 | Apache-2.0 | 上流 Pipeline/Step をローカル実行 | 可 |
| huggingface/trl | PyPI 1.20.0 | Apache-2.0 | 導入・import のみ | 可（未使用機能の再配布なし） |
| vllm-project/vllm | GitHub main 監査 | Apache-2.0 | 監査のみ、未導入 | 可（未使用） |
| sgl-project/sglang | GitHub main 監査 | Apache-2.0 | 監査のみ、未導入 | 可（未使用） |
| moeru-ai/airi | 既存研究 `5d6f9a0` | MIT | 既存 Android 移植済み（`Cognition.java`） | 可（既存 NOTICE 維持） |
| SillyTavern/SillyTavern | GitHub API | **AGPL-3.0** | 監査のみ、コード未使用 | コピーレフトのためリンク・移植しない |

## 2. モデル重み（ダウンロード・使用）

| モデル | ライセンス | ゲート | 蒸留・生成データ利用 | 本研究での利用 | 判定 |
|---|---|---|---|---|---|
| `Qwen/Qwen3-8B` | Apache-2.0 | なし | 可（Apache-2.0 に出力学習禁止なし） | 教師生成・制御ラベル生成・動的実況 | 採用。重みは Git/APK 非同梱 |
| `Qwen/Qwen2.5-14B-Instruct` | Apache-2.0 | なし | 可 | 独立 LLM Judge | 採用。重みは非同梱 |
| `Qwen/Qwen2.5-7B-Instruct` | Apache-2.0 | なし | 可 | 教師比較 pilot のみ | 比較のみ |
| `Qwen/Qwen3-14B`, `Qwen/Qwen3-30B-A3B-Instruct-2507` | Apache-2.0 | なし | 可 | 候補調査のみ | 未使用 |
| `google/gemma-3-12b-it`, `google/gemma-3-27b-it` | gemma（gated manual） | 要承認 | 利用規約の制約確認が必要 | 不使用 | 不採用 |
| `mistralai/Mistral-7B-Instruct-v0.3`, `pfnet/plamo-13b` | Apache-2.0 | なし | 可 | 候補調査のみ | 未使用 |
| `cl-nagoya/ruri-v3-30m` | Apache-2.0 | なし | 可 | 埋め込み・fine-tune | 採用。再配布時は Apache-2.0 通知 |
| `intfloat/multilingual-e5-small` | MIT | なし | 可 | 埋め込み | 採用。MIT 通知保持 |
| `hotchpotch/japanese-reranker-cross-encoder-small-v1` | MIT | なし | 可 | Cross-encoder 評価 | 採用。MIT 通知保持 |
| `StyleDistance/mstyledistance` | MIT | なし | 可 | TalkMatrix style embedding | 採用。MIT 通知保持 |
| `sbintuitions/sarashina-embedding-v1-1b` | **HF cardData license=None** | なし | 不明 | 不使用（ruri で代替） | 不採用（ライセンス未確認） |
| `chenjoya/LiveCC-7B-Instruct` | Apache-2.0 | なし | 要リポジトリ側ライセンス確認 | 不使用 | 保留 |
| `chenjoya/videollm-online-8b-v1plus` | MIT 表記 | **auto (gated)** | Llama-3 base の条件確認要 | 不使用 | 保留 |
| `thu-coai/CharacterJudge` | **license=None** | なし | 不明 | 不使用 | 不採用 |

## 3. データ・生成物

| 成果物 | 来歴 | ライセンス/取扱い | 備考 |
|---|---|---|---|
| Stage A2 教師生成対話 (`stage_a2/data/teacher_gen*.jsonl`) | Qwen3-8B (Apache-2.0) の生成出力。プロンプト・場面・ペルソナは自作。 | Qwen3-8B Apache-2.0 の下で研究・蒸留利用可。個人データ・既存著作物を含まない。再配布時は由来を dataset card に明記。 | 一部に不自然な生成（bad条件）を含む。人間GTではない。 |
| 独立Judge評価 (`stage_a2/results/judge_scores.jsonl`) | Qwen2.5-14B-Instruct による合成スコア | 同上。**人間評価ではない** | 学生の蒸留・評価補助にのみ使用。 |
| A2-5 レンダリングゲーム画面・動画 | 完全自作 (`game_env.py`)。OSSゲーム映像・既存作品・音声は不使用。 | 本プロジェクト自作。研究目的でコミット可。 | HUD OCR は自作テンプレート方式。 |
| A2 蒸留軽量モデル (`stage_a2/models/*`, ONNX) | 上記教師生成データと自作特徴量で学習 | 研究用。データ来歴を継承。 | 大規模教師重みは含めない。Android 既定OFF研究用のみ。 |
| Stage A 既存成果物 | `7af0417` | 変更しない（ベースライン）。 | 新規 A2 成果物は `stage_a2/` に分離。 |
| 既存 Engawa の第三者資産 | `engawa/THIRD_PARTY_NOTICES.md`, `OSS_DEPENDENCIES.md` | 既存どおり。 | A2 は既存ライブラリ/モデルを変更しない。 |

## 4. 結論・遵守事項
- 本研究で **有料 API は 0 回/$0**、有料データ購入なし。GPU は Colab の許可済み枠のみ。
- ライセンス不明のコード/重み（LiveCC リポジトリ、CharacterBench/Judge、sarashina-embedding）は再利用しない。
- Apache-2.0 / MIT の上流コードを利用した研究スクリプトには、最終報告・リポジトリ内で出典・固定コミット・ライセンスを明記する。
- Android への追加は既存の debug限定・既定OFF 研究枠を維持し、大規模教師モデルは端末へ含めない。
- ライセンス判断は法的助言ではない。製品採用・公開リリース前にオーナーによる最終確認を要する。
