"""Processing control shared with local workers."""
import os
import time
from pathlib import Path
from . import management


def checkpoint(done,total):
    print("ENGINE_PROGRESS",done,total,flush=True)
    if not os.getenv("MIE_JOB"):
        return
    work=Path(os.environ["MIE_CONTROL_WORK"])
    while True:
        state=management.read(work,"control",{})
        if state.get("id")!=os.environ["MIE_JOB"] or state.get("action")=="cancel":
            raise SystemExit("Cancelled at item boundary")
        if state.get("action")!="pause":
            return
        time.sleep(.5)


def record(work,entry):
    management.put(work,"history",[entry,*management.read(work,"history",[])[:49]])


def metrics():
    import psutil
    data={"CPU":f"{psutil.cpu_percent()}%","RAM":f"{psutil.virtual_memory().percent}%"}
    import subprocess
    exe=Path(os.environ["SystemRoot"])/"System32"/"nvidia-smi.exe"
    if exe.is_file():
        try:
            out=subprocess.check_output([str(exe),"--query-gpu=utilization.gpu","--format=csv,noheader,nounits"],
                timeout=2,creationflags=subprocess.CREATE_NO_WINDOW,text=True)
            data["GPU"]=out.splitlines()[0]+"%"
        except (OSError,IndexError,subprocess.SubprocessError):
            pass
    return data
