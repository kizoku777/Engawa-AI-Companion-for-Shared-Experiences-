#!/usr/bin/env python3
"""Create deterministic A7.2 scenario subsets from A7 scenarios (no future info added)."""
from __future__ import annotations
import collections
import copy
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
import a72_core as C


def write(path, rows):
    Path(path).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(path.name, len(rows), collections.Counter(r["mode"] for r in rows))


def main():
    scs = C.load_scenarios()
    rows = [scs[k] for k in sorted(scs)]
    # user scenarios: all existing 52 + 9 new critical type cases (total 61)
    users = [copy.deepcopy(r) for r in rows if r.get("user_utterance")]
    new_cases = [
        ("stop_request", "もうやめて、静かにして", "duo", "quiet", "今どうすればいい？"),
        ("stop_request", "会話を止めて", "single", "daily", "どう解くの？"),
        ("correction", "違う、左だよ", "duo", "action", "右？"),
        ("call", "ミナ、聞こえる？", "single", "quiet", "今どう思う？"),
        ("others_conversation", "友達が話してる", "duo", "daily", "今の状況は？"),
        ("game_audio", "BGMが変わった", "single", "rpg", "結界どうする？"),
        ("video_line", "動画のセリフが聞こえた", "duo", "daily", "これ合ってる？"),
        ("misrecognition", "空耳かもしれない、聞き間違い？", "single", "horror", "後ろに何かいる？"),
        ("laugh", "あはは、それ面白すぎ", "duo", "daily", "難しいね"),
    ]
    base_by_mode_genre = {}
    for r in rows:
        base_by_mode_genre.setdefault((r["mode"], r["genre"]), r)
    for i, (utype, utt, mode, genre, old_u) in enumerate(new_cases):
        src = base_by_mode_genre.get((mode, genre)) or rows[0]
        sc = copy.deepcopy(src)
        sc["id"] = f"a72_u{i:03d}"
        sc["mode"] = mode
        sc["genre"] = genre
        sc["user_utterance"] = utt
        if mode == "single":
            sc["persona_b"] = ""
            sc["emotion_b"] = None
            sc["relationship"]["a_b"] = None
        else:
            if not sc.get("persona_b"):
                alt = base_by_mode_genre.get(("duo", genre)) or next(r for r in rows if r["mode"] == "duo")
                sc["persona_b"] = alt["persona_b"]; sc["emotion_b"] = alt["emotion_b"]
                sc["relationship"]["a_b"] = alt["relationship"].get("a_b") or "同じゲームを一緒に遊ぶ友人"
        users.append(sc)
    write(DATA / "scenarios_a72_user.jsonl", users)

    # format subset: 8 scenes (4 single/4 duo) covering genres and user/no-user
    chosen = []
    for mode in ("single", "duo"):
        pool = [r for r in rows if r["mode"] == mode]
        rng = random.Random(7220 + (0 if mode == "single" else 1))
        rng.shuffle(pool)
        picked = []
        genres = set()
        for r in pool:
            if r["genre"] not in genres:
                picked.append(r); genres.add(r["genre"])
            if len(picked) == 4:
                break
        chosen.extend(picked)
    chosen.sort(key=lambda r: r["id"])
    write(DATA / "scenarios_a72_format.jsonl", chosen)

    # single subset: 12 single scenes across genres
    single_pool = [r for r in rows if r["mode"] == "single"]
    rng = random.Random(7221)
    # one per genre first
    byg = collections.defaultdict(list)
    for r in single_pool:
        byg[r["genre"]].append(r)
    picked = []
    for g in sorted(byg):
        rng.shuffle(byg[g]); picked.append(byg[g][0])
    while len(picked) < 12:
        cand = [r for r in single_pool if r not in picked]
        picked.append(rng.choice(cand))
    picked = sorted(picked[:12], key=lambda r: r["id"])
    write(DATA / "scenarios_a72_single.jsonl", picked)

    # banter subset: 12 duo scenes across genres
    duo_pool = [r for r in rows if r["mode"] == "duo"]
    rng = random.Random(7222)
    byg = collections.defaultdict(list)
    for r in duo_pool:
        byg[r["genre"]].append(r)
    picked = []
    for g in sorted(byg):
        rng.shuffle(byg[g]); picked.append(byg[g][0])
    while len(picked) < 12:
        cand = [r for r in duo_pool if r not in picked]
        picked.append(rng.choice(cand))
    picked = sorted(picked[:12], key=lambda r: r["id"])
    write(DATA / "scenarios_a72_banter.jsonl", picked)

    # retry subset: 16 scenarios where original H failed strict parse (latest A7 row)
    rows_map = C.load_a7_unique_rows()
    h_fail = []
    for (sid, m), r in sorted(rows_map.items()):
        if m != "H":
            continue
        sc = scs.get(sid)
        if not sc:
            continue
        p = C.canonical_parse(r, sc["mode"])
        if not p["strict_parse"]:
            h_fail.append((sid, sc, r))
    rng = random.Random(7223)
    singles = [x for x in h_fail if x[1]["mode"] == "single"]
    duos = [x for x in h_fail if x[1]["mode"] == "duo"]
    rng.shuffle(singles); rng.shuffle(duos)
    picked_fail = (singles[:8] + duos[:8])
    # fill if not enough in one mode
    all_sorted = singles + duos
    while len(picked_fail) < min(16, len(h_fail)):
        for x in h_fail:
            if x not in picked_fail:
                picked_fail.append(x); break
    picked_fail = sorted(picked_fail[:16], key=lambda x: x[0])
    write(DATA / "scenarios_a72_retry.jsonl", [x[1] for x in picked_fail])
    targets = [{"scenario_id": sid, "mode": sc["mode"], "method": "H",
                "original_strict_parse": False, "original_parse_error": r.get("parse_error"),
                "original_timed_out": bool(r.get("timed_out")),
                "original_tokens": (r.get("tokens") or {}).get("total_accounted"),
                "original_empty": not bool((r.get("assistant_text") or "").strip())} for sid, sc, r in picked_fail]
    (ROOT / "results" / "retry_targets.json").write_text(json.dumps(targets, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("retry targets", len(targets), collections.Counter(t["mode"] for t in targets))


if __name__ == "__main__":
    main()
