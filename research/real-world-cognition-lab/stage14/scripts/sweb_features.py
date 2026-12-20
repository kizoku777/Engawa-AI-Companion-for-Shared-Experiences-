#!/usr/bin/env python3
"""Shared feature/heuristic library for Stage social/web screen understanding (CPU only, no external APIs)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

_PKGS = os.environ.get("SWEB_PKGS", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb_pkgs")
if Path(_PKGS).exists() and _PKGS not in sys.path:
    sys.path.insert(0, _PKGS)

ROOT = Path(__file__).resolve().parents[1]
DATA_TMP = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))
OCR_DIR = DATA_TMP / "ocr"

CJK = r"\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af"
CJK_RUN = re.compile(f"[{CJK}]+")
WORD = re.compile(r"[a-z0-9]{2,}")

AD_RE = re.compile(r"(advertisement|sponsored|promoted|promo\b|広告|スポンサー|推广|廣告|赞助|贊助|プロモーション|提供[：:])", re.I)
COOKIE_RE = re.compile(r"(cookie|consent|プライバシー|個人情報|隐私|隱私|同意する|同意|accept all|manage (consent|cookies)|そのまま同意|同意して|允许所有|接受所有|同意並|我同意)", re.I)
NAV_RE = re.compile(r"(^(menu|メニュー|菜单|選單|导航|導航|ホーム|home|search|検索|搜尋|搜索|ログイン|登录|登入|sign in|log in|share|シェア|共有|subscribe|登録|订阅|訂閱)$|skip to (main )?content|メインコンテンツへ)", re.I)
COMMENT_RE = re.compile(r"(comments?|コメント|评论|評論|reply|返信|回复|回覆|replies|discussion|スレッド)", re.I)
CHROME_EXTRA_RE = re.compile(r"(wikipedia|wikimedia|wikibooks|wikinews|wikidata|menu|navigation|jump to|検索|ログイン|アカウントを作成|donate|寄付|ツール|工具|sidebar|personal tools|namespaces|views|read|edit|history|トーク|履歴|閲覧|編集|ソースを表示)", re.I)
TS_RE = re.compile(r"(·\s*\d+\s*[分秒hm]|\d+\s*(分|時間|時間前|m|h|小时|小時|分鐘|分钟)前?|\b\d{1,2}:\d{2}\b)", re.I)
ENGAGE_RE = re.compile(r"(返信|リポスト|いいね|表示|reply|repost|like|views|回复|转发|赞|查看|回覆|轉發|喜歡)", re.I)


def norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").lower()


def strip_cjk_spaces(s: str) -> str:
    """Remove spaces between CJK characters (tesseract often inserts them)."""
    return re.sub(f"(?<=[{CJK}])\\s+(?=[{CJK}])", "", s or "")


def tokens(s: str) -> set[str]:
    t = norm(s)
    out = set(WORD.findall(t))
    for run in CJK_RUN.findall(t):
        if len(run) == 1:
            out.add(run)
        else:
            out.update(run[i:i + 2] for i in range(len(run) - 1))
    return out


def f1(a: set, b: set) -> tuple[float, float, float]:
    if not a and not b:
        return 1.0, 1.0, 1.0
    tp = len(a & b)
    p = tp / max(1, len(a))
    r = tp / max(1, len(b))
    return p, r, (2 * p * r / max(1e-9, p + r))


def containment(part: set, whole: set) -> float:
    """fraction of `part` (e.g., authored label tokens) found in `whole` (e.g., OCR text tokens)."""
    if not part:
        return 0.0
    return len(part & whole) / len(part)


def overlap_ratio(label: str, ocr_text: str) -> float:
    return containment(tokens(label), tokens(ocr_text))


def load_ocr(id_: str):
    p = OCR_DIR / f"{id_}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def ocr_text(rec) -> str:
    if not rec or rec.get("error"):
        return ""
    return rec.get("text") or ""


def ocr_lines(rec, min_conf: float = 30.0):
    if not rec or rec.get("error"):
        return []
    out = []
    for l in rec.get("lines") or []:
        t = (l.get("text") or "").strip()
        if not t:
            continue
        try:
            c = float(l.get("conf") or 0.0)
        except Exception:
            c = 0.0
        if c < min_conf:
            continue
        bb = l.get("bbox") or {}
        out.append({"text": t, "conf": c, "x0": float(bb.get("x0", 0)), "y0": float(bb.get("y0", 0)),
                    "x1": float(bb.get("x1", 0)), "y1": float(bb.get("y1", 0)),
                    "h": max(1.0, float(bb.get("y1", 0)) - float(bb.get("y0", 0))),
                    "w": max(1.0, float(bb.get("x1", 0)) - float(bb.get("x0", 0)))})
    out.sort(key=lambda l: (l["y0"], l["x0"]))
    return out


def img_dims(rec):
    sz = (rec or {}).get("image_size") or {}
    return float(sz.get("width") or sz.get("w") or 824.0), float(sz.get("height") or sz.get("h") or 1830.0)


def is_chrome_line(t: str, y0: float, y1: float, H: float, h: float, med_h: float) -> str:
    """Return reason if line looks like page chrome/nav/ad/cookie, else ''."""
    tt = strip_cjk_spaces(norm(t)).strip()
    if not tt:
        return "empty"
    if COOKIE_RE.search(tt):
        return "cookie"
    if AD_RE.search(tt):
        return "ad"
    if y1 < 0.045 * H or y0 > 0.965 * H:
        return "status_or_browser_bar"
    short = len(tt) <= 14 if CJK_RUN.search(tt) else len(tt.split()) <= 2
    if NAV_RE.search(tt.strip(" |・-")) and (short or y0 < 0.25 * H or y1 > 0.75 * H):
        return "nav"
    if short and (y0 < 0.10 * H or y1 > 0.88 * H):
        return "edge_short"
    if CHROME_EXTRA_RE.search(tt) and short:
        return "ui_label"
    return ""


def extract_body_lines(lines, H):
    """Method C: OCR + layout heuristics. Returns (kept_lines, drop_reasons Counter)."""
    if not lines:
        return [], Counter()
    hs = sorted(l["h"] for l in lines)
    med_h = hs[len(hs) // 2] if hs else 1.0
    kept, reasons = [], Counter()
    seen = []
    for l in lines:
        t = l["text"].strip()
        if l["conf"] < 35 or len(strip_cjk_spaces(t)) < 2:
            reasons["low_conf_or_len"] += 1
            continue
        reason = is_chrome_line(t, l["y0"], l["y1"], H, l["h"], med_h)
        if reason:
            reasons[reason] += 1
            continue
        tk = tokens(t)
        if any(len(tk & s) / max(1, len(tk)) >= 0.8 for s in seen):
            reasons["duplicate"] += 1
            continue
        seen.append(tk)
        kept.append(l)
    return kept, reasons


def pick_heading_C(kept_lines, H, W):
    """Headline heuristic C: large relative font near top, not too long, high confidence."""
    if not kept_lines:
        return None
    hs = sorted(l["h"] for l in kept_lines)
    med = hs[len(hs) // 2]
    best, best_score = None, -1.0
    for l in kept_lines:
        t = strip_cjk_spaces(l["text"]).strip()
        n = len(t)
        if n < 4 or n > 120:
            continue
        rel_h = l["h"] / max(1.0, med)
        if rel_h < 1.15:
            continue
        top = max(0.0, 1.0 - l["y0"] / (0.6 * H))
        score = rel_h * (l["conf"] / 100.0) * (0.6 + 0.4 * top)
        if score > best_score:
            best, best_score = l, score
    return best


def pick_heading_B(first_lines):
    """Headline heuristic B: first reasonably long line near top."""
    for l in first_lines[:8]:
        t = strip_cjk_spaces(l["text"]).strip()
        if len(t) >= 6:
            return l
    return first_lines[0] if first_lines else None


def simhash64(text: str, bits: int = 64) -> int:
    tk = tokens(text) or {""}
    v = [0] * bits
    for t in tk:
        h = int(hashlib.blake2b(t.encode("utf-8"), digest_size=8).hexdigest(), 16)
        for i in range(bits):
            v[i] += 1 if (h >> i) & 1 else -1
    out = 0
    for i in range(bits):
        if v[i] > 0:
            out |= 1 << i
    return out


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def minhash_sig(text: str, k: int = 32) -> tuple[int, ...]:
    sh = [int(hashlib.blake2b(t.encode("utf-8"), digest_size=8, person=f"mh{i:02d}".encode()[:8]).hexdigest(), 16)
          for i in range(k)]
    tk = tokens(text) or {""}
    return tuple(min(h(v) for v in [int(hashlib.blake2b(t.encode("utf-8"), digest_size=8).hexdigest(), 16) for t in tk]) for h in sh)


def jaccard(a: set, b: set) -> float:
    return len(a & b) / max(1, len(a | b))


class BM25:
    """Simple BM25 over token sets (Okapi, k1=1.5, b=0.75)."""

    def __init__(self, docs_tokens: list[set[str] | list[str]], k1=1.5, b=0.75):
        self.docs = [list(d) for d in docs_tokens]
        self.N = len(self.docs)
        self.avgdl = sum(len(d) for d in self.docs) / max(1, self.N)
        self.df = Counter()
        self.tf = []
        for d in self.docs:
            c = Counter(d)
            self.tf.append(c)
            for t in c:
                self.df[t] += 1
        self.k1, self.b = k1, b

    def idf(self, t):
        df = self.df.get(t, 0)
        return math.log(1 + (self.N - df + 0.5) / (df + 0.5))

    def score(self, q_tokens, i):
        c = self.tf[i]
        dl = len(self.docs[i])
        s = 0.0
        for t in q_tokens:
            f = c.get(t, 0)
            if f == 0:
                continue
            s += self.idf(t) * (f * (self.k1 + 1)) / (f + self.k1 * (1 - self.b + self.b * dl / max(1e-9, self.avgdl)))
        return s

    def rank(self, q_tokens):
        sc = [(self.score(q_tokens, i), i) for i in range(self.N)]
        return sorted(sc, reverse=True)


_DENSE = None
_DENSE_TOK = None
_DENSE_NAME = None


def dense_available():
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        return True
    except Exception:
        return False


def embed_texts(texts: list[str], model_name: str = "intfloat/multilingual-e5-small"):
    """Lazy multilingual dense encoder (transformers, mean pooling, CPU). e5 requires 'query: '/'passage: ' prefixes."""
    global _DENSE, _DENSE_TOK, _DENSE_NAME
    import torch
    from transformers import AutoTokenizer, AutoModel
    if _DENSE is None or _DENSE_NAME != model_name:
        _DENSE_TOK = AutoTokenizer.from_pretrained(model_name)
        _DENSE = AutoModel.from_pretrained(model_name).eval()
        _DENSE_NAME = model_name
    embs = []
    for i in range(0, len(texts), 16):
        batch = texts[i:i + 16]
        enc = _DENSE_TOK(batch, return_tensors="pt", padding=True, truncation=True, max_length=384)
        with torch.no_grad():
            out = _DENSE(**enc).last_hidden_state
        mask = enc["attention_mask"].unsqueeze(-1).float()
        e = (out * mask).sum(1) / mask.sum(1).clamp(min=1e-6)
        e = torch.nn.functional.normalize(e, dim=-1)
        embs.append(e.numpy())
    import numpy as np
    return np.concatenate(embs, 0)


def save_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
