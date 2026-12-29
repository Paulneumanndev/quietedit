import json
import xml.etree.ElementTree as ET

import pytest

from quietedit import archive, cli, page, site, watch

BODY = ("The ministry counted {n} workers at the Harrow mine at the end of the year, according to its report. "
        "The minister said the mine “will {neg}close before new contracts are signed” and thanked the unions. "
        "Talks with the unions and the owners resume in March in the regional capital.")


def html(n="1,248", neg="not ", extra="", tail=""):
    return (f"<html><head><style>p{{}}</style></head><body><nav><p>Home News About the ministry and its many offices 2026</p></nav>"
            f"<main><h1>Mine talks</h1><p>{BODY.format(n=n, neg=neg)}</p>{extra}<br></main>"
            f"<footer><p>Contact the press office at any time on 555 0100 {tail}</p></footer></body></html>")


P = watch.Page("mine", "https://example.org/mine", "Mine talks", "Ministry")


def test_article_drops_menus_and_reads_notices():
    text, noted = page.article(html(tail="x"))
    assert text.startswith("The ministry") and "Home News" not in text and "Contact" not in text and noted == ""
    text, noted = page.article(html(extra="<p>Editor's note: This page was updated on May 3 to correct a figure.</p>"))
    assert noted == "notice" and "Editor" not in text


def test_update_date_outside_the_article_counts():
    assert page.article(html(tail="Last updated on May 3, 2026"))[1] == "date"


def test_note_inside_a_long_paragraph_counts_and_stays():
    long = "Under the new act, this webpage has been updated because the old statement was not supported by evidence, " + "and so on, " * 40
    text, noted = page.article(html(extra=f"<p>{long}end of it.</p>"))
    assert noted == "notice" and "not supported" in text


def test_change_shows_the_whole_sentence(tmp_path):
    rec = watch.compare(P, "There were 5,412 cases, Weber said.", "There were 5,838 cases, Weber said.", "", "a", "b")
    assert rec["changes"] == [{"kinds": ["figure"], "old": "There were 5,412 cases, Weber said.",
                               "new": "There were 5,838 cases, Weber said."}]


def test_article_survives_broken_markup():
    text, _ = page.article(html().replace("</main>", "").replace("</p>", ""))
    assert "1,248 workers" in text


def test_start_end_ignore():
    extra = "<p>Related stories from our other pages that change every single day.</p><p>And one more of those lines at the bottom.</p>"
    assert "bottom" in page.article(html(extra=extra))[0]
    assert "Related" not in page.article(html(extra=extra), end="^Related")[0]
    assert "bottom" not in page.article(html(extra=extra), ignore="^And one")[0]


def visit(tmp, body, now):
    return watch.check(P, tmp, get=lambda url: body, now=now)


def test_check_records_changed_facts_only(tmp_path):
    assert visit(tmp_path, html(), "2026-01-01T00:00Z")[0] == "first visit"
    assert visit(tmp_path, html(tail="menu changed"), "2026-01-02T00:00Z")[0] == "unchanged"
    reworded = html().replace("resume in March in the regional capital", "start again in the regional capital in March")
    assert visit(tmp_path, reworded, "2026-01-03T00:00Z") == ("reworded, same facts", None)
    what, rec = visit(tmp_path, html(n="1,284", neg=""), "2026-01-04T00:00Z")
    assert what == "facts changed" and rec["before"] == "2026-01-03T00:00Z" and not rec["noted"]
    assert {k for c in rec["changes"] for k in c["kinds"]} >= {"figure", "quote"}
    assert watch.records(tmp_path) == [rec]


def test_broken_page_needs_a_second_look(tmp_path):
    long = html(extra="".join(f"<p>Paragraph number {i} has quite a few words of its own, all of them different.</p>" for i in range(20)))
    visit(tmp_path, long, "2026-01-01T00:00Z")
    assert "second look" in visit(tmp_path, html(), "2026-01-02T00:00Z")[0]
    assert visit(tmp_path, long, "2026-01-03T00:00Z") == ("unchanged", None)
    visit(tmp_path, html(), "2026-01-04T00:00Z")
    assert visit(tmp_path, html(), "2026-01-05T00:00Z")[0] == "facts changed"
    with pytest.raises(ValueError, match="no article text"):
        visit(tmp_path, "<html><body>Error</body></html>", "2026-01-06T00:00Z")


def fake_archive(monkeypatch, versions):
    monkeypatch.setattr(watch.history, "__defaults__", (8, lambda url, ts: versions[ts], lambda *a: list(versions)))


def test_history_and_backfill(tmp_path, monkeypatch):
    fake_archive(monkeypatch, {"20260101000000": html(), "20260201000000": "<p>503</p>", "20260301000000": html(n="1,300")})
    rec, = watch.history(P)
    assert rec["before"] == "2026-01-01T00:00Z" and rec["after"] == "2026-03-01T00:00Z"
    assert rec["old_version"] == "https://web.archive.org/web/20260101000000/https://example.org/mine"
    assert watch.backfill(P, tmp_path) == 1 and watch.backfill(P, tmp_path) == 0


def test_pick():
    s = [str(i) for i in range(20)]
    assert archive.pick(s, 30) == s
    p = archive.pick(s, 5)
    assert len(p) == 5 and p[0] == "0" and p[-1] == "19"


def test_marked():
    assert site.marked("It will not close.", "It will close.") == "It will <del>not</del> close."
    assert site.marked("a <b>", "a c") == "a <del>&lt;b&gt;</del> <ins>c</ins>"


def test_site_and_feed(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "pages.toml"
    cfg.write_text('[[page]]\nid="mine"\nurl="https://example.org/mine"\nname="Mine <talks>"\nsource="Ministry"\n', encoding="utf-8")
    data = tmp_path / "data"
    data.mkdir()
    bodies = iter([html(), html(n="1,284")])
    monkeypatch.setattr(watch.check, "__defaults__", (lambda url: next(bodies), None))
    args = ["-c", str(cfg), "-d", str(data)]
    assert cli.main(["check", *args]) == 0 and cli.main(["check", *args]) == 0
    assert "facts changed" in capsys.readouterr().out
    out = tmp_path / "site"
    assert cli.main(["build", *args, "-o", str(out), "--base", "https://example.org/"]) == 0
    page_html = (out / "index.html").read_text(encoding="utf-8")
    assert "<del>1,248</del>" in page_html and "<ins>1,284</ins>" in page_html and "Mine &lt;talks&gt;" in page_html
    assert "<script" not in page_html
    assert ET.parse(out / "feed.xml").getroot().find("{http://www.w3.org/2005/Atom}entry") is not None
    assert len(json.loads((out / "changes.json").read_text(encoding="utf-8"))) == 1


def test_all_pages_dead_is_a_failure(tmp_path, monkeypatch):
    cfg = tmp_path / "pages.toml"
    cfg.write_text('[[page]]\nid="mine"\nurl="https://example.org/mine"\nname="Mine"\n', encoding="utf-8")

    def dead(url):
        raise OSError("down")
    monkeypatch.setattr(watch.check, "__defaults__", (dead, None))
    assert cli.main(["check", "-c", str(cfg), "-d", str(tmp_path / "d")]) == 1


def test_moves_spacing_and_reference_fragments_are_left_out():
    a = "About 70 percent of the sunlight is absorbed. The review- found 5 cases in the region. 12–34, doi: 10.7930."
    b = "The review-found 5 cases in the region. It was a sunny day. About 70 percent of the sunlight is absorbed."
    assert watch.compare(P, a, b, "", "a", "b") is None


def test_unreadable_bytes_are_refused(monkeypatch):
    import io
    from email.message import Message

    class Reply(io.BytesIO):
        headers = Message()
    monkeypatch.setattr(page.urllib.request, "urlopen", lambda *a, **k: Reply(bytes(range(128, 256)) * 50))
    with pytest.raises(ValueError, match="not readable"):
        page.get("https://example.org/")


def test_unreadable_capture_is_skipped(monkeypatch):
    def load(url, ts):
        if ts == "20260201000000":
            raise ValueError("not readable")
        return html(n="1,300" if ts > "20260201000000" else "1,248")
    monkeypatch.setattr(watch.history, "__defaults__", (8, load, lambda *a: ["20260101000000", "20260201000000", "20260301000000"]))
    rec, = watch.history(P)
    assert rec["before"] == "2026-01-01T00:00Z" and rec["after"] == "2026-03-01T00:00Z"
