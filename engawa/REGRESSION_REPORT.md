# Phase 17 回帰・検証レポート

- **ブランチ:** `integration/phase17-shared-experience`（独立 worktree `C:\Users\junca\AppData\Local\Temp\opencode\phase17-integration`）
- **最終実装コミット:** `f627f68`（実装初回 `27e64b6` + アービトレーション値調整 `c991bae` + 既存 Stage 12 小型判定モデル統合 `f627f68`）。文書・証跡の最終コミット SHA は `PROGRESS.md` / `RESEARCH_STATE.json` / git log を参照。
- **専用 Android 15 エミュレーター:** AVD `EngawaP17`（`emulator-5596`）。他セッションのエミュレーター（`emulator-5592`, `emulator-5580` 等）には接続・変更していない。
- **制約:** CPU のみ、GPU 0、有料 API 0、個人/Astra 封印データ 0、新規通常ユーザー設定 0、`LEGACY` 既定、`DISTILLED` 未解禁、`main` 未変更。

## 1. 検証結果サマリー

| 検証 | 結果 | 証跡 |
| --- | --- | --- |
| JVM 全単体テスト (`:app:testDebugUnitTest`) | **127 classes / 670 tests / 0 failures / 0 errors / 0 skipped**（Phase16+15.1 既存 652 + Phase17 新規 17） | `phase17_evidence/jvm_lint_build.log`、`app/build/test-results/testDebugUnitTest/` |
| Phase17 新規 JVM テスト | `Phase17PureIntegrationTest` 16 テスト + `Phase17ExperienceReplayTest` 1 テスト = 17、全 PASS | 同上 |
| `lintDebug` | **0 errors / 40 warnings**（既存警告のみ） | `phase17_evidence/lint_debug.txt` |
| `assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac` | 成功 | `phase17_evidence/jvm_lint_build.log` |
| Debug APK | 111,101,594 B / SHA-256 `a6239edabbb2c2c8881c194b1c2e21c95326bea5476b34965685a36f0527f093` | `app/build/outputs/apk/debug/app-debug.apk` |
| Test APK | 2,395,034 B / SHA-256 `a0f60135a8faf1ff43f13c2a1afb9995608ab44285f2298f6b507fcd98686d97` | `app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk` |
| Android 15 全端末テスト（専用 AVD） | **OK (97 tests)**、283.106s（既存オプトイン kill/bench/soak は `Assume` スキップ） | `phase17_evidence/full_device_suite.log` |
| `Phase17DeviceTest`（実 SQLite v6 + coordinator 実経路） | **6/6 PASS**（LEGACY 不変、SHADOW 書込なし、8 型記録/関連想起/未知語棄権/想起カウンタ、反省+人格+派生削除、内輪ネタ拒否/削除/復活なし、予算ゲート） | `Phase17DeviceTest`（全端末スイートに含まれる） |
| Phase16 schema/migration 端末テスト | **OK (8 tests)**（v3=0.5.1 相当 DB / v5→v6 移行、失敗ロールバック、派生閉包、work 削除、同意/全削除、501+ 検索、保持） | `phase17_evidence/phase16_schema_8tests.log` |
| Phase17 kill/restart（`phase17Kill=1`） | Phase 1 `Process crashed`（`Runtime.halt(0)`）→ Phase 2 **OK (1 test)**、復活 0 | `phase17_evidence/phase17_kill_phase1.log` / `phase17_kill_phase2.log` |
| Phase16 kill/restart（`phase16Kill=1`）再実行 | Phase 1 crash → Phase 2 **OK (1 test)** | `phase17_evidence/phase16_kill_phase1.log` / `phase16_kill_phase2.log` |
| 独立プライバシー監査プローブ（Phase15 適応版 12 tests） | **12/12 PASS**（実行コミット `f627f68`） | `phase17_evidence/privacy_probes_final.log`、`phase17_evidence/privacy/SUMMARY.json` |
| ランタイム再現・障害プローブ（`RuntimeReplayTest`, `LongRunStressTest`, `ApiRouteEvalTest`, `FaultInjectionTest`） | **28 tests / 0 failures / 0 errors、25/25 fault probes PASS**（24h/72h 仮想含む、実行コミット `f627f68`） | `phase17_evidence/runtime_replay_final.log`、`phase17_evidence/runtime/SUMMARY.json` |
| 31 分連続エミュレーター soak（`Phase17SoakDeviceTest`） | **OK (1 test)**、31 分実時間（1861.9 秒、588 ticks、利用者ターン 83、明示削除 25 回）。最終 entries=9（上限 400）、derived=63（上限 250）、DB=144 KB（上限 32 MB）、PSS warm 38118 KB → final 39944 KB、未知語ヒット 0（棄権）、recorded=588、reflection=6/5、jokes=4、inside=0。 | `phase17_evidence/phase17_soak.log` |
| 有料 API / GPU / 人間評価 | **0 回 / 0 CU / 0 名** | — |

## 2. 検証コマンド（要約）

```powershell
$env:ANDROID_HOME="$env:LOCALAPPDATA\Android\Sdk"
cd C:\Users\junca\AppData\Local\Temp\opencode\phase17-integration\engawa
.\gradlew.bat --offline --no-daemon --console=plain :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac

$adb = "$env:ANDROID_HOME\platform-tools\adb.exe"
& $adb -s emulator-5596 install -r -t app\build\outputs\apk\debug\app-debug.apk
& $adb -s emulator-5596 install -r -t app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
& $adb -s emulator-5596 shell pm clear dev.muse.plus
& $adb -s emulator-5596 shell am instrument -w dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

- 専用エミュレーター起動: `emulator -avd EngawaP17 -port 5596 -no-window -no-audio -no-boot-anim -gpu swiftshader_indirect -no-snapshot-save -no-snapshot-load`
- プライバシー/ランタイムプローブは `REPRODUCE.md` §4 の参照スクリプトを一時展開して実行（研究ブランチは読み取り専用、製品ソースは一時コピーのみ変更）。
- soak: `am instrument -w -e phase17Soak true -e phase17SoakMinutes 31 -e class dev.muse.plus.Phase17SoakDeviceTest ...`

## 3. 専用エミュレーター soak（31 分連続）

- 実行: `Phase17SoakDeviceTest.continuousPhase17SharedExperienceSoak`（`phase17Soak=true`, `phase17SoakMinutes=31`）、専用 AVD `EngawaP17` / `emulator-5596`、最終 APK（コミット `f627f68`、Debug SHA-256 `a6239edabbb2c2c8881c194b1c2e21c95326bea5476b34965685a36f0527f093`）。
- 3 秒ごとに 6 種の合成共有体験（アニメ/科学/ゲーム/台湾・中国語/技術記事/勉強）と定期利用者ターンを実 `Store` + `Phase17Coordinator.process` に投入し、23 tick ごとに最新記憶を明示削除して復活しないことを確認。
- 結果: **OK (1 test)**、31 分実時間（1861.9 秒、588 ticks、利用者ターン 83、明示削除 25 回）。最終 entries=9（上限 400）、derived=63（上限 250）、DB=144 KB（上限 32 MB）、PSS warm 38118 KB → final 39944 KB、未知語ヒット 0（棄権）、recorded=588、reflection=6/5、jokes=4、inside=0。
- 境界: entries ≤400、derived ≤250、DB ≤32 MB、未知語検索 0 件、実時間 ≥31 分をすべて満たした。 エミュレーター・合成データでの結果であり、実機の電池/発熱/実ユーザー長期データではない。
- 最終行: `device=Android SDK built for x86_64 sdk=35 minutes=31 elapsedMs=1861897 ticks=588 userTurns=83 deletions=25 entries=9 derived=63 dbKb=144 warmPssKb=38118 finalPssKb=39944 knownHits=1 unknownHits=0 recorded=588 reflPersisted=6 reflSpoken=5 jokes=4 inside=0 lastMinuteEntries=10 lastMinuteDerived=63`
- 詳細ログ: `phase17_evidence/phase17_soak.log`、`phase17_evidence/soak_summary.json`。

## 4. 既知の未検証・制限

- 実機（Motorola edge 40 等）・電池/発熱/PSS/実ストレージ速度は未計測（専用 Android 15 エミュレーターのみ）。
- 実 DeepSeek 品質評価（反省・ユーモア戦略 D を含む）は未実施（有料 API 0 回）。全比較・例示は決定論的モック/ルール出力。
- ユーモアの面白さ、発話の自然さ、内輪ネタの関係性への効果、人格変化の受容性は人間評価未実施（0 名）。合成テスト通過を品質保証としない。
- 物理消去は SQLite 削除・墓標・VACUUM であり暗号学的フラッシュ消去ではない（Phase15/16 と同じ）。
- `UpgradeFrom051Test` は通常実行では CI 専用引数のためスキップ（Phase16 で 6/6 検証済み。Phase17 は schema/Ai/Store の互換を変更していない）。
- Phase15 kill テストはクラスメソッド名変更のため今回 0 tests（Phase16 kill と Phase17 kill を再実行して削除回復を確認）。
