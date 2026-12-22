# OSS_REPRODUCTION_REPORT — Stage A3（上流実行と監査の分離）

- 日付: 2026-12-22 JST
- 基线: Stage A2 commit `a99c234540043fbd2ea1735bfc6a40ebbf3228a8` を保持。Stage A2の上流OSS実行結果は削除・改変せず参照する。
- 方針: 許可されたOSSのみ使用。ライセンス不明・禁止対象はコード/重みとも不使用。**「上流コードを実際に実行したもの」と「監査・参考のみ」を明確に分離**する。

## 1. A3で実際に実行したOSS・モデル・ライブラリ
| 対象 | ライセンス | A3での用途 | 実行場所/成果物 |
|---|---|---|---|
| `Qwen/Qwen3-8B` | Apache-2.0 | A3教師生成（連続会話・先読み・長期・選好候補）、30分実時間デモ | Colab L4 4bit nf4。`data/teacher_runs*`, `data/realtime/` |
| `Qwen/Qwen2.5-14B-Instruct` | Apache-2.0 | 独立LLM Judge（C vs D、選好候補採点） | Colab L4 4bit nf4。`results/continuous_judge.jsonl`, `preference_judge.jsonl` |
| `intfloat/multilingual-e5-small` | MIT | 選好ランカー埋め込み（ローカルHFキャッシュ、CPU） | `scripts/train_preference_a3.py` → `results/preference_metrics.json` |
| `scikit-learn` / `scipy` / `numpy` | BSD-3 / BSD-3 / BSD-3 | Ridge / LogisticRegression / Spearman / 集計 | 同じくローカル実行 |
| `PyTorch` / `transformers` / `bitsandbytes` / `Pillow` | BSD系 / Apache-2.0 / MIT / HPND | モデル推論、レンダリングゲーム描画、画像差分 | Colab/ローカル |
| 既存 Engawa `SharedDialogueMemory` / Android `DialogueMemoryStore` | 本リポジトリ | A3会話状態の共有記憶（新規DBなし） | Python `a3_engine.py`, Java `A3ContinuousDialogueSession.java` |
| Stage A2品質学生 `DialogueQualityStudent` | 本リポジトリ | 既存の端末側品質学生（A3で新規ONNXなし） | Android JVMテスト経由 |

- 追加の外部OSSゲーム・実況動画・TTSは不使用（Irodori TTSなし）。`a3_game_env.py` は**自作のピクセルのみのレンダリングゲーム**（960×540、HUDに正解イベントコード/説明を出さない）。OSSゲームでも実Androidゲームでもない。
- 有料API（DeepSeek等）は0回/$0。すべてローカル/Colab上のオープンモデル推論。

## 2. 上流実行（Stage A2の成果を参照。A3では再実行せず）
| 上流 | ライセンス | Stage A2での実行 | A3での扱い |
|---|---|---|---|
| `CyberAgentAILab/TalkMatrix@f107b967c3` | MIT | `src/optimization/object_functions.py` の4目的関数をimportして実行（選択sum 0.6736→0.7848、品質logit 0.8337→0.8165） | **再実行せず参照**。A3では構造指標と選好・面白さを分離して解釈（`PREFERENCE_LEARNING_REPORT.md`）。上流master例・Optuna/LLM-judge・JAXは未実行のまま。 |
| `argilla-io/distilabel@313fac85b1` | Apache-2.0 | PyPI `distilabel==1.5.3` の `Pipeline`/`Step` で500件スモーク（kept 499） | **再実行せず参照**。A3はPhase 0の修正前に大量フィルタ生成をしない方針。 |
| `ecruhue/DialogLab@78194340a1` | MIT（コード） | 上流NodeアプリはAPIキー/アバター規約で未起動。概念をローカル再現（非交互・相づち・割込み・沈黙） | A3の非交互/B先行/表示タイミング分離の設計参考。上流実行なし。 |
| `sotopia-lab/sotopia@a0aaafb440`, `sotopia-pi@245fa7bbfc` | MIT / Apache-2.0 | コード/README監査のみ（OpenAI API・Redis・GPT-4・LLaMA-Factory要）。オフライン代替評価を実施 | A3長期関係の設計参考。上流実行なし。 |
| `showlab/VideoLLM-online@3da6322172` | Apache-2.0（重みはgated/Llama系） | コード監査のみ。重み未DL・未実行 | A3では参照のみ。実行なし。 |
| `cli`系（colab CLI） | 実行ツール | Colab L4セッション操作 | A3実行に使用（研究OSSではない） |

## 3. 監査のみ・不使用（禁止/ライセンス不明）
| 対象 | 理由 | A3での扱い |
|---|---|---|
| `showlab/livecc` リポジトリコード | GitHub license=None、LICENSEファイルなし | **コード未実行・未コピー**。LiveCC論文/設計の一般的な考え方のみ参考。 |
| `CharacterBench` / `CharacterJudge` | リポジトリ・HFモデルともライセンス未記載 | **不使用**。 |
| `sbintuitions/sarashina-embedding-v1-1b` | HFメタデータ上ライセンス未記載 | **不使用**。A2同様StyleDistance/ruriまたはe5-smallで代替。 |
| Gemma-3系 | gated/利用条件確認要 | **不使用**。 |
| `SillyTavern` | AGPL-3.0 | コード不使用。 |
| Irodori TTS | 指示により禁止 | **不使用**。音声合成なし。 |

- 上流コードのコピー・改変は行っていない（A2のTalkMatrix import/Distilabel pipelineのみ既存成果として保持）。
- A3の新規コード `stage_a3/scripts/*` はすべて新規自作。外部からのコード断片コピーなし。

## 4. 実行 vs 監査の区別（要約）
- **A3で実際に生成・評価・テストしたもの**: Qwen3-8Bによる287教師生成、Qwen2.5-14Bによる152 Judge評価（120選好+32連続）、e5-smallによる選好学習、自作レンダリングゲームの画素知覚（合成フレーム144枚、ラベル正解率1.00は手作りパターン限定）、Python単体テスト6件、Android JVM 867件（A3追加5件含む）。
- **A3で再実行していないもの**: TalkMatrix/Distilabelの上流実行（A2成果を参照）、DialogLab/Sotopia/LiveCC/VideoLLM-online上流アプリ・重み、実機Android、実DeepSeek API、人間評価。

## 5. 再現
- A3: `stage_a3/scripts/` の各スクリプト、`DATASET_CARD.md` / `MODEL_CARD.md` のコマンド。
- Stage A2上流: `stage_a2/REPRODUCE_STAGE_A2.md` §5〜§6。
- 注意: Qwenモデルは初回HFダウンロード要。e5-smallは `HF_HUB_OFFLINE=1` でローカルキャッシュから実行可能。Colabは新規VMごとに `pip install bitsandbytes` が必要。

## 6. 限界
- 上流OSSの再現はStage A2の範囲を超えていない。A3は「自作コントロール＋許容OSSモデル」による検証であり、TalkMatrix/Distilabel等の再現研究ではない。
- 合成ゲームの画素知覚1.00は同フォント・人工画面・既知ラベルに限定され、実Androidゲーム/Engawa ML Kit OCRの性能ではない。
- ライセンス最終確認（Qwen Apache-2.0、e5 MIT、教師出力の蒸留・再配布）はオーナー/Neonの独立監査対象。
