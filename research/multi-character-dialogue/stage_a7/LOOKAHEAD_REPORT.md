# LOOKAHEAD_REPORT — Stage A7（既存研究再利用と現状）

- 既存資産: Android `LookaheadQueue.java`, `SemanticDeltaReplanner.java`, `MultiSpeakerStreamParser.java`, `A3StreamingDialogueParser.java`、A4-E2 prefetch controller/replay/streaming、A5共通エンジン設計。
- 既存実測（A4-LAT-001/E2）: L4上でE/F/G即時・選択的キャンセルの割込みackはP50 1.7〜34.9ms・最大63.7ms（≤100ms達成、合成イベント）。ただしstrict_success 0/8（キャンセル時0〜1発言）で品質未達。H/I/J並列候補Latest/Oldest/Randomは単一GPU直列のためLatest silence 2.36〜4.69s、Oldest stale 100%で負の結果。真の並列はvLLM/SGLang等が必要。
- Stage A7での扱い: DeepSeek実生成ログ（`data/deepseek_*.jsonl`）を将来の先読み・破棄・再計画シミュレーションの入力として再利用可能。今回の会話生成研究ではAPI呼び出し回数の最小化のみを目的に先読みを乱用しない。
- 未検証: 直接DeepSeek APIストリーミング＋実LookaheadQueue＋SemanticDeltaReplannerの実時間キャンセル・再計画、Android実機/エミュレータE2EはUNVERIFIED（別途承認・実装待ち）。
