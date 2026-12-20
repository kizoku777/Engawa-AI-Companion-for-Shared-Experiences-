# ライセンス・権利監査 (`LICENSE_AUDIT.md`)

## 1. キャラクター素材の権利および利用条件
- **対象キャラクター**: 東北イタコ © 株式会社 SSS LLC
- **利用区分**: 非公式・非商用・無料の研究開発資料。リポジトリの `ASSET_LICENSE.md` および `RIGHTS_AND_DISTRIBUTION.md` の利用条件を完全に維持。
- **素材改変の扱い**:
  - 既存の `engawa/app/src/main/assets/` 配下 164 ファイルは **1 バイトも上書き・破壊的変更していない**。
  - 透過エッジの白縁軽減（アルファ・デフリンジ）および耳・胴体のパーツ分割は、すべて実行時のオンメモリオフスクリーンキャンバス上で非破壊に生成している。
  - 別キャラクターへの置換、新規有料素材の購入・混入は **0 件**。

## 2. 公開用素材と内部研究用素材の区分
- **内部研究用（非公開・ローカル確認用）**: `ASSET_CONTACT_SHEETS/`（原画拡大・欠陥確認図）、`WORST_FRAMES/`、`HUMAN_AB_EVALUATION.html`（評価者向けブラインド評価ページ）、`.cache/`（中間連番フレーム、`.gitignore` 除外済み）。
- **比較・広報デモ候補（利用条件順守・クレジット表記必須）**: `DEMOS/stage4_quality_showcase_40s.mp4`, `DEMOS/stage4_quality_showcase_40s.gif`, `DEMOS/*_before_after_*.mp4/gif`, `DEMOS/worst_frames_before_after.png`。公開時は「東北イタコ © 株式会社 SSS LLC（非公式・非商用研究デモ）／デスクトップ研究レンダラーによる比較映像であり Android 実機録画ではない」旨を必ず併記すること。

## 3. 使用ツール・OSS ライセンス確認
- Python 3.15 (PSF), NumPy (BSD-3), SciPy (BSD-3), Pillow (HPND), OpenCV `cv2` (Apache-2.0 — 評価・MP4書き出し専用、Android非同梱)
- Node.js (MIT), Microsoft Edge (評価ブラウザとして外部実行のみ), OpenJDK 17 (GPLv2+CE — 開発/ベンチ実行のみ)
- ランタイム実装 (`IMPROVED_RENDERER/engine_stage4.js`, `Stage4AndroidPerfBench.java`): 外部依存ライブラリ **0 件**、商用プロプライエタリ SDK（Live2D 等）混入 **0 件**。
- 有料 API 呼び出し **0 回** / Colab GPU 使用 **0 回** / 個人データ使用 **0 件**。
