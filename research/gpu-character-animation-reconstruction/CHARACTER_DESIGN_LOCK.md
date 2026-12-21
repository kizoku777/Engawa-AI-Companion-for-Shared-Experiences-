# CHARACTER_DESIGN_LOCK — Engawa既存キャラクター固定仕様

更新: 2026-12-21
研究ブランチ: `research/gpu-character-animation-reconstruction`
モデル: 調査・CPU処理のみ。GPU生成は未実行（認証済みColab CLIでA100/L4割当を試行したがHTTP 503で未取得。後述参照）。

## 1. 基準原画（正本・変更禁止）

- パス: `engawa/app/src/main/assets/characters/itako/textures/idle.webp`
- 形式: 512×512 RGBA WebP（透過、既存の東北イタコ非公式二次創作パック）
- **SHA-256: `27a28d62830c237a4646fa19433df3ce76455de91f713b8126c0f2fbe4be8eaa`**
- 既存素材の上書き・削除・再生成は禁止。本ブランチでは原本を読み取り専用として扱い、コピー・ハッシュ・参照ボード化のみ行った。
- 関連する既存研究: `research/character-visual-consistency-stage4`（基準原画 `idle.webp`、実測ランドマーク、既存不具合S4-RES-01〜03）、`feature/portable-character-animation`（キャラクターパック仕様）、`research/character-experience-visual-qa`、`integration/phase18-character-experience`。これらを重複研究せず参照する。

## 2. 厳格に維持するデザイン項目（変更禁止）

- 顔立ち・輪郭・頭身・体格（既存のちびキャラ比率）。
- 瞳の形状・色（マゼンタ/ピンク系の虹彩、 dark ink outline、ハイライト）。
- 髪型・髪色（銀白〜淡いラベンダー、前髪、左右の横髪、長い後ろ髪、髪の流れ）。
- 狐耳の形状・位置（左右耳、耳内の淡色）。
- 服装・装飾・配色（白系着物、濃紺/黒の帯・襟、赤いリボンと飾り玉、赤い房・紐）。
- 線画・陰影・画風・既存キャラクターとしての印象。
- **新しいキャラクターをデザインしない**。既存原画を正本とする。湯呑みを外した待機原画等のGPU編集候補は、オーナー承認後にこの固定仕様へ照合するまで採用しない。

## 3. 計測リファレンス

- [REFERENCE_BOARD.png](REFERENCE_BOARD.png): 既存 `idle.webp` と既存表情サンプルを並べた参照ボード（CPU、原本無改変）。
- [COLOR_PALETTE.json](COLOR_PALETTE.json): `idle.webp` の alpha>128 画素から4bit量子化で抽出した実測ドミナント色（例: `#E8D8E8` 13.24%、`#E8E8E8` 11.48%、`#F8F8F8` 10.56%）と `rig.json` 宣言色。
- [CHARACTER_GEOMETRY.json](CHARACTER_GEOMETRY.json): 既存 `rig.json`（base 512×512、footAnchor (0.603516, 0.951172)、neckPivot (0.599609, 0.535156)、torso mesh、狐耳 bounds/pivot、顔アンカー、描画順、limits/springs）と `idle.webp` 実測 alpha bbox (`146..445, 56..487`, 299×431px, center (295.5, 271.5))。
- Stage 4既存監査の基準値（参考・再測定なし）: 足接地 (309, 487)、狐耳付け根 (242,134)/(354,132)、左目中心 (277.1,230.0)、右目中心 (341.7,227.6)、口中心 (319.1,257.2)。

## 4. 固定ルール（今後のGPU編集・パーツ化・動画生成時）

1. 入力は必ず本基準原画（同一SHA-256）またはオーナー承認済みの派生基本原画とし、元ファイルは不変。
2. 変更不要領域は元画像を保持するマスク合成を第一候補とし、フル生成は比較用に限定する。
3. 顔・瞳・狐耳・髪飾り・服装の一致を目視で最優先確認する。画像類似度は補助指標に留める。
4. 既存53動作のID・セマンティクス・`WebpMascot`/`LEGACY`フォールバックを維持する。
5. 実機・人間評価・オーナー承認前に大量展開しない。未承認素材を製品パックへ入れない。
6. 権利物は既存 `LICENSE.md` / リポジトリ `ASSET_LICENSE.md` に従う（東北イタコ/東北三姉妹の権利は株式会社SSS LLC、非公式・非商用・無料二次創作。公式素材不使用）。

## 5. 現在の制約（品質に関する誠実な注記）

2026-12-21 23:06〜23:45 JST、認証済みColab CLI（WSL Ubuntu `/home/sou/.local/bin/colab --auth adc`）で残高271.46 CU・他セッション0を確認したが、A100×2回・L4×7回のセッション割当はすべてHTTP 503（容量不足）で失敗し、NVIDIA GPUもローカルにないため、Qwen-Image-Edit-2511等による画像編集は**未実行**（CU 0.00、セッション未作成）。したがって本ファイルに新しいGPU基本原画候補は存在せず、`REFERENCE_BOARD.png` と `DESIGN_COMPARISON.png` は既存デザインの監査・比較ベースラインのみである。デザイン逸脱の評価は、GPU実行後に元原画監査と人間目視で行う。GPU実行用パイプラインは `scripts/gpu/` に準備済み（未実行）。

## 6. ?????????????2026-12-22???

`expert-pipeline/` ?See-through PSD?Anime2.5DRig 8????????Character Pack??????????????? `idle.webp` ????????????blink/happy/laugh_big/surprise/pout???????????????????????????????????????????????????????????????????????????????????????????????????? [expert-pipeline/EXPERT_PIPELINE_REPORT.md](expert-pipeline/EXPERT_PIPELINE_REPORT.md) ????????????????????main??????
