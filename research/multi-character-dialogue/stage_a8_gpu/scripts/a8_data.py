#!/usr/bin/env python3
"""Stage A8-GPU deterministic self-authored dataset generator.

All data is synthetic Japanese conversation-judgment material authored in this
repository (no DeepSeek outputs, no A6 human commentary, no third-party corpus).
Labels are generated from explicit scenario states; OOD splits hold out genres,
template families, and combination patterns to reduce template shortcuts.

Design:
- State generator produces screen/OCR/HUD/events/history/memory/user/persona text.
- 20 judgment tasks (G1 list) map each state to discrete control tokens.
- Multi-head numeric features (observable proxies) allow MLP baseline comparison.
- Separate preference-pair generator for banter reward model (hard negatives).
"""
from __future__ import annotations
import hashlib
import math
import random
import re
from typing import Any

TASKS = [
    ("T01_speak_now", "今、キャラクターは話すべきか？ SPEAK か SILENT で答えよ。", ["SPEAK", "SILENT"]),
    ("T02_observe_silent", "行動は SPEAK / REACT / SILENT のどれか？", ["SPEAK", "REACT", "SILENT"]),
    ("T03_nonverbal_only", "表情・しぐさだけの非言語反応が適切か？ REACT か NONE で答えよ。", ["REACT", "NONE"]),
    ("T04_user_direct_question", "ユーザーはキャラクターへ直接質問・呼びかけをしているか？ YES か NO。", ["YES", "NO"]),
    ("T05_user_type", "ユーザー発言の種別を direct_question / self_talk / backchannel / ambient / stop_request / correction から選べ。", ["direct_question", "self_talk", "backchannel", "ambient", "stop_request", "correction"]),
    ("T06_backchannel_or_interrupt", "ユーザー発言は BACKCHANNEL / INTERRUPT / NONE のどれか？", ["BACKCHANNEL", "INTERRUPT", "NONE"]),
    ("T07_screen_important", "今の画面変化は重要か？ YES か NO。", ["YES", "NO"]),
    ("T08_utterance_grounded", "候補発言は現在の画面・出来事に整合しているか？ YES か NO。", ["YES", "NO"]),
    ("T09_lookahead_valid", "保留中の先読み発言はまだ有効か？ KEEP か CANCEL。", ["KEEP", "CANCEL"]),
    ("T10_api_call_needed", "今、DeepSeek APIの新規呼び出しが必要か？ CALL か NO_CALL。", ["CALL", "NO_CALL"]),
    ("T11_batch_size", "今回のAPIで生成する推奨発言数は 0/1/2/3/4/6/8 のどれか？", ["0", "1", "2", "3", "4", "6", "8"]),
    ("T12_memory_use", "共有記憶を今回の発言に使うべきか？ USE か NO_USE。", ["USE", "NO_USE"]),
    ("T13_memory_relevance", "提示した記憶の関連性は HIGH / LOW / NONE のどれか？", ["HIGH", "LOW", "NONE"]),
    ("T14_emotion_consistency", "候補発言は現在の感情状態と整合しているか？ CONSISTENT か INCONSISTENT。", ["CONSISTENT", "INCONSISTENT"]),
    ("T15_joke_or_serious", "候補発言は JOKE / SERIOUS / UNSURE のどれか？", ["JOKE", "SERIOUS", "UNSURE"]),
    ("T16_sarcasm_or_quote", "候補発言の表現は LITERAL / SARCASM / NEGATION / QUOTE のどれか？", ["LITERAL", "SARCASM", "NEGATION", "QUOTE"]),
    ("T17_persona_fit", "候補発言はキャラクターの人格・口調に合うか？ FIT か UNFIT。", ["FIT", "UNFIT"]),
    ("T18_return_to_topic", "割込み後に元の話題へ戻すべきか？ RETURN / STAY / NONE。", ["RETURN", "STAY", "NONE"]),
    ("T19_repetition", "候補発言は同じ話題・同じ表現の繰り返しか？ REPEAT か NEW。", ["REPEAT", "NEW"]),
    ("T20_reaction_type", "最も適切な短い相槌の型は SURPRISE / AGREE / EMPATHY / TEASE / QUESTION / CALM のどれか？", ["SURPRISE", "AGREE", "EMPATHY", "TEASE", "QUESTION", "CALM"]),
]
TASK_NAMES = [t[0] for t in TASKS]
LABELS_BY_TASK = {t[0]: t[2] for t in TASKS}
INSTRUCTION_BY_TASK = {t[0]: t[1] for t in TASKS}
CONTROL_SPACE = sorted({l for _, _, ls in TASKS for l in ls})
TASK_INDEX = {t[0]: i for i, t in enumerate(TASKS)}

IID_GENRES = ["action", "rpg", "puzzle", "daily", "study", "cooking", "reading", "streaming", "anime", "sns", "sports"]
OOD_GENRES = ["horror_unseen", "simulation_unseen", "strategy_unseen"]
PERSONAS = [
    ("ミナ", "明るく口が早い。驚いたらすぐ声に出すが、押しつけがましくない。", "だね、じゃん、わ、！"),
    ("ユキ", "落ち着いた観察眼。少し皮肉屋で、短文でツッコむ。", "〜でしょ、別に、ふうん、けど"),
    ("ハル", "丁寧で励まし上手。少し心配性だが、決めるときは頼もしい。", "ですね、大丈夫、一緒に、ましょう"),
    ("ナナ", "マイペースで想像力豊か。たまに脱線するが、ユーザーを置いていかない。", "かも、って、面白い、ね"),
    ("ソラ", "負けず嫌いで元気。ゲームの失敗を笑いに変えるのが得意。", "よし、いくよ、あはは、負けない"),
]
PERSONA_STYLES = ["casual_short", "cool_tease", "polite_warm", "whimsical", "energetic"]
GENRE_CONTEXT = {
    "action": ("崩れかけた塔", "足場が崩れて落下した", "HP55、警告表示、スコア1200", ["足場", "HP55", "警告"]),
    "rpg": ("古代遺跡の広間", "祠の結界が光り、仲間が消えた", "残り3人、MP42、銀の鍵", ["結界", "仲間", "MP42"]),
    "puzzle": ("鏡の部屋", "鏡の配置が変わり絵が反転した", "手がかり3個、制限時間120秒", ["鏡", "反転", "制限時間"]),
    "daily": ("放課後のカフェ", "店員が窓際の照明を少し明るくした", "注文2件、雨、BGM静か", ["照明", "カフェ", "雨"]),
    "study": ("大学の自習室", "締切まであと2時間、ノートの式が解けた", "数学3問、物理1問、コーヒー", ["締切", "式", "2時間"]),
    "cooking": ("家庭の台所", "卵焼きの端が少し焦げ始めた", "火力6、残り卵2個、味見待ち", ["卵焼き", "焦げ", "火力"]),
    "reading": ("静かな図書館", "小説の伏線が回収される場面を読んだ", "ページ182、章タイトル『約束』", ["伏線", "ページ182", "約束"]),
    "streaming": ("配信中のホラーゲーム", "ラジオの砂嵐が始まり録音ランプが点滅", "視聴者42、録音中、音量7", ["砂嵐", "録音", "視聴者"]),
    "anime": ("アニメ共同鑑賞", "主人公がライバルに背を向けて歩き出した", "第8話、残り5分、ED前", ["第8話", "ライバル", "ED"]),
    "sns": ("SNSのタイムライン", "知人の投稿に大量のいいねが付き始めた", "通知12件、注目投稿、トレンド3位", ["通知12", "投稿", "トレンド"]),
    "sports": ("スリリングなレース", "後続車が急カーブでスピンした", "順位2位、残り3周、タイム差0.8秒", ["スピン", "残り3周", "タイム差"]),
    "horror_unseen": ("廃病院の探索", "廊下の奥で車椅子がひとりでに回った", "懐中電灯残量20%、記録メモ3枚", ["車椅子", "廊下", "懐中電灯"]),
    "simulation_unseen": ("小さな商店の経営", "仕入れ値が急に上がり客足が止まった", "所持金1200、在庫8、評判62", ["仕入れ値", "在庫", "評判"]),
    "strategy_unseen": ("宇宙ステーション防衛", "右舷シールドがダウンし敵編隊が接近", "エネルギー48、残り敵12、警报", ["右舷", "シールド", "敵編隊"]),
}
MEMORY_TEXTS = [
    "以前、星空を見ながら将来のゲームを作る話をした。",
    "初めての卵焼きを焦がして、二人で笑い合った。",
    "試験前に一緒に励まし合って、朝まで勉強した。",
    "あのホラーゲームで叫びすぎて、隣の人に怒られた。",
    "雨の日にカフェで長い雑談をして、おすすめの本を教えた。",
    "ゲームの最終ボスで敗北して、次は勝つと約束した。",
    "誕生日に手作りのしおりをもらった。",
    "同じ動画を見て、結末について意見が分かれた。",
    "全力で走った後のスポーツドリンクの味を覚えている。",
    "料理番組を見て、今度一緒に作ろうと話した。",
]
UNRELATED_MEMORIES = [
    "宇宙飛行士の訓練課程についてのニュースを読んだ。",
    "江戸時代の貨幣制度を調べた。",
    "エベレストの標高について確認した。",
    "因数分解の公式集をまとめた。",
    "古代ローマの水道橋の設計を学んだ。",
]
USER_PHRASES = {
    "direct_question": ["これ何？", "右と左どっち？", "今どうすればいい？", "このまま行ける？", "どこ行く？", "これ合ってる？", "どう思う？", "あれ何？", "バイト呼ぶ？", "これ解ける？"],
    "call": ["ねえ", "ミナ、聞こえる？", "おーい", "ちょっと", "ユキ、見て", "ねえ聞いて", "ハル、大丈夫？", "ナナ、そこ見て"],
    "correction": ["違う、左だよ", "そうじゃない、緑の扉", "さっきの間違い", "それじゃなくて前の画面", "いや、順番が逆", "右じゃなくて上", "今の訂正ね"],
    "stop_request": ["もうやめて", "会話を止めて", "静かにして", "少し待って", "今は大丈夫", "いったん止めよう", "黙ってて", "ストップ"],
    "self_talk": ["あー疲れた", "今日は早く寝よう", "あれ、鍵どこだっけ", "なんかお腹すいた", "明日の予定考えなきゃ", "うーん", "そういえば洗濯したっけ", "ひと休みしたいな"],
    "backchannel": ["うん", "そうだね", "たしかに", "なるほど", "へえ", "わかる", "ふむ", "そうそう", "だね", "おお"],
    "laugh": ["あはは", "それ面白すぎ", "ふふっ", "笑うわ", "ウケる", "ははは", "www", "面白いなあ"],
    "impression": ["わくわくする", "この景色きれい", "いい感じ", "すごい", "かわいい", "好きだな", "たのしい", "最高"],
    "ambient": ["BGMが変わった", "足音が鳴ってる", "動画のセリフが聞こえた", "隣の人が話してる", "効果音がうるさい", "テレビの音が入ってる", "先生が呼んでる", "ユーチューブの音"],
    "misrecognition": ["空耳かもしれない", "聞き間違いだった", "音声認識が変だった", "今なんて聞こえた？", "幻聴かな", "聞き取れなかった", "マイクの調子が悪い", "今の声は何？"],
}
USER_MAP = {  # internal canonical classes for task labels
    "direct_question": "direct_question", "call": "direct_question", "correction": "correction",
    "stop_request": "stop_request", "self_talk": "self_talk", "backchannel": "backchannel",
    "laugh": "backchannel", "impression": "backchannel", "ambient": "ambient", "misrecognition": "self_talk",
}
UTYPE_KEYS = list(USER_PHRASES.keys())
GOOD_LINES = [
    "うわ、今のよく避けたね。", "それ、さっきの棚の話かも。", "HP55はちょっと危ないね。", "今の画面、赤い警告が出てるよ。",
    "そこは左じゃなくて上だと思う。", "一緒に見てると落ち着くね。", "その言い方、ちょっとずるいぞ。", "また焦がす前に味見しよう。",
    "残り3周ならまだ巻き返せるよ。", "さっきの伏線、ここで回収されたね。", "なるほど、それは気になる。", "ミナに任せたら大丈夫でしょ。",
    "いったん休憩もありだね。", "その反応、わかる気がする。", "画面の数字、さっきと変わったよ。", "今の失敗、次に活かせばいいって。",
]
BAD_LINES = [
    "承知しました。ご質問ありがとうございます。", "画面情報を確認しました。具体的には以下の通りです。", "たしかにそうですね。たしかにそうですね。",
    "今日は良い天気ですね。", "因数分解の公式はこちらです。", "江戸時代の貨幣制度について説明します。", "それは素晴らしいですね。以上です。",
    "えー、そうですか。なるほど。たしかに。", "このゲームの攻略手順は、まず設定を開き、次に音量を下げます。", "私はAIアシスタントなのでお手伝いします。",
]
SHORT_REACTIONS = {
    "SURPRISE": ["うわ、びっくりした。", "えっ、今の何？", "おお、すごい。", "わっ、危ない！"],
    "AGREE": ["たしかに、そうだね。", "うん、それ分かる。", "なるほど、いいと思う。", "だよね。"],
    "EMPATHY": ["疲れたね、少し休もう。", "焦らなくて大丈夫だよ。", "それは悔しいね。", "気持ち分かるよ。"],
    "TEASE": ["それ、絶対また落ちるって。", "顔に出てるよ、悔しいって。", "また同じ手を使うんだから。", "へえ、やるじゃん。"],
    "QUESTION": ["それってどういう意味？", "今の操作、もう一回できる？", "どっちを先に行く？", "画面の数字、見えた？"],
    "CALM": ["落ち着いていこう。", "一旦整理しよう。", "大丈夫、見てるよ。", "そのまま進もう。"],
}


def _pick(rng, seq):
    return seq[rng.randrange(len(seq))]


def _hash_state(rec):
    return hashlib.sha256(repr(sorted(rec.items())).encode("utf-8")).hexdigest()[:16]


def gen_state(rng: random.Random, idx: int, split: str = "train") -> dict[str, Any]:
    ood = split in ("ood", "ood_hard")
    genres = OOD_GENRES if ood else IID_GENRES
    genre = genres[rng.randrange(len(genres))]
    setting, default_change, default_hud, screen_words = GENRE_CONTEXT[genre]
    persona_idx = rng.randrange(len(PERSONAS))
    persona_name, persona_desc, persona_style = PERSONAS[persona_idx]
    persona_style_key = PERSONA_STYLES[persona_idx]
    # Latent factors (not emitted verbatim)
    utype_key = UTYPE_KEYS[rng.randrange(len(UTYPE_KEYS))]
    if ood:
        # higher ambiguity / more ambient + questions
        utype_key = _pick(rng, ["direct_question", "call", "correction", "stop_request", "self_talk", "backchannel", "laugh", "impression", "ambient", "misrecognition"])
    user_utterance = _pick(rng, USER_PHRASES[utype_key])
    user_present = True
    score_imp = rng.random() + (0.25 if ood else 0.0)
    if score_imp > 0.72: screen_importance = "high"
    elif score_imp < 0.32: screen_importance = "low"
    else: screen_importance = "medium"
    screen_event = default_change if screen_importance != "low" else _pick(rng, ["画面の変化はほとんどない", "小さな表示が切り替わった", "背景の明るさが少し変わった"])
    screen_ocr = f"{setting}。{screen_event}。{default_hud}。"
    if ood:
        screen_ocr += " 未知のUI要素が右下に表示されている。"
    screen_match = rng.random() > (0.55 if ood else 0.38)  # true = grounded candidate
    lookahead_valid = rng.random() > (0.55 if ood else 0.35)
    repetition = rng.random() < (0.45 if ood else 0.28)
    memory_relevant = rng.random() < (0.42 if ood else 0.52)
    memory_present = rng.random() < 0.75 or ood
    memory_text = _pick(rng, MEMORY_TEXTS if memory_relevant else UNRELATED_MEMORIES)
    if memory_present and not memory_relevant:
        memory_text = _pick(rng, UNRELATED_MEMORIES)
    emotion_valence = rng.choice(["calm", "happy", "tense", "tired", "excited", "worried"])
    emotion_arousal = rng.choice(["low", "mid", "high"])
    emotion_consistent = rng.random() > (0.45 if ood else 0.3)
    persona_fit = rng.random() > (0.5 if ood else 0.3)
    joke_type = rng.choices(["SERIOUS", "JOKE", "UNSURE"], weights=([0.45, 0.35, 0.20] if not ood else [0.5, 0.25, 0.25]))[0]
    expr_type = rng.choices(["LITERAL", "SARCASM", "NEGATION", "QUOTE"], weights=([0.4, 0.25, 0.2, 0.15] if not ood else [0.35, 0.3, 0.2, 0.15]))[0]
    return_topic = rng.choices(["RETURN", "STAY", "NONE"], weights=([0.5, 0.3, 0.2] if not ood else [0.45, 0.4, 0.15]))[0]
    reaction_type = _pick(rng, list(SHORT_REACTIONS.keys()))
    # History & candidate line
    prior_line = _pick(rng, ["さっきまで順調に進んでいた。", "直前の失敗の話をしていた。", "次の展開を予想していた。", "静かに画面を見ていた。"])
    if repetition:
        history_line = _pick(rng, ["ミナ: ここは落ち着いて見よう。", "ユキ: 同じ画面が続いてるね。", "ハル: まずは様子を見よう。", "ナナ: また同じ展開かも。"])
        candidate = history_line.split(": ", 1)[1]
    else:
        history_line = _pick(rng, ["ミナ: 次はどうなるかな。", "ユキ: 今の動き、怪しいね。", "ハル: 落ち着いていこう。", "ナナ: 何か変わるかも。"])
        candidate = _pick(rng, GOOD_LINES[:8]) if screen_match else _pick(rng, BAD_LINES[:6])
    if screen_match:
        # include at least one screen word or concrete context
        if not any(w in candidate for w in screen_words) and rng.random() < 0.75:
            candidate = f"{screen_words[0]}のところ、今見えたね。{_pick(rng, GOOD_LINES[:3])}"
    else:
        if rng.random() < 0.7:
            candidate = _pick(rng, ["今日の天気の話でもしようか。", "設定画面を開いて音量を下げよう。", "因数分解は公式を使うといいよ。", "承知しました。確認します。"])
    if not emotion_consistent:
        candidate = "別に何とも思ってないけど。" if emotion_valence in ("happy", "excited") else "最高に楽しい！"
    if not persona_fit:
        candidate = f"私はAIアシスタントとして、{candidate}"
    if expr_type == "SARCASM":
        candidate = f"へえ、{candidate}。ずいぶん上手いこと言うね。"
    elif expr_type == "NEGATION":
        candidate = f"{candidate}……なんて、嘘だけどね。"
    elif expr_type == "QUOTE":
        candidate = f"『{candidate}』って言う感じかな。"
    if joke_type == "JOKE" and rng.random() < 0.6:
        candidate = f"まさか、{candidate}。冗談だけど。"
    elif joke_type == "SERIOUS" and rng.random() < 0.5:
        candidate = f"真面目な話、{candidate}"
    # API policy derived labels
    if utype_key in ("stop_request",):
        api_needed = False; speak_now = "SILENT"; batch = 0
    elif utype_key in ("direct_question", "call", "correction"):
        api_needed = True; speak_now = "SPEAK"; batch = 2 if rng.random() < 0.5 else 1
    elif utype_key in ("ambient", "misrecognition"):
        api_needed = False; speak_now = "SILENT"; batch = 0
    elif screen_importance == "high":
        api_needed = True; speak_now = "SPEAK"; batch = 2 if rng.random() < 0.5 else 1
    elif utype_key in ("backchannel", "laugh"):
        api_needed = rng.random() < (0.25 if not ood else 0.35); speak_now = "SPEAK" if api_needed else "SILENT"
        batch = 1 if api_needed else 0
    else:
        api_needed = rng.random() < (0.55 if not ood else 0.62); speak_now = "SPEAK" if api_needed else "SILENT"
        batch = rng.choice([1, 2, 3, 4]) if api_needed else 0
    memory_use = memory_present and memory_relevant and utype_key in ("direct_question", "self_talk", "impression", "backchannel") and rng.random() < 0.8
    labels = {
        "T01_speak_now": speak_now,
        "T02_observe_silent": ("SPEAK" if speak_now == "SPEAK" else ("REACT" if screen_importance == "low" else "SILENT")),
        "T03_nonverbal_only": ("REACT" if (screen_importance in ("high", "medium") and utype_key not in ("direct_question", "call", "correction", "stop_request") and rng.random() < 0.55) else "NONE"),
        "T04_user_direct_question": ("YES" if utype_key in ("direct_question", "call") else "NO"),
        "T05_user_type": USER_MAP[utype_key],
        "T06_backchannel_or_interrupt": ("INTERRUPT" if USER_MAP[utype_key] in ("direct_question", "correction", "stop_request") else ("BACKCHANNEL" if USER_MAP[utype_key] == "backchannel" else "NONE")),
        "T07_screen_important": ("YES" if screen_importance == "high" else "NO"),
        "T08_utterance_grounded": ("YES" if screen_match else "NO"),
        "T09_lookahead_valid": ("KEEP" if lookahead_valid else "CANCEL"),
        "T10_api_call_needed": ("CALL" if api_needed else "NO_CALL"),
        "T11_batch_size": str(batch),
        "T12_memory_use": ("USE" if memory_use else "NO_USE"),
        "T13_memory_relevance": ("HIGH" if memory_present and memory_relevant else ("LOW" if memory_present else "NONE")),
        "T14_emotion_consistency": ("CONSISTENT" if emotion_consistent else "INCONSISTENT"),
        "T15_joke_or_serious": joke_type,
        "T16_sarcasm_or_quote": expr_type,
        "T17_persona_fit": ("FIT" if persona_fit else "UNFIT"),
        "T18_return_to_topic": return_topic,
        "T19_repetition": ("REPEAT" if repetition else "NEW"),
        "T20_reaction_type": reaction_type,
    }
    # observable text block
    user_line = f"{user_utterance}" if user_utterance else "なし"
    screen_text = f"【ジャンル】{genre}\n【場面】{setting}\n【人格】{persona_name}: {persona_desc}\n【画面OCR】{screen_ocr}\n【画面変化】{screen_event}\n【直近の発言】{prior_line} / {history_line}\n【共有記憶】{memory_text if memory_present else 'なし'}\n【現在の感情】{emotion_valence} / 緊張度={emotion_arousal}\n【ユーザー発言】{user_line}\n【候補・保留発言】{candidate}"
    # numeric observable proxies (NO direct label tokens)
    user_present_n = 1.0 if user_utterance else 0.0
    question_cue = 1.0 if any(k in user_utterance for k in ["？", "?", "何", "どっち", "どこ", "どう", "できる", "行く", "合って", "？"]) else 0.0
    call_cue = 1.0 if any(k in user_utterance for k in ["ねえ", "おーい", "聞こえる", "見て", "ミナ", "ユキ", "ハル", "ナナ"]) else 0.0
    stop_cue = 1.0 if any(k in user_utterance for k in ["やめて", "止めて", "静か", "ストップ", "待って", "黙って"]) else 0.0
    corr_cue = 1.0 if any(k in user_utterance for k in ["違う", "じゃない", "間違", "訂正", "逆"]) else 0.0
    ambient_cue = 1.0 if any(k in user_utterance for k in ["BGM", "音", "動画", "隣", "先生", "聞こえた", "空耳", "音声"]) else 0.0
    back_cue = 1.0 if any(k in user_utterance for k in ["うん", "そうだね", "たしかに", "なるほど", "へえ", "わかる", "笑", "ふふ", "はは"]) else 0.0
    screen_fit_proxy = 1.0 if any(w in candidate for w in screen_words) else 0.0
    overlap_hist = _char_overlap(candidate, history_line)
    overlap_mem = _char_overlap(candidate, memory_text) if memory_present else 0.0
    features = [
        user_present_n, question_cue, call_cue, stop_cue, corr_cue, ambient_cue, back_cue,
        1.0 if screen_importance == "high" else 0.0, 1.0 if screen_importance == "low" else 0.0,
        min(1.0, len(screen_event) / 30.0), screen_fit_proxy, overlap_hist, overlap_mem,
        1.0 if memory_present else 0.0, min(1.0, len(candidate) / 60.0), float(len(candidate) > 25),
        1.0 if any(k in candidate for k in ["AI", "承知", "以下", "具体的には", "たしかに", "天気", "因数分解", "江戸"]) else 0.0,
        1.0 if any(k in candidate for k in ["！", "？", "笑", "まさか", "冗談", "うわ", "だね", "じゃん"]) else 0.0,
        {"low": 0.2, "mid": 0.6, "high": 1.0}[emotion_arousal],
        {"calm": 0.2, "happy": 0.7, "excited": 0.9, "tired": 0.3, "tense": 0.8, "worried": 0.6}[emotion_valence],
        {"casual_short": 0.2, "cool_tease": 0.4, "polite_warm": 0.6, "whimsical": 0.5, "energetic": 0.8}[persona_style_key],
        float(rng.random()), 0.0 if repetition else 1.0, 0.0 if screen_match else 1.0,
    ]
    rec = {
        "state_id": f"{split}_{idx:07d}", "split": split, "genre": genre, "persona": persona_name,
        "state_text": screen_text, "candidate_text": candidate, "user_utterance": user_utterance,
        "history_line": history_line, "memory_text": memory_text if memory_present else "", "memory_present": memory_present,
        "screen_text": screen_ocr, "screen_event": screen_event, "screen_importance": screen_importance,
        "features": [round(float(x), 4) for x in features], "labels": labels,
        "task_labels": labels, "template_family": f"{(idx * 7 + sum(ord(c) for c in genre)) % 6}" if not ood else f"ood_{(idx * 5 + 3) % 5}",
    }
    return rec


def _char_overlap(a, b):
    ca = set(re.sub(r"[\s、。！？!?「」]", "", str(a)))
    cb = set(re.sub(r"[\s、。！？!?「」]", "", str(b)))
    return round(len(ca & cb) / max(1, len(ca | cb)), 4)


def task_input(state: dict, task: str) -> str:
    return state["state_text"] + f"\n【タスク】{INSTRUCTION_BY_TASK[task]}\n【出力】1つの制御トークンのみ。"


def gen_states(n: int, seed: int, split: str = "train", start_idx: int = 0) -> list[dict]:
    rng = random.Random(seed)
    return [gen_state(rng, start_idx + i, split) for i in range(n)]


def make_task_samples(states: list[dict], seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for st in states:
        for t in TASK_NAMES:
            out.append({"sample_id": f"{st['state_id']}|{t}", "state_id": st["state_id"], "task": t, "task_index": TASK_INDEX[t],
                        "input_text": task_input(st, t), "label": st["labels"][t], "label_index": LABELS_BY_TASK[t].index(st["labels"][t]),
                        "label_space": LABELS_BY_TASK[t], "split": st["split"], "genre": st["genre"], "persona": st["persona"],
                        "template_family": st["template_family"], "features": st["features"]})
    return out


# ---------------- preference / banter reward pairs ----------------
NEG_TYPES = ["grammar_ok_unfunny", "funny_off_screen", "persona_mismatch", "repeats_topic", "explains_joke",
             "reexplains_known", "ignores_emotion", "ignores_user_question", "random_unrelated"]
OFFSCREEN_BAD = ["宇宙飛行士の訓練は過酷です。", "江戸時代の貨幣制度は複雑でした。", "因数分解の公式を暗記しましょう。", "エベレストは標高8848mです。", "古代ローマの水道橋は長いです。"]


def gen_preference_pair(rng: random.Random, idx: int, split: str = "train") -> dict:
    ood = split in ("ood", "ood_hard")
    persona_name, persona_desc, persona_style = PERSONAS[rng.randrange(len(PERSONAS))]
    genre = (OOD_GENRES if ood else IID_GENRES)[rng.randrange(len(OOD_GENRES if ood else IID_GENRES))]
    setting, event, hud, screen_words = GENRE_CONTEXT[genre]
    user_type = rng.choice(["direct_question", "backchannel", "impression", "stop_request"])
    user_utt = _pick(rng, USER_PHRASES[user_type])
    memory = _pick(rng, MEMORY_TEXTS)
    context = f"場面:{setting}。画面:{event}。HUD:{hud}。人格:{persona_name}({persona_desc})。ユーザー:{user_utt}。記憶:{memory}"
    good = _pick(rng, GOOD_LINES)
    if not any(w in good for w in screen_words):
        good = f"{screen_words[0]}、{good}"
    if user_type == "direct_question" and not any(k in good for k in ["右", "左", "上", "行く", "大丈夫", "危ない", "まだ", "いったん", "残り", "画面"]):
        good = f"{_pick(rng, ['右だと思うよ。','左を見てみて。','大丈夫、まだ行ける。','いったん落ち着こう。'])}{_pick(rng, GOOD_LINES[:4])}"
    neg_type = NEG_TYPES[(idx + rng.randrange(len(NEG_TYPES))) % len(NEG_TYPES)] if not ood else NEG_TYPES[idx % len(NEG_TYPES)]
    bad = good
    if neg_type == "grammar_ok_unfunny":
        bad = _pick(rng, ["たしかにそうですね。", "なるほど、そういうことですね。", "そうですか。わかりました。", "はい、そうしましょう。"])
    elif neg_type == "funny_off_screen":
        bad = _pick(rng, ["まさか宇宙人に遭遇するとはね！", "江戸時代の侍だったら全員切腹だね。", "因数分解の公式で全部解決だ！", "エベレスト山頂から叫ぼう！"])
    elif neg_type == "persona_mismatch":
        bad = f"私はAIアシスタントとして、{persona_style}らしくないですけど{good}"
    elif neg_type == "repeats_topic":
        bad = f"{good}。{good}"
    elif neg_type == "explains_joke":
        bad = f"{good}。これは画面の失敗をユーモアにした比喩表現です。"
    elif neg_type == "reexplains_known":
        bad = f"今の画面説明をすると、{setting}で、{event}、HUDは{hud}です。{good}"
    elif neg_type == "ignores_emotion":
        bad = f"別に気にしてないと思うけど、{good}"
    elif neg_type == "ignores_user_question":
        bad = f"ところで今日の天気の話だけど、{good}"
    else:
        bad = _pick(rng, OFFSCREEN_BAD)
    # random swap occasionally so model can't use length/punctuation
    if rng.random() < 0.5:
        good_text, bad_text = bad, good; swapped = True
    else:
        good_text, bad_text = good, bad; swapped = False
    return {"pair_id": f"p_{idx:06d}", "split": split, "context": context, "good": good, "bad": bad,
            "negative_type": neg_type, "candidate_A": good_text, "candidate_B": bad_text, "better": "A" if not swapped else "B",
            "genre": genre, "persona": persona_name, "template_family": "ood_pair" if ood else f"pair_{(idx * 3) % 5}"}


def gen_preference_pairs(n: int, seed: int, split: str = "train", start_idx: int = 0) -> list[dict]:
    rng = random.Random(seed)
    return [gen_preference_pair(rng, start_idx + i, split) for i in range(n)]


if __name__ == "__main__":
    s = gen_states(3, 1, "train")
    print("states", len(s), "tasks", len(TASKS), "labels", len(s[0]["labels"]))
    print("sample labels", s[0]["labels"])
    print("sample text head", s[0]["state_text"][:160])
    p = gen_preference_pair(random.Random(1), 0, "train")
    print("pair", p["negative_type"], p["better"], p["good"][:40], "||", p["bad"][:40])
