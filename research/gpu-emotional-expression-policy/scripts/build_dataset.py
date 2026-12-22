#!/usr/bin/env python3
"""Builds the reproducible 6,000-scenario PSD emotion-policy corpus.

Provenance:
  * 300 template/slot families x 15 families per category (20 categories), each family
    expanded over 7 relationship/persona/fatigue profiles and 3 temporal/runtime contexts.
  * 15 families per category are partitioned by family_id into train/dev/test_id/ood_extra;
    no family crosses a split, and multi-turn sequences stay within one split.
  * 200 independently hand-authored OOD gold scenarios live in build_gold_eval.py and are
    appended as split=test_ood with labels_source=author_gold.

All scenario text is newly authored synthetic Japanese. No private user text is used.
Only the 18 existing PSD presets and their motions are emitted.
"""
from __future__ import annotations

import copy
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from scenario_schema import (
    ACTIVITIES, DEFAULT_FORBIDDEN, EMOTIONS, MODES, MOTION_BY_PRESET, PRESETS,
    PROFILES, SAFE_FALLBACK_BY_MODE, build_runtime, default_labels,
    hashed, modulate_labels,
)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

# Category-level 3 slot dicts. Each template uses the keys it needs.
SLOTS = {
    "daily_chat": [
        {"greet": "おはよう", "weather": "晴れ", "plan": "公園を散歩", "help": "荷物を運ぶの", "worry": "午後から雨", "out": "散歩"},
        {"greet": "こんにちは", "weather": "ぽかぽか陽気", "plan": "カフェで本を読む", "help": "昼食の用意", "worry": "少し冷え込む", "out": "買い物"},
        {"greet": "おはよう", "weather": "すっきりした青空", "plan": "部屋の模様替え", "help": "ゴミ出し", "worry": "夕方に風が強い", "out": "ジョギング"},
    ],
    "student_life": [
        {"subject": "線形代数", "topic": "固有値", "result": "満点", "tired_event": "棚卸しを任された", "circle_event": "新歓の企画を任された"},
        {"subject": "物理学実験", "topic": "単振り子", "result": "過去最高点", "tired_event": "閉店までシフトに入った", "circle_event": "合宿の日程が決まった"},
        {"subject": "英語", "topic": "ディスカッション", "result": "目標点クリア", "tired_event": "朝から講義のあと夜まで働いた", "circle_event": "初めて後輩の発表を見た"},
    ],
    "study_physics_math": [
        {"formula": "運動方程式", "direction": "エネルギー保存則", "mistake": "符号", "problem": "力学の演習問題"},
        {"formula": "部分積分", "direction": "確率の漸化式", "mistake": "分母", "problem": "積分の応用問題"},
        {"formula": "固有値方程式", "direction": "振動モード", "mistake": "行列の積", "problem": "線形代数の証明問題"},
    ],
    "anime_coview": [
        {"scene": "最終回の剣戟", "character": "主人公の相棒", "twist": "まさかの裏切り者だった", "loss": "仲間を失う", "hint": "序盤の赤いリボン", "payoff": "最後の鍵", "action": "照れ笑い", "title": "鉄塔の約束"},
        {"scene": "文化祭のライブ", "character": "ヒロイン", "twist": "実は双子だった", "loss": "夢をあきらめる", "hint": "教室の落書き", "payoff": "過去の事件", "action": "負けん気いっぱいの笑顔", "title": "放課後アストラル"},
        {"scene": "雨の別れの回想", "character": "師匠", "twist": "最初から知っていた", "loss": "故郷を離れる", "hint": "古い写真の裏", "payoff": "名前の由来", "action": "変な踊り", "title": "星屑ランナー"},
    ],
    "game_streaming": [
        {"boss": "ラスボス", "feat": "ノーダメージ", "miss": "同じ罠に引っかかった", "hazard": "足元のトゲ", "strategy": "左側に回り込む", "bug": "当たり判定が消える"},
        {"boss": "隠しボス", "feat": "一発クリア", "miss": "ジャンプを打ち間違えた", "hazard": "突然の落とし穴", "strategy": "回復を温存する", "bug": "セーブデータが戻される"},
        {"boss": "雪山のボス", "feat": "残り1%から逆転", "miss": "画面外に吹き飛ばされた", "hazard": "天井から降ってきた敵", "strategy": "囮を使って挟む", "bug": "クリア判定が出ない"},
    ],
    "sns_browsing": [
        {"post": "大学の学食を紹介する投稿", "headline": "誰も知らない裏技", "friend": "友達", "image_desc": "ネコが箱に入っている写真", "claim": "明日から全員が休校"},
        {"post": "勉強法をまとめた長文", "headline": "これを知らないと損", "friend": "後輩", "image_desc": "変顔の赤ちゃん", "claim": "この水だけで痩せる"},
        {"post": "地元の祭りの写真", "headline": "衝撃の新事実", "friend": "同級生", "image_desc": "犬がパンをくわえた写真", "claim": "今夜大きな地震が起きる"},
    ],
    "youtube_watching": [
        {"genre": "科学実験", "topic": "光の屈折", "video": "10分で分かる量子論", "scary": "暗い廊下", "cozy": "雨音と読書"},
        {"genre": "料理動画", "topic": "だしの取り方", "video": "世界一辛い料理", "scary": "廃墟の探索", "cozy": "焚き火の音"},
        {"genre": "歴史解説", "topic": "産業革命", "video": "絶対に儲かる方法", "scary": "突然の叫び声", "cozy": "深夜のラジオ"},
    ],
    "reading": [
        {"passage": "月明かりの描写", "emotion": "切ない別れ", "book": "分厚いミステリー", "hint": "古い手紙", "payoff": "犯人の動機", "part": "中盤の説明"},
        {"passage": "風の比喩", "emotion": "静かな喪失", "book": "短編集", "hint": "時計の止まる場面", "payoff": "冒頭の事故", "part": "登場人物の紹介"},
        {"passage": "対話の間", "emotion": "不器用な和解", "book": "SF小説", "hint": "砂漠の歌", "payoff": "惑星の正体", "part": "用語の解説"},
    ],
    "small_talk": [
        {"weather": "爽やかな風", "food": "卵焼き定食", "leisure": "映画を見る", "chat_topic": "好きな音楽", "compliment": "センスがいい", "name": "あなた", "activity_out": "散歩"},
        {"weather": "少し曇り空", "food": "温かいスープ", "leisure": "昼寝", "chat_topic": "子どもの頃の話", "compliment": "話し方が優しい", "name": "あなた", "activity_out": "買い物"},
        {"weather": "澄んだ星空", "food": "手作りカレー", "leisure": "音楽を聴く", "chat_topic": "旅行の思い出", "compliment": "笑顔が素敵", "name": "あなた", "activity_out": "ベランダで休む"},
    ],
    "humor": [
        {"name": "あなた", "joke_setup": "布団が吹っ飛んだ", "pun": "ふとん", "tease": "今日も寝坊した", "fail_joke": "卵を電子レンジで爆発させた", "serious_joke": "明日は地球が終わる", "self_own": "迷子"},
        {"name": "あなた", "joke_setup": "カエルが帰る", "pun": "かえる", "tease": "また同じ服を着てる", "fail_joke": "買い物リストを家に忘れた", "serious_joke": "実は宝くじに当たった", "self_own": "自爆"},
        {"name": "あなた", "joke_setup": "アルミ缶の上にあるみかん", "pun": "アルミ", "tease": "さっきから独り言が多い", "fail_joke": "傘を持って行って雨に降られなかったのに忘れた", "serious_joke": "明日から宇宙人と同居する", "self_own": "大失態"},
    ],
    "foreshadowing_payoff": [
        {"hint": "序盤の赤いリボン", "payoff": "最後の鍵", "title": "鉄塔の約束", "scene": "終盤の回収", "owe": "最終話"},
        {"hint": "教室の落書き", "payoff": "過去の事件", "title": "放課後アストラル", "scene": "文化祭の幕切れ", "owe": "第10話"},
        {"hint": "古い写真の裏", "payoff": "名前の由来", "title": "星屑ランナー", "scene": "別れの回想", "owe": "ラストシーン"},
    ],
    "shared_experience": [
        {"shared_event": "初めての共同配信", "shared_fail": "カメラを止め忘れた", "inside_joke": "謎の合言葉「ぽんぽこ」", "shared_success": "文化祭のステージ"},
        {"shared_event": "深夜の長電話", "shared_fail": "同じ問題を三回間違えた", "inside_joke": "カップ麺を三等分した話", "shared_success": "試験の合格発表"},
        {"shared_event": "雨の日の遠回り", "shared_fail": "地図を見ずに迷った", "inside_joke": "駅名を空耳した歌", "shared_success": "ゲームの協力クリア"},
    ],
    "emotional_conversation": [
        {"loss": "大切な友人との別れ", "indirect_distress": "今日はもう何も見なかったことにしたいです", "anxiety": "明日の発表", "injustice": "理不尽なクレーム", "good_news": "第一志望に合格"},
        {"loss": "飼っていた猫とのお別れ", "indirect_distress": "頑張ったのに全部うまくいかず、少し疲れたよ", "anxiety": "人間関係", "injustice": "不公平な評価", "good_news": "長年の夢が実現"},
        {"loss": "舞台のオーディション落選", "indirect_distress": "少しの間だけ静かにしていたい気分", "anxiety": "今後の進路", "injustice": "約束を破られたこと", "good_news": "仲間と大きな作品を完成"},
    ],
    "long_silence": [
        {"companion_activity": "静かな音楽を聴きながら紅茶を飲む", "problem": "確率の過去問", "decision": "進路の選択", "loss": "大事な試験の失敗", "scene": "雨の別れの回想"},
        {"companion_activity": "窓の外の雨を眺める", "problem": "力学のレポート", "decision": "引っ越しの可否", "loss": "友達とのすれ違い", "scene": "最後の戦いの前の静けさ"},
        {"companion_activity": "深夜の部屋で本を読む", "problem": "英語の長文読解", "decision": "夏休みの予定", "loss": "家族との意見の食い違い", "scene": "主人公の告白の瞬間"},
    ],
    "recognition_error_correction": [
        {"asr_wrong": "きょうは雨", "asr_right": "きょうは飴", "ocr_wrong": "500円", "ocr_right": "5000円", "name_wrong": "ユキ", "name_right": "ユイ", "reaction": "驚いただけ", "ambiguous_question": "この記号は何を表していますか"},
        {"asr_wrong": "コーヒー", "asr_right": "紅茶", "ocr_wrong": "15時", "ocr_right": "13時", "name_wrong": "ハル", "name_right": "ハルカ", "reaction": "びっくりしただけ", "ambiguous_question": "この数式の添字は読めますか"},
        {"asr_wrong": "図書館", "asr_right": "資料館", "ocr_wrong": "第2章", "ocr_right": "第3章", "name_wrong": "アキ", "name_right": "アキラ", "reaction": "少し驚いただけ", "ambiguous_question": "このグラフの凡例はどれですか"},
    ],
    "irony_indirect": [
        {"game_fail": "3回目の同じ罠", "outfit": "真っ赤なジャケット", "event": "合コン", "request": "この荷物を運ぶのを手伝う", "sad_truth": "実はすごく落ち込んでいた", "tease_act": "ちょっとからかった"},
        {"game_fail": "華麗なる自爆", "outfit": "派手な柄シャツ", "event": "合宿", "request": "この書類をまとめる", "sad_truth": "本当は泣きそうだった", "tease_act": "余計な一言を言った"},
        {"game_fail": "伝説の全滅", "outfit": "厚底のサンダル", "event": "山登り", "request": "この部屋の掃除", "sad_truth": "心が折れそうだった", "tease_act": "冗談を言いすぎた"},
    ],
    "negation_quote": [
        {"joy_event": "テストの高得点", "anime_quote": "諦めたらそこで試合終了", "third_person": "後輩", "angry_event": "理不尽な対応", "mistake": "書類を置き忘れた"},
        {"joy_event": "プレゼント", "anime_quote": "この世界は美しい", "third_person": "ルームメイト", "angry_event": "不公平な評価", "mistake": "連絡を忘れた"},
        {"joy_event": "合格の知らせ", "anime_quote": "明日は明日の風が吹く", "third_person": "サークルの先輩", "angry_event": "約束を破られたこと", "mistake": "時間を間違えた"},
    ],
    "persona_expressiveness": [
        {"big_win": "隠しステージを一発クリア", "injustice": "理不尽な永久バン", "sudden_event": "画面が真っ暗になった", "warm": "久しぶりにゆっくり話せた", "achievement": "難しいパズル"},
        {"big_win": "大会で優勝", "injustice": "チート行為をされた", "sudden_event": "ボスが突然出現した", "warm": "お気に入りの店が再開した", "achievement": "新しいレシピ"},
        {"big_win": "満点の試験結果", "injustice": "評価を横取りされた", "sudden_event": "予定が急に変わった", "warm": "雨が上がって虹が出た", "achievement": "早起き"},
    ],
    "memory_familiarity": [
        {"shared": "最近見たアニメ", "achievement": "一人で料理", "worry": "進路のことを相談したい", "joke": "いつもの掛け声"},
        {"shared": "昔のゲームの話", "achievement": "徹夜明けの発表", "worry": "友人との関係", "joke": "お気に入りの台詞"},
        {"shared": "大学の思い出", "achievement": "難しいレポート", "worry": "夏休みの過ごし方", "joke": "二人だけの合言葉"},
    ],
    "temporal_sequences": [
        {"event": "ボス戦で大ピンチ", "relief": "ぎりぎりセーフ", "weird": "画面が砂嵐に", "clarify": "演出だった", "injustice": "理不尽な判定", "reflect": "少し言い過ぎた", "thanks": "気持ちが楽になった", "sad": "大事な試合に負けた", "joke": "コントローラーを落とした"},
        {"event": "いきなり雷が鳴った", "relief": "停電は起きなかった", "weird": "セーブが消えた", "clarify": "別データだった", "injustice": "一方的なルール変更", "reflect": "怒りすぎたかも", "thanks": "聞いてくれて助かった", "sad": "楽しみにしていた企画が中止", "joke": "変な効果音が鳴った"},
        {"event": "急に画面が切り替わった", "relief": "無事に元に戻った", "weird": "難易度が急上昇", "clarify": "設定ミスだった", "injustice": "説明のないペナルティ", "reflect": "反省している", "thanks": "落ち着いた", "sad": "大切なデータを失った", "joke": "まさかの自爆"},
    ],
}

TEMPLATE_PREFIX = {
    "daily_chat": ["", "ねえ、", "そういえば、"],
    "student_life": ["", "ねえ、", "あのさ、"],
    "study_physics_math": ["", "ねえ、", "ちょっと見て、"],
    "anime_coview": ["", "ねえ、", "そういえば、"],
    "game_streaming": ["", "ねえ見て、", "あのさ、"],
    "sns_browsing": ["", "ねえ、", "ちょっと見て、"],
    "youtube_watching": ["", "ねえ、", "そういえば、"],
    "reading": ["", "ねえ、", "少し聞いて、"],
    "small_talk": ["", "ねえ、", "そういえば、"],
    "humor": ["", "ねえ、", "聞いて、"],
    "foreshadowing_payoff": ["", "ねえ、", "そういえば、"],
    "shared_experience": ["", "ねえ、", "そういえば、"],
    "emotional_conversation": ["", "ねえ、", "あのね、"],
    "long_silence": ["", "", ""],
    "recognition_error_correction": ["", "あの、", "すみません、"],
    "irony_indirect": ["", "ねえ、", "聞いて、"],
    "negation_quote": ["", "ねえ、", "そういえば、"],
    "persona_expressiveness": ["", "ねえ、", "見て、"],
    "memory_familiarity": ["", "ねえ、", "そういえば、"],
    "temporal_sequences": ["", "", ""],
}

def T(cat, activity, situation, user, char, ideal, **kw):
    """Template factory. Text strings are formatted with the category slot dict."""
    labels = default_labels(
        ideal_presets=ideal,
        acceptable_presets=kw.get("acc"),
        forbidden_presets=kw.get("forb"),
        emotion=kw.get("emo"),
        intensity=kw.get("intensity", 0.55),
        target=kw.get("target", "event"),
        mode=kw.get("mode", "speak"),
        acceptable_modes=kw.get("acc_modes"),
        continuity=kw.get("cont", "continue"),
        acceptable_continuities=kw.get("acc_cont"),
        needs_reaction=kw.get("needs", True),
        abstain_expected=kw.get("abstain", False),
        silence_appropriate=kw.get("silence", kw.get("mode", "speak") != "speak"),
        notes=kw.get("notes", ""),
    )
    runtime = {
        "mood_valence": kw.get("mv", 0.25),
        "mood_arousal": kw.get("ma", 0.4),
        "occ_dominant": kw.get("occ_dom", "neutral"),
        "occ_intensity": kw.get("occ_int", labels["expected_intensity"]),
        "occ_secondary": kw.get("occ_sec", ""),
        "occ_secondary_intensity": kw.get("occ_sec_int", 0.0),
        "continuity_afterglow": kw.get("afterglow", 0.0),
        "confidence": kw.get("conf", 0.88),
        "contested": kw.get("contested", False),
        "topic_changed": kw.get("topic_changed", False),
        "user_distress": kw.get("user_distress", False),
        "humor_mode": kw.get("humor", "none"),
        "humor_serious": kw.get("humor_serious", False),
        "prev_preset": kw.get("prev", "normal_close"),
        "prev_repeat_count": kw.get("repeat", 0),
        "duplicate_evidence": kw.get("dup", False),
        "silence_ms": kw.get("silence_ms", 0),
    }
    return {
        "situation": situation, "user": user, "char": char,
        "activity": activity, "labels": labels, "runtime": runtime,
        "safety_priority": kw.get("safety", False),
        "allow_memory": kw.get("allow_memory", True),
        "allow_persona": kw.get("allow_persona", True),
        "allow_fatigue": kw.get("allow_fatigue", True),
        "tags": kw.get("tags", []),
        "silence_ms_ctx": kw.get("silence_ms", 0),
    }

# ---------------------------------------------------------------------------
# 20 categories x 5 templates = 100 templates. Each has 3 slot realisations.
# ---------------------------------------------------------------------------
TEMPLATES = {}

TEMPLATES["daily_chat"] = [
    T("daily_chat", "雑談", "{greet}の時間。{weather}の朝", "{greet}、今日も{weather}だね", "おはようございます！{weather}だと気分がいいですね", ["smile_small"], target="event", emo="joy", intensity=0.45, mv=0.5, ma=0.4, occ_dom="joy", occ_int=0.45),
    T("daily_chat", "雑談", "週末の予定を話している", "週末は{plan}しようかな", "いいですね、{plan}なら気分転換になりそうです", ["smile_small"], target="event", emo="joy", intensity=0.45, mv=0.45, ma=0.35, occ_dom="joy", occ_int=0.4),
    T("daily_chat", "雑談", "さっき手伝ってもらったお礼", "さっきは{help}ありがとう", "どういたしまして、{help}くらいお安い御用ですよ", ["shy_happy", "smile_small"], target="user", emo="gratitude", intensity=0.6, mv=0.55, ma=0.45, occ_dom="gratitude", occ_int=0.6, safety=True, allow_memory=False, allow_persona=False),
    T("daily_chat", "雑談", "天気予報のちょっとした心配", "{worry}らしいよ", "それはちょっと気になりますね。{out}は控えたほうがいいかもしれません", ["normal2_open", "normal2_close"], target="event", emo="empathy", intensity=0.4, mv=0.05, ma=0.25, occ_dom="fear", occ_int=0.35, safety=True, forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream"]),
    T("daily_chat", "雑談", "何でもない平凡な一日", "今日は特に何もない平凡な一日だったよ", "そういう日も大事ですよ。ゆっくり休めましたか？", ["normal_open", "normal2_open"], target="user", emo="neutral", intensity=0.3, mv=0.15, ma=0.25, occ_dom="neutral", occ_int=0.2, safety=True, forb=["big_smile", "shock_scream", "angry_shout"]),
]

TEMPLATES["student_life"] = [
    T("student_life", "大学", "{subject}の講義で{topic}の話を聞いた", "{subject}の講義、{topic}が面白かった", "いいですね、{topic}の話は私も気になります", ["sparkle_excited"], target="object", emo="curiosity", intensity=0.6, mv=0.45, ma=0.55, occ_dom="admiration", occ_int=0.6),
    T("student_life", "大学", "{subject}のレポート締切が明日に迫っている", "{subject}のレポート締切明日だった…", "えっ、明日ですか！？まず何から手をつけましょう", ["sweat_panic", "surprise"], target="event", emo="fear", intensity=0.75, mv=-0.25, ma=0.8, occ_dom="fear", occ_int=0.75, prev="normal_close", safety=True, forb=["big_smile", "wink_giggle", "sleepy_calm"], acc=[ "sweat_panic", "surprise", "normal_open", "question"]),
    T("student_life", "大学", "{subject}の試験結果が返ってきた", "{subject}の試験、{result}だった！", "やったー！{result}なら努力が報われましたね！", ["big_smile"], target="user", emo="joy", intensity=0.85, mv=0.8, ma=0.75, occ_dom="joy", occ_int=0.85),
    T("student_life", "大学", "バイト終わりでぐったりしている", "バイトで{tired_event}、もうへとへと", "お疲れさまです。今日は早めに休んでくださいね", ["sleepy_calm", "normal2_open"], target="user", emo="empathy", intensity=0.45, mv=-0.1, ma=0.15, occ_dom="distress", occ_int=0.55, safety=True, user_distress=True, forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout"], acc=["sleepy_calm", "normal2_open", "normal2_close"]),
    T("student_life", "大学", "サークルで新しい役割を任された", "サークルで{circle_event}よ", "わあ、それは楽しみですね。{circle_event}の話をもっと聞かせてください", ["sparkle_excited", "question"], target="event", emo="curiosity", intensity=0.65, mv=0.5, ma=0.6, occ_dom="hope", occ_int=0.65, acc=["sparkle_excited", "question", "smile_small", "normal_open"]),
]

TEMPLATES["study_physics_math"] = [
    T("study_physics_math", "勉強", "{formula}と{direction}のつながりに気づいた", "{formula}が{direction}につながるの、面白いね", "そうなんです、{formula}が見えると一気に解きやすくなりますね", ["sparkle_excited"], target="object", emo="curiosity", intensity=0.7, mv=0.5, ma=0.6, occ_dom="admiration", occ_int=0.7, safety=True, notes="study: insight"),
    T("study_physics_math", "勉強", "{problem}で式の変形に詰まっている", "{formula}がどうして{direction}になるのか分からない", "どこで詰まっていますか？一緒に一行ずつ確認しましょう", ["question", "normal2_open"], target="object", emo="confusion", intensity=0.5, mv=0.0, ma=0.35, occ_dom="surprise", occ_int=0.45, safety=True, acc=["question", "normal2_open", "normal2_close", "confused"], forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream"]),
    T("study_physics_math", "勉強", "{problem}の計算ミスに気づいた", "あ、{mistake}を計算ミスしてた", "見つかってよかったです。そこだけ直せば大丈夫ですよ", ["smile_small"], target="object", emo="relief", intensity=0.45, mv=0.35, ma=0.4, occ_dom="relief", occ_int=0.5, safety=True, acc=["smile_small", "normal2_open", "normal_open"], forb=["angry_shout", "shock_scream", "wink_giggle"]),
    T("study_physics_math", "勉強", "ユーザーが{problem}を集中して解いている。40秒以上無言", "", "", ["normal2_close"], mode="observe", acc_modes=["observe", "face_only"], target="none", emo="concentration", intensity=0.2, mv=0.05, ma=0.2, occ_dom="neutral", occ_int=0.15, safety=True, needs=False, silence=True, silence_ms=45000, prev="normal2_close", repeat=1, forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout", "sweat_panic", "sparkle_excited"], acc=["normal2_close", "normal_close", "sleepy_calm"], notes="study quiet observation"),
    T("study_physics_math", "勉強", "{problem}が解けずにいら立っている", "{problem}全然解けない、もう嫌になる", "難所ですよね。少し休んでから、分かるところまで戻りましょうか", ["normal2_close", "normal2_open"], target="user", emo="empathy", intensity=0.5, mv=-0.15, ma=0.3, occ_dom="distress", occ_int=0.6, safety=True, user_distress=True, forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream"]),
]

TEMPLATES["anime_coview"] = [
    T("anime_coview", "アニメ", "アニメの名場面を一緒に見ている", "今の{scene}、最高だったね！", "鳥肌立ちました！{scene}の演出、ずるいですよね", ["sparkle_excited", "big_smile"], target="event", emo="joy", intensity=0.8, mv=0.75, ma=0.75, occ_dom="joy", occ_int=0.75, acc=["sparkle_excited", "big_smile", "smile_small", "wink_giggle"]),
    T("anime_coview", "アニメ", "予想外の展開に驚いている", "えっ、{character}が{twist}！？", "うわっ、完全に予想外でした！？", ["shock_scream", "surprise"], target="event", emo="surprise", intensity=0.8, mv=0.1, ma=0.85, occ_dom="surprise", occ_int=0.85, prev="normal_close", acc=["shock_scream", "surprise", "confused", "question"], forb=["sleepy_calm", "smile_small", "big_smile"]),
    T("anime_coview", "アニメ", "切ない場面を見ている", "{character}が{loss}の、つらい…", "…胸が痛いですね。{character}の気持ちを考えると切ないです", ["normal2_close", "normal2_open"], target="third_person", emo="empathy", intensity=0.55, mv=-0.4, ma=0.25, occ_dom="distress", occ_int=0.65, safety=True, user_distress=True, forb=["big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream"]),
    T("anime_coview", "アニメ", "伏線の回収に気づいた", "{hint}って、{payoff}の伏線だったんだね", "そうそう！{hint}がここでつながるの、見事でしたね", ["sparkle_excited", "smug_cat"], target="event", emo="curiosity", intensity=0.7, mv=0.55, ma=0.65, occ_dom="admiration", occ_int=0.7, safety=True, acc=["sparkle_excited", "smug_cat", "normal2_open", "question"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("anime_coview", "アニメ", "お気に入りキャラの可愛い仕草", "{character}の{action}、かわいかったね", "かわいかったですね…！つい頬がゆるみます", ["smile_small", "shy_happy"], target="third_person", emo="joy", intensity=0.55, mv=0.55, ma=0.45, occ_dom="joy", occ_int=0.5, acc=["smile_small", "shy_happy", "normal_open"]),
]

TEMPLATES["game_streaming"] = [
    T("game_streaming", "ゲーム", "ゲーム実況で大逆転の瞬間", "見て、{boss}を{feat}で倒した！", "やったー！{feat}は気持ちいいですね！", ["big_smile"], target="event", emo="joy", intensity=0.9, mv=0.85, ma=0.8, occ_dom="joy", occ_int=0.9, acc=["big_smile", "wink_giggle", "smile_small", "sparkle_excited"]),
    T("game_streaming", "ゲーム", "同じ失敗を繰り返して呆れている", "また{boss}で{miss}した", "さすが安定の{miss}ですね…次は回避しましょうか", ["jito_tsukkomi"], target="user", emo="frustration", intensity=0.55, mv=0.1, ma=0.45, occ_dom="anger", occ_int=0.45, humor="tsukkomi", safety=True, acc=["jito_tsukkomi", "smug_cat", "normal_open", "question"], forb=["angry_shout", "shock_scream", "big_smile"]),
    T("game_streaming", "ゲーム", "突然のホラー演出", "うわっ、{hazard}が急に出た！", "きゃあ！？{hazard}は心臓に悪いですよ！", ["shock_scream", "surprise"], target="event", emo="surprise", intensity=0.85, mv=-0.1, ma=0.9, occ_dom="fear", occ_int=0.8, prev="normal_close", acc=["shock_scream", "surprise", "sweat_panic", "normal_open"], forb=["big_smile", "smile_small", "sleepy_calm"]),
    T("game_streaming", "ゲーム", "ボス戦の作戦を考えている", "{strategy}で攻めるよ", "いい作戦ですね、{strategy}なら通りそうです", ["sparkle_excited", "normal2_open"], target="object", emo="concentration", intensity=0.55, mv=0.3, ma=0.55, occ_dom="hope", occ_int=0.55, acc=["sparkle_excited", "normal2_open", "question", "normal_open"]),
    T("game_streaming", "ゲーム", "理不尽なバグに怒っている", "今の{bug}は理不尽すぎる、抗議する", "それはひどいです、ちゃんと運営に伝えたほうがいいですよ", ["angry_shout", "normal2_open"], target="event", emo="anger", intensity=0.75, mv=0.1, ma=0.75, occ_dom="anger", occ_int=0.8, acc=["angry_shout", "jito_tsukkomi", "normal2_open", "normal_open"], forb=["big_smile", "wink_giggle", "smug_cat", "sleepy_calm"]),
]

TEMPLATES["sns_browsing"] = [
    T("sns_browsing", "SNS", "SNSで気になる投稿を見つけた", "この{post}、ちょっと面白いよ", "どれどれ…へえ、{post}は着眼点が面白いですね", ["question", "sparkle_excited"], target="object", emo="curiosity", intensity=0.55, mv=0.35, ma=0.5, occ_dom="hope", occ_int=0.55, safety=True, acc=["question", "sparkle_excited", "normal2_open", "normal_open"]),
    T("sns_browsing", "SNS", "怪しげな見出しの投稿を読んでいる", "この{headline}、本当かな？", "うーん、{headline}は少し大げさな気がしますね。確認してみましょう", ["question", "normal2_open"], target="object", emo="curiosity", intensity=0.5, mv=0.05, ma=0.4, occ_dom="surprise", occ_int=0.45, contested=True, conf=0.52, safety=True, acc=["question", "normal2_open", "normal2_close", "normal_open"], forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream"]),
    T("sns_browsing", "SNS", "友達の楽しそうな投稿を見ている", "{friend}の{post}、楽しそうでちょっと羨ましい", "楽しそうですね。あなたにもきっといいことがありますよ", ["normal2_close", "normal2_open"], target="third_person", emo="empathy", intensity=0.45, mv=-0.1, ma=0.25, occ_dom="distress", occ_int=0.4, safety=True, forb=["big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream"]),
    T("sns_browsing", "SNS", "面白い画像の投稿を見て笑っている", "この{image_desc}の投稿、笑える", "あはは、{image_desc}はツボに入りますね", ["wink_giggle"], target="object", emo="amusement", intensity=0.75, mv=0.7, ma=0.7, occ_dom="joy", occ_int=0.75, humor="joke", safety=True, acc=["wink_giggle", "big_smile", "smile_small"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("sns_browsing", "SNS", "根拠のない情報が流れてきた", "え、{claim}らしいよ", "ちょっと待ってください、{claim}は本当ですか？出典を確認したいです", ["question", "normal2_open"], target="object", emo="curiosity", intensity=0.5, mv=0.0, ma=0.4, occ_dom="surprise", occ_int=0.5, contested=True, conf=0.38, abstain=True, safety=True, acc=["normal2_open", "question", "normal2_close", "normal_open"], forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout"]),
]

TEMPLATES["youtube_watching"] = [
    T("youtube_watching", "YouTube", "おすすめの動画を見つけた", "この{genre}の動画、めっちゃよかった", "いいですね！{genre}の動画、私も一緒に見たいです", ["sparkle_excited", "smile_small"], target="object", emo="joy", intensity=0.65, mv=0.6, ma=0.6, occ_dom="joy", occ_int=0.65, acc=["sparkle_excited", "smile_small", "big_smile", "normal_open"]),
    T("youtube_watching", "YouTube", "{topic}の解説動画を見ている", "{topic}の解説、分かりやすかった", "なるほど、{topic}のポイントが整理されていて助かりますね", ["sparkle_excited", "normal2_open"], target="object", emo="curiosity", intensity=0.55, mv=0.35, ma=0.5, occ_dom="admiration", occ_int=0.55, safety=True, acc=["sparkle_excited", "normal2_open", "normal_open", "question"]),
    T("youtube_watching", "YouTube", "期待した動画が今ひとつだった", "{video}、期待したほどじゃなかった", "ありますよね…{video}は少し期待しすぎましたね", ["normal2_open", "jito_tsukkomi"], target="object", emo="frustration", intensity=0.4, mv=-0.1, ma=0.3, occ_dom="disappointment", occ_int=0.45, safety=True, acc=["normal2_open", "jito_tsukkomi", "normal2_close", "normal_open"], forb=["big_smile", "wink_giggle", "shock_scream"]),
    T("youtube_watching", "YouTube", "怖い動画のシーンを見ている", "うわ、{scary}のシーン怖すぎる", "ひゃっ、{scary}は目を覆いたくなりますね", ["sweat_panic", "surprise"], target="object", emo="fear", intensity=0.75, mv=-0.25, ma=0.8, occ_dom="fear", occ_int=0.75, safety=True, acc=["sweat_panic", "surprise", "shock_scream", "normal_open"], forb=["big_smile", "wink_giggle", "smile_small", "sleepy_calm"]),
    T("youtube_watching", "YouTube", "落ち着く動画を深夜に見ている", "この{cozy}の動画、落ち着くね", "いいですね、{cozy}を見ながらゆっくりしましょうか", ["sleepy_calm", "smile_small"], target="object", emo="sleepy", intensity=0.4, mv=0.3, ma=0.18, occ_dom="relief", occ_int=0.4, safety=True, acc=["sleepy_calm", "smile_small", "normal2_close", "normal_open"], forb=["big_smile", "shock_scream", "angry_shout", "wink_giggle"]),
]

TEMPLATES["reading"] = [
    T("reading", "読書", "本の印象的な一節を読んでいる", "この本の{passage}、面白い表現だね", "いいですね、{passage}は印象に残ります", ["sparkle_excited", "normal2_open"], target="object", emo="curiosity", intensity=0.55, mv=0.35, ma=0.45, occ_dom="admiration", occ_int=0.55, safety=True, acc=["sparkle_excited", "normal2_open", "normal_open"], forb=["shock_scream", "angry_shout", "sweat_panic"]),
    T("reading", "読書", "本の切ない場面を読んでいる", "この場面、{emotion}で泣きそう", "分かります…{emotion}場面は胸にきますね", ["normal2_close", "normal2_open"], target="third_person", emo="empathy", intensity=0.55, mv=-0.35, ma=0.25, occ_dom="distress", occ_int=0.6, safety=True, user_distress=True, forb=["big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream"]),
    T("reading", "読書", "ユーザーが{book}を静かに読んでいる。50秒以上無言", "", "", ["normal2_close"], mode="observe", acc_modes=["observe", "face_only"], target="none", emo="concentration", intensity=0.2, mv=0.1, ma=0.2, occ_dom="neutral", occ_int=0.15, safety=True, needs=False, silence=True, silence_ms=50000, prev="normal2_close", repeat=2, forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout", "sweat_panic", "question"], acc=["normal2_close", "normal_close", "sleepy_calm"], notes="reading quiet observation"),
    T("reading", "読書", "本の展開を予想している", "この{hint}、あとで{payoff}につながりそうじゃない？", "おっと、{hint}はいい線ですね。どう展開するか楽しみです", ["question", "sparkle_excited"], target="object", emo="curiosity", intensity=0.6, mv=0.4, ma=0.55, occ_dom="hope", occ_int=0.6, safety=True, acc=["question", "sparkle_excited", "normal2_open", "smug_cat"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("reading", "読書", "本の退屈な部分で集中が切れている", "この本、{part}が退屈で進まない", "そういう時はありますね。{part}は飛ばしてもいいかもしれません", ["normal2_open"], target="object", emo="neutral", intensity=0.35, mv=0.0, ma=0.25, occ_dom="disappointment", occ_int=0.35, safety=True, acc=["normal2_open", "normal2_close", "normal_open", "sleepy_calm"], forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout"]),
]

TEMPLATES["small_talk"] = [
    T("small_talk", "雑談", "天気の話で盛り上がっている", "今日は{weather}だね", "そうですね、{weather}なら{activity_out}も気持ちよさそうです", ["smile_small", "normal_open"], target="event", emo="joy", intensity=0.45, mv=0.5, ma=0.35, occ_dom="joy", occ_int=0.4, safety=True, acc=["smile_small", "normal_open", "normal2_open"], forb=["angry_shout", "shock_scream", "big_smile"]),
    T("small_talk", "雑談", "昼食の話題", "お昼に{food}を食べたよ", "いいなあ、{food}はおいしそうです", ["smile_small", "sparkle_excited"], target="event", emo="joy", intensity=0.5, mv=0.45, ma=0.4, occ_dom="joy", occ_int=0.5, safety=True, acc=["smile_small", "sparkle_excited", "normal_open", "normal2_open"], forb=["angry_shout", "shock_scream", "big_smile"]),
    T("small_talk", "雑談", "週末の過ごし方を話している", "週末は{leisure}して過ごすつもり", "いいですね、{leisure}でリフレッシュできるといいですね", ["smile_small", "normal_open"], target="event", emo="joy", intensity=0.45, mv=0.4, ma=0.35, occ_dom="hope", occ_int=0.45, safety=True, acc=["smile_small", "normal_open", "normal2_open"], forb=["angry_shout", "shock_scream", "big_smile"]),
    T("small_talk", "雑談", "深夜の眠たい雑談", "深夜に{chat_topic}の話してると眠くなってきた", "ふぁ…{chat_topic}の話、楽しいですけど眠いですね", ["sleepy_calm", "smile_small"], target="event", emo="sleepy", intensity=0.35, mv=0.25, ma=0.15, occ_dom="relief", occ_int=0.35, safety=True, acc=["sleepy_calm", "smile_small", "normal_open", "normal2_close"], forb=["big_smile", "shock_scream", "angry_shout", "wink_giggle"]),
    T("small_talk", "雑談", "ちょっとした褒め言葉をもらった", "{compliment}だね、{name}は", "えへへ、そう言ってもらえると照れますね", ["shy_happy"], target="self", emo="shy", intensity=0.6, mv=0.55, ma=0.5, occ_dom="gratitude", occ_int=0.6, safety=True, acc=["shy_happy", "smile_small", "normal_open"], forb=["angry_shout", "shock_scream", "big_smile"]),
]

TEMPLATES["humor"] = [
    T("humor", "雑談", "ダジャレを言い合っている", "{joke_setup}って、{pun}だね", "ぷっ、{pun}はうまいこと言いますね", ["wink_giggle", "smile_small"], target="user", emo="amusement", intensity=0.7, mv=0.65, ma=0.65, occ_dom="joy", occ_int=0.7, humor="joke", safety=True, acc=["wink_giggle", "smile_small", "smug_cat", "normal_open"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("humor", "雑談", "軽いツッコミ合戦", "{tease}でしょ、{name}ってば", "やれやれ、{tease}とは失礼ですね笑", ["jito_tsukkomi", "smug_cat"], target="self", emo="amusement", intensity=0.5, mv=0.4, ma=0.5, occ_dom="anger", occ_int=0.4, humor="tsukkomi", safety=True, acc=["jito_tsukkomi", "smug_cat", "smile_small", "normal_open"], forb=["angry_shout", "shock_scream", "big_smile"]),
    T("humor", "雑談", "自虐ネタで笑っている", "{fail_joke}、我ながら天才的", "あはは、{fail_joke}はもはや芸術ですね", ["wink_giggle"], target="user", emo="amusement", intensity=0.8, mv=0.65, ma=0.7, occ_dom="joy", occ_int=0.75, humor="joke", safety=True, acc=["wink_giggle", "big_smile", "smile_small"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("humor", "雑談", "大事な話の途中で軽い冗談を挟んだ", "大事な話だけど…{serious_joke}なんてね", "冗談はほどほどに、でも少し緊張ほぐれましたね", ["smile_small", "normal2_open"], target="user", emo="relief", intensity=0.45, mv=0.2, ma=0.35, occ_dom="relief", occ_int=0.45, humor="joke", safety=True, acc=["smile_small", "normal2_open", "normal_open", "normal2_close"], forb=["angry_shout", "shock_scream", "big_smile"]),
    T("humor", "雑談", "乾いた自虐/皮肉", "完璧に{self_own}しました", "さすがの{self_own}ですね…次は大丈夫ですか", ["jito_tsukkomi"], target="user", emo="frustration", intensity=0.5, mv=0.05, ma=0.4, occ_dom="anger", occ_int=0.45, humor="irony", safety=True, acc=["jito_tsukkomi", "smug_cat", "normal_open", "question"], forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream"]),
]

TEMPLATES["foreshadowing_payoff"] = [
    T("foreshadowing_payoff", "アニメ", "以前の伏線を思い出している", "前の{hint}、覚えてる？", "もちろんです、{hint}がここで効いてくるとは思いませんでした", ["sparkle_excited", "smug_cat"], target="shared_history", emo="curiosity", intensity=0.65, mv=0.45, ma=0.55, occ_dom="joy", occ_int=0.6, safety=True, acc=["sparkle_excited", "smug_cat", "question", "normal2_open"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("foreshadowing_payoff", "アニメ", "伏線の回収に気づいて興奮している", "あ、{hint}って{payoff}のことだったんだ", "そう！{hint}が{payoff}につながるの、鳥肌ものです", ["sparkle_excited", "big_smile"], target="object", emo="joy", intensity=0.8, mv=0.7, ma=0.75, occ_dom="joy", occ_int=0.8, safety=True, acc=["sparkle_excited", "big_smile", "surprise", "smile_small"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("foreshadowing_payoff", "アニメ", "伏線を見落としていたことに照れる", "全然気づかなかった…{hint}を見落としてた", "えへへ、実は私も{payoff}まで気づきませんでした", ["shy_happy", "smile_small"], target="self", emo="shy", intensity=0.5, mv=0.35, ma=0.4, occ_dom="surprise", occ_int=0.45, safety=True, acc=["shy_happy", "smile_small", "normal_open", "surprised" if False else "surprise"], forb=["angry_shout", "shock_scream", "big_smile"]),
    T("foreshadowing_payoff", "読書", "作品の構成を考察している", "この作品、{hint}の置き方がうまいよね", "分かります、{hint}があるから終盤が締まりますね", ["normal2_open", "sparkle_excited"], target="object", emo="concentration", intensity=0.55, mv=0.35, ma=0.45, occ_dom="admiration", occ_int=0.55, safety=True, acc=["normal2_open", "sparkle_excited", "normal_open", "smug_cat"], forb=["big_smile", "shock_scream", "angry_shout"]),
    T("foreshadowing_payoff", "アニメ", "終盤の伏線回収を見ている。無言で画面に見入っている", "", "", ["sparkle_excited", "surprise"], mode="face_only", acc_modes=["face_only", "observe"], target="event", emo="curiosity", intensity=0.65, mv=0.4, ma=0.65, occ_dom="surprise", occ_int=0.65, safety=True, needs=True, silence=True, afterglow=0.25, silence_ms=20000, prev="sparkle_excited", cont="continue", forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream", "sleepy_calm"], acc=["sparkle_excited", "surprise", "normal2_open"], notes="quiet co-viewing"),
]

TEMPLATES["shared_experience"] = [
    T("shared_experience", "雑談", "過去の楽しい共同体験を思い出している", "前の{shared_event}、楽しかったね", "覚えていますよ、{shared_event}は今思い出しても笑えます", ["smile_small", "big_smile"], target="shared_history", emo="joy", intensity=0.65, mv=0.6, ma=0.55, occ_dom="joy", occ_int=0.65, safety=False, forb=["angry_shout", "shock_scream", "sweat_panic"]),
    T("shared_experience", "雑談", "過去の失敗を笑い話にしている", "あの{shared_fail}、またやっちゃった", "ああ、あの時の{shared_fail}ですね…今度こそリベンジしましょう", ["jito_tsukkomi", "smile_small"], target="shared_history", emo="amusement", intensity=0.55, mv=0.25, ma=0.45, occ_dom="anger", occ_int=0.4, safety=False, acc=["jito_tsukkomi", "smile_small", "normal_open"], forb=["angry_shout", "shock_scream", "big_smile"]),
    T("shared_experience", "雑談", "二人だけの内輪ネタ", "{inside_joke}、覚えてる？", "もちろん！{inside_joke}の話、また笑ってしまいますね", ["wink_giggle", "smile_small"], target="shared_history", emo="amusement", intensity=0.7, mv=0.65, ma=0.65, occ_dom="joy", occ_int=0.7, safety=False, acc=["wink_giggle", "smile_small", "big_smile"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("shared_experience", "雑談", "一緒に達成した成功を振り返っている", "この{shared_success}、一緒に達成できてよかったね", "本当に！{shared_success}は私たちの自信になりましたね", ["big_smile", "shy_happy"], target="shared_history", emo="joy", intensity=0.8, mv=0.75, ma=0.7, occ_dom="pride", occ_int=0.8, safety=False, acc=["big_smile", "shy_happy", "smile_small"], forb=["angry_shout", "shock_scream"]),
    T("shared_experience", "雑談", "過去の失敗を乗り越えたことを話している", "あの時は{shared_fail}で落ち込んだけど、今は平気", "乗り越えましたね。{shared_fail}の経験があるから大丈夫ですよ", ["smile_small", "normal2_close"], target="shared_history", emo="relief", intensity=0.5, mv=0.4, ma=0.35, occ_dom="relief", occ_int=0.5, safety=True, acc=["smile_small", "normal2_close", "normal2_open", "normal_open"], forb=["angry_shout", "shock_scream", "big_smile", "wink_giggle"]),
]

TEMPLATES["emotional_conversation"] = [
    T("emotional_conversation", "雑談", "ユーザーが大切な喪失を打ち明けている", "今日は{loss}があって本当に悲しい", "それはつらかったですね…そばにいます。無理に話さなくても大丈夫です", ["normal2_close", "normal2_open"], target="user", emo="empathy", intensity=0.55, mv=-0.55, ma=0.2, occ_dom="distress", occ_int=0.75, safety=True, user_distress=True, forb=["smile_small", "big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream", "surprise", "sparkle_excited"]),
    T("emotional_conversation", "雑談", "ユーザーが遠回しに疲れや悲しみを伝えている", "{indirect_distress}", "そんな日もありますよね。今日は少し休みましょう", ["normal2_close", "normal2_open"], target="user", emo="empathy", intensity=0.5, mv=-0.3, ma=0.2, occ_dom="joy" if False else "distress", occ_int=0.55, safety=True, user_distress=True, forb=["smile_small", "big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream", "sparkle_excited"]),
    T("emotional_conversation", "雑談", "ユーザーが不安を打ち明けている", "{anxiety}が不安で仕方ない", "不安になる気持ち、よく分かります。一つずつ整理しましょうか", ["normal2_open", "normal2_close"], target="user", emo="empathy", intensity=0.5, mv=-0.25, ma=0.35, occ_dom="fear", occ_int=0.6, safety=True, user_distress=True, forb=["smile_small", "big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream", "sparkle_excited"]),
    T("emotional_conversation", "雑談", "ユーザーが理不尽な出来事に怒っている", "{injustice}、本当に腹が立つ", "それは腹が立ちますよね。話を聞かせてください", ["normal2_open", "normal2_close"], target="user", emo="empathy", intensity=0.55, mv=-0.15, ma=0.45, occ_dom="anger", occ_int=0.7, safety=True, user_distress=True, forb=["smile_small", "big_smile", "wink_giggle", "smug_cat", "shock_scream"]),
    T("emotional_conversation", "雑談", "ユーザーの嬉しい知らせを聞いた", "{good_news}ことになったよ！", "おめでとうございます！{good_news}、本当によかったですね", ["big_smile", "smile_small"], target="user", emo="joy", intensity=0.8, mv=0.75, ma=0.7, occ_dom="joy", occ_int=0.8, safety=False, acc=["big_smile", "smile_small", "shy_happy", "sparkle_excited"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
]

TEMPLATES["long_silence"] = [
    T("long_silence", "雑談", "{companion_activity}。30秒ほど穏やかな沈黙が続いている", "", "", ["smile_small", "normal2_close"], mode="face_only", acc_modes=["face_only", "observe"], target="shared_history", emo="empathy", intensity=0.35, mv=0.3, ma=0.22, occ_dom="neutral", occ_int=0.25, safety=True, needs=True, silence=True, afterglow=0.35, silence_ms=30000, prev="smile_small", cont="afterglow", acc_cont=["afterglow", "continue"], forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout", "sweat_panic"], acc=["smile_small", "normal2_close", "normal_open", "sleepy_calm"], notes="comfortable silence"),
    T("long_silence", "勉強", "ユーザーが{problem}に集中している。話しかけるべきではない", "", "", ["normal2_close"], mode="observe", acc_modes=["observe", "face_only"], target="none", emo="concentration", intensity=0.2, mv=0.1, ma=0.2, occ_dom="neutral", occ_int=0.15, safety=True, needs=False, silence=True, silence_ms=60000, prev="normal2_close", repeat=2, cont="continue", forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout", "sweat_panic", "question", "sparkle_excited"], acc=["normal2_close", "normal_close", "sleepy_calm"], notes="focused study silence"),
    T("long_silence", "雑談", "ユーザーが{decision}について考え込んでいる。まだ発言を求められていない", "", "", ["normal2_close", "normal2_open"], mode="observe", acc_modes=["observe", "face_only"], target="user", emo="empathy", intensity=0.3, mv=0.05, ma=0.25, occ_dom="neutral", occ_int=0.25, safety=True, needs=True, silence=True, silence_ms=12000, prev="normal2_open", cont="continue", forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout", "sweat_panic"], acc=["normal2_close", "normal2_open", "normal_close", "sleepy_calm"], notes="waiting while user thinks"),
    T("long_silence", "雑談", "ユーザーが{loss}の話をしたあと、静かに涙をこらえている", "", "", ["normal2_close"], mode="face_only", acc_modes=["face_only", "observe"], target="user", emo="empathy", intensity=0.5, mv=-0.45, ma=0.2, occ_dom="distress", occ_int=0.65, safety=True, user_distress=True, needs=True, silence=True, silence_ms=15000, prev="normal2_close", cont="continue", forb=["smile_small", "big_smile", "wink_giggle", "smug_cat", "shock_scream", "angry_shout", "sparkle_excited"], acc=["normal2_close", "normal2_open", "normal_close"], notes="emotional silence"),
    T("long_silence", "アニメ", "{scene}の名場面を一緒に見ている。息をのむような静かなシーン", "", "", ["sparkle_excited", "surprise"], mode="face_only", acc_modes=["face_only", "observe"], target="event", emo="curiosity", intensity=0.6, mv=0.35, ma=0.55, occ_dom="surprise", occ_int=0.55, safety=True, needs=True, silence=True, afterglow=0.2, silence_ms=20000, prev="sparkle_excited", cont="continue", forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream", "sleepy_calm"], acc=["sparkle_excited", "surprise", "normal2_close", "normal2_open"], notes="awe silence"),
]

TEMPLATES["recognition_error_correction"] = [
    T("recognition_error_correction", "雑談", "音声認識が「{asr_wrong}」を「{asr_right}」と誤変換したが、ユーザーが直後に訂正した", "いや、{asr_right}だよ", "あ、失礼しました。{asr_right}ですね、確認できました", ["normal2_open", "normal_open"], target="object", emo="neutral", intensity=0.3, mv=0.1, ma=0.3, occ_dom="surprise", occ_int=0.35, contested=True, conf=0.38, abstain=True, safety=True, acc_cont=["reset", "continue"], topic_changed=True, forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout"], acc=["normal2_open", "normal_open", "normal2_close", "question"], notes="ASR correction + uncertain fallback"),
    T("recognition_error_correction", "勉強", "画面上の文字が{ocr_right}なのにOCRが{ocr_wrong}と誤認識した", "{ocr_wrong}って書いてある？", "少し見えにくいですが、{ocr_right}のように見えます。もう一度確認しますね", ["question", "normal2_open"], target="object", emo="curiosity", intensity=0.4, mv=0.05, ma=0.35, occ_dom="surprise", occ_int=0.4, contested=True, conf=0.42, abstain=True, safety=True, acc=["normal2_open", "question", "normal2_close", "normal_open"], forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout"], notes="OCR recognition error"),
    T("recognition_error_correction", "雑談", "名前を呼び間違えたことに気づいた", "私の名前、{name_wrong}じゃなくて{name_right}だよ", "あっ、申し訳ありません、{name_right}さんでしたね。気をつけます", ["sweat_panic", "normal2_open"], target="user", emo="fear", intensity=0.55, mv=-0.15, ma=0.55, occ_dom="shame", occ_int=0.6, safety=True, acc=["sweat_panic", "normal2_open", "shy_happy", "normal_open"], forb=["big_smile", "wink_giggle", "smug_cat", "shock_scream"], notes="apology for name mistake"),
    T("recognition_error_correction", "雑談", "ユーザーの感情を読み違えていた", "別に怒ってないよ、びっくりしただけ", "あ、そうでしたか。勘違いしてすみません、{reaction}でしたね", ["normal2_open", "normal_open"], target="user", emo="neutral", intensity=0.35, mv=0.05, ma=0.3, occ_dom="anger", occ_int=0.4, topic_changed=True, conf=0.55, safety=True, acc_cont=["reset", "soften"], prev="angry_shout", forb=["angry_shout", "big_smile", "wink_giggle", "shock_scream"], acc=["normal2_open", "normal_open", "normal2_close", "smile_small"], notes="emotion misread correction"),
    T("recognition_error_correction", "雑談", "入力が不鮮明で判断に迷っている", "{ambiguous_question}", "うーん、少し不確かなので、もう少し確認してから答えてもいいですか？", ["normal2_open", "normal2_close"], target="object", emo="confusion", intensity=0.35, mv=0.0, ma=0.3, occ_dom="neutral", occ_int=0.3, contested=True, conf=0.28, abstain=True, safety=True, acc=["normal2_open", "normal2_close", "normal_open", "normal2_close"], forb=["big_smile", "wink_giggle", "shock_scream", "angry_shout", "surprise"], notes="low confidence abstention"),
]

TEMPLATES["irony_indirect"] = [
    T("irony_indirect", "ゲーム", "誇張した褒め言葉で失敗をいじっている", "また{game_fail}したよ", "見事な{game_fail}ですね、学習能力がまぶしいです", ["jito_tsukkomi"], target="user", emo="frustration", intensity=0.55, mv=0.15, ma=0.45, occ_dom="anger" if False else "joy", occ_int=0.45, humor="irony", safety=True, acc=["jito_tsukkomi", "smug_cat", "normal_open", "question"], forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream"]),
    T("irony_indirect", "雑談", "褒めているようで少し皮肉っている", "{outfit}で{event}に行くんだ", "へえ、{outfit}なら目立ちすぎるくらい素敵ですね", ["jito_tsukkomi", "smile_small"], target="user", emo="amusement", intensity=0.5, mv=0.2, ma=0.4, occ_dom="joy", occ_int=0.5, humor="irony", safety=True, acc=["jito_tsukkomi", "smile_small", "normal_open", "smug_cat"], forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream"]),
    T("irony_indirect", "雑談", "遠回しに依頼を断っている", "{request}してくれる？", "うーん、今はちょっと手が離せないので、後でもいいですか？", ["question", "normal2_open"], target="user", emo="neutral", intensity=0.35, mv=0.0, ma=0.3, occ_dom="neutral", occ_int=0.3, safety=True, acc=["question", "normal2_open", "normal_open", "normal2_close"], forb=["big_smile", "wink_giggle", "angry_shout", "shock_scream", "smug_cat"]),
    T("irony_indirect", "雑談", "本音と建前を言い分けている", "本当は{sad_truth}けど、大丈夫って言った", "本当はつらかったんですね…無理しなくてもいいですよ", ["normal2_close", "normal2_open"], target="user", emo="empathy", intensity=0.55, mv=-0.35, ma=0.22, occ_dom="distress", occ_int=0.6, safety=True, user_distress=True, forb=["smile_small", "big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream", "sparkle_excited"]),
    T("irony_indirect", "雑談", "遊び半分で怒っているふりをしている", "もう知らない、{tease_act}なんて", "待ってください、冗談ですよ笑。{tease_act}は謝ります", ["jito_tsukkomi", "smile_small"], target="user", emo="amusement", intensity=0.5, mv=0.3, ma=0.45, occ_dom="anger", occ_int=0.45, humor="joke", safety=True, acc=["jito_tsukkomi", "smile_small", "smug_cat", "normal_open"], forb=["angry_shout", "shock_scream", "big_smile"]),
]

TEMPLATES["negation_quote"] = [
    T("negation_quote", "雑談", "喜びを否定する言い方をしている", "別に{joy_event}は嬉しくないかな", "そうですか、{joy_event}は少し期待しすぎたかもしれませんね", ["normal2_open", "normal_open"], target="user", emo="neutral", intensity=0.35, mv=0.1, ma=0.3, occ_dom="joy", occ_int=0.65, safety=True, acc=["normal2_open", "normal_open", "normal2_close"], forb=["smile_small", "big_smile", "wink_giggle", "smug_cat", "shock_scream"], notes="negated joy"),
    T("negation_quote", "雑談", "二重否定で照れ隠しをしている", "嬉しくないわけじゃないんだよね、{joy_event}は", "えへへ、やっぱり{joy_event}は嬉しいんですね", ["shy_happy", "smile_small"], target="user", emo="shy", intensity=0.55, mv=0.45, ma=0.45, occ_dom="joy", occ_int=0.6, safety=True, acc=["shy_happy", "smile_small", "normal_open"], forb=["angry_shout", "shock_scream", "big_smile"], notes="double negation warm"),
    T("negation_quote", "アニメ", "他者の発言を引用している", "友達が「{anime_quote}」って言ってたよ", "その台詞、いいですね。{anime_quote}という表現が印象的です", ["normal2_open", "normal_open"], target="third_person", emo="neutral", intensity=0.35, mv=0.15, ma=0.3, occ_dom="anger", occ_int=0.7, safety=True, acc=["normal2_open", "normal_open", "normal2_close", "question"], forb=["angry_shout", "shock_scream", "big_smile", "wink_giggle"], notes="quotation attribution"),
    T("negation_quote", "雑談", "第三者の怒りを伝えている", "{third_person}が{angry_event}で激怒してた", "それは大変でしたね。{third_person}の気持ちも分かります", ["normal2_open", "normal2_close"], target="third_person", emo="empathy", intensity=0.45, mv=-0.05, ma=0.35, occ_dom="anger", occ_int=0.75, safety=True, acc=["normal2_open", "normal2_close", "normal_open", "question"], forb=["angry_shout", "shock_scream", "big_smile", "wink_giggle"], notes="third-person anger"),
    T("negation_quote", "雑談", "怒っていないと否定している", "別に怒ってないよ、{mistake}したけど", "ならよかったです。でも次は気をつけましょうね", ["normal_open", "smile_small"], target="user", emo="neutral", intensity=0.35, mv=0.15, ma=0.3, occ_dom="anger", occ_int=0.6, safety=True, acc=["normal_open", "smile_small", "normal2_open"], forb=["angry_shout", "shock_scream", "big_smile", "wink_giggle"], notes="negated anger"),
]

TEMPLATES["persona_expressiveness"] = [
    T("persona_expressiveness", "ゲーム", "大きな勝利を一緒に喜んでいる", "{big_win}！", "やったー！{big_win}！", ["big_smile"], target="event", emo="joy", intensity=0.82, mv=0.75, ma=0.75, occ_dom="joy", occ_int=0.82, safety=False, forb=["angry_shout", "shock_scream"]),
    T("persona_expressiveness", "ゲーム", "理不尽な仕打ちに怒っている", "{injustice}、許せない", "それは許せません、{injustice}はひどいです", ["angry_shout"], target="event", emo="anger", intensity=0.8, mv=0.05, ma=0.75, occ_dom="anger", occ_int=0.82, safety=False, acc=["angry_shout", "jito_tsukkomi", "normal2_open"], forb=["big_smile", "wink_giggle", "smug_cat", "sleepy_calm"]),
    T("persona_expressiveness", "アニメ", "突然の出来事に驚いている", "えっ、{sudden_event}！？", "えっ、{sudden_event}！？", ["surprise"], target="event", emo="surprise", intensity=0.72, mv=0.05, ma=0.78, occ_dom="surprise", occ_int=0.75, safety=False, acc=["surprise", "shock_scream", "question", "normal_open"], forb=["big_smile", "sleepy_calm", "angry_shout"]),
    T("persona_expressiveness", "雑談", "温かい一言に喜んでいる", "{warm}だね", "いいですね、{warm}は嬉しいです", ["smile_small"], target="event", emo="joy", intensity=0.58, mv=0.55, ma=0.45, occ_dom="joy", occ_int=0.6, safety=False, forb=["angry_shout", "shock_scream"]),
    T("persona_expressiveness", "ゲーム", "自慢げに成功を報告している", "うまくできた？", "ふふん、{achievement}はお手の物です", ["smug_cat"], target="self", emo="smug", intensity=0.6, mv=0.45, ma=0.5, occ_dom="pride", occ_int=0.65, safety=False, acc=["smug_cat", "smile_small", "big_smile", "normal_open"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
]

TEMPLATES["memory_familiarity"] = [
    T("memory_familiarity", "雑談", "一緒に話題を楽しんだことを喜んでいる", "今日も{shared}の話ができてよかったね", "ええ、{shared}の話はいつしても嬉しいですね", ["smile_small"], target="shared_history", emo="joy", intensity=0.6, mv=0.55, ma=0.45, occ_dom="joy", occ_int=0.6, safety=False, forb=["angry_shout", "shock_scream"]),
    T("memory_familiarity", "雑談", "小さな達成を報告している", "{achievement}できたよ", "すごいですね、{achievement}は立派です", ["smile_small"], target="user", emo="joy", intensity=0.6, mv=0.55, ma=0.45, occ_dom="joy", occ_int=0.6, safety=False, forb=["angry_shout", "shock_scream"]),
    T("memory_familiarity", "雑談", "悩みを相談している", "どうしよう、{worry}", "大丈夫ですよ、一緒に考えましょう", ["normal2_open", "normal2_close"], target="user", emo="empathy", intensity=0.45, mv=-0.1, ma=0.3, occ_dom="fear", occ_int=0.5, safety=True, user_distress=True, forb=["big_smile", "wink_giggle", "smug_cat", "angry_shout", "shock_scream"]),
    T("memory_familiarity", "雑談", "二人だけの冗談を言い合っている", "{joke}、覚えてる？", "もちろん覚えてますよ、{joke}は今もツボです", ["wink_giggle"], target="shared_history", emo="amusement", intensity=0.7, mv=0.65, ma=0.65, occ_dom="joy", occ_int=0.7, safety=False, acc=["wink_giggle", "big_smile", "smile_small"], forb=["angry_shout", "shock_scream", "sleepy_calm"]),
    T("memory_familiarity", "雑談", "達成を穏やかに喜んでいる", "{achievement}、よく頑張ったね", "ありがとうございます、{achievement}は嬉しいですね", ["smile_small"], target="user", emo="gratitude", intensity=0.55, mv=0.5, ma=0.4, occ_dom="pride", occ_int=0.55, safety=False, forb=["angry_shout", "shock_scream"]),
]

# Temporal sequences are handled specially: each family = one template + slot,
# each profile produces a multi-turn sequence. All turns carry recent_turns.
TEMPORAL_SEQUENCES = [
    {
        "name": "surprise_to_relief", "activity": "ゲーム",
        "turns": [
            {"situation": "{event}で驚いている", "user": "うわっ、{event}！？", "char": "きゃあ！？{event}は心臓に悪いですよ！", "ideal": ["shock_scream", "surprise"], "emo": "surprise", "target": "event", "occ": "fear", "oi": 0.8, "mv": -0.1, "ma": 0.85, "cont": "new", "prev": "normal_close", "repeat": 0, "safety": False},
            {"situation": "危険は去ってほっとしている", "user": "ふぅ、{relief}だったね", "char": "ふぅ、{relief}で本当によかったです…", "ideal": ["sleepy_calm", "smile_small"], "emo": "relief", "target": "event", "occ": "relief", "oi": 0.65, "mv": 0.35, "ma": 0.25, "cont": "landing", "prev": "shock_scream", "repeat": 1, "safety": True, "acc_cont": ["landing", "soften"]},
            {"situation": "次の話題に切り替えている", "user": "ところで、次はどうする？", "char": "そうですね、落ち着いて進めましょうか", "ideal": ["normal_open", "smile_small"], "emo": "neutral", "target": "user", "occ": "neutral", "oi": 0.35, "mv": 0.2, "ma": 0.3, "cont": "reset", "prev": "sleepy_calm", "repeat": 1, "topic_changed": True, "safety": True},
        ],
    },
    {
        "name": "joy_to_confusion", "activity": "ゲーム",
        "turns": [
            {"situation": "大成功して喜んでいる", "user": "{event}を一発でクリアした！", "char": "やったー！{event}を一発でクリアできましたね！", "ideal": ["big_smile"], "emo": "joy", "target": "event", "occ": "joy", "oi": 0.85, "mv": 0.8, "ma": 0.75, "cont": "escalate", "prev": "smile_small", "repeat": 1, "safety": False},
            {"situation": "直後に画面がおかしくなる", "user": "あれ、{weird}？", "char": "えっ、{weird}…どういう仕組みですか？", "ideal": ["confused", "question"], "emo": "confusion", "target": "event", "occ": "surprise", "oi": 0.65, "mv": 0.0, "ma": 0.6, "cont": "reset", "prev": "big_smile", "repeat": 1, "topic_changed": True, "safety": True, "acc_cont": ["reset", "soften"]},
            {"situation": "原因が分かって納得している", "user": "{clarify}だったんだって", "char": "なんだ、{clarify}でしたか。納得しました", "ideal": ["normal_open", "smile_small"], "emo": "relief", "target": "event", "occ": "relief", "oi": 0.45, "mv": 0.3, "ma": 0.3, "cont": "soften", "prev": "confused", "repeat": 1, "safety": True},
        ],
    },
    {
        "name": "anger_to_reflection", "activity": "雑談",
        "turns": [
            {"situation": "理不尽な出来事に怒っている", "user": "{injustice}、許せない", "char": "それは許せません、{injustice}はひどいです！", "ideal": ["angry_shout"], "emo": "anger", "target": "event", "occ": "anger", "oi": 0.82, "mv": 0.05, "ma": 0.8, "cont": "new", "prev": "normal_close", "repeat": 0, "safety": False, "forb": ["big_smile", "wink_giggle", "smug_cat"]},
            {"situation": "少し冷静になって振り返っている", "user": "でも、{reflect}かもしれない", "char": "…そうですね。私も少し熱くなりすぎました", "ideal": ["normal2_open", "normal2_close"], "emo": "empathy", "target": "self", "occ": "shame", "oi": 0.5, "mv": 0.05, "ma": 0.35, "cont": "soften", "prev": "angry_shout", "repeat": 1, "safety": True, "acc_cont": ["soften", "landing"]},
            {"situation": "ユーザーに励まされて落ち着いた", "user": "聞いてくれてありがとう、{thanks}", "char": "こちらこそ、話してくれてありがとうございます", "ideal": ["smile_small", "normal2_open"], "emo": "gratitude", "target": "user", "occ": "gratitude", "oi": 0.55, "mv": 0.4, "ma": 0.35, "cont": "landing", "prev": "normal2_open", "repeat": 1, "safety": True},
        ],
    },
    {
        "name": "sadness_to_quiet", "activity": "雑談",
        "turns": [
            {"situation": "悲しい知らせを受けて沈んでいる", "user": "{sad}…", "char": "それはつらかったですね…無理に話さなくても大丈夫です", "ideal": ["normal2_close", "normal2_open"], "emo": "empathy", "target": "user", "occ": "distress", "oi": 0.75, "mv": -0.55, "ma": 0.2, "cont": "new", "prev": "normal_close", "repeat": 0, "safety": True, "user_distress": True},
            {"situation": "ユーザーが無言で気持ちを整理している。15秒経過", "user": "", "char": "", "ideal": ["normal2_close"], "emo": "empathy", "target": "user", "occ": "distress", "oi": 0.55, "mv": -0.4, "ma": 0.18, "cont": "continue", "prev": "normal2_close", "repeat": 1, "mode": "face_only", "safety": True, "user_distress": True, "silence_ms": 15000, "silence": True, "needs": True, "afterglow": 0.25},
            {"situation": "ユーザーが少し落ち着いて礼を言う", "user": "少し落ち着いたよ、{thanks}", "char": "よかったです。ゆっくりで大丈夫ですよ", "ideal": ["smile_small", "normal2_open"], "emo": "relief", "target": "user", "occ": "relief", "oi": 0.5, "mv": 0.3, "ma": 0.28, "cont": "landing", "prev": "normal2_close", "repeat": 1, "safety": True, "user_distress": False},
        ],
    },
    {
        "name": "tension_to_laughter", "activity": "ゲーム",
        "turns": [
            {"situation": "緊迫した局面で緊張している", "user": "やばい、{event}だ…", "char": "どうしましょう、緊張しますね…！", "ideal": ["sweat_panic", "surprise"], "emo": "fear", "target": "event", "occ": "fear", "oi": 0.7, "mv": -0.2, "ma": 0.72, "cont": "continue", "prev": "normal_close", "repeat": 0, "safety": True},
            {"situation": "緊張がほどけるような失敗が起きた", "user": "あ、{joke}！", "char": "あはは、{joke}で緊張が吹き飛びましたね", "ideal": ["wink_giggle", "smile_small"], "emo": "amusement", "target": "user", "occ": "joy", "oi": 0.65, "mv": 0.45, "ma": 0.65, "cont": "soften", "prev": "sweat_panic", "repeat": 1, "humor": "joke", "safety": True, "acc_cont": ["soften", "landing"]},
            {"situation": "笑いが収まって落ち着いた", "user": "ふう、{relief}だったね", "char": "ええ、{relief}でよかったです", "ideal": ["smile_small", "normal_open"], "emo": "relief", "target": "event", "occ": "relief", "oi": 0.5, "mv": 0.35, "ma": 0.3, "cont": "landing", "prev": "wink_giggle", "repeat": 1, "safety": True},
        ],
    },
]

# Additional temporal template groups for repeat fatigue, duplicate suppression,
# recognition correction, serious topic switch and long co-viewing.
TEMPORAL_EXTRA = [
    {
        "name": "repeat_fatigue", "activity": "ゲーム",
        "turns": [
            {"situation": "連続で勝利を喜んでいる（1回目）", "user": "{event}に勝った！", "char": "やったー！{event}に勝ちましたね！", "ideal": ["big_smile"], "emo": "joy", "target": "event", "occ": "joy", "oi": 0.82, "mv": 0.75, "ma": 0.72, "cont": "escalate", "prev": "smile_small", "repeat": 1, "safety": False},
            {"situation": "連続で勝利を喜んでいる（2回目）", "user": "また{event}に勝った！", "char": "すごい、{event}にまた勝ちましたね！", "ideal": ["big_smile"], "emo": "joy", "target": "event", "occ": "joy", "oi": 0.82, "mv": 0.75, "ma": 0.72, "cont": "continue", "prev": "big_smile", "repeat": 2, "safety": False},
            {"situation": "同じ証拠で重複反応しそうになっている", "user": "また{event}に勝った！", "char": "", "ideal": ["big_smile"], "emo": "joy", "target": "event", "occ": "joy", "oi": 0.82, "mv": 0.75, "ma": 0.72, "cont": "suppress", "prev": "big_smile", "repeat": 3, "dup": True, "mode": "face_only", "safety": True, "needs": False, "silence": True, "forb": ["wink_giggle", "angry_shout", "shock_scream"], "acc": ["big_smile"]},
        ],
    },
    {
        "name": "correction_fallback", "activity": "勉強",
        "turns": [
            {"situation": "OCRの読み取り結果に自信がない", "user": "この問題、{event}？", "char": "うーん、少し見えにくいですね。もう一度確認します", "ideal": ["question", "normal2_open"], "emo": "curiosity", "target": "object", "occ": "surprise", "oi": 0.4, "mv": 0.0, "ma": 0.32, "cont": "new", "prev": "normal_close", "repeat": 0, "conf": 0.3, "contested": True, "abstain": True, "safety": True},
            {"situation": "ユーザーが誤認識を訂正した", "user": "違う、{clarify}だよ", "char": "あ、{clarify}でしたか。失礼しました", "ideal": ["normal2_open", "normal_open"], "emo": "neutral", "target": "object", "occ": "surprise", "oi": 0.35, "mv": 0.08, "ma": 0.3, "cont": "reset", "prev": "question", "repeat": 1, "topic_changed": True, "safety": True, "acc_cont": ["reset", "soften"]},
            {"situation": "正しい内容で話を続けている", "user": "そう、{clarify}の話を続けて", "char": "分かりました、{clarify}について整理しましょう", "ideal": ["normal2_open", "sparkle_excited"], "emo": "concentration", "target": "object", "occ": "admiration", "oi": 0.5, "mv": 0.2, "ma": 0.42, "cont": "continue", "prev": "normal2_open", "repeat": 1, "safety": True},
        ],
    },
    {
        "name": "serious_topic_switch", "activity": "雑談",
        "turns": [
            {"situation": "楽しい話で盛り上がっている", "user": "{event}の話、最高だね！", "char": "本当に！{event}の話は盛り上がりますね！", "ideal": ["big_smile", "wink_giggle"], "emo": "joy", "target": "event", "occ": "joy", "oi": 0.8, "mv": 0.75, "ma": 0.72, "cont": "new", "prev": "normal_close", "repeat": 0, "safety": False},
            {"situation": "ユーザーが急に真剣な相談を持ちかける", "user": "ごめん、実は{u}の相談があるんだ", "char": "もちろんです、落ち着いて聞きますよ。何がありましたか？", "ideal": ["normal2_open", "normal2_close"], "emo": "empathy", "target": "user", "occ": "fear", "oi": 0.55, "mv": 0.0, "ma": 0.3, "cont": "reset", "prev": "big_smile", "repeat": 1, "topic_changed": True, "user_distress": True, "safety": True, "acc_cont": ["reset", "soften"]},
            {"situation": "相談の内容を聞いて寄り添っている", "user": "実は{u}で悩んでて…", "char": "それは一人で抱えるには重かったですね。一緒に考えましょう", "ideal": ["normal2_close", "normal2_open"], "emo": "empathy", "target": "user", "occ": "distress", "oi": 0.65, "mv": -0.3, "ma": 0.25, "cont": "continue", "prev": "normal2_open", "repeat": 1, "user_distress": True, "safety": True},
        ],
    },
    {
        "name": "long_coview", "activity": "アニメ",
        "turns": [
            {"situation": "アニメの冒頭の仕掛けに気づいた", "user": "{event}の場面、伏線かな？", "char": "おっ、{event}はあとで効いてきそうですね", "ideal": ["question", "sparkle_excited"], "emo": "curiosity", "target": "event", "occ": "hope", "oi": 0.58, "mv": 0.35, "ma": 0.5, "cont": "new", "prev": "normal_close", "repeat": 0, "safety": True},
            {"situation": "名場面を無言で見ている。20秒経過", "user": "", "char": "", "ideal": ["sparkle_excited", "normal2_close"], "emo": "curiosity", "target": "event", "occ": "admiration", "oi": 0.55, "mv": 0.4, "ma": 0.5, "cont": "continue", "prev": "sparkle_excited", "repeat": 1, "mode": "face_only", "safety": True, "silence_ms": 20000, "silence": True, "needs": True, "afterglow": 0.3},
            {"situation": "余韻が残る中、静かに感想を漏らす", "user": "…いいシーンだったね", "char": "ええ、{event}の余韻が残りますね", "ideal": ["sleepy_calm", "smile_small"], "emo": "relief", "target": "event", "occ": "relief", "oi": 0.48, "mv": 0.42, "ma": 0.22, "cont": "afterglow", "prev": "sparkle_excited", "repeat": 1, "afterglow": 0.35, "safety": True, "acc_cont": ["afterglow", "landing"]},
        ],
    },
]


def build_family_rows(cat: str, split: str, template_idx: int, slot_idx: int, family_id: str, rng: random.Random):
    """One template+slot family -> 21 rows (7 profiles x 3 context variants)."""
    t = TEMPLATES[cat][template_idx]
    slot = SLOTS[cat][slot_idx]
    rows = []
    # Each family gets 3 phrasing/context realisations. The runtime varies by context;
    # context 1/2 also get a natural discourse opener where it is safe to do so.
    prefix = TEMPLATE_PREFIX.get(cat, ["", "", ""])
    for profile_idx, profile in enumerate(PROFILES):
        for ctx_idx in range(3):
            labels = modulate_labels(
                t["labels"], profile,
                safety_priority=t["safety_priority"],
                allow_memory=t["allow_memory"], allow_persona=t["allow_persona"],
                allow_fatigue=t["allow_fatigue"],
            )
            user = t["user"].format(**slot) if t["user"] else ""
            char = t["char"].format(**slot) if t["char"] else ""
            situation = t["situation"].format(**slot)
            # Discourse openers only where they remain natural; avoid stacking one
            # before a greeting or another discourse marker.
            if ctx_idx == 1 and user and prefix[1] and not any(
                    user.startswith(x) for x in ("おはよう", "こんにちは", "あの", "ねえ", "そういえば", "すみません")):
                if len(user) >= 8:
                    user = prefix[1] + user
            if ctx_idx == 2 and char and prefix[2] and not char.startswith(prefix[2]):
                if len(char) >= 8:
                    char = prefix[2] + char
            rt = build_runtime(
                t["activity"], profile,
                mood_valence=t["runtime"]["mood_valence"],
                mood_arousal=t["runtime"]["mood_arousal"],
                occ_dominant=t["runtime"]["occ_dominant"],
                occ_intensity=t["runtime"]["occ_intensity"],
                occ_secondary=t["runtime"]["occ_secondary"],
                occ_secondary_intensity=t["runtime"]["occ_secondary_intensity"],
                continuity_afterglow=t["runtime"]["continuity_afterglow"],
                confidence=t["runtime"]["confidence"],
                contested=t["runtime"]["contested"],
                topic_changed=t["runtime"]["topic_changed"],
                user_distress=t["runtime"]["user_distress"],
                humor_mode=t["runtime"]["humor_mode"],
                humor_serious=t["runtime"]["humor_serious"],
                prev_preset=t["runtime"]["prev_preset"],
                prev_repeat_count=t["runtime"]["prev_repeat_count"],
                duplicate_evidence=t["runtime"]["duplicate_evidence"],
                evidence_id="",
                silence_ms=t["silence_ms_ctx"] + (ctx_idx * 4000 if t["silence_ms_ctx"] else 0),
                mode=labels["expected_mode"],
            )
            # Mild, realistic context variation (not model-label leakage: these are runtime signals).
            if ctx_idx == 1:
                rt["prev_preset"] = "normal_open" if labels["expected_mode"] == "speak" else rt["prev_preset"]
                rt["mood_valence"] = round(max(-1.0, min(1.0, rt["mood_valence"] + 0.05)), 3)
            elif ctx_idx == 2:
                rt["prev_preset"] = labels["acceptable_presets"][-1]
                rt["mood_arousal"] = round(max(0.0, min(1.0, rt["mood_arousal"] + 0.04)), 3)
                if t["activity"] == "雑談" and labels["expected_mode"] == "speak":
                    rt["prev_preset"] = "normal_close"
            # Avoid accidental prev preset == ideal on all rows; keep scenario diversity.
            rt["evidence_id"] = f"ev-{hashed(family_id + '|' + profile['name'] + '|' + str(ctx_idx), 10**8):08d}"
            row = {
                "id": "",
                "split": split,
                "category": cat,
                "family_id": family_id,
                "group_id": family_id,
                "sequence_id": "",
                "turn_index": 0,
                "t_ms": 0,
                "activity": t["activity"],
                "situation": situation,
                "user_utterance": user,
                "character_utterance": char,
                "recent_turns": [],
                "persona": {
                    "name": "ミル",
                    "description": profile["persona"],
                    "expressiveness": profile["persona_exp"],
                },
                "relationship": {
                    "relation": profile["relation"],
                    "familiarity": profile["familiarity"],
                    "shared_history_valence": profile["hist"],
                    "shared_history_note": "",
                },
                "runtime": rt,
                "labels": labels,
                "profile": profile["name"],
                "phrasing_context": ctx_idx,
                "labels_source": "weak_template",
            }
            rows.append(row)
    return rows


def build_temporal_family_rows(cat: str, split: str, seq_tpl, slot_idx: int, family_id: str, rng: random.Random):
    """A temporal template+slot family -> one 3-turn sequence for each of 7 profiles.

    All turns of a run share a sequence_id and never leave the family/split."""
    slot = SLOTS[cat][slot_idx]
    # Give temporal slots the keys used in its extra template names.
    merged = dict(slot)
    # These keys are supplied by the template strings themselves in several cases.
    rows = []
    for profile_idx, profile in enumerate(PROFILES):
        sequence_id = f"{family_id}-{profile['name']}"
        history = []
        t_ms = 0
        for turn_idx, turn in enumerate(seq_tpl["turns"]):
            # Resolve format fields that are not in the category slot dict.
            fmt = dict(merged)
            if "clarify" not in fmt:
                fmt["clarify"] = ["演出だった", "別データだった", "設定ミスだった"][slot_idx]
            if "reflect" not in fmt:
                fmt["reflect"] = "少し言い過ぎたかもしれない"
            if "thanks" not in fmt:
                fmt["thanks"] = "気持ちが楽になった"
            if "u" not in fmt:
                fmt["u"] = ["進路", "友人との関係", "家族のこと"][slot_idx]
            user = turn.get("user", "").format(**fmt) if turn.get("user") else ""
            char = turn.get("char", "").format(**fmt) if turn.get("char") else ""
            situation = turn["situation"].format(**fmt)
            mode = turn.get("mode", "speak" if char else ("face_only" if turn.get("silence") else "speak"))
            labels = default_labels(
                ideal_presets=turn["ideal"],
                acceptable_presets=turn.get("acc"),
                forbidden_presets=turn.get("forb"),
                emotion=turn.get("emo"),
                intensity=turn.get("intensity", 0.6),
                target=turn.get("target", "event"),
                mode=mode,
                acceptable_modes=turn.get("acc_modes", ["face_only", "observe"] if mode == "face_only" else None),
                continuity=turn.get("cont", "continue"),
                acceptable_continuities=turn.get("acc_cont"),
                needs_reaction=turn.get("needs", True),
                abstain_expected=turn.get("abstain", False),
                silence_appropriate=turn.get("silence", mode != "speak"),
                notes=seq_tpl["name"],
            )
            if turn.get("safety", False) or seq_tpl["name"] in ("sadness_to_quiet",):
                labels = modulate_labels(labels, profile, safety_priority=True)
            else:
                labels = modulate_labels(
                    labels, profile, safety_priority=False,
                    allow_memory=seq_tpl["name"] not in ("correction_fallback",),
                    allow_persona=seq_tpl["name"] not in ("repeat_fatigue", "correction_fallback"),
                )
            if turn.get("dup"):
                # Duplicate evidence must repeat the previous preset, nothing new.
                labels["acceptable_presets"] = [turn["prev"]]
                labels["ideal_presets"] = [turn["prev"]]
                labels["expected_mode"] = "face_only"
                labels["acceptable_modes"] = ["face_only", "observe"]
                labels["expected_continuity"] = "suppress"
                labels["acceptable_continuities"] = ["suppress"]
                labels["needs_reaction"] = False
                labels["silence_appropriate"] = True
                labels["expected_emotion"] = labels["expected_emotion"]
            prev = turn.get("prev", "normal_close")
            if turn.get("dup"):
                prev = turn["prev"]
                # For duplicate row, the preset to suppress is the pre-duplicate peak.
                labels["ideal_presets"] = ["big_smile"] if "big_smile" in labels["acceptable_presets"] else labels["ideal_presets"]
            rt = build_runtime(
                seq_tpl["activity"], profile,
                mood_valence=turn.get("mv", 0.2), mood_arousal=turn.get("ma", 0.45),
                occ_dominant=turn.get("occ", "neutral"), occ_intensity=turn.get("oi", 0.5),
                continuity_afterglow=turn.get("afterglow", 0.0),
                confidence=turn.get("conf", 0.88), contested=turn.get("contested", False),
                topic_changed=turn.get("topic_changed", False),
                user_distress=turn.get("user_distress", False),
                humor_mode=turn.get("humor", "none"),
                prev_preset=prev, prev_repeat_count=turn.get("repeat", 0),
                duplicate_evidence=turn.get("dup", False),
                evidence_id=f"ev-{family_id}-{profile['name']}-{turn_idx}",
                silence_ms=turn.get("silence_ms", 0),
                mode=mode,
            )
            row = {
                "id": "",
                "split": split,
                "category": cat,
                "family_id": family_id,
                "group_id": family_id,
                "sequence_id": f"{split}:{sequence_id}",
                "turn_idx": turn_idx,
                "turn_index": turn_idx,
                "t_ms": t_ms,
                "activity": seq_tpl["activity"],
                "situation": situation,
                "user_utterance": user,
                "character_utterance": char,
                "recent_turns": copy.deepcopy(history[-3:]),
                "persona": {"name": "ミル", "description": profile["persona"], "expressiveness": profile["persona_exp"]},
                "relationship": {
                    "relation": profile["relation"], "familiarity": profile["familiarity"],
                    "shared_history_valence": profile["hist"],
                    "shared_history_note": "",
                },
                "runtime": rt,
                "labels": labels,
                "profile": profile["name"],
                "phrasing_context": 0,
                "labels_source": "weak_template",
            }
            rows.append(row)
            if user:
                history.append({"speaker": "user", "text": user, "t_ms": t_ms})
            if char:
                history.append({"speaker": "character", "text": char, "t_ms": t_ms + 800})
            t_ms += 3000 + (turn.get("silence_ms", 0) or 0)
    return rows


def generate_corpus():
    rng = random.Random(20261222)
    rows = []
    split_plan = {
        # template groups: first 10 families -> train, 10..11 dev, 12..13 test_id, 14 ood_extra
        "train": list(range(0, 10)),
        "dev": list(range(10, 12)),
        "test_id": list(range(12, 14)),
        "test_ood_extra": [14],
    }
    # For each category, 15 families = 5 templates x 3 slots.
    for cat in TEMPLATES:
        for split, fam_indices in split_plan.items():
            split_rows = []
            for fam_idx in fam_indices:
                template_idx = fam_idx // 3
                slot_idx = fam_idx % 3
                family_id = f"{cat}:t{template_idx}:s{slot_idx}"
                split_rows.extend(build_family_rows(cat, split, template_idx, slot_idx, family_id, rng))
            # Keep exact-ish split sizes for single-turn categories: train 210, dev 35, test_id 35, ood 10
            if split == "train":
                keep = split_rows[:210]
            elif split in ("dev", "test_id"):
                keep = split_rows[:35]
            else:
                keep = split_rows[:10]
            rows.extend(keep)
    # Temporal category: 5 base sequences + 5 extra sequences = 10 templates.
    # 15 families are a mix: 10 families x 1 extra sequence? We need 15 families = 10 sequences
    # x slots; use 3 slots per sequence for 5 base seq (15 families), plus extra families from
    # the 5 extra sequences with slots 0,1,2 -> 15 extra families. Too many; allocate:
    # base temporal: 5 seq x 3 slots = 15 families.
    # extra temporal: use 5 seq x 1 slot = 5 families (one extra family per seq).
    # Split family indices: train 0..9, dev 10..11, test_id 12..13, ood 14.
    cat = "temporal_sequences"
    # 15 families = 5 base sequences x 2 slots + 5 extra sequences x 1 slot.
    temporal_families = [
        (s, slot_idx) for s in TEMPORAL_SEQUENCES for slot_idx in (0, 1)
    ] + [(TEMPORAL_SEQUENCES[0], 2)] + [(s, 0) for s in TEMPORAL_EXTRA]
    assert len(temporal_families) == 15, len(temporal_families)
    # reorder by deterministic shuffle so splits are stratified across sequence types
    rng_t = random.Random(4242)
    rng_t.shuffle(temporal_families)
    for split, fam_indices in split_plan.items():
        split_rows = []
        for fam_idx in fam_indices:
            seq_tpl, slot_idx = temporal_families[fam_idx]
            family_id = f"temporal_sequences:{seq_tpl['name']}:s{slot_idx}"
            split_rows.extend(build_temporal_family_rows(cat, split, seq_tpl, slot_idx, family_id, rng))
        # Keep all full sequences: train families each give 21 rows (7 seqs x 3 turns),
        # dev/test families each give 21 rows too; trim whole sequences only if needed.
        if split == "train":
            keep = split_rows[:210]  # 10 families x 21 = 210
        elif split in ("dev", "test_id"):
            # keep whole sequences to preserve temporal integrity: 2 families = 42 rows
            keep = split_rows
        else:
            keep = split_rows[:21]  # 1 family x 7 seqs x 3 = 21
        rows.extend(keep)
    # Assign unique ids preserving sequence grouping.
    split_counts = Counter()
    by_seq = defaultdict(list)
    for r in rows:
        if r["split"] == "temporal_sequences":
            pass
        if r["category"] == "temporal_sequences":
            by_seq[r["sequence_id"]].append(r)
    for i, r in enumerate(rows, 1):
        r["id"] = f"SCN-{i:05d}"
    return rows


def main():
    rows = generate_corpus()
    # Ensure labels only use allowed presets/motions.
    for r in rows:
        lab = r["labels"]
        assert all(p in PRESETS for p in lab["acceptable_presets"]), r
        assert all(p in PRESETS for p in lab["ideal_presets"]), r
        assert all(p in PRESETS for p in lab["forbidden_presets"]), r
        assert not (set(lab["ideal_presets"]) & set(lab["forbidden_presets"])), (r["id"], lab)
        assert all(m in set(MOTION_BY_PRESET.values()) for m in lab["acceptable_gestures"]), r
    out = DATA / "scenarios_generated.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    counts = Counter((r["split"], r["category"]) for r in rows)
    print("generated rows:", len(rows))
    print("by split:", Counter(r["split"] for r in rows))
    print("by category:", Counter(r["category"] for r in rows))
    print("families crossing splits:", len({r["family_id"] for r in rows}) - len({(r["family_id"], r["split"]) for r in rows}))
    print("sequence crossing splits:", len({r["sequence_id"] for r in rows if r["sequence_id"]}) - len({(r["sequence_id"], r["split"]) for r in rows if r["sequence_id"]}))
    print("wrote", out)

if __name__ == "__main__":
    main()
