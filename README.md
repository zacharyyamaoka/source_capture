# source_capture

<!-- WHY this README is light (Zach, 2026-12-10, package standard): it is the repo's map of content — what it is, how
to start, where everything else lives. Its links go to the published docs pages, so they work on GitHub and on the
docs home alike. The depth lives in docs/; the docs home includes the marked sections below verbatim
(pymdownx.snippets), so they are written once. Headings are the package standard: keep them. -->

<!-- --8<-- [start:overview] -->
**Raw in, Source out: save any source locally — URL, local file or a stored copy — at the fidelity you choose, local first, live as the fallback.**

**Raw in, Source out** (Zach, 2026-12-10). `Source` — what a source is — lives here, with its location selectors
(`PageBox`, `TextQuote`, … an address into a source); source_capture gets its bytes onto this disk. You pick the
capture levels to keep (`link`, `html`, `snapshot`, `pdf`, `single`, `archive`: how much of a web page to save) and
where they go; it prints what each level costs, measured on that page. Politely: robots.txt honoured, one request per
second per host. Highlighting is built on top: [source-highlighter](https://github.com/zacharyyamaoka/source-highlighter)
— Source in, Highlighted out.

📖 **[Docs](https://zacharyyamaoka.github.io/source_capture/)** · [Gallery](https://zacharyyamaoka.github.io/source_capture/gallery/) · [Contract](https://zacharyyamaoka.github.io/source_capture/explanation/contract/) · [Decisions](https://zacharyyamaoka.github.io/source_capture/peps/)
<!-- --8<-- [end:overview] -->

## Install

<!-- --8<-- [start:install] -->
```bash
pip install "source-capture @ git+https://github.com/zacharyyamaoka/source_capture@v0.4"              # core: Source + selectors, stdlib only
pip install "source-capture[capture] @ git+https://github.com/zacharyyamaoka/source_capture@v0.4"     # the browser levels
playwright install chromium            # the browser the levels use (headless only)
source-capture install-singlefile      # only for the `single` level (pinned single-file-cli, via pnpm)
```

From a checkout: `uv sync --extra test`; tests: `uv run --extra test pytest -q` (all offline, on a local
`http.server` site) — see [Run the tests](https://zacharyyamaoka.github.io/source_capture/how-to/run-the-tests/).
<!-- --8<-- [end:install] -->

## Quick start

<!-- --8<-- [start:quickstart] -->
```python
from source_capture import PageBox, capture, parse

resolved = capture("tests/fixtures/j60-joint.pdf")      # a local file: read in place and hashed, no network
print(resolved.where, resolved.source.kind, resolved.source.sha256[:12])

box = parse("page=2&xywh=percent:61,40,7,2")             # a selector: an address into the source
print(box == PageBox(2, 0.61, 0.40, 0.07, 0.02), box.to_location("pdf"))
```

A web page is the same call: `capture(Source.from_url(url), CaptureConfig(keep=("html", "snapshot")))` — see
[Capture a web page](https://zacharyyamaoka.github.io/source_capture/how-to/capture-a-web-page/) and the
[gallery](https://zacharyyamaoka.github.io/source_capture/gallery/).
<!-- --8<-- [end:quickstart] -->

## Scope

<!-- --8<-- [start:scope] -->
**In scope:**

- **`Source`** (what a source is) and the **eight location selectors** (an address into one), stdlib only. They moved
  in from [source_msgs](https://github.com/zacharyyamaoka/source_msgs) (archived; its tags v0.1/v0.2 still install)
  in v0.3.
- **Getting a source's bytes onto this disk**, local first, live as the fallback, at the
  [levels](https://zacharyyamaoka.github.io/source_capture/explanation/levels/) you keep, with each level's size
  measured on that page.
- **Checking a stored source against live** at the byte level: `live`, `deviated`, `link-only`, `unreachable`, `dead`.

**Out of scope, and where to look instead:**

- Converting a source to markdown, or finding words in it — [markdownify](https://github.com/zacharyyamaoka/markdownify)
  (`Source.to_markdown()` is gone since v0.3).
- Drawing highlights, or checking that a cited *quote* is still there — [source-highlighter](https://github.com/zacharyyamaoka/source-highlighter).
- Crawling: one source at a time, on request. New capture levels: the six are markdownify CONTRACT §2.1's.
<!-- --8<-- [end:scope] -->

## Failed downloads

<!-- --8<-- [start:failed-downloads] -->
A failed download is never handed to a person. `source-capture fetch <target>` (or `source_capture.fetch_ladder`)
climbs a ladder of legitimate routes and records every attempt:

1. **github**: a GitHub `blob`/`tree`/`raw` link, a bare `owner/repo@ref:path` or a gist is read from
   raw.githubusercontent.com (a file) or the contents API (a directory, every file, recursively), pinned to the full
   commit sha. GitLab and Bitbucket file links go to their raw URLs. The repository's web page is never the source.
2. **plain**: the polite fetcher, `robots="local"` by default (robots.txt advisory and logged; honest User-Agent, one
   request a second per host, refused hosts kept).
3. **browser**: a headless render, only for a page the plain fetch got as an empty JS shell.
4. **alternates**: the same path on the maker's other domains (robotparts `makers.toml`, plus sister stores), a
   Wayback Machine snapshot, a file of the same name in the maker's GitHub orgs; each must name `--model`.
5. **user_chrome**: last resort, only after a bot wall left every rung above Blocked: a `claude -p --chrome` sub-agent
   (Sonnet) opens the page in a new tab of the user's own Chrome (the first account whose extension is ready,
   personal first), saves its text and download links, can save a linked file through the page's own `fetch()`, and
   closes the tab. One at a time. A challenge seen there is never touched (Blocked), a file behind a sign-in is
   `Blocked("needs sign-in")`. Off with `--no-user-chrome` or `SOURCE_CAPTURE_USER_CHROME=0`.

A **bot wall** (Cloudflare deny or challenge, CAPTCHA, JS cookie challenge) is `Blocked("bot wall: …")`: never
solved, rendered, proxied or retried under another identity; the ladder goes to the alternates, then to the user's
own Chrome, where an ordinary page load is the whole rung. The outcome is
`Fetched`, `Blocked(reason, tried)` or `NotFound(tried)`; when it is not `Fetched`, find the fact in another source or
leave it unstated with the reason.

```bash
source-capture fetch "mjbots/fdcanusb@eb2c369:hw/enclosure/fdcanusb_20200122"
source-capture fetch https://www.omc-stepperonline.com/…-ad60-g10-d14 --model AD60-G10-D14
```
<!-- --8<-- [end:failed-downloads] -->

## Docs

<!-- --8<-- [start:docs-map] -->
| | |
|---|---|
| [Tutorial](https://zacharyyamaoka.github.io/source_capture/tutorial/) | learn it by doing, simple → complex (the gallery, in order) |
| [How-to](https://zacharyyamaoka.github.io/source_capture/how-to/) | recipes for one goal each: capture a web page, check a stored source, run the tests |
| [Reference](https://zacharyyamaoka.github.io/source_capture/reference/) | the API at a glance and generated from the code, and the CLI |
| [Explanation](https://zacharyyamaoka.github.io/source_capture/explanation/) | why: the [contract](https://zacharyyamaoka.github.io/source_capture/explanation/contract/), the levels, where it looks and why it is polite, the [release gate](https://zacharyyamaoka.github.io/source_capture/explanation/release-gate/), the [decisions](https://zacharyyamaoka.github.io/source_capture/peps/) |
<!-- --8<-- [end:docs-map] -->

## Decisions

One record per real decision, in [`docs/peps/`](docs/peps/) (newest first; all of them on the
[docs site](https://zacharyyamaoka.github.io/source_capture/peps/)).

<!-- package-graph:decisions — generated from docs/peps frontmatter by tools/package_graph.py -->
- [0001 · source_capture follows the package standard (package_template)](docs/peps/0001-source-capture-follows-the-package-standard-package-template.md) — accepted, 2026-12-10
<!-- /package-graph:decisions -->

## Built on

<!-- --8<-- [start:built-on] -->
<!-- package-graph:built-on — generated from package.toml by tools/package_graph.py; edit package.toml -->
| Part | Kind | Used for |
|---|---|---|
| [Python standard library](https://docs.python.org/3/library/) | stock | the core: Source, the selectors, the resolver, the store and the polite fetcher (urllib, robotparser) |
| [Playwright + Chromium](https://playwright.dev/python/) | stock | the one headless visit that builds the snapshot, pdf and archive levels (`capture` extra; Apache-2.0) |
| [warcio](https://github.com/webrecorder/warcio) | stock | writing every response of the visit as WARC records (`capture` extra; Apache-2.0) |
| [py-wacz](https://github.com/webrecorder/py-wacz) | stock | packing the WARC into a replayable WACZ, the `archive` level (`capture` extra) |
| [Pillow](https://python-pillow.org/) | stock | the snapshot JPEG (`capture` extra; MIT-CMU) |
| [SingleFile (single-file-cli)](https://github.com/gildas-lormeau/single-file-cli) | stock | the `single` level: the rendered page as one HTML file, run as its own process (AGPL-3.0, unmodified) |
| [numpy](https://numpy.org/) | stock | the replay check's pixel diff against snapshot.jpg (`replay` extra; BSD-3-Clause) |
| [pytest (dev only)](https://docs.pytest.org/) | stock | the tests, against a local http.server site (MIT) |
| [MkDocs Material + mkdocs-gallery + mkdocstrings (docs only)](https://squidfunk.github.io/mkdocs-material/) | stock | this docs site and its gallery |
<!-- /package-graph:built-on -->
<!-- --8<-- [end:built-on] -->

## Used by

<!-- --8<-- [start:used-by] -->
<!-- package-graph:used-by — generated from the other packages' built_on by tools/package_graph.py; never hand-edit -->
| Project | Uses it for |
|---|---|
| [datasheet-extractor](https://zacharyyamaoka.github.io/datasheet-extractor/) | the compact selectors every `where` is written with (v0.3, core only; formerly source_msgs) |
| [source-highlighter](https://zacharyyamaoka.github.io/source-highlighter/) | the `Source` type and the eight selectors (PEP 0001; formerly source_msgs), re-exported |
<!-- /package-graph:used-by -->
<!-- --8<-- [end:used-by] -->

## License

MIT. The capture code was extracted 2026-12-10 from Markdownify's `fetch.py`, `cache.py`, `capture*.py` and
source-highlighter's `check.py` (same author, MIT). SingleFile (AGPL-3.0) runs unmodified as its own process.
