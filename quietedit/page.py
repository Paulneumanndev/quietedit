"""Turn a web page into the text a reader would call the article."""
from __future__ import annotations

import re
import ssl
import urllib.request
import zlib
from html.parser import HTMLParser

import certifi

from . import __version__

USER_AGENT = f"quietedit/{__version__} (+https://github.com/Paulneumanndev/quietedit)"
MAX_BYTES = 8_000_000
_TLS = ssl.create_default_context(cafile=certifi.where())
_SKIP = {"script", "style", "noscript", "template", "svg", "nav", "footer", "aside", "form", "button", "select",
         "iframe", "figure", "dialog", "sup"}  # sup: footnote numbers
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_BLOCK = {"p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "tr", "td", "th", "table",
          "section", "article", "main", "header", "br", "dt", "dd", "pre"}
# Lines that say the page was changed. They count as a notice, not as a change of fact.
NOTICE = re.compile(
    r"(?i)\b(?:editor['’]?s?[’']? note|correction|corrected|this (?:story|release|(?:web ?)?page|article|post|statement) (?:was|has been) "
    r"(?:updated|corrected|revised|changed|edited)|updated? (?:on|at|to (?:correct|reflect|clarify|add|include))|"
    r"(?:an )?earlier version|korrektur|korrigiert|berichtigt|berichtigung|aktualisiert am|"
    r"in einer früheren (?:version|fassung)|anmerkung der redaktion|wurde (?:nachträglich )?(?:aktualisiert|geändert|korrigiert))\b")
_SELF = re.compile(r"(?i)\bthis (?:story|release|(?:web ?)?page|website|article|post|statement|guidance) (?:was|has been) "
                   r"(?:updated|corrected|revised|changed|edited)|\bdiese (?:seite|meldung) wurde .{0,40}(?:aktualisiert|geändert|korrigiert)")
_DATED = re.compile(r"(?i)\b(?:last (?:updated|reviewed|modified|revised)|(?:content |page )?updated:?\s+(?:on )?(?=\w+\.? \d|\d)|"
                    r"stand:|zuletzt (?:geändert|aktualisiert)|content current as of)")
_ENDS = re.compile(r"[.!?:;][\"”“»«)\]]*$")
_STAMP = re.compile(r"(?i)^(?:page )?(?:last )?(?:updated|modified|reviewed|editor|stand|aktualisiert)\b.{0,60}$")


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.skip = 0
        self.parts: dict[str, list[str]] = {"article": [], "main": [], "body": []}

    def _put(self, s: str) -> None:
        self.parts["body"].append(s)
        for box in ("article", "main"):
            if box in self.stack:
                self.parts[box].append(s)

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCK and not self.skip:
            self._put("\n")
        if tag in _VOID:
            return
        role = dict(attrs).get("role")
        name = "main" if role == "main" and tag != "main" else tag
        self.stack.append(name if name == "main" else tag)
        if tag in _SKIP or role in ("navigation", "search", "banner", "contentinfo"):
            self.stack[-1] = "!" + tag
            self.skip += 1

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            have = self.stack[i]
            if have.lstrip("!") == tag or have == "main" and tag in ("div", "section"):
                for gone in self.stack[i:]:
                    self.skip -= gone.startswith("!")
                if tag in _BLOCK and not self.skip:
                    self._put("\n")
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not self.skip:
            self._put(data)


def lines(html: str) -> list[str]:
    r = _Reader()
    r.feed(html)
    r.close()
    boxes = {k: "".join(v) for k, v in r.parts.items()}
    size = {k: len(re.sub(r"\s+", " ", v)) for k, v in boxes.items()}
    # An <article> may be a teaser; trust it only if it carries a fair part of the page.
    box = next((b for b in ("article", "main") if size[b] > 400 and size[b] > 0.25 * size["body"]), "body")
    out = [re.sub(r"\s+", " ", s.replace("\u200b", "")).strip() for s in boxes[box].split("\n")]
    return [s for s in out if s]


def article(html: str, start: str = "", end: str = "", ignore: str = "") -> tuple[str, str]:
    """(prose of the page, what the page says about edits: "notice", "date" or "")."""
    rows = lines(html)
    dated = bool(_DATED.search(re.sub(r"<[^>]+>|\s+", " ", html)))
    if start:
        rows = rows[next((i for i, s in enumerate(rows) if re.search(start, s)), 0):]
    if end:
        rows = rows[:next((i for i, s in enumerate(rows) if i and re.search(end, s)), len(rows))]
    noted = any(_SELF.search(s) or len(s) < 400 and NOTICE.search(s) for s in rows)
    keep = []
    for s in rows:
        if _STAMP.match(s) or ignore and re.search(ignore, s) or len(s) < 400 and NOTICE.search(s):
            continue
        # Prose only: menus, bylines, teasers and lists of headlines change all the time.
        if len(s.split()) >= 5 and _ENDS.search(s) or len(s.split()) >= 25:
            keep.append(s)
    return "\n\n".join(dict.fromkeys(keep)), "notice" if noted else "date" if dated else ""


def get(url: str, timeout: float = 40) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=timeout, context=_TLS) as r:
        data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f"page larger than {MAX_BYTES} bytes")
        if data[:2] == b"\x1f\x8b":  # the archive replays pages compressed, as they were served
            data = zlib.decompressobj(31).decompress(data, MAX_BYTES)
        text = data.decode(r.headers.get_content_charset() or "utf-8", errors="replace")
        if text.count("\ufffd") > len(text) / 100:
            raise ValueError("not readable as text (PDF, or a compression quietedit does not know)")
        return text
