# FINAL_REPORT — Stage A7 DeepSeek-First Real-Time Companion Research

- 実施日: 2026-12-23 JST（継続中）
- 基本方針: `../DEEPSEEK_FIRST_RESEARCH_POLICY.md`（本番会話モデル=DeepSeek、T3/OpenCode Goで会話生成研究、GPUは軽量判断モデルへ、直接有料APIは別途承認まで0回）
- 生成モデル: `opencode-go/deepseek-v4.1-flash`（OpenCode Go既存契約、独立クリーンセッション・ツール拒否・毎回新規・入力は観測情報のみ）
- 成果: 100シーン定義（single/duo、9ゲームジャンル+日常+静かな場面）、A〜Hプロンプト、生成/厳格パース/ルール評価/ブラインドシート/レポート生成スクリプト、実生成サンプル（固定台本なし）、失敗事例JSON、全必須レポート。パイロット12シーン×8方式=96生成の実測評価を保存し、100シーン全A〜Hの拡張をバックグラウンド実行中。

## 主要実測（パイロット、評価更新時点）
評価行数=96（重複無視=8）、シーン総数=100、ルール失敗ケース=48、計測トークン=232427。
- ルールスコア最良: **D**（63.42/100、strict 66.7%）
- 2人モード: D/G/Hがstrict 83.3%・both speakers 83.3%・スコア約77〜80。自然な掛け合い実例を確認。
- 1人モード: A（strict 83.3%, score 82.0）、B（77.17）が良好。C/Hは空出力・メタ出力で低調。
- 課題: 空出力/タイムアウト（8/96初回）、JSON外の「やったこと」形式・コードフェンス・DSML断片、単独モードB話者混入、ルール画面接地の限界、記憶利用の評価未確立。
- 速度: T3/OpenCode wall P50 12〜14s（エージェント/推論込みで直接API速度ではない）。直接DeepSeek API TTFT/全完了/キャッシュ/料金/Android E2Eは **UNVERIFIED/BLOCKED**（別途承認まで0回）。
- 品質: ルール検証のみ。独立Judge・人間ブラインド評価は0名（UNVERIFIED）。自己採点で品質向上を主張しない。

## 完了条件チェック
- T3のDeepSeekを使用した会話生成研究: **実施（早期サンプル保存、パイロット実測、100シーン拡張中）**
- 1人・2人の両方で会話品質を比較: **実施（ルール評価）**、人間/独立評価は未実施
- 複数発言生成の最適条件: **パイロット傾向あり（G動的・D画面）**、100シーン・再試行で確定へ
- API節約方式の比較: **呼び出し/トークン実測と次段シミュレーション設計まで**、直接API料金は未検証
- 先読み・破棄・再計画: 既存A4結果を保存・負の結果記録、直接API/Android実時間は未検証
- GPU軽量判断モデル比較: 既存資産（M1〜M9対応）監査済み、新規学習は方針上保留（予算残49.75 CU）
- 旧vs新失敗事例分析: `FAILURE_CASES.json` と既存負の結果を保存
- 長時間模擬実況: 10/30/60/180分は未完了（次段、仮想シミュレーション/直接API承認後）
- Android統合候補・デモ準備: 引継ぎ文書作成、PSD/T3ExpressionBridge等の契約保持、動画/実機は未制作
- GitHub保存: stage_a7資産をコミット/プッシュ
- 予算: GPU 30.25/80 CU（残49.75、同時利用込み保守値）、Colab残高240.82 CU（>30）、有料API 0/$0、追加CU購入なし。A7トークンは `data/deepseek_*_meta.json` に実測記録。
- 未実施/遮断: 直接DeepSeek API（実費承認待ち）、人間評価、物理スマホ/エミュレータE2E、A6データ権利確認、独立Antigravity評価。これらを理由に他の研究は停止しない。

## 主要ファイル
`DEEPSEEK_EXPERIMENT_REPORT.md`, `PROMPT_OPTIMIZATION_REPORT.md`, `SINGLE_CHARACTER_REPORT.md`, `MULTI_CHARACTER_REPORT.md`, `GAME_COMMENTARY_REPORT.md`, `LATENCY_REPORT.md`, `API_COST_REPORT.md`, `CACHE_EFFICIENCY_REPORT.md`, `LOOKAHEAD_REPORT.md`, `GPU_DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `QUALITY_EVALUATION_REPORT.md`, `FAILURE_CASES.json`, `HUMAN_EVALUATION.md`, `ANDROID_HANDOFF.md`, `FINAL_REPORT.md`, `DEEPSEEK_TERMS_CHECK.md`, `results/SAMPLE_DIALOGUES.md`, `scripts/`。
