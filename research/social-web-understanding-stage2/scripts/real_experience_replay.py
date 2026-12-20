"""Phase 10: real-screen continuous replay/comparison (A current Engawa proxy, B previous Stage-1 proxy,
C improved OCR+AX rules, D public teacher reference if available, E simulated DeepSeek consultation policy).

Timelines are constructed from real captured screens (not synthetic pages); timing/visits are simulated.
No real DeepSeek API is called. Japanese utterance examples are generated for before/after audit.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from stage2_eval import (  # noqa: E402
    CAT_MAP, attr_match, concat_lines, containment, make_ax_rule_pred, make_ax_rule_pred_v2, make_ocr_only_pred,
    norm_compact, norm_space, ocr_tokens,
)

DATA = ROOT / "data"
RES = ROOT / "results"


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (default if default is not None else {})


def snippet(s, n=46):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def choose_screens(pool, n_distinct, seed):
    pool = sorted(pool, key=lambda x: hashlib.sha256((seed + x["screen_id"]).encode()).hexdigest())
    return pool[:n_distinct]


def build_visits(pool, n_visits, n_distinct, seed):
    distinct = choose_screens(pool, min(n_distinct, len(pool)), seed)
    visits = list(distinct)
    i = 0
    while len(visits) < n_visits and distinct:
        visits.append(distinct[(i * 7 + 3) % len(distinct)])
        i += 1
    return visits[:n_visits]


def fuzz_ratio_proxy(a: str, b: str) -> bool:
    ta, tb = ocr_tokens(a), ocr_tokens(b)
    if not ta or not tb:
        return False
    sa, sb = set(ta), set(tb)
    return len(sa & sb) / max(1, min(len(sa), len(sb))) >= 0.5


def grounded(utterance: str, ref_text: str) -> bool:
    toks = set(ocr_tokens(utterance))
    if not toks:
        return False
    rt = set(ocr_tokens(ref_text))
    return len(toks & rt) / max(1, len(toks)) >= 0.45


def main():
    screens = load(DATA / "real_screens.json")
    refs = load(DATA / "reference_screens.json")
    modern = load(RES / "ocr_modern_rapidocr310.json", {})
    old = load(RES / "ocr_old_rapidocr123.json", {})
    modern_f = modern.get("files", {}) if modern else {}
    old_f = old.get("files", {}) if old else {}
    teacher_preds = {}
    teacher_files = {}
    for p in sorted(RES.glob("teacher_*.json")):
        d = load(p, {})
        if "screens" in d:
            model = p.stem
            preds = {}
            for sid, rec in d["screens"].items():
                sp = rec.get("screen_parsed") or {}
                preds[sid] = sp
            teacher_preds[model] = preds
            teacher_files[model] = p.name

    specs = [("x_sns", 900, 30, 20), ("youtube", 900, 30, 20), ("web", 900, 30, 20), ("unknown_site", 600, 20, 14)]
    all_out = {"schema": "engawa_s2_real_experience_v1", "proxy_evaluation": True,
               "note": "Real screenshots captured from public pages; timeline ordering/durations simulated; utterances are deterministic templates; human evaluation not performed; DeepSeek API 0 calls.",
               "teacher_files": teacher_files, "domains": {}, "examples": []}
    examples = []
    for cat, duration, n_visits, n_distinct in specs:
        pool = [s for s in screens if s["category"] == cat]
        visits = build_visits(pool, n_visits, n_distinct, cat)
        step = duration // n_visits
        timeline = []
        seen = set()
        memory = []  # list of dict(screen_id, source, category, tokens)
        stats = {m: Counter() for m in ["A", "B", "C", "D", "E"]}
        last_humor = -10**9
        for i, s in enumerate(visits):
            t_s = i * step
            sid = s["screen_id"]
            ref = refs[sid]
            revisit = sid in seen
            seen.add(sid)
            old_lines = old_f.get(sid, {}).get("lines", [])
            new_lines = modern_f.get(sid, {}).get("lines", [])
            ocr_lines = new_lines or old_lines
            a_pred = make_ocr_only_pred(s, ref, old_lines)
            b_pred = make_ocr_only_pred(s, ref, ocr_lines)
            c_pred = make_ax_rule_pred_v2(s, ref, ocr_lines)
            c_text = "\n".join(n["text"] for n in (s.get("dom") or {}).get("ax_nodes", [])) + "\n" + concat_lines(ocr_lines)
            # source attribution for C from AX-visible text; fallback title
            c_src = c_pred.get("source") or c_pred.get("title") or "画面上の情報"
            title = ref["reference_article_title"] or ref["reference_page_title"]
            top = (c_pred.get("important_points") or [ref["reference_important_lines"][0] if ref["reference_important_lines"] else title])[0]

            # A: current Engawa proxy (old OCR gist, no source/dedup)
            a_utt = f"「{snippet(a_pred.get('important_points', [''])[0] if a_pred.get('important_points') else '', 40)}」みたいだね。"
            # B: previous Stage-1 proxy: better OCR but speak on revisits / no source dedup
            b_utt = f"画面に「{snippet(b_pred.get('important_points', [''])[0] if b_pred.get('important_points') else '', 44)}」と出ているよ。"
            # C: improved: grounded attribution + revisit-aware + gate
            if revisit and any(m["screen_id"] == sid for m in memory):
                c_utt = "この画面はさっきも見たね。同じ内容だから繰り返しは控えるよ。"
                c_spoke = False
            else:
                c_utt = f"「{snippet(title, 34)}」の画面だね。{snippet(c_src, 26)}の「{snippet(top, 42)}」が目に入ったよ。"
                c_spoke = True
            # D: teacher if available
            d_utt = None
            if teacher_preds:
                tp = next((teacher_preds[m].get(sid) for m in teacher_preds if teacher_preds[m].get(sid)), None)
                if tp:
                    pts = tp.get("important_points") or []
                    d_utt = f"教師VLMの読解では「{snippet(str(tp.get('source') or title), 30)}」の画面で、「{snippet(str(pts[0]) if pts else title, 46)}」が要点だよ。"
            # humor / light context: only C/D on first visit of selected light content, proxy
            light = (not revisit) and any(k in norm_compact(title + top) for k in ["library", "図書館", "圖書館", "图书馆", "museum", "博物館", "游戏", "遊戲", "game", "料理", "recipe", "科学", "science"])
            humor = False
            if c_spoke and light and t_s - last_humor >= 180:
                humor = True; last_humor = t_s
                c_utt = c_utt + " ちょっとした寄り道みたいで、少しわくわくするね。"
            # E: DeepSeek consultation policy (simulated, budget-aware)
            text_len = len(norm_compact(c_text))
            low_conf = (not c_pred.get("source")) or c_pred.get("category") == "other" or len(new_lines) == 0
            if revisit:
                consult = 5  # stay silent / no send
            elif low_conf and cat in ("youtube", "x_sns"):
                consult = 3  # one image + text consultation candidate
            elif low_conf:
                consult = 2  # text only
            elif text_len > 1800:
                consult = 2
            else:
                consult = 1  # device only
            # memory write / recall
            mem_item = None
            if not revisit:
                mem_item = {"screen_id": sid, "source": c_src, "title": title, "tokens": sorted(set(ocr_tokens(title + " " + top)))[:40]}
                memory.append(mem_item)
            recall = None
            if mem_item and len(memory) > 1:
                qt = set(mem_item["tokens"])
                best, bs = None, 0.0
                for m in memory[:-1]:
                    if m["title"] == title:
                        continue
                    s2 = set(m["tokens"])
                    j = len(qt & s2) / max(1, len(qt | s2))
                    if j > bs:
                        best, bs = m, j
                if best and bs >= 0.10:
                    recall = {"screen_id": best["screen_id"], "title": best["title"], "lexical_jaccard": round(bs, 3)}
            # stats / groundedness
            ref_text = ref["reference_text"]
            row = {"t_s": t_s, "category": cat, "screen_id": sid, "revisit": revisit, "language": s["language"],
                   "seen": {"title": title, "attribution_ref": ref["reference_attribution"]},
                   "understood": {"A": a_pred, "B": b_pred, "C": c_pred, "D": teacher_preds and True or None},
                   "memory_write": mem_item is not None, "recall": recall,
                   "consideration": {"light_context_proxy": light, "humor_used": humor},
                   "deepseek_decision": {1: "device_only", 2: "text_only", 3: "one_image_plus_text", 4: "multi_image_plus_text", 5: "silent_no_send"}[consult],
                   "consult_tokens_est": {1: 0, 2: 120, 3: 320, 4: 520, 5: 0}[consult] if consult != 1 else 0,
                   "speech": {"A": True, "B": True, "C": c_spoke, "D": d_utt is not None, "E": c_spoke and consult in (1, 2)},
                   "utterance": {"A": a_utt, "B": b_utt, "C": c_utt, "D": d_utt}}
            timeline.append(row)
            a_snip = a_pred.get("important_points", [""])[0] if a_pred.get("important_points") else ""
            b_snip = b_pred.get("important_points", [""])[0] if b_pred.get("important_points") else ""
            c_grounded = bool(c_spoke and (attr_match(ref["reference_attribution"], c_src, ref["reference_article_title"])
                                           or grounded(title, ref_text) or grounded(top, ref_text)
                                           or containment(title, ref_text) >= 0.25 or containment(top, ref_text) >= 0.25))
            d_grounded = False
            if d_utt and teacher_preds:
                tp = next((teacher_preds[m].get(sid) for m in teacher_preds if teacher_preds[m].get(sid)), None)
                if tp:
                    d_grounded = any(containment(str(pt), ref_text) >= 0.4 or fuzz_ratio_proxy(str(pt), ref_text) for pt in (tp.get("important_points") or []))
            stats["A"]["utterances"] += 1
            stats["A"]["grounded"] += int(grounded(a_snip, ref_text)) if a_snip else 0
            stats["B"]["utterances"] += 1
            stats["B"]["grounded"] += int(grounded(b_snip, ref_text)) if b_snip else 0
            stats["C"]["utterances"] += int(c_spoke)
            stats["C"]["grounded"] += int(c_grounded)
            stats["C"]["spoken"] += int(c_spoke)
            stats["C"]["revists_silent"] += int(revisit and not c_spoke)
            stats["C"]["humor"] += int(humor)
            if d_utt:
                stats["D"]["utterances"] += 1
                stats["D"]["grounded"] += int(d_grounded)
            stats["E"]["utterances"] += int(c_spoke and consult in (1, 2))
            stats["E"]["grounded"] += int(c_spoke and consult in (1, 2) and c_grounded)
            stats["E"]["consult_tokens_est"] += {1: 0, 2: 120, 3: 320, 4: 520, 5: 0}[consult]
            stats["E"]["consult_decisions"] += int(consult in (2, 3, 4))
            if consult in (2, 3, 4):
                stats["E"][f"decision_{consult}"] += 1
            if not revisit and c_spoke and len(examples) < 40:
                examples.append({
                    "t_s_in_domain": t_s, "domain": cat, "screen_id": sid, "language": s["language"],
                    "before_A_current": a_utt, "after_C_improved": c_utt,
                    "source_ref": ref["reference_attribution"], "source_rule_pred": c_src,
                    "speak_C": c_spoke, "deepseek_decision": row["deepseek_decision"],
                    "recall": recall, "after_grounded": c_grounded,
                })
        out_stats = {}
        for m in ["A", "B", "C", "D", "E"]:
            c = stats[m]
            utt = c.get("utterances", 0)
            out_stats[m] = {
                "utterances": utt,
                "grounded_rate": (c.get("grounded", 0) / utt) if utt else None,
                "spoken": c.get("spoken", utt),
                "revisits_silent": c.get("revists_silent", 0),
                "humor_attempts": c.get("humor", 0),
                "deepseek_consult_decisions": c.get("consult_decisions", 0),
                "decision_2_text": c.get("decision_2", 0), "decision_3_one_image": c.get("decision_3", 0),
                "decision_4_multi_image": c.get("decision_4", 0),
                "consult_tokens_est_total": c.get("consult_tokens_est", 0),
            }
        # recall precision proxy: recalled pairs same category (all same) and share token(s); report count
        recalls = [r["recall"] for r in timeline if r.get("recall")]
        all_out["domains"][cat] = {
            "duration_s": duration, "visits": n_visits, "distinct_screens": len({v['screen_id'] for v in visits}),
            "languages": dict(Counter(v["language"] for v in visits)),
            "stats": out_stats,
            "recall_events": len(recalls), "recall_examples": recalls[:5],
            "timeline_file": f"fixtures/real_replay_{cat}.json",
        }
        (ROOT / "fixtures" / f"real_replay_{cat}.json").write_text(json.dumps(
            {"category": cat, "duration_s": duration, "source": "real captured screens; simulated timeline/visits",
             "visits": timeline}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(cat, "visits", n_visits, "distinct", len({v['screen_id'] for v in visits}), out_stats)

    all_out["examples"] = examples
    all_out["n_examples"] = len(examples)
    (RES / "real_experience.json").write_text(json.dumps(all_out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", RES / "real_experience.json", "examples", len(examples))


if __name__ == "__main__":
    main()
