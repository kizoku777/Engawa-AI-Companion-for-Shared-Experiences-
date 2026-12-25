#!/usr/bin/env python3
"""Decision-logic parity check: Python reference port vs main's compiled VisionEscalationFilter.java."""
import shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import sensenova_data as D

MAIN_JAVA = ROOT.parents[1] / "engawa" / "app" / "src" / "main" / "java" / "dev" / "muse" / "plus" / "VisionEscalationFilter.java"


def main():
    if not MAIN_JAVA.exists():
        raise SystemExit(f"missing {MAIN_JAVA}")
    tmp = Path(tempfile.mkdtemp(prefix="a8java_"))
    lines = []
    expected = {}
    # use same categories/sources as benchmark but no image files needed
    for cat in D.CATS:
        for s in range(D.N_SOURCES):
            source_id = f"{cat.name}_s{s:02d}"
            variant = s % 4
            filt = D.JavaFilterPort(180)
            lines.append(f"SEQ {source_id}")
            for k in range(D.FRAMES_PER_SOURCE):
                im, ocr = D.render_frame(cat.name, s, variant, k)
                fp = D.baseline_features(im)
                luma = [round(float(x), 6) for x in fp["luma"].ravel()]
                hist = [round(float(x), 6) for x in fp["hsv"]]
                # feed exact rounded values to both sides
                fp_round = {"w": fp["w"], "h": fp["h"], "luma": np.array(luma, dtype=np.float32).reshape(fp["luma"].shape),
                            "hsv": np.array(hist, dtype=np.float32), "dhash": fp["dhash"], "blackout": fp["blackout"]}
                dec = filt.evaluate(fp_round, k * 12_000)
                if dec["action"] == "ALLOW_VISION":
                    filt.note_sent(fp["dhash"], k * 12_000)
                expected[(source_id, k)] = dec["action"]
                lines.append(f"FRAME {fp['w']} {fp['h']} {fp['dhash']:016x} {str(fp['blackout']).lower()} {k}")
                lines.append(" ".join(str(x) for x in luma))
                lines.append(" ".join(str(x) for x in hist))
    fp_path = tmp / "fingerprints.txt"
    fp_path.write_text("\n".join(lines), encoding="utf-8")
    # compile main filter + harness in same package
    src = tmp / "src" / "dev" / "muse" / "plus"
    src.mkdir(parents=True)
    shutil.copy2(MAIN_JAVA, src / "VisionEscalationFilter.java")
    shutil.copy2(ROOT / "tests" / "java" / "BaselineParityRunner.java", src / "BaselineParityRunner.java")
    out = tmp / "classes"; out.mkdir()
    r = subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(out), str(src / "VisionEscalationFilter.java"), str(src / "BaselineParityRunner.java")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("javac failed: " + (r.stderr or "") + (r.stdout or ""))
    r = subprocess.run(["java", "-cp", str(out), "dev.muse.plus.BaselineParityRunner", str(fp_path)], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    got = {}
    for line in r.stdout.splitlines():
        sid, k, action = line.split("\t")
        got[(sid, int(k))] = action
    mism = [(k, expected[k], got.get(k)) for k in expected if expected[k] != got.get(k)]
    print(f"BASELINE_JAVA_PARITY checked={len(expected)} mismatches={len(mism)}")
    for m in mism[:10]:
        print("MISMATCH", m)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not mism else 1


if __name__ == "__main__":
    raise SystemExit(main())
