# Phase 15 UX 統合ハンドオフ（`feature/immersive-veranda-ux`）

## 1. 変更範囲とベース情報
- **作業ブランチ**: `feature/immersive-veranda-ux`
- **基点コミット**: `a30a2b817def9eb6842e1ba6017395c5aeff7b8b`（`fix/phase14-privacy-persistence`、Phase 14 統合 `9b9745e` + Phase 15 プライバシー・永続化修正を含む）
- **`main`・研究ブランチ・既存タグへの変更**: なし

### 新規プロダクトクラス（`engawa/app/src/main/java/dev/muse/plus/`）
1. `TimeTheme.java` — Issue #5 §8.2 の 5 時間帯パレット・昼 2 種日替わり 50/50 安定選択・補間・WCAG AA コントラスト算出
2. `VerandaEnvironment.java` — 4 季節・3 時間ブロック決定論的天候/風モデル・`RuntimeBudget`/省電力/アニメーション軽減対応フレーム周期
3. `OnboardingState.java` — 6 段階初回起動状態機械・既存ユーザー自動保護・中断再開・同意分離・ライブプレビュー定義
4. `OnboardingView.java` — ライブ縁側・東北イタコ・吹き出し統合の 6 段階初回起動 UI
5. `VerandaTutorial.java` — 5 操作の段階的・1 回限り非遮断チュートリアル制御
6. `SpeechBubbleStyle.java` — 11 感情スタイル・非色依存キュー・読了時間モデル・展開閾値判定
7. `SpeechBubbleView.java` — 感情別吹き出し View（全文展開・履歴・閉じる・テーマ同期）
8. `SpeechExpressionDirector.java` — 身体反応先行＋間（ビート）独立時間制御・緊急停止世代フェンス・Animation V2 接続 DTO（`EmbodiedUxCue`）

### 既存プロダクト改修（最小差分・互換維持）
- `Ui.java`, `UsageChart.java`, `VerandaScene.java`, `Veranda.java`, `Composer.java`, `ChatPanel.java`, `MainActivity.java`, `MuseOverlay.java`
- **無変更維持**: `PrivacySanitizer.java`, `AppWipe.java`, `Store.java`, `EmbodiedBody.java`, `SpontaneousSpeechIntegration.java`, `CompanionMemory.java`, `AndroidManifest.xml`, `build.gradle`, Animation V2 側全ファイル。

## 2. 他担当ブランチとの接続境界
- **Character Animation Engine V2 (`feature/character-animation-engine-v2`)**:
  - V2 エンジン本体には一切手を入れていない。
  - 将来の接続時は、`SpeechExpressionDirector.EmbodiedUxCue` の `immediateBodyClip` / `followUpBodyClip` / `lipsyncProtected` / `afterglowMs` を `CharacterAnimationPhase14Adapter.onEmbodiedAction` へ橋渡しするだけで統合できる。
- **Phase 15 プライバシー・永続化 (`fix/phase14-privacy-persistence`)**:
  - `a30a2b8` の全コミットをそのまま内包しているため、Phase 15 統合ブランチへ fast-forward またはクリーンマージ可能。

## 3. 推奨統合手順
1. `integration/phase14-unified-companion` へ `fix/phase14-privacy-persistence` (`a30a2b8`) が取り込まれていることを確認する。
2. `feature/immersive-veranda-ux` を統合ブランチへ PR / マージする（`main` へ直接マージしない）。
3. 統合後に `./gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac` を実行し、全テスト通過を確認する。
4. Motorola edge 40 実機で以下の残余確認を実施してから公開判断を行う:
   - 朝/昼/夕/夜の遷移、夜間ダーク UI の実視認性、200% フォントスケール
   - 実ゲーム・YouTube 上でのオーバーレイ 1 タップ会話・字幕回避・観察一時停止
   - 30〜120 分連続表示での実 FPS・発熱・電池・実マイク/AEC・人間主観評価
