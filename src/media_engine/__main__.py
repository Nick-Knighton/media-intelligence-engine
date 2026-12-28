import argparse
from contextlib import closing
from pathlib import Path

from . import config, database, scanner


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["scan", "thumbnails"])
    parser.add_argument("source", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    root, path, exe = config.load(args.source)
    if args.command == "thumbnails":
        from .thumbnails import generate
        counts = generate(root, path.parent.parent, exe.with_name("ffmpeg.exe"))
        print(dict(counts))
        return int(bool(counts["failed"]))
    with closing(database.connect(path)) as db:
        status, counts = scanner.scan(db, root, exe, args.verify)
        print(status, counts)
        return 0 if status == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
