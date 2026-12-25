# Engawa ロードマップ

**2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

## 並行開発（2026-12-22 更新）

- **掛け合い**　同じゲーム場面で、画面変化から最初の表示までの時間、ユーザーの割り込み後に残る台詞、同じ冗談の反復を比較する。
- **表情としぐさ**　既存の動きを維持し、発言と表情の矛盾や反応の重複を未使用の会話で検証する。端末上でPSD/ZIPの読み込み、従来表示への切替、吹き出しとの同期を確認する。
- **費用**　まずDeepSeekで実況時の画像入力、キャッシュ、出力、実請求を記録し、月60時間・500円の目標と照合する。費用が高い場合はQwenを同一場面で比較し、日本語の自然さと応答速度も評価する。モデル変更は未決定。

[掛け合いの実験記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/GAME_COMMENTARY_REPORT.md) · [PSD感情連携の評価](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ABLATION_AND_INDEPENDENT_EVAL_REPORT.md)

## 第一段階（P0）
- [x] Phase 15〜19 の製品統合と正本化、同意・削除・復旧・予算回帰。
- [x] YouTube/X/Web の固定代理評価各90%以上。
- [ ] 各分野の実機・評価者採点90%以上、棄権90%以上。要点抽出と失敗例を改善。
- [ ] 30/60/120分の実機連続利用、画面/再生音、描画、電池/発熱、停止・削除・再開。
- [ ] 月2時間/日×30日＝60時間、500円以内の実請求に基づく検証（有料APIは別承認）。
- [ ] 継続署名・旧版移行・権利・公開のオーナー判断。第一段階の完成と公開は別。

[受入 Issue #26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) · [実機チェック](REAL_DEVICE_CHECKLIST.md)

## 第一段階受入後
| 優先 | 作業 | 方針 |
| --- | --- | --- |
| P1 | API最適化 | 時系列圧縮・記憶検索・相談判定、キャッシュ、同等品質で削減。GPUは改善が期待できる課題のみ |
| P1 | 体験品質 | 人間評価でタイミング・自然さ・ユーモアを検証。素材交換性、縁側・吹き出し・オンボーディングを確認 |
| P1 | 生活/学習管理 | 人格・カスタム指示タブの生活管理と学習管理、利用者主導、静かなサポート（[#5](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/5)） |
| P2 | ゲーム・音響認識 | 実データと失敗要因に基づく選択的改善。教師優位なしの蒸留・重みは不採用 |
| 保留 | PC連携 | [#20](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/20)。音声出力の新規開発も当面対象外 |

開発は最新 main を基点の個別 worktree、重複排除、独立レビュー、CI緑、PR経由。公開・既定ONは別承認。[品質条件](../QUALITY_FREEZE.md)。過去の計画は [整理前](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/engawa/ENGAWA_ROADMAP.md)。
