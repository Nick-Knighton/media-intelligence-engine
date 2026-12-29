"""Optional timeline hints from cached measurements. No additional video decode."""
from contextlib import closing
from fractions import Fraction
import json
import numpy as np
from . import library,catalog,editing

REV="motion-2"


def key(a):
    from . import field
    return f"{REV}:{editing.edit_key(a)}:{a['edit']['measurement']}:"+(
        field.key(a) if a.get("field") else "no-tracks")


def spans(mask,hz):
    edges=np.diff(np.r_[0,np.asarray(mask,int),0])
    return [[round(lo/hz,2),round(hi/hz,2)] for lo,hi in
            zip(np.where(edges==1)[0],np.where(edges==-1)[0]) if hi-lo>=max(2,hz//2)]


def analyze(series,rate,duration):
    hz=series["hz"]
    sharp,clipping,motion=np.asarray(series["rows"],float).T
    soft=sharp<max(8,np.median(sharp)*.45)
    shake=motion>6
    detail=spans(soft,hz)
    focus=[t for t in detail if t[0]>0 and t[1]<len(sharp)/hz and t[1]-t[0]<3]
    try:
        speed=float(Fraction(rate))/24
    except (ZeroDivisionError,TypeError,ValueError):
        speed=0
    result={"Possible focus dips":focus,"Uneven movement":spans(shake,hz),
            "Exposure or obstruction":spans(clipping>.25,hz),
            "Clear stretches":spans(~(soft|shake|(clipping>.25)),hz)}
    for ranges in result.values():
        for pair in ranges:
            pair[1]=min(pair[1],duration/1e6)
    return dict(intervals=result,slowdown=round(max(1,speed),2))


def build():
    work=library.workspace()
    items=library.snapshot(work)[0]
    catalog.attach(work,items)
    editing.attach(work,items)
    items=[a for a in items if a.get("edit")]
    from .jobs import checkpoint
    with closing(library._database(work)) as inv,catalog.connect(work,True) as db:
        for i,a in enumerate(items):
            checkpoint(i,len(items))
            if catalog.cached(db,a,key(a)):
                continue
            row=inv.execute("SELECT data FROM quality_runs WHERE id=? AND asset_id=?",
                (a["edit"]["measurement"],a["id"])).fetchone()
            if row:
                data=analyze(json.loads(row[0]),a["video"]["avg_frame_rate"],a["duration_us"])
                if a.get("field"):
                    from .tracking import refine
                    data["anchors"]=refine(work,a)
                catalog.store(db,a,key(a),json.dumps(data))


if __name__=="__main__":
    build()
