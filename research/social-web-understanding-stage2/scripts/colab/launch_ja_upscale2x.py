import subprocess, sys, os
out="/content/sweb2_ocr_ja_upscale2x.json"
if os.path.exists(out): os.remove(out)
p=subprocess.Popen([sys.executable,"/content/sweb2_ja_upscale_colab.py"],stdout=open("/content/sweb2_ja_upscale.log","w"),stderr=subprocess.STDOUT,start_new_session=True)
print("launched",p.pid)
