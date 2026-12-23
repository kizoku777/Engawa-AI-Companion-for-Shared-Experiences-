# FINAL_REPORT — Stage A7.1（DeepSeek-first会話研究の改善・検証）

- 日付: 2026-12-23 JST、ブランチ `research/multi-character-dialogue`（main未統合）。Stage A7の成果と負の結果を保全し、A7.1をその上に追加した。
- 方針: 会話生成は `opencode-go/deepseek-v4.1-flash`（T3/OpenCode Go既存契約・隔離セッション）。**直接有料DeepSeek API 0 calls/$0**。GPUは軽量判断モデルのみ（A7 T4の0.07 CUのみ、A7.1追加GPUなし）。

## 1. 完了内容と主要数値
### 1.1 GPU重複実行の恒久防止（Priority 0）
- A4-LAT-002がworker/scout再開後に7回反復（約20–30分毎、6.49 CU・1,244,586 tokens浪費）した原因を `GPU_DUPLICATION_ROOT_CAUSE.md` に記録。run_id/時刻で毎回別実験扱い・COMPLETED永続状態なし・scoutがrunnable有無を見ず再確保・workerが取得後確認せず起動・完了時自動pauseなしの5点。
- 対策: `experiment_registry.py`（決定的ID、PENDING/CLAIMED/RUNNING/CHECKPOINTED/COMPLETED/FAILED/BLOCKED/CANCELLED、排他ロック+原子JSON、lease/TTL、max_attempts、checkpoint/result SHA256）と `gpu_execution_guard.py`。`a4_gpu_worker.py` は起動前claim失敗/COMPLETED/retry上限で**所有GPUを即停止**、完了時はDONE.json SHA記録によりCOMPLETED。`gpu_scout.py` はrunnable=0なら `SCOUT_NO_PENDING_EXPERIMENTS`。障害注入 **18 tests PASS**。
- 現在 `EXPERIMENT_REGISTRY.json` に履歴 9 件（A4-LAT-001/002、A7 DeepSeek pilot/full/extension、A7 T4、A7.1 M–R full/pilot/破損pilot）。runnable=PENDING **0**、GPU使用 **30.4/80 CU**（残 49.6、balance 240.67 CU、active 0、sessionsなし）。残高の0.08 CU driftは他会・アカウント全体として保守的に加算し、A7.1所有GPU消費は0.00 CU。

### 1.2 DeepSeekプロンプトM–R（100シーン実生成）とA–R比較
- 生成: M,N,O,P,Q,R ×100シーン=600行（`data/deepseek_mr_full.jsonl`）。A7既存A–H 800行+I–L 120行と合わせ **1520 ユニーク行**、計測ユニークトークン 2,685,282。破損エンコーディングの初回pilot（負の結果、44/48行）と修正pilot v2（48行）を保全し、トークンは台帳に全試行計上。
- ルール評価（人間/独立評価ではない）: 100シーン方式ではルールスコア最良 **D**（70.25）、strict最良 **G**（75.0%）、empty_output除外strict最良 **G**（90.4%）。M–R中の最良はスコア **O**（67.28）、strict **O**（71.0%）。Q/R/Pはプロンプト文字数を削減（Q平均366.2 vs A 855.2）したが、strict率/スコアはempty_output率・ルール評価設計に敏感。M–RのいずれもD/Gのルールスコアを上回らず、RはM–R中で推定コスト最小かつstrict 69.0%、OはM–R中でスコア最良だがreasoning/費用最大。
- 出力形式: 全方式でempty_output（provider/ハーネス空応答）が発生し、json_error（prose/コードフェンス）はM/N/O/Pで多い。Qは話者名「ミナ」誤用、Rは61文字超過が少数。fail-closedパーサは維持し、改善案を `OUTPUT_FORMAT_OPTIMIZATION.md` に記載。
- コスト: 公式価格スナップショットと実測tokensによる**参考試算**のみ（実請求$0）。入力トークンは固定プロンプト・複数ステップ・キャッシュで分散が大きく、平均削減率を過大に主張しない。詳細 `DEEPSEEK_PROMPT_COMPARISON.md`, `INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`。

### 1.3 動的発言数/バッチ/GPUポリシー
- 候補: ユーザー発言・重要画面変化は即時1–2、落ち着いた雑談は2–4をバッチ/キュー、静かな場面は端末ゲートで0（API抑制）。モデルの1–2発言指示遵守は前提にせず、実測分布のブートストラップ・シミュレーション（N=2000）でH/Q/Rのalways_call比 呼び出し・トークン・推定費用を約15〜35%削減（積極版はユーザー余剰保持のためリスク増）。
- GPU: オンラインGPU呼び出し0、ルール優先。A7 T4のR14 Dynamic Batchはrule 68.4% > mlp_h64 65.5%のため学習モデル優位なし。新規GPUはPENDING登録後のみ（`DYNAMIC_BATCH_POLICY_REPORT.md`）。

### 1.4 会話復帰・ターンテイキング
- `dialogue_state_machine.py`（10状態）を実装・単体テスト8/8 PASS。実DeepSeek A–R行のイベントリプレイ **7946/7946 PASS（100.0%）**。未表示非記憶、表示済み保持、部分表示接頭辞のみ確定、古いgeneration/world無視、2人片方キャンセル、WAITING_USER優先、TTL、話題復帰を確認（ホストCPUのみ、Android実機未検証）。`CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`。

### 1.5 画面接地の差分監査
- 元画面grounded 63.6%、差替えデコイ画面でも元grounded行の **36.1%** が誤ヒット（特異性 63.9%）。ルール代理指標は一般語/2-gramで誤ヒットし得るため方式間の数pt差を品質差と解釈しない。実画像OCRは未検証（`SCREEN_GROUNDING_REPORT.md`）。

### 1.6 Judgeメタ評価
- ルール評価器の決定論性1.0・順序不変性1.0・成分一致1.0、摂動検出（重複・文末欠落・メタ漏れ・長文化・画面差替・ユーザー復唱・定型句）、パーサ境界拒否1.0、重み±30%/除去の順位感度、single/duo・ユーザー有無スライス、ブートストラップCIを記録。**非strict行はほぼ0点で、全行順位はstrict率に強く支配され、strict限定スコアは90点台で飽和**。有効な独立LLM Judge・人間ラベルはなく、人間相関は未検証（`JUDGE_META_EVALUATION.md`）。

### 1.7 軽量モデル・GPU学習
- A7 T4 weak-label 5モデル（0.07 CU、合成弱ラベル、DeepSeek出力/A6データ未使用）を継承。A7.1はホストCPUで5モデルすべての報告精度を再現し、NumPy/PyTorch CPU P50を計測（mlp_h64 29.82KB、OOD 88.3%、NumPy P50 0.2449ms）。**端末実機値ではない**。
- オンデバイス候補比較: ルール（0重み）> mlp_h64（29.82KB）が現実的。Gemma-3-270M（268M params、Gemma custom gated）とQwen3.5-0.8B（873M params、Apache-2.0、BF16約1.63GiB）は仕様・ライセンス確認のみで未取得・未実行。30M/100Mエンコーダはサイズティア見積りのみ（未学習・未検証）。`ON_DEVICE_MICRO_MODEL_REPORT.md`, `GPU_TRAINING_REPORT.md`。

### 1.8 OSS/ライセンス監査
- MaAI（code MIT、モデルはcheckpoint毎）、DuplexCascade（code/model MIT、gated・EU制限）、LoopSpeech（ライセンスなし・コード未公開）、VAP（code MIT、重みは学術目的等）、Full-Duplex-Bench（CC BY-NC 4.0、データ条件に矛盾/ゲート）、RULERS（MIT）、PoLL（公式コードなし・ライセンス不明）、G-Eval（code MIT、論文CC BY-NC-ND）、VideoLLM-online（Apache-2.0、adapter MIT、base Llama-3条件）、MMDuet（MIT、base条件）、MMDuet2（code Apache-2.0、重みQwen Research）、Proact-VL（code MIT、重みCC BY-NC 4.0 学術限定・再配布禁止）、LiveCC（repo licenseなし、重みApache-2.0、データ学術/教育限定）、Gemma-3-270M（Gemma Terms of Use, gated manual）、Qwen3.5-0.8B（Apache-2.0, non-gated）。一次情報と未確認事項は `OSS_TECHNOLOGY_AUDIT.md`。

## 2. 予算・台帳（保全・再計算、リセットなし）
- 研究トークン累計: **9,103,688 / 1,000,000,000**（残 990,896,312）。内訳: A2/A3/A4 base 5,732,724、A7 unique 1,653,888、A7 retry waste 109,985、A7.1累計 1,217,765（破損pilot 99,183 + pilot v2 87,188 + M–R full 1,031,394）、並行Stage A7.2等として台帳に既に計上された分 389,326 tokens を含む。全測定試行を保守的に計上し、台帳リセットなし。
- GPU累積: **30.4 / 80 CU**（残 49.6）、Colab balance **240.67 CU**（予備30以上）、rate 0.0/hr、active 0、sessionsなし。A7.1所有GPU消費0.00 CU（累積には他会・アカウント全体の残高変動0.08 CUを保守加算）。追加CU購入なし。
- 有料API: **0 calls / $0**（別途承認まで）。T3/OpenCode wall timeは直接API速度として扱わない。
- 既存の負の結果・データは削除せず保持: A4-LAT-002反復7回の生データ/台帳、破損pilot、A7の失敗ケース等。

## 3. 未実施・遮断（UNVERIFIED/UNVALIDATED、達成と主張しない）
- 人間ブラインド評価（`HUMAN_REVIEW/` 60サンプル、スコア空欄、評価者0）。
- Antigravity Neon独立評価/独立Judge。
- 直接DeepSeek APIのTTFT/full/usage/cache/コスト/請求/E2E（0 calls/$0）。
- Android（Motorola edge 40等）実機/エミュレータE2E、instrumented test、PSD18表情・`T3ExpressionBridge`回帰、表示/割込み≤100ms、電池/温度/60fps。
- 端末内軽量モデルの実測速度・RAM・発熱・電池（ホストCPU値のみ）。
- OpenCode Go/DeepSeek出力の学習利用（SFT/DPO/蒸留）とA6人手データ（権利未確認）。
- 2〜3秒製品目標・実API費用・実機性能。ルール評価/シミュレーション/host JVM/ホストCPUを実機/APIの実測として記載しない。

## 4. 成果物一覧
- 必須レポート: `README.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `DEEPSEEK_PROMPT_COMPARISON.md`, `INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`, `DYNAMIC_BATCH_POLICY_REPORT.md`, `CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`, `SCREEN_GROUNDING_REPORT.md`, `JUDGE_META_EVALUATION.md`, `ON_DEVICE_MICRO_MODEL_REPORT.md`, `GPU_TRAINING_REPORT.md`, `GPU_DUPLICATION_ROOT_CAUSE.md`, `GPU_EXECUTION_GUARD_REPORT.md`, `PRIOR_RESEARCH_CROSSWALK_A7_1.md`, `OSS_TECHNOLOGY_AUDIT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`, `HUMAN_REVIEW/`。
- データ/結果/スクリプト: `stage_a7_1/data/`, `stage_a7_1/results/`, `stage_a7_1/scripts/`, `EXPERIMENT_REGISTRY.json`。既存A7資産は `stage_a7/` に保持。

## 5. 次の優先
1. 人間ブラインド評価（60件、複数評価者）とAntigravity Neon独立評価/Judge → ルール評価との相関・方式選好を確認。
2. 別途承認後の直接DeepSeek API計測（TTFT/full/usage/cache/課金）と、必要なら構造化出力/JSON mode検証。
3. Android統合（`A71DialogueStateMachine`移植、instrumented test、T3ExpressionBridge/PSD回帰、Motorola edge 40実機E2E）。
4. 学習利用条件・A6権利確認後のみ、実ラベル蒸留/選好学習を新規ID・preregで検討。GPUはPENDING登録なしに起動しない。
