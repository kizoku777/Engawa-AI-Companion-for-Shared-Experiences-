import os, json, time, zipfile, numpy as np
from PIL import Image
from rapidocr import RapidOCR, OCRVersion, ModelType, LangRec
ZIP="/content/sweb2_real_screens.zip"; DIR="/content/sweb2_shots"; OUT="/content/sweb2_ocr_ja_upscale2x.json"
IDS=json.load(open("/content/ja_screen_ids.json",encoding="utf-8"))
os.makedirs(DIR, exist_ok=True)
if not os.path.exists(os.path.join(DIR, IDS[0]+".jpg")):
    with zipfile.ZipFile(ZIP) as z: z.extractall(DIR)
eng=RapidOCR(params={"Rec.lang_type":LangRec.JAPAN,"Rec.ocr_version":OCRVersion.PPOCRV4,"Rec.model_type":ModelType.MOBILE,"Global.log_level":"error"})
res_all={}; t0=time.time()
for i,sid in enumerate(IDS):
    img=Image.open(os.path.join(DIR,sid+".jpg")).convert("RGB")
    w,h=img.size; im2=img.resize((w*2,h*2), Image.LANCZOS)
    t=time.time()
    try:
        r=eng(np.array(im2)); txts=list(getattr(r,"txts",None) or []); boxes=getattr(r,"boxes",None); scores=getattr(r,"scores",None)
        lines=[]
        if boxes is not None and txts:
            for j,text in enumerate(txts):
                box=boxes[j]; xs=[float(p[0])/2 for p in box]; ys=[float(p[1])/2 for p in box]
                sc=float(scores[j]) if scores is not None else 0.9
                lines.append({"text":str(text),"bbox":[int(min(xs)),int(min(ys)),int(max(xs)-min(xs)),int(max(ys)-min(ys))],"score":sc})
        lines.sort(key=lambda l:(l["bbox"][1],l["bbox"][0]))
        res_all[sid]={"lines":lines,"elapsed_s":time.time()-t,"error":None,"preprocess":"2x_upscale_lanczos"}
    except Exception as e:
        res_all[sid]={"lines":[],"elapsed_s":time.time()-t,"error":repr(e),"preprocess":"2x_upscale_lanczos"}
    print("progress",i+1,len(IDS),sid,len(res_all[sid]["lines"]),round(time.time()-t,2),flush=True)
    if (i+1)%5==0:
        json.dump({"engine":"RapidOCR 3.10.1 japan PP-OCRv4 mobile + 2x Lanczos upscale","done":i+1,"total":len(IDS),"files":res_all},open(OUT,"w",encoding="utf-8"),ensure_ascii=False)
json.dump({"engine":"RapidOCR 3.10.1 japan PP-OCRv4 mobile + 2x Lanczos upscale","done":len(IDS),"total":len(IDS),"elapsed_total_s":time.time()-t0,"files":res_all},open(OUT,"w",encoding="utf-8"),ensure_ascii=False)
print("DONE",len(IDS),round(time.time()-t0,1),flush=True)
