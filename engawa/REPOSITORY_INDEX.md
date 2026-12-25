# リポジトリ索引

2026-12-21 JST · **製品の唯一の正本は [main](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main)**。古い Phase のブランチは研究・証跡参照用で、最新アプリとしてビルドしない。

## 2026-12-22 の関連ブランチ

- [掛け合いとゲーム実況](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/FINAL_REPORT.md) · [A4進捗](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/AUTO_PROGRESS.md)
- [PSD立ち絵と感情連携](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ANDROID_INTEGRATION_HANDOFF.md) · [合成評価](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ABLATION_AND_INDEPENDENT_EVAL_REPORT.md)
- [PR #36](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/36) は画面の時系列理解、作品別の記憶検索、個人情報保護の統合候補。上の2研究は別管理。

## まず見る場所

| 用途 | 場所 |
| --- | --- |
| アプリ本体 | [engawa/app/](app/) |
| 開発・導入 | [Android ガイド](README.md) |
| 今の状態・優先順位 | [開発状況](DEVELOPMENT_STATUS.md) / [ロードマップ](ENGAWA_ROADMAP.md) |
| 認知・機能の構成 | [技術](TECHNOLOGY.md) / [実行経路](ACTIVE_EXECUTION_PATHS.md) |
| 確認済み／未確認 | [画面理解受入](SCREEN_UNDERSTANDING_ACCEPTANCE.md) / [品質ゲート](../QUALITY_FREEZE.md) |
| 自律開発 | [Issue #31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) |
| 旧設計 | [旧Kiro仕様（固定履歴）](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/c361391dc7a5fe362fe5549c2dcb80ac5da42f39/docs/archive/kiro/) / [研究履歴](RESEARCH_HISTORY.md) / [旧全ブランチ棚卸し](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/engawa/REPOSITORY_INDEX.md) |

## 統合成果と研究（コード正本と混同しない）

| 領域 | 製品・参照先 |
| --- | --- |
| Phase18 正本メモリ/UX/P0 | [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29) → main。 [統合報告](CORE_PRODUCT_INTEGRATION_REPORT.md) |
| Phase19 画面・同意修復 | [#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33) → main。[Phase19 報告](PHASE19_INTEGRATION_REPORT.md) |
| 画面・動画・音響・ゲーム研究 | [research/real-world-cognition-lab](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/stage14-practical-mobile-screen/research/real-world-cognition-lab)（Stage14）、[Social/Web Stage2](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/social-web-understanding-stage2)、[Stage15](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/stage15-semantic-experience-understanding) |
| 記憶・人格研究 | [人格・共同記憶](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/personality-shared-memory-gpu-lab) |
| 描画・UX | [Stage4](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/character-visual-consistency-stage4) / [独立描画監査](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/character-experience-visual-qa) / [素材仕様](CHARACTER_PACK_SPEC.md) |
| 教師・GPU | [Glimmer/Nemotron](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/glimmer-nemotron-cognitive-distillation)（別研究、採用は未確認） |
| その他 | [全ブランチ](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/branches/all) / [研究成果一覧](../research/README.md) / [証跡](quality/) |

## Issue / PR の使い分け
- [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)：第一段階の実機受入。代理評価達成でも閉じない。
- [#31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31)：自律開発の台帳。
- [#5](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/5)：UX・生活学習管理。[#20](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/20)：PC連携・保留。[#18](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/18)：長期方針。
- 旧候補 [#23](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/23)・[#25](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/25) は #29、[#30](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/30) は #33 の前身。直接マージしない。固有の記録とコードは元ブランチに残す。旧 [#3](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/3) は未到達の固有差分があるため別途再評価。

## Releases / ブランチ運用
[v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview) は旧版移行CIの入力なので保持。0.6 の新規公開はなし。研究ブランチ、タグ、コミットを自動削除しない。統合済みブランチの削除も進行中 worktree と固有成果の確認後。
