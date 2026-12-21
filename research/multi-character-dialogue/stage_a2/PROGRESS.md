# PROGRESS — Stage A2 OSS-First

- ブランチ: `research/multi-character-dialogue` / Stage A ベースライン `7af0417af0a36014837e0b8879abf4941d20d0b1`（Stage A 成果物は未変更）
- 開始: 2026-12-22 02:34 JST / 最終更新: 2026-12-22 (進行中)
- 有料API: 0回 / $0 / 追加購入なし / main未マージ / Android既定OFF・debug限定

## Phase チェックリスト
- [x] **A2-0 監査**: `A2_0_AUDIT_REPORT.md`, `results/stage_a_audit.json`。McNemar方向の入れ替え訂正（MLP-only 162 vs rule-only 19、192 vs 11）、oracle循環、rule近似と実SpontaneousSpeechGateの差、テンプレート33件依存、容量≠速度を確認。
- [x] **A2-1 教師比較**: `A2_1_TEACHER_SELECTION.md`, `teacher/pilot_*`。Qwen3-8B 4bit b24 (parse 97.2%, 129.4 tok/s, 7.77GB) を選定。Qwen2.5-7B 4bit/bf16、Qwen2.5-14B 4bit を比較。Gemma gated不採用。
- [~] **A2-2 大規模生成**: Qwen3-8B 4bit で **4,032会話生成**（parse成功3,895=96.6%、exact/near重複除去後3,892、train/dev/test 3,134/388/370、group overlap 0）。候補目標 10,000/50,000/拡張は**未達・未実施**（時間枠で4032終了）。`JAPANESE_DIALOGUE_DATASET_CARD.md`, `data/teacher_gen.jsonl`, `data/a2_dataset/`, `scripts/generate_dialogues.py`, `prepare_dataset.py`。付随: unseen 360/352、turn-taking 96/65、no-persona 32/32、replan labels 576/576。
- [x] **A2-3 品質モデル/独立評価**: `DIALOGUE_EVALUATION_REPORT.md`, `results/quality_full/`, `scripts/quality_models.py` / `quality_dense_student.py`。14モデル比較（rule/TF-IDF/21特徴/ruri/e5/RankNet/ruri fine-tune/Cross-encoder/独立Judge蒸留）。test 370で best pairwise RankNet acc 0.968/pair 0.996/AUC 0.994、fine-tuned ruri acc 0.970、rule 0.841、cross-encoder zero-shot 0.654(不採用)。独立Judge Qwen2.5-14B 180/180 parse、good 3.479 vs bad 2.857 (p=3.39e-7)。人間評価シート40件未記入・人間GTなし。
- [x] **A2-4 人格・関係性**: `CHARACTER_PERSONALITY_REPORT.md`, `RELATIONSHIP_LEARNING_REPORT.md`, `SOTOPIA_EXPERIMENTS.md`, `results/sotopia/`。A/B発話者識別 test 0.734（マスク後0.732）、pair識別 0.576、relationship stage 0.392、memoryランカー test recall@1 0.606/recall@4 0.780、削除/同意/lookahead破棄 再出現0。関係性の発展・長期的ドリフトの証拠は限定的と明記。
- [x] **A2-5 動的実況**: 自作レンダリング6ジャンル＋HUD画素OCR（正答率1.00、人工画面限定）。`MULTI_CHARACTER_COMMENTARY_REPORT.md`（結果追記予定）, `scripts/game_env.py`, `commentary_engine.py`, `results/commentary_*`, `videos/`。5方式、加速仮想・実時間・固定リプレイを区別。
- [x] **A2-6 再蒸留**: `DISTILLATION_REPORT.md`, `models/a2_redistill/`, `models/a2_quality/`。quality RankNet/fine-tune/軽量学生、replan dense MLP test 0.819 (rule 0.389)、memory MLP ONNX、turn taskは交互飽和で改善証明ならず（不採用）。onvs/ONNX ReferenceEvaluator検証。マルチタスク・時系列・TRL本番学習・実機量子化は未実施。
- [x] **A2-7 自動反復**: `A2_7_AUTO_ITERATION_REPORT.md`, `results/auto_iterate/`。dev_iter/fresh_devのみ、3サイクルで dev_iter 0.969→0.996、fresh_dev 0.946→0.9538→飽和停止。test非使用。
- [x] **OSS再現**: `PRIOR_RESEARCH_CROSSWALK.md`, `OSS_TECHNOLOGY_MATRIX.md`, `LICENSE_AUDIT.md`, `UPSTREAM_REPRODUCTION_REPORT.md`, `TALKMATRIX_EXPERIMENTS.md`, `DIALOGLAB_EXPERIMENTS.md`, `SOTOPIA_EXPERIMENTS.md`, `LIVECC_EXPERIMENTS.md`。TalkMatrix上流objective import実行、Distilabel上流Pipeline実行、DialogLab/Sotopia監査＋ローカル代替実行。
- [x] **A2-8 Android/統合（研究用）**: `ANDROID_INTEGRATION_REPORT.md`。debug限定・既定OFF `DialogueQualityStudent`＋controller opt-inメソッド追加、JVMテスト実行。実機計測は未実施。デバッグ用模擬実況・比較動画を生成。
- [ ] 実機Motorola edge 40、実SQLite再起動削除、実Android画面/ASR、実API課金、人間評価、LLM Judge以外の独立評価、Antigravity Neon独立監査（`handoff_required=true`）

## 現在の制約・残課題（要約）
- 生成会話は4,032件で候補10,000件未達。拡張データ未実施。
- 品質ラベルは教師のgood/bad生成条件であり、人間の面白さGTではない。good同士の選好は未学習。
- 実況のvirtualは加速シミュレーション（教師呼び出しバッチ化）、realtimeは壁時計30分を別途実施。混同しない。
- Android実機推論/電力/メモリ・ネットワーク遅延は未計測。
- ライセンス不明（LiveCCコード、CharacterBench/Judge、sarashina）は不使用。
- すべての詳細と数値は各レポート・JSON・台帳を参照。
