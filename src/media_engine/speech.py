"""Local narration gate and streaming transcription inside the restricted worker."""
from functools import lru_cache
import json
import os
from pathlib import Path
import subprocess
from threading import Timer
import tomllib
import cv2
import numpy as np
from . import safety,library
from .hashing import sha256

PROFILE = "yunet-3cc26e7f-whisper-tiny-d90ca5fe-v1"


def models():
    cfg=tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))
    return safety.local(Path(cfg["vision"]["models"]).parent)


@lru_cache(maxsize=1)
def detector():
    path=safety.local(models()/"YuNet"/"face_detection_yunet_2023mar.onnx")
    return cv2.FaceDetectorYN.create(str(path),"",(768,432),.91,.3,50)


def large_face(data):
    image=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    h,w=image.shape[:2]
    network=detector()
    network.setInputSize((w,h))
    _,faces=network.detect(image)
    return faces is not None and any(face[3]>=.45*h and face[2]*face[3]>=.08*w*h for face in faces)


def qualifies(hits,total):
    return hits>=2 and hits*2>total


@lru_cache(maxsize=1)
def whisper():
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
    from faster_whisper import WhisperModel
    return WhisperModel(str(safety.local(models()/"WhisperTiny")),device="cpu",compute_type="int8",
                        cpu_threads=4,local_files_only=True)


def transcribe(exe,path,duration):
    cmd=[str(exe),"-nostdin","-v","error","-xerror","-protocol_whitelist","file",
         "-format_whitelist","mov,matroska,webm,avi,mpegts,mxf,mpeg,asf","-i",str(path),
         "-map","0:a:0","-vn","-sn","-dn","-ac","1","-ar","16000","-f","s16le","pipe:1"]
    result=[]
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          env={k:v for k,v in os.environ.items() if k in ("WINDIR","SYSTEMROOT")}) as p:
        timer=Timer(max(300,4*duration/1e6),p.kill)
        timer.start()
        offset=0
        try:
            while chunk:=p.stdout.read(16000*2*30):
                audio=np.frombuffer(chunk,"<i2").astype(np.float32)/32768
                if len(audio)>=4000:
                    segments,_=whisper().transcribe(audio,vad_filter=True,beam_size=1,
                        condition_on_previous_text=False,temperature=0)
                    for seg in segments:
                        if seg.text.strip() and seg.no_speech_prob<.6 and seg.avg_logprob>-1:
                            result.append(dict(start=round(offset+seg.start,2),end=round(offset+seg.end,2),
                                               text=seg.text.strip()))
                offset+=len(audio)/16000
            if p.wait():
                raise ValueError("Audio decoding failed")
        finally:
            timer.cancel()
            if p.poll() is None:
                p.kill()
    return result


def analyze(a,frames,decode):
    hits=sum(bool(large_face(f["jpeg"])) for f in frames)
    eligible=qualifies(hits,len(frames)) and any(s["stream_type"]=="audio" for s in a["streams"])
    segments=decode() if eligible else []
    return dict(hits=hits,total=len(frames),opened=eligible,segments=segments,talking_head=bool(segments))


def run(db,root,work,exe):
    root,work=safety.validate(root,work)
    exe=safety.local(exe)
    if exe.name.lower()!="ffmpeg.exe" or exe.is_relative_to(root):
        raise ValueError("Expected external FFmpeg")
    db.execute("""CREATE TABLE IF NOT EXISTS speech_runs(
        sample_id INTEGER REFERENCES sample_sets(id),profile TEXT,data TEXT,PRIMARY KEY(sample_id,profile))""")
    items=[a for a in library.snapshot(work)[0] if a.get("visual")]
    opened=0
    checked=0
    for i,a in enumerate(items):
        from .jobs import checkpoint
        checkpoint(i,len(items))
        sid=a["visual"]["sample_id"]
        paths=[Path(l["absolute_path"]) for l in a["locations"] if Path(l["absolute_path"]).is_relative_to(root)]
        if not paths or db.execute("SELECT 1 FROM speech_runs WHERE sample_id=? AND profile=?",
                                   (sid,PROFILE)).fetchone():
            continue
        def decode():
            path=safety.local(paths[0])
            if not path.is_relative_to(root):
                raise ValueError("Outside source")
            safety.require_readonly(path)
            with safety.open_media(path) as handle:
                if sha256(handle)!=a["sha256"]:
                    raise ValueError("Content changed")
                return transcribe(exe,path,a["duration_us"])
        data=analyze(a,library.sample_list(work,sid),decode)
        with db:
            db.execute("INSERT INTO speech_runs VALUES(?,?,?)",(sid,PROFILE,json.dumps(data)))
        checked+=1
        opened+=int(data["opened"])
    print("Face checks",checked,"Audio streams opened",opened)
