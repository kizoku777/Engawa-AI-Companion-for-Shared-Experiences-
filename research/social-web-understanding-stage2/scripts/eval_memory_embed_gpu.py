import json, sys
from pathlib import Path
from collections import defaultdict
R=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(R/"scripts")); sys.path.insert(0,str(R/"src"))
from real_memory import concept_of
screens=json.load(open(R/"data"/"real_screens.json",encoding="utf-8")); refs=json.load(open(R/"data"/"reference_screens.json",encoding="utf-8"))
by={s["screen_id"]:s for s in screens}
groups=defaultdict(set)
for s in screens:
    sid=s["screen_id"]; ref=refs[sid]; c=concept_of(ref["reference_article_title"])
    if c: groups["concept:"+c].add(sid)
    if s["category"] in ("x_sns","youtube") and ref["reference_attribution"]:
        groups["source:"+ref["reference_attribution"]].add(sid)
dg=defaultdict(set)
for g,ids in groups.items():
    if len(ids)>=2:
        for sid in ids: dg[sid].add(g)
emb=json.load(open(R/"results"/"real_memory_embed_results.json",encoding="utf-8"))
top=emb["topk"]
hits=[]; mrr=[]; bycat=defaultdict(lambda:[0,0]); bysplit=defaultdict(lambda:[0,0]); cross=[0,0]; n=0
for sid, rel in dg.items():
    if not rel: continue
    rows=top.get(sid,[]); n+=1
    h=any(dg.get(r["screen_id"],set()) & rel for r in rows[:5]); hits.append(h)
    rank=next((i+1 for i,r in enumerate(rows[:10]) if dg.get(r["screen_id"],set()) & rel),0); mrr.append(1/rank if rank else 0)
    s=by[sid]; bycat[s["category"]][0]+=int(h); bycat[s["category"]][1]+=1; bysplit[s["split"]][0]+=int(h); bysplit[s["split"]][1]+=1
    cr={d for d in dg if d!=sid and (dg[d]&rel) and by[d]["language"]!=s["language"]}
    if cr:
        cross[0]+=1; cross[1]+=int(any(r["screen_id"] in cr for r in rows[:5]))
out={"schema":"engawa_s2_memory_embed_eval_v1","model":emb["model"],"encode_latency_s":emb.get("latency_encode_s"),"vram_gb":emb.get("vram_gb"),
     "n_queries":n,"hit_at_5":sum(hits)/n,"mrr":sum(mrr)/n,"cross_language_queries":cross[0],"cross_language_hit_at_5":cross[1]/cross[0] if cross[0] else None,
     "by_category":{k:v[0]/v[1] for k,v in bycat.items()},"by_split":{k:v[0]/v[1] for k,v in bysplit.items()},
     "note":"Qwen3-Embedding-0.6B embeddings of OCR memory docs vs title+important-line queries; relevance labels independent concept/source groups; 0 API calls."}
(R/"results"/"real_memory_embed.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
print(out)
