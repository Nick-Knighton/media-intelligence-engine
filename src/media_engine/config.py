import tomllib
from pathlib import Path

from . import safety,management


def load(source):
    config = tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))
    source, work = safety.validate(source, management.folder())
    exe = safety.local(Path(config["ffprobe"]))
    if exe.name.lower() != "ffprobe.exe" or exe.is_relative_to(source):
        raise ValueError("Expected a trusted external ffprobe.exe")
    folder = work / "database"
    folder.mkdir(exist_ok=True)
    safety.local(folder)
    for path in folder.glob("media.db*"):
        if safety.linked(path) or path.stat().st_nlink != 1:
            raise ValueError("Linked database file")
    return source, folder / "media.db", exe
