# PROGRESS — GPU Character & Animation Reconstruction

更新: 2026-12-21 23:45 JST
ブランチ: `research/gpu-character-animation-reconstruction`

## GPU実行再開の結果（2026-12-21 23:06〜23:45 JST）

- [x] 認証済みColab CLI（WSL Ubuntu `/home/sou/.local/bin/colab --auth adc`）でライブ確認
  - 残高 **271.46 CU** / Usage rate 0.00/hr / Active assignments 0 / 稼働中セッション 0
- [x] 独自GPUセッション `engawa-itako-gpu` の取得を有界試行
  - A100 2回・L4 7回 → **すべて HTTP 503（capacity unavailable）**、セッション未作成
  - 23:45 JST 再確認: 残高271.46・消費0.00 CU・アクティブ0・停止対象なし
- [x] 指示に従い状態保存して停止（CPU代替生成・大規模CPU研究は未実施、T4/有料API/外部GPU/蒸留LoRAは未使用）
- [x] GPU実行用パイプライン一式を `scripts/gpu/` に準備（`README.md` に実行順・未検証リスク・モデルrevision確認を明記）
  - Qwen-Image-Edit-2511（Apache-2.0、Q4_K_M GGUF transformer + base text encoder/VAE）
  - SAM2.1 hiera-large（Apache-2.0）パーツ候補生成 → ローカル補正/排他分割/再合成検査/hidden fill
  - Wan2.2-TI2V-5B Diffusers（Apache-2.0）I2V 5 pilot → マット/アニメWebP/既存版比較MP4/圧縮QA

## 以前に完了（CPUベースライン・既存研究）
- [x] 基準原画 `itako/textures/idle.webp` のSHA-256固定（`27a28d62830c237a4646fa19433df3ce76455de91f713b8126c0f2fbe4be8eaa`）
- [x] CHARACTER_DESIGN_LOCK / REFERENCE_BOARD / COLOR_PALETTE / CHARACTER_GEOMETRY 作成
- [x] 既存素材のCPUベースライン比較ボード・動画5本を生成（GPU生成ではない旨を明記）
- [x] 候補モデル・外部技術・ライセンスの公式情報調査（今回Qwen/SAM2/WanのHF APIでライセンス・ファイルサイズ・revisionを再確認）
- [x] Android統合ハンドオフ、パフォーマンス/失敗事例/CU使用/再現手順、Antigravity美術QA引き継ぎ資料

## 未完了（GPU割当HTTP 503ブロッカー・実GPU未実行）
- [ ] Qwen-Image-Edit-2511による基本原画6種のGPU編集・目視比較
- [ ] SAM2.1独立パーツ・Inpainting・透過原本・再合成検査
- [ ] Wan2.2-TI2V-5B I2V 5 pilot・時間方向整合性検査
- [ ] 透過動画/Android向け素材/既存Engawa比較MP4の実体制作
- [ ] Motorola edge 40実機・人間評価・オーナー承認

## 次回再開時
`CU_USAGE.md` と `scripts/gpu/README.md` の手順で、残高・セッション再確認 → A100/L4を有界取得 → pilot 3CU以内で速度/VRAM実測 → 本生成 → 目視/自動検査 → 実使用CU記録と停止確認 → manifest更新。
