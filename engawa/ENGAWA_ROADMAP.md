# Engawa ロードマップ

**2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)、main 最新 `0c02739`）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。**現在の統合候補は Draft PR [#36](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/36)（CI run `50759799424` 成功、main 未マージ・オーナー承認待ち）**。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。詳細は [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md)・[FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md)。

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
