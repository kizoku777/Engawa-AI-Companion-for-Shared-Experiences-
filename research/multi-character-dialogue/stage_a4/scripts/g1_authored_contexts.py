#!/usr/bin/env python3
"""Explicitly authored, non-cycling held-out contexts for G1 evaluation.

G1-EVAL-FIX-002 replaces the recycled `a3_contexts.make_contexts(offset=400)`
grid (lcm persona/scene cycling) with the 16 hand-authored scenario rows below.
Every row owns explicit personas, a scene, two shared memories, relationship
state, and three screen events. No value is obtained by modulo indexing over
legacy persona/scene/relationship lists.
"""
from __future__ import annotations

import copy
import hashlib
from typing import Any

# Explicit 16-row held-out matrix. Each entry is intentionally written out in full
# so pairwise distinctness and provenance are auditable by reading the table.
G1_SCENARIO_TABLE: list[dict[str, Any]] = [
    {
        "context_id": "g1_c001",
        "scenario": "aquarium_penguin",
        "genre": "outing",
        "persona_a": "好奇心旺盛な大学生。館内の展示を端から端まで見たがる。",
        "persona_b": "落ち着いた水族館スタッフ。説明を挟みながらも冗談が好き。",
        "relationship_stage": "顔見知り",
        "relationship_init": {
            "u_a": {"trust": 0.58, "closeness": 0.49, "preference": 0.61, "inside_jokes": []},
            "u_b": {"trust": 0.54, "closeness": 0.47, "preference": 0.56, "inside_jokes": []},
            "a_b": {"trust": 0.66, "closeness": 0.59, "preference": 0.63, "inside_jokes": ["「ペンギンは常にスーツ姿」という内輪ネタ"]},
        },
        "scene": {
            "world": "水族館のペンギンコーナーで、係員が餌やりの準備をしている。",
            "event": "PENGUIN_FEEDING",
            "event_desc": "ペンギンの一羽が餌のバケツをじっと見つめている。",
            "description": "ペンギンの一羽が餌のバケツをじっと見つめている。",
            "hp": 100, "score": 20, "tension": 3, "valence": 0.4, "topic": "aquarium_penguin", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m001_a", "kind": "shared_event", "text": "前回の来館ではペンギンの赤ちゃんの名前を当てられなかった", "day": 4, "tags": ["memory"]},
            {"id": "g1m001_b", "kind": "inside_joke", "text": "ペンギンの歩き方を真似すると必ず笑われるという内輪ネタ", "day": 9, "tags": ["joke"]},
        ],
        "events": [
            {"event": "PENGUIN_FEEDING", "description": "ペンギンの一羽が餌のバケツをじっと見つめている。", "hp": 100, "score": 20, "tension": 3, "valence": 0.4},
            {"event": "PENGUIN_FEEDING_2", "description": "一羽がよちよちと係員の足元へ近づいた。", "hp": 96, "score": 80, "tension": 4, "valence": 0.5},
            {"event": "PENGUIN_FEEDING_3", "description": "別の一羽が水面へ滑り込んで素早く泳ぎ出した。", "hp": 92, "score": 160, "tension": 5, "valence": 0.6},
        ],
    },
    {
        "context_id": "g1_c002",
        "scenario": "library_folklore",
        "genre": "casual",
        "persona_a": "古文書を読み解くのが趣味の大学院生。静かな場所でもつい小声で解説を始める。",
        "persona_b": "地元の図書館司書。本の場所なら何でも覚えているが方向音痴。",
        "relationship_stage": "初対面",
        "relationship_init": {
            "u_a": {"trust": 0.47, "closeness": 0.42, "preference": 0.52, "inside_jokes": []},
            "u_b": {"trust": 0.45, "closeness": 0.41, "preference": 0.48, "inside_jokes": []},
            "a_b": {"trust": 0.51, "closeness": 0.44, "preference": 0.53, "inside_jokes": ["「虫食いも味わい」という内輪ネタ"]},
        },
        "scene": {
            "world": "市立図書館の郷土資料室で、古い祭りの記録を探している。",
            "event": "FOLKLORE_BOOK_FOUND",
            "event_desc": "書架の奥で、表紙の剥がれた郷土資料が見つかった。",
            "description": "書架の奥で、表紙の剥がれた郷土資料が見つかった。",
            "hp": 100, "score": 10, "tension": 2, "valence": 0.3, "topic": "library_folklore", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m002_a", "kind": "shared_event", "text": "司書が初めて案内した棚を一本道と間違えたこと", "day": 2, "tags": ["memory"]},
            {"id": "g1m002_b", "kind": "inside_joke", "text": "古文書の虫食いを「芸術的な模様」と言い張った内輪ネタ", "day": 6, "tags": ["joke"]},
        ],
        "events": [
            {"event": "FOLKLORE_BOOK_FOUND", "description": "書架の奥で、表紙の剥がれた郷土資料が見つかった。", "hp": 100, "score": 10, "tension": 2, "valence": 0.3},
            {"event": "FOLKLORE_BOOK_FOUND_2", "description": "ページをめくると、見慣れない地図が挟まっていた。", "hp": 98, "score": 70, "tension": 4, "valence": 0.4},
            {"event": "FOLKLORE_BOOK_FOUND_3", "description": "地図の余白に小さな手書きの歌が残っていた。", "hp": 95, "score": 130, "tension": 6, "valence": 0.5},
        ],
    },
    {
        "context_id": "g1_c003",
        "scenario": "train_window",
        "genre": "outing",
        "persona_a": "旅先の写真を撮るのが好きな会社員。窓の外の風景にすぐ反応する。",
        "persona_b": "鉄道旅に詳しい元教師。時刻表を暗記しているが乗り換えには弱い。",
        "relationship_stage": "長年の相棒",
        "relationship_init": {
            "u_a": {"trust": 0.73, "closeness": 0.68, "preference": 0.71, "inside_jokes": []},
            "u_b": {"trust": 0.70, "closeness": 0.66, "preference": 0.69, "inside_jokes": []},
            "a_b": {"trust": 0.79, "closeness": 0.74, "preference": 0.77, "inside_jokes": ["「時刻表は心の友」という内輪ネタ"]},
        },
        "scene": {
            "world": "海沿いを走る各駅停車の車内。窓の外に小さな漁港が見えてきた。",
            "event": "FISHING_PORT_VIEW",
            "event_desc": "列車がカーブを曲がり、窓いっぱいに漁港の風景が広がった。",
            "description": "列車がカーブを曲がり、窓いっぱいに漁港の風景が広がった。",
            "hp": 100, "score": 40, "tension": 2, "valence": 0.5, "topic": "train_window", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m003_a", "kind": "shared_event", "text": "去年の旅では乗り換えを間違えて終電を逃しかけたこと", "day": 11, "tags": ["memory"]},
            {"id": "g1m003_b", "kind": "inside_joke", "text": "駅弁の売り切れを一緒に悔しがった思い出", "day": 12, "tags": ["joke"]},
        ],
        "events": [
            {"event": "FISHING_PORT_VIEW", "description": "列車がカーブを曲がり、窓いっぱいに漁港の風景が広がった。", "hp": 100, "score": 40, "tension": 2, "valence": 0.5},
            {"event": "FISHING_PORT_VIEW_2", "description": "車内放送が次の駅の名前を告げ、乗客が荷物をまとめ始めた。", "hp": 98, "score": 90, "tension": 3, "valence": 0.45},
            {"event": "FISHING_PORT_VIEW_3", "description": "窓の外を白い鳥の群れが並んで飛んでいった。", "hp": 96, "score": 150, "tension": 3, "valence": 0.55},
        ],
    },
    {
        "context_id": "g1_c004",
        "scenario": "kitchen_curry",
        "genre": "casual",
        "persona_a": "料理研究家を目指す学生。レシピを無視してでも冒険したがる。",
        "persona_b": "実家が定食屋の先輩。味見には厳しいが世話焼き。",
        "relationship_stage": "親しい友人",
        "relationship_init": {
            "u_a": {"trust": 0.64, "closeness": 0.62, "preference": 0.66, "inside_jokes": []},
            "u_b": {"trust": 0.67, "closeness": 0.60, "preference": 0.63, "inside_jokes": []},
            "a_b": {"trust": 0.75, "closeness": 0.70, "preference": 0.72, "inside_jokes": ["「隠し味は気合い」という内輪ネタ"]},
        },
        "scene": {
            "world": "地域の料理教室で、五人分のカレーを仕込んでいる。",
            "event": "CURRY_RUEX",
            "event_desc": "鍋のカレーが突然、焦げる寸前の泡を立てた。",
            "description": "鍋のカレーが突然、焦げる寸前の泡を立てた。",
            "hp": 100, "score": 30, "tension": 6, "valence": -0.1, "topic": "kitchen_curry", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m004_a", "kind": "shared_event", "text": "前回の料理教室で塩を砂糖と間違えたこと", "day": 5, "tags": ["memory"]},
            {"id": "g1m004_b", "kind": "inside_joke", "text": "隠し味を入れるたびに謎の掛け声を考える内輪ネタ", "day": 8, "tags": ["joke"]},
        ],
        "events": [
            {"event": "CURRY_RUEX", "description": "鍋のカレーが突然、焦げる寸前の泡を立てた。", "hp": 100, "score": 30, "tension": 6, "valence": -0.1},
            {"event": "CURRY_RUEX_2", "description": "焦げ香が一瞬立ち、先輩がすかさず火を弱めた。", "hp": 97, "score": 80, "tension": 5, "valence": 0.2},
            {"event": "CURRY_RUEX_3", "description": "ルウがとろりと溶け、いい色に仕上がってきた。", "hp": 95, "score": 140, "tension": 3, "valence": 0.45},
        ],
    },
    {
        "context_id": "g1_c005",
        "scenario": "planetarium_meteor",
        "genre": "outing",
        "persona_a": "星空に詳しい天文サークルの部長。説明を始めると止まらない。",
        "persona_b": "星座早見盤を初めて買った新入部員。質問が鋭い。",
        "relationship_stage": "顔見知り",
        "relationship_init": {
            "u_a": {"trust": 0.56, "closeness": 0.50, "preference": 0.60, "inside_jokes": []},
            "u_b": {"trust": 0.53, "closeness": 0.48, "preference": 0.57, "inside_jokes": []},
            "a_b": {"trust": 0.62, "closeness": 0.55, "preference": 0.61, "inside_jokes": ["「流れ星は早口」という内輪ネタ"]},
        },
        "scene": {
            "world": "プラネタリウムの最後列の席で、上映終了後に解説員の話を待っている。",
            "event": "METEOR_PROJECTION",
            "event_desc": "ドームの天井を流れ星の投影が横切った。",
            "description": "ドームの天井を流れ星の投影が横切った。",
            "hp": 100, "score": 50, "tension": 3, "valence": 0.5, "topic": "planetarium_meteor", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m005_a", "kind": "shared_event", "text": "入部初日に星座を一つも当てられなかったこと", "day": 3, "tags": ["memory"]},
            {"id": "g1m005_b", "kind": "inside_joke", "text": "流れ星を見たら必ず「今の何秒？」と聞き返す内輪ネタ", "day": 7, "tags": ["joke"]},
        ],
        "events": [
            {"event": "METEOR_PROJECTION", "description": "ドームの天井を流れ星の投影が横切った。", "hp": 100, "score": 50, "tension": 3, "valence": 0.5},
            {"event": "METEOR_PROJECTION_2", "description": "投影機がゆっくり回り、夏の大三角が浮かび上がった。", "hp": 98, "score": 110, "tension": 3, "valence": 0.55},
            {"event": "METEOR_PROJECTION_3", "description": "解説員が今夜見える惑星の位置を指し示した。", "hp": 96, "score": 170, "tension": 4, "valence": 0.5},
        ],
    },
    {
        "context_id": "g1_c006",
        "scenario": "boardgame_cafe",
        "genre": "game_board",
        "persona_a": "ボードゲームのルールを読むのが得意な公務員。勝負には淡々としている。",
        "persona_b": "直感で遊ぶ編集者。負けても次の作戦をすぐ考える。",
        "relationship_stage": "親しい友人",
        "relationship_init": {
            "u_a": {"trust": 0.66, "closeness": 0.61, "preference": 0.65, "inside_jokes": []},
            "u_b": {"trust": 0.64, "closeness": 0.60, "preference": 0.67, "inside_jokes": []},
            "a_b": {"trust": 0.73, "closeness": 0.68, "preference": 0.70, "inside_jokes": ["「説明書は冒険の後で」という内輪ネタ"]},
        },
        "scene": {
            "world": "ボードゲームカフェの角の席で、協力型ゲームの最終ラウンドを迎えている。",
            "event": "FINAL_CARD_DRAWN",
            "event_desc": "山札から最後の一枚を引いたら、全員が黙り込むカードだった。",
            "description": "山札から最後の一枚を引いたら、全員が黙り込むカードだった。",
            "hp": 90, "score": 300, "tension": 8, "valence": 0.1, "topic": "boardgame_cafe", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m006_a", "kind": "shared_event", "text": "前回の協力ゲームで二人とも同じ手札を選んで失敗したこと", "day": 9, "tags": ["memory"]},
            {"id": "g1m006_b", "kind": "inside_joke", "text": "説明書を読まずに始めて必ず揉める内輪ネタ", "day": 13, "tags": ["joke"]},
        ],
        "events": [
            {"event": "FINAL_CARD_DRAWN", "description": "山札から最後の一枚を引いたら、全員が黙り込むカードだった。", "hp": 90, "score": 300, "tension": 8, "valence": 0.1},
            {"event": "FINAL_CARD_DRAWN_2", "description": "砂時計の砂が残りわずかになり、店員が静かに見守っている。", "hp": 88, "score": 360, "tension": 9, "valence": 0.0},
            {"event": "FINAL_CARD_DRAWN_3", "description": "隣の席から小さな歓声が上がり、二人は顔を見合わせた。", "hp": 88, "score": 420, "tension": 6, "valence": 0.35},
        ],
    },
    {
        "context_id": "g1_c007",
        "scenario": "camping_fire",
        "genre": "outing",
        "persona_a": "アウトドア初心者の営業担当。荷物は多いが火起こしは苦手。",
        "persona_b": "焚き火の扱いに慣れた看護師。手際がよく、少しお茶目。",
        "relationship_stage": "顔見知り",
        "relationship_init": {
            "u_a": {"trust": 0.57, "closeness": 0.52, "preference": 0.58, "inside_jokes": []},
            "u_b": {"trust": 0.58, "closeness": 0.53, "preference": 0.60, "inside_jokes": []},
            "a_b": {"trust": 0.64, "closeness": 0.58, "preference": 0.63, "inside_jokes": ["「焦げたマシュマロは大人の味」という内輪ネタ"]},
        },
        "scene": {
            "world": "山間のキャンプ場で、夕食前の焚き火を囲んでいる。",
            "event": "FIRE_SPARK",
            "event_desc": "湿った薪から大きな火花が跳ね、煙が風下へ流れた。",
            "description": "湿った薪から大きな火花が跳ね、煙が風下へ流れた。",
            "hp": 92, "score": 60, "tension": 5, "valence": 0.25, "topic": "camping_fire", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m007_a", "kind": "shared_event", "text": "前回のキャンプでテントの設営に一時間かかったこと", "day": 6, "tags": ["memory"]},
            {"id": "g1m007_b", "kind": "inside_joke", "text": "マシュマロを焦がす名人が毎回入れ替わる内輪ネタ", "day": 10, "tags": ["joke"]},
        ],
        "events": [
            {"event": "FIRE_SPARK", "description": "湿った薪から大きな火花が跳ね、煙が風下へ流れた。", "hp": 92, "score": 60, "tension": 5, "valence": 0.25},
            {"event": "FIRE_SPARK_2", "description": "パチパチと薪が鳴り、オレンジ色の炎が安定してきた。", "hp": 94, "score": 120, "tension": 3, "valence": 0.45},
            {"event": "FIRE_SPARK_3", "description": "森の向こうから夜鳥の声が静かに響いた。", "hp": 95, "score": 180, "tension": 2, "valence": 0.5},
        ],
    },
    {
        "context_id": "g1_c008",
        "scenario": "museum_scroll",
        "genre": "outing",
        "persona_a": "美術館の学芸員を目指す院生。展示の裏話を語りたがる。",
        "persona_b": "絵画鑑賞が趣味の元銀行員。静かに観察してから一言で刺す。",
        "relationship_stage": "初対面",
        "relationship_init": {
            "u_a": {"trust": 0.46, "closeness": 0.42, "preference": 0.54, "inside_jokes": []},
            "u_b": {"trust": 0.44, "closeness": 0.40, "preference": 0.50, "inside_jokes": []},
            "a_b": {"trust": 0.50, "closeness": 0.45, "preference": 0.52, "inside_jokes": ["「図録は筋トレ道具」という内輪ネタ"]},
        },
        "scene": {
            "world": "美術館の特別展示室で、修復された長い絵巻を前にしている。",
            "event": "SCROLL_UNROLLED",
            "event_desc": "展示ケースの照明がふっと明るくなり、絵巻の最後の場面が現れた。",
            "description": "展示ケースの照明がふっと明るくなり、絵巻の最後の場面が現れた。",
            "hp": 100, "score": 25, "tension": 2, "valence": 0.4, "topic": "museum_scroll", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m008_a", "kind": "shared_event", "text": "混雑した展示会で二人が同じ作品の前から動けなかったこと", "day": 1, "tags": ["memory"]},
            {"id": "g1m008_b", "kind": "inside_joke", "text": "図録の重さを賭けの対象にした内輪ネタ", "day": 5, "tags": ["joke"]},
        ],
        "events": [
            {"event": "SCROLL_UNROLLED", "description": "展示ケースの照明がふっと明るくなり、絵巻の最後の場面が現れた。", "hp": 100, "score": 25, "tension": 2, "valence": 0.4},
            {"event": "SCROLL_UNROLLED_2", "description": "学芸員が小さな解説パネルを指し、来場者が集まり始めた。", "hp": 99, "score": 85, "tension": 3, "valence": 0.42},
            {"event": "SCROLL_UNROLLED_3", "description": "絵巻の端に描かれた小さな猫に、二人は同時に気づいた。", "hp": 98, "score": 145, "tension": 4, "valence": 0.56},
        ],
    },
    {
        "context_id": "g1_c009",
        "scenario": "flower_shop",
        "genre": "casual",
        "persona_a": "花屋で働き始めたばかりの大学生。花の名前を覚えている途中。",
        "persona_b": "商店街の花屋を継いだ店主。口数は少ないが目配りが利く。",
        "relationship_stage": "顔見知り",
        "relationship_init": {
            "u_a": {"trust": 0.55, "closeness": 0.48, "preference": 0.57, "inside_jokes": []},
            "u_b": {"trust": 0.56, "closeness": 0.49, "preference": 0.55, "inside_jokes": []},
            "a_b": {"trust": 0.65, "closeness": 0.57, "preference": 0.60, "inside_jokes": ["「花言葉は自己流」という内輪ネタ"]},
        },
        "scene": {
            "world": "商店街の花屋の店先で、朝の開店準備をしている。",
            "event": "LILY_BLOOM",
            "event_desc": "店先のユリのつぼみが、朝の光の中でほころび始めた。",
            "description": "店先のユリのつぼみが、朝の光の中でほころび始めた。",
            "hp": 100, "score": 15, "tension": 2, "valence": 0.45, "topic": "flower_shop", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m009_a", "kind": "shared_event", "text": "初めて包んだ花束のリボンがほどけてしまったこと", "day": 3, "tags": ["memory"]},
            {"id": "g1m009_b", "kind": "inside_joke", "text": "花言葉を間違えて客に真顔で訂正された内輪ネタ", "day": 8, "tags": ["joke"]},
        ],
        "events": [
            {"event": "LILY_BLOOM", "description": "店先のユリのつぼみが、朝の光の中でほころび始めた。", "hp": 100, "score": 15, "tension": 2, "valence": 0.45},
            {"event": "LILY_BLOOM_2", "description": "配達用の軽トラックが店の前に静かに停まった。", "hp": 99, "score": 75, "tension": 3, "valence": 0.4},
            {"event": "LILY_BLOOM_3", "description": "通りかかった近所の人が、店先の花を覗き込んだ。", "hp": 98, "score": 135, "tension": 3, "valence": 0.5},
        ],
    },
    {
        "context_id": "g1_c010",
        "scenario": "bakery_morning",
        "genre": "casual",
        "persona_a": "早起きが苦手なパン職人の見習い。焼き上がりの匂いには目がない。",
        "persona_b": "パン屋を営む夫婦の片方。作業を教えるのが丁寧で速い。",
        "relationship_stage": "親しい友人",
        "relationship_init": {
            "u_a": {"trust": 0.63, "closeness": 0.60, "preference": 0.68, "inside_jokes": []},
            "u_b": {"trust": 0.65, "closeness": 0.61, "preference": 0.64, "inside_jokes": []},
            "a_b": {"trust": 0.74, "closeness": 0.69, "preference": 0.71, "inside_jokes": ["「味見は命がけ」という内輪ネタ"]},
        },
        "scene": {
            "world": "住宅街の小さなパン屋の厨房で、朝の仕込みをしている。",
            "event": "OVEN_TIMER",
            "event_desc": "オーブンのタイマーが鳴り、クロワッサンが焼き上がった。",
            "description": "オーブンのタイマーが鳴り、クロワッサンが焼き上がった。",
            "hp": 100, "score": 35, "tension": 3, "valence": 0.55, "topic": "bakery_morning", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m010_a", "kind": "shared_event", "text": "前回、生地を発酵させすぎてパンが風船みたいに膨らんだこと", "day": 4, "tags": ["memory"]},
            {"id": "g1m010_b", "kind": "inside_joke", "text": "試食の味見役をじゃんけんで決める内輪ネタ", "day": 7, "tags": ["joke"]},
        ],
        "events": [
            {"event": "OVEN_TIMER", "description": "オーブンのタイマーが鳴り、クロワッサンが焼き上がった。", "hp": 100, "score": 35, "tension": 3, "valence": 0.55},
            {"event": "OVEN_TIMER_2", "description": "鉄板を取り出すと、バターの甘い香りが厨房に広がった。", "hp": 99, "score": 95, "tension": 2, "valence": 0.62},
            {"event": "OVEN_TIMER_3", "description": "店先の扉が開き、常連客の声が聞こえてきた。", "hp": 99, "score": 155, "tension": 4, "valence": 0.58},
        ],
    },
    {
        "context_id": "g1_c011",
        "scenario": "beach_cleanup",
        "genre": "outing",
        "persona_a": "海辺の清掃ボランティアに参加した会社員。ごみ袋をいくつも抱える。",
        "persona_b": "地元の海の家で働く大学生。潮の匂いと天気の変化に敏感。",
        "relationship_stage": "初対面",
        "relationship_init": {
            "u_a": {"trust": 0.48, "closeness": 0.43, "preference": 0.55, "inside_jokes": []},
            "u_b": {"trust": 0.46, "closeness": 0.44, "preference": 0.52, "inside_jokes": []},
            "a_b": {"trust": 0.54, "closeness": 0.48, "preference": 0.56, "inside_jokes": ["「貝殻は海のポストカード」という内輪ネタ"]},
        },
        "scene": {
            "world": "早朝の海水浴場で、清掃ボランティアの分担を決めている。",
            "event": "BOTTLE_MESSAGE_FOUND",
            "event_desc": "砂浜の流木のそばで、ふたの閉まった小さな瓶が見つかった。",
            "description": "砂浜の流木のそばで、ふたの閉まった小さな瓶が見つかった。",
            "hp": 100, "score": 20, "tension": 4, "valence": 0.35, "topic": "beach_cleanup", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m011_a", "kind": "shared_event", "text": "前回の清掃で巨大な流木を運べずに断念したこと", "day": 2, "tags": ["memory"]},
            {"id": "g1m011_b", "kind": "inside_joke", "text": "貝殻を「海からの手紙」と呼ぶ内輪ネタ", "day": 6, "tags": ["joke"]},
        ],
        "events": [
            {"event": "BOTTLE_MESSAGE_FOUND", "description": "砂浜の流木のそばで、ふたの閉まった小さな瓶が見つかった。", "hp": 100, "score": 20, "tension": 4, "valence": 0.35},
            {"event": "BOTTLE_MESSAGE_FOUND_2", "description": "瓶の中には色あせた紙切れが一枚だけ入っていた。", "hp": 99, "score": 80, "tension": 5, "valence": 0.3},
            {"event": "BOTTLE_MESSAGE_FOUND_3", "description": "遠くの防波堤でカモメが一斉に飛び立った。", "hp": 98, "score": 140, "tension": 4, "valence": 0.45},
        ],
    },
    {
        "context_id": "g1_c012",
        "scenario": "subway_delay",
        "genre": "casual",
        "persona_a": "通勤時間を計算するのが好きな経理担当。遅延情報をすぐ調べる。",
        "persona_b": "地下鉄で通学する夜間大学生。混雑にも慣れている。",
        "relationship_stage": "顔見知り",
        "relationship_init": {
            "u_a": {"trust": 0.56, "closeness": 0.49, "preference": 0.59, "inside_jokes": []},
            "u_b": {"trust": 0.54, "closeness": 0.50, "preference": 0.56, "inside_jokes": []},
            "a_b": {"trust": 0.63, "closeness": 0.56, "preference": 0.60, "inside_jokes": ["「遅延も読書時間」という内輪ネタ"]},
        },
        "scene": {
            "world": "地下鉄のホームで、次の列車を待っている。",
            "event": "DELAY_ANNOUNCED",
            "event_desc": "構内放送が流れ、前の列車が信号確認で遅れていると告げた。",
            "description": "構内放送が流れ、前の列車が信号確認で遅れていると告げた。",
            "hp": 100, "score": 10, "tension": 5, "valence": -0.2, "topic": "subway_delay", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m012_a", "kind": "shared_event", "text": "前回の遅延でホームの端まで歩いて別ルートを探したこと", "day": 5, "tags": ["memory"]},
            {"id": "g1m012_b", "kind": "inside_joke", "text": "駅の掲示板の広告を毎回採点する内輪ネタ", "day": 10, "tags": ["joke"]},
        ],
        "events": [
            {"event": "DELAY_ANNOUNCED", "description": "構内放送が流れ、前の列車が信号確認で遅れていると告げた。", "hp": 100, "score": 10, "tension": 5, "valence": -0.2},
            {"event": "DELAY_ANNOUNCED_2", "description": "ホームの電光掲示板に、到着予想時刻が数分繰り下がって表示された。", "hp": 99, "score": 60, "tension": 6, "valence": -0.15},
            {"event": "DELAY_ANNOUNCED_3", "description": "向かいのホームに快速列車が音もなく滑り込んできた。", "hp": 98, "score": 120, "tension": 4, "valence": 0.2},
        ],
    },
    {
        "context_id": "g1_c013",
        "scenario": "summer_festival",
        "genre": "outing",
        "persona_a": "祭りの屋台を回るのが好きな高校教師。射的と金魚すくいに燃える。",
        "persona_b": "地域の盆踊りを仕切る青年会の会長。世話焼きで声が大きい。",
        "relationship_stage": "長年の相棒",
        "relationship_init": {
            "u_a": {"trust": 0.72, "closeness": 0.67, "preference": 0.70, "inside_jokes": []},
            "u_b": {"trust": 0.71, "closeness": 0.68, "preference": 0.72, "inside_jokes": []},
            "a_b": {"trust": 0.80, "closeness": 0.75, "preference": 0.76, "inside_jokes": ["「祭りは腹ごしらえから」という内輪ネタ"]},
        },
        "scene": {
            "world": "神社の境内で、夏祭りの準備が進んでいる。",
            "event": "LANTERN_LIGHT",
            "event_desc": "提灯に一斉に明かりが入り、境内が暖かい色に包まれた。",
            "description": "提灯に一斉に明かりが入り、境内が暖かい色に包まれた。",
            "hp": 100, "score": 45, "tension": 4, "valence": 0.6, "topic": "summer_festival", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m013_a", "kind": "shared_event", "text": "去年の祭りで金魚を一匹もすくえなかったこと", "day": 14, "tags": ["memory"]},
            {"id": "g1m013_b", "kind": "inside_joke", "text": "屋台の焼きそばの行列に並ぶ順番を忘れた内輪ネタ", "day": 15, "tags": ["joke"]},
        ],
        "events": [
            {"event": "LANTERN_LIGHT", "description": "提灯に一斉に明かりが入り、境内が暖かい色に包まれた。", "hp": 100, "score": 45, "tension": 4, "valence": 0.6},
            {"event": "LANTERN_LIGHT_2", "description": "太鼓の音が試し打ちされ、子供たちが集まり始めた。", "hp": 99, "score": 105, "tension": 5, "valence": 0.55},
            {"event": "LANTERN_LIGHT_3", "description": "境内の隅で、かき氷機の準備が整った。", "hp": 98, "score": 165, "tension": 3, "valence": 0.62},
        ],
    },
    {
        "context_id": "g1_c014",
        "scenario": "greenhouse_plants",
        "genre": "casual",
        "persona_a": "観葉植物を育てるのが趣味のWebデザイナー。水やりを記録している。",
        "persona_b": "植物園の温室で働く技術者。珍しい花の開花を待っている。",
        "relationship_stage": "親しい友人",
        "relationship_init": {
            "u_a": {"trust": 0.64, "closeness": 0.58, "preference": 0.65, "inside_jokes": []},
            "u_b": {"trust": 0.62, "closeness": 0.59, "preference": 0.66, "inside_jokes": []},
            "a_b": {"trust": 0.72, "closeness": 0.66, "preference": 0.69, "inside_jokes": ["「水やりは朝の挨拶」という内輪ネタ"]},
        },
        "scene": {
            "world": "植物園の温室で、熱帯の花が咲くのを待っている。",
            "event": "RARE_FLOWER_BUD",
            "event_desc": "大きな葉の陰で、珍しい花のつぼみがゆっくり開き始めた。",
            "description": "大きな葉の陰で、珍しい花のつぼみがゆっくり開き始めた。",
            "hp": 100, "score": 30, "tension": 3, "valence": 0.5, "topic": "greenhouse_plants", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m014_a", "kind": "shared_event", "text": "以前、観葉植物の鉢をひっくり返して土だらけになったこと", "day": 6, "tags": ["memory"]},
            {"id": "g1m014_b", "kind": "inside_joke", "text": "花の名前を覚えるために歌を作った内輪ネタ", "day": 9, "tags": ["joke"]},
        ],
        "events": [
            {"event": "RARE_FLOWER_BUD", "description": "大きな葉の陰で、珍しい花のつぼみがゆっくり開き始めた。", "hp": 100, "score": 30, "tension": 3, "valence": 0.5},
            {"event": "RARE_FLOWER_BUD_2", "description": "温室の換気扇が回り、湿った温かい空気が流れた。", "hp": 99, "score": 90, "tension": 3, "valence": 0.48},
            {"event": "RARE_FLOWER_BUD_3", "description": "受粉を手伝う小さな虫が、花の周りを飛び始めた。", "hp": 98, "score": 150, "tension": 4, "valence": 0.55},
        ],
    },
    {
        "context_id": "g1_c015",
        "scenario": "observatory_night",
        "genre": "outing",
        "persona_a": "天体写真を撮る会社員。機材の設定にこだわりがある。",
        "persona_b": "山の展望台で働く管理人の老紳士。星の名前を昔話のように語る。",
        "relationship_stage": "初対面",
        "relationship_init": {
            "u_a": {"trust": 0.49, "closeness": 0.44, "preference": 0.58, "inside_jokes": []},
            "u_b": {"trust": 0.52, "closeness": 0.47, "preference": 0.51, "inside_jokes": []},
            "a_b": {"trust": 0.57, "closeness": 0.50, "preference": 0.56, "inside_jokes": ["「手ぶれは心の揺れ」という内輪ネタ"]},
        },
        "scene": {
            "world": "山頂の展望台で、日が落ちて間もない空を見上げている。",
            "event": "CLOUD_CLEARING",
            "event_desc": "厚い雲が切れ、オリオン座の三つ星がくっきり現れた。",
            "description": "厚い雲が切れ、オリオン座の三つ星がくっきり現れた。",
            "hp": 100, "score": 25, "tension": 2, "valence": 0.5, "topic": "observatory_night", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m015_a", "kind": "shared_event", "text": "前回の観測では雲に阻まれて何も撮れなかったこと", "day": 7, "tags": ["memory"]},
            {"id": "g1m015_b", "kind": "inside_joke", "text": "三脚を忘れて手でカメラを支えた内輪ネタ", "day": 11, "tags": ["joke"]},
        ],
        "events": [
            {"event": "CLOUD_CLEARING", "description": "厚い雲が切れ、オリオン座の三つ星がくっきり現れた。", "hp": 100, "score": 25, "tension": 2, "valence": 0.5},
            {"event": "CLOUD_CLEARING_2", "description": "展望台の灯りが落とされ、辺りが急に暗くなった。", "hp": 99, "score": 85, "tension": 3, "valence": 0.45},
            {"event": "CLOUD_CLEARING_3", "description": "望遠鏡のレンズに、月の光が静かに反射した。", "hp": 98, "score": 145, "tension": 2, "valence": 0.52},
        ],
    },
    {
        "context_id": "g1_c016",
        "scenario": "community_radio",
        "genre": "casual",
        "persona_a": "地域ラジオのパーソナリティを務める喫茶店店主。話し上手で声が明るい。",
        "persona_b": "放送機材に詳しい音響スタッフ。無口だが冗談にはすぐ反応する。",
        "relationship_stage": "長年の相棒",
        "relationship_init": {
            "u_a": {"trust": 0.74, "closeness": 0.69, "preference": 0.73, "inside_jokes": []},
            "u_b": {"trust": 0.72, "closeness": 0.70, "preference": 0.71, "inside_jokes": []},
            "a_b": {"trust": 0.81, "closeness": 0.76, "preference": 0.78, "inside_jokes": ["「沈黙も間奏」という内輪ネタ"]},
        },
        "scene": {
            "world": "地域コミュニティFMのスタジオで、生放送の直前準備をしている。",
            "event": "ON_AIR_LAMP",
            "event_desc": "スタジオの「ON AIR」ランプが赤く点灯した。",
            "description": "スタジオの「ON AIR」ランプが赤く点灯した。",
            "hp": 100, "score": 50, "tension": 6, "valence": 0.3, "topic": "community_radio", "time_ms": 0,
        },
        "memories": [
            {"id": "g1m016_a", "kind": "shared_event", "text": "前回の放送でジングルの音が流れず沈黙したこと", "day": 8, "tags": ["memory"]},
            {"id": "g1m016_b", "kind": "inside_joke", "text": "曲紹介の原稿をアドリブで変える内輪ネタ", "day": 12, "tags": ["joke"]},
        ],
        "events": [
            {"event": "ON_AIR_LAMP", "description": "スタジオの「ON AIR」ランプが赤く点灯した。", "hp": 100, "score": 50, "tension": 6, "valence": 0.3},
            {"event": "ON_AIR_LAMP_2", "description": "マイクのレベルメーターが小さく揺れ、カウントダウンが始まった。", "hp": 99, "score": 110, "tension": 7, "valence": 0.25},
            {"event": "ON_AIR_LAMP_3", "description": "窓の外から、商店街の時計台が昼を告げる音が聞こえた。", "hp": 98, "score": 170, "tension": 5, "valence": 0.4},
        ],
    },
]


def _build_context(row: dict[str, Any]) -> dict[str, Any]:
    """Expand one explicit table row into the context dict consumed by prompts."""
    scene = dict(row["scene"])
    return {
        "context_id": row["context_id"],
        "scenario": row["scenario"],
        "genre": row["genre"],
        "persona_a": row["persona_a"],
        "persona_b": row["persona_b"],
        "relationship_stage": row["relationship_stage"],
        "relationship_init": copy.deepcopy(row["relationship_init"]),
        "scene": scene,
        "memories": copy.deepcopy(row["memories"]),
        "events": copy.deepcopy(row["events"]),
    }


def make_g1_contexts() -> list[dict[str, Any]]:
    """Return a fresh copy of the 16 explicitly authored G1 held-out contexts."""
    contexts = [_build_context(row) for row in G1_SCENARIO_TABLE]
    validate_g1_contexts(contexts)
    return contexts


def scenario_fingerprint(ctx: dict[str, Any]) -> tuple:
    """Content fingerprint used to prove held-out distinctness (not context_id)."""
    return (
        ctx.get("persona_a", ""),
        ctx.get("persona_b", ""),
        ctx.get("relationship_stage", ""),
        (ctx.get("scene") or {}).get("world", ""),
        tuple((m.get("text", "") for m in ctx.get("memories") or [])),
        tuple((e.get("description", "") for e in ctx.get("events") or [])),
    )


def validate_g1_contexts(contexts: list[dict[str, Any]]) -> dict[str, Any]:
    """Assert 16/16 unique context ids and pairwise-distinct scenarios."""
    if len(contexts) != 16:
        raise AssertionError(f"expected 16 authored G1 contexts, got {len(contexts)}")
    ids = [c.get("context_id") for c in contexts]
    if len(set(ids)) != 16:
        raise AssertionError(f"duplicate context ids: {ids}")
    worlds = [(c.get("scene") or {}).get("world") for c in contexts]
    if len(set(worlds)) != 16:
        raise AssertionError("scene.world is not pairwise distinct")
    persona_pairs = [(c.get("persona_a"), c.get("persona_b")) for c in contexts]
    if len(set(persona_pairs)) != 16:
        raise AssertionError("persona pair is not pairwise distinct")
    memory_sets = [tuple(m.get("text") for m in c.get("memories") or []) for c in contexts]
    if len(set(memory_sets)) != 16:
        raise AssertionError("memory set is not pairwise distinct")
    fps = [scenario_fingerprint(c) for c in contexts]
    if len(set(fps)) != 16:
        raise AssertionError("scenario content fingerprint is not pairwise distinct")
    return {
        "n_contexts": len(contexts),
        "unique_context_ids": True,
        "unique_scenario_fingerprints": True,
        "unique_persona_pairs": True,
        "unique_worlds": True,
        "unique_memory_sets": True,
    }


def assert_no_overlap_with_legacy_contexts(offsets=(0, 200, 400), n: int = 16) -> dict[str, Any]:
    """Assert zero id/content overlap with legacy make_contexts at offsets 0/200/400."""
    import sys
    from pathlib import Path

    legacy_dir = Path(__file__).resolve().parents[2] / "stage_a3" / "scripts"
    if str(legacy_dir) not in sys.path:
        sys.path.insert(0, str(legacy_dir))
    from a3_contexts import make_contexts  # noqa: E402

    authored = make_g1_contexts()
    authored_ids = {c["context_id"] for c in authored}
    authored_personas = {c["persona_a"] for c in authored} | {c["persona_b"] for c in authored}
    authored_worlds = {(c.get("scene") or {}).get("world") for c in authored}
    authored_memories = {m.get("text") for c in authored for m in c.get("memories") or []}
    authored_events = {e.get("description") for c in authored for e in c.get("events") or []}
    authored_fps = {scenario_fingerprint(c) for c in authored}
    per_offset = {}
    for off in offsets:
        legacy = make_contexts(n=n, offset=off)
        ids = {c["context_id"] for c in legacy}
        personas = {c["persona_a"] for c in legacy} | {c["persona_b"] for c in legacy}
        worlds = {(c.get("scene") or {}).get("world") for c in legacy}
        memories = {m.get("text") for c in legacy for m in c.get("memories") or []}
        events = {e.get("description") for c in legacy for e in c.get("events") or []}
        fps = {scenario_fingerprint(c) for c in legacy}
        overlap = {
            "context_ids": sorted(authored_ids & ids),
            "personas": sorted(authored_personas & personas),
            "worlds": sorted(authored_worlds & worlds),
            "memories": sorted(authored_memories & memories),
            "event_descriptions": sorted(authored_events & events),
            "scenario_fingerprints": len(authored_fps & fps),
        }
        if any(overlap.values()):
            raise AssertionError(f"authored G1 contexts overlap legacy offset={off}: {overlap}")
        per_offset[str(off)] = overlap
    return {
        "legacy_offsets_checked": list(offsets),
        "n_per_offset": n,
        "overlap_counts": per_offset,
        "zero_overlap": all(not any(v.values()) for v in per_offset.values()),
        "legacy_cycling_note": "legacy make_contexts cycles with lcm(6 persona pairs, 12 scenes, 4 stages)=12; authored table does not",
    }


def context_split(ctx_id: str) -> str:
    """Same deterministic split hash used for all held-out context metadata."""
    h = int(hashlib.sha256(("a3split:" + ctx_id).encode()).hexdigest()[:8], 16) % 100
    return "train" if h < 60 else ("dev" if h < 80 else "test")


__all__ = [
    "G1_SCENARIO_TABLE",
    "context_split",
    "make_g1_contexts",
    "scenario_fingerprint",
    "validate_g1_contexts",
    "assert_no_overlap_with_legacy_contexts",
]
