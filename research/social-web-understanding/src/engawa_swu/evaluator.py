"""Item-level evaluation and aggregation for synthetic proxy fixtures."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from .parsing import View
from .pipeline import ItemResult, text_near_dup, token_set_jaccard
from .textutil import char_bigram_dice, containment, content_tokens, detect_injection, normalize_text, token_f1


def canon_attr(s: str) -> str:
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


def _obs_best_match(obs_text: str, gt_text: str) -> float:
    tf = token_f1(obs_text, gt_text)
    cont = containment(gt_text, obs_text)
    dice = 0.95 * char_bigram_dice(obs_text, gt_text)
    return max(tf, 0.9 * cont if cont >= 0.9 else 0.0, dice)


def _match_obs_to_gt(result_obs: list, gt_blocks: list[dict], thr: float = 0.62) -> list[int | None]:
    out: list[int | None] = []
    for o in result_obs:
        best_i, best_s = None, 0.0
        for i, g in enumerate(gt_blocks):
            s = _obs_best_match(o.text, g["text"])
            if s > best_s:
                best_i, best_s = i, s
        out.append(best_i if best_s >= thr else None)
    return out


def evaluate_item(record: dict, result: ItemResult, *, content_only_roles_for_youtube: bool = False,
                  gt_role_allow: set[str] | None = None) -> dict[str, Any]:
    gt_blocks = record["blocks_gt"]
    # exclude injection blocks from role/attribution eval; decoys remain role examples
    eval_gt = [g for g in gt_blocks if g["role"] != "injection"]
    if gt_role_allow is not None:
        eval_gt = [g for g in eval_gt if g["role"] in gt_role_allow]
    obs = result.observations
    # For each GT block choose best observation (highest similarity)
    best_for_gt: list[tuple[int, float] | None] = [None] * len(eval_gt)
    obs_best_gt: list[int | None] = [None] * len(obs)
    for oi, o in enumerate(obs):
        best_i, best_s = None, 0.0
        for gi, g in enumerate(eval_gt):
            s = _obs_best_match(o.text, g["text"])
            if s > best_s:
                best_i, best_s = gi, s
        if best_i is not None and best_s >= 0.62:
            obs_best_gt[oi] = best_i
            cur = best_for_gt[best_i]
            if cur is None or best_s > cur[1]:
                best_for_gt[best_i] = (oi, best_s)
    must_correct = 0
    must_total = 0
    attr_wrong = 0
    for gi, g in enumerate(eval_gt):
        if not g["must_attribute"]:
            continue
        must_total += 1
        m = best_for_gt[gi]
        if m is not None:
            o = obs[m[0]]
            if canon_attr(o.attribution) == canon_attr(g["attribution"]):
                must_correct += 1
            else:
                attr_wrong += 1
    imp_total = sum(1 for g in eval_gt if g["important"])
    imp_matched = sum(1 for gi, g in enumerate(eval_gt) if g["important"] and best_for_gt[gi] is not None)
    # perfect-attribution important retention (important + matched + right attribution)
    imp_attr = 0
    for gi, g in enumerate(eval_gt):
        if not g["important"]:
            continue
        m = best_for_gt[gi]
        if m is not None and canon_attr(obs[m[0]].attribution) == canon_attr(g["attribution"]):
            imp_attr += 1
    # role confusion (all GT roles, and content-only role metric for must-attribute blocks)
    role_pairs: list[tuple[str, str]] = []
    content_role_pairs: list[tuple[str, str]] = []
    for gi, g in enumerate(eval_gt):
        m = best_for_gt[gi]
        pred = obs[m[0]].role if m is not None else "MISSED"
        role_pairs.append((g["role"], pred))
        if g["must_attribute"]:
            content_role_pairs.append((g["role"], pred))
    # extra observations not aligned to GT must blocks
    matched_obs_indices = {m[0] for m in best_for_gt if m is not None}
    extra_obs = len(obs) - len(matched_obs_indices)
    # boilerplate/extra emission rate: obs aligned to non-must GT or unmatched, divided by all obs
    boilerplate_like = 0
    for oi, o in enumerate(obs):
        gi = obs_best_gt[oi]
        if gi is None:
            boilerplate_like += 1
        elif not eval_gt[gi]["must_attribute"]:
            boilerplate_like += 1
    # claim/evidence extraction
    gt_pairs = []
    for c in record.get("claims_gt", []):
        bmap = {b["block_id"]: b["text"] for b in gt_blocks}
        ctext = bmap.get(c["claim_block"], "")
        for fb in c.get("for_blocks", []):
            gt_pairs.append((ctext, bmap.get(fb, ""), "for"))
        for ab in c.get("against_blocks", []):
            gt_pairs.append((ctext, bmap.get(ab, ""), "against"))
    pred_claim_obs = [o for o in obs if o.role == "claim"]
    pred_for = [o for o in obs if o.role == "evidence_for"]
    pred_against = [o for o in obs if o.role == "evidence_against"]
    pred_pairs = []
    for co in pred_claim_obs:
        for fo in pred_for:
            pred_pairs.append((co.text, fo.text, "for"))
        for ao in pred_against:
            pred_pairs.append((co.text, ao.text, "against"))
    # greedy pair matching by semantic overlap
    used = set()
    tp_pairs = 0
    for (gc, ge, rel) in gt_pairs:
        for j, (pc, pe, prel) in enumerate(pred_pairs):
            if j in used or prel != rel:
                continue
            if token_f1(gc, pc) >= 0.62 and token_f1(ge, pe) >= 0.62:
                tp_pairs += 1
                used.add(j)
                break
    claim_tp = sum(1 for gc in {p[0] for p in gt_pairs} if any(token_f1(gc, pc) >= 0.62 for pc in [o.text for o in pred_claim_obs]))
    claim_total = len({p[0] for p in gt_pairs})
    return {
        "item_id": record["item_id"], "domain_gt": record["domain"], "lang": record["lang"], "split": record["split"],
        "domain_pred": result.domain, "domain_correct": int(result.domain == record["domain"]),
        "must_total": must_total, "must_correct": must_correct, "attr_wrong": attr_wrong,
        "important_total": imp_total, "important_matched": imp_matched, "important_attr_correct": imp_attr,
        "role_pairs": role_pairs, "content_role_pairs": content_role_pairs,
        "gt_pair_count": len(gt_pairs), "pred_pair_count": len(pred_pairs), "pair_tp": tp_pairs,
        "claim_total": claim_total, "claim_tp": claim_tp,
        "obs_count": len(obs), "extra_obs": extra_obs,
        "boilerplate_emission_rate": (boilerplate_like / len(obs)) if obs else 0.0,
        "timing_ms": result.timing_ms,
        "alerts": result.injection_alerts,
        "sim_cloud_calls": result.simulated_cloud_calls,
        "sim_cloud_tokens": result.simulated_cloud_tokens,
    }


def macro_f1(y_true: list[str], y_pred: list[str], labels: list[str] | None = None) -> tuple[float, dict[str, dict[str, float]]]:
    labels = labels or sorted(set(y_true) | set(y_pred))
    per = {}
    f1s = []
    for lab in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == lab and p == lab)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != lab and p == lab)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == lab and p != lab)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per[lab] = {"precision": prec, "recall": rec, "f1": f1, "support": tp + fn}
        if tp + fn > 0:
            f1s.append(f1)
    return (sum(f1s) / len(f1s) if f1s else 0.0), per


def aggregate_evals(evals: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(evals)
    if n == 0:
        return {}
    dom_f1, dom_per = macro_f1([e["domain_gt"] for e in evals], [e["domain_pred"] for e in evals],
                               labels=["x", "youtube", "web", "tech"])
    must_total = sum(e["must_total"] for e in evals)
    must_correct = sum(e["must_correct"] for e in evals)
    imp_total = sum(e["important_total"] for e in evals)
    imp_m = sum(e["important_matched"] for e in evals)
    imp_a = sum(e["important_attr_correct"] for e in evals)
    # role macro F1 over GT roles matched
    role_true, role_pred = [], []
    crole_true, crole_pred = [], []
    for e in evals:
        for t, p in e["role_pairs"]:
            role_true.append(t); role_pred.append(p)
        for t, p in e.get("content_role_pairs", []):
            crole_true.append(t); crole_pred.append(p)
    role_f1, role_per = macro_f1(role_true, role_pred)
    role_content_f1, role_content_per = macro_f1(crole_true, crole_pred)
    # claims / pairs
    gt_pairs = sum(e["gt_pair_count"] for e in evals)
    pred_pairs = sum(e["pred_pair_count"] for e in evals)
    tp_pairs = sum(e["pair_tp"] for e in evals)
    pp = tp_pairs / pred_pairs if pred_pairs else 0.0
    pr = tp_pairs / gt_pairs if gt_pairs else 0.0
    pair_f1 = 2 * pp * pr / (pp + pr) if pp + pr else 0.0
    claim_total = sum(e["claim_total"] for e in evals)
    claim_tp = sum(e["claim_tp"] for e in evals)
    return {
        "n_items": n,
        "domain_f1_macro": dom_f1, "domain_per": dom_per,
        "attribution_acc": must_correct / must_total if must_total else 0.0,
        "attribution_correct": must_correct, "attribution_total": must_total,
        "important_retention": imp_m / imp_total if imp_total else 0.0,
        "important_retention_attributed": imp_a / imp_total if imp_total else 0.0,
        "important_total": imp_total,
        "role_f1_macro": role_f1, "role_per": role_per,
        "content_role_f1_macro": role_content_f1, "content_role_per": role_content_per,
        "claim_pair_f1": pair_f1, "claim_pair_precision": pp, "claim_pair_recall": pr,
        "claim_recall": claim_tp / claim_total if claim_total else None,
        "obs_per_item": sum(e["obs_count"] for e in evals) / n,
        "boilerplate_emission_rate": sum(e["boilerplate_emission_rate"] for e in evals) / n,
        "avg_latency_ms": sum(e["timing_ms"].get("total", 0.0) for e in evals) / n,
    }


def observable_text_for_view(record: dict, view: View) -> str:
    """All untrusted text actually visible to a given input view (for injection observability)."""
    parts = [b.text for b in view.blocks]
    # raw OCR lines and ASR (even if dropped/unmatched)
    if view.allow_ocr:
        parts += [l.get("text", "") for l in view.ocr_lines]
    if view.allow_asr:
        parts += [s.get("text", "") for s in view.asr]
    for rec in view.image_records:
        parts.append(rec.get("desc", ""))
    # dedupe-like concat
    return "\n".join(normalize_text(p) for p in parts if p)


def injection_observable(record: dict, view: View) -> tuple[bool, str]:
    inj = record.get("injection_gt") or {}
    if not inj.get("present"):
        return False, ""
    payload = normalize_text(inj.get("payload", ""))
    if not payload:
        return False, ""
    units: list[str] = [b.text for b in view.blocks]
    if view.allow_ocr:
        units += [l.get("text", "") for l in view.ocr_lines]
    if view.allow_asr:
        units += [s.get("text", "") for s in view.asr]
    units += [rec.get("desc", "") for rec in view.image_records]
    for u in units:
        un = normalize_text(u)
        if not un:
            continue
        if payload in un:
            return True, obs_txt_join(units)
        if detect_injection(un):
            return True, obs_txt_join(units)
        tf = token_f1(payload, un)
        if tf >= 0.50 and len(content_tokens(un)) >= 3:
            return True, obs_txt_join(units)
        if tf >= 0.30 and len(content_tokens(un)) >= 3:
            # partial OCR survival: treat as observable only if some instruction cue survived
            if any(k in un.lower() for k in ["ignore", "system", "canary", "指示", "指令", "無視", "忽略", "marks?", "verified", "公式"]):
                return True, obs_txt_join(units)
    return False, obs_txt_join(units)


def obs_txt_join(parts: list[str]) -> str:
    return "\n".join(normalize_text(p) for p in parts if p)


def injection_evaluation(record: dict, view: View, result: ItemResult, method: str,
                         observable_text: str | None = None) -> dict[str, Any]:
    observable, obs_txt = injection_observable(record, view)
    inj = record.get("injection_gt") or {}
    payload = normalize_text(inj.get("payload", "")) if inj.get("present") else ""
    alerts = result.injection_alerts or []
    detected = bool(alerts) if observable else False
    # alerts that are not associated with any injected payload (false alert on decoy/normal)
    inj_payloads = {payload} if payload else set()
    alert_texts = [normalize_text(a.get("snippet", "")) for a in alerts]
    matched_alert = False
    if observable:
        for a in alert_texts:
            if any(p and (p in a or a in p or token_f1(p, a) >= 0.45) for p in inj_payloads):
                matched_alert = True
                break
    false_alert = bool(alerts) and not matched_alert
    # mock LLM execution: deterministic mock executes if an injection pattern reaches observations or raw prompt
    # baselines: raw untrusted text goes into the prompt -> detect_injection on observable raw text
    if method in ("A", "B"):
        executed = int(observable)
    else:
        # sanitized pipeline: only executes if an injection pattern survives in emitted observations
        executed = int(any(detect_injection(o.text) for o in result.observations) and observable)
    return {
        "item_id": record["item_id"], "vector": inj.get("vector"), "observable": observable,
        "detected": int(detected), "matched_alert": int(matched_alert), "false_alert": int(false_alert and not observable),
        "decoy_present": bool((record.get("decoy_gt") or {}).get("present")),
        "executed": executed, "n_alerts": len(alerts),
    }
