"""Important-information retention on real-screen timelines (reference important lines covered by each method's retained text)."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from stage2_eval import containment, norm_space  # noqa: E402

DATA = ROOT / "data"
RES = ROOT / "results"


def main():
    screens = json.loads((DATA / "real_screens.json").read_text(encoding="utf-8")); by = {s["screen_id"]: s for s in screens}
    refs = json.loads((DATA / "reference_screens.json").read_text(encoding="utf-8"))
    old = {k: v["lines"] for k, v in json.loads((RES / "ocr_old_rapidocr123.json").read_text(encoding="utf-8"))["files"].items()}
    new = {k: v["lines"] for k, v in json.loads((RES / "ocr_modern_rapidocr310.json").read_text(encoding="utf-8"))["files"].items()}
    teacher = {}
    for p in sorted(RES.glob("teacher_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for sid, rec in d.get("screens", {}).items():
            teacher.setdefault(sid, rec)
    ax_text = lambda s: "\n".join(n.get("text", "") for n in (s.get("dom") or {}).get("ax_nodes", []))
    lt = lambda ls: "\n".join(l["text"] for l in ls)
    tot = defaultdict(lambda: [0.0, 0]); per_dom = defaultdict(lambda: defaultdict(lambda: [0.0, 0]))
    for dom in ["x_sns", "youtube", "web", "unknown_site"]:
        tl = json.loads((ROOT / "fixtures" / f"real_replay_{dom}.json").read_text(encoding="utf-8"))
        seen = set()
        for v in tl["visits"]:
            sid = v["screen_id"]
            if sid in seen:
                continue
            seen.add(sid)
            s = by[sid]; ref = refs[sid]; ls = ref["reference_important_lines"]
            if not ls:
                continue
            texts = {
                "A_old_ocr_top3_gist": lt(old.get(sid, [])[:3]),
                "B_modern_ocr_flat_all": lt(new.get(sid, [])),
                "C_ax_plus_ocr_retained": ax_text(s) + "\n" + lt(new.get(sid, [])),
            }
            if sid in teacher:
                pts = (teacher[sid].get("screen_parsed") or {}).get("important_points") or []
                texts[f"D_teacher_points"] = "\n".join(str(x) for x in pts)
            for m, text in texts.items():
                nt = norm_space(text)
                cov = sum(1 for l in ls if containment(l, text) >= 0.5 or norm_space(l)[:30] in nt) / len(ls)
                for bucket in (tot[m], per_dom[dom][m]):
                    bucket[0] += cov; bucket[1] += 1
    out = {"schema": "engawa_s2_real_important_retention_v1",
           "definition": "Mean fraction of reference important lines (top visible DOM lines) covered (char-bigram containment>=0.5 or 30-char substring) by each method's retained text for unique timeline screens. Reference is DOM-derived, not human.",
           "overall": {m: {"retention": v[0] / v[1], "n_screens": v[1]} for m, v in tot.items()},
           "by_domain": {d: {m: {"retention": v[0] / v[1], "n_screens": v[1]} for m, v in md.items()} for d, md in per_dom.items()},
           "note": "C uses AX+OCR retained observations; A/B/C retention reflects stored/observed text, not spoken snippet length. D evaluated only on screens with teacher outputs."}
    (RES / "important_retention_real.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: round(v["retention"], 3) for k, v in out["overall"].items()}))


if __name__ == "__main__":
    main()
