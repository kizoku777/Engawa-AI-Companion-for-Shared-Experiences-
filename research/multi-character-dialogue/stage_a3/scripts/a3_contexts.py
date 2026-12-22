#!/usr/bin/env python3
"""Self-authored fresh contexts for Stage A3 (not reused from A2 train/test; group ids a3_*)."""
from __future__ import annotations
import hashlib, random

PERSONA_PAIRS = [
    ("明るく好奇心旺盛、少しお茶目でツッコミが得意。思ったことをすぐ口に出す。", "落ち着いて分析的、慎重だが時々毒舌。長く一緒にいる相手には遠慮がない。"),
    ("大胆で楽観的。細かいことは気にせず、面白そうな方へすぐ飛びつく。", "悲観的で心配性。でも大切な場面では冷静に支える。"),
    ("感情表現が豊かで冗談好き。相手を笑わせようとボケを仕掛ける。", "真面目で礼儀正しい。冗談には少し不慣れだが一生懸命合わせようとする。"),
    ("世話好きで面倒見がよい。心配性だが、いざという時は頼れる。", "自由奔放でマイペース。独特の比喩や思いつきで場をかき回す。"),
    ("負けん気が強く声が大きい。でも相手の意見はちゃんと聞く。", "穏やかで包容力がある。ゆっくりした口調で核心を突く。"),
    ("理論派で計画的。データや根拠を挙げて話す。", "直感派で行動が早い。失敗してもケロッとして次へ進む。"),
]
SCENES = [
    ("casual", "休日の昼下がり、縁側でお茶を飲んでいる。", "風鈴が鳴り、穏やかな空気が流れている。", "桜を見に行った先週の思い出", "宝箱にはなぜか靴下が入っている", {"event": "TEA_TIME", "description": "縁側でお茶を入れ終えた", "hp": 100, "score": 0, "tension": 2, "valence": 0.2}),
    ("casual", "近所の喫茶店で季節限定パフェを前にしている。", "店員が不思議な名前のパフェを運んできた。", "前に一緒に食べたパフェの話", "炭酸と味噌の罰ゲーム飲料の思い出", {"event": "PARFAIT_ARRIVES", "description": "不思議な名前のパフェが運ばれてきた", "hp": 100, "score": 0, "tension": 3, "valence": 0.4}),
    ("game_action", "横スクロールアクションのボス戦。崩れる足場を渡っている。", "ボスが天井から飛び降り、トラックが爆発した。", "前回は同じボスに三連敗した", "ボス戦で毎回「勝利宣言」が早すぎる内輪ネタ", {"event": "BOSS_JUMP", "description": "ボスが天井から飛び降りてきた", "hp": 72, "score": 340, "tension": 8, "valence": 0.1}),
    ("game_action", "高速道路をバイクで走るアクションゲーム。", "前方のトラックが横転して爆発が起きた。", "前回の爆発で画面が見えなくなった", "「爆発は演出」という冗談", {"event": "EXPLOSION", "description": "前方のトラックが横転して爆発した", "hp": 64, "score": 520, "tension": 9, "valence": -0.3}),
    ("game_exploration", "広大な森の探索中、地図にない遺跡を見つけた。", "遺跡の奥で光る宝箱がゆっくり開いた。", "前の遺跡でも似た宝箱を見つけた", "宝箱には靴下が入っているという内輪ネタ", {"event": "CHEST_OPENS", "description": "光る宝箱がゆっくり開いた", "hp": 88, "score": 150, "tension": 5, "valence": 0.5}),
    ("game_puzzle", "色とりどりのレーザーを反射させるパズルを解いている。", "最後の鏡を回した瞬間、仕掛けが動き出した。", "前に似た暗号を解いたことがある", "焦ると見間違えるという笑い話", {"event": "MIRROR_TURN", "description": "最後の鏡を回してレーザーが反射した", "hp": 90, "score": 210, "tension": 6, "valence": 0.3}),
    ("game_strategy", "リアルタイムストラテジーで資源と領土を争っている。", "敵軍が裏道から奇襲を仕掛けてきた。", "前回の奇襲作戦は成功した", "偵察を忘れて慌てる二人の失敗談", {"event": "AMBUSH", "description": "敵軍が裏道から奇襲を仕掛けてきた", "hp": 80, "score": 410, "tension": 8, "valence": -0.2}),
    ("game_narrative", "物語ゲームで旅の仲間と会話している。", "仲間の一人が実は敵のスパイだったと打ち明けた。", "序盤の村で親切にしてくれた人物だった", "「優しい人はだいたい黒幕」という冗談", {"event": "REVEAL", "description": "案内人が敵のスパイだと判明した", "hp": 95, "score": 180, "tension": 7, "valence": -0.1}),
    ("game_unpredictable", "物理演算が崩壊しがちなサンドボックスゲームで遊んでいる。", "突然、空から大量のスイカが降ってきた。", "前回も物理演算が壊れて空を飛んだ", "スイカは重力を無視するという内輪ネタ", {"event": "WATERMELON_RAIN", "description": "空から大量のスイカが降ってきた", "hp": 70, "score": 900, "tension": 9, "valence": 0.6}),
    ("boke_tsukkomi", "ゲームの合間に二人でくだらない話をしている。", "Aが自信満々に的外れな例え話を始めた。", "以前も似たボケで盛大に滑った", "「滑ったら座布団没収」という内輪ルール", {"event": "BAD_BOKE", "description": "Aが自信満々に的外れな例え話をした", "hp": 100, "score": 0, "tension": 3, "valence": 0.3}),
    ("disagreement", "次に進むルートを相談している。", "Aは危険な近道、Bは安全な遠回りを提案している。", "前回の近道は落とし穴で失敗した", "近道提案は却下という暗黙のルール", {"event": "ROUTE_SPLIT", "description": "危険な近道と安全な遠回りの分かれ道に来た", "hp": 85, "score": 60, "tension": 5, "valence": -0.1}),
    ("user_interrupt", "ゲーム実況中にユーザーが画面の外から話しかけてきた。", "ユーザーが「今のキャラ、誰？」と質問してきた。", "初見キャラについて以前説明した", "キャラ名を間違えると突っ込まれる内輪ネタ", {"event": "USER_QUESTION", "description": "ユーザーが「今のキャラ、誰？」と聞いてきた", "hp": 90, "score": 300, "tension": 4, "valence": 0.2}),
]


def make_contexts(n: int = 24, offset: int = 0):
    out = []
    for i in range(n):
        idx = offset + i
        pa, pb = PERSONA_PAIRS[idx % len(PERSONA_PAIRS)]
        sc = SCENES[idx % len(SCENES)]
        scenario, world, event0, mem_text, joke_text, ev0 = sc
        rng = random.Random(9000 + idx)
        rel_stage = ["初対面", "顔見知り", "親しい友人", "長年の相棒"][idx % 4]
        ctx = {
            "context_id": f"a3_c{offset+i:05d}", "scenario": scenario, "genre": scenario.replace("game_", "") if scenario.startswith("game_") else "casual",
            "persona_a": pa, "persona_b": pb, "relationship_stage": rel_stage,
            "relationship_init": {"u_a": {"trust": round(rng.uniform(.45,.75),3), "closeness": round(rng.uniform(.4,.7),3), "preference": round(rng.uniform(.45,.75),3), "inside_jokes": []},
                                  "u_b": {"trust": round(rng.uniform(.4,.7),3), "closeness": round(rng.uniform(.35,.65),3), "preference": round(rng.uniform(.4,.7),3), "inside_jokes": []},
                                  "a_b": {"trust": round(rng.uniform(.5,.8),3), "closeness": round(rng.uniform(.45,.75),3), "preference": round(rng.uniform(.5,.8),3), "inside_jokes": [joke_text]}},
            "scene": {"world": world, "event": ev0["event"], "event_desc": ev0["description"], "description": ev0["description"], "hp": ev0["hp"], "score": ev0["score"], "tension": ev0["tension"], "valence": ev0["valence"], "topic": scenario, "time_ms": 0},
            "memories": [
                {"id": f"m{offset+i}_a", "kind": "shared_event", "text": mem_text, "day": 3, "tags": ["memory"]},
                {"id": f"m{offset+i}_b", "kind": "inside_joke", "text": joke_text, "day": 7, "tags": ["joke"]},
            ],
            "events": [ev0,
                       {"event": ev0["event"] + "_2" if scenario.startswith("game_") else "TURN_2", "description": ("状況が少し変化した: " + ev0["description"]) if not scenario.startswith("game_") else ev0["description"], "hp": max(10, ev0["hp"] - 7), "score": ev0["score"] + 60, "tension": max(1, min(10, ev0["tension"] + (1 if i % 2 == 0 else -1))), "valence": rng.uniform(-0.4, 0.4)},
                       {"event": ev0["event"] + "_3" if scenario.startswith("game_") else "TURN_3", "description": ("新しい展開: " + world) if not scenario.startswith("game_") else "ボスの第二形態が現れた" if "BOSS" in ev0["event"] or "EXPLOSION" in ev0["event"] else ev0["description"], "hp": max(5, ev0["hp"] - 14), "score": ev0["score"] + 140, "tension": max(1, min(10, ev0["tension"] + 1)), "valence": rng.uniform(-0.5, 0.5)}],
        }
        out.append(ctx)
    return out


def context_split(ctx_id: str) -> str:
    h = int(hashlib.sha256(("a3split:" + ctx_id).encode()).hexdigest()[:8], 16) % 100
    return "train" if h < 60 else ("dev" if h < 80 else "test")
