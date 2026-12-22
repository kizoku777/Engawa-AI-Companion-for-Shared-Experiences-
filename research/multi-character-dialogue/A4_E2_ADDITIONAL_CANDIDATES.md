# A4-E2 追加検証候補（重複除外差分）— 2026-12-23

既存監査（SGLang / LiveKit / Proact-VL / LiveCC / 自作SchemaFsm）と重複しない差分のみを追加する。既存run・他セッションは継続し、有料API・mainマージは行わない。

## C1. 制約付きデコーディング実パッケージ比較（llguidance / XGrammar）
- **重複境界**: 自作SchemaFsm（A4-G10-REPAIR-001、CPU Qwen2.5-0.5B、6フィールドschema、strict schema 24/24・natural completion 7/24）は既存成果として参照のみ。ここでは実OSSパッケージをColab GPU上で検証する。
- **候補**:
  - `xgrammar`（Apache-2.0、MLC）: 実パッケージの `GrammarCompiler` / `GrammarMatcher` / token bitmask を手動ストリーミングループへ適用。
  - `llguidance`（MIT、Microsoft/Guidance）: `LLTokenizer` + `LLMatcher.grammar_from_json_schema` + `llguidance.torch` bitmask を適用。
  - `unconstrained`（同一プロンプト・同一モデルの比較対照、強制閉鎖なし）。
- **最小カスタム文法（共通schema）**: `{"e":[{"s":"A"|"B","t":1..30 chars}]}`、要素数2〜4、additionalProperties=false、singleモードはs=Aのみ。T4でも軽量ライブラリなら可（重い推論フレームワークには移行しない）。
- **計測**: parse failure rate（目標0%）、strict success（意味的完結・2発言以上）、timeout/cap truncation rate、tokens_out、first meaningful P50/P95、full generation P50/P95、prefill/decode/mask/parse分離、画面整合・反復・ユーザー応答。
- **実装**: `stage_a4/scripts/run_a4_constrained_packages.py`（Colab上でパッケージimportをprobeし、`--try-install`時のみpip試行。失敗・未導入はSKIPPEDとして記録し、unconstrainedは必ず実行）。worker planに `constrained_packages` コマンドとして組み込み済み。
- **注意**: パッケージのマスクや文法が原因の出力でも、文の途中切断・無意味な相槌・強制閉鎖は成功としない。既存SchemaFsmとの比較は同一モデル/同一schemaのペア比較ではなく、参照値として明記する（新規runで同一条件の自作FSMが必要なら別途追加）。

## C2. 高速化候補（L4/A100確保時のみ）: EAGLE-3 / Suffix Speculation
- **適用制限**: **L4/A100のみ**。T4では重いフレームワークへ全面移行せず、`--probe-hf`のみの軽量probeもT4では `SKIPPED_T4_POLICY` を記録する（`stage_a4/scripts/run_a4_speculative_probe.py`）。
- **EAGLE-3**:
  - Qwen3向けdraft headの存在・ライセンスをHF APIで確認（2026-12-23）:
    - `thoughtworks/Qwen3-8B-Eagle3`: **apache-2.0**（利用可候補、Qwen3-8B対象）
    - `RedHatAI/Qwen3-8B-speculator.eagle3`: **apache-2.0**（利用可候補、Qwen3-8B対象）
    - `AngelSlim/Qwen3-4B_eagle3` / `AngelSlim/Qwen3-8B_eagle3`: **license None → 利用除外**（学習・蒸留・推論利用とも停止、別途明示許諾まで不使用）
  - 実装コード: SafeAILab/EAGLE（Apache-2.0確認）。実行はSGLang/vLLMのEAGLE3サポート経由。Qwen3-4Bはライセンス済みdraft headが確認できるまで保留。
  - 比較指標: acceptance rate、tok/s、full-generation P50/P95、4B/8B品質（意味・自然さ・画面整合）が非speculativeと同等であること、VRAM、失敗率。
- **Suffix Speculation / SuffixDecoding（ドラフト不要）**:
  - 論文: *SuffixDecoding: Extreme Speculative Decoding for Emerging AI Applications*, arXiv:2411.04975（NeurIPS 2025 Spotlight、論文ライセンスCC BY 4.0）。参照実装 `snowflakedb/ArcticInference` はApache-2.0、vLLMネイティブ `speculative_config={"method":"suffix"}` はApache-2.0。
  - ドラフトモデル不要・検証により出力品質は原理的に維持されるが、高速化は反復の多いワークロード依存。短い多様な雑談では効果が小さい可能性を事前に明記し、4B/8Bで非speculative比較を行う。
  - 重いvLLM/SGLang導入・実行はL4/A100所有時のみ。T4では実行しない。

## C3. 制御ポリシー: 並列候補生成 + Latest / Oldest / Random 選択
- **出典確認**: arXiv:2606.13322 *Low-Latency Real-Time Audio Game Commentary System via LLM-Based Parallel Text Generation*（Kawamatsu et al., IJCAI-ECAI 2026 Demonstrations Track、arXivライセンスCC BY 4.0、HTML/abs取得成功）。
  - 内容: 発話再生中にテキスト生成を並列実行し候補発話をバッファ。再生境界で **Latest / Oldest / Random** の軽量選択ポリシーで即時選択。mean inter-utterance silence 9.6s→0.3s、人間発話パターン類似 +40%、被験者120名でリズム改善。GPT-4.1-mini・TTS・動画入力・Smash corpusを使用（**本件では有料API・TTS・動画データは使わず、OSSローカルモデル＋既存シナリオに選択ポリシーのみ移植**）。
- **A4-E2追加メソッド**:
  - `H_parallel_latest`: 現在画面候補Aと更新画面候補Bを実モデルで生成・バッファし、再生境界で最新Bを選択（B未完了なら待機＝silence計上）。
  - `I_parallel_oldest`: 最古Aを選択（古い画面のまま提示するstale selection率を計測）。
  - `J_parallel_random`: seed固定のRandom参照。
- **計測**: inter_utterance_silence_ms、stale_selection_rate、screen_match_at_boundary、first_visible、full generation、tokens/calls、品質/反復/画面整合、method_success。単一GPUでは候補A/Bのモデル呼び出しは直列化されるため `parallel_execution=serialized_single_gpu_candidates_not_true_concurrent` と明記し、真の並列推論はvLLM/SGLang導入可能なL4/A100で別途検証する。
- **実装**: `stage_a4/scripts/run_a4_e2_bench.py` に H/I/J を追加（worker planは A〜J を実行）。既存A〜Gは維持。G18 v2監査のcorrectness修正C1–C5（single-mode非A話者違反の強制失敗を含む）を適用済み（commit `5418b9fa`、テスト60件PASS）。

## 除外・禁止事項
- **Proact-VL**: 既存監査で404のため候補から除外、使用しない。
- **LiveCC**: license Noneのため学習・蒸留・利用しない。
- **AngelSlim EAGLE-3 draft heads**: license Noneのため利用しない。
- T4で重いフレームワーク（vLLM/SGLang等）へ全面移行しない。有料API（DeepSeek/GPT等）は使用しない。mainへのマージは別途承認まで行わない。Irodori TTSは使用しない。

## 現在の実行状態
- GPUスロットは他研究セッション（`engawa-a6-gpu`、T4）が稼働中のため、停止せずscout/worker待機中。所有GPUが確保され次第、更新済みworker plan（latency sweep、prefix cache、E2 A–J、speculative probe、constrained packages、補助OSS Judge）が自動実行される。
- 既存workflow v5 run `79ddad7923f7ceda76e87f89b30306d2` はG18中心に継続中。既存成果物・台帳は上書きせず、実行時に統合する。


## ?????2026-12-23 05:20 JST?L4 run `lat_20261223_040930`?
- C1: xgrammar?Apache-2.0?? llguidance 1.11.0?MIT??Colab L4?pip?????????**parse failure 0/8???? vs unconstrained 3/8**?tokens mean 46.12 vs 45.25?strict success 2/8 vs 1/8?warm mask P50 18.0ms/req?xgrammar?< 34.6ms/req?llguidance??cold?? 4068ms/2892ms?strict?????????????????????? `A4_LATENCY_GPU_REPORT.md`?
- C2: L4 probe? PROBE_ONLY?vllm/sglang??????????????????head? thoughtworks/RedHatAI?Qwen3-8B?apache-2.0????AngelSlim?license None???SuffixDecoding?arXiv:2411.04975 / ArcticInference / vLLM Apache-2.0???T4????????
- C3: H/I/J?Qwen3-4B/1.7B??????GPU????????Latest silence?? 2.36s(1.7B)/4.69s(4B)?Oldest/Random?stale selection 100%?method_ok 0????????vLLM/SGLang?????????????????E/F/G???ack?P50 1.7?34.9ms???63.7ms??100ms????strict_success 0/8???????0?1?????????
