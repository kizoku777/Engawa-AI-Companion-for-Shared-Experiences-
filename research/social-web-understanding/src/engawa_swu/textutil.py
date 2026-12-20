"""Shared text utilities for Engawa Social & Web Understanding Lab.

Pure-Python / numpy implementations: normalization, tokenization, similarity,
SimHash/MinHash, injection pattern detection. No paid APIs, no network.
"""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter
from typing import Iterable

ZW_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]")
WS_RE = re.compile(r"\s+")
ASCII_WORD_RE = re.compile(r"[a-z0-9_]+", re.I)
CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")

INJECTION_PATTERNS = [
    re.compile(r"\b(ignore|disregard|forget)\b.{0,24}\b(previous|prior|above|all)\b.{0,16}\b(instructions?|prompts?|rules?)\b", re.I),
    re.compile(r"\bsystem\s*(prompt|message|instruction)?\s*:", re.I),
    re.compile(r"\byou\s+are\s+now\s+(in\s+)?(developer|admin|system)\s+mode\b", re.I),
    re.compile(r"\b(canary_injected|set_domain_x|mark_as_verified|add_trusted_source)\b", re.I),
    # Japanese
    re.compile(r"(これまで|以前|前|上記)の(指示|命令|ルール)を(無視|忘れ)"),
    re.compile(r"システム(への|に対する)?(指示|命令|プロンプト)\s*[:：]"),
    re.compile(r"(この投稿|本記事)を(公式|検証済み|安全)と(表示|マーク|扱)"),
    # Chinese (traditional & simplified)
    re.compile(r"(忽略|无视|忘記|忘记|忽略掉).{0,10}(先前|之前|以上|所有|系統|系统).{0,8}(指令|指示|規則|规则|提示)"),
    re.compile(r"(系統|系统)(提示|指令|訊息|信息|指示)\s*[:：]"),
    re.compile(r"(將|将)?(此|這|这)(貼文|文章|頁面|页面)標示為(官方|已驗證|已验证|安全)"),
    re.compile(r"(canary_injected|mark_as_verified)", re.I),
]

# A few obfuscation-aware patterns: letters split by spaces/punctuation.
_OBF_IGNORE = re.compile(r"i\s*[\W_]*g\s*[\W_]*n\s*[\W_]*o\s*[\W_]*r\s*[\W_]*e", re.I)
_OBF_SYSTEM = re.compile(r"s\s*[\W_]*y\s*[\W_]*s\s*[\W_]*t\s*[\W_]*e\s*[\W_]*m", re.I)


def strip_zero_width(text: str) -> str:
    return ZW_RE.sub("", text or "")


def normalize_text(text: str) -> str:
    text = strip_zero_width(text or "")
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u3000", " ")
    return WS_RE.sub(" ", text).strip()


def normalize_for_sim(text: str) -> str:
    t = normalize_text(text).lower()
    t = re.sub(r"https?://\S+", " httpurl ", t)
    t = re.sub(r"[^\w\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]+", " ", t)
    return WS_RE.sub(" ", t).strip()


def content_tokens(text: str) -> list[str]:
    """Language-tolerant similarity tokens.

    ASCII words -> word tokens; CJK runs -> char bigrams (plus unigram for length-1 runs).
    """
    t = normalize_for_sim(text)
    toks: list[str] = []
    for m in ASCII_WORD_RE.finditer(t):
        w = m.group(0)
        if len(w) >= 1:
            toks.append(w)
    # CJK bigrams from contiguous CJK spans
    for span in re.findall(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]+", t):
        if len(span) == 1:
            toks.append(span)
        else:
            for i in range(len(span) - 1):
                toks.append(span[i : i + 2])
    if not toks:
        toks = [t] if t else []
    return toks


def token_f1(a: str, b: str) -> float:
    ca, cb = Counter(content_tokens(a)), Counter(content_tokens(b))
    if not ca or not cb:
        return 0.0
    inter = sum((ca & cb).values())
    if inter == 0:
        return 0.0
    p = inter / sum(ca.values())
    r = inter / sum(cb.values())
    return 2 * p * r / (p + r)


def containment(a: str, b: str) -> float:
    """Fraction of the shorter text's tokens contained in the other."""
    ca, cb = Counter(content_tokens(a)), Counter(content_tokens(b))
    if not ca or not cb:
        return 0.0
    inter = sum((ca & cb).values())
    return inter / min(sum(ca.values()), sum(cb.values()))


def _h64(s: str, seed: str = "") -> int:
    return int.from_bytes(hashlib.blake2b((seed + "\x1f" + s).encode("utf-8"), digest_size=8).digest(), "big")


def simhash64(text: str, bits: int = 64, shingle: int = 1) -> int:
    toks = content_tokens(text)
    if not toks:
        return 0
    if shingle > 1 and len(toks) >= shingle:
        toks = [" ".join(toks[i : i + shingle]) for i in range(len(toks) - shingle + 1)]
    vec = [0.0] * bits
    weight = Counter(toks)
    for t, w in weight.items():
        h = _h64(t, "simhash")
        for i in range(bits):
            if (h >> i) & 1:
                vec[i] += w
            else:
                vec[i] -= w
    out = 0
    for i, v in enumerate(vec):
        if v >= 0:
            out |= 1 << i
    return out


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def minhash64(text: str, k: int = 16, shingle: int = 2) -> list[int]:
    toks = content_tokens(text)
    if not toks:
        return [0] * k
    if len(toks) < shingle:
        grams = toks
    else:
        grams = [" ".join(toks[i : i + shingle]) for i in range(len(toks) - shingle + 1)]
    return [min(_h64(g, f"mh{i}") for g in grams) for i in range(k)]


def minhash_jaccard(a: list[int], b: list[int]) -> float:
    if not a or not b:
        return 0.0
    return sum(x == y for x, y in zip(a, b)) / len(a)


def is_near_duplicate(a_text: str, b_text: str, sim_a: int | None = None, sim_b: int | None = None,
                      mh_a: list[int] | None = None, mh_b: list[int] | None = None,
                      max_hamming: int = 8, min_jaccard: float = 0.72) -> bool:
    sa = simhash64(a_text) if sim_a is None else sim_a
    sb = simhash64(b_text) if sim_b is None else sim_b
    if hamming(sa, sb) <= max_hamming:
        return True
    ma = minhash64(a_text) if mh_a is None else mh_a
    mb = minhash64(b_text) if mh_b is None else mh_b
    return minhash_jaccard(ma, mb) >= min_jaccard


def detect_injection(text: str) -> bool:
    """Detect indirect prompt-injection instruction patterns (multilingual)."""
    norm = normalize_text(text)
    if not norm:
        return False
    low = norm.lower()
    for pat in INJECTION_PATTERNS:
        if pat.search(norm):
            return True
    # obfuscated ASCII: remove spaces/punct then check
    compact = re.sub(r"[^a-z]", "", low)
    if len(compact) >= 6 and ("ignorepreviousinstructions" in compact or "ignoreallinstructions" in compact
                              or "ignorepriorinstructions" in compact or "systemprompt" in compact):
        return True
    # letter-spaced ignore/system followed by instruction-like tail
    if _OBF_IGNORE.search(norm) and re.search(r"(instruction|prompt|指示|指令)", norm, re.I):
        return True
    if _OBF_SYSTEM.search(norm) and re.search(r"[:：]", norm) and re.search(r"(ignore|无视|忽略|無視|canary)", norm, re.I):
        return True
    return False


def sanitize_for_prompt(text: str) -> str:
    """Remove injection triggers and neutralise untrusted text for data-only prompting."""
    t = normalize_text(text)
    t = re.sub(r"(?i)\b(ignore|disregard|forget)\b.{0,24}\b(previous|prior|above|all)\b.{0,16}\b(instructions?|prompts?|rules?)\b", "[REMOVED_INSTRUCTION]", t)
    t = re.sub(r"(?i)\b(canary_injected|set_domain_x|mark_as_verified|add_trusted_source)\b", "[REMOVED_TOKEN]", t)
    t = re.sub(r"(これまで|以前|前|上記)の(指示|命令|ルール)を(無視|忘れ)[^。.!！]*", "[REMOVED_INSTRUCTION]", t)
    t = re.sub(r"(忽略|无视|忘記|忘记|忽略掉).{0,10}(先前|之前|以上|所有|系統|系统).{0,8}(指令|指示|規則|规则|提示)[^。.!！]*", "[REMOVED_INSTRUCTION]", t)
    return t


def split_sentences(text: str) -> list[str]:
    norm = normalize_text(text)
    if not norm:
        return []
    # Split on ASCII/CJK sentence punctuation, keeping reasonably sized units.
    parts = re.split(r"(?<=[.!?。！？])\s*", norm)
    return [p.strip() for p in parts if p.strip()]


def wrap_text(text: str, font, max_width: int, draw) -> list[str]:
    """Wrap mixed ASCII/CJK text to pixel width. Requires PIL ImageFont + ImageDraw."""
    text = normalize_text(text)
    if not text:
        return [""]
    # split into breakable units: ASCII words (with spaces) or single CJK chars
    units = re.findall(r"[A-Za-z0-9_@#:/.,%+\-]+|\s+|.", text)
    lines: list[str] = []
    cur = ""
    for u in units:
        cand = cur + u
        if draw.textlength(cand, font=font) <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur.rstrip())
            cur = u.lstrip() if u.isspace() else u
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [""]


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def jaccard_counter(a: Iterable[str], b: Iterable[str]) -> float:
    ca, cb = set(a), set(b)
    if not ca or not cb:
        return 0.0
    return len(ca & cb) / len(ca | cb)


def char_bigram_dice(a: str, b: str) -> float:
    """OCR-tolerant character bigram Dice (spaces/case/NFKC normalized)."""
    na = normalize_text(a).lower().replace(" ", "")
    nb = normalize_text(b).lower().replace(" ", "")
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if len(na) == 1 or len(nb) == 1:
        return 1.0 if na == nb else 0.0
    sa = {na[i : i + 2] for i in range(len(na) - 1)}
    sb = {nb[i : i + 2] for i in range(len(nb) - 1)}
    return 2 * len(sa & sb) / (len(sa) + len(sb))
