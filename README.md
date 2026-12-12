# source_capture

<!-- WHY a card (Zach, 2026-12-11: "really slim it down... most of the stuff should be in the documentation"; picked
proposal "A · Card"): the README is the cover page — hero, what it is, quick start, built on, used by. Everything else
(install, scope, failed downloads, docs map, decisions) lives in docs/. The hero is the first gallery example's first
figure, copied to docs/assets/hero.png on every docs build (tools/mkdocs_hooks/hero.py). The docs home includes the
marked sections verbatim (pymdownx.snippets), so they are written once. Headings are the package standard: keep them. -->

![source_capture: the first gallery example's result](docs/assets/hero.png)

<!-- --8<-- [start:overview] -->
**Raw in, Source out: save any source locally — URL, local file or a stored copy — at the fidelity you choose, local first, live as the fallback.**

📖 **[Docs](https://zacharyyamaoka.github.io/source_capture/)** · [Gallery](https://zacharyyamaoka.github.io/source_capture/gallery/) · [API](https://zacharyyamaoka.github.io/source_capture/reference/) · [Decisions](https://zacharyyamaoka.github.io/source_capture/peps/)
<!-- --8<-- [end:overview] -->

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
| Part | Kind | Used for |
|---|---|---|
| [datasheet-extractor](https://zacharyyamaoka.github.io/datasheet-extractor/) | ours | the compact selectors every `where` is written with (v0.3, core only; formerly source_msgs) |
| [markdownify](https://github.com/zacharyyamaoka/markdownify) | ours | dependency |
| [robot-part-maker](https://github.com/zacharyyamaoka/robot_part_maker) | ours | dependency |
| [source-highlighter](https://zacharyyamaoka.github.io/source-highlighter/) | ours | the `Source` type and the eight selectors (PEP 0001; formerly source_msgs), re-exported |
| [source-msgs](https://github.com/zacharyyamaoka/source_msgs) | ours | `capture` extra |
<!-- /package-graph:used-by -->
<!-- --8<-- [end:used-by] -->

MIT
