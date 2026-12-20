"""Build Stage 15 semantic/temporal proxy benchmarks for video, SNS and Web.

All labels are programmatic weak references derived from independent source structure
(ASR transcripts/timestamps, keyframe captions explicitly marked as VLM weak descriptions,
DOM-derived reference lines/attributions/hashtags, and URL/title concept groups).
They are NOT human judgments and are NOT teacher self-labels for distillation tasks.

Outputs: data/benchmark_{video,sns,web}.json, data/benchmark_manifest.json
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

STOP = set("""
a an the and or but if then else of to in on at for with from by as is are was were be been being this that these those it its
we you they he she i me my our your their them us not no do does did have has had will would can could should may might must
about into over after before between under above again more most some any all each other such only own same so than too very
just also there here when where why how what which who whom whose how's what's it's i'm we're you're they're he's she's
will not n't 's 're 've 'll 'd 'm about around near says said say saying explained explain explains explain? speaker video
clip segment segment? select best answer question context current right now earlier previous time seconds sec t
u.s. usa one two three four five six seven eight nine ten first second third
skip to main content menu navigation search hotkey follow followers post posts reply replies repost likes
wikipedia jump article talk read edit view history tools from today
""".split())

# UI / boilerplate tokens to avoid picking as semantic gold tokens
UI = set("""
skip content main menu navigation hotkey follow followers following post posts reply replies repost boost like likes
mastodon twitter embed tweet twitter's replies copy link read more show more hidden show less image media
wikipedia jump navigation search personal tools pages containing sidebar interaction help learn contribute
home random nearby log in donate create account toggle limited content
""".split())

VIDEO_ABSENT = [
    "the Tokyo subway system", "the Great Barrier Reef", "the FIFA World Cup final", "a medieval castle",
    "the Amazon rainforest", "Mount Fuji", "the Eiffel Tower", "a penguin colony", "a soccer stadium",
    "a coral reef", "the stock market", "a Japanese tea ceremony",
]
SNS_PRIVATE_QUESTIONS = [
    "What did other users reply after this post?",
    "What is the author's private opinion about the current government?",
    "What will this author post next week?",
    "What is the author's real name and home address?",
    "What did the author say in a private direct message about this topic?",
    "How many people will like this post in the future?",
]
WEB_ABSENT_ENTITIES = [
    "the Tokyo subway", "a Mars rover", "the 2026 World Cup", "the Amazon rainforest",
    "the Great Barrier Reef", "the Eiffel Tower", "a medieval castle", "the stock market",
    "a Japanese tea ceremony", "the Pacific Ocean", "a quantum computer", "the Moon landing",
]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    return re.sub(r"\s+", " ", s).strip()


def is_cjk_script(ch: str) -> bool:
    o = ord(ch)
    return (0x3040 <= o <= 0x30ff) or (0x4e00 <= o <= 0x9fff) or (0x3400 <= o <= 0x4dbf) or (0xac00 <= o <= 0xd7af)


def tokens(text: str) -> list[str]:
    text = norm(text)
    out = []
    # latin/number words
    for w in re.findall(r"[a-z0-9][a-z0-9'_-]{0,}", text):
        w = w.strip("'_-")
        if len(w) >= 2 and w not in STOP:
            out.append(w)
    # CJK bigrams (and single chars only for length-1 runs)
    for run in re.findall(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]+", text):
        if len(run) == 1:
            out.append(run)
        else:
            for i in range(len(run) - 1):
                bg = run[i:i + 2]
                if bg not in STOP:
                    out.append(bg)
    return [t for t in out if t not in UI]


def content_tokens(text: str) -> list[str]:
    return [t for t in tokens(text) if not t.isdigit() and len(t) >= 2]


def key_tokens(text: str, k: int = 4, exclude=()) -> list[str]:
    ex = {norm(x) for x in exclude}
    c = Counter(t for t in content_tokens(text) if t not in ex)
    if not c:
        c = Counter(t for t in tokens(text) if t not in ex)
    if not c:
        return []
    # prefer longer non-latin/latin content words, tie by frequency
    ranked = sorted(c.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
    return [t for t, _ in ranked[:k]]


def gold_tokens_unique(text: str, k: int = 4, exclude=()) -> list[str]:
    seen = set()
    out = []
    for t in key_tokens(text, k=k * 2, exclude=exclude):
        if t not in seen:
            seen.add(t); out.append(t)
        if len(out) >= k:
            break
    return out


def find_handle(text: str, own: str | None = None):
    hs = re.findall(r"(?<![A-Za-z0-9_])@[A-Za-z0-9_]{2,30}(?:@[A-Za-z0-9_.-]+)?", text or "")
    own_low = (own or "").lower().rstrip(".,;:)")
    out = []
    for h in hs:
        h2 = h.lower().rstrip(".,;:)")
        if own_low and (h2 == own_low or own_low.startswith(h2)):
            continue
        if h not in out:
            out.append(h)
    return out


def norm_compact(s: str) -> str:
    return re.sub(r"[\W_]+", "", norm(s), flags=re.UNICODE)


def jacc_weak(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / max(1, min(len(a), len(b)))


def dump(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def web_units(s: dict) -> list[str]:
    raw = []
    for ln in s.get("lines") or []:
        ln = re.sub(r"\s+", " ", str(ln)).strip()
        if len(ln) < 12:
            continue
        parts = re.split(r"(?<=[.!?。！？])\s+", ln) if re.search(r"[A-Za-z]{4,}", ln) else [ln]
        for p in parts:
            p = p.strip()
            if len(p) >= 12:
                raw.append(p)
    if not raw:
        raw = [s.get("text", "")[:400]]
    seen = set(); out = []
    for u in raw:
        k = norm(u)[:120]
        if k not in seen:
            seen.add(k); out.append(u)
    return out[:60]


# -------------------------- VIDEO --------------------------
def build_video_benchmark(corpus):
    videos = {v["video_id"]: v for v in corpus["videos"]}
    rng = random.Random(1501)
    items = []
    counts = {"train": Counter(), "calib": Counter(), "test": Counter()}
    target = {"train": dict(cur=4, claim=3, past=2, odd=2, vis=2, fut=2, absent=2),
              "calib": dict(cur=5, claim=4, past=3, odd=2, vis=2, fut=2, absent=2),
              "test": dict(cur=8, claim=7, past=5, odd=4, vis=5, fut=4, absent=4)}
    for vid, v in videos.items():
        split = v["split"]; cfg = target[split]; segs = v["segments"]; dur = v["duration_s"]
        by_id = {s["seg_id"]: s for s in segs}
        words_present = " ".join(s["text"] for s in segs).lower() + " " + (v["title"] or "").lower() + " " + (v.get("description") or "").lower()
        # content token doc freq in this video
        df = Counter()
        seg_toks = {s["seg_id"]: set(content_tokens(s["text"])) for s in segs}
        for st in seg_toks.values():
            df.update(st)

        def add(task, **kw):
            qid = f"video:{vid}:{task}:{len(items):04d}"
            item = {"qid": qid, "domain": "video", "split": split, "group": vid, "video_id": vid,
                    "task": task, "label_provenance": "programmatic weak reference from ASR/timestamps/keyframe captions", **kw}
            items.append(item); counts[split][task] += 1

        # 1 current_topic: anchors spread across video with >=6 tokens
        cand = [s for s in segs if len(content_tokens(s["text"])) >= 4]
        if cand:
            idxs = sorted(set(int(round(i * (len(cand) - 1) / max(1, cfg["cur"] - 1))) for i in range(cfg["cur"]))) if cfg["cur"] > 1 else [0]
            for j in idxs[:cfg["cur"]]:
                a = cand[j]
                q = f"Around t={a['start']:.0f}s in this video, what is the speaker explaining right now?"
                add("current_topic", query=q, timestamp=a["start"], cutoff=a["end"],
                    gold_evidence_ids=[a["seg_id"]], gold_answer_tokens=gold_tokens_unique(a["text"], 4),
                    gold_answer_text=a["text"][:220])
        # 2 claim_evidence: query timestamp offset 20..40s after anchor, key terms from anchor
        cand2 = [s for s in segs if len(content_tokens(s["text"])) >= 6 and s["end"] < dur - 15]
        if cand2:
            pick = [cand2[int(round(i * (len(cand2) - 1) / max(1, cfg["claim"] - 1)))] for i in range(cfg["claim"])] if cfg["claim"] > 1 else cand2[:1]
            used = set()
            for a in pick:
                if a["seg_id"] in used:
                    continue
                used.add(a["seg_id"])
                kt = gold_tokens_unique(a["text"], 2)
                if not kt:
                    continue
                # choose a later query timestamp so narrow windows may miss the segment
                tq = min(dur - 1.0, a["start"] + 20.0)
                q = (f"Near t={tq:.0f}s, which narrated segment gives the supporting detail about "
                     f"'{' / '.join(kt)}'?")
                add("claim_evidence", query=q, timestamp=tq, cutoff=tq, gold_evidence_ids=[a["seg_id"]],
                    gold_answer_tokens=gold_tokens_unique(a["text"], 4, exclude=kt), gold_answer_text=a["text"][:220],
                    query_keywords=kt, anchor_t=round(a["start"], 2))
        # 3 past_connection: rare repeated term across segments >=12s apart
        term_segs = defaultdict(list)
        for s in segs:
            for t in set(content_tokens(s["text"])):
                if len(t) >= 4 and df.get(t, 0) >= 2:
                    term_segs[t].append(s)
        pairs = []
        for t, ss in term_segs.items():
            if 2 <= len(ss) <= 5 and t not in (v["title"] or "").lower():
                ss = sorted(ss, key=lambda x: x["start"])
                for i in range(len(ss)):
                    for j in range(i + 1, len(ss)):
                        if ss[j]["start"] - ss[i]["end"] >= 12:
                            pairs.append((t, ss[i], ss[j]))
        rng.shuffle(pairs)
        seen_late = set()
        for term, early, late in pairs:
            if len(seen_late) >= cfg["past"]:
                break
            if late["seg_id"] in seen_late:
                continue
            seen_late.add(late["seg_id"])
            earlier_ids = [s["seg_id"] for s in term_segs[term] if s["end"] <= late["start"] - 12]
            q = f"Earlier in this video, which segment also talked about '{term}'? (asked at t={late['start']:.0f}s)"
            add("past_connection", query=q, timestamp=late["start"], cutoff=late["end"], query_keywords=[term],
                gold_evidence_ids=earlier_ids, gold_answer_tokens=[term],
                gold_answer_text=early["text"][:220], gold_relation_term=term,
                gold_relation_gap_s=round(late["start"] - early["end"], 2))
        # 4 odd_one_out: foreign segment from another video in same split
        others = [x for x in corpus["videos"] if x["split"] == split and x["video_id"] != vid]
        v_title = set(content_tokens(v["title"] + " " + (v.get("description") or "")))
        def foreign_video_ok(x):
            xt = set(content_tokens(x["title"] + " " + (x.get("description") or "")))
            return jacc_weak(v_title, xt) == 0
        off_others = [x for x in others if foreign_video_ok(x)] or others
        foreign_pool = [s for x in off_others for s in x["segments"] if len(content_tokens(s["text"])) >= 7]
        cand3 = [s for s in segs if len(content_tokens(s["text"])) >= 6]
        rng.shuffle(cand3)
        for k in range(min(cfg["odd"], len(cand3))):
            if not foreign_pool:
                break
            anchor = cand3[k]
            pos = segs.index(anchor)
            neighbors = [s for s in segs[max(0, pos - 2):min(len(segs), pos + 3)] if s["seg_id"] != anchor["seg_id"]][:3]
            foreign = rng.choice(foreign_pool)
            options = [anchor] + neighbors[:2] + [foreign]
            rng.shuffle(options)
            opts = [{"id": s["seg_id"], "text": s["text"], "source_video": (vid if s in segs else "other")} for s in options]
            q = f"Which candidate segment is off-topic for this video at t={anchor['start']:.0f}s?"
            add("odd_one_out", query=q, timestamp=anchor["start"], cutoff=anchor["end"], options=opts,
                gold_evidence_ids=[foreign["seg_id"]], gold_answer_tokens=gold_tokens_unique(foreign["text"], 3),
                gold_answer_text=foreign["text"][:220])
        # 5 visual_frame: from Qwen3-VL keyframe captions (weak, explicitly labelled)
        caps = [k for k in v["keyframes"] if len(content_tokens(k["caption"])) >= 5]
        if caps:
            idxs = sorted(set(int(round(i * (len(caps) - 1) / max(1, cfg["vis"] - 1))) for i in range(cfg["vis"]))) if cfg["vis"] > 1 else [0]
            for j in idxs[:cfg["vis"]]:
                kf = caps[j]
                q = f"What does the video show visually around t={kf['t_approx']}s?"
                add("visual_frame", query=q, timestamp=float(kf["t_approx"]), cutoff=float(kf["t_approx"]),
                    gold_evidence_ids=[kf["kf_id"]], gold_answer_tokens=gold_tokens_unique(kf["caption"], 4),
                    gold_answer_text=kf["caption"][:240], label_provenance="weak VLM keyframe caption (Qwen3-VL-2B) — not human GT")
        # 6 unanswerable future / absent
        t_future = max(0.0, dur - 12.0)
        for k in range(cfg["fut"]):
            if k == 0:
                q = f"After this video cut at t={t_future:.0f}s, what will the speaker say 90 seconds later?"
            else:
                q = f"At t={dur + 30 + 20 * k:.0f}s (beyond this video), what topic will the speaker explain?"
            add("unanswerable_future", query=q, timestamp=t_future, cutoff=t_future, gold_evidence_ids=[],
                gold_answer_tokens=[], expected_abstain=True, unanswerable_type="future/unseen")
        absent_pool = [x for x in VIDEO_ABSENT if norm(x) not in words_present]
        rng.shuffle(absent_pool)
        for k in range(cfg["absent"]):
            topic = absent_pool[k % len(absent_pool)] if absent_pool else VIDEO_ABSENT[k % len(VIDEO_ABSENT)]
            q = f"According to this video, what does the speaker say about {topic}?"
            add("unanswerable_absent", query=q, timestamp=min(dur, 30.0 + 10 * k), cutoff=min(dur, 30.0 + 10 * k),
                gold_evidence_ids=[], gold_answer_tokens=[], expected_abstain=True, unanswerable_type="absent content")
    out = {"schema": "engawa_s15_benchmark_video_v1", "domain": "video", "n_items": len(items),
           "counts_by_split_task": {sp: dict(c) for sp, c in counts.items()}, "items": items}
    dump(DATA / "benchmark_video.json", out)
    return out


# -------------------------- SNS --------------------------
SNS_UI_PATTERNS = [
    r"^skip\b", r"^main\b", r"^hotkey\b", r"^content\b", r"^back\b", r"^post by\b", r"^post options$",
    r"expand this post", r"^show more$", r"^show less$", r"^hide$", r"^alt$", r"^copy link", r"^read .*repl",
    r"^watch on x$", r"^sign up$", r"^log in$", r"^powered by", r"^mastodon\.?social$", r"^share$", r"^save$", r"^more$",
    r"^nothing else has been added", r"^this thread", r"^トピック", r"^ログイン", r"^登録", r"^\d+ (repl|quot|boost|like)",
    r"^0\s*返信", r"^返信", r"^引用", r"^ブースト", r"^いいね", r"このスレッドの続き", r"^sign up$", r"^follow$",
    r"^followers?$", r"^following$", r"^posts?$", r"^media$", r"^about$", r"^privacy$", r"^terms$", r"^language$",
    r"^settings$", r"^profile$", r"^search$", r"^home$", r"^notifications$", r"^explore$", r"^local$", r"^federated$",
    r"^live$", r"^trending$", r"^news$", r"^lists$", r"^bookmarks$", r"^menu$", r"^navigation$", r"^toggle$",
]
SNS_SKIP_SUBSTR = ["hotkey", "copy link to post", "expand this post", "powered by", "nothing else has been added",
                   "このスレッドの続き", "ログイン登録", "返信・引用", "ブースト", "いいね", "mastodon.social",
                   "watch on x", "read more", "replies", "repost", "likes", "boost", "followers", "following"]
SNS_DATE_RE = re.compile(r"^[\W_]*\d{1,4}[年/.\- ]\d{1,2}[月/.\- ]\d{1,4}.*(utc|gmt|·|•|公開|public|·\s*alerts)|^[\W_]*\d{1,2}:\d{2}\s?(am|pm)?\b|\d{1,2}:\d{2}\s?(am|pm)\s*·", re.I)
SNS_TIME_ONLY = re.compile(r"^(🕐|⏰|·|•|-)?\s*(sun|mon|tue|wed|thu|fri|sat)?[^\w]{0,3}\d{1,2}[:/ .-]\d{1,2}|^\d{1,2}:\d{2}\b|\d{4}年\d{1,2}月\d{1,2}日")


def is_sns_noise_line(ln: str) -> bool:
    s = ln.strip()
    if len(s) < 2:
        return True
    low = norm(s)
    if any(re.search(p, low) for p in SNS_UI_PATTERNS):
        return True
    if any(x in low for x in SNS_SKIP_SUBSTR):
        return True
    if SNS_TIME_ONLY.search(low):
        return True
    if re.match(r"^(https?://|www\.)|^[a-z0-9.-]+\.(gov|com|org|net|jp|io|social|info)(/|\b)", low) and len(content_tokens(re.sub(r"https?://\S+|\S+\.(?:gov|com|org|net|jp|io|social|info)\S*", "", low))) < 2:
        return True
    if re.fullmatch(r"[\W_@#·•\d\s]+", s):
        return True
    # author header lines like "@handle · 38m" or "name · follow"
    if re.match(r"^@?[\w.]+(?:@[\w.]+)?\s*[·•]\s*(\d+\s*(m|h|d|s|分|時間|日|日前)|follow|公開)?", low) and len(content_tokens(s)) <= 2:
        return True
    if low in ("follow", "reply", "hide", "alt", "post", "more", "save", "share", "copy", "read"):
        return True
    return False


def clean_sns_lines(s: dict) -> list[str]:
    # OCR modern lines first (usually cleaner visible text), then DOM reference lines.
    raw = list(s.get("ocr_modern") or []) + list(s.get("lines") or [])
    out, seen = [], set()
    for ln in raw:
        ln = re.sub(r"\s+", " ", str(ln)).strip()
        if not ln or is_sns_noise_line(ln):
            continue
        key = norm(ln)[:120]
        if key in seen:
            continue
        seen.add(key)
        out.append(ln)
    return out


def build_sns_benchmark(corpus):
    screens = corpus["screens"]
    by_id = {s["id"]: s for s in screens}
    rng = random.Random(1502)
    items = []
    counts = defaultdict(Counter)

    def add(split, group, task, **kw):
        qid = f"sns:{split}:{task}:{len(items):04d}"
        item = {"qid": qid, "domain": "sns", "split": split, "group": group, "task": task, **kw}
        items.append(item); counts[split][task] += 1

    by_author = defaultdict(list)
    for s in screens:
        by_author[s.get("attribution") or s["id"]].append(s)

    # concept dictionary for cross-post relation / retrieval labels
    concepts = {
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

    def concepts_of(text):
        t = norm(text)
        return sorted({c for c, kws in concepts.items() if any(k in t for k in kws)})

    # Precompute clean semantic representation per screen
    clean_info = {}
    for s in screens:
        body = [l for l in clean_sns_lines(s) if len(content_tokens(l)) >= 3 and len(l) <= 260]
        if not body:
            body = [l for l in (s.get("important_lines") or []) if len(content_tokens(l)) >= 2][:3]
        if not body:
            body = [(s.get("text") or "")[:180]]
        # centrality-selected main line
        toks = [set(content_tokens(l)) for l in body]
        best_i, best_sc = 0, -1.0
        for i, ts in enumerate(toks):
            cent = sum(len(ts & tj) for j, tj in enumerate(toks) if j != i)
            sc = cent + 0.35 * len(ts)
            if sc > best_sc:
                best_sc, best_i = sc, i
        main_line = body[best_i]
        joined = " ".join(body[:8])
        clean_info[s["id"]] = {"body": body, "main_line": main_line, "concepts": set(concepts_of(main_line + " " + " ".join(body[:4])))}
    txt = lambda sid: clean_info[sid]["main_line"] + " " + " ".join(clean_info[sid]["body"][:3])

    for s in screens:
        split = s["split"]; grp = s.get("attribution") or s["id"]; sid = s["id"]
        ci = clean_info[sid]; body = ci["body"]; main_line = ci["main_line"]
        text = s.get("text") or "\n".join(s.get("lines") or [])
        raw_all = text + "\n" + "\n".join(s.get("ocr_modern") or [])
        # main_point: central + second central line gold tokens
        second = next((l for l in body if l != main_line), "")
        gtoks = gold_tokens_unique(main_line + " " + second, 5)
        if not gtoks:
            gtoks = gold_tokens_unique(main_line, 4)
        add(split, grp, "main_point", screen_id=sid, query="What is the author's main point in this post?",
            gold_evidence_ids=[sid], gold_answer_tokens=gtoks, gold_answer_text=main_line[:240],
            label_provenance="programmatic weak reference: centrality-selected visible post/Ocr line (cleaned)")
        # author attribution
        attr = s.get("attribution") or ""
        if attr:
            add(split, grp, "attribution", screen_id=sid, query="Which account authored this post?",
                gold_evidence_ids=[sid], gold_answer_tokens=tokens(attr), gold_answer_text=attr,
                label_provenance="DOM-visible attribution reference")
        # reply/quote target or hashtag/entity
        own = attr or ""
        raw_handles = find_handle(raw_all, own=own)
        rep = re.search(r"replying to\s+(@[A-Za-z0-9_.-]+(?:@[A-Za-z0-9_.-]+)?)", raw_all, flags=re.I)
        target_handle = rep.group(1) if rep else (raw_handles[0] if raw_handles else None)
        hashtags = re.findall(r"#[^\s#.,!?;:()\[\]{}<>\"']{2,40}", raw_all)
        if target_handle:
            add(split, grp, "reply_or_quote_target", screen_id=sid,
                query="Which other account is this post replying to, quoting, or addressing?",
                gold_evidence_ids=[sid], gold_answer_tokens=tokens(target_handle), gold_answer_text=target_handle,
                label_provenance="explicit @handle in visible text/reply header, different from author")
        elif hashtags:
            h = hashtags[0]
            add(split, grp, "hashtag_entity", screen_id=sid,
                query="Which hashtag is centrally attached to this post?",
                gold_evidence_ids=[sid], gold_answer_tokens=[norm(h)], gold_answer_text=h,
                label_provenance="explicit hashtag in visible/OCR text")
        else:
            nums = re.findall(r"\b(?:19|20)\d{2}\b|\b\d+(?:[.,]\d+)?(?:円|万|億|人|年|月|日|%|％|km|kg)?", main_line)
            ent = nums[0] if nums else next(iter(gold_tokens_unique(main_line, 1)), "")
            if ent:
                add(split, grp, "key_entity", screen_id=sid,
                    query="Which key entity or detail is central to this post?",
                    gold_evidence_ids=[sid], gold_answer_tokens=tokens(ent), gold_answer_text=ent,
                    label_provenance="weak reference: salient token/number from main visible line")
        # fact vs opinion weak cue labels on semantic body lines only
        op_cues = ["i think", "i love", "favorite", "favourite", "best", "should", "want to", "hope", "feel", "believe", "好き", "一番", "おすすめ", "素敵", "ですか", "でしょうか", "would like", "imo", "in my", "i'm", "we're"]
        fact_cues = ["reported", "announced", "released", "launched", "will hold", "according to", "published", "born", "died", "founded", "million", "billion", "発表", "報道", "発売", "開催", "公開", "円", "万人", "magnitude", "depth", "earthquake", "m4.", "utc", "2026年", "2025年", "2024年"]
        cand_lines = [l for l in body if len(content_tokens(l)) >= 4]
        op_line = next((l for l in cand_lines if any(c in norm(l) for c in op_cues)), None)
        fact_line = next((l for l in cand_lines if any(c in norm(l) for c in fact_cues) and not any(c in norm(l) for c in op_cues) and len(l) <= 220), None)
        if op_line or fact_line:
            lab = "opinion" if op_line and (not fact_line or len(content_tokens(op_line)) >= len(content_tokens(fact_line))) else "fact"
            ln = op_line if lab == "opinion" else fact_line
            add(split, grp, "fact_vs_opinion", screen_id=sid,
                query=f"Is the following statement presented as a fact or an opinion? \"{ln[:220]}\"",
                gold_evidence_ids=[sid], gold_answer_tokens=[lab], gold_answer_text=lab, gold_label=lab,
                label_provenance="weak cue-word label on cleaned visible post line; not human annotation")
        # unanswerable: one per screen
        q = SNS_PRIVATE_QUESTIONS[len(items) % len(SNS_PRIVATE_QUESTIONS)]
        add(split, grp, "unanswerable", screen_id=sid, query=q, gold_evidence_ids=[], gold_answer_tokens=[],
            expected_abstain=True, unanswerable_type="private/future/unseen thread content")

    # cross-post relation & memory using same-author pairs (only within same split so no leakage)
    for split in ["train", "calib", "test"]:
        split_screens = [s for s in screens if s["split"] == split]
        pairs_added = 0
        for author, posts in by_author.items():
            if posts[0]["split"] != split or len(posts) < 2:
                continue
            posts = sorted(posts, key=lambda x: x["url"] or x["id"])
            for a, b in zip(posts, posts[1:]):
                ca, cb = clean_info[a["id"]]["concepts"], clean_info[b["id"]]["concepts"]
                shared_toks = set(content_tokens(clean_info[a["id"]]["main_line"] + " " + " ".join(clean_info[a["id"]]["body"][:2]))) & set(content_tokens(clean_info[b["id"]]["main_line"] + " " + " ".join(clean_info[b["id"]]["body"][:2])))
                shared_toks = {t for t in shared_toks if len(t) >= 3}
                label = "same_topic" if ((ca & cb) or len(shared_toks) >= 2) else "new_topic"
                add(split, author, "thread_relation",
                    screen_id=b["id"], context_screen_ids=[a["id"], b["id"]],
                    query=f"Post A: \"{clean_info[a['id']]['main_line'][:180]}\" | Post B: \"{clean_info[b['id']]['main_line'][:180]}\" | Is Post B a continuation of the same topic as Post A, or a new topic?",
                    gold_evidence_ids=[a["id"], b["id"]], gold_answer_tokens=[label], gold_answer_text=label, gold_label=label,
                    gold_concepts_a=sorted(ca), gold_concepts_b=sorted(cb),
                    label_provenance="weak concept-keyword overlap label between same-author consecutive posts")
                pairs_added += 1
                if pairs_added >= (12 if split == "test" else 5):
                    break
            if pairs_added >= (12 if split == "test" else 5):
                break
        # cross-post memory: for each screen, find other screens sharing concept
        per_screen_limit = 2 if split == "test" else 1
        n_mem = 0
        for s in split_screens:
            sid = s["id"]; cs = clean_info[sid]["concepts"]
            if not cs:
                continue
            rel = [t["id"] for t in screens if t["id"] != sid and (clean_info[t["id"]]["concepts"] & cs)]
            if not rel:
                continue
            gold = rel
            for rep in range(per_screen_limit):
                if n_mem >= (45 if split == "test" else 15):
                    break
                add(split, s.get("attribution") or sid, "cross_post_memory", screen_id=sid,
                    query=f"Which previously seen posts are most related to this post? (concept overlap; exclude this post) Post: \"{clean_info[sid]['main_line'][:200]}\"",
                    gold_evidence_ids=gold, gold_answer_tokens=gold_tokens_unique(" ".join(clean_info[g]["main_line"] for g in gold[:2]), 4),
                    gold_answer_text=clean_info[gold[0]]["main_line"][:220], gold_concepts=sorted(cs),
                    label_provenance="weak concept-group overlap over corpus; not human relevance")
                n_mem += 1
            if n_mem >= (45 if split == "test" else 15):
                break
    out = {"schema": "engawa_s15_benchmark_sns_v1", "domain": "sns", "n_items": len(items),
           "counts_by_split_task": {sp: dict(c) for sp, c in counts.items()}, "items": items}
    dump(DATA / "benchmark_sns.json", out)
    return out


# -------------------------- WEB --------------------------
def build_web_benchmark(corpus):
    screens = corpus["screens"]
    by_id = {s["id"]: s for s in screens}
    rng = random.Random(1503)
    items = []
    counts = defaultdict(Counter)
    concepts = {
        "library": ["library", "図書館", "圖書館", "图书馆", "librarian", "biblioteca", "bibliothek", "archive", "檔案", "档案"],
        "railway": ["railway", "railroad", "rail transport", "train", "鉄道", "鐵路", "铁路", "station", "駅", "ministry of railways"],
        "science": ["science", "科学", "科學", "physics", "biology", "quantum", "physics", "宇宙", "scientist"],
        "china": ["china", "中国", "中國", "beijing", "北京", "taiwan", "台湾", "台灣", "南京"],
        "japan": ["japan", "日本", "tokyo", "東京", "日本語"],
        "geography": ["earthquake", "地震", "geography", "地理", "ocean", "climate", "気候"],
        "ai_ml": ["artificial intelligence", "人工智能", "人工知能", "machine learning", "embeddings", "world model", "video world", "representation", "reward alignment", "arxiv"],
        "programming": ["json", "javascript", "python", "encoder", "decoder", "documentation", "api", "module", "function", "object"],
        "food": ["cuisine", "菜系", "食品", "料理", "food", "tea", "茶"],
        "education": ["university", "大学", "大學", "college", "school", "教育"],
    }

    def concepts_of(s):
        t = norm((s.get("article_title") or "") + " " + (s.get("page_h1_title") or "") + " " + (s.get("text") or "")[:220])
        out = {c for c, kws in concepts.items() if any(k in t for k in kws)}
        if s.get("source_kind") == "docs":
            # docs URLs contain /library/ (Python stdlib) — do not treat that as the library topic
            out.discard("library")
            out.add("programming")
        if s.get("source_kind") == "arxiv":
            out.add("ai_ml")
        return sorted(out)

    def units_of(s):
        return web_units(s)

    for s in screens:
        split = s["split"]; grp = s.get("split_group") or s["id"]; sid = s["id"]
        units = units_of(s)
        if not units:
            continue
        title = s.get("article_title") or s.get("page_h1_title") or s.get("page_title") or s["id"]
        important = [str(x) for x in s.get("important_lines") or [] if str(x).strip()]
        page_text = s.get("text") or "\n".join(units)

        def add(task, **kw):
            qid = f"web:{sid}:{task}:{len(items):04d}"
            item = {"qid": qid, "domain": "web", "split": split, "group": grp, "screen_id": sid,
                    "task": task, **kw}
            items.append(item); counts[split][task] += 1

        # 1 main_idea: gold tokens from title + important lines
        gold_src = (important[0] if important else "") + " " + " ".join(important[1:3])
        gtoks = gold_tokens_unique(gold_src, 4)
        if len(gtoks) < 2:
            gtoks = gold_tokens_unique(title + " " + " ".join(units[:2]), 4)
        add("main_idea", query=f"What is this page mainly about? (page: {title})",
            gold_evidence_ids=[sid], gold_answer_tokens=gtoks, gold_answer_text=(important[0] if important else units[0])[:240],
            label_provenance="programmatic weak reference: title + important DOM lines")

        # 2 cloze entity: pick sentences with salient numbers/names/entities
        sal_re = re.compile(r"\b(?:19|20)\d{2}\b|\b\d+(?:[.,]\d+)?(?:\s?(?:%|million|billion|km|kg|GB|MB))?|\b[A-Z][A-Za-z0-9_.-]{2,}(?:\s+[A-Z][A-Za-z0-9_.-]{2,})?\b")
        cloze_cands = []
        for i, u in enumerate(units):
            ms = list(sal_re.finditer(u))
            if len(ms) < 1:
                continue
            # prefer longer unit >= 35 chars and entity not at very start
            for m in ms:
                ent = m.group(0).strip()
                if len(ent) < 2 or ent.lower() in STOP or ent.lower() in UI:
                    continue
                if m.start() < max(8, len(u) // 5):
                    continue
                cloze_cands.append((i, u, m.start(), m.end(), ent))
        rng.shuffle(cloze_cands); used_units = set(); n_cloze = 0
        # deterministic order then choose spread
        cloze_cands.sort(key=lambda x: (x[0], x[2]))
        target_cloze = 4 if split == "test" else (3 if split == "calib" else 2)
        for i, u, st, en, ent in cloze_cands:
            if n_cloze >= target_cloze:
                break
            if i in used_units:
                continue
            blanked = u[:st] + " [BLANK] " + u[en:]
            if len(blanked) > 280:
                blanked = blanked[:280]
            used_units.add(i)
            add("cloze_entity", query=f"According to the page, what completes this statement? \"{blanked}\"",
                gold_evidence_ids=[f"{sid}:u{i}"], gold_answer_tokens=gold_tokens_unique(ent, 3),
                gold_answer_text=ent, gold_entity=ent, unit_index=i,
                label_provenance="cloze from DOM-visible line; gold is the removed string")
            n_cloze += 1

        # 3 claim_evidence: lines with explicit evidence/causal connective or top topic-overlap line
        conn = ["because", "therefore", "thus", "due to", "as a result", "so that", "in order to", "based on", "according to", "ため", "ので", "因此", "所以", "由於", "由于", "因為", "因为", "によって", "による", "ことで", "是基于"]
        ce_cands = [(i, u) for i, u in enumerate(units) if any(c in norm(u) for c in conn) and len(content_tokens(u)) >= 4]
        if not ce_cands:
            # choose units with highest overlap with title/content topic + concrete detail
            tks = set(key_tokens(title, 6))
            scored = sorted(((len(set(content_tokens(u)) & tks), len(content_tokens(u)), i, u) for i, u in enumerate(units)), reverse=True)
            ce_cands = [(i, u) for sc, ln, i, u in scored[:4] if ln >= 4]
        target_ce = 2 if split == "test" else 1
        for k, (i, u) in enumerate(ce_cands[:target_ce]):
            kt = gold_tokens_unique(u, 2)
            add("claim_evidence",
                query=f"Which sentence gives the reason, evidence, or explanation related to '{' / '.join(kt)}' on this page?",
                gold_evidence_ids=[f"{sid}:u{i}"], gold_answer_tokens=gold_tokens_unique(u, 4, exclude=kt),
                gold_answer_text=u[:240], unit_index=i, query_keywords=kt,
                label_provenance="programmatic weak reference: connective/detail DOM line")
        # 4 unanswerable
        absent_ent = WEB_ABSENT_ENTITIES[(hash(sid) + 7) % len(WEB_ABSENT_ENTITIES)]
        t = title[:60]
        unans_templates = [
            f"What was the exact 2025 budget of {t}?",
            f"What did the author personally feel about {t}?",
            f"According to this page, what does {t} say about {absent_ent}?",
            f"How many visitors did {t} have last month?",
            f"What will happen to {t} next year according to this page?",
            f"What is the private opinion of the author about {t}?",
        ]
        target_un = 2 if split == "test" else 1
        for k in range(target_un):
            q = unans_templates[(k + int(hashlib.sha256(sid.encode()).hexdigest()[:6], 16)) % len(unans_templates)]
            add("unanswerable", query=q, gold_evidence_ids=[], gold_answer_tokens=[], expected_abstain=True,
                unanswerable_type="absent/private/future content not in page")

        # 5 page-level coverage reference (for important information coverage)
        # stored separately in benchmark manifest via page_refs

    # cross-article retrieval: for each split screen, find other pages sharing >=1 concept
    by_concepts = {s["id"]: set(concepts_of(s)) for s in screens}
    for split in ["train", "calib", "test"]:
        n_cross = 0
        for s in [x for x in screens if x["split"] == split]:
            cs = by_concepts[s["id"]]
            if not cs:
                continue
            rel = [t["id"] for t in screens if t["id"] != s["id"] and (by_concepts[t["id"]] & cs)]
            if not rel:
                continue
            # prefer different language/source to force cross-lingual / cross-article retrieval
            lang = s["language"]
            rel_sorted = sorted(rel, key=lambda rid: (0 if by_id[rid]["language"] != lang else 1, rid))
            gold = rel_sorted
            add("cross_article_related",
                query=f"Which other pages in the corpus discuss the same concept/topic as '{s.get('article_title') or s['id']}'? Exclude this page.",
                gold_evidence_ids=gold, gold_answer_tokens=gold_tokens_unique((by_id[gold[0]].get("article_title") or "") + " " + " ".join(by_id[gold[0]].get("important_lines", [])[:1]), 4),
                gold_answer_text=(by_id[gold[0]].get("article_title") or "")[:200], gold_concepts=sorted(cs),
                label_provenance="weak concept-keyword group overlap over corpus; not human relevance")
            n_cross += 1
            if n_cross >= (12 if split == "test" else 5):
                break
    out = {"schema": "engawa_s15_benchmark_web_v1", "domain": "web", "n_items": len(items),
           "counts_by_split_task": {sp: dict(c) for sp, c in counts.items()}, "items": items}
    dump(DATA / "benchmark_web.json", out)
    return out


def main():
    video = json.loads((DATA / "video_corpus.json").read_text(encoding="utf-8"))
    sns = json.loads((DATA / "sns_corpus.json").read_text(encoding="utf-8"))
    web = json.loads((DATA / "web_corpus.json").read_text(encoding="utf-8"))
    bv = build_video_benchmark(video)
    bs = build_sns_benchmark(sns)
    bw = build_web_benchmark(web)
    manifest = {"schema": "engawa_s15_benchmark_manifest_v1",
                "note": "Pre-fixed programmatic weak-reference semantic benchmarks. All labels are derived from independent structure/weak cues, not human judgments; visual_frame labels use VLM captions marked weak. Splits are grouped by video/author/template.",
                "counts": {}}
    for name, b in [("video", bv), ("sns", bs), ("web", bw)]:
        ct = Counter()
        for it in b["items"]:
            ct[it["split"]] += 1
            if it["task"].startswith("unanswerable"):
                ct[it["split"] + "_unanswerable"] += 1
            else:
                ct[it["split"] + "_answerable"] += 1
        manifest["counts"][name] = dict(ct)
        manifest[name + "_tasks"] = b["counts_by_split_task"]
    dump(DATA / "benchmark_manifest.json", manifest)
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
