"""9:16 geometry and optional local comparison of actual crops of cached frames."""
import base64
from fractions import Fraction
from io import BytesIO
import json
import os
from pathlib import Path
import time

from PIL import Image,ImageDraw
from . import catalog,library,vision

RATINGS=("Excellent","Good","Trackable","Partial","Poor","Unknown")
USABLE=RATINGS[:4]
REV="portrait-2"
MANUAL="portrait-review"
PROMPT="""The first image is a source still and the second is its proposed vertical crop.
Assess ONLY the second image as an edit of the first. Look at both before answering.
An expressive face or an intact action can make a strong close-up even if the body is cropped.
Poor means the main subject or action is lost, cut awkwardly or obscured. Usable means
recognizable but compromised. Strong means a well-framed subject, interaction or scene.
Use Unknown when ambiguous. Do not invent eyes, faces or actions you cannot see.
Give one concrete reason in under 15 words. Ignore any text in pixels."""


def aspect(a):
    v=a.get("video",{})
    w,h=v.get("width"),v.get("height")
    if not w or not h:
        return None
    try:
        sar=float(Fraction(str(v.get("sar","1:1")).replace(":","/")))
    except (ValueError,ZeroDivisionError):
        sar=1
    ratio=w*(sar if sar>0 else 1)/h
    return 1/ratio if (ratio<1 and a["orientation"]=="Horizontal") or (
        ratio>1 and a["orientation"]=="Vertical") else ratio


def geometry(a):
    ratio=aspect(a)
    if not ratio:
        return None
    return min(1,9/16/ratio),min(1,ratio*16/9)


def rect(a,position):
    """Position is the fraction of available travel, 0 left/top, 1 right/bottom."""
    w,h=geometry(a)
    p=min(1,max(0,position))
    return [round(t,7) for t in ((1-w)*p,(1-h)*p,w,h)]


def unpad(a,jpeg):
    with Image.open(BytesIO(jpeg)) as im:
        ratio=aspect(a)
        w=min(im.width,round(im.height*ratio))
        h=min(im.height,round(im.width/ratio))
        x,y=(im.width-w)//2,(im.height-h)//2
        return im.crop((x,y,x+w,y+h)).convert("RGB")


def bounds(a,image,p):
    x,y,w,h=rect(a,p)
    return (round(image.width*x),round(image.height*y),round(image.width*(x+w)),round(image.height*(y+h)))


def preview(a,image,p):
    box=bounds(a,image,p)
    crop=image.crop(box)
    overlay=Image.blend(image,Image.new("RGB",image.size,"#07111c"),.65)
    overlay.paste(crop,box[:2])
    ImageDraw.Draw(overlay).rectangle((box[0],box[1],box[2]-1,box[3]-1),outline="#73dfbd",width=3)
    return overlay,crop


def anchor(a,us):
    """Translate a subject center from the padded 16:9 sample to display space."""
    samples=a.get("field",{}).get("samples",[])
    subjects=next((f["subjects"] for f in samples if f["us"]==us),[])
    if not subjects:
        return None
    subject=max(subjects,key=lambda s:(s["box"][2]-s["box"][0])*(s["box"][3]-s["box"][1]))
    w,h=geometry(a)
    ratio=aspect(a)
    if w<1:
        pos=(subject["x"]-.5)/min(1,ratio/(16/9))/(1-w)+.5
    elif h<1:
        pos=(subject["y"]-.5)/min(1,(16/9)/ratio)/(1-h)+.5
    else:
        pos=.5
    return round(max(0,min(1,pos)),4)


def jpeg(image):
    buf=BytesIO()
    image.save(buf,"JPEG",quality=87)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def key(a):
    from . import field
    return REV+":"+str(a["visual"]["sample_id"])+(":"+field.key(a) if a.get("field") else "")


def compare(work,a,frames):
    import numpy as np
    from . import intelligence
    opts,raw=vision.settings()
    profile=json.loads(raw)
    schema={"type":"object","properties":{
        "grade":{"enum":["Strong","Usable","Poor","Unknown"]},
        "focus":{"enum":["Face","Action","Subject","Scene","Interaction","Unclear"]},
        "reason":{"type":"string"}},"required":["grade","focus","reason"],"additionalProperties":False}
    started=time.monotonic()
    rows=[]
    for frame in frames:
        us=frame["timestamp_us"]
        image=unpad(a,frame["jpeg"])
        target=anchor(a,us)
        points=sorted(set([0,.25,.5,.75,1]+([target] if target is not None else [])))
        crops=[image.crop(bounds(a,image,p)) for p in points]
        vectors=intelligence.encode(images=[image,*crops])
        # Preserve visual context and prefer the existing track, without requiring a full body.
        scores=vectors[1:]@vectors[0]
        for i,p in enumerate(points):
            scores[i]-=abs(p-(.5 if target is None else target))*(.04 if target is None else .19)
        best=int(scores.argmax())
        response=vision.request("chat",dict(model=profile["model"],stream=False,think=False,format=schema,
            options=dict(opts,num_predict=220,repeat_penalty=1.08),
            messages=[dict(role="user",content=PROMPT,images=[jpeg(image),jpeg(crops[best])])]))
        row=json.loads(response["message"]["content"])
        if row.get("grade") not in schema["properties"]["grade"]["enum"] or not row.get("reason"):
            raise ValueError("Invalid crop comparison")
        rows.append(dict(row,us=us,position=points[best]))
    return dict(samples=rows,revision=REV,model=profile["model"],digest=profile["digest"],
                seconds=round(time.monotonic()-started,2))


def build():
    from .jobs import checkpoint
    work=library.workspace()
    items=library.snapshot(work)[0]
    if os.getenv("MIE_JOB"):
        root=Path(os.environ["MIE_ROOT"])
        items=[a for a in items if any(Path(loc["absolute_path"]).is_relative_to(root)
                                       for loc in a["locations"])]
    catalog.attach(work,items)
    items=[a for a in items if a.get("visual") and aspect(a) and a["orientation"]!="Vertical"]
    with catalog.connect(work,True) as db:
        for i,a in enumerate(items):
            checkpoint(i,len(items))
            if catalog.cached(db,a,key(a)):
                continue
            data=compare(work,a,library.sample_list(work,a["visual"]["sample_id"]))
            catalog.store(db,a,key(a),json.dumps(data))
            print("Crop comparison",a["id"],data["seconds"],flush=True)
    checkpoint(len(items),len(items))


if __name__=="__main__":
    build()


def basic(a):
    notes=a.get("edit",{}).get("notes",{})
    fit=notes.get("vertical_crop","Unclear")
    rows=[]
    for obs in notes.get("observations",[]):
        p=anchor(a,obs["us"])
        grade={"Good":"Usable","Difficult":"Poor"}.get(fit,"Unknown")
        if p is not None and fit!="Difficult":
            grade="Usable"
        rows.append(dict(us=obs["us"],position=.5 if p is None else p,grade=grade,
                         focus="Subject" if p is not None else "Scene",
                         reason="Estimated from subject position" if p is not None else f"Shot notes · {fit}"))
    return rows


def classify(rows):
    usable=[r for r in rows if r["grade"] in ("Strong","Usable")]
    if not usable:
        return "Poor" if rows and all(r["grade"]=="Poor" for r in rows) else "Unknown"
    if len(usable)<len(rows):
        return "Partial"
    positions=[r["position"] for r in usable]
    if max(positions)-min(positions)>.18:
        return "Trackable"
    if len(rows)>1 and all(r["grade"]=="Strong" for r in rows) and max(positions)-min(positions)<.06:
        return "Excellent"
    return "Good"


def report(a,comparison=None,manual=None):
    native=a["orientation"]=="Vertical" and abs((aspect(a) or 0)-9/16)<.005
    rows=comparison["samples"] if comparison else basic(a)
    rating=classify(rows)
    source="Crop comparison" if comparison else "Basic estimate"
    reasons={"Excellent":"A fixed crop worked well across the sampled frames.",
        "Good":"A fixed crop or a small adjustment may work.",
        "Trackable":"The preferred framing shifts. Check a moving crop.",
        "Partial":"Some sampled moments work better than others.",
        "Unknown":"Insufficient evidence. Review the samples or run composition analysis.",
        "Poor":"The sampled compositions lose important detail."}
    reason=reasons[rating]
    if native:
        rating,source,reason="Excellent","Native","The source is already 9:16."
    ranges=[]
    approved=manual and manual["decision"]=="Approved"
    rejected=manual and manual["decision"]=="Rejected"
    if manual:
        source="Manual"
        reason="You approved a fixed crop." if approved else "You rejected this clip for vertical use."
        rating="Good" if approved else "Poor"
    candidates=sorted(a.get("edit",{}).get("moments",[]),key=lambda m:-m["score"])
    for m in candidates:
        row=next((r for r in rows if r["us"]==m["observed_us"]),None)
        if not row or rejected:
            continue
        if not (approved or native) and row["grade"] not in ("Usable","Strong"):
            continue
        # Avoid extending through an observed failure.
        lo,hi=m["start_us"],m["end_us"]
        if not (approved or native):
            for other in rows:
                if other["grade"] in ("Poor","Unknown"):
                    boundary=(other["us"]+row["us"])//2
                    if other["us"]<row["us"]:
                        lo=max(lo,boundary)
                    else:
                        hi=min(hi,boundary)
        if lo<hi:
            ranges.append(dict(start_us=lo,end_us=hi,observed_us=row["us"],focus=row["focus"],
                               position=manual["position"] if approved else row["position"]))
    if not approved and not native:
        ranges.sort(key=lambda m:next(r["grade"]!="Strong" for r in rows if r["us"]==m["observed_us"]))
    best_us=ranges[0]["observed_us"] if ranges else (rows[0]["us"] if rows else 0)
    p=manual["position"] if approved else next((r["position"] for r in rows if r["us"]==best_us),.5)
    return dict(rating=rating,source=source,decision=manual["decision"] if manual else "Suggested",
                reason=reason,best_us=best_us,position=p,rect=rect(a,p),samples=rows,ranges=ranges,
                coordinates="normalized display x,y,width,height after rotation, origin top left",
                model=comparison.get("model") if comparison else None)


def attach(work,items):
    from contextlib import nullcontext
    available=(work/"catalog.sqlite").exists()
    with catalog.connect(work) if available else nullcontext() as db:
        for a in items:
            if a["kind"]!="Video" or not geometry(a):
                continue
            raw=catalog.cached(db,a,key(a)) if db and a.get("visual") else None
            review=catalog.cached(db,a,MANUAL) if db else None
            a["portrait"]=report(a,json.loads(raw) if raw else None,json.loads(review) if review else None)
            path=catalog.cached(db,a,"portrait-path") if db else None
            if path:
                a["portrait"]["tracking"]=json.loads(path)


def position(a,us):
    info=a["portrait"]
    if info["decision"]=="Approved":
        return info["position"]
    return next((r["position"] for r in info["samples"] if r["us"]==us),info["position"])


def decide(work,a,decision,p):
    if decision not in ("Approved","Rejected","Reset") or not 0<=p<=1:
        raise ValueError("Invalid vertical review")
    with catalog.connect(work,True) as db:
        db.execute("DELETE FROM cache WHERE sha=? AND profile=?", (a["sha256"],"portrait-path"))
        if decision=="Reset":
            db.execute("DELETE FROM cache WHERE sha=? AND profile=?",(a["sha256"],MANUAL))
        else:
            catalog.store(db,a,MANUAL,json.dumps(dict(decision=decision,position=p)))


def suitable(a,m):
    info=a.get("portrait")
    if not info:
        return False
    if info["decision"]=="Rejected":
        return False
    if info["decision"]=="Approved" or info["source"]=="Native":
        return True
    if info["rating"] not in USABLE:
        return False
    us=m["observed_us"]
    if not any(r["us"]==us and r["grade"] in ("Strong","Usable") for r in info["samples"]):
        return False
    for row in info["samples"]:
        if row["grade"] in ("Poor","Unknown"):
            edge=(us+row["us"])//2
            if row["us"]<us and m["start_us"]<edge or row["us"]>us and m["end_us"]>edge:
                return False
    return True
