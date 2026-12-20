# Phase 1: 実描画品質検証レポート (`VISUAL_QUALITY_REPORT.md`)

- **検証対象**: `feature/portable-character-animation` (`5b66cfe`) の最新 Java 描画経路 `dev.engawa.anim.Stage4CharacterRenderer` + `PortableCharacterController` + `CharacterPackLoader`
- **比較参照**: Stage 4 研究版 JS レンダラー (`4b6988a` `IMPROVED_RENDERER/engine_stage4.js`) および原画 (`engawa/app/src/main/assets/characters/itako/`)
- **検証方法**:
  1. `5b66cfe` の JVM 単体テスト全実行（`:app:testDebugUnitTest`）→ **133 クラス / 712 テスト全成功（失敗 0・エラー 0・スキップ 0）** を再現確認。
  2. `AndroidCharacterCanvas.java` と同一の `CanvasAdapter` 契約を実装したピクセル厳密 Java2D ハーネス (`harness/Java2dVisualQaRunner.java`) で **`Stage4CharacterRenderer.java` を無改変のまま実画素レンダリング**し、出力 PNG/GIF ボードをすべて直接目視確認（`VISUAL_QA_BOARDS/01〜02_*.png`, `phase1_2_5b66cfe_actual_qa.gif`）。
- **品質凍結遵守**: `QUALITY_FREEZE.md` に従い、`engawa/` の製品コード・原画は 1 バイトも変更していない。

---

## 1. 重大結論：「712 テスト全成功」と「実描画品質」の深刻な乖離

`5b66cfe` の 712 JVM テストはモック `CanvasAdapter`（描画命令の回数・有限値・メッシュ面積比のみ）を検証しており、**実際のピクセル合成結果を 1 枚も目視検証していなかった**。今回、Java2D により `Stage4CharacterRenderer.java` の実描画を可視化した結果、**そのままでは製品公開不可レベルの視覚破綻（P0 重大不具合 5 件）**が確定した。

---

## 2. 項目別 実描画 QA 結果（目視＋計測）

| 検証項目 | 判定 | 実描画での確認事実（証跡画像） | 原因箇所（`5b66cfe` コード） |
|---|---|---|---|
| **1. 表情の連続性** | **FAIL (P0)** | 表情ごとに `baseTex`（焼き込み済み原画）を丸ごと差し替えた上で、プロシージャルの目・眉・口を上から重ね描きしているため、**二重目・二重眉・二重口**が発生（`01_phase1_itako_actual_renders.png` 全表情）。さらに `PortableCharacterController.styleFor()` が `angry`/`pout`/`smug`/`confused`/`excited`/`laugh_big`/`shy` をすべて `"idle"` に潰す | `Stage4CharacterRenderer.java:50, 116, 296-405` / `PortableCharacterController.java:137-148` |
| **2. 前髪・眉・まつげ・耳・口元** | **FAIL (P0)** | ① `drawOrder` が `bangs → brows → eyes` の順のため、**眉と目が前髪の上に浮く**。<br/>② `drawEyes` の `strokeQuad(-18.5f, outer..., 17.5f, inner...)` が左右ミラー (`* d`) を忘れており、**左右のまつげが同じ方向に傾く**（`02_phase1_defect_zooms_and_veranda.png` 左上 `angry`）。<br/>③ `iris` 描画にソケットクリップがなく、サイズも `24 * 0.52 = 12.5px` と原画の半分で二重瞳化。<br/>④ `head` が静的狐耳付き原画をそのまま描くため、回転耳メッシュと重なり**狐耳が二重化**（`02` 中央上） | `itako/rig.json:122-130` / `Stage4CharacterRenderer.java:111-125, 324-342` |
| **3. 頭部と胴体の接続** | **FAIL (P0)** | Stage 4 研究残存課題 `S4-RES-01` が **さらに悪化して残存**。`clipRect(0, 0, bw, neckY + bh*0.012)` が頭回転座標系の中で適用されるため、11°傾げた際に**赤い髪飾りと長い側頭髪を斜めに真っ二つへ切断するギロチン段差**が発生（`02` 中央上 `tilt zoom`） | `Stage4CharacterRenderer.java:104-117` |
| **4. 瞬き・呼吸・視線** | **FAIL (P0)** | 瞬き全閉 (`blink=1.0`) でも、下地の `baseTex` の開いた赤い瞳が消されていないため、**閉じた線の奥から目が見開いたまま透ける**（`01` 左下 `blink closed`）。呼吸・視線移動自体は滑らかだが、眼球クリップ欠如のため大きく視線を振ると白目からはみ出す | `Stage4CharacterRenderer.java:116, 324-338` |
| **5. 発話口パク** | **FAIL (P1)** | 口パク保護ロジック自体は 0 欠落だが、焼き込み済みの口（例：`pout` のへの字口や `happy` の笑顔口）を消さずにプロシージャル発話口を重ねるため**二重口**になる（`02` 右上 `pout+speak`） | `Stage4CharacterRenderer.java:374-405` |
| **6. 身体動作の切替・大きな感情変化** | **PASS (運動)** / **FAIL (描画)** | Stage 4 の `ConstrainedSpring` 導入により 53×53 の運動・足元接地 (`maxFootDrift=0px` in mesh) と三角形反転 0 は正常継承。ただし上記の頭部クリップ段差・二重耳が大きな動作ほど顕著になる | `CharacterRigState.java` / `Stage4CharacterRenderer.java:111-117` |
| **7. 長時間待機ループ (30分)** | **PASS** | 30分（54,000 フレーム @ 30fps）で全値有限・異常ドリフト 0・瞬き 532 回（平均間隔 **3.38 秒**）と時間系は極めて安定 | `qa_runner_metrics.json` (`longIdle30m`) |
| **8. 拡大・縮小時の描画 (0.5×/1×/1.5×)** | **PARTIAL** | アスペクト比維持 (`Math.min(width/bw, height/bh)`) は正常。256px 縮小時は線画ジャギー軽微だが、768px 拡大時は二重目・二重口・ギロチン段差がより目立つ | `phase1_itako/scale_{256,768}.png` |
| **9. 背景との色・アルファ合成** | **PARTIAL** | `AlphaDefringe` により暗背景（縁側・夜）の白縁は軽減されたが、`veranda_day.webp`（明るい桜＋白座布団）上に白い着物のイタコを置くと足元接地影がなく視認性が落ちる（`02` 下段）。また既存の `after_05_night_veranda.png`（レガシー読書ポーズ）では右耳先端に白縁が残存 | `AlphaDefringe.java` / `02_phase1_defect_zooms_and_veranda.png` |

---

## 3. Stage 4 研究版 (`4b6988a`) との比較総括
- Stage 4 研究版 (`4b6988a` JS) では **① `headNoEars` による静的耳の事前除去、② `SAFE_FACE_PATH` グラデによる焼き込み目・眉・口の消去、③ `eyes → bangs → brows` の正しい遮蔽順、④ 眼球ソケットクリップ** を実装していた。
- `5b66cfe` への Java 移植時に、**「原画を消さずに上から重ねる (`preserveOriginalFace=true` の誤解釈)」＋「`headNoEars` の省略」＋「`drawOrder` 順序逆転」** が持ち込まれたことが、Phase 1 で発見された P0 視覚破綻の根本原因である。
