# ゲーム画面意味理解レポート（Stage 13 Phase 1/2）

## 0. 要約

- **VLM 教師（Qwen3-VL-2B/4B/8B 等）は GPU 割当ブロックのため未実行**（`NOT_EXECUTED_GPU_BLOCKED`）。数値は捏造しない。
- 代わりに、教師と同じ 4 フレーム入力（`t-4, t-2, t-1, t`）上で既存 CPU ベースラインを再計算し、
  **DINOv2-small（自己教師あり視覚エンコーダ）のフレーム間埋め込み変化**を教師候補として実測した。
- 結果: **DINOv2-small 埋め込み変化＋ロジスティック探針が held-out タイトルで AUROC 0.9269（95%CI 0.8816–0.9627）**、
  スカラー変化特徴のみでも 0.83 前後。既存 4 フレームベースラインの最高は frame-diff の 0.7429 で、DINOv2 が大きく上回った。
  ただし unseen_extra_title だけでは 0.6889 と低く、汎化はタイトル依存。

## 1. データとラベル（Phase 0/2）

### 1.1 既存 146 イベントの監査
- 出典: Stage 10.5 `semantic_events.json`（`cef05dd`）。アノテーションは **analyst/OCR 支援のフレーム確認ラベル**（約 1 秒精度）で、
  人間 GT でも教師 VLM 出力でもない。
- 件数: イベント 146（test_title 70 / train_title 66 / unseen_extra_title 10）、負例 98（train 33 / test 47 / unseen 18）。
- イベント種別: death 37 / damage 36 / reward 34 / heal 14 / warning 8 / victory 7 / revive 3 / comeback 3 / defeat 2 / retry 2。
- subject: player 103 / feed_reported 37 / team 6（feed_reported は他者・敵の可能性があり、プレイヤー自身の勝敗とは区別）。
- 健全性チェック: event_id 一意、split はタイトル単位で整合、時刻は動画内。同一動画・同種で 2 秒以内の近接重複が 10 対。
- 証拠源: analyst_sheet 20 / analyst_hud_sheet 33 (+rapidocr 48) / rapidocr_kill_feed 32 / rapidocr_objective_feed 4 / rapidocr_hud_crop 2 / winocr_phase1_keyword 7。

### 1.2 新たに判明した Stage 10.5 fixture の不具合と修復
- `teacher_windows.npz`（258 窓）のうち **28 窓が空 JPEG（`FFD8FFD9`）** だった（すべて semantic_negative、低解像度シーケンスが無い 7 動画由来）。
  Stage 10.5 は教師推論を実行していないため既存数値への影響はない。
- Stage 13 で当該 28 窓を再生成して修復し、**不正フレーム 0** を確認（`phase0_annotation_audit.json`）。

### 1.3 拡張 fixture `fixtures/game_windows_v13.npz`（377 窓・42.2 MB・4 フレーム JPEG/窓）
| source | 窓数 | split 内訳 | ラベル階層 |
|---|---:|---|---|
| semantic_event | 146 | test 70 / train 66 / unseen 10 | analyst/OCR 支援ラベル（人間 GT ではない） |
| semantic_negative | 98 | train 33 / test 47 / unseen 18 | 注釈スケジュール上のイベントなし（完全な負例 GT ではない） |
| candidate_unlabeled | 63 | test 29 / train 17 / unseen 17 | **未ラベル**（可視変化ピーク。教師提案待ち） |
| synthetic_onset | 54 | synthetic_unknown_template | Stage10 シミュレータ由来の正確な合成ラベル（42 重要 / 12 非重要） |
| natural_proxy | 16 | natural_proxy | OCR 数値変化プロキシ（人間 GT ではない、12 正 / 4 負） |

- 拡張候補の選定: OCR キーワード走査では既存注釈近傍以外に新規ヒット 0。代わりに 16 動画の 2fps 低解像度キャッシュから
  「フレーム差分＋HUD 帯差分」の可視変化ピークを抽出し、既存注釈から 5 秒以上離れた 63 窓を選んだ。
  教師がラベル付けすれば最大 146+63 = 209 イベント（目標 200〜500 の下限）。**教師ラベル付けは未実施**。

## 2. 4 フレーム入力上の CPU ベースライン（同一プロトコル）

プロトコル: train_title（99 窓: 66 正/33 負）で閾値・学習を行い、held-out（test_title 117 窓 + unseen_extra 28 窓 = 145 窓: 80 正/65 負）で評価。
すべてのモデルは教師と同じ 4 フレーム（`fixtures/game_windows_v13.npz`）から計算。

| 手法 | held-out AUROC (95%CI) | P | R | F1 | test_title AUROC | unseen AUROC | synthetic R / Spec | natural_proxy AUROC | 候補 ≥ 閾値 |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| **A: frame-diff (f3→f4)** | **0.7429** [0.6594, 0.8195] | 0.664 | 0.913 | 0.768 | 0.7839 | 0.5222 | 0.286 / 0.500 | 0.8125 | 49/63 |
| A_max3（3 遷移最大） | 0.7073 [0.6098, 0.7994] | 0.621 | 0.963 | 0.755 | 0.7678 | 0.3500 | 0.262 / 0.500 | 0.9375 | 52/63 |
| B: ScreenChangeAnalyzer | 0.6023 [0.5065, 0.6977] | 0.614 | 0.975 | 0.754 | 0.6067 | 0.6944 | 0.952 / 0.333 | 0.7708 | 59/63 |
| F: HUD 領域特徴 | 0.5531 [0.4714, 0.6422] | 0.508 | 0.788 | 0.618 | 0.5416 | 0.6611 | 0.714 / 0.250 | 0.6875 | 42/63 |
| C: S8-CNN（331KB） | 0.7298 [0.6454, 0.7985] | 0.567 | 1.000 | 0.724 | 0.7836 | 0.5556 | 0.952 / 0.167 | 0.7917 | 59/63 |
| D: S9-CNN（1.96MB） | 0.4235 [0.3186, 0.5344] | 0.578 | 0.925 | 0.712 | 0.3891 | 0.5833 | 0.952 / 0.000 | 0.5833 | 56/63 |
| E: GameUI-Net importance | 0.5990 [0.5046, 0.6880] | 0.547 | 0.950 | 0.694 | 0.5772 | 0.7111 | 1.000 / 0.083 | 0.6042 | 63/63 |
| P: OCR cue | 0.5394 [0.4958, 0.5863] | 0.552 | 1.000 | 0.711 | 0.5500 | 0.5667 | 1.000 / 0.000 | 0.5000 | 63/63 |
| N: OCR numeric change | 0.5510 [0.4671, 0.6361] | 0.552 | 1.000 | 0.711 | 0.5229 | 0.5222 | 1.000 / 0.000 | 0.5000 | 63/63 |
| LR8 探針（train_title 学習） | 0.6669 [0.5723, 0.7582] | 0.670 | 0.913 | 0.773 | 0.6878 | 0.4667 | 0.357 / 0.667 | 0.7500 | 42/63 |

- 目標（未知ゲーム AUROC ≥ .80、重要イベント P/R ≥ .80）は **いずれも未達**。
- 追加（gated fusion、`results/game_fusion_gate.json`）: 教師 logit と frame-diff 等を train_title で学習したゲート（train F1 選択）は
  held-out AUROC 0.9154 / P 1.000 / R 0.525 / F1 0.6885。参考の post-hoc 最良（teacher+frame_diff, gate C=1.0）は
  AUROC 0.9225 / P 1.000 / R 0.650 / F1 0.7879 だが train 選択ではなく採用根拠にしない。教師の C 感度は AUROC 0.9254–0.9304。
- 参考（別プロトコル） Stage 10.5 の 2fps 8 ステップ系列（196 窓）では A .6444 / B .6147 / F .6621 / C .6565 / D .3395 / G .5363 / LR .5819 で、
  4 フレームの「イベント時刻に揃えた最後の遷移」を使う方が frame-diff は高い（プロトコル差であり、モデル改良ではない）。
- D（S9-CNN）は AUROC .42 と chance 以下で再確認。合成イベントでは高 recall だが自然ゲームでは逆向き。

## 3. DINOv2-small 埋め込み変化（教師候補・CPU 実測）

- モデル: `facebook/dinov2-small`（ViT-S/14、22,056,576 パラメータ、384 次元、Apache-2.0）。4 フレームを 224×224 にして埋め込みを取得。
- 特徴:
  - スカラー系: 連続フレームのコサイン距離（last / max3 / mean3）、L2 距離（last / max3 / mean3）。
  - 探針: `[mean(4 フレーム埋め込み), |e4 - e3|]`（768 次元）に LogisticRegression（train_title のみ、class_weight=balanced, C=0.2）。
  - LR6: 上記 6 スカラー特徴のロジスティック回帰。
- 閾値は train_title で F1 最大になるよう調整し held-out に適用。

| 手法 | held-out AUROC (95%CI) | P | R | F1 | test_title | unseen | synthetic R/Spec | natural_proxy | 候補 ≥ 閾値 |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| **LR emb+diff 探針（教師）** | **0.9269** [0.8816, 0.9627] | 1.000 | 0.538 | 0.699 | **0.9717** | **0.6889** | 0.000 / 1.000 | 0.7083 | 2/63 |
| LR6 スカラー探針 | 0.8540 [0.7841, 0.9103] | 0.877 | 0.713 | 0.786 | 0.9304 | 0.3333 | 0.000 / 1.000 | 0.5625 | 7/63 |
| dino_l2_mean3（学習なし） | 0.8363 [0.7606, 0.8999] | 0.833 | 0.750 | 0.790 | 0.9201 | 0.3778 | 0.000 / 1.000 | 0.7708 | 8/63 |
| dino_cos_dist_last（学習なし） | 0.8329 [0.7521, 0.8915] | 0.805 | 0.825 | 0.815 | 0.8936 | 0.4667 | 0.095 / 0.667 | 0.7292 | 31/63 |
| dino_l2_last | 0.8217 [0.7405, 0.8839] | 0.791 | 0.850 | 0.819 | 0.8809 | 0.5000 | 0.167 / 0.583 | 0.7083 | 36/63 |
| dino_cos_dist_mean3 | 0.8202 [0.7505, 0.8830] | 0.798 | 0.788 | 0.793 | 0.9258 | 0.3278 | 0.000 / 1.000 | 0.7917 | 20/63 |
| dino_cos_dist_max3 | 0.7556 [0.6641, 0.8275] | 0.733 | 0.788 | 0.759 | 0.8489 | 0.3167 | 0.000 / 0.917 | 0.8542 | 27/63 |
| dino_l2_max3 | 0.7421 [0.6423, 0.8151] | 0.738 | 0.775 | 0.756 | 0.8310 | 0.3333 | 0.024 / 0.917 | 0.8333 | 26/63 |

**解釈と注意**:
- 教師探針は **precision 1.00 / recall 0.54** と保守的（閾値が高い）。AUROC は高いが F1 .699 で、目標の P/R ≥ .80 には未達。
- AUROC の高さは test_title（7 フレームタイトルのうち held-out 側）で .972、unseen_extra_title で .689 と大きな開き。
  「未知ゲーム」への汎化はまだ不十分で、タイトル数（train 4・heldout 5 実質）が少ないことが要因。
- **合成 onset では recall 0.0**（合成フレームの変化パターンが DINOv2 の距離と合わない）。
  「合成で高精度だから実画面でも良い」とは言えない実例であり、Stage 10.5 の合成偏重への警告になる。
- natural_proxy（OCR 数値変化プロキシ）では ~.71–.85 と中程度。
- 教師（DINOv2-small）は 22M パラメータ・約 88MB fp32 で、**≤10MB の端末予算にそのままは入らない** → 蒸留またはサーバ側教師が前提。

## 4. VLM 教師比較（Qwen3-VL-2B/4B/8B）— 未実行

- 状態: `NOT_EXECUTED_GPU_BLOCKED`。`colab new -s engawa-s13-lead --gpu A100/L4/T4` はすべて
  `Allocation refused (precondition failed)`（他セッション `engawa-s10.6-lead` L4 BUSY、後に `engawa-sw-cpu` CPU が active）。
- 準備済み: `gpu/s13_game_teacher.py`（`fixtures/game_windows_v13.npz` 377 窓・2×2 合成画像・OCR/HUD 文脈・JSON 出力・再開可能）、
  `scripts/score_game_teacher.py`（部分集合別 AUROC/P/R/F1、イベントタイプ一致、abstain/unknown、win_loss 無根拠主張率、候補提案の保存）。
- 追加アブレーション（文脈なしプロンプト、複数 VLM 比較）も同スクリプトの `--mode no_context` で実行可能。
- 参照値（別データ・別プロトコル）: Stage 9 の Qwen3-VL-4B は detection_accuracy 0.902 / important_recall 0.792 /
  event_type_accuracy 0.375 / specificity 0。**Stage 13 の測定値として引用しない。**

## 5. やっていないこと

- Qwen3-VL-2B/4B/8B（および他公開 VLM）のゲーム 377 窓推論。
- 教師による 63 候補窓のラベル付け（候補イベントの確定）。
- 文脈（OCR/HUD）あり/なしのアブレーション、フレーム数・FPS・解像度の追加比較。
- 音響 pilot（Phase 6、低優先 10%）。

## 6. 成果物

- 数値: `results/game_baselines_4frame.json` / `.csv`, `results/game_gpu?` なし, `results/game_dino_baseline.json` / `.csv`,
  `results/game_window_features_4frame.npz`, `results/game_dino_features.npz`, `results/phase0_annotation_audit.json`,
  `results/game_candidate_candidates.json`, `results/game_teacher_scored.json`（未実行時は空）, `results/game_teacher_candidate_proposals.json`
- fixture: `fixtures/game_windows_v13.npz`, `fixtures/game_windows_v13_manifest.json`
- コード: `scripts/prepare_game_data.py`, `scripts/eval_game_baselines.py`, `scripts/run_dinov2_game.py`, `scripts/score_game_teacher.py`, `gpu/s13_game_teacher.py`
