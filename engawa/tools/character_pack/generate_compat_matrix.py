#!/usr/bin/env python3
"""Generates engawa/ANIMATION_COMPATIBILITY_MATRIX.csv from the 53 legacy action IDs and bundled packs."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / "app/src/main/java/dev/engawa/anim/Action53Bridge.java"
PACKS = ROOT / "app/src/main/assets/characters"
OUT = ROOT / "ANIMATION_COMPATIBILITY_MATRIX.csv"
PACK_IDS = ["itako", "aurora_pixel"]


def legacy_actions():
    rows = []
    pat = re.compile(r'add\(m, "([a-z0-9_]+)", "([a-z]+)", Mode\.([A-Z_]+), "([a-z_]+)"')
    for line in JAVA.read_text(encoding="utf-8").splitlines():
        m = pat.search(line)
        if not m:
            continue
        aid, group, mode, emotion = m.groups()
        rows.append({"id": aid, "group": group, "mode": mode, "emotion": emotion})
    ids53 = [r for r in rows if r["id"] != "sad_extra"]
    assert len(ids53) == 53, f"expected 53 canonical legacy ids, got {len(ids53)}"
    assert any(r["id"] == "sad_extra" for r in rows), "sad_extra alias missing from Action53Bridge"
    return ids53


def load_pack(pid):
    base = PACKS / pid
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    motions = json.loads((base / "motions.json").read_text(encoding="utf-8"))
    expressions = json.loads((base / "expressions.json").read_text(encoding="utf-8"))
    return manifest, motions, expressions


def resolve(pack, action):
    manifest, motions, expressions = pack
    actions = motions["actions"]
    styles = expressions["styles"]
    if action in actions:
        m = actions[action]
        return True, action, m.get("emotion", "idle"), f"direct_{m.get('mode', 'rig')}"
    chain = list(motions.get("fallbacks", {}).get(action, []))
    chain += list(manifest.get("fallbacks", {}).get("default", []))
    for cand in chain:
        if cand in actions:
            m = actions[cand]
            return False, cand, m.get("emotion", "idle"), f"fallback_motion:{cand}"
    for cand in chain:
        if cand in styles:
            return False, cand, cand, f"expression_only:{cand}"
    return False, "", "", "unresolved"


def main():
    packs = {pid: load_pack(pid) for pid in PACK_IDS}
    base_cols = ["action_id", "legacy_bridge_mode", "legacy_bridge_emotion"]
    pack_cols = []
    for pid in PACK_IDS:
        pack_cols += [f"{pid}_direct", f"{pid}_resolved_id", f"{pid}_motion_mode",
                      f"{pid}_expression", f"{pid}_fallback_kind"]
    cols = base_cols + pack_cols + ["notes"]
    out_rows = []
    for legacy in legacy_actions():
        aid = legacy["id"]
        row = [aid, legacy["mode"], legacy["emotion"]]
        notes = []
        for pid in PACK_IDS:
            manifest, motions, expressions = packs[pid]
            direct, resolved, expr, kind = resolve(packs[pid], aid)
            mode = motions["actions"][resolved].get("mode", "") if resolved in motions["actions"] else ""
            row += ["true" if direct else "false", resolved, mode, expr, kind]
            if not direct:
                notes.append(f"{pid}:{aid}->{resolved}({kind})")
            if mode == "passthrough":
                notes.append(f"{pid}:passthrough_motion")
        row.append("; ".join(notes))
        out_rows.append(row)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        w.writerows(out_rows)
    print(f"wrote {OUT} ({len(out_rows)} actions x {len(PACK_IDS)} packs)")
    for pid in PACK_IDS:
        pack = packs[pid]
        direct = sum(1 for aid in [r["id"] for r in legacy_actions()] if resolve(pack, aid)[0])
        unresolved = sum(1 for aid in [r["id"] for r in legacy_actions()] if resolve(pack, aid)[1] == "")
        print(f"  {pid}: direct={direct}/53 fallback={53 - direct}/53 unresolved={unresolved}")


if __name__ == "__main__":
    main()
