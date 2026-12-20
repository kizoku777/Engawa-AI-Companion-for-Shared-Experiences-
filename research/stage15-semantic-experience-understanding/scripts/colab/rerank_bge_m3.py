import json, time, os, torch, numpy as np
from transformers import AutoTokenizer, AutoModelForSequenceClassification
M="BAAI/bge-reranker-v2-m3"
d=json.load(open("/content/s15_rerank_requests.json",encoding="utf-8")); Q=d["queries"]
pairs=[]; meta=[]
for qi,q in enumerate(Q):
    for c in q["candidates"]:
        pairs.append((q["query"], c["text"])); meta.append((qi,c["doc_id"]))
print("torch",torch.__version__,"pairs",len(pairs),flush=True)
torch.cuda.reset_peak_memory_stats(); t0=time.time()
tok=AutoTokenizer.from_pretrained(M)
model=AutoModelForSequenceClassification.from_pretrained(M, torch_dtype=torch.float16).cuda().eval()
print("loaded",round(time.time()-t0,1),"vram",round(torch.cuda.memory_allocated()/1e9,2),flush=True)
scores=np.zeros(len(pairs),dtype=np.float32); bs=32; t1=time.time()
with torch.inference_mode():
    for i in range(0,len(pairs),bs):
        batch=pairs[i:i+bs]
        enc=tok([a for a,b in batch],[b for a,b in batch],padding=True,truncation=True,max_length=512,return_tensors="pt").to("cuda")
        logits=model(**enc).logits.view(-1).float()
        scores[i:i+len(batch)]=torch.sigmoid(logits).cpu().numpy()
        if (i//bs)%20==0: print("scored",i,len(pairs),round(time.time()-t1,1),flush=True)
byq={i:[] for i in range(len(Q))}
for (qi,did),sc in zip(meta,scores): byq[qi].append({"doc_id":did,"score":round(float(sc),5)})
topk={}
for qi,q in enumerate(Q):
    arr=sorted(byq[qi],key=lambda x:-x["score"])
    topk.setdefault(q["domain"],{})[q["qid"]]=arr
out={"schema":"engawa_s15_rerank_scores_v1","model":M,"n_pairs":len(pairs),"n_queries":len(Q),"latency_s":round(time.time()-t1,1),"vram_peak_gb":round(torch.cuda.max_memory_allocated()/1e9,2),"topk":topk}
json.dump(out,open("/content/s15_rerank_scores.json","w",encoding="utf-8"),ensure_ascii=False)
print("DONE",round(time.time()-t0,1),"vram peak",out["vram_peak_gb"],"MB",round(os.path.getsize("/content/s15_rerank_scores.json")/1e6,2),flush=True)
