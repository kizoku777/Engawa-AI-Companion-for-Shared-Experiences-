# GAME_COMMENTARY_REPORT — Stage A7ゲーム実況

- 対象ゲームジャンル: action / management / strategy / survival / exploration / puzzle / rpg / sports / horror（9ジャンル）。日常・静かな場面は別集計。
- 入力検証: 各シナリオに `screen.observation`（画面観測）、`hud`、`recent_change`、`prior_context`、`history`、`user_utterance`、`personas`、`memories` を実際に含むことを `scripts/scenarios_a7.py` とデータで確認。未来イベントは入力に含めない。
- 実画面認識とシミュレータ正解情報の区別: 本実験の「画面観測」は合成シナリオの観測テキスト（実OCR/実画面認識ではない）。実画面認識は別途Android/OCR評価が必要（UNVERIFIED）。
- ゲームシーン評価（パイロット）:
| method | n | strict | score | lines | screen fit | user reply | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|
| ALL | 80 | 63.7% | 60.08 | 2.21 | 62.5% | 45.8% | 0.0% |
- 日常・静かな場面（比較）:
| method | n | strict | score | lines | screen fit | user reply | repeat |
|---|---:|---:|---:|---:|---:|---:|---:|
| ALL | 16 | 62.5% | 57.75 | 2.12 | 56.2% | 50.0% | 0.0% |
- 能力所見: D/G/E系は画面の具体的数値（HP55、酸素45%、残り3人、2-2等）や変化を拾い、失敗をユーモアに変える例（焦げた卵焼きの共有記憶）を確認。一方、画面にない未来の断定はルール上は検出されず（要独立評価）、HUD欠落・無関係語彙ループ対策として入力にHUDを明示し、評価でもscreen fitを計測。
- Stage A3の無関係語彙ループ・Stage A6のHUD欠落の再発防止: 入力にHUD/観測を必須化し、生成失敗ケースを `results/FAILURE_CASES.json` に保存。実ゲーム画面での検証は未実施（UNVERIFIED）。
- 長時間実況: 10/30/60/180分の実時間・仮想時間試験は未完了（次段、生成ログのシミュレーションは可能）。
