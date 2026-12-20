# 最終報告 — Engawa Stage 13: GPU Teacher Distillation & Semantic Experience Understanding

- ブランチ: `research/stage13-teacher-distillation`（`origin/main` `147f6db` から作成、worktree `Engawa-stage13-teacher-distillation`）
- 成果物: `research/real-world-cognition-lab/stage13/`
- 作業時間: 2026-12-20 15:46 JST 開始（最大 5 時間、20:46 期限）
- 制約: 追加 GPU 消費 **0.00 CU**（自セッション未作成）・有料外部 LLM API **0 回**・`main`／製品コード／既存研究／他セッション **未変更**
- **最重要の正直な注記**
  1. **GPU は 17:24 JST に T4 を取得できたが、ホスト PC のサスペンド（17:56〜20:12 JST）でセッションが失効し、20:12 に T4 を再作成して残り時間で実行した。**
     結果として **Qwen3-VL-2B は全 377 窓で実測完了**（held-out importance AUROC 0.5443 / P 0.769 / R 0.250 / F1 0.377 /
     event-type 一致 6.25% / abstain 0% / candidate 提案 0 件）→ 既存 frame-diff（AUROC .7429）・DINOv2 教師（.9269）を大きく下回った。
     **Qwen3-VL-4B は held-out 145 窓で実測完了**（importance AUROC 0.5796 / P 0.933 / R 0.175 / F1 0.295 / event-type 一致 3.75%、やはり既存ベースラインを下回る）。8B/32B は T4 の 15GB VRAM に収まらず未実行、
     **日本語ユーモア教師（Qwen3-4B/8B/14B/32B・Sarashina-3B）、ユーモア蒸留、音響 pilot も未実行**。
     未完了・未実行の項目は `NOT_EXECUTED` / `INCOMPLETE` と明記し、数値は捏造していない。
  2. **GPU なしでも実測できた最大の成果**: ゲーム 4 フレーム課題で **DINOv2-small 埋め込み変化教師が held-out AUROC 0.9269**
     （95%CI 0.8816–0.9627）を記録し、既存 4 フレーム最高の frame-diff 0.7429 を +0.184 上回った（CPU 実測）。
     ただし未見タイトル（unseen_extra）では 0.689、合成 onset では recall 0.0 と汎化に大きな偏りがある。
  3. **蒸留は試したが不採用**: 教師優位が確認できた DINOv2 教師から 880 画素差分特徴の小型線形学生（FP32 10,246B / INT8 7,939B、
     パリティ最大差 0.001984）を学習したが、held-out AUROC 0.7433（hard）/ 0.6515（soft）/ 0.6498（gated）で frame-diff と同等以下。
     基準「未達または frame-diff に負けるモデルは不採用」に従い製品採用なし。教師本体は約 88MB で ≤10MB 予算を超える。
  4. **付随的品質改善**: Stage 10.5 `teacher_windows.npz`（258 窓）のうち **28 窓が空 JPEG** だったことを Phase 0 監査で発見し、
     Stage 13 の拡張 fixture（377 窓）で全数修復した（Stage 10.5 は教師未実行のため既存数値への影響なし）。

## 1. フェーズ別成果

| Phase | 実施状況 | 主な成果物・数値 |
|---|---|---|
| 0 再利用監査（A/B/C 分類） | **完了** | `PHASE0_REUSE_AUDIT.md`：A 20 系統・B 9 系統・C 7 系統。`inputs/prior/` に 113 ファイルを出典・SHA 付きで固定（`PRIOR_REFERENCE_MANIFEST.json`） |
| 1 ゲーム教師比較 | **一部完了（CPU＋T4）** | 4 フレーム上の既存ベースライン再計算: A .7429 / B .6023 / F .5531 / C .7298 / D .4235 / E .599 / LR8 .6669。DINOv2 教師: **.9269**（LR emb probe）、.8363（l2_mean3）、.8329（cos last）、.8540（LR6）。**Qwen3-VL-2B（T4、377 窓）: AUROC .544 / P .769 / R .250 / F1 .377**（候補提案 0 件）、**Qwen3-VL-4B（held-out 145 窓）: AUROC .580 / P .933 / R .175 / F1 .295**。8B/32B 未実行 |
| 2 注釈監査・拡張 | **一部完了** | 既存 146 イベント＋98 負例を監査（近接重複 10 対、split 整合 OK、不正フレーム 28 修復）。未ラベル候補 63 窓を追加し 377 窓 fixture 化（`game_windows_v13.npz`）。教師による候補ラベル付けは未実行 |
| 3 選択的蒸留（ゲーム） | **試行→不採用** | `game_distill_dino.json`：学生 hard .7433 / soft .6515 / gated .6498（教師 .9269、frame-diff .7429）。モデルは 10KB 以下でパリティ達成だが精度不足 |
| 4 日本語ユーモア教師比較 | **未実行（GPU ブロック）** | 凍結 eval 360 から教師プロンプト 360 件を生成（`data/humor_teacher_prompts_eval.jsonl`）、ランナー・採点器（判断/生成分離・カテゴリ別・安全違反率）を準備。Stage 12 参照値のみ |
| 5 日本語ユーモア蒸留 | **未実行** | 教師出力がないため実施せず。Stage 12 小型モデルは参照のみ |
| 6 音響 pilot | **未実行** | 低優先（10%）。CLAP 5 秒窓の同条件再蒸留は禁止（Stage 11 知見） |
| 最終成果物・検証 | **完了** | 必須 15 成果物＋補助、`SHA256SUMS.txt`、テスト、commit/push、残高記録 |

## 2. 主要数値（すべて実測 JSON から生成）

### 2.1 ゲーム 4 フレーム・ベースライン（held-out 145 窓: 80 正/65 負、train_title 99 窓で閾値調整）
| 手法 | AUROC | 95%CI | P | R | F1 |
|---|---:|---|---:|---:|---:|
| frame-diff (A) | 0.7429 | [0.6594, 0.8195] | 0.664 | 0.913 | 0.768 |
| ScreenChangeAnalyzer (B) | 0.6023 | [0.5065, 0.6977] | 0.614 | 0.975 | 0.754 |
| HUD 領域 (F) | 0.5531 | [0.4714, 0.6422] | 0.508 | 0.788 | 0.618 |
| S8-CNN (C) | 0.7298 | [0.6454, 0.7985] | 0.567 | 1.000 | 0.724 |
| S9-CNN (D) | 0.4235 | [0.3186, 0.5344] | 0.578 | 0.925 | 0.712 |
| GameUI-Net (E) | 0.5990 | [0.5046, 0.6880] | 0.547 | 0.950 | 0.694 |
| OCR cue (P) | 0.5394 | [0.4958, 0.5863] | 0.552 | 1.000 | 0.711 |
| **DINOv2-small LR emb probe（教師）** | **0.9269** | **[0.8816, 0.9627]** | **1.000** | **0.538** | **0.699** |
| Qwen3-VL-2B-Instruct（T4 fp16 簡潔プロンプト、377 窓） | 0.5443 | [0.4904, 0.5998] | 0.769 | 0.250 | 0.377 |
| Qwen3-VL-4B-Instruct（T4 fp16 簡潔プロンプト、held-out 145 窓のみ） | 0.5796 | [0.5396, 0.6266] | 0.933 | 0.175 | 0.295 |

- 目標「未知ゲーム AUROC ≥ .80、重要イベント P/R ≥ .80」は DINOv2 教師の AUROC のみ到達、P/R は未達（P 1.00 / R 0.54）。
  参考: 教師＋既存キュー（frame-diff 等）の gated fusion は train 選択で AUROC 0.9154 / F1 0.6885、post-hoc 最良で F1 0.7879（未採用・目標未達）。
- test_title 0.9717 / unseen_extra 0.6889。合成 onset recall 0.0（汎化の偏り）。

### 2.2 蒸留（DINOv2 → 小型線形、880 画素差分特徴）
| 手法 | AUROC | P | R | F1 | 容量 | 判定 |
|---|---:|---:|---:|---:|---|---|
| E: hard 疑似ラベル | 0.7433 | 0.655 | 0.950 | 0.776 | 10,246 B fp32 / 7,939 B int8 | 不採用 |
| F: soft 蒸留 | 0.6515 | 0.624 | 0.663 | 0.642 | 同上 | 不採用 |
| G: gated fusion（+frame-diff） | 0.6498 | 0.625 | 0.688 | 0.655 | 同上 | 不採用 |
| 教師（参照） | 0.9269 | 1.000 | 0.538 | 0.699 | ~88MB（22.1M） | 予算外 |

### 2.3 未完了・未実行の明細
- ゲーム: Qwen3-VL-4B の train_title/synthetic/natural_proxy/candidate（held-out 145 窓のみ実測。train 側が無いため閾値学習・F1 比較は held-out の自己判断ベース）、Qwen3-VL-8B/32B（T4 15GB 不一致・未実行）、
  詳細プロンプト（Stage 10.5 準拠）での VLM 評価（bf16 で 34s/窓＋出力切れのため簡潔プロンプトへ変更）、
  文脈（OCR/HUD）あり/なしアブレーション、候補 63 窓のラベル確定（2B は 0 件提案）。
- ユーモア: Qwen3-4B/8B/14B/32B・Sarashina-3B の eval 360 推論、compare 60、LLM 審判、生成例。
- 蒸留: VLM 教師・ユーモア教師からの蒸留、音響 pilot。
- 経緯: 17:24 JST に T4 取得も 17:56〜20:12 JST のホスト PC サスペンドでセッション失効（第 1 セッションの予測は未回収）。20:12 JST に再作成し残り時間で 2B を完走させた。

## 3. 必須成果物チェックリスト

| 必須 | 状態 | パス |
|---|---|---|
| FINAL_REPORT.md | あり | `FINAL_REPORT.md` |
| TEACHER_COMPARISON.csv | あり（33 行: 未実行 VLM/LLM 行 + 実測 CPU 行 + 参照行） | `TEACHER_COMPARISON.csv` |
| GAME_SEMANTIC_UNDERSTANDING_REPORT.md | あり | 同 |
| JAPANESE_HUMOR_TEACHER_REPORT.md | あり（未実行を明記、準備物と参照値） | 同 |
| DISTILLATION_REPORT.md | あり | 同 |
| CONVERSATION_EXAMPLES.md | あり（30 組、観測は実データ・発言は著者作と明記） | 同 |
| MODEL_COMPARISON.csv | あり（13 行） | 同 |
| ABLATION_RESULTS.csv | あり（36 行、未実行行も明記） | 同 |
| FAILURE_CASES.json | あり（10 件） | 同 |
| LICENSE_AUDIT.md | あり | 同 |
| ANDROID_INTEGRATION_HANDOFF.md | あり | 同 |
| CU_USAGE.md | あり | 同 |
| REPRODUCE.md | あり | 同 |
| RESEARCH_STATE.json | あり | 同 |
| SHA256SUMS.txt | あり（生成後に照合） | 同 |
| 小型モデル | あり（不採用記録として） | `models/student_image_linear_{fp32,int8}.npz`, `models/parity_vectors.tsv` |
| 評価コード | あり | `scripts/*`, `gpu/*` |
| fixture | あり | `fixtures/game_windows_v13.npz`, `data/humor_teacher_prompts_eval.jsonl` |
| 追加 | `PHASE0_REUSE_AUDIT.md`, `README.md`, `results/*`, `inputs/prior/*` | |

## 4. 予算・制約

- GPU 消費: 自 T4 セッション（17:24–17:56 失効、20:12–20:37 停止）で **約 1.3–1.5 CU**（残高 79.68 → 78.23 CU の差、他者 CPU 消費 ~0.1–0.2 CU を含む）。上限 30 CU・pilot 3 CU の両方を下回る。20:37:19 に自セッション停止確認済み。
- 有料 API: **0 回**。有料 API を使った教師ラベル・会話例は存在しない。
- `main`・製品コード・既存研究・他セッション: 未変更。詳細は `CU_USAGE.md`。

## 5. 次セッションへの推奨（この Stage の自動継続はしない）

1. GPU が空いたら `gpu/s13_game_teacher.py`（ゲーム 377 窓）と `gpu/s13_humor_teacher.py`（eval 360）を実行。
2. ゲームは Qwen3-VL が DINOv2 教師 .9269 を上回るか確認。上回る課題だけ蒸留。
3. ユーモアは判断（authored 一致・安全違反）と生成（ルーブリック代理）を分離して比較し、優位課題のみ蒸留。
4. unseen タイトル汎化（DINOv2 の unseen 0.689・合成 recall 0）を埋めるため、タイトル数・ジャンルを増やす。
