# PRIOR_RESEARCH_CROSSWALK — Stage A2 OSS-First 追加指示

- 実施日: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- Stage A ベースライン: `7af0417af0a36014837e0b8879abf4941d20d0b1`（成果物は保存、上書きしない）
- 本ファイルは「過去の研究を既に完了・採用済みと誤認しない」ためのクロスウォークである。状態は
  **0: 未調査 / 1: 文献・README調査済み / 2: 上流コード監査済み / 3: 実行・動作確認済み / 4: 比較評価済み / 5: 移植・蒸留済み / 6: Android統合済み / 7: 製品採用済み**。

## 1. 既存 Engawa 研究・実装の確認

| 対象 | 根拠 | 状態 | Stage A2 での扱い |
|---|---|---:|---|
| `research/multi-character-dialogue` Stage A (`7af0417`) | `result/model_metrics.json`, `data/pilot/`, `scripts/`, `videos/` | 4（Pilot限定・合成oracle） | 保存。A2-0 監査のみ実施し、認可された修正・再評価を別ディレクトリへ記録。本番比較の既存ベースラインとして参照。 |
| `feature/narrative-memory` (`aa6f866`) / `MEMORY_RESEARCH.md` | mem0 (Apache-2.0), Graphiti (Apache-2.0), Letta/MemGPT (Apache-2.0), RAPTOR (MIT), A-MEM (MIT), N.E.K.O. (Apache-2.0), Generative Agents (Apache-2.0), Project AIRI (MIT), Miru (Apache-2.0), LongMemEval (MIT) を Java/SQLite へ移植比較。Graphiti の `valid_at/invalid_at/expired_at` 時間妥当性、BM25 正規化、tombstone 削除伝播を採用。 | 6（Java/SQLite/Android 統合済み、ただし実機計測は未実施） | 再開発しない。A2-4 / A2-6 は既存 `src/mcd/relationship_memory.py`（Stage A 参照実装）と Java `StoryGraph` の削除・同意・時間妥当性の方針を再利用。新規グラフDB・重複記憶DBは作らない。 |
| `feature/perception-integration` (`6a40059`) / `research/perception-lab` (`3058970`) | `OSS_DEPENDENCIES.md`, `THIRD_PARTY_NOTICES.md`, `research/perception-lab/reports/LICENSE_AUDIT.md`。Silero VAD v5 (MIT), Google YAMNet (Apache-2.0), TFLite/ML Kit OCR 経路、Phase 5 の ESC-50 由来モデルは非商用・不採用の教訓。 | 6（一部 Android 統合済み、研究用重みは隔離） | 既存画面認知を置換せず、A2-5 は「レンダリング画面→画素変化＋HUD OCR→イベント」の Engawa 近似経路と「理想イベント」条件を分離して比較。Qwen3-VL-2B は既存研究で OCR ルールへの優位が確認されていないため必須教師にしない。 |
| `research/spontaneous-speech-gate` | `weights.json`（22特徴量・3クラス・MLP 22→24→3）。Stage A の5クラス簡易ルールとは別物。 | 6（既存ゲート実装あり） | A2-0 で混同を指摘。A2-6 の比較では、Stage A 簡易ルールと実 SpontaneousSpeechGate を別ラベルで扱う。 |
| `research/glimmer-nemotron-cognitive-distillation` (`9b18989`) | `EXISTING_RESEARCH_AUDIT.md`, L4 pilot, `no-distill verdict`。教師が既存を上回る証拠がなければ蒸留しない方針。 | 4（L4 pilot・不採用判断） | 教訓を継承。A2-6 は「教師が学生を上回らない/改善が見込めない場合は蒸留中止」を明記し、新規教師 Qwen3-8B と独立評価の結果で判定。 |
| Issue #31 / PR #33 等 | 既存 Issue/PR、`engawa/OSS_DEPENDENCIES.md`, `THIRD_PARTY_NOTICES.md` | 参照 | main へマージしない。既定OFF・公開リリースなし。実機・人間評価・有料APIは未実施のまま明記。 |

## 2. OSS-First 追加指示の Priority S / A 監査

| 技術 | 上流固定 | ライセンス（コード / 重み・データ） | 状態 | 確認した内容と A2 での扱い |
|---|---|---|---:|---|
| **TalkMatrix** `CyberAgentAILab/TalkMatrix` | clone HEAD `f107b967c3` (2026) | **MIT**（コード）。同梱デフォルト StyleDistance/mstyledistance は MIT、Qwen3-1.7B は Apache-2.0、`sbintuitions/sarashina-embedding-v1-1b` は HF メタデータ上ライセンス未記載 → 採用せず代替（後述）。 | **3 → 4**（上流 objective 関数を import し、実会話候補マトリクスへ適用・比較） | `src/optimization/object_functions.py` の `func_content_diversity`, `func_style_diversity`, `func_style_consistency_ref`, `func_content_consistency_background`, `func_content_consistency_ref` をそのまま import。単発台詞の master matrix ではなく、教師生成の複数ターン二人掛け合い候補に対する選択へ拡張（`TALKMATRIX_EXPERIMENTS.md` / `scripts/talkmatrix_repro.py`）。 |
| **DialogLab** `ecruhue/DialogLab` | `78194340a1` | **MIT**（コード）。ただし README 記載の Ready Player Me アバターは独自規約で OSS 外、動作には OpenAI/Gemini API キーが必要。 | **2（上流コード監査）＋3（概念をローカル教師で再現実行）** | `server/agent.js`（interruptionInfo, derailer mode, proactive threshold）、`server/conversationmemory.js`（短期上限・要約間隔）、`server/verificationAPI.js`（coherence/sentiment JSON 評価）を監査。API キーなしで動かせないため、ターン制御・相づち・割り込み・沈黙・timing を教師生成データで再現（`scripts/generate_extras.py`, `scripts/dialoglab_experiment.py`）。 |
| **Sotopia** `sotopia-lab/sotopia` | `a0aaafb440` | **MIT**（コード）。実行に OpenAI API キー、Redis または local JSON backend。 | **2（上流コード監査）＋ローカル代替評価 3** | `examples/minimalist_demo.py`, README の social task/evaluation 設計を監査。API キー・Redis を避けるため、関係性・記憶・信頼・迎合/捏造の観点を教師生成長期対話＋既存 Engawa 記憶でローカル評価（`scripts/sotopia_experiment.py`, `SOTOPIA_EXPERIMENTS.md`）。 |
| **Sotopia-π** `sotopia-lab/sotopia-pi` | `245fa7bbfc` | **Apache-2.0**（コード）。HF データ/モデルは別途確認要。実行に GPT-4 等の有料 API、Redis、LLaMA-Factory が必要。 | **2（上流コード監査）＋概念再現** | `data_generate/generate_conversations.py`, `README.md` の「社会的タスク生成→会話収集→評価フィルタ→自己訓練」パイプラインを確認。有料 API を使わず、Qwen3-8B 教師で社会的交流・関係性データを生成し、dev/fresh-dev 反復（`auto_iterate.py`）へ応用。 |
| **LiveCC** `showlab/livecc` | `fdaa91e088` | **コード: GitHub API 上ライセンスなし（LICENSE ファイルなし）**。HF `chenjoya/LiveCC-7B-Instruct` は Apache-2.0。データセットは別途確認。 | **2（上流コード監査）** | コード再配布・改変採用はライセンス未確認のため保留。`inference.md` の streaming video 入力（fps=2、initial/streaming frame、`livecc-utils`、streaming EOS）を読み、A2-5 の「画面変化対応・先読み・遅延」設計の参考にした。重みダウンロード・学習は未実施。 |
| **VideoLLM-online** `showlab/VideoLLM-online` | `3da6322172` | **Apache-2.0**（コード）。HF `chenjoya/videollm-online-8b-v1plus` は MIT 表記だが **gated: auto**、ベース LLM は Meta Llama-3-8B（Llama コミュニティライセンス・ゲートあり）。 | **2（上流コード監査）** | README / `demo/` / `models/` の streaming EOS と並列エンコード設計を確認。フラッシュアテンション・gated 重み・大容量のため実モデル実行は見送り。A2-5 は Apache-2.0 の Qwen3-8B 教師と自作レンダリング環境で実測。 |
| **CharacterBench** `thu-coai/CharacterBench` | `66c113cf3c` | **コード・データとも GitHub API 上ライセンスなし**。HF `thu-coai/CharacterJudge` もライセンス未記載。 | **2（コード監査のみ・不採用）** | 評価カテゴリ（attribute/behavior/memory consistency 等）を参考にしたが、コード・データ・重みは再利用せず、自前の日本語評価プロトコルを使用。ライセンス明確化まで採用しない。 |
| **Graphiti** `getzep/graphiti` | `2019b9229f`（既存研究は `d34b01a` を参照） | **Apache-2.0** | **6（既存 narrative-memory で Java/SQLite へ移植済み）** | 既存 `StoryGraph` の時間的無効化・tombstone を再利用。新規 DB/サーバは起動しない。上流 `resolve_edge_contradictions` の確認は既存 `MEMORY_RESEARCH.md` にあり、重複研究しない。 |
| **Distilabel** `argilla-io/distilabel` | `313fac85b1` / PyPI `1.5.3` | **Apache-2.0** | **3（上流 Pipeline をローカルで実行）** | `scripts/distilabel_filter_pipeline.py` で `LoadDataFromDicts` + 自作 `Step` の `Pipeline.run()` を実行し、教師生成データの parse/重複/メタ漏れフィルタを上流フレームワーク上で動作確認。有料 LLM 連携は使わずローカル Step。 |
| **vLLM** `vllm-project/vllm` | GitHub main 監査 | **Apache-2.0** | **2（コード/README 監査）** | ローカル環境は Windows + Python 3.15 で wheel なし。Colab では既存 transformers 4bit バッチ推論（Qwen3-8B、実測 ~170 tok/s）で生成を完遂。vLLM への切替は依存衝突リスクと時間のため未実施、と明記（性能を vLLM 実測と主張しない）。 |
| **TRL** `huggingface/trl` | GitHub main / PyPI `1.20.0` | **Apache-2.0** | **2（インストール・import 確認、学習未使用）** | 環境へ導入し import を確認。選好ランキング/蒸留は軽量モデル（TF-IDF/埋め込み/RankNet/MLP）を PyTorch/sklearn で直接学習し、TRL の SFT/DPO 本番学習は未実施（GPU 大規模ファインチューニングはスコープ外と明記）。 |
| **SGLang** `sgl-project/sglang` | GitHub main 監査 | **Apache-2.0** | **2（監査のみ）** | Windows/Python 3.15 で実行環境なし。vLLM 同様、今回は採用しない。 |
| **Project AIRI** `moeru-ai/airi`（`proj-airi/airi` は 404） | 既存 `OSS_DEPENDENCIES.md` は `5d6f9a0` を参照 | **MIT** | **6/7（既存 Android の `Cognition.java` に時間検出器を移植済み）** | 過去に採用済みのため再開発しない。新規研究では参照のみ。 |
| **SillyTavern** `SillyTavern/SillyTavern` | GitHub API | **AGPL-3.0** | **1/2（ライセンス・README 監査のみ）** | コピーレフトのためアプリへリンク・コード移植しない。キャラクタープロンプト設計の参考に留める。 |

## 3. この追加指示で実際に実行した上流コード / 再現

1. **TalkMatrix**: 上流 `src.optimization.object_functions` を Python から import し、教師生成の多ターン掛け合い候補に適用（`talkmatrix_repro.py`）。デフォルト `sarashina-embedding` のライセンス未記載を避け、`StyleDistance/mstyledistance` (MIT) + `cl-nagoya/ruri-v3-30m` (Apache-2.0) を使用。
2. **Distilabel**: 上流 `Pipeline` / `LoadDataFromDicts` / `Step` を実行（`distilabel_filter_pipeline.py`）。
3. **DialogLab**: 上流コードを監査し、API キー不要なローカル再現を実行（`dialoglab_experiment.py`）。
4. **Sotopia / Sotopia-π**: 上流コードを監査し、有料 API・Redis を使わないオフライン代替評価を実行（`sotopia_experiment.py`）。
5. **ライセンス不明の LiveCC リポジトリ / CharacterBench**: コード・重み・データを再利用せず、監査と設計参考のみ。

## 4. 未実施・申し送り（完了扱いにしない）

- TalkMatrix のオリジナル master JSON シナリオ（3歴史上人物×4盤面）での上流フルパイプライン実行・LLM-as-judge 比較は未実施（ローカル GPU と上流デフォルト埋め込みダウンロードが必要）。本研究は多ターン掛け合いマトリクス拡張で objective 関数を実行した。
- DialogLab の Node サーバ・3Dアバター UI の起動、Sotopia の Redis 環境・GPT-4 評価は未実行（API キーなし）。ローカル教師による適応版のみ。
- LiveCC / VideoLLM-online の重み実行、CharacterBench/CharacterJudge の利用は未実施。
- vLLM / SGLang / TRL の本番学習は未実行（インストール・監査・代替実装の記録のみ）。
- これらは `handoff_required` として Antigravity Neon 引継書へ記載する。
