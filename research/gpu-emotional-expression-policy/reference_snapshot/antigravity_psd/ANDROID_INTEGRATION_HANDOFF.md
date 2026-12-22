# Android 統合ハンドオフ（Phase H）

- 対象ブランチ: `research/psd-emotional-expression-integration`（`main` 未マージ）
- 隔離worktree: `C:\Users\junca\.gemini\antigravity\scratch\engawa-psd-emotion-research`
- ベースラインコミット: `0c02739`

## 1. 追加ファイル（すべて純Java / 純JSON、画像0バイト）

| ファイル | 役割 |
|---|---|
| `engawa/app/src/main/java/dev/muse/plus/SpeechGestureConsistencyGuard.java` | Phase C 整合性ガード（否定・引用・第三者・冗談/本気・困窮共感保護・勉強静観・不確実棄権） |
| `engawa/app/src/main/java/dev/muse/plus/TemporalExpressionController.java` | Phase D 時間制御（`BodyEvidenceGate` 重複抑止・話題転換リセット・ソフトランディング・反復疲れ抑止・2段階オンセット遅延） |
| `engawa/app/src/main/java/dev/muse/plus/PsdEmotionExpressionAdapter.java` | 既存感情信号 → PSD意味ロール/プリセットキー変換アダプター（キャラ非依存） |
| `engawa/app/src/test/java/dev/muse/plus/PsdEmotionExpressionAdapterTest.java` | 単体テスト＋`eval` 160場面統合テスト＋JVMレイテンシ計測 |
| `engawa/app/src/main/java/dev/muse/plus/MuseOverlay.java`（最小変更） | `store.flag("psdEmotionIntegration")`（既定 `false`）でのみ新アダプターを呼ぶオプトインフック |

※ ベースラインとして `PsdTachieMapping.java` / `PsdLayerPack.java` / `PsdTachieDrawable.java` / `ExpressionPaceGuard.java` / `itako_layer_mapping.json` / `PsdTachieTest.java` を無改変コピー済み。**`WebpMascot.java` は削除も改変もしていない。**

## 2. 有効化フラグ（既定OFF）

- `usePsdTachie`（既定 `false`）: PSD立ち絵描画の使用
- `psdEmotionIntegration`（既定 `false`）: 本研究の整合性ガード＋時間制御アダプターの使用
- 両方 `false` の間は既存 `WebpMascot` が従来通り完全に動作。

## 3. ビルド・テスト結果

実行コマンド:
```powershell
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
.\gradlew.bat --offline testDebugUnitTest --tests "dev.muse.plus.PsdTachieTest" --tests "dev.muse.plus.PsdEmotionExpressionAdapterTest" assembleDebug
```
実測結果:
- `PsdTachieTest`: **PASS**
- `PsdEmotionExpressionAdapterTest`: **PASS**（`JAVA_EVAL n=160 fit=100.00% contra=0.00% dupErr=0/2 avgLatency=79.94us`）
- `assembleDebug`: **BUILD SUCCESSFUL**

## 4. 今後の実機接続・改善タスク（次フェーズ）

1. **`MuseOverlay.java` からの実信号供給拡大**: 現在のフックは `activity`, `mood.expression()`, `mood.activation()`, `continuity.snapshot()` を渡しているが、発話生成直後の `utterance` / `utteranceIntent`、`OccAppraisal.Reading`、`TruthMaintenanceLayer` の `confidence`/`contested`、`JapaneseHumor` 判定、`NarrativeMemory` 共同履歴、`AdaptiveProfile` 表現幅を `fromRuntime(...)` へ繋ぐことで全機能が実機で活きる。
2. **開発者向け設定トグル追加**: 検証時に `psdEmotionIntegration` を端末上で切り替えられるデバッグUIを追加。
3. **人間評価・実機シャドーログ収集**: 実際の会話ログにおける否定・皮肉・複合感情の取りこぼしを収集し、`SpeechGestureConsistencyGuard` を継続改善する。
4. **別PSD立ち絵パック対応**: `PSD_EXPRESSION_MAPPING.json` の `roles` を別キャラ用プリセットJSONへ差し替えるだけで同じ制御知性を再利用可能。
