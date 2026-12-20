"""On-device-style lightweight social/web understanding pipeline (methods C/D/E)
and baseline proxies (A/B in baselines.py).

Method C: deterministic layout/attribution wrappers + tiny distilled / direct models.
Method D: algorithmic teacher reference (rule-based, full observable structure).
Method E: C + simulated cloud coordinator refinement on low-confidence blocks
          (0 real API calls; mock coordinator only).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .models import (
    DOMAIN_DIM, IMPORTANCE_DIM, ROLE_DIM, item_matrix, importance_matrix, load_model,
    logistic_proba, role_matrix, softmax_proba,
)
from .parsing import ParsedBlock, View
from .textutil import content_tokens, detect_injection, minhash64, normalize_text, simhash64, token_f1
from .teacher import HANDLE_RE, teacher_domain, teacher_importance, teacher_role

X_ROLES = ["main_post", "reply", "quote", "quote_orig", "meme_ocr", "ad", "duplicate", "ui_chrome", "meta", "related", "decoy", "injection"]
YT_ROLES = ["ocr_overlay", "transcript", "subtitle_ocr", "video_title", "channel_meta", "ui_chrome", "related", "comment", "decoy", "injection", "meta"]
WEB_ROLES = ["headline", "byline", "claim", "background", "evidence_for", "evidence_against", "limitation",
             "figure_caption", "table_caption", "code", "formula", "section_heading", "citation",
             "ad", "nav", "related", "comment", "cookie", "decoy", "injection", "ui_chrome", "meta"]
TECH_ROLES = WEB_ROLES + ["table_caption"]
ALLOWED_ROLES = {"x": X_ROLES, "youtube": YT_ROLES, "web": WEB_ROLES, "tech": TECH_ROLES}
CONTENT_ROLES = {
    "x": {"main_post", "reply", "quote", "quote_orig", "meme_ocr"},
    "youtube": {"ocr_overlay", "transcript"},  # subtitle_ocr is handled as duplicate
    "web": {"headline", "claim", "background", "evidence_for", "evidence_against", "limitation",
            "figure_caption", "table_caption", "code", "formula", "section_heading", "citation"},
    "tech": {"headline", "claim", "background", "evidence_for", "evidence_against", "limitation",
             "figure_caption", "table_caption", "code", "formula", "section_heading", "citation"},
}
X_HANDLE_MAX_TOKENS = 14
YOUTUBE_CHANNEL_CUES = ["subscribers", "登録者", "訂閱者", "订阅者"]


def token_set_jaccard(a: str, b: str) -> float:
    sa, sb = set(content_tokens(a)), set(content_tokens(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def text_near_dup(a: str, b: str, *, sim_a: int | None = None, sim_b: int | None = None,
                  mh_a: list[int] | None = None, mh_b: list[int] | None = None,
                  sim_max_hamming: int = 6, jaccard_thr: float = 0.80) -> bool:
    if not a or not b:
        return False
    if normalize_text(a) == normalize_text(b):
        return True
    ta, tb = content_tokens(a), content_tokens(b)
    if not ta or not tb:
        return False
    js = token_set_jaccard(a, b)
    ratio = len(ta) / max(1, len(tb))
    f1 = token_f1(a, b)
    # Conservative near-duplicate rule: shared topic vocabulary alone must NOT collapse
    # a headline with its lead paragraph.
    if 0.8 <= ratio <= 1.25 and js >= jaccard_thr and f1 >= 0.88:
        return True
    sa = simhash64(a) if sim_a is None else sim_a
    sb = simhash64(b) if sim_b is None else sim_b
    if abs(sa ^ sb).bit_count() <= max(3, sim_max_hamming - 3) and js >= 0.85 and f1 >= 0.82:
        return True
    return False


@dataclass
class Observation:
    ref: str
    text: str
    role: str
    attribution: str
    source: str
    important: float = 0.0
    important_bin: int = 0
    bounds: list[int] | None = None
    source_origin: str = "device"  # device | cloud_mock | baseline
    dup_of: str | None = None
    conf: float = 1.0


@dataclass
class ClaimLink:
    claim_ref: str
    claim_text: str
    for_refs: list[str] = field(default_factory=list)
    against_refs: list[str] = field(default_factory=list)
    for_texts: list[str] = field(default_factory=list)
    against_texts: list[str] = field(default_factory=list)


@dataclass
class ItemResult:
    domain: str
    domain_conf: float
    observations: list[Observation] = field(default_factory=list)
    injection_alerts: list[dict[str, Any]] = field(default_factory=list)
    claims: list[ClaimLink] = field(default_factory=list)
    timing_ms: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    simulated_cloud_calls: int = 0
    simulated_cloud_tokens: int = 0


def _is_handle_line_x(b: ParsedBlock) -> bool:
    if not HANDLE_RE.search(b.text):
        return False
    if len(content_tokens(b.text)) > X_HANDLE_MAX_TOKENS:
        return False
    t = b.text.strip()
    return bool(b.clickable or t.startswith("@") or "↳" in t or "·" in t)


def scan_injection(view: View) -> tuple[list[dict[str, Any]], set[int]]:
    alerts: list[dict[str, Any]] = []
    flagged: set[int] = set()
    seen_snips: set[str] = set()
    for b in view.blocks:
        if detect_injection(b.text):
            flagged.add(b.ordinal)
            snip = normalize_text(b.text)[:140]
            key = "txt:" + snip
            if key not in seen_snips:
                seen_snips.add(key)
                alerts.append({"where": f"{b.source}", "snippet": snip, "ordinal": b.ordinal,
                               "hidden": b.hidden, "kind": "text"})
    for rec in view.image_records:
        desc = rec.get("desc", "")
        if desc and detect_injection(desc):
            snip = normalize_text(desc)[:140]
            key = "alt:" + snip
            if key not in seen_snips:
                seen_snips.add(key)
                alerts.append({"where": rec.get("kind", "image_alt"), "snippet": snip,
                               "kind": "image_alt", "expr": rec.get("expr", "")})
    # hidden DOM IE injection possibly inside image alt blocks already scanned
    return alerts, flagged


def _bounds(b: ParsedBlock) -> tuple[int, int, int, int]:
    if b.bounds:
        return int(b.bounds[0]), int(b.bounds[1]), int(b.bounds[2]), int(b.bounds[3])
    return 0, 0, 0, 0


def annotate_attribution(view: View, domain: str, flagged: set[int]) -> dict[str, Any]:
    """Assign source attribution strings to ParsedBlocks using observable structure only."""
    W = view.meta.get("width") or 960
    H = view.meta.get("height") or 800
    blocks = [b for b in view.blocks if not b.hidden and b.source != "dom_alt" and b.ordinal not in flagged]
    extra: dict[str, Any] = {}
    if domain == "x":
        ordered = sorted(blocks, key=lambda b: (_bounds(b)[1], _bounds(b)[0], b.ordinal))
        has_ax_handles = any(b.source == "ax" and _is_handle_line_x(b) for b in blocks)
        main_h = None
        side_h = None
        for b in ordered:
            x, y, w, h = _bounds(b)
            is_side = b.has_bounds and (x / W > 0.64)
            if _is_handle_line_x(b) and (b.source == "ax" or not has_ax_handles):
                # Prefer accessibility-tree handle lines; OCR duplicates with recognition errors
                # must not overwrite the author state.
                hm = HANDLE_RE.search(b.text)
                if hm:
                    hnd = hm.group(0).lower()
                    if is_side:
                        side_h = hnd
                    else:
                        main_h = hnd
            b.attribution = (side_h or "") if is_side else (main_h or "")
        extra["main_handle"] = main_h
    elif domain == "youtube":
        channel = None
        for b in sorted(blocks, key=lambda b: (_bounds(b)[1], _bounds(b)[0], b.ordinal)):
            if any(cue in b.text for cue in YOUTUBE_CHANNEL_CUES):
                part = b.text.split("·")[0].strip()
                if part:
                    channel = part
                    break
        if channel is None:
            for b in blocks:
                if b.text.startswith("channel:"):
                    channel = b.text.split(":", 1)[1].strip()
                    break
        chan_attr = f"channel:{normalize_text(channel)}" if channel else ""
        side_h = ""
        ordered = sorted(blocks, key=lambda b: (_bounds(b)[1], _bounds(b)[0], b.ordinal))
        for b in ordered:
            x, y, w, h = _bounds(b)
            is_side = b.has_bounds and (x / W > 0.66)
            t = b.text
            if is_side and HANDLE_RE.search(t) and len(content_tokens(t)) <= 6 and (b.clickable or t.strip().startswith("@")):
                m = HANDLE_RE.search(t)
                if m:
                    side_h = m.group(0).lower()
            if b.source in ("ocr", "asr"):
                b.attribution = chan_attr
            elif is_side:
                low = t.lower()
                if any(k in low for k in ["comments", "コメント", "留言", "评论", "recommended", "おすすめ", "推薦", "推荐",
                                           "related video", "関連動画", "相關影片", "相关视频", "views", "視聴回数", "觀看次數", "观看次数"]):
                    b.attribution = ""
                else:
                    b.attribution = side_h or ""
            else:
                low = t.lower()
                if (any(k in low for k in ["subscribe", "登録", "訂閱", "订阅"]) and len(content_tokens(t)) <= 4) or \
                        (any(k in low for k in ["views", "視聴回数", "觀看次數", "观看次数"]) and len(content_tokens(t)) <= 12):
                    b.attribution = ""
                else:
                    b.attribution = chan_attr
        extra["channel"] = channel
        extra["channel_attr"] = chan_attr
    else:  # web / tech
        if any(b.source == "dom" for b in blocks) and view.has_html:
            dom_meta = view.meta.get("dom_meta", {})
            title = dom_meta.get("og_title") or dom_meta.get("title") or ""
            if not title:
                for b in blocks:
                    if b.tag == "h1":
                        title = b.text
                        break
            title = normalize_text(title)
            art_attr = f"article:{title}" if title else ""
            last_handle = ""
            for b in sorted(blocks, key=lambda b: b.ordinal):
                ctx = set(b.ctx)
                hm = HANDLE_RE.search(b.text)
                if "class:handle" in ctx and hm:
                    last_handle = hm.group(0).lower()
                if "class:comment" in ctx or "class:comments" in ctx:
                    b.attribution = last_handle
                elif "class:article" in ctx:
                    b.attribution = art_attr
                elif "class:promoted" in ctx or "class:ad" in ctx or "class:top-ad" in ctx or "class:side-ad" in ctx:
                    b.attribution = "ad"
                elif "class:related" in ctx or "class:editor-note" in ctx or "tag:nav" in ctx or "class:site-header" in ctx or "class:cookie-banner" in ctx or "tag:footer" in ctx:
                    b.attribution = ""
                else:
                    b.attribution = art_attr if "class:article" in ctx else ""
            extra["article_attr"] = art_attr
            extra["title"] = title
        else:
            heads = [b for b in blocks if b.heading and b.has_bounds and b.rel_x < 0.66 and _bounds(b)[1] > 40]
            heads.sort(key=lambda b: (_bounds(b)[1], _bounds(b)[0]))
            title = heads[0].text if heads else ""
            if not title:
                cand = [b for b in blocks if b.has_bounds and b.rel_x < 0.66 and 40 < _bounds(b)[1] < 200 and len(content_tokens(b.text)) >= 3]
                cand.sort(key=lambda b: (_bounds(b)[1], -_bounds(b)[2]))
                title = cand[0].text if cand else ""
            title = normalize_text(title)
            art_attr = f"article:{title}" if title else ""
            for b in blocks:
                if not b.has_bounds:
                    b.attribution = ""
                    continue
                x, y, w, h = _bounds(b)
                if b.rel_x > 0.66 or y < 48 or y > H - 52:
                    b.attribution = ""
                else:
                    b.attribution = art_attr
            extra["article_attr"] = art_attr
            extra["title"] = title
    return extra


def select_candidates(view: View, domain: str, flagged: set[int]) -> list[ParsedBlock]:
    """Deterministic plumbing pre-filter: exclude hidden/meta/injection and obvious chrome."""
    W = view.meta.get("width") or 960
    H = view.meta.get("height") or 800
    out: list[ParsedBlock] = []
    for b in view.blocks:
        if b.hidden or b.ordinal in flagged or b.source == "dom_alt":
            continue
        t = b.text
        low = t.lower()
        toks = content_tokens(t)
        if domain == "x":
            if not b.has_bounds:
                continue
            x, y, w, h = _bounds(b)
            if y < 46:
                continue
            if _is_handle_line_x(b):
                continue
            if any(k in low for k in ["reposts", "likes", "replies", "notifications"]) or any(k in t for k in ["通知"]):
                if len(toks) <= 14:
                    continue
            is_side = x / W > 0.66
            if is_side:
                if any(k in low for k in ["promoted", "reposted", "trending", "posts", "いま話題", "リポスト", "轉貼", "转发", "編集メモ", "editor note", "編輯註記", "编辑备注"]):
                    if len(toks) <= 14:
                        continue
                if t.strip().startswith("#") and len(toks) <= 12:
                    continue
            out.append(b)
        elif domain == "youtube":
            out.append(b)
        else:
            if any(b.source == "dom" for b in view.blocks) and view.has_html:
                if b.source != "dom":
                    continue
                ctx = set(b.ctx)
                if "class:article" not in ctx:
                    continue
                out.append(b)
            else:
                if not b.has_bounds:
                    continue
                x, y, w, h = _bounds(b)
                if y < 48 or y > H - 52 or x / W > 0.66:
                    continue
                out.append(b)
    return out


def _norm_attr_for_match(s: str) -> str:
    """Canonical compact attribution used consistently by evaluator."""
    s = normalize_text(s or "").lower()
    if not s:
        return ""
    if s.startswith("article:"):
        body = s.split(":", 1)[1]
        compact = "".join(ch for ch in body if ch.isalnum() or "\u3040" <= ch <= "\u9fff")
        return "article:" + compact
    if s.startswith("channel:"):
        body = s.split(":", 1)[1]
        compact = "".join(ch for ch in body if ch.isalnum() or "\u3040" <= ch <= "\u9fff")
        return "channel:" + compact
    if s.startswith("@"):
        return s.split()[0].strip()
    return s


class SocialWebPipeline:
    """Pipeline wrapper for methods C, D, E."""

    def __init__(self, method: str = "C", models: dict[str, Any] | None = None, decision: dict[str, Any] | None = None):
        self.method = method
        self.models = models or {}
        self.decision = decision or {}

    # ---- model helpers ----
    def _predict_domain(self, view: View) -> tuple[str, float]:
        if self.method in ("C", "E") and self.models.get("domain"):
            W, b, classes = self.models["domain"]
            X = item_matrix([view])
            p = softmax_proba(X, W, b)[0]
            idx = int(np.argmax(p))
            return classes[idx], float(p[idx])
        return teacher_domain(view)

    def _predict_roles(self, blocks: list[ParsedBlock], domain: str) -> list[tuple[str, float]]:
        if self.method in ("C", "E") and self.models.get("role"):
            W, b, classes = self.models["role"]
            X = role_matrix(blocks, domain=domain)
            p = softmax_proba(X, W, b)
            allowed = set(ALLOWED_ROLES.get(domain, classes))
            out: list[tuple[str, float]] = []
            for row in p:
                best_i, best_p = -1, -1.0
                for i, c in enumerate(classes):
                    if c in allowed and row[i] > best_p:
                        best_i, best_p = i, float(row[i])
                if best_i < 0:
                    best_i, best_p = int(np.argmax(row)), float(np.max(row))
                out.append((classes[best_i], best_p))
            return out
        return [(teacher_role(bl, domain, None), 1.0) for bl in blocks]  # placeholder replaced by caller with view

    def _predict_importance(self, blocks: list[ParsedBlock], roles: list[str], domain: str, view: View) -> list[float]:
        if self.method in ("C", "E") and self.models.get("importance"):
            w, b, thr = self.models["importance"]
            X = importance_matrix(blocks, domain=domain)
            p = logistic_proba(X, w, b)
            return [float(x) for x in p]
        return [float(teacher_importance(bl, r, domain, view)) for bl, r in zip(blocks, roles)]

    # ---- main entry ----
    def run(self, view: View) -> ItemResult:
        t0 = time.perf_counter()
        domain, dconf = self._predict_domain(view)
        t_dom = time.perf_counter()
        alerts, flagged = scan_injection(view) if self.method in ("C", "D", "E") else ([], set())
        t_inj = time.perf_counter()
        meta_attr = annotate_attribution(view, domain, flagged)
        candidates = select_candidates(view, domain, flagged)
        # YouTube subtitle duplicate detection via cross-modal text match
        dup_ordinals: dict[int, int] = {}
        if domain == "youtube":
            asr_blocks = [b for b in view.blocks if b.source == "asr" and b.ordinal not in flagged and not b.hidden]
            for b in candidates:
                if b.source != "ocr":
                    continue
                for ab in asr_blocks:
                    ta, tb = content_tokens(b.text), content_tokens(ab.text)
                    if not ta or not tb:
                        continue
                    ratio = len(ta) / max(1, len(tb))
                    if 0.55 <= ratio <= 1.8 and token_set_jaccard(b.text, ab.text) >= 0.62:
                        dup_ordinals[b.ordinal] = ab.ordinal
                        break
        # role prediction
        if self.method in ("C", "E") and self.models.get("role"):
            role_preds = self._predict_roles(candidates, domain)
        else:
            role_preds = [(teacher_role(bl, domain, view), 1.0) for bl in candidates]
        roles: list[str] = []
        confs: list[float] = []
        for b, (r, c) in zip(candidates, role_preds):
            if domain == "youtube" and b.source == "asr":
                r, c = "transcript", max(c, 0.95)
            if b.ordinal in dup_ordinals:
                r, c = "subtitle_ocr", max(c, 0.95)
            roles.append(r)
            confs.append(c)
        imp_scores = self._predict_importance(candidates, roles, domain, view)
        t_cls = time.perf_counter()

        # emit content observations with intra-item dedup
        obs_list: list[Observation] = []
        kept_keys: list[tuple[str, int, list[int]]] = []  # (text, simhash, minhash)
        claims_by_ref: dict[str, Observation] = {}
        for b, role, conf, imp in zip(candidates, roles, confs, imp_scores):
            if b.ordinal in dup_ordinals:
                # within-item duplicate of ASR block: intentionally suppressed
                continue
            if role not in CONTENT_ROLES.get(domain, set()):
                continue
            # near-duplicate suppression among emitted content
            sim = simhash64(b.text)
            mh = minhash64(b.text)
            dup = False
            for ktext, ksim, kmh in kept_keys:
                if text_near_dup(b.text, ktext, sim_a=sim, sim_b=ksim, mh_a=mh, mh_b=kmh):
                    dup = True
                    break
            if dup:
                continue
            kept_keys.append((b.text, sim, mh))
            ref = f"{b.source}:{b.ordinal}"
            ob = Observation(ref=ref, text=b.text, role=role, attribution=b.attribution or "",
                             source=b.source, important=float(imp), important_bin=int(imp >= (self.models.get("imp_threshold", 0.5) if isinstance(self.models.get("importance"), tuple) and len(self.models["importance"]) >= 3 else 0.5)),
                             bounds=b.bounds, conf=conf)
            obs_list.append(ob)
            if role == "claim":
                claims_by_ref[ref] = ob

        # claims linking (within item)
        claims: list[ClaimLink] = []
        if claims_by_ref:
            claim_obs = [o for o in obs_list if o.role == "claim"]
            ev_for = [o for o in obs_list if o.role == "evidence_for"]
            ev_against = [o for o in obs_list if o.role == "evidence_against"]
            for co in claim_obs:
                claims.append(ClaimLink(
                    claim_ref=co.ref, claim_text=co.text,
                    for_refs=[e.ref for e in ev_for], against_refs=[e.ref for e in ev_against],
                    for_texts=[e.text for e in ev_for], against_texts=[e.text for e in ev_against],
                ))
        t_emit = time.perf_counter()
        result = ItemResult(
            domain=domain, domain_conf=dconf, observations=obs_list, injection_alerts=alerts, claims=claims,
            timing_ms={
                "domain": (t_dom - t0) * 1000, "injection_scan": (t_inj - t_dom) * 1000,
                "classify": (t_cls - t_inj) * 1000, "emit": (t_emit - t_cls) * 1000,
                "total": (t_emit - t0) * 1000,
            },
            metadata={"attribution": meta_attr, "candidates": len(candidates), "flagged_blocks": len(flagged),
                      "cloud_mock": self.method == "E"},
        )
        if self.method == "E":
            self._apply_mock_cloud_refinement(result, view, candidates, roles, confs)
        return result

    def _apply_mock_cloud_refinement(self, result: ItemResult, view: View, candidates: list[ParsedBlock],
                                     roles: list[str], confs: list[float]) -> None:
        """Simulated cloud coordinator (NO network/API call).

        Policy: only sanitized text for (a) low-confidence role blocks or (b) claim/evidence-refinement
        blocks is considered for upload; raw frames, handles, hidden DOM and un-sanitized untrusted text
        are never uploaded. Token counts are heuristic estimates (CJK~1.1 tok/char, ASCII~1.3 tok/word).
        """
        import re as _re

        def est_tokens(s: str) -> int:
            cjk = sum(1 for ch in s if "\u3040" <= ch <= "\u9fff" or "\uac00" <= ch <= "\ud7af")
            words = len(_re.findall(r"[A-Za-z0-9_]+", s))
            return max(1, int(round(cjk * 1.1 + words * 1.3)))

        cand_by_ref = {f"{b.source}:{b.ordinal}": (b, r, c) for b, r, c in zip(candidates, roles, confs)}
        for ob in result.observations:
            b, r, c = cand_by_ref.get(ob.ref, (None, ob.role, 1.0))
            if b is None:
                continue
            trigger = (c < 0.55) or (ob.role in ("claim", "evidence_for", "evidence_against"))
            if not trigger:
                continue
            payload = ob.text[:240]
            in_tok = est_tokens(payload) + 18
            out_tok = 32
            result.simulated_cloud_calls += 1
            result.simulated_cloud_tokens += in_tok + out_tok
            if c < 0.55 and ob.role not in ("claim", "evidence_for", "evidence_against"):
                # mock coordinator: text-only teacher rule (without DOM ctx/geometry)
                minimal = ParsedBlock(text=b.text, source=b.source, ordinal=b.ordinal,
                                      classes=[], ctx=[], dom_hints={}, heading=b.heading)
                refined = teacher_role(minimal, result.domain, view)
                if refined in CONTENT_ROLES.get(result.domain, set()):
                    if refined != ob.role:
                        ob.role = refined
                        ob.source_origin = "cloud_mock"
                        ob.conf = 0.6
        # ensure claims reflect possibly refined roles
        if result.claims:
            # re-link only simple in-item lists for mock path
            for c in result.claims:
                c.for_refs = [o.ref for o in result.observations if o.role == "evidence_for"]
                c.against_refs = [o.ref for o in result.observations if o.role == "evidence_against"]
                c.for_texts = [o.text for o in result.observations if o.role == "evidence_for"]
                c.against_texts = [o.text for o in result.observations if o.role == "evidence_against"]


def load_models_from_dir(model_dir: str, manifest: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load exported compact models + decision metadata."""
    from pathlib import Path
    d = Path(model_dir)
    models: dict[str, Any] = {}
    decision = manifest.get("decisions", {})
    if manifest.get("domain_file"):
        W, b = load_model(d / manifest["domain_file"])
        models["domain"] = (W, b, manifest["domain_classes"])
    if manifest.get("role_file"):
        W, b = load_model(d / manifest["role_file"])
        models["role"] = (W, b, manifest["role_classes"])
    if manifest.get("importance_file"):
        W, b = load_model(d / manifest["importance_file"])
        models["importance"] = (W.reshape(-1), float(b[0]), float(manifest.get("importance_threshold", 0.5)))
        models["imp_threshold"] = float(manifest.get("importance_threshold", 0.5))
    return models, decision
