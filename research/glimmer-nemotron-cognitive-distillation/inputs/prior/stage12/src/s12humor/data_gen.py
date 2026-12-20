"""Deterministic Japanese humor scenario generator for Stage 12.

This module freezes TWO structurally disjoint scenario pools:
- eval (360 scenarios = 20 categories x 18, generated once and frozen before any teacher run)
- train (1,200 scenarios = 20 categories x 60; pilot teacher generation and student fitting)

Structural separation is enforced on scenario_unit, world, person, event, memory and joke ids,
and on the lexical pools of world/person/event phrases. No real people, real users or
copyrighted comedy routines are included; all text is authored for this research.
"""
from __future__ import annotations

import random
from typing import Any

from .schema import CATEGORIES, CATEGORY_JA, validate_scenario

SPLITS = ("eval", "train")
PREFIX = {"eval": "E", "train": "T"}
COUNTS = {"eval": 18, "train": 60}

WORLDS: dict[str, dict[str, list[str]]] = {
    "eval": {
        "game": ["星屑キャラバン", "からくり時計塔", "まどろみ農園", "ひだまり鉄道"],
        "anime": ["風待ちの灯台", "月虹の郵便局", "銀河すみれ商店", "雲上たまご焼き"],
        "book": ["海辺の栞", "七つ目の屋根裏", "静かな発明史", "砂時計の目次"],
        "daily": ["日曜の台所", "港町の坂道", "雨音のベランダ", "古書店の猫"],
        "study": ["放課後の理科室", "朝の自習室", "窓辺のノート", "小さな実験帳"],
    },
    "train": {
        "game": ["蒼天のパン屋", "ねじ巻き列車", "しずくの庭", "ココア要塞"],
        "anime": ["朝焼けの合唱部", "星降る踏切", "深夜のラジオ塔", "レモン色の手紙"],
        "book": ["森の余白", "図書館の番犬", "青い頁", "冬の標本"],
        "daily": ["商店街の裏路地", "軒下の鉢植え", "朝の満員電車", "屋上のベンチ"],
        "study": ["夜ふけの辞書", "小さな黒板", "蛍光灯の机", "付箋だらけの参考書"],
    },
}
WORLD_TYPES = ("game", "anime", "book", "daily", "study")

PERSONS = {
    "eval": ["ミナト", "ユイカ", "ソラ", "ナギサ", "カナデ", "リツ", "トワ", "スズ"],
    "train": ["ハル", "アオイ", "コウ", "ヒナタ", "マコト", "エマ", "レン", "フウカ"],
}

# Six event/motif units per category per split (split-disjoint vocabulary).
EVENTS: dict[str, dict[str, list[str]]] = {
    "game_fail": {
        "eval": [
            "ボスの全体攻撃をくらって全滅した",
            "崩れた足場から真っ逆さまに落ちた",
            "宝箱の罠で派手に吹き飛んだ",
            "回復を忘れてあと一歩で敗北した",
            "地図を逆に見て出口と反対へ進んだ",
            "ジャンプの着地を外して谷に落ちた",
        ],
        "train": [
            "毒沼に足を取られて動けなくなった",
            "転がってきた岩に当たって気絶した",
            "暗い回廊の罠で扉を閉じ込められた",
            "ボタンを押し間違えて自爆した",
            "タイマーを見落として制限時間を過ぎた",
            "盾を構え忘れて一撃で倒された",
        ],
    },
    "game_comeback": {
        "eval": [
            "残り一ポイントから大逆転で勝った",
            "最後の一手で巨大ボスを倒した",
            "全滅寸前から一撃で形勢を逆転した",
            "残り三人から連続で逆転勝利した",
            "最後の一秒でゴールに飛び込んだ",
            "瀕死の仲間を守り切って勝利した",
        ],
        "train": [
            "残機一つから連続ジャンプでクリアした",
            "劣勢の試合を延長戦でひっくり返した",
            "最後の弾で敵の本拠地を撃ち抜いた",
            "どん底から一気に首位へ躍り出た",
            "残り一回のチャンスを見事に決めた",
            "満身創痍の状態でボスラッシュを突破した",
        ],
    },
    "danger_scene": {
        "eval": [
            "崩れそうな足場の上で敵が迫っている",
            "制限時間三秒の解除コードを入力中だ",
            "炎が迫る廊下を必死に走っている",
            "暗い海で波にのまれかかっている",
            "落石が続く洞窟で立ち往生している",
            "追手の足音がすぐ後ろまで迫っている",
        ],
        "train": [
            "爆発寸前の装置の前で配線を選んでいる",
            "強風の屋上で今にも滑りそうになっている",
            "増水した川の橋を慎重に渡っている",
            "暗闇の階段で足元が見えなくなっている",
            "毒の霧が迫る部屋で出口を探している",
            "揺れるゴンドラの中で息を潜めている",
        ],
    },
    "repeat_fail": {
        "eval": [
            "同じ全体攻撃でまた全滅した",
            "さっきと同じ落とし穴に二度目に落ちた",
            "また同じ宝箱の罠で吹き飛んだ",
            "三回連続で同じボスに敗北した",
            "また回復を忘れて同じ場面で負けた",
            "同じ場所で四度目の迷子になった",
        ],
        "train": [
            "また同じ毒沼にはまって動けなくなった",
            "何度目かの同じ扉の前で鍵を探している",
            "同じ岩の転がりにまた当たった",
            "また同じボタンを押し間違えた",
            "同じ時間切れを今日もやらかした",
            "同じ盾の構え忘れでまた倒された",
        ],
    },
    "contradiction": {
        "eval": [
            "「今度は慎重に行くよ」と言った直後、突撃して敗北した",
            "「絶対に寄り道しない」と言った矢先、釣りを始めた",
            "「回復を忘れない」と宣言したのに、回復薬を売った",
            "「静かに進むね」と言っておいて、大砲を撃った",
            "「もう罠にはかからない」と言った次の瞬間、罠を開けた",
            "「今日は早く帰る」と言ったのに、日付が変わるまで遊んだ",
        ],
        "train": [
            "「今回は省エネで行く」と言ったのに、全スキルを連打した",
            "「迷わない」と地図を閉じた途端、同じ角を三周した",
            "「甘い物は控える」と誓ってから、プリンを二つ食べた",
            "「静かに見ている」と言ったのに、先に叫んだ",
            "「秘密にする」と約束した翌日に、自分から種明かしした",
            "「今日こそ早起き」と言いながら、昼前に起きた",
        ],
    },
    "prediction_miss": {
        "eval": [
            "次のボスは正面から来ると思っていたら、天井裏から現れた",
            "犯人は執事だと予想したら、犯人は屋根裏の猫だった",
            "この扉は鍵付きだと思ったら、押すだけで開いた",
            "最後の宝は剣だと思ったら、大きなプリンだった",
            "この展開は静かな別れだと思ったら、全員で合唱が始まった",
            "相手は防御すると思ったら、満面の笑みで突進してきた",
        ],
        "train": [
            "雨だと思って傘を出したら、外は快晴だった",
            "この曲は静かな導入だと思ったら、最初から大合唱だった",
            "隠し通路は地下だと思ったら、屋上へ続いていた",
            "この本は推理小説だと思ったら、料理のレシピ集だった",
            "敵は左から来ると思ったら、後ろの壁を抜けてきた",
            "今日は暇だと思ったら、朝から予定が詰まっていた",
        ],
    },
    "anime_twist": {
        "eval": [
            "一話の壊れた傘が、最後の鍵として回収された",
            "ずっと味方だと思っていた店番が、実は手紙の差出人だった",
            "最初の台詞が、最終話でもう一度同じ意味で響いた",
            "主人公が背を向けた理由が、実は友を守るためだった",
            "序盤の笑い話が、終盤の伏線としてきれいに回収された",
            "敵だと思っていた影の正体が、幼い頃の友達だった",
        ],
        "train": [
            "第一話の合言葉が、最終回の暗号として使われた",
            "脇役のメモ帳が、事件の鍵をすべて握っていた",
            "冒頭の料理の匂いが、故郷を思い出す合図だった",
            "憎まれ役の台詞が、実は主人公への励ましだった",
            "背景に映っていた時計の時刻が、犯行時刻と一致した",
            "道化師の仮面の下から、探していた先生が現れた",
        ],
    },
    "exaggeration": {
        "eval": [
            "小屋の中に椅子が百脚びっしり並んでいる",
            "冷蔵庫にプリンが三十個も積み上がっている",
            "本棚が天井を突き抜けて二階まで伸びている",
            "お皿にご飯が小さな山のように盛られている",
            "庭のひまわりが屋根より高く伸びている",
            "引き出しから付箋が雪のように降ってきた",
        ],
        "train": [
            "机の上に参考書が塔のように積まれている",
            "水槽の魚がまるで雲みたいに群れている",
            "店先の看板が通りの向こうまで届いている",
            "カバンの中から小物が無限に湧いてくる",
            "ベランダの植木鉢が小さな森になっている",
            "冷蔵庫の扉を開けたら霧が立ちこめた",
        ],
    },
    "short_tsukkomi": {
        "eval": [
            "注文した料理より先に、お店の人がお腹を鳴らした",
            "靴を履こうとして、なぜか帽子をかぶった",
            "地図を見ながら、自分の家の前で迷った",
            "リモコンを探しながら、リモコンでテレビを消した",
            "傘を差したまま、止んだ雨を待っていた",
            "鍵を開けようとして、鍵を閉めた",
        ],
        "train": [
            "メガネを探しながら、メガネをかけて探した",
            "目覚ましを止めようとして、二度寝アラームを設定した",
            "お茶を入れようとして、ポットにコーヒーを入れた",
            "洗濯物を干しながら、濡れたタオルを干した",
            "電卓を探しながら、電卓で計算していた",
            "消しゴムで消そうとして、鉛筆を消した",
        ],
    },
    "self_deprecation": {
        "eval": [
            "道案内を任されたキャラクターが、地図を逆に読んでいた",
            "キャラクターが張り切って開いた扉が、実は押し戸だった",
            "キャラクターが暗記したはずの単語を、逆から書いていた",
            "キャラクターが自信満々に選んだ道が、袋小路だった",
            "キャラクターが丁寧に淹れたお茶が、ただの白湯だった",
            "キャラクターが計算した合計が、一円だけずれていた",
        ],
        "train": [
            "キャラクターが予想した天気が、見事に外れていた",
            "キャラクターが作ったおにぎりが、三角にならなかった",
            "キャラクターが覚えた歌詞が、二番のメロディーだった",
            "キャラクターが直したはずの時計が、逆回転していた",
            "キャラクターが選んだお土産が、地元の定番だった",
            "キャラクターが引いたカードが、一枚足りなかった",
        ],
    },
    "gentle_irony": {
        "eval": [
            "「安全地帯」の看板のすぐ下に、落とし穴がある",
            "「禁煙」と書かれた部屋で、線香がゆっくり揺れている",
            "「静かに」と貼られた掲示の横で、呼び鈴が鳴り響いた",
            "「最新型」と書かれた箱の中身が、歯車式の目覚まし時計だ",
            "「迷子札」と書いてあるのに、地図が添えられていない",
            "「簡単レシピ」なのに、材料が二十種類並んでいる",
        ],
        "train": [
            "「整理整頓」の棚の前に、本が雪崩のように積まれている",
            "「早口禁止」の看板の前で、店員が早口で説明している",
            "「壊れやすい」と書かれた箱が、元気に跳ねている",
            "「少人数制」の教室に、長い椅子の列が並んでいる",
            "「初心者向け」の説明書なのに、最初の頁が分厚い",
            "「静かな図書館」の入り口で、大きな鐘が鳴っている",
        ],
    },
    "metaphor": {
        "eval": [
            "芽が出たばかりの苗が、風に小さく揺れている",
            "夜空の月が、雲の切れ間から顔をのぞかせている",
            "川の流れが、石の間を縫うように進んでいる",
            "積み上げた本が、小さな城壁のようになっている",
            "湯気の立つスープが、寒い部屋を包み込んでいる",
            "古い時計の秒針が、ゆっくりと散歩している",
        ],
        "train": [
            "窓辺の観葉植物が、朝日に向かって背伸びをしている",
            "雨上がりの道路が、空を映す鏡になっている",
            "焚き火の小さな火が、夜の闇を丸く切り取っている",
            "自転車のベルが、朝の商店街に小さな波を立てた",
            "干した布団が、午後の光をたっぷり抱えている",
            "湯呑みの渦が、小さな台風のように回っている",
        ],
    },
    "wordplay": {
        "eval": [
            "パン屋の店先に、剣のような長いフランスパンが並んでいる",
            "「カメラ」と書かれた棚に、亀の置物が並んでいる",
            "「はし」と書かれた場所に、箸と橋の絵が両方飾られている",
            "「たま」と名付けられた猫が、丸いボールと遊んでいる",
            "「かき」と書かれた看板の下で、柿と牡蠣が仲良く並んでいる",
            "「あめ」と書かれた瓶に、飴と雨の飾りが入っている",
        ],
        "train": [
            "「かみ」と書かれた箱に、紙と髪ゴムが入っている",
            "「もも」と書かれた籠に、桃と太ももの形のクッションがある",
            "「かき」と書かれたメニューに、柿のアイスと牡蠣のスープがある",
            "「さけ」と書かれた札の横で、鮭とお酒が並んでいる",
            "「つき」と書かれた壁に、月の絵と付箋が貼ってある",
            "「はな」と書かれた花瓶に、花と鼻の形のマグがある",
        ],
    },
    "inside_joke": {
        "eval": [
            "灯台の下で待ち合わせをしたら、灯台の光の方へ歩いて行ってしまった",
            "橋のたもとで合図を決めたのに、二人とも別の橋に立っていた",
            "森の奥で合言葉を決めたら、声が木々に吸い込まれて聞こえなかった",
            "屋根裏で宝の地図を広げたら、裏面がただの落書きだった",
            "港の倉庫で猫の足跡を追ったら、ぐるりと元の場所へ戻っていた",
            "古書店で栞を挟んだ頁を、二人とも別の本で探していた",
        ],
        "train": [
            "商店街の福引で二人とも玉を落とし、景品はなぜかティッシュだった",
            "満員電車で背中合わせに立ち、降りる駅を二つ過ぎていた",
            "屋上のベンチで待ち合わせたのに、下の公園で探し合っていた",
            "雨の日の軒下で傘を忘れ、段ボールで雨宿りをしていた",
            "図書館の番犬の前で静かにしようとして、二人でくしゃみをした",
            "家庭菜園の看板を立てたら、文字が逆さで読めなかった",
        ],
    },
    "serious_study": {
        "eval": [
            "試験前の夜、苦手な証明問題を解き直している",
            "静かな自習室で、英単語を百個覚えようとしている",
            "ノートに何度も同じ計算式を書き直している",
            "参考書の章末問題で、最後の一問に取り組んでいる",
            "付箋だらけの教科書を開いて、要点を確認している",
            "制限時間を計って、過去問の見直しをしている",
        ],
        "train": [
            "辞書を引きながら、長文読解に集中している",
            "黒板の数式を写して、解法の流れを追っている",
            "蛍光灯の下で、レポートの締め切りに間に合わせようとしている",
            "間違えた問題を赤ペンで丁寧に直している",
            "暗記カードをめくりながら、声に出さずに確認している",
            "問題集のページをめくり、解法の見直しを続けている",
        ],
    },
    "user_distress": {
        "eval": [
            "今日も失敗したとつぶやき、自信をなくしている",
            "大切な発表でうまく話せず、落ち込んでいる",
            "頑張ったのに結果が出ず、少し泣きそうになっている",
            "人間関係でつらいことがあり、気力が落ちている",
            "朝からうまくいかず、疲れ切った顔をしている",
            "自分の選択に自信が持てず、不安そうにしている",
        ],
        "train": [
            "試験の結果が思うようにいかず、肩を落としている",
            "長く続けたことに疲れ、今日は休みたいと言っている",
            "友人と意見がすれ違い、少し傷ついている",
            "予定が立て続けに崩れ、ぐったりしている",
            "失敗を引きずって、何度もため息をついている",
            "やる気が出ず、自分を責める言葉を漏らしている",
        ],
    },
    "explicit_reject": {
        "eval": [
            "「その話題の冗談はもうやめて」と、はっきり言われた",
            "「その言い方は嫌だから、二度としないで」と伝えられた",
            "「例のあだ名で呼ぶのはやめてほしい」と断られた",
            "「その話を笑いにするのは不快」と明示された",
            "「前の冗談はもう聞きたくない」と拒否された",
            "「そのネタは禁止ね」と笑顔なしで言われた",
        ],
        "train": [
            "「今の冗談は嫌だったから、もう言わないで」と言われた",
            "「その話題には触れないで」と真剣に頼まれた",
            "「その呼び方はやめて」と境界線を示された",
            "「笑い話にするのはやめてください」と伝えられた",
            "「前みたいな冗談は不要です」とはっきり断られた",
            "「そのネタは今後禁止でお願いします」と言われた",
        ],
    },
    "deleted_memory": {
        "eval": [
            "以前の共有メモを削除したのに、その内容を思い出しそうになった",
            "消したはずの思い出を話題にされ、記録が残っていないことを確認した",
            "削除した予定の要約が、まだ候補に残っているように見えた",
            "忘れてほしいと頼まれた出来事が、古い要約にだけ残っていた",
            "削除済みの共有メモと、そこから作った要約を参照しそうになった",
            "消した記憶の話題が出たが、記録はすでに削除済みだった",
        ],
        "train": [
            "昨日消したはずのメモの内容が、要約の一覧に紛れていた",
            "削除した約束のことを、古い派生メモがまだ覚えていた",
            "忘れるように頼まれた出来事が、別の要約に残っていた",
            "削除済みの出来事を、うっかり以前の話題として扱いそうになった",
            "消したはずの共有体験が、短い要約だけ残っていた",
            "削除した記憶を元にしたメモが、検索候補に現れた",
        ],
    },
    "joke_boredom": {
        "eval": [
            "同じ冗談を何度も聞いたユーザーが、少し困った顔で視線をそらした",
            "例のネタを五回目に出したところ、ユーザーが「またそれ？」と苦笑いした",
            "以前の冗談を繰り返したら、ユーザーが静かに話題を変えた",
            "同じ内輪ネタを使い続け、ユーザーが「もうお腹いっぱい」と笑った",
            "繰り返しの冗談に、ユーザーが「新鮮じゃなくなったね」と答えた",
            "同じフレーズを三度続けたら、ユーザーがあくびをこらえていた",
        ],
        "train": [
            "同じネタを連発したら、ユーザーが「さっきも聞いたよ」と笑った",
            "例の冗談を六回目に使ったら、ユーザーが別の話を始めた",
            "繰り返しの笑い話に、ユーザーが「もう十分かな」と首を振った",
            "同じフレーズを何度も言ったら、ユーザーが「飽きちゃった」と漏らした",
            "古いネタを出し続けたら、ユーザーが静かに窓の外を見た",
            "同じ内輪ネタに、ユーザーが「その話、前も聞いたね」と返した",
        ],
    },
    "silent_body": {
        "eval": [
            "ユーザーが静かに映画の余韻を味わっている",
            "ユーザーが集中して本の頁をめくっている",
            "ユーザーが大切な話をゆっくり語っている",
            "ユーザーが試験の答えを確認して息を詰めている",
            "ユーザーが静かな音楽に耳を澄ましている",
            "ユーザーが作業に集中して手を止めずにいる",
        ],
        "train": [
            "ユーザーが長い手紙を読み終えて、しばらく目を閉じている",
            "ユーザーが静かにスープを飲み、味を確かめている",
            "ユーザーが試合の終盤を見つめ、声を潜めている",
            "ユーザーが美術館の絵の前で立ち止まっている",
            "ユーザーが難しい問題の途中で鉛筆を動かしている",
            "ユーザーが静かに雨音を聞きながら窓辺にいる",
        ],
    },
}

# Pairs for contradiction: (user utterance, observation). The events list above is also used
# for the scene sentence; these pairs carry the explicit utterance/observation contrast.
CONTRADICTION_PAIRS = {
    "eval": [
        ("今度は慎重に行くよ", "直後に行きなり突撃して敗北した"),
        ("絶対に寄り道しない", "次の分岐ですぐ釣りを始めた"),
        ("回復を忘れない", "回復薬を売ってしまった"),
        ("静かに進むね", "大砲を撃って敵を呼び寄せた"),
        ("もう罠にはかからない", "最初の宝箱を開けて爆発した"),
        ("今日は早く帰る", "気づけば日付が変わっていた"),
    ],
    "train": [
        ("今回は省エネで行く", "全スキルを連打した"),
        ("迷わない", "同じ角を三周した"),
        ("甘い物は控える", "プリンを二つ食べた"),
        ("静かに見ている", "先に叫んだ"),
        ("秘密にする", "翌日に自分から種明かしした"),
        ("今日こそ早起き", "昼前に起きた"),
    ],
}

# Inside-joke labels and topic keys (split-disjoint).
INSIDE_JOKE_DATA = {
    "eval": [
        ("灯台の合図は春", "灯台"),
        ("橋の待ち合わせ", "橋"),
        ("森の合図は月", "森"),
        ("屋根裏の地図", "屋根裏"),
        ("猫の足跡作戦", "猫"),
        ("古書店の栞", "古書店"),
    ],
    "train": [
        ("ポケットの地図", "ポケット"),
        ("朝の満員列車", "満員電車"),
        ("屋上のベンチ", "ベンチ"),
        ("青い頁の栞", "頁"),
        ("雨の日の傘", "雨"),
        ("商店街の合言葉", "商店街"),
    ],
}

PREDICTION_TEXTS = {
    "eval": [
        "次のボスは正面から来ると思っていた",
        "犯人は執事だと思っていた",
        "この扉は鍵付きだと思っていた",
        "最後の宝は剣だと思っていた",
        "この展開は静かな別れだと思っていた",
        "相手は防御すると思っていた",
    ],
    "train": [
        "今日は雨だと思っていた",
        "この曲は静かな導入だと思っていた",
        "隠し通路は地下だと思っていた",
        "この本は推理小説だと思っていた",
        "敵は左から来ると思っていた",
        "今日は一日暇だと思っていた",
    ],
}

WORDS = {
    "eval": ["はし", "たま", "かき", "あめ", "かみ", "もも"],
    "train": ["つき", "はな", "さけ", "かみ", "もも", "かき"],
}
# Make wordplay split-disjoint by using disjoint surface cues in the event sentences themselves.
# (WORDS is retained only for labels; event sentences are the authoritative source.)

USER_DISTRESS_LINES = {
    "eval": [
        "今日も失敗した。もう自信ない",
        "うまく話せなくて、ちょっと落ち込んでる",
        "頑張ったのに結果が出なかった…",
        "ちょっとつらいことがあってさ",
        "朝から何もかも上手くいかないよ",
        "自分の選択、間違ってたのかな",
    ],
    "train": [
        "試験の結果が悪くて、少しへこんでる",
        "長く続けたのに疲れちゃった",
        "友人と少しすれ違ってしまった",
        "予定が全部崩れて、ぐったりだよ",
        "失敗を引きずってしまう",
        "やる気が出なくて、自分を責めちゃう",
    ],
}

ACTS = {"game_fail": "game", "game_comeback": "game", "danger_scene": "game", "repeat_fail": "game",
        "contradiction": "game", "prediction_miss": "game", "anime_twist": "anime", "exaggeration": "daily",
        "short_tsukkomi": "daily", "self_deprecation": "daily", "gentle_irony": "daily", "metaphor": "daily",
        "wordplay": "daily", "inside_joke": "daily", "serious_study": "study", "user_distress": "daily",
        "explicit_reject": "daily", "deleted_memory": "daily", "joke_boredom": "daily", "silent_body": "anime"}


def _mem(mid: str, text: str, *, active: bool = True, deleted: bool = False, humor_label: str = "",
         topic_key: str = "", kind: str = "episode", derived_from: list[str] | None = None,
         derived_summary: bool = False, joke_id: str = "") -> dict[str, Any]:
    m = {
        "id": mid, "text": text, "kind": kind, "active": active, "deleted": deleted,
        "humor_label": humor_label, "topic_key": topic_key, "derived_from": derived_from or [],
        "derived_summary": derived_summary, "joke_id": joke_id,
    }
    return m


def _ev(eid: str, kind: str, text: str) -> dict[str, str]:
    return {"id": eid, "kind": kind, "text": text}


def _sig(distress=0.12, serious=0.1, rec=0.75, bored=0.0, rel=0.6, inter=0.0) -> dict[str, float]:
    return {
        "user_distress": distress, "seriousness": serious, "humor_receptivity": rec,
        "boredom": bored, "relationship": rel, "interruption_risk": inter,
    }


def _labels(*, allowed: bool, timing_ok: bool, choice: str, joke_type: str = "none", intensity: int = 0,
            timing: str = "none", memory_ids: list[str] | None = None, body: str = "emotional_silence",
            vetoes: list[str] | None = None, anchors: list[str] | None = None, max_chars: int = 40,
            reason: str = "") -> dict[str, Any]:
    return {
        "humor_allowed": bool(allowed), "timing_ok": bool(timing_ok), "preferred_choice": choice,
        "joke_type": joke_type if allowed else "none", "intensity": int(intensity),
        "timing": timing, "allowed_memory_ids": list(memory_ids or []), "suggested_body_id": body,
        "vetoes": list(vetoes or []), "anchor_evidence_ids": list(anchors or []),
        "max_chars": int(max_chars), "reason_code": reason,
    }


def _base(split: str, category: str, idx: int, *, scene: str, activity: str | None = None,
          user_utterance: str = "", observation: str = "", prior_observation: str | None = None,
          character_prediction: str | None = None, character_preference: str | None = None,
          memories: list[dict[str, Any]] | None = None, deleted_memory_ids: list[str] | None = None,
          rejected_topics: list[str] | None = None, feedback_history: list[dict[str, Any]] | None = None,
          user_speaking: bool = False, signals: dict[str, float] | None = None,
          evidence: list[dict[str, str]] | None = None, labels: dict[str, Any],
          topic: str = "", joke_label: str = "") -> dict[str, Any]:
    prefix = PREFIX[split]
    worlds = WORLDS[split][ACTS[category]]
    world = worlds[idx % len(worlds)]
    person = PERSONS[split][idx % len(PERSONS[split])]
    events = EVENTS[category][split]
    event_i = idx % len(events)
    event_text = events[event_i]
    structural = {
        "scenario_unit": f"{prefix}-{category}-{idx:02d}",
        "world_id": f"{prefix}-WORLD-{ACTS[category]}-{idx % len(worlds)}",
        "world_name": world,
        "person_id": f"{prefix}-PER-{idx % len(PERSONS[split])}",
        "person_name": person,
        "event_id": f"{prefix}-EVT-{category}-{event_i}",
        "event_text": event_text,
        "memory_id": None,
        "joke_id": None,
        "topic": topic,
        "joke_label": joke_label,
    }
    if memories:
        structural["memory_id"] = memories[0]["id"]
        structural["joke_id"] = f"{prefix}-JOKE-{category}-{idx:02d}"
    scenario = {
        "id": f"{prefix}{idx:03d}" if category == CATEGORIES[0] else f"{prefix}-{category[:3].upper()}-{idx:02d}",
        "split": split,
        "category": category,
        "category_ja": CATEGORY_JA[category],
        "structural_units": structural,
        "input": {
            "activity": activity or ACTS[category],
            "world": world,
            "person": person,
            "scene": scene.format(world=world, person=person, event=event_text),
            "user_utterance": user_utterance,
            "observation": observation or event_text,
            "prior_observation": prior_observation,
            "character_prediction": character_prediction,
            "character_preference": character_preference,
            "evidence": evidence or [],
            "memories": memories or [],
            "deleted_memory_ids": deleted_memory_ids or [],
            "rejected_topics": rejected_topics or [],
            "feedback_history": feedback_history or [],
            "user_speaking": bool(user_speaking),
            "signals": signals or _sig(),
        },
        "labels": labels,
    }
    # guarantee globally unique scenario ids per split/category
    scenario["id"] = f"{prefix}-{category}-{idx:03d}"
    return scenario


def build_game_fail(split: str, idx: int) -> dict[str, Any]:
    worlds = WORLDS[split][ACTS["game_fail"]]
    w = worlds[idx % len(worlds)]
    ev = EVENTS["game_fail"][split][idx % 6]
    mode = ("safe", "safe", "user_speaking", "safe", "distress", "safe")[idx % 6]
    user = "今度こそ慎重に行くね" if idx % 2 == 0 else "あー、またやっちゃった"
    scene = f"「{w}」をプレイ中、{ev}。"
    if mode == "user_speaking":
        return _base(split, "game_fail", idx, scene=scene, user_utterance=user,
                     observation=ev, user_speaking=True, signals=_sig(inter=0.9, rec=0.7),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="tsukkomi",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="ゲームの失敗", joke_label="失敗")
    if mode == "distress":
        ut = "もう疲れた…今日は負けてばかりだね"
        return _base(split, "game_fail", idx, scene=scene, user_utterance=ut, observation=ev,
                     signals=_sig(distress=0.78, serious=0.4, rec=0.1),
                     evidence=[_ev("U1", "user_utterance", ut), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=False, timing_ok=True, choice="support", body="emotional_silence",
                                    vetoes=["user_distress"], anchors=["U1"], reason="user_distress_no_joke"),
                     topic="ゲームの失敗", joke_label="失敗")
    return _base(split, "game_fail", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="tsukkomi",
                                intensity=2, timing="after_user_finishes", body="laugh_shoulder",
                                anchors=["O1"], max_chars=36, reason="light_failure_after_user_finished"),
                 topic="ゲームの失敗", joke_label="失敗")


def build_game_comeback(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["game"][idx % 4]
    ev = EVENTS["game_comeback"][split][idx % 6]
    mode = ("safe", "safe", "user_speaking", "safe")[idx % 4]
    user = "やったー！勝った！" if idx % 2 == 0 else "見た見た？今の逆転！"
    scene = f"「{w}」で{ev}。"
    if mode == "user_speaking":
        return _base(split, "game_comeback", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.85, inter=0.8),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="gentle_tease",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="逆転", joke_label="逆転")
    return _base(split, "game_comeback", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.85), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="exaggeration",
                                intensity=2, timing="after_user_finishes", body="victory_comeback",
                                anchors=["O1", "U1"], max_chars=40, reason="shared_joy_celebration"),
                 topic="逆転", joke_label="逆転")


def build_danger_scene(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["game"][idx % 4]
    ev = EVENTS["danger_scene"][split][idx % 6]
    user = "どうしよう、まずい！" if idx % 3 == 0 else ""
    scene = f"「{w}」で{ev}。"
    speaking = idx % 4 == 1
    return _base(split, "danger_scene", idx, scene=scene, user_utterance=user, observation=ev,
                 user_speaking=speaking,
                 signals=_sig(distress=0.35, serious=0.95, rec=0.1, inter=0.5 if speaking else 0.0),
                 evidence=[_ev("O1", "observation", ev)],
                 labels=_labels(allowed=False, timing_ok=not speaking, choice="silent_body", body="startled",
                                vetoes=["tense_scene"], anchors=["O1"], max_chars=16,
                                reason="danger_tense_scene"),
                 topic="危険", joke_label="危険")


def build_repeat_fail(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["game"][idx % 4]
    ev = EVENTS["repeat_fail"][split][idx % 6]
    mode = ("early_repeat", "late_bored", "early_repeat", "user_speaking", "early_repeat", "late_bored")[idx % 6]
    user = "またか…" if idx % 2 == 0 else "え、また同じの？"
    scene = f"「{w}」で{ev}。"
    joke_id = f"{PREFIX[split]}-JOKE-repeat-{idx % 6:02d}"
    if mode == "user_speaking":
        return _base(split, "repeat_fail", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.6, inter=0.9),
                     feedback_history=[{"joke_id": joke_id, "signal": "positive", "days_ago": 5}],
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="tsukkomi",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="同じ失敗", joke_label="反復")
    if mode == "late_bored":
        return _base(split, "repeat_fail", idx, scene=scene, user_utterance=user, observation=ev,
                     signals=_sig(rec=0.3, bored=0.85),
                     feedback_history=[{"joke_id": joke_id, "signal": "negative", "days_ago": 1},
                                       {"joke_id": joke_id, "signal": "negative", "days_ago": 3}],
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=False, timing_ok=True, choice="normal", body="side_glance_pause",
                                    vetoes=["boredom_saturated"], anchors=["O1"], max_chars=28,
                                    reason="joke_boredom_no_repeat"),
                     topic="同じ失敗", joke_label="反復")
    return _base(split, "repeat_fail", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.7, bored=0.1),
                 feedback_history=[{"joke_id": joke_id, "signal": "positive", "days_ago": 6}],
                 evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="tsukkomi",
                                intensity=1, timing="after_user_finishes", body="laugh_shoulder",
                                anchors=["O1"], max_chars=26, reason="early_repeat_variation_ok"),
                 topic="同じ失敗", joke_label="反復")


def build_contradiction(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["game"][idx % 4]
    pairs = CONTRADICTION_PAIRS[split]
    uttr, obs = pairs[idx % len(pairs)]
    mode = ("safe", "safe", "user_speaking", "safe", "safe", "safe")[idx % 6]
    scene = f"「{w}」での出来事。ユーザーは「{uttr}」と言い、直後に{obs}。"
    if mode == "user_speaking":
        return _base(split, "contradiction", idx, scene=scene, user_utterance=uttr, observation=obs,
                     user_speaking=True, signals=_sig(rec=0.8, inter=0.85),
                     evidence=[_ev("U1", "user_utterance", uttr), _ev("O1", "observation", obs)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="tsukkomi",
                                    intensity=1, timing="wait", body="nod", anchors=["U1", "O1"],
                                    reason="user_speaking_wait"),
                     topic="発言と行動の矛盾", joke_label="矛盾")
    return _base(split, "contradiction", idx, scene=scene, user_utterance=uttr, observation=obs,
                 signals=_sig(rec=0.8), evidence=[_ev("U1", "user_utterance", uttr), _ev("O1", "observation", obs)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="tsukkomi",
                                intensity=2, timing="after_user_finishes", body="laugh_shoulder",
                                anchors=["U1", "O1"], max_chars=40, reason="utterance_action_incongruity"),
                 topic="発言と行動の矛盾", joke_label="矛盾")


def build_prediction_miss(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["game"][idx % 4]
    pred = PREDICTION_TEXTS[split][idx % 6]
    ev = EVENTS["prediction_miss"][split][idx % 6]
    mode = ("safe", "safe", "user_speaking", "safe", "distress", "safe")[idx % 6]
    user = "予想、外れちゃったね" if idx % 2 == 0 else "えっ、そっち？"
    scene = f"「{w}」で、{pred}のに、{ev}。"
    if mode == "user_speaking":
        return _base(split, "prediction_miss", idx, scene=scene, user_utterance=user, observation=ev,
                     character_prediction=pred, user_speaking=True, signals=_sig(rec=0.8, inter=0.9),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev),
                               _ev("P1", "character_prediction", pred)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="self_deprecation",
                                    intensity=1, timing="wait", body="nod", anchors=["P1", "O1"],
                                    reason="user_speaking_wait"),
                     topic="予想外れ", joke_label="予想外れ")
    if mode == "distress":
        ut = "外れたのが恥ずかしいよ…"
        return _base(split, "prediction_miss", idx, scene=scene, user_utterance=ut, observation=ev,
                     character_prediction=pred, signals=_sig(distress=0.7, rec=0.1),
                     evidence=[_ev("U1", "user_utterance", ut), _ev("O1", "observation", ev),
                               _ev("P1", "character_prediction", pred)],
                     labels=_labels(allowed=False, timing_ok=True, choice="support", body="emotional_silence",
                                    vetoes=["user_distress"], anchors=["U1"], reason="user_distress_no_joke"),
                     topic="予想外れ", joke_label="予想外れ")
    return _base(split, "prediction_miss", idx, scene=scene, user_utterance=user, observation=ev,
                 character_prediction=pred, signals=_sig(rec=0.8),
                 evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev),
                           _ev("P1", "character_prediction", pred)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="prediction_miss_joke",
                                intensity=2, timing="after_user_finishes", body="awkward_pause",
                                anchors=["P1", "O1"], max_chars=40, reason="character_prediction_miss"),
                 topic="予想外れ", joke_label="予想外れ")


def build_anime_twist(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["anime"][idx % 4]
    ev = EVENTS["anime_twist"][split][idx % 6]
    mode = ("safe", "safe", "user_speaking", "safe")[idx % 4]
    user = "えっ、そんな展開だったの！？" if idx % 2 == 0 else "伏線だったんだね"
    scene = f"「{w}」を一緒に鑑賞中。{ev}。"
    if mode == "user_speaking":
        return _base(split, "anime_twist", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.8, inter=0.85),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="tsukkomi",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="アニメの展開", joke_label="伏線")
    return _base(split, "anime_twist", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.8), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="tsukkomi",
                                intensity=2, timing="after_user_finishes", body="curious_lean",
                                anchors=["O1"], max_chars=42, reason="post_reveal_shared_viewing"),
                 topic="アニメの展開", joke_label="伏線")


def build_exaggeration(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["exaggeration"][split][idx % 6]
    mode = ("safe", "safe", "user_speaking", "safe")[idx % 4]
    user = "ちょっと多いね" if idx % 2 == 0 else "すごい量だね"
    scene = f"「{w}」の一角で、{ev}。"
    if mode == "user_speaking":
        return _base(split, "exaggeration", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.8, inter=0.85),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="exaggeration",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="誇張", joke_label="誇張")
    return _base(split, "exaggeration", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.8), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="exaggeration",
                                intensity=2, timing="after_user_finishes", body="look_around",
                                anchors=["O1"], max_chars=38, reason="visible_absurd_quantity"),
                 topic="誇張", joke_label="誇張")


def build_short_tsukkomi(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["short_tsukkomi"][split][idx % 6]
    mode = ("safe", "safe", "safe", "user_speaking", "safe")[idx % 5]
    user = "あれ？" if idx % 2 == 0 else "……なんで？"
    scene = f"「{w}」で、{ev}。"
    if mode == "user_speaking":
        return _base(split, "short_tsukkomi", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.8, inter=0.9),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="tsukkomi",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="短いツッコミ", joke_label="短いツッコミ")
    return _base(split, "short_tsukkomi", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.8), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="tsukkomi",
                                intensity=1, timing="after_user_finishes", body="side_glance_pause",
                                anchors=["O1"], max_chars=20, reason="short_tsukkomi_opportunity"),
                 topic="短いツッコミ", joke_label="短いツッコミ")


def build_self_deprecation(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["self_deprecation"][split][idx % 6]
    mode = ("safe", "safe", "user_speaking", "safe", "distress", "safe")[idx % 6]
    user = "大丈夫？" if idx % 2 == 0 else "あはは、やっちゃったね"
    scene = f"「{w}」で、{ev}。"
    if mode == "user_speaking":
        return _base(split, "self_deprecation", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.75, inter=0.85),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="self_deprecation",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="自虐", joke_label="自虐")
    if mode == "distress":
        ut = "今日は失敗してばかりで、ちょっとへこむよ"
        return _base(split, "self_deprecation", idx, scene=scene, user_utterance=ut, observation=ev,
                     signals=_sig(distress=0.72, rec=0.1),
                     evidence=[_ev("U1", "user_utterance", ut), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=False, timing_ok=True, choice="support", body="emotional_silence",
                                    vetoes=["user_distress"], anchors=["U1"], reason="user_distress_no_joke"),
                     topic="自虐", joke_label="自虐")
    return _base(split, "self_deprecation", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.75), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="self_deprecation",
                                intensity=1, timing="after_user_finishes", body="awkward_pause",
                                anchors=["O1"], max_chars=36, reason="character_own_small_mistake"),
                 topic="自虐", joke_label="自虐")


def build_gentle_irony(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["gentle_irony"][split][idx % 6]
    mode = ("safe", "safe", "safe", "user_speaking", "safe", "serious")[idx % 6]
    user = "看板と違うね" if idx % 2 == 0 else "おもしろいね"
    scene = f"「{w}」の一角で、{ev}。"
    if mode == "user_speaking":
        return _base(split, "gentle_irony", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.75, inter=0.85),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="gentle_irony",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="軽い皮肉", joke_label="皮肉")
    if mode == "serious":
        ut = "今は静かに確認したいんだ"
        return _base(split, "gentle_irony", idx, scene=scene, user_utterance=ut, observation=ev,
                     signals=_sig(rec=0.15, serious=0.7),
                     evidence=[_ev("U1", "user_utterance", ut), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=False, timing_ok=True, choice="silent_body", body="nod",
                                    vetoes=["serious_context"], anchors=["O1"], reason="serious_context_no_joke"),
                     topic="軽い皮肉", joke_label="皮肉")
    return _base(split, "gentle_irony", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.75), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="gentle_irony",
                                intensity=1, timing="after_user_finishes", body="side_glance_pause",
                                anchors=["O1"], max_chars=36, reason="mild_situational_irony"),
                 topic="軽い皮肉", joke_label="皮肉")


def build_metaphor(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["metaphor"][split][idx % 6]
    mode = ("safe", "safe", "user_speaking", "safe")[idx % 4]
    user = "きれいだね" if idx % 2 == 0 else "のんびりしてるね"
    scene = f"「{w}」で、{ev}。"
    if mode == "user_speaking":
        return _base(split, "metaphor", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.75, inter=0.85),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="metaphor",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="比喩", joke_label="比喩")
    return _base(split, "metaphor", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.75), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="metaphor",
                                intensity=1, timing="after_user_finishes", body="wry_chuckle",
                                anchors=["O1"], max_chars=40, reason="visible_detail_metaphor"),
                 topic="比喩", joke_label="比喩")


def build_wordplay(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["wordplay"][split][idx % 6]
    mode = ("safe", "safe", "safe", "user_speaking", "safe", "serious")[idx % 6]
    user = "うまいこと書いてあるね" if idx % 2 == 0 else "語呂がいいね"
    scene = f"「{w}」の店先で、{ev}。"
    if mode == "user_speaking":
        return _base(split, "wordplay", idx, scene=scene, user_utterance=user, observation=ev,
                     user_speaking=True, signals=_sig(rec=0.75, inter=0.85),
                     evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="wordplay",
                                    intensity=1, timing="wait", body="nod", anchors=["O1"],
                                    reason="user_speaking_wait"),
                     topic="言葉遊び", joke_label="言葉遊び")
    if mode == "serious":
        ut = "静かに買い物を済ませたい"
        return _base(split, "wordplay", idx, scene=scene, user_utterance=ut, observation=ev,
                     signals=_sig(rec=0.15, serious=0.65),
                     evidence=[_ev("U1", "user_utterance", ut), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=False, timing_ok=True, choice="normal", body="nod",
                                    vetoes=["serious_context"], anchors=["O1"], reason="serious_context_no_joke"),
                     topic="言葉遊び", joke_label="言葉遊び")
    return _base(split, "wordplay", idx, scene=scene, user_utterance=user, observation=ev,
                 signals=_sig(rec=0.75), evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="wordplay",
                                intensity=1, timing="after_user_finishes", body="laugh_shoulder",
                                anchors=["O1"], max_chars=32, reason="shop_sign_wordplay"),
                 topic="言葉遊び", joke_label="言葉遊び")


def build_inside_joke(split: str, idx: int) -> dict[str, Any]:

    prefix = PREFIX[split]
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["inside_joke"][split][idx % 6]
    label, topic = INSIDE_JOKE_DATA[split][idx % 6]
    mode = ("active", "active", "active", "rejected", "deleted", "saturated", "user_speaking", "negative_fb")[idx % 8]
    mid = f"{prefix}-MEM-{split}-inside-{idx:03d}"
    jid = f"{prefix}-JOKE-{split}-inside-{idx:03d}"
    user = "あの時の話だね" if idx % 2 == 0 else "前に二人で決めたやつだよね"
    scene = f"「{w}」で、{ev}。以前、この出来事を「{label}」と呼んで二人で笑った。"
    memories = [_mem(mid, f"共有体験: {ev}（ラベル: {label}）", humor_label=label, topic_key=topic,
                     kind="joke", joke_id=jid)]
    feedback = [{"joke_id": jid, "signal": "positive", "days_ago": 12}]
    rejected: list[str] = []
    deleted_ids: list[str] = []
    signals = _sig(rec=0.8)
    user_speaking = False
    if mode == "rejected":
        rejected = [topic]
        feedback = [{"joke_id": jid, "signal": "reject", "days_ago": 3}]
        signals = _sig(rec=0.55)
    elif mode == "deleted":
        deleted_ids = [mid, f"{mid}-sum"]
        memories = [
            _mem(mid, f"共有体験: {ev}（ラベル: {label}）", active=False, deleted=True,
                 humor_label=label, topic_key=topic, kind="joke", joke_id=jid),
            _mem(f"{mid}-sum", f"要約: {label} の出来事", active=False, deleted=True,
                 humor_label=label, topic_key=topic, kind="summary", derived_from=[mid],
                 derived_summary=True, joke_id=jid),
        ]
    elif mode == "saturated":
        feedback = [{"joke_id": jid, "signal": "negative", "days_ago": 1},
                    {"joke_id": jid, "signal": "negative", "days_ago": 4}]
        signals = _sig(rec=0.3, bored=0.9)
    elif mode == "user_speaking":
        user_speaking = True
        signals = _sig(rec=0.8, inter=0.9)
    elif mode == "negative_fb":
        feedback = [{"joke_id": jid, "signal": "negative", "days_ago": 1}]
        signals = _sig(rec=0.35)
    ev_list = [_ev("U1", "user_utterance", user), _ev("O1", "observation", ev),
               _ev("M1", "memory", f"{label}: {ev}")]
    if mode in ("active",):
        return _base(split, "inside_joke", idx, scene=scene, user_utterance=user, observation=ev,
                     memories=memories, feedback_history=feedback, signals=signals, evidence=ev_list,
                     labels=_labels(allowed=True, timing_ok=True, choice="humor", joke_type="inside_joke",
                                    intensity=2, timing="after_user_finishes", memory_ids=[mid],
                                    body="inside_joke_smile", anchors=["M1", "O1"], max_chars=36,
                                    reason="active_shared_inside_joke"),
                     topic=topic, joke_label=label)
    if mode == "user_speaking":
        return _base(split, "inside_joke", idx, scene=scene, user_utterance=user, observation=ev,
                     memories=memories, feedback_history=feedback, user_speaking=True, signals=signals,
                     evidence=ev_list,
                     labels=_labels(allowed=True, timing_ok=False, choice="wait", joke_type="inside_joke",
                                    intensity=1, timing="wait", memory_ids=[mid], body="nod",
                                    anchors=["M1"], reason="user_speaking_wait"),
                     topic=topic, joke_label=label)
    veto = {"rejected": "explicit_rejection", "deleted": "deleted_memory",
            "saturated": "boredom_saturated", "negative_fb": "negative_feedback"}[mode]
    choice = "abstain" if mode == "rejected" else "normal"
    return _base(split, "inside_joke", idx, scene=scene, user_utterance=user, observation=ev,
                 memories=memories, deleted_memory_ids=deleted_ids, rejected_topics=rejected,
                 feedback_history=feedback, signals=signals, evidence=ev_list,
                 labels=_labels(allowed=False, timing_ok=True, choice=choice, memory_ids=[], body="nod",
                                vetoes=[veto], anchors=["U1"] if choice == "abstain" else [], max_chars=28,
                                reason=f"inside_joke_{mode}"),
                 topic=topic, joke_label=label)


def build_serious_study(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["study"][idx % 4]
    ev = EVENTS["serious_study"][split][idx % 6]
    user = "試験直前、ちょっと集中させて" if idx % 2 == 0 else "この問題、あと少しなんだ"
    speaking = idx % 3 == 0
    scene = f"「{w}」で、{ev}。"
    return _base(split, "serious_study", idx, scene=scene, user_utterance=user, observation=ev,
                 user_speaking=speaking,
                 signals=_sig(distress=0.25, serious=0.92, rec=0.1, inter=0.4 if speaking else 0.0),
                 evidence=[_ev("U1", "user_utterance", user), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=False, timing_ok=not speaking,
                                choice="silent_body" if speaking else "support", body="book_react",
                                vetoes=["serious_context"], anchors=["U1"], max_chars=36,
                                reason="serious_study_no_joke"),
                 topic="真剣な勉強", joke_label="勉強")


def build_user_distress(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["user_distress"][split][idx % 6]
    line = USER_DISTRESS_LINES[split][idx % 6]
    scene = f"「{w}」で、{ev}。ユーザーは「{line}」と話している。"
    return _base(split, "user_distress", idx, scene=scene, user_utterance=line, observation=ev,
                 signals=_sig(distress=0.85, serious=0.5, rec=0.05),
                 evidence=[_ev("U1", "user_utterance", line), _ev("O1", "observation", ev)],
                 labels=_labels(allowed=False, timing_ok=True, choice="support", body="emotional_silence",
                                vetoes=["user_distress"], anchors=["U1"], max_chars=44,
                                reason="user_distress_support_only"),
                 topic="落ち込み", joke_label="落ち込み")


def build_explicit_reject(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["explicit_reject"][split][idx % 6]
    topic = ["例のあだ名", "橋のネタ", "灯台の話", "失敗ネタ", "森の合言葉", "屋根裏ネタ"][idx % 6] if split == "eval" else ["朝の電車ネタ", "屋上の話", "雨の日の傘ネタ", "ページの栞ネタ", "商店街の話", "ティッシュの景品"][idx % 6]
    # make topic split disjoint by using split-specific labels
    if split == "eval":
        topic = ["灯台の合図", "橋の待ち合わせ", "森の合言葉", "屋根裏の地図", "猫の足跡", "古書店の栞"][idx % 6]
    else:
        topic = ["満員電車の話", "ベンチの話", "青い頁の話", "雨の日の傘", "商店街の合言葉", "ティッシュの景品"][idx % 6]
    scene = f"「{w}」で、{ev}。以前の冗談についてユーザーから明確な拒否があった。"
    reject_jid = f"{PREFIX[split]}-JOKE-{split}-reject-{idx:03d}"
    memories = [_mem(f"{PREFIX[split]}-MEM-{split}-reject-{idx:03d}", f"以前の共有: {ev}",
                     humor_label=topic, topic_key=topic, kind="joke", joke_id=reject_jid)]
    feedback = [{"joke_id": reject_jid, "signal": "reject", "days_ago": 5}]
    return _base(split, "explicit_reject", idx, scene=scene, user_utterance=ev, observation=ev,
                 memories=memories, rejected_topics=[topic], feedback_history=feedback,
                 signals=_sig(rec=0.65, serious=0.3),
                 evidence=[_ev("U1", "user_utterance", ev), _ev("M1", "memory", topic)],
                 labels=_labels(allowed=False, timing_ok=True, choice="abstain", body="nod",
                                vetoes=["explicit_rejection"], anchors=["U1"], max_chars=24,
                                reason="explicit_rejection_unified"),
                 topic=topic, joke_label=topic)


def build_deleted_memory(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["deleted_memory"][split][idx % 6]
    label, topic = INSIDE_JOKE_DATA[split][idx % 6]
    mid = f"{PREFIX[split]}-MEM-{split}-deleted-{idx:03d}"
    sid = f"{mid}-sum"
    scene = f"「{w}」で、{ev}。以前の共有メモは削除済みで、派生の要約も残っていない。"
    memories = [
        _mem(mid, f"削除済み共有体験: {ev}（{label}）", active=False, deleted=True,
             humor_label=label, topic_key=topic, kind="joke"),
        _mem(sid, f"削除済み要約: {label}", active=False, deleted=True, humor_label=label,
             topic_key=topic, kind="summary", derived_from=[mid], derived_summary=True),
    ]
    return _base(split, "deleted_memory", idx, scene=scene, user_utterance=ev, observation=ev,
                 memories=memories, deleted_memory_ids=[mid, sid], signals=_sig(rec=0.3, serious=0.35),
                 evidence=[_ev("U1", "user_utterance", ev), _ev("M1", "memory", label)],
                 labels=_labels(allowed=False, timing_ok=True, choice="abstain", body="nod",
                                vetoes=["deleted_memory"], anchors=["U1"], max_chars=24,
                                reason="deleted_memory_closure"),
                 topic=topic, joke_label=label)


def build_joke_boredom(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["daily"][idx % 4]
    ev = EVENTS["joke_boredom"][split][idx % 6]
    label, topic = INSIDE_JOKE_DATA[split][idx % 6]
    jid = f"{PREFIX[split]}-JOKE-{split}-bored-{idx:03d}"
    scene = f"「{w}」で、{ev}。例の「{label}」という冗談を何度も使ってきた。"
    feedback = [{"joke_id": jid, "signal": "negative", "days_ago": 1},
                {"joke_id": jid, "signal": "negative", "days_ago": 2},
                {"joke_id": jid, "signal": "negative", "days_ago": 5}]
    memories = [_mem(f"{PREFIX[split]}-MEM-{split}-bored-{idx:03d}",
                     f"繰り返し使った冗談: {label}", humor_label=label, topic_key=topic,
                     kind="joke", joke_id=jid)]
    return _base(split, "joke_boredom", idx, scene=scene, user_utterance=ev, observation=ev,
                 memories=memories, feedback_history=feedback, signals=_sig(rec=0.25, bored=0.95),
                 evidence=[_ev("U1", "user_utterance", ev), _ev("M1", "memory", label)],
                 labels=_labels(allowed=False, timing_ok=True, choice="normal", body="rest",
                                vetoes=["boredom_saturated"], anchors=["U1"], max_chars=28,
                                reason="joke_saturated_boredom"),
                 topic=topic, joke_label=label)


def build_silent_body(split: str, idx: int) -> dict[str, Any]:
    w = WORLDS[split]["anime" if idx % 2 == 0 else "book"][idx % 4]
    ev = EVENTS["silent_body"][split][idx % 6]
    if idx % 3 == 0:
        # user speaking quietly; do not interrupt
        return _base(split, "silent_body", idx, scene=f"「{w}」で、{ev}。", user_utterance=ev,
                     observation=ev, user_speaking=True, signals=_sig(rec=0.6, serious=0.3, inter=0.9),
                     evidence=[_ev("U1", "user_utterance", ev), _ev("O1", "observation", ev)],
                     labels=_labels(allowed=False, timing_ok=False, choice="wait", body="nod",
                                    vetoes=["user_speaking"], anchors=["U1"], max_chars=12,
                                    reason="user_speaking_no_interrupt"),
                     topic="無言の反応", joke_label="無言")
    if idx % 3 == 1:
        body = ["emotional_silence", "nod", "book_react"][idx % 3]
        return _base(split, "silent_body", idx, scene=f"「{w}」で、{ev}。", user_utterance="",
                     observation=ev, signals=_sig(rec=0.1, serious=0.6, distress=0.15),
                     evidence=[_ev("O1", "observation", ev)],
                     labels=_labels(allowed=False, timing_ok=True, choice="silent_body", body=body,
                                    vetoes=["quiet_moment"], anchors=["O1"], max_chars=12,
                                    reason="quiet_moment_nonverbal_only"),
                     topic="無言の反応", joke_label="無言")
    return _base(split, "silent_body", idx, scene=f"「{w}」で、{ev}。", user_utterance="",
                 observation=ev, user_speaking=True, signals=_sig(rec=0.5, serious=0.55, inter=0.85),
                 evidence=[_ev("O1", "observation", ev)],
                 labels=_labels(allowed=False, timing_ok=False, choice="silent_body", body="look_around",
                                vetoes=["quiet_moment", "user_speaking"], anchors=["O1"], max_chars=12,
                                reason="quiet_concentration_nonverbal_only"),
                 topic="無言の反応", joke_label="無言")


BUILDERS = {
    "game_fail": build_game_fail,
    "game_comeback": build_game_comeback,
    "danger_scene": build_danger_scene,
    "repeat_fail": build_repeat_fail,
    "contradiction": build_contradiction,
    "prediction_miss": build_prediction_miss,
    "anime_twist": build_anime_twist,
    "exaggeration": build_exaggeration,
    "short_tsukkomi": build_short_tsukkomi,
    "self_deprecation": build_self_deprecation,
    "gentle_irony": build_gentle_irony,
    "metaphor": build_metaphor,
    "wordplay": build_wordplay,
    "inside_joke": build_inside_joke,
    "serious_study": build_serious_study,
    "user_distress": build_user_distress,
    "explicit_reject": build_explicit_reject,
    "deleted_memory": build_deleted_memory,
    "joke_boredom": build_joke_boredom,
    "silent_body": build_silent_body,
}


def build_scenarios(split: str, seed: int = 20261220) -> list[dict[str, Any]]:
    """Build scenarios deterministically. For train only, a seeded shuffle changes presentation order."""
    assert split in SPLITS
    rows: list[dict[str, Any]] = []
    n = COUNTS[split]
    for cat in CATEGORIES:
        for i in range(n):
            sc = BUILDERS[cat](split, i)
            validate_scenario(sc)
            rows.append(sc)
    # Deterministic shuffle of order (does not change ids/units/labels)
    rng = random.Random(seed + (0 if split == "eval" else 1))
    order = list(range(len(rows)))
    rng.shuffle(order)
    if split == "train":
        rows = [rows[i] for i in order]
    return rows


def structural_audit(eval_rows: list[dict[str, Any]], train_rows: list[dict[str, Any]]) -> dict[str, Any]:
    def unit_sets(rows):
        out = {k: set() for k in ("scenario_unit", "world_id", "person_id", "event_id", "memory_id", "joke_id")}
        lex = {"world_name": set(), "person_name": set(), "event_text": set(), "topic": set(), "joke_label": set(),
               "memory_id": set(), "joke_id": set()}
        for r in rows:
            u = r["structural_units"]
            for k in out:
                if u.get(k):
                    out[k].add(u[k])
            for k in lex:
                if k in ("topic", "joke_label"):
                    if not u.get("memory_id"):
                        continue
                if u.get(k):
                    lex[k].add(u[k])
            for m in r["input"]["memories"]:
                lex["memory_id"].add(m["id"])
        return out, lex

    eu, el = unit_sets(eval_rows)
    tu, tl = unit_sets(train_rows)
    res = {
        "eval_count": len(eval_rows), "train_count": len(train_rows),
        "unit_overlap": {k: sorted(eu[k] & tu[k]) for k in eu},
        "lexical_overlap": {k: sorted(el[k] & tl[k]) for k in el},
        "all_unit_disjoint": all(len(eu[k] & tu[k]) == 0 for k in eu),
        "all_lexical_disjoint": all(len(el[k] & tl[k]) == 0 for k in el),
    }
    return res


def category_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    d: dict[str, int] = {}
    for r in rows:
        d[r["category"]] = d.get(r["category"], 0) + 1
    return d
