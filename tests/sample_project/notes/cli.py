"""Command line: python -m notes.cli add "title" "body" | list | find <word> | delete <id>"""
import argparse
import sys
from pathlib import Path

from .service import NoteError, NoteService
from .store import NoteStore


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="notes")
    parser.add_argument("--file", default="notes.json")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add")
    add.add_argument("title")
    add.add_argument("body", nargs="?", default="")
    sub.add_parser("list")
    sub.add_parser("find").add_argument("word")
    sub.add_parser("delete").add_argument("id", type=int)
    args = parser.parse_args(argv)

    service = NoteService(NoteStore(Path(args.file)))
    try:
        if args.command == "add":
            print(service.add(args.title, args.body)["id"])
        elif args.command == "list":
            for n in service.all():
                print(n["id"], n["title"])
        elif args.command == "find":
            for n in service.find(args.word):
                print(n["id"], n["title"])
        else:
            service.delete(args.id)
    except NoteError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
