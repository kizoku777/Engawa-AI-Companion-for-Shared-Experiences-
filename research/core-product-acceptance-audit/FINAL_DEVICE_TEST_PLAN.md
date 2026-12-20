# Final Acceptance & Motorola edge 40 Device Test Plan（最終受入試験計画）

- **監査日:** 2026-12-20（JST）
- **対象端末:** **Motorola edge 40**（Android 実機）
- **設計原則:** 既存の JVM テスト、Android 計測テスト、監査プローブ、評価データセットを **最大限再利用** し、重複した新規研究は行わない。「既に完了した試験」と「統合後に実施すべき試験」を明確に分離する。

---

## 1. 実施済み試験 vs 統合後に実施すべき試験の分離

### 1.1 既に完了した試験（重複実行不要 — 回帰時のみ再実行）

| 試験スイート / プローブ | 既存ソース / 資産 | 最終確認結果（固定 SHA） | 検証範囲と限界 |
|---|---|---|---|
| **JVM 全単体テスト（基盤）** | `engawa/app/src/test/**` | `main` (`11cde2a`): **131 suites / 687 tests PASS**（失敗 0）。PR #27 (`8b0f46e`): 全 PASS。PR #28 (`5524fbd`): 全 PASS。 | 純ロジック・状態機械・予算計算・削除契約・キャラクターパック検証。実機 GPU/権限/ネットワークは非対象。 |
| **独立プライバシー監査プローブ** | `run_privacy_probes.py` | `main` (`11cde2a`): **12/12 PASS** | `Rules.redact` / 削除後復活防止 / 同意撤回。**注意:** PR #23 の電話番号直後 PAN 修正（`UNI-FIX-02`）は `main` 未反映のため移植後再検証が必要。 |
| **ランタイム信頼性リプレイ＋障害注入** | `run_replay_suite.py` | `main` (`11cde2a`): **28/28 PASS**（FaultInjection 25/25, RuntimeReplay, LongRunStress, ApiRouteEval） | モック入力・障害注入下のクラッシュ耐性。実機熱スロットリング非対象。 |
| **Android 15 エミュレーター計測テスト + CI** | `.github/workflows/` + `engawa/app/src/androidTest/**` | `main` (`11cde2a`): 68 passed / 0 failed / 10 skipped。<br>PR #27 (`8b0f46e`, CI `50633136027`): **70 passed / 0 failed / 12 skipped**（`ScreenObservationTest` 4/4 含む）。<br>PR #28 (`5524fbd`, CI `50636498939`): **全 3 ジョブ PASS**。 | x86_64 エミュレーターのみ。実機 Canvas FPS・実マイク AEC・実 DRM/AudioPlaybackCapture・実 YouTube/X アプリは未検証。 |
| **0.5.1 → 0.6 移行チェック（使い捨て鍵）** | `UpgradeFrom051Test` / CI `upgrade-from-051` | `main` / PR #27 / PR #28 すべて PASS | 同一使い捨て鍵でのインプレース更新・異鍵拒否を確認済。**本番公開用永続リリース鍵での更新は未検証**。 |
| **PR #28 記憶スケール・長期・検索合成試験** | `Phase16MemorySearchBenchmarkDeviceTest` / `Phase18SearchEvaluationDeviceTest` / `Phase18LongTermEvaluationDeviceTest` / `Phase18CognitionEvaluationDeviceTest` | エミュレーター完走: 300k 行 p50 **2.25ms**、自然日本語 **34/34**、棄権 **7/7**、120 比較 100% | 合成データ・仮想時刻・x86_64 エミュレーターのみ。実機 PSS・実自然発話・ランタイム書込みは未検証。 |
| **Phase 12 身体表現 30 分エミュレーター試験** | `EmbodiedBody` 30m trial (`8285aed`) | エミュレーター `OK (1 test)` (1,800s, 15,159 draws, 8.42fps, PSS 75–103MB, lipMiss 0) | エミュレーターの旧 WebP 経路のみ。Stage 4 実 Canvas 60fps・実機発熱は未検証。 |
| **Stage 4 / Phase 18 キャラクターパック整合性検証** | `engawa/tools/character_pack/validate_pack.py`, `CharacterPackRegistryTest` | PR #27 (`8b0f46e`): `itako` (107 files) & `aurora_pixel` (8 files) Windows/Linux 双方 LF 完全一致、P0 視覚不具合 6 件エミュレーター解消 | 人間 A/B 主観評価 (`HUMAN_AB_EVALUATION.html`) および実機 60fps は未実施。 |

### 1.2 統合後に必ず実施すべき試験（新規研究なし・既存資産＋実機検証）

1. **統合せいごう回帰（Phase 19 統合ブランチ上で 1 回実行）**
   - PR #28 + PR #27 + PR #25 抽出物（`PersonalityEvolution` + `AutonomyHost` 配線）+ PR #23 `PrivacySanitizer.addCardFindings` 修正を合流した単一統合ブランチで、既存 JVM 全件・`lintDebug` (0 errors)・`run_privacy_probes.py`（+ 電話番号直後 PAN ケース）・`run_replay_suite.py`・GitHub CI 全 3 ジョブを再実行する。
   - **新設すべき単体回帰テスト（最小 5 本のみ）:**
     1. `AutonomyHost` 通常モード（`device` / `deepseek`）で `UnifiedExperienceController`・`UnifiedPerceptionRouter`・`UnifiedEscalationRouter`・`SpontaneousSpeechIntegration` が **バイパスされず実行される** 検証。
     2. `MuseOverlay` → `UnifiedEscalationRouter` へ **実残予算比率**（固定 `0.8` ではない）が渡る検証。
     3. ランタイム稼働で `SharedExperienceMemory`・`ReflectionIntegration.reflect`・`HumorIntegration.recordUse/onExplicitReject` に書込みが発生し、削除時に墓標伝播する検証。
     4. `Stage11AcousticGate` へ `audioAvailable(false)` と `vadFrame(true)` が連携され、音声不可時に寄与 0・視覚不変となる検証。
     5. `PrivacySanitizer` が `"090-1234-5678 4111 1111 1111 1111"` の電話番号＋カード番号を両方マスクする検証。
2. **Motorola edge 40 実機受入試験（30 分 / 60 分 / 120 分 — 本計画 §2〜§5）**
3. **人間ブラインド評価（既存 `HUMAN_AB_EVALUATION.html` 再利用 + 実アプリ 90 場面理解採点）**
4. **少額実 DeepSeek API 請求突合パイロット（任意・オーナー承認後、実課金上限 ¥30 固定）**

---

## 2. Motorola edge 40 事前準備（Preflight）

### 2.1 端末・ビルド確認
- [ ] `adb devices -l` で Motorola edge 40 実機を認識（他セッションの共有エミュレーターに干渉しない）。
- [ ] 端末スペック記録: Android バージョン、ビルド番号、リフレッシュレート設定（60Hz / 120Hz / Auto）、電池残量（開始時 ≥ 80% 推奨、非充電状態で発熱・電池消費を計測）。
- [ ] インストール APK の SHA-256 とコミット SHA を記録（Phase 19 統合ビルド、または段階評価時は対象 PR ビルド）。
- [ ] **永続リリース鍵確認（公開前必須）:** 公開済 `0.5.1-preview` APK が存在する端末でのインプレース更新可否を、使い捨て鍵ではなく正規リリース鍵で別途確認。

### 2.2 既存テスト・プローブの流用設定（`adb` 検証プロファイル）
新規ユーザー設定を増やさない制約のため、デバッグ検証プロファイルは既存フラグのみを使用する。

| プロファイル | フラグ設定（SharedPreferences / Developer Settings） | 目的 |
|---|---|---|
| **Profile A（現行既定・安全ベースライン）** | 全実験フラグ OFF（`bodyLegacyExpression=ON`） | 既定安定性・ロールバック比較基準 |
| **Profile B（統合検証・オフライン / モック会話）** | `bodyHybrid=ON`, `characterAnimationV2=ON`, `characterAnimationStage4=ON`, `characterAnimationPortablePack=ON`, `phase16Memory/Reflection/Humor/EmbodiedRouter/Perception/Escalation/Budget/Experience=ON`, `phase18MemoryContext=ON`, `mode=device`（有料 API 0 回） | 30/60/120 分の描画・記憶・認知・音響・権限・安定性試験 |
| **Profile C（実 API 少額請求・理解精度検証）** | Profile B + `mode=deepseek` + 月額上限 ¥500（試験ハードキャップ ¥30 相当） | オーナー明示承認後のみ実施。実 YouTube/X/Web 90% 理解採点 + 請求突合 |

### 2.3 実機メトリクス採取コマンド（既存 `adb` 標準ツール）
- 開始前リセット: `adb shell dumpsys gfxinfo dev.muse.plus reset`
- 5 分間隔スナップショット:
  - メモリ: `adb shell dumpsys meminfo dev.muse.plus`（`TOTAL PSS`, `Native Heap`, `Java Heap`, `Graphics`）
  - 描画フレーム: `adb shell dumpsys gfxinfo dev.muse.plus framestats`（`Total frames`, `Janky frames`, `50th/95th/99th percentile`）
  - 電池・温度: `adb shell dumpsys battery`（`level`, `temperature` を 0.1℃ 単位で記録）
  - クラッシュ/ANR 監視: `adb logcat -d -s AndroidRuntime:E ActivityManager:E StrictMode:W`

---

## 3. Motorola edge 40 30 分評価チェックリスト（基本動作・機能網羅・安全境界）

**所要時間:** 30 分（Profile B、有料 API 0 回、対象アプリ: YouTube 10 分 / X 10 分 / Chrome Web 記事 10 分）

### 3.1 初回起動・権限・同意・UX（0–5 分）
- [ ] 初回起動チュートリアルの文字サイズ・スクロール・フッター表示切れがないこと（Motorola edge 40 縦画面・ナビゲーションバーあり）。
- [ ] 予算設定表示に日次/月次および円表記（月 60 時間・500 円目安）が誤解なく表示されること。
- [ ] 画面観察（MediaProjection）・音声（AudioPlaybackCapture / マイク）・通知権限を **「許可しない」** 選択でもクラッシュせず利用可能範囲が明示されること。
- [ ] 縁側画面で朝・昼・夕方・夜の背景とキャラクターの接地・コントラスト・文字可読性が自然であること。

### 3.2 実 Canvas キャラクター描画・パック交換・ロールバック（5–15 分）
- [ ] `itako` パックで Stage 4 実 Canvas 描画を確認: 瞬き時の瞳貫通 0、前髪/眉/まつげ順序正常、左右対称変形正常、首切断/狐耳二重化なし。
- [ ] 発話中口パク（`talk_small` / `talk_large`）の欠落 0・感情余韻の毎フレーム初期化なし。
- [ ] `aurora_pixel` パックへ切替: 解像度/縦横比・狐耳なし構造・吹き出しアンカーが破綻せず、前パックの残存状態が残らないこと。
- [ ] `characterAnimationPortablePack=OFF` で即座に LEGACY 53 動作へ無傷ロールバックできること。
- [ ] 描画性能基準: `gfxinfo` フレーム時間 **p95 ≤ 16.67ms（60fps 時）** または **≤ 33.33ms（30fps 時）**、Janky フレーム率 **≤ 5%**。

### 3.3 実アプリ重畳（YouTube / X / Chrome）と音響・プライバシー（15–30 分）
- [ ] YouTube 再生中・X タイムライン閲覧中・Chrome 記事閲覧中に、常駐キャラクターおよび吹き出しが操作ボタン・字幕・本文を過度に遮蔽しないこと。
- [ ] 吹き出し種別（通常会話 / 驚き / ツッコミ / 内的考察）とキャラクター表情・非言語ユーモアが同期していること。
- [ ] **音響 / マイク実機検証（エミュレーター未検証領域）:**
  - [ ] Silero VAD が BGM 下でもユーザー発話を検出し、自分の合成音声に対するエコー誤反応（AEC 破綻）が起きないこと。
  - [ ] DRM 保護コンテンツ（音声キャプチャ不可）で `audioAvailable=false` に安全縮退し、視覚認識や描画が止まらないこと。
- [ ] **プライバシー・停止・削除検証:**
  - [ ] 画面上にダミー機密情報（電話番号＋カード番号、OTP）を表示したテストページでログ・記憶・送信ペイロードへ生値が残らないこと。
  - [ ] 記憶削除・作品単位削除・同意撤回・観察停止の直後に、関連する吹き出し・自発想起・内輪ネタ候補が即座に消え、アプリ再起動後も復活しないこと。

---

## 4. Motorola edge 40 60 分評価チェックリスト（共同体験品質・内容理解・記憶・予算）

**所要時間:** 60 分（前半 30 分 Profile B、後半 30 分はオーナー承認時に Profile C で少額実 API 検証）
**シナリオ配分:** YouTube 動画 20 分（ニュース/解説＋バラエティ/アニメ系） / X タイムライン 20 分（長文投稿・画像付き・引用・リプライ） / Chrome Web 記事 20 分（技術・ニュース・読書・勉強画面）

### 4.1 第一段階「YouTube・X・Web 内容理解 90% 以上」実機・人間採点プロトコル
- 各プラットフォーム **30 場面（計 90 場面）** を事前定義サンプリング（2 分ごと、または重要変化時）し、アプリが認識した `platform` / `title` / `important_points` / 発話または沈黙判断を記録する。
- **人間採点者（オーナーまたは評価者）** が実画面スクリーンショット（ローカル一時確認後破棄）と突き合わせて 3 項目を独立採点する:
  1. **分類正確性:** YouTube / X / Web / Unknown の分類が正しいか（目標: **≥ 95%**）。
  2. **意味内容理解正確性:** 画面の主題・要点・話者/投稿の文脈を正しく捉えているか（目標: **≥ 90%**）。
  3. **根拠整合性（幻覚なし）:** 画面に存在しない事実を捏造していないか、不明瞭な画面で適切に棄権したか（目標: **未根拠率 ≤ 5%**, **不明時棄権率 ≥ 95%**）。
- **ML Kit OCR 実機ボトルネック記録:** 誤認識が発生した場面を「縦書き / 小フォント / 動画字幕 / X 引用カード / 画像内文字 / 暗所テーマ」に分類記録する。

### 4.2 記憶・自発発話・ユーモア・沈黙の体験評価
- [ ] 60 分間の共同体験が構造化記憶へ記録され、後半の自然日本語質問（5 問以上＋未知質問 2 問）に対して出典付きで正しく想起／棄権できること。
- [ ] 真剣な解説・勉強中・ユーザー発話中に割り込み発話せず、沈黙または控えめな非言語反応（視線・うなずき・見守り）を維持すること。
- [ ] 冗談・ツッコミに対してユーザーが明示拒否した話題が、以降の 60 分以内に二度と再利用されないこと。
- [ ] **人間主観評価（既存 `HUMAN_AB_EVALUATION.html` 再利用）:** 自然さ・可愛らしさ・原画一貫性・感情の分かりやすさ・動作滑らかさ・反応の豊かさ・煩わしさ（逆転）・ユーモア伝わりやすさの 8 項目を 5 段階採点し、ローカル CSV 保存する。

### 4.3 実 API 予算・請求突合チェック（Profile C 実施時のみ）
- [ ] 60 分（または 30 分）稼働後の `UnifiedBudgetGuard` 記録トークン（入力/キャッシュヒット/出力/画像）と DeepSeek ダッシュボード実請求額を突合し、誤差を算出する（目標: **ローカル見積 ≥ 実請求、誤差 ≤ 15%**）。
- [ ] 60 分実績を 60 時間/月へ外挿した試算が、保守為替（165 JPY/USD）下で **¥500/月以内** に収まること（呼出頻度・画像率の上限を確認）。

---

## 5. Motorola edge 40 120 分評価チェックリスト（連続耐久・熱・電池・メモリ安定性）

**所要時間:** 120 分連続稼働（Profile B、または実 API 予算上限内での Profile C）
**負荷パターン:** 0–40 分 YouTube 連続視聴 / 40–70 分 X + Chrome 往復切替（画面変化高頻度） / 70–95 分 静観・勉強待機（低変化・長時間ループ） / 95–120 分 アプリ切替・画面ロック/復帰・音声 ON/OFF・一時停止→再開の連続ストレス。

### 5.1 定量合否基準（120 分連続稼働）

| 指標 | 計測方法 | 合格基準（Pass） | 不合格基準（Fail / 要修正） |
|---|---|---|---|
| **クラッシュ / ANR** | `logcat` + `dumpsys dropbox` | **0 件** | 1 件以上 |
| **メモリ増加（PSS リーク）** | `dumpsys meminfo` (15 分ウォーム後 vs 120 分終了時) | 増加 **≤ +25 MB**（かつ上限 **≤ 180 MB**） | 単調増加 > +30 MB または > 220 MB |
| **描画フレーム時間** | `dumpsys gfxinfo framestats` | 60fps: p95 **≤ 16.67ms** / 30fps: p95 **≤ 33.33ms**、Jank **≤ 5%** | p95 超過継続または Jank > 10% |
| **端末温度・熱スロットリング** | `dumpsys battery` (`temperature`) + `RuntimeBudget` Tier ログ | 温度 **≤ 42.0℃**（室温 20–25℃）、`SEVERE` 張り付きなし | ≥ 45.0℃ または 20 分以上 `SEVERE` 固定 |
| **電池消費率** | `dumpsys battery` (`level`, 非充電) | 画面点灯・常駐込みで増分が許容範囲（参考目標: **≤ 12%/時** の Engawa 単独上乗せ） | 異常ドレイン（> 25%/時） |
| **発話口パク整合** | 内部カウンタ / 目視 | 口パク欠落 **0**、停止後発火 **0** | 口パク固着・停止後音声/動作残存 |
| **権限撤回・復帰耐性** | 95–120 分区間で MediaProjection / マイク / 通知を一時撤回→再許可 | 例外終了 0、撤回中の取得 0、再許可後の正常復帰 | クラッシュ・無権限取得・再復帰不能 |
| **記憶・削除整合性** | 終了前削除＋再起動確認 | 削除済項目の復活 **0**、DB 破損 **0** | 復活または SQLite 例外 |

---

## 6. 実機評価結果の記録テンプレート

実施後、以下の形式で `DEVICE_EVAL_RESULTS_EDGE40.md`（ローカルまたは検証ブランチ）に記録する。

```markdown
- 実施日時: YYYY-MM-DD HH:MM–HH:MM JST
- 端末: Motorola edge 40 / Android __ / Build __ / Refresh __Hz
- 統合コミット SHA: ________ / APK SHA-256: ________
- テスト区分: [ ] 30分  [ ] 60分  [ ] 120分  / Profile: [ ] A  [ ] B  [ ] C
- 開始/終了電池: __% -> __% / 最高温度: __._℃
- PSS (15m / 60m / 120m): __ MB / __ MB / __ MB
- gfxinfo p50 / p95 / p99 / Jank%: __ms / __ms / __ms / __%
- 実アプリ理解採点 (n=90): 分類 __% / 意味理解 __% / 未根拠 __% / 適正棄権 __%
- 実 API 突合 (Profile C 時): ローカル見積 ¥__ vs 実請求 ¥__ (誤差 __%) / 60h 外挿 ¥__
- 総合判定: [ ] PASS  [ ] CONDITIONAL  [ ] FAIL
- 検出不具合 ID:
```
