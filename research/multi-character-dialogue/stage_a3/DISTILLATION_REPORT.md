# DISTILLATION_REPORT — Stage A3での蒸留・学習範囲

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- 原則: Stage A2の蒸留資産を保持し、A3ではPhase 0の重大欠陥を修正・検証するまで大規模データ生成と大規模蒸留をしない（ユーザー指示）。

## 1. A3で新規に学習したもの
| モデル | 入力特徴 | 教師/ラベル | 学習データ | 出力 |
|---|---|---|---|---|
| `preference_tfidf_pairwise_logistic` | 文脈+会話のchar n-gram TF-IDF | Qwen2.5-14B Judgeのoverall（同一ctx内good対のみ） | train 12ctx / 57ペア（差分+負例114行） | `results/preference_tfidf_pairwise.pkl`（252,789 bytes） |
| `preference_e5_pairwise_logistic` | e5-small埋め込み（384次元） | 同上 | 同上 | `results/preference_e5_pairwise.json`（係数+切片、8,520 bytes） |
| `tfidf_ridge` / `e5_ridge`（比較用） | 同上 | 同上 | train 72候補の回帰 | 係数のみmetrics（保存なし） |
| `heuristic_surface`（比較用） | 文字数・発言数・emotion/kind多様性 | なし | なし | - |

- 学習はCPUで完結（数秒〜数十秒）。埋め込み重みは学習せず凍結（e5-smallはMIT、ローカルキャッシュ）。
- 詳細な結果・限界は `PREFERENCE_LEARNING_REPORT.md`。

## 2. A3で新規に学習しなかったもの
- LoRA/QLoRA/SFT/DPOによる大規模会話モデルの微調整: **未実施**（GPU予算・Phase 0修正優先・データPilot規模のため）。
- 教師生成データは287レコード（入力342,350 tok / 出力104,704 tok）のPilotのみで、大規模蒸留用データセット（Stage A2は3,892件、A3目標1,000〜100,000件）は未作成。
- 新規ONNXモデル: なし。A3 Androidは純Javaの状態/ストリーミング制御＋既存Stage A2品質学生を再利用。
- Replan学生: Stage A2 `replan_student.json` をA3先読み方式Gのシミュレーションに流用したが、A3の画面知覚イベント分布に未適応で過剰再生成（破棄19 vs 比較方式F 2、呼び出し35 vs 29）。**A3データでの再学習は未実施**。
- Turn control学生: Stage A2の交互飽和モデルは不採用のまま。A3は状態機械＋プロンプト制御で非交互/B先行を実現し、学習モデルでは置き換えていない。

## 3. Stage A2蒸留資産の再利用（変更なし）
- `stage_a2/models/a2_redistill/` の品質学生（`a2_quality_dense_mlp.onnx` 10,138 bytes、`quality_dense_logistic.json`）、replan学生、memory ranker、turn control等はStage A2のまま保持。
- Android `DialogueQualityStudent.java` は既存の21特徴ロジスティック係数移植を維持。A3 JVM回帰867件で既存機能に回帰なし。
- Stage A2の品質学生はgood/bad条件検出寄りで、good同士の面白さ順位ではない（A2自身の報告どおり）。A3選好モデルとは目的・教師ラベルが異なるため直接比較しない。

## 4. 今後の蒸留計画（未実施・Neon引継ぎ）
1. Judgeプロンプトの理由プレースホルダ修正と、より大規模なgood同士選好データ（数百〜数千候補）の取得。
2. A3コンテキストでの再計画・次話者/発話タイミング・記憶選択の教師ラベル生成と軽量学生再学習（A2 replanのA3適応）。
3. 選好モデルのONNX化・量子化とAndroid端末推論（速度・メモリ・電力）計測。e5-smallは端末非同梱のため、蒸留または小型文埋め込みへの置換が必要。
4. 実DeepSeek API運用時のプロンプト/選好ランカー/状態制御の再検証（有料APIは別予算承認後）。
5. 大規模会話生成（Phase 7: 1,000〜3,000件以上）はPhase 0〜3の修正と人間評価の確認後。

## 5. 結論
- A3は「モデル蒸留の大規模実施」ではなく「状態エンジン＋小規模Pilot検証＋選好ランカー小模型」の段階。
- 例文模倣0・履歴/記憶/画面状態の反映・独立Judge等での改善は確認できたが、D_continuousは独立Judge総合でC_normalに負け（3.25 vs 3.50）、面白さの蒸留・改善は未達。データ・モデル規模の拡大による改善は証明されていない。
