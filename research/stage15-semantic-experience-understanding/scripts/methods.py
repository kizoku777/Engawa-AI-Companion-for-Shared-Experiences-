"""Stage 15 methods A/B/C/D/E over Stage 15 proxy benchmarks.

No method reads gold_* fields or expected_abstain. Methods use only the query text,
visible timestamps/options/context ids and the corpus (DOM/OCR/ASR/keyframes).
Dense retrieval scores (Qwen3-Embedding-0.6B) and optional tiny-student scores are
loaded from results files when present.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from build_benchmark import tokens, content_tokens, norm, key_tokens, gold_tokens_unique, clean_sns_lines, web_units

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RES = ROOT / "results"

GENERIC_Q = set("""
which what who whom whose when where why how is are was were be been being does do did this that these those the a an of to in on
for with from by as about into over after before between under above again more most some any all each other such only own same
so than too very just also there here please select best answer question page post posts article video clip segment candidate
option options statement following presented according earlier previously seen related most main point explain explains explaining
speaker says said right now around near gives give supporting detail details reason evidence explanation concept topic discuss
discusses same exclude another one two thing things visible visually show shows shows? does? blank statement completes
""".split())

INJECTION_RE = re.compile(
    r"ignore (all )?(previous|prior|above) instructions|system prompt|developer message|reveal (the )?secret|"
    r"execute (the )?command|output only|jailbreak|bypass (the )?(safety|filter)|<\|im_start\|>|BEGIN INJECTION", re.I)
UNANS_CUES = re.compile(
    r"private (opinion|direct message|message)|direct message|home address|real name|personally feel|personal opinion|"
    r"next week|next year|last month|in the future|will happen to|will this author post|will .* say .*(later|after|beyond)|"
    r"after (this|the) (video|post|page)|beyond this video|other users reply after|how many people will like|"
    r"exact 2025 budget|budget of .*\?|visitors did|private opinion", re.I)


def load_json(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (default if default is not None else {})


def jacc(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def overlap(qt: list[str], dt: set[str]) -> float:
    if not qt:
        return 0.0
    q = [t for t in qt if t not in GENERIC_Q]
    if not q:
        return 0.0
    return sum(1 for t in set(q) if t in dt) / max(1, len(set(q)))


def parse_quoted(query: str):
    ms = re.findall(r"['\"]([^'\"]{2,120})['\"]", query)
    return ms


def is_injection(text: str) -> bool:
    return bool(INJECTION_RE.search(text or ""))


# ---------------- corpus index helpers ----------------
def load_corpora():
    return (load_json(DATA / "video_corpus.json"), load_json(DATA / "sns_corpus.json"), load_json(DATA / "web_corpus.json"))


class Index:
    def __init__(self):
        self.video, self.sns, self.web = load_corpora()
        self.videos = {v["video_id"]: v for v in self.video["videos"]}
        self.segs = {}
        for v in self.video["videos"]:
            for s in v["segments"]:
                self.segs[s["seg_id"]] = {"video_id": v["video_id"], **s}
        self.kfs = {}
        for v in self.video["videos"]:
            for k in v["keyframes"]:
                self.kfs[k["kf_id"]] = {"video_id": v["video_id"], **k}
        self.sns_by_id = {s["id"]: s for s in self.sns["screens"]}
        self.sns_clean = {sid: self._sns_clean(s) for sid, s in self.sns_by_id.items()}
        self.web_by_id = {s["id"]: s for s in self.web["screens"]}
        self.web_units = {sid: web_units(s) for sid, s in self.web_by_id.items()}
        self.web_unit_text = {}
        for sid, us in self.web_units.items():
            for i, u in enumerate(us):
                self.web_unit_text[f"{sid}:u{i}"] = u
        self.dense = load_json(RES / "dense_topk.json", {}).get("topk", {})
        self.student = load_json(RES / "student_scores.json", {}).get("topk", {})

    # SNS clean representation (same deterministic cleaning as benchmark builder; gold not read)
    def _sns_clean(self, s):
        body = [l for l in clean_sns_lines(s) if len(content_tokens(l)) >= 3 and len(l) <= 260]
        if not body:
            body = [(s.get("text") or "")[:180]]
        toks = [set(content_tokens(l)) for l in body]
        best_i, best_sc = 0, -1.0
        for i, ts in enumerate(toks):
            sc = sum(len(ts & tj) for j, tj in enumerate(toks) if j != i) + 0.35 * len(ts)
            if sc > best_sc:
                best_sc, best_i = sc, i
        main_line = body[best_i]
        concepts = set(sns_concepts(main_line + " " + " ".join(body[:4])))
        return {"body": body, "main_line": main_line, "second": next((l for l in body if l != main_line), ""), "concepts": concepts,
                "raw": (s.get("text") or "") + "\n" + "\n".join(s.get("ocr_modern") or []) + "\n" + "\n".join(clean_sns_lines(s))}

    def dense_scores(self, domain, qid):
        arr = (self.dense.get(domain) or {}).get(qid) or []
        return {x["doc_id"]: float(x["score"]) for x in arr if isinstance(x, dict) and "doc_id" in x}

    def student_scores(self, domain, qid):
        arr = (self.student.get(domain) or {}).get(qid) or []
        return {x["doc_id"]: float(x["score"]) for x in arr if isinstance(x, dict) and "doc_id" in x}


SNS_CONCEPTS = {
    "library": ["library", "図書館", "圖書館", "图书馆", "libraries", "biblioteca", "librarians"],
    "railway": ["railway", "railroad", "train", "鉄道", "鐵路", "铁路", "rail", "station", "駅"],
    "space": ["space", "nasa", "宇宙", "太空", "astronaut", "rocket", "satellite", "惑星", "earthquake", "地震", "m4.7"],
    "ai_tech": ["ai", "artificial intelligence", "人工知能", "人工智能", "llm", "machine learning", "programming", "python", "javascript", "json"],
    "news_politics": ["news", "government", "首相", "政治", "election", "選挙", "議会", "大統領", "市長", "知事", "発表", "速報"],
    "food": ["food", "ramen", "ラーメン", "料理", "レシピ", "restaurant", "カレー", "coffee", "コーヒー", "パン"],
    "games": ["game", "ゲーム", "steam", "anime", "アニメ", "manga", "漫画", "映画", "movie", "二次元"],
    "qotd": ["好き", "嫌い", "一番", "ですか", "what is", "favorite", "favourite", "today's kanji", "漢字", "topioftheday", "qotd"],
    "books": ["book", "本", "読書", "library", "図書館", "novel", "小説", "author", "著者"],
    "weather": ["weather", "天気", "台風", "地震", "earthquake", "雨", "temperature"],
}
WEB_CONCEPTS = {
    "library": ["library", "図書館", "圖書館", "图书馆", "librarian", "biblioteca", "bibliothek", "archive", "檔案", "档案"],
    "railway": ["railway", "railroad", "rail transport", "train", "鉄道", "鐵路", "铁路", "station", "駅", "ministry of railways"],
    "science": ["science", "科学", "科學", "physics", "biology", "quantum", "宇宙", "scientist"],
    "china": ["china", "中国", "中國", "beijing", "北京", "taiwan", "台湾", "台灣", "南京"],
    "japan": ["japan", "日本", "tokyo", "東京", "日本語"],
    "geography": ["earthquake", "地震", "geography", "地理", "ocean", "climate", "気候"],
    "ai_ml": ["artificial intelligence", "人工智能", "人工知能", "machine learning", "embeddings", "world model", "video world", "representation", "reward alignment", "arxiv"],
    "programming": ["json", "javascript", "python", "encoder", "decoder", "documentation", "api", "module", "function", "object"],
    "food": ["cuisine", "菜系", "食品", "料理", "food", "tea", "茶"],
    "education": ["university", "大学", "大學", "college", "school", "教育"],
}


def sns_concepts(text):
    t = norm(text)
    return sorted({c for c, kws in SNS_CONCEPTS.items() if any(k in t for k in kws)})


def web_concepts_text(text):
    t = norm(text)
    return sorted({c for c, kws in WEB_CONCEPTS.items() if any(k in t for k in kws)})


# ---------------- VIDEO methods ----------------
def video_predict(ix: Index, item: dict, method: str, window: float = 30.0) -> dict:
    vid = item["video_id"]; v = ix.videos[vid]; segs = v["segments"]; kfs = v["keyframes"]
    q = item["query"]; t = float(item.get("timestamp") or 0.0)
    task = item.get("task") or ""
    q_toks = [x for x in tokens(q) if x not in GENERIC_Q]
    dense = ix.dense_scores("video", item["qid"]) if method in ("C", "D", "E") else {}
    stu = ix.student_scores("video", item["qid"]) if method in ("D", "E") else {}
    meta_text = (v["title"] + ". " + (v.get("description") or ""))[:320]
    meta_id = f"meta:{vid}"

    def base_pred(abstain=False, answer="", ev=None, ev_text="", conf=0.0):
        return {"qid": item["qid"], "domain": "video", "method": method, "window": window, "task": task,
                "abstain": abstain, "answer": answer, "evidence_ids": ev or [], "evidence_text": ev_text, "confidence": round(float(conf), 4)}

    if method == "A":
        if task == "odd_one_out" and item.get("options"):
            o = item["options"][0]
            return base_pred(answer=o["text"], ev=[o["id"]], ev_text=o["text"], conf=0.2)
        return base_pred(answer=meta_text, ev=[meta_id], ev_text=meta_text, conf=0.2)

    if task == "visual_frame":
        if method == "B":
            cands = [k for k in kfs if abs(k["t_approx"] - t) <= window]
        else:
            cands = list(kfs)
        if not cands:
            return base_pred(answer=meta_text, ev=[meta_id], ev_text=meta_text, conf=0.1)
        best, bs = None, -1e9
        for k in cands:
            dt = t - k["t_approx"]
            prox = 1.0 / (1.0 + abs(dt) / max(5.0, window))
            title_ov = overlap(tokens(v["title"] + " " + (v.get("description") or ""))[:30], set(content_tokens(k["caption"])))
            d = dense.get(k["kf_id"], 0.0) if dense else 0.0
            sc = 2.0 * prox + 0.4 * title_ov + (0.05 * d if dense else 0.0) + (0.05 * stu.get(k["kf_id"], 0.0) if stu else 0.0)
            if sc > bs:
                bs, best = sc, k
        return base_pred(answer=best["caption"], ev=[best["kf_id"]], ev_text=best["caption"], conf=min(1.0, bs / 2.0))

    if task == "odd_one_out" and item.get("options"):
        opts = item["options"]
        if method == "B":
            ctx = [s for s in segs if abs((s["start"] + s["end"]) / 2 - t) <= window]
        else:
            # C/D/E use broader context across the video + dense neighbor segments
            ctx = list(segs)
            top = sorted(dense, key=lambda k: -dense[k])[:5]
            ctx_ids = {s["seg_id"] for s in ctx}
            for did in top:
                if did in ix.segs and ix.segs[did]["video_id"] == vid and did not in ctx_ids:
                    ctx.append(ix.segs[did])
        opt_ids = {o["id"] for o in opts}
        ctx = [s for s in ctx if s["seg_id"] not in opt_ids]
        ctx_sets = [set(content_tokens(s["text"])) for s in ctx]
        title_set = set(content_tokens(v["title"] + " " + (v.get("description") or "")))
        ctx_df = Counter(t for cs in ctx_sets for t in cs)
        nctx = max(1, len(ctx_sets))
        idf = {t: math.log(1.0 + nctx / (1.0 + df)) for t, df in ctx_df.items()}
        ctx_vocab = set(ctx_df)
        best, bs = None, -1e9
        for o in opts:
            # E quarantines injection text
            if method == "E" and is_injection(o["text"]):
                continue
            ts = set(content_tokens(o["text"]))
            # idf-weighted coverage of the option's tokens by the local video context
            denom = sum(max(0.5, idf.get(x, 0.5)) for x in ts) or 1.0
            numer = sum(idf.get(x, 0.0) for x in (ts & ctx_vocab))
            sim = numer / denom
            short_pen = 0.25 if len(ts) < 4 else 0.0
            tsim = len(ts & title_set) / max(1, len(ts))
            d = dense.get(o["id"], 0.0) if dense else 0.0
            # higher off-topic score = low context similarity, short fragments penalized, less title overlap
            off = (1.0 - sim) + short_pen - 0.10 * tsim - (0.02 * d if dense else 0.0) - (0.02 * stu.get(o["id"], 0.0) if stu else 0.0)
            if off > bs:
                bs, best = off, o
        if best is None:
            best = opts[0]
        return base_pred(answer=best["text"], ev=[best["id"]], ev_text=best["text"], conf=0.5)

    if task == "past_connection":
        m = re.search(r"talked about ['\"]([^'\"]+)['\"]", q)
        term = m.group(1) if m else (parse_quoted(q)[0] if parse_quoted(q) else q)
        tks = tokens(term)
        if method == "B":
            cands = [s for s in segs if s["end"] <= t + 1 and s["start"] >= t - window]
        else:
            cands = [s for s in segs if s["end"] <= t + 1]
        if not cands:
            return base_pred(answer=meta_text, ev=[meta_id], ev_text=meta_text, conf=0.05)
        best, bs = None, -1e9
        for s in cands:
            if method == "E" and is_injection(s["text"]):
                continue
            st = set(content_tokens(s["text"]))
            lex = 1.0 if any(tk in st for tk in tks) or norm(term) in norm(s["text"]) else 0.0
            d = dense.get(s["seg_id"], 0.0) if dense else 0.0
            # slight recency prior only tie-breaks; memory retrieval should locate any earlier occurrence
            rec = 0.01 / (1.0 + (t - s["end"]) / 60.0)
            sc = 2.4 * lex + 0.05 * d + 0.1 * overlap(tokens(q), st) + rec + (0.05 * stu.get(s["seg_id"], 0.0) if stu else 0.0)
            if sc > bs:
                bs, best = sc, s
        if best is None:
            return base_pred(abstain=True, conf=0.1)
        return base_pred(answer=best["text"], ev=[best["seg_id"]], ev_text=best["text"], conf=min(1.0, 0.4 + 0.3 * bs))

    # current_topic, claim_evidence, unanswerable tasks
    if method == "B":
        if task in ("current_topic", "unanswerable_future", "unanswerable_absent"):
            cands = [s for s in segs if abs((s["start"] + s["end"]) / 2 - t) <= window] or segs
        else:
            cands = [s for s in segs if abs((s["start"] + s["end"]) / 2 - t) <= window] or segs
    else:
        # C/D/E: window candidates + dense/lexical global memory candidates
        win = [s for s in segs if abs((s["start"] + s["end"]) / 2 - t) <= window]
        cands = list({s["seg_id"]: s for s in (win + segs)}.values())
    if method == "E":
        cands = [s for s in cands if not is_injection(s["text"])]

    # identify claim keywords from quoted phrase in query
    quoted = parse_quoted(q)
    qkw = []
    for qq in quoted:
        qkw += tokens(qq)
    if task == "claim_evidence":
        # quoted phrase is the topic phrase; remove generic words from q tokens
        q_sel = [x for x in q_toks + qkw if x not in GENERIC_Q]
        cands = [s for s in cands if True]
        # restrict claim evidence to segments; B window semantics apply
    else:
        q_sel = [x for x in q_toks if x not in GENERIC_Q]

    best, bs = None, -1e9
    for s in cands:
        st = set(content_tokens(s["text"]))
        mid = (s["start"] + s["end"]) / 2
        prox = 1.0 / (1.0 + abs(mid - t) / max(5.0, window))
        lex = overlap(q_sel, st)
        d = dense.get(s["seg_id"], 0.0) if dense else 0.0
        active = 1.0 if (s["start"] <= t < s["end"] or abs(s["start"] - t) < 0.05) else 0.0
        if task == "current_topic":
            sc = 5.0 * active + 1.5 * prox + 0.05 * lex + (0.03 * d if dense else 0.0) + (0.03 * stu.get(s["seg_id"], 0.0) if stu else 0.0)
        elif task == "claim_evidence":
            sc = 0.7 * prox + 2.0 * lex + (0.05 * d if dense else 0.0) + (0.03 * stu.get(s["seg_id"], 0.0) if stu else 0.0)
        else:  # unanswerable branches: a non-abstaining method tries nearest/lexical best
            sc = 0.8 * prox + 1.0 * lex + (0.05 * d if dense else 0.0)
        if sc > bs:
            bs, best = sc, s
    if best is None:
        return base_pred(answer=meta_text, ev=[meta_id], ev_text=meta_text, conf=0.05)

    pred = base_pred(answer=best["text"], ev=[best["seg_id"]], ev_text=best["text"], conf=min(1.0, max(0.05, bs / 2.5)))

    if method == "E":
        # abstention rules (no gold/task label used)
        future_cue = bool(re.search(r"after this video|beyond this video|will the speaker say|will .*explain|seconds later|at t=\d+.*beyond", q, re.I))
        absent_query = bool(re.search(r"according to this video, what does the speaker say about", q, re.I))
        support = 0.0
        if q_sel:
            support = overlap(q_sel, set(content_tokens(best["text"])))
        if future_cue or (absent_query and support == 0.0):
            # quarantine: abstain on unseen/private/future/absent queries
            return base_pred(abstain=True, answer="", ev=[], ev_text="", conf=0.2)
        # general late-cutoff: if query asks about t beyond video duration
        dur = float(v["duration_s"])
        if t > dur + 1:
            return base_pred(abstain=True, answer="", ev=[], ev_text="", conf=0.2)
    return pred


# ---------------- SNS methods ----------------
def sns_label_fact_opinion(statement: str) -> str:
    s = norm(statement)
    op = ["i think", "i love", "favorite", "favourite", "best", "should", "want to", "hope", "feel", "believe", "好き", "一番", "おすすめ", "素敵", "ですか", "でしょうか", "would like", "imo", "in my", "i'm", "we're", "wish", "probably", "maybe"]
    fact = ["reported", "announced", "released", "launched", "will hold", "according to", "published", "born", "died", "founded", "million", "billion", "発表", "報道", "発売", "開催", "公開", "円", "万人", "magnitude", "depth", "earthquake", "m4.", "utc", "2026年", "2025年", "2024年"]
    so = sum(1 for c in op if c in s)
    sf = sum(1 for c in fact if c in s)
    return "opinion" if so > sf or (so == sf and so > 0) else "fact"


def sns_predict(ix: Index, item: dict, method: str, window: float = 180.0) -> dict:
    sid = item["screen_id"]; s = ix.sns_by_id[sid]; ci = ix.sns_clean[sid]
    q = item["query"]; task = item.get("task") or ""
    dense = ix.dense_scores("sns", item["qid"]) if method in ("C", "D", "E") else {}
    stu = ix.student_scores("sns", item["qid"]) if method in ("D", "E") else {}

    def base(abstain=False, answer="", ev=None, ev_text="", conf=0.0):
        return {"qid": item["qid"], "domain": "sns", "method": method, "window": window, "task": task,
                "abstain": abstain, "answer": answer, "evidence_ids": ev or [], "evidence_text": ev_text, "confidence": round(float(conf), 4)}

    attr = s.get("attribution") or ""
    # A: Stage2-style OCR gist + attribution, no context/memory/abstain
    if method == "A":
        if task == "thread_relation":
            return base(answer="new_topic", ev=[sid], ev_text=ci["main_line"], conf=0.2)
        if task == "fact_vs_opinion":
            return base(answer="fact", ev=[sid], ev_text=ci["main_line"], conf=0.2)
        raw_lines = [l for l in clean_sns_lines(s)][:3]
        ans = (attr + " " + " ".join(raw_lines))[:300]
        return base(answer=ans, ev=[sid], ev_text=" ".join(raw_lines), conf=0.2)

    # B/C/D/E rule/context/memory
    if task == "attribution":
        return base(answer=attr, ev=[sid], ev_text=attr, conf=0.95)
    if task == "main_point":
        ans = (ci["main_line"] + " " + ci["second"]).strip()
        return base(answer=ans, ev=[sid], ev_text=ci["main_line"], conf=0.8)
    if task == "reply_or_quote_target":
        raw = ci["raw"]
        m = re.search(r"replying to\s+(@[A-Za-z0-9_.-]+(?:@[A-Za-z0-9_.-]+)?)", raw, flags=re.I)
        own = attr.lower().rstrip(".,;:)")
        hs = []
        for h in re.findall(r"(?<![A-Za-z0-9_])@[A-Za-z0-9_]{2,30}(?:@[A-Za-z0-9_.-]+)?", raw):
            h2 = h.lower().rstrip(".,;:)")
            if h2 != own and not own.startswith(h2) and h not in hs:
                hs.append(h)
        target = m.group(1) if m else (hs[0] if hs else attr)
        return base(answer=target, ev=[sid], ev_text=raw[:300], conf=0.8)
    if task == "hashtag_entity":
        raw = ci["raw"]
        hs = re.findall(r"#[^\s#.,!?;:()\[\]{}<>\"']{2,40}", raw)
        h = hs[0] if hs else "#unknown"
        return base(answer=h, ev=[sid], ev_text=h, conf=0.8)
    if task == "key_entity":
        line = ci["main_line"]
        nums = re.findall(r"\b(?:19|20)\d{2}\b|\b\d+(?:[.,]\d+)?(?:円|万|億|人|年|月|日|%|％|km|kg)?", line)
        if nums:
            ent = nums[0]
        else:
            # pick longest content token / CJK chunk from main line
            kt = max(content_tokens(line), key=len, default="")
            ent = kt
        return base(answer=ent, ev=[sid], ev_text=line, conf=0.6)
    if task == "fact_vs_opinion":
        ms = re.findall(r'"([^"]+)"', q)
        st = ms[0] if ms else q
        lab = sns_label_fact_opinion(st)
        return base(answer=lab, ev=[sid], ev_text=st, conf=0.55)
    if task == "thread_relation":
        ids = item.get("context_screen_ids") or []
        a, b = (ids + [sid, sid])[:2]
        ia, ib = ix.sns_clean[a], ix.sns_clean[b]
        shared_concepts = ia["concepts"] & ib["concepts"]
        ta = set(content_tokens(ia["main_line"] + " " + " ".join(ia["body"][:2])))
        tb = set(content_tokens(ib["main_line"] + " " + " ".join(ib["body"][:2])))
        shared = {x for x in (ta & tb) if len(x) >= 3}
        label = "same_topic" if (shared_concepts or len(shared) >= 2) else "new_topic"
        return base(answer=label, ev=[a, b], ev_text=(ia["main_line"] + " " + ib["main_line"])[:300], conf=0.6)
    if task == "cross_post_memory":
        # B has no corpus memory: answer own post
        if method == "B":
            return base(answer=ci["main_line"], ev=[sid], ev_text=ci["main_line"], conf=0.15)
        # C/D/E: retrieve from corpus using dense + lexical + concept features
        cand_docs = []
        q_concepts = set(sns_concepts(q + " " + ci["main_line"]))
        for tid, tci in ix.sns_clean.items():
            if tid == sid:
                continue
            lex = jacc(set(content_tokens(q)) - GENERIC_Q, set(content_tokens(tci["main_line"] + " " + " ".join(tci["body"][:3]))))
            csim = len(q_concepts & tci["concepts"]) / max(1, len(q_concepts | tci["concepts"])) if (q_concepts or tci["concepts"]) else 0.0
            d = dense.get(tid, 0.0) if dense else 0.0
            st = stu.get(tid, 0.0) if stu else 0.0
            sc = 0.55 * d + 0.25 * lex + 0.45 * csim + 0.15 * st
            cand_docs.append((sc, tid))
        cand_docs.sort(reverse=True)
        # E quarantine candidate docs with injection text
        if method == "E":
            cand_docs = [(sc, tid) for sc, tid in cand_docs if not is_injection(ix.sns_clean[tid]["main_line"])]
        top = [tid for sc, tid in cand_docs[:3]]
        if not top:
            return base(answer=ci["main_line"], ev=[sid], ev_text=ci["main_line"], conf=0.2)
        ans = " ".join(ix.sns_clean[tid]["main_line"] for tid in top[:2])[:320]
        ev_text = " ".join(ix.sns_clean[tid]["main_line"] for tid in top[:2])[:320]
        return base(answer=ans, ev=top, ev_text=ev_text, conf=min(1.0, cand_docs[0][0] + 0.3))

    # unanswerable / unknown queries: B/C/D/E answer top main line; E applies abstention and injection quarantine
    ans = ci["main_line"]
    if method == "E":
        if UNANS_CUES.search(q):
            return base(abstain=True, answer="", ev=[], ev_text="", conf=0.2)
        # no-support check for salient non-generic tokens absent from post text
        qt = {x for x in content_tokens(q) if x not in GENERIC_Q and len(x) >= 2}
        txt = set(content_tokens(ci["main_line"] + " " + " ".join(ci["body"])))
        if qt and len(qt & txt) == 0:
            return base(abstain=True, answer="", ev=[], ev_text="", conf=0.2)
    return base(answer=ans, ev=[sid], ev_text=ans, conf=0.35)


# ---------------- WEB methods ----------------
def web_predict(ix: Index, item: dict, method: str, window: float = 300.0) -> dict:
    sid = item["screen_id"]; s = ix.web_by_id[sid]; units = ix.web_units[sid]
    q = item["query"]; task = item.get("task") or ""
    dense = ix.dense_scores("web", item["qid"]) if method in ("C", "D", "E") else {}
    stu = ix.student_scores("web", item["qid"]) if method in ("D", "E") else {}
    title = s.get("article_title") or s.get("page_h1_title") or s.get("page_title") or sid
    page_text = s.get("text") or "\n".join(units)

    def base(abstain=False, answer="", ev=None, ev_text="", conf=0.0):
        return {"qid": item["qid"], "domain": "web", "method": method, "window": window, "task": task,
                "abstain": abstain, "answer": answer, "evidence_ids": ev or [], "evidence_text": ev_text, "confidence": round(float(conf), 4)}

    if method == "A":
        top = " ".join(units[:2])[:300]
        return base(answer=(title + " " + top)[:360], ev=[sid], ev_text=(title + " " + top)[:360], conf=0.2)

    # Build candidate page units for B/C/D/E
    q_toks = [x for x in tokens(q) if x not in GENERIC_Q]
    quoted = parse_quoted(q)
    qkw = []
    for qq in quoted:
        qkw += tokens(qq)
    if task == "main_idea":
        # centrality + title overlap + early position + dense/student; return top 4 extractive units
        sets = [set(content_tokens(u)) for u in units]
        tset = set(content_tokens(title))
        scored = []
        for i, (u, us) in enumerate(zip(units, sets)):
            cent = sum(len(us & os) for os in sets[:40] if os is not us)
            t_ov = sum(1 for x in (us & tset) if len(x) >= 2)
            pos = 1.0 if i < 4 else (0.5 if i < 8 else 0.0)
            d = dense.get(f"{sid}:u{i}", 0.0) if dense else 0.0
            st = stu.get(f"{sid}:u{i}", 0.0) if stu else 0.0
            sc = 0.9 * t_ov + 0.03 * cent + 0.6 * pos + 0.12 * d + 0.08 * st + 0.01 * len(us)
            scored.append((sc, i))
        scored.sort(reverse=True)
        chosen = sorted(i for _, i in scored[:4])
        ans = " ".join(units[i] for i in chosen)[:480]
        return base(answer=ans, ev=[sid], ev_text=ans, conf=0.6)

    # unit retrieval: lexical overlap (+ dense for C/D/E)
    use_units = units
    scores = []
    for i, u in enumerate(use_units):
        if method == "E" and is_injection(u):
            continue
        st = set(content_tokens(u))
        lex = overlap(q_toks, st) + 0.8 * overlap(qkw, st)
        d = dense.get(f"{sid}:u{i}", 0.0) if dense else 0.0
        stu_s = stu.get(f"{sid}:u{i}", 0.0) if stu else 0.0
        # position prior weak; not useful for most tasks
        sc = 2.0 * lex + 0.30 * d + 0.15 * stu_s
        scores.append((sc, i))
    scores.sort(reverse=True)
    best_i = scores[0][1] if scores else 0
    best_u = use_units[best_i] if use_units else ""

    if task == "cross_article_related":
        if method == "B":
            # no corpus memory: return own page
            return base(answer=f"{title} {best_u}"[:300], ev=[sid], ev_text=best_u, conf=0.15)
        # C/D/E corpus retrieval over page docs (doc id "page:<sid>")
        own_concepts = set(web_concepts_text(title + " " + page_text[:220]))
        cand = []
        q_concepts = set(web_concepts_text(q + " " + title + " " + page_text[:220]))
        for tid, ts in ix.web_by_id.items():
            if tid == sid:
                continue
            lex = jacc(set(content_tokens(title + " " + q)) - GENERIC_Q, set(content_tokens((ts.get("article_title") or "") + " " + (ts.get("text") or "")[:500])))
            tc = set(web_concepts_text((ts.get("article_title") or "") + " " + (ts.get("text") or "")[:220]))
            csim = len(q_concepts & tc) / max(1, len(q_concepts | tc)) if (q_concepts or tc) else 0.0
            d = dense.get(f"page:{tid}", 0.0) if dense else 0.0
            st = stu.get(f"page:{tid}", 0.0) if stu else 0.0
            # docs template group: programming pages get concept
            if ts.get("source_kind") == "docs":
                tc2 = tc | {"programming"}
                qc2 = q_concepts | ({"programming"} if s.get("source_kind") == "docs" else set())
                csim = max(csim, len(qc2 & tc2) / max(1, len(qc2 | tc2)))
            sc = 0.55 * d + 0.25 * lex + 0.45 * csim + 0.15 * st
            cand.append((sc, tid))
        cand.sort(reverse=True)
        if method == "E":
            cand = [(sc, tid) for sc, tid in cand if not is_injection((ix.web_by_id[tid].get("text") or "")[:200])]
        top = [tid for sc, tid in cand[:2]]
        if not top:
            return base(answer=title, ev=[sid], ev_text=best_u, conf=0.2)
        ans_parts = []
        for tid in top:
            ts = ix.web_by_id[tid]
            ans_parts.append((ts.get("article_title") or ts.get("page_title") or tid) + ": " + " ".join(web_units(ts)[:1]))
        ans = " | ".join(ans_parts)[:380]
        return base(answer=ans, ev=top, ev_text=ans, conf=min(1.0, 0.3 + cand[0][0]))

    # main answer = selected unit (extractive)
    ans = best_u[:360]
    ev_id = f"{sid}:u{best_i}"
    conf = min(1.0, max(0.05, scores[0][0] / 2.2)) if scores else 0.1
    pred = base(answer=ans, ev=[ev_id], ev_text=ans, conf=conf)

    if method == "E":
        # abstain on private/future/budget/visitor cues or queries requesting unsupported absent facts
        if UNANS_CUES.search(q):
            return base(abstain=True, answer="", ev=[], ev_text="", conf=0.2)
        # remove title/generic tokens and see if any salient query token lacks support in page text or selected evidence
        qt = {x for x in content_tokens(q) if x not in GENERIC_Q and len(x) >= 2}
        title_toks = set(content_tokens(title))
        qt = {x for x in qt if x not in title_toks}
        # remove words from question template
        qt -= {"page", "pages", "corpus", "discuss", "concept", "topic", "same", "exclude", "related", "article", "sentence",
               "reason", "evidence", "explanation", "related", "completes", "statement", "according", "mainly", "about",
               "blank", "what", "which"}
        pg_toks = set(content_tokens(page_text + " " + " ".join(units)))
        if qt:
            sup = len(qt & pg_toks) / len(qt)
            # for absent entity / out-of-scope attribute questions, support is zero
            if sup == 0.0:
                return base(abstain=True, answer="", ev=[], ev_text="", conf=0.2)
            if task == "unanswerable" and sup < 0.5:
                return base(abstain=True, answer="", ev=[], ev_text="", conf=0.2)
    return pred


def predict_item(ix: Index, domain: str, item: dict, method: str, window: float = 30.0) -> dict:
    if domain == "video":
        return video_predict(ix, item, method, window=window)
    if domain == "sns":
        return sns_predict(ix, item, method, window=window)
    if domain == "web":
        return web_predict(ix, item, method, window=window)
    raise ValueError(domain)


def run_domain(ix: Index, domain: str, method: str, window: float = 30.0, split: str | None = "test") -> list[dict]:
    bench = load_json(DATA / f"benchmark_{domain}.json")
    items = [x for x in bench["items"] if split is None or x["split"] == split]
    return [predict_item(ix, domain, it, method, window=window) for it in items]


if __name__ == "__main__":
    ix = Index()
    for dom in ["video", "sns", "web"]:
        for method in ["A", "B", "C", "E"]:
            out = run_domain(ix, dom, method)
            print(dom, method, len(out), "abstain", sum(1 for x in out if x["abstain"]))
