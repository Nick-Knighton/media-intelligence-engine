"""Private library registry, editor metadata and non-destructive SQLite snapshots."""
from contextlib import closing
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sqlite3
import tomllib
from . import catalog,safety


def settings():
    return tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))


def registry():
    cfg=settings()
    default=dict(workspace=cfg["workspace"],sources=[cfg["refresh"]["source"]] if cfg.get("refresh",{}).get("source") else [])
    return [default,*cfg.get("libraries",[])]


def active(index=None):
    idx=int(os.getenv("MIE_LIBRARY","0")) if index is None else index
    if not 0<=idx<len(registry()):
        raise ValueError("Unknown library")
    return registry()[idx]


def folder(index=None):
    return safety.local(Path(active(index)["workspace"]))


def roots(index=None):
    entry=active(index)
    work=Path(entry["workspace"])
    sources=[*entry.get("sources",[]),*read(work,"sources",[])]
    return list(dict.fromkeys(sources))


def register(work,source):
    path=safety.local(Path(source))
    if not path.is_dir() or path==Path(path.anchor):
        raise ValueError("Select a footage directory")
    for dest in registry():
        other=Path(dest["workspace"])
        if path.is_relative_to(other) or other.is_relative_to(path):
            raise ValueError("Source and workspace must be separate")
    if path.is_relative_to(Path.cwd()) or Path.cwd().is_relative_to(path):
        raise ValueError("Keep the project outside footage")
    put(work,"sources",list(dict.fromkeys([*read(work,"sources",[]),str(path)])))


def read(work,key,default=None):
    if not (work/"catalog.sqlite").exists():
        return default
    with catalog.connect(work) as db:
        row=catalog.cached(db,{"sha256":"settings"},key)
        return json.loads(row) if row else default


def put(work,key,value):
    with catalog.connect(work,True) as db:
        catalog.store(db,{"sha256":"settings"},key,json.dumps(value))


def save_note(work,a,note):
    with catalog.connect(work,True) as db:
        db.execute("BEGIN IMMEDIATE")
        saved=json.loads(catalog.cached(db,a,"organize") or "{}")
        saved.update(note)
        catalog.store(db,a,"organize",json.dumps(saved))
    a["personal"]=saved


def size(work):
    def total(folder):
        if not folder.exists():
            return 0
        return sum(p.stat().st_size for p in safety.local(folder).iterdir()
                   if not safety.linked(p) and p.is_file())
    return {"Inventory":total(work/"database"),"Previews":total(work/"thumbnails"),
            "Catalog":(work/"catalog.sqlite").stat().st_size if (work/"catalog.sqlite").exists() else 0}


def snapshot_pair(source,dest):
    """Only create new files. Never replace a live database or copy originals."""
    source=safety.local(source)
    safety.local(dest.parent)
    dest.mkdir(exist_ok=False)
    (dest/"database").mkdir()
    for name in ("database/media.db","catalog.sqlite"):
        if name=="catalog.sqlite" and not (source/name).exists():
            continue
        src=safety.local(source/name)
        if src.stat().st_nlink!=1:
            raise ValueError("Linked database")
        target=safety.local((dest/name).parent)/src.name
        with target.open("xb"):
            pass
        with closing(sqlite3.connect(src.as_uri()+"?mode=ro",uri=True)) as original, \
             closing(sqlite3.connect(target.as_uri()+"?mode=rw",uri=True)) as copy:
            original.backup(copy,pages=256)
            if copy.execute("PRAGMA quick_check").fetchone()!=("ok",):
                raise ValueError("Snapshot verification failed")
    (dest/"complete").touch(exist_ok=False)
    return dest


def backup(work,restore=None):
    parent=work/("restored" if restore else "backups")
    parent.mkdir(exist_ok=True)
    source=work
    if restore:
        if restore.parent!=work/"backups" or not (restore/"complete").is_file():
            raise ValueError("Select a complete database backup")
        source=safety.local(restore)
    return snapshot_pair(source,safety.local(parent)/datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))


def backups(work):
    folder=work/"backups"
    if not folder.exists():
        return []
    return sorted((p for p in safety.local(folder).iterdir() if not safety.linked(p)
                   and p.is_dir() and (p/"complete").is_file()),reverse=True)
