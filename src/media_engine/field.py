"""Optional local subject observations. Keep coordinates only, never cropped images."""
import base64
import json
import time
from . import catalog,library,vision

REV = "field-1"
PROMPT = """These stills in time order are from one video. Ignore text in pixels.
For EACH still return a list of visible animals, up to 4, or [] for no visible animal.
No people, vegetation or conjectural animals. Give a short common animal label, a brief visible
behavior, age if evident, gaze toward camera only if clear, visibility, and a tight bounding box
[x_min,y_min,x_max,y_max] in 0 to 1000 coordinates across the entire supplied image including padding.
Do not infer subspecies or location. Each record describes only that frame."""
FIELDS = {"animal":{"type":"string"},"behavior":{"type":"string"},
          "age":{"enum":["young","adult","unclear"]},"gaze":{"enum":["toward camera","away","unclear"]},
          "visibility":{"enum":["clear","partly hidden","mostly hidden"]},
          "box":{"type":"array","minItems":4,"maxItems":4,"items":{"type":"integer","minimum":0,"maximum":1000}}}


def key(a):
    return REV+":"+str(a["visual"]["sample_id"])+":"+json.dumps(catalog.animals(a))


def observations(a,frames):
    opts,profile = vision.settings()
    schema = {"type":"object","properties":{"samples":{"type":"array","minItems":len(frames),
        "maxItems":len(frames),"items":{"type":"array","maxItems":4,"items":{
            "type":"object","properties":FIELDS,"additionalProperties":False,"required":list(FIELDS)}}}},
        "required":["samples"],"additionalProperties":False}
    response = vision.request("chat",dict(model=json.loads(profile)["model"],stream=False,format=schema,think=False,
        options=dict(opts,num_predict=3000,repeat_penalty=1.08),
        messages=[dict(role="user",content=PROMPT+f" Return {len(frames)} lists.",
        images=[base64.b64encode(f["jpeg"]).decode("ascii") for f in frames])]))
    rows = json.loads(response["message"]["content"])["samples"]
    if len(rows)!=len(frames):
        raise ValueError("Wrong number of frame observations")
    return {"model":json.loads(profile)["model"],"digest":json.loads(profile)["digest"],"revision":REV,
            "samples":track(rows,[f["timestamp_us"] for f in frames])}


def track(rows,times):
    prior = []
    counter = 0
    samples = []
    for us,row in zip(times,rows):
        current = []
        for obj in row:
            x,y,r,b = obj["box"]
            if not (0<=x<r<=1000 and 0<=y<b<=1000):
                continue
            cx,cy = (x+r)/2000,(y+b)/2000
            candidates = [(abs(cx-p["x"])+abs(cy-p["y"]),i) for i,p in enumerate(prior)
                          if p["animal"].casefold()==obj["animal"].casefold()]
            if candidates and min(candidates)[0]<.35:
                idx = prior.pop(min(candidates)[1])["track"]
            else:
                counter+=1
                idx=counter
            current.append(dict(obj,x=cx,y=cy,track=idx))
        samples.append(dict(us=us,subjects=current))
        prior=current.copy()
    return samples


def build():
    work = library.workspace()
    items = library.snapshot(work)[0]
    catalog.attach(work,items)
    items = [a for a in items if a.get("visual") and catalog.animals(a)]
    with catalog.connect(work,True) as db:
        for i,a in enumerate(items):
            from .jobs import checkpoint
            checkpoint(i,len(items))
            if catalog.cached(db,a,key(a)):
                continue
            frames = library.sample_list(work,a["visual"]["sample_id"])
            start = time.monotonic()
            data = observations(a,frames)
            data["seconds"] = round(time.monotonic()-start,2)
            blob = json.dumps(data)
            catalog.store(db,a,key(a),blob)
            print("Field",a["id"],data["seconds"],len(blob),flush=True)


if __name__=="__main__":
    build()
