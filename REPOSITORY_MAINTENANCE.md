# リポジトリ整理（2026-12-21 JST）

## 現在の正本
**2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

## 今後の開発運用
- Kiro は使用終了。旧19仕様書は [docs/archive/kiro/](docs/archive/kiro/) に内容を保持して移動。新しいKiro設定を追跡しない。
- T3 Code / OpenCode Go DeepSeek を自律実装に、Antigravity を主に視覚・UX検証に、Colab を必要なGPU研究に利用。Astraへの自動フォールバックなし。定期実行は前提とせず、自律台帳 [#31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) から目標・不足・未統合成果を監査して進める。
- 最新mainから独立worktree。レビューとCIを通したPRで統合。過去の実装をそっくり再マージしない。固有成果のある研究・未統合枝は残す。
- 最優先は [#26 実機受入](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) と未検証事項。合成結果を人間評価としない。

## 整理範囲
日英README、Androidガイド、現在地・技術・ロードマップ・索引・品質条件を最新基点に統一。従来の文書は Git 履歴から取得可能。研究・原画・モデル・評価・署名・リリース・タグ・実装は変更しない。
旧候補 #23/#25/#30 は後継 #29/#33、旧文書 #32 は本整理で置き換える。#3 の固有成果は判断保留。旧公開3件は以前削除方針が承認されたが、リリース管理権限がない場合は未実施のまま記録する。v0.5.1-preview は移行試験に必要なため保持。

[以前の整理記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/REPOSITORY_MAINTENANCE.md) · [旧ブランチ棚卸し](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/engawa/REPOSITORY_INDEX.md)
