import subprocess, sys, os, zipfile, glob, json, time, torch
for pkg in ["accelerate"]:
    r=subprocess.run([sys.executable,"-m","pip","install","-q",pkg],capture_output=True,text=True,timeout=300)
    print("pip",pkg,r.returncode,flush=True)
try:
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    import transformers; print("transformers", transformers.__version__)
except Exception as e:
    print("upgrade transformers", repr(e)[:120], flush=True)
    r=subprocess.run([sys.executable,"-m","pip","install","-q","-U","transformers","torchvision"],capture_output=True,text=True,timeout=600)
    print("pip tf",r.returncode,r.stderr[-200:],flush=True)
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    import transformers; print("transformers now", transformers.__version__)
from PIL import Image
print("torch",torch.__version__,"cuda",torch.cuda.is_available(),torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,flush=True)
os.makedirs("/content/s15_keyframes",exist_ok=True)
with zipfile.ZipFile("/content/s15_keyframes.zip") as z: z.extractall("/content/s15_keyframes")
t0=time.time(); M="Qwen/Qwen3-VL-2B-Instruct"
model=Qwen3VLForConditionalGeneration.from_pretrained(M,torch_dtype=torch.float16,device_map="auto",attn_implementation="sdpa",low_cpu_mem_usage=True)
proc=AutoProcessor.from_pretrained(M); model.eval()
print("loaded",round(time.time()-t0,1),"vram",round(torch.cuda.max_memory_allocated()/1e9,2),flush=True)
files=sorted(glob.glob("/content/s15_keyframes/**/*.jpg",recursive=True)); print("images",len(files),flush=True)
out={}
prompt="This is a frame from a NASA public video. Describe only what is visible in one or two factual sentences: setting, main objects, people or spacecraft, graphics and visible text. Do not guess unseen context or add facts not visible."
for i,f in enumerate(files):
    t=time.time(); rel=os.path.relpath(f,"/content/s15_keyframes")
    img=Image.open(f).convert("RGB")
    msgs=[{"role":"user","content":[{"type":"image"},{"type":"text","text":prompt}]}]
    text=proc.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True)
    ins=proc(text=[text],images=[img],return_tensors="pt")
    ins={k:(v.to(model.device) if torch.is_tensor(v) else v) for k,v in ins.items()}
    try:
        with torch.inference_mode():
            gen=model.generate(**ins,max_new_tokens=70,do_sample=False)
        cap=proc.decode(gen[0][ins["input_ids"].shape[1]:],skip_special_tokens=True).strip()
        out[rel]={"caption":cap,"elapsed_s":round(time.time()-t,2),"error":None}
    except Exception as e:
        out[rel]={"caption":"","elapsed_s":round(time.time()-t,2),"error":repr(e)}
    print("CAP",i+1,len(files),rel,round(time.time()-t,1),out[rel]["caption"][:120],flush=True)
    json.dump({"model":M,"done":i+1,"total":len(files),"files":out},open("/content/s15_frame_captions.json","w",encoding="utf-8"),ensure_ascii=False)
json.dump({"model":M,"done":len(files),"total":len(files),"elapsed_total_s":round(time.time()-t0,1),"files":out},open("/content/s15_frame_captions.json","w",encoding="utf-8"),ensure_ascii=False)
print("DONE",round(time.time()-t0,1),flush=True)
