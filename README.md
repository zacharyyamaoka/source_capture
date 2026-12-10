# source_capture

**Save any source locally — wherever it lives (URL, local file, a copy already stored) — at the fidelity you choose,
local first, live as the fallback.**

A `source_msgs.Source` says *what* a source is; source_capture gets its bytes onto this disk. You pick the capture
levels to keep (how much of a web page to save) and where they go; it prints what each level costs.

```python
from pathlib import Path

from source_msgs import Source
from source_capture import CaptureConfig, capture, size_table

config = CaptureConfig(keep=("html", "snapshot"), out=Path("example"))
first = capture(Source.from_url("https://example.com/", title="Example"), config)
print(first.where, first.source.kind, first.source.sha256[:12], sorted(first.source.stored))
print(size_table(first.captured, dry_sizes=False))

again = capture(Source.from_url("https://example.com/"), config)   # local first: no request this time
print(again.where, again.source.sha256 == first.source.sha256)
```

Real output (2026-12-10):

```text
live html 25ddf2c883e0 ['snapshot']
level     files                         bytes     size                                           kept
link      source.json                     973    973 B                                           kept
html      source.html                     577    577 B  400 B gzipped                            kept
snapshot  snapshot.jpg + snapshot.json  67282  67.3 KB  1280×800 px, 133 words boxed             kept
pdf       snapshot.pdf                  91704  91.7 KB                                           deleted
single    single.html                                —  a second visit; --keep single builds it  not built
archive   source.wacz                    6584   6.6 KB  2 responses, 2.5 KB of bodies            deleted
every level built 167.1 KB; kept link, html, snapshot: 68.8 KB
stored True
```

The same from the shell:

```bash
source-capture https://example.com/ --keep html,snapshot --out example
source-capture https://example.com/ --dry-sizes          # measure every level, keep nothing
source-capture check example                              # still there? still the same bytes?
```

## The levels (fidelity)

One headless-browser visit builds every level and measures it; the ones you keep stay, the rest are deleted. The size
is this page's, measured, not an average (Zach, 2026-10-29: "provide all the options and then provide the estimate of
the storage size, so then the user can pick").

| level | files | what it gives |
|---|---|---|
| `link` | `source.json` | where and when (always kept: the record of the rest) |
| `html` | `source.html` | the main document's bytes exactly as delivered |
| `snapshot` | `snapshot.jpg` + `snapshot.json` | the full page as a JPEG + every visible word's box on it |
| `pdf` | `snapshot.pdf` | the browser's print of the page |
| `single` | `single.html` | the rendered page as one self-contained HTML file (SingleFile; a second visit) |
| `archive` | `source.wacz` | every response of the visit, replayable offline (WARC in WACZ) |

For scale, Markdownify's capture trial (2026-11-05) measured a shop page (CubeMars AK80-9) at html 167 KB, snapshot
1.5 MB, pdf 5.2 MB, archive 6.1 MB, single 3.6 MB
([trial](https://github.com/zacharyyamaoka/markdownify/blob/main/docs/research/2026-11-05-capture-trial.md)).
A PDF or an image has one level: its own bytes. `keep` of just `html` never starts a browser (one polite request).

## Where it looks, in order

1. the Source's own saved path; 2. a local file origin; 3. a stored copy of the URL in `out`, then in the store,
holding every level asked for; 4. the live URL, politely, stored by sha256; 5. a stored copy missing some levels, when
live failed (`Resolved.missing` says which); 6. otherwise `Unavailable`, listing every place tried and why.
`CaptureConfig(refresh=True)` asks live anyway; `offline=True` never does.

The store is `$SOURCE_CAPTURE_CACHE`, else `$MARKDOWNIFY_CACHE`, else `~/.cache/markdownify` — the same store
Markdownify always used, so everything it ever fetched is found local-first.

**Polite, always:** robots.txt honoured, at most one request per second per host (across processes), McMaster-Carr
and Octopart/Nexar never fetched, each redirect hop re-checked.

## Checking a stored source against live

`source_capture.check(source, previous=...)` answers in source-highlighter's CONTRACT §6 words: `live` (same sha256),
`deviated` (bytes changed), `link-only` (nothing stored to compare), `unreachable (n of 3)`, `dead` (three failures a
day apart; a robots.txt refusal is `not checked` and never counts). It always returns both links and the stored copy
to fall back on (html → snapshot → archive → pdf). The *quote*-level check (is the cited text still found exactly
once) stays in source-highlighter, which needs its location resolver for it.

## Install

```bash
pip install "source-capture @ git+https://github.com/zacharyyamaoka/source_capture@v0.2"              # core: stdlib + source-msgs
pip install "source-capture[capture] @ git+https://github.com/zacharyyamaoka/source_capture@v0.2"     # the browser levels
playwright install chromium            # the browser the levels use (headless only)
source-capture install-singlefile      # only for the `single` level (pinned single-file-cli, via pnpm)
```

Tests: `uv run --extra test pytest -q` (34 tests on a local `http.server` site; nothing touches the network). The
browser tests need `uv run --extra test playwright install chromium` and `source-capture install-singlefile` once.

## Depends on / Used by

- **Depends on:** [source_msgs](https://github.com/zacharyyamaoka/source_msgs) (`Source`); with the `capture` extra,
  [Playwright](https://playwright.dev/python/), Webrecorder's [warcio](https://github.com/webrecorder/warcio) and
  [py-wacz](https://github.com/webrecorder/py-wacz), Pillow; for `single`,
  [SingleFile](https://github.com/gildas-lormeau/single-file-cli) run as its own process (AGPL-3.0, unmodified).
- **Used by:** [source_msgs](https://github.com/zacharyyamaoka/source_msgs) (`Source.capture(using="auto")` tries
  this first), [markdownify](https://github.com/zacharyyamaoka/markdownify) (`markdownify capture` = these levels +
  its conversion; its `fetch`/`cache`/`capture_*` modules re-export this package).
- **Should migrate here:** robotparts' `tools/ingestor/fetch.py` + `cache.py` (the older copy Markdownify's were
  adapted from), source-highlighter's `fetch.py` + the source-level half of its `check.py`, and source_msgs'
  stdlib `_fetch.py` fallback once every user installs this.

## Out of scope

- Converting a source to markdown, or finding words in it — that is [markdownify](https://github.com/zacharyyamaoka/markdownify).
- Drawing highlights, or checking that a cited *quote* is still there — [source-highlighter](https://github.com/zacharyyamaoka/source-highlighter).
- The `Source` type itself — [source_msgs](https://github.com/zacharyyamaoka/source_msgs); this package defines no second one.
- Crawling: one source at a time, on request. New capture levels: the six are markdownify CONTRACT §2.1's.

Extracted 2026-12-10 from Markdownify's `fetch.py`, `cache.py`, `capture*.py` and source-highlighter's `check.py`
(same author, MIT).
