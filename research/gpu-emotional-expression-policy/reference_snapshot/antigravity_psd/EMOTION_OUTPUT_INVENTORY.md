# Engawa 感情出力・非言語反応・PSDプリセット一覧（Phase A）

ソースコード直接確認に基づく、全モジュールの語彙・数値範囲・持続時間・原因/対象フィールドの棚卸し。

## 1. 感情・機嫌出力モジュール

### 1.1 `Appraisal.java`（7印象次元 → Feeling）
- **印象次元（0..6）**: `LIKE`, `WARY`, `TRUST`, `SYMPATHY`, `INTEREST`, `ANGER`, `DISAPPOINT`
- **出力型**: `Feeling(event, label, intensity[0..1], target(entityId), targetName, reason)`
- **生成イベント種別**: `win`（喜び/痛快）, `relief`（安堵/納得）, `surprise`（驚き）, `disappointed`（失望）, `angry`（怒り/悔しさ）, `worry`（心配）, `sad`（悲しみ）
- **派生量**: `valence() ∈ [-1, 1]`, `arousal() ∈ [0.2, 0.95]`

### 1.2 `OccAppraisal.java`（17種OCC感情）
- **感情一覧**: `joy`, `distress`, `hope`, `fear`, `satisfaction`, `disappointment`, `relief`, `fear_confirmed`, `gratitude`, `anger`, `pride`, `shame`, `admiration`, `reproach`, `love`, `hate`, `surprise`
- **出力型**: `Reading(evidenceId, dominant, person, emotions[0..1.25], intensity, valence[-1..1], arousal[0..1], confidence[0..1], expectationGap, surprise, foreshadowPayoff, predictionHit, predictionMiss, correction, at)`
- **減衰**: `HALF_LIFE_MS = 45分`（`decayed()`、閾値 `0.08` 未満は `neutral`）
- **特記**: `surprise` はメタ認知増幅器として定義（他感情を置き換えずに併存）

### 1.3 `Mood.java` & `MiruEmotionDynamics.java`
- **長期機嫌 10次元（0..1）**: `joy`, `curiosity`, `calmness`, `energy`, `concern`, `concentration`, `affection`, `boredom`, `sleepiness`, `relaxation`
- **基準値（BASE）**: `[0.48, 0.62, 0.68, 0.52, 0.24, 0.48, 0.48, 0.15, 0.25, 0.55]`
- **時定数倍率（DURATION）**: `[1.1, 0.9, 1.4, 1.5, 0.7, 0.6, 2.0, 1.0, 1.8, 1.2]` × `moodMinutes`（既定 30分）
- **瞬間感情ホールド時間**: `surprise`: 1800ms / `angry, disappointed`: 6000ms / `interesting, funny, pet`: 3200ms / `loss, sad`: 5500ms / その他: 4500ms（`0.85 + 0.3 * arousal` 倍率付き）
- **Miru慣性ダイナミクス**: `NEW_WEIGHT = 0.6`, `OLD_WEIGHT = 0.4`, `RESTING_AROUSAL = 0.2`, 減衰 `0.9^hours`（6分未満は保持）
- **出力 `expression()` 語彙**: `happy`, `laugh`, `angry`, `shy`, `tear`, `worry`, `pout`, `relaxed`, `surprise`, `sad`, `think`, `serious`, `sleep`, `idle`

### 1.4 `EmotionContinuity.java`（10次元連続感情＋余韻）
| 次元 | 日本語 | 半減期 | 競合優先度の目安 |
|---|---|---:|---|
| `JOY` | 喜び | 18,000 ms | `≥0.38` → `happy` / `≥0.70 && EXC≥0.45` → `laugh` |
| `SADNESS` | 悲しみ | 24,000 ms | `≥0.32` → `sad` / `EMPATHY≥0.34 && SAD≥0.18` → `tear` |
| `SURPRISE` | 驚き | 3,500 ms | `≥0.45` → `surprise` |
| `TENSE` | 緊張 | 12,000 ms | `≥0.45 && ≥0.8*JOY` → `worry`（or `surprise`） |
| `RELIEF` | 安心 | 16,000 ms | `≥0.42` → `happy`/`relaxed` |
| `CURIOSITY` | 好奇心 | 14,000 ms | `≥0.38` → `think` |
| `ANTICIPATION` | 期待 | 10,000 ms | `≥0.30` → `happy` |
| `CONFUSION` | 困惑 | 6,000 ms | `≥0.38` → `think` |
| `EMPATHY` | 共感 | 16,000 ms | `SADNESS` 併用で `tear` |
| `EXCITEMENT` | 興奮 | 12,000 ms | `≥0.50` → `happy`/`laugh` |
- **勝利後余韻（afterglow）**: 最大 45,000 ms（直前30秒以内の緊張 `priorTension` が高いほど喜び・安堵が増幅）

### 1.5 `AutonomyEmotion.java`（快・不快・覚醒＋6ドライブ）
- `valence/arousal`（fast affect）、`moodValence/moodArousal`（slow mood）、概日リズム `circadian(hour)`
- 6ドライブ: `curiosity`, `affinity`, `expression`, `reflection`, `serenity`, `fatigue`
- ユーザー感情の分離保持（1ティック遅延）: `userValence`, `userArousal`, `userDistress = max(0, -userV) * userA`

### 1.6 `SpeechBubbleStyle.java`（11種吹き出し感情）
`NORMAL` (0ms), `JOY` (90ms, 余韻900ms), `SURPRISE` (0ms, 余韻400ms), `SAD` (200ms, 余韻1200ms), `CONFUSED` (220ms, 余韻500ms), `INSIGHT` (260ms, 余韻1100ms), `EXASPERATED` (260ms, 余韻400ms), `TSUKKOMI` (180ms, 余韻500ms), `SHY` (220ms, 余韻800ms), `RECALL` (240ms, 余韻1600ms), `URGENT` (0ms, 余韻0ms)

### 1.7 `EmbodiedBody.java`（53種既存アニメーションID）
- **愛情/喜び**: `pet`, `win`, `laugh`, `music`, `victory`, `victory_comeback`, `victory_double_jump`, `laugh_shoulder`, `laugh_hard`, `dance`, `dance_excited`, `music_end`, `head_bob`, `pet_shy`, `ticklish`, `clap`
- **驚き/恐怖**: `surprise`, `startled`, `tense`, `scared_watch`, `hide_peek`, `trembling`, `nervous`, `tea_hot`, `lifted`
- **怒り/不満**: `angry`, `angry_big`, `frustrated`, `head_shake`, `lose`
- **悲しみ/共感**: `sad`, `cry`, `moved`, `emotional_silence`, `book_sad`
- **興味/考察**: `interesting`, `read`, `curious_lean`, `realization`, `explain`, `debate`, `nod`, `book_react`
- **休息/生活**: `sleep`, `tea`, `rest`, `walk`, `walk_left`, `stretch`, `idle_alive`, `sit_down`, `stand_up`, `look_around`

## 2. 利用可能な既存PSD立ち絵プリセット一覧（18種・改変禁止）

| # | キー | 名称 | レイヤー構成 | モーション | まばたき | 推奨意味ロール |
|---|---|---|---|---|---|---|
| ① | `normal_open` | 通常（口開き） | 目1 口17 眉1 | `talk` | 可 | `neutral_talk` |
| ② | `normal_close` | 通常（口とじ） | 目1 口8 眉1 | `idle` | 可 | `neutral_idle` / 棄権・静観 |
| ③ | `smile_small` | 笑顔小 | 目16 口16 眉2 | `gentle_bounce` | 不可 | `gentle_smile` |
| ④ | `normal2_open` | 通常２（目とじ口開き） | 目11 口16 眉1 | `talk_calm` | 不可 | `calm_talk` / 優しい共感発話 |
| ⑤ | `normal2_close` | 表情２（目とじ口とじ） | 目11 口8 眉1 | `idle_slow` | 不可 | `calm_empathy` / 思案・まばたき・静観 |
| ⑥ | `surprise` | びっくり | 目19 口15 眉8 | `jump` | 不可 | `surprise_mild` |
| ⑦ | `shy_happy` | 照れ＋嬉しい | 目6 口15 眉8 +照れ | `shy_sway` | 不可 | `shy_happy` |
| ⑧ | `big_smile` | 大笑顔（やったー） | 目16 口2 眉2 +頬 | `hop_happy` | 不可 | `joy_peak` |
| ⑨ | `sparkle_excited` | キラキラ（注目・興奮） | 目8 口17 眉2 +emo1 | `lean_in` | 不可 | `excited_focus` |
| ⑩ | `smug_cat` | ドヤ顔（ふふん） | 目9 口12 眉9 | `smug_nod` | 不可 | `smug_playful` |
| ⑪ | `jito_tsukkomi` | ジト目（ツッコミ） | 目10 口9 眉4 | `tilt_side` | 不可 | `tsukkomi_dry` |
| ⑫ | `angry_shout` | 怒り・ぷんぷん | 目9 口10 眉6 +emo6 | `angry_shake` | 不可 | `angry_firm` |
| ⑬ | `question` | 疑問（はてな？） | 目17 口18 眉9 +emo4 | `question_tilt` | 不可 | `question_curious` |
| ⑭ | `confused` | 混乱（？？？） | 目4 口7 眉3 +emo7 | `wobble` | 不可 | `confused_chaos` |
| ⑮ | `sweat_panic` | 焦り・冷や汗 | 目12 口7 眉3 +汗 +emo3 | `panic_shiver` | 不可 | `panic_sweat` |
| ⑯ | `shock_scream` | 絶叫ショック（！？） | 目19 口13 眉8 +汗 +emo5 | `big_shock` | 不可 | `shock_peak` |
| ⑰ | `sleepy_calm` | ほわわ・眠い | 目5 口14 眉1 | `slow_drift` | 不可 | `sleepy_relaxed` |
| ⑱ | `wink_giggle` | くすくす（爆笑） | 目6 口19 眉2 +頬 | `laugh_bounce` | 不可 | `giggle_laugh` |

### 明確な表現ギャップ（フォールバック設計が必要な領域）
既存18種に**専用「号泣・強い悲しみ」差分は存在しない**（将来の別PSDパックでは拡張可能）。そのため本研究では：
- **深い悲しみ・共感・慰め・喪失**: 絶対に笑顔やパニックを出さず、`normal2_close`（無言・静かな余韻、`idle_slow`）または `normal2_open`（寄り添う発話、`talk_calm`）へ安全フォールバックする。
- **不確実・証拠矛盾・棄権**: `normal_close`（静観、`idle`）または `normal2_close`（思案、`idle_slow`）へ安全フォールバックする。
- **勉強・読書中の静観**: `normal_close` / `normal2_close`（通知的な過剰反応なし）。
