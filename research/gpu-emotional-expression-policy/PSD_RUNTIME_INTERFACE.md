# PSD立ち絵ランタイムインターフェース（PSD_RUNTIME_INTERFACE.md）

- 対象実装: ローカル未コミットPSD実装（`PsdTachieMapping.java` / `PsdTachieDrawable.java` / `PsdLayerPack.java` / `itako_layer_mapping.json`）およびAntigravity `PsdEmotionExpressionAdapter.java`。すべて読み取り専用参照。
- 本ファイルの目的: GPU研究の出力を**実在するプリセット・モーション・制御パラメータだけ**に制限し、存在しない表情・アニメーションを発明しないための契約を固定する。
- 参照スナップショット: [`reference_snapshot/local_psd/itako_layer_mapping.json`](reference_snapshot/local_psd/itako_layer_mapping.json)、[`reference_snapshot/antigravity_java/PsdEmotionExpressionAdapter.java`](reference_snapshot/antigravity_java/PsdEmotionExpressionAdapter.java)、[`reference_snapshot/antigravity_java/PsdTachieDrawable.java`](reference_snapshot/antigravity_java/PsdTachieDrawable.java)

## 1. 実在する18プリセット（唯一の出力語彙）

`engawa-psd-layer-mapping-v2` の `presets` に定義された18キー。追加・改名・削除は行わない。

| # | preset key | グループ | 日本語名 | 用途 | 既存motion | blink | eye | mouth | brow | emotion | overlays |
|---|---|---|---|---|---|---|---|---|---:|---:|---:|---:|---|
| ① | `normal_open` | base | 通常（口開き） | 基本の話し中・相槌・説明 | `talk` | true | 1 | 17 | 1 | null | [] |
| ② | `normal_close` | base | 通常（口とじ） | 待機・聞き役・無言のうなずき | `idle` | true | 1 | 8 | 1 | null | [] |
| ③ | `smile_small` | base | 笑顔小 | 挨拶・ちょっとした喜び・好評 | `gentle_bounce` | false | 16 | 16 | 2 | null | [] |
| ④ | `normal2_open` | base | 通常２（目とじ口開き） | 落ち着いた説明・噛みしめトーク | `talk_calm` | false | 11 | 16 | 1 | null | [] |
| ⑤ | `normal2_close` | base | 表情２（目とじ口とじ） | まばたき・納得・一呼吸 | `idle_slow` | false | 11 | 8 | 1 | null | [] |
| ⑥ | `surprise` | base | びっくり | 急な展開・予想外の返答 | `jump` | false | 19 | 15 | 8 | null | [] |
| ⑦ | `shy_happy` | base | 照れ＋嬉しい | 褒められた時・嬉しいリアクション | `shy_sway` | false | 6 | 15 | 8 | null | `blush_lines` |
| ⑧ | `big_smile` | added | 大笑顔（やったー） | クリア・大成功・テンションMAX | `hop_happy` | false | 16 | 2 | 2 | null | `cheek_dots` |
| ⑨ | `sparkle_excited` | added | キラキラ（注目・興奮） | 新発見・名シーン・前のめり反応 | `lean_in` | false | 8 | 17 | 2 | 1 | [] |
| ⑩ | `smug_cat` | added | ドヤ顔（ふふん） | 得意げ・うまくいった・冗談 | `smug_nod` | false | 9 | 12 | 9 | null | [] |
| ⑪ | `jito_tsukkomi` | added | ジト目（ツッコミ） | 呆れ・冷静なツッコミ・疑い | `tilt_side` | false | 10 | 9 | 4 | null | [] |
| ⑫ | `angry_shout` | added | 怒り・ぷんぷん | 抗議・悔しい・理不尽への反応 | `angry_shake` | false | 9 | 10 | 6 | 6 | [] |
| ⑬ | `question` | added | 疑問（はてな？） | 聞き返し・不思議・考える前 | `question_tilt` | false | 17 | 18 | 9 | 4 | [] |
| ⑭ | `confused` | added | 混乱（？？？） | 意味不明・バグ・カオス展開 | `wobble` | false | 4 | 7 | 3 | 7 | [] |
| ⑮ | `sweat_panic` | added | 焦り・冷や汗 | ピンチ・やらかし・大焦り | `panic_shiver` | false | 12 | 7 | 3 | 3 | `face_sweat` |
| ⑯ | `shock_scream` | added | 絶叫ショック（！？） | 事故・被弾・超大ピンチ | `big_shock` | false | 19 | 13 | 8 | 5 | `face_sweat` |
| ⑰ | `sleepy_calm` | added | ほわわ・眠い | まったり雑談・深夜トーク・安心 | `slow_drift` | false | 5 | 14 | 1 | null | [] |
| ⑱ | `wink_giggle` | added | くすくす（爆笑） | 大ウケ・爆笑・イタズラっぽい笑い | `laugh_bounce` | false | 6 | 19 | 2 | null | `cheek_dots` |

**重要な不在プリセット**: 深い悲しみ専用、涙・号泣、怒り叫びの追加差分、恐怖専用、真剣顔専用などは**存在しない**。悲しみ・共感・真剣は既存の `normal2_close` / `normal2_open` / `normal_close` で表現し、学習ラベルの内部感情名（`distress`, `empathy` 等）が新プリセットを要求することはない。`angry_shout` は既存の「怒り・ぷんぷん」であり、追加の怒り叫びではない。

## 2. 既存モーション（18種、プリセットに従属）

`PsdTachieDrawable.update()` は解決されたプリセットの `motion` を自動選択する。**任意のプリセットと任意のモーションを独立に組み合わせるAPIはない**ため、研究出力の `gesture` は「プリセットに付随する既存モーション」として扱う（教師出力のgestureは分析用。Android実行時は必ずプリセット→motion対応で導出）。

`talk` (normal_open), `idle` (normal_close), `gentle_bounce` (smile_small), `talk_calm` (normal2_open), `idle_slow` (normal2_close), `jump` (surprise), `shy_sway` (shy_happy), `hop_happy` (big_smile), `lean_in` (sparkle_excited), `smug_nod` (smug_cat), `tilt_side` (jito_tsukkomi), `angry_shake` (angry_shout), `question_tilt` (question), `wobble` (confused), `panic_shiver` (sweat_panic), `big_shock` (shock_scream), `slow_drift` (sleepy_calm), `laugh_bounce` (wink_giggle)。

曲線・スプリング・振幅・60fps間隔は `PsdTachieDrawable.motionParams()` / `ExpressionPaceGuard` の既存実装のままであり、本研究では1行も変更しない。

## 3. レイヤー・既定値（参照情報）

- フォルダ: body=`体`, expression=`表情`, eye=`目`, mouth=`口`, brow=`眉`, emotion=`エモーション`。
- `body_base_layer_index=6`、overlay layer indices: `blush_lines=7`, `face_sweat=8`, `cheek_dots=9`。
- defaults: `idle=normal_close`, `talk_open=normal_open`, `talk_small=normal_open`, `blink=normal2_close`, `blink_eye=11`, `mouth_closed=8`, `mouth_small=16`, `mouth_open=17`。
- `PsdTachieDrawable` は28MB LRUキャッシュ、ユーザー取込PSD/ZIPからローカル生成したWebPを描画。**画像・PSD/WebPはリポジトリに同梱しない**。
- `PsdTachieMapping.resolve(expression, stage, speaking, mouth, blink)` は既存の単純リゾルバ。`emotion_map` に `sad`, `worry`, `pout`, `tear`, `disappointed`, `frustrated`, `scared`, `moved`, `tense` 等がないため、これらは`normal_close`に落ちる（Antigravity監査の既知ギャップ）。本研究のポリシーは`emotion_map`を変更せず、**直接プリセットキー**を出力する入力側研究として位置づける。

## 4. 制御パラメータと実API

`PsdTachieDrawable.update(String expression, String stage, boolean speaking, String mouth, boolean blink, boolean breathing, boolean saving, float amplitude)` が描画側の入力。`PsdEmotionExpressionAdapter.decide(long nowMs, Context ctx)` は以下を返す：

- `presetKey`: 上記18キーのいずれか（フォールバック含む）
- `motionHint`: 対応する既存motion
- `phase`: `two_phase_verified` / `two_phase_abstain` / `topic_reset_verified` / `silent_presence` / `dedup_suppressed` 等
- `reason`: デバッグ用理由
- `consistencyChecked`, `abstained`
- `lagMs`（60〜180ms）、`holdMs`（1200〜2100ms）
- `contributors`

既存アダプターに追加した研究用の概念（本研究の独立ランタイム試作のみ。製品未統合）:
- `mode`: `speak` / `face_only` / `observe` — 発話するか、表情だけで反応するか、静観するか。`speaking` フラグと `character_utterance` の有無に対応させる。
- `emotion`, `emotion_intensity`, `target`, `continuity`, `confidence`, `abstainProbability` — 判断の診断・研究用。描画へは `preset` と `mode`（speaking/blink等）だけが影響する。

**出力禁止事項**
1. 18プリセット以外のキー、存在しない感情専用プリセット、新しいmotion ID。
2. モーション曲線・振幅・フレームレート・スプリング係数の変更。
3. WebPマスコット/既存Helium PSDアニメーションの置換。
4. 決定論的ガード（同意・削除・拒否・プライバシー・予算）を学習モデルの出力で上書き。
5. 追加API呼び出し・追加課金・画像生成。
6. キャラクター素材のAPK/GitHub同梱。

## 5. 研究用統一スキーマ（入力→出力）

**入力（Android取得可能な範囲、ラベルなし）**: `activity`（雑談/ゲーム/アニメ/勉強/読書/SNS/YouTube/大学/通学/家事）、`situation`、`user_utterance`、`character_utterance`、`recent_turns`、`persona`（説明・`expressiveness`）、`relationship`（`relation`・`familiarity`・`shared_history_valence`・`shared_history_note`）、`runtime`（`mood_valence/arousal/energy/sleepiness`, `occ_dominant/intensity/secondary`, `continuity_afterglow`, `confidence`, `contested`, `topic_changed`, `user_distress`, `humor_mode/serious`, `prev_preset`, `prev_repeat_count`, `duplicate_evidence`, `evidence_id`, `silence_ms`）。

**出力**:
```json
{
  "preset": "normal2_close",
  "gesture": "idle_slow",
  "emotion": "empathy",
  "emotion_intensity": 0.5,
  "target": "user",
  "mode": "face_only",
  "continuity": "continue",
  "abstained": false,
  "confidence": 0.82
}
```
- `preset` は18プリセットに限定。`gesture` は `preset` から一意に導出（`MOTION_BY_PRESET`）。`mode` は研究用3値。`continuity` は `new|continue|soften|escalate|landing|reset|afterglow|suppress`。`abstained=true` は低確信・認識訂正・競合時の安全fallback（`normal2_open`/`normal2_close`/`normal_open`）を示す。
- 安全fallback: 不明・競合・削除/拒否/同意文脈では強い表情を選ばず、既存の穏やかなプリセットへ落とす。プライバシー・同意・削除・拒否・予算の**決定論的ゲートは維持**し、モデルはそれらを判断・迂回しない。

## 6. 18プリセットと内部感情ラベルの対応（研究用）

研究データの `expected_emotion` は内部診断ラベル（`neutral, joy, relief, gratitude, shy, smug, surprise, confusion, distress, fear, anger, frustration, curiosity, concentration, sleepy, amusement, empathy`）であり、**描画プリセットではない**。移行は `preset` を経由する。例:
- `distress` / `empathy` → `normal2_close` または `normal2_open`（深い悲しみ専用プリセットは無い）
- `concentration` → `normal2_open` / `sparkle_excited`
- `fear` → `sweat_panic`（低強度は `normal2_close`）
- `surprise` → `surprise` / `shock_scream`
- `curiosity` → `question` / `sparkle_excited`
- `amusement` → `wink_giggle` / `smile_small`

この対応は `scripts/scenario_schema.py` の `PRESET_EMOTION` と `MOTION_BY_PRESET` に固定され、18キー以外を生成した時点でデータ生成・学習・評価スクリプトが失敗するよう検証している。
