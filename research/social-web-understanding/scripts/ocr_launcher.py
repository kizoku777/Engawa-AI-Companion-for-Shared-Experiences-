import subprocess, sys, os, time
out_log = "/content/swu_ocr_run.log"
if os.path.exists("/content/swu_ocr_results.json"):
    os.remove("/content/swu_ocr_results.json")
log = open(out_log, "w")
p = subprocess.Popen([sys.executable, "/content/swu_ocr_colab.py"], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
print("launched", p.pid, "exe", sys.executable)
