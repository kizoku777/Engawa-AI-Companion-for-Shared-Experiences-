import sys, os, io, json, re, time, inspect
from pathlib import Path
import numpy as np
import torch
from PIL import Image
sys.path.insert(0, "/content/s106/scripts")
import teacher_vlm_run_v2 as T

MID = "OpenGVLab/InternVL3-2B"
TAG = "InternVL3_2B"
MAX_WIN = int(os.environ.get("S106_IVL_MAX", "2"))

def main():
    from transformers import AutoModel, AutoTokenizer
    print("IVL loading", MID, flush=True)
    model = AutoModel.from_pretrained(MID, dtype=torch.bfloat16, low_cpu_mem_usage=True, trust_remote_code=True)
    model = model.to("cuda")
    tok = AutoTokenizer.from_pretrained(MID, trust_remote_code=True, use_fast=False)
    model.eval()
    print("IVL LOADED", type(model).__name__, "chat" , hasattr(model, "chat"), flush=True)
    try:
        print("IVL chat sig", inspect.signature(model.chat), flush=True)
    except Exception as e:
        print("IVL sig err", repr(e), flush=True)
    try:
        model.img_context_token_id = tok.convert_tokens_to_ids("<IMG_CONTEXT>")
    except Exception as e:
        print("IVL ctx err", repr(e), flush=True)
    z = np.load("/content/s106/fixtures/teacher_windows_v2.npz", allow_pickle=True)
    metas = json.loads(str(z["meta_json"])); frames = z["frames_jpeg"]; hi = z["frame_now_hi_jpeg"]
    subs = json.load(open("/content/s106/fixtures/teacher_subsets_v2.json", encoding="utf-8"))
    ids = set(subs["model30"]["window_ids"])
    idxs = [i for i, m in enumerate(metas) if m["window_id"] in ids]
    print("IVL windows", len(idxs), "running", min(MAX_WIN, len(idxs)), flush=True)
    torch.cuda.reset_peak_memory_stats()
    ckpt = Path(f"/content/s106/ckpt/{TAG}_C.jsonl"); ckpt.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            try: done.add(json.loads(line)["window_id"])
            except Exception: pass
    todo = [i for i in idxs if metas[i]["window_id"] not in done][:MAX_WIN]
    t_all = time.time(); lats = []
    with ckpt.open("a", encoding="utf-8") as fh:
        for n, wi in enumerate(todo):
            m = metas[wi]; t0 = time.perf_counter()
            try:
                imgs, vdesc = T.build_inputs("C", m, frames[wi], hi[wi])
                img = imgs[0]; W, H = img.size
                tiles = [img.resize((448, 448), Image.BICUBIC)]
                for r in range(2):
                    for c in range(2):
                        tiles.append(img.crop((c * W // 2, r * H // 2, (c + 1) * W // 2, (r + 1) * H // 2)).resize((448, 448), Image.BICUBIC))
                arr = np.stack([np.asarray(t, dtype=np.float32).transpose(2, 0, 1) / 255.0 for t in tiles])
                mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)[None, :, None, None]
                std = np.array([0.229, 0.224, 0.225], dtype=np.float32)[None, :, None, None]
                arr = (arr - mean) / std
                pv = torch.from_numpy(arr).to(torch.bfloat16).cuda()
                prompt = T.prompt_for("C", m, vdesc)
                gen_cfg = dict(max_new_tokens=480, do_sample=False)
                resp = model.chat(tok, pv, prompt, gen_cfg, num_patches_list=[len(tiles)])
                if isinstance(resp, tuple): resp = resp[0]
            except Exception as e:
                resp = ""; print("IVL window error", m["window_id"], repr(e)[:300], flush=True)
            lat = time.perf_counter() - t0; lats.append(lat)
            parsed = T.extract_json(resp); norm = T.normalize(parsed) if parsed is not None else {"valid": False, "error": "json_parse_failed"}
            rec = {"window_id": m["window_id"], "index": int(wi), "model": MID, "mode": "C", "raw": resp[:1800], "parsed": parsed, "norm": norm, "latency_s": round(lat, 3)}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
            print("IVL", n + 1, m["window_id"], "lat", round(lat, 2), "valid", norm.get("valid"), "type", norm.get("primary_event_type"), "raw", repr(resp[:160]), flush=True)
    recs = []
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            try: recs.append(json.loads(line))
            except Exception: pass
    recs.sort(key=lambda r: r.get("index", 0))
    vram = torch.cuda.max_memory_allocated() / 1e9
    summary = {"model": MID, "tag": TAG, "mode": "C", "device": "cuda", "gpu": torch.cuda.get_device_name(0), "n_records": len(recs), "elapsed_s": round(time.time() - t_all, 1),
               "json_valid_rate": round(float(np.mean([bool(r.get("norm", {}).get("valid")) for r in recs])) if recs else 0.0, 4),
               "latency_mean_s": round(float(np.mean([r.get("latency_s", 0) for r in recs])) if recs else 0.0, 3),
               "latency_p95_s": round(float(np.percentile([r.get("latency_s", 0) for r in recs], 95)) if recs else 0.0, 3),
               "vram_peak_alloc_gb": round(vram, 3), "ckpt": str(ckpt),
               "note": "InternVL custom chat(): 2x2 composite (960x560) split into 4 half-crops + 1 global tile, each 448x448, ImageNet mean/std, bf16; num_patches_list=[5]; greedy max_new_tokens=480"}
    json.dump({"summary": summary, "records": recs}, open(f"/content/s106/results/teacher_v2_{TAG}_C.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("IVL DONE", json.dumps(summary), flush=True)

if __name__ == "__main__":
    main()
