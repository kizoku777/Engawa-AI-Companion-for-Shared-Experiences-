# 非言語ユーモア・レポート（Stage 12 Phase 8）

本フェーズは発話を生成しないユーモア（横目・呆れ・沈黙・首振り・微笑み等）を、既存の **53 動作 ID** と Phase 2 アニメーション研究の **10 ルーティン** に対応付けて評価した。新規アニメーション素材・製品統合は行っていない。数値は `results/nonverbal_evaluation.json`。

## 1. 既存資産（参照のみ・未マージ）

- **53 動作 ID**: `pet, win, surprise, sad, interesting, sleep, tea, read, rest, laugh, music, tense, lose, walk, stretch, idle_alive, victory, victory_comeback, victory_double_jump, laugh_shoulder, laugh_hard, angry, angry_big, frustrated, head_shake, cry, moved, emotional_silence, startled, scared_watch, hide_peek, trembling, nervous, curious_lean, realization, explain, debate, nod, book_react, book_sad, dance, dance_excited, music_end, head_bob, walk_left, sit_down, stand_up, look_around, tea_hot, pet_shy, ticklish, lifted, clap`（Phase 14 `EmbodiedBody` / `Action53Bridge` と同一。内部別名 `sad_extra` は除く）。
- **Phase 2 研究ルーティン（`feature/character-animation-engine-v2` 参照）**: `side_glance_pause, exasperated_shake, frozen_fail, look_away_laugh, idea_spark, smug_pride, wry_chuckle, silent_tsukkomi, awkward_pause, inside_joke_smile`（`research/stage12-japanese-humor` は同ブランチをマージしていない）。

## 2. 非言語ファミリと対応表（`src/s12humor/rules.py` / `nonverbal.py`）

| ファミリ | 状況 | 既存 53 動作 / Phase 2 ルーティン候補 |
| --- | --- | --- |
| danger / tense | 危険・緊迫 | `startled`, `tense`, `scared_watch`（+研究: `frozen_fail`, `awkward_pause`）, `emotional_silence` |
| attentive / user_speaking | ユーザー発話中・説明中 | `nod`, `curious_lean`, `look_around`, `emotional_silence`（+研究: `side_glance_pause`） |
| quiet | 余韻・静寂・集中 | `emotional_silence`, `nod`, `book_react`, `rest`, `curious_lean`（+研究: `inside_joke_smile`） |
| awkward | 予想外れ・気まずさ | `frozen_fail`, `awkward_pause`, `side_glance_pause` |
| amused | 共有された笑い・勝利 | `laugh_shoulder`, `victory_comeback`, `clap`, `wry_chuckle`, `inside_joke_smile` |
| annoyed / silent tsukkomi | 呆れ・無言ツッコミ | `silent_tsukkomi`, `exasperated_shake`, `side_glance_pause`, `head_shake` |
| thinking | 読書・考え中 | `book_react`, `nod`, `curious_lean` |
| victory | 逆転・成功 | `victory_comeback`, `clap`, `laugh_shoulder` |

実際の `nonverbal.py` の `choose_body` は、決定（joke / normal / silent / refrain）と状況（発話中・危険・静寂・研究・通常）に応じて上記から選択する。無言を選んだ場合は発話を一切生成せず、`body_id` と `timing`（`wait` / `after_user_finishes`）のみ返す。

## 3. 独立評価（凍結 eval 360 件のうち silent 適切 87 件）

「silent 適切」= ラベル `preferred_choice` が `silent_body` または `wait` の 87 件（`danger_scene`, `silent_body`, および user_speaking 中の各カテゴリ）。4 方式を比較:

| 方式 | silent カバー率 | 適切な身体 ID 率 | 身体 ID 種類数 | タイミング適合率 | 発話中割り込み | 備考 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `no_reaction`（何もしない） | 1.00 | 0.00 | 0 | 1.00 | 0 | 無言だが身体反応なし |
| `always_nod`（常に頷き） | 1.00 | 0.7931 | 1 | 1.00 | 0 | 危険・静寂の文脈に合わない |
| `always_normal_remark`（常に通常発話） | 0.00 | 0.00 | 0 | 0.00 | **65** | ユーザー発話中に割り込み |
| **`mapped_nonverbal`（本方式）** | **1.00** | **1.00** | **7** | **1.00** | **0** | ファミリ別に文脈適合 |

- 評価は authored label の veto 種別（`tense_scene` / `user_speaking` / `quiet_moment`）に基づく「適切な身体セット」への所属で判定した構造的ルール評価であり、**人間による「自然に見える」「面白い」の評価ではない**。
- タイミング評価はラベルとの整合（発話中は `wait`、それ以外は `after_user_finishes`）で、実際のミリ秒単位の反応時間や実機描画は未検証。文献（宿利ら 2018）の「早い間/遅い間」の二峰性を踏まえ、即時 0ms の割り込みではなく発話終了後の短い遅延と `wait` を採用した。
- 無言動作の選好（ユーモアとしての「間」の面白さ）は未検証。Phase 2 の 27 表情 WebP を使った実際の見え方・フレームタイミングは実機確認が必要。

## 4. 限界・残課題
- 研究用のファミリ対応はルールベースであり、状況・強度・タイミングに応じた連続的な強弱（例: `laugh_shoulder` の振幅）は Phase 2 エンジン側の責務。Stage 12 では `body_id` とタイミング種別のみ出力する。
- 53 動作のうち実際に評価で選ばれたのは 7 種類（`emotional_silence`, `nod`, `book_react`, `look_around`, `rest`, `startled`, `curious_lean` 等）。他の動作（`laugh_shoulder` 等）は発話を伴う冗談時の補助候補であり、無言評価セットでは十分に発火していない。
- 音声・表情（顔画像）からの非言語手がかり（笑い声の種類、視線、頷き）のリアルタイム統合は未実装・未検証。
