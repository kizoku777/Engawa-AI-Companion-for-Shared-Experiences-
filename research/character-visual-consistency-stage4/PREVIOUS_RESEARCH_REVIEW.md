# Phase 0: 過去研究の継承レビュー（Stage 1〜3 および Animation Engine V1/V2）

- 対象リポジトリ: `Engawa-AI-Companion-for-Shared-Experiences-`
- 本研究ブランチ: `research/character-visual-consistency-stage4`（基点: `feature/character-animation-engine-v2` `90c312c0817293c8639f3531fbe79bbc617097be`）
- 参照コミット: Stage 1 (`ea30874`), Stage 2 (`0e66a13`), Stage 3 (`c68478f`), Engine V1 (`6cfc0c4`), Engine V2 (`90c312c`), Embodied Lab (`d186021`), Phase 14 (`9b9745e`)

---

## 1. Stage 1〜3 および V1/V2 の全体整理

| 段階 | 固定コミット | 評価方法 | 確認された問題 | 改善済みの問題 | 未解決の問題 |
|---|---|---|---|---|---|
| **Stage 1** (`character-visual-consistency-lab`) | `ea30874` | 159枚のメタデータ監査（`assets.csv`, `triage.csv`, `cuts.csv`）、8表情の静止校正、`proof_metrics.json`（対象領域外画素変化=0検査） | ① 表情間で顔以外の領域が 39k〜53k px 変化（別人化・体格ズレ）<br/>② `WebpMascot` の存在しない `blink_overlay` 参照と半透明クロスフェード二重像<br/>③ 論理アンカー `(256, 486)` と実足元中央 `(309, 487)` の 53px ズレ | `idle.webp` を共通顔土台とする基準選定、領域外画素変化=0 の静止証明、53動作/54定義の棚卸し | 目元相関 0.4815・赤紫面積誤差 181px と原画質感の喪失、動的連続フレーム未検証 |
| **Stage 2** (`stage2/`) | `0e66a13` | 27表情の単体 HTML (`Engawa-Stage2.html`)、13値スタイル補間 (`portrait.js`)、5表情比較 (`focus.png`)・27表情一覧 (`all.png`)、`registration.csv` | ① 発話時の全身切替（`MascotTrack`）と二重虹彩<br/>② 53動作のうち正面表情のみは 7定義（72/190参照）、残り118参照は遮蔽・横顔・画面端<br/>③ `renderer.patch` 単独適用で瞬き・口パク・視線が停止する副作用 | 27表情の連続パラメータ化（13値）、通常閉眼 vs 笑顔閉眼の分離、発話口と感情口角の両立（静止画）、`curious` 原画虹彩の流用 | 平坦な肌色塗潰し（`#fee8dd`）、原画目元相関 0.4225、輪郭線の均一化、時間軸・連続動画なし |
| **Stage 3** (`stage3/`) | `c68478f` | 4方式比較（原画/S1/S2/TextureProof、`summary.csv`）、`TextureProof.java`（7×6上顔60三角形＋3×3口8三角形の逆写像＋双線形補間）、Java 負荷計測 (`timing.csv`)、7,200点時間ログ監査 (`trace_audit.csv`)、`ProofPolicy` | ① 原画に焼き込まれたまぶた・前髪・虹彩を一体変形するため、独立瞬き・眼球移動・前髪遮蔽が未検証<br/>② `sleepy`(.542)/`sleep`(.555)/`laugh`(.564) の再校正残存<br/>③ 静的登録のみで連続時間軸・動画なし | 原画目元相関 **0.8825**、勾配誤差 0.2403、赤紫面積誤差 5.375px まで質感回復。Java 登録処理 p50 **0.476ms** / p95 **0.558ms** / p99 **0.773ms** | 連続描画・動画・独立した瞬き/視線/口/身体の同時制御・実機描画は未完 |
| **Engine V1** (`feature/character-animation-engine`) | `6cfc0c4` | 8チャンネル独立リアルタイム HTML、36秒デモ、53動作ブリッジ、Android Canvas 移植骨格（JDK 17 テスト） | 確認用 36秒 GIF が Python/Pillow 近似生成であり HTML 実描画と非同一。V2 の元となる描画欠陥を内包 | 8チャンネル独立制御・53動作の `RIG_CONTINUOUS`/`PASSTHROUGH_ORIGINAL` 分離の初期実現 | 層別合成・感情時間モデル・非言語ユーモア・実ブラウザ録画監査が未実装 |
| **Engine V2** (`feature/character-animation-engine-v2`) | `90c312c` | ヘッドレス Edge CDP による実ブラウザ描画キャプチャ、4デモ（34〜40s）、JVM 664テスト、JS 12テスト、Edge 性能計測（1.19〜1.44ms/frame） | **Stage 4 初期目視で重大描画欠陥を複数確認**：① `HAIR_MASK_PATH` 3重描画による前髪ゴースト ② 耳回転座標 `(228,178)/(374,178)` が実際の狐耳（`y=56..160`）ではなく側頭髪を丸く切抜いている ③ 回転支点 `(256,460)` が足元 `(309,487)` から 53px ズレて足が浮く ④ 頭部と胴体の独立関節なし ⑤ `emotionPower` 上限 1.5 による目・口のはみ出し ⑥ 顔移動時に固定マスクと衝突 ⑦ ユーモア表情の視認性不足 | 6段階感情モデル（20シナリオ）、10ユーモアルーティン、層別優先度、口パク保護、低電力/停止ライフサイクル、Phase 14 アダプタ骨格、実ブラウザ CDP 計測基盤 | **動的描画品質そのもの（原画質感・関節分離・耳/髪破綻修正・遷移/jerk検証・人間A/B評価）が未解決** |

---

## 2. 既存技術要素の継承インベントリ

- **既存ランドマーク・座標基準（512×512空間）**:
  - 基準原画: `webp512/expressions/idle.webp`
  - α≥128 外接矩形: `[146, 56]–[445, 487]`、足元中央: `(309, 487)`（公称アンカー `(256, 486)` は 53px 左偏り）
  - 顔基準点（Stage 2 `portrait.js`）: 左目 `(277, 227)`、右目 `(343, 223)`、左眉 `(274, 194)`、右眉 `(340, 194)`、鼻 `(316, 239)`、口 `(313, 253)`（Stage 3 口中心 `(314, 254)`）
  - Stage 3 `regions.csv`: 正面27表情の口採取箱 `x,y,w,h` と上顔シフト `dx,dy`
- **画像登録・メッシュ変形**:
  - Stage 3 `TextureProof.java`: 7×6 上顔グリッド（60三角形、反転拒否 `area<=0`）＋3×3 口グリッド（8三角形）の逆写像双線形補間
- **既存比較・計測コード**:
  - Stage 1 `audit.py` / `classify.py` / `check.py`、Stage 2 `qa.js` / `registration.py`、Stage 3 `metrics.py` / `compare.py` / `Audit.java`
  - Engine V2 `tools/cdp_client.mjs` / `tools/capture_demos.mjs` / `tools/bench_runtime.mjs` / `perf/CharacterAnimationPerf.java`

---

## 3. 静止画評価の限界と Stage 4 の重点方針

Stage 1〜3 は静止画の画素一致・相関・登録精度を確立したが、以下は原理的に捉えられなかった：
1. **時間連続性の破綻**: 遷移時の速度・加速度不連続（jerk）、瞬き・口パク・感情の同時衝突、3重前髪シフトによるちらつき。
2. **関節・支点の物理的違和感**: 足元からズレた単一回転支点による「板切れ揺れ」、側頭髪を丸く切り抜く誤座標の耳アニメーション。
3. **非言語コミュニケーションの伝わりやすさ**: ユーモア・呆れ・ツッコミ・緊張が、静止画1枚ではなく「間（pre/during/post）と視線・眉・耳・姿勢の連動」として実際に判別できるか。

したがって Stage 4 では、**全164素材の再監査（Phase 1）＋実ブラウザ実描画の動的定量監査（Phase 3〜5）＋原画保持・関節分離・制約付き補間による改善アルゴリズム実装と比較検証（Phase 6〜9）**を主軸とする。
