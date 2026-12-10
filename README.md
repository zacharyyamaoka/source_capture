# source_capture

**Save any source locally — wherever it lives (URL, local file, a copy already stored) — at the fidelity you choose,
local first, live as the fallback.**

**Raw in, Source out** (Zach, 2026-12-10). `Source` — what a source is — lives here, with its location selectors
(`PageBox`, `TextQuote`, … an address into a source); source_capture gets its bytes onto this disk. You pick the
capture levels to keep (how much of a web page to save) and where they go; it prints what each level costs.
Highlighting is built on top: [source-highlighter](https://github.com/zacharyyamaoka/source-highlighter) — Source in,
Highlighted out.

```python
from source_capture import CaptureConfig, PageBox, Source, parse

src = Source.from_url("https://example.com/").capture(CaptureConfig(keep=("html", "snapshot")))  # a saved Source
box = parse("page=2&xywh=percent:61,40,7,2")          # == PageBox(2, 0.61, 0.40, 0.07, 0.02); box.compact() back
src.highlight(box).show("box")                         # needs source-highlighter; nothing else here does
```

The method `Source.capture(config)` returns the saved `Source` so it chains; the function `capture(source, config)`
returns the full `Resolved` record (where it came from, levels missing, notes):

```python
from pathlib import Path

from source_capture import CaptureConfig, Source, capture, size_table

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

## API

Everything is importable from `source_capture`; the core needs only the stdlib.

- **`Source`** — one cited thing, frozen. `from_url(url)` → a link, no network · `from_file(path)` → saved as itself,
  kind sniffed from the bytes · `from_text(text)` → saved by sha256 · `from_bundle(dir)` → a capture folder ·
  `from_dict(d)` / `to_dict()` → a CONTRACT §5 `source` and back · `.id` → sha256 of the bytes (a link: of its URL)
- **`Source.capture(config)`** → the saved `Source` (chains) · **`Source.highlight(locations, style)`** →
  `source_highlighter.highlight(self, …)`, imported lazily (missing → `ImportError` naming the install)
- **Selectors** `PageBox`, `Page`, `TextQuote`, `TextPosition`, `XPath`, `Css`, `TableCell`, `Note` — `.compact()` →
  one-line string, `parse(str)` → the selector back; `.to_location(kind)` → CONTRACT §2 dict or `Unconvertible`;
  `from_location(dict)`, `as_selector(any)` back. Impossible addresses raise `ValueError`.
- **`CaptureConfig(keep, root, out, refresh, offline)`** — levels of `LEVELS` (`link` always kept; unknown → `ValueError`)
- **`capture(source, config)`** → `Resolved(source, where, directory, missing, notes, captured)`, local first:
  saved path → local file → stored copy (`out`, then the store) → live, politely. Nothing → **`Unavailable`**
  (`.tried`: every place and why; `.refused`: live not asked). Browser levels without the extra → **`BrowserUnavailable`**.
- **`size_table(captured, dry_sizes)`** → the per-level size menu · **`check(source, previous=)`** → `live` /
  `deviated` / `link-only` / `unreachable (n of 3)` / `dead`, with `fallback` and `links` · **`fallback(source)`** →
  best stored copy
- **CLI** — `source-capture <url|path> [--keep L,…] [--out DIR] [--root DIR] [--offline|--refresh|--dry-sizes]` ·
  `source-capture check <url|path|dir> [--history F]` (JSON) · `source-capture install-singlefile`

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
pip install "source-capture @ git+https://github.com/zacharyyamaoka/source_capture@v0.4"              # core: Source + selectors, stdlib only
pip install "source-capture[capture] @ git+https://github.com/zacharyyamaoka/source_capture@v0.4"     # the browser levels
playwright install chromium            # the browser the levels use (headless only)
source-capture install-singlefile      # only for the `single` level (pinned single-file-cli, via pnpm)
```

Tests: `uv run --extra test pytest -q` (the tests run on a local `http.server` site; nothing touches the network). The
browser tests need `uv run --extra test playwright install chromium` and `source-capture install-singlefile` once.

## Release gate

`tests/test_api.py` is the API above as one test per promise (public imports and the installed `source-capture`
command only, on the local `http.server` site; no network). Green → tag.

| promise | test (`tests/test_api.py::…`) |
|---|---|
| `from_url` is a link, no request | `test_from_url_is_link_only_no_network` |
| `from_file` / `from_text` / `from_bundle` save and read bytes | `test_from_file_is_saved_as_itself_with_its_kind_sniffed_from_the_bytes`, `test_from_text_is_content_addressed`, `test_from_bundle_reads_a_folder_capture_wrote` |
| identity, JSON, frozen | `test_id_is_the_bytes_sha256_or_for_a_link_the_origins`, `test_to_dict_and_from_dict_round_trip_as_a_contract_reference`, `test_source_is_frozen_and_validates_its_fields` |
| `.capture()` chains, `.highlight()` hands off lazily | `test_capture_method_returns_the_saved_source_so_it_chains`, `test_highlight_is_a_thin_lazy_hand_off_to_source_highlighter`, `test_highlight_without_source_highlighter_names_the_install` |
| selectors round-trip, convert, refuse | `test_every_selector_round_trips_through_its_compact_string` (×8), `test_parse_reads_the_readme_page_box`, `test_to_location_converts_per_kind_and_says_why_it_cannot`, `test_from_location_and_as_selector_read_back_what_to_location_wrote`, `test_selectors_refuse_impossible_addresses` |
| `CaptureConfig` levels | `test_capture_config_always_keeps_link_and_refuses_unknown_levels` |
| `capture()` local first, refresh/offline, `out`, PDFs | `test_capture_is_local_first_a_stored_copy_makes_no_request`, `test_capture_reads_a_saved_source_and_a_local_file_in_place`, `test_capture_refresh_asks_live_and_offline_never_does`, `test_capture_out_receives_the_kept_levels_and_is_searched_first`, `test_a_pdf_or_image_has_one_level_its_own_bytes` |
| `Unavailable` / `BrowserUnavailable` / polite | `test_unavailable_lists_every_place_tried_and_whether_live_was_refused`, `test_refused_hosts_are_never_fetched`, `test_browser_levels_without_the_capture_extra_raise_browser_unavailable` |
| browser levels + `size_table` | `test_browser_levels_are_kept_and_size_table_prices_every_level` |
| `check` / `fallback` | `test_check_says_live_deviated_or_link_only`, `test_check_is_dead_only_after_three_failures_a_day_apart`, `test_fallback_is_the_best_stored_copy` |
| CLI | `test_cli_saves_a_url_into_out_and_prints_what_it_holds`, `test_cli_offline_with_nothing_stored_fails_and_says_where_it_looked`, `test_cli_check_prints_the_status_as_json`, `test_cli_dry_sizes_measures_every_level_and_keeps_nothing` |
| core is stdlib only | `test_core_declares_no_dependencies_and_imports_only_the_stdlib` |

`tests/test_api.py`: 40 tests; full suite: 139 passed (v0.4, 2026-12-10). `install-singlefile` is not gated (it
installs from the npm registry). Rerun:

```bash
uv run --directory /home/bam/source_capture --extra test pytest -q
```

## Depends on / Used by

- **Depends on:** nothing at its core (stdlib only); with the `capture` extra,
  [Playwright](https://playwright.dev/python/), Webrecorder's [warcio](https://github.com/webrecorder/warcio) and
  [py-wacz](https://github.com/webrecorder/py-wacz), Pillow; for `single`,
  [SingleFile](https://github.com/gildas-lormeau/single-file-cli) run as its own process (AGPL-3.0, unmodified).
- **Used by:** [source-highlighter](https://github.com/zacharyyamaoka/source-highlighter) (draws on a `Source`),
  [datasheet-extractor](https://github.com/zacharyyamaoka/datasheet-extractor) and robotparts (a value's `where` is a
  selector — core only), [markdownify](https://github.com/zacharyyamaoka/markdownify) (`markdownify capture` = these levels +
  its conversion; its `fetch`/`cache`/`capture_*` modules re-export this package).
- **Could migrate here:** source-highlighter's `fetch.py` + the source-level half of its `check.py`. robotparts'
  `tools/ingestor/fetch.py` + `cache.py` (the older copy Markdownify's were adapted from) stay separate on purpose:
  their cache layout, image acceptance, user agent and field names differ, and robotparts' stored records depend on them.

## Out of scope

- Converting a source to markdown, or finding words in it — that is [markdownify](https://github.com/zacharyyamaoka/markdownify).
- Drawing highlights, or checking that a cited *quote* is still there — [source-highlighter](https://github.com/zacharyyamaoka/source-highlighter).
- Markdown of a source (`Source.to_markdown()` is gone since v0.3) — Markdownify.
- Crawling: one source at a time, on request. New capture levels: the six are markdownify CONTRACT §2.1's.

`Source` and the selectors moved in from [source_msgs](https://github.com/zacharyyamaoka/source_msgs) (archived;
its tags v0.1/v0.2 still install) in v0.3, 2026-12-10. The capture code was extracted 2026-12-10 from Markdownify's `fetch.py`, `cache.py`, `capture*.py` and source-highlighter's `check.py`
(same author, MIT).
