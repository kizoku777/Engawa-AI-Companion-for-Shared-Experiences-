#!/usr/bin/env python3
"""Phase 8: deterministic custom unseen game environment (not used in training).

Emits timed events and screen/HUD state for a lighthouse-island management/
exploration game. Used to compare old (base prompt) vs new (adapted) commentary.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def simulate(seed: int = 20261223, duration_sec: int = 600, interval_sec: float = 5.0):
    rng = random.Random(seed)
    state = {"day": 1, "time": 6.5, "coins": 1200, "wood": 8, "stone": 2, "food": 6,
             "workers": 2, "lanterns": 0, "quota": 5, "threat": 0, "weather": "晴れ"}
    events = []
    t = 4.0
    idx = 0
    kinds = [
        ("海岸で流木を{n}本拾った", lambda n: state.update(wood=state["wood"] + n) or f"木材が{n}本増えた"),
        ("岩場で石材を{n}個集めた", lambda n: state.update(stone=state["stone"] + n) or f"石材が{n}個増えた"),
        ("漁網に魚が{n}匹かかった", lambda n: state.update(food=state["food"] + n) or f"食料が{n}匹増えた"),
        ("交易船が到着して{n}コインを受け取った", lambda n: state.update(coins=state["coins"] + n) or f"コインが{n}増えた"),
        ("灯台のレンズを1つ組み立てた", lambda n: state.update(lanterns=state["lanterns"] + 1) or "灯台の明かりが1段階明るくなった"),
    ]
    while t <= duration_sec:
        idx += 1
        state["time"] += interval_sec / 60.0
        if state["time"] >= 24.0:
            state["time"] -= 24.0
            state["day"] += 1
            state["food"] = max(0, state["food"] - state["workers"])
        roll = rng.random()
        if roll < 0.16:
            state["threat"] += 1
            ev = rng.choice([
                "北の崖に海賊の小船が2隻現れた",
                "霧の向こうからゾンビの足音が近づいてくる",
                "夜の海で光る触手が見えた",
                "村の倉庫から食料が1つ消えていた",
            ])
            kind = "threat"
            speaker = "P"
        elif roll < 0.36:
            n = rng.choice([2, 3, 4])
            desc, fn = rng.choice(kinds[:2])
            ev = desc.format(n=n) + "。" + fn(n)
            kind = "resource"
            speaker = "G"
        elif roll < 0.52:
            n = rng.choice([2, 3])
            desc, fn = rng.choice(kinds[2:4])
            ev = desc.format(n=n) + "。" + fn(n)
            kind = "resource"
            speaker = "G"
        elif roll < 0.68:
            if state["wood"] >= 3 and state["stone"] >= 1:
                state["wood"] -= 3
                state["stone"] -= 1
                state["lanterns"] += 1
                ev = f"木材3と石材1を使って灯台の部品を作った（現在{state['lanterns']}個）"
                kind = "build"
            else:
                ev = "建材が足りず、建築予定の柵がまだ完成していない"
                kind = "fail"
            speaker = "G"
        elif roll < 0.82:
            w = rng.choice(["晴れ", "雨", "霧", "強風"])
            state["weather"] = w
            ev = rng.choice([
                f"天気が{w}に変わった",
                f"{w}のなか、作業員が足場を補修している",
                f"波が高くなってきて、岸辺の樽が流された",
            ])
            kind = "weather"
            speaker = "P"
        else:
            worker = rng.choice(["ミナ", "ソラ", "カイ", "ユイ"])
            ev = rng.choice([
                f"作業員の{worker}が灯台の階段を掃除している",
                f"{worker}が「お腹すいた」と言いながら木材を運んでいる",
                f"{worker}が昼寝を始めて、作業が止まった",
                f"{worker}が新しい島の住人を連れてきた",
            ])
            kind = "worker"
            speaker = rng.choice(["G", "P"])
        if state["workers"] < 5 and state["coins"] >= 300 and rng.random() < 0.12:
            state["coins"] -= 300
            state["workers"] += 1
            ev += f"／コイン300で作業員を1人雇い、合計{state['workers']}人になった"
        if rng.random() < 0.10:
            state["quota"] -= 1
            ev += f"／灯台の点灯ノルマまで残り{max(0, state['quota'])}"
        state["time"] = round(state["time"], 2)
        hud = (f"Day {state['day']} {int(state['time']):02d}:{int((state['time'] % 1) * 60):02d} "
               f"コイン{state['coins']} 木材{state['wood']} 石材{state['stone']} 食料{state['food']} "
               f"作業員{state['workers']} 灯台{state['lanterns']} 脅威{state['threat']} 天気{state['weather']}")
        events.append({"index": idx - 1, "t_ms": int(round(t * 1000)), "kind": kind,
                       "event": ev, "speaker_hint": speaker,
                       "state": dict(state), "hud": hud, "severity": round(rng.uniform(0.2, 0.9), 2)})
        gap = rng.choice([4.0, 4.5, 5.0, 5.5, 6.0, 7.0])
        t += gap
    return events


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration-sec", type=int, default=600)
    ap.add_argument("--seed", type=int, default=20261223)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    events = simulate(args.seed, args.duration_sec)
    text = "\n".join(json.dumps(e, ensure_ascii=False) for e in events)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(json.dumps({"events": len(events), "duration_sec": args.duration_sec, "first": events[0]["event"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
