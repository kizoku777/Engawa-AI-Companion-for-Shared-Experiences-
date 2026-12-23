# Stage A7.1 — DeepSeek-first会話研究の改善・GPU重複防止・復帰/評価/軽量モデル

- 日付: 2026-12-23 JST、ブランチ: `research/multi-character-dialogue`（**main未統合**、製品コード・既定ON・PSD改修・Irodori TTS・公開リリースなし）。
- モデル: 本番会話モデルはDeepSeek。研究生成はT3/OpenCode Go `opencode-go/deepseek-v4.1-flash` を隔離会話専用セッション（clean temp workspace、ツール拒否、fresh session、観測入力のみ）で使用。**直接有料DeepSeek APIは0 calls / $0**（別途承認まで）。OpenCode Go出力は契約上の学習利用条件確認まで研究評価用のみ。
- 目的: Stage A7を継承し、(1) GPU重複実行の恒久防止、(2) 既存研究の重複排除、(3) DeepSeekプロンプトM–R追加と入力/出力/API費用最適化、(4) 動的発言数・GPUポリシー、(5) 中断復帰・状態機械、(6) 評価/Judge監査、(7) オンデバイス軽量モデル比較、(8) 画面接地、(9) GPU推論最適化の非重複検証、(10) Android/Antigravityハンドオフを実施。

## 主要結果（詳細は各レポート）
- **GPU重複防止（Priority 0）**: A4-LAT-002の7回反復（6.49 CU / 1,244,586 tokens浪費）の原因を特定し、`EXPERIMENT_REGISTRY.json` の決定的experiment ID・状態機械・排他ロック・lease/TTL・SHA256検証と、`gpu_execution_guard.py` によるscout/worker事前guardを実装。障害注入 **18 tests PASS**（registry/guard 10 + 状態機械8）。現在runnable experiment **0**、GPU active 0、Stage A7.1追加GPU消費 **0 CU**。
- **DeepSeekプロンプトM–R（100シーン×6=600行新規実生成）**: 全A–Rで **1520 ユニーク行 / 2,685,282 ユニークtokens**をルール評価。100シーン方式（A–H, M–R）ではルールスコア最良 **D**（70.25）、strict最良 **G**（75.0%）、empty_output除外strict最良 **G**（90.4%）。M–R中はスコア最良 **O**（67.28）、strict最良 **O**（71.0%）、empty_output除外strict最良 **P**（85.9%）。**人間/Antigravity独立評価は未実施**。Q/R/Pはプロンプト文字数・入力トークン・推定費用を抑えるが、D/Gのルールスコアを上回らず、strict率もトレードオフ。OpenCode Goのinputトークンは固定プロンプト・複数ステップ・キャッシュで分散が大きく、平均削減率を過大に主張しない。
- **入力/出力/API費用**: Qはprompt chars平均 366.2（A比 約57%減）、Rは 522.8。empty_outputは全方式で13–30%程度発生するprovider/ハーネス側空応答で、プロンプトだけでは解消しない。公式価格スナップショットによる推定コストは**参考試算**で実請求$0。動的バッチ/ゲートのシミュレーションはH/Q/Rで呼び出し・トークン・推定費用を約15–35%削減（保守版/積極版）。
- **会話復帰**: 10状態の状態機械を実装し単体テスト **8/8 PASS**、実DeepSeek A–R全行のイベントリプレイ **7946/7946 PASS（100.0%）**。未表示非記憶・表示済み保持・部分表示接頭辞のみ確定・遅延結果無視・2人片方キャンセル・WAITING_USER優先・TTL・話題復帰を確認（ホストCPU）。
- **画面接地監査**: 元画面grounded 63.6%、差替えデコイ画面でも **36.1%** のgrounded行が誤ヒット（特異性 63.9%）。ルール代理指標の限界を明記。実画像/OCRは未検証。
- **Judgeメタ評価**: ルール評価器は決定論性1.0・順序不変性1.0、摂動検出・重み感度・parse支配を監査。**人間ラベルとの相関は未検証**、有効な独立LLM Judgeなし。
- **軽量モデル**: A7 T4 weak-label 5モデルをホストCPUで精度再現（mlp_h64 29.82KB、IID 86.9%/OOD 88.3%、ホストCPU NumPy P50 0.2449ms）。Gemma-3-270M / Qwen3.5-0.8BはHF APIでパラメータ・ライセンス確認のみ（**未ダウンロード・未実行**）。端末内速度/RAM/発熱/電池はUNVERIFIED。
- **OSS監査**: MaAI, DuplexCascade, LoopSpeech, VAP, Full-Duplex-Bench, RULERS, PoLL, G-Eval, VideoLLM-online, MMDuet, MMDuet2, Proact-VL, LiveCC, Gemma-3-270M, Qwen3.5-0.8Bのコード/重み/データ条件を一次情報で確認し、未確認事項を列挙（`OSS_TECHNOLOGY_AUDIT.md`）。
- **GPU推論最適化**: vLLM/SGLang等のGPU推論高速化は直接DeepSeek API本番の速度と別物で、既存A4調査と重複するためA7.1では新規GPU実行を行っていない（`PRIOR_RESEARCH_CROSSWALK_A7_1.md`）。GPUは軽量判断モデルのみに限定し、A7.1追加GPU消費は0 CU。
- **予算**: 研究トークン **9,103,688 / 1,000,000,000**（残 990,896,312。うちA7.1計上分 1,217,765、並行Stage A7.2等として台帳に既に計上された分 389,326 tokens を含む）。GPU累積 **30.4 / 80 CU**（残 49.6、Colab balance **240.67 CU**、予備30以上、active 0、sessionsなし、残高変動0.08 CUを保守加算・A7.1所有GPU消費0.00）。有料API **0 calls / $0**、追加CU購入なし。

## 検証区分（正直な記録）
| 項目 | 状態 |
|---|---|
| 実DeepSeek生成(OpenCode Go隔離; 直接有料APIは0/$0) | performed |
| ルール評価(A–R) | performed (heuristic proxy only) |
| GPU重複防止registry/guard/障害注入テスト | performed (18 tests PASS) |
| 会話復帰状態機械+実DeepSeek行リプレイ | performed (host CPU; 7946/7946 pass) |
| 画面接地デコイ差分監査 | performed (heuristic only) |
| Judgeメタ評価 | performed (self-consistency/perturbation only) |
| 動的バッチ・APIコスト削減 | simulated (not actual billing) |
| T4 weak-label MLP学習 | inherited from A7 (0.07 CU; synthetic weak labels) |
| ホストCPU軽量モデル再現 | performed (Windows host CPU, NOT phone) |
| OSSライセンス監査 | performed (primary sources; some checkpoint/data terms unverified) |
| 人間ブラインド評価 | UNVALIDATED (0 raters/0 scores) |
| Antigravity独立評価/Judge | UNVALIDATED (not performed) |
| 直接DeepSeek API TTFT/full/usage/cache/請求 | UNVERIFIED / BLOCKED (0 calls/$0; separate approval required) |
| Android実機/エミュレータE2E・PSD回帰 | UNVERIFIED (not run) |
| 端末内latency/RAM/発熱/電池 | UNVERIFIED (not measured) |
| OpenCode Go/DeepSeek学習利用条件 | UNRESOLVED (outputs research-only) |
| A6人手コメントデータ権利 | UNRESOLVED (held) |

## ディレクトリ構成
- 主要レポート: `DEEPSEEK_PROMPT_COMPARISON.md`, `INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`, `DYNAMIC_BATCH_POLICY_REPORT.md`, `CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`, `SCREEN_GROUNDING_REPORT.md`, `JUDGE_META_EVALUATION.md`, `ON_DEVICE_MICRO_MODEL_REPORT.md`, `GPU_TRAINING_REPORT.md`, `GPU_DUPLICATION_ROOT_CAUSE.md`, `GPU_EXECUTION_GUARD_REPORT.md`, `PRIOR_RESEARCH_CROSSWALK_A7_1.md`, `OSS_TECHNOLOGY_AUDIT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`
- データ: `data/deepseek_mr_full.jsonl`（100シーン×M–R 600行）, `deepseek_mr_full_meta.json`, `deepseek_mr_pilot_v2.jsonl`（8シーンpilot）, `deepseek_mr_pilot_CORRUPTED_PROMPT_ENCODING.jsonl`（破損pilotの負の結果、保全）
- 結果: `results/prompt_metrics.json`, `prompt_row_metrics.csv`, `prompt_comparison.csv`, `screen_grounding.json`, `conversation_recovery.json`, `judge_meta_eval.json`, `dynamic_batch_policy.json`, `on_device_micro.json`; `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`
- スクリプト: `scripts/experiment_registry.py`, `gpu_execution_guard.py`, `dialogue_state_machine.py`, `test_*.py`, `eval_prompts_a7_1.py`, `eval_screen_grounding.py`, `eval_conversation_recovery.py`, `eval_judge_meta.py`, `eval_dynamic_batch_policy.py`, `eval_on_device_micro.py`, `make_human_review_a7_1.py`, `reconcile_a7_1_ledgers.py`, `build_*_reports_a7_1.py`
- 人間評価パケット: `HUMAN_REVIEW/PROTOCOL.md`, `blind_sheet_A7_1.csv`, `blind_key_A7_1.json`, `STATUS.json`（**未実施・スコア0**）
- 既存資産: `../stage_a7/`（A–L実生成、Android候補、GPUモデル、旧レポート）を保持・変更なし（プロンプトM–R追加と一部ガード/台帳更新を除く）。

## 再現（GPU・APIなし）
```powershell
# 状態機械/registry/guard テスト
python -X utf8 -m unittest test_experiment_registry test_gpu_execution_guard test_dialogue_state_machine   # 18 tests OK
# 評価・監査（既存データのみ、CPU）
python -X utf8 eval_prompts_a7_1.py
python -X utf8 eval_screen_grounding.py
python -X utf8 eval_conversation_recovery.py
python -X utf8 eval_judge_meta.py
python -X utf8 eval_dynamic_batch_policy.py
python -X utf8 eval_on_device_micro.py
python -X utf8 make_human_review_a7_1.py
python -X utf8 reconcile_a7_1_ledgers.py --colab-balance 240.67
```
- DeepSeek新規生成は `stage_a7/scripts/generate_deepseek.py`（OpenCode Go隔離セッション）で、`--scenarios stage_a7/data/scenarios_a7.jsonl --limit 100 --methods M,N,O,P,Q,R --workers 8 --timeout 120 --out stage_a7_1/data/deepseek_mr_full.jsonl` として実行した（direct APIなし）。**既に完了済みのため自動再実行しない**（再実行は新purpose/IDの研究判断がある場合のみ）。
- 制約: 直接有料APIは別途承認まで0回/$0、GPU新規実験はregistry PENDING登録後、学習利用は規約確認まで保留、A6データは権利確認まで保留。main統合・公開・既定ON・PSD/TTS変更禁止。
