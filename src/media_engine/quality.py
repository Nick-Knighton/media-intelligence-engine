"""Measure a small grayscale stream across the entire clip in the restricted worker."""
import os
import subprocess
from threading import Timer
import cv2
import numpy as np

REVISION = 1
HZ = 6


def measure(frame,previous,motion):
    sharp = float(cv2.Laplacian(frame,cv2.CV_32F).var())
    clipped = float(np.mean((frame<=4)|(frame>=251)))
    shift = None
    if previous is not None:
        pts = cv2.goodFeaturesToTrack(previous,100,.015,7)
        if pts is not None and len(pts)>=8:
            now,valid,error = cv2.calcOpticalFlowPyrLK(previous,frame,pts,None,maxLevel=2)
            good = (valid.ravel()==1)&(error.ravel()<24)
            if good.sum()>=8:
                shift = np.median((now-pts)[good].reshape(-1,2),axis=0)
    shake = float(np.linalg.norm(shift-motion)) if shift is not None and motion is not None else None
    return [round(sharp,2),round(clipped,4),round(shake,2) if shake is not None else None],shift


def extract(exe,path,item):
    stream = item["video"]
    w,h = stream["width"],stream["height"]
    if (w<h)!=(item["orientation"]=="Vertical"):
        w,h = h,w
    width,height = [max(2,round(320*n/max(w,h))) for n in (w,h)]
    args = [str(exe),"-nostdin","-xerror","-v","error","-protocol_whitelist","file",
            "-format_whitelist","mov,matroska,webm,avi,mpegts,mxf,mpeg,asf","-i",str(path),
            "-map",f"0:{int(stream['stream_index'])}","-an","-sn","-dn",
            "-vf",f"setpts=PTS-STARTPTS,fps={HZ}:round=up,scale={width}:{height}:flags=area,format=gray",
            "-f","rawvideo","pipe:1"]
    previous = motion = None
    rows = []
    with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
            env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","WINDIR")}) as proc:
        timer = Timer(max(180,item["duration_us"]/250000),proc.kill)
        timer.start()
        try:
            while raw:=proc.stdout.read(width*height):
                frame = np.frombuffer(raw,np.uint8).reshape(height,width)
                metrics,motion = measure(frame,previous,motion)
                rows.append(metrics)
                previous = frame
            if proc.wait() or not rows:
                raise ValueError("Incomplete quality analysis")
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
    return dict(hz=HZ,rows=rows)
