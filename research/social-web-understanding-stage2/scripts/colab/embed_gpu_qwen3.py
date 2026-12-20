import json, time, torch, numpy as np
from transformers import AutoTokenizer, AutoModel
MODEL="Qwen/Qwen3-Embedding-0.6B"
d=json.load(open("/content/sweb2_embed_inputs.json",encoding="utf-8"))
docs=d["docs"]; queries=d["queries"]; ids=list(docs.keys()); qids=list(queries.keys())
print("device", torch.cuda.get_device_name(0), "docs", len(ids), flush=True)
t0=time.time()
tok=AutoTokenizer.from_pretrained(MODEL, trust_remote_code=True)
model=AutoModel.from_pretrained(MODEL, trust_remote_code=True, torch_dtype=torch.float16).cuda().eval()
print("loaded", round(time.time()-t0,1), "vram", round(torch.cuda.memory_allocated()/1e9,2), flush=True)
@torch.inference_mode()
def encode(texts, batch=16, is_query=False, maxlen=512):
    outs=[]
    for i in range(0,len(texts),batch):
        chunk=texts[i:i+batch]
        if is_query:
            chunk=["Instruct: Given a user browsing question, retrieve relevant previously seen screens\nQuery: "+t for t in chunk]
        enc=tok(chunk, padding=True, truncation=True, max_length=maxlen, return_tensors="pt").to("cuda")
        h=model(**enc).last_hidden_state[:, -1]
        h=torch.nn.functional.normalize(h.float(), dim=-1)
        outs.append(h.cpu().numpy())
    return np.concatenate(outs, axis=0)
t1=time.time()
D=encode([docs[k] for k in ids], batch=12)
Q=encode([queries[k] for k in qids], batch=12, is_query=True)
print("encoded", D.shape, Q.shape, "s", round(time.time()-t1,1), flush=True)
sim=Q @ D.T
out={"model":MODEL,"doc_ids":ids,"query_ids":qids,"topk":{},"latency_encode_s":round(time.time()-t1,1),"vram_gb":round(torch.cuda.max_memory_allocated()/1e9,2)}
for qi,k in enumerate(qids):
    row=sim[qi]
    order=np.argsort(-row)[:20]
    out["topk"][k]=[{"screen_id":ids[j],"score":float(row[j])} for j in order if ids[j]!=k][:10]
json.dump(out,open("/content/sweb2_embed_results.json","w",encoding="utf-8"),ensure_ascii=False)
print("DONE embed", len(qids), "elapsed", round(time.time()-t0,1), flush=True)
