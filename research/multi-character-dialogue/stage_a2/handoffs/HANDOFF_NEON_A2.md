# HANDOFF_NEON_A2 — Antigravity Neon 引継書（未完了・独立監査待ち）

- 状態: `handoff_required = true`
- 独立監査・完了扱い: **未実施**（本書は引継ぎ依頼であり、Neon による監査完了を意味しない）
- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue` / Stage A 基点 `7af0417af0a36014837e0b8879abf4941d20d0b1`
- 有料 API: 0回 / $0、main 未マージ、Android 既定OFF。

## 1. Neon に依頼する領域
1. **研究設計・統計監査**
   - Stage A2 の teacher-generated good/bad 条件ラベルは「意図的bad生成」と「通常生成」の区別であり、人間の面白さGTではない。品質モデルの高精度が「bad条件検出」に寄りすぎていないか独立監査。
   - sealed test の使用回数（最終評価1回のみか）、dev/fresh-dev 反復のリーク有無、`auto_iterate.py` の hard example 追加が fresh_dev を汚染していないか。
   - 有意差検定（McCnemar / bootstrap CI）の向き・多重比較・効果量。
   - good/good 間の選好（面白さ・掛け合いの質）は未学習。独立 Judge のスコアは合成ラベル。人間評価シート（`human_eval/human_scoring_sheet.csv`）は空欄。
2. **教師比較・大規模生成の妥当性**
   - Qwen3-8B 4bit を選択したが、量子化・バッチ条件・プロンプト依存の交絡が大きい（同一モデルでも batch 6→24 で構造化成功率が 0.833→0.972）。
   - Qwen3-14B / 30B-A3B / vLLM 連続バッチは未実行。CU/トークン効率の再測定を要する。
   - 生成会話の規模・ジャンル網羅・重複除去・persona 多様性の独立サンプリング監査。
3. **アーキテクチャ・ストリーミング**
   - `commentary_engine.py` の virtual は加速シミュレーション（教師呼び出しをバッチ化、反応遅延は実測 call 時間からのモデル化）、realtime は壁時計の逐次呼び出し。混同していないか、遅延・stale 定義・割込成功率の算出式を監査。
   - HUD OCR は自作レンダリング画像に対する同フォントテンプレートマッチであり、実画面・既存 Engawa ML Kit OCR 経路そのものではない。実機 OCR/VLM 比較は未実施。
   - 先読み＋蒸留 replan モデルの安全性・決定論的ガードとの優先順位。
4. **GPU/CU・トークン統計**
   - `logs/cu_usage_log.jsonl` の残高差分と L4 時間単価、`GPU_RESOURCE_LEDGER.json` / `TOKEN_USAGE_LEDGER.json` の整合性。
   - 教師入力・出力・学習・評価トークンの区分、unique vs epoch 処理の定義。
   - 50CU 上限・30CU 予備維持の確認、セッション停止確認（active 0 / rate 0.00/hr）。
5. **Android 統合・実機計測**
   - `DialogueQualityStudent.java` は Python 21特徴量ロジスティックの移植。Java と Python の特徴量差（Unicode/正規表現/長さ）を単体テストで照合したか。
   - debug限定・既定OFF、`AutonomyHost` 単一所有、記憶/同意/削除/予算の非重複を維持しているか。既定経路の回帰テスト。
   - **実機 Motorola edge 40 での推論時間・メモリ・電力・発熱は未計測**。ONNX 変換やローカル CPU 計測を実機性能として扱わない。
6. **ライセンス**
   - LiveCC リポジトリ・CharacterBench/CharacterJudge・sarashina-embedding はライセンス未確認のため不使用。Qwen3-8B 生成物の再配布/蒸留条件、Apache-2.0/MIT 通知の最終確認。
   - Ready Player Me アバター・既存 Engawa 第三者資産を侵害していないか。

## 2. 再現用の主要ファイル
- 監査: `stage_a2/A2_0_AUDIT_REPORT.md`, `stage_a2/results/stage_a_audit.json`
- 教師: `stage_a2/A2_1_TEACHER_SELECTION.md`, `stage_a2/teacher/pilot_*`
- データ: `stage_a2/data/teacher_gen.jsonl`, `stage_a2/data/a2_dataset/`, `stage_a2/JAPANESE_DIALOGUE_DATASET_CARD.md`
- 品質モデル: `stage_a2/scripts/quality_models.py`, `stage_a2/results/quality_full/`, `stage_a2/results/judge_scores.jsonl`
- 実況: `stage_a2/scripts/game_env.py`, `commentary_engine.py`, `stage_a2/results/commentary_*`, `stage_a2/videos/`
- 再蒸留/反復: `stage_a2/scripts/redistill_a2.py`, `auto_iterate.py`, `stage_a2/models/a2_*`
- Android: `engawa/app/src/main/java/dev/engawa/dialogue/DialogueQualityStudent.java`, `MultiCharacterDialogueController.java`
- 再現: `stage_a2/REPRODUCE_STAGE_A2.md`

## 3. 独立監査完了条件（Neon 側チェックリスト）
- [ ] データ来歴・重複・split・test封印の再検証
- [ ] 品質モデル精度のラベル交絡・リーク・統計再計算
- [ ] 実況の遅延/整合/方式比較の再現（コード実行）
- [ ] GPU/CU/トークン台帳の再計算
- [ ] Android JVM 回帰＋実機計測（別途許可）
- [ ] 人間評価（ユーザー採点）の反映
- 本書は上記未完了のため `handoff_required=true` を維持する。
