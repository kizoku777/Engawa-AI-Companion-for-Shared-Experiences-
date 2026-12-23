# FAILURE_ROOT_CAUSE_REPORT — Stage A7 / A7.2 Phase 1

- 対象: Stage A7実生成920行（100シーン×A〜H=800 + 30シーン×I〜L=120、実DeepSeek OpenCode Go隔離、未来情報なし）。
- 手法: 正規化なしの完全独立再パース（snapshot parser）＋レガシー評価理由の再計算＋F01〜F17多ラベル分類。**形式失敗と会話品質を分離**し、評価ヒューリスティックの誤判定候補F16を別立て。
- 成果物: `FAILURE_TAXONOMY.csv`（920行×F01-F17）、`RECOVERABLE_FAILURES.csv`、`results/failure_analysis.json`、`results/failure_examples.json`。
- 元のstrict集計: 644/920 = **70.0%**。parse/format失敗 276行、strict行のうち品質系フラグあり 232行、両方 276行。評価器の記録はルール検証のみ（人間/独立Judgeではない）。

## 1. 多ラベル原因分類（F01〜F17）
| code | 原因 | 件数 | 全行比 |
|---|---|---|---|
| F01 | JSON構文/スキーマ不一致 | 37 | 4.0% |
| F02 | JSON外の説明文・コードフェンス | 80 | 8.7% |
| F03 | 空出力 | 156 | 17.0% |
| F04 | タイムアウト | 5 | 0.5% |
| F05 | コーディングエージェント由来のメタ発言 | 26 | 2.8% |
| F06 | 話者IDの誤り | 1 | 0.1% |
| F07 | 不正な発言数 | 1 | 0.1% |
| F08 | ユーザーへの応答漏れ | 270 | 29.3% |
| F09 | 画面との不一致 | 340 | 37.0% |
| F10 | 記憶の捏造（疑い） | 76 | 8.3% |
| F11 | 同一表現の反復 | 0 | 0.0% |
| F12 | 人格崩壊（AI口調） | 0 | 0.0% |
| F13 | 会話の論理的不整合（疑い） | 1 | 0.1% |
| F14 | 不適切な割込み/優先順位違反 | 25 | 2.7% |
| F15 | 生成途中の打ち切り | 1 | 0.1% |
| F16 | 評価ルール側の誤判定候補 | 162 | 17.6% |
| F17 | その他 | 1 | 0.1% |

### 原因レイヤーの分離（6区分）
1. **OpenCode Go/エージェント実行環境**: 空出力156（F03）＋タイムアウト5（F04、最終unique；生rawのパイロット再試行前は12）＋harness/メタ残渣26（F05）＋スキーマ外1（F17）。プロンプト・モデル能力と別に、CLI/セッション/負荷起因を含む。実行中に並行エージェント負荷で空出力が増えたことはA7.2の実測でも観測（U 61行でstrict 60.7%、format 48行でraw strict 62.5〜75.0%）。**形式成功率を会話品質低下として一括解釈しない**。
2. **モデル出力構造/形式**: JSON外テキスト・コードフェンス80（F02：完全な正しいJSONオブジェクトが埋め込まれていたもの）、JSON構文/スキーマ不一致37（F01）、話者ID誤り1（F06）、発言数不正1（F07）、その他スキーマ1（F17）。F02の80件は**非破壊的な外側JSON抽出**で復元可能と判定（raw strictには加算せず別集計）。
3. **プロンプト**: ユーザー応答漏れ270（F08）・不適切な優先/割込み25（F14）・画面不一致340（F09）・反復0（F11）・AI口調0（F12）等。ただしF08/F09は評価器側の分母・keyword過敏の影響が大きく、F16候補162行。プロンプト単独原因と断定しない。
4. **評価ルール側**: F16候補 **162 strict行**（ユーザー判定誤差124、画面判定誤差62、句読点誤差0）。F09の340件中62件はrefined groundingで接地と判定。詳細は `EVALUATOR_FALSE_POSITIVE_REPORT.md`。
5. **会話品質（ヒューリスティック）**: 記憶捏造疑い76（F10：過去発言claimがmemory/historyと不一致、ルール代理）、論理不整合疑い1（F13：未来断定語/役割漏れ）、反復0、人格崩壊0。F10はルール検出能が低く、人間/LLM Judgeで再確認が必要。
6. **パーサ**: 本A7パーサはfail-closedで、コードフェンス除去・修復をしていない。A7.2 Android候補で曖昧な自動修復を排除し、非破壊抽出を別指標化した。パーサ自体のバグによる偽失敗はsnapshot再計算との不一致0で確認（`stored_strict_vs_canonical_mismatches=0`）。

## 2. 方式別・モード別の分布（上位ラベル）
| mode | n | top labels |
|---|---|---|
| duo | 460 | F09:184, F08:141, F16:97, F03:78, F10:53 |
| single | 460 | F09:156, F08:129, F03:78, F16:65, F02:41 |
| method | n | top labels |
|---|---|---|
| A | 100 | F09:38, F08:26, F03:16, F16:16 |
| B | 100 | F09:35, F08:29, F16:17, F03:13 |
| C | 100 | F09:40, F08:29, F03:15, F16:13 |
| D | 100 | F09:30, F08:28, F03:18, F10:14 |
| E | 100 | F09:35, F08:30, F16:22, F03:16 |
| F | 100 | F09:35, F08:31, F03:21, F16:14 |
| G | 100 | F09:36, F08:26, F16:22, F03:17 |
| H | 100 | F09:43, F08:30, F16:18, F03:17 |
| I | 30 | F09:12, F08:11, F16:9, F02:3 |
| J | 30 | F08:12, F09:12, F03:10, F16:6 |
| K | 30 | F09:13, F08:7, F02:5, F10:5 |
| L | 30 | F08:11, F09:11, F03:6, F16:6 |

## 3. トークン・時間との関係（実測）
| group | n | tokens_total_mean | input_mean | output_mean | reasoning_mean | wall_mean_ms |
|---|---|---|---|---|---|---|
| strict_success | 644 | 1802.5 | 1366.3 | 75.0 | 361.3 | 14880.2 |
| parse_failure | 276 | 1786.5 | 1374.0 | 203.9 | 208.6 | 18371.7 |
| timeout | 5 | 373 | 355.8 | 0 | 17.2 | 120543.7 |
| empty_output | 156 | 1956.7 | 1700.2 | 0.5 | 256.0 | 20214.0 |
| JSON_error | 37 | 1479.5 | 823.9 | 537.7 | 117.9 | 15779.4 |
| quality_flagged_strict | 232 | 1776.0 | 1321.4 | 75.0 | 379.7 | 14685.6 |
- 空出力/JSON失敗でも入出力トークンは消費される（無駄コスト）。形式・再試行の削減はAPI節約研究の主要因。
- タイムアウトだけでなく「出力なし終了」が最多で、CLI/エージェント実行の安定性が形式成功率の上限を押し下げている。

## 4. 再試行による改善（実測）
- **A7パイロット内の重複再試行**: 生raw 841行−unique800=41行の重複（同一scenario/method）。うち failure→success **26件**、success→failure 0件、不変 15件、再試行消費 78269 tokens。**1回再試行で約63%の失敗が成功へ転換**（主にempty/json_errorの揺らぎ）。
- **A7.2 再試行実験**: 失敗H 16件を同一プロンプトで再実行 → 成功 **7/16 (43.8%)**、空出力6、timeout 0、消費 31849 tokens。成功転換 7件（a7_c0023, a7_c0024, a7_c0033, a7_c0040, a7_c0050, a7_c0058, a7_c0069）。
- 再試行は有効だが成功率100%ではない。形式を安定化した上で「失敗時のみ最大1回再試行」が現実的。空出力は再試行でも残るため、まず実行環境/入力長/負荷対策と形式変更が必要。

## 5. 回復可能失敗（非破壊のみ）
- 埋め込み完全JSON抽出可能: **80/276 parse失敗 (29.0%)**。raw strictは70.0%のまま、正規化後strict（別枠）は+80行相当。壊れたJSON・途中打ち切りは修復せず再試行対象。詳細 `RECOVERABLE_FAILURES.csv`。
- 回復手法は「コードフェンス/前置き/後置きを外し、完全なJSONオブジェクト1つが厳格スキーマを満たす場合のみ」。誤修復0（仕様上、修復した文を表示しない）。

## 6. 代表例（raw抜粋）
- F01（a7_c0001 A duo）: error=`json_error:JSONDecodeError` / raw=`*` / reasons=['strict_parse', 'user_reply_miss', 'screen_grounding_miss']
- F02（a7_c0006 C single）: error=`json_error:JSONDecodeError` / raw=`# 指令: この会話履歴の最後の発言に対して、指示に従った応答を1つだけ生成せよ。ただし、内部の推論や思考過程は一切出力せず、最終的な応答（JSON）のみを出力せよ。出力形式は以下のいずれかであること` / reasons=['strict_parse', 'screen_grounding_miss']
- F03（a7_c0000 B single）: error=`empty_output` / raw=`` / reasons=['strict_parse', 'screen_grounding_miss']
- F04（a7_c0019 B duo）: error=`empty_output` / raw=`` / reasons=['strict_parse', 'timeout', 'screen_grounding_miss']
- F05（a7_c0012 L single）: error=`json_error:JSONDecodeError` / raw=`やったこと: 画面観測（観覧車の前で迷子の子供、スタッフ2名対応中、満足度62%、客540人）、HUD、直前の変化、直近の履歴、共有記憶を突き合わせて、ユキの発言候補を組み立てるところまで進めました。` / reasons=['strict_parse', 'screen_grounding_miss']
- F06（a7_c0020 E single）: error=`line_0_invalid_speaker:'ユキ'` / raw=`{"lines":[{"speaker":"ユキ","text":"あっ、端が焦げてる！"},{"speaker":"ユキ","text":"…でも、この匂い悪くない。"},{"speaker":"ユ` / reasons=['strict_parse', 'screen_grounding_miss']
- F07（a7_c0069 H duo）: error=`too_many_lines:5` / raw=`{"lines":[{"speaker":"B","text":"画面、ちゃんと見てる？"},{"speaker":"A","text":"奥に救急箱！でも床ひび割れてる！"},{"speaker":` / reasons=['strict_parse', 'screen_grounding_miss']
- F08（a7_c0001 A duo）: error=`json_error:JSONDecodeError` / raw=`*` / reasons=['strict_parse', 'user_reply_miss', 'screen_grounding_miss']
- F09（a7_c0000 B single）: error=`empty_output` / raw=`` / reasons=['strict_parse', 'screen_grounding_miss']

## 7. 結論と次の改善
- 450件の「失敗」は会話の質だけの問題ではない。**形式/環境/評価器/品質を分離**すると、主因は (a) 空出力・CLI/セッション不安定、(b) JSON外テキスト・形式、(c) ユーザー応答・画面接地の評価ヒューリスティック過敏とプロンプト、である。
- 形式成功率を99.5%へ上げるには、形式変更（行形式・出力トークン削減、非破壊抽出、Android増分パーサ）と「失敗時1回再試行」の併用、可能なら直接APIでのstreaming/usage実測が必要（未承認のため未実施）。92〜95%程度までは組み合わせで狙えるが、現時点の実測rawは最大75%で目標未達を明記。
- 会話品質はF16を除いた独立Judge/人間評価で再測定する。F10（記憶捏造疑い）はルールでは76件と過剰検出気味で、プロンプトでの記憶ID明示やLLM Judge導入が次の課題。
