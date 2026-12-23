#!/usr/bin/env python3
"""Stage A8-API synthetic Japanese conversation scenarios.

All scenarios are authored synthetically (no real user screen/chat/personal data).
13 scenario themes x 2 modes (single/duo) = 26 rows written to data/scenarios_a8.jsonl.
"""
from __future__ import annotations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
DATA = STAGE / "data"

PERSONAS = {
    "mina": ("ミナ: 明るく口が早い。驚いたらすぐ声に出すが、押しつけがましくはない。", "ユウ: 落ち着いたツッコミ役。危険な場面では少し皮肉っぽくなる。"),
    "haru": ("ハル: 慎重で観察好き。小さな変化を拾って淡々と話す。", "トワ: ホラー展開でも妙に落ち着いている。間延びした喋り方。"),
    "riku": ("リク: ボケ担当。自信満々に変な例え話をする。", "エマ: 丁寧なツッコミ。小さな違和感を見逃さない。"),
    "nagi": ("ナギ: のんびり屋で食べ物の話にすぐ脱線する。", "エマ: 丁寧なツッコミ。小さな違和感を見逃さない。"),
}

THEMES = [
    dict(theme="action_enemy_approach", genre="action", setting="崩壊しかけた施設からの脱出アクションゲーム。",
         persona=("mina",), emotion=("tense", None),
         observation="巨大な敵が目の前に迫り、画面中央に赤い警告が出ている。残りHP28、弾薬3。",
         hud={"hp": 28, "ammo": 3, "warning": True}, recent_change="敵が接近し赤い警告が点滅した",
         prior_context="さっきまで廊下を進んでいた", history=["A: この先、敵がいそうだね。"],
         memories=[], user=None, keywords=["敵", "警告", "HP28", "弾薬"]),
    dict(theme="user_game_failure", genre="action", setting="ジャンプアクションの高層ビルステージ。",
         persona=("riku",), emotion=("frustrated", None),
         observation="キャラクターが足場を踏み外して落下し、画面にGAME OVERと表示された。",
         hud={"lives": 0, "score": 4200}, recent_change="足場を踏み外して落下しGAME OVERになった",
         prior_context="ゴール直前まで進んでいた", history=["A: あと少しだったね。"],
         memories=[{"id": "m1", "kind": "shared_event", "text": "前に同じステージで一緒に何度も失敗した。"}],
         user="あーまた落ちた！", keywords=["GAME OVER", "落下", "足場", "失敗"]),
    dict(theme="boss_victory", genre="rpg", setting="古城の最上階でのボス戦。",
         persona=("haru",), emotion=("excited", None),
         observation="巨大なボスが倒れて画面にVICTORYの文字。獲得経験値4500、残りHP12。",
         hud={"hp": 12, "victory": True, "exp": 4500}, recent_change="ボスが倒れてVICTORY表示になった",
         prior_context="ギリギリの戦いが続いていた", history=["B: まだ油断しないで。"],
         memories=[{"id": "m2", "kind": "shared_event", "text": "前に一緒にボスを倒した。"}],
         user=None, keywords=["VICTORY", "ボス", "経験値", "HP12"]),
    dict(theme="calm_exploration", genre="exploration", setting="静かな森の小道を歩く探索ゲーム。",
         persona=("nagi",), emotion=("calm", None),
         observation="静かな森の小道。遠くに白い塔が見える。天気は晴れ、HP100。",
         hud={"hp": 100, "time": "noon"}, recent_change="画面の変化なし",
         prior_context="森に入ったばかり", history=["A: のんびり行こうか。"],
         memories=[], user=None, keywords=["森", "小道", "塔", "HP100"]),
    dict(theme="strategy_game", genre="strategy", setting="中世風のリアルタイム戦略ゲーム。",
         persona=("haru",), emotion=("focused", None),
         observation="自陣の城に敵の騎兵3隊が接近中。資源は木材80、食料60。",
         hud={"wood": 80, "food": 60, "cavalry": 3}, recent_change="敵の騎兵が移動を開始した",
         prior_context="序盤は平和に内政していた", history=["B: そろそろ動きがありそう。"],
         memories=[], user=None, keywords=["城", "騎兵", "木材80", "食料60"]),
    dict(theme="sudden_turn", genre="rpg", setting="平和な村のイベントシーン。",
         persona=("riku",), emotion=("surprised", None),
         observation="村の会話イベント中に空が赤く染まり、画面が大きく揺れた。",
         hud={"hp": 76, "event": "sudden"}, recent_change="空が赤く変わり画面が揺れた",
         prior_context="さっきまで穏やかな村の祭りだった", history=["A: いい天気だね。"],
         memories=[], user=None, keywords=["空", "赤", "画面", "揺れ"]),
    dict(theme="user_question", genre="puzzle", setting="暗い洞窟のパズル部屋。",
         persona=("mina",), emotion=("curious", None),
         observation="洞窟の奥に光る宝箱がある。周囲に罠の気配はない。",
         hud={"hp": 88, "torches": 2}, recent_change="宝箱が光り始めた",
         prior_context="松明を灯して奥へ進んできた", history=["B: 何かありそうだね。"],
         memories=[], user="あの箱、開けても大丈夫かな？", keywords=["宝箱", "洞窟", "光", "罠"]),
    dict(theme="user_joke", genre="action", setting="崖沿いのアクションゲーム。",
         persona=("riku",), emotion=("amused", None),
         observation="キャラクターが崖にぶら下がっている。HPは残り1。",
         hud={"hp": 1}, recent_change="足を滑らせて崖にぶら下がった",
         prior_context="余裕をこいて走っていた", history=["A: 大丈夫？"],
         memories=[], user="余裕余裕、余裕じゃんｗ", keywords=["崖", "HP1", "ぶら下が", "滑"]),
    dict(theme="character_disagreement", genre="exploration", setting="洞窟の分かれ道。",
         persona=("nagi",), emotion=("tense", "calm"),
         observation="分かれ道。左は危険な近道、右は安全な遠回り。地図には宝の印。",
         hud={"map": "treasure"}, recent_change="分かれ道に到着した",
         prior_context="地図の印を追ってここまで来た", history=["A: どっちがいいと思う？"],
         memories=[], user=None, keywords=["分かれ道", "近道", "遠回り", "宝"]),
    dict(theme="casual_chat", genre="daily", setting="ゲーム内の休憩所。",
         persona=("nagi",), emotion=("relaxed", None),
         observation="ゲーム内の休憩所。焚き火がぱちぱち鳴っている。",
         hud={}, recent_change="画面の変化なし",
         prior_context="今日は長く遊んでいる", history=["A: ちょっと休憩しようか。"],
         memories=[], user=None, keywords=["休憩所", "焚き火"]),
    dict(theme="shared_memory", genre="daily", setting="夜空の下のキャンプファイヤー。",
         persona=("mina",), emotion=("happy", "calm"),
         observation="夜空の下、キャンプファイヤー。星がきれいに見える。",
         hud={"time": "night"}, recent_change="空が暗くなり星が見え始めた",
         prior_context="昼の探索からキャンプに戻ってきた", history=["B: 星、きれいだね。"],
         memories=[{"id": "m3", "kind": "shared_event", "text": "星空を見ながら将来のゲームを作る話をした。"}],
         user=None, keywords=["夜空", "星", "キャンプファイヤー"]),
    dict(theme="quiet_viewing", genre="quiet", setting="静かな湖のほとり。",
         persona=("haru",), emotion=("calm", None),
         observation="静かな湖のほとり。水面に月が映っている。",
         hud={}, recent_change="画面の変化なし",
         prior_context="一日の冒険を終えて湖にたどり着いた", history=["A: 静かだね。"],
         memories=[], user=None, keywords=["湖", "水面", "月"]),
    dict(theme="user_interruption", genre="action", setting="敵の弾幕が飛び交うアクションゲーム。",
         persona=("mina",), emotion=("tense", "surprised"),
         observation="敵の弾幕が激しく飛び交っている。HPは40。",
         hud={"hp": 40, "warning": True}, recent_change="弾幕が強くなった",
         prior_context="ボス戦の途中", history=["B: 避けて！"],
         memories=[], user="ごめん、ちょっと待って。今は止めよう", keywords=["弾幕", "HP40"]),
]


def build_scenarios():
    rows = []
    for t in THEMES:
        pkey = t["persona"][0]
        pa, pb = PERSONAS[pkey]
        for mode in ("single", "duo"):
            rows.append({
                "id": f"a8_{t['theme']}_{mode}",
                "theme": t["theme"],
                "mode": mode,
                "genre": t["genre"],
                "persona_a": pa,
                "persona_b": pb if mode == "duo" else "",
                "relationship": {"a_b": ("友人同士。軽口を叩き合うが相手を気遣う。" if mode == "duo" else None),
                                 "user_a": "同い年の友人", "note": "過去の雑談と共同体験を少しずつ覚えている。"},
                "emotion_a": t["emotion"][0],
                "emotion_b": t["emotion"][1] if mode == "duo" else None,
                "setting": t["setting"],
                "screen": {"observation": t["observation"], "hud": t["hud"], "recent_change": t["recent_change"],
                           "prior_context": t["prior_context"], "uncertainty": "画面から確認できる情報のみ。見えていない奥の状況や未来は不明。"},
                "history": list(t["history"]),
                "memories": list(t["memories"]),
                "user_utterance": t["user"],
                "evidence_keywords": list(t["keywords"]),
                "no_future_events": True,
                "synthetic_only": True,
            })
    return rows


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    rows = build_scenarios()
    out = DATA / "scenarios_a8.jsonl"
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print("A8_SCENARIOS_WRITTEN", len(rows), str(out))


if __name__ == "__main__":
    main()
