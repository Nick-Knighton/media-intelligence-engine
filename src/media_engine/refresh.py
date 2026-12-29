"""One background refresh per local library server, shared across browser tabs."""
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock, Thread
import time
import tomllib

STAGES = (
    ("Scanning files", "restricted", "scan"),
    ("Building previews", "restricted", "preview"),
    ("Sampling video", "restricted", "sample"),
    ("Tagging video", "vision"),
    ("Visual search & wildlife", "intelligence"),
    ("Measuring quality", "restricted", "quality"),
    ("Writing shot notes", "cinema"),
    ("Preparing edit ranges", "editing"),
)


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
    env = dict(os.environ,PYTHONPATH=str(Path("src").resolve()),PYTHONIOENCODING="utf-8")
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

    def start(self):
        with self.lock:
            if self.state.running:
                return False
            self.state = State(True,0,"Starting",time.monotonic(),generation=self.state.generation+1)
            Thread(target=self.run,daemon=True).start()
            return True

    def run(self):
        started = self.state.started
        generation = self.state.generation
        try:
            for i,(title,*args) in enumerate(STAGES):
                label = f"{i+1}/{len(STAGES)} · {title}"
                self.state = State(True,i/len(STAGES),label,started,generation=generation)
                for done,total in command(*args):
                    fraction = min(done/total,1) if total else 0
                    info = f"{done}/{total}" if total else f"{done} checked"
                    self.state = State(True,(i+fraction)/len(STAGES),f"{label} · {info}",
                                       started,generation=generation)
        except Exception as exc:
            self.state = State(False,self.state.progress,label,started,str(exc) or "Worker failed",generation)
        else:
            self.state = State(False,1,"Refresh complete",started,generation=generation)


engine = Engine()
