# REAL_JP_VIRTUAL_EVAL_REPORT — Student S-Hybrid の日本語仮想空間・実画面 OOD 公正評価

- **実施日:** 2026-12-26（JST）
- **作業ブランチ:** `research/sensenova-real-jp-virtual-eval`（`research/sensenova-decision-distillation` `3471edf1578bc203fe7c7b27f66cbdd9d1bb19a7` から独立 worktree で分岐）
- **実行環境・制約遵守:** ローカル 12 コア CPU（PyTorch 2.16.0+cpu）＋ローカル Headless Microsoft Edge（CDP）。**有料 API 0 回（\$0）・Colab CU 消費 0.00 CU・製品コード（`engawa/**`）および `main` 無変更**。
- **データ区分（厳格分離）:**
  1. **日本語 HTML/CSS 仮想画面（600 枚）:** Headless Microsoft Edge（CDP）で実際の日本語フォント（Meiryo / Yu Gothic / BIZ UDPGothic / BIZ UDPMincho）、ダーク/ライトテーマ、可変レイアウト、半透明通知トースト、低光量/グレア/モーションブラーを含めてレンダリング（10 カテゴリ × 20 ソース × 3 フレーム、ソース単位分割 `train=360 / val=90 / test=150`、リーク 0）。
  2. **実日本語 Wikipedia OOD セット（15 ページ → 75 評価フレーム）:** `origin/research/social-web-understanding-stage2` に帰属付きで保存済みの **実キャプチャ CC BY-SA 4.0 日本語 Wikipedia スクリーンショット 15 枚**（`s0064_web_ja.jpg`〜`s0078_web_ja.jpg`）から、初回閲覧（陽性 15）・静止（陰性 15）・実ピクセル垂直スクロール（陰性 15）と文脈フレーム（30）を構成。**学習には一切使用しない完全未知 OOD テスト**。
  3. **Android 実機（Motorola edge 40）:** 未接続のため **未検証**（本レポートの遅延・容量はローカル CPU 実測値）。

---

## 0. エグゼクティブ・サマリー（最重要結論）

### 結論：**「合成学習した S-Hybrid で現行純 Java フィルタ（`VisionEscalationFilter`）を置き換えるのは No-Go」**

今回の公正な 5 系統比較・交差ドメイン検証・実日本語 Wikipedia OOD 検証により、以下の **3 つの決定的事実** が実証された。

1. **旧レポートの英語テンプレ学習済み `S-Hybrid` は、日本語画面で完全に崩壊する（Exp 0）**
   - 英語 PIL テンプレ同士では `AUROC 0.9978 / F1 0.9677 / scene 1.000 / IoU 0.9523` と高得点を再現したが、日本語仮想画面へゼロショット適用すると **`F1 0.5577`（-41.0pt）・`scene 0.7067`・`bbox IoU 0.2558`（現行純 Java 0.2969 未満）** へ崩壊。実日本語 Wikipedia OOD では **`pos_fresh_recall 0.0%（0/15）`・`pos_scene_web_acc 0.0%（0/15）`** と全滅した。
2. **リアルな日本語 HTML/CSS 仮想画面で再学習しても、合成データのみの `S-Hybrid` は実日本語 Wikipedia OOD で崩壊する（Exp 4）**
   - 仮想テスト内（in-domain）では `S-Hybrid` が `AUROC 0.9995 / F1 0.9865 / FPR 0.0% / scene 1.000 / IoU 0.8278` に見える一方、**完全未知の実日本語 Wikipedia 15 ページでは `pos_fresh_recall 0.0%（0/15）`・`pos_scene_web_acc 13.3%（2/15）` に崩壊**した。
   - 対照的に、**現行 `main` の純 Java フィルタ（`VisionEscalationFilter`, 0 MB）は実日本語 Wikipedia で `pos_fresh_recall 100.0%（15/15）`・`neg_static_abstain 100.0%（15/15）` を維持**し、ドメインシフトに極めて強いことが確認された。
3. **「画像 CNN が効く領域」と「数値特徴・純 Java が効く領域」の分離が明確になった（Exp 2 vs Exp 3 vs Exp 4）**
   - 仮想テスト内では **画像 CNN なしの `NumericOnly`（13 特徴のみ・約 0.035MB・0.25ms）が `S-Hybrid` と同等の `speak F1 0.9865〜0.9868 / scene 0.9933〜1.000`** に到達し、実 Wikipedia OOD でも `S-Hybrid` より壊れにくかった（HGB: `pos_rec 33.3% / scene_web 100.0%`）。
   - 一方で **実 Wikipedia の画面分類（`pos_scene_web_acc`）は画像のみの `S-Img` が 100.0%（15/15）** だったのに対し、13 数値特徴を結合した `S-Hybrid` は **13.3%（2/15）へ悪化**した。合成データで校正された数値特徴（OCR 文字数や輝度統計など）を `scene` ヘッドに混ぜると、実画面の統計ズレでかえって分類が壊れる。
   - **画像 CNN が純 Java・数値特徴に明確に勝つのは「意味的 `scene_type` 分類」と「`focus_bbox`（IoU 0.8116〜0.8278 vs 純 Java 0.2969）」の 2 点**であり、発話ゲートの土台（静止・スクロール・黒画面の除外）は **決定論的な純 Java `VisionEscalationFilter` を維持するのが安全**である。

---

## 1. 全系統の定量比較

### 1.1 日本語仮想画面テスト（Headless Edge CDP 描画、`test n=150`、全学習モデル同一ラベル・同一分割）

※ 全学習モデルで非対称な `--filter-pan` トリックを排除し、同一の正解ラベルと val 校正しきい値で公正比較した。

| 系統 | モデル規模 / 速度（CPU P50） | speak AUROC | speak F1 | FPR（低いほど良） | scene Acc | bbox IoU | IoU@0.5 | pan_scroll 棄権 | Text-First 時 VLM 率 | 月額試算（60h, 0%/80%cache） |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Baseline: 現行 `main` 純 Java** | 0 MB / <1ms | 0.6000† | 60.0% | 40.0% | 30.0% | 0.2969 | 20.0% | 66.7% | 50.0% | ¥1,059 / ¥430 |
| *（参考）EN 学習 `S-Hybrid` → EN test* | 273,358 params (1.093MB FP32) | 0.9978 | 96.8% | 6.7% | 100.0% | 0.9523 | 100.0% | 66.7% | 30.0% | ¥635 / ¥258 |
| **Exp 0: EN 学習 `S-Hybrid` → JP ゼロショット** | 同上 | **0.8338** | **55.8%** | 0.0% | **70.7%** | **0.2558** | **17.3%** | 100.0% | 16.7% | ¥353 / ¥143 |
| **Exp 2: `NumericOnly`（HGB, 13 特徴のみ）** | <0.2 MB / <1ms | 0.9996 | 98.7% | 0.0% | 100.0% | 0.2934 | 20.0% | 100.0% | 30.0% | ¥635 / ¥258 |
| **Exp 2b: `NumericOnly`（MLP 3-head）** | 8,838 (0.035MB) / 0.25ms | 0.9996 | 98.7% | 2.7% | 99.3% | 0.7944 | 81.3% | 86.7% | 30.0% | ¥635 / ¥258 |
| **Exp 3: `S-Img`（CompactMobileNetV4 画像のみ）** | 266,196 (1.065MB) / 9.76ms | 0.9993 | 98.7% | 0.0% | 100.0% | 0.8116 | 80.0% | 100.0% | 30.0% | ¥635 / ¥258 |
| **Exp 4: `S-Hybrid`（画像 + 13 特徴）** | 273,358 (1.093MB) / 10.12ms | 0.9995 | 98.7% | 0.0% | 100.0% | **0.8278** | **94.7%** | 100.0% | 30.0% | ¥635 / ¥258 |
| **Exp 4b: `S-Hybrid` + 2 フレーム確認ルール** | 同上 | 0.9979 | 94.4% | 0.0% | 100.0% | 0.8278 | 94.7% | 100.0% | 30.0% | ¥635 / ¥258 |

† 純 Java ベースラインは二値フィルタのため AUROC は参考値、scene は常に `unknown`。月額試算は 10 秒間隔（21,600 観察/月）・165 円/USD・DeepSeek flash ピーク単価のシミュレーション値（実請求ではない）。

**ローカル CPU ランタイム実測（`runtime_info`）:**
- `NumericOnly_MLP`: 8,838 params / FP32 0.035 MB（推定 INT8 0.009 MB） / P50 **0.25 ms** / P95 **0.57 ms**
- `S-Img`: 266,196 params / FP32 1.065 MB（推定 INT8 0.266 MB） / P50 **9.76 ms** / P95 **17.86 ms**
- `S-Hybrid`: 273,358 params / FP32 1.093 MB（推定 INT8 0.273 MB） / P50 **10.12 ms** / P95 **14.32 ms**

---

### 1.2 実日本語 Wikipedia OOD テスト（完全未知の実キャプチャ 15 ページ・CC BY-SA 4.0）

**ここが今回の最重要結果。** 仮想画面テストで 98〜100% に見えたモデルが、実画面に直面した瞬間の挙動差を示す。

| 系統 | 初回閲覧 再現率（高いほど良） | `web_article` 正解率 | 静止 棄権率 | 実スクロール 棄権率 | `scene` 予測内訳（15 ページ） |
|---|---:|---:|---:|---:|---|
| **Baseline: 現行 `main` 純 Java（0 MB）** | **100.0% (15/15)** | 0.0% (分類なし) | **100.0% (15/15)** | 40.0% (6/15) | `unknown`: 15 |
| **Exp 0: EN 学習 `S-Hybrid`（ゼロショット）** | **0.0% (0/15)** | **0.0% (0/15)** | 46.7% (7/15) | 100.0% (15/15) | `unknown`: 15 |
| **Exp 2: `NumericOnly` HGB（13 特徴のみ）** | 33.3% (5/15) | **100.0% (15/15)** | 66.7% (10/15) | 100.0% (15/15) | `web_article`: 15 |
| **Exp 2b: `NumericOnly` MLP** | 0.0% (0/15) | 53.3% (8/15) | 0.0% (0/15) | 86.7% (13/15) | `web_article`: 8, `unknown`: 7 |
| **Exp 3: `S-Img`（JP 仮想再学習・画像のみ）** | 6.7% (1/15) | **100.0% (15/15)** | **93.3% (14/15)** | 86.7% (13/15) | **`web_article`: 15** |
| **Exp 4: `S-Hybrid`（JP 仮想再学習・画像+13特徴）** | **0.0% (0/15)** | **13.3% (2/15)** | 80.0% (12/15) | 93.3% (14/15) | `web_article`: 2, `unknown`: 13 |

---

## 2. 失敗分析とアーキテクチャへの示唆

1. **なぜ仮想画面では 98.7% なのに実 Wikipedia で `speak` が 0% になったか？**
   - 合成/仮想データでは、陽性（`web_article`）と陰性（`pan_scroll` / `static_idle` / `blurry`）の間に生成上の統計パターン（輝度・高周波エッジ密度・OCR 文字数分布）が残る。ニューラルネットはそれを過学習し、実 Wikipedia の高密度な日本語テキスト画面を「分布外の低スコア」と判定して棄権してしまった。
   - 一方、現行 `main` の純 Java フィルタ（`VisionEscalationFilter`）は物理量（初回フレーム通過、完全一致静止 100% 除外、動き補償残差によるスクロール除外）に基づくため、**未知の実画面でも初回再現率 100%・静止除外 100% を一切落とさない**。
2. **なぜ `S-Hybrid` は `S-Img` より実 Wikipedia の `scene` 分類が悪化したか？（100% → 13.3%）**
   - `S-Img`（画像のみ）は実 Wikipedia の視覚レイアウト（白背景・ヘッダ・本文カラム・日本語見出し）を捉えて **15/15（100%）で `web_article` と正しく分類**した。
   - `S-Hybrid` は同じ CNN に 13 数値特徴（仮想データで標準化した `luma` / `high_freq_energy` / `ocr_chars_norm`）を直接結合したため、実 Wikipedia の統計差に引きずられて 13/15 を `unknown` へ誤分類した。
3. **2 フレーム確認ルール（Exp 4b）のトレードオフ**
   - `web_article` の frame 0 を 1 サイクル保留するとスクロール誤発火は 0% になるが、新規記事の初回応答も 1 サイクル遅れ、テスト全体の F1 は `0.9865 → 0.9437`（Recall `0.9733 → 0.8933`）へ下がる。

---

## 3. 推奨される次の一手（Colab GPU を無駄撃ちしないための判断）

- **やってはいけないこと（CU の浪費）:**
  - 合成/仮想画面のまま Colab GPU で `SenseNova-Decision-4B` や `MobileNetV4-medium` を再蒸留すること（今回の通り、合成データ上だけ 99% になり実画面 OOD で崩壊する）。
- **推奨する現実的な勝ち筋（役割分離＋実データ学習）:**
  1. **発話ゲート（静止・スクロール・黒画面・クールダウン）は現行純 Java `VisionEscalationFilter`（0 MB）を正本として維持**し、実スクロール棄権率（現在 40%）のみ純 Java の動き補償しきい値調整で引き上げる。
  2. **モデル（画像 CNN）は「`scene_type` 分類（Text-First 判定用）」と「`focus_bbox`（重要 ROI 切り出し用）」に役割を限定し、`scene`/`bbox` ヘッドには合成統計に弱い数値特徴を混ぜない（`S-Img` 寄り設計）**。
  3. **Colab GPU を使うタイミング:** 実際の日本語 YouTube・X・Web・スマホゲームのキャプチャ（各 30〜50 セッション以上、ライセンス・プライバシー確認済）を集めた段階で初めて Colab GPU を使い、`SenseNova-Decision-4B` 教師ソフトラベルから軽量画像モデル（`MobileNetV4` 等）を蒸留・TFLite INT8 化する。

---

## 4. 成果物一覧（`research/sensenova-real-jp-virtual-eval/`）

- `REAL_JP_VIRTUAL_EVAL_REPORT.md` — 本評価レポート
- `scripts/render_jp_edge.mjs` — Headless Microsoft Edge（CDP）バッチレンダラ
- `scripts/build_jp_virtual_dataset.py` — 日本語仮想画面 600 枚＋実 Wikipedia OOD 生成スクリプト
- `scripts/eval_jp_virtual.py` — 公正 5 系統学習・アブレーション・OOD 評価スクリプト
- `tests/test_jp_virtual_dataset.py` — リーク・特徴量・分割検証ユニットテスト（5/5 PASS）
- `data/jp_virtual_contact_sheet.jpg` — 日本語仮想画面 10 カテゴリ代表コンタクトシート
- `data/jp_virtual_manifest.jsonl`, `data/real_wiki_ja_ood_manifest.jsonl`, `data/dataset_summary.json`
- `results/comparison_summary.json`, `results/comparison_summary.csv`, `results/FAILURE_CASES.json`
- `PROGRESS.md` — 実行ログ
