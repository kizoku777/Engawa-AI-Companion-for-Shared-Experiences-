#!/usr/bin/env python3
"""
Builds 3 full ~10-minute timeline scenarios (00:00 -> 10:00) routed through the actual
adapter pipeline (Methods A, E_lite, E_full).
Explicitly labeled as SYNTHETIC dialogue logs routed through the real adapter logic.
Zero embedded images or base64 data.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evaluate_independent_and_ablation as ev

OUT_PATH = os.path.join(os.path.dirname(HERE), "demo", "long_scenarios_10min.json")

def build_turn(t_sec, act, user_u, ai_u, occ_dom, occ_int,
               mv=0.0, ma=0.25, energy=0.65, sleepiness=0.2,
               user_distress=False, humor="none", humor_serious=False,
               conf=0.90, contested=False, topic_changed=False,
               hist=0.35, fam=0.72, persona=1.0, prev="normal_close", rep=0, dup=False):
    r = {
        "activity": act, "user_utterance": user_u, "utterance": ai_u,
        "mood_valence": mv, "mood_arousal": ma, "mood_energy": energy, "mood_sleepiness": sleepiness,
        "occ_dominant": occ_dom, "occ_intensity": occ_int,
        "occ_secondary": "", "occ_secondary_intensity": 0.0,
        "user_distress": user_distress, "humor_mode": humor, "humor_serious": humor_serious,
        "confidence": conf, "contested": contested, "topic_changed": topic_changed,
        "shared_history_valence": hist, "familiarity": fam, "persona_expressiveness": persona,
        "prev_preset": prev, "prev_repeat_count": rep, "duplicate_evidence": dup,
    }
    return {
        "t_sec": t_sec,
        "time_label": f"{t_sec//60:02d}:{t_sec%60:02d}",
        "activity": act,
        "user_utterance": user_u,
        "ai_utterance": ai_u,
        "occ_dominant": occ_dom,
        "occ_intensity": occ_int,
        "humor_mode": humor,
        "confidence": conf,
        "contested": contested,
        "topic_changed": topic_changed,
        "familiarity": fam,
        "persona_expressiveness": persona,
        "mood_sleepiness": sleepiness,
        "methods": {
            "A_naive_occ": ev.naive_a(r),
            "E_lite": ev.run_adapter(r, use_memory=False, use_persona=False, use_intensity=True, use_guard=True, use_temporal=True),
            "E_full": ev.run_adapter(r, use_memory=True, use_persona=True, use_intensity=True, use_guard=True, use_temporal=True),
        },
    }

def expand_scenario(sid, title, desc, beats, total_turns):
    turns = []
    step = 600 // total_turns
    prev_full = "normal_close"
    rep = 0
    for i in range(total_turns):
        b = beats[i % len(beats)]
        t_sec = min(600, i * step)
        # Apply natural fatigue ramp near end of 10-min daily/late session
        slp = b.get("sleepiness", 0.2)
        eng = b.get("energy", 0.65)
        if sid == "daily_10min" and i >= total_turns - 5:
            slp = 0.80
            eng = 0.24
        turn = build_turn(
            t_sec, b["act"], b["user"], b["ai"], b["occ"], b["oi"],
            mv=b.get("mv", 0.1), ma=b.get("ma", 0.3), energy=eng, sleepiness=slp,
            user_distress=b.get("distress", False), humor=b.get("humor", "none"),
            humor_serious=b.get("serious", False), conf=b.get("conf", 0.90),
            contested=b.get("contested", False), topic_changed=b.get("tc", False),
            hist=b.get("hist", 0.40), fam=b.get("fam", 0.78), persona=b.get("persona", 1.0),
            prev=prev_full, rep=rep, dup=b.get("dup", False),
        )
        cur_p = turn["methods"]["E_full"]["preset"]
        rep = rep + 1 if cur_p == prev_full else 1
        prev_full = cur_p
        turn["turn"] = i + 1
        turns.append(turn)
    return {
        "id": sid,
        "title": title,
        "description": desc,
        "duration_sec": 600,
        "log_origin": "synthetic_dialogue_routed_through_real_adapter_pipeline",
        "log_origin_label": "合成会話ログ（実アダプター論理経路を通過）",
        "turns": turns,
    }

def main():
    daily_beats = [
        {"act":"雑談","user":"おはよう〜","ai":"おはようございます！今日もよく眠れましたか？","occ":"joy","oi":0.52,"mv":0.45},
        {"act":"雑談","user":"まあまあかな","ai":"なるほど、少しずつペースを上げていきましょうね","occ":"neutral","oi":0.25},
        {"act":"雑談","user":"褒めるけど本当に頼りになるよ","ai":"そ、そんなに褒められると照れちゃいます〜","occ":"gratitude","oi":0.65,"mv":0.6},
        {"act":"雑談","user":"そういえば友達は怒ってたよ","ai":"友達は怒っていたと聞きました。事情が気になりますね","occ":"anger","oi":0.82},
        {"act":"雑談","user":"まあ大したことじゃなかったけど","ai":"そういうことでしたか、ひと安心ですね","occ":"relief","oi":0.55},
        {"act":"勉強","user":"","ai":"","occ":"neutral","oi":0.15},
        {"act":"勉強","user":"この式あってる？","ai":"ここは符号を気をつけると解きやすいですよ","occ":"hope","oi":0.40},
        {"act":"雑談","user":"ふぅ疲れたよ","ai":"お疲れさまです。少し肩の力を抜いてくださいね","occ":"distress","oi":0.55,"distress":True},
        {"act":"雑談","user":"嬉しくないわけじゃないんだけどね","ai":"嬉しくないわけじゃないんですね、分かります","occ":"joy","oi":0.55},
        {"act":"雑談","user":"よし休憩しよう","ai":"ゆっくり休みましょう、今日もよく頑張りましたね","occ":"relief","oi":0.60,"sleepiness":0.76,"energy":0.25},
    ]

    coview_beats = [
        {"act":"ゲーム","user":"ボス戦はじまるぞ","ai":"さあ、集中していきましょう！","occ":"hope","oi":0.55},
        {"act":"ゲーム","user":"あ、前の台詞がここで！","ai":"あっ！さっきの台詞、ここにつながっていますよ！","occ":"admiration","oi":0.72},
        {"act":"ゲーム","user":"うわっ攻撃きた！","ai":"きゃああっ！？そこは危ないですってば！","occ":"fear","oi":0.88},
        {"act":"ゲーム","user":"ギリギリ回避した！","ai":"ふぅ、セーフでした。ほっと安心しました","occ":"relief","oi":0.65,"tc":True},
        {"act":"ゲーム","user":"勝ったぞーー！","ai":"やったー！一発で大成功ですよーっ！","occ":"joy","oi":0.86,"mv":0.85},
        {"act":"ゲーム","user":"また勝った！","ai":"またクリアできましたね！すごい安定感です","occ":"joy","oi":0.84,"mv":0.85},
        {"act":"ゲーム","user":"3連勝だ！","ai":"もう3連勝ですか、やったー、順調ですね！","occ":"joy","oi":0.82,"mv":0.82},
        {"act":"ゲーム","user":"4連勝だ！","ai":"やったー、完璧な流れです！","occ":"joy","oi":0.85,"mv":0.85},
        {"act":"アニメ","user":"うっ、あのキャラが…","ai":"……いい場面ですね。胸がいっぱいです","occ":"distress","oi":0.65,"tc":True,"distress":True},
        {"act":"アニメ","user":"","ai":"","occ":"neutral","oi":0.18,"dup":True},
    ]

    complex_beats = [
        {"act":"雑談","user":"実はちょっと落ち込んでて","ai":"話してくれてありがとうございます。急がなくていいですよ","occ":"joy","oi":0.70,"distress":True,"tc":True},
        {"act":"ゲーム","user":"気分転換にやったらまた自爆した","ai":"さすがの華麗なる自爆ルートですね","occ":"joy","oi":0.75,"humor":"irony","tc":True},
        {"act":"ゲーム","user":"もう一回やらせて笑","ai":"なんてね、ちょっとずるいぞー笑","occ":"anger","oi":0.72,"humor":"joke"},
        {"act":"ゲーム","user":"勝てたけど次は怖い","ai":"勝てたのは嬉しいけど、次はかなり不安ですね","occ":"joy","oi":0.70},
        {"act":"雑談","user":"さっきの画面なんだった？","ai":"少し不確かで判断できませんね","occ":"anger","oi":0.88,"conf":0.28,"contested":True},
        {"act":"雑談","user":"あ、普通に勝ってたらしい","ai":"あ、訂正です！ほっと安心しました","occ":"relief","oi":0.70,"tc":True},
        {"act":"アニメ","user":"コメント欄の反応どう？","ai":"「絶対に勝てる」と主人公が言っていますね","occ":"joy","oi":0.85},
        {"act":"雑談","user":"いやほんと全然楽しくなかった","ai":"そうですか、無理に楽しまなくてもいいですよ","occ":"joy","oi":0.80},
        {"act":"ゲーム","user":"このルール絶対おかしい！","ai":"本当にひどいです、これはちゃんと抗議すべきです！","occ":"anger","oi":0.82,"serious":True,"persona":1.30},
        {"act":"ゲーム","user":"（控えめ人格なら）","ai":"その不公正な挙動は許せませんね。","occ":"anger","oi":0.80,"serious":True,"persona":0.65},
        {"act":"雑談","user":"えっ急に画面暗転！","ai":"えっ！？今の切り替わりは予想外でした！","occ":"surprise","oi":0.82,"persona":1.30},
        {"act":"雑談","user":"あ、ただの演出だった笑","ai":"お腹が痛くなるくらい笑いましたよ！","occ":"distress","oi":0.60},
    ]

    scenarios = [
        expand_scenario("daily_10min", "日常会話（10分）", "朝の挨拶・照れ・第三者報告・勉強静観・疲労労い・眠気移行までを含む10分間", daily_beats, 36),
        expand_scenario("coview_10min", "アニメ・ゲーム共同体験（10分）", "伏線発見・ピンチ・安心着地・4連勝反復疲れ抑止・感動共感・重複抑止を含む10分間", coview_beats, 38),
        expand_scenario("complex_10min", "複雑な会話（10分）", "遠回し困窮・皮肉・冗談・対比節・不確実棄権・訂正・引用・否定・本気怒り・人格差を含む10分間", complex_beats, 38),
    ]

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(scenarios, f, ensure_ascii=False, indent=2)
    print(f"Wrote 3 x 10-min synthetic timeline scenarios ({sum(len(s['turns']) for s in scenarios)} turns) to {OUT_PATH}")

if __name__ == "__main__":
    main()
