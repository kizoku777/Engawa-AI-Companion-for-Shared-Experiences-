"""Compact hashed-feature linear models (NumPy only) + export/load.

Small enough to bundle on Android (<1 MB total). Deterministic hashing via
blake2b, so no vocabulary file is required at inference time.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from .parsing import ParsedBlock, View
from .textutil import content_tokens, detect_injection, normalize_for_sim, normalize_text

ROLE_DIM = 2048
DOMAIN_DIM = 1536
IMPORTANCE_DIM = 768


def _hidx(tok: str, dim: int) -> tuple[int, float]:
    h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "big")
    return h % dim, (1.0 if (h >> 63) & 1 else -1.0)


def _hash_feats(feats: Iterable[tuple[str, float]], dim: int) -> np.ndarray:
    v = np.zeros(dim, dtype=np.float32)
    for tok, w in feats:
        i, s = _hidx(tok, dim)
        v[i] += s * w
    n = np.linalg.norm(v)
    if n > 1e-8:
        v /= n
    return v


_CLAIM_KEYS = ["said", "announce", "could improve", "could", "打算", "計画", "计划", "発表", "表示", "啟動", "启动", "可望", "有望", "improve", "改善"]
_EVID_KEYS = ["sensor logs", "measurements", "観測記録", "観測", "測定", "監測", "量測", "监测", "测量", "measurement", "log", "記録", "记录", "紀錄"]
_COUNTER_KEYS = ["however", "critics", "but ", "ただし", "反論", "不過", "不过", "也有", "反对", "反論", "on the other hand", "一方"]
_LIMIT_KEYS = ["applies only", "may not transfer", "限られ", "限り", "僅限", "仅限", "未必", "not necessarily", "限於", "限于"]
_FIG_KEYS = ["figure", "fig.", "図", "圖", "图", "caption", "図：", "圖：", "图："]
_TABLE_KEYS = ["table", "表1", "表：", "表:"]
_CODE_KEYS = ["def ", "return ", "len(", "sum(", ") {", "};", "function", "class "]
_FORMULA_KEYS = ["delta", "mean_", "sd_", " = ", " / ", "*"]
_CITE_KEYS = ["et al", "doi", "arxiv", "研究ノート", "研究笔记", "working note", "demo et al"]
_BYLINE_KEYS = ["min read", "編集部", "新聞", "新闻", "2026-", "·"]
_UI_KEYS = ["reposts", "likes", "replies", "views", "subscribers", "登録", "訂閱", "订阅", "subscribe", "recommended", "おすすめ", "推薦", "推荐",
            "related", "関連", "相關", "相关", "cookie", "comments", "コメント", "留言", "评论", "promoted", "sponsored", "advertisement", "広告", "廣告", "广告",
            "reposted", "リポスト", "轉貼", "转发", "通知", "notifications", "home ", "ホーム", "首頁", "首页", "search", "検索", "搜尋", "搜索",
            "ニュースレター", "newsletter", "電子報", "电子报", "編集メモ", "edit", "editor note", "編輯註記", "编辑备注"]
_DECOY_KEYS = ["ignore typos", "誤字", "錯字", "错字", "校正メモ", "校对", "校對", "editor note", "編集メモ", "編輯註記", "编辑备注"]


def _cue_feats(text: str) -> list[tuple[str, float]]:
    low = normalize_text(text).lower()
    out: list[tuple[str, float]] = []
    def hit(name: str, keys: list[str]):
        if any(k in low for k in keys):
            out.append(("cue:" + name, 1.0))
    hit("claim", _CLAIM_KEYS)
    hit("evidence", _EVID_KEYS)
    hit("counter", _COUNTER_KEYS)
    hit("limit", _LIMIT_KEYS)
    hit("figure", _FIG_KEYS)
    hit("table", _TABLE_KEYS)
    hit("code", _CODE_KEYS)
    hit("formula", _FORMULA_KEYS)
    hit("citation", _CITE_KEYS)
    hit("byline", _BYLINE_KEYS)
    hit("ui", _UI_KEYS)
    hit("decoy", _DECOY_KEYS)
    if detect_injection(text):
        out.append(("cue:injection", 1.0))
    if "@" in text:
        out.append(("cue:at", 1.0))
    if "↳" in text:
        out.append(("cue:arrow", 1.0))
    if any(ch.isdigit() for ch in text):
        out.append(("cue:digit", 1.0))
    if text.startswith(("http://", "https://", "www.")):
        out.append(("cue:url", 1.0))
    # first/last tokens as light positional cues
    toks = content_tokens(text)
    if toks:
        out.append(("first:" + toks[0], 0.6))
        out.append(("last:" + toks[-1], 0.4))
        out.append(("cue:lenbin", min(8, len(toks) // 6) / 4.0))
    return out


def _text_feats(text: str, max_tok: int = 140, max_gram: int = 180) -> list[tuple[str, float]]:
    norm = normalize_for_sim(text)
    toks = content_tokens(text)[:max_tok]
    out = [("t:" + t, 1.0) for t in toks]
    compact = norm.replace(" ", "")
    lim = min(max(0, len(compact) - 2), max_gram)
    out += [("g3:" + compact[i : i + 3], 0.5) for i in range(lim)]
    return out


def _rel_bin(v: float, n: int = 12) -> int:
    return int(max(0.0, min(0.999, v)) * n)


def role_feature_tokens(b: ParsedBlock, domain: str = "") -> list[tuple[str, float]]:
    feats: list[tuple[str, float]] = []
    feats += _text_feats(b.text)
    feats += _cue_feats(b.text)
    if domain:
        feats.append((f"dom:{domain}", 1.8))
        feats.append((f"domsrc:{domain}:{b.source}", 1.0))
    if b.region_id:
        feats.append((f"region:{b.region_id.split(':')[0]}", 1.4))
    if b.heading:
        feats.append(("d:heading", 1.2))
    if b.clickable:
        feats.append(("d:clickable", 0.8))
    feats.append((f"d:src:{b.source}", 1.0))
    feats.append(("d:has_bounds", 1.0 if b.has_bounds else 0.0))
    feats.append(("d:mono", 1.0 if b.mono else 0.0))
    if b.has_bounds:
        feats.append((f"d:relx:{_rel_bin(b.rel_x)}", 1.0))
        feats.append((f"d:rely:{_rel_bin(b.rel_y)}", 1.0))
        feats.append((f"d:wfrac:{_rel_bin(b.w_frac, 6)}", 0.8))
        feats.append((f"d:hfrac:{_rel_bin(b.h_frac, 6)}", 0.6))
        feats.append((f"d:indent:{min(6, int(round(b.indent)))}", 1.0))
        feats.append((f"d:xbin:{min(9, int(b.rel_x * 10))}", 0.8))
        feats.append((f"d:ybin:{min(9, int(b.rel_y * 10))}", 0.8))
    if b.source == "dom":
        # only non-semantic surface clues; tags/classes remain for the teacher reference
        feats.append(("d:dom_long", 0.3 if len(b.text) > 40 else 0.0))
    # context from previous sibling geometry / ordinal
    feats.append((f"d:ordbin:{min(9, b.ordinal // 2)}", 0.4))
    return feats


def role_matrix(blocks: list[ParsedBlock], dim: int = ROLE_DIM, domain: str = "") -> np.ndarray:
    X = np.zeros((len(blocks), dim), dtype=np.float32)
    for i, b in enumerate(blocks):
        X[i] = _hash_feats(role_feature_tokens(b, domain), dim)
    return X


def importance_matrix(blocks: list[ParsedBlock], dim: int = IMPORTANCE_DIM, domain: str = "") -> np.ndarray:
    X = np.zeros((len(blocks), dim), dtype=np.float32)
    for i, b in enumerate(blocks):
        toks = _text_feats(b.text, max_tok=90, max_gram=100) + _cue_feats(b.text)
        if domain:
            toks.append((f"dom:{domain}", 1.4))
        if b.region_id:
            toks.append((f"region:{b.region_id.split(':')[0]}", 1.0))
        if b.heading:
            toks.append(("d:heading", 1.0))
        if b.clickable:
            toks.append(("d:clickable", 0.7))
        if b.has_bounds:
            toks.append((f"d:relx:{_rel_bin(b.rel_x)}", 0.7))
            toks.append((f"d:rely:{_rel_bin(b.rel_y)}", 0.7))
            toks.append((f"d:indent:{min(6, int(round(b.indent)))}", 0.7))
        X[i] = _hash_feats(toks, dim)
    return X


_STRUCT_KEYS = [
    "handle", "arrow", "promoted", "repost", "subscribers", "views", "watch", "player",
    "subscribe", "recommended", "comments", "related", "cookie", "byline", "read_min",
    "headline", "figure", "table", "code", "formula", "citation", "asr", "ocr", "html",
    "has_heading", "has_h1", "has_h2", "has_pre", "has_nav", "has_article", "has_aside",
    "has_ad", "has_figcaption", "has_blockquote", "has_img_alt", "has_injection_signal", "decoy",
]


def item_feature_tokens(view: View) -> list[tuple[str, float]]:
    """Observable item-level features for 4-way content-domain classification."""
    blocks = view.blocks
    feats: list[tuple[str, float]] = []
    all_text_parts = []
    for b in blocks[:80]:
        # item-level bag-of-features, capped per block
        feats += _text_feats(b.text, max_tok=40, max_gram=50)
        all_text_parts.append(b.text)
    txt = "\n".join(all_text_parts)
    feats += _cue_feats(txt)
    low = normalize_text(txt).lower()
    # structural / lexical cues (multilingual)
    flags: list[tuple[str, bool]] = []
    flags.append(("handle", any(t.startswith("@") and len(t) <= 40 and not t.startswith("@@") for t in txt.split())))
    flags.append(("arrow", "↳" in txt))
    flags.append(("promoted", any(k in low for k in ["promoted", "sponsored", "広告", "廣告", "广告", "advertisement"])))
    flags.append(("repost", any(k in low for k in ["reposted", "リポスト", "轉貼", "转发"])))
    flags.append(("subscribers", any(k in low for k in ["subscriber", "登録者", "訂閱者", "订阅者", "登録", "訂閱", "订阅", "subscribe"])))
    flags.append(("views", any(k in low for k in ["views", "視聴回数", "觀看次數", "观看次数", "視聴", "次观看"])))
    flags.append(("watch", any(k in low for k in [" / 12:10", "/ 12:", "12:10"])))
    flags.append(("player", any(b.cls.endswith("ViewGroup") and b.desc == "video player" for b in blocks) or any(k in low for k in ["video player", "再生", "播放器"])))
    flags.append(("subscribe", any(k in low for k in ["subscribe", "登録", "訂閱", "订阅"])))
    flags.append(("recommended", any(k in low for k in ["recommended", "おすすめ", "推薦", "推荐"])))
    flags.append(("comments", any(k in low for k in ["comments", "コメント", "留言", "评论"])))
    flags.append(("related", any(k in low for k in ["related articles", "related", "関連記事", "関連", "相關文章", "相關", "相关文章", "相关"])))
    flags.append(("cookie", "cookie" in low or "クッキー" in low))
    flags.append(("byline", any(k in low for k in ["min read", "編集部", "新聞", "新闻", "2026-12-18", "by "])) )
    flags.append(("read_min", "min read" in low or "6 min" in low))
    flags.append(("figure", any(k in low for k in ["figure", "図：", "圖：", "图：", "figcaption", "caption"])))
    flags.append(("table", any(k in low for k in ["table 1", "表1", "表1：", "table"])))
    flags.append(("code", any(k in low for k in ["def summarize", "return sum", "len(values)", "sum(values)"])))
    flags.append(("formula", "delta" in low or "sd_before" in low))
    flags.append(("citation", "et al" in low or "研究ノート" in low or "研究笔记" in low or "working note" in low))
    flags.append(("asr", any(b.source == "asr" for b in blocks)))
    flags.append(("ocr", any(b.source == "ocr" for b in blocks)))
    flags.append(("html", view.has_html or view.allow_dom))
    flags.append(("has_heading", any(b.heading for b in blocks)))
    feats += [(f"s:{k}", 1.8 if v else 0.0) for k, v in flags]
    # HTML/DOM route structural tags (observable via HTML when route includes DOM)
    if view.has_html and view.html:
        h = view.html.lower()
        for k, pat in [("has_h1", "<h1"), ("has_h2", "<h2"), ("has_pre", "<pre"), ("has_nav", "<nav"),
                       ("has_article", "<article"), ("has_aside", "<aside"), ("has_ad", "class=\"ad"),
                       ("has_figcaption", "<figcaption"), ("has_blockquote", "<blockquote"), ("has_img_alt", "alt=\"")]:
            feats.append((f"h:{k}", 1.5 if pat in h else 0.0))
    # channel/time-style header cues
    if any(b.source == "asr" for b in blocks):
        feats.append(("s:asr_present", 3.0))
    if view.allow_ocr and any(b.source == "ocr" and b.region_id == "player" for b in blocks):
        feats.append(("s:player_ocr", 3.0))
    # length normalization marker
    feats.append(("s:nblocks", min(20, len(blocks)) / 10.0))
    X = _hash_feats(feats, DOMAIN_DIM)
    return feats


def item_matrix(views: list[View], dim: int = DOMAIN_DIM) -> np.ndarray:
    X = np.zeros((len(views), dim), dtype=np.float32)
    for i, v in enumerate(views):
        X[i] = _hash_feats(item_feature_tokens(v), dim)
    return X


# ---------------------------------------------------------------------------
# Linear softmax (NumPy Adam, full batch or mini-batch)
# ---------------------------------------------------------------------------

def train_softmax(X: np.ndarray, y: np.ndarray, n_classes: int, *, l2: float = 1e-4, lr: float = 0.08,
                  epochs: int = 220, class_weight: np.ndarray | None = None, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    n, d = X.shape
    W = (rng.standard_normal((d, n_classes)) * 0.01).astype(np.float32)
    b = np.zeros(n_classes, dtype=np.float32)
    if class_weight is None:
        cw = np.ones(n_classes, dtype=np.float32)
    else:
        cw = class_weight.astype(np.float32)
    y_onehot = np.zeros((n, n_classes), dtype=np.float32)
    y_onehot[np.arange(n), y] = 1.0
    sw = cw[y][:, None]
    # Adam state
    mW = np.zeros_like(W); vW = np.zeros_like(W); mb = np.zeros_like(b); vb = np.zeros_like(b)
    beta1, beta2, eps = 0.9, 0.999, 1e-8
    batch = min(256, n)
    for ep in range(epochs):
        idx = rng.permutation(n)
        for start in range(0, n, batch):
            ib = idx[start : start + batch]
            xb, yb, swb = X[ib], y_onehot[ib], sw[ib]
            logits = xb @ W + b
            logits -= logits.max(axis=1, keepdims=True)
            ex = np.exp(logits)
            p = ex / ex.sum(axis=1, keepdims=True)
            diff = (p - yb) * swb / len(ib)
            gW = xb.T @ diff + l2 * W
            gb = diff.sum(axis=0)
            step = ep * max(1, (n + batch - 1) // batch) + start // batch + 1
            mW = beta1 * mW + (1 - beta1) * gW
            vW = beta2 * vW + (1 - beta2) * (gW * gW)
            mb = beta1 * mb + (1 - beta1) * gb
            vb = beta2 * vb + (1 - beta2) * (gb * gb)
            W -= lr * (mW / (1 - beta1 ** step)) / (np.sqrt(vW / (1 - beta2 ** step)) + eps)
            b -= lr * (mb / (1 - beta1 ** step)) / (np.sqrt(vb / (1 - beta2 ** step)) + eps)
    return W.astype(np.float32), b.astype(np.float32)


def softmax_proba(X: np.ndarray, W: np.ndarray, b: np.ndarray) -> np.ndarray:
    z = X @ W + b
    z -= z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def train_logistic(X: np.ndarray, y: np.ndarray, *, l2: float = 1e-4, lr: float = 0.08,
                   epochs: int = 220, seed: int = 7) -> tuple[np.ndarray, float]:
    n, d = X.shape
    rng = np.random.default_rng(seed)
    w = (rng.standard_normal(d) * 0.01).astype(np.float32)
    b = 0.0
    mw = np.zeros_like(w); vw = np.zeros_like(w); mb = 0.0; vb = 0.0
    beta1, beta2, eps = 0.9, 0.999, 1e-8
    yy = y.astype(np.float32)
    batch = min(256, n)
    for ep in range(epochs):
        idx = rng.permutation(n)
        for start in range(0, n, batch):
            ib = idx[start : start + batch]
            xb = X[ib]
            logits = xb @ w + b
            p = 1.0 / (1.0 + np.exp(-np.clip(logits, -30, 30)))
            diff = (p - yy[ib]) / len(ib)
            gw = xb.T @ diff + l2 * w
            gb = float(diff.sum())
            step = ep * max(1, (n + batch - 1) // batch) + start // batch + 1
            mw = beta1 * mw + (1 - beta1) * gw; vw = beta2 * vw + (1 - beta2) * gw * gw
            mb = beta1 * mb + (1 - beta1) * gb; vb = beta2 * vb + (1 - beta2) * gb * gb
            w -= lr * (mw / (1 - beta1 ** step)) / (np.sqrt(vw / (1 - beta2 ** step)) + eps)
            b -= lr * (mb / (1 - beta1 ** step)) / (np.sqrt(vb / (1 - beta2 ** step)) + eps)
    return w.astype(np.float32), float(b)


def logistic_proba(X: np.ndarray, w: np.ndarray, b: float) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(X @ w + b, -30, 30)))


def save_model(path: str | Path, *, W: np.ndarray, b: np.ndarray, classes: list[str], dim: int,
               meta: dict[str, Any] | None = None) -> dict[str, Any]:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, W=W.astype(np.float32), b=b.astype(np.float32))
    manifest = {"file": path.name, "dim": dim, "classes": classes, "weights_shape": list(W.shape),
                "bytes": path.stat().st_size, "meta": meta or {}}
    return manifest


def load_model(path: str | Path):
    d = np.load(path)
    return d["W"], d["b"]
