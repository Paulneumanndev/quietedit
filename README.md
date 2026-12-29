# quietedit

Official pages get edited after they are published. quietedit visits them twice a day and reports the facts that changed: figures, quotes, names and negations. Rewording is left out.

**See what it found: [paulneumanndev.github.io/quietedit](https://paulneumanndev.github.io/quietedit/)** ([feed](https://paulneumanndev.github.io/quietedit/feed.xml), [data](https://paulneumanndev.github.io/quietedit/changes.json))

One of the finds, from the CDC page [Autism and vaccines](https://www.cdc.gov/vaccine-safety/about/autism.html), between September 19 and December 6, 2025:

```diff
- The review found that with rare exceptions, these vaccines are very safe.
+ The claim "vaccines do not cause autism" is not an evidence-based claim because studies
+ have not ruled out the possibility that infant vaccines cause autism.
```

And from the EPA page [Causes of Climate Change](https://www.epa.gov/climatechange-science/causes-climate-change), between August 5, 2024 and November 4, 2025:

```diff
- [...] from approximately 280 parts per million (ppm) in the 18th century to 414 ppm in 2020.
+ [...] from approximately 280 parts per million (ppm) in the 18th century to 419 ppm in 2023.
```

The first is a reversal, the second a routine update. quietedit shows both and leaves the judgement to you.

## Look into the past of any page

Nothing to set up. quietedit reads the versions the Internet Archive has kept and compares them with each other:

```bash
pip install quietedit
quietedit history https://www.epa.gov/climatechange-science/causes-climate-change --since 2024-08-01
```

`--since`, `--until` and `-n` (how many versions to read, 8 by default) narrow the search. The archive is slow at times, so give it a minute.

## Watch your own pages

1. Fork this repository and empty the `data` folder.
2. List your pages in `pages.toml`:

   ```toml
   [[page]]
   id = "city-budget"
   name = "City budget"
   source = "City of Example"
   url = "https://www.example.org/budget"
   ```

3. In the settings, turn on Actions, and under Pages choose "GitHub Actions" as the source.

If you need an imprint or a privacy notice, set the repository variables `IMPRINT_URL` and `PRIVACY_URL` and the page links to them.

The workflow in `.github/workflows/watch.yml` does the rest: it visits the pages, commits what it finds and publishes the site and the feed. There is no server and no database. Every version is a commit, so the history can be checked by anyone.

The repository stores the text of the pages. Watch only pages whose licence allows that, or keep your fork private.

To see what quietedit reads from a page, run `quietedit show URL`. If a page has changing parts, cut them off with `start`, `end` and `ignore` in `pages.toml`.

## What counts as a change

| Change | Example |
|---|---|
| Figure | "more than 1,200" becomes "about 1,000" |
| Quote | a word dropped from a quotation |
| Name | "Meyer" becomes "Maier" |
| Negation | "will not close" becomes "will close" |
| Removed or added | a sentence with a figure or a quote disappears or is new |

Every entry also says what the page itself discloses: a note such as "This page was updated to ..." or "Correction", only an update date, or nothing.

## Limits

- An edit is not a scandal. Many pages are meant to be kept current. quietedit does not know why something changed.
- A sentence without figures, quotes, names or a negation can be removed without being reported.
- The dates are those of the visits. The edit happened somewhere in between.
- Notes about updates are recognised by their wording in English and German. "No note found" does not prove there is none.
- Only running text is read: no tables, headlines, PDFs or pages that need JavaScript.
- If a page suddenly loses most of its text, quietedit waits for a second visit before it believes it.

## Related work

[Klaxon](https://github.com/themarshallproject/klaxon) by The Marshall Project alerts newsrooms to any change in a chosen part of a page. [NewsDiffs](https://github.com/ecprice/newsdiffs) archived the versions of news articles. quietedit is smaller than both and differs in one thing: it filters for changed facts. The comparison comes from [factdiff](https://github.com/Paulneumanndev/factdiff), which also works on two files or two git versions.

## License

MIT for the code. The texts in `data` come from the pages listed in `pages.toml`: works of the US federal government, and GOV.UK pages under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
