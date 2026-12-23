# PRIOR_RESEARCH_CROSSWALK_A7_1 — 既存研究の重複排除台帳

分類: **A** 十分に検証済み（原則再実験しない） / **B** 限定条件で検証済み（新仮説・改善・統合時のみ） / **C** 負の結果確認済み（条件・対象を変える場合のみ） / **D** 実装のみ / **E** 未検証 / **F** 新規研究。

| 技術・論点 | 分類 | 既存証拠（実験ID/コミット/成果物） | 対象モデル・評価条件 | Stage A7.1での扱い |
|---|---|---|---|---|
| 複数発言一括生成 | B | A3/A4 G10・A4-E1/E2（A4-LAT-001）、A7 DeepSeek A-H (stage_a7/results/a7_metrics.json) | Qwen3-4B/1.7B L4; OpenCode Go DeepSeek; ルール評価 | 同じ一括生成の再測定はしない。発言数動的化・新プロンプトM-R・品質評価で新仮説のみ |
| compact output / JSON / NDJSON / 独自形式 | B/C | A4-LAT-001: Qwen3-4B custom/json_min/ndjson strict 26/15/18 (n50)、1.7B customのみ19/50成功でJSON/NDJSON 0/50。A7 custom形式実生成 | L4 Qwen3 4bit / DeepSeek OpenCode | 形式比較の単純再実行はしない。入力トークン圧縮・最小JSON/話者タグ・ストリーミングの新条件のみ |
| 非思考モード | E/B | A4-LAT-001 thinking_leak 0/150 (Qwen3 enable_thinking=False)。DeepSeek OpenCodeはreasoning tokensあり、`#low` variant未比較 | Qwen3 local; DeepSeek V4.1 Flash via OpenCode Go | DeepSeekのreasoning/variant比較はA7.1で実施価値あり（直接API非該当） |
| XGrammar / llguidance | B | A4-CONSTRAINED-001 (L4): 両実パッケージ導入成功、parse failure 0/8 vs unconstrained 3/8、warm mask P50 18.0ms/34.6ms per req、cold spike 4068/2892ms、strict success 2/8 | Qwen3-4B L4 4bit; minimal JSON schema | 同一比較の再実行はしない。ウォームアップ済み計測・新文法・DeepSeek/T3側制約は未検証領域として限定検証 |
| LookaheadQueue | B/D | Android `LookaheadQueue.java`, A3 STREAMING_LOOKAHEAD_REPORT, A4-E2 CPU replay/streaming | シミュレーション/Javaテスト | 単純再実装しない。A7.1の状態管理・中断復帰・真の並列API検証へ接続 |
| SemanticDeltaReplanner | B/D | Android `SemanticDeltaReplanner.java`, A3/A4 replan実験 | CPU/simulated | 同上。DeepSeek実生成ログでの再計画評価は新規 |
| 選択的キャンセル | C/B | A4-LAT-001 E2 E/F/G: interrupt ack P50 1.7–34.9ms max 63.7ms (≤100ms) だが strict success 0/8、screen 25–50% | Qwen3-4B/1.7B L4, synthetic event 600ms | キャンセル速度の再測定はしない。中断後2発言以上の復帰・状態遷移・記憶整合が新規 |
| Latest / Oldest / Random 並列候補 | C | A4-LAT-001 H/I/J: 単一GPU直列でLatest silence 2.36s(1.7B)/4.69s(4B)、Oldest stale 100%、method_ok 0 | Qwen3-4B/1.7B L4 serialized | 単一GPU直列の再実験はしない。真の並列（vLLM/SGLang）またはDeepSeek API承認後のみ再検証 |
| PSD感情判断・T3ExpressionBridge | A/B | `research/psd-emotional-expression-integration` `ac9f888`, IC-001; `research/gpu-emotional-expression-policy` Method F 122.51KB, fit96%/破綻0% n=200, p50 0.359ms design; 採用判断で凍結 | Android/Java・合成教師データ | 再学習しない。既存モデルをM9非言語反応のベースラインとして利用/比較のみ。素材・描画変更なし |
| 感情表出GPU研究（C/F） | A/B | Method C 104.51KB / F 122.51KB, ADOPTION_DECISION.md（採用は条件付き・未統合、SHADOW候補） | 6,025場面, gold OOD200 | 追加GPU研究は凍結。必要なら会話ログでの影評価のみ |
| 日本語埋め込み・軽量評価 | E/D | 既存A2軽量モデル/埋め込み検索は一部実装、A7では未使用 | 未整理 | A7.1評価基盤で候補調査・比較（新規） |
| SFT / LoRA / DPO | C/B | Stage A6: 小規模SFT/DPOはベースを明確に上回らず、Judge A54.9/B49.3/C47.3/D55.1/E54.5。A4 Qwen高速化は本番非直結で優先外 | Qwen/T4, 人手実況pilot | 無条件再実行しない。DeepSeek出力の学習は規約確認まで保留。A6データは権利確認まで保留 |
| 実況字幕OCR / HUD | B/C | A3 synthetic perception 59/59（模擬正解）; A6 HUD欠落問題; 実OCR・実画面は未検証 | synthetic/simulated | 実画面OCRは未検証。A7.1では画面観測入力の圧縮・接地評価から開始し、実OCRは別途 |
| 未来情報遮断 | B/E | A4/A7プロンプトで禁止、A7 `no_future_events=true`; ルールでは未来混入の意味判定不可 | 合成シナリオ/DeepSeek | プロンプト設計は再利用。独立評価で未来混入検査を強化 |
| 自発発話判断（SpontaneousSpeechGate） | B/D | Android `SpontaneousSpeechGate`, `HybridSpontaneousSpeechPolicy`, A2軽量モデル/ONNX | Java/JVM | 再学習せずベースライン利用。DeepSeek会話との統合・M1新特徴比較が新規 |
| 記憶検索・長期記憶 | B/C | A3 relation/memory 83/84 valid、削除伝播0復活、A6 memory heads; A7共有記憶 | Qwen/local, rule eval | 単純再実測しない。選択的記憶入力TopK/閾値/削除済み復活防止の新条件 |
| 会話品質ランキング（preference/judge） | B/C | A3 e5_pairwise_logistic 0.706; A6 LLM Judge差分小; A4 Judge Qwen2.5-14B mixed; A7 Qwen2.5-3B judge退化で無効 | 複数 | 旧Judge再利用は注意。A7.1でRULERS/PoLL/G-Eval等の一次資料確認と新評価基盤を構築 |
| 動的発言数GPUモデル | F | A7 T4 weak-label 5 MLP（h64 29.82KB, IID/OOD 88.3% weak-label、0.07 CU）のみ。実DeepSeekラベル・実会話利用は未検証 | T4 weak-label合成36特徴 | **新規研究**。A7弱ラベルをベースラインに、実ログ・独立ラベル・GRU/GBDT/小型Encoderと比較 |
| 割込み後会話復帰・発話状態機械 | F | A7で概念整理のみ。Android A3部分実装はあるが11状態・片方取消・部分表示・待機は未検証 | 未検証 | **新規研究**。状態機械、未表示非記憶、片方キャンセル、話題復帰を実装・テスト |
| 超小型オンデバイス判断（270M〜0.8B） | F/E | 未検証。PSD Method F（122KB）が既存最小 | Motorola edge 40未検証 | **新規研究**。ライセンス・日本語能力・Android対応確認後、既存軽量との階層比較 |
| GPU推論高速化（vLLM/SGLang/Radix等） | E/C | A4-EAGLE/Suffixはprobeのみ(vllm/sglang未導入)、ローカルQwen速度は本番DeepSeekに非直結 | L4 baseline Qwen3 | 優先度低。新規技術限定・理論と実測分離・DeepSeek API高速化と混同しない |
| 画面理解・自発実況（VideoLLM-online等） | B/E | A3画面ループ、A6 grounding weak、A7画面接地ルールのみ; OSS候補の一部404/license None | 合成/制約あり | 既存研究と重複しない範囲で差分・OCR/HUD圧縮・意味的一致評価を新規実施 |
| 音声ターンテイキング研究（MaAI/DuplexCascade等） | E/F | 音声入力・TTS未実装。テキスト吹き出し制御への応用は未検証 | 未検証 | 一次資料/OSS確認後、テキスト履歴状態機械へ適用可能性のみ検証（音声再現を主張しない） |

## 重複禁止ルール
1. A分類は原則再実験しない（再現目的は別途明示ID/purpose）。
2. B/Cは「新仮説・異なる対象モデル・改善・統合検証」が説明できる場合のみ。
3. 名称変更・パラメータ微変だけの同質実験は登録しない。
4. 直接DeepSeek APIは別途承認まで0回。T3/OpenCode wall timeを直接API速度と書かない。
5. DeepSeek出力は規約確認まで学習利用しない。A6人手データは権利確認まで利用しない。
6. 既存成果・負の結果・台帳を削除・初期化しない。
