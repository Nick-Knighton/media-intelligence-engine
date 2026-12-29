"""Local review and inference cache. The inventory stays read-only."""
import json
import sqlite3
from contextlib import contextmanager, closing
from . import safety, vision


@contextmanager
def connect(work, write=False):
    folder = safety.local(work)
    path = folder / "catalog.sqlite"
    for entry in folder.glob("catalog.sqlite*"):
        if safety.linked(entry) or entry.stat().st_nlink != 1:
            raise ValueError("Linked catalog file")
    with closing(sqlite3.connect(path.as_uri()+("?mode=rwc" if write else "?mode=ro"), uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if write:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS reviews(
              sha TEXT PRIMARY KEY, status TEXT, data TEXT, updated TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS cache(
              sha TEXT, profile TEXT, data BLOB, PRIMARY KEY(sha,profile));""")
        with db:
            yield db


def current(a):
    return a.get("review", {}).get("data", a.get("visual",a.get("photo",{})).get("result", {}))


def rating(a):
    return a.get("personal",{}).get("rating",a.get("photo",{}).get("stars",0))


def rating_source(a):
    if "rating" in a.get("personal",{}):
        return "Personal" if rating(a) else "Unrated"
    return "AI" if a.get("photo") else "Unrated"


def photo_info(a):
    info=a.get("photo")
    if info:
        return {key:info[key] for key in ("stars","reason","use","profile")}


def animals(a):
    excluded = {"none","unknown","no","n/a","nothing","people","person","human","humans",
                "diver","divers","landscape","no animals","no animals detected"}
    return sorted({v.strip().casefold() for v in current(a).get("animals", [])
                   if v.strip() and v.strip().casefold() not in excluded})


def save(work, updates):
    with connect(work, True) as db:
        for a, status, data in updates:
            if status == "Reset":
                db.execute("DELETE FROM reviews WHERE sha=?", (a["sha256"],))
                continue
            if status not in ("Approved","Corrected","Regenerated"):
                raise ValueError("Unknown review type")
            if set(data) != set(vision.PROPERTIES) or not data["description"].strip():
                raise ValueError("A description is required")
            db.execute("INSERT OR REPLACE INTO reviews(sha,status,data) VALUES(?,?,?)",
                       (a["sha256"],status,json.dumps(data)))


def attach(work, items):
    if not (work / "catalog.sqlite").exists():
        return
    from .intelligence import species_key
    from . import field
    with connect(work) as db:
        for a in items:
            row = db.execute("SELECT status,data,updated FROM reviews WHERE sha=?", (a["sha256"],)).fetchone()
            if row:
                a["review"] = dict(status=row[0],data=json.loads(row[1]),updated=row[2])
            if a.get("kind")=="Photo":
                raw=cached(db,a,"photo-ai")
                if raw:
                    a["photo"]=json.loads(raw)
            personal=cached(db,a,"organize")
            if personal:
                a["personal"]=json.loads(personal)
            if animals(a) and a.get("visual"):
                extra=cached(db,a,field.key(a))
                if extra:
                    a["field"]=json.loads(extra)
            if animals(a):
                row = cached(db,a,species_key(a))
                if row:
                    a["species"] = json.loads(row)


def cached(db,a,key):
    row = db.execute("SELECT data FROM cache WHERE sha=? AND profile=?", (a["sha256"],key)).fetchone()
    return row[0] if row else None


def store(db,a,key,data):
    with db:
        db.execute("INSERT OR REPLACE INTO cache VALUES(?,?,?)",(a["sha256"],key,data))
