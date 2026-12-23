# R10_COMBINED_CONTRACT_REPORT — G19-R10-COMBINED-CONTRACT-001 / QUALITY-GATE-002

- 日付: 2026-12-23 JST（評価 19:25 JST）
- モデル: `opencode-go/deepseek-v4.1-flash`（OpenCode Go隔離セッション実生成、有料直接API **0 calls / $0**、GPU **0 CU**）
- 結果: **NEGATIVE — EARLY STOP AFTER 20 SCENES**（事前登録ゲート未達。ホールドアウトでのチューニングなし。残り80シーン・ベースライン・VALIDATION-003は未実行）
- 品質状態: ルール/ヒューリスティック評価のみで **UNVALIDATED**（人間評価者0名、独立Judgeなし）。G19は未達成のまま `researching_unvalidated`。

## 1. 事前登録（生成前に凍結）

- 凍結ファイル: `data/r10_holdout.jsonl`（SHA256 `9a6f5a4f…b2d96`）、`data/r10_prompts_frozen.json`（SHA256 `67144734…8037c`）、`data/r10_preregistration.json`（`frozen_before_any_r10_generation: true`）。
- ホールドアウト: stage_a7_2ユニーク109シーン（基本100 + 追加critical 9）から、critical 9を必須、残りをモード×ジャンル層化乱択（seed 20261224/20261225）で **100シーン（single 50 / duo 50）** を凍結。順序は(mode, P1)層化で、先頭20シーンは single 10 / duo 10、P1 10 / P2 3 / P0 1 / なし 6。
- 条件(a) ベースライン: 凍結A7 method Hプロンプト（JSON full、1回のみ）。条件(b) 統合: U_user_priority + プロンプト先頭に形式宣言 + 末尾に出力リマインダー + 厳格な行区切りNDJSON `{"s","t"}` + **失敗時のみ1回のスキーマ専用再試行**（失敗出力の修復・復唱なし）。最大300 calls（base 200 + retry 100）。
- 評価規約: timeout、空出力、途中/強制JSON閉じ、スキーマ違反、filler-only（全行がFILLERS）は失敗。非破壊正規化・修復なし。P1応答は**全P1行分母**でparse失敗を失敗扱い（strict-only分母にしない）。形式・応答・掛け合い・反復・人格/記憶・token/呼数は分離。

## 2. 実測結果（先頭20シーン、combined条件、30 calls）

| 指標 | 結果 | 95% CI (Wilson) |
|---|---|---|
| 第1試行 strict parse / contract pass | **10/20 = 50.0%** | 30.0–70.1% |
| 再試行後 strict parse / contract pass | **17/20 = 85.0%** | 64.0–94.8% |
| 再試行発生率 | 10/20 = 50.0%（retry calls 10） | - |
| 再試行成功率（再試行した行内） | **7/10 = 70.0%** | 39.7–89.2% |
| 総呼数 | **30 calls**（base 20 + retry 10） | 上限300以内 |
| P1ユーザー応答（全P1行、失敗=失敗） | **8/10 = 80.0%** | 49.0–94.3% |
| P1 1文目応答（全P1行） | 8/10 = 80.0% | 49.0–94.3% |
| P1応答（strict成功行のみ参考） | 8/9 = 88.9% | 56.5–98.0% |
| 全ユーザー行応答（全行） | 12/14 = 85.7% | 60.1–96.0% |
| P0停止要求 | 1/1 = 100%（了解1文を含む2行） | - |
| P2行 | 3/3 = 100% | - |

### 早期停止判定（事前登録）
- 閾値: 20シーン時点で再試行後strict contract **<95%** または P1応答 **<90%** なら停止・負の結果として報告。
- 実測: contract 85.0% (<95%)、P1 80.0% (<90%) → **両方とも閾値未満。EARLY_STOP_NEGATIVE**。
- 事前登録のゲート（contract ≥99.5% かつ P1 ≥98%）は明らかに未達。残り80シーンとベースライン条件は呼ばず停止（baseline calls=0）。VALIDATION-003（新規100シーン複製・40ペアUI・独立Judge）は**未着手**。

### 失敗内訳（30 calls）
- 第1試行失敗10件: **empty_output 8**、**truncated_or_invalid_json 2**（filler-only 0、timeout 0、schema_invalid 0）。
- 再試行後失敗3件: empty_output 1（同じsceneで再試行もCLIエラー）、truncated/invalid 2。
- 生成後の事後診断（`results/r10_failure_analysis.json`、チューニングには不使用）:
  - 第1試行失敗10件のうち**8件**は OpenCode CLI `returncode=1`、event列が `step_start/step_finish`×3 + `error`、**output tokens=0**、assistant text空、stderr空。モデル本文の形式逸脱ではなく、CLI/エージェント実行レベルのエラー出力。
  - 残り2件は本文あり: 先頭に `ify: ` が付いたNDJSON（`a7_c0092`）と、形式ではなく状況説明のメタ文章（`a7_c0088`）。どちらも再試行で回復。
  - 再試行失敗3件: CLIエラー空出力1（`a7_c0021`）、日本語メタ文章1（`a7_c0058`）、中国語前置き「来吧，开始输出：」+NDJSON 1（`a7_c0063`）。いずれもparse不可のまま。
  - したがって本結果は「統合プロンプトがOpenCode Go CLI環境で99.5%/98%を達成できなかった」実測であり、CLIエラー空出力とモデル形式遵守を分離できたとは言えない。CLIエラーは転送/実行側の再試行で変わり得るが、本実験の事前登録は「契約失敗に1回だけ」であり、結果を良くするための再解釈・追加呼び出しはしない。

### 分離指標（combined 20シーン）
- 形式: 成功行の平均有効行数 3.118、コードフェンス率 0%、timeout率 0%。
- 掛け合い（duo分離）: duo 10行中、strict成功8行で両話者率 **100%**（全duo分母では80%）、banter component proxy平均 21.25。
- 反復（分離）: repeat_flag率 0%、pair overlap平均 0.0213、history overlap平均 0.0257、疑問文終端率平均 0.05。
- 人格/記憶（分離）: meta leak率 0%、自然文末率 85%（=17/20契約成功行）、画面根拠ヒット率 100%（strict成功行）、記憶提示16行中の記憶使用率 0%（strict成功行）、記憶捏造疑い率 5%。
- P1の見かけのmiss 2件のうち `a7_c0023` はヒューリスティック誤判定候補（「今の状況は？」に「満足度62%で、観覧車の前で子供が迷子…スタッフ2名…」と実データで応答しているが、既存の語彙cueに一致せず未応答扱い）。もう1件 `a7_c0058` は再試行後もparse失敗。**P1 80%は決定論的ヒューリスティック値であり人間の意図理解の正解ではない**（それでもcontract 85%<95%で早期停止は成立）。

### Token・呼数・レイテンシ（参考、直接APIではない）
- 実測トークン合計 **83,682**（input 75,633 / output 1,556 / reasoning 6,493 / cache_read 155,392 / cache_write 0）。1 call平均 2,789.4、1シーン平均 4,184.1（再試行込み）。
- OpenCode CLI wall（ハーネス時間、モデルTTFT/APIレイテンシではない）: p50 **13,815.61 ms**、p95 25,323.08 ms、平均 14,985.15 ms。
- 有料直接API 0 calls/$0、GPU 0 CU、追加CU購入なし。研究トークン累計は 9,187,370 / 1B。

## 3. 整合性・監査
- `results/r10_metrics.json` の integrity: ホールドアウトhash一致、呼数30≤300、prompt hash不一致0、pass再計算不一致0、失敗第1試行なしの再試行0、成功第1試行後の再試行0、複数再試行0、ツール呼び出し0、**30呼すべて異なるセッションID**、workerディレクトリはリポジトリ外OS temp（`engawa_r10_workers`）。
- 事後修正記録: `scripts/evaluate_r10.py` は初回20シーン生成後に、attempt 1/2の集計キー上書きバグを修正（生成・凍結プロンプト・ホールドアウト・パーサ・閾値は不変、生の30行から再評価のみ）。詳細は `results/r10_post_freeze_notes.json`。生成スクリプト `generate_r10.py` と凍結プロンプトは未変更（hash一致）。
- 再現: `python scripts/build_r10_holdout.py`（凍結済みのため再実行時は日時/hashのみ確認目的で扱わない）→ `python scripts/generate_r10.py --condition combined --start 0 --limit 20 --workers 5 --timeout 120` → `python scripts/evaluate_r10.py` → `python scripts/analyze_r10_failures.py`。凍結後にホールドアウトへ追加生成しない。

## 4. 解釈と次の一手（ホールドアウト外）
- 負の結果: U優先度+先頭形式宣言+末尾リマインダー+NDJSON+1回再試行の統合は、OpenCode Go CLI実測で契約失敗を解消しきれず（初回失敗の80%がCLI `returncode=1` 空出力）、早期停止基準に該当した。**99.5%/98%目標は未達**であり、このプロンプト/形式を成功として採用しない。
- 次に別データで調べる価値: (1) CLI `error` イベントの本文/理由を保存する診断（形式とは別に実行基盤の失敗率を測る）、(2) 輸送エラーとモデル形式違反を分けた再試行設計（ただし新規データで事前登録）、(3) オーナー承認後の直接API Pilotで真のTTFT/usage/cache/請求と失敗率を測る（今回も未承認のため0 calls/$0）、(4) 人間ブラインド評価UI（既存60ペア、評価者0）で品質を検証。Android候補・API費用シミュレーション・既存A7.2成果物は変更なし。
