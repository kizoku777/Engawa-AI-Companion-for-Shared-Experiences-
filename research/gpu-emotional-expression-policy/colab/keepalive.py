import time, os, json
try:
    import torch
    gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"
except Exception:
    gpu = "unknown"
def info(pidfile, files):
    pid = open(pidfile).read().strip() if os.path.exists(pidfile) else "-"
    counts = {}
    for f in files:
        if os.path.exists(f):
            n = 0
            with open(f, encoding="utf-8") as fh:
                for _ in fh:
                    n += 1
            counts[os.path.basename(f)] = n
    return pid, counts
p1 = info("/content/pilot.pid", ["/content/teacher_outputs_pilot.jsonl"])
p2 = info("/content/expansion.pid", ["/content/teacher_outputs_gold.jsonl", "/content/teacher_outputs_expanded.jsonl", "/content/teacher_outputs_sarashina80.jsonl"])
print("KEEPALIVE", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "gpu", gpu, "pilot", p1, "expansion", p2, flush=True)
