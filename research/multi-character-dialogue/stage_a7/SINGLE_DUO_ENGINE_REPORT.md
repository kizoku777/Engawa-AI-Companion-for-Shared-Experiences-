# SINGLE_DUO_ENGINE_REPORT — Stage A7 1人・2人共通会話エンジン

- 生成モデル: `opencode-go/deepseek-v4.1-flash`（T3/OpenCode Go既存契約の隔離セッション。**直接有料DeepSeek APIは0回/$0**）
- シーン: 100（single/duo各50、9ゲームジャンル+日常+静かな場面）
- 実行状態: 完了、評価行数=920、重複無視=41、ルール失敗ケース=450、計測トークン=1653888
- 追加探索 I〜L: I(n=30), J(n=30), K(n=30), L(n=30)
- 共通化方式: 同一スキーマ `{"lines":[{"speaker":"A|B","text":"..."}]}`、同一厳格パーサ、同一ルール評価。`mode=single`では話者Aのみ許可、`mode=duo`ではA/Bを許可。プロンプト共通部分は同一で、モード別指示だけを切替。
- 既存エンジン対応: MODE1（1人+ユーザー）/MODE2（2人自発掛け合い）/MODE3（2人+ユーザー）/MODE4（共同鑑賞・実況）/MODE5（静観・非言語）を、`MultiSpeakerStreamParser`/`LookaheadQueue`/`SemanticDeltaReplanner`/`T3ExpressionBridge`（IC-001）と接続可能な形に整理。Android側の実時間検証は未実施。

## モード別実測（ルール検証）
### single（n=460）

- strict 70.7% / timeout 0.4% / 平均発言数 2.25 / ルールスコア 65.16
- A: strict 66.0%, 複数行率 100.0%, 両話者率 -, score 61.58, tokens/call 1907.5
- B: strict 74.0%, 複数行率 100.0%, 両話者率 -, score 67.96, tokens/call 1699.1
- C: strict 72.0%, 複数行率 100.0%, 両話者率 -, score 66.48, tokens/call 1849.8
- D: strict 68.0%, 複数行率 100.0%, 両話者率 -, score 64.2, tokens/call 1529.0
- E: strict 74.0%, 複数行率 100.0%, 両話者率 -, score 68.02, tokens/call 1722.6
- F: strict 64.0%, 複数行率 100.0%, 両話者率 -, score 59.68, tokens/call 1636.0
- G: strict 78.0%, 複数行率 100.0%, 両話者率 -, score 71.46, tokens/call 1703.7
- H: strict 68.0%, 複数行率 88.2%, 両話者率 -, score 62.06, tokens/call 1842.3
- I: strict 86.7%, 複数行率 92.3%, 両話者率 -, score 77.47, tokens/call 2065.6
- J: strict 60.0%, 複数行率 100.0%, 両話者率 -, score 53, tokens/call 2081.3
- K: strict 80.0%, 複数行率 100.0%, 両話者率 -, score 75.93, tokens/call 2029.9
- L: strict 60.0%, 複数行率 100.0%, 両話者率 -, score 53.73, tokens/call 1890.3
### duo（n=460）

- strict 69.3% / timeout 0.7% / 平均発言数 2.44 / ルールスコア 65.35
- A: strict 72.0%, 複数行率 100.0%, 両話者率 100.0%, score 67.18, tokens/call 1727.5
- B: strict 70.0%, 複数行率 100.0%, 両話者率 100.0%, score 66.54, tokens/call 1518.5
- C: strict 58.0%, 複数行率 100.0%, 両話者率 100.0%, score 55.4, tokens/call 2123.9
- D: strict 80.0%, 複数行率 100.0%, 両話者率 100.0%, score 76.3, tokens/call 1916.3
- E: strict 72.0%, 複数行率 100.0%, 両話者率 100.0%, score 67.8, tokens/call 1932.7
- F: strict 72.0%, 複数行率 100.0%, 両話者率 100.0%, score 68.52, tokens/call 1653.5
- G: strict 72.0%, 複数行率 100.0%, 両話者率 100.0%, score 66.86, tokens/call 1748.6
- H: strict 64.0%, 複数行率 100.0%, 両話者率 100.0%, score 58.98, tokens/call 1501.6
- I: strict 66.7%, 複数行率 100.0%, 両話者率 100.0%, score 61.07, tokens/call 1919.5
- J: strict 66.7%, 複数行率 100.0%, 両話者率 100.0%, score 65.07, tokens/call 2204.7
- K: strict 53.3%, 複数行率 100.0%, 両話者率 100.0%, score 49.53, tokens/call 2652.2
- L: strict 73.3%, 複数行率 100.0%, 両話者率 100.0%, score 69.93, tokens/call 2040.3

## 共通エンジンとしての観察
- 1人・2人で同じJSON schema・パーサ・評価を共有できることを実データで確認（`single_duo_engine.*.schema_compatible_common_parser=true`）。
- 1人モードは話者混入を防ぐA固定制約が重要。2人モードは両話者出現・話者交代・画面/ユーザー反応の両立が課題。
- 同一生成内で複数発言を出す方式（G/H/L等）は、1回のAPI呼び出しで複数表示できる反面、strict失敗・空出力・タイムアウトのコストが大きい。本番は端末側の判断モデルで必要時のみ呼び出す設計が妥当（GPU研究と接続）。
- 既存Lookahead/再計画との整合: 確定表示のみ表情同期、破棄先読みでは状態変更なし（IC-001維持）。先読みの有効期限・取消は `LONG_SESSION_REPORT.md` の加速シミュレーション参照。
- 未検証: Android実機E2E、直接API実時間、マイク/音声割込み、PSD表情同期の実機回帰（UNVERIFIED）。
