# OSS_TECHNOLOGY_MATRIX — Stage A2

状態: 0 未調査 / 1 文献・README / 2 上流コード監査 / 3 実行・動作確認 / 4 比較評価 / 5 移植・蒸留 / 6 Android統合 / 7 製品採用。
詳細な根拠・監査メモは `PRIOR_RESEARCH_CROSSWALK.md`、ライセンス詳細は `LICENSE_AUDIT.md`。

| 技術 | 種別 | ライセンス | 状態 | 実行/成果 | 備考・制約 |
|---|---|---|---|---:|---|---|
| **Qwen3-8B** (`Qwen/Qwen3-8B`) | 教師・生成・リプランナ教師 | Apache-2.0 | **4** | Colab L4 4bit: パイロット比較、10k会話生成、ターン/リプラン補助データ生成、動的実況 | 蒸留・生成データ利用可。4bit nf4、`enable_thinking=False`。本モデル重みは Git/APK 非同梱。 |
| **Qwen2.5-14B-Instruct** | 独立LLM Judge | Apache-2.0 | **4**（Judge実行） | 4bit で実際の日本語対話をブラインド採点（synthetic/LLM judge、人間GTではない） | 教師 Qwen3-8B と別系列。Judge 出力は人間評価の代替と主張しない。 |
| **Qwen2.5-7B-Instruct** | 教師候補 | Apache-2.0 | **4**（比較のみ） | 4bit/bf16 パイロット。JSON構造化成功率・日本語品質が Qwen3-8B より劣位で不採用 | 4bitで英語混入・崩れ、bf16でも12.5〜20.8%のパース成功率（プロンプト/バッチ条件差あり）。 |
| **Qwen3-14B / 30B-A3B-Instruct-2507** | 教師候補 | Apache-2.0 | 1 | ライセンス・HFメタデータ確認のみ | 4bit VRAM/速度/品質の実測は未実施（L4 22GBで30B MoEは4bitでも余裕・速度未知のため）。 |
| **Gemma-3-12B/27B** | 教師候補 | gemma（gated manual、独自利用規約） | 1 | 利用不可と判断 | ゲート付き手動承認・制約のため採用せず。 |
| **Mistral-7B-Instruct-v0.3 / plamo-13b** | 教師候補 | Apache-2.0 | 1 | HFメタデータ確認のみ | 今回は Qwen3-8B に集中。 |
| **cl-nagoya/ruri-v3-30m** | 日本語埋め込み・小型Transformer | Apache-2.0 | **4** | 品質モデル（埋め込み+分類器、30M fine-tune）、TalkMatrix semantic embedding、メモリ/スタイル実験 | ローカルHFキャッシュを使用。36.7M params ModernBert。 |
| **intfloat/multilingual-e5-small** | 多言語埋め込み | MIT | **4** | 品質モデル（embedding+logreg/MLP）、RankNet 入力 | 384次元。 |
| **hotchpotch/japanese-reranker-cross-encoder-small-v1** | Cross-encoder | MIT | **4** | 品質モデルの zero-shot cross-encoder 比較 | 117.6M params。zero-shot は good/bad 識別で低性能（結果参照）。 |
| **StyleDistance/mstyledistance** | スタイル埋め込み | MIT | **4** | TalkMatrix style embedding | 上流 TalkMatrix デフォルトと同一。768次元。 |
| **sbintuitions/sarashina-embedding-v1-1b** | TalkMatrix デフォルト semantic | HFメタデータ上ライセンス未記載 | 0/1（不採用） | 使用せず ruri で代替 | ライセンス不明のため採用しない。 |
| **TalkMatrix** (`CyberAgentAILab/TalkMatrix`) | 候補選択 objective | MIT | **4** | 上流 `object_functions.py` を import し、多ターン会話行列で greedy 選択・品質拡張・蒸留学生と比較 | 上流フル master シナリオ・LLM judge は未実行。 |
| **DialogLab** (`ecruhue/DialogLab`) | ターン制御/割込/検証 | MIT | **2 + ローカル再現 3** | 上流 JS コード監査、ターン生成実験・非交互パターン/相づち/割込/timing 評価 | Node アプリ本体は API キー・RPM アバターのため未実行。 |
| **Sotopia / Sotopia-π** | 社会的相互交流 | MIT / Apache-2.0 | **2 + ローカル代替 3** | 上流コード監査、長期関係性・記憶・削除・迎合回避のオフライン評価 | OpenAI API/Redis/GPT-4 は不使用。 |
| **LiveCC** | ストリーミング映像実況 | コード: ライセンスなし / 重み Apache-2.0 | **2** | `inference.md` の fps/フレーム/streaming 設計を監査・参考 | コードライセンス不明のため未実行・不採用。 |
| **VideoLLM-online** | オンライン映像LLM | Apache-2.0 / 重み gated auto (MIT表記, Llama3 base) | **2** | README/streaming EOS 設計を監査 | gated/重み・flash-attn のため未実行。 |
| **CharacterBench / CharacterJudge** | キャラ評価ベンチ | ライセンス未記載 | **2** | 評価カテゴリの文献参考のみ | コード・データ・重みは不採用。 |
| **Graphiti** | 時間知識グラフ | Apache-2.0 | **6**（既存 Engawa 移植済み） | 新規実行なし。既存 `StoryGraph` / `SharedDialogueMemory` の削除・時間妥当性を再利用 | 重複記憶DBを作らない。 |
| **Distilabel** | データ生成/フィルタ基盤 | Apache-2.0 | **3** | `Pipeline`/`Step` をローカル実行しフィルタ検証（`distilabel_filter_pipeline.py`） | 有料 LLM 連携なし。ローカル Step で確認。 |
| **TRL** | RLHF/SFT/選好学習 | Apache-2.0 | 2（導入・import 確認） | 選好ランキング/蒸留は PyTorch/sklearn で直接実装 | TRL 本番学習は未実行。 |
| **vLLM** | 高速推論 | Apache-2.0 | 2（監査） | 今回の生成は transformers 4bit バッチ推論（実測 tok/s 記録） | Windows/Python3.15 では未導入。性能を vLLM 実測と主張しない。 |
| **SGLang** | 高速推論 | Apache-2.0 | 2（監査） | 未実行 | 同上。 |
| **Project AIRI** (`moeru-ai/airi`) | 認知・記憶参考 | MIT | **6/7**（既存 Android 移植済み） | 再研究せず、既存 `Cognition.java` を維持 | `THIRD_PARTY_NOTICES.md` に既存記載。 |
| **SillyTavern** | キャラチャットUI | AGPL-3.0 | 1/2（監査のみ） | コード未使用 | コピーレフトのためリンクしない。 |
| **既存 Engawa SpontaneousSpeechGate** | 発話ゲート | 既存 Engawa 内部 | 6/7 | Stage A 簡易ルールとは別に、A2-0 で定義差を明記。A2-6 で実装参照 | 22特徴/3クラス。Stage A 数値を既存実装性能と誤記しない。 |
| **自作レンダリングゲーム `game_env.py`** | A2-5 環境 | 本プロジェクト自作（権利クリーン） | **4** | 6ジャンル×複数seed、960×540フレーム、HUD OCR、動画出力 | OSSゲーム・既存映像は未使用。 |

## 採用判定の要約
- **採用（研究・蒸留・評価）**: Qwen3-8B（教師）, Qwen2.5-14B-Instruct（独立Judge）, ruri-v3-30m, multilingual-e5-small, japanese-reranker, StyleDistance, TalkMatrix objective, Distilabel, 既存 Engawa 記憶/削除/同意基盤。
- **条件付き・参考のみ**: DialogLab/Sotopia/Sotopia-π（ローカル再現）, vLLM/TRL/SGLang（監査/導入確認のみ）。
- **不採用**: Gemma-3（ゲート/規約）, LiveCC コード（ライセンス不明）, CharacterBench/CharacterJudge（ライセンス不明）, sarashina-embedding（ライセンス未記載）, SillyTavern（AGPL）。
