import argparse
from contextlib import closing
from pathlib import Path

from . import config, database, scanner


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["scan", "preview", "thumbnails", "scenes", "sample", "quality", "speech", "follow"])
    parser.add_argument("source", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--previews", action="store_true")
    parser.add_argument("--force", action="store_true", help="Recompute cached scenes")
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    if args.command != "scenes" and (args.force or args.workers != 1):
        parser.error("--workers and --force apply to scenes only")
    if args.command != "scan" and (args.previews or args.verify):
        parser.error("--previews and --verify apply to scans only")
    if args.command=="follow":
        import json,os
        from . import follow
        print(json.dumps(follow.worker(args.source,json.loads(os.environ["MIE_FOLLOW"]))))
        return 0
    root, path, exe = config.load(args.source)
    if args.command in ("preview", "thumbnails"):
        from .thumbnails import generate
        counts = generate(root, path.parent.parent, exe.with_name("ffmpeg.exe"), movies=args.command == "preview")
        print(dict(counts))
        return int(bool(counts["failed"]))
    with closing(database.connect(path)) as db:
        if args.command=="speech":
            from . import speech
            speech.run(db,root,path.parent.parent,exe.with_name("ffmpeg.exe"))
            return 0
        if args.command in ("sample","quality"):
            from . import sampling
            result = sampling.run(db, root, path.parent.parent, exe.with_name("ffmpeg.exe"), metrics=args.command=="quality")
            print(dict(result))
            return int(bool(result["failed"]))
        if args.command == "scenes":
            from . import scenes
            result = scenes.run(db, root, path.parent.parent, exe.with_name("ffmpeg.exe"),
                                args.force, args.workers)
            print(dict(result))
            return int(bool(result["failed"]))
        previews = None
        if args.previews:
            from . import safety
            folder = path.parent.parent / "thumbnails"
            folder.mkdir(exist_ok=True)
            previews = safety.local(folder)
            safety.local(exe.with_name("ffmpeg.exe"))
        status, counts = scanner.scan(db, root, exe, args.verify, previews)
        print(status, counts)
        return 0 if status == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
