#!/usr/bin/env python3
"""24 fresh held-out contexts for A4-G10-CONSTRAINED-001.

These contexts are newly authored for G10 and are not used in A3 (a3_* contexts)
or A4 (offset 200 / A4-E1) runs. Each context has a current screen description,
a short recent conversation, and (for half of them) a viewer question.
"""
from __future__ import annotations

G10_CONTEXTS = [
    {
        "id": "g10_h001",
        "scene": "家庭用ロボットが居間で床掃除を始め、みかんの皮を発見した。",
        "history": [("A", "このロボット、今日はやる気満々だね。"), ("B", "さっき充電完了したみたいだよ。")],
        "user_message": "そのロボット、何を拾ったの？",
    },
    {
        "id": "g10_h002",
        "scene": "水族館の大水槽で、マンタがゆっくりガラスの前を横切った。",
        "history": [("B", "マンタの顔、どこにあると思う？"), ("A", "え、お腹のあたりじゃない？")],
        "user_message": None,
    },
    {
        "id": "g10_h003",
        "scene": "鉄道模型のジオラマで、小さな赤い列車がトンネルを出てきた。",
        "history": [("A", "次の駅はまだ遠いのかな。"), ("B", "この橋を渡ればすぐだよ。")],
        "user_message": "赤い列車って何両編成？",
    },
    {
        "id": "g10_h004",
        "scene": "料理番組で、シェフがフライパンにバターを落とし、いい音が鳴った。",
        "history": [("B", "いい音してるね。"), ("A", "焦がさないかドキドキする。")],
        "user_message": None,
    },
    {
        "id": "g10_h005",
        "scene": "夜空の観測スクリーンに、流れ星が三つ続けて映った。",
        "history": [("A", "三つ同時は珍しいね。"), ("B", "願い事、三つ言えるかな。")],
        "user_message": "今の流れ星、どれくらいの速さ？",
    },
    {
        "id": "g10_h006",
        "scene": "迷路ゲームで、主人公が同じ角を三回曲がって戻ってきた。",
        "history": [("B", "またここだよ。"), ("A", "地図をちゃんと見ようよ！")],
        "user_message": None,
    },
    {
        "id": "g10_h007",
        "scene": "商店街の中継で、たい焼き屋の店主が焼き型を勢いよく開けた。",
        "history": [("A", "あんこがはみ出しそうなくらいだね。"), ("B", "熱そう、でも美味しそう。")],
        "user_message": "何人前焼いてるのかな？",
    },
    {
        "id": "g10_h008",
        "scene": "図書館の棚から古い絵本が一冊、静かに滑り落ちかけた。",
        "history": [("B", "あ、落ちそう。"), ("A", "そっと押さえないと。")],
        "user_message": None,
    },
    {
        "id": "g10_h009",
        "scene": "サッカーの試合で、キーパーがペナルティキックを指先で弾いた。",
        "history": [("A", "よく届いたね！"), ("B", "完全に読んでたね。")],
        "user_message": "今のキック、蹴ったのは誰？",
    },
    {
        "id": "g10_h010",
        "scene": "工作動画で、段ボール箱から飛び出す手作りロケットが完成した。",
        "history": [("B", "思ったより大きいね。"), ("A", "色も可愛いし、飛びそう。")],
        "user_message": None,
    },
    {
        "id": "g10_h011",
        "scene": "山道のドライブ映像で、急カーブの先に小さな滝が見えてきた。",
        "history": [("A", "あの滝、近くに寄れるかな。"), ("B", "看板に展望台って書いてあるよ。")],
        "user_message": "今どのあたりを走ってるの？",
    },
    {
        "id": "g10_h012",
        "scene": "猫カフェの中継で、白い子猫が毛糸玉に前足で触れて転がした。",
        "history": [("B", "毛糸に夢中だね。"), ("A", "転がった方に一目散だ。")],
        "user_message": None,
    },
    {
        "id": "g10_h013",
        "scene": "クイズ番組で、解答者が早押しボタンを押したまま固まっている。",
        "history": [("A", "押したはいいけど止まってるね。"), ("B", "時間がもったいない！")],
        "user_message": "問題はまだ残ってる？",
    },
    {
        "id": "g10_h014",
        "scene": "忍者ゲームで、主人公が天井の梁から忍び足で敵の上を通った。",
        "history": [("B", "今、真上を通ったよね。"), ("A", "気づかれなかった、よかった。")],
        "user_message": None,
    },
    {
        "id": "g10_h015",
        "scene": "楽器店の試奏動画で、小さなウクレレの弦が一本切れかかっている。",
        "history": [("A", "音がなんだか変だね。"), ("B", "弦、緩んでるのかも。")],
        "user_message": "そのウクレレ、いくらぐらい？",
    },
    {
        "id": "g10_h016",
        "scene": "海辺のライブカメラで、カモメの群れが突然一斉に飛び立った。",
        "history": [("B", "何か驚いたのかな。"), ("A", "波が大きくなってきたね。")],
        "user_message": None,
    },
    {
        "id": "g10_h017",
        "scene": "ボードゲーム実況で、サイコロがテーブルの端で一回転して止まった。",
        "history": [("A", "危ない危ない。"), ("B", "出た目は…六だよ！")],
        "user_message": "今のサイコロ、何の目？",
    },
    {
        "id": "g10_h018",
        "scene": "掃除のコツ動画で、重曹とお酢を混ぜた泡がシンクから溢れそうになった。",
        "history": [("B", "泡がすごいことになってる。"), ("A", "入れすぎたんじゃない？")],
        "user_message": None,
    },
    {
        "id": "g10_h019",
        "scene": "天体望遠鏡の中継で、土星の輪が画面の端から端まで入った。",
        "history": [("A", "わあ、くっきり見えるね。"), ("B", "輪っかが二重に見えるよ。")],
        "user_message": "今使ってる望遠鏡、大きいの？",
    },
    {
        "id": "g10_h020",
        "scene": "ドッグショーの会場で、小さなパグが障害物の前で立ち止まった。",
        "history": [("B", "考えてるのかな。"), ("A", "おやつで釣るしかないね。")],
        "user_message": None,
    },
    {
        "id": "g10_h021",
        "scene": "数学の授業動画で、先生が黒板に大きな円を一つだけ描いた。",
        "history": [("A", "急に円だけ描いたね。"), ("B", "ここから何が始まるんだろう。")],
        "user_message": "今日の授業のテーマは何？",
    },
    {
        "id": "g10_h022",
        "scene": "アニメの新作予告で、主人公が雨の中、古い駅の時計を見上げている。",
        "history": [("B", "雰囲気がしっとりしてるね。"), ("A", "時計の針が少し変だよ。")],
        "user_message": None,
    },
    {
        "id": "g10_h023",
        "scene": "フリーマーケットの中継で、段ボールの奥から青い茶碗が転がり出た。",
        "history": [("A", "掘り出し物かもしれないね。"), ("B", "裏に印があるか見てみよう。")],
        "user_message": "そのお茶碗、いくらで売ってるの？",
    },
    {
        "id": "g10_h024",
        "scene": "公園のベンチで、子どもがシャボン玉を大きく一つふくらませた。",
        "history": [("B", "風でどこまで飛ぶかな。"), ("A", "木に引っかからなければいいね。")],
        "user_message": None,
    },
]

PROMPT_SYSTEM = (
    "あなたは日本語の短い掛け合いを生成する脚本家です。"
    "出力はJSON配列のみ。前後に説明・コードフェンス・例文を付けません。"
)

PROMPT_SCHEMA_LINES = [
    "【出力形式】",
    "- 1〜3個のイベントを表すJSON配列のみを出力する。",
    "- 各要素は speaker, kind, text, emotion, timing, reply_to の6キーのみをこの順で持つ。",
    "- speaker: \"A\" または \"B\"。",
    "- kind: observation, boke, tsukkomi, question, joke_react, reply のいずれか。",
    "- text: 空でない短い日本語（5〜25字目安、最大160字）。",
    "- emotion: calm, happy, excited, surprised, amused, deadpan, concerned, curious, tense, annoyed のいずれか。",
    "- timing: 100〜3000の整数（ミリ秒）。",
    "- reply_to: 最新のユーザー発言に答えるイベントは \"user\"、それ以外は null。",
    "- 未来の画面や起きていない出来事を捏造しない。直近の会話を繰り返さない。",
]


def build_messages(ctx: dict) -> list[dict]:
    history = "\n".join(f"{sp}: {tx}" for sp, tx in ctx["history"])
    user_line = ctx.get("user_message")
    if user_line:
        user_section = f"【最新のユーザー発言】\n{user_line}"
    else:
        user_section = "【最新のユーザー発言】\nなし"
    body_lines = [
        "【現在の画面】",
        ctx["scene"],
        "【直近の会話】",
        history,
        user_section,
        *PROMPT_SCHEMA_LINES,
    ]
    return [
        {"role": "system", "content": PROMPT_SYSTEM},
        {"role": "user", "content": "\n".join(body_lines)},
    ]


def validate_unique_fresh(contexts=None):
    contexts = G10_CONTEXTS if contexts is None else contexts
    ids = [c["id"] for c in contexts]
    assert len(contexts) == 24, len(contexts)
    assert len(set(ids)) == 24
    assert all(i.startswith("g10_h") for i in ids)
    return True


def get_contexts_by_ids(ids):
    by_id = {c["id"]: c for c in G10_CONTEXTS}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise KeyError(f"unknown G10 context ids: {missing}")
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate G10 context ids")
    return [by_id[i] for i in ids]
