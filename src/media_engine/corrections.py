"""Offline label updates. Never resolve or open a path from the inventory."""
import argparse
from contextlib import closing
from pathlib import PureWindowsPath
import sqlite3

from . import library, safety


def select_assets(db, target, folder=False):
    if not target.strip():
        raise ValueError("Empty target")
    path = PureWindowsPath(target)
    if folder and not path.is_absolute():
        raise ValueError("Folder must be an absolute Windows path")
    matches = set()
    for digest, name in db.execute("""SELECT a.sha256, l.absolute_path FROM media_assets a
                                   JOIN file_locations l ON l.asset_id=a.id"""):
        recorded = PureWindowsPath(name)
        if folder:
            matched = recorded.is_relative_to(path)
        else:
            matched = digest == target.lower() or recorded == path
        if matched:
            matches.add(digest)
    if not matches:
        raise ValueError("No recorded asset matched")
    if not folder and len(matches) != 1:
        raise ValueError("Ambiguous path. Use the full SHA-256.")
    return matches


def update(db, target, *, camera=None, place=None, folder=False):
    if camera is None and place is None:
        raise ValueError("Specify --camera or --location. An empty value restores inference.")
    matches = select_assets(db, target, folder)
    return save(db, matches, camera, place)


def save(db, matches, camera, place):
    with db:
        for digest in matches:
            db.execute("""INSERT INTO label_overrides(sha256,camera,place)
                VALUES(?,NULLIF(?,''),NULLIF(?,''))
                ON CONFLICT(sha256) DO UPDATE SET
                    camera=CASE WHEN ? IS NULL THEN camera ELSE excluded.camera END,
                    place=CASE WHEN ? IS NULL THEN place ELSE excluded.place END,
                    updated_at=CURRENT_TIMESTAMP""",
                (digest, camera.strip() if camera else camera, place.strip() if place else place,
                 camera, place))
    return len(matches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", nargs="?", help="SHA-256 or recorded Windows path")
    parser.add_argument("--folder", action="store_true", help="Update all assets under a recorded folder")
    parser.add_argument("--camera")
    parser.add_argument("--location")
    args = parser.parse_args()
    folder = safety.local(library.workspace() / "database")
    path = safety.local(folder / "media.db")
    for entry in folder.glob("media.db*"):
        if safety.linked(entry) or entry.stat().st_nlink != 1:
            raise ValueError("Linked database file")
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        if args.target is None:
            return interactive(db)
        print("Updated assets:", update(db, args.target, camera=args.camera,
                                        place=args.location, folder=args.folder))


def interactive(db):
    print("Edit labels in the local index. No media files are opened.")
    target = input("Paste a recorded path, folder or SHA-256: ").strip().strip('"')
    try:
        matches = select_assets(db, target)
    except ValueError:
        matches = select_assets(db, target, folder=True)
    print(f"{len(matches)} unique item(s), including all copies. Blank keeps the existing label.")
    print("Enter /reset to restore automatic inference for a field.")
    def field(prompt):
        value = input(prompt).strip()
        return "" if value == "/reset" else value or None
    camera = field("Camera: ")
    place = field("Filming location: ")
    if camera is None and place is None:
        return
    if input(f"Save changes for {len(matches)} item(s)? [y/N] ").lower() == "y":
        print("Updated assets:", save(db, matches, camera, place))


if __name__ == "__main__":
    main()
