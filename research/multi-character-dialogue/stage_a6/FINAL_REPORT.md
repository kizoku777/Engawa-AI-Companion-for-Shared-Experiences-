# FINAL_REPORT — Stage A6 Human-Authored Game Commentary Learning

- 実施日: 2026-12-23（JST）
- ブランチ: `research/multi-character-dialogue`、保存先: `research/multi-character-dialogue/stage_a6/`
- 使用モデル（研究エージェント）: `opencode-go/deepseek-v4.1-flash`（OpenCode Go）
- 有料API: 0 calls / $0。モデル重み追加購入なし。

## 1. 成果サマリ
- さくよう公開チャンネルのメタデータ監査: 列挙1,018本（公開856本/277.26h、会員限定162本は除外、公開総集編59本は除外、Shorts215、プレイリスト91）。
- パイロット20本（3.54h、7ジャンル）から画面内字幕を色分け話者付きで抽出し、時系列会話データセット化（詳細数値は `DATASET_CARD.md`, `COMMENTARY_STRUCTURE_REPORT.md`）。
- 生データはGitHubに公開せず、コード・統計・レポート・軽量ONNXヘッド・学習設定/メタデータのみ保存（LoRAアダプタ本体はサイズのためリポジトリ外）。
- Phase 5/6: 同一予算で A(base), B(合成SFT), C(人間SFT), D(混合SFT), E(D+DPO) を比較（結果は `TRAINING_REPORT.md`, `COMPARISON_BENCHMARK.md`）。
- Phase 7: 掛け合いランカー、タイミング、画面整合、話題転換、ユーモア反応の軽量モデルを学習し、ONNX化・遅延測定（`DISTILLATION_REPORT.md`）。
- Phase 8: 自作未学習シミュレータで旧/新方式の比較を実施（結果は `results/sim_metrics.json` / `GAME_GROUNDING_REPORT.md`）。

## 2. 主要な数値（実測値は各JSON参照）
- 生成条件 A: 平均19.69字, 4gram反復 0.0, 未来cue率 13.9%, HUD接地率 0.0%, P95 1.1229s
- 生成条件 B: 平均9.53字, 4gram反復 0.0056, 未来cue率 0.0%, HUD接地率 0.0%, P95 1.4607s
- 生成条件 C: 平均5.97字, 4gram反復 0.004, 未来cue率 0.0%, HUD接地率 0.0%, P95 0.7795s
- 生成条件 D: 平均8.81字, 4gram反復 0.0818, 未来cue率 0.0%, HUD接地率 0.0%, P95 1.4212s
- 生成条件 E: 平均15.78字, 4gram反復 0.1126, 未来cue率 0.0%, HUD接地率 0.0%, P95 3.5109s
- GPU学習条件: A(base_prompt_only), B(lora_sft), C(lora_sft), D(lora_sft), E(lora_sft_plus_dpo)
- 軽量モデル: humor=OK, topic=OK, grounding=OK, banter=OK, timing=OK
- Phase 8 模擬実況: sim_1800_A: 接地90.2%, 反復0.0024, P95 1.624s, sim_1800_D: 接地64.6%, 反復0.0066, P95 1.618s, sim_600_A: 接地96.5%, 反復0.0002, P95 1.723s, sim_600_D: 接地61.1%, 反復0.0082, P95 1.63s, sim_600_E: 接地92.0%, 反復0.0554, P95 3.3s
- LLM Judge平均(100点): A=54.9 (n=24), B=49.29 (n=24), C=47.29 (n=24), D=55.08 (n=24), E=54.48 (n=24)

## 3. 正直な限界（未検証・負の結果）
- 人間評価は未実施（LLM Judge/弱ラベルは人間評価ではない）。
- 実DeepSeek API・実機Android・エンドツーエンド2-3秒・実YouTubeストリーム再生/クロールは未検証。
- GPUはT4のみ。7-14Bフル学習・A100比較・大規模SFT/LoRA/選好学習は未実施または小規模pilot。
- OCR誤り・白字幕の再現率・弱ラベルノイズ・VADのBGM影響などデータ品質限界は `FAILURE_CASES.md` に明記。
- 現行Engawa製品コード・`main`は変更していない（研究ブランチ内のみ）。

## 4. 引継ぎ・統合提案
- 生成: 人間実況SFT/混合+DPOは、既存の安全・予算・同意・記憶ゲートを変更せずにプロンプト方策として統合可能。実APIでの再評価が必要。
- 軽量モデルの推奨: 今回のパイロットでは grounding/timing/humor/topic はベースラインを超えず、banterランカーも弱い信号（pair acc 0.60〜0.61）。製品採用は未推奨で、人間ラベル大規模化後の再検証候補。ONNXヘッドのCPU推論は p50 0.02〜0.06ms で軽量という事実のみ確認。
- データ再取得・大規模化: 公開856本から非総集編797本/172.64hへ拡張可能。まず100本規模で本パイプラインの線形外挿を検証すべき。
- 安全: 元動画字幕の大量保存・検索再生は不採用。生成文の未来情報リーク/画面非接地を自動指標で監視する。

## 5. 成果物一覧
- `VIDEO_SOURCE_AUDIT.md`, `LICENSE_AUDIT.md`, `DATASET_CARD.md`, `VIDEO_PROCESSING_REPORT.md`, `COMMENTARY_STRUCTURE_REPORT.md`, `HUMOR_LEARNING_REPORT.md`, `TIMING_LEARNING_REPORT.md`, `GAME_GROUNDING_REPORT.md`, `TRAINING_REPORT.md`, `DISTILLATION_REPORT.md`, `COMPARISON_BENCHMARK.md`, `FAILURE_CASES.md`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `PROGRESS.md`, `FINAL_REPORT.md`
- `scripts/`, `results/`, `models/`（コード・統計・軽量ONNX・LoRAアダプタ等）