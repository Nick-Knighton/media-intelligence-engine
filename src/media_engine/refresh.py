"""One background refresh per local library server, shared across browser tabs."""
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock, Thread
import time
import tomllib
import uuid
from . import management,jobs
from contextvars import ContextVar
job_env=ContextVar("job_env",default={})

STAGES = (
    ("Scanning files", "restricted", "scan"),
    ("Building previews", "restricted", "preview"),
    ("Sampling video", "restricted", "sample"),
    ("Tagging video", "vision"),
    ("Visual search & wildlife", "intelligence"),
    ("Talking head check","restricted","speech"),
    ("Measuring quality", "restricted", "quality"),
    ("Writing shot notes", "cinema"),
    ("Preparing edit ranges", "editing"),
)


EXTRA=(("Wildlife tracks","field"),("Motion review","motion"))
PHOTO=(("Rating photos","photo_ai"),)
BEST=STAGES[:4]+PHOTO+STAGES[4:]+EXTRA+(("Comparing 9:16 crops","reframe"),)
PRESETS={"Best":BEST,"Photos only":PHOTO+(("Photo search & wildlife","intelligence","--photos-only"),),
         "Standard":STAGES,"Basic":STAGES[:2],"Deep":STAGES+EXTRA,
         "Vertical composition":(("Comparing 9:16 crops","reframe"),),
         "Search & wildlife":STAGES[4:5],"Talking heads":STAGES[5:6],
         "Edit analysis":STAGES[6:],"Wildlife tracks":EXTRA[:1],"Motion review":EXTRA[1:],
         "Tagging":STAGES[3:4],"Scene detection":(("Detecting cuts","restricted","scenes"),)}


REFERENCE=STAGES[:2]+PRESETS["Scene detection"]+STAGES[2:3]
PRESETS["Reference index"]=REFERENCE
PRESETS["Reference analysis"]=REFERENCE+(("Describing creative assets","creative"),)


@dataclass(frozen=True)
class State:
    running: bool = False
    progress: float = 0
    label: str = "Ready"
    started: float = 0
    error: str = ""
    generation: int = 0


def configured():
    cfg = tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))
    return bool(cfg.get("refresh",{}).get("source"))


def command(module,*args):
    env = dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[1]),PYTHONIOENCODING="utf-8")
    env.update(job_env.get())
    with subprocess.Popen([sys.executable,"-B","-u","-m","media_engine."+module,*args],
                          env=env, stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,encoding="utf8",errors="replace",
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        last = ""
        for line in proc.stdout:
            fields = line.split()
            if len(fields)==3 and fields[0]=="ENGINE_PROGRESS" and all(s.isdecimal() for s in fields[1:]):
                yield int(fields[1]),int(fields[2])
            elif line.strip():
                last = line.strip()[:250]
        if proc.wait():
            raise RuntimeError(last or "Worker stopped unexpectedly")


class Engine:
    def __init__(self):
        self.lock = Lock()
        self.state = State()

        self.work=None
        self.action=""
        self.eta=""
        self.ident=""
        self.queue=[]

    def control(self,action):
        if self.work and self.state.running:
            self.action=action
            management.put(self.work,"control",dict(id=self.ident,action=action))

    def start(self,index=0,sources=(0,),preset="Best",when=0,quiet=False,resume=None):
        with self.lock:
            if self.state.running:
                return False
            self.state = State(True,0,"Starting",time.monotonic(),generation=self.state.generation+1)
            self.action=self.eta=""
            self.ident=uuid.uuid4().hex
            self.work=None
            self.queue=[]
            Thread(target=self.batch,args=(index,sources,preset,when,quiet,resume),daemon=True).start()
            return True

    def batch(self,index,sources,preset,when,quiet,resume):
        try:
            self.work=management.folder(index)
            self.control("")
            ordered=management.roots(index)
            plan=resume or [[ordered[sid],*stage] for sid in sources for stage in PRESETS[preset]]
            if not plan:
                raise ValueError("Choose a source first")
            self.run(plan,index,when,quiet)
        except Exception as exc:
            self.state=State(False,0,"Queue",error=str(exc),generation=self.state.generation)

    def run(self,plan=None,index=0,when=0,quiet=False):
        started = self.state.started
        generation = self.state.generation
        steps=plan or [["",*s] for s in STAGES]
        label="Starting"
        try:
            for i,(source,title,*args) in enumerate(steps):
                if plan:
                    self.queue=plan[i:]
                    management.put(self.work,"pending",self.queue)
                    if not any((title,*args) in choices for choices in PRESETS.values()):
                        raise ValueError("Unknown job")
                    while time.time()<when or self.action=="pause":
                        if self.action=="cancel":
                            break
                        self.state=State(True,i/len(steps),"Scheduled" if time.time()<when else "Paused",
                                         started,generation=generation)
                        time.sleep(.5)
                    if self.action=="cancel":
                        raise RuntimeError("Cancelled")
                    sid=management.roots(index).index(source)
                    env=dict(MIE_LIBRARY=str(index),MIE_SOURCE=str(sid),MIE_JOB=self.ident,
                             MIE_CONTROL_WORK=str(self.work),MIE_ROOT=source)
                    model=management.read(self.work,"model",{})
                    if model.get("name") and args[0] in ("vision","cinema","photo_ai","reframe"):
                        env["MIE_MODEL"]=model.get("notes",model["name"]) if args[0]=="cinema" else model["name"]
                        if model.get("hint"):
                            env["MIE_HINT"]="\n"+model["hint"]
                    if quiet:
                        env.update(OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1",MIE_QUIET="1")
                    job_env.set(env)
                step_start=time.monotonic()
                self.eta=""
                label = f"{i+1}/{len(steps)} · {title}"
                self.state = State(True,i/len(steps),label,started,generation=generation)
                for done,total in command(*args):
                    fraction = min(done/total,1) if total else 0
                    if total and done:
                        self.eta=f"About {int((time.monotonic()-step_start)*(total-done)/done)}s left in stage"
                    info = f"{done}/{total}" if total else f"{done} checked"
                    self.state = State(True,(i+fraction)/len(steps),f"{label} · {info}",
                                       started,generation=generation)
                if plan:
                    jobs.record(self.work,dict(stage=title,source=source,status="Complete",
                                seconds=round(time.monotonic()-step_start,1),time=int(time.time())))
            if plan:
                management.put(self.work,"pending",[])
                self.queue=[]
        except Exception as exc:
            if plan:
                if self.action=="cancel":
                    management.put(self.work,"pending",[])
                    self.queue=[]
                    exc=RuntimeError("Cancelled. Completed items are cached.")
                jobs.record(self.work,dict(stage=label,status="Stopped",time=int(time.time()),error=str(exc)))
            self.state = State(False,self.state.progress,label,started,str(exc) or "Worker failed",generation)
        else:
            self.state = State(False,1,"Refresh complete",started,generation=generation)


engine = Engine()
