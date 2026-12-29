"""Refine the primary animal's center on the existing silent proxy only."""
import os
import subprocess
import cv2
import numpy as np
from . import library,management,safety
from pathlib import Path

WIDTH,HEIGHT,HZ=256,144,4


def frames(blob):
    exe=safety.local(Path(management.settings()["ffprobe"]).with_name("ffmpeg.exe"))
    args=[str(exe),"-nostdin","-v","error","-protocol_whitelist","pipe","-format_whitelist","mov",
          "-i","pipe:0","-an","-t","30","-vf",f"fps={HZ},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
          f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,format=gray","-f","rawvideo","pipe:1"]
    result=subprocess.run(args,input=blob,capture_output=True,timeout=60,
                          env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","WINDIR")})
    if result.returncode or not result.stdout:
        return []
    return np.frombuffer(result.stdout,np.uint8).reshape(-1,HEIGHT,WIDTH)


def follow(images,samples):
    seeds={}
    for sample in samples:
        i=round(sample["us"]*HZ/1e6)
        if i<len(images):
            seeds[i]=max(sample["subjects"],key=lambda obj:
                         (obj["box"][2]-obj["box"][0])*(obj["box"][3]-obj["box"][1]),default=None)
    points=[]
    active=None
    for i,img in enumerate(images):
        if i in seeds:
            active=seeds[i]
            if active:
                start=i
                x,y,r,b=active["box"]
                cx,cy=(x+r)*WIDTH/2000,(y+b)*HEIGHT/2000
                w,h=(r-x)*WIDTH/1000,(b-y)*HEIGHT/1000
        elif active:
            if i-start>HZ*3:
                active=None
                continue
            mask=np.zeros_like(img)
            cv2.rectangle(mask,(int(cx-w*.35),int(cy-h*.35)),(int(cx+w*.35),int(cy+h*.35)),255,-1)
            prev=images[i-1]
            pts=cv2.goodFeaturesToTrack(prev,40,.02,3,mask=mask)
            if pts is None or len(pts)<4:
                active=None
                continue
            dst,valid,error=cv2.calcOpticalFlowPyrLK(prev,img,pts,None,maxLevel=2)
            delta=(dst-pts)[(valid.ravel()==1)&(error.ravel()<18)].reshape(-1,2)
            if len(delta)<4:
                active=None
                continue
            dx,dy=np.median(delta,axis=0)
            if np.hypot(dx,dy)>WIDTH*.2:
                active=None
                continue
            cx+=float(dx)
            cy+=float(dy)
        if active:
            if not (0<=cx<=WIDTH and 0<=cy<=HEIGHT):
                active=None
                continue
            edge=(cx-w/2<2 or cx+w/2>WIDTH-2 or cy-h/2<2 or cy+h/2>HEIGHT-2)
            points.append([i/HZ,active["track"],round(cx/WIDTH,3),round(cy/HEIGHT,3),int(edge)])
    return points


def refine(work,a):
    blob=library.movie(work,a["sha256"])
    return follow(frames(blob),a["field"]["samples"]) if blob else []
