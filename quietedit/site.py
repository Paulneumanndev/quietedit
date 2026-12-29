"""Build the public page: one static HTML file, an Atom feed and the raw data. No scripts, no outside requests."""
from __future__ import annotations

import difflib
import json
import re
from html import escape
from pathlib import Path

from . import watch

SHOW = 5
KIND = {"figure": "Figure", "quote": "Quote", "name": "Name", "negation": "Negation", "removed": "Removed",
        "added": "Added"}
MONTHS = "January February March April May June July August September October November December".split()

CSS = """
:root{--paper:#f6f7f4;--ink:#17231f;--soft:#55635d;--line:#d3dad4;--mark:#ffe27a;--markink:#17231f;--gone:#8b4a5c;--link:#0b5c4a;--card:#fff;
--serif:Charter,"Bitstream Charter","Sitka Text",Cambria,Georgia,serif;--sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",sans-serif}
@media (prefers-color-scheme:dark){:root{--paper:#121a17;--ink:#e8eeea;--soft:#9fb0a8;--line:#2c3a34;--mark:#5f5312;--markink:#fff6cf;--gone:#e0a0b1;--link:#7fd6bd;--card:#18221e}}
*{box-sizing:border-box}html,body{overflow-x:clip}body{margin:0;background:var(--paper);color:var(--ink);font:1.0625rem/1.6 var(--sans)}
.wrap{max-width:68rem;margin:0 auto;padding:0 1.25rem}a{color:var(--link);text-underline-offset:.18em}a:focus-visible,summary:focus-visible{outline:3px solid var(--link);outline-offset:3px;border-radius:2px}
header{padding:4.5rem 0 3rem}h1{font:600 clamp(2.4rem,7vw,4.6rem)/1.04 var(--serif);letter-spacing:-.02em;margin:0 0 1.4rem;max-width:15ch;overflow-wrap:break-word}
.lede{font-size:1.2rem;max-width:44ch;margin:0 0 1.2rem;color:var(--soft)}
del{color:var(--gone);text-decoration-thickness:.09em}ins{background:var(--mark);color:var(--markink);text-decoration:none;padding:0 .14em;border-radius:.12em;-webkit-box-decoration-break:clone;box-decoration-break:clone}
h2{font:600 1.7rem/1.25 var(--serif);margin:0 0 1rem}
.entry{display:grid;grid-template-columns:13rem minmax(0,1fr);gap:.5rem 2.5rem;padding:2.2rem 0;border-top:1px solid var(--line)}
.entry h3{font:600 1.35rem/1.3 var(--serif);margin:0 0 .9rem}.entry h3 a{color:inherit}
.when{color:var(--soft);font-size:.95rem}.when p{margin:0 0 .35rem}.when strong{color:var(--ink);font-weight:600}
ul.ch{list-style:none;margin:0;padding:0}ul.ch li{margin:0 0 1.15rem;font:1.1rem/1.6 var(--serif);overflow-wrap:break-word}
.k{font:600 .88rem/1.4 var(--sans);color:var(--soft);display:block;margin-bottom:.1rem}
details{margin-top:.4rem}summary{cursor:pointer;color:var(--link)}details ul{margin-top:1rem!important}
section{padding:1rem 0 3rem}.pages{columns:2 20rem;column-gap:2.5rem;padding:0;list-style:none;margin:0}.pages li{break-inside:avoid;margin:0 0 .75rem}.pages span{color:var(--soft);display:block;font-size:.95rem}
.how{border-top:1px solid var(--line);padding-top:2.5rem}.how p{max-width:62ch}
footer{border-top:1px solid var(--line);padding:1.6rem 0 3rem;color:var(--soft);font-size:.95rem}footer a{margin-right:1.2rem}
@media (max-width:44rem){header{padding:2.6rem 0 2rem}.entry{grid-template-columns:minmax(0,1fr)}}
"""


def day(iso: str) -> str:
    y, m, d = iso[:10].split("-")
    return f"{MONTHS[int(m) - 1]} {int(d)}, {y}"


def marked(old: str, new: str) -> str:
    """Both versions of a sentence in one, with <del> and <ins>."""
    a, b = re.findall(r"\s+|[^\s]+", old), re.findall(r"\s+|[^\s]+", new)
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        x, y = escape("".join(a[a1:a2])), escape("".join(b[b1:b2]))
        if op == "equal":
            out.append(x)
            continue
        if x.strip():
            out.append(f"<del>{x.strip()}</del> ")
        if y.strip():
            out.append(f"<ins>{y.strip()}</ins>" + (" " if y != y.rstrip() or b2 < len(b) and not b[b2].isspace() else ""))
        elif not x.strip():
            out.append(y)
    return "".join(out)


def _change(c: dict) -> str:
    old, new = c["old"], c["new"]
    body = marked(old, new) if old and new else f"<del>{escape(old)}</del>" if old else f"<ins>{escape(new)}</ins>"
    label = ", ".join(KIND[k] for k in c["kinds"]).capitalize()
    return f'<li><span class="k">{label}</span>{body}</li>'


NOTE = {"notice": "The page carries a note about an update.",
        "date": "The page shows an update date. No note on what changed was found.",
        "": "No note about an update was found on the page."}


def _entry(r: dict, i: int) -> str:
    items = [_change(c) for c in r["changes"]]
    more = ""
    if len(items) > SHOW:
        more = (f"<details><summary>{len(items) - SHOW} more</summary>"
                f'<ul class="ch">{"".join(items[SHOW:])}</ul></details>')
    links = ""
    if r.get("old_version"):
        links = (f'<p><a href="{escape(r["old_version"])}">Before</a> and '
                 f'<a href="{escape(r["new_version"])}">after</a> in the Internet Archive</p>')
    note = NOTE[r["noted"]]
    same = r["before"][:10] == r["after"][:10]
    when = f"on <strong>{day(r['after'])}</strong>" if same else \
        f"between <strong>{day(r['before'])}</strong> and <strong>{day(r['after'])}</strong>"
    return (f'<article class="entry" id="c{i}"><div class="when"><p>{escape(r["source"])}</p><p>Changed {when}</p>'
            f'<p>{note}</p>{links}</div><div><h3><a href="{escape(r["url"])}">{escape(r["name"])}</a></h3>'
            f'<ul class="ch">{"".join(items[:SHOW])}</ul>{more}</div></article>')


def build(root: Path, config: Path, out: Path, base: str = "", repo: str = "",
          imprint: str = "", privacy: str = "") -> int:
    recs = watch.records(root)
    order = sorted(range(len(recs)), key=lambda i: recs[i]["after"], reverse=True)
    watched = watch.pages(config)
    out.mkdir(parents=True, exist_ok=True)
    entries = "".join(_entry(recs[i], i) for i in order) or "<p>No changed facts yet.</p>"
    plist = "".join(f'<li><a href="{escape(p.url)}">{escape(p.name)}</a><span>{escape(p.source)}</span></li>'
                    for p in watched)
    desc = "Official pages get edited after they are published. This page shows the facts that changed."
    code = f'<a href="{escape(repo)}">Code</a>' if repo else ""
    legal = "".join(f'<a href="{escape(u)}">{t}</a>' for t, u in (("Imprint", imprint), ("Privacy", privacy)) if u)
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>quietedit: facts that changed after publication</title><meta name="description" content="{desc}">
<meta property="og:title" content="Published, then changed"><meta property="og:description" content="{desc}">
<meta name="color-scheme" content="light dark"><link rel="icon" href="data:,">
<link rel="alternate" type="application/atom+xml" title="quietedit" href="feed.xml"><style>{CSS}</style></head>
<body><div class="wrap"><header><h1>Published, then <ins>changed</ins></h1>
<p class="lede">Official pages get edited after they are published. This one lists the figures, quotes and names that changed.</p>
<p><a href="feed.xml">Subscribe by feed</a></p></header>
<main><section><h2>Changes found</h2>{entries}</section>
<section class="how"><h2>Pages being watched</h2><ul class="pages">{plist}</ul></section>
<section class="how"><h2>How to read this</h2>
<p>An edit is not a scandal. Pages are updated for good reasons, and many of the ones here are meant to be kept current. quietedit reports what changed and what the page itself says about it. It does not know why.</p>
<p>The pages are compared automatically and nobody edits the results. Sentences that were only reworded are left out. Dates are those of the visits: the edit happened somewhere in between. Open the page or both archived versions before you rely on an entry.</p></section></main>
<footer>{code}<a href="changes.json">Data</a><a href="feed.xml">Feed</a>{legal}</footer></div></body></html>
"""
    (out / "index.html").write_text(html, encoding="utf-8", newline="\n")
    (out / "changes.json").write_text(json.dumps([recs[i] for i in order], ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8", newline="\n")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    stamp = max((r["after"] for r in recs), default="2026-01-01T00:00Z").replace("Z", ":00Z")
    items = "".join(
        f"<entry><title>{escape(recs[i]['name'])}: {len(recs[i]['changes'])} changed {'sentence' if len(recs[i]['changes']) == 1 else 'sentences'}</title>"
        f"<id>{escape(base or 'urn:quietedit:')}#c{i}</id><link href=\"{escape(base)}#c{i}\"/>"
        f"<updated>{recs[i]['after'].replace('Z', ':00Z')}</updated>"
        f"<content type=\"html\">{escape('<ul>' + ''.join(_change(c) for c in recs[i]['changes'][:SHOW]) + '</ul>')}</content></entry>"
        for i in order[:50])
    (out / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom"><title>quietedit</title>'
        f"<id>{escape(base or 'urn:quietedit:')}</id><link href=\"{escape(base)}\"/><updated>{stamp}</updated>"
        f"<author><name>quietedit</name></author>{items}</feed>\n", encoding="utf-8", newline="\n")
    return len(recs)
