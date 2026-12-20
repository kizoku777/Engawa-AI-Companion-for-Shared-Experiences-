import json, time, os, torch, numpy as np
from transformers import AutoTokenizer, AutoModel
M="Qwen/Qwen3-Embedding-0.6B"
d=json.load(open("/content/s15_retrieval_requests.json",encoding="utf-8"))
docs=d["docs"]; queries=d["queries"]
print("torch",torch.__version__,"cuda",torch.cuda.is_available(),torch.cuda.get_device_name(0),flush=True)
torch.cuda.reset_peak_memory_stats()
t0=time.time()
tok=AutoTokenizer.from_pretrained(M, trust_remote_code=True)
model=AutoModel.from_pretrained(M, trust_remote_code=True, torch_dtype=torch.float16).cuda().eval()
print("loaded",round(time.time()-t0,1),"vram",round(torch.cuda.memory_allocated()/1e9,2),flush=True)
@torch.inference_mode()
def encode(texts, batch=32, is_query=False, maxlen=512):
    outs=[]
    for i in range(0,len(texts),batch):
        chunk=texts[i:i+batch]
        if is_query:
            chunk=["Instruct: Given a browsing-semantic question, retrieve relevant video, post, or web evidence\nQuery: "+t for t in chunk]
        enc=tok(chunk,padding=True,truncation=True,max_length=maxlen,return_tensors="pt").to("cuda")
        h=model(**enc).last_hidden_state[:, -1]
        h=torch.nn.functional.normalize(h.float(),dim=-1)
        outs.append(h.cpu().numpy())
        if (i//batch)%10==0: print("enc",i,len(texts),flush=True)
    return np.concatenate(outs,axis=0).astype(np.float32)
t1=time.time()
D=encode([x["text"] for x in docs],batch=32,is_query=False)
print("docs encoded",D.shape,round(time.time()-t1,1),flush=True)
t2=time.time()
Q=encode([x["query"] for x in queries],batch=32,is_query=True)
print("queries encoded",Q.shape,round(time.time()-t2,1),flush=True)
# group docs by domain
by_dom={}
for j,x in enumerate(docs): by_dom.setdefault(x["domain"],[]).append(j)
topk={}
for qi,q in enumerate(queries):
    dom=q["domain"]; idxs=by_dom[dom]; sims=D[idxs] @ Q[qi]
    K=min(20,len(idxs)); order=np.argpartition(-sims,K-1)[:K]; order=order[np.argsort(-sims[order])]
    topk.setdefault(dom,{})[q["qid"]]=[{"doc_id":docs[idxs[j]]["doc_id"],"score":round(float(sims[j]),5)} for j in order]
out={"schema":"engawa_s15_dense_topk_v1","model":M,"n_docs":len(docs),"n_queries":len(queries),"doc_latency_s":round(t2-t1,1),"query_latency_s":round(time.time()-t2,1),"vram_peak_gb":round(torch.cuda.max_memory_allocated()/1e9,2),"topk":topk}
json.dump(out,open("/content/s15_dense_topk.json","w",encoding="utf-8"),ensure_ascii=False)
print("DONE",round(time.time()-t0,1),"vram peak",out["vram_peak_gb"],"json MB",round(os.path.getsize("/content/s15_dense_topk.json")/1e6,2),flush=True)
