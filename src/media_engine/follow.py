"""Explicit short-range 9:16 crop tracking. The restricted child returns coordinates only."""
import json
import os
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np

from . import config,library,management,safety
from .hashing import sha256

HZ=24


def follow(images,seed,position,extent,axis):
    """Track visible texture in the center of the chosen crop in both directions."""
    length=images.shape[2-axis]
    center=extent/2+position*(1-extent)
    positions={seed:position}
    for direction in (1,-1):
        mask=np.zeros(images.shape[1:],np.uint8)
        lo,hi=int((center-extent*.3)*length),int((center+extent*.3)*length)
        if axis==0:
            mask[:,lo:hi]=255
        else:
            mask[lo:hi,:]=255
        pts=cv2.goodFeaturesToTrack(images[seed],100,.015,4,mask=mask)
        offset=0
        for i in range(seed+direction,len(images) if direction>0 else -1,direction):
            if pts is None or len(pts)<6:
                break
            prev=images[i-direction]
            current=images[i]
            dst,valid,err=cv2.calcOpticalFlowPyrLK(prev,current,pts,None,maxLevel=2)
            back,ok,_=cv2.calcOpticalFlowPyrLK(current,prev,dst,None,maxLevel=2)
            keep=(valid[:,0]==1)&(ok[:,0]==1)&(err[:,0]<20)&(np.linalg.norm(back-pts,axis=2)[:,0]<1.5)
            if keep.sum()<6:
                break
            delta=(dst-pts)[keep,0,axis]
            dx=float(np.median(delta))
            if abs(dx)>.15*length or np.median(abs(delta-dx))>5:
                break
            offset+=dx
            positions[i]=max(0,min(1,position+offset/(length*(1-extent))))
            pts=dst[keep]
    indices=sorted(positions)
    return [(i,round(float(np.mean([positions[j] for j in range(i-3,i+4) if j in positions])),5))
            for i in indices]


def worker(source,request):
    from . import reframe
    root,db,probe=config.load(source)
    work=db.parent.parent
    exe=safety.local(probe.with_name("ffmpeg.exe"))
    if exe.is_relative_to(root):
        raise ValueError("Expected external FFmpeg")
    a=next(item for item in library.snapshot(work)[0] if item["sha256"]==request["sha256"])
    start,end,seed,p=(request[k] for k in ("start","end","seed","position"))
    if not (0<=start<=seed<end<=a["duration_us"] and end-start<=10000000 and 0<=p<=1):
        raise ValueError("Invalid range")
    src=next(Path(l["absolute_path"]) for l in a["locations"]
             if Path(l["absolute_path"]).is_relative_to(root) and l["status"]=="available")
    src=safety.local(src)
    if not src.is_relative_to(root):
        raise ValueError("Outside selected source")
    safety.require_readonly(src)
    ratio=reframe.aspect(a)
    w,h=max(2,round(448*min(1,ratio))),max(2,round(448*min(1,1/ratio)))
    extent=min(reframe.geometry(a))
    if extent>=.999:
        raise ValueError("No available crop travel")
    with safety.open_media(src) as handle:
        if sha256(handle)!=a["sha256"]:
            raise ValueError("Source changed. Refresh the library.")
        args=[str(exe),"-nostdin","-v","error","-xerror","-protocol_whitelist","file",
              "-format_whitelist","mov,matroska,webm,avi,mpegts,mxf,mpeg,asf",
              "-ss",str(start/1e6),"-i",str(src),"-map",f"0:{int(a['video']['stream_index'])}",
              "-an","-sn","-dn","-t",str((end-start)/1e6),"-frames:v",str(10*HZ),
              "-vf",f"fps={HZ},scale={w}:{h},format=gray","-f","rawvideo","pipe:1"]
        raw=subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,timeout=120,check=True,
            env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","WINDIR")}).stdout
    frames=np.frombuffer(raw,np.uint8).reshape(-1,h,w)
    if len(frames)<2:
        raise ValueError("Not enough frames")
    idx=min(len(frames)-1,round((seed-start)*HZ/1e6))
    path=follow(frames,idx,p,extent,int(ratio<9/16))
    if len(path)<2:
        raise ValueError("Insufficient stable features")
    return dict(start_us=start,end_us=end,seed_us=seed,seed_position=p,hz=HZ,
                complete=len(path)==len(frames) and len(frames)>=round((end-start)*HZ/1e6),
                points=[[start+round(i*1e6/HZ),pos] for i,pos in path])


def request_path(index,a,start,end,seed,p):
    source=next((i for i,root in enumerate(management.roots(index)) if Path(root).is_dir()
                 and any(Path(l["absolute_path"]).is_relative_to(root) and l["status"]=="available"
                         for l in a["locations"])),None)
    if source is None:
        raise ValueError("Reconnect the original drive to track a range.")
    req=dict(sha256=a["sha256"],start=start,end=end,seed=seed,position=p)
    result=subprocess.run([sys.executable,"-B","-m","media_engine.restricted","follow"],
        stdin=subprocess.DEVNULL,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,
        env=dict(os.environ,MIE_LIBRARY=str(index),MIE_SOURCE=str(source),MIE_FOLLOW=json.dumps(req),
                 PYTHONPATH=str(Path("src").resolve()),PYTHONIOENCODING="utf-8"))
    if result.returncode:
        raise ValueError("Tracking stopped. Check source access, content hash and visible texture.")
    return json.loads(result.stdout.decode("utf8").strip().splitlines()[-1])
