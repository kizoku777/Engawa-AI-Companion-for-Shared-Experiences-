# 教師モデル比較（TEACHER_MODEL_COMPARISON.md）

- 目的: 日本語会話理解・感情推論・文脈理解・既存18プリセット制約への遵守・蒸留適性・推論速度・利用条件を、Colab T4 16GBの実測で比較する。
- すべて**オープンウェイト**モデルをHugging Faceから直接取得（有料API・外部GPU購入・課金なし）。4bit NF4 + fp16 compute + double quantでT4に収めた。
- 単一教師を絶対的正解にしない。詳細な一致/不一致・失敗・JSON遵守率は [`TEACHER_QUALITY_REPORT.md`](TEACHER_QUALITY_REPORT.md)、生出力は `results/teacher_outputs_*.jsonl` を参照。

## 1. GPU・環境の実測

| 項目 | 実測 |
|---|---|
| 利用可能GPU確認 | Colab CLIで `usage` / `sessions` を確認。他研究の `engawa-gpu-t4` セッションは停止せず、自分のセッション `engawa-psd-emotion-gpu` を別名で作成 |
| L4 | 2026-12-22 21:52 JST頃に `new --gpu L4` を試行 → HTTP 503（約197.7秒待機後に失敗）。容量/割当不可のためT4へフォールバック |
| 採用GPU | **Tesla T4 16GB（VRAM 15.64GB）** |
| 実行環境 | Python 3.13.18 / torch 2.14.1+cu130 / transformers 5.24.1 / bitsandbytes（4bit NF4） |
| セッション管理 | 初回セッションが30分程度で消失したため、272件までの保存出力から再開。以降はdetached subprocess + 定期keepaliveで継続 |
| 課金 | 有料API 0、追加課金 0、外部GPU購入 0。Colab CUのみ（[`CU_USAGE.md`](CU_USAGE.md)） |

## 2. 候補モデルのスクリーニング

Hugging Face API / `config.json` でパラメータ数、コンテキスト長、ライセンス、gated有無を確認した（2026-12-22時点）。

| モデル | パラメータ | コンテキスト | ライセンス | gated | 判定 |
|---|---:|---:|---|---|---|
| **Qwen/Qwen2.5-7B-Instruct** | 7.62B | 32,768 | Apache-2.0 | なし | **Pilot採用（7B級・日本語・指示追従・Apache-2.0）** |
| **tokyotech-llm/Llama-3.1-Swallow-8B-Instruct-v0.3** | 8.03B | 8,192 | Llama 3.1 community license（gemmaタグも付与） | なし | **Pilot採用（日本語特化・Qwenと別系統）** |
| **sbintuitions/sarashina2.2-3b-instruct-v0.1** | 3.36B | 8,192 | MIT | なし | **Pilot品質確認（80件部分）**。軽量日本語モデルだが形式遵守に懸念 |
| Qwen/Qwen2.5-14B-Instruct | 14.77B | 32,768 | Apache-2.0 | なし | 候補。T4 16GBでは4bitでも余裕が小さく、CU/時間対効果を考慮し今回は不採用 |
| Qwen/Qwen3-8B | 8.19B | 40,960 | Apache-2.0 | なし | 候補。thinking切替・transformers依存の追加検証が必要なため今回は不採用 |
| llm-jp/llm-jp-3-3.8b-instruct | 3.78B | 4,096 | Apache-2.0 | なし | 予備候補。Sarashina部分結果が基準を満たさない場合の代替になり得る |
| mistralai/Mistral-Nemo-Instruct-2407 | 12.25B | 131,072 | Apache-2.0 | なし | 候補。日本語特化のSwallow/Qwenを優先 |
| cyberagent/calm3-22b-chat | 22.54B | 16,384 | Apache-2.0 | なし | 高性能候補だがT4 16GB 4bitでは余裕・速度・CUが厳しく、今回の上限では不採用 |
| microsoft/Phi-3.5-mini-instruct | 3.8B級 | 131,072 | MIT | なし | 候補。日本語感情ニュアンスでは日本語特化モデルを優先 |
| google/gemma-2-9b-it | 9B級 | 8,192 | Gemma license | **manual** | gated（要規約同意/認証）のため今回の自動取得対象外 |

**選定理由**: T4 16GBで4bit推論可能、日本語会話・感情推論に適性、別系統2モデル以上、ライセンスが研究・蒸留・再配布条件と両立、APIキー不要。Qwen2.5-7BとSwallow-8Bを主教師、Sarashina2.2-3Bを軽量日本語候補の検証対象とした。

## 3. 推論設定とコスト実測（Pilot: 420場面）

共通プロンプトは [`scripts/teacher_prompt.py`](scripts/teacher_prompt.py)。入力はラベルを除去した実行時コンテキストのみ（発話意図・期待感情・正解プリセット等は渡さない）。出力は18プリセット/18モーション/内部感情/対象/speech_mode/continuity/confidence/rationaleを必須キーとするJSON。

| 設定 | 内容 |
|---|---|
| 量子化 | bitsandbytes 4bit NF4、compute dtype fp16、double quant |
| 生成 | greedy（do_sample=False）、max_new_tokens=300（pilot）、temperatureなし |
| バッチ | T4ではbatch 4（pilot）。拡張ラベルはbatch 8を試行し、OOM時は自動的に縮小 |
| プロンプト | 18プリセットの説明・モーション一覧・許可語彙・日本語語用論ルールを含む。ラベル欠落時は安全fallbackへ正規化 |

実測の読み込み時間・ピークVRAM・出力トークン数・1件あたり遅延・JSON遵守率・教師間一致は [`TEACHER_QUALITY_REPORT.md`](TEACHER_QUALITY_REPORT.md) にまとめた（生データ: `results/teacher_run_meta_*.jsonl`, `results/teacher_quality_summary.json`）。

**観察された傾向（詳細は品質レポート、Pilot 420実測）**
- Qwen2.5-7B: JSON有効率100%（420/420）、平均161.9出力トークン、遅延p50 5.894秒/件（T4 4bit batch4、ピーク7183.8MB）。平均で18プリセット中13種以上を使い多彩（entropy 2.955 bits）だが、`acceptable_presets`に存在しない語（`worry`, `comfort`等）やモーション名を混ぜるフラグが70件あった。raw `speech_mode`一致率45.0%と、発話案がある場面でも`face_only`を選びやすい。
- Swallow-8B: JSON有効率100%（420/420）、平均158.3トークン、遅延p50 6.154秒/件（ピーク7756.8MB）。無効acceptableプリセットフラグは14件とQwenより少なく、Pilotの弱ラベルとのpreset fit 78.10%（Qwen 76.43%）、破綻率0.48%（Qwen 1.19%）、continuity一致65.24%（Qwen 50.95%）、raw mode一致96.67%（Qwen 45.0%）。Pilot品質ではSwallowがMethod G代表として最有力。
- Sarashina2.2-3B: 軽量・MIT・日本語特化だが、スモーク4件で存在しないプリセット（`shut_eye_grip`, `slow_sigh`等）を生成し、JSON途中切れが1/4あった。Pilot 80件の部分実行では**JSON有効率73.75%（21/80がinvalid、`invalid_json`フラグ）**、平均194.0トークン、遅延p50 4.230秒/件、ピーク4468.9MB、弱ラベルpreset fit 62.50%・破綻0.00%・continuity 66.25%・raw mode一致78.75%。pronounced gesture無効19件・emotion alias/invalid 7件等もあり、基準（n>=200かつJSON有効率>=90%）を満たさないため**教師コンセンサスから除外**した。
- Qwenのraw modeは「発話案があるなら話す」というランタイム契約と衝突するため、教師のraw modeは品質分析用に保存し、コンセンサス/蒸留のmode正解にはシナリオ仕様側のモード（draft非空ならspeak、空ならシナリオのface_only/observe）を採用した。Swallowはraw modeが契約にほぼ一致しており、このバイアスは主にQwen側の問題である。

## 4. 蒸留適性（モデル利用条件）

- Qwen2.5-7B-Instruct: Apache-2.0。蒸留・派生物の再配布が可能。今回の教師出力・コンセンサスは研究データとしてリポジトリに保存可能。
- Llama-3.1-Swallow-8B-Instruct-v0.3: Llama 3.1 community license（モデルカードにgemmaタグも表示）。教師としての**出力ラベル**の利用は可能だが、モデル重み自体の再配布は行わない。研究目的の比較・蒸留のみ。
- Sarashina2.2-3B-Instruct-v0.1: MIT。出力の利用・再配布が容易。ただし品質基準を満たさない場合は教師コンセンサスに使わない。
- 学習済み小型モデル（MLP/GBDT/GRU）は自作のApache-2.0研究成果物。BERTベースのMethod Eは`bluolightning/bert-tiny-japanese-char`（Apache-2.0、4.84Mパラメータ）由来で、ベースのライセンス・出典をモデルカードに明記する。
- 画像・PSD/WebP素材・ユーザー私的データは一切含めない。

## 5. GPU/教師選定の結論

- 今回のT4 16GB・CU上限30の範囲では、**Qwen2.5-7B-InstructとLlama-3.1-Swallow-8B-Instruct-v0.3を主教師**とし、Sarashina2.2-3Bは部分pilotで品質確認する構成が現実的。
- 高性能教師（Method G）の代表は、Pilot（gold未使用）の品質で **Llama-3.1-Swallow-8B-Instruct-v0.3** を選定した（両者JSON有効率100%、うちSwallowは無効acceptableプリセットフラグ14 vs Qwen 70、弱ラベルpreset fit 78.10% vs 76.43%、破綻率0.48% vs 1.19%、continuity一致65.24% vs 50.95%、raw mode一致96.67% vs 45.0%、追加のgoldラベルは選定に不使用）。選定後のgold 200自動評価ではSwallowはpreset fit 85.0%（Qwen 75.0%、ルール83.5%）、破綻2.5%（Qwen 1.0%、ルール3.0%）だが、理想preset 48.5%、continuity 70.0%、重複反応エラー100%、人格・記憶pair sensitivity 0%と、我々の厳しい参照設計・時系列・pair・重複では弱い。**教師は自然な別解を出せるが絶対的正解ではない**ため、Method Gは参照比較にとどめ、蒸留のラベルにはコンセンサス/安全設計と併用する判断を独立評価で行う。
- 4,200件全trainへの2教師ラベル付けはT4実測（約5–6秒/件、1教師あたり約6〜7時間、2教師で12〜14時間 ≈ 16–18 CU）となり、教師データ上限12CU・研究全体30CUを超えるため実施しない。代わりにpilot 300 train + 追加300 trainの計600件を教師ラベル化し、残り3,600件は弱テンプレートラベルを低重みで併用する（データセット全体は6,025場面）。この効率判断は[`DATASET_MANIFEST.json`](DATASET_MANIFEST.json)と[`CU_USAGE.md`](CU_USAGE.md)に記録する。
