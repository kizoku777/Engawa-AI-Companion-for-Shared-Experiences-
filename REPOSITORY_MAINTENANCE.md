# Repository maintenance — 2026-12-20

日本語：[README](README.md) / [開発状況](engawa/DEVELOPMENT_STATUS.md) / [研究・ブランチ一覧](engawa/REPOSITORY_INDEX.md)

## 統合と検証

- 旧 main: `4a61653882805e7526fa840fd94554c04d16cf7c`
- Phase 15 製品基点: `a30a2b817def9eb6842e1ba6017395c5aeff7b8b`
- 履歴を保持した統合コミット: [`a81a3cb3eed27a9b7c9175c8999e254aa28edeb8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a81a3cb3eed27a9b7c9175c8999e254aa28edeb8)。両方を親として持つ。main は force push せず更新した。
- Phase15 基点と統合コミットの比較は12ファイルのみ（文書、既存研究ノート、動画引継ぎ）。アプリ本体・ビルド・CI設定の差分0。旧mainの研究ノート・動画引継ぎのblobを保持。
- [統合時の差分](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/compare/a30a2b817def9eb6842e1ba6017395c5aeff7b8b...a81a3cb3eed27a9b7c9175c8999e254aa28edeb8)。
- [新 main の APK CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50588679530) は3/4ジョブ成功。debug/JVM/lint と移行は成功。継続署名ジョブは成功扱いだが鍵未登録で署名APK生成なし。Android端末回帰は59成功/5失敗/10スキップ。基点の645 JVM等と新CIを区別する。失敗詳細は [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21)。
- 研究ブランチ・評価タグは変更/削除しない。新モデルやアニメーションの製品採用は別タスク。

## PR の整理

旧PRの head SHA が新mainの祖先であることを各比較で確認した13件（#2, #6–#15, #17, #19）を、重複マージせずクローズ。PR説明に整理理由を追記し、ブランチとコミットを保全した。

[#3](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/3) は固有コミットが2件あり、未到達差分に旧 `muse-plus/` の表現テスト等が含まれる。未統合・再評価候補として開いたまま保持。一般的なブランチ削除ではなく、固有成果の棚卸しを優先する。

## Releases

公開一覧で v0.3.1-preview / v0.4.0-preview / v0.5.0-preview / v0.5.1-preview の4件を確認。旧3件の公開Release削除、v0.5.1-preview保持をオーナーが選択。タグ・コミットは削除しない。

v0.5.1-preview は署名/移行互換性CIの入力でもある。公開旧APKはPhase15の安全性修正を含まない。新しい0.6の公開はこの更新では実施しない。

削除はリリース管理権限を持つセッションが必要で、ブラウザの追加ログインが完了しなかったため今回は削除未実施。実行結果が確認されるまでは旧3件を削除済みと扱わない。
