"""Command line: quietedit check | history | build | show."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, page, site, watch


def _print(rec: dict) -> None:
    print(f"  {rec['before'][:10]} to {rec['after'][:10]}, "
          f"{ {'notice': 'page carries a note about an update', 'date': 'page shows an update date only'}.get(rec['noted'], 'no note about an update found')}")
    for c in rec["changes"]:
        print(f"\n    [{', '.join(c['kinds'])}]")
        for mark, text in (("-", c["old"]), ("+", c["new"])):
            if text:
                print(f"    {mark} {text}")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to a legacy code page
    ap = argparse.ArgumentParser(prog="quietedit", description="Notice when published pages change their facts.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    h = sub.add_parser("history", help="compare the archived versions of one page, nothing to set up")
    h.add_argument("url")
    h.add_argument("--since", default="", help="YYYY-MM-DD")
    h.add_argument("--until", default="", help="YYYY-MM-DD")
    h.add_argument("-n", "--versions", type=int, default=8, help="how many archived versions to read (default 8)")

    s = sub.add_parser("show", help="print the text quietedit reads from a page, to tune start, end and ignore")
    s.add_argument("url")

    for name, text in (("check", "visit the watched pages and record changed facts"),
                       ("backfill", "record changes from archived versions, for pages with a history date"),
                       ("build", "write the public page and the feed")):
        c = sub.add_parser(name, help=text)
        c.add_argument("-c", "--config", type=Path, default=Path("pages.toml"))
        c.add_argument("-d", "--data", type=Path, default=Path("data"))
        if name == "build":
            c.add_argument("-o", "--out", type=Path, default=Path("site"))
            c.add_argument("--base", default="", help="public address of the page, for the feed")
            c.add_argument("--repo", default="", help="link to the code")
            c.add_argument("--imprint", default="", help="link to your legal notice")
            c.add_argument("--privacy", default="", help="link to your privacy notice")
        if name == "backfill":
            c.add_argument("-n", "--versions", type=int, default=8)
    a = ap.parse_args(argv)

    if a.cmd == "history":
        recs = watch.history(watch.Page("page", a.url, a.url, history=a.since, until=a.until), a.versions)
        for r in recs:
            _print(r)
        print(f"{len(recs)} {'edit' if len(recs) == 1 else 'edits'} with changed facts")
        return 0
    if a.cmd == "show":
        text, noted = page.article(page.get(a.url))
        print(text)
        print(f"\n[{len(text.split())} words, about updates: {noted or 'nothing'}]")
        return 0
    if a.cmd == "build":
        print(f"{site.build(a.data, a.config, a.out, a.base, a.repo, a.imprint, a.privacy)} entries written to {a.out}")
        return 0

    a.data.mkdir(parents=True, exist_ok=True)
    failed, todo = 0, [p for p in watch.pages(a.config) if a.cmd == "check" or p.history]
    for p in todo:
        try:
            if a.cmd == "backfill":
                print(f"{p.id}: {watch.backfill(p, a.data, a.versions)} new", flush=True)
                continue
            what, rec = watch.check(p, a.data)
            print(f"{p.id}: {what}", flush=True)
            if rec:
                _print(rec)
        except Exception as e:  # one dead page must not stop the others
            failed += 1
            print(f"{p.id}: failed, {type(e).__name__}: {e}", flush=True)
    return 1 if todo and failed == len(todo) else 0


if __name__ == "__main__":
    sys.exit(main())
