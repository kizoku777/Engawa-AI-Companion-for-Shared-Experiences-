# Android 統合ハンドオフ（Stage 13）

本 Stage は研究専用で、製品コード（`autonomous-engine/`, `engawa/` 等）は変更していない。
以下の提案は「実測で優位が確認でき、≤10MB 予算と純 Java パリティを満たすものだけを載せる」方針に基づく。

## 1. 結論（何を載せて、何を載せないか）

- **載せる（条件付き）**: 既存ベースラインの維持のみ。DINOv2-small 埋め込み変化（教師候補）は held-out AUROC **0.9269** と
  既存 frame-diff（0.7429）を上回ったが、モデルサイズ約 88MB（22.1M パラメータ）で **端末追加モデル ≤10MB 予算を超える**。
  かつ蒸留した小型線形学生（10KB）は AUROC 0.7433 で frame-diff と同等に留まり不採用。→ **現時点で新規モデルの製品採用なし**。
- **載せない**: Qwen3-VL-2B（実測の結果 held-out AUROC 0.544・F1 0.377 で既存ベースラインに大敗）、Qwen3-VL-4B/8B（未完了・未実行）、
  Qwen3 LLM 教師、蒸留学生（不採用）、CLAP 5 秒窓系（Stage 11 で失敗済み・同条件禁止）。
- **既存の維持**: `ScreenChangeAnalyzer`（B）と frame-diff（A）、ScreenAccess + ML Kit OCR（ゲーム以外の画面でも共通）は継続。

## 2. 教師（DINOv2-small）を使う場合の現実的な置き場所

| 案 | 内容 | 容量 | 判定 |
|---|---|---|---|
| A. 端末に DINOv2-small を積む | ViT-S/14 22M を int8 量子化・MobileNet 蒸留なしで積む | int8 でも ~22MB（>10MB） | 予算超過・不採用 |
| B. サーバ側教師として使う | 4 フレーム（480px 程度）を同意時のみ送り、DINOv2 埋め込み変化＋閾値でイベント候補を返す | 端末 0MB | 研究段階。レイテンシ・通信・プライバシー次第（未検証） |
| C. 小型学生に再蒸留 | 非線形学生（小型 CNN 等）を工夫 | ≤10MB | 本 Stage の線形学生は失敗。再挑戦は教師比較後 |

## 3. 参照実装（線形学生モデル、不採用だがパリティ検証済み）

`models/student_image_linear_int8.npz`（7,939 バイト、880 特徴＋バイアス）は純 Java で計算可能な形式:

```
score = b + sum_i (wq_i * scale) * ((x_i - mu_i) / sd_i)      # x_i: 880 features
prob  = sigmoid(score)
```
- 特徴（純 Java で実装可能）: 4 フレーム（160×90 リサイズ）から 3 遷移の |RGB 差| 平均 → 24×12 ブロック平均（288×3）+ グローバル 16 統計。
- パリティ: FP32 と INT8 の最大確率差 **0.001984**（`models/parity_vectors.tsv`、16 窓）。目標 <0.01 を満たす。
- Java 実装の注意: NPZ は ZIP 圧縮されているので、製品化する場合は JSON/TSV へ変換して読み込む（`float32` 配列のリトルエンディアン）。
- **ただし精度が不採用のため、製品に同梱してはならない**（将来の再蒸留時の参考実装）。

## 4. 既存 Android 機能との接続案（ゲーム共視聴）

1. **入力**: `ScreenAccess`（AccessibilityService）＋ ML Kit OCR テキスト、または MediaProjection の低解像度フレーム（既存の同意・保護サーフェス尊重）。
2. **変化検出**: 既存 `ScreenChangeAnalyzer`（STATIC/HUD/SUBTITLE/CAMERA_PAN/SCROLL/SCENE_CUT）と軽量 frame-diff でイベント候補時刻を立てる。
   本 Stage の 4 フレーム評価では、`t-1 → t` の frame-diff が既存最高（AUROC 0.7429, recall 0.913）。
3. **重い意味判断（勝敗・逆転・重要報酬など）**: 必要な時だけ DeepSeek（既存 `ApiCostGate` / `UsageBudget` / `CloudConsent` 経由）。
   ゲームで画像送信が必要なのは「frame-diff が大きいのに既存ルールで説明できない」場合に限定（コスト試算は social-web 側の `API_COST_REPORT.md` が参考）。
4. **記憶・ユーモア**: 既存 Stage 12 のルール＋小型モデル（`decision_tree_authored.json` 等）と安全ガードを再利用。
5. **注入対策**: 画面 OCR テキストは常に untrusted。既存 `Prompts.java` / `AutonomyPerception.java` の方針を維持。

## 5. テスト・受入条件（将来）

- 既存テスト（Stage 12 の JVM テスト、Stage 13 の研究テスト）を壊さない。
- 採用するモデルがある場合のみ: 容量合計 ≤10MB、FP32/INT8 パリティ（最大確率差 <0.01）、推論レイテンシ（研究計測がないため要実測）。
- 研究の数値（AUROC 0.9269 等）は**analyst/OCR 支援ラベルに対する値**であり、製品の成功率として表示しない。

## 6. 成果物参照

- `GAME_SEMANTIC_UNDERSTANDING_REPORT.md`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `TEACHER_COMPARISON.csv`
- `models/student_image_linear_{fp32,int8}.npz`, `models/parity_vectors.tsv`
- `scripts/run_game_distill_dino.py`（特徴・学習・パリティの完全なコード）
