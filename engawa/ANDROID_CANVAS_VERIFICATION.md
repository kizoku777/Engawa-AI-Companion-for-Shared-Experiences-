# ANDROID_CANVAS_VERIFICATION — Phase 17 Real Android 15 Canvas 検証レポート（2026-12-20）

- **対象ブランチ:** `integration/unified-engawa-experience`（最新 `origin/main` `2c83d36` マージ済み）
- **検証環境:** 自前専用 Android 15 エミュレーター（AVD `EngawaUnifiedQA`, Pixel 6 `1080x2400`, API 35, `default/x86_64`, `-gpu swiftshader_indirect`, `emulator-5598`）。他担当エミュレーター（`emulator-5580`, `emulator-5596`）には一切干渉していない。
- **検証クラス:** `engawa/app/src/androidTest/java/dev/muse/plus/Phase17AndroidCanvasVerificationDeviceTest.java`
- **実行結果:** `dev.muse.plus.Phase17AndroidCanvasVerificationDeviceTest`: **`OK (3 tests)`**（実ピクセル描画・自動ピクセル回帰検証・5 場面共同鑑賞フレーム生成）、全回帰 `OK (81 tests)` 内でも成功。
- **制約遵守:** GPU 学習なし、有料 API 0 回、既存原画 164 ファイル無変更、既定フラグ OFF 維持（Release は LEGACY 固定）。

> **実測 vs 未検証の区別:** 本レポートの数値・画像・動画はすべて **Android 15 エミュレーター（ソフトウェア Skia / SwiftShader）の実際の `android.graphics.Canvas` 描画結果** です。物理 Motorola edge 40 実機の GPU 描画 FPS・電池・発熱、および人間被験者による主観評価は **未検証** です。

---

## 1. 実 Android 15 Canvas 目視監査で発見・修正した Android 固有不具合（3 件）

Java2D 実ピクセル検証（`f0780a3`）では再現しなかった **Android `Canvas` / `Paint` 固有の不具合 3 件** を、Android 15 エミュレーターでの初回実描画画像の目視確認により発見し、根本修正したうえで Before/After 実描画を比較確認しました。

| ID | 症状（実 Android 15 Canvas 目視） | 根本原因（Android 固有） | 修正内容 | 修正後の確認 |
|---|---|---|---|---|
| **P17-FIX-01** | `itako/check_blink_closed.png` で閉眼時にピンク色の瞳がうっすら透過し、眉付近に半透明パッチ跡が見えた（P0 瞬き貫通の Android 再発） | `AndroidCharacterCanvas` で共有している `fillPaint` に対し、前フレームの瞳キャッチライト `fillOval(..., 0xB8FFFDF8)` がアルファ `0xB8`（約 72%）を残した状態で、次フレームの `fillPolygonVerticalGradient` が `fillPaint.setShader(LinearGradient)` を実行していた。Java2D と異なり Android の `Paint` はシェーダー色と `Paint.alpha` を乗算するため、顔消去ポリゴンが 72% 透過になった。 | `AndroidCharacterCanvas.fillPolygonVerticalGradient` / `drawVerticalGradientRect` / `drawRadialGlow` で `setShader` 直前に `fillPaint.setColor(0xFFFFFFFF)` を明示設定。 | Before/After ボード目視＋`Phase17AndroidCanvasVerificationDeviceTest` の実ピクセル RGB 回帰アサーションで 0% 透過（肌色完全不透明）を確認。 |
| **P17-FIX-02** | `drawBitmapMesh` 有効時、静止ポーズでも胴体と頭の境界（肩・赤玉付近）に微細な横ずれが生じた | `Canvas.drawBitmapMesh()` は元テクスチャを均等 UV 間隔 `[0, 1/cols, ...]` でサンプリングするが、`itako/rig.json` の `torsoMesh.xs`（`0.285, 0.439, 0.604, 0.752, 0.871`）および `drawEarMesh` の `midY=0.52` が非均等座標だったため、静止時にも水平シフトが生じた。 | `Stage4CharacterRenderer.drawTorsoMesh` / `drawEarMesh` で `useBitmapMesh=true` 時は均等 UV に対応する均等静止格子を生成し、胴体上端の回転追従係数も `0.50 → 0.58` に滑らか化。 | Before/After ボード目視で肩・髪境界の静止時ずれが 0 px 解消、メッシュ反転 0 件を維持。 |
| **P17-FIX-03** | `itako/check_tilt_seam.png`（+14° 傾き）および静止時に左ポニーテール横に縦の白いスリットと頭頂リボンの段差欠けが見えた | `itako/rig.json` の `earErasePolys`（`x0=0.34375`, `x1=0.828125`, `y0=0.09375`）が `left_fox_ear` / `right_fox_ear` メッシュ領域（`0.355469..0.53125`, `0.65625..0.808594`, `y0=0.109375`）より外側まで切り抜いていたため、耳メッシュで覆われない白抜きスリットとリボン端の欠けが生じた。 | `itako/rig.json` の `earErasePolys` を耳メッシュ内側に整合させ、頭頂リボン（`x=0.495..0.692`）を非消去化。`itako/manifest.json` の `rig.json` SHA-256/bytes を同期更新（既存原画 WebP 103 件は一切未変更）。 | Before/After ボード目視で左髪の白スリット解消・ピンクのリボン完全保持を確認。 |

### 残存する既知の視覚的制約（隠さず記録）
- 極端な傾き（`bodyTilt=+14°` ＋ `headTurnX=+12°` 同時最大）では、単一静止原画の長い後ろ髪（胴体メッシュの左外側）と頭部クリップ境界にわずかな段差が残る。これは独立した後ろ髪パーツ原画が存在しないことによる構造的上限であり、通常動作域（±8° 以内）では目立たない。今後の新原画制作時の分離候補として記録済み。

---

## 2. P0 不具合 6 件の Android 15 実 Canvas 解消確認

| P0 項目 | 実 Android 15 Canvas 検証結果 | 確認証跡 |
|---|---|---|
| **1. 二重顔・瞬き時の瞳貫通** | **解消（Android 実機ピクセル検証済み）** — `P17-FIX-01` 修正後、`blink=1.0` / `blink=0.55` で瞳貫通 0%、実ピクセル肌色アサーション通過。 | `engawa/quality/phase17/boards/board_android15_before_after_p0.png` |
| **2. 前髪と眉・まつげの描画順序** | **解消** — `rig.json` の `drawOrder: ["torso","ears","head","eyes","bangs","brows","mouth"]` どおり、前髪が瞳上端を自然に覆い、眉は額ウィンドウでクリップ描画。 | `board_android15_before_after_p0.png`, `board_android15_emotions18.png` |
| **3. 左右の目の変形不整合** | **解消** — 局所座標ミラー変換（`canvas.scale(d, 1f)`）により左右まつげ・上瞼・視線が対称・自然。`smug` や `pout+gaze` でも視線方向一致。 | `board_android15_emotions18.png`, `board_android15_before_after_p0.png` |
| **4. 首の切断・狐耳の二重化** | **解消** — `earErasePolys` による元耳消去＋可動 2×2 耳メッシュで二重耳 0。`P17-FIX-02/03` により静止時・通常傾きの首・肩・リボン境界も自然接続。 | `board_android15_before_after_p0.png` |
| **5. 別キャラクター交換時の顔・身体破綻** | **解消** — 256×384・耳なし・丸口の `aurora_pixel` を共通 `Stage4CharacterRenderer` ＋ `AndroidCharacterCanvas` で描画。首透明ギャップ **0 px**（自動ピクセル検査通過）、顔パーツ位置・瞬き・傾き正常。 | `engawa/quality/phase17/boards/board_android15_packs_and_legacy.png` |
| **6. 感情遷移・余韻の毎フレーム初期化** | **解消** — `PortableCharacterController` は状態変化時のみ `setEmotion` を呼び、18 感情遷移・余韻・口パク保護を維持。 | `Phase17AndroidCanvasVerificationDeviceTest`, `PortableControllerRecoveryTest` |

---

## 3. 全網羅確認（18 感情 / 53 動作 / LEGACY / `aurora_pixel` / 実 Canvas 描画速度）

出典: `engawa/quality/phase17/android_canvas_metrics.json`（Android 15 API 35 エミュレーター実測）

| 項目 | 実測値 |
|---|---|
| 18 感情（`itako` 実 Android Canvas） | **18 / 18 成功**（全感情メッシュ反転 0、非透過画素 > 20,000 px、全 18 枚をボード目視確認） |
| 既存 53 動作＋発話口パク（`itako` 実 Android Canvas） | **53 / 53 成功**（メッシュ反転 **0**、口パク欠落 **0**、ビットマップ読込失敗 **0**） |
| `aurora_pixel` パック交換（7 ポーズ実 Android Canvas） | **7 / 7 成功**（首透明ギャップ **0 px**、ビットマップ読込失敗 **0**、耳メッシュ 0） |
| `LEGACY` (`WebpMascot`) 4 表情（実 Android Canvas） | **4 / 4 成功**（`idle`, `happy`, `surprise`, `pout` 正常描画・ロールバック経路確認） |
| `clipPath` 呼び出し数（1 フレーム） | 旧 `clipPath` 方式 **61 回** → `drawBitmapMesh` 方式 **13 回**（**78.7% 削減**）＋ `drawBitmapMesh` **3 回** |
| クロップ領域キャッシュ | ヒット **987** / ミス **3**（**99.7% ヒット率**） |
| 実 Android 15 Canvas 512×512 描画時間（`clipPath` 方式） | p50 **9.000 ms** / p95 **11.137 ms** / p99 **11.540 ms** |
| 実 Android 15 Canvas 512×512 描画時間（`drawBitmapMesh` 方式） | p50 **5.183 ms** / p95 **6.596 ms** / p99 **6.806 ms**（60fps 予算 16.67 ms 以内、p50 **42.4% 高速化**） |
| 実 Android 15 Canvas 512×512 描画時間（低電力モード） | p50 **5.383 ms** / p95 **7.266 ms** / p99 **7.872 ms** |
| 検証プロセス Total PSS | **55,140 kB**（約 53.8 MiB） |

---

## 4. Phase 5 共同鑑賞デモ 5 場面（実 Android 15 Canvas 動画）

5 場面すべてを Android 15 エミュレーターの実際の `android.graphics.Canvas` で各 90 フレーム（10fps = 9.0 秒）描画し、MP4 / GIF とキーフレーム比較ボードを生成・目視確認しました。会話文はすべてモックであり、画面内に `[モック会話]` または `[沈黙・非言語反応のみ]` を明記しています。

| # | シナリオ | 表現設計（沈黙・非言語重視） | 生成物（`engawa/quality/phase17/demos/`） |
|---|---|---|---|
| 1 | ゲームでの逆転勝利とツッコミ | 緊張（無言）→ 驚き（無言）→ 大逆転歓喜 `[モック会話]` → ツッコミ `[モック会話]` | `01_game_comeback_tsukkomi.mp4` (136 KB) / `.gif` (839 KB) |
| 2 | アニメ・YouTube の共同鑑賞 | 静かな見入り（無言）→ 気づき・息呑み（無言）→ 感動の一言 `[モック会話]` → 余韻（無言） | `02_anime_youtube_coview.mp4` (135 KB) / `.gif` (830 KB) |
| 3 | X で面白い投稿を見たときの反応 | 閲覧視線（無言）→ 笑い堪え（無言）→ 短いツッコミ `[モック会話]` → 微笑み余韻（無言） | `03_x_funny_post_reaction.mp4` (123 KB) / `.gif` (832 KB) |
| 4 | ネットサーフィン中の考察・関連記憶 | 視線追従・考察（無言）→ 想起 `[モック会話]` → 頷き静観（無言） | `04_web_surfing_insight_memory.mp4` (157 KB) / `.gif` (870 KB) |
| 5 | 勉強中の静かな見守り | **全編 100% 無言**（呼吸・瞬き・穏やかな視線・静かな頷きのみ） | `05_study_quiet_watch.mp4` (153 KB) / `.gif` (864 KB) |

### 証跡ボード一覧（すべて `read_file` で目視確認済み）
- `engawa/quality/phase17/boards/board_android15_before_after_p0.png`
- `engawa/quality/phase17/boards/board_android15_emotions18.png`
- `engawa/quality/phase17/boards/board_android15_packs_and_legacy.png`
- `engawa/quality/phase17/boards/board_android15_5demos_keyframes.png`
- `engawa/quality/phase17/android_canvas_metrics.json`
- `engawa/quality/phase17/demos_manifest.json`
