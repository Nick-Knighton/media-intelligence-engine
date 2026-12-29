"""Bounded, deterministic catalog views shared by Streamlit and project clients."""
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
from io import BytesIO
from pathlib import PureWindowsPath

import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageOps
from . import library,catalog,retrieval,intelligence


def overview(items):
    def counts(values):
        return dict(sorted(Counter(values).items(),key=lambda p:(-p[1],p[0])))
    dates=sorted(a["creation_time"][:10].replace(":","-") for a in items if a.get("creation_time"))
    return dict(count=len(items),kinds=counts(a["kind"] for a in items),
                duration_us=sum(a["duration_us"] or 0 for a in items),
                recorded_dates=[dates[0],dates[-1]] if dates else [],
                locations=counts(" / ".join(dict.fromkeys(filter(None,[a["locations"][0]["country"],
                                    a["locations"][0]["place"]]))) for a in items),
                cameras=counts(a["locations"][0]["camera"] for a in items),
                animals=counts(tag for a in items for tag in catalog.animals(a)),
                orientation=counts(a["orientation"] for a in items),
                portrait=counts(a["portrait"]["rating"] for a in items if a.get("portrait")))


def compact(a):
    loc=a["locations"][0]
    notes=a.get("edit",{}).get("notes",{})
    result=catalog.current(a)
    ranges=a.get("portrait",{}).get("ranges",[])
    return dict(vertical_range=ranges[0] if ranges else None,sha256=a["sha256"],filename=PureWindowsPath(loc["absolute_path"]).name,
        kind=a["kind"],recorded=a.get("creation_time"),duration_us=a["duration_us"],
        camera=loc["camera"],country=loc["country"],place=loc["place"],
        orientation=a["orientation"],portrait=a.get("portrait",{}).get("rating"),
        description=result.get("description",""),animals=catalog.animals(a),
        shot=notes.get("shot"),mood=notes.get("mood"),rating_source=catalog.rating_source(a),photo_analysis=catalog.photo_info(a),rating=catalog.rating(a))


def detail(a):
    notes=a.get("edit",{}).get("notes",{})
    return dict(retrieval.record(a),notes=notes.get("description"),
        cinematography={k:v for k,v in notes.items() if k not in ("profile","fallback")},
        quality=a.get("edit",{}).get("summary"),motion=a.get("motion"),
        observations=a.get("field",{}).get("samples",[]),
        transcript=a.get("speech",{}).get("segments",[]),reframing=a.get("portrait"))


def ordered(items):
    return sorted(items,key=lambda a:a["sha256"])


def revision(items):
    return sha256("".join(a["sha256"] for a in items).encode("ascii")).hexdigest()


def page(items,offset,limit):
    rows=items[offset:offset+limit]
    end=offset+len(rows)
    return dict(version=1,revision=revision(items),count=len(items),offset=offset,
                next_offset=end if end<len(items) else None,items=[compact(a) for a in rows])


def inventory(items,title):
    items=ordered(items)
    return dict(version=1,project=title,created=datetime.now(timezone.utc).isoformat(),
                revision=revision(items),overview=overview(items),items=[compact(a) for a in items])


def batch(items,ids):
    by_id={a["sha256"]:a for a in items}
    return [by_id[k] for k in ids if k in by_id],[k for k in ids if k not in by_id]


def similar(work,seed,items,limit):
    if not (work/"catalog.sqlite").exists():
        return []
    def center(db,a):
        if a.get("center"):
            return np.frombuffer(a["center"],np.float32)
        raw=catalog.cached(db,a,intelligence.key(a))
        if raw:
            v=np.frombuffer(raw,np.float32).reshape(-1,768).mean(0)
            return v/max(1e-9,np.linalg.norm(v))
    scores=[]
    with catalog.connect(work) as db:
        origin=center(db,seed)
        if origin is None:
            return []
        for a in items:
            if a["sha256"]==seed["sha256"]:
                continue
            v=center(db,a)
            if v is not None and v.shape==origin.shape:
                scores.append((float(origin@v),a))
    return sorted(scores,key=lambda pair:(-pair[0],pair[1]["sha256"]))[:limit]


def sheet(work,items,offset=0,portrait=False):
    """Return a labeled JPEG. No source access, paths or persistent image files."""
    from . import reframe
    if not 1<=len(items)<=25:
        raise ValueError("Choose 1–25 items")
    cols=min(5,len(items))
    w,h=(174,258) if portrait else (300,169)
    canvas=Image.new("RGB",(cols*w,((len(items)+cols-1)//cols)*(h+48)),"#10151c")
    draw=ImageDraw.Draw(canvas)
    font=ImageFont.load_default(size=14)
    for idx,a in enumerate(items):
        x,y=(idx%cols)*w,(idx//cols)*(h+48)
        image=None
        if portrait and a.get("visual") and a.get("portrait"):
            frames=library.sample_list(work,a["visual"]["sample_id"])
            if frames and reframe.aspect(a):
                us=a["portrait"].get("best_us",0)
                f=min(frames,key=lambda f:abs(f["timestamp_us"]-us))
                im=reframe.unpad(a,f["jpeg"])
                image=im.crop(reframe.bounds(a,im,reframe.position(a,f["timestamp_us"])))
        elif not portrait or a["orientation"]=="Vertical":
            data=library.thumbnail(work,a["sha256"])
            if data:
                image=Image.open(BytesIO(data)).convert("RGB")
        if image:
            im=ImageOps.contain(image,(w-6,h-4))
            canvas.paste(im,(x+(w-im.width)//2,y+(h-im.height)//2))
        else:
            draw.text((x+12,y+h//2),"Preview unavailable",fill="#8497ac",font=font)
        rec=compact(a)
        draw.text((x+6,y+h+2),f"{idx+offset+1:03}  /  {a['sha256'][:10]}",fill="#73dfbd",font=font)
        name=rec["filename"]
        while name and draw.textlength(name,font=font)>w-16:
            name=name[:-1]
        draw.text((x+6,y+h+21),name,fill="white",font=font)
    out=BytesIO()
    canvas.save(out,"JPEG",quality=88)
    return out.getvalue()
