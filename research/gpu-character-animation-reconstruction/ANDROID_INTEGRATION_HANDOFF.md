# ANDROID_INTEGRATION_HANDOFF — ハイブリッドキャラクター統合設計

更新: 2026-12-21  
実装: 本ブランチでは製品Java/Androidコードを変更していない。以下は次段階（GPU素材制作後）の接続設計。

## 1. 既存基盤（再利用・重複作成しない）

- キャラクターパック仕様: `engawa/CHARACTER_PACK_SPEC.md`（schema 1.0）、`CHARACTER_PACK_SCHEMA.json`、`feature/portable-character-animation` の `CharacterPackLoader` / `PortableCharacterController`。
- 既存パック: `itako`（512×512、27表情・54モーション、2狐耳、`mesh_webp`）、`aurora_pixel`（256×384、交換性検証用）。
- 実行経路: `AutonomyHost` / `MuseOverlay` / `EmbodiedBody` / `EmotionDynamics` / `CharacterAnimationPhase14Adapter` / `WebpMascot`。Stage4 `ANDROID_INTEGRATION_HANDOFF.md` の接地メッシュ・真の狐耳ピボット・スプリング・口パク保護を参考にする。
- 既定は `LEGACY`、実験機能はdebug限定opt-in、release fail-closed。既存53動作IDを削除・改名しない。

## 2. 提案するハイブリッド構成（方式E）

- **リアルタイム**: 待機の呼吸、瞬き、視線、狐耳・髪の二次動作、軽い首傾げ。新規独立パーツを既存パックの描画順・パラメータ層へ追加（新規Javaエンジンは作らない）。
- **事前生成**: 大笑い・驚き・落胆・真剣な考察・身を乗り出す等の複雑な身振り。透過WebP連番/スプライトシートまたは動画フレームをパック内データとして扱う。
- **接続**: `CharacterAnimationPhase14Adapter` から既存の動作ID・感情強度・余韻を受け取り、既存の身体反応スケジューラ/状態遷移で選択。API呼び出しは追加しない。
- **待機復帰**: 事前生成動作は「共通待機→予備動作→主動作→余韻→共通待機」の接続情報をマニフェストに持ち、非整合時のクロスフェードを禁止。未対応動作は `fallbacks.default` で既存モーション/表情へ安全にフォールバック。

## 3. キャラクターパック独立性（データ駆動）

- 既存 `manifest.json` に ID/version、画像素材、layer/drawOrder、関節座標（footAnchor/neckPivot/torsoMesh/ears/face）、可動範囲（limits）、表情パラメータ（expressions）、待機/個別動作（motions）、開始/終了姿勢、吹き出し位置（bubbleAnchor）、fallback、ライセンス、全ファイルSHA-256を定義する。
- 新規GPUパーツは既存仕様の上限（≤128ファイル、JSON≤256KiB、画像≤4MiB/ファイル・8..1024px、総≤16MiB、相対パスのみ、全ファイルSHA-256）に収める。1024px原本は配布用512/768/1024と分離し、原本は研究保存先に置く。
- キャラクター固有座標をJavaへ固定しない。別キャラクター（例: `aurora_pixel`）へのパック交換性を維持する。
- 旧素材・旧エンジンへ戻せるよう、新パックIDは別ディレクトリとし、既存 `itako` は上書きしない。

## 4. 配布素材候補（未制作・次段階）

- 透過PNG原本（1024px級）→配布用512/768/1024 WebP/PNG、WebP連番/Animated WebP/スプライトシート/独立パーツ再生を比較。
- 容量候補5/10/20/30MB、12/24/30/60fps、補間有無。`PERFORMANCE_REPORT.md` の指標でMotorola edge 40実機評価（未実施）を行う。
- パック候補の構成案は [CHARACTER_PACK_CANDIDATE.md](CHARACTER_PACK_CANDIDATE.md) を参照。

## 5. 現在のブロッカーと次の一手

- 本環境ではGPU/Colab未接続のため、独立パーツ・GPU基本原画・GPU生成動画は未制作。新パックへ入れる新規素材が存在しないため、製品パックの追加・有効化は行わない。
- 次回: Colabで `scripts/colab_gpu_pipeline.py` を実行→`CHARACTER_DESIGN_LOCK.md` と照合→目視評価・オーナー承認→主要パーツ/基本原画をパック候補へ追加→ローカルJVM/Android計装と実機評価→Antigravityへ美術品質確認を引き継ぐ。
