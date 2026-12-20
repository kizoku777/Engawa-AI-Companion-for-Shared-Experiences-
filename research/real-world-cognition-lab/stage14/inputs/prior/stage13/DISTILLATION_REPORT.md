# 選択的知識蒸留レポート（Stage 13 Phase 3/5）

## 0. 要約

| 課題 | 教師 | 教師の優位 | 蒸留実施 | 結果 |
|---|---|---|---|---|
| ゲーム画面の意味イベント検出（4 フレーム） | DINOv2-small 埋め込み変化＋LR 探針（**実測**） | **確認**: held-out AUROC 0.9269（CI 0.8816–0.9627）vs 既存最高 frame-diff 0.7429（+0.184） | **実施**（960B 線形、880 画素差分特徴） | **不採用**: student hard 0.7433 / soft 0.6515 / gated 0.6498。frame-diff と同等以下で、教師 .9269 に遠く届かない |
| ゲーム画面（VLM 教師 Qwen3-VL-2B、T4 実測） | 377 窓で実行 | **否定**: held-out AUROC 0.544 / P 0.769 / R 0.250 / F1 0.377 で、DINOv2 教師 .9269・frame-diff .7429 を大きく下回る | 未実施（優位なし） | — |
| ゲーム画面（VLM 教師 Qwen3-VL-4B/8B/32B） | 4B は held-out 145 窓で開始・期限までに未完了、8B/32B 未実行 | 未確認 | 未実施 | — |
| 日本語ユーモア判断 | 未実行（GPU ブロック） | 未確認 | 未実施 | — |
| 音響イベント（Phase 6） | 低優先・GPU ブロック | — | 未実施（CLAP 5s 同条件再蒸留は禁止） | — |

**結論**: 唯一教師優位が確認できた DINOv2-small 教師について局所蒸留を試みたが、小型学生モデルは教師の性能に届かず、
既存 frame-diff も上回れなかったため **不採用**。基準「未達または frame-diff に負けるモデルは不採用」に従う。
教師自体（22.1M パラメータ・約 88MB fp32）は端末の ≤10MB 予算に入らないため、現時点で製品に載せる蒸留成果はない。

## 1. DINOv2-small 教師（実測）

- モデル: `facebook/dinov2-small`（ViT-S/14、384 次元、22,056,576 パラメータ、Apache-2.0）。CPU で 377 窓×4 フレームを埋め込み化。
- 教師探針: `[mean(4 フレーム埋め込み), |e4-e3|]` 768 次元 → LogisticRegression（train_title 99 窓のみ、C=0.2、balanced）。
- held-out（test_title 117 + unseen_extra 28 = 145 窓）: AUROC 0.9269、precision 1.000、recall 0.538、F1 0.699（閾値は train_title で F1 最大）。
- 詳細と注意点（unseen 0.689、合成 recall 0.0 など）は `GAME_SEMANTIC_UNDERSTANDING_REPORT.md` §3。

## 2. 蒸留実験（E/F/G 系の比較）

学生特徴（すべて端末で安価に計算可能）:
- 4 フレーム（160×90 リサイズ）から 3 遷移の RGB 絶対差分マップを 24×12 にブロック平均 → 3×288 = 864 次元
- グローバル統計 16 次元（平均・std・p95、上部/下部/中央帯、HUD 帯−中央、エッジ量変化、輝度・彩度変化）→ 合計 880 次元。

学習データ: **train_title の意味ウィンドウ 99 窓のみ**（held-out は一切使わない）。教師の疑似ラベルを使用。

| 手法 | 内容 | held-out AUROC (95%CI) | P | R | F1 | 採用 |
|---|---|---:|---:|---:|---:|---|
| 教師（参照） | DINOv2-small + LR 探針 | 0.9269 [0.8816, 0.9627] | 1.000 | 0.538 | 0.699 | 教師（未配備） |
| **E: student hard** | 教師の hard 疑似ラベル（p≥.5）で LR（L2 C=0.05） | **0.7433** [0.6564, 0.8183] | 0.655 | 0.950 | 0.776 | 不採用 |
| F: student soft | 教師の soft 確率で L2 ロジスティック（L-BFGS、l2=2.0 を train AUROC で選択） | 0.6515 [0.5582, 0.7333] | 0.624 | 0.663 | 0.642 | 不採用 |
| F-local: 高確信のみ | 教師確信度 \|p−0.5\|>0.35 の窓のみ（train で両クラスが揃わず **施行不可**） | — | — | — | — | — |
| G: gated fusion | student logit + frame-diff z のロジスティックゲート（train_title ラベルで学習） | 0.6498 [0.5554, 0.7305] | 0.625 | 0.688 | 0.655 | 不採用 |
| 既存参照: frame-diff (A) | 4 フレーム目と 3 フレーム目の平均絶対差分 | 0.7429 [0.6594, 0.8195] | 0.664 | 0.913 | 0.768 | 既存ベースライン |
| 既存参照: LR8 4-frame | 8 既存特徴の LR | 0.6669 [0.5723, 0.7582] | 0.670 | 0.913 | 0.773 | 既存 |

- student hard は frame-diff と同じ性能帯（0.7433 vs 0.7429）で、教師の優位（+0.184）をまったく回収できていない。
- soft 蒸留が hard より悪いのは、99 窓という小標本で教師確率の連続値に合わせる勾配が不安定なため（l2 を 0.5〜32 で感度確認）。
- gated fusion は train_title 99 窓でゲートを学習した結果、frame-diff の寄与が負（係数 −0.176）になり性能を落とした。
- 合成 onset では全 student の recall が 0.0、natural_proxy AUROC 0.73〜0.88。教師同様、汎化の偏りが残る。

### 2.1 追加実験: 教師＋既存キュー（frame-diff 等）の gated fusion（`results/game_fusion_gate.json`）

- ゲート特徴: `[teacher logit, z(frame-diff), 任意で z(S8-CNN), z(ScreenChange), z(LR8)]`、train_title のみで学習。
  ゲート正則化 C と構成は **train_title の F1 最大** で選択（held-out を見て選ばない）。
- train F1 で選ばれたゲートは `teacher+LR8|C=0.5` で、held-out は **AUROC 0.9154 / P 1.000 / R 0.525 / F1 0.6885**（教師単体とほぼ同等）。
- 参考（post-hoc・選択外）: `teacher+frame_diff|C=1.0` は held-out AUROC 0.9225 / P 1.000 / R 0.650 / F1 0.7879 と F1 が改善するが、
  train F1 では選ばれない（.9466 < .9538）ため **採用根拠にはならない**（held-out での選択はリーク）。目標 P/R ≥ .80 にはなお未達。
- 教師の正則化 C 感度: C=0.05〜2.0 で held-out AUROC 0.9254〜0.9304、C=2.0 で F1 0.710（C=0.2 が主定義、AUROC 0.9269）。

## 3. モデル容量・量子化・パリティ

- 学生モデル（soft を代表として保存）: 880 次元線形＋バイアス、標準化統計付き。
  - FP32 NPZ: **10,246 バイト** / INT8（per-vector 対称量子化）: **7,939 バイト**（目標 ≤10MB を大きくクリア）。
  - 純粋な線形モデルなので純 Java 実装可能（特徴抽出はピクセル差分のブロック平均と 16 統計のみ）。
- パリティ: held-out 16 窓で FP32 と INT8 の確率最大絶対差 **0.001984**（< 0.01 目標を達成）。`models/parity_vectors.tsv`。
- ただし**精度が不採用基準に該当するため、このモデルは製品採用しない**（記録として保存）。

## 4. VLM 教師（4B/8B/32B）・日本語ユーモア教師の蒸留（未実施）

- Qwen3-VL-2B は実測の結果 DINOv2 教師・frame-diff を下回ったため、蒸留対象外（優位なし）。
- Qwen3-VL-4B は held-out 145 窓で実行を開始したが 5 時間期限までに未完了、8B/32B は未実行 → 優位確認不能 → 蒸留しない。
- 日本語ユーモア教師（Qwen3/Sarashina）は T4 取得が 17:24 と遅れ、20:12 の再作成後にゲーム教師を優先したため未実行 → 蒸留しない。
- 既存 Stage 12 小型モデル（決定木 1,945B / 線形 3,029B / MLP 7,465B）は参照として保持し、本 Stage では再学習しない。

## 5. 次に試すべきこと（GPU 取得後）

1. Qwen3-VL-2B/4B/8B のゲーム 377 窓推論 → 教師優位課題の特定（イベント種別・タイトル別）。
2. 優位が確認できた課題のみ、4 フレーム画素特徴＋小さな非線形（2 層 MLP/小型 CNN）や特徴蒸留を試す。
3. 日本語ユーモアは凍結 eval 360 で教師比較 → 判断タスクでルール/小型モデルを上回った場合のみ蒸留（製品は端末内判断＋必要時 DeepSeek）。
4. 蒸留モデルは必ず `parity_vectors.tsv` と容量 ≤10MB を満たすこと。

## 6. 成果物

- `results/game_distill_dino.json` / `.csv`
- `models/student_image_linear_fp32.npz`, `models/student_image_linear_int8.npz`, `models/parity_vectors.tsv`
- `scripts/run_game_distill_dino.py`
- `DISTILLATION_REPORT.md`（本書）, `ABLATION_RESULTS.csv`（`game_distillation` 行）
