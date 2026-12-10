# Reference

The API at a glance, then generated from the code's docstrings. Every promise below is one test in
`tests/test_api.py` ([release gate](../explanation/release-gate.md)).

## At a glance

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

## CLI

```text
source-capture TARGET [--keep html,snapshot] [--out DIR] [--root STORE] [--refresh | --offline] [--dry-sizes]
source-capture check TARGET [--history history.json]
source-capture install-singlefile
```

`TARGET` is an http(s) URL or a local file (for `check`, also a bundle directory). `source-capture --help` has the
details; see [Capture a web page](../how-to/capture-a-web-page.md).

## The package

::: source_capture
    options:
      members: [capture]

## `Source`

::: source_capture.source

## Selectors

::: source_capture.selectors

## `CaptureConfig`

::: source_capture.config

## Resolving: `resolve`, `Resolved`, `Unavailable`

::: source_capture.resolver

## The levels

::: source_capture.levels

## Checking against live

::: source_capture.status

## The store and the polite fetcher

::: source_capture.cache

::: source_capture.fetch
