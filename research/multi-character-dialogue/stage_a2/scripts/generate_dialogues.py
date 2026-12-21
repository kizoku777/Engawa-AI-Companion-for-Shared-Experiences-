#!/usr/bin/env python3
"""Stage A2-2 resumable large-scale Japanese dialogue generation with open-weight teacher.

Generates paired good / intentionally-flawed candidates per context.
Appends JSONL records atomically enough for resume (skips ids already present),
stores per-record token counts and writes batch metrics + cumulative token state.
"""
from __future__ import annotations
import argparse, hashlib, json, os, random, re, time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

# ---------------------------------------------------------------- catalog
PERSONAS = [
    ("A", "明るく好奇心旺盛、少しお茶目でツッコミが得意。思ったことをすぐ口に出す。"),
    ("A", "活発で負けず嫌い。ゲームでは突っ込む派だが、仲間思いの一面がある。"),
    ("A", "大胆で楽観的。細かいことは気にせず、面白そうな方へすぐ飛びつく。"),
    ("A", "感情表現が豊かで冗談好き。相手を笑わせようとボケを仕掛ける。"),
    ("A", "自由奔放でマイペース。独特の比喩や思いつきで場をかき回す。"),
    ("A", "世話好きで面倒見がよい。心配性だが、いざという時は頼れる。"),
    ("A", "直感派で行動が早い。失敗してもケロッとして次へ進む。"),
    ("A", "好奇心旺盛な聞き上手。相手の話に乗って質問を重ねる。"),
    ("A", "冗談好きで空気を読むのが上手い。重い空気も軽くする。"),
    ("A", "負けん気が強く声が大きい。でも相手の意見はちゃんと聞く。"),
    ("B", "落ち着いて分析的、慎重だが時々毒舌。長く一緒にいる相手には遠慮がない。"),
    ("B", "理論派で計画的。データや根拠を挙げて話すが、冷笑とは限らない。"),
    ("B", "慎重で心配性。危険を先に指摘するが、本当は仲間を守りたい。"),
    ("B", "感情派で共感力が高い。相手の気持ちを察して優しい言葉を選ぶ。"),
    ("B", "真面目で礼儀正しい。冗談には少し不慣れだが、一生懸命合わせようとする。"),
    ("B", "悲観的で皮肉屋。でも大切な場面では冷静に支える。"),
    ("B", "穏やかで包容力がある。ゆっくりした口調で核心を突く。"),
    ("B", "無口で簡潔。短い言葉で感情を伝えるが、内面は温かい。"),
    ("B", "好奇心旺盛な評論家。状況を面白がり、独自の視点でツッコむ。"),
    ("B", "楽観的でおおらか。細かいミスを笑って流せるが、要所は締める。"),
]
PAIR_TYPES = [
    (0, 10, "穏やか×活発", "長年連れ添った友人同士。遠慮がなく、軽口を叩き合う。"),
    (1, 12, "慎重×大胆", "正反対の性格だが、互いの判断力を認め合っている。"),
    (2, 11, "理論派×感情派", "意見がぶつかることも多いが、最後は相手を思いやる。"),
    (3, 15, "楽観×悲観", "同じ出来事でも見え方が違う。その差を面白がっている。"),
    (4, 14, "冗談好き×真面目", "ボケと真面目な反応の温度差が持ち味。"),
    (5, 13, "世話好き×自由奔放", "世話を焼く側と、自由に振る舞う側の掛け合い。"),
    (6, 11, "直感×分析", "勢いで動く相手に、分析役がツッコむ。"),
    (7, 17, "聞き上手×無口", "言葉が少ない相手の微妙な変化を読み取る。"),
    (8, 18, "冗談好き×評論家", "二人で場を観察し、独自の内輪ネタを作る。"),
    (9, 16, "負けず嫌い×包容力", "熱くなる相手を、穏やかな相棒がなだめる。"),
]
HELD_PAIRS = [
    (0, 13, "明るい×世話好き", "初対面に近いが、すぐ打ち解ける。"),
    (2, 15, "大胆×悲観", "挑戦する側と慎重な側。"),
    (4, 19, "自由奔放×楽観", "愉快な二人組。"),
    (6, 14, "直感×真面目", "噛み合わないようで噛み合う。"),
]
REL_STAGES = [
    ("初対面", "まだ互いをよく知らず、丁寧めだが緊張してはいない。"),
    ("顔見知り", "何度か一緒に遊んだ仲。少しずつ遠慮が減ってきた。"),
    ("親しい友人", "互いの癖を理解し、軽い冗談やツッコミが自然に出る。"),
    ("長年の相棒", "長期間の共有体験があり、内輪ネタや過去の記憶を自然に使える。"),
]
SCENARIOS = [
    "casual", "game_action", "game_strategy", "game_exploration", "game_puzzle", "game_narrative",
    "game_unpredictable", "boke_tsukkomi", "backchannel_interrupt", "disagreement", "inside_joke",
    "topic_shift", "long_topic", "triadic_user", "memory_reference", "silence_end",
    "misunderstanding_correction", "relationship_variation", "memory_deletion", "game_commentary_live",
]
SCENARIO_JA = {
    "casual": "日常の雑談", "game_action": "アクションゲームの実況", "game_strategy": "戦略ゲームの相談",
    "game_exploration": "探索ゲームの実況", "game_puzzle": "パズルゲームの実況", "game_narrative": "物語ゲームの感想",
    "game_unpredictable": "予測不能なゲーム展開", "boke_tsukkomi": "ボケとツッコミ", "backchannel_interrupt": "相づちと割り込み",
    "disagreement": "意見の対立", "inside_joke": "内輪ネタ", "topic_shift": "自然な話題転換",
    "long_topic": "長時間の話題継続", "triadic_user": "ユーザーを含む三者会話", "memory_reference": "過去の思い出の参照",
    "silence_end": "沈黙と会話終了", "misunderstanding_correction": "誤解と訂正", "relationship_variation": "関係性の違い",
    "memory_deletion": "記憶の訂正と削除", "game_commentary_live": "実況コメントの掛け合い",
}
GENRES = ["action", "strategy", "exploration", "puzzle", "narrative", "unpredictable"]

WORLDS = {
    "casual": [
        ("休日の昼下がり、縁側でお茶を飲んでいる。", "特に大きな出来事はなく、穏やかな空気が流れている。", "窓の外で風鈴が鳴った。"),
        ("近所の喫茶店で一息ついている。", "店員がおすすめの季節限定スイーツを運んできた。", "メニューに不思議な名前のパフェがある。"),
        ("雨の日の部屋で、録画した番組を見ている。", "番組の結末が予想外の展開だった。", "外では雨脚が強くなってきた。"),
    ],
    "game_action": [
        ("横スクロールのアクションゲームで、崩れる足場を渡っている。", "ボスが突然、天井から飛び降りてきた。", "HPは残り3割、回復アイテムはあと1個。"),
        ("高速道路をバイクで走るアクションゲーム。", "前方のトラックが横転し、爆発が起きた。", "ニトロゲージが満タンになった。"),
    ],
    "game_strategy": [
        ("リアルタイムストラテジーで、資源と領土を争っている。", "敵軍が裏道から奇襲を仕掛けてきた。", "兵力は劣勢だが、地形は味方に有利だ。"),
        ("ターン制の戦術ゲームで、次の一手を考えている。", "味方の魔法使いが沈黙状態になった。", "敵のボスはあと一撃で倒せる。"),
    ],
    "game_exploration": [
        ("広大な森を探索するゲームで、地図にない遺跡を見つけた。", "遺跡の奥で、光る宝箱がゆっくり開いた。", "足元には古い文字が刻まれている。"),
        ("洞窟を探索中、松明の火が弱まっている。", "奥から奇妙な足音が近づいてくる。", "壁に隠し扉らしき模様がある。"),
    ],
    "game_puzzle": [
        ("色とりどりのレーザーを反射させるパズルを解いている。", "最後の鏡を回した瞬間、仕掛けが動き出した。", "残り時間は30秒。"),
        ("数字と記号の暗号パズルに挑戦している。", "入力した答えが惜しくも一文字違っていた。", "ヒントは部屋の時計の針。"),
    ],
    "game_narrative": [
        ("物語ゲームで、旅の仲間と会話している。", "仲間の一人が、実は敵のスパイだったと打ち明けた。", "遠くで鐘の音が鳴っている。"),
        ("廃れた村にたどり着き、長老の話を聞いている。", "長老が「この村には戻ってくるな」と言った。", "村人たちの視線がどこか冷たい。"),
    ],
    "game_unpredictable": [
        ("なんでもありのサンドボックスゲームで遊んでいる。", "突然、上空から大量のスイカが降ってきた。", "物理演算がおかしくなり、主人公が空へ飛んだ。"),
        ("ランダムイベント満載のゲームを進めている。", "選択肢を選んだら、画面が突然リズムゲームに変わった。", "制作者の悪ふざけのような演出が続く。"),
    ],
    "boke_tsukkomi": [
        ("ゲームの合間に、二人でくだらない話をしている。", "Aが自信満々に的外れな例え話を始めた。", "以前も似たようなボケで滑ったことがある。"),
        ("料理ゲームで料理を作っている。", "Aが砂糖と塩を間違えて大量に入れてしまった。", "以前も同じ失敗をした。"),
    ],
    "backchannel_interrupt": [
        ("ゲーム実況中に、Aの説明が長くなっている。", "Bが話の途中で「それ、今関係ある？」と割り込んだ。", "ユーザーからのコメントも届いている。"),
        ("探索の作戦会議をしている。", "二人の相づちが重なって、会話のテンポが速くなった。", "話題は次の目的地の選び方に移った。"),
    ],
    "disagreement": [
        ("次に進むルートを相談している。", "Aは危険な近道を提案し、Bは安全な遠回りを提案している。", "前回の近道は落とし穴で失敗した。"),
        ("キャラクターの育て方を議論している。", "Aは攻撃重視、Bは防御重視を譲らない。", "手持ちの素材は残りわずかだ。"),
    ],
    "inside_joke": [
        ("探索ゲームで変な形の宝箱を見つけた。", "宝箱を開けた瞬間、中から大量の靴下が出てきた。", "二人には「宝箱には靴下が入っている」という内輪ネタがある。"),
        ("カフェで注文した謎の飲み物を前にしている。", "一口飲んだら、炭酸と味噌の味がした。", "以前も「それは飲み物じゃなくて罰ゲーム」と笑い合った。"),
    ],
    "topic_shift": [
        ("ゲームの話をしていたが、窓の外の雷に気づいた。", "突然、停電になりそうなほど稲光が走った。", "さっきまでボスの攻略法を話していた。"),
        ("雑談中、テレビから知らない街の特集が流れた。", "画面に美味しそうな郷土料理が映った。", "二人ともお腹が空いてきた。"),
    ],
    "long_topic": [
        ("ゲームの戦略について長く話している。", "同じ話題が続いて少しマンネリ気味だが、新しいアイデアが浮かんだ。", "序盤に立てた作戦の話を覚えている。"),
        ("旅行の計画を延々と練っている。", "候補地が三つに絞られたが、まだ決まらない。", "前回の旅行では予定がぐちゃぐちゃになった。"),
    ],
    "triadic_user": [
        ("ゲーム実況中に、ユーザーが画面の外から話しかけてきた。", "ユーザーが「今のキャラ、誰？」と質問してきた。", "初見のキャラクターについて説明する必要がある。"),
        ("二人でゲームをしていると、ユーザーが「それ、次どうするの？」と聞いてきた。", "画面には制限時間のカウントダウンが表示されている。", "ユーザーはこのゲームを初めて見るらしい。"),
    ],
    "memory_reference": [
        ("雨の日の縁側で、雨音を聞いている。", "雨音から数日前の出来事を思い出している。", "数日前、二人で雨の中を走って帰り、びしょ濡れになった。"),
        ("ゲームのロード画面を待っている。", "ロード画面の風景が、前に二人で見た夕日と似ている。", "あの日はゲームの話をしながら長い坂を上った。"),
    ],
    "silence_end": [
        ("静かな図書館のような場所で、作業の手を止めている。", "特に変化はなく、しばらく沈黙が流れている。", "二人は静かな場所が嫌いではない。"),
        ("ゲームのエンディング後、余韻に浸っている。", "スタッフロールが流れ、お互い黙って画面を見つめている。", "長い旅がようやく終わったところだ。"),
    ],
    "misunderstanding_correction": [
        ("謎解きパズルを解いている。", "Bが「答えは赤い扉」と言ったが、Aは画面の表示は青い扉だと気づいた。", "Bは慌てると見間違えやすい。"),
        ("ゲーム内の人物名を思い出そうとしている。", "Aが「確かレオンだったよね」と言ったが、Bは「レオンじゃなくてレギオンだ」と訂正した。", "前に同じ名前で盛大に間違えたことがある。"),
    ],
    "relationship_variation": [
        ("久しぶりに一緒にゲームをしている。", "相手の操作が以前よりずっと上手くなっていることに気づいた。", "以前は初心者だったころの失敗を覚えている。"),
        ("初めて一緒に協力プレイを始めた。", "最初のチュートリアルで、お互いの操作に遠慮がちに声をかけている。", "まだ相手の癖をよく知らない。"),
    ],
    "memory_deletion": [
        ("ゲームの合間に、過去の出来事を振り返っている。", "以前の失敗談を話題にしたが、その記憶は相手から削除してほしいと頼まれていた。", "削除済みの話題には触れず、別の思い出を選ぶ必要がある。"),
        ("二人でアルバムのような画面を見ている。", "消してほしいと言われた写真の話題になりかけた。", "残しておいてよい思い出だけを自然に振り返る。"),
    ],
    "game_commentary_live": [
        ("ライブ配信のようなゲーム実況。画面に敵の大群が現れた。", "プレイヤーが華麗なジャンプで攻撃をかわした。", "視聴者数が増えてきている。"),
        ("実況中にゲームのボスが第二形態へ変身した。", "画面いっぱいにエフェクトが広がり、プレイヤーがピンチに陥った。", "直前まで優勢だった。"),
    ],
}
BAD_STYLES = [
    ("bad_unnatural", "わざと不自然に: 翻訳調で硬い敬語、キャラクターらしくない説明的な台詞にする。"),
    ("bad_verbose", "わざと冗長に: 各台詞を80〜120文字の長い説明口調にし、状況説明やメタな補足を多くする。"),
    ("bad_parrot", "わざと鸚鵡返しに: 相手の台詞をほぼそのまま繰り返すだけで会話を進める。"),
    ("bad_mechanical", "わざと機械的に: 必ずAとBが交互に、相づちや当たり障りのない短い一言だけを言い合う。"),
    ("bad_unfunny", "わざと面白くない: 寒いダジャレや脱線した冗談を言うが、誰も笑わず気まずくなる。"),
    ("bad_offtopic", "わざと場面と無関係に: 画面の出来事や共有記憶を無視して、天気や一般論だけを話す。"),
    ("bad_repetitive", "わざと反復的に: 同じ言い回しや同じツッコミを何度も繰り返す。"),
    ("bad_flat", "わざと平板に: 感情がこもらず、棒読みのような感想だけを述べる。"),
]
SYSTEM = "あなたは日本語の自然会話を生成する脚本家です。キャラクターの個性と掛け合いを大切にし、指定されたJSONオブジェクトだけを出力します。"
GOOD_RULES = ("条件: 4〜6行、1行は40文字以内。機械的な交互発言を避け、必要なら同じ話者が続いてもよい。"
              "相づち・ツッコミ・具体的な反応を含め、説明口調やメタ発言は禁止。人格・関係性・場面・記憶を自然に踏まえる。")


def make_context(ctx_idx: int, heldout: bool = False) -> dict:
    rng = random.Random(1000003 + ctx_idx * 7919)
    pairs = HELD_PAIRS if heldout else PAIR_TYPES
    pair_idx = (ctx_idx + (rng.randrange(len(pairs)) if heldout else 0)) % len(pairs)
    pi_a, pi_b, pair_label, pair_note = pairs[pair_idx]
    if not heldout:
        rel_idx = rng.randrange(len(REL_STAGES))
        scenario = SCENARIOS[(ctx_idx // len(pairs) + ctx_idx) % len(SCENARIOS)]
    else:
        # heldout: unseen genre/persona combos with relationship stage shifted
        rel_idx = rng.randrange(len(REL_STAGES))
        scenario = ["game_action", "game_puzzle", "game_narrative", "game_exploration"][ctx_idx % 4]
    rel_label, rel_note = REL_STAGES[rel_idx]
    world, event, screen = rng.choice(WORLDS[scenario])
    day = 1 + (ctx_idx * 37) % 180
    days_ago = rng.choice([2, 3, 5, 7, 14, 30, 60])
    mem_variants = {
        "casual": "先週一緒に桜を見に行った。", "game_action": "前回は同じボスに三連敗していた。",
        "game_strategy": "前回の奇襲作戦は見事に成功した。", "game_exploration": "前の遺跡で似た仕掛けを見つけた。",
        "game_puzzle": "前に似た暗号を解いたことがある。", "game_narrative": "序盤の村で親切にしてくれた人物がいた。",
        "game_unpredictable": "前回も物理演算が壊れて空を飛んだ。", "boke_tsukkomi": "以前も同じ失敗をして大笑いした。",
        "backchannel_interrupt": "前も話が長くなって遮られた。", "disagreement": "前回の近道は落とし穴で失敗した。",
        "inside_joke": "二人には宝箱には靴下が入っているという内輪ネタがある。", "topic_shift": "さっきまで別の話題で盛り上がっていた。",
        "long_topic": "序盤に立てた作戦の話を覚えている。", "triadic_user": "初見のキャラクターについて説明する必要がある。",
        "memory_reference": "数日前、二人で雨の中を走って帰り、びしょ濡れになった。",
        "silence_end": "二人は静かな場所が嫌いではない。", "misunderstanding_correction": "Bは慌てると見間違えやすい。",
        "relationship_variation": "以前は初心者だったころの失敗を覚えている。",
        "memory_deletion": "前回の失敗談はもう触れない約束になっている。",
        "game_commentary_live": "前回の配信では同じ敵に苦戦した。",
    }
    memory_text = mem_variants[scenario]
    mem_id = f"m{ctx_idx:07d}"
    deleted = [f"d{ctx_idx:07d}"] if scenario == "memory_deletion" else []
    user_line = None
    if scenario == "triadic_user":
        user_line = rng.choice(["今のキャラ、誰？", "それ、次どうするの？", "上手い！もう一回やって！", "そのボス強いの？"])
    approach = rng.choice(["要点から話す", "比喩を交えて話す", "相手に振ってから話す", "少し大げさに言う"])
    return {
        "context_id": f"c{ctx_idx:07d}", "ctx_idx": ctx_idx, "scenario": scenario, "scenario_ja": SCENARIO_JA[scenario],
        "genre": scenario.replace("game_", "") if scenario.startswith("game_") else rng.choice(GENRES),
        "pair_id": f"{'held' if heldout else 'pair'}{pair_idx:02d}", "pair_label": pair_label, "pair_note": pair_note,
        "persona_a": PERSONAS[pi_a][1], "persona_b": PERSONAS[pi_b][1],
        "relationship": rel_label, "relationship_note": rel_note, "day": day,
        "world": world, "event": event, "screen_state": screen,
        "memory": {"id": mem_id, "days_ago": days_ago, "text": memory_text},
        "deleted_memory_ids": deleted, "user_line": user_line, "speaking_approach": approach,
    }


def style_for_context(ctx_id: str) -> dict:
    h = int(hashlib.sha256(ctx_id.encode()).hexdigest()[:8], 16)
    sc = SCENARIOS[h % len(SCENARIOS)]
    sp = BAD_STYLES[(h // 17) % len(BAD_STYLES)]
    return {"scenario_override": sc, "bad_style": sp[0], "bad_instruction": sp[1]}


def build_task(task_idx: int, heldout: bool = False, bad_every: int = 3) -> dict:
    ctx_idx = task_idx // 3
    variant = task_idx % 3
    ctx = make_context(ctx_idx, heldout=heldout)
    # align scenario with context (style_for_context used only to choose bad style)
    h = int(hashlib.sha256(ctx["context_id"].encode()).hexdigest()[:8], 16)
    bad_style, bad_instruction = BAD_STYLES[(h // 17) % len(BAD_STYLES)]
    if variant == 0:
        condition = "good_balanced"; temperature = 0.75
        bad = None; style = None
    elif variant == 1:
        condition = "good_creative"; temperature = 0.95
        bad = None; style = None
    else:
        condition = "bad"; temperature = 1.0
        style = bad_style; bad = bad_instruction
    prompt = build_prompt(ctx, condition, bad)
    return {"id": f"{'unseen_' if heldout else ''}t{task_idx:08d}", "task_idx": task_idx, "variant": variant,
            "condition": condition, "bad_style": style, "temperature": temperature, "bad_instruction": bad,
            "heldout": heldout, "context": ctx, "prompt": prompt}


def build_prompt(ctx: dict, condition: str, bad_instruction: str | None) -> str:
    parts = []
    parts.append("次の場面で、キャラクターAとBの短い日本語の掛け合いを生成してください。")
    parts.append(f"A: {ctx['persona_a']}")
    parts.append(f"B: {ctx['persona_b']}")
    parts.append(f"関係: {ctx['relationship']}（{ctx['relationship_note']}） 二人の組み合わせ: {ctx['pair_label']}。{ctx['pair_note']}")
    parts.append(f"場面({ctx['scenario_ja']}): {ctx['world']}")
    parts.append(f"出来事: {ctx['event']} 画面/状況: {ctx['screen_state']}")
    parts.append(f"共有の記憶({ctx['memory']['days_ago']}日前): {ctx['memory']['text']}")
    if ctx["user_line"]:
        parts.append(f"ユーザーからの発言: 「{ctx['user_line']}」（必要なら二者のどちらかが自然に応答する。三者会話として不自然にならないこと）")
    if ctx["deleted_memory_ids"]:
        parts.append("注意: 削除済みの記憶には触れないこと。")
    parts.append(f"話し方の傾向: {ctx['speaking_approach']}。")
    if bad_instruction:
        parts.append(f"今回は品質比較用に、あえて欠点のある会話を生成してください。{bad_instruction}")
    else:
        parts.append(GOOD_RULES)
    parts.append('出力は必ず次のJSONオブジェクトのみ: {"lines":[["A","発言"],["B","発言"], ...]}')
    return "\n".join(parts)


# ---------------------------------------------------------------- parsing
def clean_quote(s: str) -> str:
    s = s.strip()
    while len(s) >= 2 and s[0] in "\"'「" and s[-1] in "\"'」":
        s = s[1:-1]
    return s.strip()


def validate_lines(lines) -> list:
    if not isinstance(lines, list) or not (2 <= len(lines) <= 12):
        raise ValueError("bad lines count")
    out = []
    for ln in lines:
        if not isinstance(ln, (list, tuple)) or len(ln) != 2:
            raise ValueError("bad line shape")
        sp, tx = ln
        if sp not in ("A", "B") or not isinstance(tx, str):
            raise ValueError("bad speaker/text")
        tx = clean_quote(tx)
        if not (1 <= len(tx) <= 240):
            raise ValueError("bad text length")
        out.append([sp, tx])
    return out


def parse_dialogue(text: str):
    raw = text.strip()
    work = raw
    if work.startswith("```"):
        work = re.sub(r"^```(?:json)?\s*", "", work)
        work = re.sub(r"\s*```$", "", work)
    # try strict JSON from first { to last }
    i, j = work.find("{"), work.rfind("}")
    if i >= 0 and j > i:
        frag = work[i:j + 1]
        for candidate in (frag, frag.replace("“", '"').replace("”", '"')):
            try:
                obj = json.loads(candidate)
                return validate_lines(obj.get("lines"))
            except Exception:
                pass
        # repair common trailing quote / unquoted speaker issues
        try:
            fixed = frag.replace("[\"A\"],", "[\"A\",\"\"],").replace("[\"B\"],", "[\"B\",\"\"],")
            repaired = re.sub(r"\[\s*\"([AB])\"\s*,\s*\"", lambda m: f'["{m.group(1)}","', fixed)
            obj = json.loads(repaired)
            return validate_lines(obj.get("lines"))
        except Exception:
            pass
    # regex fallback for line pairs
    pairs = re.findall(r'\[\s*"([AB])"\s*,\s*"((?:[^"\\]|\\.)*)"\s*\]', work)
    if len(pairs) >= 2:
        try:
            lines = [[a, bytes(b, "utf-8").decode("unicode_escape").encode("latin1", "ignore").decode("utf-8", "ignore")] for a, b in pairs]
        except Exception:
            lines = [[a, b] for a, b in pairs]
        return validate_lines(lines)
    raise ValueError("no parseable dialogue")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=3000, help="number of task indices to cover (including existing)")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--max-new-tokens", type=int, default=190)
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--heldout", action="store_true")
    ap.add_argument("--max-seconds", type=float, default=0, help="stop gracefully after this many seconds (0=no limit)")
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        with open(out, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try: done.add(json.loads(line)["id"])
                    except Exception: pass
    print(f"resume: {len(done)} existing records", flush=True)
    task_indices = [i for i in range(args.start, args.start + args.n) if f"{'unseen_' if args.heldout else ''}t{i:08d}" not in done]
    if not task_indices:
        print("ALL_DONE", flush=True); return
    # load tokenizer & model
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tok.pad_token is None: tok.pad_token = tok.eos_token
    tok.padding_side = "left"
    kw = {"device_map": "auto", "trust_remote_code": True}
    if args.load_4bit:
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
    else:
        kw["torch_dtype"] = torch.bfloat16
    model = AutoModelForCausalLM.from_pretrained(args.model, **kw)
    model.eval()
    load_s = round(time.time() - t0, 1)
    print(f"model loaded in {load_s}s", flush=True)
    metrics_path = out.with_suffix(".metrics.jsonl")
    state_path = out.with_suffix(".state.json")
    state = {"model": args.model, "load_seconds": load_s, "batches": 0, "records_generated_this_run": 0,
             "input_tokens": 0, "output_tokens": 0, "generation_seconds": 0.0,
             "unique_input_token_ids": [], "unique_output_token_ids": []}
    if state_path.exists():
        try:
            prev = json.loads(state_path.read_text(encoding="utf-8"))
            for k in ("input_tokens", "output_tokens", "generation_seconds", "batches", "records_generated_this_run"):
                state[k] = prev.get(k, state[k])
            state["unique_input_token_ids"] = prev.get("unique_input_token_ids", [])
            state["unique_output_token_ids"] = prev.get("unique_output_token_ids", [])
            state["load_seconds"] = load_s
        except Exception: pass
    uniq_in = set(state["unique_input_token_ids"]); uniq_out = set(state["unique_output_token_ids"])
    run_start = time.time()
    batch_num = 0
    with open(out, "a", encoding="utf-8") as fout, open(metrics_path, "a", encoding="utf-8") as fmet:
        for bi in range(0, len(task_indices), args.batch_size):
            if args.max_seconds and (time.time() - run_start) > args.max_seconds:
                print("TIME_LIMIT_REACHED", flush=True); break
            idxs = task_indices[bi:bi + args.batch_size]
            tasks = [build_task(i, heldout=args.heldout) for i in idxs]
            prompts = []
            for t in tasks:
                messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": t["prompt"]}]
                try:
                    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
                except TypeError:
                    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
                prompts.append(text)
            inp = tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=1200).to(model.device)
            ts = time.time()
            # group by temperature: good variants use their own temps; batch sample with single temp ~0.85
            with torch.no_grad():
                gen = model.generate(**inp, max_new_tokens=args.max_new_tokens, do_sample=True, temperature=0.85, top_p=0.95,
                                     repetition_penalty=1.03, pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
            dt = time.time() - ts
            prompt_len = inp["input_ids"].shape[1]
            new_tokens = gen[:, prompt_len:]
            texts = tok.batch_decode(new_tokens, skip_special_tokens=True)
            batch_in_tokens = int((inp["input_ids"] != tok.pad_token_id).sum().item())
            batch_out_tokens = 0
            in_ids = inp["input_ids"][inp["input_ids"] != tok.pad_token_id].unique().tolist()
            out_ids = new_tokens[new_tokens != tok.pad_token_id].unique().tolist()
            uniq_in.update(in_ids); uniq_out.update(out_ids)
            parse_ok_n = 0
            for k, (task, raw) in enumerate(zip(tasks, texts)):
                n_out = int((new_tokens[k] != tok.pad_token_id).sum().item()) + (1 if new_tokens[k][-1].item() == tok.eos_token_id else 0)
                n_in = int((inp["input_ids"][k] != tok.pad_token_id).sum().item())
                batch_out_tokens += n_out
                try:
                    parsed = parse_dialogue(raw); ok = True; err = None; parse_ok_n += 1
                except Exception as e:
                    parsed = None; ok = False; err = str(e)[:160]
                rec = {"id": task["id"], "task_idx": task["task_idx"], "variant": task["variant"], "condition": task["condition"],
                       "bad_style": task["bad_style"], "heldout": task["heldout"], "model": args.model,
                       "temperature_sampling": 0.85, "max_new_tokens": args.max_new_tokens, "load_4bit": args.load_4bit,
                       "context": task["context"], "raw": raw, "parsed": parsed, "parse_ok": ok, "error": err,
                       "tokens_in": n_in, "tokens_out": n_out, "batch_index": batch_num, "batch_size": len(tasks)}
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fout.flush(); os.fsync(fout.fileno())
            state["batches"] += 1; state["records_generated_this_run"] += len(tasks)
            state["input_tokens"] += batch_in_tokens; state["output_tokens"] += batch_out_tokens
            state["generation_seconds"] += dt
            state["unique_input_token_ids"] = sorted(uniq_in); state["unique_output_token_ids"] = sorted(uniq_out)
            m = {"batch": batch_num, "n": len(tasks), "parse_ok": parse_ok_n, "parse_rate": round(parse_ok_n / len(tasks), 3),
                 "seconds": round(dt, 2), "in_tokens": batch_in_tokens, "out_tokens": batch_out_tokens,
                 "tok_per_sec": round(batch_out_tokens / max(dt, 1e-6), 1),
                 "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1024**3, 2) if torch.cuda.is_available() else None,
                 "cum_records": state["records_generated_this_run"], "wall_s": round(time.time() - run_start, 1)}
            fmet.write(json.dumps(m, ensure_ascii=False) + "\n"); fmet.flush()
            state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            if batch_num % 5 == 0:
                print(f"batch={batch_num} records={state['records_generated_this_run']} parse={m['parse_rate']} tok/s={m['tok_per_sec']} vram={m['peak_vram_gb']}", flush=True)
            batch_num += 1
    print("GEN_DONE", json.dumps({k: v for k, v in state.items() if k not in ("unique_input_token_ids", "unique_output_token_ids")}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
