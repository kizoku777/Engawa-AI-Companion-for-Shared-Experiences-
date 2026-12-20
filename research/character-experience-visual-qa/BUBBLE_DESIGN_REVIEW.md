# Phase 4-B: 吹き出し設計・演出レビュー (`BUBBLE_DESIGN_REVIEW.md`)

- **対象**: `SpeechBubbleStyle.java` / `SpeechBubbleView.java` / `SpeechExpressionDirector.java`（`feature/immersive-veranda-ux`）および `MuseOverlay.java`（`5b66cfe`）
- **実画面証跡**: `after_09_bubble_{tsukkomi,surprise,insight_collapsed,insight_expanded,joy,sad,urgent}.png`

---

## 1. 観点別レビュー

| 項目 | 現状評価 | 確認事実 | 品質凍結解除後の改善ポイント |
|---|---|---|---|
| **通常・驚き・ツッコミ・内的考察の区別** | **高** | 左端カラーバー＋記号ラベル（`› ちょっと！` 紅、`! びっくり` 琥珀、`✦ 考察` 紫、`▲ お知らせ`、`♪ わくわく`）により、色覚に依存せず一目で役割が判別できる | 良好（既存方針を維持） |
| **文字の読みやすさ** | **高** | 11 感情 × 5 時間帯 = 55 通りすべて WCAG 2.1 AA（≥ 4.5:1）。長文の無断切捨てを廃止し「全文を読む / たたむ」と「履歴」を提供。旧来の 42〜75ms/字の遅いタイピング演出を廃止し 100〜260ms フェードへ改善済み | 200% フォントスケール時のボタン行折り返しを実機確認する |
| **画面遮蔽** | **中（要調整）** | `MuseOverlay` は吹き出し Y 座標を画面上部 72% 以内へクランプし下部字幕帯・ゲームパッドを回避。ただし **`after_09_bubble_insight_collapsed.png` は幅約 82% × 高さ約 25% を占有**しており、ゲーム・動画の他アプリ上オーバーレイでは少し圧迫感がある | 縁側ホーム内（広め OK）と他アプリ常駐オーバーレイ（最大幅 ~68%・初期 2〜3 行コンパクト表示＋展開）で密度を分けることを推奨 |
| **表示時間** | **良** | 短文 4.2〜6.5 秒、長文最大 26 秒、展開中は自動消去停止、スワイプで即時消去 | 実機動画視聴中に「読み終える前に消えないか／長すぎないか」を人間評価で調整 |
| **同時発話・連続発話** | **良〜要注意** | `SpeechExpressionDirector` の `generation` フェンスで停止後・ユーザー発話中の遅延到着は確実に棄却。一方、連続発話が短い間隔で続いた際に前メッセージを上書きする瞬間、ユーザーが途中まで読んでいた文を見失うリスクがある（`履歴` タップで補完可能） | 連続発話時に最小滞留時間（例 1.8 秒）または小さな「前の発言」切り替え導線があると親切 |
| **感情と吹き出し演出の整合性** | **FAIL (P1)** | **`after_09_bubble_tsukkomi.png`（「ちょっと待って、今の完全に罠でしたわよ〜！」）と `after_09_bubble_surprise.png`（「えっ！？今の伏線、そこだったんですの！？」）の両方で、キャラクターの顔が穏やかな `idle` 微笑みのまま固定**されており、吹き出しのテンションと表情が完全にズレている。加えて `5b66cfe` の `PortableCharacterController.styleFor()` が `pout`/`angry`/`smug`/`confused` を `idle` に潰しているため、portable 経路でも同じズレが再発する | `SpeechExpressionDirector.EmbodiedUxCue` の感情トークンを欠落なく `CharacterRigState` へ直結し、`styleFor()` のホワイトリスト削減を撤廃する |
| **吹き出しアンカー整合（キャラ交換時）** | **FAIL (P1)** | `itako/rig.json` の `bubbleAnchor` が `(0.58, 0.26)`（額の中央、`03_phase2_itako_vs_aurora_swap.png` 黄丸）になっている。また `MuseOverlay` の実吹き出しレイアウトへまだ接続されていない | `itako` の `bubbleAnchor.y` を頭頂上（`0.06〜0.10` 付近）へ修正し、Phase 15 以降でキャラ交換時にアンカー連動させる |
| **微細表示ノイズ** | **軽微 (P2)** | `after_09_bubble_tsukkomi.png` / `surprise.png` の左上障子付近（`x≈55, y≈75`）に意図不明の小さな白点が表示されている | 描画元（`VerandaScene` パーティクルまたは未初期化 View）を確認 |
