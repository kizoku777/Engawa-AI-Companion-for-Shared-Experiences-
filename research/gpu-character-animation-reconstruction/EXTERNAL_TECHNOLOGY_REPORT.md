# EXTERNAL_TECHNOLOGY_REPORT — 外部アニメーション技術の公式調査

更新: 2026-12-21  
調査のみ。外部エンジンのバンドル・製品導入・コードコピーは行っていない。

## 1. 公式情報（確認済み）

| 技術 | 公式URL | ライセンス（確認） | 応用対象・所見 |
| --- | --- | --- | --- |
| Inochi2D | https://github.com/Inochi2D/inochi2d | **BSD-2-Clause**（GitHub API / LICENSE確認） | パーツ階層、メッシュ変形、パラメータ、描画順、クリッピング等のリグ方式を参考にできる。ランタイムのAndroid組み込みは別途検証・承認が必要 |
| Inochi Creator | https://github.com/Inochi2D/inochi-creator | **BSD-2-Clause**（LICENSE確認） | リグ制作ツール。制作パイプライン参考。製品同梱なし |
| Live2D Cubism | https://docs.live2d.com/ | プロプライエタリ（GitHub `Live2D/CubismNativeFramework` はNOASSERTION、独自契約） | 高品質な2Dリグ・表情・物理の参照。SDK/モデル利用条件は契約確認が必要。製品導入は別承認 |
| Rive Android | https://github.com/rive-app/rive-android | **MIT**（GitHub API確認） | ベクター/ステートマシン型アニメーションの参考。Riveエディタ/アセット制作は別条件。導入は別承認 |
| Spine | https://esotericsoftware.com/ | プロプライエタリ（Esoteric Softwareライセンス） | 2Dボーン/メッシュ/アニメーション混合の成熟例。Spineライセンス・実行時ライセンス確認が必要。導入は別承認 |
| Godot AnimationTree | https://docs.godotengine.org/ | Godot Engineは**MIT**（LICENSE確認） | 状態遷移・ブレンド・二次動作の設計参考。Android製品へ直接採用しない |

## 2. 応用対象の整理

- **パーツ階層・描画順・クリッピング**: Inochi2D/Cubism型のレイヤー構造を、既存 `CHARACTER_PACK_SPEC.md`（schema 1.0）の `drawOrder` / `ears` / `face` / `masks` へ拡張可能か検討。新規Javaコードは本ブランチでは未変更。
- **パラメータ制御・二次動作**: 呼吸・視線・瞬き・狐耳・髪の遅延はバネ/振り子モデルで実装可能。Stage4の `CharacterRigState`（制約付きスプリング）と重複しないよう、既存実装を再利用する方針。
- **状態遷移・割り込み・待機復帰**: 既存 `EmbodiedBody` / `EmotionDynamics` / `CharacterAnimationPhase14Adapter` の状態遷移を維持し、新規リグは描画アダプタとして接続する。
- **外部エンジン直接採用 vs 方式参考**: 本調査はすべて**方式参考**であり、外部エンジンの直接採用・コード移植・バイナリ同梱は未実施。製品導入は別途承認事項。

## 3. 結論

Inochi2D（BSD-2）はリグ方式の参考として最も導入検討しやすいが、既存 `itako` 512pxパックと53動作の互換性・Android軽量性・既存Stage4実装との重複回避を優先する。Live2D/Spineはプロプライエタリ条件の確認とオーナー承認が必要。Rive/Godotは状態遷移・アニメーション混合の設計参考に留める。
