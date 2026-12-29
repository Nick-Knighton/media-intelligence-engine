"""Read-only shot retrieval over independently cached notes, metrics and frame vectors."""
from contextlib import closing
from pathlib import PureWindowsPath
import json
import numpy as np
from . import library, catalog, cinema, intelligence, quality

SIMILAR = .92
VERSION = "edit-1"


def plan(series,notes,duration,seconds=4):
    """Score contiguous windows containing an observed action. Times are source microseconds."""
    hz = series["hz"]
    metrics = np.array(series["rows"],float)
    sharp,clip,shake = metrics.T
    limit = min(duration, round(len(metrics)*1e6/hz))
    if not limit:
        return []
    width = min(len(metrics),max(1,round(seconds*hz)))
    detail = np.minimum(1, np.log1p(sharp)/6)
    stable = 1/(1+np.nan_to_num(shake,nan=3)/4)
    exposure = np.maximum(0,1-3*clip)
    technical = .35*detail+.4*stable+.25*exposure
    sums = np.r_[0,technical.cumsum()]
    windows = (sums[width:]-sums[:-width])/width
    candidates = []
    for index,obs in enumerate(notes["observations"]):
        if not 0<=obs["us"]<limit:
            continue
        anchor = int(obs["us"]*hz/1e6)
        starts = np.arange(max(0,anchor-width+1),min(len(windows),anchor+1))
        centers = starts+(width-1)/2
        start = int(starts[np.argmax(windows[starts]-.09*abs(centers-anchor)/width)])
        end = start+width
        region = slice(start,end)
        motion = shake[region]
        issues = []
        if np.mean(clip[region])>.12:
            issues.append("Clipped highlights or shadows")
        if np.median(sharp[region])<max(30,np.median(sharp)*.55):
            issues.append("Low edge detail")
        if not np.isfinite(motion).any():
            issues.append("Motion uncertain")
        elif np.nanmedian(motion)>4:
            issues.append("Uneven movement")
        candidates.append(dict(start_us=round(start*1e6/hz),end_us=min(limit,round(end*1e6/hz)),
            frame=index,observed_us=obs["us"],action=obs["action"],warnings=issues,
            quality=round(float(windows[start]),4),
            score=round(.7*float(windows[start])+.3*obs["interest"]/5,4)))
    return sorted(candidates,key=lambda m:-m["score"])


def summarize(series):
    sharp,clipped,shake = np.array(series["rows"],float).T
    return {"Edge detail":f"{np.median(sharp):.1f} variance",
            "Clipped pixels":f"{np.mean(clipped):.1%}",
            "Motion change":f"{np.nanmedian(shake):.1f} px" if np.isfinite(shake).any() else "Unknown",
            "Sampling":f"{series['hz']} per second"}


def edit_key(a):
    return f"{VERSION}:{cinema.key(a)}:{quality.REVISION}:{intelligence.SIG}"


def build():
    work = library.workspace()
    videos = [a for a in library.snapshot(work)[0] if a.get("visual")]
    with closing(library._database(work)) as inv, catalog.connect(work,True) as db:
        for i,a in enumerate(videos):
            from .jobs import checkpoint
            checkpoint(i,len(videos))
            row = inv.execute("SELECT id,profile,data FROM quality_runs WHERE asset_id=? ORDER BY id DESC LIMIT 1",
                              (a["id"],)).fetchone()
            notes = catalog.cached(db,a,cinema.key(a))
            vectors = catalog.cached(db,a,intelligence.key(a))
            if not (row and notes and vectors and a["duration_us"]):
                continue
            data = json.loads(notes)
            prior = catalog.cached(db,a,edit_key(a))
            if prior:
                old = json.loads(prior)
                if old["measurement"]==row[0] and old["notes"]==data:
                    continue
            series = json.loads(row[2])
            moments = plan(series,data,a["duration_us"])
            if not moments:
                continue
            center = np.frombuffer(vectors,np.float32).reshape(len(data["observations"]),-1).mean(0)
            center /= max(1e-9,np.linalg.norm(center))
            report = dict(notes=data,measurement=row[0],technical=json.loads(row[1]),
                          summary=summarize(series),moments=moments)
            catalog.store(db,a,edit_key(a)+":center",center.tobytes())
            catalog.store(db,a,edit_key(a),json.dumps(report))


def attach(work,items):
    if not (work/"catalog.sqlite").exists():
        return
    with catalog.connect(work) as db:
        for a in items:
            if not a.get("visual"):
                continue
            raw = catalog.cached(db,a,edit_key(a))
            if raw:
                a["edit"] = json.loads(raw)
                from . import motion
                hints=catalog.cached(db,a,motion.key(a))
                if hints:
                    a["motion"]=json.loads(hints)
                a["center"] = catalog.cached(db,a,edit_key(a)+":center")


def similar(a,b):
    return bool(a.get("center") and b.get("center") and
        np.frombuffer(a["center"],np.float32) @ np.frombuffer(b["center"],np.float32) >= SIMILAR)


def groups(items):
    """Best technical take leads each group. Compare to leaders to avoid chaining."""
    result = []
    for item in sorted(items,key=lambda a:(-a["edit"]["moments"][0]["quality"],a["sha256"])):
        group = next((g for g in result if similar(item,g[0])),None)
        if group is None:
            result.append([item])
        else:
            group.append(item)
    return result


def shortlist(work,items,brief="",seconds=4,limit=6,vertical=False,variety=True):
    """Rank one source range per clip. Optional text is compared to each observed frame."""
    from . import reframe
    pool = [a for a in items if a.get("edit") and a["duration_us"]>=seconds*1000000]
    if not pool:
        return []
    text = intelligence.encode(text=[brief.strip().lower()])[0] if brief.strip() else None
    candidates = []
    with closing(library._database(work)) as inv,catalog.connect(work) as db:
        for a in pool:
            report = a["edit"]
            notes = report["notes"]
            moments = report["moments"]
            if seconds!=4:
                row = inv.execute("SELECT data FROM quality_runs WHERE id=? AND asset_id=?",
                                  (report["measurement"],a["id"])).fetchone()
                if not row:
                    continue
                moments = plan(json.loads(row[0]),notes,a["duration_us"],seconds)
            if text is not None:
                vectors = catalog.cached(db,a,intelligence.key(a))
                if not vectors:
                    continue
                scores = np.frombuffer(vectors,np.float32).reshape(-1,len(text))@text
            ranked = []
            for m in moments:
                if m["end_us"]-m["start_us"]<seconds*1000000:
                    continue
                fit = 1 if a["orientation"]=="Vertical" else {"Good":.9,"Reframe":.5,"Unclear":.3}.get(notes["vertical_crop"],0)
                if vertical:
                    if not reframe.suitable(a,m):
                        continue
                    fit={"Excellent":1,"Good":.9,"Trackable":.65,"Partial":.5}[a["portrait"]["rating"]]
                score = m["score"] + (.35*fit if vertical else 0)
                if text is not None:
                    score = float(scores[m["frame"]])+score*.06
                visual = float(scores[m["frame"]]) if text is not None else 1.0
                ranked.append((score,m,visual))
            if ranked:
                score,m,visual = max(ranked,key=lambda pair:pair[0])
                candidates.append((score,a,m,visual))
    # Conservative pilot heuristic for this SigLIP checkpoint, not a probability.
    floor = max(.05,max((row[3] for row in candidates),default=0)-.055)
    selected = []
    for _,a,m,visual in sorted(candidates,key=lambda row:(-row[0],row[1]["sha256"])):
        if visual < floor:
            continue
        if variety and any(similar(a,b) for b,_ in selected):
            continue
        selected.append((a,m))
        if len(selected)>=limit:
            break
    return selected


def manifest(picks):
    results = []
    for a,m in picks:
        loc = a["locations"][0]
        notes = a["edit"]["notes"]
        from . import reframe
        info=a.get("portrait")
        framing=None
        if info:
            framing=dict(rating=info["rating"],decision=info["decision"],
                         rect=reframe.rect(a,reframe.position(a,m["observed_us"])),
                         coordinates=info["coordinates"],suitable=reframe.suitable(a,m))
        results.append(dict(reframing=framing,sha256=a["sha256"],filename=PureWindowsPath(loc["absolute_path"]).name,
            camera=loc["camera"],orientation=a["orientation"],tags=catalog.current(a),
            confirmed_species=a.get("personal",{}).get("species",[]),
            talking_head=a.get("speech",{}).get("talking_head",False),
            shot=notes["shot"],vertical_crop=notes["vertical_crop"],edit_use=notes["edit_use"],
            **{k:m[k] for k in ("start_us","end_us","observed_us","action","warnings")}))
    return {"version":1,"timebase":"source microseconds, exclusive end","shots":results}


if __name__=="__main__":
    build()
