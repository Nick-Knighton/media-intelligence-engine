"""One local retrieval interface shared by the library, API and other projects."""
from io import BytesIO
import re
import numpy as np
from . import library,catalog,editing,intelligence,reframe


def load(work):
    items,_=library.snapshot(work)
    catalog.attach(work,items)
    editing.attach(work,items)
    reframe.attach(work,items)
    return items


def filters(items,camera="",location="",animal="",orientation="",minimum_seconds=0,
            favorites=False,collection="",talking_head=False,rejected=False,suitability=(),minimum_rating=0):
    result=[]
    for a in items:
        personal=a.get("personal",{})
        if personal.get("rejected") and not rejected:
            continue
        if catalog.rating(a)<minimum_rating:
            continue
        if suitability and a.get("portrait",{}).get("rating") not in suitability:
            continue
        if favorites and not personal.get("favorite"):
            continue
        if collection and collection not in personal.get("collections",[]):
            continue
        if talking_head and not a.get("speech",{}).get("talking_head"):
            continue
        if orientation and orientation.casefold()!=a["orientation"].casefold():
            continue
        if minimum_seconds and (a["duration_us"] or 0)<minimum_seconds*1e6:
            continue
        if animal and not any(animal.casefold() in tag for tag in catalog.animals(a)+personal.get("species",[])):
            continue
        if not any((not camera or camera.casefold()==loc["camera"].casefold()) and
                   (not location or location.casefold() in (loc["country"]+" "+loc["place"]).casefold())
                   for loc in a["locations"]):
            continue
        result.append(a)
    return result


def parse(items,text):
    # Only turn unambiguous constraints into hard filters. Leave creative language to the encoder.
    criteria={}
    for name,pattern in [("orientation",r"\b(vertical|horizontal)\b"),
                         ("talking_head",r"\b(talking head)\b"),
                         ("minimum_seconds",r"\b(?:at least|minimum)\s+(\d+)\s*(?:seconds?|secs?|s)\b")]:
        match=re.search(pattern,text,re.I)
        if match:
            criteria[name]=int(match[1]) if name=="minimum_seconds" else match[1]
            text=text[:match.start()]+" "+text[match.end():]
    for field,keys in (("camera",["camera"]),("location",["place","country"])):
        values={loc[k] for a in items for loc in a["locations"] for k in keys if loc.get(k) and loc[k]!="Unknown"}
        for value in sorted(values,key=lambda x:(-len(x),x)):
            pat=r"(?<!\w)"+re.escape(value)+r"(?!\w)"
            if re.search(pat,text,re.I):
                criteria[field]=value
                text=re.sub(pat," ",text,flags=re.I)
                break
    if not criteria:
        return filters(items,rejected=True),text
    return filters(items,rejected=True,**criteria)," ".join(t for t in text.split() if t.lower() not in
            {"on","in","from","with","of","the","footage","show","me","clips","filmed","at","and"})


def visual_scores(work,items,query="",image=None):
    if image is not None:
        from PIL import Image
        with Image.open(BytesIO(image),formats=["JPEG","PNG"]) as pic:
            if pic.width*pic.height>20000000:
                raise ValueError("Choose an image below 20 megapixels")
            vector=intelligence.encode(images=[pic.convert("RGB")])[0]
    else:
        vector=intelligence.encode(text=[query.strip().lower()])[0]
    with catalog.connect(work) as db:
        for a in items:
            blob=catalog.cached(db,a,intelligence.key(a))
            if blob:
                yield a,float((np.frombuffer(blob,np.float32).reshape(-1,len(vector))@vector).max())


def search(work,items,query="",image=None):
    if image is None and not query.strip():
        return items
    if image is None:
        items,query=parse(items,query)
        if not query:
            return items
    exact={a["sha256"] for a in items if image is None and library.matches(a,query)}
    scores={}
    if items and (work/"catalog.sqlite").exists():
        with catalog.connect(work) as db:
            indexed=any(catalog.cached(db,a,intelligence.key(a)) for a in items)
        if indexed:
            for a,score in visual_scores(work,items,query,image):
                scores[a["sha256"]]=score
    threshold=max(.65,max(scores.values(),default=0)-.15) if image else max(.05,max(scores.values(),default=0)-.055)
    def rank(a):
        digest=a["sha256"]
        return (digest in exact,scores.get(digest,-1),catalog.rating(a))
    return sorted([a for a in items if a["sha256"] in exact or scores.get(a["sha256"],-1)>=threshold],
                  key=rank,reverse=True)


def record(a):
    loc=a["locations"][0]
    from pathlib import PureWindowsPath
    return dict(sha256=a["sha256"],filename=PureWindowsPath(loc["absolute_path"]).name,
                kind=a["kind"],duration_us=a["duration_us"],orientation=a["orientation"],
                country=loc["country"],place=loc["place"],camera=loc["camera"],
                vertical_suitability=a.get("portrait",{}).get("rating"),
                tags=catalog.current(a),talking_head=a.get("speech",{}).get("talking_head",False),
                species_evidence=a.get("species"),confirmed_species=a.get("personal",{}).get("species",[]),rating_source=catalog.rating_source(a),photo_analysis=catalog.photo_info(a),rating=catalog.rating(a),
                ranges=a.get("edit",{}).get("moments",[]))
