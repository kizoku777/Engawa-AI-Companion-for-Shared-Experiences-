# 汎用画面構造理解レポート（Phase 2）

- 対象: スマートフォン画面（SNS・動画・ウェブ・ニュース・記事・技術文書・電子書籍）
- 実データ: 公開 Web 35 ページ（うちスクリーンショット取得成功 32、DOM 取得 35、OCR 32）
- 取得方法: Microsoft Edge ヘッドレス（412×915 CSS px、device scale 2、7s virtual time budget）で撮影、
  tesseract.js 5.1.1（WASM、CPU）で OCR。生画像・DOM HTML は ephemeral temp のみ、リポジトリには派生的な指標だけを保存。
- **注意**: ラベルは DOM 由来の弱ラベル（h1/title、article/main 本文、class/id に基づく nav/ad/comment コンテナ）であり、
  人間 GT ではない。DOM は Android 実機で常に得られるわけではないため「構造メタデータが利用可能な場合の上限参照」として扱う。

## 1. 比較方式（A〜F）

| 方式 | 内容 | 本 Stage での状態 |
|---|---|---|
| A Accessibility / DOM | 既存 Engawa `ScreenAccess`（AccessibilityService）または WebView/DOM 由来の構造テキスト | **参照上限**として DOM 弱ラベルを使用（実測値は「参照そのもの」= 1.0、Android 実機での Accessibility ノード評価は未実施） |
| B OCR のみ | 画面 OCR の全テキスト | **実測**（tesseract.js、4言語） |
| C OCR＋画面座標解析 | OCR 行の bbox・フォント高・y 位置・信頼度による見出し推定、chrome/ad/cookie 除去、重複除去 | **実測** |
| D OmniParser 等の GUI 解析 | アイコン検出＋キャプション | **未実施（GPU 未割当・モバイル非現実的）**。OSSマトリクスで参照のみ |
| E VLM | Qwen3-VL-2B（T4 fp16 簡潔 JSON プロンプト） | **一部実測**（§7）: web 見出し top-1 **0.594**（CPU OCR C 0.276 を上回る）、言語一致 1.000、広告/コメントフラグ 0。4B/8B/32B は未実行 |
| F 融合 | Accessibility＋OCR＋軽量モデル＋必要時 VLM | **未実施**（部品は実測。VLM は見出し同定に優位 → 必要時のみ VLM に投げる設計の根拠）。設計は `EXPERIENCE_COMPARISON.md` / `ANDROID_INTEGRATION_HANDOFF.md` |

## 2. 実測結果（B vs C、DOM 弱ラベル参照、OCR+DOM が揃う 29 ページ）

| 指標 | B: OCR のみ | C: OCR＋レイアウト | A: DOM 参照 |
|---|---:|---:|---:|
| 見出し top-1 命中率（h1/title と token F1 ≥ 0.5） | **0.000** | **0.276** | 1.000（参照） |
| 見出し token F1 平均 | 0.016 | 0.286 | 1.000 |
| 本文 token precision（OCR token のうち DOM 本文に含まれる割合） | 0.444 | 0.450 | 1.000 |
| 本文 token recall（DOM 全ページ本文のうち画面内 OCR でカバー） | 0.065 | 0.064 | 1.000 |
| 本文 token F1 | 0.074 | 0.074 | 1.000 |

**解釈（重要）**:
- スクリーンショットは **先頭ビューポートのみ**、DOM 本文は **ページ全体** のため、recall は「画面内でどれだけ読めたか」ではなく
  「1 画面がページ全体のどれだけを占めるか」を測っており、値が低いのは仕様である。precision は「OCR で読めた token のうち
  記事本文に属する割合」で、約 44%（残り 56% はナビ・言語切替・メニュー・フッターなどの chrome）だった。
- C の単純なキーワード/エッジ除去では precision は 0.444 → 0.450 とほとんど改善しなかった。
  Wikipedia モバイルの言語リンクやタブなど、キーワードに引っかからない chrome が多いため。
- 見出しは C のフォント高ランキングで 0 → 27.6% に改善したが、絶対値は低い。
  原因は (1) tesseract.js(WASM) の日本語・中国語 OCR 精度が低い（下記）、(2) 見出しが DOM h1 と完全一致しないページがある、の 2 点。
- **方式 A（DOM）はこの比較では圧倒的に有利**（本文・見出しが正確に取れる）。ただし Android 実機では WebView 以外の
  アプリで DOM は得られず、既存 `ScreenAccess` の Accessibility ノード（テキスト＋class/viewId）が同等の役割を果たす。
  Accessibility ノードでどこまで取れるかは **未計測**（実機/エミュレータは他セッションが占有、ログイン必要なアプリは対象外）。

## 3. 言語別 OCR 品質（tesseract.js、全 OCR 成功 32 ページ）

| 言語 | OCR ページ数 | 平均信頼度 | 平均行数 | 平均文字数 | ローカル C 本文 F1 |
|---|---:|---:|---:|---:|---:|
| en | 14 | 86.2 | 22.9 | 771 | 0.127 |
| ja | 9 | 84.3 | 21.9 | 573 | 0.073 |
| zh-hans | 5 | 77.9 | 20.0 | 427 | 0.011 |
| zh-hant | 4 | 77.5 | 21.5 | 514 | 0.005 |

- 中国語（簡体・繁体）は信頼度・本文一致ともに低く、tesseract.js の中国語モデルでは実用にならない。
- 既存 Engawa は ML Kit の日本語・中国語 OCR（`text-recognition-japanese` / `-chinese` 16.0.1）を既に依存に持つ。
  **製品では ML Kit OCR を維持**し、研究比較用の軽量 OCR として PaddleOCR PP-OCRv5 / RapidOCR を次段で評価すべき。

## 4. ページ内 chrome / ad / cookie / comment フラグ（ページ単位、DOM class 弱ラベル vs OCR キーワード）

| カテゴリ | DOM 弱ラベル陽性 | OCR キーワード陽性 | 一致 (TP) | precision / recall |
|---|---:|---:|---:|---|
| ad | 17 / 29 | 0 | 0 | 0.000 / 0.000 |
| cookie | 18 / 29 | 2 | 0 | 0.000 / 0.000 |
| comment | 14 / 29 | 2 | 0 | 0.000 / 0.000 |

- 先頭ビューポートの OCR には広告ラベルやコメント見出しがほとんど写らないため、ページ単位のキーワード検出は機能しない。
- DOM の class/id ベース弱ラベルも過剰検出（例: `cookie` を含む CSS クラス）を含むため、この表は「ビューポート OCR だけで
  ページ全体の chrome を判定するのは無理」という定性的結論以上の意味を持たない。

## 5. 限界と次の一手

1. **OCR エンジンが最大のボトルネック**。tesseract.js は日本語・中国語・混在レイアウトで実用水準にない。
   - CPU で動かせる代替: PaddleOCR（`onnxruntime` が Python 3.15 向けホイール未提供のためローカル導入不可）、
     または既存の Android ML Kit OCR（実機/エミュレータが必要）。
   - GPU が得られれば Qwen3-VL-2B/4B/8B で画像からの直接構造化を評価できる（`gpu/sweb_teacher_run.py`）。
2. **画面構造タスクのラベル不足**。DOM 弱ラベルは「DOM がある場合」に限られ、SNS アプリ画面の領域正解は合成 24 画面のみ。
3. **モバイル UI の実データ**（X/YouTube アプリ画面）はログインが必要なため対象外。実機を使う場合もユーザー同意済み画面のみ。

## 6. 成果物

- 数値: `results/web_structure_eval.json` / `.csv`、`results/tiny_layout_model.json`
- マニフェスト: `data/web_capture_manifest.json`
- コード: `scripts/collect_web_corpus.py`, `scripts/collect_dom_text.py`, `scripts/ocr_batch.js`, `scripts/analyze_web.py`, `scripts/train_tiny_layout.py`

## 7. 追記: VLM 教師 Qwen3-VL-2B の実測（T4 fp16、簡潔 JSON プロンプト、960px 長辺）

- 実行: 2026-12-20 20:49–21:00 JST、Colab T4 15GB、`gpu/sweb_teacher_run.py`（出力のみ保存、重みは保存せず）。
- Web 32 画面（DOM 弱ラベル参照、不正 JSON は失敗扱い）:
  - JSON valid 率 **0.9143**（32/35）
  - 見出し top-1 命中率（DOM h1/title と token F1 ≥ 0.5） **0.5938**（平均 F1 0.588）
    → 既存 CPU ベースライン **OCR のみ 0.000 / OCR+レイアウト 0.276 を大きく上回る**。VLM 教師は「見出し同定」では優位。
  - 言語一致率 **1.0**、要約＋key_facts の DOM 本文化グラウンディング代理 **0.5987**（要約 token のうち DOM 本文に含まれる割合）
  - 広告フラグ precision/recall 0.0/0.0（TP 0 / FN 17）、コメントフラグ 0.0/0.0（TP 0 / FN 14）→ **ページ内の広告・コメント領域同定は依然として未達**（OCR キーワードと同様に 0）。
  - prompt_injection_suspected 0%、uncertain 0%、abstain 0%（過信傾向）。app_or_site_type 内訳: encyclopedia 18 / news 6 / search_results 2 / ebook 2 / blog 1 / reddit_forum 1 / tech_docs 1 / other 1。
- 4B/8B/32B・OmniParser・PP-StructureV3 は未実行（時間・VRAM 制約）。
