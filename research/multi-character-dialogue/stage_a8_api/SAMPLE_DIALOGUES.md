# SAMPLE_DIALOGUES — 直接DeepSeek API 実生成サンプル（Stage A8-API）

- 注意: 以下は直接DeepSeek API `deepseek-flash`（non-thinking）の実生成出力です。固定台本ではありません。入力は自作合成シナリオのみで、未来画面イベントを含みません。

### V: アクション敵接近 (duo)（smoke_01_v_json_action_duo）
- 画面観測: 巨大な敵が目の前に迫り、画面中央に赤い警告が出ている。残りHP28、弾薬3。
- ユーザー発言: None
- 出力（実API生成）:
```
{"lines":[{"speaker":"A","text":"ちょっ、デカいのが来た！"},{"speaker":"B","text":"あと3発。当てるしかないね。"}]}
```

### Y: ユーザー質問 (duo)（pc_a8_user_question_duo_Y）
- 画面観測: 洞窟の奥に光る宝箱がある。周囲に罠の気配はない。
- ユーザー発言: あの箱、開けても大丈夫かな？
- 出力（実API生成）:
```
{"lines":[{"speaker":"A","text":"光ってるけど、罠の気配はないよ！"},{"speaker":"B","text":"なら開けてみようか。"}]}
```

### V: ユーザー冗談 (single)（pc_a8_user_joke_single_V）
- 画面観測: キャラクターが崖にぶら下がっている。HPは残り1。
- ユーザー発言: 余裕余裕、余裕じゃんｗ
- 出力（実API生成）:
```
{"lines":[{"speaker":"A","text":"余裕じゃん、って言ってるけどさ。"},{"speaker":"A","text":"崖が余裕を食べ尽くした顔してる。"},{"speaker":"A","text":"HP1は心の余裕ゼロって意味だよ。"}]}
```

### V: ユーザー中断 (duo)（pc_a8_user_interruption_duo_V）
- 画面観測: 敵の弾幕が激しく飛び交っている。HPは40。
- ユーザー発言: ごめん、ちょっと待って。今は止めよう
- 出力（実API生成）:
```
{"lines":[{"speaker":"A","text":"了解、一旦止めるね。"},{"speaker":"B","text":"HP40、弾幕も増えてる。"}]}
```

### D: ボス勝利 (single)（pc_a8_boss_victory_single_D）
- 画面観測: 巨大なボスが倒れて画面にVICTORYの文字。獲得経験値4500、残りHP12。
- ユーザー発言: None
- 出力（実API生成）:
```
{"lines":[{"speaker":"A","text":"VICTORYだ。やっと倒れたね。"},{"speaker":"A","text":"経験値4500、結構もらえた。"},{"speaker":"A","text":"でもHP12。あと一撃だったかも。"},{"speaker":"A","text":"前に二人で倒した時も、ぎりぎりだったね。"}]}
```

### G: 静かな鑑賞 (single)（pc_a8_quiet_viewing_single_G）
- 画面観測: 静かな湖のほとり。水面に月が映っている。
- ユーザー発言: None
- 出力（実API生成）:
```
{"lines":[{"speaker":"A","text":"月が揺れてる。"},{"speaker":"A","text":"風、まだ弱いね。"}]}
```

