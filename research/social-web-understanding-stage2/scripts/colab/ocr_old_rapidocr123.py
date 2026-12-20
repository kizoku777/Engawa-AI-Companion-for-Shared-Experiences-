import os, json, time, zipfile
from rapidocr_onnxruntime import RapidOCR
ZIP="/content/sweb2_real_screens.zip"; DIR="/content/sweb2_shots"; OUT="/content/sweb2_ocr_old.json"
os.makedirs(DIR, exist_ok=True)
with zipfile.ZipFile(ZIP) as z: z.extractall(DIR)
eng=RapidOCR(); files=sorted(f for f in os.listdir(DIR) if f.endswith(".jpg"))
res_all={}; t0=time.time()
for i,fn in enumerate(files):
    t=time.time()
    try:
        r,el=eng(os.path.join(DIR,fn))
        lines=[]
        if r:
            for item in r:
                box,text,score=item[0],item[1],item[2]
                xs=[float(p[0]) for p in box]; ys=[float(p[1]) for p in box]
                lines.append({"text":str(text),"bbox":[int(min(xs)),int(min(ys)),int(max(xs)-min(xs)),int(max(ys)-min(ys))],"score":float(score)})
        lines.sort(key=lambda l:(l["bbox"][1],l["bbox"][0]))
        res_all[fn[:-4]]={"lines":lines,"elapsed_s":time.time()-t,"error":None}
    except Exception as e:
        res_all[fn[:-4]]={"lines":[],"elapsed_s":time.time()-t,"error":repr(e)}
    print("progress",i+1,len(files),fn,len(res_all[fn[:-4]]["lines"]),round(time.time()-t,2),flush=True)
    if (i+1)%5==0:
        json.dump({"engine":"rapidocr_onnxruntime 1.2.3 (ch_PP-OCRv3 rec)","done":i+1,"total":len(files),"files":res_all},open(OUT,"w",encoding="utf-8"),ensure_ascii=False)
json.dump({"engine":"rapidocr_onnxruntime 1.2.3 (ch_PP-OCRv3 rec)","done":len(files),"total":len(files),"elapsed_total_s":time.time()-t0,"files":res_all},open(OUT,"w",encoding="utf-8"),ensure_ascii=False)
print("DONE",len(files),round(time.time()-t0,1),flush=True)
