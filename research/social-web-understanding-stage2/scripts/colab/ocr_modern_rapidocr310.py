import os, json, time, zipfile
from rapidocr import RapidOCR, OCRVersion, ModelType, LangRec
ZIP="/content/sweb2_real_screens.zip"; DIR="/content/sweb2_shots"; OUT="/content/sweb2_ocr_modern.json"
LANGMAP=json.load(open("/content/ocr_lang_map.json",encoding="utf-8"))
os.makedirs(DIR, exist_ok=True)
with zipfile.ZipFile(ZIP) as z: z.extractall(DIR)
def mk(lang,ver,mt=ModelType.MOBILE):
    return RapidOCR(params={"Rec.lang_type":lang,"Rec.ocr_version":ver,"Rec.model_type":mt,"Global.log_level":"error"})
engines={
 "ja": mk(LangRec.JAPAN, OCRVersion.PPOCRV4),
 "zh-Hant": mk(LangRec.CHINESE_CHT, OCRVersion.PPOCRV4),
 "zh-Hans": mk(LangRec.CH, OCRVersion.PPOCRV5),
 "en": mk(LangRec.EN, OCRVersion.PPOCRV5),
}
files=sorted(f for f in os.listdir(DIR) if f.endswith(".jpg"))
res_all={}; t0=time.time()
for i,fn in enumerate(files):
    sid=fn[:-4]; lang=LANGMAP.get(sid,"en"); eng=engines.get(lang,engines["en"])
    t=time.time()
    try:
        r=eng(os.path.join(DIR,fn))
        txts=list(getattr(r,"txts",None) or []); boxes=getattr(r,"boxes",None); scores=getattr(r,"scores",None)
        lines=[]
        if boxes is not None and txts:
            for j,text in enumerate(txts):
                box=boxes[j]; xs=[float(p[0]) for p in box]; ys=[float(p[1]) for p in box]
                sc=float(scores[j]) if scores is not None else 0.9
                lines.append({"text":str(text),"bbox":[int(min(xs)),int(min(ys)),int(max(xs)-min(xs)),int(max(ys)-min(ys))],"score":sc})
        lines.sort(key=lambda l:(l["bbox"][1],l["bbox"][0]))
        res_all[sid]={"lines":lines,"elapsed_s":time.time()-t,"lang_model":lang,"error":None}
    except Exception as e:
        res_all[sid]={"lines":[],"elapsed_s":time.time()-t,"lang_model":lang,"error":repr(e)}
    print("progress",i+1,len(files),fn,lang,len(res_all[sid]["lines"]),round(time.time()-t,2),flush=True)
    if (i+1)%5==0:
        json.dump({"engine":"RapidOCR 3.10.1 lang-specific PP-OCRv4/v5 ONNX","done":i+1,"total":len(files),"files":res_all},open(OUT,"w",encoding="utf-8"),ensure_ascii=False)
json.dump({"engine":"RapidOCR 3.10.1 lang-specific PP-OCRv4/v5 ONNX","done":len(files),"total":len(files),"elapsed_total_s":time.time()-t0,"files":res_all},open(OUT,"w",encoding="utf-8"),ensure_ascii=False)
print("DONE",len(files),round(time.time()-t0,1),flush=True)
