"""Watch pages: keep the last text, record what changed, never lose a record."""
from __future__ import annotations

import datetime as dt
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import factdiff
from factdiff.core import _same_sentence, sentences

from . import archive, page

MIN_KEEP = 0.4  # a page that suddenly has less than this share of its text is more likely broken than edited


@dataclass
class Page:
    id: str
    url: str
    name: str
    source: str = ""
    start: str = ""
    end: str = ""
    ignore: str = ""
    history: str = ""   # read archived versions from this date on
    until: str = ""


def pages(path: Path) -> list[Page]:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    out = [Page(**p) for p in raw.get("page", [])]
    for p in out:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", p.id):
            raise ValueError(f"page id must be lower case letters, digits and hyphens: {p.id!r}")
        for rx in (p.start, p.end, p.ignore):
            re.compile(rx)
    if len({p.id for p in out}) != len(out):
        raise ValueError("page ids must be unique")
    return out


def records(root: Path) -> list[dict]:
    f = root / "changes.jsonl"
    return [json.loads(s) for s in f.read_text(encoding="utf-8").splitlines() if s.strip()] if f.exists() else []


def compare(p: Page, old: str, new: str, noted: str, before: str, after: str,
            old_link: str = "", new_link: str = "") -> dict | None:
    """A record of the facts that changed, or None if only the wording did."""
    report = factdiff.diff(old, new)
    changes = _by_sentence(report.changes, old, new)
    if not changes:
        return None
    return {"page": p.id, "name": p.name, "source": p.source, "url": p.url, "before": before, "after": after,
            "noted": noted, "old_version": old_link, "new_version": new_link, "reworded": report.reworded,
            "changes": changes}


def _by_sentence(changes: list[factdiff.Change], old: str, new: str) -> list[dict]:
    """One entry per sentence, with the whole sentence before and after."""
    olds, before, after = [s.text for s in sentences(old)], _letters(old), _letters(new)
    out: dict[tuple[str, str], dict] = {}
    for c in changes:
        a, b = c.old, c.new
        if c.kind in ("figure", "name"):  # the change holds only the values, detail is the new sentence
            b = c.detail
            a = max(olds, key=lambda s: _same_sentence(s, b))
        kind = c.kind
        entry = out.setdefault((a, b), {"kinds": [], "old": "" if a == "–" else a, "new": "" if b == "–" else b})
        if kind not in entry["kinds"]:
            entry["kinds"].append(kind)
    return [e for e in out.values() if _worth(e, before, after)]


def _letters(s: str) -> str:
    return re.sub(r"[\W_]+", "", s).lower()


def _worth(e: dict, before: str, after: str) -> bool:
    """Leave out spacing, sentences that only moved or merged, and fragments of references."""
    a, b = _letters(e["old"]), _letters(e["new"])
    if a == b or not a and b in before or not b and a in after:
        return False
    if not (a and b):
        return len(re.findall(r"[^\W\d_]{2,}", e["old"] or e["new"])) >= 6
    return e["kinds"] != ["name"] or _same_sentence(e["old"], e["new"]) >= 0.65


def _append(root: Path, rec: dict) -> None:
    with (root / "changes.jsonl").open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def check(p: Page, root: Path, get: Callable[[str], str] = page.get, now: str | None = None) -> tuple[str, dict | None]:
    """Fetch a page and compare it with the last text. Returns (what happened, record)."""
    now = now or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    file, state_file = root / "pages" / f"{p.id}.txt", root / "state.json"
    text, noted = page.article(get(p.url), p.start, p.end, p.ignore)
    if len(text.split()) < 20:
        raise ValueError("no article text found (empty page, error page or JavaScript needed)")
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    old = file.read_text(encoding="utf-8").rstrip("\n") if file.exists() else None
    before = state.get(p.id, now)
    if old is not None and len(text) < MIN_KEEP * len(old) and state.get(f"{p.id}?") != "short":
        # Believe it only when the next visit finds the same.
        state[f"{p.id}?"] = "short"
        state_file.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        return "much shorter, waiting for a second look", None
    state.pop(f"{p.id}?", None)
    state[p.id] = now
    file.parent.mkdir(parents=True, exist_ok=True)
    rec = None
    if old is not None and old != text:
        rec = compare(p, old, text, noted, before, now)
        if rec:
            _append(root, rec)
    if old != text:
        file.write_text(text + "\n", encoding="utf-8", newline="\n")
    state_file.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    if old is None:
        return "first visit", None
    return ("unchanged" if old == text else "facts changed" if rec else "reworded, same facts"), rec


def _iso(ts: str) -> str:
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}T{ts[8:10]}:{ts[10:12]}Z"


def history(p: Page, limit: int = 8, load: Callable[[str, str], str] = archive.load,
            captures: Callable[..., list[str]] = archive.captures) -> list[dict]:
    """Compare the archived versions of a page with each other, oldest first."""
    out, prev = [], None
    for ts in archive.pick(captures(p.url, p.history, p.until), limit):
        try:
            text, noted = page.article(load(p.url, ts), p.start, p.end, p.ignore)
        except ValueError:
            continue  # an unreadable capture
        if len(text.split()) < 20 or prev and len(text) < MIN_KEEP * len(prev[1]):
            continue  # a broken capture
        if prev and text != prev[1]:
            rec = compare(p, prev[1], text, noted, _iso(prev[0]), _iso(ts),
                          archive.link(p.url, prev[0]), archive.link(p.url, ts))
            if rec:
                out.append(rec)
        prev = (ts, text)
    return out


def backfill(p: Page, root: Path, limit: int = 8) -> int:
    """Add archived changes that are not recorded yet."""
    have = {(r["page"], r["old_version"], r["new_version"]) for r in records(root)}
    new = [r for r in history(p, limit) if (r["page"], r["old_version"], r["new_version"]) not in have]
    for r in new:
        _append(root, r)
    return len(new)
