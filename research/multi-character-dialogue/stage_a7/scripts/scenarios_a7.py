#!/usr/bin/env python3
"""Stage A7 deterministic scenario generator (100 scenes, single & duo).

Scenes contain ONLY current/past observable information (no future game events).
They are self-authored, generic (no real game IP), and shared across A-H methods.
"""
from __future__ import annotations
import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PERSONAS = [
    ("ミナ", "明るく口が早い。驚いたらすぐ声に出すが、押しつけがましくはない。", "ユウ", "落ち着いたツッコミ役。危険な場面では少し皮肉っぽくなる。"),
    ("ハル", "慎重で観察好き。小さな変化を拾って淡々と話す。", "ソラ", "おっとりした楽観家。失敗を笑いに変えるのが得意。"),
    ("アオイ", "負けず嫌いで熱血。ゲームの展開に一喜一憂する。", "レン", "クールで分析的。でも予想が外れると悔しがる。"),
    ("ナギ", "のんびり屋で食べ物の話にすぐ脱線する。", "カナ", "現実派で計算高い。でも甘いものには弱い。"),
    ("ユキ", "怖がりだが好奇心旺盛。声が小さくなったり大きくなったりする。", "トワ", "ホラー展開でも妙に落ち着いている。間延びした喋り方。"),
    ("マコト", "好奇心旺盛で質問が多い。画面の細部まで見ようとする。", "チサ", "世話焼きで共感上手。相手の気持ちを先に拾う。"),
    ("リク", "ボケ担当。自信満々に変な例え話をする。", "エマ", "丁寧なツッコミ。小さな違和感を見逃さない。"),
    ("カイ", "短く要点をまとめる参謀タイプ。声は低めで穏やか。", "モモ", "直感型。思いつきを勢いで口にする。"),
]

GENRE_SCENES = {
    "action": [
        {"setting": "崩れかけた塔を登るアクションゲーム。", "observation": "足場が崩れて下の階へ落下した。画面にHP55、スコア1200、赤い警告表示。", "hud": {"hp": 55, "score": 1200, "warning": True}, "change": "足場が崩落し落下した", "evidence": ["足場", "崩れ", "HP55", "警告"], "user": ["今の大丈夫？", "え、今の見た？", None, "次どうする？"]},
        {"setting": "巨大ロボを操るバトルアクション。", "observation": "ボスが腕を振り上げ、画面中央に赤い「危」マークが点滅。HP30。", "hud": {"hp": 30, "boss_hp": 62, "warning": True}, "change": "ボスが攻撃準備モーションに入った", "evidence": ["ボス", "腕", "危", "HP30"], "user": ["今どうすればいい？", "避けられる？", None, "うわ、やば"]},
        {"setting": "夜の街を走るチェイスアクション。", "observation": "後ろからパトカーの赤灯が近づき、前方に曲がり角とバリケードが見える。", "hud": {"distance_m": 40, "heat": 3}, "change": "パトカーの赤灯が画面右に現れた", "evidence": ["パトカー", "赤灯", "バリケード", "曲がり角"], "user": ["どこ行く？", None, "左と右どっち？", "捕まりそう"]},
        {"setting": "空中ステージを進むプラットフォーマー。", "observation": "足元の床が一枚だけ残り、向こう側に動く足場が2つ見える。残機3。", "hud": {"lives": 3, "coins": 42}, "change": "床の端が崩れ始めた", "evidence": ["床", "動く足場", "残機3"], "user": [None, "飛べる？", "今のタイミング？", "怖い"]},
    ],
    "management": [
        {"setting": "商店街の小さなラーメン屋を経営するシミュレーション。", "observation": "昼のピークで行列が8人。厨房の湯切りが追いつかず、提供待ちの注文が5件。売上12,400円。", "hud": {"queue": 8, "pending": 5, "sales": 12400}, "change": "注文が一気に3件増えた", "evidence": ["行列8人", "提供待ち5件", "厨房"], "user": ["どうしよう？", "バイト呼ぶ？", None, "回らないよ"]},
        {"setting": "遊園地を運営するテーマパーク経営ゲーム。", "observation": "観覧車の前で子供が泣いて迷子になっている。スタッフ2名が対応中。満足度62%。", "hud": {"satisfaction": 62, "staff": 2, "guests": 540}, "change": "迷子の子供が観覧車の近くに現れた", "evidence": ["観覧車", "迷子", "子供", "スタッフ"], "user": [None, "保護した方がいい？", "満足度下がる？", "今の状況は？"]},
        {"setting": "カフェを切り盛りする経営シミュレーション。", "observation": "雨で客足が少ない。常連の年配客が窓際で本を読み、コーヒーのおかわりを待っている。", "hud": {"customers": 3, "day": 9, "weather": "rain"}, "change": "雨が強くなり、店先の看板が揺れた", "evidence": ["雨", "常連", "本", "コーヒー", "看板"], "user": [None, "おかわり持っていく？", "暇だね", "何か話題ある？"]},
    ],
    "strategy": [
        {"setting": "小国を守るリアルタイム戦略ゲーム。", "observation": "北の橋で伏兵が現れ、補給路が赤く表示されている。兵力48、金210。", "hud": {"gold": 210, "troops": 48, "supply": "cut"}, "change": "北の橋で敵の伏兵が出現", "evidence": ["北の橋", "伏兵", "補給路", "兵力48"], "user": ["どう動く？", "撤退？", None, "まずいね"]},
        {"setting": "宇宙ステーションを防衛する戦略ゲーム。", "observation": "右舷のシールドが解除され、敵艦3隻が近づいている。エネルギー35%。", "hud": {"energy": 35, "enemies": 3, "shield_right": False}, "change": "右舷シールドがダウンした", "evidence": ["右舷", "シールド", "敵艦3隻", "エネルギー35"], "user": ["シールド戻せる？", "どっちを守る？", None, "まずい"]},
        {"setting": "中世の城を築くストラテジーゲーム。", "observation": "外壁の東側が完成し、職人4人が休憩中。食料は80、住民の満足度は54%。", "hud": {"food": 80, "workers": 4, "happy": 54}, "change": "東の外壁が完成した", "evidence": ["外壁", "東側", "職人", "食料80"], "user": [None, "次は何を作る？", "みんな疲れてる？", "いい感じ"]},
    ],
    "survival": [
        {"setting": "嵐の孤島でサバイバルするゲーム。", "observation": "雨と風が強まり、焚き火が消えかかっている。所持品は木材2、食料1、水0。", "hud": {"wood": 2, "food": 1, "water": 0, "temp": 34}, "change": "焚き火の火が小さくなった", "evidence": ["雨", "焚き火", "木材2", "食料1"], "user": ["火を守る？", "水ないの？", None, "寒いね"]},
        {"setting": "海の上のいかだで生き延びるサバイバル。", "observation": "いかだの右端から水が浸入し、サメの背びれが近くを泳いでいる。空は曇り。", "hud": {"raft_hp": 60, "thirst": 70, "shark_near": True}, "change": "いかだの右端が沈み始めた", "evidence": ["いかだ", "浸入", "サメ", "背びれ"], "user": ["直せる？", "サメいる？", None, "どうする？"]},
        {"setting": "廃墟で物資を集めるサバイバル。", "observation": "棚の奥に救急箱が見えるが、床にひびが入っている。所持重量は上限の80%。", "hud": {"weight": 80, "medkits": 0}, "change": "棚の奥の救急箱に気づいた", "evidence": ["棚", "救急箱", "床", "ひび"], "user": ["取れる？", None, "重い？", "行く？"]},
    ],
    "exploration": [
        {"setting": "古代遺跡を探索するアドベンチャー。", "observation": "壁画の横の扉が半開きになり、奥から青い光がもれている。松明の残りは短い。", "hud": {"torch": 30, "map": 40}, "change": "遺跡の扉が半開きになった", "evidence": ["壁画", "扉", "青い光", "松明"], "user": ["入る？", "あれ何？", None, "ドキドキする"]},
        {"setting": "霧の森を探索するゲーム。", "observation": "足元に古い石畳が続き、左の茂みに小さな赤い花が見える。霧で奥は見えない。", "hud": {"visibility": 20}, "change": "霧が少し濃くなった", "evidence": ["石畳", "赤い花", "霧"], "user": ["どっち行く？", None, "花、何だろう", "見えないね"]},
        {"setting": "海底遺跡を潜水艇で調べる探索ゲーム。", "observation": "ソナーの反応が右前方に3つ。酸素残量は45%。海底に人工的な階段が見える。", "hud": {"oxygen": 45, "sonar": 3}, "change": "ソナーに新しい反応が3つ出た", "evidence": ["ソナー", "酸素45", "海底", "階段"], "user": ["行く？", "酸素足りる？", None, "わくわくする"]},
    ],
    "puzzle": [
        {"setting": "部屋の仕掛けを解くパズルゲーム。", "observation": "鏡の配置が変わり、絵の左右が逆になった。動かせる鏡は2枚、手数は12。", "hud": {"moves": 12, "mirrors": 2}, "change": "鏡の配置が変化し絵が反転した", "evidence": ["鏡", "絵", "左右", "手数12"], "user": ["どう直す？", "右で合ってる？", None, "ややこしい"]},
        {"setting": "歯車と光を操作するパズル。", "observation": "赤い光が左の壁に当たり、緑の扉が閉じたまま。歯車は3つ、うち1つが空回りしている。", "hud": {"gears": 3, "door": "closed"}, "change": "赤い光の向きが変わった", "evidence": ["赤い光", "緑の扉", "歯車", "空回り"], "user": ["どこを回す？", None, "緑の扉を開けたい", "難しいね"]},
        {"setting": "文字の暗号を解くパズル。", "observation": "石板に「ひ」「か」「り」「つ」「く」「え」の6文字が並び、右側に3つの空欄がある。", "hud": {"slots": 3, "letters": 6}, "change": "石板の文字が浮かび上がった", "evidence": ["石板", "文字", "空欄", "ひかり"], "user": ["何の言葉？", None, "3文字だよね", "わかる？"]},
    ],
    "rpg": [
        {"setting": "ファンタジーRPGの遺跡攻略。", "observation": "古代文字の扉が光り、パーティーの仲間一人が目の前から消えた。残り3人。", "hud": {"party": 3, "mp": 42}, "change": "古代文字の扉が光り仲間が消えた", "evidence": ["古代文字", "扉", "仲間", "消えた"], "user": ["誰が消えたの？", "探す？", None, "えっ"]},
        {"setting": "村を守るRPG。", "observation": "村の広場に負傷した兵士が運ばれ、回復役の少女が薬草を探している。所持金120G。", "hud": {"gold": 120, "herbs": 1, "villagers": 12}, "change": "負傷した兵士が広場に現れた", "evidence": ["広場", "負傷", "兵士", "薬草"], "user": ["助ける？", "薬草足りる？", None, "大変そう"]},
        {"setting": "竜の伝説がある山を登るRPG。", "observation": "山道の祠の前に古い剣が刺さり、周囲に青い結界が張られている。レベル12。", "hud": {"level": 12, "mp": 28}, "change": "祠の結界が光った", "evidence": ["祠", "古い剣", "青い結界", "レベル12"], "user": ["抜けるかな？", "結界どうする？", None, "カッコいい"]},
    ],
    "sports": [
        {"setting": "夜の山道を走るカーレース。", "observation": "急カーブの手前で後続車がスピンし、順位表示は2位。残り周回3。", "hud": {"position": 2, "lap": 3, "speed": 142}, "change": "後続車が急カーブでスピンした", "evidence": ["急カーブ", "後続車", "2位", "スピン"], "user": ["今って何位？", None, "このまま行ける？", "おおっ"]},
        {"setting": "サッカーのPK戦。", "observation": "ゴール前でキッカーが助走に入り、キーパーは左に少し重心を寄せている。スコア2-2。", "hud": {"score": "2-2", "shot": "PK"}, "change": "キッカーが助走を始めた", "evidence": ["ゴール", "キッカー", "キーパー", "2-2"], "user": ["どこ蹴る？", "右？", None, "緊張する"]},
        {"setting": "バスケットボールの終盤。", "observation": "残り8秒、スコア78-80。ガードの選手が3ポイントラインの外でボールを持つ。", "hud": {"score": "78-80", "clock": 8}, "change": "残り8秒でボールがガードに渡った", "evidence": ["残り8秒", "78-80", "3ポイント", "ボール"], "user": ["最後どうする？", None, "入るかな？", "がんばれ"]},
    ],
    "horror": [
        {"setting": "古い病院を探索するホラーゲーム。", "observation": "廊下の照明が消え、奥の扉がひとりでに開いた。所持ライトの電池は62%。", "hud": {"battery": 62, "sanity": 58}, "change": "廊下の照明が消え、奥の扉が開いた", "evidence": ["廊下", "照明", "奥の扉", "電池62"], "user": ["行く？", "今の音なに？", None, "怖い"]},
        {"setting": "霧の森を歩くホラーゲーム。", "observation": "背後から足音が近づき、木の影に人のような輪郭が見える。空気が冷たい。", "hud": {"sanity": 45}, "change": "背後の足音が近づいてきた", "evidence": ["足音", "木の影", "輪郭", "冷たい"], "user": ["後ろに何かいる？", None, "走る？", "やばい"]},
        {"setting": "古いラジオ局で起きる怪異ホラー。", "observation": "ラジオから砂嵐の音が流れ、録音ボタンの赤いランプが点滅している。時計は3時33分。", "hud": {"radio": "static", "time": "3:33"}, "change": "ラジオの砂嵐が始まり録音ランプが点滅した", "evidence": ["ラジオ", "砂嵐", "録音", "3時33分"], "user": ["これ何？", "録音されてる？", None, "こわ…"]},
    ],
    "daily": [
        {"setting": "放課後のカフェでまったり雑談。", "observation": "窓の外は夕焼け。テーブルにカフェオレが2つと、読みかけの本が1冊置かれている。", "hud": {}, "change": "店員が窓際の照明を少し明るくした", "evidence": ["夕焼け", "カフェオレ", "本"], "user": [None, "今日どうだった？", "この本、面白いよ", "のんびりするね"]},
        {"setting": "家で一緒に料理をする日常。", "observation": "フライパンで卵焼きが少し焦げ始め、横のボウルに砂糖と塩が並んでいる。", "hud": {}, "change": "卵焼きの端が焦げ始めた", "evidence": ["フライパン", "卵焼き", "焦げ", "砂糖", "塩"], "user": ["味見して？", "焦げてる？", None, "いい匂い"]},
        {"setting": "雨の日に部屋で勉強を教える日常。", "observation": "ノートに数学の連立方程式が3問。ユーザーのペンが2問目の途中で止まっている。", "hud": {}, "change": "ユーザーが2問目で手を止めた", "evidence": ["ノート", "連立方程式", "2問目", "ペン"], "user": ["これ合ってる？", "どう解くの？", None, "眠い"]},
    ],
    "quiet": [
        {"setting": "静かな図書館で読書の時間。", "observation": "ページをめくる音だけが聞こえる。窓から柔らかな日差し。画面に変化はない。", "hud": {}, "change": "画面の変化なし", "evidence": ["図書館", "ページ", "日差し"], "user": [None, None, "静かだね", "少し休憩する？"]},
        {"setting": "海辺でぼんやり過ごす夕方。", "observation": "波の音が一定で、画面にはオレンジ色の空と海だけ。会話は数分止まっている。", "hud": {}, "change": "画面の変化なし", "evidence": ["海", "波", "夕方", "オレンジ"], "user": [None, None, "落ち着くね", "何も話さなくていいかも"]},
        {"setting": "集中して動画を見ている夜。", "observation": "動画は静かなsceneで、画面の変化はまだない。ユーザーはコメントを打っていない。", "hud": {}, "change": "画面の変化なし", "evidence": ["動画", "静か", "夜"], "user": [None, "今どう思う？", None, "一緒に見る？"]},
    ],
}

MEMORY_POOL = [
    ("前回この塔で同じ場所から落ちて、二人で大笑いした。", "shared_event"),
    ("初めて一緒に作った卵焼きは真っ黒に焦げた。", "shared_event"),
    ("この店のいちごパフェは名前が変で、注文するたびに笑った。", "inside_joke"),
    ("前のレースでは最後のカーブで逆転負けした。", "shared_event"),
    ("雨の日に図書館で同じ本を読み、結末を当て合った。", "shared_event"),
    ("ホラーゲームで叫びすぎて近所に聞こえたんじゃないかと笑った。", "inside_joke"),
    ("ユーザーは辛いものが苦手で、カレーは甘口派。", "preference"),
    ("ユーザーは朝に弱く、夜のほうが集中できる。", "preference"),
    ("星空を見ながら将来のゲームを作る話をした。", "shared_event"),
    ("このシリーズのボスは大げさな予告モーションをする、と以前話した。", "inside_joke"),
]

REL_STAGES = ["初対面に近い", "顔なじみ", "気の置けない相棒", "長年の友人", "少し距離を戻したい"]


def build_scenarios(n: int = 100, seed: int = 20261223) -> list[dict]:
    rng = random.Random(seed)
    genres = list(GENRE_SCENES.keys())
    out = []
    idx = 0
    while len(out) < n:
        genre = genres[idx % len(genres)]
        base = GENRE_SCENES[genre][(idx // len(genres)) % len(GENRE_SCENES[genre])] if False else GENRE_SCENES[genre][rng.randrange(len(GENRE_SCENES[genre]))]
        mode = "single" if len(out) % 2 == 0 else "duo"
        pa = PERSONAS[idx % len(PERSONAS)]
        pb = PERSONAS[(idx + 3) % len(PERSONAS)]
        # For single modes, use the first persona as the single companion; for duo as A/B pair.
        persona_a = f"{pa[0]}: {pa[1]}" if mode == "single" else f"{pa[0]}: {pa[1]}"
        persona_b = "" if mode == "single" else f"{pb[2]}: {pb[3]}"
        obs = base["observation"]
        # Build short history using only past observations, no future.
        prior_events = rng.sample(
            ["さっきまで順調に進んでいた", "少し前から画面の色が暗くなった", "直前に一度だけ画面が揺れた", "直前まで静かな場面だった"],
            1,
        )[0]
        hist_pool = []
        if mode == "duo":
            hist_pool.append(f"A: {base['before_a'][0] if 'before_a' in base else rng.choice(['この場面、どうなると思う？', '次は慎重に行こう。', 'なんか嫌な予感する。', 'いい感じじゃない？'])}")
            hist_pool.append(f"B: {rng.choice(['そうだね。', 'まだ油断するなよ。', 'たぶん大丈夫でしょ。', '画面、ちゃんと見てる？'])}")
        else:
            hist_pool.append(f"ユーザー: {rng.choice(['今日はここまで進めようか。', 'ちょっと集中してる。', 'このゲーム久しぶり。', '画面、見えてる？'])}")
            hist_pool.append(f"{pa[0]}: {rng.choice(['うん、見てるよ。', '了解。', '任せて。', 'わかった。'])}")
        if rng.random() < 0.35:
            hist_pool = hist_pool[-1:]
        n_mem = rng.choice([0, 1, 1, 2])
        mem_entries = []
        for k in rng.sample(range(len(MEMORY_POOL)), n_mem):
            text, kind = MEMORY_POOL[k]
            mem_entries.append({"id": f"a7_m{idx:03d}_{k}", "kind": kind, "text": text})
        user_choices = base["user"]
        # Ensure at least 55% have a user utterance; some quiet ones none.
        user_text = user_choices[rng.randrange(len(user_choices))]
        if len(out) % 3 == 0:
            user_text = None
        emotion_a = rng.choice(["calm", "excited", "tense", "amused", "curious"])
        emotion_b = None if mode == "single" else rng.choice(["calm", "excited", "tense", "amused", "deadpan"])
        rel_stage = rng.choice(REL_STAGES)
        relationship = {"a_b": rel_stage if mode == "duo" else None, "user_a": rng.choice(["対等な相棒", "少し年上のお姉さん的存在", "同い年の友人", "頼れる聞き役"]), "note": "過去の雑談と共同体験を少しずつ覚えている。"}
        sc = {
            "id": f"a7_c{idx:04d}",
            "mode": mode,
            "genre": genre,
            "persona_a": persona_a,
            "persona_b": persona_b,
            "relationship": relationship,
            "emotion_a": emotion_a,
            "emotion_b": emotion_b,
            "setting": base["setting"],
            "screen": {
                "observation": obs,
                "hud": base["hud"],
                "recent_change": base["change"],
                "prior_context": prior_events,
                "uncertainty": "画面から確認できる情報のみ。見えていない奥の状況や未来は不明。",
            },
            "history": hist_pool,
            "memories": mem_entries,
            "user_utterance": user_text,
            "evidence_keywords": base["evidence"],
            "no_future_events": True,
        }
        out.append(sc)
        idx += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261223)
    args = ap.parse_args()
    p = Path(args.out); p.parent.mkdir(parents=True, exist_ok=True)
    rows = build_scenarios(args.n, args.seed)
    with open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("WROTE", p, len(rows))


if __name__ == "__main__":
    main()
