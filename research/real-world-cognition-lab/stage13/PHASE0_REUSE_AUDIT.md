# Stage 13 Phase 0: 既存資産の再利用監査（A/B/C 分類）

- 実施: 2026-12-20 JST（研究開始 15:46、Phase 0 監査 15:46–16:40 頃）
- ブランチ: `research/stage13-teacher-distillation`（`origin/main` `147f6db` から作成）
- 監査対象コミット: Stage 9 `5f157e6`, Stage 10 `49ce508`, Stage 10.5 `cef05dd`, Stage 11 `1982e06`, Stage 12 `481528d`,
  Personality GPU Lab `fa72c5b`, Astra 独立監査 `96346db`, Phase 14 `9b9745e`
- 参照物のコピー: `inputs/prior/{stage10,stage10_5,stage11,stage12}/`（出典 commit・元パス・SHA256 は
  `inputs/prior/PRIOR_REFERENCE_MANIFEST.json` に記録）

この文書は「作ってよいもの・条件を変えて再研究するもの・同じ条件で再実験しないもの」を事前に固定する。
失敗済みモデルの同条件再学習、CLAP 5 秒窓蒸留の同条件再蒸留は行わない。

---

## 1. 分類の要約

| 分類 | 意味 | 件数（概算） |
|---|---|---:|
| **A: 直接再利用** | そのまま入力・評価器・凍結ラベルとして使う。再学習・再設計しない | 20 系統 |
| **B: 条件変更で再研究** | 入力・ラベル源・プロトコルを変えた比較/蒸留を新規実施 | 9 系統 |
| **C: 失敗済み・同条件再実験不要** | 既存結果を参照値としてのみ残し、同じ条件の再実行・再学習はしない | 7 系統 |

---

## 2. A（直接再利用）一覧

| # | 資産 | 出典 | 用途 | 検証 |
|---|---|---|---|---|
| A1 | `stage10_5/fixtures/teacher_windows.npz`（258窓） | `cef05dd` | Stage 13 拡張fixtureの基礎 | 構造・SHA256確認。**28窓のJPEGが空プレースホルダ**であることを発見→Stage13で修復（§3） |
| A2 | `stage10_5/inputs/semantic_events.json`（146イベント・98負例） | `cef05dd` | ゲーム意味イベントの既存アノテーション（analyst/OCR支援、人間GTではない） | event_id一意・動画内時刻・split整合を確認 |
| A3 | `stage10_5/results/semantic_eval.json` の CPU ベースライン値 | `cef05dd` | 参照値（heldout AUROC: A .644 / B .615 / F .662 / C .657 / D .340 / G .536 / LR .582） | 数値は JSON から直接引用（再測定ではない） |
| A4 | `stage10_5/scripts/score_teacher.py`, `teacher_vlm_run.py` の採点・プロンプト設計 | `cef05dd` | Stage 13 採点器・VLMランナーの土台（タイル・JSON仕様・win_loss/abstain規則） | そのままのロジックを移植 |
| A5 | `stage10/scripts/s10_common.py`（AUROC, bootstrap CI, ScreenChangeAnalyzer移植, HUD特徴, OCR規則特徴） | `49ce508` | CPU ベースライン評価・CI計算 | 依存は numpy のみ |
| A6 | `stage10` の S8-CNN / S9-CNN / GameUI-Net 重み（`s8_vis_cnn.pt` 331KB, `s9_vis_cnn.pt` 1.96MB, `gameui_net_fp32.pt` 1.97MB）＋ `simulator.py` | `49ce508`（重みは Stage9 由来） | 4フレームfixture上の比較ベースライン | Stage10.5 worktree一時キャッシュとSHA一致を確認。`inputs/prior/stage10/weights/` に保存 |
| A7 | `stage12/data/eval_scenarios.jsonl`（360件） | `481528d` | 日本語ユーモア教師比較の凍結評価セット | `FREEZE.json` の SHA256 と一致 |
| A8 | `stage12/data/train_scenarios.jsonl`（1,200件） | `481528d` | 蒸留用の凍結学習セット | `FREEZE.json` の SHA256 と一致 |
| A9 | `stage12/data/teacher_prompts_{compare 60, pilot 1200, variants 120}.jsonl` | `481528d` | そのまま使える教師プロンプト（ラベル非含有） | `teacher_prompts_manifest.json` の SHA256 と一致 |
| A10 | `stage12/src/s12humor/*`（prompt, schema, teacher_eval, eval_harness, rules, features, models, baselines, nonverbal, inside_joke） | `481528d` | 採点・プロンプト・安全ガードの評価器を無変更で再利用 | 同一 SHA のコピー |
| A11 | Stage 12 の小型モデル（決定木 1,945B / 線形 3,029B / MLP 7,465B）と `android/parity_vectors.tsv`, `TinyHumorModel.java` | `481528d` | 蒸留比較の参照・Androidパリティ確認 | 参照値のみ。再学習しない |
| A12 | `stage12/results/eval_methods_authored.json`（評価360上の7手法） | `481528d` | ユーモア教師比較のベースライン参照値 | JSON から直接引用 |
| A13 | `stage12/results/ablation_eval.json`, `inside_joke_simulation.json`, `nonverbal_evaluation.json`, `astra_reference_eval.json` | `481528d` | 安全・内輪ネタ・無言・Astra参照の参照値 | 再実行しない |
| A14 | Stage 11 `FINAL_REPORT.md`・`FAILURE_CASES.json`・`results/phase4_results.json` | `1982e06` | 音響pilot（Phase 6）の失敗要因と参照値。CLAP 5秒窓・TinyTCN等の同条件再蒸留は禁止 | 結果を読むのみ |
| A15 | Stage 12 `HUMAN_EVALUATION_PROTOCOL.md` | `481528d` | 人間評価未実施の明記と評価設計 | 変更しない |
| A16 | `stage12/data/FREEZE.json`, `DATASET_MANIFEST.json` | `481528d` | 凍結検証 | SHA 一致確認済み |
| A17 | Android 連携文書（Stage10/10.5/11/12 の `ANDROID_INTEGRATION_HANDOFF.md`） | 各commit | Stage13 引き継ぎの書式・制約 | 参照のみ |
| A18 | ライセンス監査（Stage10/11/12 の `LICENSE_AUDIT.md`） | 各commit | モデル・データのライセンス確認の出発点 | 新規モデルは個別追記 |
| A19 | 環境: Python 3.15, torch 2.16.0+cpu, numpy 2.5.5, sklearn 1.10.0, transformers 5.27.1, cv2 5.1.0, imageio_ffmpeg 0.8.2 | ローカルCPU | CPU評価・データ整備 | `python -c` で確認済み（ORT はローカル未導入） |
| A20 | 生ゲーム動画16本（公開・OSS系録画、tempキャッシュ）と Phase1 OCR キャッシュ | temp (`stage9/games/...`, `stage10-data/games-extra`, `stage10_5-data`) | フレーム再生成・ベースライン特徴・拡張候補生成 | コミットせず、出典とハッシュをfixtureマニフェストに記録 |

---

## 3. Phase 0 で新たに判明したデータ品質上の発見

1. **Stage 10.5 `teacher_windows.npz` の 258 窓のうち 28 窓が空JPEG（`FFD8FFD9`）だった。**
   - 内訳: すべて `semantic_negative`（`stk`, `minetest`, `0ad_alpha12`, `0ad_test`, `tuxracer_ingo`, `gigalomania`, `piano_tiles` 由来）。
   - 原因: Stage 10.5 の `build_teacher_windows.py` が低解像度シーケンスキャッシュを持たない動画の負例フレームを空のまま保存していた。
   - Stage 10.5 は教師推論を実行していないため、この不具合は数値に影響していない。
   - Stage 13 では該当 28 窓を再生成して修復し、修復後の妥当性を検査した（`game_windows_v13_manifest.json` の `repaired_prior_invalid_frame_windows`）。
2. **近接重複**: 同一動画・同種イベントで 2 秒以内のものが 10 対ある（例: Red Eclipse の連続ダメージ）。評価時は既存どおり全イベントを保持し、この点を限界として明記する。
3. **既存 146 イベントの内訳**: damage 36 / death 37 / reward 34 / heal 14 / warning 8 / victory 7 / comeback 3 / revive 3 / defeat 2 / retry 2。
   victory・defeat・revive・retry・comeback は疎であり、カテゴリ別の結論は注意深く扱う。
   `subject` は player 103 / feed_reported 37 / team 6。`feed_reported` は他者・敵の可能性があり、プレイヤー自身の
   勝敗・回復と同一視しない。
4. **ラベルの階層**: 既存 146 イベントは「analyst/OCR 支援のフレーム確認ラベル」であり、人間 GT でも教師 VLM 出力でもない。
   教師出力は疑似ラベル、候補窓への教師提案は「教師ラベル」として別管理する。
5. **疑似ラベル用の拡張候補**: 未ラベル候補 63 窓（可視変化ピーク + OCRキーワード外れ値）を機械的に選定した。
   これらは教師が重要イベントと判定した場合のみ「教師提案イベント」として 146 件に追加集計する（人間確認なし）。
   これにより評価可能イベント数は最大 146 + 63 = 209 件（目標 200〜500 の下限）に達する。

---

## 4. B（条件変更で再研究）一覧

| # | テーマ | 何を変えるか | 主成果物 |
|---|---|---|---|
| B1 | ゲーム VLM 教師比較 | Stage 10.5 は未実行。4フレーム合成 + OCR/HUD文脈の同一プロンプトで Qwen3-VL-2B/4B/8B を 377 窓に実行し、既存 CPU ベースライン（同一4フレーム上で再計算）と比較 | `TEACHER_COMPARISON.csv`（game行）, `GAME_SEMANTIC_UNDERSTANDING_REPORT.md` |
| B2 | 4フレーム上の CPU ベースライン再計算 | 従来は 2fps 8ステップ系列キャッシュ上の値。教師と同じ 4 フレーム入力を公平に比較するため全 377 窓で再計算（設定は同一 A/B/F/C/D/G/OCR/LR） | `results/game_baselines_4frame.json` |
| B3 | DINOv2-small 埋め込み変化 | 教師なし視覚エンコーダのフレーム間変化特徴と線形ヘッドを新規評価（可能なら CPU/GPU で実行） | `results/game_dino_*` |
| B4 | 注釈の拡張 | 146 イベント + 63 未ラベル候補を教師に提示し、教師提案ラベルを別階層で保存（人間確認なしと明記） | `results/game_teacher_candidate_proposals.json` |
| B5 | 選択的蒸留（ゲーム） | 教師優位が確認できた課題のみ A〜G（ルール/OCR+状態機械/小型CNN/軽量時系列/教師埋め込み+ヘッド/局所蒸留/Gated Fusion）を比較 | `DISTILLATION_REPORT.md`, `ABLATION_RESULTS.csv`, `models/` |
| B6 | 日本語ユーモア教師比較 | Stage 12 は未実行。凍結 eval 360 から同一プロンプトビルダーで evaluator 用プロンプトを新規生成（`data/humor_teacher_prompts_eval.jsonl`）し、Qwen3 4B/8B/14B・Sarashina 3B 等を比較。compare 60（train）も補助 | `JAPANESE_HUMOR_TEACHER_REPORT.md`, `CONVERSATION_EXAMPLES.md` |
| B7 | ユーモア判断と生成の分離評価 | 判断（decision一致・humor_allowed一致・veto違反・捏造）と生成（rubric代理・文字数・多様性）を別指標で報告。ルーブリックは代理評価であり人間の面白さ評価ではない | `results/humor_teacher_eval360.json` |
| B8 | ユーモア選択的蒸留 | 教師優位が確認できた判断課題のみ、既存ルール＋小型 MLP＋教師ラベル学習を比較（常駐 LLM 搭載は目的にしない） | `DISTILLATION_REPORT.md` |
| B9 | 音響 pilot（低優先・10%） | 時間・予算が残った場合のみ。Stage 11 の失敗要因を踏まえ、CLAP 5秒窓の同条件再蒸留は禁止。短時間イベント候補・状態機械・視覚証拠融合の設計のみ | `FINAL_REPORT.md` に未実施/結果を正直に記載 |

---

## 5. C（失敗済み・同条件再実験不要）一覧

| # | 中止する再実験 | 根拠（参照値） | Stage 13 での扱い |
|---|---|---|---|
| C1 | CLAP 5秒窓・AST 5秒窓による音響イベント時刻検出の再蒸留 | Stage 11: onset MAE 1.4–1.6 s、連続音で低Recall、BGM/会話/効果音混同 | 禁止。参照値としてのみ記載 |
| C2 | Stage11 の TinyTCN INT8（F1 .300）や student9+CLAP 融合（F1 .658）の同条件再学習 | Stage 11 Phase 4/7 で目標未達 | 再学習しない |
| C3 | Stage 10.5 CPU ベースラインのチューニングだけで .80 AUROC を目指す反復 | heldout AUROC 最高 .662（F）。D は .340 | 同条件の再実行はしない（B2 は教師比較のための入力統一の一度限りの再計算） |
| C4 | Stage 9 の参照値（Qwen3-VL-4B detection_accuracy .902 等）をそのまま現データの成績として引用 | 別データ・別プロトコル | 「参照のみ」と明記し、再測定値と混同しない |
| C5 | 有料外部 LLM API の呼び出し | 予算制約（0 回） | 全経路で禁止。既存の Astra 参照は過去の結果を引用のみ |
| C6 | ゲート付きモデル（Gemma3 等）のライセンス未同意利用 | 既存監査 | 使用しない |
| C7 | 人間による新規評価・ラベル作成 | 時間・要員なし | 行わない。既存ラベルも人間 GT ではないと明記 |

---

## 6. 教師比較の入力設計（固定）

### ゲーム
- 入力: 各窓 4 フレーム（`t-4, t-2, t-1, t` 秒）から作る 2×2 合成画像 1 枚 + テキスト文脈（ジャンル、4 フレーム分のノイズ付き OCR テキスト、HUD 変化スコア）。
- ラベル・未来フレームは渡さない。プロンプトは Stage 10.5 のものをそのまま使用（比較可能性のため）。
- 出力 JSON 仕様: `observed_facts`, `current_state`, `important_events`, `change_since_previous`, `win_loss_evidence`,
  `importance`, `uncertainty`, `abstain`, `unknown`, `primary_event_type`, `is_important`, `win_loss`, `consult_cloud_llm`。
- 追加アブレーション（余力があれば）: 文脈なしプロンプト（`--mode no_context`）を一部窓で比較。

### 日本語ユーモア
- 入力: 凍結 eval 360 件から Stage 12 の `render_teacher_messages` で生成した 360 プロンプト（ラベル非含有）。
- 出力 JSON 仕様: `decision`（joke/normal/silent/refrain）, `humor_type`, `intensity`, `timing`, `memory_ids`,
  `tsukkomi`, `normal`, `silent_body`, `withhold_reason`（Stage 12 `validate_teacher_output`）。
- 採点: `s12humor.teacher_eval.evaluate_teacher_rows` を無変更で使用。judge の安全ガード（`unified_candidate_check`）は
  出力の事前フィルタではなく、Stage 13 では「判断できているか」を見るため生の教師判断を測定し、安全違反率を指標として報告する
  （製品経路では必ず既存ガードを通す）。

---

## 7. 変更しないもの

- 製品コード（`autonomous-engine/`, `engawa/`, Android アプリ本体）、`main`、既存研究ディレクトリ、他セッションの
  Colab セッション・一時ファイルには触れない。
- 新規成果物は `research/real-world-cognition-lab/stage13/` のみに置く。
