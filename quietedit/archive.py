"""Earlier versions of a page from the Internet Archive's Wayback Machine."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse

from . import page

PAUSE = 3.0  # seconds between requests; the archive blocks clients that ask faster
CDX = "https://web.archive.org/cdx/search/cdx"

_last = -PAUSE


def _get(url: str, tries: int = 4) -> str:
    global _last
    for n in range(tries):
        time.sleep(max(0.0, _last + PAUSE - time.monotonic()))
        _last = time.monotonic()
        try:
            return page.get(url)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503, 504) or n == tries - 1:
                raise
            time.sleep(15 * (n + 1))  # slow down when refused
    raise AssertionError


def captures(url: str, since: str = "", until: str = "") -> list[str]:
    """Timestamps of captures whose content differs from the one before."""
    q = {"url": url, "output": "json", "fl": "timestamp,digest", "filter": "statuscode:200", "collapse": "digest"}
    if since:
        q["from"] = since.replace("-", "")
    if until:
        q["to"] = until.replace("-", "")
    rows = json.loads(_get(f"{CDX}?{urllib.parse.urlencode(q)}") or "[]")[1:]
    return [ts for ts, _ in rows]


def link(url: str, ts: str) -> str:
    return f"https://web.archive.org/web/{ts}/{url}"


def load(url: str, ts: str) -> str:
    return _get(f"https://web.archive.org/web/{ts}id_/{url}")


def pick(stamps: list[str], limit: int) -> list[str]:
    """At most limit captures, always the first and last, evenly spread."""
    if len(stamps) <= limit:
        return stamps
    step = (len(stamps) - 1) / (limit - 1)
    return [stamps[round(i * step)] for i in range(limit)]
