# 研究進捗ログ（PROGRESS.md）

- 開始: 2026-12-22 21:45 JST頃 / 完了: 2026-12-23 01:30 JST頃
- ブランチ: `research/gpu-emotional-expression-policy`（`origin/main` `0c02739` から独立、**main未統合**）
- 作業場所: `C:\Users\junca\.t3\worktrees\engawa-dev\engawa-gpu-emotional-expression-policy\research\gpu-emotional-expression-policy`
- 製品コード・Antigravity作業領域: **変更なし**（読み取り専用参照）
- 状態: **研究・GPU実験・独立評価・Android独立試作・成果物化 完了（人間評価・実機評価は未実施として明記）**

## フェーズ完了状況

| Phase | 内容 | 状態 | 主な成果物・記録 |
|---|---|---|---|
| 0 | 実リポジトリ・ブランチ・worktree・未コミット確認、参照スナップショット凍結 | **完了** | `reference_snapshot/REFERENCE_MANIFEST.json`（45ファイル、SHA-256） |
| A | 既存感情・認知・身体表現・PSD実装の監査 | **完了** | `EXISTING_RESEARCH_AUDIT.md`, `PSD_RUNTIME_INTERFACE.md` |
| B | 6,025場面データセット設計・生成・リーク防止分割・手書きOOD 200 | **完了** | `data/`（train 4,200 / dev 707 / test_id 707 / test_ood_extra 211 / test_ood 200）、`DATASET_MANIFEST.json` |
| C | 教師候補比較（T4 4bit）: Pilot 420 + gold 200 + expanded 300 + Sarashina部分80 | **完了** | `TEACHER_MODEL_COMPARISON.md`, `TEACHER_QUALITY_REPORT.md`, `results/teacher_quality_summary.json`, `data/teacher_consensus.jsonl`（920行） |
| D | 小型モデル学習・比較（MLP 100KB/1MB/5MB/10MB×2regime、GBDT 2容量×2regime、GRU 4容量、BERT-tiny-ja 1） | **完了（約8.2分・約0.25CU）** | `models/`, `DISTILLATION_REPORT.md` |
| E | 独立評価（gold 200、教師評価、ルール/neutral比較、失敗事例、カテゴリ別、p50/p95/p99） | **完了** | `INDEPENDENT_EVALUATION.md`, `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`, `results/all_eval_metrics.json` |
| F | 人格・記憶ablation、時系列、非言語、発話-表情整合性分析 | **完了** | `PERSONALITY_MEMORY_ABLATION.md`, `TEMPORAL_EXPRESSION_REPORT.md`, `NONVERBAL_COMMUNICATION_REPORT.md`, `SPEECH_GESTURE_CONSISTENCY_REPORT.md` |
| G | Android独立推論試作・JVMパリティ・遅延計測 | **完了（JVMホストのみ）** | `android/`, `ANDROID_RUNTIME_REPORT.md`, `results/java_parity_selected_mlp_100kb.json` |
| H | 成果物整理・Colabノートブック・再現手順・manifest・commit/push | **完了** | `README.md`, `notebooks/engawa_psd_emotion_policy_colab.ipynb`, `scripts/README.md`, `DATASET_MANIFEST.json`, `CU_USAGE.md`, `RESEARCH_STATE.json` |

## 実行・GPU・検証の実測ログ

- L4確保を試行 → HTTP 503（197.7秒で失敗）。T4 16GB（VRAM 15.64GB）を確保し、4bit NF4 + fp16 compute + double quantで実行。A100/H100は未試行（T4で完遂、CU上限30に対して実消費約4.24CU）。
- T4 session1（21:54–22:46頃）: スモークテスト、Pilot Qwen 272/420件まで完了後にセッションが約30分で消失。保存済み272件をアップロードして再開。初回セッション消費は残高256.88→255.78 = 1.10 CU。
- セッション消失対策として、Colabカーネル内でdetached subprocessを起動し、外部から180秒ごとにkeepaliveを実行する方式へ変更。以降は完了まで安定。
- Pilot Qwen2.5-7B（残148件）完了、Swallow-8B 420件完了。Pilot合計840件（+Sarashina部分80件）。Qwen・SwallowともJSON有効率100%、Qwen平均161.9出力トークン/p50 5.894秒、Swallow 158.3トークン/p50 6.154秒（T4 4bit batch4）。SarashinaはJSON有効率73.75%・存在しないプリセット混入・n=80のためコンセンサスから除外。
- 教師拡張: gold 200×2教師（400件）、expanded train 300×Qwen（300件）、Sarashina部分80件。batch8でQwen約3.9–4.2秒/件、Swallow約4.3–4.5秒/件（ピーク8.7–9.6GB）。拡張は23:58:54–01:00:36、追加CU約1.36。教師生成合計1,620件。
- 学習: 01:00:36–01:08:50（約8.2分、追加CU約0.25）。MLP8モデル、GBDT4、GRU4、BERT-tiny-ja1を学習・エクスポート。学習train 4,200（教師ラベル600 + 弱ラベル3,600）。テスト系はリークなし。
- 評価: 手書き独立OOD `test_ood` 200を主指標、補助としてtest_id 707 / test_ood_extra 211 / dev 707。neutral-onlyは破綻0%でもfit 9.5%・missed 99.48%で失敗を確認。
- 最終結果（要約）: C_mlp_100kb_weak_allはfit 96.0%/ideal 83.0%/contra 0.5%/target misid 26.04%/missed 4.71%（104.51KB）。F_hybrid_100kb_weak_allはfit 96.0%/ideal 81.0%/contra 0.0%/unnecessary 0.0%/pair 60・50%（122.51KB）。教師Swallowはfit 85.0%/ideal 48.5%/pair 0%、Qwen 75.0%/39.0%。teacher_mix蒸留はweak_allを下回り不採用。GRU/BERT/GBDTもC/Fに劣り不採用。詳細は`INDEPENDENT_EVALUATION.md`。
- Javaパリティ（選択C_mlp_100kb_weak_all）: test_ood 200で6ヘッドargmax一致100.0%、最大confidence差0.00005、JVMホストp50 358.5µs/p95 1237.3µs/p99 4144.21µs（読み込み除外、JDK17）。**Android実機未計測**。
- 最終残高252.64 CU（研究開始前256.88から4.24 CU消費）、Active assignments 0、自セッション停止済み。他研究セッションは停止していない。有料API・追加課金・外部GPU購入0。

## 未実施・明示した限界

- 人間被験者によるブラインド主観評価: **未実施**（`data/human_review_queue.json`に60件の確認待ちサンプルを保存。`human_review_completed=false`）。
- Android実機（ARM64）でのレイテンシ・メモリ・発熱・バッテリー・60fps描画回帰: **未実施**（JVMホストのみ）。
- 音声・画面OCR/ASRの実入力、実ユーザー自然発話、長期実運用ログ: 未使用・未評価。すべて新規合成テキスト＋手書きOOD。
- 22B級・bf16 7B/8Bの教師、L4/A100/H100での比較、TFLite/ONNX化: 未実施（T4 16GB・CU30制約内で4bit比較）。
- GRU/BERTはteacher_mixのみ学習（weak_allとのregime比較なし）。GRU/BERTのint8推論は予測評価ではなくサイズ・将来互換用で、予測はfp32 Torch重み。量子化推論の精度影響は未検証。
- `test_ood` 200は著者参照ラベル、教師出力も正解ではない。C/Fの高スコアは参照設計との整合を含み、未知の自然発話への一般化を保証しない。実機・人間評価前に採用確定しない。

## 研究物の状態

- ブランチ `research/gpu-emotional-expression-policy` に研究物のみをコミット・push（main未統合）。製品コード・Antigravity worktreeは未変更。
- モデル成果物は利用条件上再配布可能な厳選ファイル（C weak_all 100KB/1MB、C teacher_mix 100KB、BERT-tiny-ja int8/fp16、GRU 100KB、GBDT 100KB weak_all）を保存。他モデルはmeta/predictionsと再現スクリプトで再生成可能。
