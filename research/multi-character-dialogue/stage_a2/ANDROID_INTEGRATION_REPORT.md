# ANDROID_INTEGRATION_REPORT — A2 追加分（debug限定・既定OFF）

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- Stage A の `ANDROID_INTEGRATION_REPORT.md` は保存し、本ファイルは A2 追加分の報告。
- 実機計測（Motorola edge 40）・実SQLite再起動・電力・発熱・TTSは**未実施**。ONNX変換やローカルCPU計測を実機性能として扱わない。

## 1. A2 で追加した統合（最小限・opt-in）
1. `engawa/app/src/main/java/dev/engawa/dialogue/DialogueQualityStudent.java`
   - A2 品質学生 `stage_a2/models/a2_quality/quality_dense_logistic.json`（21表面テキスト特徴のロジスティック回帰、dev acc 0.9459 / pairwise 0.9875）を pure Java へ自動生成移植（`stage_a2/scripts/generate_android_quality_student.py`）。
   - 名前・語尾・明示的口癖だけに依存せず、行数・平均長・交互/反復/鸚鵡返し率・メタ語率・文脈重複などの表層テキスト特徴を計算。教師生成 good/bad 条件ラベルで学習した**合成教師学生**であり、人間の面白さ判定ではない。
   - 外部ライブラリ・追加モデルファイル・ネイティブライブラリ不要（APKに重みを含めない）。
2. `MultiCharacterDialogueController.java`（既存 Stage A クラスへの追加のみ）
   - `private DialogueQualityStudent debugQualityStudent;`（既定 `null` = 無効）
   - `enableDebugQualityStudent(DialogueQualityStudent student)` — 明示呼び出し時のみ有効。
   - `offerLookaheadGroupIfQuality(List<LookaheadQueue.Candidate> candidates, String contextText)` — 無効時は従来どおり全候補を offer（既存挙動不変）。有効時は複数行の lookahead 案全体を品質学生で採点し、閾値未満なら候補を破棄（`discardedCount` 加算）して false を返す。
   - 既存の `AutonomyHost` 単一所有、記憶ストア、同意/削除、予算保護、既定 LEGACY 経路は変更なし。新規DB・画面観察二重化・予算管理二重化なし。
3. テスト `MultiCharacterDialogueTest.debugQualityStudentSeparatesGoodAndDegeneratePlansAndIsOptIn`
   - 実際の教師生成 good 会話（桜パフェ雑談）と bad mechanical 会話で good スコア > bad + 0.5 を確認。
   - 有効時は低品質プランを拒否（lookahead 0件）、良品質プランを受理、**無効時（既定）は同じ低品質プランも従来どおり受理**されることを検証。

## 2. テスト結果（実測）
- 対象テスト:
  - `dev.engawa.dialogue.MultiCharacterDialogueTest`: 8 tests / failures 0 / errors 0
  - `dev.muse.plus.MultiCharacterPrototypeWiringTest`: 2 tests / failures 0 / errors 0
- **全JVM回帰**: `ANDROID_HOME=<sdk> .\gradlew.bat :app:testDebugUnitTest --offline --no-daemon`
  - **BUILD SUCCESSFUL（2m37s） / 155 suites / 862 tests / failures 0 / errors 0 / skipped 0**
  - Stage A 時点の861から +1（A2品質学生テスト）。
  - 実行により自動生成された tracked `engawa/SCORECARD.csv` / `quality/phase*` / `quality/autonomous/...` はテスト後に `git checkout --` で元に戻し、意図しない差分を残していない。
- Java の `DialogueQualityStudent` は Python の係数・平均・スケール・閾値（0.3300）を埋め込み。代表例では Python と同様に good>bad を分離。網羅的な数値一致テスト（多数サンプルでの確率差比較）は未実施（Neon引継ぎ）。

## 3. ローカルCPU/ONNXの位置づけ
- 研究用ONNX（すべてONNX checker + ReferenceEvaluator検証）:
  - `a2_quality_dense_mlp.onnx`（10,138 bytes、max_abs_diff 1.19e-7）
  - `a2_turn_control_mlp.onnx`（41,917 bytes、max diff 4.8e-7）
  - `a2_memory_ranker_mlp.onnx`（2,019 bytes、max diff 4.8e-7）
  - `a2_replan_mlp.onnx`（検証済み、サイズは `redistill_replan.json` 記載）
- ONNX は研究成果物として保持し、APK へは未搭載。Android 用 runtime 追加・TFLite変換・端末量子化・実機レイテンシ/メモリ/電力測定は未実施。
- A2-0監査の通り、モデルサイズや量子化率は速度の証明ではない。前回Stage AのローカルCPUマイクロベンチもAndroid性能ではない。

## 4. デバッグ模擬実況・デモ
- 実況生成と比較動画は `stage_a2/scripts/game_env.py`, `commentary_engine.py`, `make_videos.py` で作成し、`stage_a2/videos/` に保存（`MULTI_CHARACTER_COMMENTARY_REPORT.md` 参照）。
- 吹き出しには speaker/emotion/text/timing 情報を表示し、話者ID・感情・割込情報を保持。TTS/Irodori は追加していない。
- 実機での `MultiCharacterDialogueController` 実況表示・音声・ASR・画面認識は未検証。

## 5. 引継ぎ・未完了
- 実機 Motorola edge 40 での推論時間・メモリ・電力・発熱・実SQLite削除再起動・実画面/ASR。
- `DialogueQualityStudent` と Python の特徴量完全一致検証、閾値の端末キャリブレーション、モデル更新手順。
- 大規模教師/埋め込みモデルは APK に含めない方針を維持。詳細 `handoffs/HANDOFF_NEON_A2_ANDROID.md`。
