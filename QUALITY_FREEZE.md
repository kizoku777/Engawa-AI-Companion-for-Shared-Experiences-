# 品質修復フェーズ / Release freeze (2026-12-20)

## 現在の最優先事項

**Issue #21 の Android 15 回帰5件を修正し、全回帰を再び成功させる。**

現行 main の製品基点は Phase15。CI [50588679530](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50588679530) は Android 15 59成功・5失敗・10スキップ。公開0.6.0-previewは未承認・未公開。

### 凍結範囲

- 新機能追加、UI/UX改善、アニメーション導入、記憶の機能拡張・schema v6、新モデル統合、フラグ解禁を停止する。
- Phase16、キャラクター体験等の未統合ブランチは保存し、品質修復終了まで製品への取り込み・新規実装を停止。研究ブランチ・成果・評価タグは保持し、リリース対象から完全分離する。
- 並行作業中の担当者は安全なチェックポイントを保存して停止。共有worktree・他担当のセッションは勝手に操作しない。
- 例外はIssue #21の原因修正、必要最小限の回帰テスト、再現手順、既存の安全性・移行互換性の維持、署名・実機の品質検証。品質修復に不可欠な変更は根拠を記録する。
- 修正の作業は最新main起点の独立fixブランチで行い、レビュー・CI成功後にmainへ。RCはmainの固定コミットだけから作成する。公開はオーナー判断まで禁止。

## 修正順序と受入条件

1. NarrativeTest.deletingAWorkRemovesDerivedRecordsAndTaggedMemories
2. Phase11MemoryStage2DeviceTest.companionMemoryGroundingAbstentionAndShadowMetrics
3. StoreTest の3件（savesMergesSearchesEditsExportsImportsAndDeletes、sharedExperienceFromSameAppRanksFirst、disabledAndInferredMemoriesSurviveReopeningTheDatabase）

- 修正前に再現し、固定したコミットSHA・JDK・SDK/API35・Gradle Wrapper・エミュレーター・初期状態・起動条件・テストコマンド・JUnit XML/失敗ログを記録。原因を決めつけず、単独実行と全体実行の両方で検証。
- テストの削除、skipや安易な期待値変更による見かけの成功は禁止。Phase15のPIIサニタイズ、deletion generation、tombstone、起動時回復、停止・同意撤回、旧ゲート既定を維持。

### 再現コマンド（準備済みの専用Android 15エミュレーターで実行）

```sh
cd engawa
./gradlew :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class='dev.muse.plus.NarrativeTest#deletingAWorkRemovesDerivedRecordsAndTaggedMemories'
./gradlew :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class='dev.muse.plus.Phase11MemoryStage2DeviceTest#companionMemoryGroundingAbstentionAndShadowMetrics'
./gradlew :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=dev.muse.plus.StoreTest
```

上記は診断用の実行例（本追記では未実行）。対象クラスのパッケージ名とメソッドはCIログを起点に実装と照合。全回帰はCI既存の `engawa/ci/run-android-tests.sh`（専用CIエミュレーター、画面fixture含む）と0.5.1移行の既存CI経路で実行する。他のエミュレーター・実機・個人データに対しwipe操作を実行しない。

### リリースゲート（全項目合格必須）

- [ ] Issue #21 5件の根本修正・個別再現と回帰が成功。
- [ ] mainの全Android 15回帰が緑（既存スキップの理由を明記、5件をスキップに変えない）。0.5.1移行、645既存JVM、lint 0 errors、既存12 privacy probes・25 fault probes、専用kill/restart試験も維持。
- [ ] 継続署名鍵をオーナーが安全に作成・保管しGitHub Actions Secretsに登録。署名APKの証明書SHA-256・APK SHA-256・同一鍵の上書き更新成功を検証。鍵やパスワードはリポジトリ・ログ・チャットに保存しない。[手順](engawa/SIGNING.md)。
- [ ] 旧公開0.5.1の署名とは異なるため、直接上書き不可。既存CIでの同一鍵試験と、旧版JSONの取込移行試験を区別。利用者データの保全を優先し、実機でアンインストールする場合は復元可能範囲を確認して別途承認。
- [ ] mainのみからRCを作成、研究モデル・候補・実験ブランチは非同梱/非統合。変更SHA・APKハッシュ・CIを固定。
- [ ] Motorola edge 40実機30分以上：発熱と電池、クラッシュ/ANR、画面アクセス・権限拒否/停止、記憶復旧、再起動、プライバシー、旧版移行を評価。エミュレーターの数値とは区別。
- [ ] 全ゲート成功後、オーナーの判断で0.6.0-previewへ昇格。非商用無料プレビューと商用配布を区別し、権利・配布条件を確認。

現時点で署名鍵登録、実機試験、新規RC、公開は未実施。品質凍結の解除はオーナーの明示判断後。
