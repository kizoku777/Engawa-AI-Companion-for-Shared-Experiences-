import subprocess, sys, os, shutil
cfg=os.environ.get("TEACHER_CFG","/content/sweb2_teacher_config.json")
# launcher is called after config is uploaded to /content/sweb2_teacher_config.json
log=open("/content/sweb2_teacher_run.log","w")
p=subprocess.Popen([sys.executable,"/content/sweb2_teacher_gpu_colab.py"],stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
print("launched",p.pid)
