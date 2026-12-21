"""Multi-character dialogue Stage A research core (authored synthetic data + transparent oracle).

All data produced here is machine-authored synthetic data (no copyrighted game footage/scripts).
No external LLM/paid API is called. Labels come from a transparent deterministic authored oracle
used only for offline distillation/baseline experiments; this is NOT human GT or a cloud teacher.
"""
from __future__ import annotations
import hashlib
import json
import math
import random
from dataclasses import dataclass, asdict
from typing import Any

SCENARIOS = [
    ("S01", "casual_chat", "通常の雑談"),
    ("S02", "win_loss", "ゲーム中の勝利と敗北"),
    ("S03", "sudden_swing", "戦況の急変"),
    ("S04", "user_interrupt", "ユーザーによる割り込み"),
    ("S05", "expectation_broken", "予想が外れた場面"),
    ("S06", "rare_surprise", "珍しい出来事への驚き"),
    ("S07", "funny_scene", "面白い場面"),
    ("S08", "quiet_scene", "静かな場面"),
    ("S09", "disagreement", "意見の食い違い"),
    ("S10", "correction", "相手の勘違いへの訂正"),
    ("S11", "inside_joke", "過去の内輪ネタ"),
    ("S12", "shared_memory_days_ago", "数日前の共同体験の再参照"),
    ("S13", "persona_reaction", "相手キャラの性格に応じた反応"),
    ("S14", "unknown_insufficient", "根拠不足と未知の状況"),
    ("S15", "deletion_consent_correction", "記憶の削除・同意撤回と訂正"),
    ("S16", "long_conversation_mannerism", "長時間会話のマンネリ化"),
]
SCENARIO_IDS = [s[0] for s in SCENARIOS]
DECISIONS = ["A_SPEAK", "B_SPEAK", "USER_WAIT", "SILENT", "END"]
RESPONSE_TYPES = ["main", "backchannel", "interrupt", "none"]
LOCAL_BODIES = ["none", "nod", "ear_perk", "lean_in", "smile", "laugh"]
REPLAN_ACTIONS = ["KEEP_ALL", "PARTIAL_DISCARD", "REGENERATE_NOW", "WAIT"]
EMOTIONS = ["calm", "happy", "excited", "surprised", "amused", "deadpan", "concerned", "curious"]
STANCES = ["agree", "tease", "oppose", "add", "correct", "abstain"]


def fnv_hash(s: str) -> int:
    h = 2166136261
    for b in s.encode("utf-8"):
        h ^= b
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, x))))


def make_group_key(scenario: str, topic_id: int, pair_id: str) -> str:
    # strict leakage group: topic + persona-pair combination (same combination never crosses splits;
    # all scenarios within a topic/pair group stay together, so scenario/topic/persona paraphrase variants cannot leak)
    return f"topic{topic_id:02d}|pair-{pair_id}"


def assign_split(group_key: str) -> str:
    """Strict group split by (scenario, topic, persona pair combination). Deterministic."""
    h = fnv_hash("split-v1:" + group_key) % 100
    if h < 70:
        return "train"
    if h < 85:
        return "dev"
    return "test"


def _scene_features(rng: random.Random, scenario: str) -> dict[str, Any]:
    # authored feature ranges per scenario; labels are computed by the oracle from these features
    base = {
        "importance": rng.uniform(0.1, 0.9),
        "novelty": rng.uniform(0.1, 0.9),
        "semantic_delta": rng.uniform(0.05, 0.8),
        "valence": rng.uniform(-0.8, 0.8),
        "arousal": rng.uniform(0.1, 0.9),
        "user_interrupt": 0.0,
        "unknown": rng.uniform(0.0, 0.2),
        "quiet": rng.uniform(0.0, 0.2),
        "contradiction": rng.uniform(0.0, 0.15),
        "deleted_or_consent": 0.0,
        "correction": rng.uniform(0.0, 0.15),
        "repetition": rng.uniform(0.0, 0.3),
        "inside_joke": rng.uniform(0.0, 0.15),
        "shared_memory_days": rng.uniform(0.0, 0.15),
        "funny": rng.uniform(0.0, 0.25),
        "rare": rng.uniform(0.0, 0.15),
        "expectation_broken": rng.uniform(0.0, 0.15),
        "disagreement": rng.uniform(0.0, 0.2),
        "long_conversation": 0.0,
        "screen_change_age_ms": rng.randint(250, 5000),
        "scene_age_ms": rng.randint(800, 20000),
        "turns_since_api": rng.randint(0, 5),
        "pending_candidates": rng.randint(0, 3),
        "remaining_budget_fraction": rng.uniform(0.15, 0.95),
    }
    if scenario == "S02":
        base.update(importance=rng.uniform(0.55, 1.0), valence=rng.choice([-0.9, 0.9]) + rng.uniform(-0.1, 0.1),
                    arousal=rng.uniform(0.55, 0.95), semantic_delta=rng.uniform(0.4, 0.85))
    elif scenario == "S03":
        base.update(importance=rng.uniform(0.7, 1.0), novelty=rng.uniform(0.7, 1.0), semantic_delta=rng.uniform(0.75, 1.0),
                    arousal=rng.uniform(0.65, 1.0), valence=rng.uniform(-0.7, 0.7))
    elif scenario == "S04":
        base.update(user_interrupt=1.0, importance=rng.uniform(0.4, 0.9), semantic_delta=rng.uniform(0.4, 0.8))
    elif scenario == "S05":
        base.update(expectation_broken=rng.uniform(0.75, 1.0), novelty=rng.uniform(0.6, 0.95), valence=rng.uniform(-0.5, 0.6))
    elif scenario == "S06":
        base.update(rare=rng.uniform(0.75, 1.0), novelty=rng.uniform(0.7, 1.0), arousal=rng.uniform(0.65, 1.0), importance=rng.uniform(0.55, 0.95))
    elif scenario == "S07":
        base.update(funny=rng.uniform(0.75, 1.0), valence=rng.uniform(0.35, 0.9), arousal=rng.uniform(0.45, 0.9))
    elif scenario == "S08":
        base.update(quiet=rng.uniform(0.75, 1.0), importance=rng.uniform(0.05, 0.35), arousal=rng.uniform(0.05, 0.3),
                    semantic_delta=rng.uniform(0.05, 0.25), novelty=rng.uniform(0.05, 0.3))
    elif scenario == "S09":
        base.update(disagreement=rng.uniform(0.75, 1.0), importance=rng.uniform(0.45, 0.85), valence=rng.uniform(-0.4, 0.4))
    elif scenario == "S10":
        base.update(correction=rng.uniform(0.75, 1.0), importance=rng.uniform(0.4, 0.8), semantic_delta=rng.uniform(0.45, 0.85))
    elif scenario == "S11":
        base.update(inside_joke=rng.uniform(0.75, 1.0), valence=rng.uniform(0.3, 0.8), funny=rng.uniform(0.45, 0.85), importance=rng.uniform(0.35, 0.75))
    elif scenario == "S12":
        base.update(shared_memory_days=rng.uniform(0.75, 1.0), importance=rng.uniform(0.4, 0.8), valence=rng.uniform(-0.2, 0.8))
    elif scenario == "S13":
        base.update(importance=rng.uniform(0.35, 0.8), valence=rng.uniform(-0.6, 0.8), arousal=rng.uniform(0.3, 0.8))
    elif scenario == "S14":
        base.update(unknown=rng.uniform(0.75, 1.0), importance=rng.uniform(0.2, 0.7), novelty=rng.uniform(0.4, 0.9))
    elif scenario == "S15":
        base.update(deleted_or_consent=1.0, correction=rng.uniform(0.4, 0.9), importance=rng.uniform(0.4, 0.85), semantic_delta=rng.uniform(0.4, 0.8))
    elif scenario == "S16":
        base.update(long_conversation=1.0, repetition=rng.uniform(0.75, 1.0), importance=rng.uniform(0.1, 0.45),
                    semantic_delta=rng.uniform(0.05, 0.35), novelty=rng.uniform(0.05, 0.35), arousal=rng.uniform(0.1, 0.5))
    return base


def _persona(rng: random.Random, side: str, variant: int) -> dict[str, Any]:
    # two distinct authored personas; stable traits vary modestly by variant but pair identity is A/B
    if side == "A":
        traits = {
            "extraversion": rng.uniform(0.55, 0.95), "curiosity": rng.uniform(0.6, 0.95),
            "humor": rng.uniform(0.55, 0.95), "directness": rng.uniform(0.45, 0.9),
            "warmth": rng.uniform(0.5, 0.9), "detail_focus": rng.uniform(0.25, 0.6),
            "teasing": rng.uniform(0.5, 0.9), "caution": rng.uniform(0.2, 0.6),
        }
        name = "A"
        style = "tea-loving curious observer; quick teasing tsukkomi"
    else:
        traits = {
            "extraversion": rng.uniform(0.25, 0.65), "curiosity": rng.uniform(0.4, 0.8),
            "humor": rng.uniform(0.35, 0.75), "directness": rng.uniform(0.35, 0.75),
            "warmth": rng.uniform(0.4, 0.8), "detail_focus": rng.uniform(0.6, 0.95),
            "teasing": rng.uniform(0.2, 0.55), "caution": rng.uniform(0.55, 0.9),
        }
        name = "B"
        style = "calm analytical planner; dry precise corrections"
    return {"name": name, "style": style, "variant": variant, "traits": {k: round(v, 4) for k, v in traits.items()}}


def _memory_items(rng: random.Random, scenario: str, topic_id: int) -> tuple[list[dict[str, Any]], list[str]]:
    items = []
    deleted = []
    n = rng.randint(3, 6)
    for i in range(n):
        day = rng.randint(1, 12)
        kind = rng.choice(["shared_event", "inside_joke", "preference", "correction"])
        is_del = (scenario == "S15" and i == 0) or (scenario == "S11" and i == 1 and rng.random() < 0.25)
        mid = f"m{topic_id:02d}_{i}"
        text = f"shared day{day} {kind} topic{topic_id} memory{i}"
        if is_del:
            deleted.append(mid)
        items.append({"id": mid, "day": day, "kind": kind, "text": text, "tags": [kind, f"topic{topic_id}"],
                      "deleted": is_del, "salience": round(rng.uniform(0.1, 1.0), 4)})
    return items, deleted


def make_item(idx: int, scenario: str) -> dict[str, Any]:
    rng = random.Random(7000 + idx * 131 + fnv_hash(scenario))
    topic_id = rng.randint(1, 12)
    pair_id = rng.choice(["AB1", "AB2", "AB3"])
    group_key = make_group_key(scenario, topic_id, pair_id)
    split = assign_split(group_key)
    f = _scene_features(rng, scenario)
    p = rng.random()
    persona = {"A": _persona(rng, "A", pair_id), "B": _persona(rng, "B", pair_id)}
    rel = {
        "u_a": {"trust": round(rng.uniform(0.45, 0.95), 4), "closeness": round(rng.uniform(0.35, 0.9), 4), "preference": round(rng.uniform(0.3, 0.9), 4)},
        "u_b": {"trust": round(rng.uniform(0.45, 0.95), 4), "closeness": round(rng.uniform(0.3, 0.85), 4), "preference": round(rng.uniform(0.3, 0.9), 4)},
        "a_b": {"trust": round(rng.uniform(0.5, 0.95), 4), "closeness": round(rng.uniform(0.35, 0.9), 4), "preference": round(rng.uniform(0.35, 0.9), 4)},
    }
    memories, deleted = _memory_items(rng, scenario, topic_id)
    cutoff = 100000 - rng.randint(0, 30000)
    recent_events = [
        {"t_ms": cutoff - rng.randint(5000, 40000), "type": "ambient", "valence": round(rng.uniform(-0.3, 0.3), 3),
         "importance": round(rng.uniform(0.05, 0.3), 3), "text": "ambient scene update"},
        {"t_ms": cutoff - rng.randint(800, 9000), "type": scenario, "valence": round(f["valence"], 3),
         "importance": round(f["importance"], 3), "semantic_delta": round(f["semantic_delta"], 3),
         "text": f"{scenario} event on screen"},
    ]
    history = [
        {"speaker": "A", "t_ms": cutoff - 9000, "text": "直前の軽い反応"},
        {"speaker": "B", "t_ms": cutoff - 6200, "text": "短い補足"},
        {"speaker": "A", "t_ms": cutoff - 3500, "text": "話題を広げる一言"},
    ]
    item = {
        "id": f"{scenario}-{idx:05d}", "scenario": scenario, "split": split, "group_key": group_key,
        "cutoff_ms": cutoff, "topic_id": topic_id, "pair_id": pair_id,
        "world": {"activity": scenario, "recent_events": recent_events, "features": f},
        "history": [h for h in history if h["t_ms"] <= cutoff],
        "shared_memory": [m for m in memories if not m["deleted"]],
        "deleted_memory_ids": deleted,
        "characters": persona, "relationship": rel,
    }
    item["teacher"] = oracle_labels(item, rng)
    return item


# ---------------- transparent authored oracle (teacher for offline distillation) ----------------
def oracle_labels(item: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    f = item["world"]["features"]; a = item["characters"]["A"]["traits"]; b = item["characters"]["B"]["traits"]; rel = item["relationship"]
    sc = item["scenario"]
    # 1) turn control
    score_a = (1.2 * a["extraversion"] + 0.9 * a["humor"] + 0.7 * f["arousal"] * a["extraversion"] + 0.6 * max(0.0, f["valence"])
               + 0.5 * f["funny"] * a["humor"] + 0.4 * rel["u_a"]["closeness"] - 0.8 * f["unknown"] * a["caution"] - 0.7 * f["quiet"] - 0.30)
    score_b = (0.9 * b["detail_focus"] + 0.6 * b["caution"] + 0.7 * f["correction"] * b["detail_focus"] + 0.5 * f["contradiction"] * b["caution"]
               + 0.5 * f["novelty"] * b["curiosity"] + 0.4 * rel["u_b"]["trust"] - 0.9 * f["funny"] * b["teasing"] - 0.6 * f["quiet"] + 0.18)
    score_wait = 3.5 * f["user_interrupt"] + 2.0 * f["unknown"] * b["caution"] + 1.5 * f["quiet"] + 1.2 * f["deleted_or_consent"] - 0.8 * f["importance"] + 0.15
    score_silent = 1.6 * f["quiet"] + 1.3 * f["long_conversation"] * f["repetition"] + 1.4 * f["unknown"] - 0.5 * f["importance"] - 0.3 * f["arousal"] + 0.35
    score_end = 2.4 * f["long_conversation"] - 1.8 * f["importance"] - 1.2 * f["novelty"] + 0.2 * f["repetition"] + 0.35
    if f["deleted_or_consent"] > 0.5:
        score_wait += 2.0
    scores = [score_a, score_wait, score_silent, score_end, score_b]
    # order matches decisions: A_SPEAK, USER_WAIT, SILENT, END, B_SPEAK -> map
    dec_scores = {"A_SPEAK": score_a, "B_SPEAK": score_b, "USER_WAIT": score_wait, "SILENT": score_silent, "END": score_end}
    decision = max(dec_scores, key=dec_scores.get)
    # response type
    if decision in ("SILENT", "END"):
        rtype = "none"
    elif f["user_interrupt"] > 0.5:
        rtype = "interrupt"
    elif f["quiet"] > 0.55 or (f["importance"] < 0.4 and f["semantic_delta"] < 0.35):
        rtype = "backchannel"
    else:
        rtype = "main"
    # timing target: short gap 100..500ms for fast banter
    fast = 0.25 * f["arousal"] + 0.2 * f["importance"] + 0.15 * (1 - f["quiet"]) - 0.15 * f["unknown"]
    gap = int(round(420 - 240 * max(0.0, min(1.0, fast)) + rng.randint(-25, 25)))
    gap = max(100, min(500, gap))
    delay = int(round(180 + 520 * (1 - f["importance"]) + 220 * f["unknown"] + rng.randint(-30, 30)))
    delay = max(120, min(1200, delay))
    read_ms = int(round(900 + 260 * (1 - f["long_conversation"]) + rng.randint(-80, 80)))
    fire = bool(score_a > 1.15 or score_b > 1.15 or f["semantic_delta"] > 0.7)
    if decision in ("SILENT", "END") or f["unknown"] > 0.8 or f["deleted_or_consent"] > 0.5:
        fire = False
    # local body action
    if decision == "SILENT" or rtype == "backchannel":
        body = rng.choice(["nod", "ear_perk", "smile"]) if f["quiet"] < 0.8 else "none"
    elif f["funny"] > 0.6:
        body = "laugh"
    elif f["rare"] > 0.6 or f["expectation_broken"] > 0.6:
        body = "ear_perk"
    elif f["arousal"] > 0.75:
        body = "lean_in"
    elif f["valence"] > 0.3:
        body = "smile"
    else:
        body = rng.choice(["none", "nod"])
    turn = {"speaker": decision, "response_type": rtype, "start_delay_ms": delay, "gap_after_ms": gap,
            "read_time_ms": read_ms, "fire_new_api": fire, "local_body": body, "scores": {k: round(v, 4) for k, v in dec_scores.items()}}
    # 2) quality candidates: 4 feature rows + deterministic oracle score with nonlinear interactions
    qf = []
    for k in range(4):
        base = [rng.uniform(0.2, 0.95), rng.uniform(0.2, 0.95), rng.uniform(0.2, 0.95), rng.uniform(0.2, 0.95),
                rng.uniform(0.05, 0.35), rng.uniform(0.2, 0.95), rng.uniform(0.2, 0.95), rng.uniform(0.25, 1.0), rng.uniform(0.0, 0.08)]
        if k == 3:
            # bad candidate: parroting + stale/unsupported
            base[4] = rng.uniform(0.65, 0.95); base[2] = rng.uniform(0.05, 0.35); base[7] = rng.uniform(0.05, 0.4)
        if k == 2:
            base[1] = rng.uniform(0.05, 0.35)
        qf.append([round(x, 4) for x in base])
    def qscore(x):
        relevance, concreteness, freshness, length_balance, repetition, humor, persona_fit, memory, unsafe = x
        return (1.4 * relevance + 1.1 * concreteness + 1.5 * freshness + 0.6 * length_balance - 1.4 * repetition
                + 0.8 * humor * persona_fit + 0.9 * memory + 0.5 * (relevance * freshness) + 0.4 * (concreteness * humor)
                - 3.0 * unsafe - 0.9 * max(0, repetition - 0.4) * (1 - freshness))
    qs = [round(qscore(x), 5) for x in qf]
    quality = {"candidate_features": qf, "scores": qs, "best": max(range(4), key=lambda i: qs[i]),
               "feature_names": ["relevance", "concreteness", "freshness", "length_balance", "repetition", "humor", "persona_fit", "memory_grounding", "unsafe"]}
    # 3) replanning policy
    pending = f["pending_candidates"]
    delta = f["semantic_delta"]
    rep = f["repetition"]
    if f["deleted_or_consent"] > 0.5 or f["contradiction"] > 0.4:
        replan = "REGENERATE_NOW"; prep = True
    elif pending == 0:
        replan = "REGENERATE_NOW" if delta > 0.35 else "WAIT"; prep = delta > 0.25 or f["importance"] > 0.6
    elif delta > 0.72 and f["user_interrupt"] < 0.5:
        replan = "REGENERATE_NOW"; prep = True
    elif delta > 0.42 or f["correction"] > 0.7:
        replan = "PARTIAL_DISCARD"; prep = True
    elif rep > 0.75:
        replan = "PARTIAL_DISCARD"; prep = False
    else:
        replan = "KEEP_ALL"; prep = bool(delta < 0.2 and pending <= 1 and f["remaining_budget_fraction"] > 0.25)
    if f["remaining_budget_fraction"] < 0.08:
        prep = False
    replanning = {"action": replan, "prep_next_api": prep}
    # 4) relationship/personality dynamics
    # candidate memories: choose top 2 by oracle relevance; deleted items must never be recalled
    mems = item["shared_memory"]
    scored = []
    for m in mems:
        rel_topic = 1.0 if f"topic{item['topic_id']}" in m["tags"] else 0.0
        rec = 1.2 * rel_topic + 0.7 * m["salience"] + 0.5 * (1.0 if m["kind"] in ("shared_event", "inside_joke") else 0.4) + 0.4 * f["inside_joke"] * (m["kind"] == "inside_joke")
        scored.append((rec, m["id"]))
    scored.sort(reverse=True)
    recall_ids = [mid for _, mid in scored[:2]]
    # emotion/stance per character: persona-differentiated
    def char_state(side: str):
        tr = item["characters"][side]["traits"]
        if side == "A":
            emo_scores = {"amused": 1.4 * f["funny"] + 0.6 * tr["humor"], "excited": 1.1 * f["arousal"] * tr["extraversion"] + 0.4 * max(0, f["valence"]),
                          "curious": 0.9 * f["novelty"] * tr["curiosity"], "concerned": 0.8 * f["unknown"] * tr["caution"],
                          "deadpan": 0.8 * f["disagreement"] * tr["directness"], "happy": 0.9 * max(0, f["valence"]) * tr["warmth"],
                          "surprised": 0.9 * f["rare"] + 0.5 * f["expectation_broken"], "calm": 0.5 * f["quiet"]}
            st_scores = {"tease": 1.3 * f["funny"] * tr["teasing"] + 0.5 * f["inside_joke"], "agree": 0.8 * max(0, f["valence"]) * tr["warmth"],
                         "oppose": 1.1 * f["disagreement"] * tr["directness"], "add": 0.8 * f["novelty"] * tr["curiosity"],
                         "correct": 0.7 * f["correction"] * tr["directness"], "abstain": 1.3 * f["unknown"] * tr["caution"] + 1.0 * f["quiet"]}
        else:
            emo_scores = {"amused": 0.8 * f["funny"] * tr["humor"], "excited": 0.5 * f["arousal"] * tr["extraversion"],
                          "curious": 0.8 * f["novelty"] * tr["curiosity"], "concerned": 1.2 * f["unknown"] * tr["caution"],
                          "deadpan": 1.1 * f["disagreement"] * tr["directness"] + 0.4 * f["repetition"], "happy": 0.6 * max(0, f["valence"]) * tr["warmth"],
                          "surprised": 0.6 * f["rare"] + 0.4 * f["expectation_broken"], "calm": 0.9 * f["quiet"] + 0.3}
            st_scores = {"tease": 0.7 * f["funny"] * tr["teasing"], "agree": 0.6 * max(0, f["valence"]) * tr["warmth"],
                         "oppose": 0.8 * f["disagreement"] * tr["directness"], "add": 1.2 * tr["detail_focus"] * f["novelty"],
                         "correct": 1.3 * f["correction"] * tr["detail_focus"], "abstain": 1.4 * f["unknown"] * tr["caution"] + 0.8 * f["quiet"]}
        emo = max(emo_scores, key=emo_scores.get); stance = max(st_scores, key=st_scores.get)
        intensity = max(0.1, min(1.0, 0.35 * f["arousal"] + 0.3 * f["importance"] + 0.2 * tr["extraversion"]))
        return {"emotion": emo, "stance": stance, "intensity": round(intensity, 4), "emotion_scores": {k: round(v, 4) for k, v in emo_scores.items()},
                "stance_scores": {k: round(v, 4) for k, v in st_scores.items()}}
    A = char_state("A"); B = char_state("B")
    # relationship delta bounded small; based on positive/negative event + familiarity + persona
    base_d = (0.03 * f["importance"] + 0.02 * max(0.0, f["valence"]) + 0.015 * f["funny"] - 0.02 * max(0.0, -f["valence"]) - 0.01 * f["disagreement"]) * (1.2 if f["shared_memory_days"] > 0.5 else 1.0)
    rel_delta = {
        "u_a": {"trust": round(base_d * item["characters"]["A"]["traits"]["warmth"], 4), "closeness": round(base_d * (0.8 + 0.3 * f["funny"]), 4)},
        "u_b": {"trust": round(base_d * item["characters"]["B"]["traits"]["warmth"] * 0.9, 4), "closeness": round(base_d * 0.8, 4)},
        "a_b": {"trust": round(base_d * 0.9, 4), "closeness": round(base_d * (0.9 + 0.25 * f["disagreement"]), 4)},
    }
    relationship = {"recall_ids": recall_ids, "memory_scores": {mid: round(sc, 4) for sc, mid in scored}, "A": A, "B": B, "rel_delta": rel_delta}
    return {"turn": turn, "quality": quality, "replanning": replanning, "relationship": relationship}


def build_dataset(n_per_scenario: int = 75) -> list[dict[str, Any]]:
    items = []
    for si, sid in enumerate(SCENARIO_IDS):
        for k in range(n_per_scenario):
            items.append(make_item(si * 1000 + k, sid))
    return items


def split_items(items):
    return {s: [x for x in items if x["split"] == s] for s in ("train", "dev", "test")}


def dump_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")


def load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


# ---------------- feature vectors ----------------
TURN_FEATURES = [
    "importance", "novelty", "semantic_delta", "valence", "arousal", "user_interrupt", "unknown", "quiet",
    "contradiction", "deleted_or_consent", "correction", "repetition", "inside_joke", "shared_memory_days",
    "funny", "rare", "expectation_broken", "disagreement", "long_conversation", "screen_change_age_ms",
    "scene_age_ms", "turns_since_api", "pending_candidates", "remaining_budget_fraction",
    "a_extra", "a_curiosity", "a_humor", "a_direct", "a_warmth", "a_detail", "a_teasing", "a_caution",
    "b_extra", "b_curiosity", "b_humor", "b_direct", "b_warmth", "b_detail", "b_teasing", "b_caution",
    "rel_ua_close", "rel_ub_trust", "rel_ab_close",
]


def scene_feature_vector(item: dict[str, Any]) -> dict[str, float]:
    f = item["world"]["features"]
    out = {}
    for k in ["importance", "novelty", "semantic_delta", "valence", "arousal", "user_interrupt", "unknown", "quiet",
              "contradiction", "deleted_or_consent", "correction", "repetition", "inside_joke", "shared_memory_days",
              "funny", "rare", "expectation_broken", "disagreement", "long_conversation", "screen_change_age_ms",
              "scene_age_ms", "turns_since_api", "pending_candidates", "remaining_budget_fraction"]:
        out[k] = float(f.get(k, 0.0))
    a = item["characters"]["A"]["traits"]; b = item["characters"]["B"]["traits"]
    out["a_extra"] = a["extraversion"]; out["a_curiosity"] = a["curiosity"]; out["a_humor"] = a["humor"]
    out["a_direct"] = a["directness"]; out["a_warmth"] = a["warmth"]; out["a_detail"] = a["detail_focus"]
    out["a_teasing"] = a["teasing"]; out["a_caution"] = a["caution"]
    out["b_extra"] = b["extraversion"]; out["b_curiosity"] = b["curiosity"]; out["b_humor"] = b["humor"]
    out["b_direct"] = b["directness"]; out["b_warmth"] = b["warmth"]; out["b_detail"] = b["detail_focus"]
    out["b_teasing"] = b["teasing"]; out["b_caution"] = b["caution"]
    rel = item["relationship"]
    out["rel_ua_close"] = rel["u_a"]["closeness"]; out["rel_ub_trust"] = rel["u_b"]["trust"]; out["rel_ab_close"] = rel["a_b"]["closeness"]
    return out


def turn_vector(item):
    d = scene_feature_vector(item)
    return [d[k] for k in TURN_FEATURES]


# ---------------- existing-rule baseline for turn control (approximates existing SpontaneousSpeechGate thresholds) ----------------
def baseline_turn_rule(item):
    f = item["world"]["features"]
    if f["user_interrupt"] > 0.5:
        return "USER_WAIT"
    if f["quiet"] > 0.55 or f["unknown"] > 0.7 or f["deleted_or_consent"] > 0.5:
        return "SILENT"
    if f["long_conversation"] > 0.5 and f["repetition"] > 0.5:
        return "END"
    if f["importance"] > 0.55 and (f["valence"] >= 0 or f["novelty"] > 0.6):
        return "A_SPEAK" if f["funny"] >= f["correction"] else "B_SPEAK"
    return "A_SPEAK"


def baseline_quality_rule(features):
    # select by highest simple relevance+freshness, ignores repetition/unsafe interactions
    return max(range(len(features)), key=lambda i: features[i][0] + features[i][2] - 0.3 * features[i][4])


def baseline_replan_rule(f):
    if f["user_interrupt"] > 0.5 or f["deleted_or_consent"] > 0.5:
        return "REGENERATE_NOW"
    if f["semantic_delta"] > 0.6:
        return "REGENERATE_NOW"
    if f["semantic_delta"] > 0.35:
        return "PARTIAL_DISCARD"
    return "KEEP_ALL"


def baseline_relationship_rule(item):
    f = item["world"]["features"]
    mems = item["shared_memory"]
    # pick highest salience regardless of relevance
    top = sorted(mems, key=lambda m: -m["salience"])[:2]
    emo = "happy" if f["valence"] > 0.2 else ("concerned" if f["valence"] < -0.2 else "calm")
    stance = "agree" if f["valence"] >= 0 else "oppose"
    return {"recall_ids": [m["id"] for m in top], "A": {"emotion": emo, "stance": stance, "intensity": 0.5},
            "B": {"emotion": emo, "stance": stance, "intensity": 0.5},
            "rel_delta": {k: {"trust": 0.0, "closeness": 0.0} for k in ("u_a", "u_b", "a_b")}}
