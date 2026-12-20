import subprocess, sys, os, glob
libs=[]
for base in ['/usr/local/lib/python3.13/dist-packages/nvidia','/usr/local/lib/python3.12/dist-packages/nvidia']:
    libs += glob.glob(base+'/**/libcublas.so.12', recursive=True) + glob.glob(base+'/**/libcudnn.so.9', recursive=True)
if not any('libcublas.so.12' in x for x in libs):
    print('installing cuda12 libs', flush=True)
    r=subprocess.run([sys.executable,'-m','pip','install','-q','nvidia-cublas-cu12','nvidia-cudnn-cu12'],capture_output=True,text=True,timeout=600)
    print('pip', r.returncode, r.stderr[-200:], flush=True)
paths=set()
for base in ['/usr/local/lib/python3.13/dist-packages/nvidia']:
    for pat in ['**/libcublas.so.12','**/libcudnn.so.9','**/libcublasLt.so.12']:
        for p in glob.glob(base+'/'+pat, recursive=True): paths.add(os.path.dirname(p))
print('libpaths', sorted(paths), flush=True)
env=os.environ.copy(); env['LD_LIBRARY_PATH']=':'.join(sorted(paths))+':'+env.get('LD_LIBRARY_PATH','')
code = r'''
import sys, time, os, json, glob, wave, numpy as np, torch
from faster_whisper import WhisperModel
print("cuda", torch.cuda.get_device_name(0), flush=True)
model=WhisperModel("small.en", device="cuda", compute_type="float16", download_root="/content/whisper")
def load_wav(p):
    w=wave.open(p,'rb'); sr=w.getframerate(); n=w.getnframes(); ch=w.getnchannels(); raw=w.readframes(n); w.close()
    x=np.frombuffer(raw,dtype=np.int16).astype(np.float32)/32768.0
    if ch>1: x=x.reshape(-1,ch).mean(axis=1)
    return x, sr
files=sorted(glob.glob("/content/s15_audio/*.wav")); print("files", len(files), flush=True)
out={}; t0=time.time()
for i,f in enumerate(files):
    base=os.path.basename(f)[:-4]; t=time.time()
    try:
        x,sr=load_wav(f); dur=len(x)/sr
        segs,info=model.transcribe(x, language="en", beam_size=5, vad_filter=False, word_timestamps=False)
        rows=[{"start":round(float(s.start),2),"end":round(float(s.end),2),"text":s.text.strip()} for s in segs if s.text.strip()]
        out[base]={"duration":round(float(dur),2),"segments":rows,"elapsed_s":round(time.time()-t,1),"error":None}
    except Exception as e:
        out[base]={"duration":None,"segments":[],"elapsed_s":round(time.time()-t,1),"error":repr(e)}
    print("ASR", i+1, len(files), base, out[base]["duration"], len(out[base]["segments"]), out[base]["elapsed_s"], out[base]["error"], flush=True)
    json.dump({"model":"faster-whisper small.en fp16 (CTranslate2), numpy wav decode, VAD off","done":i+1,"total":len(files),"files":out},open("/content/s15_asr_small_en.json","w",encoding="utf-8"),ensure_ascii=False)
json.dump({"model":"faster-whisper small.en fp16 (CTranslate2), numpy wav decode, VAD off","done":len(files),"total":len(files),"elapsed_total_s":round(time.time()-t0,1),"files":out},open("/content/s15_asr_small_en.json","w",encoding="utf-8"),ensure_ascii=False)
print("DONE", round(time.time()-t0,1), flush=True)
'''
open('/content/s15_asr_inner.py','w',encoding='utf-8').write(code)
r=subprocess.run([sys.executable,'/content/s15_asr_inner.py'],env=env,timeout=840)
print('inner return', r.returncode, flush=True)
