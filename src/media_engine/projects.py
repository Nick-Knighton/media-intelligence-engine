"""Portable projects and a private directory of known project IDs."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import uuid4
import json
import os
import re

from . import safety, management, database, catalog

GUIDE=Path(__file__).resolve().parents[2]/"style-guide.md"
SHARED="shared"
LOCK=RLock()


def now():
    return datetime.now(timezone.utc).isoformat()


def locations():
    cfg=management.settings().get("projects",{})
    return (Path(cfg.get("root",r"D:\Video Projects")),Path(cfg.get("creative",r"D:\Creative Assets")))


def shared_workspace():
    settings=management.settings()
    default=Path(settings["workspace"]).parent/"Creative Library"
    return Path(settings.get("projects",{}).get("workspace",default))


def directory():
    return management.read(shared_workspace(),"project-directory",{})


def separate(path):
    if not path.is_absolute() or path==Path(path.anchor) or ".." in path.parts or ":" in str(path)[2:]:
        raise ValueError("Choose a separate local project directory")
    blocked=[Path.cwd()]
    for i,entry in enumerate(management.registry()):
        blocked.append(Path(entry["workspace"]))
        blocked.extend(map(Path,management.roots(i)))
    if any(path.is_relative_to(p) or p.is_relative_to(path) for p in blocked):
        raise ValueError("Keep projects outside media sources, libraries and software")
    return path


def ensure(folder):
    parent=safety.local(folder.parent)
    target=parent/folder.name
    target.mkdir(exist_ok=True)
    return safety.local(target)


def prepare(work):
    work.mkdir()
    for leaf in ("database","thumbnails"):
        safety.create_worker_output(work,leaf)
    with closing(database.connect(work/"database"/"media.db")):
        pass
    with catalog.connect(work,True):
        pass


def setup():
    base,creative=map(separate,locations())
    if base.is_relative_to(creative) or creative.is_relative_to(base):
        raise ValueError("Separate project and creative roots required")
    work=separate(shared_workspace())
    for root in (base,creative):
        if root.is_relative_to(work) or work.is_relative_to(root):
            raise ValueError("Keep creative index separate from sources")
    safety.local(work.parent)
    ensure(base)
    ensure(creative)
    for leaf in ("Graphics","Animations","Reference Videos","Brand Assets","Music","Sound Effects"):
        ensure(creative/leaf)
    if not work.exists():
        prepare(work)
    else:
        safety.local(work/"database"/"media.db")
        safety.local(work/"thumbnails")
        safety.local(work/"catalog.sqlite")
    return safety.local(work)


def style():
    return GUIDE.read_text(encoding="utf-8-sig")


def save_style(previous,text):
    with LOCK:
        if previous!=style():
            raise ValueError("The guide changed on disk. Reload before saving.")
        if not text.strip() or len(text)>50000:
            raise ValueError("Enter a guide up to 50,000 characters")
        if safety.linked(GUIDE) or GUIDE.stat().st_nlink!=1:
            raise ValueError("Expected an unlinked style guide")
        temp=GUIDE.with_name(uuid4().hex+".tmp")
        with temp.open("x",encoding="utf8") as file:
            file.write(text)
        os.replace(temp,GUIDE)


def format_style(text,kind):
    return "\n".join(part for part in re.split(r"(?m)(?=^## )",text)
                     if not part.startswith("## "+("Long form" if kind=="Short form" else "Short form")))


def remember(folder,data):
    rows=directory()
    rows[data["id"]]=dict(name=data["name"],kind=data["format"],folder=str(folder),
                          updated=data["updated"],archived=data["archived"])
    management.put(shared_workspace(),"project-directory",rows)


def read(folder):
    path=safety.local(folder/"project.json")
    if path.stat().st_nlink!=1 or path.stat().st_size>8_000_000:
        raise ValueError("Invalid project file")
    data=json.loads(path.read_text(encoding="utf8"))
    if data.get("schema")!=1 or not re.fullmatch("[a-f0-9]{32}",data.get("id","")):
        raise ValueError("Unknown project format")
    return data


def folder_for(pid):
    entry=directory().get(pid)
    if not entry:
        raise ValueError("Unknown project")
    return safety.local(separate(Path(entry["folder"])))


def load(pid):
    data=read(folder_for(pid))
    if data["id"]!=pid:
        raise ValueError("Project identity changed")
    return data


def entry(pid):
    if pid==SHARED:
        work=separate(shared_workspace())
        sources=[separate(locations()[1])]
    else:
        folder=folder_for(pid)
        if read(folder)["id"]!=pid:
            raise ValueError("Project identity changed")
        work=folder/"Intelligence"
        sources=[folder/"References",folder/"Generated Assets"]
    return dict(workspace=str(safety.local(work)),sources=list(map(str,sources)))


def create(name,kind,brief,seconds,aspect):
    name=name.strip()
    if not re.fullmatch(r"[\w][\w .'-]{0,79}",name) or name.endswith(".") or Path(name).is_reserved():
        raise ValueError("Choose a short folder name without special characters")
    if kind not in ("Short form","Long form") or seconds<=0:
        raise ValueError("Invalid project settings")
    with LOCK:
        setup()
        year=ensure(locations()[0]/str(datetime.now().year))
        folder=year/name
        folder.mkdir()
        for sub in ("References","References/Videos","References/Graphics","References/Music",
                    "Generated Assets","Exports","Resolve"):
            (folder/sub).mkdir()
        prepare(folder/"Intelligence")
        data=dict(schema=1,id=uuid4().hex,name=name,format=kind,brief=brief,seconds=seconds,
                  aspect=aspect,style=style(),overrides="",resolve="",selections=[],shared=[],
                  updated=now(),archived=False,revision=1)
        with (folder/"project.json").open("x",encoding="utf8") as file:
            json.dump(data,file,ensure_ascii=False,indent=2)
        remember(folder,data)
        return data


def save(data):
    with LOCK:
        pid=data["id"]
        current=load(pid)
        if data["revision"]!=current["revision"]:
            raise ValueError("Project changed in another window. Reload before saving.")
        folder=folder_for(pid)
        updated=dict(data,updated=now(),revision=data["revision"]+1)
        raw=json.dumps(updated,ensure_ascii=False,indent=2)
        if len(raw.encode())>8_000_000:
            raise ValueError("Project manifest is too large")
        temp=folder/(uuid4().hex+".tmp")
        with temp.open("x",encoding="utf8") as file:
            file.write(raw)
        os.replace(temp,folder/"project.json")
        remember(folder,updated)
        return updated


def reopen(path):
    with LOCK:
        folder=safety.local(separate(Path(path)))
        for root in (shared_workspace(),locations()[1]):
            if folder.is_relative_to(root) or root.is_relative_to(folder):
                raise ValueError("Overlapping project folder")
        data=read(folder)
        registered=directory()
        for key,entry in registered.items():
            other=Path(entry["folder"])
            if key!=data["id"] and (other.is_relative_to(folder) or folder.is_relative_to(other)):
                raise ValueError("Keep each project separate")
        old=registered.get(data["id"])
        if not old:
            raise ValueError("Only previously registered projects can be reconnected")
        if Path(old["folder"])!=folder and Path(old["folder"]).exists():
            raise ValueError("Original project is still present. Avoid duplicate identities.")
        for part in ("References","Generated Assets","Intelligence/database/media.db","Intelligence/thumbnails"):
            safety.local(folder/part)
        remember(folder,data)
        return data["id"]


def select(data,a,moment=None):
    row=dict(sha256=a["sha256"],name=Path(a["locations"][0]["absolute_path"]).name,kind=a["kind"])
    if moment:
        row.update(start_us=moment["start_us"],end_us=moment["end_us"])
    if row not in data["selections"]:
        data["selections"].append(row)
    return save(data)


def reveal(path):
    import subprocess
    target=safety.local(Path(path))
    exe=Path(os.environ["SystemRoot"])/"explorer.exe"
    subprocess.Popen([str(exe),"/select,",str(target)],stdin=subprocess.DEVNULL)


def context(pid,assets):
    from . import creative
    data=load(pid)
    allowed=set(data["shared"])
    shared=[item for item in creative.shared_records() if item["sha256"] in allowed] if allowed else []
    names={a["sha256"]:Path(a["locations"][0]["absolute_path"]).name for a in assets}
    return dict(data,style=format_style(data["style"],data["format"]),
                references=creative.records(pid),shared_assets=shared,
                missing_shared=sorted(allowed-{a["sha256"] for a in shared}),
                selections=[dict(s,current_name=names.get(s["sha256"])) for s in data["selections"]],
                direction_order=["Locked rules","Project brief and overrides","Project annotations",
                                 "Format preferences","Shared preferences"])
