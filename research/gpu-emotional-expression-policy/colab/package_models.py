import shutil, os, time
out = "/content/models_out_archive"
if os.path.exists(out + ".tar.gz"):
    os.remove(out + ".tar.gz")
shutil.make_archive(out, "gztar", root_dir="/content", base_dir="models_out")
size = os.path.getsize(out + ".tar.gz")
print("ARCHIVE", out + ".tar.gz", size, "bytes", round(size/1048576, 2), "MB", flush=True)
