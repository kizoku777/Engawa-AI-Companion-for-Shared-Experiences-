# DATASET_CARD — Stage A6 Human Commentary Dataset (Pilot)

- データ元: さくよう（@sakuyou）公開ゲーム実況動画20本（パイロット、3.54時間、7ジャンル）。
- ラベル: OCRテロップ（人手制作の表示文）＋ルールベース弱ラベル（役割/感情/話題転換/ユーモア cue）。人間GTではない。
- 生データの扱い: 元動画・音声・字幕JSONLはリポジトリ外。GitHubには統計・コード・レポート・必要最小限の派生成果のみ。
- 利用条件: ユーザー指示により二次利用・AI/GPU学習許可済み。詳細は `LICENSE_AUDIT.md`。

## 収録規模（パイロット）
- 使用動画: 20 / 20、有効発話行: 4900
- split別行数: {'train': 3523, 'test': 642, 'val': 735}
- 話者色: {'W': 67, 'G': 3054, 'P': 1779}（G/P 2色の動画: 18、白字幕: 2）
- 分割漏れなし: True
- 表示時間平均/中央値: {'mean': 1991.7, 'median': 2000.0}
- 笑い cue 率: 0.0039, 疑問文率: 0.0704, 話題転換率: 0.0455, 未来情報 cue 率: 0.0133, HUD接地率: 0.0008

## スキーマ（utterance）
`id, video_id, line_index, game_title, genre, split, group_key, speaker, speaker_color, text, ocr_conf, start_ms, end_ms, display_duration_ms, speech_start_ms, speech_end_ms, speech_delay_ms, speech_coverage_ratio, gap_before_ms, char_count, same_speaker_as_prev, role, role_cues, emotion, emotion_cues, is_laugh, is_question, topic_shift, lex_overlap_prev, future_leak_cues, future_leak_risk, screen_key_t_s, screen_brightness, screen_motion_1s, screen_scene_cut_near, screen_hud_text, hud_term_overlap, hud_grounding_ratio, hud_terms, title_term_overlap, screen_ocr_available`

## split設計（Phase 4）
| split | 動画ID |
|---|---|
| train | 8eHNpstJP-w, Cj3bLyb2C9s, EWjUl2cm1co, Fbiketllu88, OvwpAx5hG4s, QMtiPZ_ot9g, ac568blycuk, gbnDUTGH5uU, iJ-bmTmmxTc, oPwhyT8b6I8, pKQsEZNpGDY, q3gE4kI3GB0, t99U0-3CSNc, z0eBUnt9FcM |
| val | 0Xpq9eZfnxg, EBWiiEJ34DQ, Fgt-RHCKiCo |
| test | 1yqbPc1bCt0, 8rIG4OOcGg4, psKdvJKWUHs |
- 検証: `[{'name': 'no_video_across_splits', 'passed': True}, {'name': 'past_only_context', 'passed': True, 'note': 'builder only reads previous utterances in the same video'}, {'name': 'test_games_held_out', 'passed': True, 'test_games': ['たった１つでも完璧なプールを作れば たくさんの人が訪れるはず【Planet Coaster 2】', '最高の宇宙船を0から作れば 惑星から抜け出せるはず【Subnautica】', '最後まで逃げ切れば 真の自由が手に入るはず【Escape from Duckov】']}]`
- 同じ動画/ゲーム/シリーズをtrainとtestに分けない（ゲーム単位分割）。
- モデル入力は必ず発話時点までの過去発話・画面状態のみ。未来の画面・結果を入力に含めない。
- 未来情報リーク候補（回想的表現、結果・ネタバレ語）はフラグ化し、クリーン評価で除外可能にした。

## 弱ラベルの定義と注意
- role: 実況/状況説明/感想/ボケ/ツッコミ/相槌/驚き/冗談への返答/提案/反論/共感/話題転換/回想/沈黙（文法的・語彙的ヒューリスティック）。
- emotion: laugh/surprise/joy/anger/sad/neutral（句読点・語彙ヒューリスティック）。
- 弱ラベルは人間合意や独立監査を受けたものではない。精度指標は「その弱ラベルをどの程度再現できるか」であり、本物の面白さ/自然さの正解率ではない。
- OCR誤り・白字幕の再現率不足・BGM混在VADの不確かさは残る。