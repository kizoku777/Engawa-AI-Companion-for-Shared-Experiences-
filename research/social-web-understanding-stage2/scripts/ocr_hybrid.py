import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
R=Path(r"C:\Users\junca\AppData\Local\Temp\opencode\sweb2-lab\research\social-web-understanding-stage2"); sys.path.insert(0,str(ROOT/"src"))
from stage2_eval import eval_ocr
screens=json.load(open(ROOT/"data"/"real_screens.json",encoding="utf-8")); refs=json.load(open(ROOT/"data"/"reference_screens.json",encoding="utf-8"))
old=json.load(open(ROOT/"results"/"ocr_old_rapidocr123.json",encoding="utf-8"))["files"]; new=json.load(open(ROOT/"results"/"ocr_modern_rapidocr310.json",encoding="utf-8"))["files"]
oldm={k:v["lines"] for k,v in old.items()}; newm={k:v["lines"] for k,v in new.items()}
dev=[s for s in screens if s["split"] in ("train","calib")]; test=[s for s in screens if s["split"]=="test"]
choose={}
lines_out=[]
for lang in ["ja","en","zh-Hant","zh-Hans"]:
    sub=[s for s in dev if s["language"]==lang]
    ev_o=eval_ocr(oldm,sub,refs,"old")["overall"]; ev_n=eval_ocr(newm,sub,refs,"new")["overall"]
    pick = "modern" if ev_n["line_f1"] >= ev_o["line_f1"] else "old"
    choose[lang]=pick
    lines_out.append(f"DEV {lang}: old CER={ev_o['cer']:.4f} lineF1={ev_o['line_f1']:.4f} tokF1={ev_o['token_f1']:.4f} | modern CER={ev_n['cer']:.4f} lineF1={ev_n['line_f1']:.4f} tokF1={ev_n['token_f1']:.4f} -> {pick}")
hybrid={}
for k in oldm:
    lang=next(s["language"] for s in screens if s["screen_id"]==k)
    hybrid[k]=newm[k] if choose[lang]=="modern" else oldm[k]
ev=eval_ocr(hybrid,screens,refs,"hybrid")
ev_test=eval_ocr(hybrid,test,refs,"hybrid_test")
out={"selection_on_train_calib":choose,"dev_comparison":lines_out,"overall":ev["overall"],"by_language":ev["by_language"],"test":ev_test["overall"],"test_by_language":ev_test["by_language"]}
(ROOT/"results"/"ocr_hybrid.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
lines_out.append(f"HYBRID all n={ev['overall']['n']} CER={ev['overall']['cer']:.4f} lineF1={ev['overall']['line_f1']:.4f} tokF1={ev['overall']['token_f1']:.4f}")
lines_out.append(f"HYBRID test n={ev_test['overall']['n']} CER={ev_test['overall']['cer']:.4f} lineF1={ev_test['overall']['line_f1']:.4f} tokF1={ev_test['overall']['token_f1']:.4f}")
for lang in ["ja","en","zh-Hant","zh-Hans"]:
    v=ev_test["by_language"].get(lang,{}); lines_out.append(f"  test {lang}: n={v.get('n')} CER={v.get('cer',0):.4f} lineF1={v.get('line_f1',0):.4f} tokF1={v.get('token_f1',0):.4f}")
(ROOT/"results"/"ocr_hybrid_summary.txt").write_text("\n".join(lines_out),encoding="utf-8"); print("done")
