# CHARACTER_PACK_CANDIDATE — 次段階パック構成案（実パック未制作）

更新: 2026-12-21  
注意: GPU生成素材が未制作のため、本ファイルは**候補設計**であり、新規パックの実体・有効化・製品組み込みではない。既存 `itako`/`aurora_pixel` は無変更。

## 1. 既存仕様との互換性

- 準拠: `engawa/CHARACTER_PACK_SPEC.md` schema 1.0、`CHARACTER_PACK_SCHEMA.json`、`CharacterPackLoader`。
- 既存53動作ID・`fallbacks.default`・`expressions` エイリアスを維持し、未対応は既存モーション/`LEGACY`へフォールバック。
- 新パックは別ディレクトリ（例: `characters/itako_gpu_hybrid/`）とし、既存パックを上書きしない。オーナー承認・検証完了まで製品アセットへ追加しない。
- パック制約: ≤128ファイル、JSON≤256KiB、画像≤4MiB/ファイル・8..1024px、総≤16MiB、相対パスのみ、全ファイルSHA-256を `manifest.files` に記録。

## 2. 予定構成（GPU素材制作後）

```
characters/itako_gpu_hybrid/
  manifest.json          # id/version/license/texture一覧/fallback/files SHA-256
  rig.json               # 1024基準の関節・メッシュ・耳・顔・drawOrder・limits・springs
  expressions.json       # 既存27表情互換 + 新規表情
  motions.json           # 既存53動作互換 + 新規hybrid動作
  LICENSE.md             # 既存権利条件・制作元・利用条件
  textures/
    base/                # 既存基準原画（参照）と承認済み基本原画
    parts/               # 透過PNGパーツ原本（顔・瞳・まぶた・眉・口・髪・狐耳・身体）
    expressions/         # 配布用512/768/1024 WebP/PNG
    motions/             # 事前生成動作フレーム/スプライト（必要時）
```

## 3. 候補素材（未制作）

- 基準原画候補: 正面ニュートラル、湯呑みなし待機、左傾き、右傾き、身を乗り出す、引く（1024px以上、原本は研究保存先）。
- パーツ原本: 顔基礎、白目、左右瞳、上/下まぶた、まつげ、眉、口、頬、涙、前髪、左右横髪、後ろ髪、狐耳、髪飾り、首、胴体、肩、上腕、前腕、手、服可動部、湯呑み、本。
- ハイブリッド動作: 待機/瞬き/視線/呼吸/軽い首傾げはリアルタイム、複雑な身振り・感情は事前生成。開始/終了姿勢・余韻・ループ情報を `motions.json` に記録。
- 配布比較: 512/768/1024px、PNG/WebP連番/Animated WebP/スプライトシート/独立パーツ、5/10/20/30MB、12/24/30/60fps。

## 4. 現在の状態

- [ ] 基本原画オーナー承認
- [ ] 独立パーツ透過原本
- [ ] パック候補の実ファイル・SHA-256・ローダー検証
- [ ] 既存53動作フォールバックのJVM/Androidテスト
- [ ] 実機性能・画質・人間評価

GPU/Colab接続後に `scripts/colab_gpu_pipeline.py` と `CHARACTER_DESIGN_LOCK.md` に従って制作する。
