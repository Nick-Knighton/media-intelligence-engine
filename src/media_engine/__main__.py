import argparse
from contextlib import closing
from pathlib import Path

from . import config, database, scanner


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["scan"])
    parser.add_argument("source", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    root, path, exe = config.load(args.source)
    with closing(database.connect(path)) as db:
        status, counts = scanner.scan(db, root, exe, args.verify)
        print(status, counts)
        return 0 if status == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
